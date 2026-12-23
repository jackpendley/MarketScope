"""MS-113 Amendment A is consistent with the frozen design (no values)."""

from marketscope_football.ratings import design_ms113a as a


def test_sources_cover_the_o2_seasons():
    assert set(a.O2_SEASONS) == {s for seasons in a.SOURCES.values() for s in seasons}
    assert a.SOURCES["ngs"] == a.ROOKIE_SEASONS == (2023, 2024, 2025)
    assert {"route_ran", "pressure_allowed", "nfl_id", "game_id", "play_id"} <= set(a.BDB_2027_COLUMNS)
