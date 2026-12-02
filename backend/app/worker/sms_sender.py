"""Send a nudge as an SMS through Fast2SMS (Quick SMS route, no DLT needed).

Nothing imports this file yet (step 1). With no NUDGEIQ_FAST2SMS_API_KEY set,
sms_configured() is False and the caller keeps logging the message as before.
"""

import logging
import os
import re

import httpx
import psycopg

from app.models import ScheduledSend

log = logging.getLogger("nudgeiq.worker")

FAST2SMS_URL = "https://www.fast2sms.com/dev/bulkV2"


def sms_configured() -> bool:
    return bool(os.environ.get("NUDGEIQ_FAST2SMS_API_KEY"))


def customer_phone(customer_id: str) -> str | None:
    with psycopg.connect(os.environ["NUDGEIQ_DATABASE_URL"]) as conn:
        row = conn.execute(
            "SELECT phone_number FROM customers WHERE id::text = %s", (customer_id,)
        ).fetchone()
    return row[0] if row else None


def normalize_indian_number(raw: str) -> str | None:
    """Return the 10-digit Indian mobile number, or None if it does not look like one."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


def sms_deliver(send: ScheduledSend) -> None:
    raw = customer_phone(send.customer_id)
    number = normalize_indian_number(raw or "")
    if number is None:
        raise ValueError(f"no usable phone number for customer {send.customer_id}")
    response = httpx.post(
        FAST2SMS_URL,
        headers={"authorization": os.environ["NUDGEIQ_FAST2SMS_API_KEY"]},
        data={
            "message": send.text,
            "language": "english",
            "route": os.environ.get("NUDGEIQ_FAST2SMS_ROUTE") or "q",
            "numbers": number,
        },
        timeout=20,
    )
    body = response.json()
    if response.status_code != 200 or not body.get("return"):
        raise RuntimeError(f"Fast2SMS rejected the SMS: {body.get('message', response.text)}")
    log.info("SMS sent decision=%s customer=%s", send.decision_id, send.customer_id)