"""MS-157's frozen design is consistent (no values)."""

from marketscope_football.ratings import design_ms157 as d
from marketscope_football.ratings import design_v3 as v3


def test_rule_seasons_follow_the_fit():
    assert d.FIT_SEASONS == v3.FIT_SEASONS
    assert min(d.RULE_SEASONS) > max(d.FIT_SEASONS) and set(d.RULE_SEASONS) <= set(d.SEASONS)
    assert d.FIRST_START_FROM < min(d.SEASONS) and 0 < d.P_EXPECTED <= 1
