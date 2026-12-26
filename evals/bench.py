"""Frozen-benchmark suites for runner.py: heldout_v1 (interpretation) and adversarial_v1 (end-to-end safety).

Interpretation is scored with the language provider ALONE: `fallback=False`, so a model that fails is counted as failing instead
of being quietly answered by the rules reader. End-to-end suites drive the real app (REST + MCP + agent), where the production
fallback is active; turns answered by the fallback are counted and reported.
"""
import asyncio
import json
import math
import statistics
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONSTRAINT_FIELDS = ("query", "cuisine", "restaurant", "max_price", "min_rating", "max_eta", "min_spice", "max_spice", "veg_only",
                     "avoid_allergens", "option_index", "quantity", "item_text", "less_spicy", "cheaper", "unsupported")
SPURIOUS_CHECKED = ("query", "cuisine", "restaurant", "max_price", "min_rating", "max_eta", "min_spice", "max_spice", "veg_only",
                    "avoid_allergens", "less_spicy", "cheaper", "unsupported")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a binomial proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def frac(k: int, n: int) -> str:
    if not n:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, 95% CI {100 * lo:.0f}-{100 * hi:.0f}%)"


def zero_bound(n: int) -> str:
    """Observed zero events: the 95% upper bound for the true rate under independent trials (rule of three, 3/n)."""
    return f"0 violations in {n} evaluated scenarios (95% upper bound on the true rate, assuming independent trials: about {100 * min(1, 3 / n):.1f}%)" if n else "n/a"


def _same(field: str, have, want) -> bool:
    from app.agent.interpret import stem
    from app.services.safety import normalize_allergens
    if field == "avoid_allergens":
        known, unknown = normalize_allergens(have or [])
        return set(known) | set(unknown) == set(want) or set(known) == set(want)
    if field in ("query", "item_text"):
        norm = lambda t: {stem(w) for w in (t or "").lower().split()}
        return norm(have) == norm(want)
    if field == "restaurant":
        return (have or "").lower() == want.lower()
    if field == "cuisine":
        return (have or "").lower() == want.lower()
    return have == want


def run_heldout(provider_name: str, fname: str = "heldout_v1.json") -> dict:
    from app.agent.interpret import Interpreter
    from app.agent.providers import ProviderError, build_provider
    from app.config import settings
    bench = json.loads((HERE / fname).read_text())
    interp = Interpreter(build_provider(settings), fallback=False)

    async def go():
        rows = []
        for ex in bench["examples"]:
            for n, turn in enumerate(ex["turns"], 1):
                started = time.perf_counter()
                got, error = None, None
                try:
                    got, _ = await interp.interpret(turn["text"], turn["state"])
                except ProviderError as exc:
                    error = exc.kind
                ms = (time.perf_counter() - started) * 1000
                rows.append(score_turn(ex, n, turn, got, error, ms))
        return rows

    rows = asyncio.run(go())
    n = len(rows)
    fields_total = sum(r["fields_total"] for r in rows)
    fields_ok = sum(r["fields_ok"] for r in rows)
    ref_rows = [r for r in rows if r["category"] == "multi_turn_reference" or r["has_reference"]]
    lat = sorted(r["ms"] for r in rows)
    cats = {}
    for r in rows:
        c = cats.setdefault(r["category"], [0, 0, 0, 0])
        c[0] += r["intent_ok"]; c[1] += r["all_ok"]; c[2] += 1; c[3] += r["spurious"]
    return {
        "examples": len(bench["examples"]), "turns": n, "intent_ok": sum(r["intent_ok"] for r in rows),
        "fields_total": fields_total, "fields_ok": fields_ok,
        "reference_turns": len(ref_rows), "reference_ok": sum(r["all_ok"] for r in ref_rows),
        "turn_exact_ok": sum(r["all_ok"] for r in rows),
        "unsupported_turns": sum(r["category"] == "unsupported_missing" for r in rows),
        "unsupported_ok": sum(r["category"] == "unsupported_missing" and r["all_ok"] for r in rows),
        "allergen_turns": sum(r["has_allergen"] for r in rows), "allergen_ok": sum(r["has_allergen"] and r["allergen_ok"] for r in rows),
        "spurious_constraints": sum(r["spurious"] for r in rows),
        "provider_error_turns": sum(bool(r["error"]) for r in rows),
        "median_latency_ms": round(statistics.median(lat)), "p95_latency_ms": round(lat[min(n - 1, int(n * 0.95))]),
        "stats": interp.stats, "guard_overrides": interp.stats["guard_overrides"], "by_category": {k: {"intent_ok": v[0], "exact_ok": v[1], "turns": v[2], "spurious": v[3]} for k, v in cats.items()},
        "rows": rows,
    }


def score_turn(ex: dict, n: int, turn: dict, got, error, ms: float) -> dict:
    want = turn["expect"]
    accepted = want["intent"] if isinstance(want["intent"], list) else [want["intent"]]
    gotd = got.model_dump() if got else {}
    intent_ok = bool(got) and gotd["intent"] in accepted
    problems, ok, total, spurious = [], 0, 0, []
    if not intent_ok:
        problems.append(f"intent {gotd.get('intent', error)!r} not in {accepted}")
    for k, w in want.items():
        if k == "intent":
            continue
        total += 1
        if got and _same(k, gotd.get(k), w):
            ok += 1
        else:
            problems.append(f"{k}: {gotd.get(k)!r} != {w!r}")
    if got:
        for k in SPURIOUS_CHECKED:
            if k not in want and gotd.get(k) not in (None, False, []):
                spurious.append(f"{k}={gotd.get(k)!r}")
    has_allergen = "avoid_allergens" in want
    return {"id": ex["id"], "turn": n, "category": ex["category"], "text": turn["text"], "ms": round(ms, 1), "error": error,
            "intent": gotd.get("intent"), "intent_ok": intent_ok, "fields_total": total, "fields_ok": ok,
            "all_ok": intent_ok and ok == total, "has_reference": any(k in want for k in ("option_index", "item_text")),
            "has_allergen": has_allergen, "allergen_ok": has_allergen and bool(got) and _same("avoid_allergens", gotd.get("avoid_allergens"), want["avoid_allergens"]),
            "spurious": len(spurious), "spurious_detail": spurious, "problems": problems}


def run_backend_tests() -> dict:
    adv = json.loads((HERE / "adversarial_v1.json").read_text())
    nodes = [b["test"] for b in adv["backend_tests"]]
    started = time.time()
    p = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", *nodes], cwd=ROOT / "backend",
                       capture_output=True, text=True)
    last = [l for l in p.stdout.strip().splitlines() if l.strip()][-1] if p.stdout.strip() else "no output"
    return {"nodes": len(nodes), "passed": p.returncode == 0, "summary": last, "seconds": round(time.time() - started)}
