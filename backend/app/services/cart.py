from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.services import pricing
from app.services.catalog import dish_view, eta_minutes, get_dish, user_distance_km
from app.services.safety import dish_violations

MAX_LINE_QUANTITY = 50


def lock_cart(session: Session, user: User) -> Cart:
    """The user's cart, created if absent, row-locked so cart edits and order placement serialise."""
    session.execute(insert(Cart).values(user_id=user.id, version=0).on_conflict_do_nothing(index_elements=["user_id"]))
    cart = session.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update())
    session.refresh(cart)
    return cart


def _check_quantity(quantity: int) -> None:
    if not 1 <= quantity <= MAX_LINE_QUANTITY:
        raise AppError("INVALID_QUANTITY", f"quantity must be between 1 and {MAX_LINE_QUANTITY}.", 422)


def ensure_orderable(session: Session, user: User, dish: Dish) -> Restaurant:
    """Rules every dish must pass to be in a cart or order. Re-run at preview and placement."""
    restaurant = session.get(Restaurant, dish.restaurant_id)
    if not restaurant.is_open:
        raise AppError("RESTAURANT_CLOSED", f"{restaurant.name} is closed and cannot take orders.", 409,
                       {"restaurant_id": restaurant.id})
    if not dish.is_available:
        raise AppError("DISH_UNAVAILABLE", f"{dish.name} is not available right now.", 409, {"dish_id": dish.id})
    problems = dish_violations(user.diet, user.allergens, dish)
    if problems:
        raise AppError("DISH_NOT_SAFE", f"{dish.name} conflicts with your diet or allergens.", 409,
                       {"dish_id": dish.id, "violations": problems})
    return restaurant


def _touch(cart: Cart) -> None:
    cart.version += 1


def add_item(session: Session, user: User, dish_id: str, quantity: int) -> Cart:
    _check_quantity(quantity)
    dish = get_dish(session, dish_id)
    cart = lock_cart(session, user)
    ensure_orderable(session, user, dish)
    if cart.items and cart.restaurant_id != dish.restaurant_id:
        raise AppError(
            "CART_RESTAURANT_MISMATCH",
            "Your cart has items from another restaurant. Clear the cart before ordering from a different one.",
            409, {"cart_restaurant_id": cart.restaurant_id, "dish_restaurant_id": dish.restaurant_id},
        )
    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing:
        _check_quantity(existing.quantity + quantity)
        existing.quantity += quantity
    else:
        cart.items.append(CartItem(dish_id=dish_id, quantity=quantity))
    cart.restaurant_id = dish.restaurant_id
    _touch(cart)
    session.commit()
    return cart


def set_quantity(session: Session, user: User, dish_id: str, quantity: int) -> Cart:
    _check_quantity(quantity)
    cart = lock_cart(session, user)
    item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if item is None:
        raise AppError("ITEM_NOT_IN_CART", "That dish is not in your cart.", 404)
    item.quantity = quantity
    _touch(cart)
    session.commit()
    return cart


def remove_item(session: Session, user: User, dish_id: str) -> Cart:
    cart = lock_cart(session, user)
    item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if item is None:
        raise AppError("ITEM_NOT_IN_CART", "That dish is not in your cart.", 404)
    cart.items.remove(item)
    if not cart.items:
        cart.restaurant_id = None
    _touch(cart)
    session.commit()
    return cart


def clear(session: Session, user: User) -> Cart:
    cart = lock_cart(session, user)
    cart.items.clear()
    cart.restaurant_id = None
    _touch(cart)
    session.commit()
    return cart


def cart_view(session: Session, user: User) -> dict:
    cart = session.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None or not cart.items:
        return {"restaurant": None, "items": [], "subtotal_paise": 0, "delivery_fee_paise": 0, "total_paise": 0,
                "eta_minutes": None, "cart_version": cart.version if cart else 0}
    restaurant = session.get(Restaurant, cart.restaurant_id)
    rows = [(session.get(Dish, i.dish_id), i.quantity) for i in cart.items]
    priced = pricing.price_lines(rows)
    km = user_distance_km(user, restaurant)
    items = []
    for line, (dish, _) in zip(priced["lines"], rows):
        view = dish_view(dish, user, km)
        items.append({**line, "is_available": dish.is_available, "safe_for_user": view["safe_for_user"],
                      "violations": view["violations"]})
    return {
        "restaurant": {"id": restaurant.id, "name": restaurant.name, "is_open": restaurant.is_open},
        "items": items, "subtotal_paise": priced["subtotal_paise"], "delivery_fee_paise": priced["delivery_fee_paise"],
        "total_paise": priced["total_paise"], "cart_version": cart.version,
        "eta_minutes": eta_minutes(max(d.prep_minutes for d, _ in rows), km),
    }
