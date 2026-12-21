"""Roster status per team-week (nflverse weekly rosters), for ratings-v1.1's availability checks
(MS-060, ADR-077): a player on a reserve list (IR, PUP, NFI, suspended: "RES") or no longer on the
team (released, traded, retired, or absent from a roster the team does have that week) can't play,
even though no injury report lists him. ratings-v1 checked only the injury report for QBs and
only "RES" for other players.

Point in time: a game uses its own week's roster when nflverse has it, else the team's latest
earlier roster that season (a game more than a week ahead). INA, the game-day inactive list, is
published 90 minutes before kickoff, after every ratings-v1/v1.1 estimate, so for them it counts as
on the roster: using it would leak the answer. ratings-v1.2 also estimates after the inactives are out
(the post-inactives estimate, design_v1_2_timing.py) and uses them (`use_inactives`).
"""

from __future__ import annotations

import bisect

import nflreadpy as nfl
import pandas as pd

from ..schedules import FRANCHISE
from .observations import per_season

RESERVE = frozenset({"RES"})
DEPARTED = frozenset({"CUT", "TRD", "TRC", "TRT", "RET", "EXE"})
INACTIVE = "INA"


def load_roster_status(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """season, week, team, gsis_id, status: one row per player on a team's weekly roster."""
    def fetch(s):
        r = nfl.load_rosters_weekly([s]).select("season", "week", "team", "gsis_id", "status").to_pandas()
        r = r.dropna(subset=["gsis_id", "week"])
        df = pd.DataFrame({"season": r["season"].astype(int), "week": r["week"].astype(int),
                           "team": r["team"].map(lambda t: FRANCHISE.get(t, t)), "gsis_id": r["gsis_id"],
                           "status": r["status"].astype(str)})
        return df.drop_duplicates(["season", "week", "team", "gsis_id"], keep="last")
    return per_season("roster_status", seasons, fetch, refresh)


class RosterStatus:
    """Lookups against the roster a game would have seen: its own week's, else the latest earlier one.
    `use_inactives` (ratings-v1.2's post-inactives estimate, design_v1_2_timing.py): a player on the game
    week's inactive list (INA, public 90 minutes before kickoff) is unavailable. Only the game's own week
    counts, so last week's inactive list never carries over."""

    def __init__(self, rosters: pd.DataFrame, use_inactives: bool = False):
        self.use_inactives = use_inactives
        self.status = rosters.set_index(["season", "week", "team", "gsis_id"])["status"].to_dict()
        self.weeks: dict[tuple[int, str], list[int]] = {
            k: sorted(set(g)) for k, g in rosters.groupby(["season", "team"])["week"]}

    def roster_week(self, season: int, week: int, team: str) -> int | None:
        ws = self.weeks.get((season, team))
        if not ws:
            return None
        i = bisect.bisect_right(ws, week)
        return ws[i - 1] if i else None

    def lookup(self, season: int, week: int, team: str, player: str | None) -> str | None:
        """The player's status that week; "ABSENT" when the team has a roster but he isn't on it;
        None when the team has no roster yet or the player has no gsis_id (unknown: assume available)."""
        w = self.roster_week(season, week, team)
        if w is None or not isinstance(player, str) or player.startswith("pfr:"):
            return None
        return self.status.get((season, w, team, player), "ABSENT")

    def inactive(self, season: int, week: int, team: str, player: str | None) -> bool:
        """On this game week's inactive list (only with use_inactives)."""
        return (self.use_inactives and isinstance(player, str)
                and self.status.get((season, week, team, player)) == INACTIVE)

    def unavailable(self, season: int, week: int, team: str, player: str | None) -> bool:
        s = self.lookup(season, week, team, player)
        return (s is not None and (s in RESERVE or s in DEPARTED or s == "ABSENT")) or self.inactive(
            season, week, team, player)

    def departed(self, season: int, week: int, team: str, player: str | None) -> bool:
        s = self.lookup(season, week, team, player)
        return s is not None and (s in DEPARTED or s == "ABSENT")
