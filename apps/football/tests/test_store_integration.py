"""Integration tests against the migrated test database (TEST_DATABASE_URL; must contain 'test').
Migrations are applied by the TypeScript migrator (`pnpm db:migrate`), never by Python."""

import os
import uuid
from datetime import datetime, timezone

import psycopg
import pytest

from marketscope_football.db import claim_run, fail_run, finish_run
from marketscope_football.linker import LinkResult
from marketscope_football.store import apply_links, upsert_games, upsert_teams

URL = os.environ.get("TEST_DATABASE_URL", "postgres://localhost:5432/marketscope_test")
assert "test" in URL.rsplit("/", 1)[-1], "refusing to run against a non-test database"


@pytest.fixture
def conn():
    try:
        c = psycopg.connect(URL, connect_timeout=5)
    except psycopg.OperationalError:
        pytest.skip("test database unavailable")
    c.execute("TRUNCATE model_predictions, model_runs, rating_snapshots, nfl_game_context, nfl_weather_forecasts, nfl_coaching_staff, nfl_injury_reports, nfl_player_game_snaps, nfl_team_game_stats, nfl_games, nfl_teams, nfl_ingest_runs, nfl_news_status, nfl_news_polls, events RESTART IDENTITY CASCADE")
    c.commit()
    yield c
    c.rollback()
    c.close()


TEAMS = [
    {"abbr": a, "franchise": a, "full_name": n, "nickname": n.split()[-1], "conference": "NFC",
     "division": "NFC West", "odds_api_name": n}
    for a, n in [("LA", "Los Angeles Rams"), ("SF", "San Francisco 49ers")]
]


def game(**overrides):
    row = {c: None for c in [
        "home_rest_days", "away_rest_days", "home_score", "away_score", "overtime", "stadium_id", "stadium", "roof",
        "surface", "observed_temp_f", "observed_wind_mph", "referee", "home_coach", "away_coach", "home_qb_id",
        "away_qb_id", "nflverse_close_home_spread", "nflverse_close_total", "nflverse_close_home_moneyline",
        "nflverse_close_away_moneyline"]}
    row.update(game_id="2026_01_SF_LA", season=2026, game_type="REG", week=1,
               kickoff_utc=datetime(2026, 9, 11, 0, 35, tzinfo=timezone.utc), home_team="LA", away_team="SF",
               neutral_site=True, division_game=True)
    row.update(overrides)
    return row


def test_claim_is_idempotent_and_failed_runs_are_reclaimed(conn):
    first = claim_run(conn, "schedules:test", "schedules")
    assert first.status == "claimed"
    assert claim_run(conn, "schedules:test", "schedules").status == "in-progress"
    fail_run(conn, first.run_id, "boom")
    again = claim_run(conn, "schedules:test", "schedules")
    assert again.status == "claimed" and again.run_id == first.run_id
    finish_run(conn, again.run_id, 3, "v")
    assert claim_run(conn, "schedules:test", "schedules").status == "already-completed"
    assert conn.execute("SELECT attempt, rows_upserted FROM nfl_ingest_runs").fetchone() == (2, 3)


def test_final_observed_at_only_stamps_games_we_saw_become_final(conn):
    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_score=7, away_score=27)])  # already final at first sight
    assert conn.execute("SELECT final_observed_at FROM nfl_games").fetchone()[0] is None
    upsert_games(conn, [game(game_id="2026_09_LA_SF", home_team="SF", away_team="LA")])  # future game
    upsert_games(conn, [game(game_id="2026_09_LA_SF", home_team="SF", away_team="LA", home_score=20, away_score=17)])
    stamped = conn.execute("SELECT final_observed_at FROM nfl_games WHERE game_id = '2026_09_LA_SF'").fetchone()[0]
    assert stamped is not None
    upsert_games(conn, [game(game_id="2026_09_LA_SF", home_team="SF", away_team="LA", home_score=20, away_score=17)])
    assert conn.execute("SELECT final_observed_at FROM nfl_games WHERE game_id = '2026_09_LA_SF'").fetchone()[0] == stamped


def test_apply_links_moves_and_clears(conn):
    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(), game(game_id="2026_09_LA_SF", home_team="SF", away_team="LA")])
    e1, e2 = str(uuid.uuid4()), str(uuid.uuid4())
    for e in (e1, e2):
        conn.execute("""INSERT INTO events (id, provider_event_id, sport_key, season, home_team, away_team, commence_time_utc)
                        VALUES (%s, %s, 'americanfootball_nfl', 2026, 'x', 'y', now())""", (e, e))
    apply_links(conn, LinkResult(links=[("2026_01_SF_LA", e1)]))
    apply_links(conn, LinkResult(links=[("2026_09_LA_SF", e1), ("2026_01_SF_LA", e2)]))
    got = dict(conn.execute("SELECT game_id, event_id::text FROM nfl_games").fetchall())
    assert got == {"2026_09_LA_SF": e1, "2026_01_SF_LA": e2}
    apply_links(conn, LinkResult(links=[]))
    assert conn.execute("SELECT count(event_id) FROM nfl_games").fetchone()[0] == 0


def test_team_game_stats_replace_a_season_and_only_final_games_qualify(conn):
    from test_team_stats import frame, play

    from marketscope_football.store import final_game_ids, replace_team_game_stats
    from marketscope_football.team_stats import team_game_stats

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(game_id="2025_01_SF_LA", season=2025), game(game_id="2025_02_SF_LA", season=2025, week=2)])
    conn.execute("UPDATE nfl_games SET home_score = 20, away_score = 17 WHERE game_id = '2025_01_SF_LA'")
    assert final_game_ids(conn, [2025]) == {"2025_01_SF_LA"}

    rows = team_game_stats(frame([play(1, epa=0.5)])).to_dicts()
    assert replace_team_game_stats(conn, 2025, rows, "v1") == 2
    assert replace_team_game_stats(conn, 2025, rows, "v2") == 2  # a rerun replaces, never duplicates
    got = conn.execute(
        "SELECT team, plays, epa_per_play, epa_per_dropback, stats_version FROM nfl_team_game_stats ORDER BY team"
    ).fetchall()
    assert got == [("LA", 1, 0.5, None, "v2"), ("SF", 0, None, None, "v2")]


def test_injury_snapshots_append_live_changes_and_link_the_game(conn):
    from datetime import timedelta

    from test_availability import injury, rows

    from marketscope_football.availability import plan_injury_changes
    from marketscope_football.store import apply_injury_plan, latest_injury_rows, team_kickoffs

    upsert_teams(conn, TEAMS)
    kickoff = datetime(2026, 9, 11, 0, 35, tzinfo=timezone.utc)
    upsert_games(conn, [game(kickoff_utc=kickoff)])
    games = team_kickoffs(conn, [2026])
    assert games[(2026, 1, "SF")] == ("2026_01_SF_LA", kickoff)

    def fetch(status: str, at: datetime) -> None:
        fetched = rows(injury(week=1, team="SF", report_status=status))
        plan = plan_injury_changes(fetched, latest_injury_rows(conn, [2026]), {k: v[1] for k, v in games.items()}, at)
        apply_injury_plan(conn, plan, {k: v[0] for k, v in games.items()})

    fetch("Questionable", kickoff - timedelta(days=2))
    fetch("Questionable", kickoff - timedelta(days=1))  # unchanged: touch
    fetch("Out", kickoff - timedelta(hours=20))  # change: new live row
    fetch("Questionable", kickoff + timedelta(hours=1))  # after kickoff: frozen
    got = conn.execute(
        """SELECT report_status, game_id, first_seen_at = last_seen_at FROM nfl_injury_reports
           ORDER BY first_seen_at"""
    ).fetchall()
    assert got == [("Questionable", "2026_01_SF_LA", False), ("Out", "2026_01_SF_LA", True)]


def test_snaps_replace_a_season_and_skip_unknown_games(conn):
    from marketscope_football.store import replace_snaps

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game()])
    base = {"season": 2026, "week": 1, "gsis_id": "00-1", "player": "A", "position": "WR", "team": "LA",
            "offense_snaps": 50, "offense_pct": 0.8, "defense_snaps": 0, "defense_pct": 0.0, "st_snaps": 3,
            "st_pct": 0.1}
    snaps = [{"game_id": "2026_01_SF_LA", "pfr_player_id": "PA", **base},
             {"game_id": "2026_09_XX_YY", "pfr_player_id": "PA", **base}]
    snaps = [{k: r[k] for k in ["game_id", "season", "week", "pfr_player_id", *base.keys() - {"season", "week"}]}
             for r in snaps]
    assert replace_snaps(conn, 2026, snaps) == 1
    assert replace_snaps(conn, 2026, snaps) == 1
    assert conn.execute("SELECT count(*) FROM nfl_player_game_snaps").fetchone()[0] == 1


def test_snap_progress_finds_the_first_game_still_waiting(conn):
    from marketscope_football.store import replace_snaps, snap_progress

    week = [datetime(2026, 9, d, 17, 0, tzinfo=timezone.utc) for d in (6, 13, 20, 27)]
    upsert_teams(conn, TEAMS)
    assert snap_progress(conn, [2026]) == (None, None)  # nothing played
    scores = [(20, 17)] * 3 + [(None, None)]  # the fourth game isn't final
    upsert_games(conn, [game(game_id=f"2026_0{i + 1}_SF_LA", week=i + 1, kickoff_utc=k, home_score=h, away_score=a)
                        for i, (k, (h, a)) in enumerate(zip(week, scores))])
    assert snap_progress(conn, [2026]) == (None, week[0])
    row = {"game_id": "2026_02_SF_LA", "season": 2026, "week": 2, "pfr_player_id": "PA", "gsis_id": "00-1", "player": "A",
           "position": "WR", "team": "LA", "offense_snaps": 50, "defense_snaps": 0, "st_snaps": 3}
    replace_snaps(conn, 2026, [row])
    assert snap_progress(conn, [2026]) == (week[1], week[2])  # one missing older game doesn't matter
    replace_snaps(conn, 2026, [row, row | {"game_id": "2026_03_SF_LA", "week": 3}])
    assert snap_progress(conn, [2026]) == (week[2], None)


def test_coaching_staff_replaces_the_table(conn):
    from marketscope_football.store import replace_coaching_staff

    upsert_teams(conn, TEAMS)
    base = {"season": "2026", "team": "LA", "role": "HC", "coach_id": "Sean_McVay", "coach_name": "Sean McVay",
            "from_week": "1", "to_week": "18", "offense_playcaller": "True", "defense_playcaller": "False",
            "source_url": "nflverse", "playcaller_basis": "list", "playcaller_source_url": "https://example.org"}
    assert replace_coaching_staff(conn, [base]) == 1
    assert replace_coaching_staff(conn, [base, {**base, "role": "OC", "coach_id": "X", "coach_name": "X",
                                                "offense_playcaller": "False", "playcaller_basis": ""}]) == 2
    got = conn.execute("SELECT role, offense_playcaller, playcaller_basis FROM nfl_coaching_staff ORDER BY role").fetchall()
    assert got == [("HC", True, "list"), ("OC", False, None)]


def test_weather_upsert_is_idempotent(conn):
    from marketscope_football.store import upsert_weather

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game()])
    row = {"game_id": "2026_01_SF_LA", "lead_days": 1, "forecast_hour_utc": datetime(2026, 9, 11, 0, tzinfo=timezone.utc),
           "temperature_f": 70.0, "wind_mph": 5.0, "gust_mph": 9.0, "precip_in": 0.0, "source": "test"}
    upsert_weather(conn, [row])
    upsert_weather(conn, [{**row, "wind_mph": 6.5}])
    assert conn.execute("SELECT count(*), max(wind_mph) FROM nfl_weather_forecasts").fetchone() == (1, 6.5)


def test_rating_snapshots_replace_one_model_version(conn):
    from marketscope_football.store import RATING_COLUMNS, replace_rating_snapshots
    import pandas as pd

    upsert_teams(conn, TEAMS)
    row = {c: 0.0 for c in RATING_COLUMNS}
    row.update(model_version="kalman-v0", season=2026, week=5, sos=None, remaining_sos=None)
    for c in ("adj_em_rank", "adj_o_rank", "adj_d_rank", "adj_st_rank", "adj_pace_rank", "luck_rank", "games", "wins",
              "losses", "ties", "points_for", "points_against", "return_td_diff", "remaining_games"):
        row[c] = 1
    row["sos_rank"] = None
    frame = pd.DataFrame([{**row, "team": "LA", "adj_em": 3.5}, {**row, "team": "SF", "adj_em": -3.5}])
    assert replace_rating_snapshots(conn, frame, "kalman-v0") == 2
    assert replace_rating_snapshots(conn, frame.iloc[[0]], "kalman-v0") == 1
    rows = conn.execute("SELECT team, adj_em, sos FROM rating_snapshots ORDER BY team").fetchall()
    assert rows == [("LA", 3.5, None)]
    # Only the seasons a frame covers are replaced: an archive season survives the daily rebuild.
    assert replace_rating_snapshots(conn, frame.assign(season=2010), "kalman-v0") == 2
    assert replace_rating_snapshots(conn, frame.iloc[[1]], "kalman-v0") == 1
    rows = conn.execute("SELECT season, team FROM rating_snapshots ORDER BY season, team").fetchall()
    assert rows == [(2010, "LA"), (2010, "SF"), (2026, "SF")]


def _versions(conn, table):
    """Each stored row's physical identity: it changes if and only if the row was rewritten."""
    return dict(conn.execute(f"SELECT season, min(ctid::text || '/' || xmin::text) FROM {table} GROUP BY season").fetchall())


def _rating_frame(seasons):
    from marketscope_football.store import RATING_COLUMNS
    import pandas as pd

    row = {c: (1 if c.endswith("_rank") or c in ("games", "wins", "losses", "ties", "points_for", "points_against",
                                                 "return_td_diff", "remaining_games") else 0.25) for c in RATING_COLUMNS}
    row.update(model_version="kalman-v0", week=5, sos=None)
    return pd.DataFrame([{**row, "season": s, "team": t} for s in seasons for t in ("LA", "SF")])


def test_rating_snapshots_write_only_the_seasons_that_changed(conn):
    """MS-101: decided by content, season by season."""
    from marketscope_football.store import replace_rating_snapshots

    upsert_teams(conn, TEAMS)
    frame = _rating_frame([2024, 2025, 2026])
    assert replace_rating_snapshots(conn, frame, "kalman-v0") == 6
    conn.commit()
    before = _versions(conn, "rating_snapshots")

    # The same content, in another row order and with another CPU's rounding: nothing is written.
    noisy = frame.iloc[::-1].assign(adj_em=0.25 + 5e-14)
    assert replace_rating_snapshots(conn, noisy, "kalman-v0") == 0
    conn.commit()
    assert _versions(conn, "rating_snapshots") == before

    # One changed value rewrites its season only.
    changed = frame.copy()
    changed.loc[changed["season"].eq(2025) & changed["team"].eq("SF"), "adj_em"] = 0.2501
    assert replace_rating_snapshots(conn, changed, "kalman-v0") == 2
    conn.commit()
    after = _versions(conn, "rating_snapshots")
    assert {s for s in after if after[s] != before[s]} == {2025}
    assert conn.execute("SELECT adj_em FROM rating_snapshots WHERE season = 2025 AND team = 'SF'").fetchone() == (0.2501,)

    # A value that appears or disappears is a change, and so is a new week.
    filled = changed.copy()
    filled.loc[filled["season"].eq(2024), "sos"] = 0.0
    assert replace_rating_snapshots(conn, filled, "kalman-v0") == 2
    import pandas as pd
    week6 = pd.concat([filled, filled[filled["season"].eq(2026)].assign(week=6)])
    assert replace_rating_snapshots(conn, week6, "kalman-v0") == 4


def test_rating_snapshots_add_and_drop_whole_seasons_within_the_range(conn):
    from marketscope_football.store import replace_rating_snapshots

    upsert_teams(conn, TEAMS)
    replace_rating_snapshots(conn, _rating_frame([2010]), "kalman-v0")  # the archive: outside the daily range
    replace_rating_snapshots(conn, _rating_frame([2024, 2025]), "kalman-v0")
    seasons = lambda: [r[0] for r in conn.execute("SELECT DISTINCT season FROM rating_snapshots ORDER BY 1")]  # noqa: E731
    assert replace_rating_snapshots(conn, _rating_frame([2024, 2025, 2026]), "kalman-v0") == 2
    assert seasons() == [2010, 2024, 2025, 2026]
    assert replace_rating_snapshots(conn, _rating_frame([2024, 2026]), "kalman-v0") == 0  # 2025 no longer built
    assert seasons() == [2010, 2024, 2026]


def test_predictions_are_append_only_and_must_precede_kickoff(conn):
    from marketscope_football.store import insert_predictions

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_score=None, away_score=None)])
    kick = datetime(2026, 9, 11, 0, 35, tzinfo=timezone.utc)
    row = {"game_id": "2026_01_SF_LA", "kickoff_utc": kick, "home_team": "LA", "away_team": "SF", "expected_margin": 2.5,
           "expected_total": 45.0, "home_score": 23.75, "away_score": 21.25, "p_home": 0.58, "home_qb": "00-1",
           "away_qb": "00-2", "home_qb_p": 1.0, "away_qb_p": 0.637, "contributions": {"ratings": 2.2, "home": 0.3}}
    t1, t2 = datetime(2026, 9, 9, 13, tzinfo=timezone.utc), datetime(2026, 9, 10, 13, tzinfo=timezone.utc)
    insert_predictions(conn, [row], "ratings-v1", t1)
    insert_predictions(conn, [{**row, "expected_margin": 1.0}], "ratings-v1", t2)
    insert_predictions(conn, [{**row, "expected_margin": 9.9}], "ratings-v1", t1)  # same key: ignored, never updated
    rows = conn.execute("SELECT predicted_at, expected_margin, contributions->>'home' FROM model_predictions ORDER BY 1").fetchall()
    assert [(r[1], r[2]) for r in rows] == [(2.5, "0.3"), (1.0, "0.3")]
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_predictions(conn, [row], "ratings-v1", kick)  # at or after kickoff
    conn.rollback()


def test_predictions_record_their_provenance(conn):
    from marketscope_football.store import insert_predictions

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_score=None, away_score=None)])
    kick = datetime(2026, 9, 11, 0, 35, tzinfo=timezone.utc)
    row = {"game_id": "2026_01_SF_LA", "kickoff_utc": kick, "home_team": "LA", "away_team": "SF", "expected_margin": 2.5,
           "expected_total": None, "home_score": None, "away_score": None, "p_home": 0.58, "home_qb": None,
           "away_qb": None, "home_qb_p": None, "away_qb_p": None, "contributions": {"ratings": 2.5}}
    prov = {"params_sha256": "p" * 64, "feature_schema_sha256": "f" * 64, "code_sha": "c" * 40, "input_sha256": "i" * 64}
    insert_predictions(conn, [row], "ratings-v1", datetime(2026, 9, 9, 13, tzinfo=timezone.utc), prov)
    insert_predictions(conn, [row], "ratings-v1", datetime(2026, 9, 10, 13, tzinfo=timezone.utc))  # older callers
    got = conn.execute("""SELECT params_sha256, feature_schema_sha256, code_sha, input_sha256
                          FROM model_predictions ORDER BY predicted_at""").fetchall()
    assert got == [("p" * 64, "f" * 64, "c" * 40, "i" * 64), (None, None, None, None)]


def test_model_runs_allow_one_test_per_version(conn):
    from marketscope_football.store import upsert_model_run

    run = {"model_version": "ratings-v1", "run_kind": "test", "seasons": "2025", "games": 285,
           "metrics": {"ratings-v1": {"margin_mae": 10.06, "total_mae": None}}, "params_sha256": "abc", "code_sha": "def",
           "notes": None, "ran_at": "2026-10-18T18:30:06+00:00"}
    assert upsert_model_run(conn, run) == 1
    assert upsert_model_run(conn, run) == 0  # the same record again: no-op
    with pytest.raises(psycopg.errors.UniqueViolation):
        upsert_model_run(conn, {**run, "ran_at": "2026-10-19T00:00:00+00:00"})  # a second test of the same version
    conn.rollback()


def test_season_projections_replace_one_model_version_and_check_probabilities(conn):
    from marketscope_football.store import replace_season_projections
    import pandas as pd

    upsert_teams(conn, TEAMS)
    row = {"season": 2026, "week": 6, "sims": 10000, "games_played": 90, "strength": 2.5, "mean_wins": 10.4,
           "win_dist": [0.0] * 10 + [0.5, 0.5] + [0.0] * 6, "playoff_p": 0.8, "division_p": 0.5, "seed1_p": 0.2,
           "conf_p": 0.15, "sb_p": 0.08}
    frame = pd.DataFrame([{**row, "team": "LA"}, {**row, "team": "SF", "playoff_p": 0.3}])
    assert replace_season_projections(conn, frame, "ratings-v1") == 2
    assert replace_season_projections(conn, frame.iloc[[1]], "ratings-v1") == 1
    rows = conn.execute("SELECT team, playoff_p, win_dist->>10 FROM season_projections").fetchall()
    assert rows == [("SF", 0.3, "0.5")]
    with pytest.raises(psycopg.errors.CheckViolation):
        replace_season_projections(conn, frame.assign(sb_p=1.5), "ratings-v1")
    conn.rollback()


def test_season_projections_replace_only_the_seasons_in_the_frame(conn):
    """The daily rebuild (2016+) leaves the 2003-15 archive alone, and the archive leaves 2016+ (MS-076d)."""
    from marketscope_football.store import replace_season_projections
    import pandas as pd

    upsert_teams(conn, TEAMS)
    row = {"week": 6, "sims": 2000, "games_played": 90, "strength": 2.5, "mean_wins": 10.4, "win_dist": [1.0],
           "playoff_p": 0.8, "division_p": 0.5, "seed1_p": 0.2, "conf_p": 0.15, "sb_p": 0.08, "team": "LA"}
    replace_season_projections(conn, pd.DataFrame([{**row, "season": 2007}]), "ratings-v1.1")
    replace_season_projections(conn, pd.DataFrame([{**row, "season": 2016}, {**row, "season": 2026}]), "ratings-v1.1")
    replace_season_projections(conn, pd.DataFrame([{**row, "season": 2016, "sb_p": 0.5}]), "ratings-v1.1")
    rows = conn.execute("SELECT season, sb_p FROM season_projections ORDER BY season").fetchall()
    assert rows == [(2007, 0.08), (2016, 0.5), (2026, 0.08)]
    conn.rollback()


def test_season_projections_write_only_the_seasons_that_changed(conn):
    from marketscope_football.store import replace_season_projections
    import pandas as pd

    upsert_teams(conn, TEAMS)
    row = {"week": 6, "sims": 2000, "games_played": 90, "strength": 2.5, "mean_wins": 10.4, "win_dist": [0.0, 0.25, 0.75],
           "playoff_p": 0.8, "division_p": 0.5, "seed1_p": 0.2, "conf_p": 0.15, "sb_p": 0.08, "team": "LA"}
    old, new = {**row, "season": 2025}, {**row, "season": 2026}
    assert replace_season_projections(conn, pd.DataFrame([old, new]), "ratings-v1.1") == 2
    conn.commit()
    before = _versions(conn, "season_projections")
    assert replace_season_projections(conn, pd.DataFrame([old, new]), "ratings-v1.1") == 0
    # The win distribution counts too, though it is stored as JSON.
    assert replace_season_projections(conn, pd.DataFrame([old, {**new, "win_dist": [0.0, 0.3, 0.7]}]), "ratings-v1.1") == 1
    conn.commit()
    after = _versions(conn, "season_projections")
    assert {s for s in after if after[s] != before[s]} == {2026}
    assert conn.execute("SELECT win_dist FROM season_projections WHERE season = 2026").fetchone() == ([0.0, 0.3, 0.7],)


def test_play_by_play_starters_fill_both_sides_by_franchise_and_only_change_what_differs(conn):
    from marketscope_football.store import update_game_starters

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_qb_id="PROJECTED", away_qb_id="SFQB")])
    rows = [{"game_id": "2026_01_SF_LA", "team": "LA", "starter_id": "LAQB"},
            {"game_id": "2026_01_SF_LA", "team": "SF", "starter_id": "SFQB"},
            {"game_id": "2026_99_XX_YY", "team": "LA", "starter_id": "NOGAME"}]
    assert update_game_starters(conn, rows) == 2
    assert update_game_starters(conn, rows) == 0  # nothing changed
    got = conn.execute("SELECT home_qb_id, home_starter_qb_id, away_starter_qb_id FROM nfl_games").fetchone()
    assert got == ("PROJECTED", "LAQB", "SFQB")  # the schedule field is kept as published


def test_game_availability_replaces_one_versions_rows_for_the_games_it_estimates(conn):
    from marketscope_football.store import AVAILABILITY_COLS, replace_game_availability

    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_score=None, away_score=None)])
    row = dict.fromkeys(AVAILABILITY_COLS)
    row.update({"game_id": "2026_01_SF_LA", "team": "LA", "player_id": "00-1", "player_name": "A Player", "unit": "ol",
                "p_miss": 1.0, "impact": -0.7, "in_model": True, "significant": True, "recent_share": float("nan")})
    t1, t2 = datetime(2026, 9, 9, 13, tzinfo=timezone.utc), datetime(2026, 9, 10, 13, tzinfo=timezone.utc)
    assert replace_game_availability(conn, "ratings-v1.1", ["2026_01_SF_LA"], [row], t1) == 1
    replace_game_availability(conn, "ratings-v1", ["2026_01_SF_LA"], [row], t1)
    replace_game_availability(conn, "ratings-v1.1", ["2026_01_SF_LA"], [{**row, "impact": -0.5}], t2)
    got = conn.execute("""SELECT model_version, impact, predicted_at, recent_share FROM nfl_game_availability
                          ORDER BY model_version""").fetchall()
    assert got == [("ratings-v1", -0.7, t1, None), ("ratings-v1.1", -0.5, t2, None)]  # NaN stored as NULL
    assert replace_game_availability(conn, "ratings-v1.1", ["2026_01_SF_LA"], [], t2) == 0  # nobody listed now
    assert conn.execute("SELECT count(*) FROM nfl_game_availability").fetchone()[0] == 1
    with pytest.raises(psycopg.errors.CheckViolation):
        replace_game_availability(conn, "ratings-v1.1", ["2026_01_SF_LA"], [{**row, "p_miss": 1.5}], t2)
    conn.rollback()


def test_news_logs_each_new_state_once_and_moves_last_seen(conn):
    from marketscope_football.news import COLUMNS
    from marketscope_football.store import log_news

    r = dict.fromkeys(COLUMNS)
    r.update({"source": "espn", "player_key": "111", "player_name": "Able Passer", "team": "MIA", "status": "Questionable"})
    t1, t2, t3 = (datetime(2026, 12, 18, h, tzinfo=timezone.utc) for h in (10, 11, 12))
    assert log_news(conn, "espn", [r], t1) == (1, 0)
    assert log_news(conn, "espn", [{**r, "gsis_id": "00-1"}], t2) == (0, 1)  # same state: last_seen moves, id filled
    assert log_news(conn, "espn", [{**r, "status": "Active"}], t3) == (1, 0)
    got = conn.execute("""SELECT status, gsis_id, first_seen_at, last_seen_at FROM nfl_news_status
                          ORDER BY first_seen_at""").fetchall()
    assert got == [("Questionable", "00-1", t1, t2), ("Active", None, t3, t3)]
    assert conn.execute("SELECT count(*) FROM nfl_news_polls").fetchone()[0] == 3


def _kickoff_setup(conn):
    upsert_teams(conn, TEAMS)
    upsert_games(conn, [game(home_score=None, away_score=None)])
    return datetime(2026, 9, 11, 0, 35, tzinfo=timezone.utc)


def _estimate(kick):
    return {"game_id": "2026_01_SF_LA", "kickoff_utc": kick, "home_team": "LA", "away_team": "SF",
            "expected_margin": 2.5, "expected_total": 45.0, "home_score": 23.75, "away_score": 21.25, "p_home": 0.58,
            "home_qb": "00-1", "away_qb": "00-2", "home_qb_p": 1.0, "away_qb_p": 1.0, "contributions": {}}


def _inactive(key, team, at):
    from marketscope_football.news import COLUMNS

    r = dict.fromkeys(COLUMNS)
    r.update({"source": "espn", "player_key": key, "player_name": key, "team": team, "status": "Out",
              "fantasy_status": "INACTIVE", "source_updated_at": at})
    return r


def test_an_ordinary_estimate_before_the_inactives_does_not_close_the_window(conn):
    """Dot's case (2026-12-21): a scheduled v1.1 estimate at T-95, inactives for both teams at T-90."""
    from datetime import timedelta

    from marketscope_football.kickoff import due, ready
    from marketscope_football.store import insert_predictions, log_news

    kick = _kickoff_setup(conn)
    assert due(conn, kick - timedelta(minutes=150)) == []  # more than two hours out
    insert_predictions(conn, [_estimate(kick)], "ratings-v1.1", kick - timedelta(minutes=95))  # scheduled run
    t = kick - timedelta(minutes=89)
    games = due(conn, t)
    assert [g[0] for g in games] == ["2026_01_SF_LA"]  # still due
    assert ready(conn, games, t) == []  # no inactives yet
    log_news(conn, "espn", [_inactive("a", "LA", kick - timedelta(minutes=90)),
                            _inactive("b", "SF", kick - timedelta(minutes=90))], t)
    assert ready(conn, due(conn, t), t) == ["2026_01_SF_LA"]


def test_only_a_post_inactives_estimate_closes_the_window_and_retries_skip_it(conn):
    from datetime import timedelta

    from marketscope_football.kickoff import SHOWN_VERSION, due
    from marketscope_football.store import insert_predictions, post_inactives_done

    kick = _kickoff_setup(conn)
    t = kick - timedelta(minutes=80)
    # A partial run: v1 wrote its post-inactives estimate, the shown version didn't.
    insert_predictions(conn, [_estimate(kick)], "ratings-v1", t, estimate_kind="post_inactives")
    assert [g[0] for g in due(conn, t)] == ["2026_01_SF_LA"]
    assert post_inactives_done(conn, "ratings-v1", ["2026_01_SF_LA"]) == {"2026_01_SF_LA"}  # the retry skips v1
    assert post_inactives_done(conn, SHOWN_VERSION, ["2026_01_SF_LA"]) == set()
    insert_predictions(conn, [_estimate(kick)], SHOWN_VERSION, t + timedelta(minutes=10), estimate_kind="post_inactives")
    assert due(conn, t + timedelta(minutes=10)) == []
    kinds = conn.execute("SELECT model_version, estimate_kind FROM model_predictions ORDER BY 1").fetchall()
    assert kinds == [("ratings-v1", "post_inactives"), (SHOWN_VERSION, "post_inactives")]


def test_the_latest_fallback_and_nothing_at_or_after_kickoff(conn):
    from datetime import timedelta

    from marketscope_football.kickoff import due, ready
    from marketscope_football.store import insert_predictions

    kick = _kickoff_setup(conn)
    t = kick - timedelta(minutes=50)
    assert ready(conn, due(conn, t), t) == ["2026_01_SF_LA"]  # kickoff - 50: ready without inactives
    assert due(conn, kick) == [] and due(conn, kick + timedelta(minutes=5)) == []
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_predictions(conn, [_estimate(kick)], "ratings-v1.1", kick, estimate_kind="post_inactives")
    conn.rollback()
    with pytest.raises(psycopg.errors.CheckViolation):  # only the two kinds exist
        insert_predictions(conn, [_estimate(kick)], "ratings-v1.1", t, estimate_kind="final")
    conn.rollback()


def test_the_watcher_sees_the_next_unplayed_kickoff(conn):
    """kickoff.yml's watcher keeps running while a kickoff is within 12 hours (ADR-101)."""
    from datetime import timedelta

    from marketscope_football.kickoff import WATCH_MINUTES, next_kickoff_minutes

    kick = _kickoff_setup(conn)
    assert next_kickoff_minutes(conn, kick - timedelta(minutes=95)) == 95
    assert next_kickoff_minutes(conn, kick - timedelta(hours=13)) > WATCH_MINUTES
    assert next_kickoff_minutes(conn, kick + timedelta(minutes=1)) is None  # nothing after it


def test_postgame_marks_a_release_processed_once(conn):
    from marketscope_football.postgame import key_for, processed
    from marketscope_football.db import claim_run, finish_run

    key = key_for(2026, "2026-12-20T22:01:23Z")
    assert key == "postgame:2026:2026-12-20T22:01:23Z" and not processed(conn, key)
    claim = claim_run(conn, key, "postgame")
    assert not processed(conn, key)  # started, not finished
    finish_run(conn, claim.run_id, 0, "nflverse pbp release")
    assert processed(conn, key)


def test_the_watcher_asks_for_odds_near_kickoff_once(conn):
    """MS-136: an early collection only when the last one is old, then the last one before kickoff."""
    from datetime import timedelta

    from marketscope_football.kickoff import odds_due

    conn.execute("TRUNCATE ingestion_runs CASCADE")
    def run(key, at, status="completed"):
        conn.execute("""INSERT INTO ingestion_runs (job_key, provider, request_type, started_at, status) VALUES (%s, 'the-odds-api', 'live', %s, %s)
                        ON CONFLICT (job_key) DO UPDATE SET status = excluded.status""", (key, at, status))
        conn.commit()

    kick = _kickoff_setup(conn)
    stamp = f"live:kickoff:{kick:%Y-%m-%dT%H:%MZ}"
    before = lambda m: kick - timedelta(minutes=m)  # noqa: E731
    assert odds_due(conn, before(120)) is None
    assert odds_due(conn, before(90)) == f"{stamp}:early"
    run("live:nfl:slot", before(180))
    assert odds_due(conn, before(90)) is None  # three hours old is recent enough
    assert odds_due(conn, before(20)) == f"{stamp}:last"
    run(f"{stamp}:last", before(20), "failed")
    assert odds_due(conn, before(12)) == f"{stamp}:last"  # a failed one is tried again
    for status in ("started", "completed", "skipped"):
        run(f"{stamp}:last", before(12), status)
        assert odds_due(conn, before(11)) is None
    assert odds_due(conn, kick) is None


def test_kickoffs_minutes_apart_share_their_odds_collections(conn):
    from datetime import timedelta

    from marketscope_football.kickoff import odds_due

    conn.execute("TRUNCATE ingestion_runs CASCADE")
    kick = _kickoff_setup(conn)
    conn.execute("""INSERT INTO nfl_games (game_id, season, game_type, week, kickoff_utc, home_team, away_team, neutral_site, division_game)
                    VALUES ('2026_01_LA_SF', 2026, 'REG', 1, %s, 'SF', 'LA', false, true)""", (kick + timedelta(minutes=20),))
    conn.commit()
    stamp = f"live:kickoff:{kick:%Y-%m-%dT%H:%MZ}"
    assert odds_due(conn, kick - timedelta(minutes=15)) == f"{stamp}:last"
    assert odds_due(conn, kick + timedelta(minutes=2)) is None  # not a second run for the game 20 minutes later


def test_a_version_with_the_same_parameters_gets_the_others_archive_once(conn):
    """ratings-v1.5 has ratings-v1.1's ratings, so the 2003-15 archive is copied, never recent seasons."""
    from marketscope_football.ingest import _share_archive
    from marketscope_football.store import copy_archive, replace_season_projections
    import pandas as pd

    upsert_teams(conn, TEAMS)
    row = {"week": 6, "sims": 2000, "games_played": 90, "strength": 2.5, "mean_wins": 10.4, "win_dist": [0.25, 0.75],
           "playoff_p": 0.8, "division_p": 0.5, "seed1_p": 0.2, "conf_p": 0.15, "sb_p": 0.08, "team": "LA"}
    replace_season_projections(conn, pd.DataFrame([{**row, "season": s} for s in (2007, 2015, 2016)]), "ratings-v1.1")
    replace_season_projections(conn, pd.DataFrame([{**row, "season": 2016, "sb_p": 0.5}]), "ratings-v1.5")
    assert _share_archive(conn, "season_projections", "ratings-v1.1") == 0  # v1.1 has its own
    assert _share_archive(conn, "season_projections", "ratings-v1.5") == 2
    assert copy_archive(conn, "season_projections", "ratings-v1.1", "ratings-v1.5") == 0
    assert copy_archive(conn, "rating_snapshots", "ratings-v1.1", "ratings-v1.5") == 0  # none stored
    rows = conn.execute("""SELECT season, sb_p, win_dist FROM season_projections WHERE model_version = 'ratings-v1.5'
                           ORDER BY season""").fetchall()
    assert rows == [(2007, 0.08, [0.25, 0.75]), (2015, 0.08, [0.25, 0.75]), (2016, 0.5, [0.25, 0.75])]
    conn.rollback()
