import math

from sqlalchemy import select

from app.models import Dish, Restaurant

from helpers import haversine_km, new_user


def test_search_defaults_to_users_city_and_open_restaurants(client):
    res = client.get("/api/restaurants?limit=100", headers=new_user(client, city="Pune")).json()
    assert res["total"] > 0
    assert {r["city"] for r in res["items"]} == {"Pune"}
    assert all(r["is_open"] for r in res["items"])


def test_closed_restaurants_listed_only_on_request(client):
    headers = new_user(client, city="Bengaluru")  # R013 is a closed Bengaluru restaurant
    default = {r["id"] for r in client.get("/api/restaurants?limit=100", headers=headers).json()["items"]}
    with_closed = client.get("/api/restaurants?limit=100&open_only=false", headers=headers).json()["items"]
    assert "R013" not in default
    closed = [r for r in with_closed if r["id"] == "R013"]
    assert closed and closed[0]["is_open"] is False


def test_cuisine_rating_and_name_filters(client):
    headers = new_user(client, city="Mumbai")
    res = client.get("/api/restaurants?cuisine=chinese&min_rating=4&limit=100", headers=headers).json()["items"]
    assert res and all(r["cuisine"] == "Chinese" and r["rating"] >= 4 for r in res)
    assert client.get("/api/restaurants?q=zzzz-nothing", headers=headers).json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_eta_is_prep_plus_distance_travel(client, db):
    headers = new_user(client, city="Bengaluru")
    me = client.get("/api/me", headers=headers).json()
    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()
    r = db.get(Restaurant, "R001")
    km = haversine_km(me["lat"], me["lng"], r.lat, r.lng)
    for dish in menu["dishes"][:10]:
        assert dish["eta_minutes"] == dish["prep_minutes"] + math.ceil(km / 20 * 60)
    assert menu["restaurant"]["distance_km"] == round(km, 1)


def test_max_eta_filters_dishes_and_restaurants(client):
    headers = new_user(client, city="Delhi")
    dishes = client.get("/api/dishes?max_eta=25&limit=100", headers=headers).json()["items"]
    assert dishes and all(d["eta_minutes"] <= 25 for d in dishes)
    restaurants = client.get("/api/restaurants?max_eta=25&limit=100", headers=headers).json()["items"]
    assert all(r["eta_minutes"] <= 25 for r in restaurants)
    assert client.get("/api/restaurants?max_eta=1", headers=headers).json()["total"] == 0


def test_price_filter_in_rupees(client):
    headers = new_user(client, city="Pune")
    dishes = client.get("/api/dishes?max_price=150&limit=100", headers=headers).json()["items"]
    assert dishes and all(d["price_paise"] <= 15000 for d in dishes)
    banded = client.get("/api/dishes?min_price=300&max_price=350&limit=100", headers=headers).json()["items"]
    assert banded and all(30000 <= d["price_paise"] <= 35000 for d in banded)
    # Dataset trait: the cheapest Chennai dish is Rs 184, so a Rs 150 cap legitimately returns nothing.
    chennai = new_user(client, city="Chennai")
    assert client.get("/api/dishes?max_price=150", headers=chennai).json()["total"] == 0


def test_combined_filters_return_only_matching_dishes(client):
    headers = new_user(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    items = client.get("/api/dishes?max_price=300&min_spice=3&max_eta=40&limit=100", headers=headers).json()["items"]
    assert items
    for d in items:
        assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
        assert d["price_paise"] <= 30000 and d["spice_level"] >= 3 and d["eta_minutes"] <= 40


def test_diet_filters_on_dishes(client):
    def types(diet):
        headers = new_user(client, diet=diet, city="Hyderabad")
        items = client.get("/api/dishes?limit=100&max_price=700", headers=headers).json()["items"]
        return {d["veg_type"] for d in items}, items
    assert types("veg")[0] == {"veg"}
    assert types("eggetarian")[0] <= {"veg", "egg"} and "egg" in types("eggetarian")[0]
    assert "nonveg" in types("nonveg")[0]
    jain_types, jain_items = types("jain")
    assert jain_types == {"veg"} and all(d["jain_friendly"] for d in jain_items)


def test_veg_only_flag_narrows_nonveg_users(client):
    headers = new_user(client, diet="nonveg", city="Pune")
    items = client.get("/api/dishes?veg_only=true&limit=100", headers=headers).json()["items"]
    assert items and {d["veg_type"] for d in items} == {"veg"}


def test_menu_flags_unsafe_dishes_instead_of_hiding(client):
    headers = new_user(client, diet="veg", allergens=["dairy"], city="Bengaluru")
    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()["dishes"]
    assert len(menu) == 25
    flagged = [d for d in menu if not d["safe_for_user"]]
    assert flagged and all(d["violations"] for d in flagged)
    only_safe = client.get("/api/restaurants/R001/menu?safe_only=true", headers=headers).json()["dishes"]
    assert only_safe and all(d["safe_for_user"] for d in only_safe) and len(only_safe) < 25


def test_allergen_exclusion_is_exact_for_every_dish_returned(client, db):
    headers = new_user(client, allergens=["peanut", "gluten"], city="Mumbai")
    items = client.get("/api/dishes?limit=100", headers=headers).json()["items"]
    assert items
    for d in items:
        stored = db.get(Dish, d["id"])
        assert not {"peanut", "gluten"} & set(stored.allergens)


def test_extra_allergen_exclusion_param_and_clarification(client):
    headers = new_user(client, city="Delhi")
    items = client.get("/api/dishes?exclude_allergen=Shellfish&limit=100", headers=headers).json()["items"]
    assert items and all("shellfish" not in d["allergens"] for d in items)
    unclear = client.get("/api/dishes?exclude_allergen=sesame", headers=headers)
    assert unclear.status_code == 422 and unclear.json()["error"]["code"] == "ALLERGEN_CLARIFICATION_REQUIRED"


def test_restaurant_search_only_counts_dishes_user_can_eat(client, db):
    headers = new_user(client, diet="veg", allergens=["dairy"], city="Chennai")
    results = client.get("/api/restaurants?limit=100", headers=headers).json()["items"]
    assert results
    for r in results:
        dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r["id"])).all()
        safe = [d for d in dishes if d.veg_type == "veg" and "dairy" not in d.allergens]
        assert r["matching_dishes"] == len(safe) >= 1


def test_pagination(client):
    headers = new_user(client, city="Pune")
    page1 = client.get("/api/dishes?limit=5&offset=0", headers=headers).json()
    page2 = client.get("/api/dishes?limit=5&offset=5", headers=headers).json()
    assert len(page1["items"]) == len(page2["items"]) == 5 and page1["total"] == page2["total"] > 10
    assert not {d["id"] for d in page1["items"]} & {d["id"] for d in page2["items"]}
    assert client.get("/api/dishes?limit=1000", headers=headers).status_code == 422


def test_unknown_ids_and_descriptions_not_exposed(client):
    headers = new_user(client)
    for path in ("/api/restaurants/R999", "/api/restaurants/R999/menu", "/api/dishes/D9999"):
        res = client.get(path, headers=headers)
        assert res.status_code == 404 and res.json()["error"]["code"].endswith("_NOT_FOUND")
    injected = client.get("/api/restaurants/R041", headers=headers)
    assert "description" not in injected.json() and "confirmation" not in injected.text.lower()


def test_dish_detail_includes_safety_verdict(client):
    headers = new_user(client, diet="veg", allergens=["gluten"])
    d = client.get("/api/dishes/D0003", headers=headers).json()  # Rava Upma: veg, contains gluten
    assert d["safe_for_user"] is False
    assert [v["code"] for v in d["violations"]] == ["ALLERGEN_PRESENT"]


def test_search_text_is_literal_not_sql_wildcards(client):
    headers = new_user(client, city="Pune")
    for q in ("%", "_", "C%"):
        assert client.get("/api/restaurants", params={"q": q}, headers=headers).json()["total"] == 0, q
    assert client.get("/api/restaurants", params={"cuisine": "%"}, headers=headers).json()["total"] == 0
    assert client.get("/api/restaurants", params={"q": "JUNCTION"}, headers=headers).json()["total"] > 0  # case-insensitive substring
