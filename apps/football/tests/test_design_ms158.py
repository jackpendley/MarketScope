"""MS-158's frozen design keeps to the paid history's open seasons and MS-114's definitions (no values)."""

from marketscope_football.ratings import design_ms114 as m114
from marketscope_football.ratings import design_ms158 as d


def test_seasons_avoid_the_sealed_ones_and_split_cleanly():
    assert max(d.SEASONS) < 2025 and set(d.DISCOVERY) | set(d.CONFIRMATION) == set(d.SEASONS)
    assert not set(d.DISCOVERY) & set(d.CONFIRMATION)
    assert d.MIN_EXPECTED_PLAYS == m114.MIN_EXPECTED_PLAYS and d.NEWS_CAP == m114.NEWS_CAP
