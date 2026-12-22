"""Writes what the live checker (MS-117) needs to value a price exactly as the registered study does (Addendum AK):
the share of games landing on each margin and total, and cases its TypeScript version must reproduce. Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.export_good_price_tables --through 2025
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from . import good_prices as gp
from .data import _frame, connect

SHARED = Path(__file__).resolve().parents[3] / "packages/shared"
TABLES, CASES = SHARED / "src/generated/landing-tables.json", SHARED / "fixtures/good-price-cases.json"
FIRST = 2003


def tables(history: pd.DataFrame) -> dict:
    """Counts, not shares, so the file is exact."""
    out = {}
    for market, ts in gp.Converter(history).tables.items():
        values = history["home_line"].map(gp.ml.bucket_of) if market == "spreads" else history["total"].map(gp.ot.total_bucket)
        sizes = values.value_counts()
        out[market] = [[[int(k), int(round(p * sizes[i]))] for k, p in t.items()] for i, t in enumerate(ts)]
    return out


def cases(history: pd.DataFrame) -> list[dict]:
    conv, rng, out = gp.Converter(history), np.random.default_rng(gp.SEED), []
    for market, sources, steps in (("spreads", (-10.0, -7.0, -3.5, -3.0, -1.0, 0.0, 2.5, 3.0, 6.0, 9.5), (-3, -1, -0.5, 0, 0.5, 2)),
                                   ("totals", (37.5, 41.0, 44.5, 47.0, 51.5), (-2.5, -1, 0, 0.5, 3)), ("h2h", (0.0,), (0,))):
        for source in sources:
            for step in steps:
                p, d = round(float(rng.uniform(0.4, 0.6)), 4), round(float(rng.uniform(1.6, 2.6)), 3)
                win, push = conv.side1(market, np.array([source]), np.array([p]), np.array([source + step]))
                for first in (True, False):
                    v = gp.value(win, push, np.array([first]), np.array([d]))
                    out.append({"market": market, "source": source, "line": source + step, "p": p, "first": first, "decimal": d,
                                "value": round(float(v[0]), 10)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--through", type=int, required=True, help="last season whose closes and results are used")
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        h = _frame(conn, """SELECT season, nflverse_close_home_spread::float8 AS home_line, nflverse_close_total::float8 AS total,
                                   (home_score - away_score)::float8 AS margin, (home_score + away_score)::float8 AS points
                            FROM nfl_games WHERE season BETWEEN %s AND %s""", (FIRST, args.through)).dropna()
    TABLES.parent.mkdir(exist_ok=True)
    TABLES.write_text(json.dumps({"source": "nflverse closing lines and results (CC-BY 4.0)", "seasons": [FIRST, args.through],
                                  "games": len(h), **tables(h)}))
    CASES.write_text(json.dumps({"tolerance": 1e-9, "cases": cases(h)}))
    print(len(h), "games")


if __name__ == "__main__":
    main()
