"""MS-069 quant core: the shared pricing contract and properties (TypeScript twin: pricing.ts)."""

import json
from pathlib import Path

import pytest

from marketscope_research import fair_value as fv
from marketscope_research import quant as q

CONTRACT = Path(__file__).resolve().parents[2] / "packages/shared/fixtures/pricing-cases.json"
CASES = json.loads(CONTRACT.read_text())["cases"]


def run(case):
    return getattr(q, case["fn"])(*case["args"], **case.get("options", {}))


def as_list(x):
    return x if isinstance(x, list) else [x]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_contract_value(case):
    got, want = as_list(run(case)), as_list(case["value"])
    assert len(got) == len(want)
    assert all(abs(g - w) < 1e-9 for g, w in zip(got, want))


PUBLISHED = [c for c in CASES if "published" in c]


@pytest.mark.parametrize("case", PUBLISHED, ids=[c["id"] for c in PUBLISHED])
def test_published_examples(case):
    got = as_list(run(case))
    assert all(abs(g - p) <= case["tolerance"] for g, p in zip(got, as_list(case["published"])))


SETS = [[1 / q.american_to_decimal(a) for a in pair] for pair in ([-110, -110], [-400, 310], [-125, 105])]
SETS += [[1 / d for d in (1.85, 3.75, 4.2)], [1 / d for d in (2.1, 3.4, 3.9, 9.5)]]


@pytest.mark.parametrize("method", q.DEVIG_METHODS)
@pytest.mark.parametrize("implied", SETS)
def test_devig_sums_to_one_and_removes_margin(method, implied):
    fair = q.devig(implied, method)
    assert sum(fair) == pytest.approx(1, abs=1e-12)
    assert all(p < x for p, x in zip(fair, implied))


@pytest.mark.parametrize("method", ["power", "shin"])
@pytest.mark.parametrize("implied", SETS[:3])
def test_two_way_matches_the_frozen_engine_and_the_general_solver(method, implied):
    """Two-way devig goes through fair_value.devig; the n-way solvers must agree with it."""
    assert q.devig(implied, method)[0] == pytest.approx(fv.devig(implied[0], implied[1], method), abs=1e-12)
    total = sum(implied)
    general = implied[0] ** q.power_k(implied) if method == "power" else q._shin_p(q.shin_z(implied), implied[0], total)
    assert general == pytest.approx(fv.devig(implied[0], implied[1], method), abs=1e-9)


def test_devig_refuses_power_and_shin_without_margin():
    with pytest.raises(ValueError):
        q.devig([0.5, 0.45], "shin")
    with pytest.raises(ValueError):
        q.devig([0.5, 0.45], "power")
    assert q.devig([0.5, 0.45], "multiplicative")[0] == pytest.approx(0.5 / 0.95)
    with pytest.raises(ValueError):
        q.devig([0.5, 1.2], "multiplicative")


def test_kelly_properties():
    d = q.american_to_decimal(-110)
    assert q.kelly(1 / d, d) == pytest.approx(0, abs=1e-12)
    assert q.kelly(0.4, d) == 0
    assert q.kelly(0.6, 2, fraction=0.5) == pytest.approx(0.1)
    assert q.kelly(0.6, 2, fraction=0.5, cap=0.05) == 0.05
    assert q.kelly(0.48, q.contract_decimal(0.4)) == pytest.approx((0.48 - 0.4) / 0.6)
    with pytest.raises(ValueError):
        q.kelly(0.6, 2, fraction=0)


def test_structures_and_scoring():
    for ds in ([1.96, 2.14], [1.91, 1.91], [2.5, 3.6, 3.1]):
        assert (q.lock_sum(ds) < 1) == (q.locked_return(ds) > 0)
    assert q.middle_break_even(2.1, 2.2) == 0
    assert q.trades_needed(0.02, 0.45) / q.trades_needed(0.04, 0.45) == pytest.approx(4)
    with pytest.raises(ValueError):
        q.log_loss([1.0], [1])
    with pytest.raises(ValueError):
        q.brier([0.5], [2])


def test_ms068_quarter_kelly_is_the_shared_kelly():
    """MS-068's registered vectorised stake (ADR-089) agrees with the shared core."""
    import numpy as np

    from marketscope_research import ms068

    p = np.linspace(0.3, 0.8, 51)
    want = [q.kelly(x, 1 + ms068.WIN, fraction=0.25, cap=0.02) for x in p]
    assert ms068.kelly_fraction(p) == pytest.approx(want, abs=1e-15)
