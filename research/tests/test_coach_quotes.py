"""MS-152: coaches' words. Every quote, article and number here is made up."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import coach_quotes as cq
from marketscope_research.props import name_key


def week(*players, coaches=("Dan Campbell", "Ben Johnson"), team="DET"):
    return cq.Week("g1", team, list(coaches), pd.DataFrame({"name": players}).assign(key=lambda d: d["name"].map(name_key)))


def article(quote, pre="", post=" Campbell said.", title="Lions notes", at="2023-11-03T17:00:00Z"):
    return {"date": at, "title": title, "url": "https://example.com/lions-notes", "quotes": [{"pre": pre, "quote": quote, "post": post}]}


@pytest.mark.parametrize("quote,said", [
    ("We want to get him the ball more, no question about it.", "up"), ("He's earned a bigger role with how he has practiced.", "up"),
    ("There's no pitch count. He's ready to go.", "up"), ("We'll ease him back in and see where it goes.", "down"),
    ("He'll be on a pitch count this week.", "down"), ("It'll be running back by committee again.", "down"),
    ("He's a great young man and works hard every day.", "neutral"), ("I don't know if he'll start on Sunday.", "neutral"),
    ("You have to limit the mistakes and the bad plays.", "neutral"), ("It's going to start on the practice field.", "neutral"),
    ("There is no more pitch count.", "up"), ("Bagent will start on Sunday.", "up"), ("He's going to start feeling better.", "neutral"),
    ("He's a huge part of what we do.", "neutral"), ("We're going to manage his workload.", "down"),
    ("He'll get more carries but we will limit his snaps early.", None)])
def test_what_he_says(quote, said):
    assert cq.says(quote) == said


def test_a_quote_belongs_to_the_player_it_names():
    w = [week("Jahmyr Gibbs", "David Montgomery")]
    got = cq.read([article("Gibbs has earned more touches and he will get them.")], w)
    assert [(r["key"], r["says"]) for r in got] == [("jahmyr gibbs", "up")]
    assert not cq.read([article("Gibbs and Montgomery will both get more carries.")], w)  # two players: dropped
    assert cq.read([article("He has earned more touches and will get them.", pre="On Montgomery, ")], w)[0]["key"] == "david montgomery"
    assert cq.read([article("He has earned more touches and will get them.", title="Lions want more from Jahmyr Gibbs")], w)[0]["key"] == "jahmyr gibbs"


def test_only_this_teams_coach_counts():
    w = [week("Jahmyr Gibbs")]
    assert not cq.read([article("Gibbs has earned more touches this week.", post=" Montgomery said.")], w)
    assert not cq.read([article("Gibbs has earned more touches this week.", post=" Campbell Soup shares rose.")], w)
    assert not cq.read([article("Gibbs has earned more touches this week.", title="A tennis story") | {"url": "https://example.com/a"}], w)  # nothing ties this Campbell to the Lions


def test_a_player_with_the_coachs_name_needs_the_word_coach():
    w = [week("Tyrod Taylor", "Ja'Marr Chase", coaches=("Zac Taylor",), team="CIN")]
    said = "Chase will get more targets this week."
    assert not cq.read([article(said, post=" Taylor said.", title="Bengals notes")], w)
    assert cq.read([article(said, post=" coach Zac Taylor said.", title="Bengals notes")], w)


def test_ordinary_words_are_not_names():
    w = [week("Jordan Love", "Josh Downs")]
    assert not cq.read([article("I love what we did on third downs, more touches for everybody.")], w)
    assert cq.read([article("Love will get more snaps under center this week.")], w)[0]["key"] == "jordan love"


def test_repeats_count_once_and_the_first_time_is_kept():
    q = pd.DataFrame([{"game_id": "g", "team": "DET", "key": "a", "at": t, "says": s, "words": x} for t, s, x in ((3, "up", "one"), (1, "up", "one"), (2, "down", "two"), (4, "up", "three"))])
    w = cq.player_weeks(q)
    assert w[["says", "quotes", "at"]].values.tolist() == [["up", 3, 1]]  # two ups, one down
    assert cq.player_weeks(q.iloc[:3]).empty  # one each: mixed


def test_a_quote_after_kickoff_is_about_the_next_game():
    k = pd.to_datetime(["2023-11-05T18:00Z", "2023-11-12T18:00Z"])
    games = pd.DataFrame({"game_id": ["g1", "g2"], "season": 2023, "week": [9, 10], "kickoff": k, "home_team": "DET", "away_team": "GB"})
    listed = pd.DataFrame({"season": 2023, "week": [9, 10], "team": "DET", "name": "Jahmyr Gibbs", "key": "jahmyr gibbs"})
    staff = pd.DataFrame({"season": [2023], "team": "DET", "coach_name": "Dan Campbell", "from_week": 1, "to_week": 18})
    windows = cq.upcoming(games, listed, staff)
    assert [(b, w.game_id) for _, b, w in windows] == [(k[0], "g1"), (k[1], "g2")]
    assert windows[1][0] == k[1] - cq.AHEAD


def test_usage_compares_with_earlier_games_only():
    s = pd.DataFrame({"season": 2023, "week": [1, 2, 3, 4], "game_id": list("abcd"), "team": "DET", "player": "Jahmyr Gibbs", "position": "RB", "offense_snaps": 10, "offense_pct": [0.4, 0.6, 0.7, 0.2]})
    u = cq.usage(s)
    assert u["game_id"].tolist() == ["c", "d"]
    assert u["change"].tolist() == pytest.approx([20.0, 100 * (0.2 - 1.7 / 3)])


def test_the_bet_is_made_after_the_quote_on_the_side_it_points_to():
    kickoff = pd.Series({"g": pd.Timestamp("2023-11-05T18:00Z")})
    w = pd.DataFrame({"game_id": "g", "team": "DET", "key": "a", "says": ["down"], "at": pd.to_datetime(["2023-11-04T20:00Z"])})  # 22 hours out
    c = pd.DataFrame([{"game_id": "g", "key": "a", "stat": "receptions", "h": h, "side": s} for h in cq.LOOKS for s in ("over", "under")])
    b = cq.bets(w, c, kickoff)
    assert b[["h", "side"]].values.tolist() == [[12.0, "under"]]


def test_a_planted_difference_is_found_and_noise_is_not():
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"game_id": rng.integers(0, 150, 600).astype(str), "says": rng.choice(["up", "down", "neutral"], 600), "change": rng.normal(0, 12, 600)})
    low, high = cq.difference(d)[1:]
    assert low < 0 < high
    planted = d.assign(change=d["change"] + 10 * (d["says"] == "up"))
    assert cq.difference(planted)[1] > 0


def test_only_football_articles_are_kept():
    assert cq.about_football({"title": "Week 9 notes", "url": "https://x.com/packers-injury-report"})
    assert not cq.about_football({"title": "Council votes on the budget", "url": "https://x.com/news/1"})
