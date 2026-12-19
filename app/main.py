"""FastAPI app: web chat at /, JSON API at /chat, WhatsApp webhook at /whatsapp."""
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .agent import run_agent
from .tools import CURRENT_CUSTOMER
from .whatsapp import send_whatsapp

log = logging.getLogger("shopdesk")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="ShopDesk")
STATIC_DIR = Path(__file__).parent.parent / "static"

# Conversation memory, in RAM. Resets when the server restarts, which is fine for a demo.
SESSIONS: dict[str, list] = {}

# ---------- cost protection ----------
MAX_MESSAGES_PER_SESSION = int(os.getenv("MAX_MESSAGES_PER_SESSION", "20"))
MAX_MESSAGES_PER_IP_PER_HOUR = int(os.getenv("MAX_MESSAGES_PER_IP_PER_HOUR", "40"))
_session_counts: dict[str, int] = defaultdict(int)
_ip_hits: dict[str, deque] = defaultdict(deque)


def check_limits(session_id: str, ip: str) -> None:
    if _session_counts[session_id] >= MAX_MESSAGES_PER_SESSION:
        raise HTTPException(429, "This demo chat has reached its message limit. Refresh to start a new chat.")
    now = time.time()
    hits = _ip_hits[ip]
    while hits and now - hits[0] > 3600:
        hits.popleft()
    if len(hits) >= MAX_MESSAGES_PER_IP_PER_HOUR:
        raise HTTPException(429, "Too many messages from your network. Please try again later.")
    hits.append(now)
    _session_counts[session_id] += 1


# ---------- web chat ----------

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = None


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat")
def chat(body: ChatIn, request: Request):
    session_id = body.session_id or uuid.uuid4().hex
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "unknown").split(",")[0].strip()
    check_limits(session_id, ip)
    history = SESSIONS.get(session_id, [])
    CURRENT_CUSTOMER.set(f"web:{session_id}")
    reply, history, trace = run_agent(history, body.message)
    SESSIONS[session_id] = history
    return {
        "session_id": session_id,
        "reply": reply,
        "tools_used": [t["tool"] for t in trace],
    }


# ---------- WhatsApp (Meta Cloud API) ----------
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN")


@app.get("/whatsapp")
def whatsapp_verify(request: Request):
    """Meta calls this once when you register the webhook."""
    params = request.query_params
    if (
        WHATSAPP_VERIFY_TOKEN
        and params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == WHATSAPP_VERIFY_TOKEN
    ):
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(403, "Verification failed")


@app.post("/whatsapp")
async def whatsapp_incoming(request: Request, background: BackgroundTasks):
    """Meta posts incoming messages here. Reply quickly with 200, do the work in the background."""
    payload = await request.json()
    try:
        value = payload["entry"][0]["changes"][0]["value"]
        msg = value["messages"][0]
    except (KeyError, IndexError):
        return {"ok": True}  # status updates (delivered, read) have no messages
    if msg.get("type") != "text":
        background.add_task(send_whatsapp, msg["from"], "Sorry, I can only read text messages for now.")
        return {"ok": True}
    background.add_task(handle_whatsapp_message, msg["from"], msg["text"]["body"])
    return {"ok": True}


def handle_whatsapp_message(sender: str, text: str):
    session_id = f"wa:{sender}"
    try:
        check_limits(session_id, session_id)
    except HTTPException as e:
        send_whatsapp(sender, e.detail)
        return
    history = SESSIONS.get(session_id, [])
    CURRENT_CUSTOMER.set(f"whatsapp:{sender}")
    reply, history, _ = run_agent(history, text)
    SESSIONS[session_id] = history
    send_whatsapp(sender, reply)

