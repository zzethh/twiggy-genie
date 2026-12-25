from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.schemas import DishOut, DishPage, MenuOut, RestaurantOut, RestaurantPage
from app.security.auth import current_user
from app.services import catalog

router = APIRouter(prefix="/api", tags=["catalog"])
RUPEE = 100


def _paise(rupees: int | None) -> int | None:
    return None if rupees is None else rupees * RUPEE


@router.get("/restaurants", response_model=RestaurantPage)
def search_restaurants(
    q: str | None = Query(None, max_length=100, description="Restaurant name contains"),
    cuisine: str | None = Query(None, max_length=60),
    city: str | None = Query(None, description="Defaults to your city"),
    dish: str | None = Query(None, max_length=100, description="Has a dish whose name contains"),
    veg_only: bool = False,
    max_price: int | None = Query(None, ge=1, description="Rupees; has a safe dish at or below this price"),
    min_rating: float | None = Query(None, ge=0, le=5),
    max_eta: int | None = Query(None, ge=1, description="Minutes; prep time + travel"),
    open_only: bool = True,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return catalog.search_restaurants(
        session, user, q=q, cuisine=cuisine, city=city, dish=dish, veg_only=veg_only, max_price_paise=_paise(max_price),
        min_rating=min_rating, max_eta=max_eta, open_only=open_only, limit=limit, offset=offset,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(restaurant_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    r = catalog.get_restaurant(session, restaurant_id)
    return catalog.restaurant_view(r, catalog.user_distance_km(user, r))


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str, safe_only: bool = False, user: User = Depends(current_user), session: Session = Depends(get_session),
):
    return catalog.menu(session, user, restaurant_id, safe_only=safe_only)


@router.get("/dishes", response_model=DishPage)
def search_dishes(
    restaurant_id: str | None = None,
    q: str | None = Query(None, max_length=100),
    safe_only: bool = Query(True, description="Hide dishes that conflict with your diet or allergens"),
    veg_only: bool = False,
    max_price: int | None = Query(None, ge=1, description="Rupees"),
    min_price: int | None = Query(None, ge=1, description="Rupees"),
    max_eta: int | None = Query(None, ge=1),
    min_spice: int | None = Query(None, ge=0, le=5),
    max_spice: int | None = Query(None, ge=0, le=5),
    exclude_allergen: list[str] = Query(default_factory=list, description="Extra allergens to exclude"),
    available_only: bool = True,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return catalog.search_dishes(
        session, user, restaurant_id=restaurant_id, q=q, safe_only=safe_only, veg_only=veg_only,
        max_price_paise=_paise(max_price), min_price_paise=_paise(min_price), max_eta=max_eta, min_spice=min_spice,
        max_spice=max_spice, exclude_allergens=exclude_allergen or None, available_only=available_only,
        limit=limit, offset=offset,
    )


@router.get("/dishes/{dish_id}", response_model=DishOut)
def get_dish(dish_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    dish = catalog.get_dish(session, dish_id)
    return catalog.dish_view(dish, user, catalog.user_distance_km(user, dish.restaurant))
