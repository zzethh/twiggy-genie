import asyncio
import logging

import httpx

from mcp_helpers import call, mcp_session, run, token_for

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "raw", "version": "1"}}}
ACCEPT = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_missing_and_invalid_credentials_rejected_at_http_level(live_url):
    none = httpx.post(f"{live_url}/mcp", headers=ACCEPT, json=INIT)
    assert none.status_code == 401 and none.json()["error"]["code"] == "MISSING_CREDENTIALS"
    assert none.headers["www-authenticate"] == "Bearer"
    for header in ("Bearer tg_not-real", "Bearer", "Basic dXNlcjpwYXNz", "tg_raw_token_without_scheme"):
        res = httpx.post(f"{live_url}/mcp", headers={**ACCEPT, "Authorization": header}, json=INIT)
        assert res.status_code == 401, header
    assert httpx.post(f"{live_url}/mcp", headers={**ACCEPT, "Authorization": f"Bearer {token_for(live_url)}"}, json=INIT).status_code == 200


def test_real_client_with_bad_token_cannot_connect(live_url):
    async def go():
        try:
            async with mcp_session(live_url, "tg_forged"):
                return "connected"
        except BaseException as exc:  # the client surfaces the 401 as an exception group
            return type(exc).__name__
    assert run(go()) != "connected"


def test_each_user_sees_only_their_own_data_across_concurrent_sessions(live_url):
    tokens = [token_for(live_url, diet="nonveg") for _ in range(6)]
    dishes = ["D0001", "D0002", "D0006", "D0007", "D0011", "D0012"]  # distinct dishes of R001

    async def one(token, dish, qty):
        async with mcp_session(live_url, token) as s:
            await call(s, "add_to_cart", dish_id=dish, quantity=qty)
            await asyncio.sleep(0.05)  # interleave with the other users
            return (await call(s, "view_cart"))[1]

    async def go():
        return await asyncio.gather(*[one(t, d, i + 1) for i, (t, d) in enumerate(zip(tokens, dishes))])
    for i, cart in enumerate(run(go())):
        assert [(l["dish_id"], l["quantity"]) for l in cart["items"]] == [(dishes[i], i + 1)]


def test_no_identity_carries_over_between_sessions(live_url):
    a, b = token_for(live_url), token_for(live_url)

    async def go():
        async with mcp_session(live_url, a) as s:
            await call(s, "add_to_cart", dish_id="D0001")
        async with mcp_session(live_url, b) as s:
            return (await call(s, "view_cart"))[1]
    assert run(go())["is_empty"] is True


def test_token_never_appears_in_outputs_or_logs(live_url, caplog):
    caplog.set_level(logging.DEBUG)
    token = token_for(live_url)

    async def go():
        seen = []
        async with mcp_session(live_url, token) as s:
            for name, args in [("search_restaurants", {}), ("get_menu", {"restaurant_id": "R001"}),
                               ("add_to_cart", {"dish_id": "D0001"}), ("view_cart", {}), ("preview_order", {}),
                               ("place_order", {"confirmation_id": "cnf_bad"}), ("track_order", {}),
                               ("cancel_order", {"order_id": "ORD-NOPE"}), ("get_menu", {"restaurant_id": "R999"})]:
                res = await s.call_tool(name, args)
                seen.append(str(res.model_dump()))
        return seen
    outputs = run(go())
    assert not any(token in o for o in outputs)
    assert token not in caplog.text and "Bearer tg_" not in caplog.text


def test_cross_user_cart_orders_and_confirmations_are_isolated(live_url, db):
    alice, bob = token_for(live_url), token_for(live_url)

    async def go():
        out = {}
        async with mcp_session(live_url, alice) as s:
            await call(s, "add_to_cart", dish_id="D0001")
            _, pre = await call(s, "preview_order")
            out["conf"] = pre["confirmation_id"]
            _, order = await call(s, "place_order", confirmation_id=pre["confirmation_id"])
            out["order_id"] = order["order_id"]
            await call(s, "add_to_cart", dish_id="D0001")
            out["conf2"] = (await call(s, "preview_order"))[1]["confirmation_id"]
        async with mcp_session(live_url, bob) as s:
            out["bob_cart"] = (await call(s, "view_cart"))[1]
            out["bob_track"] = await call(s, "track_order", order_id=out["order_id"])
            out["bob_cancel"] = await call(s, "cancel_order", order_id=out["order_id"])
            out["bob_place"] = await call(s, "place_order", confirmation_id=out["conf2"])
            out["bob_recent"] = (await call(s, "track_order"))[1]
        async with mcp_session(live_url, alice) as s:
            out["alice_still_ok"] = await call(s, "place_order", confirmation_id=out["conf2"])
        return out
    out = run(go())
    assert out["bob_cart"]["is_empty"]
    assert out["bob_track"] == (True, out["bob_track"][1]) and out["bob_track"][1]["code"] == "ORDER_NOT_FOUND"
    assert out["bob_cancel"][1]["code"] == "ORDER_NOT_FOUND"
    assert out["bob_place"][1]["code"] == "CONFIRMATION_NOT_FOUND"
    assert out["bob_recent"]["recent_orders"] == []
    assert out["alice_still_ok"][0] is False  # Bob's attempt did not burn Alice's confirmation
