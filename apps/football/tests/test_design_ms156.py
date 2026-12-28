"""MS-156's frozen design is consistent with the exploratory check it follows (no values)."""

from marketscope_football.ratings import design_ms156 as d


def test_groups_and_limits():
    assert set(d.APPLY_GROUPS) == {"OL", "DL", "LB", "DB"}
    assert 0 < d.EXCESS_LIMIT < 0.2 and d.MIN_PLAYS == 500 and d.SHUFFLES >= 100
