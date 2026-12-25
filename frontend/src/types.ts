// Shapes of the backend's responses. Money is integer paise in the REST API and rupees (a number) in agent/MCP payloads.
export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

export type Profile = {
  id: number; email: string; name: string; diet: Diet; allergens: string[]; unverified_allergens: string[];
  city: string; budget_paise: number | null; address_text: string;
};
export type Meta = { cities: string[]; cuisines: string[]; diets: Diet[]; allergens: string[]; eval_token_enabled: boolean };

export type Restaurant = {
  id: string; name: string; city: string; cuisine: string; rating: number; price_band: number; is_open: boolean;
  open_hours: string; distance_km: number; eta_minutes: number | null; matching_dishes: number | null;
};
export type Violation = { code: string; detail: string };
export type Dish = {
  id: string; restaurant_id: string; name: string; veg_type: "veg" | "egg" | "nonveg" | null; jain_friendly: boolean | null;
  spice_level: number; allergens: string[] | null; price_paise: number; prep_minutes: number; eta_minutes: number;
  rating: number; is_available: boolean; safe_for_user: boolean; violations: Violation[];
};
export type Menu = { restaurant: Restaurant; dishes: Dish[] };
export type Page<T> = { items: T[]; total: number; limit: number; offset: number };

export type CartLine = {
  dish_id: string; name: string; quantity: number; unit_price_paise: number; line_total_paise: number;
  is_available: boolean; safe_for_user: boolean; violations: Violation[];
};
export type Cart = {
  restaurant: { id: string; name: string; is_open: boolean } | null; items: CartLine[]; subtotal_paise: number;
  delivery_fee_paise: number; total_paise: number; eta_minutes: number | null; cart_version: number;
};
export type OrderLine = { dish_id: string; name: string; quantity: number; unit_price_paise: number; line_total_paise: number };
export type Order = {
  id: string; status: string; restaurant: { id: string; name: string }; items: OrderLine[]; subtotal_paise: number;
  delivery_fee_paise: number; total_paise: number; eta_minutes: number; delivery_address: string; created_at: string;
  status_updated_at: string;
};

// ---- agent ----
export type Option = {
  n: number; dish_id: string; dish_name: string; restaurant_id: string; restaurant_name: string; price_paise: number;
  dish_rating: number; restaurant_rating: number; spice_level: number; veg_type: string | null; allergens: string[] | null;
  eta_minutes: number; score: number; reason: string; warnings: string[];
};
export type ToolTrace = { tool: string; ok: boolean; error_code: string | null; ms: number };
export type AgentLine = { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number };
export type AgentCart = { is_empty: boolean; restaurant: { id: string; name: string } | null; items: AgentLine[]; total: number; cart_version: number };
export type AgentPreview = {
  confirmation_id: string; restaurant: { id: string; name: string }; items: AgentLine[]; subtotal: number; delivery_fee: number;
  total: number; eta_minutes: number; delivery_address: string; requires_reconfirmation: boolean; reconfirm_reasons: string[];
  expires_at: string;
};
export type AgentOrder = {
  order_id: string; status: string; restaurant: { id: string; name: string }; items: AgentLine[]; total: number; eta_minutes: number;
};
export type PendingConfirmation = { stage: "first" | "second"; total: number; requires_second: boolean };
export type AgentResponse = {
  session_id: string; request_id: string; message: string; intent: string; recommendations: Option[];
  cart: AgentCart | null; order_preview: AgentPreview | null; order: AgentOrder | null; requires_confirmation: boolean;
  pending_confirmation: PendingConfirmation | null; warnings: string[]; next_actions: string[]; tool_calls: ToolTrace[];
  interpreter: string;
};
