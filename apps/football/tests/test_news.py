"""Free news feeds (MS-062): parsing ESPN's injuries feed and Sleeper's player feed, id matching and the
state hash. Synthetic payloads shaped like the real ones (no real feed is committed)."""

from datetime import date, datetime, timezone

from marketscope_football import news

ESPN = {"injuries": [{"id": "15", "displayName": "Synthetic Dolphins", "injuries": [
    {"id": "1", "status": "Active", "date": "2026-12-19T18:40Z", "shortComment": "Synthetic note: A. Passer starts.",
     "details": {}, "athlete": {"displayName": "Able Passer", "position": {"abbreviation": "QB"},
                                "team": {"abbreviation": "MIA"},
                                "links": [{"href": "https://www.espn.com/nfl/player/_/id/111/able-passer"}]}},
    {"id": "2", "status": "Injured Reserve", "date": "2026-12-12T23:12Z", "shortComment": "x" * 400,
     "details": {"type": "Knee - MCL", "detail": "Sprain", "returnDate": "2027-01-10",
                 "fantasyStatus": {"abbreviation": "IR"}},
     "athlete": {"displayName": "Big Tackle Jr.", "position": {"abbreviation": "OT"}, "team": {"abbreviation": "LAR"},
                 "links": [{"href": "https://www.espn.com/nfl/player/_/id/222/big-tackle"}]}},
    {"id": "3", "status": "Out", "date": None, "details": {}, "athlete": {"displayName": "No Link", "links": []}},
    {"id": "4", "status": "Out", "date": None, "details": {}, "athlete": {"id": "333", "displayName": "Id Only",
                                                                          "team": {"abbreviation": "WSH"}, "links": []}},
]}]}

SLEEPER = {
    "10": {"full_name": "Able Passer", "team": "MIA", "position": "QB", "status": "Active", "injury_status": None,
           "depth_chart_position": "QB", "depth_chart_order": 1, "gsis_id": None},
    "11": {"full_name": "Second Passer", "team": "MIA", "position": "QB", "status": "Active", "injury_status": None,
           "depth_chart_position": "QB", "depth_chart_order": 3, "gsis_id": " 00-0000011 "},
    "12": {"full_name": "Healthy Receiver", "team": "MIA", "position": "WR", "status": "Active", "injury_status": None},
    "13": {"full_name": "Hurt Receiver", "team": "LAR", "position": "WR", "status": "Inactive", "injury_status": "IR",
           "injury_body_part": "Knee"},
    "14": {"full_name": "Free Agent", "team": None, "position": "QB"},
}


def test_espn_rows_keep_status_injury_return_date_and_a_short_note():
    rows = news.espn_rows(ESPN, {"111": "00-0000001"}, {("LA", "big tackle"): "00-0000002"})
    assert len(rows) == 3  # an entry without an id or a player link is skipped
    a, b, c = rows
    assert c["player_key"] == "333" and c["team"] == "WAS"  # the athlete id; WSH -> WAS
    assert a["gsis_id"] == "00-0000001" and a["status"] == "Active" and a["return_date"] is None
    assert a["source_updated_at"] == datetime(2026, 12, 19, 18, 40, tzinfo=timezone.utc)
    assert b["team"] == "LA" and b["gsis_id"] == "00-0000002"  # LAR -> LA; matched by team and name, Jr. dropped
    assert b["injury"] == "Knee - MCL Sprain" and b["return_date"] == date(2027, 1, 10)
    assert len(b["note"]) == news.NOTE_MAX
    assert b["fantasy_status"] == "IR" and a["fantasy_status"] is None


def test_sleeper_rows_keep_rostered_qbs_and_injured_players():
    rows = {r["player_key"]: r for r in news.sleeper_rows(SLEEPER, {("MIA", "able passer"): "00-0000010"})}
    assert set(rows) == {"10", "11", "13"}  # healthy non-QBs and free agents are left out
    assert rows["10"]["depth_order"] == 1 and rows["10"]["gsis_id"] == "00-0000010"
    assert rows["11"]["gsis_id"] == "00-0000011"  # Sleeper's own gsis id, trimmed
    assert rows["13"]["team"] == "LA" and rows["13"]["status"] == "IR" and rows["13"]["depth_order"] is None


def test_the_state_hash_changes_with_status_or_note_but_not_with_ids():
    r = news.espn_rows(ESPN, {}, {})[0]
    h = news.content_hash(r)
    assert news.content_hash({**r, "gsis_id": "00-1"}) == h
    assert news.content_hash({**r, "status": "Out"}) != h
    assert news.content_hash({**r, "note": "new note"}) != h
    # Fantasy status joins the hash only when set, so entries logged before it existed keep theirs.
    assert news.content_hash({**r, "fantasy_status": None}) == h
    assert news.content_hash({**r, "fantasy_status": "INACTIVE"}) != h
