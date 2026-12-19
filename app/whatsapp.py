"""Send WhatsApp text messages through the Meta Cloud API."""
import logging
import os

import httpx

log = logging.getLogger("shopdesk")


def send_whatsapp(to: str, text: str) -> bool:
    """Send a text message. Returns True if Meta accepted it, False otherwise."""
    token = os.getenv("WHATSAPP_TOKEN")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    api_version = os.getenv("GRAPH_API_VERSION", "v21.0")
    if not (token and phone_number_id):
        log.warning("WhatsApp is not configured; message not sent")
        return False
    url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    try:
        r = httpx.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
            timeout=20,
        )
    except httpx.HTTPError as e:
        log.error("WhatsApp send failed: %s", e)
        return False
    if r.status_code >= 400:
        log.error("WhatsApp send failed: %s %s", r.status_code, r.text)
        return False
    return True
