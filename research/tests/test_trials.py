"""MS-071 trials ledger: the registry covers every addendum and agrees with the recorded verdicts."""

import json
import re

import pytest

from marketscope_research import trials
from marketscope_research.lake import store

REG = trials.load()
PREREG = (store.REPO / "research/PREREGISTRATION.md").read_text()
FAMILY = json.loads((store.REPO / "apps/web/lib/generated/confirmation-family.json").read_text())


def test_every_addendum_is_counted_or_explained():
    headings = set(re.findall(r"^## Addendum ([A-Z]+) ", PREREG, flags=re.M))
    counted = {t["addendum"] for t in REG["tests"]}
    explained = {n["addendum"].split("-")[0] for n in REG["not_tests"]}
    assert headings, "no addendum headings found"
    assert headings <= counted | explained, sorted(headings - counted - explained)
    assert (counted | explained) - {"base"} <= headings


def test_base_studies_are_the_registered_r1_to_r7():
    base = {t["id"] for t in REG["tests"] if t["addendum"] == "base"}
    assert {f"R{i}" for i in (1, 2, 3, 4, 5)} == base
    for i in range(1, 8):
        assert re.search(rf"^## R{i}: ", PREREG, flags=re.M)


def test_registry_is_consistent():
    ids = [t["id"] for t in REG["tests"]]
    assert len(ids) == len(set(ids))
    for t in REG["tests"]:
        assert t["kind"] in {"primary", "secondary", "family"}, t["id"]
        assert t["phase"] in {"discovery", "confirmation", "single"}, t["id"]
        assert t["confirmation"] in {"met", "not met", "pending", "none"}, t["id"]
        if not t["run"]:
            assert not t["claim"] and t["confirmation"] == "none", t["id"]
        if t["confirmation"] == "met":
            assert t["claim"], t["id"]
        if by := t.get("withdrawn_by"):
            later = next(x for x in REG["tests"] if x["id"] == by)
            assert later["run"] and not later["claim"] and t["note"], t["id"]


def test_confirmed_claims_match_the_confirmation_family():
    """The registry's confirmed claims are exactly the family's claims that survive Holm."""
    survived = {k.split()[-1] for k, v in FAMILY.items() if v.get("claimed") and v.get("holm")}
    confirmed = {t["id"] for t in REG["tests"] if t["confirmation"] == "met" and not t.get("confirmed_by")}
    assert confirmed == survived


def test_later_confirmations_match_their_run_records():
    """A claim confirmed by a later addendum (confirmed_by) says what that runner's run record says."""
    records = {"AA": store.REPO / "research/reports/ms068-confirmation.run.json"}
    for t in REG["tests"]:
        if t.get("confirmed_by"):
            rec = json.loads(records[t["confirmed_by"]].read_text())
            met = rec["family"][f"{t['confirmed_by']}-{t['id']}"]["met"]
            assert t["confirmation"] == ("met" if met else "not met"), t["id"]


def test_summary_counts():
    s = trials.summarize(REG)
    assert (s["registered"], s["run"], s["claims"]) == (119, 105, 22)
    assert s["withdrawn"] == ["S1"] and s["confirmed"] == ["S2", "S3", "S2b", "E2", "D3-0.5", "D3-1.0", "D3-1.5"]
    assert set(s["not_confirmed"]) == {"MS-057", "C2", "A1", "E2-5"}
    assert s["expected_by_chance"] == pytest.approx(s["run"] * 0.025, abs=0.06)
    assert s["model_gates"] == {"studies": 17, "candidates": 43, "kept": 12}


def test_best_of_null_matches_known_quantiles():
    one = trials.best_of_null(1)
    assert one["median"] == pytest.approx(0.0, abs=0.02)
    assert one["p95"] == pytest.approx(1.645, abs=0.02)
    # Analytic 95th percentile of the max of 10 independent normals: Phi^-1(0.95 ** (1/10)) = 2.568.
    assert trials.best_of_null(10)["p95"] == pytest.approx(2.568, abs=0.02)


def test_generated_ledger_is_current():
    assert trials.main(["--check"]) == 0
