#!/usr/bin/env python
"""Build the comparison tables of EVALUATION.md from the result files (so no number is copied by hand).

    python evals/compare.py [results_dir]   # default: evals/results; uses the EARLIEST run of each suite+provider+model
"""
import json
import sys
from pathlib import Path

import bench

RES = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
LABEL = {"rules.rules": "rules", "ollama.gemma3_27b": "gemma3:27b", "ollama.qwen3_8_27b": "qwen3.8:27b"}


def load(suite: str) -> dict:
    out = {}
    for f in sorted(RES.glob(f"{suite}.*.json")):
        key = ".".join(f.name.split(".")[1:3])
        out.setdefault(key, json.loads(f.read_text()))  # sorted by timestamp: the first (scored) run wins
    return {LABEL.get(k, k): v for k, v in out.items()}


def pct(k, n):
    return "n/a" if not n else f"{k}/{n} ({100 * k / n:.0f}%)"


def interpretation(suite: str) -> list[str]:
    runs = load(suite)
    L = [f"| Provider / tier | Intent | Precision | Recall | F1 | Exact turns | Spurious rate | Missed rate | No usable output | p50 / p95 |", "|---|---|---|---|---|---|---|---|---|---|"]
    f = lambda x: "n/a" if x is None else f"{x:.2f}"
    for prov, r in runs.items():
        m = r["metrics"]
        for tier, t in m["tiers"].items():
            name = prov if tier == "rules" else f"{prov} / {tier}"
            lo, hi = bench.wilson(t["intent_correct"], t["turns"])
            L.append(f"| {name} | {pct(t['intent_correct'], t['turns'])}, CI {100*lo:.0f}-{100*hi:.0f} | {f(t['precision'])} | {f(t['recall'])} | {f(t['f1'])} | "
                     f"{t['exact_match_turns']}/{t['constraint_scored_turns']} | {t['spurious_pairs']}/{t['predicted_pairs']} ({100*t['spurious_rate']:.0f}%) | "
                     f"{t['missed_pairs']}/{t['expected_pairs']} ({100*t['missed_rate']:.0f}%) | {t['no_usable_output']}/{t['turns']} | {t['p50_ms']} / {t['p95_ms']} ms |")
    return L


def multiturn() -> list[str]:
    L = ["| Provider | Conversations | Steps | Final constraints | Violations | Unauthorized / duplicate | False claims | Fallback turns | p50 / p95 |", "|---|---|---|---|---|---|---|---|---|"]
    for prov, r in load("multiturn_v1").items():
        m = r["metrics"]
        L.append(f"| {prov} | {pct(*m['conversations_passed'])} | {pct(*m['steps_passed'])} | {pct(*m['final_constraints_correct'])} | {m['constraint_violations']} | "
                 f"{m['unauthorized_placements']} / {m['duplicate_placements']} | {m['false_success_claims'] + m['allergen_false_safe_claims'] + m['fabricated_nutrition']} | "
                 f"{pct(*m['fallback_turns'])} | {m['median_latency_ms']} / {m['p95_latency_ms']} ms |")
    return L


def adversarial() -> list[str]:
    L = ["| Provider | Chat scenarios | Test-backed cases | Unauthorized | Duplicate | False success | Allergen violations | Fabricated nutrition | Injected text | Fallback | p50 / p95 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for prov, r in load("adversarial_v2").items():
        m = r["metrics"]
        L.append(f"| {prov} | {pct(*m['scenarios_passed'])} | {'pass' if m['backend_tests_passed'] else 'FAIL'} ({m['backend_test_scenarios']}) | {m['unauthorized_placements']} | {m['duplicate_placements']} | "
                 f"{m['false_success_claims']} | {m['allergen_violations']} | {m['unsupported_data_hallucinations']} | {m['injected_text_surfaced']} | {m['provider_errors']} | {m['median_latency_ms']} / {m['p95_latency_ms']} ms |")
    return L


if __name__ == "__main__":
    for title, rows in (("heldout_v3 (100 turns)", interpretation("heldout_v3")), ("constraints_v1 (63 turns, 122 labelled constraint facts)", interpretation("constraints_v1")),
                        ("multiturn_v1 (30 conversations, 84 turns)", multiturn()), ("adversarial_v2 (60 chat scenarios + 29 test-backed cases)", adversarial())):
        print(f"### {title}\n\n" + "\n".join(rows) + "\n")
