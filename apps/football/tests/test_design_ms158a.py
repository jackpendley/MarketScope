"""MS-158 Amendment A names its price format (no values)."""

from marketscope_football.ratings import design_ms158a as a


def test_price_format():
    assert a.PRICE_FORMAT == "decimal"
