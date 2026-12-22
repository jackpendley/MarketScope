"""MS-114's frozen design is internally consistent (no values)."""

from marketscope_football.ratings import design_ms114 as d


def test_periods_are_disjoint_and_cover_the_value_seasons():
    periods = d.DISCOVERY + d.CONFIRMATION + d.FORWARD
    assert len(set(periods)) == len(periods)
    assert set(periods) == set(d.VALUE_SEASONS)


def test_group_split_covers_every_position_group():
    assert set(d.GROUP_SPLIT) == {"QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"}
