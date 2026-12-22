"""Candidate bets for the system factory (Addendum AJ): real or stored prices, what they were worth, and the
conditions known when each could have been bet. Read-only."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .. import market_history as mh
from .. import market_ml as ml
from .. import openers_totals as ot
from .. import sharp_market as sm
from ..backtest import profit
from ..data import _frame
from ..ml.design_football import HOME_ADVANTAGE, RATING_LAG_HOURS
from .engine import Cell, Slate

RETAIL = ("draftkings", "fanduel", "williamhill_us", "hardrockbet")
SOURCES = ("best", *RETAIL)
HOURS = (168, 120, 72, 48, 24, 12, 6, 1)
MAX_VALUE = 0.10
STANDARD = -110
LAST_DISCOVERY_WEEK = 9
MARKETS = {"spreads": ("home", "away"), "totals": ("over", "under")}
MODEL = "ratings-v1.2"
DAY = pd.Timedelta(days=1)


# --- games and what was known before each ---------------------------------------------------------

def load_games(conn, first: int, last: int) -> pd.DataFrame:
    fr = dict(_frame(conn, "SELECT abbr, franchise FROM nfl_teams").to_numpy())
    g = _frame(conn, """
        SELECT game_id, event_id::text AS event_id, season, week, game_type, kickoff_utc AS kickoff, home_team, away_team,
               neutral_site, division_game, home_rest_days::float8 AS home_rest, away_rest_days::float8 AS away_rest,
               roof, nflverse_close_home_spread::float8 AS close_spread, nflverse_close_total::float8 AS close_total,
               (home_score - away_score)::float8 AS margin, (home_score + away_score)::float8 AS points
        FROM nfl_games WHERE season BETWEEN %s AND %s AND season <> 2025 ORDER BY kickoff_utc, game_id""", (first, last))
    g["kickoff"] = pd.to_datetime(g["kickoff"], utc=True)
    g["home"], g["away"] = g["home_team"].map(fr), g["away_team"].map(fr)
    local = g["kickoff"].dt.tz_convert("America/New_York")
    g["hour"], g["weekday"], g["month"] = local.dt.hour, local.dt.dayofweek, local.dt.month
    return add_recent(g)


def add_recent(g: pd.DataFrame) -> pd.DataFrame:
    """Each team's previous game this season: its margin, margin against the close, and points against the total."""
    last: dict[tuple, tuple] = {}
    rows = []
    for r in g.itertuples():
        rows.append([*last.get((r.season, r.home), (np.nan,) * 3), *last.get((r.season, r.away), (np.nan,) * 3)])
        if not np.isnan(r.margin):
            for t, s in ((r.home, 1), (r.away, -1)):
                last[(r.season, t)] = (s * r.margin, s * (r.margin + r.close_spread), r.points - r.close_total)
    cols = ["home_last", "home_last_ats", "home_last_ou", "away_last", "away_last_ats", "away_last_ou"]
    return g.assign(**dict(zip(cols, np.array(rows, float).T)))


class Ratings:
    """Stored rating snapshots as they stood. The total is a regression on the snapshots, refitted on seasons before
    each game's, so it uses no market input and nothing from the future."""

    COLS = ["adj_em", "adj_pace", "ppd_off", "ppd_def"]

    def __init__(self, conn, games: pd.DataFrame):
        s = _frame(conn, f"""SELECT season, week, (SELECT franchise FROM nfl_teams WHERE abbr = team) AS team,
                             {", ".join(self.COLS)} FROM rating_snapshots
                             WHERE model_version = %s AND season <> 2025""", (MODEL,))
        self.at = {k: v.set_index("team")[self.COLS].astype(float).to_dict("index") for k, v in s.groupby(["season", "week"])}
        self.ready = (games.groupby(["season", "week"])["kickoff"].max()
                      + pd.Timedelta(hours=RATING_LAG_HOURS)).sort_index().to_dict()
        self.weights = self._fit(games)

    def week_at(self, season: int, week: int, t: pd.Timestamp) -> int:
        """Latest snapshot usable at t for a game in `week`; 0 is the preseason one."""
        return max((w for (s, w), ready in self.ready.items() if s == season and w < week and ready <= t), default=0)

    def _x(self, season: int, week: int, home: str, away: str) -> list[float] | None:
        snap = self.at.get((season, week), {})
        h, a = snap.get(home), snap.get(away)
        if h is None or a is None:
            return None
        pace, ppd = h["adj_pace"] + a["adj_pace"], h["ppd_off"] + a["ppd_off"] + h["ppd_def"] + a["ppd_def"]
        return [1.0, pace, ppd]

    def _fit(self, games: pd.DataFrame) -> dict[int, np.ndarray]:
        done = games[games["points"].notna()]
        x = [self._x(r.season, r.week - 1, r.home, r.away) for r in done.itertuples()]
        ok = np.array([v is not None for v in x])
        X, y, season = np.array([v for v in x if v is not None]), done["points"].to_numpy()[ok], done["season"].to_numpy()[ok]
        out = {}
        for s in sorted(games["season"].unique()):
            m = (season < s) & (season >= s - 10)
            if m.sum() >= 500:
                out[s] = np.linalg.lstsq(X[m], y[m], rcond=None)[0]
        return out

    def total(self, season: int, week: int, home: str, away: str) -> float:
        x = self._x(season, week, home, away)
        return np.nan if x is None or season not in self.weights else float(self.weights[season] @ x)

    def margin(self, season: int, week: int, home: str, away: str, neutral: bool) -> float:
        snap = self.at.get((season, week), {})
        if home not in snap or away not in snap:
            return np.nan
        return snap[home]["adj_em"] - snap[away]["adj_em"] + (0.0 if neutral else HOME_ADVANTAGE)

    def change(self, season: int, week: int, team: str) -> float:
        """AdjEM now minus one snapshot earlier."""
        now, before = self.at.get((season, week), {}).get(team), self.at.get((season, week - 1), {}).get(team)
        return np.nan if now is None or before is None else now["adj_em"] - before["adj_em"]


# --- conditions, from the bettor's side -------------------------------------------------------------

def _line_conditions(d: pd.DataFrame, market: str) -> dict[str, dict[str, np.ndarray]]:
    """`line` is the number the bettor gets: the side's own spread, or the total."""
    x, first, second = d["line"], *MARKETS[market]
    out = {"side": {first: d["side"] == 0, second: d["side"] == 1}}
    if market == "spreads":
        out["role"] = {"favorite": x < 0, "underdog": x > 0}
        out["size"] = {"favorite of 7+": x <= -7, "favorite of 3 or less": (x < 0) & (x >= -3),
                       "underdog of 3 or less": (x > 0) & (x <= 3), "underdog of 7+": x >= 7,
                       "spread under 3": x.abs() < 3, "spread of 3.5 to 6.5": x.abs().between(3.5, 6.5)}
        out["key number"] = {"getting 3 or 3.5": x.isin([3, 3.5]), "laying 2.5 or 3": x.isin([-2.5, -3]),
                             "getting 7 or 7.5": x.isin([7, 7.5]), "laying 6.5 or 7": x.isin([-6.5, -7])}
    else:
        out["size"] = {"total of 40.5 or less": x <= 40.5, "total of 41 to 44.5": x.between(41, 44.5),
                       "total of 45 to 48.5": x.between(45, 48.5), "total of 49 or more": x >= 49}
        out["key number"] = {"total on a half point": x % 1 != 0, "total on 41, 44, 47 or 51": x.isin([41, 44, 47, 51])}
    return out


def _model_conditions(d: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    return {"model": {"model 1+ point our way": d["model"] >= 1, "model 2+ points our way": d["model"] >= 2,
                      "model 4+ points our way": d["model"] >= 4, "model within 1 point": d["model"].abs() < 1,
                      "model 2+ points against": d["model"] <= -2},
            "form": {"our team's rating rose": d["form"] >= 0.5, "our team's rating fell": d["form"] <= -0.5}}


def _game_conditions(d: pd.DataFrame, market: str) -> dict[str, dict[str, np.ndarray]]:
    ours = d["side"] == 0
    pick = lambda a, b: pd.Series(np.where(ours, d[a], d[b]), d.index)  # noqa: E731
    out = {
        "opponent": {"division game": d["division_game"].astype(bool), "not a division game": ~d["division_game"].astype(bool)},
        "slot": {"night game": d["hour"] >= 19, "early Sunday game": (d["weekday"] == 6) & (d["hour"] <= 14),
                 "late Sunday afternoon": (d["weekday"] == 6) & d["hour"].between(15, 18),
                 "Thursday game": d["weekday"] == 3, "Monday game": d["weekday"] == 0, "Saturday game": d["weekday"] == 5},
        "roof": {"indoors": d["roof"].isin(["dome", "closed"]), "outdoors": d["roof"].isin(["outdoors", "open"])},
    }
    if market == "spreads":
        edge = pick("home_rest", "away_rest") - pick("away_rest", "home_rest")
        last, ats = pick("home_last", "away_last"), pick("home_last_ats", "away_last_ats")
        their, their_ats = pick("away_last", "home_last"), pick("away_last_ats", "home_last_ats")
        out["rest"] = {"3+ more days of rest": edge >= 3, "3+ fewer days of rest": edge <= -3}
        out["our last game"] = {"we won by 14+": last >= 14, "we lost by 14+": last <= -14, "we lost": last < 0,
                                "we won": last > 0, "we covered by 10+": ats >= 10, "we missed by 10+": ats <= -10}
        out["their last game"] = {"they won by 14+": their >= 14, "they lost by 14+": their <= -14,
                                  "they covered by 10+": their_ats >= 10, "they missed by 10+": their_ats <= -10}
    else:
        rest = d[["home_rest", "away_rest"]]
        ou = d[["home_last_ou", "away_last_ou"]]
        out["rest"] = {"a team off a bye": rest.max(axis=1) >= 13, "a team on short rest": rest.min(axis=1) <= 5}
        out["last totals"] = {"both last games went over": (ou > 0).all(axis=1), "both last games went under": (ou < 0).all(axis=1),
                              "a last game over by 14+": ou.max(axis=1) >= 14, "a last game under by 14+": ou.min(axis=1) <= -14}
    return out


def _season_conditions(d: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    reg = d["game_type"] == "REG"
    return {"time of year": {"weeks 1 to 4": reg & (d["week"] <= 4), "weeks 5 to 9": reg & d["week"].between(5, 9),
                             "week 10 on": reg & (d["week"] >= 10), "playoffs": ~reg}}


def _price_conditions(d: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    p = d["price"]
    out = {
        "value": {f"worth {v:+d}% or more against Pinnacle": d["now"] >= v / 100 for v in (-3, -2, -1, 0, 1)}
        | {"worth -5% or less against Pinnacle": d["now"] <= -0.05},
        "number": {"half a point better than Pinnacle": d["edge"] >= 0.5, "a point better than Pinnacle": d["edge"] >= 1,
                   "same number as Pinnacle": d["edge"] == 0, "worse number than Pinnacle": d["edge"] <= -0.5},
        "other sharp books": {"better number than Circa or Bookmaker": d["edge_other"] >= 0.5,
                              "worse number than Circa or Bookmaker": d["edge_other"] <= -0.5},
        "price": {"plus money": p >= 100, "-105 or better": p >= -105, "-115 or worse": p <= -115},
        "quote age": {"changed within an hour": d["age"] <= 1, "unchanged for a day": d["age"] >= 24},
        "limits": {"Pinnacle raised its limit in a day": d["limit_up"] > 0},
        "this book's move": {"this book moved our way in a day": d["own24"] >= 0.5,
                             "this book moved against us in a day": d["own24"] <= -0.5},
        "since Pinnacle opened": {"Pinnacle moved 1+ our way since opening": d["from_open"] >= 1,
                                  "Pinnacle moved 1+ against us since opening": d["from_open"] <= -1},
    }
    for h, label in ((24, "a day"), (6, "6 hours"), (1, "an hour")):
        m = d[f"pin{h}"]
        out[f"Pinnacle in {label}"] = {f"Pinnacle moved our way in {label}": m >= 0.5,
                                       f"Pinnacle moved against us in {label}": m <= -0.5}
    out["Pinnacle in a day"] |= {"Pinnacle moved 1+ our way in a day": d["pin24"] >= 1, "Pinnacle still for a day": d["pin24"] == 0}
    return out


FAMILY_ORDER = ("model", "movement", "price", "situation")
_FAMILY = {"model": "model", "form": "model", "value": "price", "number": "price", "other sharp books": "price", "price": "price",
           "quote age": "movement", "limits": "movement", "this book's move": "movement", "since Pinnacle opened": "movement",
           "Pinnacle in a day": "movement", "Pinnacle in 6 hours": "movement", "Pinnacle in an hour": "movement"}


def family(groups: list[str]) -> str:
    """A system belongs to the most specific kind of information it uses."""
    has = {_FAMILY.get(g, "situation") for g in groups}
    return next(f for f in FAMILY_ORDER if f in has)


def cell(d: pd.DataFrame, market: str, source: str, hours: int | None, conditions: dict) -> Cell:
    names = [n for g in conditions.values() for n in g]
    groups = np.concatenate([[i] * len(g) for i, g in enumerate(conditions.values())])
    masks = np.column_stack([np.asarray(m, bool) for g in conditions.values() for m in g.values()])
    c = Cell(market, source, hours, d["game"].to_numpy(int), d["side"].to_numpy(int), d["value"].to_numpy(float),
             d["prior"].to_numpy(float), names, groups, masks)
    c.group_names = list(conditions)
    return c


# --- the three slates ----------------------------------------------------------------------------------

def _both_sides(g: pd.DataFrame, market: str, number: str) -> pd.DataFrame:
    d = pd.concat([g.assign(side=0), g.assign(side=1)]).sort_values(["game", "side"], kind="stable").reset_index(drop=True)
    home_side = d["side"] == 0
    d["line"] = np.where(home_side, d[number], -d[number]) if market == "spreads" else d[number]
    return d


def _add_model(d: pd.DataFrame, market: str, ratings: Ratings, week: pd.Series) -> pd.DataFrame:
    sign = np.where(d["side"] == 0, 1, -1)
    if market == "spreads":
        m = [ratings.margin(r.season, w, r.home, r.away, bool(r.neutral_site)) for r, w in zip(d.itertuples(), week)]
        ours = np.where(d["side"] == 0, d["home"], d["away"])
        form = [ratings.change(s, w, t) if w >= 1 else np.nan for s, w, t in zip(d["season"], week, ours)]
        return d.assign(model=np.array(m) * sign + d["line"], form=form)
    m = np.array([ratings.total(r.season, w, r.home, r.away) for r, w in zip(d.itertuples(), week)])
    return d.assign(model=(m - d["line"]) * sign, form=np.nan)


def closing(games: pd.DataFrame) -> Slate:
    g = games[games["season"].between(2003, 2024) & games["margin"].notna() & games["close_spread"].notna()
              & games["close_total"].notna()].reset_index(drop=True)
    g["game"] = g.index
    slate = Slate("closing", (g["season"] <= 2013).to_numpy(), 100, 100)
    for market, number, result in (("spreads", "close_spread", "margin"), ("totals", "close_total", "points")):
        d = _both_sides(g, market, number)
        beat = np.where(d["side"] == 0, 1, -1) * (d[result] + (d[number] if market == "spreads" else -d[number]))
        d["value"] = np.select([beat > 0, beat < 0], [profit(STANDARD), -1.0], 0.0)
        d["prior"] = d.groupby("side")["value"].transform("mean")
        slate.cells.append(cell(d, market, "standard", None, {**_line_conditions(d, market), **_game_conditions(d, market),
                                                              **_season_conditions(d)}))
    return slate


def value_at(market: str, tables: dict, quote: sm.Quote, side: str, line: float, price: int) -> float:
    """Expected profit per unit if `quote`'s no-vig price is right."""
    fair = ml.no_vig_home(quote.price1, quote.price2)
    if market == "totals":
        w, _, lose = ot.total_side_probabilities(tables["totals"][ot.total_bucket(quote.point)], quote.point, fair, side, line)
    else:
        w, _, lose = ml.side_probabilities(tables["spreads"][ml.bucket_of(quote.point)], quote.point, fair, side, line)
    return ml.expected_value(w, lose, price)


def outcome_tables(games: pd.DataFrame) -> dict:
    h = games[games["season"].between(2016, 2024) & (games["game_type"] == "REG") & games["margin"].notna()
              & games["close_spread"].notna()]
    h = h.rename(columns={"close_spread": "home_line", "close_total": "total"})
    return {"spreads": ml.margin_tables(h), "totals": ot.total_tables(h)}


def openers(games: pd.DataFrame, ratings: Ratings, conn, path: Path) -> Slate:
    aus = mh.aus_load(mh.games_frame(conn, 2016, 2024), path).drop_duplicates("game_id")
    lines = aus[["game_id", "open_home_spread", "close_home_spread", "open_total", "close_total"]].dropna()
    g = games[games["season"].between(2017, 2024) & games["margin"].notna()].drop(columns=["close_total"])
    g = g.merge(lines, on="game_id").sort_values(["kickoff", "game_id"]).reset_index(drop=True)
    g["game"] = g.index
    tables, slate = outcome_tables(games), Slate("openers", (g["season"] <= 2020).to_numpy(), 60, 60)
    for market, first, last in (("spreads", "open_home_spread", "close_home_spread"), ("totals", "open_total", "close_total")):
        d = _both_sides(g, market, first)
        d["value"] = [value_at(market, tables, sm.Quote(float(c), STANDARD, STANDARD, None), MARKETS[market][s], float(x), STANDARD)
                      for c, s, x in zip(d[last], d["side"], d["line"])]
        d["prior"] = d.groupby("side")["value"].transform("mean")
        d = _add_model(d, market, ratings, (d["week"] - 2).clip(lower=0))
        slate.cells.append(cell(d, market, "standard", None, {
            **_line_conditions(d, market), **_model_conditions(d), **_game_conditions(d, market), **_season_conditions(d)}))
    return slate


def load_moves(conn, events: list[str]) -> pd.DataFrame:
    m = _frame(conn, """
        SELECT event_id::text, bookmaker_key, market_type, changed_at, point::float8 AS point, price1, price2,
               limit1::float8 AS limit1
        FROM line_moves WHERE market_type IN ('spreads', 'totals') AND event_id = ANY(%s::uuid[])
          AND bookmaker_key = ANY(%s)""", (events, [*RETAIL, "pinnacle", "circa", "bookmaker_eu"]))
    m["changed_at"] = pd.to_datetime(m["changed_at"], utc=True)
    return m


def _advantage(market: str, side: int, point: float) -> float:
    """The number on a scale where higher is better for the bettor."""
    return point if (market == "spreads") == (side == 0) else -point


def quote_rows(books: dict[str, sm.Book], kickoff: pd.Timestamp, market: str, tables: dict) -> list[dict]:
    """Every retail quote on both sides at each time, with Pinnacle's view then and at the close."""
    pin = books.get("pinnacle")
    close = ml.close_quote(pin, kickoff) if pin else None
    if close is None:
        return []
    first = next((q for q in pin.quotes if q is not None), None)
    out = []
    for h in HOURS:
        t = kickoff - pd.Timedelta(hours=h)
        now, day = pin.at(t), pin.at(t - DAY)
        if now is None:
            continue
        before = {x: pin.at(t - pd.Timedelta(hours=x)) for x in (24, 6, 1)}
        others = [q.point for b in ("circa", "bookmaker_eu") if b in books and (q := books[b].at(t)) is not None]
        for b in RETAIL:
            q = books[b].at(t) if b in books else None
            if q is None:
                continue
            old = books[b].at(t - DAY)
            age = (t - books[b].stamps[books[b].index_at(t)]) / pd.Timedelta(hours=1)
            for side, name in enumerate(MARKETS[market]):
                price = q.price1 if side == 0 else q.price2
                line = -q.point if name == "away" else q.point
                worth = value_at(market, tables, now, name, line, price)
                if price < sm.WORST_PRICE or worth > MAX_VALUE:
                    continue
                mine = _advantage(market, side, q.point)
                adv = lambda x: np.nan if x is None else _advantage(market, side, x.point)  # noqa: E731
                out.append({
                    "book": b, "hours": h, "side": side, "line": line, "price": price, "advantage": mine, "prior": worth,
                    "now": worth, "value": value_at(market, tables, close, name, line, price), "age": age,
                    "edge": mine - adv(now), "edge_other": mine - _advantage(market, side, float(np.mean(others))) if others else np.nan,
                    # A line moving our way means the side got more expensive after we could have had it.
                    **{f"pin{x}": adv(o) - adv(now) for x, o in before.items()}, "own24": adv(old) - mine,
                    "from_open": adv(first) - adv(now),
                    "limit_up": np.nan if day is None or not day.limit1 or not now.limit1 else now.limit1 - day.limit1})
    return out


def prices(games: pd.DataFrame, moves: pd.DataFrame, ratings: Ratings) -> Slate:
    g = games[(games["season"] == 2026) & games["margin"].notna() & games["event_id"].notna()].reset_index(drop=True)
    g["game"] = g.index
    early = ((g["week"] <= LAST_DISCOVERY_WEEK) & (g["game_type"] == "REG")).to_numpy()
    slate, tables = Slate("prices", early, 30, 20), outcome_tables(games)
    for market in MARKETS:
        tl = sm.timelines(moves[moves["market_type"] == market])
        rows = [{"game": r.game, **x} for r in g.itertuples() for x in quote_rows(tl.get(r.event_id, {}), r.kickoff, market, tables)]
        d = pd.DataFrame(rows).merge(g, on="game")
        when = d["kickoff"] - pd.to_timedelta(d["hours"], unit="h")
        d = _add_model(d, market, ratings, pd.Series([ratings.week_at(s, w, t) for s, w, t in zip(d["season"], d["week"], when)]))
        top = d.sort_values(["advantage", "price"], ascending=False, kind="stable").drop_duplicates(["game", "hours", "side"])
        for source in SOURCES:
            s = top if source == "best" else d[d["book"] == source]
            for h in HOURS:
                x = s[s["hours"] == h].sort_values(["game", "side"]).reset_index(drop=True)
                slate.cells.append(cell(x, market, source, h, {**_line_conditions(x, market), **_price_conditions(x),
                                                               **_model_conditions(x), **_game_conditions(x, market)}))
    return slate
