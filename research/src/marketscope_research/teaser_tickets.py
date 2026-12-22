"""Two-leg teaser tickets that could really have been placed (MS-102, ADR-124). Pure functions; paper.py
reads and writes.

The backtest pairs a week's legs in kickoff order at their closing lines, so a Thursday leg can be paired
with a line that only existed on Sunday. A ticket here is one bet at one moment: both legs come from one
book's lines in the same snapshot, before either game starts.

At each snapshot, for each strategy:
1. A leg is due if its game kicks off within the live job's window (6 h 10 min) and it isn't on a ticket.
2. Due legs pair in kickoff order (ties by team): 1-2, 3-4, ...
3. One left over pairs with the week's next qualifying leg at its line in this snapshot.
4. With no partner it waits for the next snapshot; if its game starts first, there was no bet to make.
"""

from __future__ import annotations

import pandas as pd

from . import fair_value as fv
from . import systems as sy
from . import teasers_model as tm

BOOK = "draftkings"  # fixed teaser prices, whatever the legs; the one book in every snapshot all season
MAX_QUOTE_AGE = pd.Timedelta(hours=6, minutes=30)
LEG_COLUMNS = ["strategy", "game_id", "kickoff", "team", "line", "teased"]


def snapshot_lines(quotes: pd.DataFrame, at: pd.Timestamp) -> pd.DataFrame:
    """BOOK's home spread and total per event standing at `at`: event_id, home_line, total. A game whose
    last quote is older than one collection is not on the board."""
    q = quotes[(quotes["bookmaker_key"] == BOOK) & (quotes["observed_at"] <= at)
               & (quotes["observed_at"] > at - MAX_QUOTE_AGE)]
    q = q[q["selection"].isin(["HOME", "OVER"])].sort_values("observed_at")
    last = q.groupby("event_id")["observed_at"].transform("max")
    w = q[q["observed_at"] == last].pivot_table(index="event_id", columns="market_type", values="point", aggfunc="last")
    if not {"spreads", "totals"} <= set(w.columns):
        return pd.DataFrame(columns=["event_id", "home_line", "total"])
    return w.dropna(subset=["spreads", "totals"]).rename(columns={"spreads": "home_line", "totals": "total"}).reset_index()


def qualifying_legs(games: pd.DataFrame, engine: fv.Engine) -> pd.DataFrame:
    """Every strategy's legs for games carrying a book line (home_line, total)."""
    if games.empty:
        return pd.DataFrame(columns=LEG_COLUMNS)
    g = games.assign(margin=float("nan"))
    out = [sy.wong_legs(g, v).assign(strategy=f"wong-{v}") for v in sy.VARIANTS]
    model = tm.select_upcoming(g, engine).merge(g[["game_id", "kickoff"]], on="game_id")
    return pd.concat([*out, model.assign(strategy="wong-model")], ignore_index=True)[LEG_COLUMNS]


def pair(legs: pd.DataFrame, at: pd.Timestamp, used: set[str], window: pd.Timedelta,
         lead: pd.Timedelta) -> list[tuple]:
    """One strategy's new tickets at snapshot `at`: pairs of leg rows, first kickoff first."""
    free = legs[~legs["game_id"].isin(used) & (legs["kickoff"] > at + lead)].sort_values(["kickoff", "team"])
    rows = list(free.itertuples(index=False))
    due = [r for r in rows if r.kickoff <= at + window]
    if len(due) % 2 and len(rows) > len(due):
        due.append(rows[len(due)])  # rows are in kickoff order: the next qualifying leg of the week
    return [(due[i], due[i + 1]) for i in range(0, len(due) - 1, 2)]


def week_tickets(games: pd.DataFrame, quotes: pd.DataFrame, snapshots: list[pd.Timestamp], engine: fv.Engine,
                 window: pd.Timedelta, lead: pd.Timedelta, used: dict[str, set[str]] | None = None) -> pd.DataFrame:
    """Tickets for one week's games over `snapshots` in order. `used`: games already on a ticket, by strategy."""
    used = {k: set(v) for k, v in (used or {}).items()}
    out = []
    for at in sorted(snapshots):
        priced = games.merge(snapshot_lines(quotes, at), on="event_id")
        for strategy, legs in qualifying_legs(priced, engine).groupby("strategy"):
            taken = used.setdefault(strategy, set())
            for a, b in pair(legs, at, taken, window, lead):
                taken |= {a.game_id, b.game_id}
                out.append({"strategy": strategy, "quote_observed_at": at,
                            **{f"{k}{n}": getattr(x, f) for n, x in ((1, a), (2, b))
                               for k, f in (("game", "game_id"), ("kickoff", "kickoff"), ("side", "team"),
                                            ("line", "line"), ("teased", "teased"))}})
    return pd.DataFrame(out, columns=["strategy", "quote_observed_at", *(f"{k}{n}" for n in (1, 2) for k in
                                      ("game", "kickoff", "side", "line", "teased"))])
