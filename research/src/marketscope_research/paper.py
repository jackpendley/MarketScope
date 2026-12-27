"""Paper portfolio job (MS-045b, ADR-056): place and grade hypothetical positions.

This is the one research module that writes, and it writes only `paper_positions`, `paper_teasers` and
`system_picks`. Studies stay read-only (data.connect). Every position is hypothetical: nothing is wagered.

    PAPER_DATABASE_URL=... python -m marketscope_research.paper place        # live, before kickoff
    PAPER_DATABASE_URL=... python -m marketscope_research.paper reconstruct  # finished games, from stored snapshots
    PAPER_DATABASE_URL=... python -m marketscope_research.paper grade        # results, close and CLV
    PAPER_DATABASE_URL=... python -m marketscope_research.paper place-openers  # MS-068's forward test
    PAPER_DATABASE_URL=... python -m marketscope_research.paper place-teasers  # two-leg tickets (MS-102)
    PAPER_DATABASE_URL=... python -m marketscope_research.paper reconstruct-teasers  # finished weeks
    PAPER_DATABASE_URL=... python -m marketscope_research.paper place-rain      # the rain rule's forward test (MS-144)
    PAPER_DATABASE_URL=... python -m marketscope_research.paper picks          # the week's preview (MS-104)

Rules are the pre-registered systems (Addenda E and F) from systems.py, applied to a real book's
posted line instead of the nflverse close: Caesars (williamhill_us), else DraftKings.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import psycopg

from . import fair_value as fv
from . import rain_under as ru
from . import systems as sy
from . import teaser_tickets as tt
from . import teasers_model as tm
from .data import _frame
from .run_catalog import SIDE_FIELDS, attach_context
from .sharp_market import clv

BOOKS = ("williamhill_us", "draftkings")  # preference order
MIN_LEAD = timedelta(minutes=10)  # a quote must be at least this far before kickoff
LIVE_WINDOW = timedelta(hours=6, minutes=10)  # live placement covers games kicking off this soon


def connect_writer(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, connect_timeout=15, prepare_threshold=None)


def load_season_games(conn, season: int) -> pd.DataFrame:
    """Every game of a season (final or not) with situational fields and its odds event."""
    g = _frame(conn, """
        SELECT g.game_id, g.season, g.week,
               -- the earlier of the schedule's and the odds feed's start time: one of them can be wrong (ADR-145)
               least(g.kickoff_utc, (SELECT e.commence_time_utc FROM events e WHERE e.id = g.event_id)) AS kickoff,
               g.home_team AS home, g.away_team AS away,
               g.neutral_site AS neutral, g.division_game AS division,
               coalesce(g.event_id, (
                 SELECT e.id FROM events e
                 JOIN nfl_teams ht ON ht.odds_api_name = e.home_team AND ht.abbr = g.home_team
                 JOIN nfl_teams at ON at.odds_api_name = e.away_team AND at.abbr = g.away_team
                 WHERE abs(extract(epoch FROM e.commence_time_utc - g.kickoff_utc)) < 6 * 3600 LIMIT 1
               ))::text AS event_id,
               (g.home_score - g.away_score)::float8 AS margin, (g.home_score + g.away_score)::float8 AS points,
               g.nflverse_close_home_spread::float8 AS nflverse_home_line, g.nflverse_close_total::float8 AS nflverse_total,
               extract(hour FROM g.kickoff_utc AT TIME ZONE 'America/New_York')::int AS et_hour
        FROM nfl_games g WHERE g.season = %s""", (season,))
    ctx = _frame(conn, f"SELECT game_id, team, {', '.join(SIDE_FIELDS)} FROM nfl_game_context WHERE season = %s",
                 (season,))
    g = attach_context(g, ctx.rename(columns=SIDE_FIELDS))
    g["kickoff"] = pd.to_datetime(g["kickoff"], utc=True)
    return g


def load_quotes(conn, event_ids: list[str]) -> pd.DataFrame:
    q = _frame(conn, """
        SELECT event_id::text, bookmaker_key, market_type, selection, point::float8 AS point,
               american_price AS price, observed_at
        FROM odds_observations
        WHERE event_id = ANY(%s::uuid[]) AND NOT is_live AND market_type IN ('spreads', 'totals')
          AND bookmaker_key = ANY(%s)""", (event_ids, list(BOOKS)))
    q["observed_at"] = pd.to_datetime(q["observed_at"], utc=True)
    return q


def book_line(quotes: pd.DataFrame, event_id: str, cutoff: pd.Timestamp, oldest: pd.Timestamp | None = None) -> dict | None:
    """The preferred book's latest snapshot at or before `cutoff` (and after `oldest`) with both a spread and a total."""
    q = quotes[(quotes["event_id"] == event_id) & (quotes["observed_at"] <= cutoff)]
    if oldest is not None:
        q = q[q["observed_at"] > oldest]
    for book in BOOKS:
        b = q[q["bookmaker_key"] == book]
        if b.empty:
            continue
        at = b["observed_at"].max()
        snap = b[b["observed_at"] == at].set_index(["market_type", "selection"])
        need = [("spreads", "HOME"), ("spreads", "AWAY"), ("totals", "OVER"), ("totals", "UNDER")]
        if not all(k in snap.index for k in need):
            continue
        return {"book": book, "observed_at": at,
                "home_line": float(snap.loc[("spreads", "HOME"), "point"]),
                "home_price": int(snap.loc[("spreads", "HOME"), "price"]),
                "away_price": int(snap.loc[("spreads", "AWAY"), "price"]),
                "total": float(snap.loc[("totals", "OVER"), "point"]),
                "under_price": int(snap.loc[("totals", "UNDER"), "price"])}
    return None


def selections(games: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Every strategy's positions for games already carrying a book line (home_line, total)."""
    upcoming = games.assign(margin=np.nan, points=np.nan)
    out = []
    for v in sy.VARIANTS:
        legs = sy.wong_legs(upcoming, v)
        out.append(pd.DataFrame({"strategy": f"wong-{v}", "game_id": legs["game_id"], "market": "teaser_leg",
                                 "side": legs["team"], "line": legs["line"], "teased_line": legs["teased"]}))
    # Wong 2.0 (Addendum N): model-priced legs with the fair-value engine fitted on every earlier season.
    model_legs = tm.select_upcoming(games, fv.load_engine(history))
    out.append(pd.DataFrame({"strategy": "wong-model", "game_id": model_legs["game_id"], "market": "teaser_leg",
                             "side": model_legs["team"], "line": model_legs["line"],
                             "teased_line": model_legs["teased"], "estimate": model_legs["p"]}))
    rules = pd.concat([sy.rule_positions(upcoming), sy.f10_select(history, upcoming)], ignore_index=True)
    out.append(pd.DataFrame({"strategy": rules["system"], "game_id": rules["game_id"], "market": rules["market"],
                             "side": rules["side"], "line": rules["line"], "teased_line": np.nan,
                             "estimate": rules["p"]}))
    return pd.concat(out, ignore_index=True)


OPENER_RULES = (("model-edge-open-3", 3.0, False), ("model-edge-open-5", 5.0, False), ("model-edge-open-prop", 1.0, True))
OPENER_HORIZON = timedelta(days=8)


def first_line(quotes: pd.DataFrame, event_id: str) -> dict | None:
    """The first complete snapshot we observed for the game (our opener): earliest time at which the
    preferred book had both a spread and a total."""
    q = quotes[quotes["event_id"] == event_id]
    if q.empty:
        return None
    for t in sorted(q["observed_at"].unique()):
        b = book_line(q[q["observed_at"] <= t], event_id, pd.Timestamp(t))
        if b is not None:
            return b
    return None


def opener_selections(games: pd.DataFrame) -> pd.DataFrame:
    """MS-068's forward test (ADR-089): the ratings-only model margin vs our first quote. `games`: game_id,
    home, away, model_margin (home), home_line (posted, negative = home favored), home_price, away_price.
    Rules: |edge| >= 3 and >= 5 at 1 unit; |edge| >= 1 staked min(|edge| / 3, 2) units."""
    g = games.dropna(subset=["model_margin", "home_line"]).copy()
    g["edge"] = g["model_margin"] + g["home_line"]  # model margin - market margin (= -home_line)
    out = []
    for name, k, prop in OPENER_RULES:
        b = g[g["edge"].abs() >= k]
        if b.empty:
            continue
        home_side = b["edge"] > 0
        out.append(pd.DataFrame({
            "strategy": name, "game_id": b["game_id"].to_numpy(), "market": "spread",
            "side": np.where(home_side, b["home"], b["away"]),
            "line": np.where(home_side, b["home_line"], -b["home_line"]),
            "price": np.where(home_side, b["home_price"], b["away_price"]),
            "stake": np.minimum(b["edge"].abs() / 3, 2.0).to_numpy() if prop else 1.0}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(
        columns=["strategy", "game_id", "market", "side", "line", "price", "stake"])


def place_openers(conn, season: int, now: datetime) -> int:
    """Hypothetical positions at our first quote for each upcoming game (placed once, after we saw it)."""
    from .ml.football_features import rating_available_at, rating_margin

    games = load_season_games(conn, season)
    todo = games[(games["kickoff"] > now + MIN_LEAD) & (games["kickoff"] <= now + OPENER_HORIZON)
                 & games["margin"].isna() & games["event_id"].notna()]
    if todo.empty:
        return 0
    quotes = load_quotes(conn, list(todo["event_id"]))
    ratings = _frame(conn, """SELECT season, week, (SELECT franchise FROM nfl_teams WHERE abbr = team) AS team, adj_em
                              FROM rating_snapshots WHERE model_version = 'ratings-v1.1' AND season = %s""", (season,))
    avail = rating_available_at(games)
    fr = dict(_frame(conn, "SELECT abbr, franchise FROM nfl_teams").to_numpy())
    rows = []
    for g in todo.itertuples():
        b = first_line(quotes, g.event_id)
        if b is None or b["observed_at"] >= g.kickoff - MIN_LEAD:
            continue
        gg = g._replace(home=fr.get(g.home, g.home), away=fr.get(g.away, g.away))
        rows.append({"game_id": g.game_id, "season": g.season, "week": g.week, "kickoff": g.kickoff, "home": g.home,
                     "away": g.away, "model_margin": rating_margin(gg, b["observed_at"], ratings, avail), **b})
    if not rows:
        return 0
    priced = pd.DataFrame(rows)
    sel = opener_selections(priced).merge(priced[["game_id", "season", "week", "kickoff", "book", "observed_at"]],
                                          on="game_id")
    vals = [(r.strategy, "live", r.game_id, int(r.season), int(r.week), r.kickoff.to_pydatetime(), r.market, r.side,
             float(r.line), int(r.price), r.book, pd.Timestamp(r.observed_at).to_pydatetime(), now, float(r.stake))
            for r in sel.itertuples()]
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO paper_positions (strategy, mode, game_id, season, week, kickoff_utc, market, side, line,
                                         price, bookmaker_key, quote_observed_at, placed_at, stake)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (strategy, game_id, mode) DO NOTHING""", vals)
        inserted = cur.rowcount
    conn.commit()
    return inserted


def place(conn, season: int, mode: str, now: datetime) -> int:
    from .run_catalog import load_games

    games = load_season_games(conn, season)
    if mode == "live":
        todo = games[(games["kickoff"] > now + MIN_LEAD) & (games["kickoff"] <= now + LIVE_WINDOW)
                     & games["margin"].isna()]
    else:
        todo = games[games["margin"].notna() & (games["kickoff"] < now)]
    todo = todo[todo["event_id"].notna()]
    if todo.empty:
        return 0
    quotes = load_quotes(conn, list(todo["event_id"]))
    lines = []
    for g in todo.itertuples():
        cutoff = min(pd.Timestamp(now), g.kickoff - MIN_LEAD)
        b = book_line(quotes, g.event_id, cutoff, pd.Timestamp(now) - tt.MAX_QUOTE_AGE if mode == "live" else None)
        if b:
            lines.append({"game_id": g.game_id, **b})
    if not lines:
        return 0
    lines = pd.DataFrame(lines)
    priced = todo.drop(columns=["margin", "points"]).merge(lines, on="game_id")
    history = load_games(conn, (2016, season - 1))
    sel = selections(priced, history).merge(priced[["game_id", "season", "week", "kickoff", "home", "book",
                                                    "observed_at", "home_price", "away_price", "under_price"]],
                                            on="game_id")
    sel["price"] = np.where(sel["market"] == "teaser_leg", np.nan,
                            np.where(sel["market"] == "total", sel["under_price"],
                                     np.where(sel["side"] == sel["home"], sel["home_price"], sel["away_price"])))
    placed_at = now if mode == "live" else datetime.now(timezone.utc)
    rows = [(r.strategy, mode, r.game_id, int(r.season), int(r.week), r.kickoff.to_pydatetime(), r.market, r.side,
             float(r.line), None if pd.isna(r.teased_line) else float(r.teased_line),
             None if pd.isna(r.price) else int(r.price), r.book, r.observed_at.to_pydatetime(), placed_at)
            for r in sel.itertuples()]
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO paper_positions (strategy, mode, game_id, season, week, kickoff_utc, market, side, line,
                                         teased_line, price, bookmaker_key, quote_observed_at, placed_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (strategy, game_id, mode) DO NOTHING""", rows)
        inserted = cur.rowcount
    conn.commit()
    return inserted


TICKET_COLUMNS = ("strategy", "mode", "season", "week", "bookmaker_key", "quote_observed_at", "placed_at",
                  "game1", "kickoff1", "side1", "line1", "teased1", "game2", "kickoff2", "side2", "line2", "teased2")


def place_teasers(conn, season: int, mode: str, now: datetime) -> int:
    """Two-leg tickets (teaser_tickets.py). Live: at the latest snapshot, for the weeks being played.
    Reconstructed: finished weeks without a live ticket, over every snapshot stored during them."""
    from .run_catalog import load_games

    games = load_season_games(conn, season)
    games = games[games["event_id"].notna()]
    done = _frame(conn, "SELECT strategy, mode, week, game1, game2 FROM paper_teasers WHERE season = %s", (season,))
    if mode == "live":
        soon = (games["kickoff"] > now + MIN_LEAD) & (games["kickoff"] <= now + LIVE_WINDOW)
        weeks = sorted(games.loc[soon & games["margin"].isna(), "week"].unique())
    else:
        over = games.groupby("week")["margin"].apply(lambda m: m.notna().all())
        weeks = sorted(set(over[over].index) - set(done.loc[done["mode"] == "live", "week"]))
    if not weeks:
        return 0
    engine = fv.load_engine(load_games(conn, (2016, season - 1)))
    rows = []
    for week in weeks:
        g = games[games["week"] == week]
        quotes = load_quotes(conn, list(g["event_id"]))
        if mode == "live":
            snapshots = [pd.Timestamp(now)]
        else:
            q = quotes[quotes["bookmaker_key"] == tt.BOOK]
            first = g["kickoff"].min() - LIVE_WINDOW
            snapshots = [t for t in q["observed_at"].unique() if first <= t < g["kickoff"].max()]
        d = done[done["week"] == week]
        used = {s: set(x["game1"]) | set(x["game2"]) for s, x in d.groupby("strategy")}
        t = tt.week_tickets(g, quotes, snapshots, engine, pd.Timedelta(LIVE_WINDOW), pd.Timedelta(MIN_LEAD), used)
        if mode == "live" and len(t):
            # The snapshot the lines came from, not the time the job ran.
            t["quote_observed_at"] = quotes.loc[quotes["bookmaker_key"] == tt.BOOK, "observed_at"].max()
        rows += [(r["strategy"], mode, season, int(week), tt.BOOK, r["quote_observed_at"], now,
                  *(r[c] for c in TICKET_COLUMNS[7:])) for r in t.to_dict("records")]
    with conn.cursor() as cur:
        cur.executemany(f"""INSERT INTO paper_teasers ({", ".join(TICKET_COLUMNS)})
                            VALUES ({", ".join(["%s"] * len(TICKET_COLUMNS))}) ON CONFLICT DO NOTHING""", rows)
        inserted = cur.rowcount if rows else 0
    conn.commit()
    return inserted


PICKS_AHEAD = timedelta(days=8)
PICK_COLUMNS = ("strategy", "game_id", "market", "side", "line", "teased_line", "bookmaker_key",
                "quote_observed_at", "estimate", "computed_at")


def preview_picks(conn, season: int, now: datetime) -> int:
    """What every catalog and teaser system would pick now in the next 8 days (a preview: positions are
    still placed on game day). Replaces the whole table."""
    from .run_catalog import load_games

    games = load_season_games(conn, season)
    todo = games[(games["kickoff"] > now) & (games["kickoff"] <= now + PICKS_AHEAD) & games["margin"].isna()
                 & games["event_id"].notna()]
    rows = []
    if len(todo):
        quotes = load_quotes(conn, list(todo["event_id"]))
        lines = pd.DataFrame([{"game_id": g.game_id, **b} for g in todo.itertuples()
                              if (b := book_line(quotes, g.event_id, pd.Timestamp(now)))
                              and b["observed_at"] > now - tt.MAX_QUOTE_AGE * 2])
        if len(lines):
            priced = todo.drop(columns=["margin", "points"]).merge(lines, on="game_id")
            sel = selections(priced, load_games(conn, (2016, season - 1)))
            rows = [(r["strategy"], r["game_id"], r["market"], r["side"], float(r["line"]),
                     None if pd.isna(r["teased_line"]) else float(r["teased_line"]), r["book"], r["observed_at"],
                     None if pd.isna(r["estimate"]) else float(r["estimate"]), now)
                    for r in sel.merge(lines[["game_id", "book", "observed_at"]], on="game_id").to_dict("records")]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM system_picks WHERE strategy <> %s", (ru.STRATEGY,))  # place_rain keeps its own
        cur.executemany(f"""INSERT INTO system_picks ({", ".join(PICK_COLUMNS)})
                            VALUES ({", ".join(["%s"] * len(PICK_COLUMNS))})""", rows)
    conn.commit()
    return len(rows)


def place_rain(conn, season: int, now: datetime, archive=None) -> tuple[int, int, list[str]]:
    """The rain rule: previews every coming game it fits, and places the ones kicking off soon.
    Returns games that fit, positions placed and games without a forecast. A game whose forecast can't be reached now keeps the
    answer an earlier look saved: both read the same run, issued the day before."""
    games = _frame(conn, """
        SELECT g.game_id, g.season, g.week, g.roof, g.stadium_id,
               least(g.kickoff_utc, (SELECT e.commence_time_utc FROM events e WHERE e.id = g.event_id)) AS kickoff
        FROM nfl_games g WHERE g.season = %s AND g.home_score IS NULL AND g.event_id IS NOT NULL
          AND g.kickoff_utc > %s AND g.kickoff_utc < %s""", (season, now, now + timedelta(days=2)))
    games["kickoff"] = pd.to_datetime(games["kickoff"], utc=True)
    fits, unknown = ru.wet(ru.ready(games, pd.Timestamp(now)), archive)
    saved = _frame(conn, "SELECT game_id FROM system_picks WHERE strategy = %s AND game_id = ANY(%s)", (ru.STRATEGY, unknown))
    fits, unknown = fits | set(saved["game_id"]), [g for g in unknown if g not in set(saved["game_id"])]
    q = _frame(conn, """
        SELECT g.game_id, o.bookmaker_key AS book, o.point::float8 AS point, o.american_price AS price, o.observed_at
        FROM odds_observations o JOIN nfl_games g ON g.event_id = o.event_id
        WHERE g.game_id = ANY(%s) AND NOT o.is_live AND o.market_type = 'totals' AND o.selection = 'UNDER'
          AND o.bookmaker_key = ANY(%s) AND o.observed_at > %s AND o.observed_at <= %s""",
        (sorted(fits), list(ru.BOOKS), now - tt.MAX_QUOTE_AGE, now))
    q["observed_at"] = pd.to_datetime(q["observed_at"], utc=True)
    bets = ru.best_under(q).merge(games, on="game_id").to_dict("records") if len(q) else []
    soon = [b for b in bets if now + MIN_LEAD < b["kickoff"] <= now + LIVE_WINDOW]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM system_picks WHERE strategy = %s", (ru.STRATEGY,))
        cur.executemany(f"""INSERT INTO system_picks ({", ".join(PICK_COLUMNS)}) VALUES ({", ".join(["%s"] * len(PICK_COLUMNS))})""",
                        [(ru.STRATEGY, b["game_id"], "total", "under", b["point"], None, b["book"], b["observed_at"], None, now) for b in bets])
        cur.executemany("""
            INSERT INTO paper_positions (strategy, mode, game_id, season, week, kickoff_utc, market, side, line,
                                         price, bookmaker_key, quote_observed_at, placed_at)
            VALUES (%s, 'live', %s, %s, %s, %s, 'total', 'under', %s, %s, %s, %s, %s)
            ON CONFLICT (strategy, game_id, mode) DO NOTHING""",
                        [(ru.STRATEGY, b["game_id"], b["season"], b["week"], b["kickoff"].to_pydatetime(), b["point"], int(b["price"]),
                          b["book"], b["observed_at"].to_pydatetime(), now) for b in soon])
        placed = cur.rowcount if soon else 0
    conn.commit()
    return len(fits), placed, unknown


def grade_one(market: str, side: str, line: float, teased: float | None, home: str, margin: float,
              points: float) -> str:
    if market == "total":
        v = (line - points) if side == "under" else (points - line)
    else:
        team_margin = margin if side == home else -margin
        v = team_margin + (teased if market == "teaser_leg" else line)
    return "win" if v > 0 else "push" if v == 0 else "loss"


def pinnacle_closes(conn, event_ids: list[str]) -> pd.DataFrame:
    """Pinnacle's latest available main line before kickoff, per event and market (line_moves)."""
    return _frame(conn, """
        SELECT DISTINCT ON (m.event_id, m.market_type) m.event_id::text, m.market_type, m.point::float8 AS point
        FROM line_moves m JOIN events e ON e.id = m.event_id
        WHERE m.event_id = ANY(%s::uuid[]) AND m.bookmaker_key = 'pinnacle' AND m.price1 IS NOT NULL
          AND m.market_type IN ('spreads', 'totals') AND m.changed_at < e.commence_time_utc
        ORDER BY m.event_id, m.market_type, m.changed_at DESC""", (event_ids,))


def grade_teasers(conn, season: int) -> int:
    """Fills in each leg's result once its game is final."""
    games = load_season_games(conn, season)
    final = games[games["margin"].notna()].set_index("game_id")
    open_ = _frame(conn, """SELECT id, game1, side1, teased1::float8 AS teased1, result1,
                                   game2, side2, teased2::float8 AS teased2, result2
                            FROM paper_teasers WHERE season = %s AND (result1 IS NULL OR result2 IS NULL)""", (season,))
    updates = []
    for r in open_.to_dict("records"):
        res = [r[f"result{n}"] or (None if r[f"game{n}"] not in final.index else grade_one(
            "teaser_leg", r[f"side{n}"], 0.0, r[f"teased{n}"], final.at[r[f"game{n}"], "home"],
            final.at[r[f"game{n}"], "margin"], 0.0)) for n in (1, 2)]
        if res != [r["result1"], r["result2"]]:
            updates.append((*res, r["id"]))
    with conn.cursor() as cur:
        cur.executemany("UPDATE paper_teasers SET result1 = %s, result2 = %s, graded_at = now() WHERE id = %s", updates)
    conn.commit()
    return len(updates)


def grade(conn, season: int) -> int:
    games = load_season_games(conn, season)
    open_ = _frame(conn, """SELECT id, game_id, market, side, line::float8 AS line, teased_line::float8 AS teased
                           FROM paper_positions WHERE season = %s AND result IS NULL""", (season,))
    m = open_.merge(games[games["margin"].notna()], on="game_id")
    if m.empty:
        return 0
    closes = pinnacle_closes(conn, [e for e in m["event_id"].dropna().unique()])
    close_map = {(r.event_id, r.market_type): r.point for r in closes.itertuples()}
    updates = []
    for r in m.itertuples():
        result = grade_one(r.market, r.side, r.line, None if pd.isna(r.teased) else r.teased, r.home, r.margin,
                           r.points)
        key = "totals" if r.market == "total" else "spreads"
        home_close, source = close_map.get((r.event_id, key)), "pinnacle"
        if home_close is None:
            home_close = r.nflverse_total if key == "totals" else r.nflverse_home_line
            source = "nflverse"
        close_line = clv_value = None
        if home_close is not None and not pd.isna(home_close):
            if key == "totals":
                close_line = float(home_close)
                clv_value = clv(r.side, r.line, close_line)
            else:
                close_line = float(home_close if r.side == r.home else -home_close)
                clv_value = float(r.line - close_line)  # more points for the side = positive
        updates.append((result, close_line, source if close_line is not None else None, clv_value, int(r.id)))
    with conn.cursor() as cur:
        cur.executemany("""UPDATE paper_positions SET result = %s, close_line = %s, close_source = %s, clv = %s,
                           graded_at = now() WHERE id = %s""", updates)
    conn.commit()
    return len(updates)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["place", "reconstruct", "grade", "place-openers", "place-teasers",
                                       "reconstruct-teasers", "place-rain", "picks"])
    ap.add_argument("--season", type=int, default=2026)
    args = ap.parse_args()
    dsn = os.environ.get("PAPER_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set PAPER_DATABASE_URL (writes paper_positions only).")
    now = datetime.now(timezone.utc)
    with connect_writer(dsn) as conn:
        if args.command == "grade":
            print(f"graded {grade(conn, args.season)} positions and {grade_teasers(conn, args.season)} teasers")
        elif args.command == "place-openers":
            print(f"placed {place_openers(conn, args.season, now)} opener positions")
        elif args.command.endswith("teasers"):
            mode = "live" if args.command == "place-teasers" else "reconstructed"
            print(f"placed {place_teasers(conn, args.season, mode, now)} {mode} teasers")
        elif args.command == "place-rain":
            fits, placed, unknown = place_rain(conn, args.season, now)
            print(f"rain rule: fits {fits} coming games, placed {placed}" + (f"; no forecast for {', '.join(unknown)}" if unknown else ""))
            if unknown:
                raise SystemExit(1)  # what could be placed is; the step still shows as failed
        elif args.command == "picks":
            print(f"stored {preview_picks(conn, args.season, now)} picks")
        else:
            mode = "live" if args.command == "place" else "reconstructed"
            print(f"placed {place(conn, args.season, mode, now)} {mode} positions")


if __name__ == "__main__":
    main()
