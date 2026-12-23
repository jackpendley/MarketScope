"""MS-121: prices after injury news (Addendum AN, merged before this code). Pure functions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import good_prices as gp

MIN_WORTH = 0.5
SAME_NEWS = pd.Timedelta(hours=1)
WINDOW, STOP = pd.Timedelta(hours=6), pd.Timedelta(minutes=15)
INACTIVES = pd.Timedelta(minutes=90)
MINUTES = (15, 30, 60, 180, 360)


def newly_missing(values: pd.DataFrame, injuries: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """One row per player who is news: game_id, team, group, value, T and source (report or inactives).

    values: the value history (game_id, team, player, group, as_of, played, value). injuries: nflverse reports."""
    v = values.assign(season=values["game_id"].str[:4].astype(int), week=values["game_id"].str[5:7].astype(int)).sort_values("as_of", kind="stable")
    v["before"] = v.groupby(["season", "team", "player"])["played"].shift()
    v = v[(v["before"] == True) & ~v["played"].astype(bool) & (v["value"] >= MIN_WORTH) & v["game_id"].isin(kickoff.index)]  # noqa: E712
    i = injuries.sort_values("date_modified", kind="stable").drop_duplicates(["season", "week", "gsis_id"], keep="last")
    m = v.merge(i[["season", "week", "gsis_id", "report_status", "date_modified"]].rename(columns={"gsis_id": "player"}), on=["season", "week", "player"])
    k = m["game_id"].map(kickoff)
    m["source"] = np.select([m["report_status"].isin(["Out", "Doubtful"]), m["report_status"] == "Questionable"], ["report", "inactives"], "")
    m["T"] = pd.to_datetime(m["date_modified"], utc=True).where(m["source"] == "report", k - INACTIVES)
    m = m[(m["source"] != "") & (m["T"] < k - STOP)]
    return m[["game_id", "team", "player", "group", "value", "T", "source"]].reset_index(drop=True)


def events(news: pd.DataFrame, home: pd.Series) -> pd.DataFrame:
    """News within an hour in one game is one event. `side1`: the home team is the one helped."""
    rows = []
    for game, g in news.sort_values("T", kind="stable").groupby("game_id"):
        start = (g["T"].diff() > SAME_NEWS).cumsum()
        for _, e in g.groupby(start):
            lost = np.where(e["team"] == home[game], 1.0, -1.0) * e["value"]
            net = float(lost.sum())  # above 0: the home team lost more
            if abs(net) >= MIN_WORTH:
                hurt = e[(e["team"] == home[game]) == (net > 0)]
                rows.append({"game_id": game, "T": e["T"].max(), "side1": net < 0, "worth": abs(net), "qb": bool((hurt["group"] == "QB").any()),
                             "source": e["source"].iloc[-1]})
    e = pd.DataFrame(rows, columns=["game_id", "T", "side1", "worth", "qb", "source"])
    return e.assign(event=range(len(e)))


def lagging(r: pd.DataFrame, ev: pd.DataFrame, kickoff: pd.Series, least: float = gp.MIN_VALUE) -> pd.DataFrame:
    """AN-1: the first good price on the helped side in the 6 hours after the news, still there at the next snapshot.

    r: gp.with_pinnacle rows (value at Pinnacle's price now)."""
    r = r[r["market"].isin(["spreads", "h2h"])]
    r = r.merge(ev, on=["game_id", "side1"])
    r = r[(r["at"] >= r["T"]) & (r["at"] <= r["T"] + WINDOW) & (r["at"] <= r["game_id"].map(kickoff) - STOP)]
    # AK's rule stops an hour before kickoff; this one stops at 15 minutes, so usable() sees a later kickoff.
    ok = gp.usable(r.assign(commence=r["commence"] + pd.Timedelta(hours=1)))
    r = r.assign(good=ok & r["value"].between(least, gp.MAX_VALUE)).sort_values(["event", "market", "book", "at"], kind="stable")
    by = r.groupby(["event", "market", "book"], sort=False)
    same = (by["at"].diff() <= gp.NEXT) & by["good"].shift(fill_value=False).astype(bool)
    for c in ("point", "decimal"):
        same &= by[c].shift() == r[c]
    r = r[r["good"] & same].sort_values(["at", "value", "book"], ascending=[True, False, True], kind="stable")
    return r.drop_duplicates(["event", "market"]).rename(columns={"value": "claimed"}).reset_index(drop=True)


def at_once(r: pd.DataFrame, ev: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """AN-2: the best US spread for the helped side in the first snapshot at or after the news."""
    r = r[r["market"] == "spreads"].merge(ev, on=["game_id", "side1"])
    r = r[(r["at"] >= r["T"]) & (r["at"] - r["T"] <= gp.NEXT) & (r["at"] < r["game_id"].map(kickoff)) & (r["at"] - r["updated"] <= gp.FRESH)
          & (r["at"] - r["updated_pin"] <= gp.FRESH) & r["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6) & ((r["point"] - r["point_pin"]).abs() <= gp.MAX_FROM_PINNACLE)
          & (r["value"] <= gp.MAX_VALUE)]
    r = r[r["at"] == r.groupby("event")["at"].transform("min")]
    r = r.sort_values(["value", "book"], ascending=[False, True], kind="stable").drop_duplicates("event")
    return r.rename(columns={"value": "claimed"}).reset_index(drop=True)


def response(q: pd.DataFrame, ev: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """Points each group's spread moved toward the helped side, from the last snapshot before the news."""
    s = q[(q["market"] == "spreads") & q["book"].isin(["pinnacle", *gp.RETAIL])]
    s = s.assign(who=np.where(s["book"] == "pinnacle", "Pinnacle", "US books"))
    s = s.groupby(["game_id", "at", "who"], as_index=False)["point"].median()
    rows = []
    games = dict(tuple(s.groupby("game_id")))
    for e in ev.itertuples():
        g = games.get(e.game_id)
        if g is None:
            continue
        sign = -1 if e.side1 else 1
        for who, x in g[g["at"] < kickoff[e.game_id]].groupby("who"):
            x = x.set_index("at")["point"]
            start = x[x.index < e.T]
            if start.empty:
                continue
            for m in (-360, *MINUTES):
                t = e.T + pd.Timedelta(minutes=m)
                seen = x[x.index <= t]
                if len(seen) and t < kickoff[e.game_id]:
                    rows.append({"event": e.event, "game_id": e.game_id, "who": who, "minutes": m, "source": e.source, "move": sign * float(seen.iloc[-1] - start.iloc[-1])})
    return pd.DataFrame(rows, columns=["event", "game_id", "who", "minutes", "source", "move"])
