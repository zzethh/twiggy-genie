import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import type { AgentResponse, Option } from "../types";

export function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return { client, ...render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>) };
}

export const option = (n: number, over: Partial<Option> = {}): Option => ({
  n, dish_id: `D000${n}`, dish_name: `Dish ${n}`, restaurant_id: "R001", restaurant_name: "Chaat Hub 1", price_paise: 28600, dish_rating: 4.2,
  restaurant_rating: 4.7, spice_level: 2, veg_type: "veg", allergens: [], eta_minutes: 30, score: 0.7, reason: "rated 4.2, mild, about 30 min", warnings: [], ...over,
});

export const reply = (over: Partial<AgentResponse> = {}): AgentResponse => ({
  session_id: "s1", request_id: "r1", message: "Hello", intent: "help", recommendations: [], cart: null, order_preview: null, order: null,
  requires_confirmation: false, pending_confirmation: null, warnings: [], next_actions: [], tool_calls: [], interpreter: "rules", ...over,
});

export const preview = (over = {}) => ({
  confirmation_id: "cnf_1", restaurant: { id: "R001", name: "Chaat Hub 1" }, items: [{ dish_id: "D0001", name: "Mysore Masala Dosa", quantity: 2, unit_price: 343, line_total: 686 }],
  subtotal: 686, delivery_fee: 0, total: 686, eta_minutes: 37, delivery_address: "Bengaluru (city centre)", requires_reconfirmation: false, reconfirm_reasons: [],
  expires_at: "2099-01-01T00:00:00Z", ...over,
});
