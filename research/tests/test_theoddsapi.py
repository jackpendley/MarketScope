"""MS-115: the paid price history downloader. All responses here are synthetic."""

import gzip
import json
import urllib.error
from collections import Counter

import pandas as pd
import pytest

from marketscope_research.lake import theoddsapi as api

KICK = pd.Timestamp("2023-10-15T17:00Z")


def schedule(rows=None):
    rows = rows or [("2023_06_AAA_BBB", 2023, 6, KICK, "Synthetic Bears", "Synthetic Aces")]
    return pd.DataFrame(rows, columns=["game_id", "season", "week", "kickoff", "home_name", "away_name"]).assign(game_type="REG")


def event(at, start="2023-10-15T17:00:00Z", home="Synthetic Bears", away="Synthetic Aces", markets=None):
    markets = markets or [{"key": "spreads", "outcomes": [{"name": away, "price": 1.95, "point": 3.0},
                                                          {"name": home, "price": 1.87, "point": -3.0}]}]
    return {"id": "e1", "home_team": home, "away_team": away, "commence_time": start,
            "bookmakers": [{"key": "draftkings", "last_update": at, "markets": markets}]}


def response(at="2023-10-14T12:00:00Z", **kw):
    return {"timestamp": at, "previous_timestamp": None, "next_timestamp": None, "data": [event(at, **kw)]}


class Fake:
    def __init__(self, cost=30, left=4_000_000, fail=()):
        self.cost, self.left, self.fail, self.calls = cost, left, dict(fail), []

    def get(self, path, params):
        self.calls.append((path, dict(params)))
        if len(self.calls) in self.fail:
            raise api.HistoryError(self.fail[len(self.calls)])
        return json.dumps(response()).encode(), self.cost, self.left


def test_no_call_names_more_than_ten_books():
    assert all(len(api.books_for(s)) == 10 and len(set(api.books_for(s))) == 10 for s in range(2020, 2027))


def test_main_times_cover_the_week_and_the_last_minute():
    t = api.main_times(pd.Series([KICK, KICK + pd.Timedelta(days=30)]), 60)
    assert t[0] == KICK - api.AHEAD
    assert KICK - pd.Timedelta(minutes=1) in t
    # Nothing between the first game and a week before the second.
    assert not [x for x in t if KICK <= x < KICK + pd.Timedelta(days=23)]


def test_event_jobs_use_the_id_seen_by_then_and_skip_unlisted_games():
    g = schedule([("a", 2023, 6, KICK, "H", "A"), ("b", 2023, 6, KICK, "H2", "A2"),
                  ("old", 2022, 6, pd.Timestamp("2022-10-15T17:00Z"), "H", "A")])
    ids = pd.DataFrame({"game_id": ["a", "a", "old"], "event_id": ["first", "second", "x"],
                        "at": [KICK - pd.Timedelta(hours=30), KICK - pd.Timedelta(hours=10), KICK - pd.Timedelta(days=900)]})
    jobs = api.event_jobs(g, ids, "props", ("player_receptions",), (48, 24, 6))
    assert [(j.name, j.path) for j in jobs] == [("a_24h", "/events/first/odds"), ("a_6h", "/events/second/odds")]


def test_fetch_resumes_without_paying_twice(tmp_path):
    jobs = api.main_jobs(schedule(), step=720)
    first = api.fetch(jobs[:3], Fake(), 10_000, tmp_path)
    assert (first["answered"], first["spent"], first["stopped"]) == (3, 90, None)
    again = Fake()
    out = api.fetch(jobs, again, 10_000, tmp_path)
    assert len(again.calls) == len(jobs) - 3 and out["spent"] == 30 * len(jobs)
    assert json.loads(gzip.decompress(api.raw_path(jobs[0], tmp_path).read_bytes()))["data"][0]["id"] == "e1"


def test_the_cap_is_never_passed_even_across_runs(tmp_path):
    jobs = api.main_jobs(schedule(), step=60)
    out = api.fetch(jobs, Fake(), 100, tmp_path)
    assert out["spent"] == 90 and "cap" in out["stopped"]
    assert api.fetch(jobs, Fake(), 100, tmp_path)["answered"] == 0


def test_a_call_dearer_than_expected_stops_the_run(tmp_path):
    fake = Fake(cost=90)  # what three regions would cost
    out = api.fetch(api.main_jobs(schedule(), step=60), fake, 100_000, tmp_path, workers=1)
    assert out["answered"] == 1 and "more than the 30 expected" in out["stopped"]


def test_it_leaves_the_plan_its_floor(tmp_path):
    out = api.fetch(api.main_jobs(schedule(), step=60), Fake(left=500), 100_000, tmp_path, floor=1000, workers=1)
    assert out["answered"] == 1 and "left on the plan" in out["stopped"]


def test_a_network_error_counts_at_its_most_and_is_asked_again(tmp_path):
    jobs = api.main_jobs(schedule(), step=720)[:2]
    out = api.fetch(jobs, Fake(fail={1: "GET /odds failed: network error"}), 10_000, tmp_path, workers=1)
    assert out["spent"] == 60 and len(out["failed"]) == 1
    assert api.fetch(jobs, Fake(), 10_000, tmp_path)["answered"] == 1


def test_a_saved_but_unrecorded_answer_is_counted_not_bought_again(tmp_path):
    jobs = api.main_jobs(schedule(), step=720)[:1]
    path = api.raw_path(jobs[0], tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(gzip.compress(json.dumps(response()).encode()))
    fake = Fake()
    assert api.fetch(jobs, fake, 10_000, tmp_path)["spent"] == 30 and not fake.calls


def test_an_unknown_event_is_free_and_not_asked_again(tmp_path):
    jobs = api.main_jobs(schedule(), step=720)[:1]
    out = api.fetch(jobs, Fake(fail={1: "GET x failed: HTTP 404 EVENT_NOT_FOUND"}), 10_000, tmp_path)
    assert (out["missing"], out["spent"]) == (1, 0)
    assert api.fetch(jobs, Fake(), 10_000, tmp_path)["asked"] == 0


def test_errors_never_show_the_key(monkeypatch):
    class Body:
        def read(self):
            return b"bad key SECRET123"

        def close(self):
            pass

    def refuse(request, timeout):
        assert "SECRET123" in request.full_url
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, Body())

    monkeypatch.setattr(api.urllib.request, "urlopen", refuse)
    with pytest.raises(api.HistoryError) as e:
        api.Client("SECRET123").get("/odds", [("date", "x")])
    assert "SECRET123" not in str(e.value) and "REDACTED" in str(e.value) and e.value.__cause__ is None


def test_parse_keeps_signs_and_drops_what_it_cannot_place():
    find, misses = api.match_games(schedule()), Counter()
    rows = pd.DataFrame(api.parse(response(), find, misses), columns=api.COLUMNS)
    assert rows[["side", "point", "price"]].values.tolist() == [["AWAY", 3.0, 1.95], ["HOME", -3.0, 1.87]]
    assert rows["at"].unique().tolist() == ["2023-10-14T12:00:00Z"]
    assert not api.parse(response("2023-10-15T17:00:00Z"), find, misses) and misses["started"] == 1
    assert not api.parse(response(home="Synthetic Aces", away="Synthetic Bears"), find, misses)  # never flipped to fit
    assert misses["no game: Synthetic Bears at Synthetic Aces"] == 1


def test_a_renamed_team_and_a_moved_game_still_match():
    g = schedule([("w", 2020, 1, pd.Timestamp("2020-10-13T23:00Z"), "Washington Commanders", "Synthetic Aces")])
    find = api.match_games(g)
    assert find("Washington Football Team", "Synthetic Aces", "2020-10-11T17:00:00Z") == "w"
    assert find("Washington Football Team", "Synthetic Aces", "2020-12-11T17:00:00Z") is None


def test_props_keep_the_player():
    m = [{"key": "player_receptions", "last_update": "2023-10-14T11:58:00Z",
          "outcomes": [{"name": "Over", "description": "Synthetic Player", "price": 1.9, "point": 4.5}]}]
    r = {"timestamp": "2023-10-14T12:00:00Z", "data": event("2023-10-14T11:00:00Z", markets=m)}
    row = api.parse(r, api.match_games(schedule()))[0]
    assert row[5:11] == ("player_receptions", "OVER", "Synthetic Player", 4.5, 1.9, "2023-10-14T11:58:00Z")


def test_build_load_and_the_seal(tmp_path):
    jobs = api.main_jobs(schedule(), step=720)
    api.fetch(jobs, Fake(), 10_000, tmp_path)
    out = api.build("main", schedule(), tmp_path)
    # The fake answers every request with one provider snapshot; each day's file keeps it once.
    assert out["files"] == len({j.name[:8] for j in jobs}) and out["rows"] == 2 * out["files"]
    assert api.build("main", schedule(), tmp_path)["files"] == 0
    d = api.load("main", [2023], root=tmp_path)
    assert set(d["side"]) == {"HOME", "AWAY"} and str(d["at"].dt.tz) == "UTC"
    assert api.event_ids(tmp_path)["event_id"].tolist() == ["e1"]
    with pytest.raises(api.HistoryError, match="sealed"):
        api.load("main", [2024, 2025], root=tmp_path)
    with pytest.raises(api.HistoryError, match="2026 is sealed"):
        api.load("hourly", [2026], root=tmp_path)
    assert api.load("hourly", [2026], root=tmp_path, final_test=True).empty
    assert api.load("pilot", [2026], root=tmp_path).empty  # the pilot week was read before the seal


def test_parts():
    assert api.part_of("20231014T1200") == "20231014"
    assert api.part_of("2023_06_AAA_BBB_0.25h") == "2023_06_AAA_BBB"


def season_2026():
    k = pd.Timestamp("2026-10-18T17:00Z")
    return schedule([("2025_06_AAA_BBB", 2025, 6, k - pd.Timedelta(days=364), "H", "A"), ("2026_06_AAA_BBB", 2026, 6, k, "H", "A"),
                     ("2026_18_AAA_BBB", 2026, 18, k + pd.Timedelta(days=84), "H", "A")]), k


def test_only_games_already_under_way_are_asked_for():
    g, k = season_2026()
    ids = pd.DataFrame({"game_id": g["game_id"], "event_id": g["game_id"], "at": g["kickoff"] - pd.Timedelta(days=9)})
    now = k + pd.Timedelta(hours=1)
    assert {j.name.rsplit("_", 1)[0] for j in api.jobs_for("props", g, ids=ids, now=now)} == {"2025_06_AAA_BBB", "2026_06_AAA_BBB"}
    main = [j for j in api.jobs_for("main", g, now=now) if j.season == 2026]
    assert len(main) == 7 * 24 + 1  # hourly, plus the minute before kickoff


def test_hourly_props_fill_the_last_day_without_buying_a_time_twice():
    assert not set(api.HOURLY_HOURS) & set(api.PROP_HOURS) and len(api.HOURLY) == 8
    assert set(api.HOURLY_HOURS) | {6, 12} == set(range(1, 24))


def test_the_probe_is_a_few_2024_games():
    g = schedule([(f"2024_{i:02d}", 2024, i, pd.Timestamp("2024-09-05T17:00Z") + pd.Timedelta(days=7 * i), "H", "A") for i in range(1, 19)])
    got = api.probe_games(g)["week"].tolist()
    assert len(got) == api.PROBE_GAMES and (got[0], got[-1]) == (1, 18)


def test_the_plan_leaves_out_what_is_already_bought():
    g, k = season_2026()
    now = k + pd.Timedelta(hours=1)
    before = {(p["pull"], p["season"]): p["calls"] for p in api.planned(g, now=now)}
    done = {"props/2025/2025_06_AAA_BBB_48h"}
    after = {(p["pull"], p["season"]): p["calls"] for p in api.planned(g, now=now, done=done)}
    assert before["props", 2025] == 6 and after["props", 2025] == 5 and after["hourly", 2026] == len(api.HOURLY_HOURS)


def test_two_fetches_never_run_at_once(tmp_path):
    import fcntl

    with open(tmp_path / "ledger.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        with pytest.raises(api.HistoryError, match="another fetch"):
            api.fetch([], None, 100, root=tmp_path)
    assert api.fetch([], None, 100, root=tmp_path)["asked"] == 0


def test_the_quarter_hours_and_other_books_of_2026_never_repeat_main():
    g, k = season_2026()
    now = k + pd.Timedelta(hours=1)
    main, quarter, arizona = ([j for j in api.jobs_for(p, g, now=now) if j.season == 2026] for p in ("main", "quarter", "arizona"))
    assert not {j.name for j in main} & {j.name for j in quarter}
    assert {j.name for j in main} | {j.name for j in quarter} == {j.name for j in arizona}
    assert {j.season for j in api.jobs_for("quarter", g, now=now) + api.jobs_for("arizona", g, now=now)} == {2026}
    assert len(set(api.BOOKS_ARIZONA)) == 10 and not set(api.BOOKS_ARIZONA) & set(api.BOOKS)
    assert dict(arizona[0].params)["bookmakers"] == ",".join(api.BOOKS_ARIZONA)


def test_the_apps_pull_asks_for_what_each_season_lacks_and_drops_odd_payouts():
    games = pd.DataFrame([(f"{y}_06_AAA_BBB", y, 6, "REG", pd.Timestamp(f"{y}-10-12T17:00Z")) for y in (2023, 2024, 2025, 2026)], columns=["game_id", "season", "week", "game_type", "kickoff"])
    ids = pd.DataFrame({"game_id": games["game_id"], "event_id": games["game_id"], "at": games["kickoff"] - pd.Timedelta(days=5)})
    jobs = api.jobs_for("apps", games, ids=ids, now=pd.Timestamp("2026-12-01T00:00Z"))
    assert {(j.season, j.most) for j in jobs} == {(2024, 30), (2025, 80), (2026, 80)} and len(jobs) == 6
    assert all(("includeMultipliers", "true") in j.params and "prizepicks" in dict(j.params)["bookmakers"] for j in jobs)
    sides = [{"name": "Over", "description": "Al Synthetic", "price": 1.73, "point": 4.5, **m} for m in ({}, {"multiplier": 1.0}, {"multiplier": 1.39})]
    data = {"id": "e", "home_team": "B", "away_team": "A", "commence_time": "2026-10-12T17:00:00Z", "bookmakers": [{"key": "pick6", "last_update": "2026-10-12T10:00:00Z", "markets": [{"key": "player_receptions", "outcomes": sides}]}]}
    misses = api.Counter()
    assert len(api.parse({"timestamp": "2026-10-12T11:00:00Z", "data": data}, lambda *_: "g", misses)) == 2
    assert misses["not the standard payout"] == 1
