"""MS-163: do the boost finder's top touchdown choices score as often as it says? (Addendum BI, ADR-171). Read-only.

    STUDY_DATABASE_URL=... ODDS_HISTORY_DIR=... python -m marketscope_research.run_boost_touchdowns --out reports/boost-touchdowns.md

Uses the opened 2023-24 paid prices only. The rule is the site's (packages/shared/src/boosts.ts). Hypothetical results, not betting advice; the report carries no prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import player_data as data
from . import provenance
from . import touchdown_prices as td
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import boot, pct
from .run_small_markets import SEASONS, load, played
from .run_touchdown_prices import ratio_text

REPO = Path(__file__).resolve().parents[3]
BOOKS = {"draftkings": "DraftKings", "fanduel": "FanDuel"}
MAIN_LOOK, MIN_CHANCE, MAX_EDGE = 1.5, 0.10, 0.20
TOP, MAIN_BOOST = 5, 0.25
BOOSTS = (0.20, 0.25, 0.30, 0.50)
CHANCES = ((0.10, 0.20), (0.20, 0.35), (0.35, 1.0))
GAPS = ((-1.0, 0.0), (0.0, 0.05), (0.05, 0.20))


def fair(q: pd.DataFrame, actual: pd.DataFrame) -> tuple[pd.DataFrame, dict[int, float]]:
    """Pinnacle's chance for each player and look, the margin's share on yes fitted on the other season's last look."""
    a = td.sharp(q, "any")
    season = a["game_id"].str[:4].astype(int)
    seen = a[a["h"] == td.LAST].merge(actual, on=["game_id", "who"])
    out, shares = [], {}
    for train, test in (SEASONS, SEASONS[::-1]):
        x = seen[seen["game_id"].str[:4] == str(train)]
        shares[test] = td.fit_share(x["raw"], x["margin"], x["any"])
        out.append(a[season == test].assign(p=lambda d, s=shares[test]: d["raw"] - s * d["margin"]))
    return pd.concat(out, ignore_index=True)[[*td.KEY, "p"]], shares


def choices(q: pd.DataFrame, f: pd.DataFrame, day: pd.Series, look: float = MAIN_LOOK, boost: float = MAIN_BOOST, max_edge: float = MAX_EDGE, scale: float = 1.0) -> pd.DataFrame:
    """The finder's list for each day and book, best first (`rank` 1). `p` is the chance it shows, after `scale`."""
    d = q[(q["market"] == "any") & q["yes"] & q["book"].isin(BOOKS) & (q["h"] == look)].merge(f, on=td.KEY)
    d["p"] = scale * d["p"]
    d["gap"] = d["p"] * d["price"] - 1
    d = d[(d["p"] >= MIN_CHANCE) & (d["gap"] <= max_edge)]
    d = d.assign(day=d["game_id"].map(day), average=d["p"] * (d["price"] - 1) * (1 + boost) - (1 - d["p"]))
    d = d.sort_values(["average", "game_id", "who"], ascending=[False, True, True], kind="stable")
    return d.assign(rank=d.groupby(["day", "book"], observed=True).cumcount() + 1)


def settle(d: pd.DataFrame, actual: pd.DataFrame, boost: float) -> pd.DataFrame:
    """Drops players without a snap (void). `real`: profit per dollar with the boost."""
    d = d.merge(actual[["game_id", "who", "any"]], on=["game_id", "who"])
    return d.assign(real=np.where(d["any"] == 1, (d["price"] - 1) * (1 + boost), -1.0))


def study(q: pd.DataFrame, actual: pd.DataFrame, day: pd.Series) -> dict:
    f, shares = fair(q, actual)

    def top(n: int = TOP, boost: float = MAIN_BOOST, positive: bool = False, **kw) -> pd.DataFrame:
        d = choices(q, f, day, boost=boost, **kw)
        d = d[d["rank"] <= n]
        return settle(d[d["average"] > 0] if positive else d, actual, boost)

    main = top()
    value = td.ratio(main, "p", "any")
    scale = min(1.0, round(value.value, 2))
    season = main["game_id"].str[:4].astype(int)
    other = {y: td.ratio(main[season == y].assign(p=lambda d, y=y: d["p"] * min(1.0, td.ratio(main[season != y], "p", "any").value)), "p", "any") for y in SEASONS}
    beside = {f"Top {n}": td.ratio(top(n), "p", "any") for n in (1, 3)} | {"Every price the rule allows": td.ratio(top(10_000), "p", "any")}
    beside |= {name: td.ratio(main[main["book"] == b], "p", "any") for b, name in BOOKS.items()}
    beside |= {str(y): td.ratio(main[season == y], "p", "any") for y in SEASONS}
    beside |= {f"{h:g} hours before": td.ratio(top(look=h), "p", "any") for h in td.HOURS if h != MAIN_LOOK}
    beside |= {f"Chance {100 * lo:.0f}% to {100 * hi:.0f}%": td.ratio(main[main["p"].between(lo, hi, inclusive="left")], "p", "any") for lo, hi in CHANCES}
    beside |= {f"Price {100 * lo:.0f}% to {100 * hi:.0f}% better than fair" if lo >= 0 else "Price worse than fair": td.ratio(main[main["gap"].between(lo, hi, inclusive="left")], "p", "any") for lo, hi in GAPS}
    beside |= {f"Error limit at {100 * e:.0f}%": td.ratio(top(max_edge=e), "p", "any") for e in (0.10, 0.30)}
    returns = []
    for b in BOOSTS:
        for n in (1, 3, TOP):
            d = top(n, b, positive=True, scale=scale)
            returns.append({"boost": b, "top": n, "bets": d, "all": boot(d, "real"), **{k: boot(d[d["book"] == k], "real") for k in BOOKS}})
    return {"shares": shares, "main": main, "value": value, "scale": scale, "other": other, "beside": beside, "returns": returns}


def report(s: dict, commit: str, now: str) -> str:
    m = s["main"]
    rows = [[f"**Top {TOP} a day at each book, 1.5 hours before kickoff**", f"{s['value'].n:,}", ratio_text(s["value"])]]
    rows += [[k, f"{b.n:,}" if b else "–", ratio_text(b)] for k, b in s["beside"].items()]
    money = [[f"{100 * r['boost']:.0f}%", f"Top {r['top']}", f"{len(r['bets']):,}", f"{100 * r['bets']['average'].mean():+.1f}%", f"{100 * r['bets']['any'].mean():.0f}%", pct(r["all"]), pct(r["draftkings"]), pct(r["fanduel"])] for r in s["returns"]]
    L = ["# Do the boost finder's touchdown choices score as often as it says? 2023–24 (MS-163)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_boost_touchdowns`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum BI, before the choices were joined to a result. Opened seasons only. Intervals: 95%, resampling games. "
         "**A check of a tool: no claim, hypothetical results, and not betting advice.**", "",
         "## 1. Touchdowns against the finder's estimate", "",
         f"{s['value'].n:,} choices on {m['day'].nunique()} days in {m['game_id'].nunique()} games. The share of Pinnacle's margin on \"yes\", fitted on the other season: "
         + ", ".join(f"{y}: {v:.2f}" for y, v in s["shares"].items()) + ".", "",
         table(["Choices", "Bets", "Touchdowns ÷ expected"], rows), "",
         f"**Correction in the finder: every anytime-touchdown chance × {s['scale']:.2f}.**" if s["scale"] < 1 else "**No correction: the choices scored at least as often as estimated.**", "",
         "Each season's own value applied to the other: " + ", ".join(f"{y} {ratio_text(b)}" for y, b in s["other"].items()) + ".", "",
         "## 2. What a boost returned (hypothetical)", "",
         "Profit per dollar staked, ranked with that boost and the corrected chances. Days with no choice above zero have no bet.", "",
         table(["Boost", "Choices", "Bets", "Expected", "Scored", "Both books", "DraftKings", "FanDuel"], money), "",
         "## What this can't see", "",
         "Whether the app showed the same price; the day's look is each game's own last 1.5 hours, not one moment for the whole slate; offers with minimum odds or fewer allowed bets; "
         "and other markets, which have no check. The same player is often chosen at both books, so the two books aren't independent.", "",
         "_Prices: The Odds API. Plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, _ = load(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pd.concat([td.quotes(api.load(p, SEASONS), kickoff) for p in ("props", "touchdowns")], ignore_index=True)
    s = study(q, td.outcomes(data.plays(SEASONS), played()), kickoff.dt.tz_convert("America/New_York").dt.date)
    commit, _ = provenance.git_state(REPO)
    text = report(s, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    args.out.write_text(text)
    extra = {"touchdowns_over_expected": s["value"].__dict__, "scale": s["scale"]}
    provenance.write_run_record(args.out, provenance.run_record("ms163-boost-touchdowns", inputs=[
        {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api props and touchdowns", "rows": len(q)}], extra=json.loads(json.dumps(extra, default=float))))
    print(text)


if __name__ == "__main__":
    main()
