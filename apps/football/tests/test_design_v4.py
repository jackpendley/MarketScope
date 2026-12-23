"""ratings-v4's frozen design is consistent with v3's (no values)."""

from marketscope_football.ratings import design_v3 as v3
from marketscope_football.ratings import design_v4 as v4


def test_v4_keeps_v3s_build_seasons_and_bounds():
    assert v4.PBP_BUILD == v3.PBP_BUILD and v4.FIT_SEASONS == v3.FIT_SEASONS
    assert (v4.MAX_D_MARGIN_MAE, v4.MAX_D_LOG_LOSS, v4.FORWARD_GAMES) == (v3.MAX_D_MARGIN_MAE, v3.MAX_D_LOG_LOSS,
                                                                         v3.FORWARD_GAMES)
    assert min(v4.FIT_SEASONS) < v4.VALUE_FROM <= max(v4.FIT_SEASONS) < min(v4.VALIDATION_SEASONS)
    assert v4.SEEN_SEASON not in v4.VALIDATION_SEASONS and v4.RETROSPECTIVE_SEASON > v4.SEEN_SEASON
