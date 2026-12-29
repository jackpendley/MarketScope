"""The frozen model versions (MS-032b, ADR-039). ratings-v1 = the parameters in params.json as of the
freeze; their canonical sha256 is pinned here and checked by a test, so any change to the model's
parameters must come with a new version (and new rows), never a silent edit.

ratings-v1.1 (MS-060, ADR-077) is ratings-v1 with corrected availability inputs: starter rule R6
and departed players counted as absent. Its design is pre-registered in design_v1_1.py; its
parameters live in params_v1_1.json and are pinned the same way once fitted.

ratings-v1.2 (design_v1_2.py, design_v1_2_timing.py) adds the post-inactives inputs (inactive lists, a
75-minute chart lead, ESPN and Sleeper news for live estimates) and memory-matched availability with
receivers by target share plus the QB-head coach pairing. It runs live beside v1.1 once fitted; the site
keeps showing v1.1 until gate 2.

ratings-v1.5 (design_v1_5.py, MS-166, ADR-174) is v1.1 with a better starter rule (R7): the same parameters, so the
same ratings. It is the shown version; v1.1 keeps running because gate 2 is judged against it."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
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
    inactives: bool = False  # the game week's inactive list counts (ratings-v1.2)
    depth_lead_minutes: int = 24 * 60  # timestamped depth charts at least this long before kickoff
    memory: bool = False  # memory-matched availability, receiver targets, QB-head coach pairing (v1.2)
    news: bool = False  # ESPN and Sleeper news in live estimates (v1.2)
    ol_pm: bool = False  # linemen's role weighted by pass-protection plus-minus (v1.3, MS-066 OL-b)
    player_value: bool = False  # availability as (p - a) x player value, one feature (v1.4, MS-067b C3)
    pbp_build: str = "pre7"  # the nflfastR build it was fitted on (ADR-122): pre7, or 7 (ratings-v3)
    value_v4: bool = False  # adds (p - a) x MS-106 player value beside the memory terms (ratings-v4, design_v4.py)
    ratings_from: str | None = None  # another version with the same parameters: its ratings and 2003-15 archive (v1.5)
    qb_v5: bool = False  # QB term split into expected change and same starter, plus first starts (ratings-v5, design_v5.py)


V1 = ModelSpec(MODEL_VERSION, PARAMS_PATH, PARAMS_PATH.with_name("simulation.json"), "R5", False)
V1_1 = ModelSpec("ratings-v1.1", PARAMS_PATH.with_name("params_v1_1.json"),
                 PARAMS_PATH.with_name("simulation_v1_1.json"), "R6", True)
FROZEN_PARAMS_V1_1_SHA256 = "2a7020841d55a57f8348a8cd1cf0353b89645eb0df382faeaa02d83c99338574"  # adopted 2026-12-18 (reports/ratings-v1.1.md)
V1_2 = ModelSpec("ratings-v1.2", PARAMS_PATH.with_name("params_v1_2.json"), PARAMS_PATH.with_name("simulation_v1_2.json"),
                 "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True)
V1_3 = ModelSpec("ratings-v1.3", PARAMS_PATH.with_name("params_v1_3.json"), PARAMS_PATH.with_name("simulation_v1_3.json"),
                 "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True, ol_pm=True)
V1_4 = ModelSpec("ratings-v1.4", PARAMS_PATH.with_name("params_v1_4.json"), PARAMS_PATH.with_name("simulation_v1_4.json"),
                 "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True, player_value=True)
V3 = ModelSpec("ratings-v3", PARAMS_PATH.with_name("params_v3.json"), PARAMS_PATH.with_name("simulation_v3.json"),
               "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True, pbp_build="7")
V4 = ModelSpec("ratings-v4", PARAMS_PATH.with_name("params_v4.json"), PARAMS_PATH.with_name("simulation_v4.json"),
               "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True, pbp_build="7", value_v4=True)
V5 = ModelSpec("ratings-v5", PARAMS_PATH.with_name("params_v5.json"), PARAMS_PATH.with_name("simulation_v5.json"),
               "R6", True, inactives=True, depth_lead_minutes=75, memory=True, news=True, pbp_build="7", qb_v5=True)
V1_5 = replace(V1_1, version="ratings-v1.5", starter_rule="R7", ratings_from="ratings-v1.1")
FROZEN_PARAMS_V3_SHA256 = "4ba7380d2550b8593fd4ba88b6a98c0a7db5cc2c75dceab6ff7493d28a305df5"  # fitted 2026-12-22; candidate after the retrospective check (reports/ratings-v3.md)
FROZEN_PARAMS_V1_4_SHA256: str | None = None  # pinned once fitted (reports/ratings-v1.4.md)
FROZEN_PARAMS_V1_3_SHA256: str | None = None  # pinned once fitted (reports/ratings-v1.3.md)
FROZEN_PARAMS_V1_2_SHA256 = "dd7707d7e94bea3625bdff5813a0c9a6a6c22d7436e6e0bae8976bc3f96d142b"  # fitted, gate 1 passed 2026-12-21 (reports/ratings-v1.2.md)


def variant(spec: ModelSpec, name: str, **changes) -> ModelSpec:
    """A reported comparison (never a live version), e.g. v1.2 without inactives."""
    return replace(spec, version=name, **changes)


def params_sha256(path: Path = PARAMS_PATH) -> str:
    canonical = json.dumps(json.loads(path.read_text()), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def live_specs() -> list[ModelSpec]:
    """Versions in the live forward test: ratings-v1 always (pre-registered, ADR-039), ratings-v1.1 and
    ratings-v1.2 and ratings-v1.3 once fitted and through their pre-live checks (their params files exist
    only then), and ratings-v1.5. It comes last of its build, so a failure in it can't stop the others' estimates."""
    from ..pbp import PBP_BUILD

    return [s for s in (V1, V1_1, V1_2, V1_3, V1_4, V1_5, V3, V5) if s.params_path.exists() and s.pbp_build == PBP_BUILD]


def require_build(spec: ModelSpec) -> None:
    """A version runs only in the play-by-play build it was fitted on (ADR-122)."""
    from ..pbp import PBP_BUILD

    if spec.pbp_build != PBP_BUILD:
        raise RuntimeError(f"{spec.version} needs play-by-play build {spec.pbp_build!r}; this process reads "
                           f"{PBP_BUILD!r} (set MARKETSCOPE_PBP_BUILD)")


def shown_spec() -> ModelSpec:
    """The version the site shows: ratings-v1.5 (ADR-174). ratings-v1.2 is a candidate until its gate 2
    (design_v1_2.py, step 10) switches it, which changes this function in its own commit."""
    return V1_5

