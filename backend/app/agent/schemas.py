from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Intent = Literal[
    "discover", "order", "select", "set_quantity", "remove_item", "swap_item", "view_cart", "clear_cart",
    "preview", "inspect", "unsupported", "decline", "cancel_order", "order_status", "help", "unclear",
]  # there is deliberately no "confirm": consent is decided by code from the user's own words (consent.py)


class Interpretation(BaseModel):
    """What the user asked for. Produced by an LLM or the rule-based reader, and validated either way."""

    model_config = ConfigDict(extra="ignore")

    intent: Intent
    fresh: bool = Field(default=False, description="A new request: drop earlier search constraints")
    query: str | None = Field(default=None, max_length=80)
    cuisine: str | None = Field(default=None, max_length=40)
    restaurant: str | None = Field(default=None, max_length=80)
    max_price: int | None = Field(default=None, ge=1, le=100_000, description="Rupees")
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta: int | None = Field(default=None, ge=1, le=240)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    veg_only: bool | None = None
    avoid_allergens: list[str] = Field(default_factory=list, max_length=10)
    option_index: int | None = Field(default=None, ge=1, le=50)
    quantity: int | None = Field(default=None, ge=1, le=50)
    item_text: str | None = Field(default=None, max_length=80)
    less_spicy: bool = False
    cheaper: bool = False
    clear: list[Literal["query", "cuisine", "restaurant", "max_price", "min_rating", "max_eta", "spice"]] = Field(
        default_factory=list, max_length=7, description="Search filters the user asked to drop. Allergen exclusions can never be cleared by chat.")
    unsupported: Literal["nutrition", "vegan"] | None = Field(default=None, description="Asked for something the data does not have")

    @field_validator("query", "cuisine", "restaurant", "item_text", mode="before")
    @classmethod
    def _text(cls, v):
        # models often answer {"query": ["dosa"]}; a list of short strings is the same words, anything else stays invalid
        if isinstance(v, list) and v and all(isinstance(x, str) for x in v) and len(v) <= 5:
            return " ".join(v)
        return v

    @field_validator("clear", mode="before")
    @classmethod
    def _clear(cls, v):
        allowed = {"query", "cuisine", "restaurant", "max_price", "min_rating", "max_eta", "spice"}
        return [x for x in (v or []) if isinstance(x, str) and x in allowed][:7] if isinstance(v, list) else []

    @field_validator("avoid_allergens", mode="before")
    @classmethod
    def _strings(cls, v):
        return [str(x)[:30] for x in (v or []) if isinstance(x, (str, int))]


class Constraints(BaseModel):
    """Search constraints carried across turns. Money is integer paise."""

    query: str | None = None
    cuisine: str | None = None
    restaurant: str | None = None
    max_price_paise: int | None = None
    min_rating: float | None = None
    max_eta: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    veg_only: bool = False
    avoid_allergens: list[str] = Field(default_factory=list)  # canonical names, hard constraints
    quantity: int = 1

    def is_informative(self) -> bool:
        return any([self.query, self.cuisine, self.restaurant, self.max_price_paise, self.min_rating, self.max_eta,
                    self.min_spice is not None, self.max_spice is not None, self.veg_only, self.avoid_allergens])


class Option(BaseModel):
    n: int
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    price_paise: int
    dish_rating: float
    restaurant_rating: float
    spice_level: int
    veg_type: str | None
    allergens: list[str] | None
    eta_minutes: int
    score: float
    reason: str
    warnings: list[str] = Field(default_factory=list)


class Pending(BaseModel):
    """A preview waiting for the user's explicit yes."""

    confirmation_id: str
    total_paise: int
    expires_at: str
    cart_version: int
    requires_reconfirmation: bool
    stage: Literal["await_confirm", "await_reconfirm"] = "await_confirm"


class ToolTrace(BaseModel):
    tool: str
    ok: bool
    error_code: str | None = None
    ms: int = 0


class AgentRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]*$")
    message: str = Field(min_length=1, max_length=1000)


class AgentResponse(BaseModel):
    session_id: str
    request_id: str
    message: str
    intent: str
    recommendations: list[Option] = Field(default_factory=list)
    cart: dict | None = None
    order_preview: dict | None = None
    order: dict | None = None
    requires_confirmation: bool = False
    # Authoritative state of the waiting preview, read from the session at the end of the turn (not from prose).
    pending_confirmation: dict | None = None  # {"stage": "first"|"second", "total": rupees, "requires_second": bool}
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    tool_calls: list[ToolTrace] = Field(default_factory=list)
    interpreter: str = "rules"
