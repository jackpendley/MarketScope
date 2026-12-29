"""The matchup injuries view (MS-061): every listed player behind a model estimate, and what the model
does with him.

For each upcoming team-game, one row per player who is on the week's injury report, on a reserve
list, gone from a roster he started for, or counted by the availability layer, plus the team's QBs
(expected, previous starter, alternate, other backups), each with his rating, so the site can restate
the estimate for whichever of them starts (MS-165). Each row carries the inputs the estimate used (report status, roster
status, recent snap share, probability of missing) and his term in the estimate, in points of his own
team's margin: availability weight x P(miss) x recent share (availability_adj.py), or for the QB the
QB layer's weight x the expected starter's rating against the team's recent QB play (qb.py). The terms
add up to the estimate's "absences" and "qb" contributions; a test checks it.

Nothing here changes an estimate. It is the breakdown the site shows beside it.

Reserve-list codes are NFL roster codes as nflverse publishes them; their meanings are from nflverse
(github.com/nflverse/nflreadr/issues/232). A code without a documented meaning is shown as the code.
Free data has no "out for the season" flag, so the view gives only what follows from the rules: how
many games a player on injured reserve has missed, and when the four-game minimum lets him return.
"""

from __future__ import annotations

import json
from pathlib import Path

import nflreadpy as nfl
import pandas as pd

from ..availability import POSITION_GROUPS
from ..schedules import FRANCHISE
from .availability_adj import GROUPS, P_MISS, absences, load_reserve, load_snaps
from .observations import per_season
from .qb import load_injury_status, player_names
from .rosters import RosterStatus, load_roster_status
from .version import ModelSpec

STARTER_SHARE = 0.5  # a regular starter: at least half the snaps in his last three games played
IR_MIN_GAMES = 4  # games a player placed on injured reserve must miss before he can return
RESERVE_CODES = {
    "R01": "Injured reserve",
    "R48": "Injured reserve, designated to return",
    "R04": "Physically unable to perform",
    "R05": "Non-football injury",
    "R47": "Non-football injury, designated to return",
    "R27": "Non-football illness",
    "R02": "Reserve/retired",
    "R03": "Reserve/did not report",
    "R06": "Reserve/left squad",
    "R30": "Suspended (commissioner)",
    "R33": "Suspended (club)",
    "R40": "Suspended",
}
IR_CODES = frozenset({"R01", "R48"})
# How often players on IR played the next game, by eligibility, designation and role (MS-064 Part C).
RETURN_RATES = Path(__file__).with_name("ir_return_rates.json")


def unit(position: str | None) -> str:
    """qb, ol, skill, rb, front7, db or st: the availability layer's groups, plus QB and specialists."""
    g = POSITION_GROUPS.get(str(position or ""))
    if g == "QB":
        return "qb"
    if g == "ST":
        return "st"
    return GROUPS.get(g, "other") if g else "other"


def load_roster_detail(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """season, week, team, gsis_id, name, position, status, code (nflverse weekly rosters)."""
    def fetch(s):
        r = nfl.load_rosters_weekly([s]).select("season", "week", "team", "gsis_id", "full_name", "position", "status",
                                                "status_description_abbr").to_pandas().dropna(subset=["gsis_id", "week"])
        return pd.DataFrame({"season": r["season"].astype(int), "week": r["week"].astype(int),
                             "team": r["team"].map(lambda t: FRANCHISE.get(t, t)), "gsis_id": r["gsis_id"],
                             "name": r["full_name"], "position": r["position"], "status": r["status"].astype(str),
                             "code": r["status_description_abbr"]}).drop_duplicates(
            ["season", "week", "team", "gsis_id"], keep="last")
    return per_season("roster_detail", seasons, fetch, refresh)


def reserve_label(code: str | None) -> str | None:
    if not isinstance(code, str):
        return None
    return RESERVE_CODES.get(code, f"Reserve list ({code})")


def stint_weeks(detail: pd.DataFrame, season: int, week: int, team: str, player: str) -> int | None:
    """First roster week of the player's current reserve stint (consecutive RES weeks ending at `week`)."""
    rows = detail[(detail["season"] == season) & (detail["team"] == team) & (detail["gsis_id"] == player)
                  & (detail["week"] <= week)].sort_values("week", ascending=False)
    start = None
    for r in rows.itertuples(index=False):
        if r.status != "RES":
            break
        start = int(r.week)
    return start


def ir_return(games_missed: int, games_left: int) -> dict:
    """What the four-game IR minimum allows, at a game with `games_left` regular-season games to play
    (this one included): games he must still miss, and whether that covers the rest of the regular
    season. Not a prediction of when he returns."""
    remaining = max(IR_MIN_GAMES - games_missed, 0)
    return {"games_until_eligible": remaining, "past_regular_season": remaining >= games_left}


def return_rate(games_missed: int, designated: bool, starter: bool, rates: dict | None = None) -> dict | None:
    """Share of players in the same situation (2022 on) who played the next game: {rate, n}, or None.
    Eligibility is games missed against the four-game minimum, as in MS-064 Part C."""
    rates = rates if rates is not None else json.loads(RETURN_RATES.read_text())
    rel = games_missed - IR_MIN_GAMES
    bucket = ("not yet eligible" if rel < 0 else "first eligible game" if rel == 0
              else "1–2 games past" if rel <= 2 else "3+ games past")
    for r in rates["rates"]:
        if r["eligibility"] == bucket and r["designated"] == designated and r["starter"] == starter:
            return {"rate": r["rate"], "n": r["n"]}
    return None


def starter_shares(snaps: pd.DataFrame, games: pd.DataFrame) -> dict[tuple[str, str], list[tuple]]:
    """(team, player) -> [(kickoff, share), ...] over the season's games he played (share > 0)."""
    k = games.set_index("game_id")["kickoff_utc"]
    s = snaps[snaps["share"] > 0].assign(kickoff=lambda d: d["game_id"].map(k)).dropna(subset=["kickoff"])
    return {key: list(zip(g["kickoff"], g["share"])) for key, g in s.sort_values("kickoff").groupby(["team", "player"])}


def starter_share(hist: dict, team: str, player: str, before, n: int = 3) -> float | None:
    played = [sh for t, sh in hist.get((team, player), []) if t < before][-n:]
    return float(sum(played) / len(played)) if played else None


def backup_qb(healthy: list[str], started: list[str], depth: list[str]) -> str | None:
    """The QB to show beside the expected starter (display only, MS-165): the healthy backup who started
    most recently for this team this season, else the first healthy one on the depth chart."""
    return next((q for q in [*reversed(started), *depth] if q in healthy), None)


def view_rows(model, games: pd.DataFrame, upcoming: pd.DataFrame, starters: pd.DataFrame, spec: ModelSpec,
              refresh: bool | set[int] = False) -> list[dict]:
    """The injuries view for `upcoming` games under `spec`'s inputs (model: a replayed KalmanRatings)."""
    if upcoming.empty:
        return []
    season = int(upcoming["season"].max())
    g = games[games["season"] == season]
    snaps = load_snaps([season], refresh)
    inj = load_injury_status([season], refresh)
    rosters = load_roster_status([season], refresh)
    detail = load_roster_detail([season], refresh)
    det: list[dict] = []
    absences(g, snaps, inj, load_reserve([season], refresh), rosters=rosters if spec.count_departed else None,
             detail=det)
    det_by = pd.DataFrame(det, columns=["game_id", "team", "player", "group", "share", "p_miss", "source"])
    roster = RosterStatus(rosters)
    names = player_names()
    w = model.layer.w
    hist = starter_shares(snaps, g)
    st = starters.set_index(["game_id", "team"])
    kicks = g.set_index("game_id")["kickoff_utc"]
    report = inj.set_index(["season", "week", "team", "gsis_id"])

    def rep_status(*key) -> str | None:
        return report.at[key, "report_status"] if key in report.index else None

    reported: dict[tuple, list[str]] = {k: list(v["gsis_id"]) for k, v in inj.groupby(["season", "week", "team"])}
    rates = json.loads(RETURN_RATES.read_text())
    rows = []
    for game in upcoming.itertuples(index=False):
        for team in (game.home, game.away):
            rweek = roster.roster_week(game.season, game.week, team)
            on_roster = (detail[(detail["season"] == game.season) & (detail["week"] == rweek) & (detail["team"] == team)]
                         .set_index("gsis_id") if rweek is not None else detail.iloc[:0].set_index("gsis_id"))
            mine = g[(g["home"] == team) | (g["away"] == team)]
            left = int(((mine["kickoff_utc"] >= game.kickoff_utc) & (mine["game_type"] == "REG")).sum())
            by_player: dict[str, dict] = {}

            def base(pid: str) -> dict:
                r = by_player.get(pid)
                if r is None:
                    info = on_roster.loc[pid] if pid in on_roster.index else None
                    if info is None:  # gone from this week's roster: his last row for the team this season
                        earlier = detail[(detail["season"] == game.season) & (detail["team"] == team)
                                         & (detail["gsis_id"] == pid)]
                        last_row = earlier.sort_values("week").iloc[-1] if len(earlier) else None
                    else:
                        last_row = info
                    rep = report.loc[(game.season, game.week, team, pid)] if (game.season, game.week, team, pid) in report.index else None
                    pos = (last_row["position"] if last_row is not None else None) or (rep["position"] if rep is not None else None)
                    r = by_player[pid] = {
                        "game_id": game.game_id, "team": team, "player_id": pid,
                        "player_name": names.get(pid) or (last_row["name"] if last_row is not None else pid),
                        "position": pos, "unit": unit(pos),
                        "report_status": rep["report_status"] if rep is not None and isinstance(rep["report_status"], str) else None,
                        "practice_status": rep["practice_status"] if rep is not None and isinstance(rep["practice_status"], str) else None,
                        "roster_status": None if info is None else info["status"],
                        "roster_code": None if info is None else info["code"],
                        "reserve_label": None, "reserve_since_week": None, "games_missed": None,
                        "games_until_eligible": None, "past_regular_season": None,
                        "recent_share": None, "starter_share": starter_share(hist, team, pid, game.kickoff_utc),
                        "p_miss": 0.0, "impact": 0.0, "in_model": False, "source": None,
                        "qb_role": None, "qb_rating": None, "significant": False,
                        "value_when_playing": None, "return_rate": None, "return_rate_n": None,
                    }
                    if info is None and roster.departed(game.season, game.week, team, pid):
                        r["roster_status"] = "ABSENT"
                return r

            # 1. The availability layer's terms (what the estimate counted).
            for d in det_by[(det_by["game_id"] == game.game_id) & (det_by["team"] == team)].itertuples(index=False):
                r = base(d.player)
                r["unit"] = d.group
                r["recent_share"], r["p_miss"], r["source"] = d.share, d.p_miss, d.source
                r["impact"] = float(w.get(f"avail_{d.group}", 0.0) * d.p_miss * d.share)
                r["in_model"] = f"avail_{d.group}" in w and d.share > 0
            # 2. Everyone on the week's report.
            for pid in reported.get((game.season, game.week, team), []):
                    r = base(pid)
                    if r["p_miss"] == 0.0 and r["report_status"]:
                        r["p_miss"], r["source"] = P_MISS.get(r["report_status"], 0.0), r["source"] or "report"
            # 3. Everyone on a reserve list, with the IR arithmetic.
            for pid, info in on_roster[on_roster["status"] == "RES"].iterrows():
                r = base(pid)
                r["p_miss"], r["source"] = 1.0, r["source"] or "reserve"
                r["reserve_label"] = reserve_label(info["code"])
                since = stint_weeks(detail, game.season, rweek, team, pid)
                r["reserve_since_week"] = since
                if since is not None:
                    # Every team game since the stint began and before this one, played or not: on a
                    # reserve list he misses the games in between too.
                    missed = int(((mine["week"] >= since) & (mine["kickoff_utc"] < game.kickoff_utc)).sum())
                    r["games_missed"] = missed
                    if info["code"] in IR_CODES:
                        r.update(ir_return(missed, left))
                        rr = return_rate(missed, info["code"] == "R48", (r["starter_share"] or 0.0) >= STARTER_SHARE,
                                         rates)
                        if rr is not None:
                            r["return_rate"], r["return_rate_n"] = rr["rate"], rr["n"]
            # 4. The quarterbacks.
            if (game.game_id, team) in st.index:
                s = st.loc[(game.game_id, team)]
                tr, t = model.qb.tracker, game.kickoff_utc
                impact = float(w.get("qb", 0.0) * model.qb.side(game.game_id, team, t))
                prev = s.get("prev_qb") if isinstance(s.get("prev_qb"), str) else None
                p_exp = float(s["p_exp"])
                alt = s["alt_qb"] if isinstance(s["alt_qb"], str) and p_exp < 1 else None
                # Every other QB on the roster, with his rating. The alternate is the one the estimate weighed
                # in, or when it was certain of the starter, the likeliest replacement (backup_qb).
                depth = [q for q in (s.get("dc1"), s.get("dc2")) if isinstance(q, str)]
                others = [q for q in dict.fromkeys([*depth, *on_roster.index[on_roster["position"] == "QB"]])
                          if q != s["exp_qb"] and not roster.unavailable(game.season, game.week, team, q)]
                shown = alt
                if shown is None and "actual_qb" in starters:
                    mine_st = starters[(starters["team"] == team) & starters["actual_qb"].notna()]
                    before = mine_st.assign(kick=mine_st["game_id"].map(kicks)).dropna(subset=["kick"])
                    before = before[before["kick"] < t].sort_values("kick")
                    healthy = [q for q in others if rep_status(game.season, game.week, team, q)
                               not in ("Out", "Doubtful")]
                    shown = backup_qb(healthy, list(before["actual_qb"]), depth)
                seen = set()
                for role, pid in (("expected", s["exp_qb"]), ("previous starter", prev), ("alternate", shown),
                                  *(("backup", q) for q in others)):
                    if not isinstance(pid, str) or pid in seen:
                        continue
                    seen.add(pid)
                    r = base(pid)
                    r["unit"], r["qb_role"], r["qb_rating"] = "qb", role, float(tr.rating(pid, t))
                    # For a QB, p_miss is the probability he doesn't start (the model's starter rule).
                    p_start = p_exp if role == "expected" else (1.0 - p_exp if pid == alt else 0.0)
                    r["p_miss"] = 1.0 - p_start
                    if role == "expected":
                        r["impact"], r["in_model"] = impact, True
                # The QB term belongs to the expected starter; a changed or uncertain starter is significant.
                exp = by_player.get(s["exp_qb"]) if isinstance(s["exp_qb"], str) else None
                if exp is not None:
                    exp["significant"] = bool((prev is not None and prev != s["exp_qb"]) or s["p_exp"] < 1)
            for r in by_player.values():
                if r["qb_role"] is None and r["unit"] != "qb":
                    sh = r["starter_share"] or 0.0
                    r["significant"] = bool(sh >= STARTER_SHARE and r["p_miss"] >= 0.5)
                    # What he is worth to the estimate when he plays: the group's weight x his role.
                    if f"avail_{r['unit']}" in w and r["starter_share"] is not None:
                        r["value_when_playing"] = float(abs(w[f"avail_{r['unit']}"]) * r["starter_share"])
                elif r["qb_role"] == "previous starter":
                    r["significant"] = False
            rows.extend(by_player.values())
    return rows

