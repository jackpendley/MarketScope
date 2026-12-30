"""MS-170: how much of a bankroll to stake on the live rule's prices (ADR-178). Simulation, not a claim about profit.

    STUDY_DATABASE_URL=... python -m marketscope_research.bet_size --out reports/bet-size.md

The odds and predicted values come from the live rule's own alerts on 2023 and 2024, each season priced from earlier ones. Seasons are drawn
from them and played out at a true value that is a chosen share of the predicted one. Bets are independent and settled one at a time.
Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from . import run_real_value as rr
from .data import connect
from .run_early_totals import table

BANKROLL, PER_SEASON, SIMS, SEED = 10_000, 130, 20_000, 2026
MOST = 0.02
Rule = Callable[[np.ndarray, np.ndarray], np.ndarray]


def kelly(value: np.ndarray, decimal: np.ndarray, part: float, most: float = 1.0) -> np.ndarray:
    return np.minimum(part * np.maximum(value, 0) / (decimal - 1), most)


RULES: dict[str, Rule] = {
    "A flat $50": lambda v, d: np.full_like(v, 0.005),
    "A flat $100": lambda v, d: np.full_like(v, 0.01),
    "A flat $200": lambda v, d: np.full_like(v, 0.02),
    "Quarter Kelly": lambda v, d: kelly(v, d, 0.25),
    "**Half Kelly, at most 2% (the site)**": lambda v, d: kelly(v, d, 0.5, MOST),
    "Full Kelly": lambda v, d: kelly(v, d, 1.0),
}


def play(value: np.ndarray, decimal: np.ndarray, rule: Rule, true: float, bets: int, sims: int = SIMS, seed: int = SEED) -> dict[str, float]:
    """Many runs of `bets` bets; a flat stake is a fixed share of the bankroll as it changes. Money is per $10,000 at the start."""
    rng = np.random.default_rng(seed)
    i = rng.integers(0, len(value), (sims, bets))
    v, d = value[i], decimal[i]
    won = rng.random((sims, bets)) < (1 + true * v) / d
    path = np.cumprod(1 + rule(v, d) * np.where(won, d - 1, -1), axis=1)
    drop = 1 - (path / np.maximum.accumulate(np.maximum(path, 1), axis=1)).min(axis=1)
    end = BANKROLL * (path[:, -1] - 1)
    return {"stake": float(BANKROLL * rule(value, decimal).mean()), "mean": float(end.mean()), "median": float(np.median(end)),
            "low": float(np.quantile(end, 0.05)), "high": float(np.quantile(end, 0.95)), "loses": float((end < 0).mean()),
            "drop": float(np.median(drop)), "bad_drop": float(np.quantile(drop, 0.95))}


def dollars(x: float) -> str:
    return f"{'−' if x < 0 else '+'}${abs(x):,.0f}"


def rows(a: pd.DataFrame, true: float, seasons: int) -> list[list[str]]:
    out = []
    for name, rule in RULES.items():
        r = play(a["value"].to_numpy(), a["decimal"].to_numpy(), rule, true, PER_SEASON * seasons)
        out.append([name, f"${r['stake']:,.0f}", dollars(r["mean"]), dollars(r["median"]), f"{dollars(r['low'])} to {dollars(r['high'])}",
                    f"{100 * r['loses']:.0f}%", f"{100 * r['drop']:.0f}%", f"{100 * r['bad_drop']:.0f}%"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, rr.OPENED[-1])
    c = rr.cross_fitted(rr.seasons(rr.OPENED, games), games.set_index("game_id")[["margin", "points"]])
    a = rv.alerts(pd.concat([c[y].assign(value=rv.predict(c[y], rv.fit_second(pd.concat([c[o] for o in rr.OPENED if o < y])))) for y in rr.TESTED], ignore_index=True))
    full = kelly(a["value"].to_numpy(), a["decimal"].to_numpy(), 1.0)
    head = ["Bet size", "Average bet", "Average result", "Middle result", "9 in 10 between", "Ends below the start", "Typical worst drop", "Worst drop, 1 in 20"]
    parts = ["# How much to stake (MS-170)", "",
        f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{provenance.git_state(ft.REPO)[0][:7]}` · reproduce with `marketscope_research.bet_size`._", "",
        f"{SIMS:,} simulated runs from a ${BANKROLL:,} bankroll, {PER_SEASON} bets a season, drawn from the odds and predicted values of the live rule's {len(a)} alerts on 2023–24. **A simulation of bet sizes, not evidence of profit and not betting advice.**", "",
        f"Full Kelly, value ÷ (decimal odds − 1), is {100 * np.median(full):.1f}% of the bankroll on the middle alert and {100 * np.quantile(full, 0.95):.1f}% on 1 in 20. The site uses half, because the value is an estimate: half is exactly right if the true value is half of what we predict.", ""]
    for true, words in ((1.0, "the value is what we predict"), (0.5, "the value is half what we predict"), (0.0, "there is no value")):
        for n in (1, 5):
            parts += [f"## If {words}: {n} season{'s' if n > 1 else ''}", "", table(head, rows(a, true, n)), ""]
    parts += ["## What it leaves out", "", "Bets on one game that win and lose together (the site splits one stake between a spread and moneyline), prices that are gone, account limits, and any change in the value over time.", ""]
    text = "\n".join(parts)
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
