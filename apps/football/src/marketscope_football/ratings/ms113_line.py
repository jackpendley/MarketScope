"""MS-113 section E (design_ms113.py): which slot each on-field lineman plays, and which linemen and tight ends a
designed run was aimed at. Pure functions plus one join that adds both to MS-106's play table."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .design_ms113 import (DEPTH_LEAD_HOURS, FILL_ORDER, LOC_ONLY, MIRROR, RESPONSIBILITY, ROSTER_SLOTS,
                           SLOT_ORDER)


def assign_slots(on_field: list[str], chart: dict[str, list[tuple[str, float]]],
                 roster_pos: dict[str, str]) -> dict[str, str]:
    """Slot per on-field lineman (E1). chart: player -> [(slot, rank)] from the chart in effect; roster_pos:
    player -> roster position (T, G, C...). Steps: listed starters (rank 1); any listed slot (best rank first,
    slots in SLOT_ORDER); roster position; the first empty slot in FILL_ORDER. A sixth lineman gets none."""
    slots: dict[str, str] = {}
    free = list(SLOT_ORDER)
    left = list(on_field)

    def place(p: str, s: str) -> None:
        slots[p] = s
        free.remove(s)
        left.remove(p)

    for s in SLOT_ORDER:  # 1. starters
        for p in list(left):
            if s in free and any(sl == s and r == 1 for sl, r in chart.get(p, [])):
                place(p, s)
                break
    for p in sorted(left, key=lambda q: min([r for _, r in chart.get(q, [])] or [np.inf])):  # 2. listed slots
        for s, _ in sorted(chart.get(p, []), key=lambda x: (x[1], SLOT_ORDER.index(x[0]))):
            if s in free and p in left:
                place(p, s)
    for p in list(left):  # 3. roster position
        for s in ROSTER_SLOTS.get(roster_pos.get(p, ""), ()):
            if s in free and p in left:
                place(p, s)
    for p in list(left):  # 4. first empty slot
        if free:
            place(p, next(s for s in FILL_ORDER if s in free))
    return slots


def _row(location, gap) -> dict[str, float]:
    """Slot weights for a run direction (left-side rows mirrored for the right)."""
    if location not in ("left", "right", "middle"):
        return {}
    if location == "middle":
        return dict(RESPONSIBILITY[("middle", None)])
    key = ("left", gap) if gap in ("end", "tackle", "guard") else None
    row = RESPONSIBILITY[key] if key else LOC_ONLY["left"]
    return {MIRROR[s]: w for s, w in row.items()} if location == "right" else dict(row)


def responsibility(location, gap, slots: dict[str, str], tes: list[str]) -> dict[str, float]:
    """Player -> responsibility weight for one designed run (E2). Slot weights go to the lineman in that slot; the
    TE weight is split equally among on-field TEs and dropped without one; weights are not renormalized."""
    by_slot = {s: p for p, s in slots.items()}
    out: dict[str, float] = {}
    for s, w in _row(location, gap).items():
        if s == "TE":
            for t in tes:
                out[t] = out.get(t, 0.0) + w / len(tes)
        elif s in by_slot:
            out[by_slot[s]] = out.get(by_slot[s], 0.0) + w
    return out


def chart_lookup(depth: pd.DataFrame, games: pd.DataFrame) -> dict[tuple[str, str], dict]:
    """(game_id, team) -> {player: [(slot, rank)]} for games (game_id, season, week, kickoff_utc, home, away): the
    weekly chart of that season and week (the latest earlier week when that week has none), or the latest
    timestamped chart at least DEPTH_LEAD_HOURS before kickoff."""
    ol = depth[depth["slot"].isin(SLOT_ORDER)]
    weekly = ol[ol["week"].notna()]
    stamped = ol[ol["dt"].notna()].sort_values("dt")
    out: dict[tuple[str, str], dict] = {}
    lead = pd.Timedelta(hours=DEPTH_LEAD_HOURS)
    wk_index = {k: g for k, g in weekly.groupby(["season", "team"])}
    st_index = {k: g for k, g in stamped.groupby("team")}
    for g in games.itertuples(index=False):
        for team in (g.home, g.away):
            if g.season <= 2024:
                rows = wk_index.get((g.season, team))
                if rows is None:
                    continue
                earlier = rows.loc[rows["week"] <= g.week, "week"]
                rows = rows[rows["week"] == (earlier.max() if len(earlier) else rows["week"].min())]
            else:
                rows = st_index.get(team)
                if rows is None:
                    continue
                before = rows[rows["dt"] <= g.kickoff_utc - lead]
                if before.empty:
                    continue
                rows = before[before["dt"] == before["dt"].max()]
            chart: dict[str, list] = {}
            for p, s, r in zip(rows["player"], rows["slot"], rows["rank"]):
                chart.setdefault(p, []).append((s, float(r) if pd.notna(r) else 9.0))
            out[(g.game_id, team)] = chart
    return out


def add_direction(d: pd.DataFrame, direction: pd.DataFrame, charts: dict, pos: dict,
                  roster_pos: dict) -> pd.DataFrame:
    """MS-106 plays plus `dir`: for designed runs, {player: responsibility weight}; empty elsewhere."""
    dirn = direction.set_index(["game_id", "play_id"])[["run_location", "run_gap"]]
    key = pd.MultiIndex.from_arrays([d["game_id"], d["play_id"].astype(float)])
    dirn.index = pd.MultiIndex.from_arrays([dirn.index.get_level_values(0),
                                            dirn.index.get_level_values(1).astype(float)])
    loc = dirn["run_location"].reindex(key).to_numpy()
    gap = dirn["run_gap"].reindex(key).to_numpy()
    out = []
    for kind, off, team, gid, lo, ga in zip(d["kind"], d["off"], d["off_team"], d["game_id"], loc, gap):
        if kind != "run" or not isinstance(lo, str):
            out.append({})
            continue
        ol = [p for p in off if pos.get(p) == "OL"]
        tes = [p for p in off if pos.get(p) == "TE"]
        slots = assign_slots(ol, charts.get((gid, team), {}), roster_pos)
        out.append(responsibility(lo, ga if isinstance(ga, str) else None, slots, tes))
    return d.assign(dir=out)


def game_level_runs(runs: pd.DataFrame, charts: dict, snaps: pd.DataFrame, pos: dict,
                    roster_pos: dict) -> pd.DataFrame:
    """E5 (2026, no participation): each designed run's {player: responsibility weight x snap share}. The game's
    five linemen with the most snaps take slots by E1 (so a backup who played takes the absent starter's slot), and
    every TE with snaps shares the TE weight. runs: game_id, play_id, off_team, run_location, run_gap. snaps: game_id, team, player,
    share (snaps / team offensive plays)."""
    share = {(g, t): dict(zip(x["player"], x["share"])) for (g, t), x in snaps.groupby(["game_id", "team"])}
    cache: dict = {}
    out = []
    for gid, team, lo, ga in zip(runs["game_id"], runs["off_team"], runs["run_location"], runs["run_gap"]):
        key = (gid, team)
        if key not in cache:
            sh = share.get(key, {})
            chart = charts.get(key, {})
            ol = sorted([p for p, x in sh.items() if pos.get(p) == "OL" and x > 0], key=lambda q: -sh[q])[:5]
            slots = assign_slots(ol, chart, roster_pos)
            tes = [p for p, x in sh.items() if pos.get(p) == "TE" and x > 0]
            cache[key] = (slots, tes, sh)
        slots, tes, sh = cache[key]
        if not isinstance(lo, str):
            out.append({})
            continue
        w = responsibility(lo, ga if isinstance(ga, str) else None, slots, tes)
        out.append({p: x * sh.get(p, 0.0) for p, x in w.items()})
    return runs.assign(dir=out)
