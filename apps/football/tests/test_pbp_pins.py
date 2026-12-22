"""ADR-122: pinned play-by-play seasons are read only from files with their pinned hash (synthetic files)."""

import hashlib
import json

import polars as pl
import pytest

import marketscope_football.pbp as P


@pytest.fixture
def pinned(tmp_path, monkeypatch):
    cache = tmp_path / "pbp"
    cache.mkdir()
    f = cache / "pbp_2019.parquet"
    pl.DataFrame({"game_id": ["g"], "epa": [0.1]}).write_parquet(f)
    pins = tmp_path / "pins.json"
    pins.write_text(json.dumps({"storage": "lake-snapshots/pbp/x/", "sha256": {
        "2019": hashlib.sha256(f.read_bytes()).hexdigest()}}))
    monkeypatch.setattr(P, "CACHE_DIR", cache)
    monkeypatch.setattr(P, "PINS_PATH", pins)
    monkeypatch.setattr(P, "_verified", set())
    return f


def test_a_pinned_season_is_read_when_its_hash_matches(pinned):
    assert P.load_season(2019)["epa"].to_list() == [0.1]


def test_a_changed_or_missing_pinned_season_stops_instead_of_downloading(pinned, monkeypatch):
    monkeypatch.setattr(P.nfl, "load_pbp", lambda s: pytest.fail("must not download a pinned season"))
    pl.DataFrame({"game_id": ["g"], "epa": [0.25]}).write_parquet(pinned)  # another nflfastR build
    with pytest.raises(P.PinnedSeasonError, match="differs"):
        P.load_season(2019)
    pinned.unlink()
    with pytest.raises(P.PinnedSeasonError, match="missing"):
        P.load_season(2019)
    with pytest.raises(P.PinnedSeasonError, match="never refreshed"):
        P.load_season(2019, refresh=True)


def test_the_committed_pins_cover_2012_to_2025():
    assert sorted(P.pins()) == [str(s) for s in range(2012, 2026)]
