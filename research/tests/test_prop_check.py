"""MS-146: our stored prop responses against the free history (Addenda AF, AY). Synthetic prices only."""

import pandas as pd
import pytest

from marketscope_research import prop_check as pc
from marketscope_research.lake import props as store

T = pd.Timestamp("2027-01-03T12:00Z")
NAMES = {"77": "Doe, John", "78": "Roe, Rick"}


def payload(**books):
    """books: feed=[(player, line, over, under)] in American odds."""
    return {"bookmakers": [{"key": k, "markets": [{"key": "player_receptions", "outcomes": [
        {"name": n, "description": who, "price": p, "point": line}
        for who, line, o, u in rows for n, p in (("Over", o), ("Under", u))]}]} for k, rows in books.items()]}


def history(*rows):
    """rows: (book, player, line, over, under, minutes after T[, active])."""
    out = []
    for book, who, line, o, u, m, *active in rows:
        out += [(book, who, "receptions", line, s, T + pd.Timedelta(minutes=m), p, *(active or [True])) for s, p in (("over", o), ("under", u))]
    return pd.DataFrame(out, columns=store.COLUMNS)


def test_rounding_in_the_history_is_allowed_for_and_a_real_difference_is_not():
    assert pc.same("fanduel", -190, 1.53) and not pc.same("draftkings", -190, 1.53)
    assert pc.same("draftkings", -190, 1.526)
    assert not pc.same("fanduel", -110, 1.87) and not pc.same("draftkings", -110, 1.917)


def test_a_price_counts_if_it_was_active_within_five_minutes():
    ours = payload(draftkings=[("John Doe", 4.5, -110, -110)])
    def match(*rows):
        return [x["match"] for x in pc.compare(ours, T, history(*rows), NAMES)[0]]
    assert match(("draftkings", "77", 4.5, 1.909, 1.909, -600)) == [True, True]
    assert match(("draftkings", "77", 4.5, 1.909, 1.909, -600), ("draftkings", "77", 4.5, 1.8, 2.0, -4)) == [True, True]
    assert match(("draftkings", "77", 4.5, 1.909, 1.909, -600), ("draftkings", "77", 4.5, 1.8, 2.0, -6)) == [False, False]
    assert match(("draftkings", "77", 4.5, 1.8, 2.0, -600), ("draftkings", "77", 4.5, 1.909, 1.909, 4)) == [True, True]
    assert match(("draftkings", "77", 4.5, 1.8, 2.0, -600), ("draftkings", "77", 4.5, 1.909, 1.909, 6)) == [False, False]
    assert match(("draftkings", "77", 4.5, 1.909, 1.909, -600, False)) == [False, False]


def test_what_cannot_be_compared_is_counted():
    ours = payload(draftkings=[("John Doe", 5.5, -110, -110), ("Nobody Known", 2.5, -110, -110)], kalshi=[("John Doe", 4.5, 100, 100)])
    every, crossed, left = pc.compare(ours, T, history(("draftkings", "77", 4.5, 1.909, 1.909, -600)), NAMES)
    assert not every and not crossed
    assert left["prices at a line the history lacks"] == 2 and left["players of ours not in the history"] == 1


# Pinnacle is even at 4.5, so FanDuel's 2.06 is worth 3%.
CROSSED = [("pinnacle", "77", 4.5, 1.95, 1.95, -600), ("fanduel", "77", 4.5, 2.06, 1.76, -600)]


def test_crossed_prices_are_looked_up_in_our_snapshot():
    def look(line, over):
        return pc.compare(payload(fanduel=[("John Doe", line, over, -132)]), T, history(*CROSSED), NAMES)[1]
    assert look(4.5, 106) == [{"book": "fanduel", "match": True, "why": "another price"}]
    assert [(x["match"], x["why"]) for x in look(4.5, -105)] == [(False, "another price")]
    assert [(x["match"], x["why"]) for x in look(5.5, 106)] == [(False, "no such line")]
    # A book missing from our snapshot isn't in both feeds; neither is a price that is gone five minutes later.
    assert pc.compare(payload(draftkings=[("John Doe", 4.5, 106, -132)]), T, history(*CROSSED), NAMES)[1] == []
    gone = history(*CROSSED, ("fanduel", "77", 4.5, 1.9, 1.9, 4))
    assert pc.compare(payload(fanduel=[("John Doe", 4.5, 106, -132)]), T, gone, NAMES)[1] == []


def test_crossed_prices_follow_ae_1():
    """The one-moment rule agrees with AE-1's own code at its last horizon."""
    from marketscope_research import props
    kickoff = T + pd.Timedelta(hours=1)
    p = props.Props(history(*CROSSED, ("draftkings", "77", 4.5, 2.04, 1.78, -600), ("draftkings", "78", 2.5, 2.4, 1.5, -600),
                            ("pinnacle", "78", 2.5, 1.95, 1.95, -600)).assign(at=lambda d: d["at"] + pd.Timedelta(minutes=590)))
    theirs = [(r["player_id"], r["side"], r["line"], r["book"]) for r in props.crossed(p, kickoff)[0]]
    ours = [(r["player_id"], r["side"], r["line"], r["book"]) for r in pc.crossed_at(p, T, set(props.RETAIL))]
    assert ours == theirs == [("77", "over", 4.5, "fanduel")]


@pytest.mark.parametrize("hits,n,said", [(29, 29, "undecided"), (24, 30, "usable"), (23, 30, "AE-1 is unusable")])
def test_verdict(hits, n, said):
    d = pd.DataFrame({"book": "fanduel", "match": [True] * hits + [False] * (n - hits), "why": "another price"})
    assert pc.verdict(d).startswith(said)
    assert "**Result:**" in pc.report(d[["book", "match"]], d, {"x": 1}, 30, "now", "abcdefgh")


def test_only_the_games_with_a_snapshot_are_downloaded(tmp_path, monkeypatch):
    m = pd.DataFrame({"fixture_id": ["a", "b"], "event_id": ["e1", "e2"], "kickoff": ["2026-12-25T18:00Z"] * 2})
    monkeypatch.setattr(store.store, "read_manifest", lambda _: m)
    monkeypatch.setattr(store, "directory", lambda: tmp_path)
    asked = []
    monkeypatch.setattr(store.addons, "fetch_groups", lambda client, fixture, groups, raw: (asked.append(fixture), ([], []))[1])
    store.build(None, T, only={"e2"})
    assert asked == ["b"]
    store.build(None, T, only=set())
    assert asked == ["b"]
