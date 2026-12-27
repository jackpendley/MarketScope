"""MS-149: are S1 and S2 real, or was the free feed late? (research/PREREGISTRATION.md, Addendum BA). Read-only, runs once.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_late_feed --out reports/late-feed.md

    ... --lines --out reports/late-feed-lines.md      # made after the result: do the feeds name the same main line?

BA-1: of the spread changes Pinnacle and a retail book both make within an hour, how often is Pinnacle first?
BA-2: is a retail book's old number, still up at the next snapshot after Pinnacle moved, worth anything at its price?
Paid prices for the regular seasons 2020-24, seen every 10 to 20 minutes. Lines are home spreads; reports never carry prices.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import good_prices as gp
from . import provenance
from . import sharp_market as sm
from .data import _frame, connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_final_test import mean
from .run_good_prices import READ, history_before, load_games

SEASONS = (2020, 2021, 2022, 2023, 2024)
PIN = "pinnacle"
NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "williamhill_us": "Caesars", "hardrockbet": "Hard Rock"}
FRESH = NEXT = pd.Timedelta(minutes=20)
AHEAD, NOT_LATE = pd.Timedelta(days=7), pd.Timedelta(minutes=15)
STANDARD, WORST = 1 + 100 / 110, 1 + 100 / 125  # -110 and -125
LEVEL = 0.975  # two tests
MIN_PAIRS, MIN_CASES = 200, 100
HOURS = (("Over 48 hours before", 48, np.inf), ("6 to 48 hours", 6, 48), ("Under 6 hours", 0, 6))
MOVE = ["game_id", "book", "at", "old", "new", "home", "had", "first", "price_first", "next", "at_next", "price_next", "stayed"]


# --- what each snapshot showed -------------------------------------------------------------------------------------

class Seen:
    """One book's spread in one game at each snapshot that showed it. `changes` is what S1's matching asks for."""

    def __init__(self, d: pd.DataFrame):
        d = d.sort_values("at")
        self.rows = {t: (p, a, b) for t, p, a, b in zip(d["at"], d["point"], d["d1"], d["d2"])}

    def changes(self) -> list[tuple]:
        out, last = [], None
        for t, (point, *_prices) in self.rows.items():
            if last is not None and point != last:
                out.append((t, last, point, None))
            last = point
        return out


def spreads(d: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """Usable home spreads of Pinnacle and S1's retail books in the last seven days. `kickoff` names the games to keep."""
    d = d[(d["market"].astype(str) == "spreads") & d["book"].astype(str).isin([PIN, *sm.RETAIL]) & (d["at"] - d["updated"] <= FRESH)]
    lead = d["game_id"].astype(str).map(kickoff) - d["at"]
    q = gp.quotes(d[(lead > pd.Timedelta(0)) & (lead <= AHEAD)])
    return q.drop_duplicates(["game_id", "at", "book"])


def panel(q: pd.DataFrame) -> tuple[dict[str, dict[str, Seen]], dict[str, list]]:
    """Each game's books, and the snapshots that showed the game at all."""
    books = {g: {b: Seen(x) for b, x in d.groupby("book")} for g, d in q.groupby("game_id")}
    return books, {g: sorted(d["at"].unique()) for g, d in q.groupby("game_id")}


# --- BA-1 and BA-2 ---------------------------------------------------------------------------------------------------

def pairs(books: dict, kickoff: pd.Series) -> pd.DataFrame:
    """Matched Pinnacle-retail changes. `first` is empty for a tie: both changes came in the same snapshot."""
    p = sm.s1_pairs(books, kickoff)
    p = p[p["ref"] == PIN].rename(columns={"event_id": "game_id", "retail": "book"})
    return p.assign(first=p["lead"].map({"ref": 1.0, "retail": 0.0}).astype(float))


def moves(books: dict, times: dict, kickoff: pd.Series) -> pd.DataFrame:
    """One row per Pinnacle change and retail book: whether the old number was up before, at the change and at the next snapshot."""
    out = []
    for g, by in books.items():
        if PIN not in by:
            continue
        grid = times[g]
        place = {t: i for i, t in enumerate(grid)}
        for t, old, new, _ in by[PIN].changes():
            i, home = place[t], new < old
            after = grid[i + 1] if i + 1 < len(grid) and grid[i + 1] - t <= NEXT else None
            for k in sm.RETAIL:
                if k not in by:
                    continue
                rows = by[k].rows
                here = lambda at: at in rows and rows[at][0] == old  # noqa: B023, E731
                price = lambda at: rows[at][1 if home else 2] if at is not None and here(at) else np.nan  # noqa: B023, E731
                gone = next((x for x in grid[i:] if not here(x)), kickoff[g])
                out.append((g, k, t, old, new, home, here(grid[i - 1]), here(t), price(t), after is not None and here(after), after,
                            price(after), (gone - t) / pd.Timedelta(minutes=1)))
    m = pd.DataFrame(out, columns=MOVE)
    return m.assign(at_next=pd.to_datetime(m["at_next"], utc=True))


def cases(m: pd.DataFrame, q: pd.DataFrame, kickoff: pd.Series, conv: gp.Converter, when: str = "next") -> pd.DataFrame:
    """The old numbers as bets at -125 or better, at the next snapshot (registered) or the first one, valued at Pinnacle's last line."""
    at = "at_next" if when == "next" else "at"
    p = m[m[when].astype(bool) & (m[f"price_{when}"] >= WORST - 1e-3)]
    p = p.assign(at=p[at], decimal=p[f"price_{when}"], point=p["old"], side1=p["home"].astype(bool), market="spreads", p=np.nan)
    p = p[p["game_id"].map(kickoff) - p["at"] >= NOT_LATE][["game_id", "book", "at", "market", "point", "new", "side1", "decimal", "p"]]
    p = gp.settle(p.reset_index(drop=True), q, q.iloc[:0], kickoff, conv)
    toward = np.where(p["side1"], 1, -1)
    close = p["point_close"].where(p["converted"].notna())
    return p.assign(value=p["converted"], points=toward * (p["point"] - close), start=toward * (p["point"] - p["new"]),
                    later=toward * (p["new"] - close))


def standard(c: pd.DataFrame) -> pd.DataFrame:
    return c[c["decimal"] >= STANDARD - 1e-3]


def season_part(job: tuple) -> dict:
    season, kickoff, history = job
    q = spreads(api.load("main", [season], columns=READ), kickoff)
    return study(q, kickoff, gp.Converter(history))


def study(q: pd.DataFrame, kickoff: pd.Series, conv: gp.Converter) -> dict:
    books, times = panel(q)
    m = moves(books, times, kickoff)
    return {"pairs": pairs(books, kickoff), "moves": m, "next": cases(m, q, kickoff, conv), "first": cases(m, q, kickoff, conv, "first"),
            "games": len(books)}


def verdict(b, count: int, least: int, null: float) -> str:
    if b is not None and count >= least and b.low > null:
        return "holds"
    return "inconclusive" if b is None or count < least else "does not hold"


# --- the feed itself ---------------------------------------------------------------------------------------------------

def free_at(books: dict[str, dict[str, sm.Book]], times: dict[str, list]) -> pd.DataFrame:
    """What the free feed said at the given moments."""
    decimal = lambda a: 1 + (a / 100 if a > 0 else 100 / -a)  # noqa: E731
    out = []
    for g, by in books.items():
        grid = times.get(g, [])
        if not len(grid):
            continue
        stamps = pd.DatetimeIndex(grid).tz_convert("UTC").tz_localize(None).to_numpy("datetime64[ns]")
        for k, b in by.items():
            for t, i in zip(grid, np.searchsorted(b.times, stamps, side="right") - 1):
                x = b.quotes[i] if i >= 0 else None
                if x is not None:
                    out.append((g, t, k, x.point, decimal(x.price1), decimal(x.price2)))
    return pd.DataFrame(out, columns=["game_id", "at", "book", "point", "d1", "d2"])


def free_feed(conn, where: str, args: tuple) -> tuple[dict, pd.Series]:
    """The free feed's spreads, from `line_moves`."""
    d = _frame(conn, f"""SELECT g.game_id AS event_id, g.kickoff_utc AS kickoff, m.bookmaker_key, m.changed_at, m.point::float8 AS point,
                                m.price1, m.price2, m.limit1::float8 AS limit1
                         FROM line_moves m JOIN nfl_games g ON g.event_id = m.event_id
                         WHERE m.market_type = 'spreads' AND m.bookmaker_key = ANY(%s) AND {where}""", ([PIN, *sm.RETAIL], *args))
    d["changed_at"], d["kickoff"] = pd.to_datetime(d["changed_at"], utc=True), pd.to_datetime(d["kickoff"], utc=True)
    kickoff = d.groupby("event_id")["kickoff"].first()
    return sm.timelines(d), kickoff


def feed_checks(conn) -> list[dict]:
    """Week 5 of 2026 in both feeds at the same moments, then S1's 2026 games in the free feed at exact and at coarse times."""
    season, week = api.PILOT_WEEK
    free, kickoff = free_feed(conn, "g.season = %s AND g.week = %s", (season, week))
    books, times = panel(spreads(api.load("pilot", [season], columns=READ), kickoff))
    coarse, _ = panel(free_at({g: free[g] for g in books}, times))
    both = [{"name": f"Week {week} of {season}, {n}", "pairs": pairs(b, kickoff), "moves": moves(b, times, kickoff), "games": len(b)}
            for n, b in (("paid prices", books), ("free feed, same moments", coarse))]
    free, kickoff = free_feed(conn, "g.season = 2026 AND g.game_type = 'REG' AND g.home_score IS NOT NULL AND g.kickoff_utc < %s",
                              (sm.CONFIRMATION_END,))
    grid = {g: list(pd.date_range(k - AHEAD, k, freq="15min", inclusive="left")) for g, k in kickoff.items()}
    exact = pairs(free, kickoff)
    coarse, _ = panel(free_at(free, grid))
    return [*both, {"name": "S1's 2026 games, free feed, exact times", "pairs": exact[exact["hours_out"] <= 168], "moves": None, "games": len(free)},
            {"name": "S1's 2026 games, free feed, every 15 minutes", "pairs": pairs(coarse, kickoff), "moves": moves(coarse, grid, kickoff),
             "games": len(coarse)}]


def line_check(q: pd.DataFrame, free: dict, conv: gp.Converter, hours: float = 0) -> pd.DataFrame:
    """Each paid quote beside the free feed's at the same moment (or `hours` earlier): the lines, and the gap between their prices.

    `gap`: points of probability that the home side covers the paid line, after moving the free feed's price to it."""
    back = pd.Timedelta(hours=hours)
    f = free_at(free, {g: [t - back for t in sorted(d.unique())] for g, d in q.groupby("game_id")["at"]})
    f["at"] = f["at"] + back
    m = q[["game_id", "at", "book", "point", "d1", "d2"]].merge(f, on=["game_id", "at", "book"], suffixes=("", "_free"))
    m = m.assign(p=gp.fair(m["d1"], m["d2"]), p_free=gp.fair(m["d1_free"], m["d2_free"])).dropna(subset=["p", "p_free"])
    win, push = conv.side1("spreads", m["point_free"], m["p_free"], m["point"])
    return m.assign(same=m["point"] == m["point_free"], gap=100 * (m["p"] - win / (1 - push)).abs())


def line_report(m: pd.DataFrame, earlier: pd.DataFrame, commit: str, now: str) -> str:
    names = {PIN: "Pinnacle", **NAMES}
    size = lambda x: f"{x.mean():.2f}" if len(x) else "–"  # noqa: E731
    x = m[(m["book"] == PIN) & ~m["same"]]
    lean = (np.sign(x["p"] - 0.5) == np.sign(x["point"] - x["point_free"])).mean()
    return "\n".join([
        "# Do the two feeds name the same main line? (MS-149)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_late_feed --lines`._", "",
        f"**Made after BA-1's result was seen, to explain it. It decides nothing.** Week {api.PILOT_WEEK[1]} of {api.PILOT_WEEK[0]}, {m['game_id'].nunique()} games, spreads: each paid quote beside the free feed's at the same moment. "
        "A gap is the difference in the home side's chance to cover the paid line, in points of probability, after the free feed's price is moved to that line.", "",
        table(["Book", "Quotes", "Same line", "Gap, same line", "Gap, different lines", "Gap, all", "Gap to the free feed 4 hours earlier"],
              [[names[k], f"{len(d):,}", f"{100 * d['same'].mean():.0f}%", size(d.loc[d["same"], "gap"]), size(d.loc[~d["same"], "gap"]), size(d["gap"]),
                size(earlier.loc[earlier["book"] == k, "gap"])] for k in names for d in [m[m["book"] == k]] if len(d)]), "",
        f"Where the Pinnacle lines differ, the paid price leans toward the free feed's line {100 * lean:.0f}% of the time: a favored −3 in one is a near-even −3.5 in the other.", "",
        "**Reading it.** Pinnacle's paid prices are current: they agree with the free feed at the same moment, and less well with its earlier prices. What differs is the line. The free feed's main line is the one closest to even, by our own rule; "
        "the paid history keeps the line it names as the main one and lets the price move. So a \"line change\" at Pinnacle happens at different times in each.", "",
        "**What this can't see.** One week of 2026. Which definition matches what a reader would call the line, and whether 2020–24 behaves the same.", ""])


# --- the report ----------------------------------------------------------------------------------------------------------

def show(b, scale: float = 100, digits: int = 1, unit: str = "%", sign: str = "+") -> str:
    f = f"{sign}.{digits}f"
    return "–" if b is None else f"{scale * b.value:{f}}{unit} ({scale * b.low:{f}} to {scale * b.high:{f}})"


def share(b) -> str:
    return show(b, sign="")


def pair_row(name: str, p: pd.DataFrame) -> list:
    ties = p["first"].isna()
    return [name, f"{int((~ties).sum()):,}", f"{100 * ties.mean():.0f}%" if len(p) else "–", share(mean(p, "first"))]


def up_row(name: str, m: pd.DataFrame) -> list:
    """Of the retail books on Pinnacle's old number just before it moved."""
    h = m[m["had"].astype(bool)]
    if h.empty:
        return [name, 0, "–", "–", "–"]
    seen = h[h["at_next"].notna()]
    up = h[h["first"].astype(bool)]
    return [name, f"{len(h):,}", f"{100 * h['first'].mean():.0f}%", f"{100 * seen['next'].astype(float).mean():.0f}%" if len(seen) >= 10 else "–",
            f"{up['stayed'].median():.0f} min" if len(up) else "–"]


def case_row(name: str, c: pd.DataFrame) -> list:
    points = lambda col: show(mean(c, col), 1, 2, "")  # noqa: E731
    return [name, f"{c['value'].notna().sum():,}", show(mean(c, "value")), points("points"), points("start"), points("later")]


def report(s: dict, checks: list[dict], commit: str, now: str) -> str:
    p, m, c = s["pairs"], s["moves"], standard(s["next"])
    a, b = s["tests"]["BA-1"], s["tests"]["BA-2"]
    hours = lambda d, h: [(n, d[(h > lo) & (h <= hi)]) for n, lo, hi in HOURS]  # noqa: E731
    lead = (c["game_id"].map(s["kickoff"]) - c["at"]) / pd.Timedelta(hours=1)
    by = lambda d: [*d.groupby(d["game_id"].str[:4]), *((NAMES[k], x) for k, x in d.groupby("book"))]  # noqa: E731
    return "\n".join([
        "# Are S1 and S2 real, or was the free feed late? (MS-149)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_late_feed`._", "",
        f"Rules: `research/PREREGISTRATION.md`, Addendum BA. Paid prices for {s['games']:,} regular-season games, 2020–24, seen every 10 to 20 minutes. Intervals resample games: "
        "97.5% in the first table, 95% elsewhere. **Analysis, not betting advice.**", "",
        table(["Test", "Count", "Result (97.5%)", "Needed", "Verdict"], [
            ["BA-1 Share of matched changes where Pinnacle was first", f"{a['count']:,}", share(a["boot"]), "above 50%", f"**{a['verdict']}**"],
            ["BA-2 Value of an old number at −110 or better, one snapshot later", f"{b['count']:,}", show(b["boot"]), "above 0", f"**{b['verdict']}**"]]), "",
        "## Who moves first (BA-1)", "",
        "Pairs are the same change at both books within an hour. A tie means both changes came in the same snapshot; ties are left out of the share.", "",
        table(["Changes", "Pairs", "Ties, share of all", "Pinnacle first (95%)"],
              [pair_row("**All**", p), *[pair_row(n, x) for n, x in [*by(p), *hours(p, p["hours_out"])]]]), "",
        "## Old numbers (BA-2)", "",
        "Points count the old number against Pinnacle's last line. They split into the head start it begins with and Pinnacle's later movement.", "",
        table(["Old numbers", "Count", "Value per unit (95%)", "Points", "Head start", "Later movement"],
              [case_row("**Next snapshot, −110 or better (registered)**", c), *[case_row(n, x) for n, x in [*by(c), *hours(c, lead)]],
               case_row("Next snapshot, −125 or better", s["next"]), case_row("First snapshot, −110 or better", standard(s["first"])),
               case_row("First snapshot, −125 or better", s["first"])]), "",
        "How often a retail book on Pinnacle's old number still shows it, at any price:", "",
        table(["Book", "Pinnacle changes", "When the change shows", "At the next snapshot", "Median time it stays, if up"],
              [up_row("**All**", m), *[up_row(NAMES[k], x) for k, x in m.groupby("book")]]), "",
        "## Is the free feed the reason? (never claimed)", "",
        table(["Prices", "Games", "Pairs", "Ties, share of all", "Pinnacle first (95%)", "Old number up when the change shows", "At the next snapshot"],
              [[x["name"], x["games"], *pair_row("", x["pairs"])[1:], *(up_row("", x["moves"])[2:4] if x["moves"] is not None else ("–", "–"))]
               for x in checks]), "",
        "Why the two feeds disagree about who is first was checked afterward: `late-feed-lines.md`.", "",
        "## What this can't see", "",
        "Leads shorter than a snapshot, whether the provider reads some books later than others, why a book moved, and who bet.", ""])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lines", action="store_true", help="the check made after the result")
    args = ap.parse_args()
    commit, now = provenance.git_state()[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.lines:
        with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
            conv = gp.Converter(history_before(load_games(conn, 2003, SEASONS[-1]), api.PILOT_WEEK[0]))
            free, kickoff = free_feed(conn, "g.season = %s AND g.week = %s", api.PILOT_WEEK)
        q = spreads(api.load("pilot", [api.PILOT_WEEK[0]], columns=READ), kickoff)
        args.out.write_text(line_report(line_check(q, free, conv), line_check(q, free, conv, 4), commit, now))
        return print(args.out.read_text())
    if args.out.exists():
        raise SystemExit(f"{args.out} exists: Addendum BA runs once.")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, 2003, SEASONS[-1])
        checks = feed_checks(conn)
    regular = games[games["week"] <= np.where(games["season"] <= 2020, 17, 18)]
    kick = {s: regular[regular["season"] == s].set_index("game_id")["kickoff"] for s in SEASONS}
    with ProcessPoolExecutor(3) as pool:
        got = list(pool.map(season_part, [(s, kick[s], history_before(games, s)) for s in SEASONS]))
    s = {k: pd.concat([g[k] for g in got], ignore_index=True) for k in ("pairs", "moves", "next", "first")}
    s |= {"games": sum(g["games"] for g in got), "kickoff": pd.concat(kick.values())}
    s["tests"] = tests(s)
    args.out.write_text(report(s, checks, commit, now))
    extra = {k: {"count": t["count"], "verdict": t["verdict"], **(asdict(t["boot"]) if t["boot"] else {})}
             for k, t in s["tests"].items()}
    provenance.write_run_record(args.out, provenance.run_record("ms149-late-feed", inputs=[{"table": "the-odds-api main", "seasons": list(SEASONS)}],
                                                                extra=extra, variants_tested=2))
    print(args.out.read_text())


def tests(s: dict) -> dict:
    decided, old = s["pairs"].dropna(subset=["first"]), standard(s["next"]).dropna(subset=["value"])
    one, two = mean(decided, "first", LEVEL), mean(old, "value", LEVEL)
    return {"BA-1": {"boot": one, "count": len(decided), "verdict": verdict(one, len(decided), MIN_PAIRS, 0.5)},
            "BA-2": {"boot": two, "count": len(old), "verdict": verdict(two, len(old), MIN_CASES, 0.0)}}


if __name__ == "__main__":
    main()
