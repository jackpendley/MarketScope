"""License class of every data source the football pipeline reads (ADR-085, docs/DATA_SOURCES.md).

- cc-by: nflverse data (CC-BY 4.0). Usable in the product with attribution.
- model-input: may feed a model; derived values may be shown, the raw tables are never republished.
  Next Gen Stats (NFL terms: personal, non-commercial), PFR-derived tables (Sports-Reference data-use
  policy), OverTheCap contracts, ffverse expected points, ESPN and Sleeper feeds.
- share-alike: FTN charting and FTN-sourced participation (CC-BY-SA 4.0). Since ADR-088 they may feed models
  and the site, attributed "FTN Data via nflverse"; values derived from them are published under CC-BY-SA;
  raw tables are never republished.
- noncommercial: NFL Big Data Bowl data (Kaggle; competition rules allow non-commercial and academic use; the
  2024 and 2027 data is CC BY-NC 4.0). Since ADR-129 (Jack, 2026-12-22) it may feed models and values shown on the
  site while the site stays non-commercial, attributed "NFL Big Data Bowl (NGS tracking, PFF charting) via Kaggle".
  Raw files stay in Jack's local download and are never committed or republished. Every feature derived from it is
  listed in NONCOMMERCIAL_DERIVED, so it can be removed if the site ever earns money.
- research-only: never in the product or the database: hand-copied article tables (ESPN win rates).

A test checks that every player_data loader is registered and that no product module calls a
research-only loader.
"""

from __future__ import annotations

CC_BY, MODEL_INPUT, SHARE_ALIKE, RESEARCH_ONLY = "cc-by", "model-input", "share-alike", "research-only"
NONCOMMERCIAL = "noncommercial"

LOADERS = {
    # ratings/player_data.py (MS-066)
    "snap_counts": MODEL_INPUT,  # PFR snap counts via nflverse; the NFL's game books once nflverse switches (ADR-186)
    "pfr_defense": MODEL_INPUT,
    "pfr_passing": MODEL_INPUT,
    "pfr_rushing": MODEL_INPUT,
    "player_stats": CC_BY,
    "ff_opportunity": MODEL_INPUT,
    "ngs_rushing": MODEL_INPUT,
    "contracts": MODEL_INPUT,
    "kicks": CC_BY,
    # MS-067
    "participation": SHARE_ALIKE,  # 2016-22 NGS-sourced (model input); 2023+ FTN-sourced (CC-BY-SA, ADR-088)
    "play_values": CC_BY,
    "player_stats_full": CC_BY,
    "ftn_charting": SHARE_ALIKE,
    # MS-106
    "participation_detail": SHARE_ALIKE,  # as participation
    "penalty_players": CC_BY,
    "pfr_full": MODEL_INPUT,
    "ngs_pass_rec": MODEL_INPUT,
    "receptions": CC_BY,
    "draft_and_birth": CC_BY,
    # MS-161
    "ngs_extra": MODEL_INPUT,
    "receiving_yards": CC_BY,
    # MS-113
    "depth_slots": CC_BY,
    "pbp_direction": CC_BY,
    "special_teams": CC_BY,
    "bdb_2021_blocking": NONCOMMERCIAL,
    "bdb_2022_player_play": NONCOMMERCIAL,  # withdrawn from Kaggle; unused since MS-113 Amendment A
    "bdb_2027_player_play": NONCOMMERCIAL,
    "bdb_2027_cohort": NONCOMMERCIAL,
}

# advanced_stats.py and play_stats.py (MS-160, MS-161): nflreadpy calls whose derived season values are shown on the site.
SITE_DISPLAY = {
    "load_nextgen_stats": MODEL_INPUT,
    "load_pfr_advstats": MODEL_INPUT,
    "load_player_stats": CC_BY,
    "load_players": CC_BY,
    "load_pbp": CC_BY,
    "load_snap_counts": MODEL_INPUT,
    "load_participation": SHARE_ALIKE,  # who was on the field for each dropback, counted into routes
    "load_ftn_charting": SHARE_ALIKE,  # drop, catchable and turnover-worthy rates
}

# Features and values derived from NONCOMMERCIAL loaders (MS-113, ratings/ms113.py). Anything computed from one of
# these carries the class: every MS-113 player value (via the charted prior and the PR:off:OL penalty) and the line
# units' protection share. MS-106 values (the site's) use none of them.
NONCOMMERCIAL_DERIVED: tuple[str, ...] = (
    "charted_block_prior",  # F3: predicted pressure-allowed rate minus the group mean, prior of PR offense columns
    "pr_off_ol_eb_penalty",  # F2: the PR:off:OL penalty from the charted rates' split-half reliability
    "te_route_rate",  # H2: predicted TE route rate (r_hat), splits TE value and scales the TE prior
    "route_factor",  # MS-161 play_stats.ROUTE_FACTOR: TE and RB routes per on-field dropback (2021 charted roles)
    "line_share_protection",  # G2: share of charted pressures charged to linemen (line allocation)
)

RESEARCH_ONLY_CALLS: tuple[str, ...] = ()  # FTN loaders moved to share-alike (ADR-088); none left in code
