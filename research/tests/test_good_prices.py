"""MS-116 on synthetic prices (Addendum AK)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import market_ml as ml
from marketscope_research import openers_totals as ot
from marketscope_research import quant
from marketscope_research import run_good_prices as runner

KICK = pd.Timestamp("2023-10-15T17:00Z")
T0 = KICK - pd.Timedelta(hours=30)
Q = pd.Timedelta(minutes=15)


@pytest.fixture(scope="module")
def history():
    rng = np.random.default_rng(0)
    line = rng.choice(np.arange(-10, 10.5, 0.5), 4000)
    total = rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)),
                         "points": np.round(total + rng.normal(0, 13, 4000))})


@pytest.fixture(scope="module")
def conv(history):
    return gp.Converter(history)


def quote(at, book, point, d1, d2, market="spreads", updated=None, game="g"):
    one, two = gp.FIRST_SIDE[market]
    base = {"game_id": game, "event_id": "e", "at": at, "commence": KICK, "book": book, "market": market, "player": None,
            "updated": updated or at}
    away = -point if market in ("spreads", "alternate_spreads") else point
    return [{**base, "side": one, "point": point, "price": d1}, {**base, "side": two, "point": away, "price": d2}]


def table(*rows):
    return pd.DataFrame([x for r in rows for x in r])


def run(d, conv, **kw):
    q = gp.quotes(d)
    r = gp.with_pinnacle(q, conv)
    return q, r, *gp.positions(r, **kw)


def test_shin_closed_form_matches_the_shared_core():
    for a, b in ((1.91, 1.95), (1.5, 2.7), (1.2, 4.8)):
        assert gp.fair(a, b) == pytest.approx(quant.devig([1 / a, 1 / b], "shin")[0], abs=1e-9)
    assert np.isnan(gp.fair(2.1, 2.1))


@pytest.mark.parametrize("home_line", [-7.0, -3.0, 0.0, 3.0, 6.5])
def test_conversion_matches_the_scalar_versions(conv, home_line):
    for target in (home_line - 1, home_line, home_line + 0.5):
        win, push = conv.side1("spreads", np.array([home_line]), np.array([0.53]), np.array([target]))
        w, pu, _ = ml.side_probabilities(conv.tables["spreads"][ml.bucket_of(home_line)], home_line, 0.53, "home", target)
        assert (win[0], push[0]) == pytest.approx((w, pu))
    win, push = conv.side1("totals", np.array([44.5]), np.array([0.49]), np.array([45.0]))
    w, pu, _ = ot.total_side_probabilities(conv.tables["totals"][ot.total_bucket(44.5)], 44.5, 0.49, "over", 45.0)
    assert (win[0], push[0]) == pytest.approx((w, pu))


def test_a_good_price_must_still_stand_at_the_next_snapshot(conv):
    pin = [quote(T0 + i * Q, "pinnacle", -3.5, 1.95, 1.95) for i in range(4)]
    ok = [2.05, 1.80]
    seen_once = [quote(T0, "draftkings", -3.5, 1.9, 1.9), quote(T0 + Q, "draftkings", -3.5, *ok), quote(T0 + 2 * Q, "draftkings", -3.5, 1.9, 1.9)]
    assert run(table(*pin, *seen_once), conv)[2].empty
    p = run(table(*pin, *seen_once[:2], quote(T0 + 2 * Q, "draftkings", -3.5, *ok)), conv)[2]
    assert len(p) == 1 and p["at"][0] == T0 + 2 * Q and p["side1"][0] and p["value"][0] == pytest.approx(0.025)
    # A gap in the snapshots is not a price that stood.
    gap = table(pin[0], quote(T0, "draftkings", -3.5, *ok), *[quote(T0 + 3 * Q, "pinnacle", -3.5, 1.95, 1.95)],
                quote(T0 + 3 * Q, "draftkings", -3.5, *ok))
    assert run(gap, conv)[2].empty


def test_each_rule_removes_a_price(conv):
    def one(book="fanduel", d=(2.05, 1.8), shift=pd.Timedelta(0), old=pd.Timedelta(0), point=-3.5):
        rows = []
        for i in range(2):
            t = T0 + shift + i * Q
            rows += [quote(t, "pinnacle", -3.5, 1.95, 1.95), quote(t, book, point, *d, updated=t - old)]
        return run(table(*rows), conv)

    assert len(one()[2]) == 1
    assert one(book="circasports")[2].empty                       # a reference book
    assert one(old=pd.Timedelta(minutes=30))[2].empty             # a stale quote
    assert one(shift=pd.Timedelta(hours=29.5))[2].empty           # under an hour to go
    assert one(point=-7.5, d=(1.9, 1.9))[2].empty                 # too far from Pinnacle's line
    p, errors = one(d=(2.6, 1.5))[2:]
    assert p.empty and errors == 2                                # over 10%: an error


def test_the_best_book_wins_and_a_side_counts_once(conv):
    rows = []
    for i in range(4):
        t = T0 + i * Q
        rows += [quote(t, "pinnacle", -3.5, 1.95, 1.95), quote(t, "draftkings", -3.5, 2.04, 1.8), quote(t, "betmgm", -3.5, 2.08, 1.78)]
    p = run(table(*rows), conv)[2]
    assert p["book"].tolist() == ["betmgm"] and p["at"][0] == T0 + Q


def test_gap_is_positive_when_the_number_is_better(conv):
    r = run(table(quote(T0, "pinnacle", -3.0, 1.95, 1.95), quote(T0, "draftkings", -2.5, 1.9, 1.9),
                  quote(T0, "pinnacle", 44.0, 1.95, 1.95, "totals"), quote(T0, "draftkings", 45.0, 1.9, 1.9, "totals")), conv)[1]
    gap = r.set_index(["market", "side1"])["gap"]
    assert gap["spreads", True] == 0.5 and gap["spreads", False] == -0.5  # home gives fewer points
    assert gap["totals", True] == -1 and gap["totals", False] == 1       # the under gets the higher total


def test_settling_uses_pinnacle_only_and_the_exact_line(conv):
    rows = []
    for i in range(2):
        rows += [quote(T0 + i * Q, "pinnacle", -3.5, 1.95, 1.95), quote(T0 + i * Q, "draftkings", -3.5, 2.05, 1.8)]
    close = KICK - pd.Timedelta(minutes=1)
    rows += [quote(close, "pinnacle", -4.5, 1.95, 1.95), quote(KICK + Q, "pinnacle", 3.5, 1.95, 1.95)]
    q, r, p, _ = run(table(*rows), conv)
    alt = gp.quotes(table([{**x, "market": "alternate_spreads"} for x in quote(KICK - Q, "pinnacle", -3.5, 1.80, 2.12)],
                          [{**x, "market": "alternate_spreads"} for x in quote(KICK - Q, "draftkings", -3.5, 1.2, 4.0)]))
    s = gp.settle(p, q, alt, pd.Series({"g": KICK}), conv)
    assert s["point_close"][0] == -4.5 and s["converted"][0] > s["value"][0]
    assert s["exact"][0] == pytest.approx(gp.fair(1.80, 2.12) * 2.05 - 1)
    none = gp.settle(p, q[q["at"] < T0 + 2 * Q], alt.iloc[:0], pd.Series({"g": KICK}), conv)
    assert none[["converted", "exact"]].isna().all().all()  # a day-old quote is not a close


def test_results_push_and_side():
    p = pd.DataFrame({"game_id": "g", "market": ["spreads", "spreads", "totals", "h2h"], "side1": [True, False, False, False],
                      "point": [-3.0, -2.5, 44.0, 0.0], "decimal": 2.0})
    s = pd.DataFrame({"margin": [3.0], "points": [40.0]}, index=["g"])
    assert gp.result(p, s).tolist() == [0.0, -1.0, 1.0, -1.0]


def test_features_never_read_the_future(conv):
    rng = np.random.default_rng(1)
    rows = []
    for i in range(40):
        t = T0 + i * Q
        line = -3.5 + rng.choice([0, 0, 0.5])
        rows += [quote(t, "pinnacle", line, 1.95, 1.95), quote(t, "circasports", -3.5, 1.93, 1.93),
                 quote(t, "draftkings", -3.5, 2.05 if i > 20 else 1.9, 1.8), quote(t, "fanduel", -3.5, 1.9, 1.9)]
    d = table(*rows)
    q, r, p, _ = run(d, conv)
    full = gp.features(p, r, q)
    cut = p["at"].max()
    q2, r2, p2, _ = run(d[d["at"] <= cut], conv)
    pd.testing.assert_frame_equal(p, p2)
    pd.testing.assert_frame_equal(full, gp.features(p2, r2, q2))
    # The price became 2.05 at snapshot 21, a while before Pinnacle's number made it good.
    assert full["stood"][0] == pytest.approx((p["at"][0] - (T0 + 21 * Q)) / pd.Timedelta(hours=1))


def test_how_long_a_price_has_stood_restarts_when_it_changes(conv):
    rows = []
    for i in range(12):
        t = T0 + i * Q
        rows += [quote(t, "pinnacle", -3.5, 1.95, 1.95), quote(t, "draftkings", -3.5, 2.05 if i >= 10 else 1.9, 1.8)]
    q, r, p, _ = run(table(*rows), conv)
    f = gp.features(p, r, q)
    assert f["stood"][0] == pytest.approx(0.25) and f["pin_1h"][0] == 0 and np.isnan(f["pin_6h"][0])


def world(rng, n, edge):
    """`n` positions whose value at the close is `edge` on average, higher when the gap is larger."""
    x = pd.DataFrame(rng.normal(size=(n, len(gp.FEATURES))), columns=gp.FEATURES)
    x["book_code"] = rng.integers(0, 9, n)
    y = pd.Series(edge + 0.03 * x["gap"] + rng.normal(0, 0.06, n))
    return x, y


def test_the_model_finds_a_planted_pattern_and_not_an_absent_one():
    rng = np.random.default_rng(3)
    x, y = world(rng, 1500, 0.0)
    season = pd.Series(np.repeat([2020, 2021, 2022], 500))
    m, _ = gp.fit(x, y, season)
    x2, y2 = world(rng, 800, 0.0)
    d = pd.DataFrame({"game_id": np.arange(800) // 2, "exact": y2, "kept": m.predict(x2) >= 0.01})
    assert gp.kept_minus_all(d, "exact").low > 0
    d["exact"] = rng.normal(0, 0.06, 800)
    got = gp.kept_minus_all(d, "exact")
    assert got.low < 0 < got.high


# --- the runner, end to end on a synthetic season -------------------------------------------------------------------

def season_of_prices(rng, season, games, edge):
    """Retail matches Pinnacle except for one stretch a game, when it is late to a move that Pinnacle keeps (`edge`) or undoes."""
    rows, sched = [], []
    for g in range(games):
        kick = pd.Timestamp(f"{season}-10-01T17:00Z") + pd.Timedelta(days=7 * (g // 16), hours=g % 3)
        gid = f"{season}_{g:03d}"
        sched.append((gid, season, g // 16 + 1, kick))
        p0 = 1 / 1.95
        for i in range(24):
            at = kick - pd.Timedelta(minutes=15 * (24 - i))
            moved = 8 <= i < 12 or (edge and i >= 8)
            q1 = p0 + (0.03 if moved else 0) + rng.normal(0, 0.002)
            pin = (1 / q1, 1 / (2 * p0 - q1))
            late = 8 <= i < 12
            soft = (1.92, 1.92) if late or i < 8 else (1 / (q1 + 0.008), 1 / (2 * p0 - q1 + 0.008))
            for x in quote(at, "pinnacle", -3.5, *pin, game=gid) + quote(at, "draftkings", -3.5, *soft, game=gid):
                rows.append({**x, "commence": kick})
    return pd.DataFrame(rows), pd.DataFrame(sched, columns=["game_id", "season", "week", "kickoff"])


@pytest.mark.parametrize("edge", [True, False])
def test_the_runner_finds_a_planted_edge_and_only_that(monkeypatch, tmp_path, history, edge):
    from marketscope_research import run_good_prices as run_

    rng = np.random.default_rng(5)
    d, sched = season_of_prices(rng, 2023, 120, edge)
    past = history.assign(game_id=[f"old{i}" for i in range(len(history))], season=2010, week=1, kickoff=KICK - pd.Timedelta(days=4000))
    games = pd.concat([past, sched.assign(home_line=-3.5, total=44.0, margin=3.0, points=40.0)], ignore_index=True)
    monkeypatch.setattr(run_.api, "load", lambda pull, seasons, columns=None: d if pull == "main" else d.iloc[:0])
    monkeypatch.setattr(run_, "ProcessPoolExecutor", Inline)
    got, errors = run_.study_season(2023, games)
    p = got[0.01]
    exact = run_.interval(p, "exact")
    assert len(p) >= 100 and errors == 0 and p["exact"].notna().all()
    assert (exact.low > 0) is edge
    assert len(run_.breakdown(p.assign(result=0.0)).splitlines()) > 8


class Inline:
    def __init__(self, workers):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def map(self, f, jobs):
        return map(f, jobs)


def test_the_runner_cannot_read_2025():
    from marketscope_research import run_good_prices as run_

    with pytest.raises(run_.api.HistoryError, match="sealed"):
        run_.load_games(None, 2003, 2025)


def test_paid_history_is_compared_with_our_own_snapshots():
    at = pd.Timestamp("2026-10-20T12:03Z")
    own = pd.DataFrame([{"game_id": "g", "book": "draftkings", "market": "spreads", "side": s, "point": p, "decimal": 1.9091, "at": at}
                        for s, p in (("HOME", -3.0), ("AWAY", 3.0))])
    paid = own.assign(price=[1.91, 1.91], point=[-3.0, 3.5], at=at - pd.Timedelta(minutes=3)).drop(columns="decimal")
    assert runner.own_agreement(own, paid) == {"quotes": 2, "same_line": 0.5, "same_line_and_price": 0.5}
    late = paid.assign(at=at - pd.Timedelta(minutes=30))
    assert runner.own_agreement(own, late)["quotes"] == 0


def test_a_gap_to_the_free_feed_needs_an_explanation():
    assert runner.explained(0.91, None)
    assert not runner.explained(0.85, None)
    assert not runner.explained(0.85, {"same_line_and_price": 0.94})
    assert runner.explained(0.85, {"same_line_and_price": 0.993})


def test_another_book_can_be_the_fair_price(conv):
    d = table(quote(T0, "circasports", -3.0, 1.95, 1.95), quote(T0, "pinnacle", -3.0, 1.80, 2.10), quote(T0, "draftkings", -3.0, 2.05, 1.80))
    q = gp.quotes(d)
    circa, pin = (gp.with_pinnacle(q, conv, r).set_index("side1")["value"][True] for r in ("circasports", "pinnacle"))
    assert circa > 0 > pin - 0.2 and circa < pin


def test_a_book_without_prices_shows_an_empty_row():
    assert runner.row("Circa", pd.DataFrame()) == ["Circa", 0, 0, "–", "–", "–"]
