import math

from sqlalchemy import select

from app.models import Dish, Restaurant


def new_user(client, diet="nonveg", allergens=None, city="Bengaluru", budget=None) -> dict:
    """Fresh eval user; returns auth headers."""
    body = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        body["budget"] = budget
    res = client.post("/api/eval/token", json=body)
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def pick_dish(db, *, city="Bengaluru", restaurant_id=None, veg_type=None, jain=None, has_allergen=None,
              lacks_allergens=(), max_price_paise=None, min_price_paise=None, skip=0) -> Dish:
    """First dish (by id) in an OPEN restaurant matching the traits; fails loudly if none exist."""
    stmt = select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True)).order_by(Dish.id)
    stmt = stmt.where(Dish.restaurant_id == restaurant_id) if restaurant_id else stmt.where(Restaurant.city == city)
    found = []
    for d in db.scalars(stmt):
        if veg_type and d.veg_type != veg_type:
            continue
        if jain is not None and d.jain_friendly != jain:
            continue
        if has_allergen and has_allergen not in d.allergens:
            continue
        if any(a in d.allergens for a in lacks_allergens):
            continue
        if max_price_paise and d.price_paise > max_price_paise:
            continue
        if min_price_paise and d.price_paise < min_price_paise:
            continue
        found.append(d)
        if len(found) > skip:
            return found[skip]
    raise AssertionError("no dish with those traits in the dataset")


def closed_restaurant_dish(db) -> Dish:
    return db.scalars(select(Dish).join(Restaurant).where(Restaurant.is_open.is_(False)).order_by(Dish.id)).first()


def haversine_km(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def add_to_cart(client, headers, dish_id, quantity=1):
    return client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": quantity}, headers=headers)
