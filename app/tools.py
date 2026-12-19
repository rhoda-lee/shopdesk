"""Tools the agent can call, plus the JSON schemas Claude sees.

The catalog lives in data/products.csv so it can be updated in Excel or Google Sheets.
Each tool returns a plain dict. The agent loop turns it into a tool_result.
"""
import csv
import json
import logging
import os
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from .whatsapp import send_whatsapp

log = logging.getLogger("shopdesk")

DATA_DIR = Path(__file__).parent / "data"
ESCALATIONS_FILE = DATA_DIR / "escalations.jsonl"

# Who the agent is talking to right now: "web:<session_id>" or "whatsapp:<number>". Set by main.py per turn.
CURRENT_CUSTOMER: ContextVar[str | None] = ContextVar("CURRENT_CUSTOMER", default=None)


def _parse_variants(text: str) -> list[dict]:
    """'Pink:1|Blue:0' -> [{'name': 'Pink', 'stock': 1}, {'name': 'Blue', 'stock': 0}]"""
    out = []
    for part in filter(None, (text or "").split("|")):
        name, _, qty = part.partition(":")
        out.append({"name": name.strip(), "stock": int(qty or 0)})
    return out


def load_products() -> list[dict]:
    products = []
    with (DATA_DIR / "products.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            products.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "category": row["category"],
                    "price_ghs": float(row["price_ghs"]) if row["price_ghs"] else None,
                    "stock": int(row["stock"] or 0),
                    "variants": _parse_variants(row["variants"]),
                    "description": row["description"],
                }
            )
    return products


PRODUCTS = load_products()
PRODUCTS_BY_ID = {p["id"]: p for p in PRODUCTS}
ORDERS = json.loads((DATA_DIR / "orders.json").read_text())
DELIVERY = json.loads((DATA_DIR / "delivery.json").read_text())
DELIVERY_FEES = {k.lower(): (k, v) for k, v in DELIVERY["fees_ghs"].items()}
FREE_OVER = DELIVERY["free_delivery_over_ghs"]
FREE_AREAS = {a.lower() for a in DELIVERY["free_delivery_areas"]}
CATEGORIES = sorted({p["category"] for p in PRODUCTS})


def _price_text(p):
    return p["price_ghs"] if p["price_ghs"] is not None else "not set (sold out)"


# ---------- tool implementations ----------

def search_products(query: str, category: str | None = None) -> dict:
    # crude stemming so "totes" matches "tote"
    words = [w.rstrip("s") if len(w) > 3 else w for w in query.lower().split() if len(w) > 2]
    results = []
    for p in PRODUCTS:
        if category and p["category"] != category:
            continue
        variant_names = " ".join(v["name"] for v in p["variants"])
        text = f"{p['name']} {p['description']} {p['category']} {variant_names}".lower()
        score = sum(1 for w in words if w in text)
        if score or not words:
            results.append((score, p))
    results.sort(key=lambda x: -x[0])
    items = [
        {
            "id": p["id"],
            "name": p["name"],
            "price_ghs": _price_text(p),
            "in_stock": p["stock"] > 0,
            "stock": p["stock"],
            "variants": p["variants"],
            "description": p["description"],
        }
        for _, p in results[:6]
    ]
    return {"results": items, "count": len(items)}


def quote_price(product_id: str, quantity: int, delivery_area: str, variant: str | None = None) -> dict:
    product = PRODUCTS_BY_ID.get(product_id)
    if not product:
        return {"error": f"Unknown product_id {product_id}. Search for the product first."}
    if product["price_ghs"] is None or product["stock"] == 0:
        return {"error": "This product is sold out.", "product": product["name"]}
    if quantity < 1:
        return {"error": "Quantity must be at least 1."}
    available = product["stock"]
    if product["variants"]:
        if not variant:
            return {"error": "This product comes in variants; ask which one.", "variants": product["variants"]}
        match = next((v for v in product["variants"] if v["name"].lower() == variant.strip().lower()), None)
        if not match:
            return {"error": "Unknown variant.", "variants": product["variants"]}
        available = match["stock"]
    if available < quantity:
        return {"error": "Not enough stock.", "available": available, "product": product["name"], "variant": variant}
    area = delivery_area.strip().lower()
    if area not in DELIVERY_FEES:
        return {"error": "Unknown delivery area.", "known_areas": [v[0] for v in DELIVERY_FEES.values()]}
    area_name, fee = DELIVERY_FEES[area]
    subtotal = product["price_ghs"] * quantity
    if subtotal >= FREE_OVER and area in FREE_AREAS:
        fee = 0
    return {
        "product": product["name"],
        "variant": variant,
        "quantity": quantity,
        "unit_price_ghs": product["price_ghs"],
        "subtotal_ghs": subtotal,
        "delivery_area": area_name,
        "delivery_fee_ghs": fee,
        "total_ghs": subtotal + fee,
        "payment_methods": ["Mobile Money", "cash on delivery (UG campus and Accra only)"],
    }


def check_order(order_id: str, phone_last4: str) -> dict:
    order = next((o for o in ORDERS if o["order_id"].lower() == order_id.strip().lower()), None)
    # Same message for "not found" and "wrong phone" so the tool doesn't leak which orders exist
    if not order or order["phone_last4"] != phone_last4.strip():
        return {"error": "No order matches that order ID and phone number."}
    items = [
        {"name": PRODUCTS_BY_ID[i["product_id"]]["name"], "qty": i["qty"]}
        for i in order["items"]
    ]
    return {
        "order_id": order["order_id"],
        "status": order["status"],
        "items": items,
        "delivery_area": order["delivery_area"],
        "eta": order["eta"],
    }


def escalate_to_human(reason: str, summary: str, customer_contact: str | None = None) -> dict:
    ticket_id = "TKT-" + uuid.uuid4().hex[:6].upper()
    record = {
        "ticket_id": ticket_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "summary": summary,
        "customer_contact": customer_contact,
    }
    with ESCALATIONS_FILE.open("a") as f:
        f.write(json.dumps(record) + "\n")
    owner_notified = _notify_owner(ticket_id, reason, summary, customer_contact)
    return {
        "ticket_id": ticket_id,
        "message": "Rhoda or a team member will follow up within 24 hours.",
        "owner_notified": owner_notified,
    }


def _describe_customer(customer_contact: str | None) -> str:
    current = CURRENT_CUSTOMER.get() or ""
    if current.startswith("whatsapp:"):
        return "+" + current.removeprefix("whatsapp:").lstrip("+")
    return f"{customer_contact or 'name not given'} (web chat)"


def _notify_owner(ticket_id: str, reason: str, summary: str, customer_contact: str | None) -> bool:
    owner = os.getenv("OWNER_WHATSAPP")
    if not owner:
        return False
    text = (
        f"New Vendora ticket {ticket_id}\n"
        f"Reason: {reason}\n"
        f"Customer: {_describe_customer(customer_contact)}\n"
        f"Summary: {summary}"
    )
    try:
        return send_whatsapp(owner, text)
    except Exception:
        log.exception("Could not alert the owner about %s", ticket_id)
        return False


TOOL_FUNCTIONS = {
    "search_products": search_products,
    "quote_price": quote_price,
    "check_order": check_order,
    "escalate_to_human": escalate_to_human,
}


def run_tool(name: str, tool_input: dict) -> dict:
    fn = TOOL_FUNCTIONS.get(name)
    if not fn:
        return {"error": f"Unknown tool {name}"}
    try:
        return fn(**tool_input)
    except TypeError as e:
        return {"error": f"Bad arguments for {name}: {e}"}


# ---------- schemas Claude sees ----------

TOOLS = [
    {
        "name": "search_products",
        "description": (
            "Search Vendora's catalog. Use this whenever a customer asks whether we sell something, what it costs, "
            "whether it is in stock, or which colors are available. Returns up to 6 matching products with price in "
            "Ghana cedis, total stock and, where a product comes in colors, the stock of each color."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What the customer is looking for, e.g. 'tote bag' or 'perfume set'"},
                "category": {"type": "string", "enum": CATEGORIES, "description": "Optional category filter"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "quote_price",
        "description": (
            "Calculate the total for a product, quantity and delivery area, including the delivery fee. "
            "Use this when the customer wants a total or asks about delivery cost. Needs a product_id from "
            "search_products, and the color as `variant` when the product has variants."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string", "description": "Product id such as V101"},
                "quantity": {"type": "integer", "minimum": 1},
                "delivery_area": {
                    "type": "string",
                    "description": "One of: " + ", ".join(DELIVERY["fees_ghs"].keys()),
                },
                "variant": {"type": "string", "description": "Color or option name, only for products with variants"},
            },
            "required": ["product_id", "quantity", "delivery_area"],
        },
    },
    {
        "name": "check_order",
        "description": (
            "Look up the status of an existing order. Requires both the order ID (like VD-2041) and the last "
            "4 digits of the phone number on the order. Ask the customer for whichever is missing before calling."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "phone_last4": {"type": "string", "description": "Last 4 digits of the phone number on the order"},
            },
            "required": ["order_id", "phone_last4"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": (
            "Hand the conversation to Rhoda. Use for refunds, returns, damaged or wrong items, complaints, "
            "bulk or wholesale orders, requests to source an item we don't stock (customers often send a picture), "
            "preorders, or anything you cannot resolve with the other tools. Also use when the customer asks to "
            "speak to a person."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "enum": [
                        "refund_or_return", "damaged_or_wrong_item", "complaint", "bulk_order",
                        "sourcing_request", "preorder", "customer_request", "order_request", "other",
                    ],
                },
                "summary": {"type": "string", "description": "One or two sentences on what the customer needs"},
                "customer_contact": {"type": "string", "description": "Phone or name if the customer gave it"},
            },
            "required": ["reason", "summary"],
        },
    },
]
