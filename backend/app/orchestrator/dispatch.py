"""Dispatch: the last step of a decision.

LogDispatcher (default) pretends to send right away. ScheduledDispatcher (8d-2) writes the send
to the database; a background worker delivers it when its time comes.
"""

import logging
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.agents.message import RenderedMessage
from app.models import Channel, ScheduledSend
from app.repository.base import Repository
from app.worker.email_sender import email_deliver, smtp_configured
from app.worker.sms_sender import sms_configured, sms_deliver
from app.worker.whatsapp_sender import whatsapp_configured, whatsapp_deliver

log = logging.getLogger("nudgeiq.worker")


@dataclass(frozen=True)
class SentMessage:
    decision_id: str
    customer_id: str
    send_at: datetime
    message: RenderedMessage


class Dispatcher(Protocol):
    def send(
        self, decision_id: str, customer_id: str, message: RenderedMessage, send_at: datetime
    ) -> None: ...


class LogDispatcher:
    """Pretends to send. Keeps the most recent messages so tests and demos can look at them."""

    def __init__(self, keep: int = 1000) -> None:
        self.sent: deque[SentMessage] = deque(maxlen=keep)

    def send(
        self, decision_id: str, customer_id: str, message: RenderedMessage, send_at: datetime
    ) -> None:
        self.sent.append(SentMessage(decision_id, customer_id, send_at, message))


class ScheduledDispatcher:
    """Stores each send in the database for the worker to deliver at `send_at`.

    It never touches Redis, so the API keeps deciding even when Redis or the worker is down;
    the sends simply wait in the table. Safe to call twice for one decision (the second is ignored).
    """

    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def send(
        self, decision_id: str, customer_id: str, message: RenderedMessage, send_at: datetime
    ) -> None:
        self.repo.save_scheduled_send(
            ScheduledSend(
                decision_id=decision_id,
                customer_id=customer_id,
                send_at=send_at,
                channel=message.channel,
                text=message.text,
                variant_id=message.variant_id,
                template_id=message.template_id,
            )
        )


class InlineEmailDispatcher:
    """Demo only: sends email, SMS and WhatsApp right away from the API, with no worker or Redis.
    Other channels are only logged. Failures are logged, never raised."""

    def send(
        self, decision_id: str, customer_id: str, message: RenderedMessage, send_at: datetime
    ) -> None:
        item = ScheduledSend(
            decision_id=decision_id,
            customer_id=customer_id,
            send_at=send_at,
            channel=message.channel,
            text=message.text,
            variant_id=message.variant_id,
            template_id=message.template_id,
        )
        email_ready = message.channel == Channel.EMAIL and smtp_configured()
        sms_ready = message.channel == Channel.SMS and sms_configured()
        whatsapp_ready = message.channel == Channel.WHATSAPP and whatsapp_configured()
        if not (email_ready or sms_ready or whatsapp_ready):
            log.info("SEND (inline, not sent) decision=%s channel=%s text=%r",
                     decision_id, message.channel, message.text)
            return
        threading.Thread(target=self._deliver, args=(item,), daemon=True).start()

    @staticmethod
    def _deliver(item: ScheduledSend) -> None:
        try:
            if item.channel == Channel.SMS:
                sms_deliver(item)
            elif item.channel == Channel.WHATSAPP:
                whatsapp_deliver(item)
            else:
                email_deliver(item)
        except Exception:
            log.exception("inline send failed decision=%s", item.decision_id)