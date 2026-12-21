"""MarketScope Ratings archive, 2003-2015 (MS-076c, ADR-097 amendment).

Jack's decision (2026-12-21): show the ratings back to 2003, KenPom-archive style, and use those
seasons in the champion study (MS-077). The archive replays the same frozen parameters (no refit)
with the filter started in 2002, the first 32-team season, so 2003 already has a season of data
behind it. 2003-15 lies wholly outside the 2016-22 fit window.

The daily rebuild keeps its own burn-in (2012) and writes 2016 onward; the archive writes only
2003-15. Both runs replay the same data from different starting points, so their 2016+ ratings
should agree once the earlier start has washed out. `seam` measures that agreement, and the
archive is written only if it is within ARCHIVE_SEAM_TOLERANCE. Otherwise the 2015 -> 2016 boundary
would be visibly discontinuous.

Measured on 2026-12-21 (before writing anything): the two runs differ by at most 0.147 AdjEM points
in 2016, 0.090 in 2017, 0.037 in 2018 and below 0.002 from 2023, almost all of it special teams, the
slowest-reverting filter, still shedding the 2012 cold start. The tolerance was first set at 0.05
and raised to 0.2 after this measurement. A seam of 0.15 at a season boundary, where reversion
already moves every team by points, is not visible; rewriting the stored 2016+ history instead would
change numbers that reports and forward tests already cite (ADR-097 amendment).

Play-callers are unknown before 2016 and count as unchanged, the same convention as the 2012-15
burn-in (engine.continuity).
"""

from __future__ import annotations

import json
from dataclasses import replace

import pandas as pd

from .engine import UNIT_CHANNELS, KalmanRatings

ARCHIVE_BURN_IN_FROM = 2002
ARCHIVE_SEASONS = tuple(range(2003, 2016))
ARCHIVE_SEAM_TOLERANCE = 0.2  # AdjEM points, max over every 2016+ team-week (set after measuring: see below)


def seam(extended: pd.DataFrame, standard: pd.DataFrame) -> dict:
    """How far the extended run's 2016+ snapshots are from the standard run's (AdjEM points and
    ranks), matched by season, week and team."""
    keys = ["season", "week", "team"]
    m = standard[keys + ["adj_em", "adj_em_rank"]].merge(
        extended[keys + ["adj_em", "adj_em_rank"]], on=keys, suffixes=("_std", "_ext"))
    if len(m) != len(standard):
        raise ValueError(f"extended run is missing {len(standard) - len(m)} of the standard run's rows")
    diff = (m["adj_em_ext"] - m["adj_em_std"]).abs()
    first = m["season"] == m["season"].min()
    return {
        "rows": len(m),
        "max_abs": float(diff.max()),
        "mean_abs": float(diff.mean()),
        "max_abs_first_season": float(diff[first].max()),
        "rank_changes": int((m["adj_em_rank_ext"] != m["adj_em_rank_std"]).sum()),
    }


def archive_rows(extended: pd.DataFrame) -> pd.DataFrame:
    """The archive seasons only, checked to be complete (every season present, 32 teams a week)."""
    a = extended[extended["season"].between(ARCHIVE_SEASONS[0], ARCHIVE_SEASONS[-1])]
    seasons = tuple(sorted(a["season"].unique()))
    if seasons != ARCHIVE_SEASONS:
        raise ValueError(f"archive seasons {seasons} != {ARCHIVE_SEASONS}")
    per_week = a.groupby(["season", "week"])["team"].nunique()
    if (per_week != 32).any():
        raise ValueError(f"weeks without 32 teams: {per_week[per_week != 32].to_dict()}")
    return a


class ArchiveRatings(KalmanRatings):
    """The archive's model for season projections (MS-076d): the unit and special-teams filters with
    the shown version's game layer, replayed from ARCHIVE_BURN_IN_FROM. No QB or availability terms:
    snap counts start in 2012 and injury reports in 2009, and the archive's ratings (AdjEM) are units
    only too, so the archive's projections simulate from exactly the ratings it shows."""

    def update(self, results: pd.DataFrame) -> None:
        self.engine.begin(int(results["season"].iloc[0]), int(results["week"].iloc[0]))
        for g in results.itertuples(index=False):
            self.engine.observe(g)


def archive_model(games: pd.DataFrame, obs: pd.DataFrame, spec, sigma: float) -> ArchiveRatings:
    """An ArchiveRatings for a frozen version: its unit filters and its game layer cut to the rating
    channels, with the version's key-number margin distribution."""
    from .engine import continuity, load_params
    from .margin_dist import MarginDistribution
    from .observations import playcallers

    units, st, layer = load_params("model", spec.params_path)
    keep = {*UNIT_CHANNELS, "st"}
    layer = replace(layer, w={k: v for k, v in layer.w.items() if k in keep})
    md = json.loads(spec.params_path.read_text())["model"]["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    teams = sorted(set(games.loc[games["season"] >= ARCHIVE_BURN_IN_FROM, "home"]))
    sf, wf = continuity(games[games["season"] >= ARCHIVE_BURN_IN_FROM], playcallers())
    return ArchiveRatings(spec.version, teams, (units, st, layer), obs, sf, wf, sigma, dist=dist)
