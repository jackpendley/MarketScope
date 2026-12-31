"""MS-170 and MS-179: BJ's frozen value rule at every Arizona book, at longer odds and early, once on 2026 (Addenda BL and BQ). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_every_book --rehearse [--out F]                 # 2020-24, each season from the other four
    STUDY_DATABASE_URL=... python -m marketscope_research.run_every_book --final --out reports/every-book.md  # BL-1 to BL-4, BQ-1 and BQ-2, once

Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import exchanges as ex
from . import good_prices as gp
from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from . import run_real_value as rr
from . import run_wider_value as wide
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_next_tests import once
from .small_markets import MINE

RECORD = ft.RECORD.parent / "every-book.json"
SEASON, WEEKS = 2026, 17
EXTRA = ("betrivers", "espnbet", "ballybet", "fanatics")        # kind C. espnbet is theScore Bet's feed
EXCHANGES = ("prophetx", "kalshi")                              # shown beside, after fees
BOOKS = (*MINE, *EXTRA, *EXCHANGES)
FEEDS = (*MINE, "espnbet", "betrivers", "betonlineag", "pinnacle")  # the nine the live checker reads (RULE_FEEDS)
PULLS = ("main", "quarter", "arizona")
SAME = 1e-9                                                     # two equal prices can differ by rounding once converted
LEAST, HALF = 0.005, 0.01                                       # BQ's look at smaller predictions, never claimed
KINDS = {"A": "A. Longer odds, last 3 days", "B": "B. Early, 3 to 7 days", "C": "C. Other Arizona sportsbooks"}
CLAIMS = ("BL-1", "BL-2", "BL-3", "BL-4", "BQ-1", "BQ-2")


# --- the alerts --------------------------------------------------------------------------------------------------------------

def alerts(s: pd.DataFrame) -> pd.DataFrame:
    """The wider rule's alerts. `group` is BJ for what the live rule could have sent, C for a kind C book, else A or B."""
    a = wide.alerts(s)
    return a.assign(group=np.where(a["book"].isin(EXTRA), "C", a["kind"]))


def new(a: pd.DataFrame) -> pd.DataFrame:
    return a[a["group"] != "BJ"]


def move_since_first(pin: pd.DataFrame, conv: gp.Converter) -> pd.DataFrame:
    """Side 1's chance at each Pinnacle quote less its chance at the game's first one in the files, both at the line of that moment."""
    p = pin.assign(p=gp.fair(pin["d1"], pin["d2"])).dropna(subset=["p"]).sort_values(["game_id", "market", "at"], kind="stable").drop_duplicates(["game_id", "market", "at"])
    first = p.drop_duplicates(["game_id", "market"])[["game_id", "market", "point", "p"]].rename(columns={"point": "point0", "p": "p0"})
    p = p.merge(first, on=["game_id", "market"]).reset_index(drop=True)
    p["move"] = np.nan
    for market, m in p.groupby("market"):
        p.loc[m.index, "move"] = m["p"] - rv.chance(conv, market, m["point0"], m["p0"], m["point"])
    return p[["game_id", "market", "at", "move"]]


def toward(s: pd.DataFrame) -> pd.Series:
    return pd.Series(np.where(s["side1"], s["move"], -s["move"]) > SAME, s.index)


def after_fees(d: pd.DataFrame) -> pd.DataFrame:
    """Exchange prices as they pay out, with the fees of Addendum K."""
    d = d.copy()
    for c in ("d1", "d2"):
        x = d[c].to_numpy(float)
        cost = 1 / x + ex.KALSHI_RATE / x * (1 - 1 / x)
        d[c] = np.select([d["book"] == "prophetx", d["book"] == "kalshi"], [1 + (x - 1) * (1 - ex.PROPHETX_FEE), 1 / cost], x)
    return d


# --- one season ------------------------------------------------------------------------------------------------------------------

def season(job: tuple) -> dict:
    """Every bettable quote of a season, with Pinnacle's move. The older seasons have two of the four kind C books."""
    year, games, final = job
    kickoff = games[games["season"] == year].set_index("game_id")["kickoff"]
    history, pulls = rg.history_before(games, year), PULLS if year == SEASON else ("main",)
    d, pin, exact = rv.rows_for(year, list(kickoff.index), kickoff, history, final, wide.DAYS, BOOKS, FEEDS if year == SEASON else None, pulls)
    p = pd.concat([api.load(x, [year], final_test=final, columns=rg.READ) for x in pulls if x != "arizona"], ignore_index=True)
    p = gp.quotes(p[(p["book"].astype(str) == "pinnacle") & p["game_id"].astype(str).isin(kickoff.index)])
    move = move_since_first(p[p["at"] < p["game_id"].map(kickoff)], gp.Converter(history))
    return {"rows": after_fees(d).merge(move, on=["game_id", "market", "at"], how="left"), "pin": pin, "exact": exact, "history": history, "kickoff": kickoff}


def candidates(job: tuple) -> pd.DataFrame:
    s, first, scores = job
    conv = gp.Converter(s["history"])
    c = gp.settle(rv.sides(s["rows"], first, conv, wide.ODDS).assign(p=0.0), s["pin"], s["exact"], s["kickoff"], conv)
    return c.assign(result=gp.result(c, scores))


# --- the claims ------------------------------------------------------------------------------------------------------------------

def gap(a: pd.DataFrame, col: str = "exact", draws: int = 5000, seed: int = gp.SEED) -> tuple[float, float, float] | None:
    """Mean of alerts Pinnacle had moved toward, less the mean of the others, resampling games."""
    a = a.dropna(subset=[col])
    g = a.assign(t=toward(a)).pivot_table(index="game_id", columns="t", values=col, aggfunc=["sum", "count"], observed=True)
    if len(g) < 10 or g.shape[1] < 4:
        return None
    m = g.fillna(0).to_numpy()                                   # sums: no, yes; counts: no, yes
    of = lambda x: x[..., 1] / x[..., 3] - x[..., 0] / x[..., 2]  # noqa: E731
    with np.errstate(invalid="ignore", divide="ignore"):
        drawn = of(m[np.random.default_rng(seed).integers(0, len(m), (draws, len(m)))].sum(axis=1))
    return float(of(m.sum(axis=0))), *map(float, np.nanquantile(drawn, [0.025, 0.975]))


def verdicts(s: pd.DataFrame) -> dict[str, dict]:
    """Every registered claim. BL-2 to BL-4 count only if BL-1 passes, and BQ-2 only if BQ-1 does. s: priced sides at sportsbooks."""
    a = alerts(s)
    n, moved, out = new(a), alerts(s[toward(s)]), {}
    for name, x, needs in (("BL-1", n, None), ("BL-2", n[n["group"] == "A"], "BL-1"), ("BL-3", n[n["group"] == "B"], "BL-1"), ("BL-4", n[n["group"] == "C"], "BL-1"), ("BQ-1", moved, None)):
        b = rg.interval(x, "exact")
        out[name] = {"passes": bool(b and b.low > 0) and (needs is None or out[needs]["passes"]), "alerts": len(x), "exact": int(x["exact"].notna().sum()),
                     "predicted": float(x["value"].mean()) if len(x) else None, "value": [b.value, b.low, b.high] if b else None}
    d = gap(a)
    out["BQ-2"] = {"passes": bool(d and d[1] > 0) and out["BQ-1"]["passes"], "alerts": len(a), "exact": int(a["exact"].notna().sum()), "predicted": None, "value": list(d) if d else None}
    return out


def cuts(s: pd.DataFrame, exchange: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    a = alerts(s)
    n, moved, rows = new(a), alerts(s[toward(s)]), []
    for k, label in KINDS.items():
        x = n[n["group"] == k]
        rows += [(f"**{label}**", x), *((f"{k}: {m}", y) for m, y in x.groupby("market")), *((f"{k}: {b}", y) for b, y in x.groupby("book"))]
    days = n["days"]
    small = s[(s["days"] <= rv.DAYS) & s["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6) & s["book"].isin(MINE) & s["value"].between(LEAST, HALF, inclusive="left") & toward(s)]
    return [("**All new alerts (BL-1)**", n), *rows, ("New, under a day", n[days < 1]), ("New, 1 to 3 days", n[days.between(1, 3)]), ("New, 3 to 7 days", n[days > 3]),
            ("The live rule's kind, within the wider rule", a[a["group"] == "BJ"]), ("The live rule alone, five books", alerts(s[(s["days"] <= rv.DAYS) & s["book"].isin(MINE)]).query("kind == 'BJ'")),
            ("The whole wider rule", a), ("**Alerting only while moved toward (BQ-1)**", moved), ("At the alert, moved toward", a[toward(a)]), ("At the alert, not moved toward", a[~toward(a)]),
            *((f"{m}, moved toward", x[toward(x)]) for m, x in a.groupby("market")), *((f"{m}, not moved toward", x[~toward(x)]) for m, x in a.groupby("market")),
            ("Predicted 0.5 to 1%, moved toward, five books", rv.alerts(small, LEAST)), *((f"{b}, after fees", alerts(exchange[exchange["book"] == b])) for b in EXCHANGES)]


NAMES = {"BL-1": "all new alerts", "BL-2": "longer odds", "BL-3": "early prices", "BL-4": "other Arizona sportsbooks", "BQ-1": "alerting only while Pinnacle has moved toward the side",
         "BQ-2": "moved toward, less not moved toward"}


def report(s: pd.DataFrame, exchange: pd.DataFrame, title: str, final: bool, commit: str, now: str) -> str:
    v = verdicts(s)
    rows = [[k, len(x), f"{100 * x['value'].mean():+.2f}%" if len(x) else "–", *rg.row(k, x)[2:], f"{x['exact'].sum() / s['season'].nunique():.1f}"] for k, x in cuts(s, exchange)]
    said = []
    for k in CLAIMS:
        x = v[k]["value"]
        shown = "too few to say" if x is None else f"{100 * x[0]:+.2f}{' points' if k == 'BQ-2' else '%'} ({100 * x[1]:+.2f} to {100 * x[2]:+.2f})"
        said.append(f"- **{k}, {NAMES[k]}:** {shown} on {v[k]['exact']:,} prices with an exact close." + ((" It passes." if v[k]["passes"] else " Not proven.") if final else ""))
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_every_book`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addenda BL and BQ. Values are expected profit per unit at Pinnacle's close; 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        *([] if final else ["**A rehearsal on seasons the rules were chosen on, each priced from the other four, without Bally Bet and Fanatics. It proves nothing.**", ""]), *said, "",
        table(["Alerts", "Count", "Predicted value", "With an exact close", "Exact value", "Converted value", "Actual results", "Units a season"], rows), "",
        "Only the lines above the table are tests. The rest is shown beside them and never claimed.", "", "_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._", ""])


def rehearse(games: pd.DataFrame, scores: pd.DataFrame, pool: ProcessPoolExecutor) -> pd.DataFrame:
    s = dict(zip(rr.OPENED, pool.map(season, [(y, games, False) for y in rr.OPENED])))
    late = {y: x["rows"][(x["rows"]["days"] <= rv.DAYS) & x["rows"]["book"].isin(MINE)] for y, x in s.items()}
    c = dict(zip(rr.OPENED, pool.map(candidates, [(s[y], rv.fit_first(pd.concat([late[o] for o in rr.OPENED if o != y])), scores) for y in rr.OPENED])))
    got = []
    for y in rr.OPENED:
        past = pd.concat([c[o] for o in rr.OPENED if o != y])
        got.append(c[y].assign(season=y, value=rv.predict(c[y], rv.fit_second(past[(wide.kind(past) == "BJ") & past["book"].isin(MINE)]))))
    return pd.concat(got, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final:
        once(RECORD, args.out, ap)
        for p in PULLS:
            if not list((api.root_dir() / p / f"season={SEASON}").glob("*.parquet")):
                ap.error(f"the {p} prices of {SEASON} haven't been bought and built")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, SEASON if args.final else rr.OPENED[-1], final_test=args.final)
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.final:
        games = games[(games["season"] < SEASON) | (games["week"] <= WEEKS)]
        left = games[(games["season"] == SEASON) & games["margin"].isna()]
        if len(left):
            ap.error(f"{len(left)} games of weeks 1 to {WEEKS} have no result yet")
    scores = games.set_index("game_id")[["margin", "points"]]
    if args.final:
        rule = json.loads(rr.RULE.read_text())
        c = candidates((season((SEASON, games, True)), rule["first"], scores))
        s = c.assign(season=SEASON, value=rv.predict(c, rule["second"]))
    else:
        with ProcessPoolExecutor(wide.WORKERS, mp_context=mp.get_context("spawn")) as pool:
            s = rehearse(games, scores, pool)
    exchange, s = s[s["book"].isin(EXCHANGES)], s[~s["book"].isin(EXCHANGES)].reset_index(drop=True)
    if args.final:
        RECORD.write_text(json.dumps(verdicts(s), indent=1))
    out = report(s, exchange, f"The value rule at every Arizona book, {SEASON} (MS-170, MS-179)" if args.final else "Rehearsal of the every-book rule, 2020–24 (MS-170, MS-179)", args.final, commit, now)
    if args.out:
        args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
