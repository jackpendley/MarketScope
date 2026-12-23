"""MS-113 Amendment B names its denominator (no values)."""

from marketscope_football.ratings import design_ms113b as b


def test_route_denominator_is_the_lineup():
    assert b.ROUTE_DENOMINATOR == "on_field_dropbacks"
