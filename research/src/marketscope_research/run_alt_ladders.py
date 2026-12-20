"""MS-055b alternate ladders (research/PREREGISTRATION.md Addendum Q). Reads the research lake and the
database read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_alt_ladders --phase discovery \
        --out reports/alt-ladders-discovery.md

Analysis of value at the sharp-consensus close; not betting advice.
"""

from __future__ import annotations

import argparse
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import evaluation as evl
from . import provenance
from . import results
from . import cross_market as cm
from . import fair_value as fv
from . import sharp_market as sm
from .data import _frame, connect
from .lake import store
from .run_cross_market import NAMES
from .run_football_studies import table


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["discovery", "confirmation"], default="discovery")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    with connect(dsn) as conn:
        history = _frame(conn, """
            SELECT season, nflverse_close_home_spread::float8 AS home_line, nflverse_close_total::float8 AS total,
                   (home_score - away_score)::float8 AS margin, (home_score + away_score)::float8 AS points
            FROM nfl_games WHERE season BETWEEN 2016 AND 2025 AND home_score IS NOT NULL
              AND nflverse_close_home_spread IS NOT NULL AND nflverse_close_total IS NOT NULL""")
    engine = fv.load_engine(history)
    con = store.connect()
    manifest = con.execute("SELECT fixture_id, event_id, kickoff FROM manifest").df()
    manifest["kickoff"] = pd.to_datetime(manifest["kickoff"], utc=True)
    lo, hi = ((pd.Timestamp("2026-09-01", tz="UTC"), sm.DISCOVERY_END) if args.phase == "discovery"
              else (sm.DISCOVERY_END, sm.CONFIRMATION_END))
    manifest = manifest[(manifest["kickoff"] >= lo) & (manifest["kickoff"] < hi)]
    engine3 = fv.load_engine(history, v3=True)  # MS-059 line conversion (Addendum T secondary)
    configs = (("registered", engine, False), ("coherent", engine, True), ("v3", engine3, True))
    runs = {key: [] for key, _, _ in configs}
    for f in manifest.itertuples():
        lad = con.execute("SELECT * FROM ladder WHERE fixture_id = ?", [f.fixture_id]).df()
        lad["created_at"] = pd.to_datetime(lad["created_at"], utc=True)
        for key, eng, coherent in configs:
            runs[key].append(cm.alt_positions(lad, f.kickoff, eng, coherent=coherent).assign(event_id=f.fixture_id))
    runs = {key: pd.concat(p, ignore_index=True) if p else pd.DataFrame() for key, p in runs.items()}
    alt, calt, alt3 = runs["registered"], runs["coherent"], runs["v3"]

    def boot(d, col="value"):
        d = d.dropna(subset=[col]) if len(d) else d
        return sm.ratio_bootstrap(d.assign(v=d[col]), "v") if len(d) else None

    def pct(e):
        return "–" if e is None else f"{100 * e.value:+.2f}% ({100 * e.low:+.2f} to {100 * e.high:+.2f})"

    def nd(d):
        return int(d["value_direct"].notna().sum()) if len(d) else 0

    e = boot(alt)
    tag = " (discovery result; confirmation on weeks 7–14 decides)" if args.phase == "discovery" else ""
    verdict = ("inconclusive (no positions)" if e is None else
               f"**retail alternates above the sharp consensus carry positive value**{tag}" if e.low > 0 else
               f"**the opposite**{tag}" if e.high < 0 else "not distinguishable: no claim")

    def groups(d):
        if not len(d):
            return []
        return [("Spread alternates spanning 3 or 7", d[d["key"]]),
                ("Other spread alternates", d[(d["market"] == "spreads") & ~d["key"]]),
                ("Total alternates", d[d["market"] == "totals"]),
                ("0.5–1 point from the main line", d[d["distance"] <= 1]),
                ("1.5–3 points", d[(d["distance"] > 1) & (d["distance"] <= 3)]),
                ("More than 3 points", d[d["distance"] > 3])] + [(NAMES[k], g) for k, g in d.groupby("book")]

    rows_reg = [[label, len(d), f"{100 * d['value_d'].mean():+.2f}%" if len(d) else "–", pct(boot(d))]
                for label, d in groups(alt)]
    rows_cor = [[label, len(d), pct(boot(d)), nd(d), pct(boot(d, "value_direct"))]
                for label, d in [("All", calt)] + groups(calt)]
    ec, ecd = boot(calt), boot(calt, "value_direct")
    both = ec is not None and ecd is not None and ec.low > 0 and ecd.low > 0
    near = calt[calt["distance"] <= 1] if len(calt) else calt
    if args.phase == "confirmation":
        primary = ("**Primary result (Addendum R):** "
                   + ("**retail alternates above the sharp consensus carry positive value** (engine- and "
                      "direct-scored intervals both above 0)" if both else
                      "no claim (both intervals must lie above 0)") + f". Secondary, alternates within 1 point "
                   f"(direct): {pct(boot(near, 'value_direct'))}.")
    else:
        primary = ("Under Addendum R a claim needs both intervals above 0; these discovery numbers were computed "
                   "after the problems were found, so they are descriptive only.")

    commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts = [
        f"# Alternate ladders: {args.phase} (MS-055b)", "",
        f"_Generated {now} · commit `{commit}` · reproduce with "
        f"`research/src/marketscope_research/run_alt_ladders.py --phase {args.phase}`._", "",
        "Design pre-registered in `research/PREREGISTRATION.md` (Addendum Q, committed before this code; corrections "
        "in Addendum R). Every retail alternate spread and total (−300 to +300) priced against the sharp-consensus "
        "fair probability at its exact line (engine v2, Shin devig); candidates are the ones worth more than 0 at "
        "decision time, scored at the sharp-consensus close. Game bootstrap (5,000, seed 2026). **Analysis, not "
        "betting advice.**", "",
        f"**Sample:** {len(manifest)} games; {len(alt)} candidate alternates as registered, {len(calt)} after the "
        "coherence rule.", "",
        "## As registered (Addendum Q)", "",
        f"Mean value at the close: {pct(e)}. **Primary result:** {verdict}.", "",
        table(rows_reg, ["Alternates", "Positions", "Value expected at decision time", "Value at the close"]), "",
        "## Corrected (Addendum R): ghost markets removed, direct scoring", "",
        "The engine moves a sharp price to another line by adding the main-line calibration shift unchanged at every "
        "line, which overstates the tails far from the main line. Direct value scores half-point alternates against "
        "the sharp books' own prices at that exact line instead (Pinnacle, Circa, Bookmaker.eu, Shin devig). The "
        "coherence rule removes ghost markets.", "",
        f"Engine-scored {pct(ec)}; direct-scored {pct(ecd)} on {nd(calt)} alternates with a direct price.", "",
        primary, "",
        table(rows_cor, ["Alternates", "Count", "Engine-scored value", "With a direct price", "Direct-scored value"]),
        "",
        "## Engine v3 (Addendum T secondary)", "",
        "Candidates selected and scored with the MS-059 line conversion (logit scale for spreads and totals, fitted "
        "to the sharp books' own alternate prices), coherence rule applied. Secondary: the registered primary stays "
        "on engine v2" + (" (post hoc on discovery games: descriptive only)." if args.phase == "discovery" else "."),
        "",
        f"{len(alt3)} candidates. Engine-scored {pct(boot(alt3))}; direct-scored {pct(boot(alt3, 'value_direct'))} on "
        f"{nd(alt3)} with a direct price. Within 1 point of the main line (direct): "
        f"{pct(boot(alt3[alt3['distance'] <= 1] if len(alt3) else alt3, 'value_direct'))}.", "",
        table([[label, len(d), pct(boot(d)), nd(d), pct(boot(d, "value_direct"))] for label, d in groups(alt3)],
              ["Alternates", "Count", "Engine-scored value", "With a direct price", "Direct-scored value"]), "",
        "## What this can't see", "",
        "Retail limits on alternates (usually lower than on main lines); whether a price would have been accepted; "
        "sharp alternate prices carry more margin than main lines, so the direct fair price is itself approximate.",
        "",
    ]
    with open(args.out, "w") as fh:
        fh.write("\n".join(parts))
    did = provenance.lake_dataset(manifest["fixture_id"])["dataset_id"]
    if e is not None and args.phase == "discovery":  # the discovery card; confirmation records its own
        results.record_result("A1", e.value, e.low, e.high, positions=len(alt), games=int(alt["event_id"].nunique()),
                              dataset=did, report=args.out)
    if args.phase == "confirmation":
        with connect(dsn) as conn:
            weeks = _frame(conn, "SELECT event_id::text, week FROM nfl_games WHERE event_id = ANY(%s::uuid[])",
                           (list(manifest["event_id"].dropna()),))
        m = manifest.set_index("fixture_id")
        extra = addendum_v(calt, m["kickoff"], m["event_id"].map(weeks.set_index("event_id")["week"]), did, args.out)
        with open(args.out, "a") as fh:
            fh.write("\n" + "\n".join(extra))
    provenance.write_run_record(args.out, provenance.run_record(
        "MS-055b alternate ladders", [provenance.lake_dataset(manifest["fixture_id"])],
        [Path(fv.__file__).with_name("fair_value_params.json")], ["coherence rule (Addendum R)", "direct scoring (Addendum R)", "engine v2 registered; v3 secondary (Addendum T)"], {"phase": getattr(args, "phase", None)}))
    print("\n".join(p for p in parts if ("result" in p.lower() and "**" in p) or p.startswith("**Sample")
                    or p.startswith("Engine-scored")))


def addendum_v(calt: pd.DataFrame, kickoff: pd.Series, week: pd.Series, dataset: str | None, report: str) -> list[str]:
    """Confirmation sensitivities (Addendum V) for the alternates primary (coherence rule; engine- and
    direct-scored intervals, Addendum R). The registered results above decide."""
    lines = ["## Addendum V sensitivities (confirmation)", "",
             "Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset "
             "(positions decided after Addenda Q and R landed on `main`).", ""]
    if not len(calt):
        return lines + ["No alternate candidates.", ""]
    d = calt.assign(week=calt["event_id"].map(week),
                    decided_at=calt["event_id"].map(kickoff) - pd.to_timedelta(calt["h"], unit="h"))
    se = evl.mean_sensitivity(d.dropna(subset=["value"]), "value", addendum="R", decision_col="decided_at")
    lines += evl.sensitivity_lines("Alternates, engine-scored (coherence rule)", se)
    direct = d.dropna(subset=["value_direct"])
    sd = evl.mean_sensitivity(direct, "value_direct", addendum="R", decision_col="decided_at") if len(direct) else None
    if sd is not None:
        lines += evl.sensitivity_lines("Alternates, direct-scored", sd)
    both = sd is not None and se.game.low > 0 and sd.game.low > 0
    evl.record_family("MS-055b alternates", study="MS-055b", primary="alternates, engine and direct", addendum="Q (R)",
                      p=max(se.game.p, sd.game.p) if sd is not None else 1.0, value=se.game.value, low=se.game.low,
                      high=se.game.high, claimed=bool(both), report=report, games=se.game.clusters,
                      weeks=se.week.clusters, direct=sd.game if sd is not None else None)
    results.record_result("A1-confirmation", se.game.value, se.game.low, se.game.high, positions=se.game.n,
                          games=se.game.clusters, weeks=se.week.clusters, dataset=dataset, report=report)
    if sd is not None:
        results.record_result("A1-confirmation-direct", sd.game.value, sd.game.low, sd.game.high,
                              positions=sd.game.n, games=sd.game.clusters, weeks=sd.week.clusters, dataset=dataset,
                              report=report)
    return lines


if __name__ == "__main__":
    main()
