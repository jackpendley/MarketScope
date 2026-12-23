"""MS-113 loaders on synthetic inputs: depth-chart slots (weekly and timestamped charts) and the Big Data Bowl files
(game and player keys, missing files, missing columns). No real provider or Kaggle data is read."""

import pandas as pd
import polars as pl
import pytest

from marketscope_football.ratings import observations, player_data


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(observations, "CACHE_DIR", tmp_path / "cache")
    return tmp_path


def test_depth_slots_reads_both_chart_formats(cache, monkeypatch):
    weekly = pl.DataFrame({"season": [2019] * 3, "club_code": ["OAK", "OAK", "OAK"], "week": [1, 1, 1],
                           "depth_team": ["1", "2", "1"], "gsis_id": ["A", "B", "C"],
                           "depth_position": ["LT", "LT", "WR"]})
    stamped = pl.DataFrame({"dt": ["2025-09-01T12:00:00Z"] * 2, "team": ["LV", "LV"], "gsis_id": ["A", "D"],
                            "pos_abb": ["LT", "RDE"], "pos_rank": [1, 1]})
    monkeypatch.setattr(player_data.nfl, "load_depth_charts", lambda s: weekly if s[0] == 2019 else stamped)
    d = player_data.depth_slots([2019, 2025])
    assert list(d["slot"]) == ["LT", "LT", "LT", "RDE"]  # WR dropped
    assert set(d["team"]) == {"LV"}  # Oakland maps to the franchise code
    assert d.loc[d["season"] == 2019, "dt"].isna().all() and d.loc[d["season"] == 2025, "week"].isna().all()
    assert list(d.loc[d["season"] == 2019, "rank"]) == [1, 2]


def _bdb(cache, monkeypatch, edition, name, frame):
    folder = cache / "bdb" / edition
    folder.mkdir(parents=True)
    pd.DataFrame({"gameId": [7], "week": [3], "visitorTeamAbbr": ["OAK"], "homeTeamAbbr": ["KC"]}) \
        .to_csv(folder / "games.csv", index=False)
    frame.to_csv(folder / name, index=False)
    monkeypatch.setattr(player_data, "BDB_DIR", cache / "bdb")
    monkeypatch.setattr(player_data.nfl, "load_players", lambda: pl.DataFrame(
        {"nfl_id": ["11", "22", None], "gsis_id": ["00-1", "00-2", "00-3"]}))


def test_bdb_2021_keys_games_and_players(cache, monkeypatch):
    row = {c: [None] for c in player_data.BDB_2021_COLUMNS}
    row.update(gameId=[7], playId=[55], nflId=[11], pff_role=["Pass Block"], pff_hurryAllowed=[1],
               pff_nflIdBlockedPlayer=[22])
    _bdb(cache, monkeypatch, "2023", "pffScoutingData.csv", pd.DataFrame(row))
    d = player_data.bdb_2021_blocking()
    assert d.loc[0, "game_id"] == "2021_03_LV_KC" and d.loc[0, "play_id"] == 55
    assert d.loc[0, "player"] == "00-1" and d.loc[0, "blocked_player"] == "00-2"
    assert "nflId" not in d and d.loc[0, "pff_hurryAllowed"] == 1


def test_bdb_missing_file_and_columns(cache, monkeypatch):
    monkeypatch.setattr(player_data, "BDB_DIR", cache / "none")
    with pytest.raises(FileNotFoundError, match="Kaggle"):
        player_data.bdb_2022_player_play()
    _bdb(cache, monkeypatch, "2025", "player_play.csv", pd.DataFrame({"gameId": [7], "playId": [1], "nflId": [11]}))
    with pytest.raises(ValueError, match="wasRunningRoute"):
        player_data.bdb_2022_player_play()


def test_bdb_2027_keeps_regular_season_and_maps_ids(cache, monkeypatch):
    from marketscope_football.ratings.design_ms113a import BDB_2027_COLUMNS

    folder = cache / "bdb" / "2027"
    folder.mkdir(parents=True)
    pd.DataFrame({"game_id": [2023091000, 2024011300], "season": [2023, 2023], "season_type": ["REG", "POST"],
                  "week": [1, 19], "home_team_abbr": ["KC", "KC"], "visitor_team_abbr": ["OAK", "MIA"]}) \
        .to_csv(folder / "games.csv", index=False)
    rows = {c: [None, None] for c in BDB_2027_COLUMNS}
    rows.update(game_id=[2023091000, 2024011300], play_id=[5, 6], nfl_id=[11, 11], pressure_allowed=[True, False])
    pd.DataFrame(rows).to_csv(folder / "player_play.csv", index=False)
    monkeypatch.setattr(player_data, "BDB_DIR", cache / "bdb")
    monkeypatch.setattr(player_data.nfl, "load_players", lambda: pl.DataFrame({"nfl_id": ["11"], "gsis_id": ["00-1"]}))
    d = player_data.bdb_2027_player_play()
    assert len(d) == 1  # the playoff game is dropped
    assert d.loc[0, "game_id"] == "2023_01_LV_KC" and d.loc[0, "season"] == 2023 and d.loc[0, "player"] == "00-1"
    assert "nfl_id" not in d
    pd.DataFrame({"nfl_id": [11, 99]}).to_csv(folder / "players.csv", index=False)
    assert player_data.bdb_2027_cohort() == {"00-1"}  # unmapped ids are dropped


def test_bdb_download_lives_in_a_gitignored_local_folder():
    assert player_data.BDB_DIR.parts[-3:] == ("fixtures", "bdb", "local")
