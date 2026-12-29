"""ratings-v5's frozen design is consistent with v3's (no values)."""

from marketscope_football.ratings import design_ms157 as ms157
from marketscope_football.ratings import design_v3 as v3
from marketscope_football.ratings import design_v5 as v5


def test_v5_keeps_v3s_build_seasons_and_bounds():
    assert v5.PBP_BUILD == v3.PBP_BUILD and v5.FIT_SEASONS == v3.FIT_SEASONS
    assert (v5.MAX_D_MARGIN_MAE, v5.MAX_D_LOG_LOSS, v5.FORWARD_GAMES) == (v3.MAX_D_MARGIN_MAE, v3.MAX_D_LOG_LOSS,
                                                                         v3.FORWARD_GAMES)
    assert max(v5.FIT_SEASONS) < min(v5.VALIDATION_SEASONS)
    assert v5.SEEN_SEASON not in v5.VALIDATION_SEASONS and v5.RETROSPECTIVE_SEASON > v5.SEEN_SEASON


def test_v5_qb_terms_and_ms157_subsets():
    assert v5.QB_FEATURES == ("qb_change", "qb_same", "qb_debut")
    assert v5.DEBUT_HISTORY_FROM < ms157.FIRST_START_FROM and v5.P_EXPECTED == ms157.P_EXPECTED
    assert v5.RESEARCH_VARIANT != v5.VERSION
