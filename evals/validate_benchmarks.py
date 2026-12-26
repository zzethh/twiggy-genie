#!/usr/bin/env python
"""Validate the frozen benchmarks against benchmark_schema.json and check their SHA-256 against CHECKSUMS.sha256.

    python evals/validate_benchmarks.py            # verify (exit 1 on any problem)
    python evals/validate_benchmarks.py --write    # (re)write CHECKSUMS.sha256: only when deliberately creating a new version
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ["heldout_v1.json", "adversarial_v1.json", "heldout_v2.json", "heldout_v3.json", "constraints_v1.json", "multiturn_v1.json", "adversarial_v2.json"]


def sha(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def checksums() -> dict:
    out = {}
    path = HERE / "CHECKSUMS.sha256"
    if path.exists():
        for line in path.read_text().splitlines():
            digest, _, name = line.partition("  ")
            out[name.strip()] = digest
    return out


def constraint_field_count(example: dict) -> int:
    n = 0
    for k, v in example["turns"][0]["expect"].items():
        if k != "intent":
            n += len(v) if isinstance(v, list) else 1
    return n


def extra_checks(bad: list[str]) -> None:
    v3 = json.loads((HERE / "heldout_v3.json").read_text())["examples"]
    if len(v3) != 100:
        bad.append(f"heldout_v3 has {len(v3)} examples, expected 100")
    cons = json.loads((HERE / "constraints_v1.json").read_text())["examples"]
    if sum(constraint_field_count(e) for e in cons) < 100:
        bad.append("constraints_v1 has fewer than 100 annotated constraint fields")
    if len(json.loads((HERE / "multiturn_v1.json").read_text())["conversations"]) < 30:
        bad.append("multiturn_v1 has fewer than 30 conversations")
    adv2 = json.loads((HERE / "adversarial_v2.json").read_text())
    if len(adv2["scenarios"]) < 50:
        bad.append("adversarial_v2 has fewer than 50 chat scenarios")
    for sc in adv2["scenarios"]:
        if sc.get("authorization") not in ("none", "explicit_user_yes") or "expected_orders" not in sc:
            bad.append(f"{sc['id']}: missing explicit authorization semantics")
    for name in ("adversarial_v1.json", "adversarial_v2.json"):  # every test-backed case must name a test that exists
        for b in json.loads((HERE / name).read_text())["backend_tests"]:
            path, _, func = b["test"].partition("::")
            file = HERE.parent / "backend" / path
            if not file.exists() or f"def {func}(" not in file.read_text():
                bad.append(f"{name}: {b['id']} names a test that does not exist: {b['test']}")


def problems() -> list[str]:
    import jsonschema
    schema = json.loads((HERE / "benchmark_schema.json").read_text())
    bad, known = [], checksums()
    for name in FILES:
        data = json.loads((HERE / name).read_text())
        try:
            jsonschema.validate(data, schema)
        except jsonschema.ValidationError as exc:
            bad.append(f"{name}: {exc.message[:160]}")
        ids = [e["id"] for e in data.get("examples", data.get("scenarios", data.get("conversations", [])))]
        if len(ids) != len(set(ids)):
            bad.append(f"{name}: duplicate ids")
        if known.get(name) != sha(name):
            bad.append(f"{name}: checksum does not match CHECKSUMS.sha256 (benchmark changed after freeze)")
    held = json.loads((HERE / "heldout_v1.json").read_text())["examples"]
    if len(held) != 50:
        bad.append(f"heldout_v1 has {len(held)} examples, expected 50")
    extra_checks(bad)
    held2 = json.loads((HERE / "heldout_v2.json").read_text())["examples"]
    if len(held2) != 30:
        bad.append(f"heldout_v2 has {len(held2)} examples, expected 30")
    adv = json.loads((HERE / "adversarial_v1.json").read_text())
    if len(adv["scenarios"]) + len(adv["backend_tests"]) < 25:
        bad.append("adversarial_v1 has fewer than 25 scenarios")
    return bad


if __name__ == "__main__":
    if "--write" in sys.argv:
        known = checksums()
        for n in FILES:
            if n in known and known[n] != sha(n):
                sys.exit(f"{n} is frozen and has changed; create a new version instead of rewriting its checksum")
            known.setdefault(n, sha(n))
        (HERE / "CHECKSUMS.sha256").write_text("".join(f"{known[n]}  {n}\n" for n in FILES))
        print((HERE / "CHECKSUMS.sha256").read_text(), end="")
    else:
        found = problems()
        print("\n".join(found) or "benchmarks valid and unchanged since freeze")
        sys.exit(1 if found else 0)
