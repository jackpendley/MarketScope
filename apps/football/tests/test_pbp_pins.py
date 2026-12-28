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
    pins.write_text(json.dumps({"storage": "lake-snapshots/pbp/x/", "release": "https://example.test/pbp/", "sha256": {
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


def test_ensure_restores_a_missing_season_from_the_release(pinned, monkeypatch):
    data, asked = pinned.read_bytes(), []
    monkeypatch.setattr(P, "_download", lambda url: asked.append(url) or data)
    assert P.ensure() == [] and asked == []  # nothing missing, nothing downloaded
    pinned.unlink()
    P._verified.clear()
    assert P.ensure() == ["pbp_2019.parquet"]
    assert asked == ["https://example.test/pbp/pbp_2019.parquet"]
    assert P.load_season(2019)["epa"].to_list() == [0.1]


def test_ensure_never_keeps_a_wrong_file_or_replaces_a_changed_one(pinned, monkeypatch):
    monkeypatch.setattr(P, "_download", lambda url: b"something else")
    pinned.unlink()
    with pytest.raises(P.PinnedSeasonError, match="release doesn't match"):
        P.ensure()
    assert not pinned.exists()
    pinned.write_bytes(b"another build")
    with pytest.raises(P.PinnedSeasonError, match="differs"):
        P.ensure()
    assert pinned.read_bytes() == b"another build"


def test_the_committed_pins_cover_2012_to_2025():
    assert sorted(P.pins()) == [str(s) for s in range(2012, 2026)]


def test_the_7_build_uses_its_own_caches_has_no_pins_and_each_version_needs_its_build():
    """ADR-122: one process reads one nflfastR build; ratings-v3 runs only in build 7, v1.x only in pre7."""
    import os
    import subprocess
    import sys

    code = ("import marketscope_football.pbp as P; from marketscope_football.ratings.observations import CACHE_DIR as R; "
            "from marketscope_football.ratings.version import V1_2, V3, require_build\n"
            "print(P.CACHE_DIR.name, R.name, len(P.pins()))\n"
            "for s in (V1_2, V3):\n"
            "    try:\n        require_build(s); print(s.version, 'ok')\n"
            "    except RuntimeError:\n        print(s.version, 'refused')")
    env = {**os.environ, "PYTHONPATH": "src"}
    out7 = subprocess.run([sys.executable, "-c", code], env={**env, "MARKETSCOPE_PBP_BUILD": "7"},
                          capture_output=True, text=True, check=True).stdout.split("\n")
    assert out7[:3] == ["pbp7 ratings7 0", "ratings-v1.2 refused", "ratings-v3 ok"]
    out = subprocess.run([sys.executable, "-c", code], env={k: v for k, v in env.items() if k != "MARKETSCOPE_PBP_BUILD"},
                         capture_output=True, text=True, check=True).stdout.split("\n")
    assert out[:3] == ["pbp ratings 14", "ratings-v1.2 ok", "ratings-v3 refused"]
