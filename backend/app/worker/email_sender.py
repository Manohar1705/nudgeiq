"""Send a nudge as a plain-text email through SMTP (Gmail by default)."""

import logging
import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

import psycopg

from app.models import ScheduledSend

log = logging.getLogger("nudgeiq.worker")

DEFAULT_SUBJECT = "You left something in your cart"


def smtp_configured() -> bool:
    return bool(os.environ.get("NUDGEIQ_SMTP_USER") and os.environ.get("NUDGEIQ_SMTP_PASSWORD"))


def customer_email(customer_id: str) -> str | None:
    with psycopg.connect(os.environ["NUDGEIQ_DATABASE_URL"]) as conn:
        row = conn.execute(
            "SELECT email FROM customers WHERE id::text = %s", (customer_id,)
        ).fetchone()
    return row[0] if row else None


def email_deliver(send: ScheduledSend) -> None:
    to = customer_email(send.customer_id)
    if not to:
        raise ValueError(f"no email address for customer {send.customer_id}")
    user = os.environ["NUDGEIQ_SMTP_USER"]
    msg = EmailMessage()
    sender_name = os.environ.get("NUDGEIQ_EMAIL_FROM_NAME")
    msg["From"] = formataddr((sender_name, user)) if sender_name else user
    msg["To"] = to
    subject, body = split_subject(send.text)
    msg["Subject"] = os.environ.get("NUDGEIQ_EMAIL_SUBJECT") or subject or DEFAULT_SUBJECT
    msg.set_content(body)
    host = os.environ.get("NUDGEIQ_SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("NUDGEIQ_SMTP_PORT") or 587)
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.starttls()
        server.login(user, os.environ["NUDGEIQ_SMTP_PASSWORD"])
        server.send_message(msg)
    log.info("EMAIL sent decision=%s customer=%s", send.decision_id, send.customer_id)
    

def split_subject(text: str) -> tuple[str | None, str]:
    """If the text starts with 'Subject: ...', return (that subject, the rest of the text)."""
    first, _, rest = text.partition("\n")
    if first.lower().startswith("subject:"):
        return first[len("subject:"):].strip() or None, rest.strip()
    return None, text