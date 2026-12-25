"""Deterministic diet and allergen rules. The only place that decides whether a dish is safe for a user."""

DIET_ALIASES = {
    "veg": "veg", "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian", "egg": "eggetarian",
    "nonveg": "nonveg", "non-veg": "nonveg", "non_veg": "nonveg", "nonvegetarian": "nonveg", "non-vegetarian": "nonveg",
}
DIETS = ("veg", "jain", "eggetarian", "nonveg")

# Dish `veg_type` values each diet may eat. Jain additionally requires jain_friendly.
DIET_ALLOWED_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}

# Vocabulary used by the dataset.
KNOWN_ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}

# Broad or alternative spellings. A broad term expands to every allergen it could mean (fail closed).
ALLERGEN_ALIASES = {
    "peanuts": {"peanut"}, "groundnut": {"peanut"}, "groundnuts": {"peanut"},
    "nut": {"peanut", "tree_nut"}, "nuts": {"peanut", "tree_nut"},
    "tree_nuts": {"tree_nut"}, "treenut": {"tree_nut"}, "treenuts": {"tree_nut"},
    "milk": {"dairy"}, "lactose": {"dairy"}, "dairy_products": {"dairy"},
    "wheat": {"gluten"},
    "eggs": {"egg"},
    "soya": {"soy"}, "soybean": {"soy"}, "soybeans": {"soy"},
    "prawn": {"shellfish"}, "prawns": {"shellfish"}, "shrimp": {"shellfish"}, "crustaceans": {"shellfish"},
}


def normalize_diet(raw: str) -> str | None:
    return DIET_ALIASES.get(raw.strip().lower())


def _slug(raw: str) -> str:
    return raw.strip().lower().replace("-", "_").replace(" ", "_")


def normalize_allergens(raw: list[str]) -> tuple[list[str], list[str]]:
    """Return (canonical allergens, unverifiable terms).

    Unverifiable terms are kept on the profile but no dish carries data for them, so the
    API reports them instead of pretending dishes were checked against them.
    """
    canonical: set[str] = set()
    unverifiable: set[str] = set()
    for item in raw:
        key = _slug(item)
        if not key:
            continue
        if key in KNOWN_ALLERGENS:
            canonical.add(key)
        elif key in ALLERGEN_ALIASES:
            canonical |= ALLERGEN_ALIASES[key]
        else:
            unverifiable.add(key)
    return sorted(canonical), sorted(unverifiable)


def dish_violations(diet: str, allergens: list[str], dish) -> list[dict]:
    """Reasons this dish must not be served to this user. Empty list means safe.

    Missing metadata is never treated as safe.
    """
    problems: list[dict] = []

    if dish.veg_type is None:
        problems.append({"code": "DIET_UNKNOWN", "detail": "Dish diet type is missing."})
    elif dish.veg_type not in DIET_ALLOWED_TYPES.get(diet, set()):
        problems.append({"code": "DIET_VIOLATION", "detail": f"{dish.veg_type} dish does not fit a {diet} diet."})
    elif diet == "jain" and dish.jain_friendly is not True:
        problems.append({"code": "DIET_VIOLATION", "detail": "Dish is not Jain-friendly."})

    if allergens:
        if dish.allergens is None:
            problems.append({"code": "ALLERGEN_UNKNOWN", "detail": "Allergen information is missing for this dish."})
        else:
            present = sorted(set(allergens) & {a.lower() for a in dish.allergens})
            for allergen in present:
                problems.append({"code": "ALLERGEN_PRESENT", "detail": f"Contains {allergen}."})
    return problems
