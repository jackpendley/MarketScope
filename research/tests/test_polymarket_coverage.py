"""MS-075 coverage runner: fees, margins, line shopping and the as-of lookup. Synthetic prices only."""

import pandas as pd
import pytest

from marketscope_research import run_polymarket_coverage as pc
from marketscope_research.lake import store
from marketscope_research.lake.parse import Entry


def test_fees_lower_the_price_a_taker_gets():
    # Polymarket at 50¢: fee 0.05 × 0.5 × 0.5 = 1.25¢ per share, so cost 51.25¢
    assert pc.net_decimal("polymarket", 2.0) == pytest.approx(1 / 0.5125)
    assert pc.net_decimal("kalshi", 2.0) == pytest.approx(1 / 0.5175)
    assert pc.net_decimal("prophetx", 2.0) == pytest.approx(1.98)
    assert pc.net_decimal("novig.us", 2.0) == pc.net_decimal("draftkings", 2.0) == 2.0


def test_two_way_margin_and_no_vig_probability():
    over, p = pc.two_way(1.8, 2.1)
    assert over == pytest.approx(1 / 1.8 + 1 / 2.1 - 1)
    assert p == pytest.approx((1 / 1.8) / (1 / 1.8 + 1 / 2.1))


def test_best_hold_takes_each_sides_best_price_after_fees():
    t = pd.Timestamp("2026-10-10", tz="UTC")
    px = {("novig.us", 141): (1.95, t), ("novig.us", 142): (1.90, t),
          ("polymarket", 141): (2.10, t), ("polymarket", 142): (1.80, t)}
    pm_home = pc.net_decimal("polymarket", 2.10)
    assert pc.best_hold(px, ("novig.us",)) == pytest.approx(1 / 1.95 + 1 / 1.90 - 1)
    assert pc.best_hold(px, ("novig.us", "polymarket")) == pytest.approx(1 / pm_home + 1 / 1.90 - 1)
    assert pc.best_hold(px, ("kalshi",)) is None
    assert pc._pm_best_sides(px, ("novig.us",)) == 0.5


def test_as_of_lookup_takes_the_last_entry_and_respects_suspensions(tmp_path):
    markets = pd.DataFrame({"market_id": [141, 141], "market_type": ["moneyline"] * 2, "handicap": [0.0, 0.0],
                            "outcome_id": [141, 142], "outcome_name": ["1", "2"]})
    store.write_markets(markets, tmp_path)
    es = [Entry("kalshi", 141, 141, "2026-10-11T10:00:00Z", 1.9, True, 100.0, 1),
          Entry("kalshi", 141, 141, "2026-10-11T15:30:00Z", 1.8, True, 100.0, 2),   # in effect at the 1 h probe (16:00)
          Entry("kalshi", 141, 142, "2026-10-11T10:00:00Z", 2.0, True, 50.0, 3),
          Entry("kalshi", 141, 142, "2026-10-11T15:00:00Z", 2.0, False, 0.0, 4)]   # suspended
    store.write_fixture("f", es, tmp_path)
    store.record_fixture({"fixture_id": "f", "event_id": None, "home": "H", "away": "A",
                          "kickoff": "2026-10-11T17:00:00Z", **store.fixture_facts("f", tmp_path),
                          "catalog_sha256": None}, tmp_path)
    con = store.connect(tmp_path)
    m = pd.DataFrame({"fixture_id": ["f"], "kickoff": [pd.Timestamp("2026-10-11T17:00:00Z")]})
    got = pc.load(con, m)
    got = got[got["book"] == "kalshi"].dropna(subset=["price"]).set_index(["h", "outcome_id"])
    assert got.loc[(1, 141), "price"] == 1.8 and got.loc[(6, 141), "price"] == 1.9
    assert not got.loc[(1, 142), "active"] and got.loc[(6, 142), "active"]
    assert (48, 141) not in got.index  # before any entry: no price


def test_stale_cases_need_a_move_an_unchanged_price_and_count_value_after_the_fee():
    t0 = pd.Timestamp("2026-10-11T10:00:00Z")
    pin = pd.Series([0.50, 0.515, 0.53], index=[t0, t0 + pd.Timedelta(minutes=10), t0 + pd.Timedelta(minutes=20)])
    pm = pd.DataFrame({"outcome_id": [141, 141], "created_at": [t0 - pd.Timedelta(hours=1),
                                                                  t0 + pd.Timedelta(minutes=20, seconds=30)],
                       "price": [1.98, 1.85], "active": [True, True], "limit": [500.0, 500.0]})
    c = pc.stale_cases(pin, pm)
    # first move (+1.5 points): home price unchanged for 60 s -> a case at the 0.5 and 1.0 thresholds;
    # second move: the price changes 30 s later -> not stale
    assert sorted(c["thr"]) == [0.005, 0.01]
    assert c["value_now"].iloc[0] == pytest.approx(0.515 * pc.net_decimal("polymarket", 1.98) - 1)
