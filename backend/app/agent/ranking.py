"""Deterministic filtering and ranking of real menu data. Filters are hard rules; the score only orders what survived."""
from app.agent.interpret import stem
from app.agent.schemas import Constraints, Option

WEIGHTS = {"match": 0.30, "dish_rating": 0.20, "restaurant_rating": 0.15, "price": 0.20, "eta": 0.15}
SPICE = ["not spicy", "very mild", "mild", "medium", "hot", "very hot"]


def _norm(value: float, low: float, high: float, invert: bool = False) -> float:
    if high <= low:
        return 0.5
    x = min(1.0, max(0.0, (value - low) / (high - low)))
    return 1 - x if invert else x


def _matches_query(name: str, query: str | None) -> bool:
    if not query:
        return True
    have = {stem(w) for w in name.lower().replace("(", " ").replace(")", " ").split()}
    return all(stem(w) in have for w in query.lower().split())


def build_options(menus: list[dict], c: Constraints, limit: int = 5) -> tuple[list[Option], dict]:
    """menus: MenuResult payloads from get_menu. Returns (ranked options, counts of what was excluded and why)."""
    excluded = {"allergen_unverified": 0, "allergen_present": 0, "other": 0}
    rows = []
    for menu in menus:
        r = menu["restaurant"]
        if not r["is_open"] or (c.min_rating is not None and r["rating"] < c.min_rating):
            continue
        for d in menu["dishes"]:
            price = round(d["price"] * 100)
            if not d["is_available"] or not d["safe_for_user"]:
                excluded["other"] += 1
                continue
            if c.veg_only and d["veg_type"] != "veg":
                excluded["other"] += 1
                continue
            if c.avoid_allergens:
                if d["allergens"] is None:
                    excluded["allergen_unverified"] += 1  # unknown is never treated as safe
                    continue
                if set(c.avoid_allergens) & {a.lower() for a in d["allergens"]}:
                    excluded["allergen_present"] += 1
                    continue
            if (c.max_price_paise is not None and price * c.quantity > c.max_price_paise) or \
               (c.max_eta is not None and d["eta_minutes"] > c.max_eta) or \
               (c.min_spice is not None and d["spice_level"] < c.min_spice) or \
               (c.max_spice is not None and d["spice_level"] > c.max_spice) or \
               not _matches_query(d["name"], c.query):
                excluded["other"] += 1
                continue
            rows.append((r, d, price))

    if not rows:
        return [], excluded
    prices, etas = [p for *_, p in rows], [d["eta_minutes"] for _, d, _ in rows]
    best: dict[tuple, tuple] = {}
    for r, d, price in rows:
        match = 1.0 if c.query else 0.5
        if c.min_spice is not None:
            match = _norm(d["spice_level"], c.min_spice, 5)
        elif c.max_spice is not None:
            match = _norm(d["spice_level"], 0, c.max_spice, invert=True)
        score = (WEIGHTS["match"] * match + WEIGHTS["dish_rating"] * d["rating"] / 5 +
                 WEIGHTS["restaurant_rating"] * r["rating"] / 5 +
                 WEIGHTS["price"] * _norm(price, min(prices), max(prices), invert=True) +
                 WEIGHTS["eta"] * _norm(d["eta_minutes"], min(etas), max(etas), invert=True))
        key = (r["id"], d["name"].lower())  # same-name variants: keep the best one
        if key not in best or (score, -price, d["id"]) > (best[key][0], -best[key][3], best[key][1]["id"]):
            best[key] = (score, d, r, price)
    ranked = sorted(best.values(), key=lambda t: (-round(t[0], 6), t[3], t[1]["id"]))[:limit]
    options = []
    for n, (score, d, r, price) in enumerate(ranked, 1):
        options.append(Option(
            n=n, dish_id=d["id"], dish_name=d["name"], restaurant_id=r["id"], restaurant_name=r["name"], price_paise=price,
            dish_rating=d["rating"], restaurant_rating=r["rating"], spice_level=d["spice_level"], veg_type=d["veg_type"],
            allergens=d["allergens"], eta_minutes=d["eta_minutes"], score=round(score, 4),
            reason=f"rated {d['rating']}, {SPICE[d['spice_level']]}, about {d['eta_minutes']} min",
            warnings=[] if d["allergens"] is not None else ["Allergen information is not available for this dish."]))
    return options, excluded
