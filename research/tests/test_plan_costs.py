"""MS-147: plan costs beside what the rules return (ADR-155). Made-up numbers."""

import json

import pytest

from marketscope_research import plan_costs as pc

R = pc.rule("x", (0.02, 0.01, 0.03), (-0.0447, 0.0447), 2000, 2, True)


def test_a_rule_is_put_on_a_season_and_its_spread_recovered():
    assert R.per_season == 1000
    assert R.sd == pytest.approx(0.0447 / 2.2414 * 2000**0.5, rel=1e-3)


def test_break_even_and_the_season():
    assert pc.break_even(R, 30) == pytest.approx(150 / 20)
    assert pc.break_even(R, 30, R.low) == pytest.approx(15)
    assert pc.break_even(R, 30, -0.01) is None and pc.money(None) == "never"
    mean, bad = pc.season(R, 7.5, 30)
    assert mean == pytest.approx(0) and bad == pytest.approx(-7.5 * R.sd * 1000**0.5)


def test_the_cheapest_plan_that_covers_a_routine():
    assert pc.plan_for(4) == ("$30", 4 * pc.MOST_PER_GAME * 80)
    assert [pc.plan_for(n)[0] for n in pc.LOOKS.values()] == ["$30", "$30", "$59", "$119"]


def test_the_final_results_are_read_as_the_runners_write_them(tmp_path):
    boot = lambda v: {"value": v, "low": v - 0.01, "high": v + 0.01, "n": 557, "clusters": 9, "p": 0.1}  # noqa: E731
    (tmp_path / "final-test.json").write_text(json.dumps({k: {"passes": k == "AR-1", "value": boot(0.02), "real": boot(0.03)} for k in ("AR-1", "AR-2")}))
    (tmp_path / "follow-ups.json").write_text(json.dumps({
        "short": {"claimed": True, "value": boot(0.03), "real": boot(0.03)}, "anytime": {"claimed": False, "value": None, "real": None},
        "totals": {"claimed": False, "value": boot(-0.01), "real": boot(0.0)}}))
    rules = pc.finished(tmp_path)
    assert [(r.name, r.proven) for r in rules] == [("Player props", True), ("Player props, the short list", True), ("First touchdowns", False), ("Monday totals", False)]
    assert rules[0].per_season == pytest.approx(285)
    assert "never" in pc.report(rules, "t") and "Player props (proven)" in pc.report(rules, "t")
