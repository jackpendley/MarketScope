"""MS-176, question 2: on game day, is Pinnacle averaged with Novig and Kalshi closer to the final market than Pinnacle alone? (Addendum BO, BO-3)

    STUDY_DATABASE_URL=... LAKE_DIR=... python -m marketscope_research.sharp_average --out reports/sharp-average.md

Weeks 1-9 of 2026 only, before kickoff, from the research lake. The target leaves out every candidate, so none is favored by being its own target.
Polymarket is for research on this computer and never on the site (ADR-102). Read-only. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import provenance
from .data import _frame, connect
from .in_play import SIDES, settle
from .lake import store
from .run_early_totals import table

HOURS, MAIN = (6, 3, 1), 3
WEEKS = 9
SHARP = ("pinnacle", "novig.us", "kalshi")
TARGET = ("draftkings", "fanduel", "caesars", "hardrockbet", "circasports", "bookmaker.eu", "betrivers", "bet365", "prophetx")
EXCHANGES = ("novig.us", "kalshi", "prophetx", "polymarket")
LEAST, WIDEST = 3, 0.10
LAST = 15 * 60 * 1000
HOUR = 3600 * 1000
DRAWS, SEED = 5000, 2026
MARKETS = {"moneyline": "Moneyline", "spreads": "Spreads", "totals": "Totals"}
CANDIDATES = {"average": "Pinnacle, Novig and Kalshi", "novig.us": "Novig alone", "kalshi": "Kalshi alone", "with novig": "Pinnacle and Novig", "with kalshi": "Pinnacle and Kalshi"}


class Chance:
    """The no-vig chance of side 1 at one book's line over time: the middle of its two sides. Blank while either is off."""

    def __init__(self, one: tuple, two: tuple, book: str):
        self.t = np.unique(np.concatenate([one[0], two[0]])).astype(np.int64)
        a, b = (self._state(s) for s in (one, two))
        with np.errstate(invalid="ignore"):
            over = 1 / a + 1 / b - 1
            ok = np.abs(over) <= WIDEST if book in EXCHANGES else over > 0
        self.q = np.where(ok, 0.5 + (1 / a - 1 / b) / 2, np.nan)

    def _state(self, side: tuple) -> np.ndarray:
        t, price, active = side
        i = np.searchsorted(t, self.t, side="right") - 1
        return np.where(i >= 0, np.where(active & (price > 1), price, np.nan)[np.maximum(i, 0)], np.nan)

    def at(self, t: int) -> float:
        i = int(np.searchsorted(self.t, t, side="right")) - 1
        return float(self.q[i]) if i >= 0 else np.nan

    def last(self, kickoff: int) -> float:
        """The last open price in the 15 minutes before kickoff."""
        i = np.flatnonzero((self.t < kickoff) & ~np.isnan(self.q))
        if not len(i):
            return np.nan
        ends = self.t[i[-1] + 1] if i[-1] + 1 < len(self.t) else kickoff
        return float(self.q[i[-1]]) if min(ends, kickoff) >= kickoff - LAST else np.nan


def compare(ladder: pd.DataFrame, kickoff: int, margin: float, total: float) -> list[dict]:
    """One row for each hour and market in which Pinnacle, Novig and Kalshi are all open on Pinnacle's main line and the target exists."""
    sides = {k: (g["t"].to_numpy(np.int64), g["price"].to_numpy(float), g["active"].to_numpy(bool))
             for k, g in ladder.groupby(["book", "market_type", "handicap", "outcome_name"], sort=False)}
    lines: dict = {}
    for (book, market, h, name), one in sides.items():
        first, second = SIDES[market]
        if name == first and (book, market, h, second) in sides:
            lines.setdefault((book, market), {})[h] = Chance(one, sides[(book, market, h, second)], book)
    out = []
    for market in SIDES:
        for hour in HOURS:
            t = kickoff - hour * HOUR
            now = {h: q for h, x in lines.get(("pinnacle", market), {}).items() if not np.isnan(q := x.at(t))}
            if not now:
                continue
            h = min(now, key=lambda k: (abs(now[k] - 0.5), abs(k)))
            get = lambda b: lines.get((b, market), {}).get(h)  # noqa: E731
            q = {b: (x.at(t) if (x := get(b)) else np.nan) for b in (*SHARP, "polymarket")}
            end = {b: (x.last(kickoff) if (x := get(b)) else np.nan) for b in (*SHARP, *TARGET, "polymarket")}
            others = [end[b] for b in TARGET if not np.isnan(end[b])]
            if any(np.isnan(q[b]) for b in SHARP) or len(others) < LEAST:
                continue
            p = q["pinnacle"]
            final = settle(market, 0, h, 2.0, margin, total)
            out.append({"market": market, "hour": hour, "line": h, "target": float(np.mean(others)), "books": len(others), "pinnacle": p, "average": float(np.mean([q[b] for b in SHARP])),
                        "novig.us": q["novig.us"], "kalshi": q["kalshi"], "with novig": (p + q["novig.us"]) / 2, "with kalshi": (p + q["kalshi"]) / 2, "polymarket": q["polymarket"],
                        "with polymarket": float(np.mean([*(q[b] for b in SHARP), q["polymarket"]])), "own": end["pinnacle"], "three": float(np.mean([end[b] for b in SHARP])),
                        "won": np.nan if final == 0 else float(final > 0)})
    return out


def one_game(job: tuple) -> pd.DataFrame:
    fixture, kickoff, margin, total = job
    con = store.connect()
    con.execute("SET threads = 1")
    books = sorted({*SHARP, *TARGET, "polymarket"})
    d = con.execute(f"""SELECT book, market_type, handicap::DOUBLE AS handicap, outcome_name, epoch_ms(created_at::TIMESTAMP) AS t, price, active
                        FROM ladder_all WHERE fixture_id = ? AND book IN ({','.join('?' * len(books))}) ORDER BY created_at""", [fixture, *books]).df()
    return pd.DataFrame(compare(d, kickoff, margin, total)).assign(game=fixture)


def interval(d: pd.DataFrame, x: np.ndarray) -> tuple[float, float, float] | None:
    s = pd.DataFrame({"g": d["game"].to_numpy(), "x": x}).dropna().groupby("g")["x"].agg(["sum", "count"]).to_numpy(float)
    if len(s) < 10:
        return None
    i = np.random.default_rng(SEED).integers(0, len(s), (DRAWS, len(s)))
    low, high = np.quantile(s[i, 0].sum(1) / s[i, 1].sum(1), [0.025, 0.975])
    return float(s[:, 0].sum() / s[:, 1].sum()), float(low), float(high)


def closer(d: pd.DataFrame, name: str, target: str = "target") -> tuple[float, float, float] | None:
    """Pinnacle's squared error in points less the candidate's: above zero means the candidate was closer."""
    return interval(d, 1e4 * ((d["pinnacle"] - d[target]) ** 2 - (d[name] - d[target]) ** 2).to_numpy())


def loss(q: pd.Series, won: pd.Series) -> np.ndarray:
    q = q.clip(1e-6, 1 - 1e-6)
    return -(won * np.log(q) + (1 - won) * np.log(1 - q)).to_numpy()


def num(x, digits: int = 2, scale: float = 1) -> str:
    return "–" if x is None else f"{scale * x[0]:+.{digits}f} ({scale * x[1]:+.{digits}f} to {scale * x[2]:+.{digits}f})"


def rmse(d: pd.DataFrame, name: str, target: str = "target") -> str:
    x = d[[name, target]].dropna()
    return f"{100 * np.sqrt(((x[name] - x[target]) ** 2).mean()):.2f}" if len(x) else "–"


def report(d: pd.DataFrame, commit: str) -> str:
    m = d[d["hour"] == MAIN]
    head = ["", "Lines", "Games", "Typical miss, Pinnacle", "Typical miss, this", "How much closer (95%)"]

    def row(name: str, x: pd.DataFrame, candidate: str, target: str = "target") -> list[str]:
        x = x.dropna(subset=[candidate, target])
        return [name, str(len(x)), str(x["game"].nunique()), rmse(x, "pinnacle", target), rmse(x, candidate, target), num(closer(x, candidate, target))]

    x = m.dropna(subset=["polymarket"])
    gain = interval(m, loss(m["pinnacle"], m["won"]) - loss(m["average"], m["won"]))
    return "\n".join([
        "# Pinnacle alone, or averaged with the exchanges, on game day (MS-176)", "",
        f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} · commit `{commit[:7]}` · reproduce with `marketscope_research.sharp_average`._", "",
        f"Rules: `research/PREREGISTRATION.md`, Addendum BO, question 2. Weeks 1–{WEEKS} of 2026, {d['game'].nunique()} games, Pinnacle's main line when Novig and Kalshi are open on it too. "
        "The target is the average last price of nine other books, so no candidate is its own target. A miss is in percentage points; \"closer\" is Pinnacle's squared miss less the other's, above zero when the other is better. "
        "95% intervals resample games. One half-season, so nothing changes from this alone. **Analysis, not betting advice.**", "",
        f"## {MAIN} hours before kickoff", "",
        table(head, [row(f"**{CANDIDATES['average']}**", m, "average"), *(row(n, m[m["market"] == k], "average") for k, n in MARKETS.items()), *(row(CANDIDATES[c], m, c) for c in CANDIDATES if c != "average")]), "",
        "## Other times", "", table(head, [row(f"{h} hours before" if h > 1 else "1 hour before", d[d["hour"] == h], "average") for h in HOURS]), "",
        "## If a candidate is its own target", "", "Shown only to size the unfairness.", "",
        table(head, [row("Target: Pinnacle's own last price", m, "average", "own"), row("Target: the three-way average's own last price", m, "average", "three")]), "",
        "## Against actual results", "",
        f"Log loss, Pinnacle less the average, in thousandths: {num(gain, 2, 1000)} on {m['won'].notna().sum()} lines. Above zero favors the average.", "",
        "## Polymarket, moneylines only (research, never on the site)", "",
        table(head, [row("Polymarket alone", x, "polymarket"), row("All four averaged", x, "with polymarket"), row("The three without it, same lines", x, "average")]), ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    man = store.read_manifest()[["fixture_id", "event_id", "kickoff"]]
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        g = _frame(conn, f"""SELECT event_id::text, home_score, away_score FROM nfl_games
                             WHERE season = 2026 AND game_type = 'REG' AND week <= {WEEKS} AND event_id IS NOT NULL AND home_score IS NOT NULL""")
    man = man.merge(g, on="event_id")
    jobs = [(r.fixture_id, int(pd.Timestamp(r.kickoff).timestamp() * 1000), float(r.home_score - r.away_score), float(r.home_score + r.away_score)) for r in man.itertuples()]
    with ProcessPoolExecutor(6) as pool:
        d = pd.concat([x for x in pool.map(one_game, jobs) if len(x)], ignore_index=True)
    commit, _ = provenance.git_state(store.REPO)
    args.out.write_text(report(d, commit))
    provenance.write_run_record(args.out, provenance.run_record("ms176-sharp-average", inputs=[provenance.lake_dataset(man["fixture_id"])], extra={"lines": len(d)}, variants_tested=1))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
