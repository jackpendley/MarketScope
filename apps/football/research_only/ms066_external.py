"""MS-066 external check of the offensive-line measures (research only; never imported by the product).

Play-level pass-protection plus-minus from on-field lineups (nflverse participation, 2018-22: NGS-sourced;
2023+ is FTN-sourced CC-BY-SA and is not used here), compared with MS-066's two free OL measures:
- OL-b's game-level plus-minus (snap shares x team pressures allowed per dropback, PFR), as of the end of
  2022 (window 2020-22), and
- OL-a's market prior (contract APY share of the cap in force for 2022).
The design's paid gate opens if both correlate weakly (|r| < PAID_GATE_R).

    cd apps/football && PYTHONPATH=src .venv/bin/python research_only/ms066_external.py
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import nflreadpy as nfl
import numpy as np
import pandas as pd
import polars as pl

from marketscope_football.availability import POSITION_GROUPS
from marketscope_football.eval.run_benchmarks import prepare
from marketscope_football.pbp import load_season
from marketscope_football.ratings import ms066
from marketscope_football.ratings.availability_adj import load_snaps
from marketscope_football.ratings.design_ms066 import PAID_GATE_R, QUALIFY_SNAPS, RIDGE_LAMBDA
from marketscope_football.ratings.player_data import pfr_passing, snap_counts

SEASONS = (2020, 2021, 2022)
OUT = Path(__file__).resolve().parents[1] / "reports" / "ms066-external-checks.md"


def play_level_pm() -> tuple[pd.Series, pd.Series]:
    """Ridge coefficient of P(pressure) per dropback for each lineman on the field, with defense-season
    effects, 2020-22 pooled; and each lineman's dropbacks on the field."""
    ol_ids = set(nfl.load_players().filter(pl.col("position").is_in(
        [p for p, g in POSITION_GROUPS.items() if g == "OL"])).get_column("gsis_id").drop_nulls().to_list())
    rows = []
    for s in SEASONS:
        part = nfl.load_participation([s]).filter(pl.col("was_pressure").is_not_null()).select(
            pl.col("nflverse_game_id").alias("game_id"), "play_id", "offense_players", "was_pressure").to_pandas()
        pbp = load_season(s).filter(pl.col("qb_dropback") == 1).select("game_id", "play_id", "defteam").to_pandas()
        rows.append(part.merge(pbp, on=["game_id", "play_id"]).assign(season=s))
    d = pd.concat(rows, ignore_index=True)
    players = defaultdict(lambda: len(players))
    defs = {}
    idx, y = [], d["was_pressure"].astype(float).to_numpy()
    for off, dt, s in zip(d["offense_players"], d["defteam"], d["season"]):
        cols = [players[p] for p in str(off).split(";") if p in ol_ids]
        idx.append((cols, f"{dt}:{s}"))
    n_p = len(players)
    for _, k in idx:
        defs.setdefault(k, len(defs))
    n = n_p + len(defs)
    XtX = np.zeros((n, n))
    Xty = np.zeros(n)
    yc = y - y.mean()
    for (cols, k), v in zip(idx, yc):
        c = np.array(cols + [n_p + defs[k]])
        XtX[np.ix_(c, c)] += 1.0
        Xty[c] += v
    theta = np.linalg.solve(XtX + RIDGE_LAMBDA * np.eye(n), Xty)
    inv = {i: p for p, i in players.items()}
    coef = pd.Series({inv[i]: theta[i] for i in range(n_p)})
    exposure = pd.Series({inv[i]: XtX[i, i] for i in range(n_p)})
    return coef, exposure


def main() -> None:
    games, _, _ = prepare()
    coef, exposure = play_level_pm()
    qual = exposure[exposure >= 500].index  # at least 500 dropbacks on the field
    # OL-b as of the last 2022 slot (its window is 2020-22).
    seasons = list(range(2013, int(games["season"].max()) + 1))
    shares = load_snaps(seasons)
    press = pfr_passing(seasons).groupby(["game_id", "team"])[["pressured"]].sum()
    drop = ms066.dropbacks(seasons)
    rate = (press["pressured"] / drop.reindex(press.index)).dropna()
    g22 = games[games["season"] <= 2022]
    rid = ms066.ridge_multiplier(g22, shares, rate, sign=-1.0)
    last = g22[g22["season"] == 2022].sort_values("kickoff_utc")["game_id"].iloc[-1]
    olb = pd.Series({p: m for (gid, p), m in rid.items() if gid == last})
    # OL-a for 2022.
    sc = snap_counts(seasons)
    snaps_s = ms066.season_snaps(sc, games)
    q = pd.DataFrame({"player": list(qual), "season": 2023, "group": "ol", "kickoff": pd.Timestamp("2023-09-01", tz="UTC")})
    ola = pd.Series(ms066.contract_multiplier(q, snaps_s), index=list(qual))  # contract in force for 2023, z by 2022
    # Lower pressure is better in the play-level coefficient: compare with -coef so higher = better everywhere.
    good = -coef
    rows = []
    for name, m in (("OL-b game-level plus-minus (snaps x team pressure)", olb), ("OL-a market prior (contract)", ola)):
        common = [p for p in qual if p in m.index]
        r = float(np.corrcoef(good[common], m[common])[0, 1]) if len(common) > 10 else float("nan")
        rho = float(pd.Series(good[common]).rank().corr(pd.Series(m[common]).rank())) if len(common) > 10 else float("nan")
        rows.append((name, len(common), r, rho))
    weak = all(abs(r) < PAID_GATE_R for _, _, r, _ in rows)
    L = ["# MS-066 external check: offensive linemen", "",
         "_Research only. Play-level pass-protection plus-minus from on-field lineups (nflverse participation 2020–22, "
         "NGS-sourced; FTN-sourced 2023+ not used), ridge λ = "
         f"{RIDGE_LAMBDA:g} with defense-season effects, linemen with ≥ 500 dropbacks on the field ({len(qual)})._", "",
         "| Free measure | Linemen | Pearson r with play-level plus-minus | Spearman ρ |", "|---|---|---|---|",
         *[f"| {n} | {k} | {r:+.2f} | {rho:+.2f} |" for n, k, r, rho in rows], "",
         f"Paid gate (design_ms066.py): open if every |r| < {PAID_GATE_R:g} → **{'open' if weak else 'closed'}**.",
         "ESPN's published pass-block win rates were not copied: their tables cover only the top-ranked linemen, and "
         "copying them by hand isn't reproducible; this check uses the play-level plus-minus alone.", ""]
    OUT.write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
