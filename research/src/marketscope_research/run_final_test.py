"""MS-132 the final test of player-prop and first-touchdown prices (research/PREREGISTRATION.md Addenda AR and AZ). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_final_test --rehearse            # opened 2023-24, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_final_test --names               # sealed seasons: names only
    STUDY_DATABASE_URL=... python -m marketscope_research.run_final_test --final --out reports/final-test.md

`--names` and `--final` refuse to run until every 2026 game of weeks 1 to 17 is final (Addendum BU), and `--final` runs once.
Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import player_data as data
from . import player_features as pf
from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from . import run_touchdown_prices as rt
from . import touchdown_prices as td
from .data import _frame, connect
from .evaluation import Boot
from .football_studies import RESAMPLES, SEED
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import BOOKS

REPO = Path(__file__).resolve().parents[3]
RECORD = api.root_dir() / "studies" / "final-test.json"
OPENED, SEALED = (2023, 2024), (2025, 2026)
LAST_WEEK = 17  # the last 2026 week in every sealed test (Addendum BU)
LOOKS = (12.0, 6.0, 1.5, 0.25)
LEAST, WORTH = 0.02, 0.005
LEVEL = 0.975
FIRST_SHARE = 0.39  # of Pinnacle's first-touchdown margin on "yes", fitted on 2023-24
MOST_UNMATCHED = 0.01
NEXT = dict(zip(LOOKS, LOOKS[1:]))  # AZ-1: the look at which a price must still be up
TD_RULE = json.loads(rt.RULE.read_text())
TAG = re.compile(r"\s*\([^)]*\)\s*")


# --- data -------------------------------------------------------------------------------------------------------------

def untagged(d: pd.DataFrame) -> pd.DataFrame:
    """'Synthetic Player (BAL)' and 'Synthetic Player' are one player."""
    names = {n: TAG.sub(" ", n).strip() for n in d["player"].dropna().astype(str).unique()}
    return d.assign(player=d["player"].astype(object).map(names))


@dataclass
class Football:
    games: pd.DataFrame
    actual: pd.DataFrame      # game_id, key, stat, actual
    touchdowns: pd.DataFrame  # game_id, who, any, two, first
    known: set[tuple[str, str]]  # (season, key) for everyone with a snap or a stat line

    @property
    def kickoff(self) -> pd.Series:
        return self.games.set_index("game_id")["kickoff"]


def complete(games: set[str], files: dict[str, pd.DataFrame]) -> None:
    """The nflverse files are downloaded once and kept, so a season in progress goes out of date."""
    for name, d in files.items():
        short = games - set(d["game_id"].astype(str))
        if short:
            raise SystemExit(f"nflverse {name} lack {len(short)} final games, such as {min(short)}: remove the old local file for that season and run again.")


def football(conn, seasons: tuple[int, ...]) -> Football:
    g = _frame(conn, """SELECT game_id, season, week, game_type, kickoff_utc AS kickoff, home_score::float, away_score::float FROM nfl_games
                        WHERE season = ANY(%s) AND home_score IS NOT NULL AND (season < %s OR week <= %s)""", (list(seasons), SEALED[1], LAST_WEEK))
    g["kickoff"] = pd.to_datetime(g["kickoff"], utc=True)
    stats, snaps = data.read("stats", seasons), data.read("snaps", seasons)
    plays = data.plays(seasons)
    complete(set(g["game_id"]), {"player stats": stats, "snap counts": snaps, "play-by-play": plays})
    snaps["player"] = snaps["player"].map(pv.player_key)
    d = pf.played(stats, snaps)
    more = pd.concat([pd.read_parquet(data.path("stats", y), columns=["game_id", "player_id", "completions", "passing_tds"]) for y in seasons])
    a = d.merge(more, on=["game_id", "player_id"], how="left").fillna({"completions": 0, "passing_tds": 0}).drop_duplicates(["game_id", "key"], keep=False)
    actual = a.melt(["game_id", "key"], list(pv.MARKETS.values()), "stat", "actual").astype({"actual": float})
    known = set(zip(stats["season"].astype(str), stats["player_display_name"].map(pv.player_key))) | set(zip(snaps["season"].astype(str), snaps["player"]))
    return Football(g, actual, td.outcomes(plays, a[["game_id", "player_id", "key"]]), known)


def unmatched(b: pd.DataFrame, who: str, known: set[tuple[str, str]]) -> np.ndarray:
    return np.array([(g[:4], k) not in known for g, k in zip(b["game_id"], b[who])], dtype=bool)


# --- the two rules ------------------------------------------------------------------------------------------------------

def prop_bets(q: pd.DataFrame, looks: tuple[float, ...] = LOOKS, least: float = LEAST) -> pd.DataFrame:
    return pv.better_than_sharp(q[q["h"].isin(looks) & q["book"].isin([*pg.MINE, pv.SHARP])], least)


def settle_props(b: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, ratios: dict[str, np.ndarray]) -> pd.DataFrame:
    b = b.merge(actual, on=pg.PROP, how="left")
    b["real"] = pv.profit(b["side"], b["line"], b["price"], b["actual"])
    b["value"] = pg.closing(b, q, ratios) * b["price"] - 1
    return b


def touchdown_bets(q: pd.DataFrame, total: pd.DataFrame) -> pd.DataFrame:
    a = td.sharp(q, "any").merge(total, on=["game_id", "h"])
    a["p"] = TD_RULE["scale"] * td.first_shape(a["raw"] - TD_RULE["margin_share"] * a["margin"], a["total"] * TD_RULE["touchdowns_per_point"])
    return td.bets(q, "first", a, TD_RULE["least"], TD_RULE["most"], tuple(TD_RULE["books"]), TD_RULE["max_price"])


def second_best(b: pd.DataFrame, quotes: pd.DataFrame, on: list[str]) -> pd.DataFrame:
    """The same settled bets at the next best of the five books' prices (`price` in `quotes`) for the same bet, where another book posts one."""
    other = b[[*on, "book"]].merge(quotes[quotes["book"].isin(pg.MINE)][[*on, "book", "price"]], on=on, suffixes=("", "_other"))
    best = other[other["book"] != other["book_other"]].groupby(on, as_index=False)["price"].max().rename(columns={"price": "second"})
    x = b.merge(best, on=on)
    return x.assign(value=(x["value"] + 1) * x["second"] / x["price"] - 1, real=x["real"].mask(x["real"] > 0, x["second"] - 1), price=x["second"]).drop(columns="second")


def second_props(b: pd.DataFrame, q: pd.DataFrame) -> pd.DataFrame:
    sides = pd.concat([q.assign(side=k, price=q[k]) for k in ("over", "under")])
    return second_best(b, sides, [*pg.PROP, "h", "line", "side"])


def second_first(b: pd.DataFrame, t: pd.DataFrame) -> pd.DataFrame:
    return second_best(b, t[(t["market"] == "first") & t["yes"]], td.KEY)


def pinnacle_first(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's own first-touchdown chance at the last look: game_id, who, pin."""
    f = td.sharp(q, "first")
    f = f[f["h"] == td.LAST]
    return f.assign(pin=f["raw"] - FIRST_SHARE * f["margin"])[["game_id", "who", "pin"]]


# --- measures -----------------------------------------------------------------------------------------------------------

def _draws(n: int) -> np.ndarray:
    return np.random.default_rng(SEED).integers(0, n, (RESAMPLES, n))


def _boot(point: float, draws: np.ndarray, n: int, games: int, level: float) -> Boot:
    low, high = np.nanquantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return Boot(float(point), float(low), float(high), n, games, float(min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean()))))


def mean(d: pd.DataFrame, col: str, level: float = 0.95) -> Boot | None:
    d = d.dropna(subset=[col])
    g = d.groupby("game_id")[col].agg(["sum", "count"]).to_numpy(float)
    if len(g) < 10:
        return None
    s = g[_draws(len(g))].sum(axis=1)
    return _boot(d[col].mean(), s[:, 0] / s[:, 1], len(d), len(g), level)


def checked_value(b: pd.DataFrame, pin: pd.DataFrame, touchdowns: pd.DataFrame, level: float = LEVEL) -> tuple[Boot | None, float]:
    """AR-2's measure and the calibration in it. b: the rule's bets. pin: every player Pinnacle lists at the last look."""
    x = b.dropna(subset=["real"]).merge(pin, on=["game_id", "who"])
    x["worth"] = x["pin"] * x["price"]
    every = pin.merge(touchdowns, on=["game_id", "who"])
    g = pd.concat([every.groupby("game_id")[["first", "pin"]].sum(), x.groupby("game_id")["worth"].agg(["sum", "count"])], axis=1).fillna(0).to_numpy(float)
    if len(x) < 10 or len(g) < 10:
        return None, float("nan")
    value = lambda s: s[..., 0] / s[..., 1] * s[..., 2] / np.where(s[..., 3] > 0, s[..., 3], np.nan) - 1  # noqa: E731
    return _boot(value(g.sum(axis=0)), value(g[_draws(len(g))].sum(axis=1)), len(x), len(g), level), float(every["first"].sum() / every["pin"].sum())


def at_worse(b: pd.DataFrame, by: float) -> pd.DataFrame:
    """The same settled bets, each paid `by` less in decimal odds than the listed price."""
    price = b["price"] - by
    return b.assign(price=price, value=(b["value"] + 1) * price / b["price"] - 1, real=b["real"].mask(b["real"] > 0, price - 1))


def yardstick(b: pd.DataFrame) -> dict | None:
    """Do the bets win as often as Pinnacle's last price says? Bets before the last look, without voids and pushes."""
    x = b.dropna(subset=["value", "real"])
    x = x[x["real"] != 0]
    x = x.assign(said=(x["value"] + 1) / x["price"], won=(x["real"] > 0).astype(float))
    gap = mean(x.assign(gap=x["won"] - x["said"]), "gap")
    return None if gap is None else {"said": float(x["said"].mean()), "won": float(x["won"].mean()), "gap": gap}


def passes(value: Boot | None, real: Boot | None, above: float) -> bool:
    return value is not None and real is not None and value.low > above and real.value > 0


def still_there(b: pd.DataFrame, q: pd.DataFrame) -> np.ndarray:
    """Whether the same book still shows the bet's line at its price or better at the next look. A price that can't be seen isn't there."""
    on = [*pg.PROP, "line", "book", "side", "h"]
    now = pd.concat([q[[*on[:-2], "h"]].assign(side=k, now=q[k]) for k in ("over", "under")]).drop_duplicates(on)
    x = b[[*on, "price"]].assign(h=b["h"].map(NEXT)).merge(now, on=on, how="left")
    return (x["now"] >= x["price"] - 1e-6).to_numpy(bool)


def still_test(props: pd.DataFrame, still: np.ndarray, ar1: bool) -> dict:
    """AZ-1: AR-1's settled bets whose price was still up at the next look. It can pass only if AR-1 did."""
    b = props[still]
    value, real = mean(b.dropna(subset=["real"]), "value", LEVEL), mean(b, "real", LEVEL)
    return {"value": value, "real": real, "passes": ar1 and passes(value, real, 0.0)}


# --- the run ----------------------------------------------------------------------------------------------------------

def load(seasons: tuple[int, ...], kickoff: pd.Series, sealed: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Prop quotes and touchdown quotes."""
    props = untagged(api.load("props", seasons, final_test=sealed))
    first = untagged(api.load("touchdowns", seasons, final_test=sealed))
    return pv.quotes(props, kickoff, pg.SIX), pd.concat([td.quotes(d, kickoff) for d in (props, first)], ignore_index=True)


def text(b: Boot | None) -> str:
    return "–" if b is None else f"{100 * b.value:+.1f}% ({100 * b.low:+.1f} to {100 * b.high:+.1f})"


def blocks(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    season, week = d["game_id"].str[:4].astype(int), d["game_id"].str[5:7].astype(int)
    last = (d["game_id"].map(lambda g: int(g[5:7])) > 18)
    out = {str(y): d[season == y] for y in sorted(season.unique()) if y != SEALED[1]}
    if (season == SEALED[1]).any():
        out |= {"2026, weeks 1–9": d[(season == SEALED[1]) & (week <= 9)], "2026, week 10 on": d[(season == SEALED[1]) & (week >= 10)]}
    return out | {"Playoffs": d[last]}


def study(f: Football, q: pd.DataFrame, t: pd.DataFrame, total: pd.DataFrame, ratios: dict[str, np.ndarray]) -> dict:
    props, first = prop_bets(q), touchdown_bets(t, total)
    lost = {"AR-1": unmatched(props, "key", f.known), "AR-2": unmatched(first, "who", f.known)}
    for k, x in lost.items():
        if x.size and x.mean() > MOST_UNMATCHED:
            raise SystemExit(f"{k}: {x.sum()} of {x.size} bets have a name that is on no roster. Fix the names first (Addendum AR).")
    props, first = settle_props(props, q, f.actual, ratios), td.settle(first, f.touchdowns, "first")
    value, real = mean(props.dropna(subset=["real"]), "value", LEVEL), mean(props, "real", LEVEL)
    checked, calibration = checked_value(first, pinnacle_first(t), f.touchdowns)
    first_real = mean(first, "real", LEVEL)
    ar1, still = passes(value, real, WORTH), still_there(props, q)
    return {"props": props, "first": first, "second": {"AR-1": second_props(props, q), "AR-2": second_first(first, t)}, "six": settle_props(prop_bets(q, pg.SIX), q, f.actual, ratios), "calibration": calibration,
            "still": still, "patient": still_test(props, still, ar1), "yardstick": yardstick(props),
            "unmatched": {k: int(x.sum()) for k, x in lost.items()}, "void": {"AR-1": int(props["real"].isna().sum()), "AR-2": int(first["real"].isna().sum())},
            "tests": {"AR-1": {"value": value, "real": real, "passes": ar1}, "AR-2": {"value": checked, "real": first_real, "passes": passes(checked, first_real, 0.0)}}}


def realistic(s: dict) -> list[str]:
    """Addendum AZ: AR-1's bets whose price lasted, and a check of the price that judges them."""
    w, y, p, up = s["patient"], s["yardstick"], s["props"], s["still"]
    early = p["h"].isin(list(NEXT)).to_numpy() & p["real"].notna().to_numpy()
    result = "**holds**" if w["passes"] else "**does not hold**" if s["tests"]["AR-1"]["passes"] else "**not decided: AR-1 is not proven**"
    split = lambda n, d: [n, f"{len(d):,}", f"{100 * len(d) / max(early.sum(), 1):.0f}%", text(mean(d, "value")), text(mean(d, "real"))]  # noqa: E731
    row = lambda by: [f"{by:.2f} worse" if by else "As listed", *(text(mean(d, c)) for d, c in ((at_worse(p, by).dropna(subset=["real"]), "value"), (at_worse(p, by), "real")))]  # noqa: E731
    L = ["## Do the player props hold up if you take the listed price or pass? (Addendum AZ)", "", "This changes neither test above.", "",
         table(["Test", "Value at Pinnacle's last price", "Needed", "Actual profit per unit", "Result"],
               [["AZ-1 AR-1's bets whose price was still up at the next look", text(w["value"]), "AR-1 passes, lower limit above 0", text(w["real"]), result]]), "",
         table(["At the next look, 1 to 6 hours later", "Bets", "Share", "Value at the last look (95%)", "Profit per unit (95%)"],
               [split("The same price or better", p[early & up]), split("Worse, or the line is gone", p[early & ~up])]), "",
         "Every bet of AR-1, if the price paid were worse than listed (never claimed):", "",
         table(["Price paid", "Value at the last look (95%)", "Profit per unit (95%)"], [row(by) for by in (0.0, 0.01, 0.02, 0.03, 0.04)]), ""]
    if y:
        g = y["gap"]
        means = "So the value figures are too low." if g.low > 0 else "So the value figures are too high." if g.high < 0 else "That is within chance."
        L += [f"**Is Pinnacle's last price right about these bets?** It said they win {100 * y['said']:.1f}% of the time, and they won {100 * y['won']:.1f}%: a difference of {100 * g.value:+.1f} points "
              f"({100 * g.low:+.1f} to {100 * g.high:+.1f}) on {g.n:,} bets. {means} This decides nothing.", ""]
    return L


def report(s: dict, title: str, commit: str, now: str) -> str:
    say = lambda k: "**passes**" if s["tests"][k]["passes"] else "**not proven**"  # noqa: E731
    row = lambda n, d: [n, f"{d['real'].notna().sum():,}", text(mean(d.dropna(subset=["real"]), "value")), text(mean(d, "real"))]  # noqa: E731
    p, t = s["props"], s["first"]
    L = [f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_final_test`._", "",
         "Rules and measures: `research/PREREGISTRATION.md`, Addenda AR and AZ. Intervals in the tables of tests: 97.5%, elsewhere 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", "Value at Pinnacle's last price", "Needed", "Actual profit per unit", "Bets", "Result"],
               [["AR-1 player props", text(s["tests"]["AR-1"]["value"]), "lower limit above +0.5%", text(s["tests"]["AR-1"]["real"]), f"{p['real'].notna().sum():,}", say("AR-1")],
                ["AR-2 first touchdowns", text(s["tests"]["AR-2"]["value"]), "lower limit above 0", text(s["tests"]["AR-2"]["real"]), f"{t['real'].notna().sum():,}", say("AR-2")]]), "",
         f"Players Pinnacle lists scored first {s['calibration']:.2f} times as often as its price said; AR-2's value includes that.", "",
         f"Void bets: {s['void']['AR-1']} and {s['void']['AR-2']}, of which names on no roster: {s['unmatched']['AR-1']} and {s['unmatched']['AR-2']}.", "",
         *realistic(s),
         "## Beside it (never claimed)", "", "First-touchdown values here use the rule's own estimate.", ""]
    head = ["Bets", "Count", "Value at the last look (95%)", "Profit per unit (95%)"]
    L += [table(head, [row("**Player props**", p), *[row(n, x) for n, x in blocks(p).items() if len(x)], row("The original six looks", s["six"]),
                       row("At the second-best price", s["second"]["AR-1"]),
                       *[row(BOOKS.get(k, k), x) for k, x in p.groupby("book")]]), "",
          table(head, [row("**First touchdowns**", t), *[row(n, x) for n, x in blocks(t).items() if len(x)], row("At the second-best price", s["second"]["AR-2"]), *[row(BOOKS.get(k, k), x) for k, x in t.groupby("book")]]), "",
          "_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def season_over(conn) -> bool:
    """Every game the sealed tests use has been played: 2026 through week 17 (Addendum BU)."""
    left = conn.execute("SELECT count(*) FROM nfl_games WHERE season = %s AND week <= %s AND home_score IS NULL", (SEALED[1], LAST_WEEK)).fetchone()[0]
    return left == 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "names", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final and (RECORD.exists() or not args.out):
        ap.error("the final test has already been run once" if RECORD.exists() else "--final needs --out")
    seasons = OPENED if args.rehearse else SEALED
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if not args.rehearse and not season_over(conn):
            ap.error("2026 games of weeks 1 to 17 are still to be played (Addendum BU)")
        f = football(conn, seasons)
        old = f if args.rehearse else football(conn, OPENED)
    q, t = load(seasons, f.kickoff, not args.rehearse)
    q, t = (d[d["game_id"].isin(set(f.games["game_id"]))] for d in (q, t))
    total = rt.totals(f.kickoff, seasons)
    if args.names:
        for k, b, who in (("AR-1", prop_bets(q), "key"), ("AR-2", touchdown_bets(t, total), "who")):
            bad = b[unmatched(b, who, f.known)]
            print(f"{k}: {len(b)} bets, {len(bad)} with a name on no roster: {bad[who].value_counts().to_dict()}")
        return
    old_q = q if args.rehearse else pv.quotes(untagged(api.load("props", OPENED)), old.kickoff, pg.SIX)
    s = study(f, q, t, total, pg.ratios(old.actual, pg.last_prices(old_q)))
    commit, _ = provenance.git_state(REPO)
    title = "Rehearsal of the final test on opened seasons, 2023–24 (MS-135)" if args.rehearse else "The final test: player props and first touchdowns, 2025–26 (MS-132)"
    out = report(s, title, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    if args.out:
        args.out.write_text(out)
    if args.final:
        record = {k: {"passes": v["passes"], "value": v["value"].__dict__, "real": v["real"].__dict__} for k, v in [*s["tests"].items(), ("AZ-1", s["patient"])]}
        record["yardstick"] = s["yardstick"] and {**s["yardstick"], "gap": s["yardstick"]["gap"].__dict__}
        RECORD.write_text(json.dumps(record, indent=1))
        provenance.write_run_record(args.out, provenance.run_record("ms132-final-test", inputs=[
            {"table": "nfl_games", "rows": len(f.games)}, {"table": "the-odds-api props and touchdowns", "rows": len(q) + len(t)}], extra=record))
    print(out)


if __name__ == "__main__":
    main()
