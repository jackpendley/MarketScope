"""Live betting on game lines, 2026 (MS-176, Addendum BO, ADR-184). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_in_play --phase explore --out reports/live-betting-weeks-1-9.md
    STUDY_DATABASE_URL=... python -m marketscope_research.run_in_play --phase confirm --out reports/live-betting-confirm.md

Needs `lake.in_play fetch --phase ...` first. `explore` reads weeks 1-9 and writes each feed's measured lag to in_play_rule.json. `confirm` reads
weeks 10-17 with that file, runs once, and refuses while explore's file is missing or uncommitted. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import in_play as ip
from . import provenance
from .data import _frame, connect
from .lake import store
from .lake.in_play import FOLDER, PHASES, read_manifest
from .run_early_totals import table

RULE = Path(__file__).with_name("in_play_rule.json")
PBP = FOLDER / "play_by_play_2026.parquet"
DRAWS, SEED = 5000, 2026
LEAST_LAG = 10.0
MISSING_OK = 2                        # the confirmation may lack this many games, for a history the provider can't serve
SHIFTS = (-60, -30, -20, -10, 0, 10, 20, 30, 60)
MOVES = (5, 10, 20, 30, 60)
PHASE_STARTS = range(0, ip.REFRESH, 5)
ALIGN = np.arange(-90, 91)
NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "caesars": "Caesars", "hardrockbet": "Hard Rock", "pinnacle": "Pinnacle",
         "circasports": "Circa", "bookmaker.eu": "Bookmaker.eu", "novig.us": "Novig", "prophetx": "ProphetX", "kalshi": "Kalshi", "bet365": "bet365",
         "fanatics": "Fanatics", "thescore": "theScore Bet", "betrivers": "BetRivers", "ballybet": "Bally Bet", "desertdiamond": "Desert Diamond", "betfred": "Betfred"}
MARKETS = {"moneyline": "Moneyline", "spreads": "Spreads", "totals": "Totals"}


# --- loading --------------------------------------------------------------------------------------------------------------

def sizes(fixture: str, d: pd.DataFrame) -> pd.Series:
    """Dollars shown at an exchange when the price being bet appeared. Blank for sportsbooks."""
    out = pd.Series(np.nan, index=d.index)
    want = d[d["book"].isin(ip.EXCHANGES)] if len(d) else d
    if want.empty:
        return out
    e = pd.read_parquet(FOLDER / "entries" / f"fixture={fixture}.parquet", filters=[("book", "in", list(ip.EXCHANGES))])
    e = e.merge(pd.read_parquet(store.lake_dir() / "markets.parquet"), on=["market_id", "outcome_id"])
    e["t"] = e["created_at"].dt.as_unit("ms").astype("int64")
    e["side"] = [ip.SIDES[m].index(o) for m, o in zip(e["market_type"], e["outcome_name"])]
    by = {k: (x["t"].to_numpy(), x["limit"].to_numpy(float)) for k, x in e.groupby(["book", "market_type", "handicap", "side"])}
    for i, r in want.iterrows():
        t, limit = by[(r["book"], r["market"], r["handicap"], r["side"])]
        out[i] = limit[np.searchsorted(t, r["t"], side="right") - 1]
    return out


def load(fixture: str, clk: ip.Clock, margin: float, total: float, silence: int = ip.SILENCE) -> ip.Game:
    e = pd.read_parquet(FOLDER / "entries" / f"fixture={fixture}.parquet")
    m = pd.read_parquet(store.lake_dir() / "markets.parquet")
    e = e.merge(m, on=["market_id", "outcome_id"], how="inner")
    e["t"] = e["created_at"].dt.as_unit("ms").astype("int64")
    return ip.game(fixture, e, pd.read_parquet(FOLDER / "heard" / f"fixture={fixture}.parquet"), clk, margin, total, silence)


def schedule(dsn: str, phase: str) -> list[tuple]:
    """(fixture, clock, margin, total, scoring plays, week) for the phase's finished games that are on disk."""
    low, high = PHASES[phase]
    m = read_manifest()
    with connect(dsn) as conn:
        g = _frame(conn, """SELECT event_id::text, game_id, home_score, away_score FROM nfl_games
                            WHERE season = 2026 AND game_type = 'REG' AND home_score IS NOT NULL AND event_id IS NOT NULL""")
    m = m[m["week"].between(low, high)].merge(g, on="event_id")
    p = pd.read_parquet(PBP, columns=["game_id", "qtr", "time_of_day", "desc", "sp", "extra_point_result", "two_point_conv_result"])
    p = p[p["game_id"].isin(m["game_id"])]
    at = pd.to_datetime(p["time_of_day"], utc=True, format="ISO8601")
    p["t"] = at.dt.as_unit("ms").astype("int64").where(at.notna())
    out = []
    for r in m.sort_values("kickoff").itertuples():
        x = p[p["game_id"] == r.game_id]
        points = x[(x["sp"] == 1) & x["extra_point_result"].isna() & x["two_point_conv_result"].isna() & x["t"].notna()]
        out.append((r.fixture_id, ip.clock(x), float(r.home_score - r.away_score), float(r.home_score + r.away_score), points["t"].to_numpy(np.int64), int(r.week)))
    return out


def planned(dsn: str, low: int, high: int) -> int:
    """How many games those weeks have on the schedule, played or not."""
    with connect(dsn) as conn:
        return int(_frame(conn, f"SELECT count(*) AS n FROM nfl_games WHERE season = 2026 AND game_type = 'REG' AND week BETWEEN {low} AND {high}")["n"].iloc[0])


# --- one game --------------------------------------------------------------------------------------------------------------

def why(g: ip.Game, d: pd.DataFrame) -> pd.DataFrame:
    """Which side's change opened the gap: the book's or Pinnacle's."""
    if d.empty:
        return d
    out = []
    for r in d.itertuples():
        x, p = (g.lines[(b, r.market)][r.handicap].updated for b in (r.book, "pinnacle"))
        out.append("Pinnacle moved" if p[np.searchsorted(p, r.opened, side="right") - 1] >= x[np.searchsorted(x, r.opened, side="right") - 1] else "the book moved")
    return d.assign(why=out)


def one_game(job: tuple) -> dict[str, pd.DataFrame]:
    fixture, clk, margin, total, points, week, quick = job
    g = load(fixture, clk, margin, total)
    sheets: list[pd.DataFrame] = []

    def add(name: str, bets: list[dict], world: ip.Game = g) -> pd.DataFrame:
        d = ip.judged(world, bets)
        sheets.append(d.assign(row=name))
        return d

    for half in (False, True):
        tag = "half" if half else "all"
        mine = ip.bets(g, half=half)
        sheets.append(why(g, ip.judged(g, mine)).assign(row=f"{tag}:rule"))
        for s in MOVES:
            add(f"{tag}:moved:{s}", ip.moved(g, mine, s))
        if RULE.exists():
            add(f"{tag}:lagged", ip.moved(g, mine, json.loads(RULE.read_text())["lag"]))
        # The other side of the same bets, at the same moment.
        other = []
        for x in mine:
            y = x | {"side": 1 - x["side"]}
            price, claimed = ip.quote(g, y, x["t"])
            other.append(y | {"price": price, "claimed": claimed})
        add(f"{tag}:opposite", other)
        if quick:
            continue
        for w in ip.WAITS:
            if w != ip.WAIT:
                add(f"{tag}:wait:{w}", ip.bets(g, half=half, wait=w))
        for b in g.books():
            if b != "pinnacle":
                add(f"{tag}:book:{b}", ip.bets(g, (b,), half=half))
        add(f"{tag}:no betmgm", ip.bets(g, tuple(b for b in ip.MINE if b != "betmgm"), half=half))
        add(f"{tag}:others", ip.bets(g, tuple(b for b in g.books() if b not in (*ip.MINE, *ip.EXCHANGES, "pinnacle")), half=half))
        add(f"{tag}:exchanges", ip.bets(g, ip.EXCHANGES, half=half))
        for s in ip.EXCHANGES:
            for w in ip.WAITS:
                if w != ip.WAIT:
                    add(f"{tag}:book:{s}:wait:{w}", ip.bets(g, (s,), half=half, wait=w))
        add(f"{tag}:favorites", ip.bets(g, half=half, odds=(1.25, 1.5 - 1e-6)))
        add(f"{tag}:longshots", ip.bets(g, half=half, odds=(3.0 + 1e-6, 5.0)))
        add(f"{tag}:over 10%", ip.bets(g, half=half, low=ip.HIGH + 1e-9, high=9.0))
        for s in SHIFTS:
            if s:
                add(f"{tag}:shift:{s}", ip.bets(g, half=half, shift=s))
        for k in PHASE_STARTS:
            add(f"{tag}:person:{k}", ip.person(g, phase=k, half=half))
    if not quick:
        for quiet in (30, 120, 10**6):
            w = load(fixture, clk, margin, total, quiet)
            for half in (False, True):
                add(f"{'half' if half else 'all'}:silence:{quiet}", ip.bets(w, half=half), w)

    life = pd.DataFrame(ip.gaps(g))
    if len(life):
        life = life.assign(lasted=(life["closed"] - life["opened"]) / ip.SECOND, when=[g.clock.when(t) for t in life["opened"]])
    shut, react, line = [], [], []
    for b in g.books():
        shut.append({"game": fixture, "book": b, **ip.closed_share(g, b),
                     "quiet": 1 - float(np.mean((lambda t, h: t - h[np.maximum(np.searchsorted(h, t, side="right") - 1, 0)] <= ip.SILENCE * ip.SECOND)(
                         np.arange(clk.start, clk.end, ip.SECOND), g.heard[b])))})
        react += [{"game": fixture, "book": b, "play": int(t), "after": s} for t, s in zip(points, ip.reaction(g, b, points))]
        for other in ("pinnacle", "kalshi"):
            if b != other:
                a = ip.alignment(g, b, other, ALIGN)
                line.append(pd.DataFrame(a, columns=["xy", "xx", "yy"]).assign(shift=ALIGN, book=b, other=other, game=fixture))
    out = {"bets": pd.concat([s for s in sheets if len(s)], ignore_index=True) if any(len(s) for s in sheets) else pd.DataFrame(),
           "life": life, "shut": pd.DataFrame(shut), "react": pd.DataFrame(react), "line": pd.concat(line, ignore_index=True)}
    for d in out.values():
        d["week"] = week
    if len(out["bets"]):
        out["bets"] = out["bets"].assign(margin=margin, total=total, size=sizes(fixture, out["bets"]))
    return out


# --- numbers --------------------------------------------------------------------------------------------------------------

def interval(d: pd.DataFrame, column: str = "value") -> tuple[float, float, float] | None:
    s = d.groupby("game")[column].agg(["sum", "count"]).to_numpy(float) if len(d) else np.zeros((0, 2))
    if len(s) < 10:
        return None
    i = np.random.default_rng(SEED).integers(0, len(s), (DRAWS, len(s)))
    low, high = np.quantile(s[i, 0].sum(1) / s[i, 1].sum(1), [0.025, 0.975])
    return float(s[:, 0].sum() / s[:, 1].sum()), float(low), float(high)


def pct(x) -> str:
    return "–" if x is None else f"{100 * x[0]:+.1f}% ({100 * x[1]:+.1f} to {100 * x[2]:+.1f})"


def dealt(d: pd.DataFrame, deals: int = 300) -> tuple[float, float, float] | None:
    """Mean profit when each game's final score is swapped for another game's: the mean over deals and the middle 95% of them."""
    if d.empty or d["game"].nunique() < 10:
        return None
    finals = d.drop_duplicates("game").set_index("game")[["margin", "total"]]
    code = pd.Categorical(d["game"], categories=finals.index).codes
    f, rng, n = finals.to_numpy(float), np.random.default_rng(SEED), len(finals)
    rows = list(zip(d["market"], d["side"], d["handicap"], d["worth"]))
    out = []
    for _ in range(deals):
        order = rng.permutation(n)
        order = np.roll(order, 1)[np.argsort(order)]        # one cycle: no game keeps its own score
        out.append(np.mean([ip.settle(m, s, h, w, *f[order[c]]) for (m, s, h, w), c in zip(rows, code)]))
    return float(np.mean(out)), float(np.quantile(out, 0.025)), float(np.quantile(out, 0.975))


def lags(react: pd.DataFrame, line: pd.DataFrame, other: str = "pinnacle") -> pd.DataFrame:
    """Seconds each feed runs behind `other`: after scores (paired by play) and by the best alignment of price changes."""
    r = react.pivot_table(index=["game", "play"], columns="book", values="after")
    rows = []
    for b in sorted(react["book"].unique()):
        if b == other or b not in r or other not in r:
            continue
        diff = (r[b] - r[other]).dropna()
        a = line[(line["book"] == b) & (line["other"] == other)].groupby("shift")[["xy", "xx", "yy"]].sum()
        with np.errstate(invalid="ignore", divide="ignore"):
            c = a["xy"] / np.sqrt(a["xx"] * a["yy"])
        ok = c.notna().any()
        rows.append({"book": b, "plays": len(diff), "after": diff.median() if len(diff) else np.nan, "q1": diff.quantile(0.25) if len(diff) else np.nan,
                     "q3": diff.quantile(0.75) if len(diff) else np.nan, "best": float(c.idxmax()) if ok else np.nan, "match": float(c.max()) if ok else np.nan})
    return pd.DataFrame(rows).set_index("book")


def rule_lag(lag: pd.DataFrame) -> dict[str, float]:
    """The clock check's delay for each of the five books: 10 seconds, or the longer of the two measured lags."""
    return {b: float(np.nanmax([LEAST_LAG, *(lag.loc[b, ["after", "best"]].to_numpy(float) if b in lag.index else [])])) for b in ip.MINE}


def verdict(rule: pd.DataFrame, late: pd.DataFrame) -> list[tuple[str, bool]]:
    v, w = interval(rule), interval(late)
    return [("the lower limit of the mean value is above zero", v is not None and v[1] > 0), ("mean actual profit is above zero", len(rule) > 0 and rule["profit"].mean() > 0),
            ("the lower limit is still above zero with the books' clocks moved", w is not None and w[1] > 0),
            ("at least 50 gaps in 25 games", len(rule) >= 50 and rule["game"].nunique() >= 25)]


# --- report ---------------------------------------------------------------------------------------------------------------

def line_of(name: str, d: pd.DataFrame, *extra: Callable) -> list[str]:
    if d.empty:
        return [name, "0", "0", "–", "–", "–", *("–" for _ in extra)]
    return [name, f"{len(d):,}", str(d["game"].nunique()), f"{100 * d['claimed'].mean():+.1f}%", pct(interval(d)), pct(interval(d, "profit")), *(f(d) for f in extra)]


HEAD = ["", "Gaps", "Games", "Value when bet", "Value five minutes on (95%)", "Actual profit (95%)"]


def report(r: dict[str, pd.DataFrame], phase: str, lag: pd.DataFrame, delay: dict[str, float], commit: str, games: int) -> str:
    b = r["bets"]
    pick = lambda name: b[b["row"] == name]  # noqa: E731
    low, high = PHASES[phase]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = [f"# Live betting on game lines, weeks {low}–{high} of 2026 (MS-176)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_in_play --phase {phase}`._", "",
           f"Rules: `research/PREREGISTRATION.md`, Addendum BO. {games} games. Jack's five books against Pinnacle's no-vig price at the same line, in play; 95% intervals resample games. "
           + ("Weeks 1–9 explore and prove nothing. " if phase == "explore" else "This was the one confirmation run. ") + "**Analysis, not betting advice.**", ""]
    for tag, name in (("all", "BO-1, any time in play"), ("half", "BO-2, halftime")):
        d = pick(f"{tag}:rule")
        late = pick(f"{tag}:lagged")
        tests = verdict(d, late)
        out += [f"## {name}", "", table(HEAD, [line_of("**The registered rule**", d), line_of("Books' clocks moved by their lag", late), line_of("The opposite side, same moment", pick(f"{tag}:opposite"))]), ""]
        out += [f"- {'Yes' if ok else '**No**'}: {what}" for what, ok in tests] + [""]
        if len(d):
            by = d["by"].value_counts(normalize=True)
            out += [f"Judged on time {by.get('on time', 0):.0%}, later in the next five minutes {by.get('late', 0):.0%}, by the result {by.get('result', 0):.0%}. "
                    f"Results from other games: {pct(dealt(d))} (middle 95% of 300 deals).", ""]
    if phase == "confirm":
        return "\n".join(out)

    life = r["life"]
    mine = life[life["book"].isin(ip.MINE)]
    share = lambda d: [f"{len(d):,}", f"{d['lasted'].median():.0f} s", *(f"{(d['lasted'] > w).sum():,} ({(d['lasted'] > w).mean():.1%})" for w in ip.WAITS)] if len(d) else ["0", *("–",) * 5]  # noqa: E731
    out += ["## How long gaps last", "", "Every stretch with a price worth 2% to 10%, each line and side counted by itself, whether or not it was bet.", "",
            table(["", "Gaps", "Median", *(f"Over {w} s" for w in ip.WAITS)], [["**Jack's five**", *share(mine)], *([f"– {w}", *share(mine[mine["when"] == w])] for w in ("during play", "other break", "halftime")),
                  *([NAMES.get(k, k), *share(x)] for k, x in life.groupby("book"))]), "",
            "## Value by how long the gap had stood", "", table(HEAD, [line_of(f"{w} s{', halftime' if t == 'half' else ''}", pick(f"{t}:rule" if w == ip.WAIT else f"{t}:wait:{w}")) for t in ("all", "half") for w in ip.WAITS]), "",
            "## By book, market and moment", "", "Each book is counted alone, so these rows don't add up to the pooled one.", ""]
    d = pick("all:rule")
    others = sorted(x.split(":")[2] for x in b["row"].unique() if x.startswith("all:book:") and x.count(":") == 2)
    books = [*ip.MINE, *(k for k in others if k not in (*ip.MINE, *ip.EXCHANGES))]
    out += [table(HEAD, [*(line_of(NAMES[k], pick(f"all:book:{k}")) for k in books), line_of("Without BetMGM", pick("all:no betmgm")), line_of("Books beyond the five, pooled", pick("all:others")),
                         *(line_of(n, d[d["market"] == k]) for k, n in MARKETS.items()), *(line_of(w.capitalize(), d[d["when"] == w]) for w in ("during play", "other break", "halftime")),
                         *(line_of(f"Opened because {w}", d[d["why"] == w]) for w in ("Pinnacle moved", "the book moved"))]), "",
            "Halftime alone, by book:", "", table(HEAD, [*(line_of(NAMES[k], pick(f"half:book:{k}")) for k in books), line_of("Without BetMGM", pick("half:no betmgm"))]), "",
            "## Is it real, or one feed running late?", "", "Seconds each feed runs behind Pinnacle's. After a score: the first time its moneyline closes or moves, less Pinnacle's, on the same play. "
            "Best match: the shift at which its price changes line up best with Pinnacle's.", ""]
    k = lags(r["react"], r["line"], "kalshi")
    num = lambda x, p="+.0f": "–" if pd.isna(x) else format(x, p)  # noqa: E731
    out += [table(["Feed", "Scoring plays", "After a score, median (middle half)", "Best match", "How well it matches", "Best match with Kalshi", "Clock check"],
                  [[NAMES.get(i, i), str(int(x["plays"])), f"{num(x['after'])} s ({num(x['q1'])} to {num(x['q3'])})", f"{num(x['best'])} s", num(x["match"], ".2f"),
                    f"{num(k.loc[i, 'best'] if i in k.index else np.nan)} s", f"{delay[i]:.0f} s" if i in delay else ""] for i, x in lag.iterrows()]), "",
            f"Pinnacle against Kalshi, whose feed never pauses: {num(k.loc['pinnacle', 'after'])} s after a score, best match {num(k.loc['pinnacle', 'best'])} s.", "",
            "**The same bets, if the book's feed ran late by this much.** The bet is refused when the price had closed or got worse.", "",
            table([*HEAD, "Share still there"], [line_of(f"{s} s{', halftime' if t == 'half' else ''}", pick(f"{t}:moved:{s}"), lambda x, t=t: f"{len(x) / len(pick(f'{t}:rule')):.0%}")
                                                 for t in ("all", "half") for s in MOVES]), "",
            "**The whole rule run again with the books' clocks moved.** Plus means the book's feed is taken to run late by that much.", "",
            table(HEAD, [line_of(f"{s:+d} s{', halftime' if t == 'half' else ''}", pick(f"{t}:shift:{s}" if s else f"{t}:rule")) for t in ("all", "half") for s in SHIFTS]), "",
            "## What a person could catch", "", f"Prices seen every {ip.REFRESH} seconds, {ip.REACT} seconds to act, {ip.HOLD} seconds held by the book, refused if worse by then. All eight starting points together, so counts are divided by eight.", ""]
    who = []
    for t, n in (("all", "Any time in play"), ("half", "Halftime")):
        x = pd.concat([pick(f"{t}:person:{k}") for k in PHASE_STARTS])
        row = line_of(n, x)
        row[1] = f"{len(x) / len(PHASE_STARTS):,.0f}"
        who.append([*row, f"{len(x) / len(PHASE_STARTS) / games:.1f}"])
    out += [table([*HEAD, "Bets a game"], who), "", "## Closed and silent", "", "Share of the time in play with no line open, and with the feed quiet for over a minute.", ""]
    s = r["shut"].groupby("book")[["moneyline", "spreads", "totals", "quiet"]].mean()
    out += [table(["", "Games", "Moneyline closed", "Spreads closed", "Totals closed", "Feed quiet"], [[NAMES.get(i, i), str((r["shut"]["book"] == i).sum()), *(f"{v:.0%}" for v in x)] for i, x in s.iterrows()]), "",
            "## Exchanges, after fees", ""]
    size = lambda d: f"${d['size'].median():,.0f}" if d["size"].notna().any() else "–"  # noqa: E731
    out += ["Size is the dollars shown at the top when the price appeared.", "",
            table([*HEAD, "Median size"], [*(line_of(f"{NAMES[k]}, {w} s", pick(f"all:book:{k}" if w == ip.WAIT else f"all:book:{k}:wait:{w}"), size) for k in ip.EXCHANGES for w in ip.WAITS),
                                           line_of("All three, 30 s", pick("all:exchanges"), size), line_of("All three, halftime", pick("half:exchanges"), size)]), "", "## Other ways to count", ""]
    out += [table(HEAD, [line_of(f"{n}{', halftime' if t == 'half' else ''}", pick(f"{t}:{k}")) for t in ("all", "half") for k, n in
                         (("favorites", "Odds −400 to −200"), ("longshots", "Odds +200 to +400"), ("over 10%", "Gaps over 10%"), ("silence:30", "Silence rule at 30 s"), ("silence:120", "Silence rule at 120 s"), ("silence:1000000", "No silence rule"))]), ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=sorted(PHASES), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    confirm = args.phase == "confirm"
    commit, dirty = provenance.git_state(store.REPO)
    if confirm:
        spent = store.REPO / "research/reports/live-betting-confirm.md"
        if spent.exists() or args.out.exists():
            raise SystemExit("The confirmation has already run. It runs once.")
        if not RULE.exists() or dirty or subprocess.run(["git", "-C", str(store.REPO), "ls-files", "--error-unmatch", str(RULE)], capture_output=True).returncode:
            raise SystemExit("Commit in_play_rule.json and the code first: the confirmation runs on a frozen rule.")
        if args.limit or args.out.resolve() != spent.resolve():
            raise SystemExit(f"The confirmation takes every game and writes {spent}.")
    else:
        RULE.unlink(missing_ok=True)  # explore measures it afresh
    games = schedule(os.environ["STUDY_DATABASE_URL"], args.phase)[: args.limit]
    low, high = PHASES[args.phase]
    if confirm and (missing := planned(os.environ["STUDY_DATABASE_URL"], low, high) - len(games)) > MISSING_OK:
        raise SystemExit(f"{missing} games of weeks {low}-{high} aren't final, linked and downloaded. Nothing was read.")
    with ProcessPoolExecutor(args.workers) as pool:
        got = list(pool.map(one_game, [(*g, confirm) for g in games]))
    r = {k: pd.concat([x[k] for x in got if len(x[k])], ignore_index=True) for k in got[0]}
    lag = lags(r["react"], r["line"])
    if confirm:
        delay = json.loads(RULE.read_text())["lag"]
    else:
        delay = rule_lag(lag)
        RULE.write_text(json.dumps({"lag": {k: round(v, 1) for k, v in delay.items()}, "from": "weeks 1-9 of 2026, Addendum BO row 3"}, indent=2) + "\n")
        r["bets"] = pd.concat([r["bets"], again(games, args.workers)], ignore_index=True)
        r["bets"].to_parquet(FOLDER / "explore_bets.parquet", index=False)
        r["life"].to_parquet(FOLDER / "explore_gaps.parquet", index=False)
    args.out.write_text(report(r, args.phase, lag, delay, commit, len(games)))
    provenance.write_run_record(args.out, provenance.run_record("ms176-in-play", inputs=[{"table": "in-play history", "rows": len(games), "sha256": provenance.frame_sha256(read_manifest()[["fixture_id", "file_sha256"]])}],
                                                                extra={"phase": args.phase, "lag": delay}, variants_tested=2))
    print(args.out.read_text())


def lagged(job: tuple) -> pd.DataFrame:
    fixture, clk, margin, total, _, week = job
    g, late = load(fixture, clk, margin, total), json.loads(RULE.read_text())["lag"]
    out = [ip.judged(g, ip.moved(g, ip.bets(g, half=half), late)).assign(row=f"{'half' if half else 'all'}:lagged") for half in (False, True)]
    return pd.concat(out).assign(week=week, margin=margin, total=total)


def again(games: list[tuple], workers: int) -> pd.DataFrame:
    """The clock check, once every feed's lag is known."""
    with ProcessPoolExecutor(workers) as pool:
        return pd.concat([x for x in pool.map(lagged, games) if len(x)], ignore_index=True)


if __name__ == "__main__":
    sys.exit(main())
