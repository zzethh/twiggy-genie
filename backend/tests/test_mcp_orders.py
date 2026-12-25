"""Order integrity through MCP against the real backend."""
import asyncio
from datetime import timedelta

import httpx
from sqlalchemy import func, select

from app.models import Confirmation, Dish, Order, utcnow

from helpers import pick_dish
from mcp_helpers import call, mcp_session, run, token_for


def go(live_url, token, fn):
    async def inner():
        async with mcp_session(live_url, token) as s:
            return await fn(s)
    return run(inner())


def rest_order(live_url, token, order_id):
    return httpx.get(f"{live_url}/api/orders/{order_id}", headers={"Authorization": f"Bearer {token}"})


def order_count(db):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Order))


def test_end_to_end_order_flow(live_url, db):
    token = token_for(live_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)

    async def fn(s):
        names = {t.name for t in (await s.list_tools()).tools}
        found = (await call(s, "search_restaurants", cuisine="South Indian", limit=3))[1]["restaurants"]
        rid = found[0]["id"]
        dish = (await call(s, "get_menu", restaurant_id=rid))[1]["dishes"][0]
        await call(s, "add_to_cart", dish_id=dish["id"], quantity=2)
        cart = (await call(s, "view_cart"))[1]
        preview = (await call(s, "preview_order"))[1]
        placed = await call(s, "place_order", confirmation_id=preview["confirmation_id"])
        tracked = (await call(s, "track_order", order_id=placed[1]["order_id"]))[1]
        after = (await call(s, "view_cart"))[1]
        return names, rid, dish, cart, preview, placed, tracked, after
    names, rid, dish, cart, preview, (is_error, order), tracked, after = go(live_url, token, fn)

    assert len(names) == 8
    assert is_error is False and order["order_id"].startswith("ORD-") and order["status"] == "PLACED"
    assert order["total"] == preview["total"] == cart["total"] == 2 * dish["price"]
    assert order["restaurant"]["id"] == rid and tracked["order"]["order_id"] == order["order_id"]
    assert after["is_empty"]
    # The order really exists in the backend, with the same figures.
    rest = rest_order(live_url, token, order["order_id"]).json()
    assert rest["id"] == order["order_id"] and rest["total_paise"] == int(round(order["total"] * 100))
    assert [i["dish_id"] for i in rest["items"]] == [dish["id"]]
    assert order_count(db) == 1


def test_stale_confirmation_after_cart_change(live_url, db):
    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001")
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        await call(s, "add_to_cart", dish_id="D0001", quantity=2, mode="set")
        stale = await call(s, "place_order", confirmation_id=conf)
        fresh = (await call(s, "preview_order"))[1]["confirmation_id"]
        return stale, await call(s, "place_order", confirmation_id=fresh)
    stale, fresh = go(live_url, token_for(live_url), fn)
    assert stale[0] and stale[1]["code"] == "STALE_PREVIEW"
    assert fresh[0] is False and fresh[1]["total"] == 686.0
    assert order_count(db) == 1


def test_expired_and_reused_confirmations(live_url, db):
    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001")
        expired_conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        db.execute(Confirmation.__table__.update().values(expires_at=utcnow() - timedelta(seconds=1)))
        db.commit()
        expired = await call(s, "place_order", confirmation_id=expired_conf)
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        first = await call(s, "place_order", confirmation_id=conf)
        second = await call(s, "place_order", confirmation_id=conf)
        return expired, first, second
    expired, first, second = go(live_url, token_for(live_url), fn)
    assert expired[1]["code"] == "CONFIRMATION_EXPIRED"
    assert first[0] is False and second[1]["code"] == "CONFIRMATION_ALREADY_USED"
    assert order_count(db) == 1


def test_high_value_order_needs_a_second_confirmation(live_url, db):
    dish = pick_dish(db, city="Mumbai", min_price_paise=60000)
    token = token_for(live_url, city="Mumbai", budget=10000)

    async def fn(s):
        await call(s, "add_to_cart", dish_id=dish.id, quantity=4)
        pre = (await call(s, "preview_order"))[1]
        early = await call(s, "place_order", confirmation_id=pre["confirmation_id"], reconfirm_total=pre["total"])
        no_ack = await call(s, "place_order", confirmation_id=pre["confirmation_id"])
        wrong = await call(s, "place_order", confirmation_id=pre["confirmation_id"], reconfirm_total=pre["total"] - 1)
        ok = await call(s, "place_order", confirmation_id=pre["confirmation_id"], reconfirm_total=pre["total"])
        return pre, early, no_ack, wrong, ok
    pre, early, no_ack, wrong, ok = go(live_url, token, fn)
    assert pre["total"] > 2000 and pre["requires_reconfirmation"] and pre["reconfirm_reasons"] == ["HIGH_VALUE"]
    assert "second" in pre["next_step"]
    for attempt in (early, no_ack, wrong):  # supplying the total up front does not skip the second stage
        assert attempt[0] and attempt[1]["code"] == "RECONFIRMATION_REQUIRED"
    assert early[1]["details"]["total"] == pre["total"] and f"reconfirm_total={pre['total']}" in early[1]["message"]
    assert ok[0] is False and ok[1]["total"] == pre["total"]
    assert order_count(db) == 1


def test_over_budget_order_needs_a_second_confirmation(live_url, db):
    dish = pick_dish(db, min_price_paise=20000)

    async def fn(s):
        await call(s, "add_to_cart", dish_id=dish.id)
        pre = (await call(s, "preview_order"))[1]
        first = await call(s, "place_order", confirmation_id=pre["confirmation_id"])
        second = await call(s, "place_order", confirmation_id=pre["confirmation_id"], reconfirm_total=pre["total"])
        return pre, first, second
    pre, first, second = go(live_url, token_for(live_url, budget=100), fn)
    assert pre["reconfirm_reasons"] == ["OVER_BUDGET"]
    assert first[1]["code"] == "RECONFIRMATION_REQUIRED" and second[0] is False


def test_price_change_after_preview(live_url, db, restore_catalogue):
    dish = pick_dish(db)

    async def fn(s):
        await call(s, "add_to_cart", dish_id=dish.id)
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        db.get(Dish, dish.id).price_paise += 7000
        db.commit()
        return await call(s, "place_order", confirmation_id=conf)
    res = go(live_url, token_for(live_url), fn)
    assert res[1]["code"] == "PRICE_CHANGED" and order_count(db) == 0


def test_restaurant_closing_after_preview(live_url, db, restore_catalogue):
    from app.models import Restaurant
    dish = pick_dish(db)

    async def fn(s):
        await call(s, "add_to_cart", dish_id=dish.id)
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        db.get(Restaurant, dish.restaurant_id).is_open = False
        db.commit()
        return await call(s, "place_order", confirmation_id=conf)
    assert go(live_url, token_for(live_url), fn)[1]["code"] == "RESTAURANT_CLOSED"
    assert order_count(db) == 0


def test_concurrent_place_order_over_mcp_creates_one_order(live_url, db):
    token = token_for(live_url)

    async def fn():
        async with mcp_session(live_url, token) as s:
            await call(s, "add_to_cart", dish_id="D0001")
            conf = (await call(s, "preview_order"))[1]["confirmation_id"]

        async def attempt():
            async with mcp_session(live_url, token) as s2:
                return await call(s2, "place_order", confirmation_id=conf)
        return await asyncio.gather(*[attempt() for _ in range(8)])
    results = run(fn())
    assert [r[0] for r in results].count(False) == 1
    assert {r[1]["code"] for r in results if r[0]} == {"CONFIRMATION_ALREADY_USED"}
    assert order_count(db) == 1


def test_cancel_rules_over_mcp(live_url, db):
    from sqlalchemy import text

    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001")
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        oid = (await call(s, "place_order", confirmation_id=conf))[1]["order_id"]
        db.execute(text("UPDATE orders SET created_at = :t"), {"t": utcnow() - timedelta(seconds=70)})
        db.commit()
        return await call(s, "cancel_order", order_id=oid)
    is_error, err = go(live_url, token_for(live_url), fn)
    assert is_error and err["code"] == "ORDER_NOT_CANCELLABLE" and err["details"]["status"] == "PREPARING"
