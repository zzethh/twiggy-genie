"""Typed tool outputs. Money is in rupees (the unit users speak); the backend works in paise."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


def inr(paise: int) -> float:
    return round(paise / 100, 2)


class Safety(BaseModel):
    """What the results were (and were not) checked against."""

    diet: str
    allergens_checked: list[str] = Field(description="Allergens every result was filtered against")
    unverified_allergens: list[str] = Field(
        description="Allergens the user listed that no dish has data for. Results are NOT verified against these.")
    status: Literal["checked", "unverified_allergens"]
    warning: str | None = None


class Violation(BaseModel):
    code: str
    detail: str


class RestaurantSummary(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    distance_km: float
    eta_minutes: int | None = Field(description="Fastest matching dish: prep time + travel")
    matching_dishes: int | None


class SearchRestaurantsResult(BaseModel):
    restaurants: list[RestaurantSummary]
    total: int
    safety: Safety


class DishItem(BaseModel):
    id: str = Field(description="Stable dish id. Dish names are NOT unique; always use the id.")
    name: str
    veg_type: str | None
    jain_friendly: bool | None
    spice_level: int = Field(description="0 (mild) to 5 (very hot)")
    allergens: list[str] | None = Field(description="null means unknown, never 'none'")
    price: float = Field(description="Rupees")
    prep_minutes: int
    eta_minutes: int
    rating: float
    is_available: bool
    safe_for_user: bool
    violations: list[Violation]


class MenuResult(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[DishItem]
    hidden_unsafe_count: int = Field(description="Dishes left out because they conflict with the user's diet or allergens")
    safety: Safety


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float
    is_available: bool
    safe_for_user: bool


class RestaurantRef(BaseModel):
    id: str
    name: str


class CartResult(BaseModel):
    is_empty: bool
    restaurant: RestaurantRef | None
    items: list[CartLine]
    subtotal: float
    total: float
    eta_minutes: int | None
    cart_version: int


class PreviewLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float


class PreviewResult(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order only after the user explicitly agrees")
    expires_at: datetime
    restaurant: RestaurantRef
    items: list[PreviewLine]
    subtotal: float
    delivery_fee: float
    total: float
    eta_minutes: int
    delivery_address: str
    cart_version: int
    requires_reconfirmation: bool
    reconfirm_reasons: list[str]
    safety: Safety
    next_step: str


class OrderResult(BaseModel):
    order_id: str
    status: str
    restaurant: RestaurantRef
    items: list[PreviewLine]
    subtotal: float
    delivery_fee: float
    total: float
    eta_minutes: int
    delivery_address: str
    created_at: datetime
    status_updated_at: datetime
    idempotent_replay: bool | None = None


class TrackResult(BaseModel):
    order: OrderResult | None = Field(description="Set when order_id was given")
    recent_orders: list[OrderResult] = Field(description="Set when order_id was omitted, newest first")
