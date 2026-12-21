"""Shared quant core (MS-069): pricing, value, sizing and evidence arithmetic.

The TypeScript twin is `packages/shared/src/pricing.ts`. Both are checked against one committed
fixture, `packages/shared/fixtures/pricing-cases.json`: the fixture is the contract, so a change to
either language must keep every case passing in both.

Conventions:

- `implied` probabilities still contain the margin; `fair` probabilities sum to 1.
- `decimal` odds return the stake: 1.80 pays 0.80 profit per unit.
- A prediction-market contract at price c (dollars) has decimal odds 1 / c.
- Everything here is arithmetic for analysis. Sizing results are hypothetical, never advice.

Two-way devigging with a margin goes through `fair_value.devig`, so the frozen fair-value engine and
this module can never disagree.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from scipy.optimize import brentq

from . import fair_value as fv

DEVIG_METHODS = fv.DEVIG_METHODS  # ("multiplicative", "power", "shin")


# --- prices and probabilities --------------------------------------------------------------------

def american_to_decimal(american: float) -> float:
    if not (float(american).is_integer() and abs(american) >= 100):
        raise ValueError(f"invalid American odds: {american}")
    return 1 + 100 / -american if american < 0 else 1 + american / 100


def break_even(decimal: float) -> float:
    """Hit rate at which a position at `decimal` neither gains nor loses: 1 / d."""
    _check_decimal(decimal)
    return 1 / decimal


def contract_decimal(price: float) -> float:
    """Decimal odds of a prediction-market contract bought at price c (in dollars): 1 / c."""
    if not 0 < price < 1:
        raise ValueError(f"contract price must be in (0, 1), got {price}")
    return 1 / price


def overround(implied: Sequence[float]) -> float:
    """Sum of implied probabilities minus 1 (the margin in the quotes)."""
    _check_implied(implied)
    return sum(implied) - 1


def devig(implied: Sequence[float], method: str) -> list[float]:
    """Fair probabilities from a complete set of implied probabilities.

    multiplicative divides by the sum; power raises each to a common k; Shin assumes a share z of
    informed money. Power and Shin need a margin (sum > 1) and raise otherwise.
    """
    q = [float(x) for x in implied]
    _check_implied(q)
    total = sum(q)
    if method == "multiplicative":
        return [x / total for x in q]
    if method not in DEVIG_METHODS:
        raise ValueError(f"unknown devig method: {method}")
    if total <= 1:
        raise ValueError(f"{method} devig needs a margin (sum of implied > 1), got {total}")
    if len(q) == 2:
        p1 = float(fv.devig(q[0], q[1], method))
        return [p1, 1 - p1]
    if method == "power":
        k = brentq(lambda k: sum(x ** k for x in q) - 1, 1.0, 50.0, xtol=1e-14)
        return [x ** k for x in q]
    z = shin_z(q)
    return [_shin_p(z, x, total) for x in q]


def shin_z(implied: Sequence[float]) -> float:
    """Shin's informed-money share z for a set of implied probabilities with a margin."""
    q = [float(x) for x in implied]
    total = sum(q)
    if total <= 1:
        return 0.0
    return float(brentq(lambda z: sum(_shin_p(z, x, total) for x in q) - 1, 0.0, 0.999, xtol=1e-14))


def power_k(implied: Sequence[float]) -> float:
    """The power method's common exponent k (k > 1 when there is a margin)."""
    q = [float(x) for x in implied]
    if sum(q) <= 1:
        return 1.0
    return float(brentq(lambda k: sum(x ** k for x in q) - 1, 1.0, 50.0, xtol=1e-14))


def _shin_p(z: float, q: float, total: float) -> float:
    return (math.sqrt(z * z + 4 * (1 - z) * q * q / total) - z) / (2 * (1 - z))


# --- value and sizing ----------------------------------------------------------------------------

def expected_value(p: float, decimal: float) -> float:
    """Expected profit per unit staked: p * d - 1."""
    _check_p(p)
    _check_decimal(decimal)
    return p * decimal - 1


def kelly(p: float, decimal: float, fraction: float = 1.0, cap: float = 1.0) -> float:
    """Growth-optimal share of bankroll, (p*d - 1) / (d - 1), never negative, times `fraction`,
    then capped at `cap`. For a YES contract at price c use decimal = 1 / c; that reduces to
    (p - c) / (1 - c). For NO, use 1 - p and 1 / (1 - c)."""
    _check_p(p)
    _check_decimal(decimal)
    if not (0 < fraction <= 1 and 0 < cap <= 1):
        raise ValueError("fraction and cap must be in (0, 1]")
    full = max(0.0, (p * decimal - 1) / (decimal - 1))
    return min(full * fraction, cap)


def beta_mean(wins: int, losses: int, prior_a: float = 2.0, prior_b: float = 2.0) -> float:
    """Posterior mean hit rate under a Beta(a, b) prior: shrinks small samples toward the middle."""
    if wins < 0 or losses < 0 or prior_a <= 0 or prior_b <= 0:
        raise ValueError("counts must be >= 0 and the prior positive")
    return (wins + prior_a) / (wins + losses + prior_a + prior_b)


def annualized_return(period_return: float, days: float) -> float:
    """(1 + R)^(365 / days) - 1: compares edges that tie money up for different lengths of time."""
    if days <= 0 or period_return <= -1:
        raise ValueError("days must be > 0 and the return > -1")
    return (1 + period_return) ** (365 / days) - 1


def closing_price_ratio(decimal_entry: float, decimal_close: float) -> float:
    """Price CLV: d_entry / d_close - 1. Positive when the price shortened after entry."""
    _check_decimal(decimal_entry)
    _check_decimal(decimal_close)
    return decimal_entry / decimal_close - 1


# --- structures ----------------------------------------------------------------------------------

def combo_margin_kept(probabilities: Sequence[float], decimals: Sequence[float]) -> float:
    """Share of stake the price keeps on a combination of independent legs: 1 - prod(p_k * d_k)."""
    if len(probabilities) != len(decimals) or not probabilities:
        raise ValueError("one probability per leg, at least one leg")
    prod = 1.0
    for p, d in zip(probabilities, decimals, strict=True):
        _check_p(p)
        _check_decimal(d)
        prod *= p * d
    return 1 - prod


def lock_sum(decimals: Sequence[float]) -> float:
    """A = sum(1 / d_i) over the best quote for every outcome. Below 1, a split stake returns more
    than it costs whatever happens, before fills, limits and delays."""
    if len(decimals) < 2:
        raise ValueError("a lock needs at least two outcomes")
    for d in decimals:
        _check_decimal(d)
    return sum(1 / d for d in decimals)


def locked_return(decimals: Sequence[float]) -> float:
    """1 / A - 1 per unit split in proportion to 1 / d_i (negative when there is no lock)."""
    return 1 / lock_sum(decimals) - 1


def middle_break_even(decimal_a: float, decimal_b: float) -> float:
    """Probability of landing in the middle at which one unit on each side breaks even.

    Both sides win in the middle; outside it one side wins and the other loses. With unequal prices
    the worse one-sided result is used, so the answer is conservative (exact for equal prices).
    """
    _check_decimal(decimal_a)
    _check_decimal(decimal_b)
    both = (decimal_a - 1) + (decimal_b - 1)
    one = min(decimal_a, decimal_b) - 2
    if one >= 0:
        return 0.0
    return -one / (both - one)


# --- scoring and evidence ------------------------------------------------------------------------

def brier(forecasts: Sequence[float], outcomes: Sequence[int]) -> float:
    _check_pairs(forecasts, outcomes)
    return sum((f - o) ** 2 for f, o in zip(forecasts, outcomes, strict=True)) / len(forecasts)


def log_loss(forecasts: Sequence[float], outcomes: Sequence[int]) -> float:
    _check_pairs(forecasts, outcomes)
    if any(not 0 < f < 1 for f in forecasts):
        raise ValueError("log loss needs forecasts strictly between 0 and 1")
    return -sum(o * math.log(f) + (1 - o) * math.log(1 - f)
                for f, o in zip(forecasts, outcomes, strict=True)) / len(forecasts)


def brier_skill(model_brier: float, reference_brier: float) -> float:
    """1 - model / reference: above 0 beats the reference (the market), below 0 trails it."""
    if reference_brier <= 0:
        raise ValueError("reference Brier must be positive")
    return 1 - model_brier / reference_brier


def t_stat(mean: float, sd: float, n: int) -> float:
    if sd <= 0 or n < 2:
        raise ValueError("sd must be > 0 and n >= 2")
    return mean / (sd / math.sqrt(n))


def trades_needed(edge: float, sd: float, z: float = 2.33) -> float:
    """Independent positions needed for a one-sided test at z to detect a mean edge: (z * sd / edge)^2."""
    if edge <= 0 or sd <= 0 or z <= 0:
        raise ValueError("edge, sd and z must be positive")
    return (z * sd / edge) ** 2


Z_95 = 1.959963984540054  # two-sided 5%
Z_POWER_80 = 0.8416212335729143  # 80% power


def standard_error_from_interval(low: float, high: float, z: float = Z_95) -> float:
    """Standard error implied by a symmetric 95% interval: (high - low) / (2 * 1.96)."""
    if not (high > low and z > 0):
        raise ValueError("need high > low and z > 0")
    return (high - low) / (2 * z)


def minimum_detectable_effect(se: float, z_alpha: float = Z_95, z_power: float = Z_POWER_80) -> float:
    """Smallest true effect a test with this standard error detects with 80% power (two-sided 5%)."""
    if se <= 0:
        raise ValueError("standard error must be positive")
    return (z_alpha + z_power) * se


def sample_multiplier(se: float, effect: float, z_alpha: float = Z_95, z_power: float = Z_POWER_80) -> float:
    """How many times larger the sample must be to detect `effect` with 80% power, assuming the
    standard error shrinks with the square root of the sample: ((z_a + z_b) * se / effect)^2."""
    if effect <= 0:
        raise ValueError("effect must be positive")
    return (minimum_detectable_effect(se, z_alpha, z_power) / effect) ** 2


def wilson_lower(wins: int, n: int, z: float = Z_95) -> float:
    """Wilson score lower bound of a hit rate: the rate you can defend from `wins` in `n`."""
    if n <= 0 or not 0 <= wins <= n:
        raise ValueError("need 0 <= wins <= n and n > 0")
    p = wins / n
    z2 = z * z
    centre = p + z2 / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return (centre - spread) / (1 + z2 / n)


# --- checks --------------------------------------------------------------------------------------

def _check_p(p: float) -> None:
    if not 0 <= p <= 1:
        raise ValueError(f"probability must be in [0, 1], got {p}")


def _check_decimal(d: float) -> None:
    if not (math.isfinite(d) and d > 1):
        raise ValueError(f"decimal odds must be finite and > 1, got {d}")


def _check_implied(q: Sequence[float]) -> None:
    if len(q) < 2:
        raise ValueError("need at least two outcomes")
    if any(not 0 < x < 1 for x in q):
        raise ValueError("implied probabilities must be strictly between 0 and 1")


def _check_pairs(forecasts: Sequence[float], outcomes: Sequence[int]) -> None:
    if len(forecasts) != len(outcomes) or not forecasts:
        raise ValueError("one outcome per forecast, at least one")
    if any(o not in (0, 1) for o in outcomes):
        raise ValueError("outcomes must be 0 or 1")
