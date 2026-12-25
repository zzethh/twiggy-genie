"""Each of the eight tools through a real MCP client against the real backend."""
from sqlalchemy import func, select

from app.models import Order

from helpers import closed_restaurant_dish, pick_dish
from mcp_helpers import call, mcp_session, run, token_for


def with_session(live_url, token, fn):
    async def go():
        async with mcp_session(live_url, token) as s:
            return await fn(s)
    return run(go())


# ---- search_restaurants -----------------------------------------------------------------------
def test_search_restaurants_filters_and_shape(live_url):
    async def fn(s):
        ok, res = await call(s, "search_restaurants", cuisine="chinese", min_rating=4, max_eta_minutes=60, limit=5)
        assert not ok
        assert 0 < len(res["restaurants"]) <= 5 and res["total"] >= len(res["restaurants"])
        for r in res["restaurants"]:
            assert r["cuisine"] == "Chinese" and r["rating"] >= 4 and r["is_open"] and r["eta_minutes"] <= 60
        assert (await call(s, "search_restaurants", query="zzzz-none"))[1]["restaurants"] == []
        return res
    with_session(live_url, token_for(live_url, city="Mumbai"), fn)


def test_search_price_and_veg_filters(live_url):
    async def fn(s):
        res = (await call(s, "search_restaurants", veg_only=True, max_price=120, limit=20))[1]
        assert res["restaurants"], "Pune-like cities have cheap dishes"
        assert (await call(s, "search_restaurants", max_price=1))[1]["restaurants"] == []
        bad = await call(s, "search_restaurants", min_rating=9)
        assert bad[0] is True
    with_session(live_url, token_for(live_url, city="Pune"), fn)


def test_search_closed_restaurants_listed_only_when_asked(live_url):
    async def fn(s):
        default = {r["id"] for r in (await call(s, "search_restaurants", limit=20))[1]["restaurants"]}
        with_closed = (await call(s, "search_restaurants", include_closed=True, limit=20))[1]["restaurants"]
        return default, with_closed
    default, with_closed = with_session(live_url, token_for(live_url, city="Bengaluru"), fn)
    assert "R013" not in default
    assert any(r["id"] == "R013" and r["is_open"] is False for r in with_closed)


# ---- get_menu ---------------------------------------------------------------------------------
def test_get_menu_hides_unsafe_by_default_and_counts_them(live_url):
    async def fn(s):
        safe = (await call(s, "get_menu", restaurant_id="R001"))[1]
        everything = (await call(s, "get_menu", restaurant_id="R001", safe_only=False))[1]
        return safe, everything
    safe, everything = with_session(live_url, token_for(live_url, diet="veg", allergens=["dairy"]), fn)
    assert all(d["safe_for_user"] for d in safe["dishes"])
    assert safe["hidden_unsafe_count"] > 0 and len(safe["dishes"]) + safe["hidden_unsafe_count"] == 25
    assert len(everything["dishes"]) == 25 and everything["hidden_unsafe_count"] == 0
    unsafe = [d for d in everything["dishes"] if not d["safe_for_user"]]
    assert unsafe and all(d["violations"] for d in unsafe)
    assert {"id", "name", "price", "allergens", "spice_level"} <= set(safe["dishes"][0])


def test_get_menu_unknown_restaurant(live_url):
    async def fn(s):
        return await call(s, "get_menu", restaurant_id="R999")
    is_error, err = with_session(live_url, token_for(live_url), fn)
    assert is_error and err["code"] == "RESTAURANT_NOT_FOUND" and err["retryable"] is False


def test_menu_prices_are_rupees_matching_dataset(live_url):
    async def fn(s):
        return (await call(s, "get_menu", restaurant_id="R001", safe_only=False))[1]
    menu = with_session(live_url, token_for(live_url), fn)
    d1 = next(d for d in menu["dishes"] if d["id"] == "D0001")
    assert d1["price"] == 343.0 and d1["name"] == "Mysore Masala Dosa"


# ---- add_to_cart / view_cart ------------------------------------------------------------------
def test_cart_add_set_remove_clear_and_versions(live_url):
    async def fn(s):
        v = (await call(s, "view_cart"))[1]
        assert v["is_empty"] and v["items"] == [] and v["total"] == 0
        c = (await call(s, "add_to_cart", dish_id="D0001", quantity=1))[1]
        assert c["items"][0]["quantity"] == 1 and c["cart_version"] == v["cart_version"] + 1
        c = (await call(s, "add_to_cart", dish_id="D0001", quantity=1))[1]
        assert c["items"][0]["quantity"] == 2 and c["total"] == 686.0
        c = (await call(s, "add_to_cart", dish_id="D0001", quantity=3, mode="set"))[1]  # "make it three"
        assert c["items"][0]["quantity"] == 3 and len(c["items"]) == 1
        c = (await call(s, "add_to_cart", dish_id="D0006", quantity=2, mode="set"))[1]  # set on a new dish adds it
        assert {i["dish_id"]: i["quantity"] for i in c["items"]} == {"D0001": 3, "D0006": 2}
        c = (await call(s, "add_to_cart", dish_id="D0001", quantity=0, mode="set"))[1]
        assert [i["dish_id"] for i in c["items"]] == ["D0006"]
        c = (await call(s, "add_to_cart", mode="clear"))[1]
        assert c["is_empty"] and c["restaurant"] is None
        return await call(s, "add_to_cart", dish_id="D0001", mode="set", quantity=0)  # no-op, not an error
    ok, res = with_session(live_url, token_for(live_url), fn)
    assert ok is False and res["is_empty"]


def test_cart_argument_and_backend_errors(live_url, db):
    closed = closed_restaurant_dish(db)

    async def fn(s):
        out = {}
        out["no_dish"] = await call(s, "add_to_cart")
        out["zero_add"] = await call(s, "add_to_cart", dish_id="D0001", quantity=0)
        out["unknown"] = await call(s, "add_to_cart", dish_id="D9999")
        out["closed"] = await call(s, "add_to_cart", dish_id=closed.id)
        out["view"] = (await call(s, "view_cart"))[1]
        return out
    out = with_session(live_url, token_for(live_url, city="Bengaluru"), fn)
    assert out["no_dish"][1]["code"] == "INVALID_ARGUMENTS"
    assert out["zero_add"][1]["code"] == "INVALID_QUANTITY"
    assert out["unknown"][1]["code"] == "DISH_NOT_FOUND"
    assert out["closed"][1]["code"] == "RESTAURANT_CLOSED"
    assert out["view"]["is_empty"]


def test_second_restaurant_is_rejected_and_cart_kept(live_url, db):
    first = pick_dish(db)
    other = pick_dish(db, skip=40)
    assert first.restaurant_id != other.restaurant_id

    async def fn(s):
        await call(s, "add_to_cart", dish_id=first.id, quantity=2)
        rejected = await call(s, "add_to_cart", dish_id=other.id)
        kept = (await call(s, "view_cart"))[1]
        await call(s, "add_to_cart", mode="clear")
        switched = await call(s, "add_to_cart", dish_id=other.id)
        return rejected, kept, switched
    rejected, kept, switched = with_session(live_url, token_for(live_url), fn)
    assert rejected[1]["code"] == "CART_RESTAURANT_MISMATCH"
    assert kept["restaurant"]["id"] == first.restaurant_id and kept["items"][0]["quantity"] == 2
    assert switched[0] is False and switched[1]["restaurant"]["id"] == other.restaurant_id


def test_repeated_dish_names_are_told_apart_by_id(live_url):
    async def fn(s):
        c = (await call(s, "add_to_cart", dish_id="D0004"))[1]  # second "Rava Upma" of R001, cheaper variant
        return c
    c = with_session(live_url, token_for(live_url, diet="veg"), fn)
    assert [(i["dish_id"], i["unit_price"]) for i in c["items"]] == [("D0004", 286.0)]


# ---- preview_order / place_order / track_order / cancel_order ---------------------------------
def test_preview_does_not_place_an_order_and_shapes_result(live_url, db):
    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001", quantity=2)
        ok, p = await call(s, "preview_order")
        cart = (await call(s, "view_cart"))[1]
        recent = (await call(s, "track_order"))[1]["recent_orders"]
        return ok, p, cart, recent
    ok, p, cart, recent = with_session(live_url, token_for(live_url), fn)
    assert ok is False and p["confirmation_id"].startswith("cnf_") and p["total"] == 686.0
    assert p["items"][0]["line_total"] == 686.0 and p["requires_reconfirmation"] is False
    assert "place_order" in p["next_step"] and "explicit" in p["next_step"]
    assert cart["items"] and recent == []  # still in the cart, no order exists
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Order)) == 0


def test_preview_empty_cart_is_an_error(live_url):
    async def fn(s):
        return await call(s, "preview_order")
    assert with_session(live_url, token_for(live_url), fn)[1]["code"] == "EMPTY_CART"


def test_place_without_valid_confirmation_is_rejected(live_url, db):
    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001")
        return [await call(s, "place_order"), await call(s, "place_order", confirmation_id=""),
                await call(s, "place_order", confirmation_id="cnf_invented")]
    missing, empty, invented = with_session(live_url, token_for(live_url), fn)
    assert missing[0] and empty[0]
    assert invented[1]["code"] == "CONFIRMATION_NOT_FOUND"
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Order)) == 0


def test_track_and_cancel(live_url):
    async def fn(s):
        await call(s, "add_to_cart", dish_id="D0001")
        conf = (await call(s, "preview_order"))[1]["confirmation_id"]
        placed = (await call(s, "place_order", confirmation_id=conf))[1]
        tracked = (await call(s, "track_order", order_id=placed["order_id"]))[1]
        recent = (await call(s, "track_order"))[1]
        cancelled = await call(s, "cancel_order", order_id=placed["order_id"])
        again = await call(s, "cancel_order", order_id=placed["order_id"])
        missing = await call(s, "track_order", order_id="ORD-NOPE")
        return placed, tracked, recent, cancelled, again, missing
    placed, tracked, recent, cancelled, again, missing = with_session(live_url, token_for(live_url), fn)
    assert placed["status"] == "PLACED" and placed["order_id"].startswith("ORD-")
    assert tracked["order"]["order_id"] == placed["order_id"] and tracked["recent_orders"] == []
    assert [o["order_id"] for o in recent["recent_orders"]] == [placed["order_id"]] and recent["order"] is None
    assert cancelled[0] is False and cancelled[1]["status"] == "CANCELLED"
    assert again[1]["code"] == "ORDER_ALREADY_CANCELLED" and missing[1]["code"] == "ORDER_NOT_FOUND"
