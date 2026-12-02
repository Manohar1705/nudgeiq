"""Send a nudge on WhatsApp through Meta's Cloud API.

Two modes, chosen by one setting:
  * Free text (default): works inside the 24-hour window that opens when the customer
    messages your WhatsApp number first. Free in Meta's test mode.
  * Template: set NUDGEIQ_WHATSAPP_TEMPLATE to an approved template name. Works any time,
    and is the only way to message a customer who has not written to you.

Nothing imports this file yet (step 1). With no token or phone number ID set,
whatsapp_configured() is False and the caller keeps logging the message as before.
"""

import logging
import os
import re

import httpx

from app.models import ScheduledSend
from app.worker.sms_sender import customer_phone, normalize_indian_number

log = logging.getLogger("nudgeiq.worker")

DEFAULT_API_VERSION = "v23.0"


def whatsapp_configured() -> bool:
    return bool(
        os.environ.get("NUDGEIQ_WHATSAPP_TOKEN") and os.environ.get("NUDGEIQ_WHATSAPP_PHONE_ID")
    )


def normalize_whatsapp_number(raw: str | None) -> str | None:
    """Indian mobile number in WhatsApp's format (91 plus 10 digits, no plus sign), or None."""
    number = normalize_indian_number(raw or "")
    return f"91{number}" if number else None


def build_payload(number: str, text: str) -> dict:
    template = os.environ.get("NUDGEIQ_WHATSAPP_TEMPLATE")
    if not template:
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": number,
            "type": "text",
            "text": {"body": text},
        }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": number,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": os.environ.get("NUDGEIQ_WHATSAPP_TEMPLATE_LANG") or "en_US"},
        },
    }
    # The whole message goes into the template's {{1}}. Use "0" for templates with no
    # variables (for example Meta's hello_world). Meta rejects newlines and long runs of spaces.
    if (os.environ.get("NUDGEIQ_WHATSAPP_TEMPLATE_PARAMS") or "1") != "0":
        clean = re.sub(r"\s+", " ", text).strip()
        payload["template"]["components"] = [
            {"type": "body", "parameters": [{"type": "text", "text": clean}]}
        ]
    return payload


def whatsapp_deliver(send: ScheduledSend) -> None:
    raw = customer_phone(send.customer_id)
    number = normalize_whatsapp_number(raw)
    if number is None:
        raise ValueError(f"no usable phone number for customer {send.customer_id}")
    version = os.environ.get("NUDGEIQ_WHATSAPP_API_VERSION") or DEFAULT_API_VERSION
    url = f"https://graph.facebook.com/{version}/{os.environ['NUDGEIQ_WHATSAPP_PHONE_ID']}/messages"
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {os.environ['NUDGEIQ_WHATSAPP_TOKEN']}"},
        json=build_payload(number, send.text),
        timeout=20,
    )
    body = response.json()
    if response.status_code != 200:
        error = body.get("error", {}) if isinstance(body, dict) else {}
        raise RuntimeError(
            f"WhatsApp rejected the message: {error.get('message', response.text)} "
            f"(code {error.get('code', response.status_code)})"
        )
    message_id = (body.get("messages") or [{}])[0].get("id")
    log.info(
        "WhatsApp sent decision=%s customer=%s id=%s", send.decision_id, send.customer_id, message_id
    )