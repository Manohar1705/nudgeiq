"""Cart routes : the storefront adds items, the watcher notices abandoned carts.

    POST /carts/items                    add a product (price comes from the products table)
    GET  /carts                          recent carts (Admin view)
    GET  /carts/{customer_id}            this customer's latest cart
    POST /carts/{customer_id}/purchase   the customer bought: the cart is closed
    POST /carts/check-abandoned          run the abandonment check now
"""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.orchestrator.abandonment import AbandonmentWatcher
from app.repository.postgres import PostgresRepository


class AddItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    product_id: str
    qty: int = Field(default=1, ge=1, le=100)


def _uuid(value: str, what: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(422, f"{what} is not a valid id: {value}") from None


def create_cart_router(store: PostgresRepository, watcher: AbandonmentWatcher) -> APIRouter:
    router = APIRouter(prefix="/carts", tags=["carts"])

    @router.post("/items")
    def add_item(req: AddItem) -> dict[str, Any]:
        try:
            return store.add_to_cart(
                _uuid(req.customer_id, "customer_id"), _uuid(req.product_id, "product_id"), req.qty
            )
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from None

    @router.get("")
    def list_carts(limit: int = 50) -> list[dict[str, Any]]:
        return store.list_carts(max(1, min(limit, 200)))

    @router.post("/check-abandoned")
    def check_abandoned() -> dict[str, Any]:
        return {"processed": watcher.check_once()}

    @router.get("/{customer_id}")
    def get_cart(customer_id: str) -> dict[str, Any]:
        cart = store.get_cart(_uuid(customer_id, "customer_id"))
        if cart is None:
            raise HTTPException(404, "no cart for this customer")
        return cart

    @router.post("/{customer_id}/purchase")
    def purchase(customer_id: str) -> dict[str, int]:
        return {"closed": store.mark_cart_purchased(_uuid(customer_id, "customer_id"))}

    return router