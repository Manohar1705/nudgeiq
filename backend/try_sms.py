"""Temporary test: show the SMS text, then send ONE real SMS if you type yes. Delete after use."""

import json
import sys
from datetime import UTC, datetime

from app.agents.message import build_values
from app.models import Channel, CustomerState, ScheduledSend, TemplateLibrary
from app.worker.sms_sender import sms_deliver

if len(sys.argv) < 2:
    sys.exit("Usage: python try_sms.py <customer-id>")

lib = TemplateLibrary.model_validate(json.load(open("app/config/templates/target_cart.json")))
variant = next(v for v in lib.variants if v.variant_id == "v_sms_stock")
state = CustomerState(customer_id="c1", cohort_id="x", cart_value=1499, abandoned_minutes=30)
text = variant.render(build_values(state, {"first_name": "Manohar"}))
print("SMS text:", repr(text), f"({len(text)} characters)")
if input("Send this for real? It costs about Rs 7. Type yes: ").strip().lower() != "yes":
    sys.exit("Not sent.")
sms_deliver(
    ScheduledSend(
        decision_id="try1",
        customer_id=sys.argv[1],
        send_at=datetime.now(UTC),
        channel=Channel.SMS,
        text=text,
        variant_id="v_sms_stock",
        template_id="t_sms_low_stock",
    )
)
print("Sent. Check your phone and API Logs in the Fast2SMS panel.")