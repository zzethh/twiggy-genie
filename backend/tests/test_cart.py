from helpers import add_to_cart, closed_restaurant_dish, new_user, pick_dish


def cart(client, headers):
    return client.get("/api/cart", headers=headers).json()


def test_empty_cart(client):
    c = cart(client, new_user(client))
    assert c["items"] == [] and c["total_paise"] == 0 and c["restaurant"] is None


def test_add_quantity_update_remove_clear_with_versions(client, db):
    headers = new_user(client, city="Bengaluru")
    a = pick_dish(db)
    b = pick_dish(db, restaurant_id=a.restaurant_id, skip=3)
    v0 = cart(client, headers)["cart_version"]

    c = add_to_cart(client, headers, a.id, 2).json()
    assert c["cart_version"] == v0 + 1 and c["restaurant"]["id"] == a.restaurant_id
    assert c["items"][0]["quantity"] == 2 and c["items"][0]["line_total_paise"] == 2 * a.price_paise

    c = add_to_cart(client, headers, a.id, 1).json()  # same dish merges into one line
    assert len(c["items"]) == 1 and c["items"][0]["quantity"] == 3 and c["cart_version"] == v0 + 2

    c = add_to_cart(client, headers, b.id, 1).json()
    assert len(c["items"]) == 2 and c["cart_version"] == v0 + 3

    c = client.patch(f"/api/cart/items/{a.id}", json={"quantity": 5}, headers=headers).json()
    assert c["items"][0]["quantity"] == 5 and c["cart_version"] == v0 + 4

    c = client.delete(f"/api/cart/items/{a.id}", headers=headers).json()
    assert [i["dish_id"] for i in c["items"]] == [b.id] and c["cart_version"] == v0 + 5

    c = client.delete("/api/cart", headers=headers).json()
    assert c["items"] == [] and c["restaurant"] is None and c["cart_version"] == v0 + 6


def test_reads_do_not_change_version(client, db):
    headers = new_user(client)
    add_to_cart(client, headers, pick_dish(db).id)
    versions = {cart(client, headers)["cart_version"] for _ in range(3)}
    client.post("/api/orders/preview", headers=headers)
    versions.add(cart(client, headers)["cart_version"])
    assert len(versions) == 1


def test_invalid_quantities_rejected(client, db):
    headers = new_user(client)
    d = pick_dish(db)
    for q in (0, -1, 51):
        res = add_to_cart(client, headers, d.id, q)
        assert res.status_code == 422 and res.json()["error"]["code"] == "INVALID_QUANTITY", q
    assert add_to_cart(client, headers, d.id, "two").status_code == 422
    add_to_cart(client, headers, d.id, 1)
    assert client.patch(f"/api/cart/items/{d.id}", json={"quantity": 0}, headers=headers).status_code == 422
    assert add_to_cart(client, headers, d.id, 50).status_code == 422  # 1 + 50 exceeds the line cap
    assert cart(client, headers)["items"][0]["quantity"] == 1


def test_unknown_dish_and_missing_item(client, db):
    headers = new_user(client)
    assert add_to_cart(client, headers, "D9999").json()["error"]["code"] == "DISH_NOT_FOUND"
    assert client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=headers).json()["error"]["code"] == "ITEM_NOT_IN_CART"
    assert client.delete("/api/cart/items/D0001", headers=headers).status_code == 404


def test_closed_restaurant_cannot_be_added(client, db):
    d = closed_restaurant_dish(db)
    from app.models import Restaurant
    city = db.get(Restaurant, d.restaurant_id).city
    res = add_to_cart(client, new_user(client, city=city), d.id)
    assert res.status_code == 409 and res.json()["error"]["code"] == "RESTAURANT_CLOSED"


def test_unavailable_dish_rejected(client, db, restore_catalogue):
    d = pick_dish(db)
    d.is_available = False
    db.commit()
    res = add_to_cart(client, new_user(client), d.id)
    assert res.status_code == 409 and res.json()["error"]["code"] == "DISH_UNAVAILABLE"


def test_second_restaurant_is_rejected_not_silently_swapped(client, db):
    headers = new_user(client, city="Mumbai")
    first = pick_dish(db, city="Mumbai")
    other = pick_dish(db, city="Mumbai", skip=40)
    assert other.restaurant_id != first.restaurant_id
    add_to_cart(client, headers, first.id, 2)
    res = add_to_cart(client, headers, other.id)
    assert res.status_code == 409 and res.json()["error"]["code"] == "CART_RESTAURANT_MISMATCH"
    kept = cart(client, headers)
    assert kept["restaurant"]["id"] == first.restaurant_id and kept["items"][0]["quantity"] == 2
    client.delete("/api/cart", headers=headers)  # explicit clear allows switching
    assert add_to_cart(client, headers, other.id).status_code == 200


def test_cart_restaurant_resets_when_last_item_removed(client, db):
    headers = new_user(client, city="Mumbai")
    first, other = pick_dish(db, city="Mumbai"), pick_dish(db, city="Mumbai", skip=40)
    add_to_cart(client, headers, first.id)
    client.delete(f"/api/cart/items/{first.id}", headers=headers)
    assert add_to_cart(client, headers, other.id).status_code == 200


def test_repeated_dish_names_are_addressed_by_id(client, db):
    headers = new_user(client, diet="veg", city="Bengaluru")
    # D0003 and D0004 are both "Rava Upma" at R001 with different prices.
    allergen_free = new_user(client, diet="veg", allergens=[], city="Bengaluru")
    add_to_cart(client, allergen_free, "D0004")
    c = cart(client, allergen_free)
    assert [i["dish_id"] for i in c["items"]] == ["D0004"] and c["items"][0]["unit_price_paise"] == 28600


def test_cart_eta_uses_slowest_item(client, db):
    headers = new_user(client)
    a = pick_dish(db)
    slow = pick_dish(db, restaurant_id=a.restaurant_id, skip=8)
    add_to_cart(client, headers, a.id)
    add_to_cart(client, headers, slow.id)
    c = cart(client, headers)
    one = client.get(f"/api/dishes/{max([a, slow], key=lambda x: x.prep_minutes).id}", headers=headers).json()
    assert c["eta_minutes"] == one["eta_minutes"]
