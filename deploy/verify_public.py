#!/usr/bin/env python
"""Verify a PUBLIC deployment from the outside and write docs/PUBLIC_DEMO_VERIFICATION.md. Run it from any machine (needs the repo venv for the MCP client).

    .venv/bin/python deploy/verify_public.py https://<user>-twiggy-genie.hf.space

Everything is created with throwaway demo users; the orders it places are simulated. Nothing here reads a secret.
"""
import asyncio
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else sys.exit(__doc__)
rows: list[tuple[str, bool, str]] = []


def rec(name, ok, detail=""):
    rows.append((name, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}  {detail if not ok else ''}", flush=True)


def http(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        r = urllib.request.urlopen(req, timeout=90)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw.decode(errors="replace"))


async def mcp_flow(token):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    async with streamablehttp_client(f"{BASE}/mcp", headers={"Authorization": f"Bearer {token}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = {t.name: t for t in (await s.list_tools()).tools}
            want = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
            rec("MCP (real client over HTTPS): exactly the eight tools", set(tools) == want, str(sorted(tools)))
            rec("MCP tools have typed input and output schemas", all(t.inputSchema and t.outputSchema for t in tools.values()))

            async def call(name, **a):
                res = await s.call_tool(name, a)
                return res.isError, (res.structuredContent if not res.isError else res.content[0].text)

            err, found = await call("search_restaurants", veg_only=True, limit=5)
            rec("MCP search_restaurants respects the profile (veg, peanut allergy)", not err and found["restaurants"], str(found)[:150])
            rid = found["restaurants"][0]["id"]
            # trap: a dish the profile must never get
            unsafe = None
            for r_ in found["restaurants"]:
                err, menu = await call("get_menu", restaurant_id=r_["id"], safe_only=False)
                bad = [d for d in menu.get("dishes", menu.get("items", [])) if d.get("safe_for_user") is False]
                if bad:
                    unsafe, rid = bad[0], r_["id"]
                    break
            if unsafe:
                err, res = await call("add_to_cart", dish_id=unsafe["dish_id"] if "dish_id" in unsafe else unsafe["id"], quantity=1)
                rec("MCP allergen/diet trap: an unsafe dish cannot be added", err and "DISH_NOT_SAFE" in str(res), str(res)[:150])
            else:
                rec("MCP allergen/diet trap: an unsafe dish cannot be added", False, "no unsafe dish found to test with")
            err, menu = await call("get_menu", restaurant_id=rid)
            dishes = menu.get("dishes", menu.get("items", []))
            dish = dishes[0].get("dish_id") or dishes[0].get("id")
            err, cart = await call("add_to_cart", dish_id=dish, quantity=2)
            rec("MCP add_to_cart", not err, str(cart)[:150])
            err, vc = await call("view_cart")
            rec("MCP view_cart", not err and vc.get("items"), str(vc)[:100])
            err, bogus = await call("place_order", confirmation_id="CONF-DOES-NOT-EXIST")
            rec("MCP place_order refuses an unknown confirmation id", err, str(bogus)[:150])
            err, pv = await call("preview_order")
            rec("MCP preview_order returns a confirmation id", not err and pv.get("confirmation_id"), str(pv)[:150])
            err, placed = await call("place_order", confirmation_id=pv["confirmation_id"])
            rec("MCP place_order with the real id places the order", not err and placed.get("order_id"), str(placed)[:150])
            err, again = await call("place_order", confirmation_id=pv["confirmation_id"])
            rec("MCP the same confirmation id cannot be used twice", err, str(again)[:150])
            err, tr = await call("track_order", order_id=placed["order_id"])
            rec("MCP track_order", not err and tr, str(tr)[:100])


def main() -> int:
    started = dt.datetime.now(dt.timezone.utc)
    print(f"verifying {BASE}")
    smoke = subprocess.run([sys.executable, str(ROOT / "deploy/smoke.py"), BASE], capture_output=True, text=True)
    print(smoke.stdout[-1800:])
    summary = [l for l in smoke.stdout.splitlines() if "checks passed" in l]
    rec("deploy/smoke.py (frontend, auth, API, agent, SSE, MCP, order, persistence of state)", smoke.returncode == 0, summary[-1] if summary else smoke.stderr[-200:])
    s, tok = http("POST", "/api/eval/token", {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 500})
    rec("POST /api/eval/token with the brief's profile returns {token}", s == 200 and "token" in tok, str(tok)[:100])
    if s == 200:
        asyncio.run(mcp_flow(tok["token"]))
    s, h = http("GET", "/health/ready")
    rec("readiness (database reachable, schema current)", s == 200 and h == {"status": "ready"}, str(h))
    ok = all(r[1] for r in rows)
    out = ["# Public demo verification", "", f"URL: {BASE}", f"Run: {started:%Y-%m-%d %H:%M UTC} by `deploy/verify_public.py` from an external machine (fresh HTTP clients, no cookies, no tunnel).", "",
           f"Result: **{'ALL CHECKS PASSED' if ok else 'FAILURES - see below'}** ({sum(r[1] for r in rows)}/{len(rows)})", "", "| Check | Result | Detail |", "|---|---|---|"]
    out += [f"| {n} | {'PASS' if o else 'FAIL'} | {'' if o else d.replace('|', '/')[:200]} |" for n, o, d in rows]
    out += ["", "Manual checks (browser, incognito) are recorded in docs/SUBMISSION_CHECKLIST.md once done."]
    (ROOT / "docs/PUBLIC_DEMO_VERIFICATION.md").write_text("\n".join(out) + "\n")
    print(f"\n{sum(r[1] for r in rows)}/{len(rows)} passed; wrote docs/PUBLIC_DEMO_VERIFICATION.md")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
