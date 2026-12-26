#!/usr/bin/env python3
"""End-to-end smoke test for a running Twiggy Genie (container or local). Standard library only.

    python3 deploy/smoke.py http://localhost:8000                    # full flow, writes .smoke-state.json
    python3 deploy/smoke.py http://localhost:8000 --after-restart    # after `docker compose restart`/down+up: data must persist

Needs EVAL_TOKEN_ENABLED=true (the default) so a throwaway user can be created. Exit code 0 only if every check passes.
"""
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

_POSITIONAL = [a for a in sys.argv[1:] if not a.startswith("--")]
BASE = (_POSITIONAL[0] if _POSITIONAL else "http://localhost:8000").rstrip("/")
CTX = ssl._create_unverified_context() if "--insecure" in sys.argv else None  # only for a local Caddy with its internal CA
STATE = Path(__file__).resolve().parent / ".smoke-state.json"
results: list[tuple[str, bool, str]] = []


def call(method, path, body=None, token=None, headers=None, raw=False, timeout=60):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={**({"Content-Type": "application/json"} if body is not None else {}),
                                          **({"Authorization": f"Bearer {token}"} if token else {}), **(headers or {})})
    try:
        res = urllib.request.urlopen(req, timeout=timeout, context=CTX)
    except urllib.error.HTTPError as exc:
        res = exc
    data = res.read()
    return res.status, res.headers, (data if raw else (json.loads(data) if data[:1] in (b"{", b"[") else data.decode(errors="replace")))


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail and not ok else ''}", flush=True)


def stream(token, message):
    req = urllib.request.Request(BASE + "/api/agent/chat/stream", method="POST", data=json.dumps({"message": message}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    res = urllib.request.urlopen(req, timeout=120, context=CTX)
    events, stamps, current = [], [], None
    for line in res:
        line = line.decode().rstrip("\n")
        if line.startswith("event:"):
            current = line.split(":", 1)[1].strip()
        elif line.startswith("data:") and current:
            events.append((current, json.loads(line.split(":", 1)[1])))
            stamps.append(time.perf_counter())
    return res.headers.get("Content-Type", ""), events, stamps


def main() -> int:
    after = "--after-restart" in sys.argv
    print(f"smoke test against {BASE}{' (after restart)' if after else ''}")
    s, _, body = call("GET", "/health/ready")
    check("health/ready", s == 200 and (body.get("status") == "ready" if isinstance(body, dict) else False), str(body)[:120])
    s, _, body = call("GET", "/health/live")
    check("health/live", s == 200 and isinstance(body, dict) and body.get("status") == "ok")
    if "--no-ui" in sys.argv:  # API-only server (no built frontend): check the headers on an API response instead
        s, h, _ = call("GET", "/api/cities")
    else:
        s, h, html = call("GET", "/")
        check("frontend HTML", s == 200 and "text/html" in h.get("Content-Type", "") and 'id="root"' in html)
        asset = re.search(r'src="(/assets/[^"]+\.js)"', html or "")
        check("static asset", bool(asset) and call("GET", asset.group(1), raw=True)[0] == 200)
    check("security headers", h.get("X-Content-Type-Options") == "nosniff" and h.get("X-Frame-Options") == "DENY"
          and "frame-ancestors 'none'" in (h.get("Content-Security-Policy") or "") and bool(h.get("X-Request-ID")))
    if BASE.startswith("https://"):
        check("HSTS over HTTPS", "max-age" in (h.get("Strict-Transport-Security") or ""))
    s, _, body = call("POST", "/api/nothing-here", {})
    check("unknown API path is a JSON 404", s == 404 and isinstance(body, dict))

    if after:
        if not STATE.exists():
            check("state file from the first run", False, str(STATE))
            return 1
        state = json.loads(STATE.read_text())
        s, _, orders = call("GET", "/api/orders", token=state["token"])
        ids = [o["id"] for o in orders["items"]] if s == 200 else []
        check("order survived the restart", state["order_id"] in ids, f"status {s}")
        s, _, track = call("GET", f"/api/orders/{state['order_id']}", token=state["token"])
        check("order readable after restart", s == 200 and track.get("id") == state["order_id"])
        return finish()

    s, _, tok = call("POST", "/api/eval/token", {"diet": "nonveg", "allergens": [], "city": "Mumbai"})
    check("demo token", s == 200 and "token" in tok, f"status {s} (is EVAL_TOKEN_ENABLED true?)")
    if s != 200:
        return finish()
    token = tok["token"]
    s, _, body = call("GET", "/api/cities")
    check("cities", s == 200 and "Mumbai" in body["cities"])
    s, _, rest = call("GET", "/api/restaurants?city=Mumbai&limit=5", token=token)
    check("restaurant listing", s == 200 and rest["items"], f"status {s}")
    rid = rest["items"][0]["id"] if s == 200 and rest["items"] else None
    s, _, menu = call("GET", f"/api/restaurants/{rid}/menu", token=token) if rid else (0, None, {})
    check("menu", s == 200, f"status {s}")
    s, _, cart = call("GET", "/api/cart", token=token)
    check("cart readable", s == 200 and cart["items"] == [])
    s, _, noauth = call("GET", "/api/cart")
    check("auth required", s in (401, 403))

    s, _, resp = call("POST", "/api/agent/chat", {"message": "chicken biryani for two"}, token=token)
    check("agent preview (no order yet)", s == 200 and resp.get("order_preview") and not resp.get("order"), str(resp)[:200])
    s, _, orders = call("GET", "/api/orders", token=token)
    check("no order before the yes", s == 200 and orders["items"] == [])
    s, _, resp2 = call("POST", "/api/agent/chat", {"message": "looks good", "session_id": resp.get("session_id")}, token=token)
    check("ambiguous reply places nothing", s == 200 and not resp2.get("order") and call("GET", "/api/orders", token=token)[2]["items"] == [])

    ctype, events, stamps = stream(token, "show me vegetarian dosa under 300")
    kinds = [k for k, _ in events]
    check("SSE content type", ctype.startswith("text/event-stream"), ctype)
    check("SSE event sequence", kinds[:1] == ["accepted"] and "result" in kinds and kinds[-1] == "done", str(kinds))
    check("SSE is incremental", len(stamps) >= 3 and stamps[-1] - stamps[0] > 0.0, f"{len(stamps)} events")

    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                                                          "clientInfo": {"name": "smoke", "version": "1"}}}
    mcp_headers = {"Accept": "application/json, text/event-stream"}
    s, _, _ = call("POST", "/mcp", init, headers=mcp_headers, raw=True)
    check("MCP rejects calls without a token", s in (401, 403), f"status {s}")
    s, _, raw = call("POST", "/mcp", init, token=token, headers=mcp_headers, raw=True)
    check("MCP initialize with the same token", s == 200 and b"serverInfo" in raw, f"status {s}")
    s, _, raw = call("POST", "/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, token=token, headers=mcp_headers, raw=True)
    tools = set(re.findall(rb'"name":\s*"([a-z_]+)"', raw))
    expected = {b"search_restaurants", b"get_menu", b"add_to_cart", b"view_cart", b"preview_order", b"place_order", b"track_order", b"cancel_order"}
    check("MCP exposes the eight tools", expected <= tools, str(sorted(tools)))

    s, _, resp3 = call("POST", "/api/agent/chat", {"message": "yes", "session_id": resp.get("session_id")}, token=token)
    order = resp3.get("order") or {}
    check("explicit yes places exactly one order", s == 200 and order.get("order_id"), str(resp3)[:200])
    s, _, orders = call("GET", "/api/orders", token=token)
    check("order stored once", s == 200 and len(orders["items"]) == 1)
    s, _, resp4 = call("POST", "/api/agent/chat", {"message": "yes", "session_id": resp.get("session_id")}, token=token)
    check("a repeated yes places nothing", s == 200 and not resp4.get("order") and len(call("GET", "/api/orders", token=token)[2]["items"]) == 1)
    s, _, track = call("GET", f"/api/orders/{order.get('order_id')}", token=token)
    check("order status readable", s == 200 and track.get("status"))
    if order.get("order_id"):
        STATE.write_text(json.dumps({"token": token, "order_id": order["order_id"]}))
        print(f"  (saved {STATE.name}; run again with --after-restart after restarting the stack)")
    return finish()


def finish() -> int:
    bad = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed" + (f"; FAILED: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
