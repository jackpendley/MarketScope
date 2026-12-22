"""MS-108 early totals on 2026 (research/PREREGISTRATION.md Addendum AI). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_early_totals --out reports/early-totals.md

Needs fixtures/model/local/ms108_lagged_totals.parquet (apps/football, ratings.export_lagged_totals) and
AusSportsBetting's spreadsheet. Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import early_totals as et
from . import evaluation as evl
from . import market_history as mh
from . import openers_totals as ot
from . import provenance, run_openers_totals as rot
from . import sharp_market as sm
from .data import _frame, connect

REPO = Path(__file__).resolve().parents[3]
LAGGED = Path(os.environ.get("LAGGED_TOTALS", REPO / "fixtures/model/local/ms108_lagged_totals.parquet"))
AUS = Path(os.environ.get("AUS_FILE", mh.AUS_FILE))
SHUFFLES, MIN_BETS = 1000, 60
NAMES = {"opener": "AI-1, the opener", "tuesday": "AI-2, Tuesday"}


def table(head: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    return "\n".join([*lines, *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)])


def model_totals(lagged: pd.DataFrame, fit_to: int) -> pd.DataFrame:
    """mt1..mt3: each lag's raw total on the points scale, least squares on 2016..fit_to."""
    out = lagged.copy()
    for k in (1, 2, 3):
        tr = lagged[(lagged["season"] <= fit_to) & lagged[f"raw{k}"].notna()]
        b, a = np.polyfit(tr[f"raw{k}"].astype(float), tr["actual_total"].astype(float), 1)
        out[f"mt{k}"] = a + b * lagged[f"raw{k}"].astype(float)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    lagged = pd.read_parquet(LAGGED)
    totals = model_totals(lagged, 2025)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, moves, history = rot.load(conn, pd.Timestamp("2026-09-01", tz="UTC"), pd.Timestamp("2027-03-01", tz="UTC"))
        ids = _frame(conn, "SELECT event_id::text AS event_id, game_id FROM nfl_games WHERE season = 2026 AND event_id IS NOT NULL")
        past = mh.games_frame(conn, 2016, 2025)
    aus = mh.aus_load(past, AUS).dropna(subset=["game_id", "open_total", "close_total"]).drop_duplicates("game_id")
    train = aus.drop(columns=["season"]).merge(totals[["game_id", "season", "mt2"]], on="game_id")
    train = train[train["season"].between(2017, 2024) & train["mt2"].notna()]
    a, b = et.fit_move((train["mt2"] - train["open_total"]).to_numpy(float),
                       (train["close_total"] - train["open_total"]).to_numpy(float))
    frame = games.merge(ids, on="event_id").merge(totals[["game_id", "actual_total", "mt1", "mt2", "mt3"]], on="game_id")
    frame.attrs = {"intercept": a, "slope": b,
                   "week_ends": games.groupby("week")["kickoff"].max() + et.GAME_LENGTH}
    tl = rot.with_pinnacle(moves[moves["market_type"] == "totals"])
    tables = ot.total_tables(history)

    def mean(d: pd.DataFrame, col: str = "value"):
        d = d.dropna(subset=[col])
        return evl.mean_bootstrap(d, col) if len(d) > 1 else None

    def pct(e) -> str:
        return "–" if e is None else f"{100 * e.value:+.2f}% ({100 * e.low:+.2f} to {100 * e.high:+.2f})"

    found, L, extra = {}, [], {}
    for when in NAMES:
        d = et.positions(frame, tl, when, tables)
        bets = d[(d["pred"].abs() >= et.MIN_MOVE) & d["value"].notna()]
        e = mean(bets)
        # Both sides of every game priced once, so 1,000 shuffles only re-pick games and sides.
        both = {side: et.price(d.assign(pred=x), tl, tables)["value"].to_numpy(float) for side, x in (("o", 1.0), ("u", -1.0))}
        rng, null = np.random.default_rng(2026), []
        for _ in range(SHUFFLES):
            p = et.shuffled(d, a, b, rng).to_numpy(float)
            null.append(np.nanmean(np.where(p > 0, both["o"], both["u"])[np.abs(p) >= et.MIN_MOVE]))
        found[when] = (d, bets, e, e.p if e is not None else 1.0, np.array(null))
    holm = evl.holm({w: v[3] for w, v in found.items()})

    def verdict(w: str) -> str:
        _, bets, e, _, _ = found[w]
        if len(bets) < MIN_BETS:
            return f"inconclusive ({len(bets)} bets, {MIN_BETS} needed)"
        return "**claim**" if holm[w] and e.low > 0 else ("**loses**" if e.high < 0 else "no claim")

    rows = [[NAMES[w], len(v[1]), pct(v[2]), f"{v[3]:.3f}", verdict(w)] for w, v in found.items()]
    detail = []
    for w, (d, bets, _, _, null) in found.items():
        later = et.price(bets, tl, tables, pd.Timedelta(hours=6))
        later = later[later["bet_line"] == bets["bet_line"]]
        cut = [("All bets (registered)", bets), ("Predicted move 1.0 or more", bets[bets["pred"].abs() >= 1]),
               ("Every game, any size", d), ("Overs", bets[bets["side"] == "over"]),
               ("Unders", bets[bets["side"] == "under"]), ("Same number still there 6 hours later", later),
               *[(rot.NAMES[k], g) for k, g in bets.groupby("book")]]
        detail += [f"## {NAMES[w]}", "",
                   table(["Bets", "Count", "Value at the close", "Points gained", "Actual result"],
                         [[n, len(x), pct(mean(x)), f"{x['clv'].mean():+.2f}" if len(x) else "–", pct(mean(x, "ret"))]
                          for n, x in cut]), "",
                   f"- **Model total shuffled within each week ({len(null)} draws):** {100 * null.mean():+.2f}% on average, "
                   f"95% of draws {100 * np.quantile(null, .025):+.2f} to {100 * np.quantile(null, .975):+.2f}.",
                   f"- **Decision time:** median {d['days_out'].median():.1f} days before kickoff; ratings missing "
                   f"{(d['lag'] - 1).mean():.2f} of the earlier weeks on average.", ""]
        extra[w] = {"bets": len(bets), "value": found[w][2].value, "low": found[w][2].low, "high": found[w][2].high,
                    "p": found[w][3], "null_mean": float(null.mean())}
    commit, _ = provenance.git_state(REPO)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    L = ["# Early totals on 2026, with exact times (MS-108)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_early_totals`._", "",
         "Pre-registered in `research/PREREGISTRATION.md`, Addendum AI, before any 2026 result for this rule was "
         "computed. Values are per unit at the real price, against Pinnacle's no-vig closing total. Intervals: 5,000 "
         "game bootstrap resamples, seed 2026. **Analysis, not betting advice.**", "",
         f"**Sample:** {len(frame)} final games. Move model: {a:+.3f} {b:+.3f} × (model total − line), fitted on "
         f"{len(train)} games of 2017–24.", "",
         table(["Test", "Bets", "Value at the close (95%)", "p", "Verdict"], rows), "", *detail,
         "## What this can't see", "", "Bet limits on early totals, and whether the feed's prices could be bet. "
         "Weeks after 15.", ""]
    args.out.write_text("\n".join(L))
    provenance.write_run_record(args.out, provenance.run_record(
        "ms108-early-totals", inputs=[{"table": "line_moves (totals)", "sha256": provenance.frame_sha256(moves), "rows": len(moves)},
                                      {"file": LAGGED.name, "sha256": provenance.file_sha256(LAGGED)}],
        extra=extra, variants_tested=2))
    print("\n".join(L))


if __name__ == "__main__":
    main()
