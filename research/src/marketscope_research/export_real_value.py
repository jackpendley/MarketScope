"""Writes what the live checker needs to value a price exactly as Addendum BJ's test did: the frozen rule, and made-up games its
TypeScript version must reproduce (packages/shared). All prices here are synthetic. No database.

    .venv/bin/python -m marketscope_research.export_real_value
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import good_prices as gp
from . import real_value as rv
from .export_good_price_tables import SHARED, TABLES
from .run_real_value import RULE

OUT, CASES = SHARED / "src/generated/real-value-rule.json", SHARED / "fixtures/real-value-cases.json"
KICK = pd.Timestamp("2026-10-11T17:00Z")
FEEDS = ("pinnacle", "betonlineag", "draftkings", "fanduel", "betmgm", "williamhill_us", "hardrockbet", "betrivers", "espnbet")
AGES = (0, 15, 30, 60, 75, 24 * 60, 25 * 60)  # minutes before the check
GAMES = 30


class Landing(gp.Converter):
    """The conversion from the counts that the live checker reads."""

    def __init__(self):
        t = json.loads(TABLES.read_text())
        self.tables = {m: [pd.Series({k: n for k, n in b}, dtype=float) / sum(n for _, n in b) for b in t[m]] for m in ("spreads", "totals")}
        self.memory = {}


def american(p: float) -> int:
    d = 1 / p
    return int(round(100 * (d - 1))) if d >= 2 else int(round(-100 / (d - 1)))


def decimal(a: int) -> float:
    return 1 + (a / 100 if a > 0 else 100 / -a)


def games() -> pd.DataFrame:
    rng, rows = np.random.default_rng(gp.SEED), []
    for g in range(GAMES):
        now = KICK - pd.Timedelta(minutes=int(rng.choice([65, 200, 700, 1400, 2000, 4000])))
        for market, line in (("h2h", 0.0), ("spreads", float(rng.choice([-7, -3.5, -3, -2.5, 0, 3, 6.5]))), ("totals", float(rng.choice([38.5, 41, 44.5, 47.5, 51])))):
            level = rng.uniform(0.4, 0.6) if market == "h2h" else rng.uniform(0.47, 0.53)
            for age in AGES:
                for feed in FEEDS:
                    if rng.random() < 0.12:  # a book that isn't posting
                        continue
                    p = level + rng.normal(0, 0.012)
                    margin = 0.01 if feed == "pinnacle" else 0.02
                    at = now - pd.Timedelta(minutes=age)
                    rows.append({"game_id": f"g{g:02d}", "at": at, "commence": KICK, "book": feed, "market": market,
                                 "point": line + (0 if market == "h2h" else float(rng.choice([0, 0, 0, 0.5, -0.5, 1, 4]))),
                                 "a1": american(p + margin), "a2": american(1 - p + margin), "updated": at - pd.Timedelta(minutes=int(rng.choice([0, 1, 5, 19, 25], p=[0.5, 0.3, 0.1, 0.06, 0.04])))})
    d = pd.DataFrame(rows)
    return d.assign(d1=d["a1"].map(decimal), d2=d["a2"].map(decimal))


def cases(rule: dict) -> list[dict]:
    q, conv = games(), Landing()
    s = rv.sides(rv.known(q, conv), rule["first"], conv)
    s = s.assign(value=rv.predict(s, rule["second"]))
    now = q.groupby("game_id")["at"].max()
    s = s[(s["at"] == s["game_id"].map(now)) & (s["value"] >= rule["alert"])]
    out = []
    for g, d in q.groupby("game_id"):
        found = s[s["game_id"] == g].sort_values(["market", "book", "side1"])
        out.append({"now": now[g].isoformat(), "kickoff": KICK.isoformat(),
                    "quotes": [[int((now[g] - r.at).total_seconds() // 60), r.book, r.market, r.point, r.a1, r.a2, int((r.at - r.updated).total_seconds() // 60)] for r in d.itertuples()],
                    "found": [[r.market, r.book, bool(r.side1), round(r.value, 12), round(r.raw, 12)] for r in found.itertuples()]})
    return out


def main() -> None:
    rule = json.loads(RULE.read_text())
    OUT.write_text(json.dumps(rule, indent=1) + "\n")
    c = cases(rule)
    CASES.write_text(json.dumps({"note": "Synthetic prices. Written by research export_real_value.py.", "tolerance": 1e-9, "cases": c}))
    print(len(c), "games,", sum(len(x["found"]) for x in c), "prices found")


if __name__ == "__main__":
    main()
