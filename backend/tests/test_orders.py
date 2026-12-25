from datetime import timedelta

import pytest
from sqlalchemy import func, select, text

from app.models import Confirmation, Dish, Order, Restaurant, User, utcnow

from helpers import add_to_cart, new_user, pick_dish


def preview(client, headers):
    return client.post("/api/orders/preview", headers=headers)


def place(client, headers, confirmation_id, **kwargs):
    extra = {"headers": {**headers, **kwargs.pop("extra_headers", {})}}
    return client.post("/api/orders", json={"confirmation_id": confirmation_id, **kwargs}, **extra)


def ready_cart(client, headers, db, quantity=1, **dish_traits):
    dish = pick_dish(db, **dish_traits)
    assert add_to_cart(client, headers, dish.id, quantity).status_code == 200
    return dish


def order_count(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Order))


def code(res):
    return res.json()["error"]["code"]


# ---- happy path -----------------------------------------------------------------------------
def test_full_flow_search_to_order(client, db):
    headers = new_user(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
    restaurant = client.get("/api/restaurants?cuisine=South Indian&limit=5", headers=headers).json()["items"][0]
    menu = client.get(f"/api/restaurants/{restaurant['id']}/menu?safe_only=true", headers=headers).json()["dishes"]
    dish = menu[0]
    assert client.post("/api/cart/items", json={"dish_id": dish["id"], "quantity": 2}, headers=headers).status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["total_paise"] == 2 * dish["price_paise"]

    pre = preview(client, headers)
    assert pre.status_code == 200
    body = pre.json()
    assert body["total_paise"] == cart["total_paise"] and body["cart_version"] == cart["cart_version"]
    assert body["items"][0] == {"dish_id": dish["id"], "name": dish["name"], "quantity": 2,
                                "unit_price_paise": dish["price_paise"], "line_total_paise": 2 * dish["price_paise"]}
    assert body["requires_reconfirmation"] is False and body["delivery_fee_paise"] == 0

    res = place(client, headers, body["confirmation_id"])
    assert res.status_code == 201
    order = res.json()
    assert order["status"] == "PLACED" and order["total_paise"] == body["total_paise"] and order["eta_minutes"] == body["eta_minutes"]
    assert client.get(f"/api/orders/{order['id']}", headers=headers).json()["items"] == order["items"]
    assert client.get("/api/cart", headers=headers).json()["items"] == []  # cart consumed by the order


# ---- confirmation rules ---------------------------------------------------------------------
def test_preview_requires_non_empty_cart(client):
    res = preview(client, new_user(client))
    assert res.status_code == 409 and code(res) == "EMPTY_CART"


def test_place_requires_a_confirmation_id(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    assert client.post("/api/orders", json={}, headers=headers).status_code == 422
    assert client.post("/api/orders", json={"confirmation_id": ""}, headers=headers).status_code == 404
    res = place(client, headers, "cnf_made-up-id")
    assert (res.status_code, code(res)) == (404, "CONFIRMATION_NOT_FOUND")
    assert order_count(db) == 0


def test_expired_confirmation_rejected(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    db.execute(Confirmation.__table__.update().values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    res = place(client, headers, conf)
    assert (res.status_code, code(res)) == (410, "CONFIRMATION_EXPIRED")
    assert order_count(db) == 0
    fresh = preview(client, headers).json()["confirmation_id"]  # recoverable by previewing again
    assert place(client, headers, fresh).status_code == 201


def test_confirmation_cannot_be_reused(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    assert place(client, headers, conf).status_code == 201
    again = place(client, headers, conf)
    assert (again.status_code, code(again)) == (409, "CONFIRMATION_ALREADY_USED")
    assert order_count(db) == 1


def test_cart_change_invalidates_preview(client, db):
    headers = new_user(client)
    dish = ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    client.patch(f"/api/cart/items/{dish.id}", json={"quantity": 2}, headers=headers)
    res = place(client, headers, conf)
    assert (res.status_code, code(res)) == (409, "STALE_PREVIEW")
    assert order_count(db) == 0


@pytest.mark.parametrize("mutate", ["add", "remove", "clear"])
def test_every_kind_of_cart_edit_makes_preview_stale(client, db, mutate):
    headers = new_user(client)
    a = ready_cart(client, headers, db)
    b = pick_dish(db, restaurant_id=a.restaurant_id, skip=4)
    add_to_cart(client, headers, b.id)
    conf = preview(client, headers).json()["confirmation_id"]
    if mutate == "add":
        add_to_cart(client, headers, b.id)
    elif mutate == "remove":
        client.delete(f"/api/cart/items/{b.id}", headers=headers)
    else:
        client.delete("/api/cart", headers=headers)
        add_to_cart(client, headers, a.id)
    assert code(place(client, headers, conf)) == "STALE_PREVIEW"


def test_new_preview_supersedes_old_one(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    first = preview(client, headers).json()["confirmation_id"]
    second = preview(client, headers).json()["confirmation_id"]
    assert code(place(client, headers, first)) == "STALE_PREVIEW"
    assert place(client, headers, second).status_code == 201


def test_confirmation_ids_are_unique_and_unguessable(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    ids = {preview(client, headers).json()["confirmation_id"] for _ in range(5)}
    assert len(ids) == 5 and all(len(i) >= 30 and i.startswith("cnf_") for i in ids)


def test_price_change_after_preview_is_caught(client, db, restore_catalogue):
    headers = new_user(client)
    dish = ready_cart(client, headers, db)
    conf = preview(client, headers).json()
    db.get(Dish, dish.id).price_paise += 5000
    db.commit()
    res = place(client, headers, conf["confirmation_id"])
    assert (res.status_code, code(res)) == (409, "PRICE_CHANGED")
    new = preview(client, headers).json()
    assert new["total_paise"] == conf["total_paise"] + 5000


def test_restaurant_closing_after_preview_blocks_placement(client, db, restore_catalogue):
    headers = new_user(client)
    dish = ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    db.get(Restaurant, dish.restaurant_id).is_open = False
    db.commit()
    res = place(client, headers, conf)
    assert (res.status_code, code(res)) == (409, "RESTAURANT_CLOSED")
    assert order_count(db) == 0


def test_dish_becoming_unavailable_blocks_placement(client, db, restore_catalogue):
    headers = new_user(client)
    dish = ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    db.get(Dish, dish.id).is_available = False
    db.commit()
    assert code(place(client, headers, conf)) == "DISH_UNAVAILABLE"


def test_unsafe_item_introduced_before_placement_is_blocked(client, db):
    headers = new_user(client, diet="nonveg")
    ready_cart(client, headers, db, veg_type="nonveg")
    conf = preview(client, headers).json()["confirmation_id"]
    client.patch("/api/me", json={"diet": "veg"}, headers=headers)  # profile tightened after the preview
    res = place(client, headers, conf)
    assert (res.status_code, code(res)) == (409, "DISH_NOT_SAFE")
    assert order_count(db) == 0


def test_client_cannot_inject_price_or_total(client, db):
    headers = new_user(client)
    dish = pick_dish(db)
    client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 2, "price_paise": 1, "total_paise": 1}, headers=headers)
    conf = preview(client, headers).json()
    res = place(client, headers, conf["confirmation_id"], total_paise=1, subtotal_paise=1, unit_price_paise=1)
    assert res.status_code == 201 and res.json()["total_paise"] == 2 * dish.price_paise


# ---- money ----------------------------------------------------------------------------------
def test_totals_are_exact_integer_paise(client, db):
    headers = new_user(client)
    a = pick_dish(db)
    b = pick_dish(db, restaurant_id=a.restaurant_id, skip=5)
    add_to_cart(client, headers, a.id, 3)
    add_to_cart(client, headers, b.id, 7)
    body = preview(client, headers).json()
    assert [l["line_total_paise"] for l in body["items"]] == [3 * a.price_paise, 7 * b.price_paise]
    assert body["subtotal_paise"] == 3 * a.price_paise + 7 * b.price_paise == body["total_paise"]
    assert all(isinstance(body[k], int) for k in ("subtotal_paise", "delivery_fee_paise", "total_paise"))


def test_placed_order_keeps_its_snapshot_when_menu_changes(client, db, restore_catalogue):
    headers = new_user(client)
    dish = ready_cart(client, headers, db, quantity=2)
    price, name = dish.price_paise, dish.name  # plain copies; `dish` is the live ORM row we edit below
    conf = preview(client, headers).json()["confirmation_id"]
    order = place(client, headers, conf).json()
    dish.price_paise, dish.name = 99999, "Renamed Dish"
    db.commit()
    later = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert later["items"][0]["unit_price_paise"] == price and later["items"][0]["name"] == name
    assert later["total_paise"] == 2 * price


# ---- renewed confirmation (> Rs 2,000, or over the user's budget) ---------------------------
def expensive_cart(client, headers, db):
    dish = pick_dish(db, city="Mumbai", min_price_paise=60000)
    add_to_cart(client, headers, dish.id, 4)  # >= Rs 2,400
    return dish


def test_threshold_is_strictly_above_two_thousand():
    from app.services.orders import _reconfirm_reasons
    user = User(default_budget_paise=None)
    assert _reconfirm_reasons(user, 200_000) == []
    assert _reconfirm_reasons(user, 200_001) == ["HIGH_VALUE"]


def test_high_value_order_needs_a_second_confirmation(client, db):
    headers = new_user(client, city="Mumbai", budget=5000)
    expensive_cart(client, headers, db)
    pre = preview(client, headers).json()
    assert pre["total_paise"] > 200_000 and pre["requires_reconfirmation"] and pre["reconfirm_reasons"] == ["HIGH_VALUE"]
    cid, total = pre["confirmation_id"], pre["total_paise"]

    # Supplying the total on the very first attempt does not skip the second stage.
    first = place(client, headers, cid, reconfirm_total_paise=total)
    assert (first.status_code, code(first)) == (409, "RECONFIRMATION_REQUIRED")
    assert first.json()["error"]["details"] == {"reasons": ["HIGH_VALUE"], "total_paise": total}
    assert order_count(db) == 0

    wrong = place(client, headers, cid, reconfirm_total_paise=total - 100)
    missing = place(client, headers, cid)
    assert code(wrong) == code(missing) == "RECONFIRMATION_REQUIRED" and order_count(db) == 0

    done = place(client, headers, cid, reconfirm_total_paise=total)
    assert done.status_code == 201 and done.json()["total_paise"] == total


def test_reconfirmation_cannot_be_used_across_previews(client, db):
    headers = new_user(client, city="Mumbai", budget=5000)
    dish = expensive_cart(client, headers, db)
    old = preview(client, headers).json()
    place(client, headers, old["confirmation_id"])  # arms the old confirmation
    new = preview(client, headers).json()
    res = place(client, headers, new["confirmation_id"], reconfirm_total_paise=new["total_paise"])
    assert code(res) == "RECONFIRMATION_REQUIRED"  # arming one preview does not arm the next


def test_over_budget_order_needs_second_confirmation(client, db):
    headers = new_user(client, budget=100)
    ready_cart(client, headers, db, min_price_paise=20000)
    pre = preview(client, headers).json()
    assert pre["reconfirm_reasons"] == ["OVER_BUDGET"] and pre["total_paise"] > 10000
    assert code(place(client, headers, pre["confirmation_id"])) == "RECONFIRMATION_REQUIRED"
    assert place(client, headers, pre["confirmation_id"], reconfirm_total_paise=pre["total_paise"]).status_code == 201


def test_within_budget_order_needs_no_second_step(client, db):
    headers = new_user(client, budget=1000)
    ready_cart(client, headers, db, max_price_paise=40000)
    pre = preview(client, headers).json()
    assert pre["requires_reconfirmation"] is False
    assert place(client, headers, pre["confirmation_id"]).status_code == 201


# ---- idempotency ----------------------------------------------------------------------------
def test_idempotency_key_replays_same_order(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    first = place(client, headers, conf, extra_headers={"Idempotency-Key": "abc-123"})
    retry = place(client, headers, conf, extra_headers={"Idempotency-Key": "abc-123"})
    assert first.status_code == retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"] and retry.json()["idempotent_replay"] is True
    assert order_count(db) == 1
    other_key = place(client, headers, conf, extra_headers={"Idempotency-Key": "different"})
    assert code(other_key) == "CONFIRMATION_ALREADY_USED"


def test_idempotency_key_cannot_be_reused_for_another_order(client, db):
    headers = new_user(client)
    ready_cart(client, headers, db)
    one = preview(client, headers).json()["confirmation_id"]
    place(client, headers, one, extra_headers={"Idempotency-Key": "k1"})
    ready_cart(client, headers, db)
    two = preview(client, headers).json()["confirmation_id"]
    res = place(client, headers, two, extra_headers={"Idempotency-Key": "k1"})
    assert (res.status_code, code(res)) == (409, "IDEMPOTENCY_KEY_REUSED")
    assert order_count(db) == 1


# ---- atomicity ------------------------------------------------------------------------------
def test_failure_during_placement_leaves_nothing_behind(db):
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    from app.main import app

    client = TestClient(app, raise_server_exceptions=False)
    headers = new_user(client)
    dish = ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]

    def boom(session, _ctx):
        if any(isinstance(o, Order) for o in session.new):
            raise RuntimeError("simulated database failure after the order rows were flushed")

    event.listen(Session, "after_flush", boom)
    try:
        res = place(client, headers, conf)
    finally:
        event.remove(Session, "after_flush", boom)
    assert res.status_code == 500 and code(res) == "INTERNAL_ERROR" and "simulated" not in res.text

    assert order_count(db) == 0
    assert db.scalar(select(func.count()).select_from(text("order_items"))) == 0
    assert db.get(Confirmation, conf).consumed_at is None
    assert client.get("/api/cart", headers=headers).json()["items"][0]["dish_id"] == dish.id
    assert place(client, headers, conf).status_code == 201  # same confirmation still works afterwards


# ---- lifecycle simulator and cancellation ---------------------------------------------------
def age_order(db, order_id, seconds):
    db.execute(text("UPDATE orders SET created_at = :t WHERE id = :id"),
               {"t": utcnow() - timedelta(seconds=seconds), "id": order_id})
    db.commit()


def make_order(client, db, headers=None):
    headers = headers or new_user(client)
    ready_cart(client, headers, db)
    conf = preview(client, headers).json()["confirmation_id"]
    return headers, place(client, headers, conf).json()["id"]


def test_status_advances_through_the_whole_lifecycle(client, db):
    headers, oid = make_order(client, db)
    seen = []
    for age in (0, 35, 65, 95, 125, 10_000):
        age_order(db, oid, age)
        seen.append(client.get(f"/api/orders/{oid}", headers=headers).json()["status"])
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "DELIVERED"]


def test_status_never_moves_backwards(client, db):
    headers, oid = make_order(client, db)
    age_order(db, oid, 95)
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == "OUT_FOR_DELIVERY"
    age_order(db, oid, 0)
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == "OUT_FOR_DELIVERY"


def test_cancel_allowed_early_and_then_final(client, db):
    headers, oid = make_order(client, db)
    res = client.post(f"/api/orders/{oid}/cancel", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "CANCELLED"
    age_order(db, oid, 10_000)  # a cancelled order never advances
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == "CANCELLED"
    assert code(client.post(f"/api/orders/{oid}/cancel", headers=headers)) == "ORDER_ALREADY_CANCELLED"


def test_cancel_allowed_while_accepted(client, db):
    headers, oid = make_order(client, db)
    age_order(db, oid, 35)
    assert client.post(f"/api/orders/{oid}/cancel", headers=headers).json()["status"] == "CANCELLED"


@pytest.mark.parametrize("age,status", [(65, "PREPARING"), (95, "OUT_FOR_DELIVERY"), (200, "DELIVERED")])
def test_cancel_rejected_once_preparation_started(client, db, age, status):
    headers, oid = make_order(client, db)
    age_order(db, oid, age)
    res = client.post(f"/api/orders/{oid}/cancel", headers=headers)
    assert (res.status_code, code(res)) == (409, "ORDER_NOT_CANCELLABLE")
    assert res.json()["error"]["details"]["status"] == status
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == status


def test_unknown_order_and_listing(client, db):
    headers, first = make_order(client, db)
    ready_cart(client, headers, db)
    second = place(client, headers, preview(client, headers).json()["confirmation_id"]).json()["id"]
    assert client.get("/api/orders/ORD-NOPE", headers=headers).status_code == 404
    listed = [o["id"] for o in client.get("/api/orders", headers=headers).json()["items"]]
    assert listed == [second, first]  # newest first
