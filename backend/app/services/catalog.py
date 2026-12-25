import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.errors import AppError
from app.models import Dish, Restaurant, User
from app.services.safety import KNOWN_ALLERGENS, dish_violations, normalize_allergens


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def travel_minutes(km: float) -> int:
    return math.ceil(km / settings.courier_speed_kmph * 60)


def user_distance_km(user: User, restaurant: Restaurant) -> float:
    return distance_km(user.lat, user.lng, restaurant.lat, restaurant.lng)


def eta_minutes(prep_minutes: int, km: float) -> int:
    """Delivery ETA = preparation time + distance-based travel time."""
    return prep_minutes + travel_minutes(km)


def dish_view(dish: Dish, user: User, km: float) -> dict:
    problems = dish_violations(user.diet, user.allergens, dish)
    return {
        "id": dish.id, "restaurant_id": dish.restaurant_id, "name": dish.name,
        "veg_type": dish.veg_type, "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level,
        "allergens": dish.allergens, "price_paise": dish.price_paise, "prep_minutes": dish.prep_minutes,
        "eta_minutes": eta_minutes(dish.prep_minutes, km), "rating": dish.rating,
        "is_available": dish.is_available, "safe_for_user": not problems, "violations": problems,
    }


def restaurant_view(r: Restaurant, km: float, eta: int | None = None, matches: int | None = None) -> dict:
    # description is deliberately not exposed: it is untrusted free text.
    return {
        "id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": r.rating,
        "price_band": r.price_band, "is_open": r.is_open, "open_hours": r.open_hours,
        "distance_km": round(km, 1), "eta_minutes": eta, "matching_dishes": matches,
    }


def get_restaurant(session: Session, restaurant_id: str) -> Restaurant:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise AppError("RESTAURANT_NOT_FOUND", "No such restaurant.", 404)
    return restaurant


def get_dish(session: Session, dish_id: str) -> Dish:
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise AppError("DISH_NOT_FOUND", "No such dish.", 404)
    return dish


def _dish_matches(d: Dish, user: User, km: float, *, safe_only, veg_only, max_price_paise, min_price_paise,
                  max_eta, min_spice, max_spice, available_only, exclude_allergens, q) -> bool:
    if available_only and not d.is_available:
        return False
    if safe_only and dish_violations(user.diet, user.allergens, d):
        return False
    if veg_only and d.veg_type != "veg":
        return False
    if exclude_allergens and (d.allergens is None or set(exclude_allergens) & set(d.allergens)):
        return False
    if max_price_paise is not None and d.price_paise > max_price_paise:
        return False
    if min_price_paise is not None and d.price_paise < min_price_paise:
        return False
    if max_eta is not None and eta_minutes(d.prep_minutes, km) > max_eta:
        return False
    if min_spice is not None and d.spice_level < min_spice:
        return False
    if max_spice is not None and d.spice_level > max_spice:
        return False
    return q is None or q.lower() in d.name.lower()


def search_restaurants(
    session: Session, user: User, *, q: str | None = None, cuisine: str | None = None, city: str | None = None,
    veg_only: bool = False, max_price_paise: int | None = None, min_rating: float | None = None,
    max_eta: int | None = None, open_only: bool = True, dish: str | None = None, limit: int = 20, offset: int = 0,
) -> dict:
    """Restaurants in the user's city that have at least one dish passing every filter.

    Dish-level filters (price, ETA, veg, `dish`) and the user's diet/allergen profile decide which
    restaurants qualify, so a restaurant never shows up only because of dishes the user cannot eat.
    """
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.city == (city or user.city))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if q:
        stmt = stmt.where(Restaurant.name.icontains(q.strip(), autoescape=True))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    found = []
    for r in session.scalars(stmt):
        km = user_distance_km(user, r)
        good = [
            d for d in r.dishes
            if _dish_matches(d, user, km, safe_only=True, veg_only=veg_only, max_price_paise=max_price_paise,
                             min_price_paise=None, max_eta=max_eta, min_spice=None, max_spice=None,
                             available_only=True, exclude_allergens=None, q=dish)
        ]
        if good:
            found.append(restaurant_view(r, km, eta_minutes(min(d.prep_minutes for d in good), km), len(good)))
    found.sort(key=lambda r: (-r["rating"], r["eta_minutes"], r["id"]))
    return {"items": found[offset:offset + limit], "total": len(found), "limit": limit, "offset": offset}


def menu(session: Session, user: User, restaurant_id: str, *, safe_only: bool = False) -> dict:
    r = get_restaurant(session, restaurant_id)
    km = user_distance_km(user, r)
    dishes = session.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id)).all()
    views = [dish_view(d, user, km) for d in dishes]
    if safe_only:
        views = [v for v in views if v["safe_for_user"]]
    return {"restaurant": restaurant_view(r, km), "dishes": views}


def search_dishes(
    session: Session, user: User, *, restaurant_id: str | None = None, q: str | None = None, safe_only: bool = True,
    veg_only: bool = False, max_price_paise: int | None = None, min_price_paise: int | None = None,
    max_eta: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
    exclude_allergens: list[str] | None = None, available_only: bool = True, limit: int = 20, offset: int = 0,
) -> dict:
    if exclude_allergens:
        exclude_allergens, unknown = normalize_allergens(exclude_allergens)
        if unknown:
            raise AppError(
                "ALLERGEN_CLARIFICATION_REQUIRED", "Please specify which allergens should be excluded.", 422,
                {"unrecognised": unknown, "supported": sorted(KNOWN_ALLERGENS)},
            )
    stmt = select(Dish).join(Restaurant).options(selectinload(Dish.restaurant))
    stmt = stmt.where(Dish.restaurant_id == restaurant_id) if restaurant_id else stmt.where(Restaurant.city == user.city)
    out = []
    for d in session.scalars(stmt.order_by(Dish.id)):
        km = user_distance_km(user, d.restaurant)
        if _dish_matches(d, user, km, safe_only=safe_only, veg_only=veg_only, max_price_paise=max_price_paise,
                         min_price_paise=min_price_paise, max_eta=max_eta, min_spice=min_spice, max_spice=max_spice,
                         available_only=available_only, exclude_allergens=exclude_allergens, q=q):
            out.append(dish_view(d, user, km))
    out.sort(key=lambda v: (-v["rating"], v["price_paise"], v["id"]))
    return {"items": out[offset:offset + limit], "total": len(out), "limit": limit, "offset": offset}
