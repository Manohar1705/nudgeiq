"""Email sender. No network: the mail server and the customer lookup are faked."""

from datetime import UTC, datetime

import pytest

import app.worker.email_sender as email_sender
from app.models import Channel, ScheduledSend
from app.worker.sends import channel_deliver

NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


def make_send(channel=Channel.EMAIL):
    return ScheduledSend(
        decision_id="d1",
        customer_id="c1",
        send_at=NOW,
        channel=channel,
        text="Hi Asha, your cart is waiting.",
        variant_id="v1",
        template_id="t1",
        created_at=NOW,
    )


class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        self.user = user

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture
def smtp_env(monkeypatch):
    FakeSMTP.sent = []
    monkeypatch.setenv("NUDGEIQ_SMTP_USER", "demo@gmail.com")
    monkeypatch.setenv("NUDGEIQ_SMTP_PASSWORD", "app-password")
    monkeypatch.setattr(email_sender.smtplib, "SMTP", FakeSMTP)


def test_email_goes_to_the_customer_with_the_nudge_text(smtp_env, monkeypatch):
    monkeypatch.setattr(email_sender, "customer_email", lambda cid: "asha@example.com")
    channel_deliver(make_send())
    (msg,) = FakeSMTP.sent
    assert msg["To"] == "asha@example.com"
    assert msg["From"] == "demo@gmail.com"
    assert msg["Subject"] == email_sender.DEFAULT_SUBJECT
    assert "your cart is waiting" in msg.get_content()


def test_customer_without_an_email_address_fails_the_send(smtp_env, monkeypatch):
    monkeypatch.setattr(email_sender, "customer_email", lambda cid: None)
    with pytest.raises(ValueError):
        channel_deliver(make_send())
    assert FakeSMTP.sent == []


def test_without_smtp_settings_nothing_is_sent(monkeypatch):
    FakeSMTP.sent = []
    monkeypatch.delenv("NUDGEIQ_SMTP_USER", raising=False)
    monkeypatch.delenv("NUDGEIQ_SMTP_PASSWORD", raising=False)
    monkeypatch.setattr(email_sender.smtplib, "SMTP", FakeSMTP)
    channel_deliver(make_send())
    assert FakeSMTP.sent == []