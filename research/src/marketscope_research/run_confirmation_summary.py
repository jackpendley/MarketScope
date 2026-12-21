"""The confirmation family and its Holm sensitivity (research/PREREGISTRATION.md Addendum V, section 4).

Reads the primaries the confirmation runners recorded in reports/confirmation-family.json and states which
registered claims survive Holm's step-down adjustment at a family-wise 5%. Each primary keeps its own claim
rule; Holm is a sensitivity. A primary not yet run counts with p = 1, so the summary is never more lenient
than the final one.

    .venv/bin/python -m marketscope_research.run_confirmation_summary --out reports/confirmation-summary.md
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from . import evaluation as evl
from . import provenance
from .lake import store
from .run_football_studies import table

WEB_JSON = store.REPO / "apps/web/lib/generated/confirmation-family.json"

# Addendum V's table: key -> (study, primary, addendum). S4 and S5 are registered as descriptive (no test).
FAMILY = {
    "MS-043 S1": ("MS-043", "S1 Pinnacle lead share", "C"),
    "MS-043 S2": ("MS-043", "S2 stale-retail CLV", "C"),
    "MS-043 S3": ("MS-043", "S3 steam continuation", "C"),
    "MS-043 S2b": ("MS-043", "S2b CLV at −110 or better", "D"),
    "MS-043 S2c": ("MS-043", "S2c price-aware value", "H"),
    "MS-046 G1": ("MS-046", "G1 log-loss difference", "G"),
    "MS-046 G2": ("MS-046", "G2 value of predicted-positive positions", "G"),
    "MS-047 I1": ("MS-047", "I1 news priced inside the window", "I"),
    "MS-047 I2": ("MS-047", "I2 retail lag value", "I"),
    "MS-050 J1": ("MS-050", "J1 openers", "J"),
    "MS-050 J2": ("MS-050", "J2 stale totals", "J"),
    "MS-051 K1": ("MS-051", "K1 stale exchange prices", "K"),
    "MS-051 K1n": ("MS-051", "K1n Novig", "L"),
    "MS-057 slope": ("MS-057", "slope of the move to the close on the disagreement", "O"),
    "MS-054 A": ("MS-054", "A moneyline versus own spread", "P (R)"),
    "MS-054 B": ("MS-054", "B corroborated, engine and direct", "S"),
    "MS-055b alternates": ("MS-055b", "alternates, engine and direct", "Q (R)"),
    "MS-056 wind": ("MS-056", "wind-revision positions", "U"),
}


def summarize(recorded: dict, alpha: float = 0.05) -> tuple[list[list], dict[str, bool]]:
    pvals = {k: (recorded[k]["p"] if k in recorded else 1.0) for k in FAMILY}
    survives = evl.holm(pvals, alpha)
    rows = []
    for k, (study, primary, add) in FAMILY.items():
        r = recorded.get(k)
        if r is None:
            rows.append([study, primary, add, "–", "–", "not run yet (p = 1)", "–"])
            continue
        claim = "claim" if r["claimed"] else "no claim"
        holm = ("survives" if survives[k] else "does not survive") if r["claimed"] else "–"
        est = f"{r['value']:+.4f} ({r['low']:+.4f} to {r['high']:+.4f})"
        if "direct" in r:  # two-interval primary (Addendum R): engine-scored, then direct-scored
            d = r["direct"]
            est = f"engine {est}; direct {d['value']:+.4f} ({d['low']:+.4f} to {d['high']:+.4f})"
        rows.append([study, primary, add, est, f"{r['p']:.4f}", claim, holm])
    return rows, survives


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    recorded = json.loads(evl.FAMILY.read_text()) if evl.FAMILY.exists() else {}
    rows, survives = summarize(recorded)
    claims = [k for k in FAMILY if k in recorded and recorded[k]["claimed"]]
    kept = [k for k in claims if survives[k]]
    pending = [k for k in FAMILY if k not in recorded]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    commit, _ = provenance.git_state()
    parts = [
        "# Confirmation family: registered claims and the Holm sensitivity", "",
        f"_Generated {now} · commit `{commit[:7]}` · from `research/reports/confirmation-family.json`, written by the "
        "confirmation runners._", "",
        "Addendum V, section 4. Each primary keeps its own registered claim rule; that rule decides. Holm's step-down "
        f"adjustment across the {len(FAMILY)} primaries (family-wise 5%, two-sided bootstrap p-values; for a primary "
        "that needs two intervals, the larger p) is a sensitivity. A primary not yet run counts with p = 1. Analysis "
        "of retrospective reconstructions, not betting advice.", "",
        table(rows, ["Study", "Primary", "Addendum", "Estimate (95% CI)", "p", "Registered rule", "Holm"]), "",
        f"**Registered claims:** {len(claims)} of {len(FAMILY) - len(pending)} primaries run"
        + (f" ({', '.join(claims)})" if claims else "") + ". "
        f"**Surviving Holm:** {len(kept)}" + (f" ({', '.join(kept)})" if kept else "") + ".", "",
        "MS-043's S4 and S5 are registered as descriptive (no test) and are not in the family.", "",
    ]
    if pending:
        parts += [f"**Not run yet:** {', '.join(pending)}. This summary is provisional until they are.", ""]
    with open(args.out, "w") as fh:
        fh.write("\n".join(parts))
    # For /research: each primary's registered verdict and whether it survives Holm (pending = not run).
    web = {k: ({"claimed": recorded[k]["claimed"], "holm": bool(recorded[k]["claimed"] and survives[k]),
                "p": recorded[k]["p"]} if k in recorded else {"pending": True}) for k in FAMILY}
    WEB_JSON.write_text(json.dumps(web, indent=2) + "\n")
    print("\n".join(parts[6:9]))


if __name__ == "__main__":
    main()
