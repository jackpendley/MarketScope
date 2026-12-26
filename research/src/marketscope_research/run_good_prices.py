"""MS-116 good prices on paid history (research/PREREGISTRATION.md Addendum AK). Read-only on the database.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_good_prices --phase pilot [--cap 10000]
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_good_prices --phase build --out reports/good-prices-build.md
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_good_prices --phase check --out reports/good-prices-check.md

`pilot` compares one 2026 week with the free feed, and 40 moments with our own live snapshots. The paid history must agree
with one of them (Addendum AK, Amendment 1). With `--cap` it buys the 40 calls if they are missing (1,200 credits). `build` reads 2020-22. `check` reads 2023-24, runs
once, and refuses unless the build passed. 2025 is sealed. Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import good_prices as gp
from . import provenance
from . import sharp_market as sm
from .data import _frame, connect
from .lake import theoddsapi as api
from .run_early_totals import table

REPO = Path(__file__).resolve().parents[3]
LOCAL = api.root_dir() / "studies"
PILOT = LOCAL / "pilot.json"
BUILD, CHECK = (2020, 2021, 2022), (2023, 2024)
LEAST_AGREEMENT, LEAST_EXACT = 0.90, 300
LEAST_OWN = 0.95  # Amendment 1: agreement with our own live snapshots that explains a gap to the free feed
SNAPSHOTS = ("2026-10-16", "2026-11-10", 40)  # inside weeks 1-9
OTHER_REFERENCES = ("circasports", "betonlineag")
THRESHOLDS = (0.0, 0.01, 0.02, 0.03)
TABLES = (*THRESHOLDS, *OTHER_REFERENCES)
READ = ["game_id", "at", "commence", "book", "market", "side", "point", "price", "updated"]


def load_games(conn, first: int, last: int, final_test: bool = False) -> pd.DataFrame:
    """Closes and results. Only the final test can ask for 2025 and later."""
    if last >= api.SEALED_SEASON and not final_test:
        raise api.HistoryError(f"{api.SEALED_SEASON} is sealed for the final test (Addendum AK)")
    g = _frame(conn, """SELECT game_id, season, week, kickoff_utc AS kickoff, nflverse_close_home_spread::float8 AS home_line,
                               nflverse_close_total::float8 AS total, (home_score - away_score)::float8 AS margin,
                               (home_score + away_score)::float8 AS points
                        FROM nfl_games WHERE season BETWEEN %s AND %s""", (first, last))
    return g.assign(kickoff=pd.to_datetime(g["kickoff"], utc=True))


def history_before(games: pd.DataFrame, season: int) -> pd.DataFrame:
    return games[(games["season"] < season)].dropna(subset=["home_line", "total", "margin", "points"])


def study_part(job: tuple) -> dict:
    """One group of games: positions at each threshold, their features and their values at the close."""
    d, exact, history, kickoff = job
    conv = gp.Converter(history)
    q = gp.quotes(d)
    r = gp.with_pinnacle(q, conv)
    e = gp.quotes(exact) if len(exact) else q.iloc[:0]
    # Pinnacle's own line 15 minutes before kickoff counts as exact too.
    main = q[(q["book"] == "pinnacle") & ((q["game_id"].map(kickoff) - q["at"]).between(pd.Timedelta(minutes=15), pd.Timedelta(minutes=35)))]
    e = pd.concat([e, main.sort_values("at").drop_duplicates(["game_id", "market"], keep="last")], ignore_index=True)
    out, errors = {}, 0
    for least in THRESHOLDS:
        p, bad = gp.positions(r, least)
        out[least] = gp.settle(p, q, e, kickoff, conv) if len(p) else p
        if least == gp.MIN_VALUE:
            errors = bad
            if len(p):
                out[least] = out[least].join(gp.features(p, r, q).add_prefix("f_"))
    for ref in OTHER_REFERENCES:
        p, _ = gp.positions(gp.with_pinnacle(q, conv, ref))
        out[ref] = gp.settle(p, q, e, kickoff, conv) if len(p) else p
    return {"positions": out, "errors": errors}


def study_season(season: int, games: pd.DataFrame, workers: int = 6, size: int = 24) -> tuple[dict, int]:
    d = api.load("main", [season], columns=READ)
    extra = api.load("extra", [season], columns=READ)
    if len(extra):
        k = extra["game_id"].astype(str).map(games.set_index("game_id")["kickoff"])
        extra = extra[(extra["book"].astype(str) == "pinnacle") & extra["market"].isin(list(gp.ALTERNATE))
                      & ((k - extra["at"]) <= pd.Timedelta(hours=1))]
    history = history_before(games, season)
    kickoff = games[games["season"] == season].set_index("game_id")["kickoff"]
    ids = kickoff.sort_values().index
    group = pd.Series(range(len(ids)), ids) // size
    of = d["game_id"].astype(str).map(group)
    of_extra = extra["game_id"].astype(str).map(group)
    jobs = [(d[of == i], extra[of_extra == i], history, kickoff) for i in range(group.max() + 1)]
    with ProcessPoolExecutor(workers) as pool:
        got = list(pool.map(study_part, jobs))
    return {t: pd.concat([g["positions"][t] for g in got], ignore_index=True).assign(season=season) for t in TABLES}, \
        sum(g["errors"] for g in got)


def interval(d: pd.DataFrame, col: str) -> evl.Boot | None:
    d = d.dropna(subset=[col])
    return evl.mean_bootstrap(d, col, "game_id") if d["game_id"].nunique() >= 10 else None


def show(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{100 * b.value:+.2f}% ({100 * b.low:+.2f} to {100 * b.high:+.2f})"


def row(label: str, d: pd.DataFrame) -> list:
    if d.empty:  # for example, a reference book the history doesn't have
        return [label, 0, 0, "–", "–", "–"]
    return [label, len(d), int(d["exact"].notna().sum()), show(interval(d, "exact")), show(interval(d, "converted")), show(interval(d, "result"))]


def breakdown(d: pd.DataFrame) -> str:
    days = (d["commence"] - d["at"]) / pd.Timedelta(days=1)
    cuts = [("**All (registered)**", d)]
    for c, name in (("season", ""), ("market", ""), ("book", "")):
        cuts += [(f"{name}{k}", x) for k, x in d.groupby(c)]
    cuts += [("Under a day before", d[days < 1]), ("1 to 3 days before", d[(days >= 1) & (days < 3)]), ("3 to 7 days before", d[days >= 3]),
             ("On Pinnacle's own number", d[d["gap"] == 0]), ("On a better number", d[d["gap"] > 0]), ("On a worse number", d[d["gap"] < 0]),
             ("Without the longest-standing tenth", d[d["f_stood"] <= d["f_stood"].quantile(0.9)])]
    return table(["Positions", "Count", "With an exact price", "Exact value", "Converted value", "Actual results, never a claim"], [row(n, x) for n, x in cuts])


def own_agreement(own: pd.DataFrame, paid: pd.DataFrame) -> dict:
    """Share of our own live quotes that the paid history shows with the same line and price, at most 11 minutes apart."""
    keys = ["game_id", "book", "market", "side"]
    own, paid = own.astype({k: str for k in keys}), paid.astype({k: str for k in keys})
    own, paid = (d.assign(at=pd.to_datetime(d["at"], utc=True).astype("datetime64[ns, UTC]")).sort_values("at") for d in (own, paid))
    paid = paid[["at", *keys, "point", "price"]].assign(found=True)
    z = pd.merge_asof(own, paid, on="at", by=keys, direction="nearest", tolerance=pd.Timedelta("11min"), suffixes=("", "_paid"))
    z = z[z["found"].notna()]
    line = z["point"].fillna(0) == z["point_paid"].fillna(0)
    price = (z["decimal"] - z["price"]).abs() <= 0.005 + 0.005 * z["decimal"]  # the paid prices are rounded decimals
    return {"quotes": len(z), "same_line": float(line.mean()), "same_line_and_price": float((line & price).mean())}


def own_snapshots(cap: int | None = None) -> dict | None:
    """The paid history at 40 of our own live snapshots' times. None if those calls haven't been bought."""
    first, last, count = SNAPSHOTS
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        runs = _frame(conn, """SELECT ingestion_run_id AS run, min(observed_at) AS at FROM odds_observations
                               WHERE source = 'the-odds-api' AND observed_at BETWEEN %s AND %s GROUP BY 1 ORDER BY 2""", (first, last))
        runs = runs.iloc[np.unique(np.linspace(0, len(runs) - 1, count).round().astype(int))]
        own = _frame(conn, """SELECT g.game_id, o.bookmaker_key AS book, o.market_type::text AS market, o.selection::text AS side,
                                     o.point::float8 AS point, o.american_price AS american, o.observed_at AS at
                              FROM odds_observations o JOIN nfl_games g ON g.event_id = o.event_id
                              WHERE o.source = 'the-odds-api' AND o.ingestion_run_id = ANY(%s) AND g.kickoff_utc > o.observed_at""",
                     (list(runs["run"]),))
        games = api.load_games(conn, [2026])
    jobs = [api.snapshot_job("check", 2026, t) for t in pd.to_datetime(runs["at"], utc=True)]
    if cap is not None:
        api.fetch(jobs, api.Client(os.environ["ODDS_API_KEY"]), cap)
    files = [p for p in (api.raw_path(j, api.root_dir()) for j in jobs) if p.exists()]
    if len(files) < len(jobs):
        return None
    find = api.match_games(games)
    paid = api.frame([x for p in files for x in api.parse(json.loads(gzip.decompress(p.read_bytes())), find)])
    own["decimal"] = 1 + np.where(own["american"] > 0, own["american"] / 100, 100 / own["american"].abs())
    return own_agreement(own, paid)


def explained(free: float, own: dict | None) -> bool:
    """Addendum AK's stop rule, with Amendment 1."""
    return free >= LEAST_AGREEMENT or bool(own and own["same_line_and_price"] >= LEAST_OWN)


def pilot(cap: int | None = None) -> dict:
    """Share of DraftKings and FanDuel quotes with the same line and price in both providers at the same moment."""
    season, _ = api.PILOT_WEEK
    d = api.load("pilot", [season], columns=READ)
    q = gp.quotes(d)
    q = q[q["book"].isin(["draftkings", "fanduel"]) & q["market"].isin(["spreads", "totals"])]
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        m = _frame(conn, """SELECT g.game_id, m.bookmaker_key, m.market_type, m.changed_at, m.point::float8 AS point, m.price1, m.price2,
                                   m.limit1::float8 AS limit1, g.game_id AS event_id
                            FROM line_moves m JOIN nfl_games g ON g.event_id = m.event_id
                            WHERE g.game_id = ANY(%s) AND m.bookmaker_key IN ('draftkings', 'fanduel')
                              AND m.market_type IN ('spreads', 'totals')""", (sorted(q["game_id"].unique()),))
    m["changed_at"] = pd.to_datetime(m["changed_at"], utc=True)
    books = {k: sm.timelines(x) for k, x in m.groupby("market_type")}
    decimal = lambda a: 1 + (a / 100 if a > 0 else 100 / -a)  # noqa: E731
    rows = []
    for x in q.itertuples():
        b = books.get(x.market, {}).get(x.game_id, {}).get(x.book)
        old = b.at(x.at) if b else None
        if old is not None:
            line = old.point == x.point
            rows.append((x.book, line, line and abs(decimal(old.price1) - x.d1) < 0.011 and abs(decimal(old.price2) - x.d2) < 0.011))
    got = pd.DataFrame(rows, columns=["book", "line", "both"])
    out = {"quotes": len(got), "same_line": float(got["line"].mean()), "same_line_and_price": float(got["both"].mean()),
           "by_book": got.groupby("book")["both"].mean().to_dict(), "own_snapshots": own_snapshots(cap)}
    out["agrees_with_free_feed"] = out["same_line_and_price"] >= LEAST_AGREEMENT
    out["passed"] = explained(out["same_line_and_price"], out["own_snapshots"])
    LOCAL.mkdir(parents=True, exist_ok=True)
    PILOT.write_text(json.dumps(out, indent=1))
    return out


def seasons_of(phase: str) -> tuple[int, ...]:
    return BUILD if phase == "build" else CHECK


def collect(phase: str, games: pd.DataFrame) -> tuple[dict, int]:
    parts, errors = [], 0
    for s in seasons_of(phase):
        got, bad = study_season(s, games)
        parts.append(got)
        errors += bad
    scores = games.set_index("game_id")[["margin", "points"]]
    out = {t: pd.concat([p[t] for p in parts], ignore_index=True) for t in TABLES}
    for d in out.values():
        d["result"] = gp.result(d, scores)
    return out, errors


def choose(train: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """AK-2, season by season: each test season's model sees earlier seasons only."""
    names = [f"f_{c}" for c in gp.FEATURES]
    every, sizes, out = pd.concat([train, test], ignore_index=True).dropna(subset=["converted"]), {}, []
    for s in sorted(test["season"].unique()):
        past, now = every[every["season"] < s], test[test["season"] == s]
        model, leaves = gp.fit(past[names].set_axis(gp.FEATURES, axis=1), past["converted"], past["season"])
        sizes[int(s)] = leaves
        out.append(now.assign(predicted=model.predict(now[names].set_axis(gp.FEATURES, axis=1))))
    d = pd.concat(out, ignore_index=True)
    return d.assign(kept=d["predicted"] >= gp.MIN_VALUE), sizes


def verdict_check(d: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    exact, conv = interval(d, "exact"), interval(d, "converted")
    x = d.dropna(subset=["exact"])
    share = float(x["kept"].mean()) if len(x) else 0.0
    diff = gp.kept_minus_all(x, "exact") if len(x) and x["kept"].any() else None
    p = {"AK-1": exact.p if exact else 1.0, "AK-2": diff.p if diff else 1.0}
    enough = len(x) >= LEAST_EXACT
    one = bool(exact and exact.low > 0 and conv and conv.value > 0)
    two = bool(one and diff and diff.low > 0 and share >= gp.KEEP_SHARE)
    return {"AK-1": "passes" if one else "fails" if enough else "inconclusive", "AK-2": "passes" if two else "fails" if enough else "inconclusive",
            "exact": len(x), "kept_share": share, "difference": None if diff is None else diff.__dict__, "p": p, "holm": evl.holm(p)}, x


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["pilot", "build", "check"], required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cap", type=int, help="pilot only: buy the missing comparison calls, within this many credits ever spent")
    args = ap.parse_args()
    if args.phase == "pilot":
        print(json.dumps(pilot(args.cap), indent=1))
        return
    if args.out is None:
        ap.error("--out is required")
    if not PILOT.exists() or not json.loads(PILOT.read_text())["passed"]:
        ap.error("the two providers haven't been shown to agree: run --phase pilot")
    built = LOCAL / "build.json"
    if args.phase == "check":
        if not built.exists() or not json.loads(built.read_text())["passed"]:
            ap.error("AK-1 did not pass its build, so the check is not run (Addendum AK)")
        if (LOCAL / "check.json").exists():
            ap.error("the check has already been run once")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, 2003, 2024)
    all_, errors = collect(args.phase, games)
    d = all_[gp.MIN_VALUE]
    commit, _ = provenance.git_state(REPO)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    weeks = games[games["season"].isin(seasons_of(args.phase))].groupby("season")["week"].nunique().sum()
    per_week = len(d) / weeks
    L = [f"# Good prices, {args.phase}: {seasons_of(args.phase)[0]}–{str(seasons_of(args.phase)[-1])[2:]} (MS-116)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_good_prices --phase {args.phase}`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AK, before the prices were bought. A good price is at least 1% better "
         "than Pinnacle's fair price and still there at the next snapshot. Values are expected profit per unit at Pinnacle's close; "
         "intervals resample games. **Analysis, not betting advice.**", ""]
    if args.phase == "build":
        b = interval(d, "converted")
        record = {"passed": bool(b and b.low > 0), "positions": len(d), "per_week": per_week, "errors": errors,
                  "converted": None if b is None else [b.value, b.low, b.high]}
        d.to_parquet(LOCAL / "build.parquet")
        L += [f"**AK-1, build:** {'passes, so the check may be run' if record['passed'] else 'fails: the check is not run'}. "
              f"Converted value {show(b)} over {len(d):,} positions.", ""]
    else:
        d, sizes = choose(pd.read_parquet(LOCAL / "build.parquet"), d)
        record, x = verdict_check(d)
        record |= {"passed": record["AK-1"] == "passes", "positions": len(d), "per_week": per_week, "errors": errors, "tree_sizes": sizes}
        L += [f"**AK-1, the rule:** {record['AK-1']}. Exact value {show(interval(d, 'exact'))}, converted {show(interval(d, 'converted'))}.", "",
              f"**AK-2, the model:** {record['AK-2']}. It keeps {100 * record['kept_share']:.0f}% of positions.", "",
              table(["Positions", "Count", "With an exact price", "Exact value", "Converted value", "Actual results, never a claim"],
                    [row("Kept by the model", d[d["kept"]]), row("Left out by the model", d[~d["kept"]])]), "",
              "- **Holm across the two:** " + ", ".join(f"{k} {'survives' if v else 'does not survive'}" for k, v in record["holm"].items()) + ".", ""]
    L += ["## Where the value was", "", breakdown(d), "", "## Other thresholds (never claimed)", "",
          table(["Positions", "Count", "With an exact price", "Exact value", "Converted value", "Actual results, never a claim"],
                [row(f"{100 * t:.0f}% or more", all_[t]) for t in THRESHOLDS]), "",
          "## Another book as the fair price (never claimed)", "", "Values are still measured at Pinnacle's close.", "",
          table(["Fair price from", "Count", "With an exact price", "Exact value", "Converted value", "Actual results, never a claim"],
                [row(n, all_[k]) for k, n in (("circasports", "Circa"), ("betonlineag", "BetOnline"))]), "",
          "## Positions a week, by book", "",
          table(["Book", "A week"], [[k, f"{n / weeks:.1f}"] for k, n in d["book"].astype(str).value_counts().items()]), "",
          f"- **How often:** {per_week:.0f} positions a week.",
          f"- **Left out as errors:** {errors:,} quotes worth more than 10%.",
          "", "Prices that last under 15 minutes, stake limits and refused bets can't be seen here.", ""]
    args.out.write_text("\n".join(L))
    LOCAL.mkdir(parents=True, exist_ok=True)
    (LOCAL / f"{args.phase}.json").write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record(f"ms116-good-prices-{args.phase}", inputs=[
        {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api history", "rows": len(d)}], extra=record))
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
