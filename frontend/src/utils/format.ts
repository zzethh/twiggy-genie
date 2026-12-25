const whole = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 0 });
const exact = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Integer paise (REST API) to "₹286" or "₹249.50": never "₹249.5". Display only: totals always come from the backend. */
export function formatPrice(paise: number): string {
  return paise % 100 === 0 ? whole.format(paise / 100) : exact.format(paise / 100);
}

/** Rupees as a number (agent/MCP payloads) to the same format. */
export function formatRupees(rupees: number): string {
  return formatPrice(Math.round(rupees * 100));
}

export const ALLERGEN_LABEL: Record<string, string> = { tree_nut: "tree nuts", dairy: "dairy", gluten: "gluten", soy: "soy", peanut: "peanuts", egg: "egg", shellfish: "shellfish" };
export const allergenLabel = (a: string) => ALLERGEN_LABEL[a] ?? a.replace(/_/g, " ");

export const TOOL_LABEL: Record<string, string> = {
  search_restaurants: "Searched restaurants", get_menu: "Read a menu", add_to_cart: "Updated the cart", view_cart: "Looked at the cart",
  preview_order: "Prepared the order preview", place_order: "Placed the order", track_order: "Checked order status", cancel_order: "Cancelled an order",
};

export const STATUS_LABEL: Record<string, string> = {
  PLACED: "Order placed", ACCEPTED: "Accepted by the restaurant", PREPARING: "Being prepared", OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered", CANCELLED: "Cancelled",
};
export const statusLabel = (s: string) => STATUS_LABEL[s] ?? "Status unknown";
export const isFinalStatus = (s: string) => s === "DELIVERED" || s === "CANCELLED";
