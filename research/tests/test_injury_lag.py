"""MS-121 on synthetic news and prices (Addendum AN)."""

import numpy as np
import pandas as pd

from marketscope_research import good_prices as gp
from marketscope_research import injury_lag as il
from marketscope_research import run_injury_lag as run
from marketscope_research.lake import theoddsapi as api

KICK = pd.Timestamp("2023-10-15 17:00", tz="UTC")
NEWS = pd.Timestamp("2023-10-13 19:40", tz="UTC")
G, K = "2023_06_AWY_HOM", pd.Series({"2023_06_AWY_HOM": KICK})
HOME = pd.Series({G: "HOM"})


def values(*rows):
    out = []
    for player, team, value, before, played in rows:
        out += [("2023_05_X_Y", team, player, "WR", KICK - pd.Timedelta(days=7), before, value), (G, team, player, "QB" if player == "q" else "WR", KICK, played, value)]
    return pd.DataFrame(out, columns=["game_id", "team", "player", "group", "as_of", "played", "value"])


def reports(*rows):
    return pd.DataFrame([{"season": 2023, "week": 6, "gsis_id": p, "report_status": s, "date_modified": t} for p, s, t in rows])


def test_news_is_a_valued_player_who_is_newly_missing():
    v = values(("a", "HOM", 2.0, True, False), ("old", "HOM", 2.0, False, False), ("small", "HOM", 0.3, True, False), ("q", "AWY", 3.0, True, False),
               ("fine", "AWY", 3.0, True, True), ("silent", "AWY", 3.0, True, False))
    n = il.newly_missing(v, reports(("a", "Out", NEWS), ("old", "Out", NEWS), ("small", "Out", NEWS), ("q", "Questionable", NEWS), ("fine", "Questionable", NEWS)), K)
    assert dict(zip(n["player"], n["T"])) == {"a": NEWS, "q": KICK - pd.Timedelta(minutes=90)}
    assert dict(zip(n["player"], n["source"])) == {"a": "report", "q": "inactives"}


def news(*rows):
    return pd.DataFrame([{"game_id": G, "team": t, "player": str(i), "group": g, "value": v, "T": at, "source": "report"} for i, (t, g, v, at) in enumerate(rows)])


def test_the_bet_is_against_the_team_that_lost_more():
    e = il.events(news(("HOM", "WR", 1.0, NEWS), ("AWY", "QB", 3.0, NEWS + pd.Timedelta(minutes=30)), ("HOM", "WR", 1.0, NEWS + pd.Timedelta(hours=5))), HOME)
    assert e["side1"].tolist() == [True, False] and e["qb"].tolist() == [True, False] and e["worth"].tolist() == [2.0, 1.0]
    assert e["T"][0] == NEWS + pd.Timedelta(minutes=30)  # nothing is known before the last of them
    assert il.events(news(("HOM", "WR", 1.0, NEWS), ("AWY", "WR", 1.2, NEWS)), HOME).empty


def prices(book, value, minutes, point=3.0, decimal=1.95, side1=False):
    at = NEWS + pd.Timedelta(minutes=minutes)
    return {"game_id": G, "at": at, "commence": KICK, "book": book, "market": "spreads", "point": point, "point_pin": 3.0, "updated": at, "updated_pin": at,
            "side1": side1, "decimal": decimal, "value": value}


def test_a_lagging_price_must_come_after_the_news_and_last():
    e = il.events(news(("HOM", "WR", 1.0, NEWS)), HOME)
    r = pd.DataFrame([prices("fanduel", 0.03, m) for m in (-10, 5)] + [prices("fanduel", -0.02, 20)] + [prices("betmgm", 0.02, m) for m in (50, 65, 80)]
                     + [prices("draftkings", 0.09, m, side1=True) for m in (5, 20)] + [prices("betrivers", 0.05, m) for m in (400, 415)])
    b = il.lagging(r, e, K)
    assert b[["book", "at"]].values.tolist() == [["betmgm", NEWS + pd.Timedelta(minutes=65)]]


def test_reacting_at_once_takes_the_best_price_whatever_its_value():
    e = il.events(news(("HOM", "WR", 1.0, NEWS)), HOME)
    r = pd.DataFrame([prices("fanduel", -0.04, 5), prices("betmgm", -0.03, 5), prices("draftkings", 0.05, 20), prices("betrivers", 0.05, -5), prices("fanduel", 0.05, 5, side1=True)])
    assert il.at_once(r, e, K)["book"].tolist() == ["betmgm"]
    assert il.at_once(r[r["at"] > NEWS + pd.Timedelta(minutes=30)], e, K).empty


def test_response_is_toward_the_helped_team():
    e = il.events(news(("HOM", "WR", 1.0, NEWS)), HOME)  # the away side is helped when the home spread rises
    q = pd.DataFrame([{"game_id": G, "at": NEWS + pd.Timedelta(minutes=m), "book": b, "market": "spreads", "point": p}
                      for b, m, p in (("pinnacle", -5, -3.0), ("pinnacle", 10, -2.0), ("fanduel", -5, -3.0), ("fanduel", 10, -3.0), ("fanduel", 50, -2.5))])
    m = il.response(q, e, K).set_index(["who", "minutes"])["move"]
    assert m["Pinnacle", 15] == 1.0 and m["US books", 15] == 0.0 and m["US books", 60] == 0.5


def test_inactives_can_be_bet_until_15_minutes_before_kickoff():
    e = il.events(news(("HOM", "WR", 1.0, KICK - il.INACTIVES)), HOME)
    late = (KICK - NEWS) / pd.Timedelta(minutes=1)
    r = pd.DataFrame([prices("fanduel", 0.03, late - m) for m in (45, 30)])
    assert len(il.lagging(r, e, K)) == 1
    assert il.lagging(pd.DataFrame([prices("fanduel", 0.03, late - m) for m in (20, 5)]), e, K).empty


def test_2025_is_sealed():
    assert max(run.SEASONS) < api.SEALED_SEASON and np.isclose(gp.MIN_VALUE, 0.01)
