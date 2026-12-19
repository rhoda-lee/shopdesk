"""Calculate the weekly sales figures so Claude never does the arithmetic in its head.

Usage: python summarize.py sales.csv [products.csv]
Prints JSON with totals, top products, channel and area splits, and low-stock items.
"""
import csv
import json
import sys
from collections import defaultdict


def main(sales_path, products_path=None):
    rows = list(csv.DictReader(open(sales_path, newline="")))
    if not rows:
        print(json.dumps({"error": "No sales rows found"}))
        return
    total = sum(float(r["total_ghs"]) for r in rows)
    orders = {r["order_id"] for r in rows}
    by_product, by_channel, by_area, by_day = (defaultdict(float) for _ in range(4))
    units = defaultdict(int)
    for r in rows:
        t = float(r["total_ghs"])
        by_product[r["product_name"]] += t
        units[r["product_name"]] += int(r["qty"])
        by_channel[r["channel"]] += t
        by_area[r["delivery_area"]] += t
        by_day[r["date"]] += t
    top = sorted(by_product.items(), key=lambda x: -x[1])[:3]
    result = {
        "period": f"{min(r['date'] for r in rows)} to {max(r['date'] for r in rows)}",
        "total_sales_ghs": round(total, 2),
        "orders": len(orders),
        "average_order_ghs": round(total / len(orders), 2),
        "top_products": [{"name": n, "sales_ghs": round(v, 2), "units": units[n]} for n, v in top],
        "sales_by_channel_ghs": {k: round(v, 2) for k, v in sorted(by_channel.items(), key=lambda x: -x[1])},
        "sales_by_area_ghs": {k: round(v, 2) for k, v in sorted(by_area.items(), key=lambda x: -x[1])},
        "best_day": max(by_day.items(), key=lambda x: x[1])[0],
    }
    if products_path:
        products = list(csv.DictReader(open(products_path, newline="", encoding="utf-8")))
        result["low_stock"] = [
            {"name": p["name"], "stock": int(p["stock"] or 0)}
            for p in products
            if p["price_ghs"] and int(p["stock"] or 0) <= 3
        ]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
