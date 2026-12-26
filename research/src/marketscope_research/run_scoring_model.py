"""MS-139 our touchdown model against Pinnacle's price, 2023-24 (research/PREREGISTRATION.md Addendum AT). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_scoring_model --fit                                  # results only, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_scoring_model --test --out reports/scoring-model.md   # prices, once

2025 and 2026 prices are sealed. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import player_data as data
from . import player_features as pf
from . import provenance
from . import run_touchdown_prices as rt
from . import scoring_model as sc
from . import touchdown_prices as td
from .data import _frame, connect
from .lake import theoddsapi as api
from .props_v2 import player_key
from .run_early_totals import table
from .run_props_v2 import boot, pct

REPO = Path(__file__).resolve().parents[3]
RECORD = api.root_dir() / "studies" / "scoring-model.json"
SEASONS, TEST = range(2016, 2025), (2023, 2024)
NAMES = {"AT-1": ("any", "Anytime"), "AT-2": ("first", "First")}


def read_plays(seasons=SEASONS) -> pd.DataFrame:
    out = []
    for y in seasons:
        f = data.directory() / f"play_by_play_{y}.parquet"
        if not f.exists():
            urllib.request.urlretrieve(f"{data.BASE}/pbp/play_by_play_{y}.parquet", f)
        out.append(pd.read_parquet(f, columns=sc.PLAY_COLS))
    return pd.concat(out, ignore_index=True)


def model(conn, seasons=SEASONS) -> tuple[pd.DataFrame, dict[str, float]]:
    """One row per player and game from 2020: p_any, p_first, any, first, key."""
    games = _frame(conn, """SELECT game_id, season, home_team, away_team, nflverse_close_home_spread::float AS spread, nflverse_close_total::float AS total
                            FROM nfl_games WHERE season = ANY(%s) AND home_score IS NOT NULL""", (list(seasons),))
    plays, snaps = read_plays(seasons), data.read("snaps", seasons)
    snaps["player"] = snaps["player"].map(player_key)
    d = sc.past(sc.player_games(pf.played(data.read("stats", seasons), snaps), plays))
    t = sc.expected_team(sc.team_games(games, plays))
    other = t[["game_id", "team", "mu_all"]].rename(columns={"team": "opponent", "mu_all": "other_all"})
    d = d.merge(t[["game_id", "team", "opponent", "mu", "mu_all"]].merge(other, on=["game_id", "opponent"]), on=["game_id", "team"])
    scored = plays[(plays["touchdown"] == 1) & plays["td_player_id"].notna()].drop_duplicates("game_id").set_index("game_id")["td_player_id"]
    d["first"], d["any"] = (d["game_id"].map(scored) == d["player_id"]).astype(int), (d["tds"] >= 1).astype(int)
    return sc.predict(sc.shares(d))


def pinnacle(conn, actual: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    """Pinnacle's fair chances at the last look, each season's fitted on the other; the quotes; AR-2's estimates at every look."""
    g = _frame(conn, "SELECT game_id, kickoff_utc AS kickoff FROM nfl_games WHERE season = ANY(%s)", (list(TEST),))
    kickoff = pd.to_datetime(g.set_index("game_id")["kickoff"], utc=True)
    q = pd.concat([td.quotes(api.load(p, TEST), kickoff) for p in ("props", "touchdowns")], ignore_index=True)
    total = rt.totals(kickoff, TEST)
    rule = json.loads(rt.RULE.read_text())
    out: dict[str, list] = {"any": [], "first": []}
    for train, now in (TEST, TEST[::-1]):
        fair, _ = rt.estimates(q, total, actual, rule["touchdowns_per_point"], (train,))
        for k, name in (("any", "any"), ("share", "first")):
            x = fair[k]
            out[name].append(x[(x["h"] == td.LAST) & (x["game_id"].str[:4] == str(now))][["game_id", "who", "p"]].rename(columns={"p": "pin"}))
    a = td.sharp(q, "any").merge(total, on=["game_id", "h"])
    a["p"] = rule["scale"] * td.first_shape(a["raw"] - rule["margin_share"] * a["margin"], a["total"] * rule["touchdowns_per_point"])
    return {k: pd.concat(v, ignore_index=True) for k, v in out.items()}, q, a


def compare(m: pd.DataFrame, pin: pd.DataFrame, hit: str) -> tuple[pd.DataFrame, list[float]]:
    """Both blends' losses on each season, fitted on the other. m: game_id, who, model, position and the result."""
    d = m.merge(pin, on=["game_id", "who"])
    season, parts, c = d["game_id"].str[:4].astype(int), [], []
    for train, now in (TEST, TEST[::-1]):
        test = d[season == now]
        alone, both, weight = sc.blend(d[season == train], test, hit)
        c.append(weight)
        parts.append(test.assign(change=sc.loss(both, test[hit]) - sc.loss(alone, test[hit]), raw=sc.loss(test["model"], test[hit]) - sc.loss(test["pin"], test[hit])))
    return pd.concat(parts, ignore_index=True), c


def calibration(m: pd.DataFrame, p: str, hit: str) -> list[list]:
    return [[f"{100 * x[p].mean():.1f}%", f"{100 * x[hit].mean():.1f}%", f"{len(x):,}"] for _, x in m.groupby(pd.qcut(m[p], 8, labels=False, duplicates="drop"))]


def small(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{b.value:+.5f} ({b.low:+.5f} to {b.high:+.5f})"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fit", action="store_true")
    mode.add_argument("--test", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.test and (RECORD.exists() or not args.out):
        ap.error("the test has already been run once (Addendum AT)" if RECORD.exists() else "--test needs --out")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        m, fits = model(conn)
        # Two players of one name in a game can't be told apart, so neither is used.
        m = m.rename(columns={"key": "who"}).drop_duplicates(["game_id", "who"], keep=False)
        actual = m[["game_id", "who", "any", "first"]].assign(two=(m["tds"] >= 2).astype(float))
        if args.test:
            fair, q, rule = pinnacle(conn, actual)
    after = m[m["season"] >= 2022]
    head = ["Model says", "It happened", "Player-games"]
    checks = {k: table(head, calibration(after, f"p_{k}", k)) for k in ("any", "first")}
    print(fits, *checks.values(), sep="\n\n")
    if args.fit:
        return
    got = {k: compare(m.assign(model=m[f"p_{h}"]), fair[h], h) for k, (h, _) in NAMES.items()}
    tests = {k: boot(d, "change") for k, (d, _) in got.items()}
    holm = evl.holm({k: b.p if b else 1.0 for k, b in tests.items()})
    passed = {k: bool(tests[k] and tests[k].high < 0 and holm[k] and min(got[k][1]) > 0) for k in NAMES}
    bets = td.settle(td.bets(q, "first", rule), actual, "first").merge(m[["game_id", "who", "p_first"]], on=["game_id", "who"], how="left")
    bets = bets.dropna(subset=["real", "p_first"])
    agrees = bets["p_first"] * bets["price"] >= 1
    commit, _ = provenance.git_state(REPO)
    L = ["# Does our touchdown model add to Pinnacle's price? 2023–24 (MS-139)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_scoring_model`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AT, before the model was compared with a price. Each season is scored by a blend fitted on the other. Below zero means better. "
         "Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", "Player-games", "Change in log loss from adding the model", "Weight on the model (2024, 2023)", "Result"],
               [[f"{k}: {n}", f"{len(got[k][0]):,}", small(tests[k]), ", ".join(f"{c:+.2f}" for c in got[k][1]), "**passes**" if passed[k] else "**doesn't pass**"] for k, (_, n) in NAMES.items()]), "",
         "## Beside it (never claimed)", "",
         table(["Change in log loss", "Anytime", "First"], [["The model alone, against Pinnacle alone", *[small(boot(got[k][0], "raw")) for k in NAMES]],
               *[[f"Adding the model, {p}", *[small(boot(got[k][0][got[k][0]["position"] == p], "change")) for k in NAMES]] for p in pf.POSITIONS]]), "",
         "The first-touchdown rule's bets, split by whether the model also finds the price good:", "",
         table(["Bets", "Count", "Profit per unit (95%)"], [["The model agrees", int(agrees.sum()), pct(boot(bets[agrees], "real"))], ["It doesn't", int((~agrees).sum()), pct(boot(bets[~agrees], "real"))]]), "",
         "## The model against results, 2022–24", "", "Anytime:", "", checks["any"], "", "First:", "", checks["first"], "",
         "_Plays, player stats and closing lines: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    args.out.write_text("\n".join(L))
    record = {k: {**(tests[k].__dict__ if tests[k] else {}), "weights": got[k][1], "passes": passed[k]} for k in NAMES}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms139-scoring-model", inputs=[{"table": "nflverse player-games", "rows": len(m)}, {"table": "the-odds-api touchdowns", "rows": len(q)}], extra=record))
    print("\n".join(L))


if __name__ == "__main__":
    main()
