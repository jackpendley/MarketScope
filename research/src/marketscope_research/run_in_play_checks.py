"""Why weeks 1-9 of the live betting study looked good (MS-176, Addendum BO). Written after seeing those results, so nothing here is a claim.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_in_play_checks --out reports/live-betting-checks.md

BO judges a gap by Pinnacle's own later price. This asks sources that had no part in making the gap: the other sportsbooks, Kalshi, and results.
Weeks 1-9 only. Read-only. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import in_play as ip
from . import provenance
from .lake import store
from .run_early_totals import table
from .run_in_play import MARKETS, interval, load, pct, schedule

STALE = 180          # a price that hasn't changed for this many seconds
LEAST_BOOKS = 3
WIDEST = 0.08        # Kalshi's two sides may be this far apart


def others(g: ip.Game, x: dict, t: int) -> float:
    """The middle no-vig chance of the bet's side at the other sportsbooks on the same line. Blank with fewer than three."""
    q = []
    for b in g.books():
        if b in (x["book"], "pinnacle", *ip.EXCHANGES):
            continue
        line = g.lines.get((b, x["market"]), {}).get(x["handicap"])
        if line is not None and not np.isnan(c := float(ip.chance(line, np.array([t]))[0])):
            q.append(c)
    return np.nan if len(q) < LEAST_BOOKS else float(np.median(q)) if x["side"] == 0 else 1 - float(np.median(q))


def kalshi(g: ip.Game, x: dict, t: int) -> float:
    line = g.lines.get(("kalshi", x["market"]), {}).get(x["handicap"])
    if line is None:
        return np.nan
    a, b = (float(v) for v in line.at(t))
    if np.isnan(a) or np.isnan(b) or abs(1 / a + 1 / b - 1) > WIDEST:
        return np.nan
    q = 0.5 + (1 / a - 1 / b) / 2
    return q if x["side"] == 0 else 1 - q


def one_game(job: tuple) -> pd.DataFrame:
    fixture, clk, margin, total, _, _ = job
    g = load(fixture, clk, margin, total)
    out = []
    found = {"rule": ip.bets(g), "over 10%": ip.bets(g, low=ip.HIGH + 1e-9, high=9.0),
             "person": [x for k in range(0, ip.REFRESH, 5) for x in ip.person(g, phase=k)]}
    for row, bets in found.items():
        d = ip.judged(g, bets)
        if d.empty:
            continue
        for x in d.to_dict("records"):
            line, t2 = g.lines[(x["book"], x["market"])][x["handicap"]], x["t"] + ip.JUDGE * ip.SECOND
            own = line.updated[np.searchsorted(line.updated, x["t"], side="right") - 1]
            out.append(x | {"row": row, "age": (x["t"] - own) / ip.SECOND, "margin": margin, "total": total, "pinnacle later": x["value"] if x["by"] == "on time" else np.nan,
                            **{f"{n} {w}": f(g, x, t) * x["worth"] - 1 for n, f in (("others", others), ("kalshi", kalshi)) for w, t in (("then", x["t"]), ("later", t2))}})
    return pd.DataFrame(out)


def elsewhere(d: pd.DataFrame) -> np.ndarray:
    """Each bet's average profit over every other game's final score."""
    finals = d.drop_duplicates("game").set_index("game")[["margin", "total"]]
    out = []
    for x in d.itertuples():
        f = finals[finals.index != x.game].to_numpy(float)
        out.append(np.mean([ip.settle(x.market, x.side, x.handicap, x.worth, m, t) for m, t in f]))
    return np.array(out)


def report(d: pd.DataFrame, commit: str) -> str:
    rule = d[d["row"] == "rule"].assign(elsewhere=lambda x: elsewhere(x)).assign(own=lambda x: x["profit"] - x["elsewhere"])
    big, person = d[d["row"] == "over 10%"], d[d["row"] == "person"]
    moving = person[person["age"] <= STALE]
    old = rule["age"] > STALE
    live = rule[~old]

    def then(name: str, x: pd.DataFrame) -> list[str]:
        return [name, f"{len(x):,}", f"{100 * x['claimed'].mean():+.1f}%", pct(interval(x.dropna(subset=["others then"]), "others then")), pct(interval(x.dropna(subset=["kalshi then"]), "kalshi then")), pct(interval(x, "profit"))]

    def later(name: str, x: pd.DataFrame, by: str) -> list[str]:
        x = x.dropna(subset=["pinnacle later", by])
        return [name, f"{len(x):,}", str(x["game"].nunique()), pct(interval(x, "pinnacle later")), pct(interval(x, by))]

    sides = [[f"{MARKETS[m]}, {('home', 'away')[s] if m != 'totals' else ('over', 'under')[s]}", f"{len(x):,}", pct(interval(x, "profit")), pct(interval(x, "elsewhere")), pct(interval(x, "own"))] for (m, s), x in rule.groupby(["market", "side"])]
    return "\n".join([
        "# Why live betting looked good in weeks 1–9 (MS-176)", "",
        f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_in_play_checks`._", "",
        "**Written after seeing the results in `live-betting-weeks-1-9.md`, so nothing here is a registered claim.** Those results judge a gap by Pinnacle's own later price. These ask sources that had no part in making it. "
        "95% intervals resample games. Analysis, not betting advice.", "",
        "## What everyone else thought at the moment of the bet", "", "The same price, valued at the middle no-vig chance of the other sportsbooks (at least three on the same line) and at the middle of Kalshi's two sides.", "",
        table(["", "Gaps", "At Pinnacle's price", "At the other sportsbooks'", "At Kalshi's", "Actual profit"],
              [then("**The registered rule**", rule), then("Price changed in the last 3 minutes", live), then("Price unchanged for over 3 minutes", rule[old]), then("Gaps over 10%", big),
               then("Gaps over 10%, unchanged for over 3 minutes", big[big["age"] > STALE])]), "",
        "## Five minutes later, by different judges", "", "Each row uses only bets both judges could price five minutes on.", "",
        table(["", "Gaps", "Games", "Judged by Pinnacle", "Judged by the other source"],
              [later("Other sportsbooks", rule, "others later"), later("Kalshi", rule, "kalshi later"), later("Other sportsbooks, price changed in the last 3 minutes", live, "others later"),
               later("Kalshi, price changed in the last 3 minutes", live, "kalshi later"),
               later("**What a person could catch**, other sportsbooks", moving, "others later"), later("**What a person could catch**, Kalshi", moving, "kalshi later")]), "",
        "The last two rows are BO's person (prices every 40 seconds, 23 seconds to get the bet down), price changed in the last 3 minutes, all eight starting points together, so counts are about eight times too high.", "",
        "## Actual profit against other games' results", "", "If a bet's own game says no more than anyone else's final score, its profit isn't evidence of a good price.", "",
        table(["", "Gaps", "Actual profit", "With other games' scores", "The difference"], [["**All**", f"{len(rule):,}", *(pct(interval(rule, c)) for c in ("profit", "elsewhere", "own"))], *sides]), ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    games = schedule(os.environ["STUDY_DATABASE_URL"], "explore")
    with ProcessPoolExecutor(10) as pool:
        d = pd.concat([x for x in pool.map(one_game, games) if len(x)], ignore_index=True)
    commit, _ = provenance.git_state(store.REPO)
    args.out.write_text(report(d, commit))
    provenance.write_run_record(args.out, provenance.run_record("ms176-in-play-checks", inputs=[{"table": "in-play history", "rows": len(games)}], extra={"bets": len(d), "registered": False}))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
