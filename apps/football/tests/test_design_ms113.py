"""MS-113's frozen design is internally consistent (no values)."""

from marketscope_football.ratings import design_ms113 as d


def test_responsibility_rows_sum_to_one_and_mirror():
    for row in list(d.RESPONSIBILITY.values()) + list(d.LOC_ONLY.values()):
        assert abs(sum(row.values()) - 1.0) < 1e-9
        assert set(row) <= set(d.SLOT_ORDER) | {"TE"}
    assert {d.MIRROR[d.MIRROR[s]] for s in d.MIRROR} == set(d.MIRROR)


def test_slot_orders_cover_the_line():
    assert set(d.FILL_ORDER) == set(d.SLOT_ORDER)
    assert all(set(v) <= set(d.SLOT_ORDER) for v in d.ROSTER_SLOTS.values())
    assert d.GROUPS[-2:] == ("K", "P")
