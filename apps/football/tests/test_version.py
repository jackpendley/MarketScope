"""The frozen ratings-v1 parameters must not change silently (ADR-039)."""

from marketscope_football.ratings.version import (FROZEN_PARAMS_SHA256, FROZEN_PARAMS_V1_1_SHA256,
                                                  FROZEN_PARAMS_V1_2_SHA256, MODEL_VERSION, V1, V1_1, V1_2,
                                                  live_specs, params_sha256, shown_spec)


def test_params_match_the_frozen_version():
    assert params_sha256() == FROZEN_PARAMS_SHA256, (
        f"ratings/params.json changed: {MODEL_VERSION} is frozen. Create a new model version instead.")


def test_v1_1_params_match_the_frozen_version():
    assert params_sha256(V1_1.params_path) == FROZEN_PARAMS_V1_1_SHA256, (
        "ratings/params_v1_1.json changed: ratings-v1.1 is frozen. Create a new model version instead.")


def test_v1_2_params_match_the_frozen_version():
    assert params_sha256(V1_2.params_path) == FROZEN_PARAMS_V1_2_SHA256, (
        "ratings/params_v1_2.json changed: ratings-v1.2 is frozen. Create a new model version instead.")


def test_all_three_versions_are_live_and_v1_1_is_shown_until_v1_2_passes_gate_2():
    assert live_specs() == [V1, V1_1, V1_2] and shown_spec() == V1_1
    assert (V1_1.inactives, V1_1.memory, V1_1.news, V1_1.depth_lead_minutes) == (False, False, False, 24 * 60)
    assert (V1_2.inactives, V1_2.memory, V1_2.news, V1_2.depth_lead_minutes) == (True, True, True, 75)
    assert (V1.starter_rule, V1.count_departed) == ("R5", False)  # ratings-v1's inputs never change

