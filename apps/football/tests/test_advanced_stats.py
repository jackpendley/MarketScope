"""MS-160: season stats for display. Synthetic players and numbers."""

import pandas as pd
import polars as pl
import pytest

from marketscope_football import advanced_stats as ad


def ngs_rushing(n=12, season=2025):
    base = {"season": season, "season_type": "REG", "week": 0, "team_abbr": "LAR", "rush_attempts": 100,
            "percent_attempts_gte_eight_defenders": 20.0, "avg_time_to_los": 2.8}
    rows = [{**base, "player_gsis_id": f"P{i}", "player_display_name": f"Synthetic {i}",
             "player_position": "HB" if i == 0 else "RB", "rush_yards_over_expected_per_att": i / 10}
            for i in range(n)]
    rows.append({**rows[0], "week": 3, "rush_yards_over_expected_per_att": 99.0})  # a week, not the season
    rows.append({**rows[0], "season_type": "POST", "player_gsis_id": "POST"})
    return pd.DataFrame(rows)


def stats(n=12):
    return pd.DataFrame([{"player_id": f"P{i}", "season_type": t, "week": w, "carries": 10, "receptions": r,
                          "rushing_yards": 40, "receiving_yards": 20}
                         for i in range(n) for t, w, r in (("REG", 1, 5), ("REG", 2, None), ("POST", 19, 5))])


def test_touches_uses_the_regular_season_and_counts_missing_as_none():
    t = ad.touches(stats(1))
    assert t.loc["P0", "games"] == 2
    assert t.loc["P0", "yardsPerTouch"] == pytest.approx(120 / 25)


def test_after_contact_divides_totals_not_weekly_rates():
    week = pd.DataFrame({"game_type": ["REG", "REG", "WC", "REG"], "pfr_player_id": ["a", "a", "a", "unknown"],
                         "carries": [10, 30, 10, 5], "rushing_yards_after_contact": [30, 30, 90, 5]})
    s = ad.after_contact(week, pd.Series({"a": "P0"}))
    assert s.to_dict() == {"P0": 1.5}


def test_season_rows_rank_and_average_within_a_position():
    rows = ad.season_rows("rushing", ngs_rushing(), ad.touches(stats()), pd.Series({"P1": 2.0}))
    assert len(rows) == 12
    first, best = rows[0], rows[-1]
    assert (first["position"], first["team"], first["games"], first["volume"]) == ("RB", "LA", 2, 100)
    assert first["metrics"]["ryoe"] == {"v": 0.0, "avg": 0.55, "of": 12, "rank": 12}
    assert best["metrics"]["ryoe"]["rank"] == 1
    assert "rank" not in first["metrics"]["stackedBox"]  # neither good nor bad
    assert "afterContact" not in first["metrics"]  # missing stays missing
    assert rows[1]["metrics"]["afterContact"] == {"v": 2.0}  # one player: no average, no rank


def test_a_small_group_has_no_average_or_rank():
    rows = ad.season_rows("rushing", ngs_rushing(ad.MIN_GROUP - 1), ad.touches(stats()), None)
    assert all(set(m) == {"v"} for r in rows for m in r["metrics"].values())


def test_build_skips_an_unpublished_season(monkeypatch):
    empty = pl.DataFrame({"season": [], "week": []}, schema={"season": pl.Int64, "week": pl.Int64})
    monkeypatch.setattr(ad.nfl, "load_players", lambda: pl.DataFrame({"pfr_id": ["a"], "gsis_id": ["P0"]}))
    monkeypatch.setattr(ad.nfl, "load_nextgen_stats",
                        lambda s, stat_type: pl.from_pandas(ngs_rushing()) if stat_type == "rushing" else empty)
    monkeypatch.setattr(ad.nfl, "load_player_stats", lambda s: pl.from_pandas(stats()))
    monkeypatch.setattr(ad.nfl, "load_pfr_advstats", lambda s, stat_type, summary_level: pl.DataFrame(
        {"game_type": ["REG"], "pfr_player_id": ["a"], "carries": [10], "rushing_yards_after_contact": [20]}))
    rows = ad.build([2015, 2025, 2026])
    assert {r["season"] for r in rows} == {2025}
    assert rows[0]["metrics"]["afterContact"]["v"] == 2.0
