"""Rule R7: who starts at quarterback, for ratings-v1.5 (MS-166, pre-registered in design_v1_5.py). R6 (qb._r6) with
four changes: a QB who was inactive and hurt last game needs evidence of a return; ESPN's Out and Injured Reserve
count (live only); a starter who left hurt gets a measured chance instead of 1; and the replacement is the healthy
backup who started most recently."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import nflreadpy as nfl
import pandas as pd

from ..schedules import FRANCHISE
from .design_v1_5 import STATUS_FINAL_HOURS
from .observations import per_season
from .qb import DEPTH_LEAD, TIMESTAMPED_DEPTH_FROM, P_PLAYS_QUESTIONABLE, _context, qb_ids
from .rosters import INACTIVE, RosterStatus

CHANCE_FILE = Path(__file__).resolve().with_name("starter_chance_v1_5.json")  # frozen by ratings.v1_5
FINAL = pd.Timedelta(hours=STATUS_FINAL_HOURS)
DOWN = ("Out", "Doubtful")
ESPN_STATUSES = ("Out", "Injured Reserve")


def left_hurt(plays: pd.DataFrame, qbs: set[str]) -> pd.DataFrame:
    """game_id, team, starter_id for starters who left hurt: the play-by-play says he was injured, he took no dropback
    after the last such note, and another QB of his team did. plays: game_id, play_id, posteam, desc, qb_dropback, passer
    ("G.Smith"), passer_id. The starter is qb.starters_from_dropbacks' (the first QB to drop back)."""
    plays = plays.sort_values(["game_id", "play_id"])
    notes = plays[plays["desc"].fillna("").str.contains(" was injured")]
    by_game = {k: g for k, g in notes.groupby("game_id")}
    drops = plays[(plays["qb_dropback"] == 1) & plays["passer_id"].isin(qbs)]
    rows = []
    for (gid, team), g in drops.groupby(["game_id", "posteam"]):
        first = g.iloc[0]
        if gid not in by_game or not isinstance(first["passer"], str):
            continue
        n = by_game[gid]
        hurt = n[n["desc"].str.contains(rf"-\d+-{re.escape(first['passer'])} was injured")]
        if hurt.empty:
            continue
        last = hurt["play_id"].max()
        his = g.loc[g["passer_id"] == first["passer_id"], "play_id"].max()
        if his <= last and (g["play_id"] > last).any():
            rows.append((gid, FRANCHISE.get(team, team), first["passer_id"]))
    return pd.DataFrame(rows, columns=["game_id", "team", "starter_id"])


def load_left_hurt(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """left_hurt for each season. The injury notes are only in nflverse's full play-by-play (the pinned files leave out
    the text), and don't depend on the build."""
    qbs = qb_ids()

    def fetch(s):
        return left_hurt(nfl.load_pbp([s]).select("game_id", "play_id", "posteam", "desc", "qb_dropback", "passer",
                                                  "passer_id").to_pandas(), qbs)
    return per_season("qb_left_hurt", seasons, fetch, refresh)


def next_starts(hurt: pd.DataFrame, tg: pd.DataFrame) -> pd.DataFrame:
    """season and `started` (did he start his team's next game that season?) for each starter who left hurt and whose
    team has played again. tg: qb.team_games."""
    out = {(r.game_id, r.team): r.starter_id for r in hurt.itertuples(index=False)}
    rows, last = [], {}
    for r in tg[tg["actual_qb"].notna()].sort_values(["kickoff_utc", "game_id"]).itertuples(index=False):
        before = last.get((r.season, r.team))
        if before in out:
            rows.append((r.season, r.actual_qb == out[before]))
        last[(r.season, r.team)] = (r.game_id, r.team)
    return pd.DataFrame(rows, columns=["season", "started"])


def frozen_chance() -> float:
    return float(json.loads(CHANCE_FILE.read_text())["p_left_hurt"])


def espn_reports(injuries: pd.DataFrame, news: pd.DataFrame | None, games: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """The report with ESPN's Out and Injured Reserve quarterbacks as Out for their team's next game (design, rule 2).
    news: v1_2_inputs.load_news."""
    if news is None or news.empty:
        return injuries
    sides = pd.concat([games.assign(team=games["home"]), games.assign(team=games["away"])])
    ahead = sides[(sides["kickoff_utc"] > now) & sides["margin"].isna()].sort_values("kickoff_utc").groupby("team").first()
    before = sides[sides["kickoff_utc"] <= now].groupby("team")["kickoff_utc"].max()
    out = []
    for r in news[(news["source"] == "espn") & (news["position"] == "QB") & news["status"].isin(ESPN_STATUSES)
                  ].itertuples(index=False):
        team = FRANCHISE.get(r.team, r.team)
        if team not in ahead.index:
            continue
        g = ahead.loc[team]
        recent = pd.notna(r.source_updated_at) and team in before.index and r.source_updated_at > before[team]
        day = g["kickoff_utc"].tz_convert("America/New_York").date()
        later = pd.notna(r.return_date) and pd.Timestamp(r.return_date).date() > day
        if r.status == "Injured Reserve" or recent or later:
            out.append({"season": int(g["season"]), "week": int(g["week"]), "team": team, "gsis_id": r.gsis_id,
                        "position": "QB", "report_status": "Out", "practice_status": None})
    if not out:
        return injuries
    return pd.concat([injuries, pd.DataFrame(out)], ignore_index=True).drop_duplicates(
        ["season", "week", "team", "gsis_id"], keep="last")


def r7(tg: pd.DataFrame, depth: pd.DataFrame, injuries: pd.DataFrame, rosters: pd.DataFrame, hurt: pd.DataFrame,
       chance: float | dict[int, float], p_questionable: float = P_PLAYS_QUESTIONABLE, lead: pd.Timedelta = DEPTH_LEAD,
       now: pd.Timestamp | None = None, past_injuries: pd.DataFrame | None = None,
       past_rosters: pd.DataFrame | None = None, changes: frozenset[str] = frozenset({"back", "hurt", "replacement"})
       ) -> pd.DataFrame:
    """R7's expected starters (the columns of qb.expected_starters). `now` (live): the estimate's time for games not yet
    played; otherwise each game is estimated `lead` before kickoff. `past_injuries` and `past_rosters` describe finished
    games when `injuries` and `rosters` have been cut to what was public (the test). `chance`: P_LEFT_HURT, or one per
    season. `changes`: which of the rule's changes apply (for the reported comparisons)."""
    tg = _context(tg, depth, injuries, lead)
    done = tg["actual_qb"].notna()
    key = ["season", "week", "team", "gsis_id"]
    this = injuries.drop_duplicates(key, keep="last").set_index(key)
    status, practice = this["report_status"].to_dict(), this["practice_status"].to_dict()
    past = (injuries if past_injuries is None else past_injuries).drop_duplicates(key, keep="last").set_index(key)
    past_status, past_practice = past["report_status"].to_dict(), past["practice_status"].to_dict()
    roster, past_roster = RosterStatus(rosters), RosterStatus(rosters if past_rosters is None else past_rosters)
    has_status = {k[:3] for k, v in status.items() if isinstance(v, str)}
    left = {(r.game_id, r.team): r.starter_id for r in hurt.itertuples(index=False)}

    def out(r, qb) -> bool:
        return (not isinstance(qb, str) or status.get((r.season, r.week, r.team, qb)) in DOWN
                or roster.unavailable(r.season, r.week, r.team, qb))

    def practiced(r, qb, *how: str) -> bool:
        return str(practice.get((r.season, r.week, r.team, qb)) or "").startswith(how)

    def was_inactive_hurt(r, week: int, qb) -> bool:
        s = past_status.get((r.season, week, r.team, qb))
        limited = str(past_practice.get((r.season, week, r.team, qb)) or "").startswith(("Did Not", "Limited"))
        return s in DOWN or (past_roster.status.get((r.season, week, r.team, qb)) == INACTIVE
                             and (isinstance(s, str) or limited))

    started: dict[tuple[int, str], list[tuple[str, int, str]]] = defaultdict(list)  # (game, week, starter), oldest first
    exp, alt, p = [], [], []
    for r in tg.itertuples(index=False):
        at = now if now is not None and r.kickoff_utc > now else r.kickoff_utc - lead
        final = r.kickoff_utc - at <= FINAL and (r.season, r.week, r.team) in has_status
        earlier = started[(r.season, r.team)]

        def healthy(qb) -> bool:
            if out(r, qb):
                return False
            if "back" not in changes or not earlier or not was_inactive_hurt(r, earlier[-1][1], qb):
                return True
            return final or practiced(r, qb, "Limited", "Full")

        chart = [q for q in (r.dc1, r.dc2) if isinstance(q, str)]
        fit = [q for q in chart if healthy(q)]
        if r.first_game or r.prev_qb is None:
            e = fit[0] if fit else (chart[0] if chart else r.prev_qb)
            a, pe = next((q for q in fit if q != e), None), 1.0
        else:
            recent = [q for *_, q in reversed(earlier) if q != r.prev_qb and healthy(q)] if "replacement" in changes else []
            repl = next(iter([*recent, *(q for q in fit if q != r.prev_qb)]), None)
            if repl is None:  # nobody known healthy: R6's choice
                repl = r.dc1 if r.dc1 != r.prev_qb else r.dc2
            open_status = not isinstance(r.status, str) and not practiced(r, r.prev_qb, "Full") and not final
            e, a, pe = r.prev_qb, repl, 1.0
            if out(r, r.prev_qb):
                e, a = repl, None
            elif (r.season >= TIMESTAMPED_DEPTH_FROM and fit and r.dc1 == fit[0] and r.dc1 != r.prev_qb
                  and (isinstance(status.get((r.season, r.week, r.team, r.dc1)), str)
                       or not practiced(r, r.dc1, "Did Not Participate"))):
                e, a = r.dc1, None
            elif r.status == "Questionable":
                pe = p_questionable
            elif "hurt" in changes and open_status and left.get((earlier[-1][0], r.team) if earlier else None) == r.prev_qb:
                pe = chance if isinstance(chance, float) else chance[r.season]
                if pe < 0.5 and isinstance(repl, str):
                    e, a, pe = repl, r.prev_qb, 1 - pe
        exp.append(e if isinstance(e, str) else None)
        alt.append(a if isinstance(a, str) else None)
        p.append(pe)
        if isinstance(r.actual_qb, str):
            earlier.append((r.game_id, r.week, r.actual_qb))
    tg["exp_qb"], tg["alt_qb"], tg["p_exp"] = exp, alt, p
    tg.loc[~done, "actual_qb"] = None
    return tg
