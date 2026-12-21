"""Licence class of every data source the football pipeline reads (ADR-085, docs/DATA_SOURCES.md).

- cc-by: nflverse data (CC-BY 4.0). Usable in the product with attribution.
- model-input: may feed a model; derived values may be shown, the raw tables are never republished.
  Next Gen Stats (NFL terms: personal, non-commercial), PFR-derived tables (Sports-Reference data-use
  policy), OverTheCap contracts, ffverse expected points, ESPN and Sleeper feeds.
- research-only: never in the product or the database (CLAUDE.md rule 5): FTN charting and FTN-sourced
  participation (CC-BY-SA 4.0), hand-copied article tables.

A test checks that every player_data loader is registered and that no product module calls a
research-only loader.
"""

from __future__ import annotations

CC_BY, MODEL_INPUT, RESEARCH_ONLY = "cc-by", "model-input", "research-only"

LOADERS = {
    # ratings/player_data.py (MS-066)
    "snap_counts": MODEL_INPUT,  # PFR snap counts via nflverse
    "pfr_defense": MODEL_INPUT,
    "pfr_passing": MODEL_INPUT,
    "pfr_rushing": MODEL_INPUT,
    "player_stats": CC_BY,
    "ff_opportunity": MODEL_INPUT,
    "ngs_rushing": MODEL_INPUT,
    "contracts": MODEL_INPUT,
    "kicks": CC_BY,
}

RESEARCH_ONLY_CALLS = ("load_ftn_charting", "load_participation")
