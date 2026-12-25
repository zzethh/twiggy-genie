from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


# ---- requests -------------------------------------------------------------------------------
class SignupIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(default="", max_length=120)
    diet: str = "nonveg"  # veg | jain | eggetarian | nonveg (aliases like "non-veg" accepted)
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str
    budget: int | None = Field(default=None, ge=1, le=1_000_000, description="Default budget in rupees")
    address_text: str = Field(default="", max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = Field(default=None, max_length=20)
    city: str | None = None
    budget: int | None = Field(default=None, ge=1, le=1_000_000)
    address_text: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class EvalTokenIn(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str
    budget: int | None = Field(default=None, ge=1, le=1_000_000)


class CartAddIn(BaseModel):
    dish_id: str = Field(max_length=20)
    quantity: int = 1


class CartQuantityIn(BaseModel):
    quantity: int


class PlaceOrderIn(BaseModel):
    confirmation_id: str = Field(max_length=64)
    reconfirm_total_paise: int | None = Field(default=None, description="Second-stage confirmation: the exact total")


# ---- responses ------------------------------------------------------------------------------
class TokenOut(BaseModel):
    token: str


class ProfileOut(BaseModel):
    id: int
    email: str
    name: str
    diet: str
    allergens: list[str]
    unverified_allergens: list[str]
    city: str
    budget_paise: int | None
    address_text: str
    lat: float
    lng: float


class Violation(BaseModel):
    code: str
    detail: str


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    distance_km: float
    eta_minutes: int | None
    matching_dishes: int | None


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str | None
    jain_friendly: bool | None
    spice_level: int
    allergens: list[str] | None
    price_paise: int
    prep_minutes: int
    eta_minutes: int
    rating: float
    is_available: bool
    safe_for_user: bool
    violations: list[Violation]


class RestaurantPage(BaseModel):
    items: list[RestaurantOut]
    total: int
    limit: int
    offset: int


class DishPage(BaseModel):
    items: list[DishOut]
    total: int
    limit: int
    offset: int


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int
    is_available: bool
    safe_for_user: bool
    violations: list[Violation]


class CartRestaurant(BaseModel):
    id: str
    name: str
    is_open: bool


class CartOut(BaseModel):
    restaurant: CartRestaurant | None
    items: list[CartLine]
    subtotal_paise: int
    delivery_fee_paise: int
    total_paise: int
    eta_minutes: int | None
    cart_version: int


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int


class RestaurantRef(BaseModel):
    id: str
    name: str


class PreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant: RestaurantRef
    items: list[OrderLine]
    subtotal_paise: int
    delivery_fee_paise: int
    total_paise: int
    eta_minutes: int
    cart_version: int
    delivery_address: str
    requires_reconfirmation: bool
    reconfirm_reasons: list[str]


class OrderOut(BaseModel):
    id: str
    status: str
    restaurant: RestaurantRef
    items: list[OrderLine]
    subtotal_paise: int
    delivery_fee_paise: int
    total_paise: int
    eta_minutes: int
    delivery_address: str
    created_at: datetime
    status_updated_at: datetime
    idempotent_replay: bool | None = None


class OrderPage(BaseModel):
    items: list[OrderOut]
    limit: int
    offset: int
