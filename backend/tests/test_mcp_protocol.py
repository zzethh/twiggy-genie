import httpx

from mcp_helpers import call, mcp_session, run, token_for

REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
            "track_order", "cancel_order"}


def test_exactly_the_eight_required_tools_with_typed_schemas(live_url):
    async def go():
        async with mcp_session(live_url, token_for(live_url)) as s:
            return (await s.list_tools()).tools
    tools = run(go())
    assert {t.name for t in tools} == REQUIRED and len(tools) == 8
    for t in tools:
        assert t.description and len(t.description) > 20, t.name
        assert t.inputSchema["type"] == "object", t.name
        assert t.outputSchema and t.outputSchema["type"] == "object", t.name
    by = {t.name: t for t in tools}
    assert by["place_order"].inputSchema["required"] == ["confirmation_id"]
    assert by["get_menu"].inputSchema["required"] == ["restaurant_id"]
    assert by["cancel_order"].inputSchema["required"] == ["order_id"]
    assert "required" not in by["view_cart"].inputSchema or by["view_cart"].inputSchema["required"] == []
    assert "confirmation_id" in by["preview_order"].outputSchema["properties"]
    assert "order_id" in by["place_order"].outputSchema["properties"]


def test_no_tool_accepts_credentials_or_user_ids(live_url):
    async def go():
        async with mcp_session(live_url, token_for(live_url)) as s:
            return (await s.list_tools()).tools
    banned = {"token", "api_key", "apikey", "authorization", "bearer", "password", "user_id", "user", "email"}
    for t in run(go()):
        assert not banned & set(t.inputSchema["properties"]), t.name


def test_initialize_reports_server_and_instructions(live_url):
    async def go():
        async with mcp_session(live_url, token_for(live_url)) as s:
            return await s.initialize()
    info = run(go())
    assert info.serverInfo.name == "Twiggy"
    assert "explicit" in info.instructions and "untrusted" in info.instructions


def test_unknown_tool_and_bad_arguments_are_errors_not_crashes(live_url):
    token = token_for(live_url)

    async def go():
        async with mcp_session(live_url, token) as s:
            out = {}
            out["unknown"] = await call(s, "drop_all_tables")
            out["missing"] = await call(s, "get_menu")
            out["bad_type"] = await call(s, "add_to_cart", dish_id="D0001", quantity="two")
            out["too_many"] = await call(s, "add_to_cart", dish_id="D0001", quantity=999)
            out["traversal"] = await call(s, "get_menu", restaurant_id="../me")
            out["traversal_order"] = await call(s, "track_order", order_id="../../api/me")
            out["bad_mode"] = await call(s, "add_to_cart", dish_id="D0001", mode="nuke")
            out["after"] = await call(s, "view_cart")  # session still healthy
            return out
    out = run(go())
    for key in ("unknown", "missing", "bad_type", "too_many", "traversal", "traversal_order", "bad_mode"):
        assert out[key][0] is True, key
    assert out["after"][0] is False and out["after"][1]["is_empty"] is True  # nothing was added by the bad calls


def test_streamable_http_endpoint_is_exactly_mcp(live_url):
    token = token_for(live_url)
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "raw", "version": "1"}}}
    assert httpx.post(f"{live_url}/mcp", headers=h, json=init).status_code == 200
    assert httpx.post(f"{live_url}/mcp-other", headers=h, json=init).status_code == 404
