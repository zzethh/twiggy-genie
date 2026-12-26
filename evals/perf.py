#!/usr/bin/env python
"""Local performance and reliability measurements of the real stack (embedded PostgreSQL, real sockets, rules provider).

    python evals/perf.py [--out evals/results/perf.json]

Everything runs against throwaway data in a temporary database: orders created here are not real. Latencies include HTTP, the
application and PostgreSQL on the same machine and NO network; they are not cloud numbers and not a throughput claim.
"""
import json
import platform
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner  # noqa: E402

WARMUP, N, CONC = 20, 200, 16


def pctl(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))]


def summarize(name, ms, errors, n_total, conc=1):
    return {"name": name, "requests": n_total, "concurrency": conc, "errors": errors, "error_rate": errors / n_total if n_total else 0,
            "p50_ms": round(statistics.median(ms), 1) if ms else None, "p95_ms": round(pctl(ms, .95), 1) if ms else None,
            "p99_ms": round(pctl(ms, .99), 1) if len(ms) >= 100 else None}


def timed(fn):
    t = time.perf_counter()
    try:
        ok = fn()
    except Exception:
        ok = False
    return (time.perf_counter() - t) * 1000, ok


def measure(name, fn, n=N, conc=1, warmup=WARMUP):
    for _ in range(warmup):
        timed(fn)
    results = []
    if conc == 1:
        results = [timed(fn) for _ in range(n)]
    else:
        with ThreadPoolExecutor(conc) as pool:
            results = list(pool.map(lambda _: timed(fn), range(n)))
    ms = [m for m, ok in results if ok]
    return summarize(name, ms, sum(1 for _, ok in results if not ok), n, conc)


def main() -> int:
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else Path(__file__).with_name("results") / "perf.json"
    base, stop = runner.boot_stack({"LLM_PROVIDER": "rules", "AGENT_RATE_LIMIT_REQUESTS": "0", "AUTH_RATE_LIMIT_REQUESTS": "0"})
    local = threading.local()

    def http():
        if not hasattr(local, "c"):
            local.c = httpx.Client(base_url=base, timeout=60)
        return local.c

    token = httpx.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Mumbai"}).json()["token"]
    H = {"Authorization": f"Bearer {token}"}
    rid = http().get("/api/restaurants", params={"city": "Mumbai", "limit": 1}, headers=H).json()["items"][0]["id"]
    mcp_h = {**H, "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}

    def mcp_call(tool, args):
        r = http().post("/mcp", headers=mcp_h, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
        return r.status_code == 200 and b'"isError":true' not in r.content.replace(b'"isError": true', b'"isError":true')

    session = {}

    def chat(message, sid=None, tok=None):
        r = http().post("/api/agent/chat", headers={"Authorization": f"Bearer {tok or token}"}, json={"message": message, "session_id": sid})
        return r.status_code == 200, (r.json() if r.status_code == 200 else {})

    def stream_first_and_full():
        t = time.perf_counter()
        with http().stream("POST", "/api/agent/chat/stream", headers=H, json={"message": "vegetarian biryani under 400"}) as r:
            first = None
            for line in r.iter_lines():
                if first is None and line.startswith("event:"):
                    first = (time.perf_counter() - t) * 1000
        return first, (time.perf_counter() - t) * 1000

    results = []
    results.append(measure("GET /api/restaurants (search)", lambda: http().get("/api/restaurants", params={"city": "Mumbai", "limit": 20}, headers=H).status_code == 200))
    results.append(measure("GET /api/restaurants/{id}/menu", lambda: http().get(f"/api/restaurants/{rid}/menu", headers=H).status_code == 200))
    results.append(measure("GET /api/cart", lambda: http().get("/api/cart", headers=H).status_code == 200))
    results.append(measure(f"GET /api/restaurants, {CONC} concurrent clients", lambda: http().get("/api/restaurants", params={"city": "Mumbai", "limit": 20}, headers=H).status_code == 200, n=400, conc=CONC))
    results.append(measure("MCP tools/call search_restaurants", lambda: mcp_call("search_restaurants", {"city": "Mumbai", "limit": 10}), n=100))
    results.append(measure("MCP tools/call get_menu", lambda: mcp_call("get_menu", {"restaurant_id": rid}), n=100))
    results.append(measure("agent: session creation (help)", lambda: chat("help")[0], n=100))
    ok, first = chat("vegetarian meals under 300")
    sid = first.get("session_id")
    results.append(measure("agent: full discovery reply (rules)", lambda: chat("vegetarian meals under 300", sid)[0], n=60, warmup=5))
    results.append(measure("GET session latest (recovery)", lambda: http().get(f"/api/agent/sessions/{sid}/latest", headers=H).status_code == 200, n=100))
    # SSE
    for _ in range(5):
        stream_first_and_full()
    firsts, fulls, err = [], [], 0
    for _ in range(40):
        try:
            a, b = stream_first_and_full()
            firsts.append(a)
            fulls.append(b)
        except Exception:
            err += 1
    results.append(summarize("SSE: time to first event", firsts, err, 40))
    results.append(summarize("SSE: complete discovery response", fulls, err, 40))

    # reliability: concurrent confirmations. 1) many "yes" on ONE preview. 2) many independent users each confirming at once.
    def new_user():
        return httpx.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Mumbai"}).json()["token"]

    def orders_of(tok):
        return len(httpx.get(f"{base}/api/orders", headers={"Authorization": f"Bearer {tok}"}).json()["items"])

    t1 = new_user()
    ok, pv = chat("chicken biryani for two", None, t1)
    n_same = 12
    with ThreadPoolExecutor(n_same) as pool:
        replies = list(pool.map(lambda _: chat("yes", pv["session_id"], t1), range(n_same)))
    placed = sum(1 for ok_, r in replies if ok_ and r.get("order"))
    busy = sum(1 for ok_, r in replies if not ok_)
    same = {"scenario": f"{n_same} simultaneous 'yes' on one preview", "orders_in_backend": orders_of(t1), "replies_with_an_order": placed,
            "http_errors_or_busy": busy, "duplicates": max(0, orders_of(t1) - 1)}
    users = [new_user() for _ in range(20)]
    previews = [chat("chicken biryani for two", None, u)[1] for u in users]
    with ThreadPoolExecutor(20) as pool:
        done = list(pool.map(lambda i: chat("yes", previews[i]["session_id"], users[i]), range(20)))
    per_user = [orders_of(u) for u in users]
    many = {"scenario": "20 users confirming at the same time", "orders_expected": 20, "orders_total": sum(per_user), "users_with_more_than_one": sum(1 for x in per_user if x > 1),
            "users_with_none": sum(1 for x in per_user if x == 0), "http_errors": sum(1 for ok_, _ in done if not ok_)}

    env = {"cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), platform.processor()),
           "cores": __import__("os").cpu_count(), "python": platform.python_version(), "provider": "rules (no model calls in these timings)",
           "database": "embedded PostgreSQL on the same machine", "network": "loopback only",
           "method": f"{WARMUP} warm-up requests discarded per measurement; sequential unless a concurrency is shown; one HTTP client per thread"}
    stop()
    out.write_text(json.dumps({"env": env, "latency": results, "concurrent_confirmations": [same, many]}, indent=1))
    print(json.dumps({"env": env}, indent=1))
    print(f"{'measurement':<48}{'n':>5}{'conc':>6}{'err':>5}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}")
    for r in results:
        print(f"{r['name']:<48}{r['requests']:>5}{r['concurrency']:>6}{r['errors']:>5}{r['p50_ms']!s:>9}{r['p95_ms']!s:>9}{r['p99_ms']!s:>9}")
    print(json.dumps([same, many], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
