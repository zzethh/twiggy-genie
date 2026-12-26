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
FILES = ["heldout_v1.json", "adversarial_v1.json", "heldout_v2.json"]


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
        ids = [e["id"] for e in data.get("examples", data.get("scenarios", []))]
        if len(ids) != len(set(ids)):
            bad.append(f"{name}: duplicate ids")
        if known.get(name) != sha(name):
            bad.append(f"{name}: checksum does not match CHECKSUMS.sha256 (benchmark changed after freeze)")
    held = json.loads((HERE / "heldout_v1.json").read_text())["examples"]
    if len(held) != 50:
        bad.append(f"heldout_v1 has {len(held)} examples, expected 50")
    held2 = json.loads((HERE / "heldout_v2.json").read_text())["examples"]
    if len(held2) != 30:
        bad.append(f"heldout_v2 has {len(held2)} examples, expected 30")
    adv = json.loads((HERE / "adversarial_v1.json").read_text())
    if len(adv["scenarios"]) + len(adv["backend_tests"]) < 25:
        bad.append("adversarial_v1 has fewer than 25 scenarios")
    return bad


if __name__ == "__main__":
    if "--write" in sys.argv:
        (HERE / "CHECKSUMS.sha256").write_text("".join(f"{sha(n)}  {n}\n" for n in FILES))
        print((HERE / "CHECKSUMS.sha256").read_text(), end="")
    else:
        found = problems()
        print("\n".join(found) or "benchmarks valid and unchanged since freeze")
        sys.exit(1 if found else 0)
