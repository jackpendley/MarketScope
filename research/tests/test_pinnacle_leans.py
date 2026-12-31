"""MS-175 on synthetic prices (Addendum BN)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import pinnacle_leans as pl
from marketscope_research import run_pinnacle_leans as run

KICK = pd.Timestamp("2023-10-15T20:25Z")  # 4:25 pm Eastern
NOON = pd.Timestamp("2023-10-15T16:00Z")
FAIR, DEAR, CHEAP = (1.95, 1.95), (1.87, 2.03), (2.03, 1.87)  # side 1 even, more likely, less likely


@pytest.fixture(scope="module")
def conv():
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 4000), rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return gp.Converter(pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)),
                                      "points": np.round(total + rng.normal(0, 13, 4000))}))


def rows(*quotes, market="spreads", game="g", kick=KICK):
    """(hours before noon, book, home line, (side 1 price, side 2 price))"""
    return pd.DataFrame([{"game_id": game, "at": NOON - pd.Timedelta(hours=h), "commence": kick, "book": b, "market": market, "point": float(x), "d1": d[0], "d2": d[1],
                          "updated": NOON - pd.Timedelta(hours=h)} for h, b, x, d in quotes])


def ask(kick=KICK, game="g"):
    return pl.read_times(pd.Series({game: kick}))["ask"]


def looks(q, conv):
    a = ask()
    return pl.leans(pl.known_by(pl.fair_quotes(q), a), a, conv)


def test_games_are_read_at_noon_eastern_or_two_hours_before_an_early_kickoff():
    k = pd.Series(pd.to_datetime(["2023-10-15T17:00Z", "2023-11-26T18:00Z", "2023-10-08T13:30Z", "2023-10-17T00:15Z", "2023-11-23T17:30Z", "2023-10-15T16:00Z"], utc=True), list("abcdef"))
    t = pl.read_times(k)
    assert t["ask"].tolist() == list(pd.to_datetime(["2023-10-15T16:00Z", "2023-11-26T17:00Z", "2023-10-08T11:30Z", "2023-10-16T16:00Z", "2023-11-23T17:00Z", "2023-10-15T14:00Z"], utc=True))
    assert t["early"].tolist() == [False, False, True, False, False, True]


def test_a_line_move_and_a_price_move_are_the_same_kind_of_move(conv):
    line = looks(rows((90, "pinnacle", -3.0, FAIR), (0, "pinnacle", -3.5, FAIR)), conv).iloc[0]
    price = looks(rows((90, "pinnacle", -3.0, FAIR), (0, "pinnacle", -3.0, DEAR)), conv).iloc[0]
    assert line["move"] > 0.005 and price["move"] == pytest.approx(float(gp.fair(*DEAR)) - 0.5)  # both toward the home team
    away = looks(rows((90, "pinnacle", 3.0, FAIR), (0, "pinnacle", 3.5, FAIR)), conv).iloc[0]
    over = looks(rows((90, "pinnacle", 44.5, FAIR), (0, "pinnacle", 45.5, FAIR), market="totals"), conv).iloc[0]
    assert away["move"] < 0 < over["move"]


def test_no_move_is_no_lean(conv):
    x = looks(rows((90, "pinnacle", -3.0, FAIR), (50, "pinnacle", -3.0, DEAR), (0, "pinnacle", -3.0, FAIR)), conv).iloc[0]
    assert x["move"] == 0 and not x["steady"]


def test_steady_means_the_side_never_flipped(conv):
    def steady(*path):
        return bool(looks(rows(*[(90 - 30 * i, "pinnacle", -3.0, d) for i, d in enumerate(path)]), conv).iloc[0]["steady"])
    slightly = (1.92, 1.98)
    assert steady(FAIR, DEAR, DEAR, DEAR) and steady(FAIR, DEAR, slightly, slightly)  # a partial pullback
    assert steady(FAIR, DEAR, FAIR, slightly)                                         # back to the first price, not past it
    assert not steady(FAIR, CHEAP, DEAR, DEAR) and not steady(FAIR, DEAR, CHEAP, slightly)


def test_the_noon_look_must_be_recent(conv):
    assert looks(rows((90, "pinnacle", -3.0, FAIR), (0.5, "pinnacle", -3.0, DEAR)), conv).empty
    q = rows((90, "pinnacle", -3.0, FAIR), (0.1, "pinnacle", -3.0, DEAR))
    assert len(looks(q, conv)) == 1
    q["updated"] -= pd.Timedelta(minutes=30)
    assert looks(q, conv).empty


def full(*extra):
    return rows((90, "pinnacle", -3.0, FAIR), (0, "pinnacle", -3.0, DEAR), *extra)


def test_the_best_of_the_five_books_on_the_leaned_side(conv):
    q = full((0, "draftkings", -3.0, (1.90, 1.90)), (0, "fanduel", -2.5, (1.90, 1.90)), (0, "betrivers", -2.5, (2.0, 1.8)), (0, "betmgm", -3.0, (2.6, 1.5)))
    s, look, errors = pl.sides(q, ask(), conv)
    lean = s[s["leaned"]].iloc[0]
    assert errors == 1 and look["steady"][0]          # BetMGM's price is too good to be real, BetRivers isn't Jack's
    assert (lean["book"], lean["point"], lean["side1"], lean["gap"]) == ("fanduel", -2.5, True, 0.5)
    other = s[~s["leaned"]].iloc[0]
    assert other["book"] == "draftkings" and not other["side1"]


def test_a_tie_goes_to_the_first_name_and_a_stale_book_is_passed_over(conv):
    q = full((0, "fanduel", -3.0, (1.9, 1.9)), (0, "draftkings", -3.0, (1.9, 1.9)), (0, "betmgm", -3.0, (1.95, 1.9)))
    q.loc[q["book"] == "betmgm", "updated"] -= pd.Timedelta(minutes=21)
    s, *_ = pl.sides(q, ask(), conv)
    assert s["book"].tolist() == ["draftkings", "draftkings"]


def test_followers_moved_the_same_way_since_their_own_first_price(conv):
    q = full((80, "draftkings", -3.0, FAIR), (0, "draftkings", -3.5, FAIR), (40, "fanduel", -3.0, FAIR), (0, "fanduel", -3.0, FAIR), (90, "betmgm", -3.0, FAIR),
             (0, "betmgm", -3.0, CHEAP), (90, "espnbet", -3.0, FAIR), (0, "espnbet", -3.0, DEAR), (90, "betonlineag", -3.0, FAIR), (0, "betonlineag", -3.0, DEAR),
             (90, "betrivers", -3.0, FAIR), (5, "betrivers", -3.0, DEAR))
    s, *_ = pl.sides(q, ask(), conv)
    assert s["followed"].unique().tolist() == [2]  # DraftKings and ESPN BET; BetOnline isn't a retail book, BetRivers has no price at the look


def many(seed=1, games=30):
    rng, out = np.random.default_rng(seed), []
    for i in range(games):
        for market, base in (("spreads", -3.0), ("totals", 44.5), ("h2h", 0.0)):
            for book in ("pinnacle", "draftkings", "fanduel", "betrivers"):
                line = base + (0 if market == "h2h" else 0.5) * np.cumsum(rng.integers(-1, 2, 14))
                for h, x in zip([100, 80, 60, 50, 40, 30, 20, 10, 5, 2, 1, 0, -2, -4], line):
                    p = rng.uniform(0.47, 0.53)
                    out.append((f"g{i}", market, h, book, x, (0.96 / p, 0.96 / (1 - p))))
    return pd.concat([rows((h, b, x, d), market=m, game=g) for g, m, h, b, x, d in out], ignore_index=True)


def test_nothing_after_the_noon_look_is_read(conv):
    q = many()
    a = pl.read_times(pd.Series(KICK, index=q["game_id"].unique()))["ask"]
    before, *_ = pl.sides(q, a, conv)
    later = q["at"] > NOON
    changed = q.assign(d1=np.where(later, 1.5, q["d1"]), d2=np.where(later, 2.9, q["d2"]), point=np.where(later, q["point"] + 2, q["point"]))
    pd.testing.assert_frame_equal(before, pl.sides(changed, a, conv)[0])
    pd.testing.assert_frame_equal(before, pl.sides(q[~later], a, conv)[0])
    assert before["leaned"].sum() > 60 and before["steady"].any() and not before[before["leaned"]]["steady"].all()


def test_dealing_the_leans_out_removes_their_value():
    rng, n = np.random.default_rng(3), 600
    up, close = rng.random(n) < 0.5, rng.normal(0, 0.03, n)
    d = pd.concat([pd.DataFrame({"season": 2023, "market": "totals", "game_id": range(n), "side1": side, "steady": True, "leaned": up == side,
                                 "converted": -0.03 + np.where(up == side, 0.02, -0.02) + (close if side else -close)}) for side in (True, False)])
    true, mean, low, high, bets = pl.dealt(d, "converted")
    assert bets == n and true == pytest.approx(-0.01, abs=0.004) and mean == pytest.approx(-0.03, abs=0.004) and low < -0.03 < high < true


def test_the_claim_needs_the_whole_interval_above_zero():
    def s(mean):
        noise = np.tile([-0.01, 0.01], 30)
        return pd.DataFrame({"game_id": [f"g{i}" for i in range(60)], "leaned": True, "steady": True, "converted": mean + noise})
    assert run.verdict(s(0.01))["passes"] and not run.verdict(s(0.001))["passes"] and not run.verdict(s(-0.01))["passes"]
    x = s(0.01).assign(steady=False)
    assert run.verdict(pd.concat([s(-0.01), x]))["bets"] == 60  # unsteady leans are never part of the claim


def test_it_refuses_a_second_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "RECORD", tmp_path / "done.json")
    run.RECORD.write_text("{}")
    monkeypatch.setattr("sys.argv", ["x", "--out", str(tmp_path / "r.md")])
    with pytest.raises(SystemExit):
        run.main()
    assert "already been run once" in capsys.readouterr().err


def test_only_opened_seasons_are_read():
    assert max(run.SEASONS) < 2025


def test_the_report_says_what_was_tested_and_shows_no_price(conv):
    q = many()
    ids = q["game_id"].unique()
    kickoff = pd.Series(KICK, index=ids)
    s, look, errors = pl.sides(q, pl.read_times(kickoff)["ask"], conv)
    s = gp.settle(s, q[q["book"] == "pinnacle"], q.iloc[:0], kickoff, conv).assign(season=2023, early=False)
    s["result"] = gp.result(s, pd.DataFrame({"margin": 3.0, "points": 47.0}, index=ids))
    look["season"] = 2023
    out = run.report(s, look, run.verdict(s), {"games": 30, "usable": 30, "early": 0, "errors": errors, "unpriced": 0}, "abcdefg", "now")
    assert "BN-1" in out and "Circa agreeing:** not tested" in out and "nan" not in out
    assert out.count("| ") > 40
