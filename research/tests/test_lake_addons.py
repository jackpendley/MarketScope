"""MS-075 venue add-ons (ADR-102): stored beside the core dataset, never inside it. Synthetic responses."""

import json
from pathlib import Path

import pandas as pd

from marketscope_research.lake import addons, store
from marketscope_research.lake.oddspapi import OddsPapiError
from marketscope_research.lake.parse import Entry

KICK = "2026-10-11T17:00:00.000Z"


def entry(t, p, limit=None, a=True):
    return {"createdAt": t, "price": p, "active": a, "limit": limit, "exchangeMeta": None}


class FakeClient:
    """Serves one outcome per call, as OddsPapi does for Polymarket; outcome 142 of fixture f2 was never listed."""

    def __init__(self):
        self.calls = []

    def historical_to_file(self, fixture_id, bookmakers, dest: Path, outcome_id=None):
        self.calls.append((fixture_id, tuple(bookmakers), outcome_id))
        if fixture_id == "f2" and outcome_id == 142:
            raise OddsPapiError("GET /v4/historical-odds failed: HTTP 404 not found")
        price = 1.8 if outcome_id == 141 else 2.1
        body = {"fixtureId": fixture_id, "bookmakers": {"polymarket": {"markets": {"141": {"outcomes": {
            str(outcome_id): {"players": {"0": [entry("2026-10-10T08:00:00.000Z", price, 50.0),
                                                entry("2026-10-10T09:00:00.000Z", price + 0.05, 20.0),
                                                entry("2026-10-11T17:05:00.000Z", 1.2)]}}}}}}}}  # in-play
        dest.write_text(json.dumps(body))
        return dest


def core_lake(root: Path) -> None:
    markets = pd.DataFrame({"market_id": [141, 141], "market_type": ["moneyline"] * 2, "handicap": [0.0, 0.0],
                            "outcome_id": [141, 142], "outcome_name": ["1", "2"]})
    store.write_markets(markets, root)
    for fid in ("f1", "f2", "f3"):
        store.write_fixture(fid, [Entry("pinnacle", 141, 141, "2026-10-10T08:00:00.000Z", 1.9, True, 500.0, 1)], root)
        store.record_fixture({"fixture_id": fid, "event_id": None, "home": "H", "away": "A",
                              "kickoff": KICK if fid != "f3" else "2027-01-03T18:00:00.000Z",  # f3 not played
                              **store.fixture_facts(fid, root), "catalog_sha256": None}, root)


def logs():
    out = []
    return out, lambda event, **f: out.append((event, f))


def test_build_stores_the_venue_beside_the_core_and_leaves_its_id_alone(tmp_path):
    core_lake(tmp_path)
    before = store.dataset_id(store.read_manifest(tmp_path))
    client, (out, log) = FakeClient(), logs()
    assert addons.build("polymarket", client, log, root=tmp_path, now=pd.Timestamp("2026-12-01", tz="UTC")) == 0
    assert [c for c in client.calls] == [("f1", ("polymarket",), 141), ("f1", ("polymarket",), 142),
                                         ("f2", ("polymarket",), 141), ("f2", ("polymarket",), 142)]  # f3 skipped
    assert store.dataset_id(store.read_manifest(tmp_path)) == before
    assert store.verify(tmp_path) == [] and addons.verify("polymarket", tmp_path) == []
    m = addons.read_manifest("polymarket", tmp_path).set_index("fixture_id")
    assert m.loc["f1", "outcomes_missing"] == "" and m.loc["f2", "outcomes_missing"] == "141:142"
    assert not list((tmp_path / "addons/polymarket/raw").glob("*.json"))  # raw deleted once parsed
    con = store.connect(tmp_path)
    assert con.execute("select count(*) from entries").fetchone()[0] == 3  # core only
    got = con.execute("""select fixture_id, outcome_id, count(*) from ladder_all where book = 'polymarket'
                         group by 1, 2 order by 1, 2""").fetchall()
    assert got == [("f1", 141, 2), ("f1", 142, 2), ("f2", 141, 2)]  # in-play entry dropped
    assert con.execute("select count(*) from entries_all").fetchone()[0] == 9


def test_a_rerun_resumes_and_gives_the_same_id(tmp_path):
    core_lake(tmp_path)
    _, log = logs()
    now = pd.Timestamp("2026-12-01", tz="UTC")
    addons.build("polymarket", FakeClient(), log, limit=1, root=tmp_path, now=now)
    client = FakeClient()
    addons.build("polymarket", client, log, root=tmp_path, now=now)
    assert {c[0] for c in client.calls} == {"f2"}
    first = addons.dataset_id("polymarket", tmp_path)
    (tmp_path / "addons/polymarket/fixture=f2.parquet").unlink()
    addons.read_manifest("polymarket", tmp_path)  # still lists f2
    assert addons.verify("polymarket", tmp_path) == ["polymarket: missing file for f2"]
    m = addons.read_manifest("polymarket", tmp_path)
    store._atomic_parquet(m[m["fixture_id"] != "f2"], tmp_path / "addons/polymarket/manifest.parquet")
    addons.build("polymarket", FakeClient(), log, root=tmp_path, now=now)
    assert addons.dataset_id("polymarket", tmp_path) == first


def test_a_failed_call_fails_the_fixture_without_recording_it(tmp_path):
    core_lake(tmp_path)

    class Down(FakeClient):
        def historical_to_file(self, fixture_id, bookmakers, dest, outcome_id=None):
            raise OddsPapiError("GET /v4/historical-odds failed: HTTP 500 server error")

    out, log = logs()
    assert addons.build("polymarket", Down(), log, root=tmp_path, now=pd.Timestamp("2026-12-01", tz="UTC")) == 2
    assert len(addons.read_manifest("polymarket", tmp_path)) == 0
    assert [e for e, _ in out].count("addon.failed") == 2


def test_connect_without_addons_has_empty_addon_views(tmp_path):
    core_lake(tmp_path)
    con = store.connect(tmp_path)
    assert con.execute("select count(*) from addon_entries").fetchone()[0] == 0
    assert con.execute("select count(*) from entries_all").fetchone()[0] == 3


class FakeBooks:
    """Up to three books per call; Desert Diamond was never listed, which fails its whole group."""

    def __init__(self):
        self.calls = []

    def historical_to_file(self, fixture_id, bookmakers, dest: Path, outcome_id=None):
        assert len(bookmakers) <= 3 and outcome_id is None
        self.calls.append(tuple(bookmakers))
        if "desertdiamond" in bookmakers:
            raise OddsPapiError("GET /v4/historical-odds failed: HTTP 404 not found")
        history = {"markets": {"141": {"outcomes": {o: {"players": {"0": [entry("2026-10-10T08:00:00.000Z", 1.9)]}}
                                                    for o in ("141", "142")}}}}
        listed = [b for b in bookmakers if b != "thescore"]  # answered, but without any entries
        dest.write_text(json.dumps({"fixtureId": fixture_id, "bookmakers": {b: history for b in listed}}))
        return dest


def test_book_groups_store_every_listed_book_and_name_the_missing(tmp_path):
    core_lake(tmp_path)
    before = store.dataset_id(store.read_manifest(tmp_path))
    client, (_, log) = FakeBooks(), logs()
    assert addons.build("arizona", client, log, limit=1, root=tmp_path, now=pd.Timestamp("2026-12-01", tz="UTC")) == 0
    assert client.calls[-3:] == [("desertdiamond", "betfred"), ("desertdiamond",), ("betfred",)]
    m = addons.read_manifest("arizona", tmp_path).iloc[0]
    assert m["outcomes_present"] == "ballybet,bet365,betfred,betmgm,betrivers,fanatics"
    assert m["outcomes_missing"] == "desertdiamond,thescore"
    assert m["rows"] == 12
    assert store.dataset_id(store.read_manifest(tmp_path)) == before
    assert addons.verify("arizona", tmp_path) == []
    assert not list((tmp_path / "addons/arizona/raw").glob("*.json"))

