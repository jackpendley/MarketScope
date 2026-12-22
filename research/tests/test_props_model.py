"""MS-105: features use only the past, and the statistics recover what they should (Addendum AG)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import player_features as pf
from marketscope_research import player_model as pm
from marketscope_research import run_props_model as run


def stat_rows(weeks=8, season=2024):
    out = []
    for w in range(1, weeks + 1):
        for team, opp in (("BUF", "KC"), ("KC", "BUF")):
            for n, targets in ((1, 8), (2, 4)):
                out.append({"season": season, "week": w, "game_id": f"{season}_{w:02d}_KC_BUF", "player_id": f"{team}{n}",
                            "player_display_name": f"{team} Player{'ab'[n - 1]}", "position": "WR", "team": team,
                            "opponent_team": opp, "targets": targets + w % 2, "carries": 0, "attempts": 0,
                            "receptions": targets - 1, "receiving_yards": 10.0 * targets + w, "rushing_yards": 0,
                            "passing_yards": 0})
    return pd.DataFrame(out)


def games(s):
    g = s[["game_id"]].drop_duplicates()
    return g.assign(home_team="BUF", neutral_site=False, roof="outdoors", spread=-3.0, total=47.0)


SNAPS = pd.DataFrame(columns=["season", "week", "game_id", "player", "team", "opponent", "position", "offense_snaps"])
INJ = pd.DataFrame(columns=["season", "week", "team", "player_id", "report_status"])


def test_changing_a_game_never_changes_its_own_features_or_earlier_ones():
    s = stat_rows()
    a = pf.build(pf.played(s, SNAPS), games(s), INJ)
    s.loc[s["week"] == 5, ["targets", "receptions", "receiving_yards"]] = [30, 25, 400.0]
    b = pf.build(pf.played(s, SNAPS), games(s), INJ)
    cols = sorted({c for k in pf.STATS for c in pf.features(k)})
    pd.testing.assert_frame_equal(a[a["week"] <= 5][cols], b[b["week"] <= 5][cols])
    assert not np.allclose(a[a["week"] == 6]["targets_3"], b[b["week"] == 6]["targets_3"])


def test_spread_is_from_the_players_team_and_absent_share_uses_the_last_five_games():
    s = stat_rows()
    inj = pd.DataFrame([{"season": 2024, "week": 7, "team": "BUF", "player_id": "BUF1", "report_status": "Out"},
                        {"season": 2024, "week": 7, "team": "BUF", "player_id": "BUF2", "report_status": "Questionable"}])
    f = pf.build(pf.played(s, SNAPS), games(s), inj)
    at = lambda team, week, c: f[(f["team"] == team) & (f["week"] == week)][c].iloc[0]
    assert (at("BUF", 7, "team_spread"), at("KC", 7, "team_spread")) == (-3.0, 3.0)
    past = s[(s["team"] == "BUF") & s["week"].between(2, 6)]
    assert at("BUF", 7, "absent_targets") == pytest.approx(past[past["player_id"] == "BUF1"]["targets"].sum() / past["targets"].sum())
    assert at("BUF", 6, "absent_targets") == at("KC", 7, "absent_targets") == 0


def test_a_player_with_snaps_and_no_stats_counts_as_zero():
    s = stat_rows(3)
    gone = s[(s["player_id"] == "BUF2") & (s["week"] == 2)].index
    snaps = pd.DataFrame([{"season": 2024, "week": 2, "game_id": "2024_02_KC_BUF", "player": "BUF Playerb", "team": "BUF",
                           "opponent": "KC", "position": "WR", "offense_snaps": 20}])
    p = pf.played(s.drop(gone), snaps)
    row = p[(p["player_id"] == "BUF2") & (p["week"] == 2)]
    assert len(p) == len(s) and row["targets"].tolist() == [0]


def test_p_over_follows_similar_past_projections():
    rng = np.random.default_rng(1)
    mean = rng.uniform(2, 8, 20_000)
    lib = pd.DataFrame({"mean": mean, "receptions": rng.poisson(mean)})
    p = pm.p_over(lib, "receptions", np.array([3.0, 6.0]), np.array([4.5, 4.5]), 0.05)
    assert p == pytest.approx([1 - 0.8153, 1 - 0.2851], abs=0.03)


def test_offset_fit_recovers_the_models_weight():
    rng = np.random.default_rng(2)
    n = 40_000
    market, diff = rng.uniform(0.35, 0.65, n), rng.normal(0, 0.4, n)
    truth = 1 / (1 + np.exp(-(run.logit(market) - 0.1 + 0.3 * diff)))
    a, b = run.offset_fit(diff, run.logit(market), (rng.random(n) < truth).astype(float))
    assert (a, b) == (pytest.approx(-0.1, abs=0.03), pytest.approx(0.3, abs=0.06))


def test_value_bets_take_the_side_the_model_likes_at_the_threshold():
    row = {"event_id": "e", "stat": "receptions", "line": 4.5, "model": 0.60, "market": 0.50, "close": 0.55, "over": 1.9,
           "under": 2.0, "actual": 6.0, "absent": 0.0}
    d = run.value_bets(pd.DataFrame([row, {**row, "model": 0.51}, {**row, "close": None}]), 0.05)
    assert d["side"].tolist() == ["over", "over"]
    assert d["value"].iloc[0] == pytest.approx(0.55 * 1.9 - 1) and pd.isna(d["value"].iloc[1])
    assert d["real"].iloc[0] == pytest.approx(0.9)
