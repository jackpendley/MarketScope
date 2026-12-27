"""MS-150: does any situation make a player prop worth betting? Every one- to three-condition rule against luck (Addendum BB). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.prop_situations --out reports/prop-situations.md

2023-24 only: 2025 and 2026 are sealed. A result is a lead, not a claim, and reports never carry prices.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from .data import _frame, connect
from .factory import engine as en
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import NAMES, SEASONS, football, lines_24h, load_games
from .small_markets import MINE, US

REPO = Path(__file__).resolve().parents[3]
LOOKS = (24.0, 1.5)
LEAST_GAMES = 60
PLAYED, RECENT = 3, 5  # games this season behind an average, and behind the recent record
FAR, ABSENT = 0.15, 0.15
RESAMPLES, SEED = 5000, 2026
ONCE = ["game_id", "key", "stat", "side"]


# --- what was known before the game ----------------------------------------------------------------------------------

def form(actual: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """One row per player, game and stat: his average and last five games this season, and what the opponent allowed. Earlier games only.

    actual: game_id, key, stat, actual. f: game_id, key, player_id, season, week, team, opponent_team, position."""
    who = f.drop_duplicates(["game_id", "key"], keep=False)[["game_id", "key", "player_id", "season", "week", "team", "opponent_team", "position"]]
    d = actual.merge(who, on=["game_id", "key"]).sort_values(["season", "week", "game_id"], kind="stable", ignore_index=True)
    g = d.groupby(["season", "player_id", "stat"], sort=False)["actual"]
    d["games"], d["average"] = g.cumcount(), (g.cumsum() - d["actual"]) / g.cumcount().replace(0, np.nan)
    for i in range(1, RECENT + 1):
        d[f"last{i}"] = g.shift(i)
    cells = d.groupby(["season", "week", "game_id", "opponent_team", "position", "stat"], as_index=False)["actual"].sum().sort_values(["season", "week", "game_id"], kind="stable")
    c = cells.groupby(["season", "opponent_team", "position", "stat"], sort=False)["actual"]
    cells["faced"] = c.cumcount()
    cells["allowed"] = (c.cumsum() - cells["actual"]) / cells["faced"].replace(0, np.nan)
    weeks = cells.groupby(["season", "position", "stat", "week"])["actual"].agg(["sum", "size"]).groupby(level=[0, 1, 2]).cumsum().groupby(level=[0, 1, 2]).shift()
    cells = cells.merge((weeks["sum"] / weeks["size"]).rename("league").reset_index(), on=["season", "position", "stat", "week"], how="left")
    return d.drop(columns=["actual"]).merge(cells.drop(columns=["actual", "week", "season"]), on=["game_id", "opponent_team", "position", "stat"], how="left")


def candidates(q: pd.DataFrame, looks: tuple[float, ...] = LOOKS) -> pd.DataFrame:
    """Both sides of each prop at the line most US books share, at the best price on Jack's five books."""
    out = []
    for h in looks:
        now = q[q["h"] == h]
        d = pv.test_lines(now).merge(pv.market(now)[[*pv.KEY, "line", "market"]], on=[*pv.KEY, "line"], how="left")
        on = now[now["book"].isin(US)].groupby([*pv.KEY, "line"])["book"].nunique().rename("books")
        d = d.join(on, on=[*pv.KEY, "line"])
        s = pv.sides(now[now["book"].isin(MINE)]).merge(d, on=[*pv.KEY, "line"])
        s["claimed"] = np.where(s["side"] == "over", s["market"], 1 - s["market"]) * s["price"] - 1
        s = s[~(s["claimed"] > pv.MAX_EDGE)].sort_values(["price", "book"], ascending=[False, True], kind="stable")
        out.append(s.drop_duplicates([*pv.KEY, "side"]))
    return pd.concat(out, ignore_index=True)


def conditions(d: pd.DataFrame) -> dict[str, dict[str, pd.Series]]:
    """Addendum BB's groups. A blank never meets a condition."""
    last = d[[f"last{i}" for i in range(1, RECENT + 1)]]
    overs = last.gt(d["line"], axis=0).sum(axis=1).where(last.notna().all(axis=1))
    known, faced = d["games"] >= PLAYED, d["faced"] >= PLAYED
    spread, total = d["spread"], d["total"]
    return {
        "side": {k: d["side"] == k for k in ("over", "under")},
        "stat": {NAMES[s].lower(): d["stat"] == s for s in pv.MARKETS.values()},
        "role": {"favorite by 7+": spread <= -7, "favorite": spread.between(-6.99, -0.01), "underdog": spread.between(0.01, 6.99), "underdog by 7+": spread >= 7},
        "total": {"total 41.5 or less": total <= 41.5, "total 47.5 or more": total >= 47.5},
        "place": {"home": d["home"] == 1, "away": d["home"] == -1},
        "rest": {"6 days or fewer": d["rest"] <= 6, "9 days or more": d["rest"] >= 9},
        "kickoff": {"night game": d["hour"] >= 19},
        "season": {"weeks 1-6": d["week"] <= 6, "week 13 on": d["week"] >= 13},
        "line against average": {"line 15%+ above his average": known & (d["line"] >= (1 + FAR) * d["average"]), "line 15%+ below his average": known & (d["line"] <= (1 - FAR) * d["average"])},
        "last five": {"over in 0-1 of last 5": overs <= 1, "over in 4-5 of last 5": overs >= 4},
        "opponent": {"soft opponent": faced & (d["allowed"] >= 1.1 * d["league"]), "tough opponent": faced & (d["allowed"] <= 0.9 * d["league"])},
        "books": {"1-2 books": d["books"] <= 2, "6-7 books": d["books"] >= 6},
        "price": {"+100 or longer": d["price"] >= 2 - 1e-9, "-130 or shorter": d["price"] <= 1 + 100 / 130 + 1e-3},
        "teammates": {"teammates out": d["absent_targets"] >= ABSENT},
    }


# --- the search ------------------------------------------------------------------------------------------------------

def slate(d: pd.DataFrame, least: int = LEAST_GAMES) -> tuple[en.Slate, list[np.ndarray]]:
    """The engine's input, and each cell's bet numbers: the same player, stat and side in a game is one bet at either time."""
    names = np.sort(d["game_id"].unique())
    s = en.Slate("props", np.array([int(x[:4]) == SEASONS[0] for x in names]), least, least)
    d = d.assign(game=np.searchsorted(names, d["game_id"].to_numpy(str)), bet=d.groupby(ONCE, sort=False).ngroup())
    bets = []
    for h, x in d.groupby("h", sort=False):
        x = x.sort_values(["game", "bet"], kind="stable")
        c = conditions(x)
        cell = en.Cell("props", "best", h, x["game"].to_numpy(int), (x["side"] == "under").to_numpy(int), x["real"].to_numpy(float), x["claimed"].fillna(x["claimed"].mean()).to_numpy(float),
                       [n for g in c.values() for n in g], np.repeat(np.arange(len(c)), [len(g) for g in c.values()]), np.column_stack([m.fillna(False).to_numpy(bool) for g in c.values() for m in g.values()]))
        s.cells.append(cell)
        bets.append(x["bet"].to_numpy())
    return s, bets


def merge(systems: pd.DataFrame, s: en.Slate, bets: list[np.ndarray]) -> pd.DataFrame:
    """Strongest first, drop systems sharing more than half of their bets with one kept."""
    kept, sets = [], []
    for r in systems.sort_values("t_early", ascending=False).itertuples():
        x = set(bets[r.cell][en.chosen(s.cells[r.cell], r)].tolist())
        if any(len(x & y) > en.MAX_OVERLAP * len(x | y) for y in sets):
            continue
        kept.append(r.Index)
        sets.append(x)
    return systems.loc[kept]


def search(s: en.Slate, bets: list[np.ndarray]) -> tuple[pd.DataFrame, dict]:
    luck = en.Luck(len(s.early))
    keep, en.CHUNK = en.CHUNK, 1000  # a prop slate has fifty times the rows of a game-line slate
    try:
        d = en.scan(s, luck)
    finally:
        en.CHUNK = keep
    t = d["t_early"].to_numpy()
    c = en.threshold(t, luck)
    d["estimate"], spread = en.shrink(d)
    d["name"] = [f"{s.cells[r.cell].hours:g} h: " + " + ".join(s.cells[r.cell].names[i] for i in en.conditions(r)) for r in d.itertuples()]
    d["kept"], d["p_later"], d["validated"] = False, np.nan, False
    if c is not None:
        k = merge(d[t >= c], s, bets)
        p = en.later_p(k, s)
        d.loc[k.index, "kept"], d.loc[k.index, "p_later"], d.loc[k.index, "validated"] = True, p, en.benjamini_hochberg(p)
    worlds, good = luck.passing(), d["early"] >= 0.05
    at = lambda x: int(round((x - en.LEAST_T) / 0.05))  # noqa: E731
    top = d.nlargest(max(1, len(d) // 100), "t_early")
    return d, {"generated": sum(en.generated(x) for x in s.cells), "systems": len(d), "threshold": c, "passed": int((t >= c).sum()) if c is not None else 0, "above_2": int((t >= 2).sum()),
               "luck_above_2": float(worlds[:, at(2.0)].mean()), "luck_above_2_high": float(np.quantile(worlds[:, at(2.0)], 0.95)), "best_t": float(t.max()), "luck_best": float(np.quantile(luck.best, 0.95)),
               "spread": spread, "average": float(d["mean"].mean()), "top_early": float(top["early"].mean()), "top_later": float(top["later"].mean()),
               "good": int(good.sum()), "good_later": int((good & (d["later"] > 0)).sum()), "good_both": int((good & (d["later"] >= 0.05)).sum())}


# --- his three survivors -----------------------------------------------------------------------------------------------

def three(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    c = conditions(d)
    under = c["side"]["under"]
    return {"Reception unders, home favorites by 7+": d[under & (d["stat"] == "receptions") & c["place"]["home"] & c["role"]["favorite by 7+"]],
            "Unders at home, priced by 1-2 books": d[under & c["place"]["home"] & c["books"]["1-2 books"]],
            "Unders, line 15%+ above his average, over in 0-1 of last 5": d[under & c["line against average"]["line 15%+ above his average"] & (c["last five"]["over in 0-1 of last 5"])]}


def interval(d: pd.DataFrame, col: str = "real", level: float = 0.95) -> tuple[float, float, float] | None:
    d = d.dropna(subset=[col])
    g = d.groupby("game_id")[col].agg(["sum", "count"]).to_numpy(float)
    if len(g) < 10:
        return None
    i = np.random.default_rng(SEED).integers(0, len(g), (RESAMPLES, len(g)))
    low, high = np.quantile(g[i, 0].sum(1) / g[i, 1].sum(1), [(1 - level) / 2, (1 + level) / 2])
    return float(g[:, 0].sum() / g[:, 1].sum()), float(low), float(high)


def pct(x) -> str:
    if x is None or (np.isscalar(x) and pd.isna(x)):
        return "–"
    return f"{100 * x:+.1f}%" if np.isscalar(x) else f"{100 * x[0]:+.1f}% ({100 * x[1]:+.1f} to {100 * x[2]:+.1f})"


def report(d: pd.DataFrame, s: en.Slate, systems: pd.DataFrame, info: dict, commit: str, now: str) -> str:
    bets = lambda x: f"{x['real'].notna().sum():,}"  # noqa: E731
    line = lambda name, x, level=0.95: [name, bets(x), pct(interval(x, level=level)), *(pct(interval(x[x["game_id"].str[:4] == str(y)])) for y in SEASONS), pct(interval(x, "value"))]  # noqa: E731
    head = ["Bets", "Count", "Profit", *map(str, SEASONS), "Value at Pinnacle's last price"]
    late, level = d[d["h"] == 1.5], 1 - 0.05 / 3
    his = three(late)
    ci = {k: interval(x, level=level) for k, x in his.items()}
    held = [k for k, x in ci.items() if x is not None and x[1] > 0]
    kept = systems[systems["kept"]].sort_values(["validated", "estimate"], ascending=False).head(15)
    best = systems.sort_values("t_early", ascending=False)
    L = ["# Situations on player props, against luck: 2023–24 (MS-150)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.prop_situations`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum BB. Best price on five books at the line most books share. **Analysis, not betting advice; leads, never claims.**", "",
         f"**BB-1: {info['generated']:,} rules made, {info['systems']:,} distinct with enough games; {int(systems['kept'].sum())} beat luck in 2023 after merging, {int(systems['validated'].sum())} held in 2024. "
         f"BB-2: {len(held)} of his three hold.**", "", "## BB-1: the search", "",
         table(["Measure", "Real", "Luck"], [["Rules with t of 2 or more in 2023", f"{info['above_2']:,}", f"{info['luck_above_2']:,.0f} (95% of worlds below {info['luck_above_2_high']:,.0f})"],
                                             ["Best t in 2023", f"{info['best_t']:.1f}", f"95% of worlds below {info['luck_best']:.1f}"]]), "",
         f"The average rule lost {pct(-info['average']).lstrip('+')}. The best 1% of 2023 made {pct(info['top_early'])} then and {pct(info['top_later'])} in 2024. Of {info['good']:,} rules that made 5% or more in 2023, {info['good_later']:,} made anything in 2024 and "
         f"{info['good_both']:,} made 5% again. Estimated spread of true edges between rules: {pct(info['spread']).lstrip('+')}.", ""]
    show = kept if len(kept) else best.head(10)
    L += ["Rules that beat luck in 2023, after merging:" if len(kept) else "None beat luck in 2023. The ten strongest then, for the record:", "",
          table(["Rule", "2023 (games)", "2024 (games)", "p 2024", "Shrunk estimate", "Held"],
                [[r.name, f"{pct(r.early)} ({r.games_early})", f"{pct(r.later)} ({r.games_later})", "–" if pd.isna(r.p_later) else f"{r.p_later:.3f}", pct(r.estimate), "yes" if r.validated else "no"] for r in
                 (x._replace(name=x.name) for x in show.itertuples(name="R"))]), "",
          "## BB-2: his three survivors, in the NFL", "", f"Intervals for the whole period are {100 * level:.1f}%; the others are 95%.", "",
          table([*head, "Holds"], [[*line(k, x, level), "yes" if k in held else "no"] for k, x in his.items()]), "", "## Every bet, 1.5 hours out", "",
          table(head, [line("Every over", late[late["side"] == "over"]), line("Every under", late[late["side"] == "under"]),
                       *(line(f"{NAMES[k]}, under", late[(late["side"] == "under") & (late["stat"] == k)]) for k in pv.MARKETS.values())]), "",
          "_Football data: nflverse (CC-BY 4.0) and PFR via nflverse._", ""]
    return "\n".join(L)


def load() -> pd.DataFrame:
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn)
        rest = _frame(conn, "SELECT game_id, home_rest_days::float8 AS home_rest, away_rest_days::float8 AS away_rest FROM nfl_games WHERE season = ANY(%s)", (list(SEASONS),))
    kickoff = games.set_index("game_id")["kickoff"]
    q = pv.quotes(api.load("props", SEASONS), kickoff)
    lines = lines_24h(api.load("main", SEASONS, columns=["game_id", "at", "book", "market", "side", "point"]), kickoff)
    f, actual = football(games)
    f = f[f["season"].isin(SEASONS)]
    own = f.drop_duplicates(["game_id", "key"], keep=False)[["game_id", "key", "home", "home_team", "absent_targets"]]
    d = candidates(q).merge(actual, on=pg.PROP, how="left").merge(form(actual, f), on=pg.PROP, how="left").merge(own, on=["game_id", "key"], how="left")
    d = d.merge(rest, on="game_id", how="left").join(lines, on="game_id")
    at_home = d["team"] == d["home_team"]
    d["spread"], d["rest"] = np.where(at_home, d["spread"], -d["spread"]), np.where(at_home, d["home_rest"], d["away_rest"])
    d["hour"] = d["game_id"].map(kickoff).dt.tz_convert("America/New_York").dt.hour
    d["real"] = pv.profit(d["side"], d["line"], d["price"], d["actual"])
    d["value"] = pg.closing(d, q, pg.ratios(actual, pg.last_prices(q))) * d["price"] - 1
    return d.dropna(subset=["real"]).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if set(SEASONS) & {2025, 2026}:
        ap.error("2025 and 2026 are sealed")
    d = load()
    s, bets = slate(d)
    systems, info = search(s, bets)
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(d, s, systems, info, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))
    provenance.write_run_record(args.out, provenance.run_record("ms150-prop-situations", inputs=[{"table": "the-odds-api props", "rows": len(d)}], extra=info))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
