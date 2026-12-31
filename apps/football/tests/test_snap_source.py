"""Snap counts from either source give the same table, and an unknown file stops the job (MS-178, ADR-186)."""

from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from marketscope_football import ingest, play_stats, snap_source
from marketscope_football.availability import snap_rows
from marketscope_football.ratings import availability_adj, observations, player_data
from marketscope_football.snap_source import GAME_BOOKS, PFR, SnapSourceError, behind, normalize, player_ids

PLAYERS = pl.DataFrame({"gsis_id": ["00-1", "00-2", "00-3"], "pfr_id": ["PA", "PB", None]})
IDS = player_ids(PLAYERS)


def pfr(**kw) -> pl.DataFrame:
    """Three players of one game as nflverse's PFR file has them; the third has no PFR id anywhere."""
    d = {"game_id": ["2027_01_LA_KC"] * 3, "pfr_game_id": ["x"] * 3, "season": [2027] * 3, "game_type": ["REG"] * 3,
         "week": [1] * 3, "player": ["A One", "B Two", "C Three"], "pfr_player_id": ["PA", "PB", "PC"],
         "position": ["T", "CB", "WR"], "team": ["LA", "KC", "KC"], "opponent": ["KC", "LA", "LA"],
         "offense_snaps": [60.0, 0.0, 30.0], "offense_pct": [1.0, 0.0, 0.5], "defense_snaps": [0.0, 55.0, 0.0],
         "defense_pct": [0.0, 0.9, 0.0], "st_snaps": [5.0, 3.0, 0.0], "st_pct": [0.2, 0.1, 0.0]}
    return pl.DataFrame(d | kw)


def game_books(gsis_ids=("00-1", "00-2", "00-3")) -> pl.DataFrame:
    """The same game in the file nflverse switches to: whole numbers, two more columns, and a missing PFR id."""
    d = pfr(pfr_player_id=["PA", "PB", None]).with_columns(pl.col("^.*_snaps$").cast(pl.Int32))
    return d.with_columns(gsis_id=pl.Series(gsis_ids, dtype=pl.String), snap_id=pl.Series(["a", "b", "c"]))


def test_both_sources_give_the_same_rows():
    old, new = normalize(pfr().head(2), IDS), normalize(game_books().head(2), IDS)
    assert old["source"].unique().to_list() == [PFR] and new["source"].unique().to_list() == [GAME_BOOKS]
    assert snap_rows(old).equals(snap_rows(new))
    assert snap_rows(new)["gsis_id"].to_list() == ["00-1", "00-2"]


def test_a_player_without_a_pfr_id_keeps_his_nfl_id_and_gets_a_key():
    rows = snap_rows(normalize(game_books(), IDS))
    assert rows["pfr_player_id"].to_list() == ["PA", "PB", "gsis:00-3"] and rows["gsis_id"].to_list()[2] == "00-3"


def test_the_files_own_id_wins_over_the_mapped_one():
    d = game_books(["00-9", "00-2", "00-3"])
    assert normalize(d, IDS)["gsis_id"][0] == "00-9"


@pytest.mark.parametrize(("d", "match"), [
    (pfr().drop("offense_pct"), "no column offense_pct"),
    (pfr().rename({"pfr_player_id": "player_id"}), "no column pfr_player_id"),
    (game_books([None, None, None]), "neither a PFR id nor an NFL id"),
    (pfr(team=["LA", "KC", "KAN"]), "unknown teams.*KAN"),
    (pfr(position=["T", "CB", "EDGE"]), "a position we don't know"),
    (pfr(offense_pct=[100.0, 0.0, 50.0], pfr_player_id=["PA", "PB", "PB"]), "a snap share above 1"),
    (pfr(), "no NFL id"),  # one of three PFR ids unmatched
])
def test_an_unknown_file_stops_the_job(d, match):
    with pytest.raises(SnapSourceError, match=match):
        normalize(d, IDS)


@pytest.mark.parametrize("source", [pfr().head(2), game_books().head(2)])
def test_every_reader_sees_the_same_players_from_either_source(source, monkeypatch, tmp_path):
    monkeypatch.setattr(snap_source.nfl, "load_snap_counts", lambda seasons: source)
    monkeypatch.setattr(snap_source.nfl, "load_players", lambda: PLAYERS)
    for m in (observations, player_data):
        monkeypatch.setattr(m, "CACHE_DIR", tmp_path)
    shares = availability_adj.load_snaps([2027])
    assert shares[["player", "group", "share"]].values.tolist() == [["00-1", "ol", 1.0], ["00-2", "db", 0.9]]
    counts = player_data.snap_counts([2027])
    assert counts[["team", "player", "offense_snaps"]].values.tolist() == [["LA", "00-1", 60.0], ["KC", "00-2", 0.0]]
    box = play_stats._snaps(2027, play_stats.pfr_ids())
    assert box[["player", "offense_snaps"]].values.tolist() == [["00-1", 60.0], ["00-2", 0.0]]


def test_only_a_source_that_stopped_counts_as_behind():
    last = datetime(2027, 10, 4, 0, 20, tzinfo=timezone.utc)
    assert behind(None, None) is None  # before the season's first game
    assert behind(last, last) is None and behind(last, last - timedelta(days=4)) is None
    assert behind(last, last - timedelta(days=14)) == timedelta(days=14)
    assert behind(last, None) is not None  # games played, none counted


def test_teams_are_asked_for_with_their_old_abbreviations(monkeypatch):
    """nflreadpy 0.2 leaves out OAK, SD and STL by default, and 2016-19 games refer to them."""
    asked = {}

    def load_teams(**kw):
        asked.update(kw)
        raise RuntimeError("asked")
    monkeypatch.setattr(ingest.nfl, "load_teams", load_teams)
    with pytest.raises(RuntimeError, match="asked"):
        ingest.ingest_schedules([2016], dry_run=True, job_key=None)
    assert asked == {"current": False}


def test_next_gen_stats_are_always_asked_for_by_season():
    """The default changed from this season to every season in 0.2: no call may rely on it."""
    import re
    from pathlib import Path

    root = Path(ingest.__file__).parent
    calls = [m for p in root.rglob("*.py") for m in re.findall(r"load_nextgen_stats\(([^)]*)\)", p.read_text())]
    assert calls and all(re.match(r"(seasons|\[s\]),", c) for c in calls)
