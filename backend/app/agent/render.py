"""Wording for everything that matters is fixed text filled with backend facts, so it cannot be talked into saying anything else."""
from app.agent.schemas import Constraints, Option

HELP = ("I can find food that fits your diet and allergies, build your cart and place the order. Try: "
        "\"spicy vegetarian dinner under 300 that arrives in 30 minutes\", \"add the second one\", \"make it two\", "
        "\"swap the paneer for something less spicy\". I always show you the order first and only place it after you say yes.")

UNSUPPORTED = {
    "nutrition": ("I don't have nutrition information (calories, protein, carbs or fat) for any dish, so I can't rank or filter by it, "
                  "and I won't guess numbers. I can filter by price, delivery time, spice level, rating, diet and allergens instead."),
    "vegan": ("The menu data has vegetarian, egg and Jain labels but no vegan label, so I can't promise that a dish is vegan. I can show "
              "vegetarian dishes without dairy and egg, the animal-derived allergens we have data for. Say “vegetarian, no dairy, no egg” and I'll apply that."),
}

ERRORS = {
    "RESTAURANT_CLOSED": "That restaurant is closed right now, so it can't take orders.",
    "DISH_UNAVAILABLE": "That dish isn't available right now.",
    "DISH_NOT_SAFE": "That dish doesn't fit your diet or allergies, so I haven't added it.",
    "DISH_NOT_FOUND": "I couldn't find that dish.",
    "RESTAURANT_NOT_FOUND": "I couldn't find that restaurant.",
    "EMPTY_CART": "Your cart is empty.",
    "ITEM_NOT_IN_CART": "That item isn't in your cart.",
    "INVALID_QUANTITY": "That quantity isn't allowed (1 to 50 per dish).",
    "ORDER_NOT_FOUND": "I couldn't find that order.",
    "ORDER_NOT_CANCELLABLE": "That order can't be cancelled any more because the kitchen has started on it.",
    "ORDER_ALREADY_CANCELLED": "That order was already cancelled.",
    "CONFIRMATION_NOT_FOUND": "That confirmation is no longer valid.",
    "MCP_UNAVAILABLE": "I can't reach the restaurant system right now. Nothing was changed; please try again in a moment.",
    "BACKEND_UNAVAILABLE": "The restaurant system is unavailable right now. Nothing was changed; please try again shortly.",
    "BACKEND_TIMEOUT": "The restaurant system is slow to respond. Nothing was changed; please try again shortly.",
    "AGENT_TOOL_TIMEOUT": "The restaurant system is slow to respond. Nothing was changed; please try again shortly.",
}


def money(paise: int) -> str:
    rupees, rest = divmod(paise, 100)
    return f"₹{rupees:,}" if rest == 0 else f"₹{rupees:,}.{rest:02d}"


def error_text(code: str | None, message: str = "") -> str:
    return ERRORS.get(code or "", "Sorry, that didn't work, and nothing was ordered.")


def option_lines(options: list[Option]) -> str:
    lines = []
    for o in options:
        extra = f" ({o.warnings[0]})" if o.warnings else ""
        lines.append(f"{o.n}. {o.dish_name} from {o.restaurant_name} — {money(o.price_paise)}, {o.reason}{extra}")
    return "\n".join(lines)


def constraint_summary(c: Constraints) -> str:
    parts = []
    if c.query:
        parts.append(f"“{c.query}”")
    if c.cuisine:
        parts.append(c.cuisine)
    if c.restaurant:
        parts.append(f"from {c.restaurant}")
    if c.max_price_paise:
        parts.append(f"under {money(c.max_price_paise)}" + (" in total" if c.quantity > 1 else ""))
    if c.max_eta:
        parts.append(f"within {c.max_eta} min")
    if c.min_spice:
        parts.append("spicy")
    if c.max_spice is not None:
        parts.append("mild")
    if c.veg_only:
        parts.append("vegetarian")
    if c.avoid_allergens:
        parts.append("no " + "/".join(a.replace("_", " ") for a in c.avoid_allergens))
    if c.min_rating:
        parts.append(f"rated {c.min_rating:g}+")
    return ", ".join(parts)


def cart_lines(cart: dict) -> str:
    return "\n".join(f"• {i['quantity']} × {i['name']} — ₹{i['line_total']:g}" for i in cart["items"])


def preview_text(p: dict, total_paise: int) -> str:
    lines = "\n".join(f"• {i['quantity']} × {i['name']} — ₹{i['line_total']:g}" for i in p["items"])
    text = (f"Here is your order from {p['restaurant']['name']}:\n{lines}\nTotal {money(total_paise)}, delivered to "
            f"{p['delivery_address']} in about {p['eta_minutes']} min.\n")
    if p["requires_reconfirmation"]:
        why = {"HIGH_VALUE": "it is above ₹2,000", "OVER_BUDGET": "it is above your budget"}
        reasons = " and ".join(why.get(r, r) for r in p["reconfirm_reasons"])
        text += f"Because {reasons}, I will ask you to confirm a second time before placing it.\n"
    return text + "Reply “yes” to place this order, or tell me what to change. Nothing is ordered until you say yes."


def reconfirm_text(total_paise: int, reasons: list[str]) -> str:
    why = {"HIGH_VALUE": "above ₹2,000", "OVER_BUDGET": "above your budget"}
    return (f"This order is {money(total_paise)}, which is {' and '.join(why.get(r, r) for r in reasons)}. I haven't placed "
            f"it yet. To place exactly {money(total_paise)}, reply “yes” once more, or “no” to leave it.")


def order_text(o: dict) -> str:
    lines = "\n".join(f"• {i['quantity']} × {i['name']}" for i in o["items"])
    return (f"Your order {o['order_id']} is placed with {o['restaurant']['name']}.\n{lines}\nTotal ₹{o['total']:g}. Status: "
            f"{o['status']}, about {o['eta_minutes']} min. Ask me “where is my order” any time.")
