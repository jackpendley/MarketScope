"""MS-161's frozen design: what each variant uses."""

from marketscope_football.ratings import design_ms106 as d6
from marketscope_football.ratings import design_ms161 as d


def test_the_published_features_are_untouched_and_the_passing_denominator_is_fixed():
    assert dict((n, den) for n, _, den in d6.FEATURES["QB"])["time_to_throw"] == "ngs_att"
    b = {n: den for n, _, den in d.FEATURES_B["QB"]}
    assert b["time_to_throw"] == b["aggressiveness"] == "ngs_pass_att"
    for g in d6.GROUPS:
        assert [f[0] for f in d.FEATURES_B[g]] == [f[0] for f in d6.FEATURES[g]]


def test_the_extension_adds_only_to_skill_positions_without_repeating_a_feature():
    assert set(d.NEW_FEATURES) == {"QB", "RB", "WR", "TE"}
    for g, feats in d.FEATURES_C.items():
        names = [f[0] for f in feats]
        assert len(names) == len(set(names))
        assert names[:len(d.FEATURES_B[g])] == [f[0] for f in d.FEATURES_B[g]]
