"""Trials ledger (MS-071, ADR-094): every pre-registered test, counted.

A best result means little without the number of tries behind it. `research/trials_registry.json`
lists every registered rule that can produce a claim (hand-entered from PREREGISTRATION.md and
checked against its headings by tests/test_trials.py). This module summarizes it for /research:

- tests registered and run, claims made, claims confirmed on held-out data;
- how many claims a world with no real effects would produce by chance;
- for the systems catalogs, the best t that N zero-edge systems produce by luck alone.

    python -m marketscope_research.trials            # writes apps/web/lib/generated/trials-ledger.json
    python -m marketscope_research.trials --check    # fails if the generated file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from .lake import store

REGISTRY = store.REPO / "research/trials_registry.json"
GENERATED = store.REPO / "apps/web/lib/generated/trials-ledger.json"
# A claim needs its 95% interval to exclude the threshold in the registered direction: under no real
# effect that happens 2.5% of the time per test (before any Holm adjustment, so an upper bound).
ALPHA_ONE_SIDED = 0.025
SIMS = 200_000
SEED = 2026


def load(path: Path = REGISTRY) -> dict:
    return json.loads(path.read_text())


def best_of_null(n: int, sims: int = SIMS, seed: int = SEED) -> dict:
    """The largest of n independent zero-effect z statistics: its median and 95th percentile.
    Overlapping systems are positively correlated, which lowers these numbers: an upper bound."""
    rng = np.random.default_rng(seed)
    best = rng.standard_normal((sims, n)).max(axis=1)
    med, p95 = np.quantile(best, [0.5, 0.95])
    return {"median": round(float(med), 2), "p95": round(float(p95), 2)}


def summarize(reg: dict) -> dict:
    tests = reg["tests"]
    run = [t for t in tests if t["run"]]
    claims = [t for t in run if t["claim"]]
    withdrawn = [t["id"] for t in claims if t.get("withdrawn_by")]  # a later registered retest overturned it
    by_conf = {k: [t["id"] for t in claims if t["confirmation"] == k and t["id"] not in withdrawn] for k in ("met", "not met", "pending", "none")}
    gates = reg["model_gates"]
    return {
        "registered": len(tests),
        "run": len(run),
        "claims": len(claims),
        "claim_ids": [t["id"] for t in claims],
        "confirmed": by_conf["met"],
        "not_confirmed": by_conf["not met"],
        "withdrawn": withdrawn,
        "awaiting_confirmation": by_conf["pending"] + by_conf["none"],
        "expected_by_chance": round(len(run) * ALPHA_ONE_SIDED, 1),
        "alpha_one_sided": ALPHA_ONE_SIDED,
        "best_of_all_run": best_of_null(len(run)),
        "addenda": sorted({t["addendum"] for t in tests}),
        "best_of": [{**b, "null": best_of_null(b["n"])} for b in reg["best_of"]],
        "model_gates": {"studies": len(gates), "candidates": sum(g["candidates"] for g in gates),
                        "kept": sum(g["kept"] for g in gates)},
    }


def render(summary: dict) -> str:
    return json.dumps(summary, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the generated ledger is stale")
    args = ap.parse_args(argv)
    out = render(summarize(load()))
    if args.check:
        if not GENERATED.exists() or json.loads(GENERATED.read_text()) != json.loads(out):
            print(f"{GENERATED} is stale: run python -m marketscope_research.trials", file=sys.stderr)
            return 1
        return 0
    GENERATED.write_text(out)
    print(f"wrote {GENERATED}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
