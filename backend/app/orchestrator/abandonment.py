"""Cart abandonment watcher.

Looks at the carts shoppers left behind and, once one has been idle for the campaign's
`guardrails.min_abandoned_minutes`, sends the cart_abandoned event to the engine. The cart value
and the minutes come from the stored cart, so nobody types them in.
"""

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from app.agents.state_agent import CustomerNotFoundError
from app.api.runtime import CampaignRuntime, NoActiveCampaignError
from app.models import TriggerEvent
from app.orchestrator.orchestrator import InvalidEventError
from app.repository.postgres import PostgresRepository

log = logging.getLogger("nudgeiq.abandonment")


class AbandonmentWatcher:
    def __init__(
        self,
        store: PostgresRepository,
        runtime: CampaignRuntime,
        interval_seconds: float = 30.0,
    ) -> None:
        self._store = store
        self._runtime = runtime
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def check_once(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """Send the event for every cart that has been idle long enough. Returns what was done."""
        now = now or datetime.now(UTC)
        orch = self._runtime.current()  # raises NoActiveCampaignError when nothing is live
        config = orch.config
        # Customers added on the Admin tab must exist in the engine before an event names them.
        self._store.sync_admin_customers(config.cohorts[0].cohort_id)
        done: list[dict[str, Any]] = []
        due = self._store.due_abandoned_carts(config.guardrails.min_abandoned_minutes, now)
        for cart in due:
            idle = int((now - cart["last_activity_at"]).total_seconds() // 60)
            event = TriggerEvent(
                event_id=f"cart-{cart['cart_id']}",
                customer_id=cart["customer_id"],
                event_type=config.trigger_event,
                occurred_at=now,
                payload={"cart_value": cart["cart_value"], "abandoned_minutes": idle},
            )
            decision_id: str | None = None
            try:
                decision_id = orch.handle_event(event, now).decision_id
            except (InvalidEventError, CustomerNotFoundError) as exc:
                # A cart that can never be processed is closed, or it would be retried forever.
                log.warning("cart %s skipped: %s", cart["cart_id"], exc)
            self._store.mark_cart_abandoned(cart["cart_id"], decision_id, now)
            done.append(
                {
                    "cart_id": cart["cart_id"],
                    "customer_id": cart["customer_id"],
                    "cart_value": cart["cart_value"],
                    "abandoned_minutes": idle,
                    "decision_id": decision_id,
                }
            )
        return done

    # ------------------------------------------------------------ background loop
    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                self.check_once()
            except NoActiveCampaignError:
                continue  # no live campaign yet: nothing to do
            except Exception:  # keep the loop alive; the cart is retried on the next tick
                log.exception("abandonment check failed")

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="abandonment", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()