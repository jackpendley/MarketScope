"""MS-138 Monday totals with a better total, rehearsed on 2021-24 (research/PREREGISTRATION.md Addendum AS). Read-only, runs once.

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_monday_totals
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_monday_totals --out reports/monday-totals.md

2025 and 2026 are sealed. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import early_lines as el
from . import evaluation as evl
from . import good_prices as gp
from . import provenance
from .data import connect
from .lake import theoddsapi as api
from .run_early_lines import FIRST, SEASONS, load_season
from .run_early_totals import table
from .run_good_prices import history_before, load_games
from .run_props_v2 import BOOKS, boot, pct
from .small_markets import MINE

REPO = Path(__file__).resolve().parents[3]
OURS = Path(os.environ.get("MONDAY_TOTALS", REPO / "fixtures/model/local/ms138_totals.parquet"))
RECORD = api.root_dir() / "studies" / "monday-totals.json"
RULE = Path(__file__).with_name("monday_totals_rule.json")
ESTIMATES = {"T0": "T0, the plain total (AM-2's)", "T1": "T1, with the roof", "T2": "T2, and the quarterbacks", "T3": "T3, and past closing totals"}
CHOSEN = "T3"  # the lowest average error on 2020-24 totals, before any price was read
LEAST, ENOUGH, SHUFFLES = 0.01, 0.01, 200


def lines(got: dict, when: str, ours: pd.Series) -> pd.DataFrame:
    """One season's totals at the moment, with our total (by game_id) and Pinnacle's close."""
    m = got["now"][when][1]
    m = m[m["market"] == "totals"]
    m = m.assign(ours=m["game_id"].astype(str).map(ours)).dropna(subset=["ours"])
    return m.merge(got["close"], on=el.ON, how="left")


def bets(got: dict, when: str, ours: pd.Series, history: pd.DataFrame, scores: pd.DataFrame, blend: tuple[float, float] | None,
         books: tuple[str, ...] = MINE, least: float = LEAST) -> pd.DataFrame:
    """One season's bets by the rule. No blend: the best price against the market's own line."""
    now = lines(got, when, ours)
    a, b = blend or (0.0, 0.0)
    conv, sd = gp.Converter(history), el.spread_of_results(history)
    move = (a + b * (now["ours"] - now["point"])).to_numpy(float)
    now = now.assign(fair=el.shifted(now["p"].to_numpy(), now["market"].to_numpy(), move, sd))
    quotes = got["now"][when][0]
    return el.settle(el.best(el.offers(quotes[quotes["book"].isin(books)], now, conv), least), got["close"], scores, conv)


def blend_before(got: dict[int, dict], when: str, ours: pd.Series, season: int) -> tuple[float, float]:
    return el.fit_blend(pd.concat([lines(got[y], when, ours) for y in got if y < season]))


def run(got: dict[int, dict], when: str, ours: pd.Series, games: pd.DataFrame, use: bool = True, slopes: dict | None = None, **rule) -> pd.DataFrame:
    """The rule over 2021-24, each season's blend fitted on the ones before it."""
    scores, out = games.set_index("game_id")[["margin", "points"]], []
    for s in SEASONS:
        blend = blend_before(got, when, ours, s) if use else None
        if slopes is not None and blend:
            slopes[s] = blend[1]
        out.append(bets(got[s], when, ours, history_before(games, s), scores, blend, **rule).assign(season=s))
    return pd.concat(out, ignore_index=True).dropna(subset=["value"])


def shuffled(got: dict, ours: pd.Series, games: pd.DataFrame, n: int) -> np.ndarray:
    """Mean value when our totals are dealt to the wrong games of the same season."""
    rng = np.random.default_rng(evl.SEED)
    season = ours.index.str[:4]
    return np.array([run(got, "monday", ours.groupby(season).transform(lambda v: rng.permutation(v.to_numpy())), games)["value"].mean() for _ in range(n)])


HEAD = ["Bets", "Count", "Value expected", "Value at Pinnacle's close (95%)", "Actual profit (95%)"]


def row(label: str, d: pd.DataFrame) -> list:
    return [label, len(d), "–" if d.empty else f"{100 * d['claimed'].mean():+.1f}%", pct(boot(d, "value")), pct(boot(d, "real"))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("the rehearsal has already been run once (Addendum AS)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, 2003, SEASONS[-1])
    d = pd.read_parquet(OURS)
    d = d[d["season"] <= SEASONS[-1]]
    ours = {(w, k): g.set_index("game_id")[k] for w, g in d.groupby("when") for k in ESTIMATES}
    kickoff = games.set_index("game_id")["kickoff"]
    moments = {w: g.set_index("game_id")["t"] for w, g in d.groupby("when")}
    with ProcessPoolExecutor(5) as pool:
        got = {x["season"]: x for x in pool.map(load_season, [(s, kickoff, moments) for s in range(FIRST, SEASONS[-1] + 1)])}
    slopes: dict[int, float] = {}
    mine = ours[("monday", CHOSEN)]
    main_ = run(got, "monday", mine, games, slopes=slopes)
    enters = bool(main_["value"].mean() >= ENOUGH)
    beside = {**{n: run(got, "monday", ours[("monday", k)], games) for k, n in ESTIMATES.items() if k != CHOSEN},
              "All US books": run(got, "monday", mine, games, books=gp.RETAIL), "Tuesday 15:00 UTC": run(got, "tuesday", ours[("tuesday", CHOSEN)], games),
              "Best price, no estimate of ours": run(got, "monday", mine, games, use=False)}
    random = shuffled(got, mine, games, SHUFFLES)
    random = random[~np.isnan(random)]
    commit, _ = provenance.git_state(REPO)
    L = ["# Monday totals with a better total, 2021–24 (MS-138)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_monday_totals`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AS. A rehearsal on seasons already seen, so **nothing here is a claim**. Bets are placed on Monday at 12:00 UTC on the five books Jack uses. "
         "Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(HEAD, [row("**The rule (T3)**", main_)]), "",
         f"The rule needed a mean value of +{100 * ENOUGH:.1f}% to enter the final test: **it {'enters' if enters else 'does not enter'}.**", "",
         "Points of line move per point of disagreement, fitted on earlier seasons and used for the season shown: " + ", ".join(f"{s} {b:+.2f}" for s, b in slopes.items()) + ".", "",
         "## Beside it", "",
         table(HEAD, [*[row(str(s), g) for s, g in main_.groupby("season")], *[row("Over" if s else "Under", g) for s, g in main_.groupby("side1")],
                      *[row(BOOKS.get(b, b), g) for b, g in main_.groupby("book")], *[row(n, b) for n, b in beside.items()]]), "",
         f"Our totals were also dealt to the wrong games {SHUFFLES} times: the value averaged {100 * random.mean():+.1f}%, and {100 * (random >= main_['value'].mean()).mean():.0f}% of the deals did at least as well as the real ones.", "",
         "_Results and closing lines before 2020: nflverse (CC-BY 4.0)._", ""]
    args.out.write_text("\n".join(L))
    a, b = blend_before(got, "monday", mine, SEASONS[-1] + 1)
    if enters:
        RULE.write_text(json.dumps({"estimate": CHOSEN, "books": list(MINE), "least": LEAST, "blend": [round(a, 4), round(b, 4)], "fitted": [FIRST, SEASONS[-1]]}, indent=2) + "\n")
    value = boot(main_, "value")
    record = {"bets": len(main_), "value": value.__dict__ if value else None, "enters": enters}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms138-monday-totals", inputs=[{"table": "nfl_games", "rows": len(games)}, {"table": "ms138_totals", "rows": len(d)}], extra=record))
    print("\n".join(L))


if __name__ == "__main__":
    main()
