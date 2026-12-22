import pandas as pd
import pytest

from marketscope_research import props
from marketscope_research.lake import props as store

K = pd.Timestamp("2026-10-11T17:00:00Z")
CATALOG = [{"marketId": 1, "sportId": 14, "period": "result", "marketType": "playertotals-receptions",
            "handicap": 4.5, "outcomes": [{"outcomeId": 11, "outcomeName": "Over"}, {"outcomeId": 12, "outcomeName": "Under"}]},
           {"marketId": 2, "sportId": 14, "period": "result", "marketType": "players-td", "handicap": 0,
            "outcomes": [{"outcomeId": 21, "outcomeName": "Yes"}]}]


def e(at, price, active=True):
    return {"createdAt": at, "price": price, "active": active}


def test_rows_keep_changes_from_a_day_out_and_the_state_before():
    entries = [e("2026-10-08T00:00:00Z", 1.8), e("2026-10-09T00:00:00Z", 1.9), e("2026-10-11T10:00:00Z", 1.9),
               e("2026-10-11T12:00:00Z", 2.0), e("2026-10-11T17:00:00Z", 5.0)]
    r = {"bookmakers": {"pinnacle": {"markets": {
        "1": {"outcomes": {"11": {"players": {"77": entries, "0": entries}}}},
        "2": {"outcomes": {"21": {"players": {"77": entries}}}}}}}}
    got = store.rows(r, store.outcomes(CATALOG), K)
    assert [(x[0], x[1], x[2], x[3], x[4], x[6]) for x in got] == [
        ("pinnacle", "77", "receptions", 4.5, "over", 1.9), ("pinnacle", "77", "receptions", 4.5, "over", 2.0)]
    entries[1]["createdAt"] = "2026-10-01T00:00:00Z"
    with pytest.raises(ValueError, match="out of time order"):
        store.rows(r, store.outcomes(CATALOG), K)


def q(book, line, over, under, hours=30.0, active=True, player="77"):
    at = K - pd.Timedelta(hours=hours)
    return [(book, player, "receptions", line, "over", at, over, active),
            (book, player, "receptions", line, "under", at, under, active)]


def make(*groups):
    return props.Props(pd.DataFrame([r for g in groups for r in g], columns=store.COLUMNS))


def test_crossed_takes_the_best_price_once_and_scores_it_at_the_close():
    p = make(q("pinnacle", 4.5, 1.91, 1.91), q("pinnacle", 4.5, 1.80, 2.04, hours=0.5),
             q("draftkings", 4.5, 2.06, 1.75), q("fanduel", 4.5, 2.08, 1.74))
    [r], errors = props.crossed(p, K)
    assert (r["book"], r["side"], r["h"], errors) == ("fanduel", "over", 24, 0)
    assert r["value_d"] == pytest.approx(0.04)
    assert r["value"] == pytest.approx(props.p_over(1.80, 2.04) * 2.08 - 1)
    assert (r["stood"], r["stands"]) == pytest.approx((6, 24))
    assert r["moved"] and r["retail_books"] == 1
    assert r["retail"] == pytest.approx(props.p_over(2.06, 1.75) * 2.08 - 1)


@pytest.mark.parametrize("retail", [
    q("fanduel", 4.5, 2.30, 1.70),               # over 10%: an error
    q("fanduel", 4.5, 2.08, 2.08),               # the book's own margin is negative
    q("fanduel", 4.5, 2.08, 1.74, active=False),
    q("fanduel", 5.5, 2.08, 1.74),               # no sharp price at this line
])
def test_crossed_leaves_out_prices_that_do_not_count(retail):
    assert props.crossed(make(q("pinnacle", 4.5, 1.91, 1.91), retail), K)[0] == []


def test_a_price_must_stand_five_minutes_and_a_line_gone_at_the_close_has_no_value():
    moved = q("fanduel", 4.5, 2.08, 1.74), q("fanduel", 4.5, 1.9, 1.9, hours=23.95)
    assert props.crossed(make(q("pinnacle", 4.5, 1.91, 1.91), *moved), K)[0] == []
    gone = make(q("pinnacle", 4.5, 1.91, 1.91), q("pinnacle", 4.5, 1.91, 1.91, 0.2, active=False), q("fanduel", 4.5, 2.08, 1.74))
    assert props.crossed(gone, K)[0][0]["value"] is None


def test_unders_use_the_line_most_books_share():
    p = make(q("draftkings", 4.5, 1.9, 1.88), q("fanduel", 4.5, 1.87, 1.92), q("betmgm", 4.5, 1.85, 1.95),
             q("caesars", 5.5, 1.9, 1.9), q("betmgm", 3.5, 1.4, 2.8))
    [r] = props.unders(p, K)
    assert (r["line"], r["books"], r["under"], r["under_book"], r["over"]) == (4.5, 3, 1.95, "betmgm", 1.9)
    assert props.unders(make(q("draftkings", 4.5, 1.9, 1.88), q("fanduel", 4.5, 1.87, 1.92)), K) == []


def test_grading_matches_names_and_gives_zero_only_with_snaps():
    assert props.name_key("Robinson, Brian") == props.name_key("Brian Robinson Jr.") == "brian robinson"
    assert props.name_key("Smith-Njigba, Jaxon") == "jaxon smith njigba"
    stats = pd.DataFrame([{"game_id": "g", "player_id": i, "player_display_name": n, "receptions": 5, "receiving_yards": None,
                           "rushing_yards": 0, "passing_yards": 0} for i, n in (("1", "A. Bee"), ("2", "Sam Two"), ("3", "Sam Two"))])
    snaps = pd.DataFrame([{"game_id": "g", "player_name": "Cee Dee", "snaps": 12}, {"game_id": "g", "player_name": "Out Man", "snaps": 0}])
    r = props.results(stats, snaps)
    assert r[("g", "a bee")] == {"receptions": 5, "receiving_yards": 0, "rushing_yards": 0, "passing_yards": 0}
    assert r[("g", "cee dee")]["receptions"] == 0
    assert set(r) == {("g", "a bee"), ("g", "cee dee")}
    assert props.profit("under", 4.5, 1.9, 4) == pytest.approx(0.9)
    assert props.profit("over", 4.5, 1.9, 4) == -1


def test_verdict_needs_enough_positions_a_scored_close_and_an_interval_above_zero():
    from marketscope_research.evaluation import Boot
    from marketscope_research.run_props import verdict
    b = Boot(**{**{f: 0 for f in Boot.__dataclass_fields__}, "value": 0.02, "low": 0.01, "high": 0.03, "n": 50})
    assert verdict("discovery", b, 34) == "**passes discovery**"
    assert verdict("discovery", b, 34, unscored=0.41).startswith("inconclusive")
    assert verdict("discovery", b, 60).startswith("inconclusive")
