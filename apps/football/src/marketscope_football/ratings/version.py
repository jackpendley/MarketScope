"""The frozen model versions (MS-032b, ADR-039). ratings-v1 = the parameters in params.json as of the
freeze; their canonical sha256 is pinned here and checked by a test, so any change to the model's
parameters must come with a new version (and new rows), never a silent edit.

ratings-v1.1 (MS-060, ADR-077) is ratings-v1 with corrected availability inputs: starter rule R6
and departed players counted as absent. Its design is pre-registered in design_v1_1.py; its
parameters live in params_v1_1.json and are pinned the same way once fitted."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .engine import PARAMS_PATH

MODEL_VERSION = "ratings-v1"
FROZEN_PARAMS_SHA256 = "c2f6ed74f6c7e32a57899b0080815ec48b7cace82dfe9ad9a2240624340cbe2e"


@dataclass(frozen=True)
class ModelSpec:
    """What distinguishes one frozen version: its parameters and simulation files, the expected-starter
    rule (qb.py) and whether departed players count as absent (availability_adj.py)."""

    version: str
    params_path: Path
    sim_path: Path
    starter_rule: str
    count_departed: bool


V1 = ModelSpec(MODEL_VERSION, PARAMS_PATH, PARAMS_PATH.with_name("simulation.json"), "R5", False)
V1_1 = ModelSpec("ratings-v1.1", PARAMS_PATH.with_name("params_v1_1.json"),
                 PARAMS_PATH.with_name("simulation_v1_1.json"), "R6", True)
FROZEN_PARAMS_V1_1_SHA256 = "2a7020841d55a57f8348a8cd1cf0353b89645eb0df382faeaa02d83c99338574"  # adopted 2026-12-18 (reports/ratings-v1.1.md)


def params_sha256(path: Path = PARAMS_PATH) -> str:
    canonical = json.dumps(json.loads(path.read_text()), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def live_specs() -> list[ModelSpec]:
    """Versions in the live forward test: ratings-v1 always (pre-registered, ADR-039), ratings-v1.1 once
    adopted (its params file exists only then, design_v1_1.py)."""
    return [s for s in (V1, V1_1) if s.params_path.exists()]


def shown_spec() -> ModelSpec:
    """The version the site shows: the newest live one (ratings-v1.1 once adopted)."""
    return live_specs()[-1]

