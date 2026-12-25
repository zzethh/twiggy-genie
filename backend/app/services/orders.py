import logging
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import AppError
from app.models import Cart, Confirmation, Dish, Order, OrderItem, Restaurant, User, utcnow
from app.services import pricing
from app.services.cart import ensure_orderable, lock_cart
from app.services.catalog import eta_minutes, user_distance_km

log = logging.getLogger("twiggy.orders")

STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED"}


def _validated_cart(session: Session, user: User, cart: Cart):
    """Re-check the cart against current catalogue state and price it. Raises if it cannot be ordered."""
    if not cart.items:
        raise AppError("EMPTY_CART", "Your cart is empty.", 409)
    rows = []
    for item in cart.items:
        dish = session.get(Dish, item.dish_id)
        restaurant = ensure_orderable(session, user, dish)
        rows.append((dish, item.quantity))
    priced = pricing.price_lines(rows)
    km = user_distance_km(user, restaurant)
    return restaurant, rows, priced, eta_minutes(max(d.prep_minutes for d, _ in rows), km)


def _reconfirm_reasons(user: User, total_paise: int) -> list[str]:
    reasons = []
    if total_paise > settings.high_value_threshold_paise:
        reasons.append("HIGH_VALUE")
    if user.default_budget_paise is not None and total_paise > user.default_budget_paise:
        reasons.append("OVER_BUDGET")
    return reasons


def preview(session: Session, user: User) -> dict:
    cart = lock_cart(session, user)
    restaurant, rows, priced, eta = _validated_cart(session, user, cart)
    now = utcnow()
    # Only the newest preview of a cart is usable.
    session.execute(
        update(Confirmation)
        .where(Confirmation.cart_id == cart.id, Confirmation.consumed_at.is_(None), Confirmation.invalidated_at.is_(None))
        .values(invalidated_at=now)
    )
    conf = Confirmation(
        id="cnf_" + secrets.token_urlsafe(24), user_id=user.id, cart_id=cart.id, cart_version=cart.version,
        restaurant_id=restaurant.id, snapshot={**priced, "eta_minutes": eta}, snapshot_hash=pricing.snapshot_hash(priced, restaurant.id),
        total_paise=priced["total_paise"], reconfirm_reasons=_reconfirm_reasons(user, priced["total_paise"]),
        expires_at=now + timedelta(seconds=settings.confirmation_ttl_seconds),
    )
    session.add(conf)
    session.commit()
    return {
        "confirmation_id": conf.id, "expires_at": conf.expires_at,
        "restaurant": {"id": restaurant.id, "name": restaurant.name},
        "items": priced["lines"], "subtotal_paise": priced["subtotal_paise"],
        "delivery_fee_paise": priced["delivery_fee_paise"], "total_paise": priced["total_paise"],
        "eta_minutes": eta, "cart_version": cart.version, "delivery_address": user.address_text,
        "requires_reconfirmation": bool(conf.reconfirm_reasons), "reconfirm_reasons": conf.reconfirm_reasons,
    }


def _order_view(order: Order) -> dict:
    return {
        "id": order.id, "status": order.status, "restaurant": {"id": order.restaurant_id, "name": order.restaurant_name},
        "items": [
            {"dish_id": i.dish_id, "name": i.name, "quantity": i.quantity,
             "unit_price_paise": i.unit_price_paise, "line_total_paise": i.line_total_paise}
            for i in order.items
        ],
        "subtotal_paise": order.subtotal_paise, "delivery_fee_paise": order.delivery_fee_paise,
        "total_paise": order.total_paise, "eta_minutes": order.eta_minutes, "delivery_address": order.delivery_address,
        "created_at": order.created_at, "status_updated_at": order.status_updated_at,
    }


def _existing_order_for(session: Session, conf: Confirmation, idempotency_key: str | None, user: User) -> Order | None:
    order = session.scalar(select(Order).where(Order.confirmation_id == conf.id))
    if order and idempotency_key and order.idempotency_key == idempotency_key and order.user_id == user.id:
        return order
    return None


def place(session: Session, user: User, confirmation_id: str, *, idempotency_key: str | None = None,
          reconfirm_total_paise: int | None = None) -> dict:
    # Lock order is always cart, then confirmation (same as preview), so the two cannot deadlock.
    # A concurrent request for the same confirmation waits on these locks, then sees consumed_at set.
    cart = lock_cart(session, user)
    conf = session.scalar(select(Confirmation).where(Confirmation.id == confirmation_id).with_for_update())
    if conf is None or conf.user_id != user.id:  # same answer for "missing" and "someone else's"
        raise AppError("CONFIRMATION_NOT_FOUND", "No such confirmation. Call preview_order first.", 404)

    if conf.consumed_at is not None:
        replay = _existing_order_for(session, conf, idempotency_key, user)
        if replay:
            return {**_order_view(replay), "idempotent_replay": True}
        raise AppError("CONFIRMATION_ALREADY_USED", "This confirmation was already used to place an order.", 409)
    if conf.invalidated_at is not None:
        raise AppError("STALE_PREVIEW", "A newer preview replaced this one. Generate a new order preview.", 409)
    if conf.expires_at <= utcnow():
        raise AppError("CONFIRMATION_EXPIRED", "The confirmation expired. Generate a new order preview.", 410)

    if cart.id != conf.cart_id or cart.version != conf.cart_version:
        raise AppError("STALE_PREVIEW", "The cart has changed. Generate a new order preview.", 409)
    restaurant, rows, priced, eta = _validated_cart(session, user, cart)
    if pricing.snapshot_hash(priced, restaurant.id) != conf.snapshot_hash:
        raise AppError("PRICE_CHANGED", "Prices changed since the preview. Generate a new order preview.", 409)

    if idempotency_key and session.scalar(
        select(Order.id).where(Order.user_id == user.id, Order.idempotency_key == idempotency_key)
    ):
        raise AppError("IDEMPOTENCY_KEY_REUSED", "That Idempotency-Key was already used for a different order.", 409)

    if conf.reconfirm_reasons:
        if conf.reconfirm_requested_at is None:
            # First attempt only records that a second confirmation is needed; it can never place the order.
            conf.reconfirm_requested_at = utcnow()
            session.commit()
            raise _reconfirm_error(conf)
        if reconfirm_total_paise != conf.total_paise:
            raise _reconfirm_error(conf)

    order = Order(
        id="ORD-" + secrets.token_hex(4).upper(), user_id=user.id, restaurant_id=restaurant.id,
        restaurant_name=restaurant.name, confirmation_id=conf.id, idempotency_key=idempotency_key,
        subtotal_paise=priced["subtotal_paise"], delivery_fee_paise=priced["delivery_fee_paise"],
        total_paise=priced["total_paise"], eta_minutes=eta, delivery_address=user.address_text,
        items=[OrderItem(dish_id=l["dish_id"], name=l["name"], quantity=l["quantity"],
                         unit_price_paise=l["unit_price_paise"], line_total_paise=l["line_total_paise"])
               for l in priced["lines"]],
    )
    conf.consumed_at = utcnow()
    session.add(order)
    cart.items.clear()
    cart.restaurant_id = None
    cart.version += 1
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        log.warning("duplicate order blocked by constraint for %s", confirmation_id)
        raise AppError("CONFIRMATION_ALREADY_USED", "This confirmation was already used to place an order.", 409)
    return {**_order_view(order), "idempotent_replay": False}


def _reconfirm_error(conf: Confirmation) -> AppError:
    return AppError(
        "RECONFIRMATION_REQUIRED",
        "This order needs a second explicit confirmation from the user. Show them the total, and if they agree, "
        "call place_order again with the same confirmation_id and reconfirm_total_paise equal to the total.",
        409, {"reasons": conf.reconfirm_reasons, "total_paise": conf.total_paise},
    )


def _advance(order: Order) -> None:
    """Order simulator: status is a pure function of elapsed time since placement."""
    if order.status == "CANCELLED" or order.status == "DELIVERED":
        return
    elapsed = (utcnow() - order.created_at).total_seconds()
    target = STATUSES[min(int(elapsed // settings.order_step_seconds), len(STATUSES) - 1)]
    if STATUSES.index(target) > STATUSES.index(order.status):
        order.status = target
        order.status_updated_at = utcnow()


def _locked_order(session: Session, user: User, order_id: str) -> Order:
    order = session.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id).with_for_update())
    if order is None:
        raise AppError("ORDER_NOT_FOUND", "No such order.", 404)
    return order


def get_order(session: Session, user: User, order_id: str) -> dict:
    order = _locked_order(session, user, order_id)
    _advance(order)
    session.commit()
    return _order_view(order)


def list_orders(session: Session, user: User, limit: int = 20, offset: int = 0) -> dict:
    orders = session.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()).limit(limit).offset(offset)
    ).all()
    for order in orders:
        _advance(order)
    session.commit()
    return {"items": [_order_view(o) for o in orders], "limit": limit, "offset": offset}


def cancel_order(session: Session, user: User, order_id: str) -> dict:
    order = _locked_order(session, user, order_id)
    _advance(order)
    if order.status == "CANCELLED":
        raise AppError("ORDER_ALREADY_CANCELLED", "This order is already cancelled.", 409)
    if order.status not in CANCELLABLE:
        session.commit()
        raise AppError("ORDER_NOT_CANCELLABLE", f"An order that is {order.status} can no longer be cancelled.", 409,
                       {"status": order.status})
    order.status = "CANCELLED"
    order.status_updated_at = utcnow()
    session.commit()
    return _order_view(order)
