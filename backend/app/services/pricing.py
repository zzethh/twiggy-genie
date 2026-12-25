import hashlib
import json

from app.models import Dish


def price_lines(rows: list[tuple[Dish, int]]) -> dict:
    """Authoritative pricing from current catalogue prices. Used by both preview and placement.

    No taxes or delivery fee exist in the dataset or the brief, so the fee is 0 rather than invented.
    """
    lines = [
        {
            "dish_id": dish.id, "name": dish.name, "quantity": qty,
            "unit_price_paise": dish.price_paise, "line_total_paise": dish.price_paise * qty,
        }
        for dish, qty in rows
    ]
    subtotal = sum(line["line_total_paise"] for line in lines)
    delivery_fee = 0
    return {"lines": lines, "subtotal_paise": subtotal, "delivery_fee_paise": delivery_fee, "total_paise": subtotal + delivery_fee}


def snapshot_hash(priced: dict, restaurant_id: str) -> str:
    canonical = json.dumps({"restaurant": restaurant_id, "lines": priced["lines"], "total": priced["total_paise"]}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()
