"""Football ingest CLI.

    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest schedules  --seasons 2016-2026 [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest team-stats --seasons 2016-2026 [--refresh] [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest snaps      --seasons 2025-2026 [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest injuries   --seasons 2025-2026 [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest coaching   [--dry-run]   (data/coaching_staff.csv)
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest context    [--dry-run]   (all seasons in nfl_games)
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest weather    --seasons 2024-2026 [--recent] [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest news       [--sources espn,sleeper] [--dry-run]
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest ratings-archive [--dry-run]  (2003-15, once)
    DATABASE_URL=... .venv/bin/python -m marketscope_football.ingest projections-archive [--dry-run]  (2003-15, once)

`--seasons` accepts `2016-2026`, `2025,2026` or `current`. Every run claims a job key first
(see db.py), so a repeated or overlapping run is harmless.
"""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone

import nflreadpy as nfl
import pandas as pd
import polars as pl
import psycopg

from . import pbp, snap_source
from .availability import injury_rows, plan_injury_changes, snap_rows
from .coaching import validate_staff
from .db import claim_run, connect, fail_run, finish_run
from .design import STATS_VERSION
from .linker import match_events
from .schedules import game_rows, team_rows
from .store import (apply_injury_plan, log_news, post_inactives_done, apply_links, final_game_ids, latest_injury_rows, load_games_frame,
                    copy_archive, load_link_inputs, replace_coaching_staff, replace_game_context, replace_rating_snapshots, replace_snaps,
                    insert_predictions, replace_game_availability, replace_season_projections, upsert_model_run,
                    replace_team_game_stats, team_kickoffs, update_game_starters, upsert_games, upsert_teams,
                    upsert_weather)
from .team_stats import team_game_stats


def current_season(today: datetime | None = None) -> int:
    """NFL season year: a season runs September to February, so Jan-Feb belong to last year's."""
    today = today or datetime.now(timezone.utc)
    return today.year if today.month >= 3 else today.year - 1


def parse_seasons(spec: str) -> list[int]:
    if spec == "current":
        return [current_season()]
    if "-" in spec:
        a, b = spec.split("-", 1)
        return list(range(int(a), int(b) + 1))
    return [int(s) for s in spec.split(",")]


def _span(seasons: list[int]) -> str:
    return f"{seasons[0]}-{seasons[-1]}"


def _today() -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%d}"


def run_job(key: str, dataset: str, version: str, work: Callable[[psycopg.Connection], tuple[int, str]]) -> None:
    """Claim `key`, run `work` in one transaction, and record the outcome. `work` returns
    (rows written, summary). A failure is recorded on the run, then re-raised."""
    with connect() as conn:
        claim = claim_run(conn, key, dataset)
        conn.commit()
        if claim.run_id is None:
            print(f"job {key}: {claim.status}; nothing to do")
            return
        try:
            with conn.transaction():
                n, summary = work(conn)
                finish_run(conn, claim.run_id, n, version)
            print(f"job {key}: {summary}")
        except Exception as exc:
            conn.rollback()
            fail_run(conn, claim.run_id, f"{type(exc).__name__}: {exc}")
            conn.commit()
            raise


def _wrote(n: int, frame: pd.DataFrame, what: str) -> tuple[int, str]:
    """Rows written of those built: seasons that came out the same as stored are left alone (MS-101)."""
    return n, f"wrote {n} of {len(frame)} {what} (seasons that changed)"


def ingest_schedules(seasons: list[int], dry_run: bool, job_key: str | None) -> None:
    # With the old abbreviations (OAK, SD, STL), which nflreadpy 0.2 leaves out by default: older games need them.
    teams = nfl.load_teams(current=False).to_pandas()
    schedules = nfl.load_schedules(seasons).to_pandas()
    t_rows, g_rows = team_rows(teams), game_rows(schedules)
    digest = hashlib.sha256(schedules.to_csv(index=False).encode()).hexdigest()[:16]
    finals = sum(r["home_score"] is not None for r in g_rows)
    print(f"nflverse: {len(t_rows)} teams, {len(g_rows)} games ({finals} final), seasons {_span(seasons)}")
    if dry_run:
        return

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        n = upsert_teams(conn, t_rows) + upsert_games(conn, g_rows)
        events, games, names = load_link_inputs(conn)
        result = match_events(events, games, names)
        apply_links(conn, result)
        reasons = Counter(i["reason"] for i in result.issues)
        return n, (f"upserted {n} rows; linked {len(result.links)} of {len(events)} odds events"
                   + (f"; unlinked: {dict(reasons)}" if reasons else ""))

    run_job(job_key or f"schedules:{_span(seasons)}:{_today()}", "schedules",
            f"nflreadpy {nfl.__version__}; schedules sha256:{digest}", work)


def ingest_team_stats(seasons: list[int], refresh: bool, dry_run: bool, job_key: str | None) -> None:
    """Aggregate cached play-by-play into nfl_team_game_stats for games final in nfl_games.
    `refresh` re-downloads play-by-play (use for the current season; past seasons are stable)."""
    from .ratings.qb import qb_ids, starters_from_dropbacks

    frames, starters, qbs = {}, [], qb_ids(refresh=refresh)
    for s in seasons:
        p = pbp.load_season(s, refresh=refresh)
        frames[s] = team_game_stats(p)
        drops = p.filter((p["qb_dropback"] == 1) & p["passer_id"].is_not_null()) \
            .select("game_id", "play_id", "posteam", "passer_id").to_pandas()
        starters += starters_from_dropbacks(drops, qbs).to_dict("records")  # the starting QB (ADR-077)
    print(f"play-by-play: {sum(f.height for f in frames.values())} team-games, {len(starters)} starting QBs, "
          f"seasons {_span(seasons)}")
    if dry_run:
        return
    manifest = pbp.read_manifest()
    digest = "".join(manifest.get(str(s), {}).get("sha256", "?")[:8] for s in seasons)
    # One run per day per (definitions, play-by-play content): unchanged data is never rewritten.
    data = hashlib.sha256(f"{STATS_VERSION}|{digest}".encode()).hexdigest()[:12]

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        finals = final_game_ids(conn, seasons)
        n, skipped = 0, 0
        for season, frame in frames.items():
            final = frame.filter(frame["game_id"].is_in(list(finals)))
            skipped += frame.height - final.height
            n += replace_team_game_stats(conn, season, final.to_dicts(), STATS_VERSION)
        changed = update_game_starters(conn, starters)
        return n, (f"wrote {n} team-games; {changed} starting QBs changed"
                   + (f"; skipped {skipped} not final in nfl_games" if skipped else ""))

    run_job(job_key or f"team-stats:{_span(seasons)}:{_today()}:{data}", "team-stats",
            f"{STATS_VERSION}; {pbp.source_version(seasons)}", work)


def ingest_snaps(seasons: list[int], dry_run: bool, job_key: str | None) -> None:
    ids = snap_source.player_ids(nfl.load_players())
    loaded = {s: snap_source.load(s, ids) for s in seasons}
    source = ", ".join(sorted(set(pl.concat([f.select("source") for f in loaded.values()])["source"])))
    frames = {s: snap_rows(f) for s, f in loaded.items()}
    rows = sum(f.height for f in frames.values())
    unmapped = sum(f["gsis_id"].null_count() for f in frames.values())
    digest = hashlib.sha256(b"".join(f.write_csv().encode() for f in frames.values())).hexdigest()[:12]
    print(f"snap counts from {source}: {rows} player-games ({unmapped} without a gsis_id), seasons {_span(seasons)}")
    if dry_run:
        return

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        n = sum(replace_snaps(conn, s, f.to_dicts()) for s, f in frames.items())
        return n, f"wrote {n} player-games" + (f"; dropped {rows - n} for games not in nfl_games" if rows > n else "")

    run_job(job_key or f"snaps:{_span(seasons)}:{_today()}:{digest}", "snaps",
            f"nflreadpy {nfl.__version__}; snap_counts ({source}) sha256:{digest}", work)


def check_snaps(seasons: list[int]) -> None:
    """Fail when snap counts stopped arriving (MS-178, ADR-186): when nflverse changes their source, the old file could
    simply stop growing. Runs last in the daily job, so it holds nothing else up."""
    with connect() as conn:
        last_game, last_counted = conn.execute(
            """SELECT max(g.kickoff_utc), max(g.kickoff_utc) FILTER (WHERE EXISTS
                      (SELECT 1 FROM nfl_player_game_snaps s WHERE s.game_id = g.game_id))
               FROM nfl_games g WHERE g.season = ANY(%s) AND g.home_score IS NOT NULL""", (seasons,)).fetchone()
    print(f"snap counts: newest final game {last_game}, newest with counts {last_counted}")
    if gap := snap_source.behind(last_game, last_counted):
        raise snap_source.SnapSourceError(f"snap counts are {gap.days} days behind the newest final game: nflverse's file "
                                          "stopped updating, perhaps because its source changed (ADR-186)")


def ingest_injuries(seasons: list[int], dry_run: bool, job_key: str | None) -> None:
    """Snapshot injury reports: append status changes seen before kickoff (live), keep the final
    report for games already played (backfill). Safe to run several times a day."""
    fetched = injury_rows(nfl.load_injuries(seasons))
    print(f"injury reports: {len(fetched)} player-weeks, seasons {_span(seasons)}")
    if dry_run:
        return
    now = datetime.now(timezone.utc)

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        games = team_kickoffs(conn, seasons)
        plan = plan_injury_changes(fetched, latest_injury_rows(conn, seasons),
                                   {k: v[1] for k, v in games.items()}, now)
        n = apply_injury_plan(conn, plan, {k: v[0] for k, v in games.items()})
        live = sum(r["first_seen_at"] is not None for r in plan.inserts)
        return n, (f"{live} live and {len(plan.inserts) - live} backfill rows inserted; {len(plan.touch)} unchanged; "
                   f"{len(plan.backfill_updates)} backfill corrections")

    run_job(job_key or f"injuries:{_span(seasons)}:{now:%Y-%m-%dT%H}", "injuries", f"nflreadpy {nfl.__version__}", work)


def news_maps(season: int) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    """ESPN id -> gsis id (nflverse players) and (team, name) -> gsis id (this season's weekly rosters)."""
    from .news import _norm
    from .ratings.availability_view import load_roster_detail

    players = nfl.load_players().select("espn_id", "gsis_id").drop_nulls().to_pandas()
    espn = dict(zip(players["espn_id"].astype(str), players["gsis_id"]))
    det = load_roster_detail([season], refresh={season}).sort_values("week")
    names = {(t, _norm(n)): g for t, n, g in zip(det["team"], det["name"], det["gsis_id"])}
    return espn, names


def ingest_news(sources: list[str], dry_run: bool, job_key: str | None) -> None:
    """Poll the free news feeds (MS-062, ADR-081) and log each new state of a player's entry."""
    from . import news

    now = datetime.now(timezone.utc)
    espn_ids, names = news_maps(current_season(now))
    readers = {"espn": lambda: news.espn_rows(news.fetch_json(news.ESPN_INJURIES), espn_ids, names),
               "sleeper": lambda: news.sleeper_rows(news.fetch_json(news.SLEEPER_PLAYERS), names)}
    fetched, failed = {}, {}
    for src in sources:  # one feed failing doesn't stop the other from being logged
        try:
            fetched[src] = readers[src]()
        except Exception as exc:  # noqa: BLE001 (reported below, and the job fails after logging the rest)
            failed[src] = f"{type(exc).__name__}: {exc}"
            print(f"news {src}: failed ({failed[src]})")
    for src, rows in fetched.items():
        matched = sum(r["gsis_id"] is not None for r in rows)
        print(f"news {src}: {len(rows)} entries, {matched} matched to a gsis id")
    if dry_run:
        return

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        out, total = [], 0
        for src, rows in fetched.items():
            new, same = log_news(conn, src, rows, now)
            total += new
            out.append(f"{src}: {new} new states, {same} unchanged")
        return total, "; ".join(out)

    if fetched:
        run_job(job_key or f"news:{'+'.join(sorted(fetched))}:{now:%Y-%m-%dT%H}", "news", "espn/sleeper public feeds",
                work)
    if failed:
        raise SystemExit(f"news feeds failed: {failed}")


def ingest_coaching(dry_run: bool, job_key: str | None) -> None:
    """Load the curated coaching CSV (validated first: a broken file never reaches the DB)."""
    import csv
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "data" / "coaching_staff.csv"
    raw = path.read_bytes()
    rows = list(csv.DictReader(raw.decode().splitlines()))
    problems = validate_staff(rows)
    if problems:
        raise SystemExit("coaching_staff.csv is invalid:\n" + "\n".join(problems[:20]))
    digest = hashlib.sha256(raw).hexdigest()[:12]
    print(f"coaching staff: {len(rows)} rows, seasons {min(r['season'] for r in rows)}-{max(r['season'] for r in rows)}")
    if dry_run:
        return

    def work(conn: psycopg.Connection) -> tuple[int, str]:
        n = replace_coaching_staff(conn, rows)
        return n, f"loaded {n} coaching rows"

    run_job(job_key or f"coaching:{digest}", "coaching", f"coaching_staff.csv sha256:{digest}", work)


def _games_with_venues(conn: psycopg.Connection, seasons: list[int] | None = None):
    from . import venues

    games = load_games_frame(conn, seasons)
    alias = venues.aliases()
    unknown = sorted(set(games["stadium"].dropna()) - set(alias))
    if unknown or games["stadium"].isna().any():
        raise SystemExit(f"stadiums missing from data/venue_aliases.csv: {unknown or 'NULL stadium'}")
    venue_key = games["stadium"].map(alias)
    fixed = games["game_id"].map(venues.overrides())
    return games.assign(venue_key=fixed.fillna(venue_key)), venues.venues()


CONTEXT_FROM = 2016  # the first modeled season; nfl_games also holds the 2003-15 archive (MS-076c)


def ingest_context(dry_run: bool, job_key: str | None) -> None:
    """Rebuild nfl_game_context for every game from 2016 (schedule + venues + coaching). The 2003-15
    archive games (MS-076c) are results only: their stadiums are not in the venue catalog and no
    model reads their context."""
    import csv
    from pathlib import Path

    from .context import team_game_context

    staff_path = Path(__file__).resolve().parents[2] / "data" / "coaching_staff.csv"
    staff = list(csv.DictReader(staff_path.read_text().splitlines()))
    prior = nfl.load_schedules(list(range(1999, 2016))).to_pandas()
    prior_hc = pd.concat([
        prior[["gameday", "home_team", "home_coach"]].set_axis(["kickoff_utc", "team", "coach"], axis=1),
        prior[["gameday", "away_team", "away_coach"]].set_axis(["kickoff_utc", "team", "coach"], axis=1),
    ])
    prior_hc["kickoff_utc"] = pd.to_datetime(prior_hc["kickoff_utc"], utc=True)
    with connect() as conn:
        games, venue_map = _games_with_venues(conn, list(range(CONTEXT_FROM, current_season() + 1)))
    frame = team_game_context(games, venue_map, staff, prior_hc)
    print(f"context: {len(frame)} team-games")
    if dry_run:
        return
    digest = hashlib.sha256(pd.util.hash_pandas_object(frame.astype(str), index=False).values.tobytes()).hexdigest()[:12]
    run_job(job_key or f"context:{_today()}:{digest}", "context", f"context sha:{digest}",
            lambda conn: (replace_game_context(conn, frame), f"wrote {len(frame)} team-games"))


def ingest_weather(seasons: list[int], recent: bool, dry_run: bool, job_key: str | None) -> None:
    """Point-in-time forecasts (Open-Meteo Previous Runs, 2024+) for outdoor/retractable venues.
    `recent` limits to games from 10 days ago to 8 days ahead (the daily job)."""
    from datetime import timedelta

    from .weather import fetch_for_games

    now = datetime.now(timezone.utc)
    with connect() as conn:
        games, venue_map = _games_with_venues(conn, seasons)
    games = games[pd.to_datetime(games["kickoff_utc"], utc=True) >= pd.Timestamp("2024-01-01", tz="UTC")]
    if recent:
        k = pd.to_datetime(games["kickoff_utc"], utc=True)
        games = games[(k >= now - timedelta(days=10)) & (k <= now + timedelta(days=8))]
    rows = fetch_for_games(games[["game_id", "kickoff_utc", "venue_key"]], venue_map, now)
    print(f"weather: {len(rows)} game-lead forecasts for {len(set(r['game_id'] for r in rows))} games")
    if dry_run or not rows:
        return
    run_job(job_key or f"weather:{_span(seasons)}:{now:%Y-%m-%dT%H}{':recent' if recent else ''}", "weather",
            "open-meteo previous-runs api", lambda conn: (upsert_weather(conn, rows), f"upserted {len(rows)} forecasts"))


def _rating_frames(burn_in_from: int, from_season: int) -> dict[str, pd.DataFrame]:
    """Weekly snapshots of every live version from `from_season` on, replaying the frozen parameters
    from `burn_in_from` over the cached play-by-play."""
    import json

    from .eval.data import games_frame, load_schedules
    from .ratings.engine import Engine, continuity, load_params
    from .ratings.observations import load_observations, playcallers
    from .ratings.outputs import snapshots
    from .ratings.version import live_specs

    last = current_season()
    games = games_frame(load_schedules(last, refresh=True))
    obs = load_observations(list(range(burn_in_from, last + 1)), "model", refresh=True)
    teams = sorted(set(games.loc[games["season"] >= burn_in_from, "home"]))
    sf, wf = continuity(games[games["season"] >= burn_in_from], playcallers())
    out = {}
    for spec in live_specs():  # each version's game layer weights the channels (ratings-v1.1: ADR-077)
        if spec.ratings_from in out:  # the same parameters, so the same ratings (ratings-v1.5)
            out[spec.version] = out[spec.ratings_from].assign(model_version=spec.version)
            continue
        units, st, layer = load_params("model", spec.params_path)
        luck = json.loads(spec.params_path.read_text())["luck"]
        out[spec.version] = snapshots(games, obs, Engine(teams, units, st, obs, sf, wf), layer, luck, from_season,
                                      burn_in_from, spec.version)
    return out


def ingest_ratings(dry_run: bool, job_key: str | None) -> None:
    """Rebuild rating_snapshots (MarketScope Ratings, the KenPom contract) for 2016 onward from the
    cached play-by-play (2012+ for burn-in) with the frozen parameters in ratings/params.json. Only
    the seasons rebuilt are replaced, so the 2003-15 archive (ingest ratings-archive) stays."""
    from .ratings.design import BURN_IN_FROM, LIKELIHOOD_SEASONS

    for version, frame in _rating_frames(BURN_IN_FROM, min(LIKELIHOOD_SEASONS)).items():
        latest = frame[["season", "week"]].drop_duplicates().iloc[-1]
        print(f"ratings {version}: {len(frame)} snapshots, latest {latest['season']} week {latest['week']}")
        if dry_run:
            continue
        digest = hashlib.sha256(pd.util.hash_pandas_object(frame.round(9).astype(str), index=False).values.tobytes()).hexdigest()[:12]
        suffix = "" if version == "ratings-v1" else f":{version}"
        run_job((job_key + suffix if job_key else None) or f"ratings:{_today()}:{digest}{suffix}", "ratings",
                f"{version} sha:{digest}",
                lambda conn, frame=frame, v=version: _wrote(replace_rating_snapshots(conn, frame, v) + _share_archive(
                    conn, "rating_snapshots", v), frame, "snapshots"))


def _share_archive(conn, table: str, version: str) -> int:
    """The 2003-15 archive of a version that shares another's parameters: a copy of its rows, made once."""
    from .ratings.version import live_specs

    source = next((s.ratings_from for s in live_specs() if s.version == version), None)
    return copy_archive(conn, table, source, version) if source else 0


def _live_news(now: datetime, specs: list) -> pd.DataFrame | None:
    """The current news (ESPN, Sleeper), for the versions that read it: ratings-v1.2 on, and R7's starters."""
    if not any(s.news or s.starter_rule == "R7" for s in specs):
        return None
    from .db import connect
    from .ratings.v1_2_inputs import load_news

    with connect() as conn:
        news = load_news(conn, pd.Timestamp(now))
    print(f"live news: {len(news)} current entries")
    return news


def ingest_ratings_archive(dry_run: bool, job_key: str | None) -> None:
    """Write the 2003-15 ratings archive (MS-076c): the frozen parameters replayed from 2002. Refuses
    unless the extended run's 2016+ ratings match the stored daily run's within the tolerance."""
    from .ratings.archive import ARCHIVE_BURN_IN_FROM, ARCHIVE_SEAM_TOLERANCE, ARCHIVE_SEASONS, archive_rows, seam
    from .ratings.design import BURN_IN_FROM, LIKELIHOOD_SEASONS

    standard = _rating_frames(BURN_IN_FROM, min(LIKELIHOOD_SEASONS))
    extended = _rating_frames(ARCHIVE_BURN_IN_FROM, ARCHIVE_SEASONS[0])
    for version, frame in extended.items():
        check = seam(frame, standard[version])
        archive = archive_rows(frame)
        print(f"ratings archive {version}: {len(archive)} snapshots {ARCHIVE_SEASONS[0]}-{ARCHIVE_SEASONS[-1]}; "
              f"2016+ vs the daily run over {check['rows']} team-weeks: max |dAdjEM| {check['max_abs']:.4f} "
              f"(2016: {check['max_abs_first_season']:.4f}), mean {check['mean_abs']:.5f}, "
              f"{check['rank_changes']} rank changes")
        if check["max_abs"] > ARCHIVE_SEAM_TOLERANCE:
            raise SystemExit(f"seam check failed for {version}: {check['max_abs']:.4f} > {ARCHIVE_SEAM_TOLERANCE}")
        if dry_run:
            continue
        digest = hashlib.sha256(pd.util.hash_pandas_object(archive.round(9).astype(str), index=False).values.tobytes()).hexdigest()[:12]
        run_job((f"{job_key}:{version}" if job_key else None) or f"ratings-archive:{version}:{digest}", "ratings",
                f"{version} archive sha:{digest}",
                lambda conn, a=archive, v=version: _wrote(replace_rating_snapshots(conn, a, v), a, "archive snapshots"))


def ingest_predictions(dry_run: bool, job_key: str | None, horizon_days: int = 8,
                       game_ids: list[str] | None = None) -> None:
    """Live forward test: append estimates from every live version for games kicking off in the next
    `horizon_days` (append-only; the scorecard uses each game's last estimate before kickoff). With
    `game_ids`, only those games: the post-inactives estimate of a kickoff window (kickoff.py, ADR-084)."""
    from .eval.run_benchmarks import prepare
    from .ratings.availability_view import view_rows
    from .ratings.live import build_model, estimates, replay
    from .ratings.provenance import prediction_provenance
    from .ratings.version import live_specs

    now = datetime.now(timezone.utc)
    last = current_season()
    games, sigma, _ = prepare(refresh=True)
    k = games["kickoff_utc"]
    upcoming = games[games["margin"].isna() & (k > now) & (k <= now + pd.Timedelta(days=horizon_days))]
    if game_ids is not None:
        upcoming = upcoming[upcoming["game_id"].isin(game_ids)]
    known = games.loc[games["margin"].notna(), ["game_id", "margin"]]
    # Every live version (ratings-v1's pre-registered forward test, and ratings-v1.1 once adopted: ADR-077).
    news = _live_news(now, live_specs())
    for spec in live_specs():
        model, starters, obs = build_model(games, sigma, refresh={last}, spec=spec,
                                           news=news, now=pd.Timestamp(now))
        through = replay(model, games, obs)
        rows = estimates(model, upcoming, starters).to_dict("records") if len(upcoming) else []
        # What produced these estimates (ADR-074): results known now, play-by-play channels, expected starters.
        prov = prediction_provenance(known, obs, starters, spec=spec)
        print(f"predictions {spec.version}: {len(rows)} upcoming games (state through {through[0]} week {through[1]}); "
              f"inputs {prov['input_sha256'][:12]}, schema {prov['feature_schema_sha256'][:12]}")
        # Who is missing and what each absence adds to the estimate (MS-061): the terms of "absences" and "qb".
        # ratings-v1.2's terms are memory-matched and not broken down yet (it isn't shown, ADR-085).
        view = view_rows(model, games, upcoming, starters, spec, refresh={last}) if rows and not spec.memory else []
        print(f"availability view {spec.version}: {len(view)} players, {sum(r['significant'] for r in view)} significant")
        if dry_run or not rows:
            continue
        suffix = "" if spec.version == "ratings-v1" else f":{spec.version}"
        ids = [r["game_id"] for r in rows]

        def write(conn, rows=rows, v=spec.version, prov=prov, view=view, ids=ids):
            kind = "scheduled"
            if game_ids is not None:  # a kickoff window's post-inactives estimate (ADR-084)
                kind = "post_inactives"
                done = post_inactives_done(conn, v, ids)  # a retry after a partial run writes each version once
                rows = [r for r in rows if r["game_id"] not in done]
            n = insert_predictions(conn, rows, v, now, prov, estimate_kind=kind)
            m = replace_game_availability(conn, v, ids, view, now)
            return n, f"appended {n} {kind} estimates; {m} availability rows"
        default = f"predictions:{now:%Y-%m-%dT%H}" if game_ids is None else f"predictions:window:{now:%Y-%m-%dT%H:%M}"
        run_job((job_key + suffix if job_key else None) or f"{default}{suffix}", "predictions", spec.version, write)


def ingest_projections(dry_run: bool, job_key: str | None, history_sims: int = 2000) -> None:
    """Season projections (MS-034): replay the shown version (ratings-v1.1 once adopted, ADR-077) and
    simulate every season from 2016 before week 1 and after each completed regular-season week (10,000
    seasons for the current one, 2,000 for history), then replace season_projections for that version."""
    from .eval.run_benchmarks import prepare
    from .ratings.design import LIKELIHOOD_SEASONS
    from .ratings.live import build_model
    from .ratings.project import LIVE_SIMS, load_sim_params, season_projections
    from .ratings.version import shown_spec

    last = current_season()
    spec = shown_spec()  # the version the site shows (ADR-077)
    games, sigma, _ = prepare(refresh=True)
    now = datetime.now(timezone.utc)
    model, _, obs = build_model(games, sigma, refresh={last}, spec=spec, news=_live_news(now, [spec]),
                                now=pd.Timestamp(now))
    scale = load_sim_params(spec)["game_scale"]
    seasons = set(range(min(LIKELIHOOD_SEASONS), last + 1))
    frame = season_projections(model, games, obs, seasons, history_sims, scale, include_unobserved_finals=True,
                               latest_sims=LIVE_SIMS)
    latest = frame[["season", "week"]].drop_duplicates().iloc[-1]
    print(f"projections: {len(frame)} rows, latest {latest['season']} week {latest['week']}")
    if dry_run:
        return
    digest = hashlib.sha256(pd.util.hash_pandas_object(
        frame.drop(columns=["win_dist"]).round(9).astype(str), index=False).values.tobytes()).hexdigest()[:12]
    run_job(job_key or f"projections:{_today()}:{digest}", "projections", f"{spec.version} sha:{digest}",
            lambda conn: _wrote(replace_season_projections(conn, frame, spec.version) + _share_archive(
                conn, "season_projections", spec.version), frame, "projections"))


def ingest_projections_archive(dry_run: bool, job_key: str | None, sims: int = 2000) -> None:
    """Season projections for the 2003-15 archive (MS-076d): the shown version's unit filters replayed
    from 2002 (archive.ArchiveRatings: no QB or availability terms, like the archive's ratings),
    simulated before week 1 and after every regular-season week. Writes only 2003-15."""
    from .eval.run_benchmarks import prepare
    from .ratings.archive import ARCHIVE_BURN_IN_FROM, ARCHIVE_SEASONS, archive_model
    from .ratings.observations import load_observations
    from .ratings.project import load_sim_params, season_projections
    from .ratings.version import shown_spec

    spec = shown_spec()
    games, sigma, _ = prepare()
    games = games[games["season"] <= ARCHIVE_SEASONS[-1]]
    obs = load_observations(list(range(ARCHIVE_BURN_IN_FROM, ARCHIVE_SEASONS[-1] + 1)), "model")
    model = archive_model(games, obs, spec, sigma)
    frame = season_projections(model, games, obs, set(ARCHIVE_SEASONS), sims, load_sim_params(spec)["game_scale"],
                               burn_in_from=ARCHIVE_BURN_IN_FROM)
    frame = frame[frame["season"].isin(ARCHIVE_SEASONS)]
    per = frame.groupby(["season", "week"]).size()
    if set(frame["season"]) != set(ARCHIVE_SEASONS) or (per != 32).any():
        raise SystemExit("projections archive incomplete: every season and 32 teams per week expected")
    print(f"projections archive {spec.version}: {len(frame)} rows, {len(per)} season-weeks "
          f"{ARCHIVE_SEASONS[0]}-{ARCHIVE_SEASONS[-1]}")
    if dry_run:
        return
    digest = hashlib.sha256(pd.util.hash_pandas_object(
        frame.drop(columns=["win_dist"]).round(9).astype(str), index=False).values.tobytes()).hexdigest()[:12]
    run_job(job_key or f"projections-archive:{digest}", "projections", f"{spec.version} archive sha:{digest}",
            lambda conn: _wrote(replace_season_projections(conn, frame, spec.version), frame, "projections"))


def ingest_model_runs(dry_run: bool, job_key: str | None) -> None:
    """Load the committed evaluation records (reports/model_runs/*.json) into model_runs (idempotent)."""
    import json
    from pathlib import Path

    paths = sorted((Path(__file__).resolve().parents[2] / "reports" / "model_runs").glob("*.json"))
    runs = [json.loads(p.read_text()) for p in paths]
    print(f"model runs: {len(runs)} committed records")
    if dry_run or not runs:
        return
    digest = hashlib.sha256("".join(p.read_text() for p in paths).encode()).hexdigest()[:12]
    run_job(job_key or f"model-runs:{digest}", "model-runs", f"records sha:{digest}",
            lambda conn: (sum(upsert_model_run(conn, r) for r in runs), f"{len(runs)} records"))


def ingest_player_values(dry_run: bool, job_key: str | None) -> None:
    """nfl_player_values (MS-106, ADR-127): season values 2016-25 from the committed file; the current season's
    season value to date and current value as of now, from the frozen inputs (player_values_ms106.json) and this
    season's box scores. Every row is replaced each run (MS-067b's forecast rows included)."""
    from psycopg.types.json import Jsonb

    from .eval.run_benchmarks import prepare
    from .ratings.player_value import player_positions
    from .ratings.player_values_ms106 import FROZEN_FILE, SEASON_FILE, live_rows, load, season_file_rows
    from .ratings.qb import player_names

    now = datetime.now(timezone.utc)
    names = player_names()
    games, _, _ = prepare()
    season = load()["season"]
    srows = season_file_rows(names)
    live_season, current = live_rows(now, games, player_positions(), names, refresh={season})
    print(f"player values: {len(srows)} season rows (2016-25), {len(live_season)} season-to-date and "
          f"{len(current)} current rows ({season})")
    if dry_run:
        return
    cols = ["gsis_id", "season", "kind", "player_name", "position_group", "team", "plays", "games", "points_per_game",
            "war", "rank_in_group", "quality_per_play", "expected_plays", "components", "model", "as_of"]

    def num(x):
        return None if x is None or pd.isna(x) else float(x)

    def tuples(df: pd.DataFrame, kind: str):
        for r in df.itertuples(index=False):
            comps = r.components if isinstance(r.components, dict) and r.components else None
            yield (r.player, int(r.season), kind, r.name, r.group, r.team if isinstance(r.team, str) else None,
                   int(r.plays), int(r.games), float(r.ppg), num(r.war), None if pd.isna(r.rank) else int(r.rank),
                   num(r.quality), num(getattr(r, "expected_plays", None)),
                   None if comps is None else Jsonb(comps), "MS-106", now)

    def write(conn):
        with conn.cursor() as cur:
            cur.execute("DELETE FROM nfl_player_values")
            sql = f"INSERT INTO nfl_player_values ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
            cur.executemany(sql, list(tuples(srows, "season")) + list(tuples(live_season, "season"))
                            + list(tuples(current, "current")))
        return len(srows) + len(live_season) + len(current), f"{len(current)} current rows"

    digest = hashlib.sha256(SEASON_FILE.read_bytes() + FROZEN_FILE.read_bytes()).hexdigest()[:12]
    run_job(job_key or f"player-values:{now:%Y-%m-%d}:ms106", "player-values", f"files sha:{digest}", write)


def ingest_advanced_stats(seasons: list[int], dry_run: bool, job_key: str | None) -> None:
    """nfl_advanced_stats (MS-160, MS-161, ADR-168 and 169): the asked seasons, plus any season since 2016 the table
    doesn't hold with routes yet, so the first run fills the past by itself. A season nflverse hasn't published leaves
    its rows alone."""
    from psycopg.types.json import Jsonb

    from .advanced_stats import FIRST_SEASON, build

    if not dry_run:
        with connect() as conn:
            held = {r[0] for r in conn.execute("SELECT DISTINCT season FROM nfl_advanced_stats "
                                                "WHERE role = 'receiving' AND metrics ? 'routes'").fetchall()}
        seasons = sorted(set(seasons) | (set(range(FIRST_SEASON, max(seasons) + 1)) - held))
    rows = build(seasons)
    built = sorted({r["season"] for r in rows})
    print(f"advanced stats: {len(rows)} rows, seasons {built}")
    if dry_run:
        return
    now = datetime.now(timezone.utc)
    cols = ["gsis_id", "season", "role", "player_name", "position", "team", "games", "volume", "metrics", "as_of"]

    def write(conn):
        with conn.cursor() as cur:
            cur.execute("DELETE FROM nfl_advanced_stats WHERE season = ANY(%s)", (built,))
            cur.executemany(f"INSERT INTO nfl_advanced_stats ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                            [tuple(r[c] for c in cols[:8]) + (Jsonb(r["metrics"]), now) for r in rows])
        return len(rows), f"wrote {len(rows)} rows, seasons {built}"

    run_job(job_key or f"advanced-stats:{now:%Y-%m-%d}", "advanced-stats", f"nflreadpy {nfl.__version__}", write)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="dataset", required=True)
    for name in ("schedules", "team-stats", "snaps", "injuries", "coaching", "context", "weather", "ratings",
                 "ratings-archive", "predictions", "model-runs", "projections", "projections-archive", "news",
                 "player-values", "advanced-stats"):
        p = sub.add_parser(name)
        p.add_argument("--seasons", default="current")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--job-key")
        if name == "team-stats":
            p.add_argument("--refresh", action="store_true", help="re-download play-by-play before aggregating")
        if name == "snaps":
            p.add_argument("--check", action="store_true", help="only check that snap counts still arrive (reads the database)")
        if name == "predictions":
            p.add_argument("--games", help="comma-separated game ids (the post-inactives estimate of a window)")
        if name == "news":
            p.add_argument("--sources", default="espn", help="espn, sleeper or espn,sleeper (Sleeper: once a day)")
        if name == "weather":
            p.add_argument("--recent", action="store_true", help="only games from 10 days ago to 8 days ahead")
    args = parser.parse_args()
    seasons = parse_seasons(args.seasons)
    if args.dataset == "schedules":
        ingest_schedules(seasons, args.dry_run, args.job_key)
    elif args.dataset == "team-stats":
        ingest_team_stats(seasons, args.refresh, args.dry_run, args.job_key)
    elif args.dataset == "snaps":
        check_snaps(seasons) if args.check else ingest_snaps(seasons, args.dry_run, args.job_key)
    elif args.dataset == "coaching":
        ingest_coaching(args.dry_run, args.job_key)
    elif args.dataset == "context":
        ingest_context(args.dry_run, args.job_key)
    elif args.dataset == "ratings":
        ingest_ratings(args.dry_run, args.job_key)
    elif args.dataset == "ratings-archive":
        ingest_ratings_archive(args.dry_run, args.job_key)
    elif args.dataset == "predictions":
        ingest_predictions(args.dry_run, args.job_key, game_ids=args.games.split(",") if args.games else None)
    elif args.dataset == "projections":
        ingest_projections(args.dry_run, args.job_key)
    elif args.dataset == "projections-archive":
        ingest_projections_archive(args.dry_run, args.job_key)
    elif args.dataset == "model-runs":
        ingest_model_runs(args.dry_run, args.job_key)
    elif args.dataset == "news":
        ingest_news(args.sources.split(","), args.dry_run, args.job_key)
    elif args.dataset == "player-values":
        ingest_player_values(args.dry_run, args.job_key)
    elif args.dataset == "advanced-stats":
        ingest_advanced_stats(seasons, args.dry_run, args.job_key)
    elif args.dataset == "weather":
        ingest_weather(seasons, args.recent, args.dry_run, args.job_key)
    else:
        ingest_injuries(seasons, args.dry_run, args.job_key)


if __name__ == "__main__":
    main()
