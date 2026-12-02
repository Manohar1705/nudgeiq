"""SMS sender. No network and no database: Fast2SMS and the phone lookup are faked."""

from datetime import UTC, datetime

import pytest

import app.worker.sends as sends
import app.worker.sms_sender as sms_sender
from app.models import Channel, ScheduledSend

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def make_send(channel=Channel.SMS):
    return ScheduledSend(
        decision_id="d1",
        customer_id="c1",
        send_at=NOW,
        channel=channel,
        text="Your cart is waiting.",
        variant_id="v1",
        template_id="t1",
        created_at=NOW,
    )


class FakeResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body if body is not None else {"return": True, "message": ["ok"]}
        self.text = str(self._body)

    def json(self):
        return self._body


@pytest.fixture
def api_key(monkeypatch):
    monkeypatch.setenv("NUDGEIQ_FAST2SMS_API_KEY", "test-key")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "9876543210"),
        ("+91 98765 43210", "9876543210"),
        ("919876543210", "9876543210"),
        ("09876543210", "9876543210"),
        ("12345", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_indian_number(raw, expected):
    assert sms_sender.normalize_indian_number(raw) == expected


def test_sms_configured_follows_the_key(monkeypatch):
    monkeypatch.delenv("NUDGEIQ_FAST2SMS_API_KEY", raising=False)
    assert not sms_sender.sms_configured()
    monkeypatch.setenv("NUDGEIQ_FAST2SMS_API_KEY", "")
    assert not sms_sender.sms_configured()
    monkeypatch.setenv("NUDGEIQ_FAST2SMS_API_KEY", "abc")
    assert sms_sender.sms_configured()


def test_sms_deliver_posts_to_fast2sms(api_key, monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse()

    monkeypatch.setattr(sms_sender, "customer_phone", lambda cid: "+91 98765 43210")
    monkeypatch.setattr(sms_sender.httpx, "post", fake_post)
    sms_sender.sms_deliver(make_send())
    url, kwargs = calls[0]
    assert url == sms_sender.FAST2SMS_URL
    assert kwargs["headers"]["authorization"] == "test-key"
    assert kwargs["data"]["numbers"] == "9876543210"
    assert kwargs["data"]["route"] == "q"
    assert kwargs["data"]["message"] == "Your cart is waiting."


def test_sms_deliver_without_phone_raises(api_key, monkeypatch):
    monkeypatch.setattr(sms_sender, "customer_phone", lambda cid: None)
    with pytest.raises(ValueError, match="no usable phone number"):
        sms_sender.sms_deliver(make_send())


def test_sms_deliver_raises_when_fast2sms_rejects(api_key, monkeypatch):
    monkeypatch.setattr(sms_sender, "customer_phone", lambda cid: "9876543210")
    monkeypatch.setattr(
        sms_sender.httpx,
        "post",
        lambda url, **kw: FakeResponse(200, {"return": False, "message": ["Low balance"]}),
    )
    with pytest.raises(RuntimeError, match="Low balance"):
        sms_sender.sms_deliver(make_send())


def test_channel_deliver_sends_sms_only_when_configured(monkeypatch):
    sent, logged = [], []
    monkeypatch.setattr(sends, "sms_deliver", lambda s: sent.append(s))
    monkeypatch.setattr(sends, "log_deliver", lambda s: logged.append(s))

    monkeypatch.delenv("NUDGEIQ_FAST2SMS_API_KEY", raising=False)
    sends.channel_deliver(make_send())
    assert (len(sent), len(logged)) == (0, 1)

    monkeypatch.setenv("NUDGEIQ_FAST2SMS_API_KEY", "test-key")
    sends.channel_deliver(make_send())
    assert (len(sent), len(logged)) == (1, 1)

    sends.channel_deliver(make_send(Channel.PUSH))  # other channels are still only logged
    assert (len(sent), len(logged)) == (1, 2)