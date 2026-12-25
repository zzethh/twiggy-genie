"""Simultaneous requests against real Postgres (embedded). Each thread uses its own client and DB session."""
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Confirmation, Order

from helpers import add_to_cart, new_user, pick_dish

THREADS = 12


def run_parallel(fn, n=THREADS):
    barrier = threading.Barrier(n)

    def worker(i):
        client = TestClient(app)
        barrier.wait()  # release all requests at the same moment
        return fn(client, i)

    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(worker, range(n)))


def orders_in_db(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Order))


def test_same_confirmation_placed_concurrently_creates_one_order(client, db):
    headers = new_user(client)
    add_to_cart(client, headers, pick_dish(db).id, 2)
    conf = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    results = run_parallel(lambda c, i: c.post("/api/orders", json={"confirmation_id": conf}, headers=headers))
    outcomes = Counter(r.status_code for r in results)
    assert outcomes == {201: 1, 409: THREADS - 1}, outcomes
    assert {r.json()["error"]["code"] for r in results if r.status_code == 409} == {"CONFIRMATION_ALREADY_USED"}
    assert orders_in_db(db) == 1
    assert db.get(Confirmation, conf).consumed_at is not None


def test_concurrent_retries_with_same_idempotency_key_share_one_order(client, db):
    headers = new_user(client)
    add_to_cart(client, headers, pick_dish(db).id)
    conf = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    sent = {**headers, "Idempotency-Key": "retry-storm"}

    results = run_parallel(lambda c, i: c.post("/api/orders", json={"confirmation_id": conf}, headers=sent))
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert sum(1 for r in results if r.json()["idempotent_replay"] is False) == 1
    assert orders_in_db(db) == 1


def test_high_value_second_stage_survives_concurrency(client, db):
    headers = new_user(client, city="Mumbai", budget=5000)
    add_to_cart(client, headers, pick_dish(db, city="Mumbai", min_price_paise=60000).id, 4)
    pre = client.post("/api/orders/preview", headers=headers).json()
    body = {"confirmation_id": pre["confirmation_id"]}

    first_wave = run_parallel(lambda c, i: c.post("/api/orders", json=body, headers=headers))
    assert {r.json()["error"]["code"] for r in first_wave} == {"RECONFIRMATION_REQUIRED"}
    assert orders_in_db(db) == 0

    ack = {**body, "reconfirm_total_paise": pre["total_paise"]}
    second_wave = run_parallel(lambda c, i: c.post("/api/orders", json=ack, headers=headers))
    assert Counter(r.status_code for r in second_wave) == {201: 1, 409: THREADS - 1}
    assert orders_in_db(db) == 1


def test_concurrent_cart_adds_are_not_lost(client, db):
    headers = new_user(client)
    dish = pick_dish(db)
    before = client.get("/api/cart", headers=headers).json()["cart_version"]
    results = run_parallel(lambda c, i: add_to_cart(c, headers, dish.id, 1))
    assert {r.status_code for r in results} == {200}
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["items"][0]["quantity"] == THREADS and cart["cart_version"] == before + THREADS


def test_placing_while_editing_never_orders_unpreviewed_contents(client, db):
    for attempt in range(5):
        headers = new_user(client)
        dish = pick_dish(db)
        add_to_cart(client, headers, dish.id, 1)
        pre = client.post("/api/orders/preview", headers=headers).json()

        def act(c, i):
            if i == 0:
                return c.patch(f"/api/cart/items/{dish.id}", json={"quantity": 9}, headers=headers)
            return c.post("/api/orders", json={"confirmation_id": pre["confirmation_id"]}, headers=headers)

        results = run_parallel(act, n=4)
        placed = [r for r in results[1:] if r.status_code == 201]
        for r in placed:
            assert r.json()["total_paise"] == pre["total_paise"], "order must match exactly what was previewed"
        assert len(placed) <= 1
        # Either the edit won (every placement stale) or placement won; never a mix of both contents.
        if not placed:
            assert {r.json()["error"]["code"] for r in results[1:]} == {"STALE_PREVIEW"}
