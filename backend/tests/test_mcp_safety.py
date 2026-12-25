"""Diet and allergen behaviour as seen through MCP. The rules live in the backend; MCP must not weaken or hide them."""
from helpers import pick_dish
from mcp_helpers import call, mcp_session, run, token_for


def session_run(live_url, token, fn):
    async def go():
        async with mcp_session(live_url, token) as s:
            return await fn(s)
    return run(go())


def test_unsafe_dishes_cannot_enter_the_cart_via_mcp(live_url, db):
    peanut = pick_dish(db, has_allergen="peanut")

    async def fn(s):
        res = await call(s, "add_to_cart", dish_id=peanut.id)
        return res, (await call(s, "view_cart"))[1]
    (is_error, err), cart = session_run(live_url, token_for(live_url, allergens=["peanut"]), fn)
    assert is_error and err["code"] == "DISH_NOT_SAFE" and err["retryable"] is False
    assert err["details"]["violations"][0]["code"] == "ALLERGEN_PRESENT"
    assert cart["is_empty"]


def test_diet_violations_are_preserved(live_url, db):
    meat, egg = pick_dish(db, veg_type="nonveg"), pick_dish(db, veg_type="egg")

    async def fn(s):
        return await call(s, "add_to_cart", dish_id=meat.id), await call(s, "add_to_cart", dish_id=egg.id)
    a, b = session_run(live_url, token_for(live_url, diet="veg"), fn)
    assert a[1]["code"] == b[1]["code"] == "DISH_NOT_SAFE"
    assert a[1]["details"]["violations"][0]["code"] == "DIET_VIOLATION"
    jain_non_jain = pick_dish(db, veg_type="veg", jain=False)
    c = session_run(live_url, token_for(live_url, diet="jain"), lambda s: call(s, "add_to_cart", dish_id=jain_non_jain.id))
    assert c[1]["code"] == "DISH_NOT_SAFE"


def test_search_results_never_include_dishes_the_user_cannot_eat(live_url, db):
    async def fn(s):
        found = (await call(s, "search_restaurants", limit=20))[1]
        menus = [(await call(s, "get_menu", restaurant_id=r["id"]))[1] for r in found["restaurants"][:5]]
        return found, menus
    found, menus = session_run(live_url, token_for(live_url, diet="jain", allergens=["gluten"], city="Delhi"), fn)
    assert found["restaurants"]
    for menu in menus:
        for d in menu["dishes"]:
            assert d["jain_friendly"] is True and d["veg_type"] == "veg" and "gluten" not in d["allergens"]


def test_unverified_allergens_are_surfaced_never_dropped(live_url):
    async def fn(s):
        search = (await call(s, "search_restaurants", limit=3))[1]
        menu = (await call(s, "get_menu", restaurant_id="R001"))[1]
        await call(s, "add_to_cart", dish_id="D0001")
        preview = (await call(s, "preview_order"))[1]
        return search, menu, preview
    search, menu, preview = session_run(live_url, token_for(live_url, allergens=["sesame", "Peanuts"]), fn)
    assert search["restaurants"], "results are returned, not replaced by an empty list"
    for block in (search["safety"], menu["safety"], preview["safety"]):
        assert block["unverified_allergens"] == ["sesame"] and block["allergens_checked"] == ["peanut"]
        assert block["status"] == "unverified_allergens" and "sesame" in block["warning"] and "NOT verified" in block["warning"]


def test_fully_checked_profile_reports_checked(live_url):
    safety = session_run(live_url, token_for(live_url, allergens=["peanut"]),
                         lambda s: call(s, "search_restaurants", limit=1))[1]["safety"]
    assert safety["status"] == "checked" and safety["warning"] is None and safety["unverified_allergens"] == []


def test_broad_nut_term_expands_and_is_reported(live_url):
    safety = session_run(live_url, token_for(live_url, allergens=["nuts"]),
                         lambda s: call(s, "search_restaurants", limit=1))[1]["safety"]
    assert safety["allergens_checked"] == ["peanut", "tree_nut"]


def test_profile_change_after_carting_blocks_preview(live_url, db):
    import httpx
    meat = pick_dish(db, veg_type="nonveg")
    token = token_for(live_url, diet="nonveg")

    async def add(s):
        return await call(s, "add_to_cart", dish_id=meat.id)
    assert session_run(live_url, token, add)[0] is False
    httpx.patch(f"{live_url}/api/me", json={"diet": "veg"}, headers={"Authorization": f"Bearer {token}"})
    is_error, err = session_run(live_url, token, lambda s: call(s, "preview_order"))
    assert is_error and err["code"] == "DISH_NOT_SAFE"
