from types import SimpleNamespace

import pytest

from app.services.safety import dish_violations, normalize_allergens, normalize_diet

from helpers import add_to_cart, closed_restaurant_dish, new_user, pick_dish


def dish(veg_type="veg", jain=False, allergens=()):
    return SimpleNamespace(veg_type=veg_type, jain_friendly=jain, allergens=None if allergens is None else list(allergens))


def codes(diet, allergens, d):
    return [v["code"] for v in dish_violations(diet, allergens, d)]


@pytest.mark.parametrize("diet,veg_type,jain,ok", [
    ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", False, False),
    ("jain", "veg", True, True), ("jain", "veg", False, False), ("jain", "nonveg", False, False), ("jain", "egg", True, False),
    ("eggetarian", "veg", False, True), ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
    ("nonveg", "veg", False, True), ("nonveg", "egg", False, True), ("nonveg", "nonveg", False, True),
])
def test_diet_matrix(diet, veg_type, jain, ok):
    assert (codes(diet, [], dish(veg_type, jain)) == []) is ok


def test_allergen_matching_and_multiple_allergens():
    assert codes("nonveg", ["peanut"], dish("veg", allergens=["peanut", "dairy"])) == ["ALLERGEN_PRESENT"]
    assert codes("nonveg", ["peanut", "dairy"], dish("veg", allergens=["peanut", "dairy"])) == ["ALLERGEN_PRESENT"] * 2
    assert codes("nonveg", ["peanut"], dish("veg", allergens=["tree_nut"])) == []  # different allergen
    assert codes("nonveg", ["peanut"], dish("veg", allergens=["PEANUT"])) == ["ALLERGEN_PRESENT"]  # stored case ignored


def test_missing_metadata_is_never_safe():
    assert codes("nonveg", [], dish(veg_type=None)) == ["DIET_UNKNOWN"]
    assert codes("nonveg", ["soy"], dish("veg", allergens=None)) == ["ALLERGEN_UNKNOWN"]
    assert codes("nonveg", [], dish("veg", allergens=None)) == []  # nothing to check against


def test_normalisation():
    assert normalize_diet(" Non-Veg ") == "nonveg" and normalize_diet("vegetarian") == "veg" and normalize_diet("vegan") is None
    assert normalize_allergens(["Peanuts", "tree nuts", "MILK", "wheat", "eggs", "soya", "prawns"])[0] == [
        "dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]
    assert normalize_allergens(["nuts"]) == (["peanut", "tree_nut"], [])
    assert normalize_allergens(["sesame", " "]) == ([], ["sesame"])


# ---- the same rules enforced at the cart, against real dataset rows ---------------------------
def test_cart_rejects_allergen_dish_with_reasons(client, db):
    headers = new_user(client, allergens=["peanut"])
    bad = pick_dish(db, has_allergen="peanut")
    res = add_to_cart(client, headers, bad.id)
    assert res.status_code == 409
    err = res.json()["error"]
    assert err["code"] == "DISH_NOT_SAFE" and err["details"]["violations"][0]["code"] == "ALLERGEN_PRESENT"
    assert client.get("/api/cart", headers=headers).json()["items"] == []


def test_hidden_allergen_trap_dish_with_innocent_name(client, db):
    # Same-looking dish names carry different allergens; only the data decides, never the name.
    headers = new_user(client, allergens=["gluten"])
    gluten_dish = pick_dish(db, has_allergen="gluten", veg_type="veg")
    assert add_to_cart(client, headers, gluten_dish.id).status_code == 409
    clean = pick_dish(db, lacks_allergens=["gluten"], restaurant_id=gluten_dish.restaurant_id)
    assert add_to_cart(client, headers, clean.id).status_code == 200


def test_cart_rejects_each_diet_violation(client, db):
    cases = [("veg", "egg"), ("veg", "nonveg"), ("eggetarian", "nonveg")]
    for diet, bad_type in cases:
        headers = new_user(client, diet=diet)
        res = add_to_cart(client, headers, pick_dish(db, veg_type=bad_type).id)
        assert res.status_code == 409 and res.json()["error"]["details"]["violations"][0]["code"] == "DIET_VIOLATION", (diet, bad_type)
    jain = new_user(client, diet="jain")
    assert add_to_cart(client, jain, pick_dish(db, veg_type="veg", jain=False).id).status_code == 409
    assert add_to_cart(client, jain, pick_dish(db, veg_type="veg", jain=True).id).status_code == 200
    egg_ok = new_user(client, diet="eggetarian")
    assert add_to_cart(client, egg_ok, pick_dish(db, veg_type="egg").id).status_code == 200


def test_profile_change_after_adding_is_caught_at_preview(client, db):
    headers = new_user(client, diet="nonveg")
    meat = pick_dish(db, veg_type="nonveg")
    assert add_to_cart(client, headers, meat.id).status_code == 200
    client.patch("/api/me", json={"diet": "veg"}, headers=headers)
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["items"][0]["safe_for_user"] is False
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 409 and preview.json()["error"]["code"] == "DISH_NOT_SAFE"
