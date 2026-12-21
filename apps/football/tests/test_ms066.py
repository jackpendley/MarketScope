"""MS-066 helpers on synthetic data: point-in-time shrunk multipliers, the contract market prior, team
exponential averages and the expected-player term."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import ms066

T0 = pd.Timestamp("2025-09-07 17:00", tz="UTC")


def at(days):
    return T0 + pd.Timedelta(days=days)


def test_rolling_multiplier_is_point_in_time_shrunk_and_standardized_by_last_season():
    # Last season (2024): four qualified players with rates 0.1, 0.2, 0.3, 0.4 (mean 0.25, sd ~0.129).
    rows = [(p, at(-200), 2024, r * 500, 500.0) for p, r in (("a", .1), ("b", .2), ("c", .3), ("d", .4))]
    # This season, "a" has a big game after the queried kickoff: it must not count.
    rows.append(("a", at(10), 2025, 400.0, 400.0))
    ev = pd.DataFrame(rows, columns=["player", "kickoff", "season", "num", "exp"])
    qual = pd.DataFrame({"player": list("abcd"), "season": 2024, "snaps": 1000})
    q = pd.DataFrame({"player": ["a", "d", "new"], "kickoff": [at(5), at(5), at(5)], "season": 2025})
    m = ms066.rolling_multiplier(ev, q, k=300.0, sign=1.0, qualify=qual)
    mu, sd = 0.25, np.std([.1, .2, .3, .4], ddof=1)
    a = (50 + 300 * mu) / (500 + 300)
    assert m[0] == pytest.approx(1 + (a - mu) / sd / 2)
    assert m[1] > 1 > m[0]
    assert m[2] == pytest.approx(1.0)  # no history: shrunk to the mean
    # A season with no previous season's constants gives 1.
    assert ms066.rolling_multiplier(ev, q.assign(season=2024), 300.0, 1.0, qual).tolist() == [1.0, 1.0, 1.0]


def test_contract_prior_uses_the_contract_in_force_and_a_floor_for_none(monkeypatch):
    rng = np.random.default_rng(0)
    players = [f"p{i}" for i in range(12)]
    apy = dict(zip(players, np.exp(rng.normal(-4, 0.5, 12))))
    c = pd.DataFrame([(p, "T", 2023, 3, apy[p], 2015) for p in players]
                     + [("star", "T", 2025, 4, 0.10, 2015),  # signed this season, not a rookie: not in force yet
                        ("star", "T", 2022, 4, 0.05, 2015)],  # 2022-25: in force
                     columns=["gsis_id", "position", "year_signed", "years", "apy_cap_pct", "draft_year"])
    monkeypatch.setattr(ms066, "contracts", lambda: c)
    snaps = pd.DataFrame({"player": players, "season": 2024, "group": "ol", "snaps": 900})
    q = pd.DataFrame({"player": ["star", "nobody"], "season": 2025, "group": "ol", "kickoff": at(0)})
    m = ms066.contract_multiplier(q, snaps)
    vals = np.log([apy[p] for p in players])
    assert m[0] == pytest.approx(min(max(1 + (np.log(0.05) - vals.mean()) / vals.std() / 2, 0.25), 2.0))
    assert m[1] == pytest.approx(min(max(1 + (np.percentile(vals, 10) - vals.mean()) / vals.std() / 2, 0.25), 2.0))


def test_team_exponential_average_uses_only_earlier_games():
    v = pd.DataFrame({"game_id": ["g1", "g2", "g3"], "team": "KC", "kickoff": [at(0), at(7), at(14)], "v": [1.0, 3.0, 5.0]})
    out = ms066.ew_team(v, half_life=1.0)
    assert np.isnan(out[("g1", "KC")])
    assert out[("g2", "KC")] == pytest.approx(1.0)
    assert out[("g3", "KC")] == pytest.approx((0.5 * 1 + 3) / (0.5 + 1))


def test_expected_player_term_is_relative_to_the_last_three_games_players():
    ev = pd.DataFrame({"player": ["new", "old"], "kickoff": [at(-30), at(-30)], "num": [60.0, 0.0], "exp": [100.0, 100.0]})
    st = pd.DataFrame({"game_id": ["g1", "g2"], "team": "KC", "kickoff": [at(0), at(7)],
                       "exp": ["old", "new"], "played": ["old", "new"]})
    out = ms066.player_value_term(st, ev, k=100.0, games=None)
    mu = 60.0 / 200.0
    assert ("g1", "KC") not in out  # no earlier game: no baseline yet
    new, old = (60 + 100 * mu) / 200, (0 + 100 * mu) / 200
    assert out[("g2", "KC")] == pytest.approx(new - old)
