"""Local play-by-play cache (ADR-028): nflverse play-by-play is large and never stored in
Postgres. Each season is cached as Parquet under apps/football/.cache/pbp/ (gitignored), with
a manifest recording the nflreadpy version, row count and content hash, so every aggregate in
the database can name the exact data it was built from.

Pinned seasons (ADR-122): nflfastR 7.0.0 (2026-12-13) rebuilt expected points and win probability, and nflverse
republished past seasons. ratings-v1, v1.1 and v1.2 were fitted on the pre-7.0 files, so 2012-25 are pinned by sha256
in pbp_pins.json: a pinned season is read only from a cached file with that exact hash and is never downloaded or
refreshed. A missing or different file stops the run (PinnedSeasonError) instead of silently mixing EPA models.
The scheduled jobs run `ensure` first, which downloads any missing file from the repo's public release.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.pbp ensure                    # missing files only; no key
    PYTHONPATH=src .venv/bin/python -m marketscope_football.pbp restore [--from-dir DIR]  # bucket, or a local copy
    SUPABASE_URL=... SUPABASE_STORAGE_KEY=... python -m marketscope_football.pbp upload   # once, from the cache
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import nflreadpy as nfl
import polars as pl

# Which nflfastR build this process reads (ADR-122, design_v3.py): "pre7" (the pinned files; ratings-v1 to v1.4) or
# "7" (nflfastR 7.0, ratings-v3), each with its own cache. One process never mixes them.
PBP_BUILD = os.environ.get("MARKETSCOPE_PBP_BUILD", "pre7")
if PBP_BUILD not in ("pre7", "7"):
    raise RuntimeError(f"MARKETSCOPE_PBP_BUILD must be pre7 or 7, not {PBP_BUILD!r}")
CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / ("pbp" if PBP_BUILD == "pre7" else "pbp7")

# Only the columns the aggregations use; keeps each season's file small (~5 MB).
PBP_COLUMNS = [
    "game_id", "play_id", "season", "season_type", "week", "home_team", "away_team", "posteam", "defteam",
    "play_type", "pass", "rush", "special", "qb_dropback", "qb_kneel", "qb_spike", "qb_scramble", "sack",
    "down", "ydstogo", "yardline_100", "qtr", "half_seconds_remaining", "game_seconds_remaining",
    "fixed_drive", "epa", "qb_epa", "wp", "success", "yards_gained", "cpoe", "xpass", "shotgun", "no_huddle",
    "interception", "pass_defense_1_player_id", "fumble", "fumbled_1_team", "fumble_lost",
    "posteam_score", "posteam_score_post", "fourth_down_converted", "fourth_down_failed",
    "penalty", "penalty_team", "penalty_yards", "field_goal_attempt", "field_goal_result", "kick_distance",
    "extra_point_attempt", "extra_point_result", "return_touchdown", "td_team",
    "passer_id",  # the dropback player (scrambles and sacks included): QB ratings (MS-031)
]


PINS_PATH = Path(__file__).resolve().parent / "pbp_pins.json"
BUCKET = "lake-snapshots"
_verified: set[tuple[str, float]] = set()


class PinnedSeasonError(RuntimeError):
    """A pinned season's file is missing or differs from its pinned hash (ADR-122)."""


def pins() -> dict[str, str]:
    """season -> sha256 of the pinned (pre-nflfastR 7.0) file; none in the 7.0 build."""
    return json.loads(PINS_PATH.read_text())["sha256"] if PBP_BUILD == "pre7" else {}


def _check_pinned(season: int, path: Path, pin: str) -> None:
    if not path.exists():
        raise PinnedSeasonError(f"play-by-play {season} is pinned (pre-nflfastR 7.0, ADR-122) and missing from "
                                f"{CACHE_DIR}: restore it with `python -m marketscope_football.pbp restore`")
    key = (str(path), path.stat().st_mtime)
    if key in _verified:
        return
    if file_sha256(path) != pin:
        raise PinnedSeasonError(f"play-by-play {season} differs from its pinned file (ADR-122): the cache holds "
                                "another nflfastR build. Restore with `python -m marketscope_football.pbp restore`")
    _verified.add(key)


def _manifest_path() -> Path:
    return CACHE_DIR / "manifest.json"


def read_manifest() -> dict:
    p = _manifest_path()
    return json.loads(p.read_text()) if p.exists() else {}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_season(season: int, refresh: bool = False) -> pl.DataFrame:
    """One season's play-by-play (selected columns). Downloads on a cache miss or `refresh`; a pinned season
    (ADR-122) is only read, after checking its hash."""
    path = CACHE_DIR / f"pbp_{season}.parquet"
    pin = pins().get(str(season))
    if pin is not None:
        if refresh:
            raise PinnedSeasonError(f"play-by-play {season} is pinned (ADR-122): it is never refreshed")
        _check_pinned(season, path, pin)
        return pl.read_parquet(path)
    if refresh or not path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        df = nfl.load_pbp([season]).select(PBP_COLUMNS)
        df.write_parquet(path)
        manifest = read_manifest()
        manifest[str(season)] = {
            "nflreadpy": nfl.__version__,
            "rows": df.height,
            "games": df["game_id"].n_unique(),
            "sha256": file_sha256(path),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        _manifest_path().write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return pl.read_parquet(path)


def source_version(seasons: list[int]) -> str:
    """Compact provenance string for nfl_ingest_runs.source_version."""
    manifest = read_manifest()
    digest = hashlib.sha256(
        "".join(manifest.get(str(s), {}).get("sha256", "?") for s in seasons).encode()
    ).hexdigest()[:16]
    return f"nflreadpy {nfl.__version__}; pbp {seasons[0]}-{seasons[-1]} sha256:{digest}"


def _storage() -> tuple[str, dict]:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_STORAGE_KEY")
    if not url or not key:
        raise SystemExit("SUPABASE_URL and SUPABASE_STORAGE_KEY are needed (research/.env.local)")
    return url.rstrip("/") + "/storage/v1", {"Authorization": f"Bearer {key}", "apikey": key}


def _object(base: str, name: str) -> str:
    prefix = json.loads(PINS_PATH.read_text())["storage"].removeprefix(f"{BUCKET}/")
    return f"{base}/object/{{kind}}{BUCKET}/{urllib.parse.quote(prefix + name)}"


def upload() -> None:
    """Upload the pinned files from the cache to the private bucket (each checked against its pin first)."""
    base, headers = _storage()
    for season, pin in pins().items():
        path = CACHE_DIR / f"pbp_{season}.parquet"
        _check_pinned(int(season), path, pin)
        req = urllib.request.Request(_object(base, path.name).format(kind=""), data=path.read_bytes(), method="POST",
                                     headers={**headers, "Content-Type": "application/octet-stream", "x-upsert": "false"})
        try:
            urllib.request.urlopen(req, timeout=120).read()
            print(f"uploaded {path.name}")
        except urllib.error.HTTPError as e:  # 400/409: already there (verified on restore)
            print(f"{path.name}: HTTP {e.code} (already uploaded?)")


def restore(from_dir: Path | None = None) -> None:
    """Put every pinned file into the cache, from a local copy or the private bucket, verifying each hash."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for season, pin in pins().items():
        name = f"pbp_{season}.parquet"
        if from_dir is not None:
            data = (from_dir / name).read_bytes()
        else:
            base, headers = _storage()
            req = urllib.request.Request(_object(base, name).format(kind="authenticated/"), headers=headers)
            data = urllib.request.urlopen(req, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != pin:
            raise PinnedSeasonError(f"{name} from {'the copy' if from_dir else 'the bucket'} doesn't match its pin")
        (CACHE_DIR / name).write_bytes(data)
        print(f"restored {name}")


def _download(url: str, tries: int = 3) -> bytes:
    for attempt in range(1, tries + 1):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except OSError as e:  # URLError and timeouts included
            if attempt == tries:
                raise PinnedSeasonError(f"{url} couldn't be downloaded: {e}") from e
            time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def ensure() -> list[str]:
    """Download the pinned files the cache is missing from the public release (no key needed), each checked against
    its pin before it is written. A file that is there but different still stops the run: that needs a person."""
    release = json.loads(PINS_PATH.read_text())["release"]
    restored = []
    for season, pin in pins().items():
        path = CACHE_DIR / f"pbp_{season}.parquet"
        if not path.exists():
            data = _download(release + path.name)
            if hashlib.sha256(data).hexdigest() != pin:
                raise PinnedSeasonError(f"{path.name} from the release doesn't match its pin")
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            restored.append(path.name)
        _check_pinned(int(season), path, pin)
    return restored


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["ensure", "upload", "restore", "verify", "refresh-current"])
    ap.add_argument("--from-dir", type=Path)
    a = ap.parse_args()
    if a.command == "ensure":
        got = ensure()
        print(f"{len(pins())} pinned seasons verified; {len(got)} restored from the release" + "".join(f"\n  {n}" for n in got))
    elif a.command == "upload":
        upload()
    elif a.command == "restore":
        restore(a.from_dir)
    elif a.command == "refresh-current":  # the 7.0 build's current season (ratings-v3 live estimates)
        from .postgame import season_of

        season = season_of(datetime.now(timezone.utc))
        print(f"{PBP_BUILD} build: {season} play-by-play, {load_season(season, refresh=True).height} plays")
    else:
        bad = []
        for season, pin in pins().items():
            try:
                _check_pinned(int(season), CACHE_DIR / f"pbp_{season}.parquet", pin)
            except PinnedSeasonError as e:
                bad.append(str(e))
        print("\n".join(bad) or f"{len(pins())} pinned seasons verified")
        sys.exit(1 if bad else 0)
