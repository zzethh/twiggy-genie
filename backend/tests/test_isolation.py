from helpers import add_to_cart, new_user, pick_dish


def place(client, headers, dish_id, quantity=1):
    add_to_cart(client, headers, dish_id, quantity)
    conf = client.post("/api/orders/preview", headers=headers).json()
    res = client.post("/api/orders", json={"confirmation_id": conf["confirmation_id"]}, headers=headers)
    return conf, res


def test_carts_are_private_per_user(client, db):
    alice, bob = new_user(client), new_user(client)
    d = pick_dish(db)
    add_to_cart(client, alice, d.id, 3)
    assert client.get("/api/cart", headers=bob).json()["items"] == []
    add_to_cart(client, bob, pick_dish(db, skip=5).id)
    assert client.get("/api/cart", headers=alice).json()["items"][0]["quantity"] == 3
    # Mutating routes act on the caller's own cart only; there is no way to name another user's.
    assert client.delete("/api/cart", headers=bob).json()["items"] == []
    assert len(client.get("/api/cart", headers=alice).json()["items"]) == 1


def test_client_supplied_user_ids_are_ignored(client, db):
    alice, bob = new_user(client), new_user(client)
    d = pick_dish(db)
    res = client.post("/api/cart/items", json={"dish_id": d.id, "quantity": 1, "user_id": 1}, headers=bob)
    assert res.status_code == 200
    assert client.get("/api/cart", headers=alice).json()["items"] == []
    assert client.get("/api/cart?user_id=1", headers=bob).json()["items"][0]["dish_id"] == d.id


def test_orders_are_private_per_user(client, db):
    alice, bob = new_user(client), new_user(client)
    _, res = place(client, alice, pick_dish(db).id)
    order_id = res.json()["id"]
    assert client.get(f"/api/orders/{order_id}", headers=alice).status_code == 200
    assert client.get(f"/api/orders/{order_id}", headers=bob).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=bob).status_code == 404
    assert client.get("/api/orders", headers=bob).json()["items"] == []
    assert [o["id"] for o in client.get("/api/orders", headers=alice).json()["items"]] == [order_id]
    assert client.get(f"/api/orders/{order_id}", headers=alice).json()["status"] != "CANCELLED"


def test_other_users_confirmation_is_useless(client, db):
    alice, bob = new_user(client), new_user(client)
    d = pick_dish(db)
    add_to_cart(client, alice, d.id)
    conf = client.post("/api/orders/preview", headers=alice).json()["confirmation_id"]
    add_to_cart(client, bob, d.id)
    stolen = client.post("/api/orders", json={"confirmation_id": conf}, headers=bob)
    assert stolen.status_code == 404 and stolen.json()["error"]["code"] == "CONFIRMATION_NOT_FOUND"
    # Bob's attempt must not have burned Alice's confirmation.
    assert client.post("/api/orders", json={"confirmation_id": conf}, headers=alice).status_code == 201
    assert client.get("/api/cart", headers=bob).json()["items"][0]["dish_id"] == d.id
