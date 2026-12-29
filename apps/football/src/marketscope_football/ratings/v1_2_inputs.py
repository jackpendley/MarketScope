"""ratings-v1.2's inputs (design_v1_2.py, design_v1_2_timing.py): the live news applied to the injury report
and depth charts, and the game-level table of memory-matched availability and the QB-head coach pairing.

News (live estimates only; the feeds have no history before 2026-12-20, so the fit and replays never
see any):
- ESPN: a player inactive for the game (fantasy status INACTIVE, dated at or after kickoff - 100 min)
  or listed Out, Injured Reserve or Suspension becomes "Out" on his team's report for its next game;
  Doubtful or Questionable count only when the official report gives him no game status. An entry counts
  only if ESPN dated it after the team's previous game, or it is a multi-week status (Injured Reserve,
  Suspension). ESPN never makes a player available whom the official sources rule out.
- Sleeper: its QB1 and QB2 join the timestamped depth charts as a chart dated when we first saw that
  state, when that is later than the team's latest nflverse chart. Rule R6 then treats it like any chart.
Each source counts only if its latest poll at or before the estimate is recent enough.
"""

from __future__ import annotations

import pandas as pd

from .design_v1_2 import ESPN_MAX_AGE_HOURS, ESPN_OUT, MEMORY_HALF_LIFE, SLEEPER_MAX_AGE_HOURS
from .design_v1_2_timing import INACTIVE_STATUS, INACTIVES_FROM_MINUTES
from .ms063 import pair_starts, _fr
from .ms064 import GROUPS, memory_features
from .ms065 import load_usage
from .qb import TIMESTAMPED_DEPTH_FROM
from .study_matrix import player_games

NEWS_COLUMNS = ["source", "gsis_id", "team", "position", "status", "fantasy_status", "depth_order",
                "source_updated_at", "first_seen_at", "return_date"]
MEM_FEATURES = tuple(f"avail_mem_{g}" for g in GROUPS)
PAIRING = "qb_hc_new_diff"
AVAIL_VALUE = "avail_value"  # ratings-v1.4: (p - a) x player value, home minus away
AVAIL_V4 = "avail_value_v4"  # ratings-v4 (design_v4.py): (p - a) x MS-106 value, beside the memory features


def load_news(conn, now: pd.Timestamp) -> pd.DataFrame:
    """Each source's entries in its latest poll at or before `now`, if that poll is recent enough."""
    rows = conn.execute(
        """WITH poll AS (SELECT source, max(polled_at) AS at FROM nfl_news_polls WHERE polled_at <= %(now)s
                         GROUP BY source)
           SELECT n.source, n.gsis_id, n.team, n.position, n.status, n.fantasy_status, n.depth_order,
                  n.source_updated_at, n.first_seen_at, n.return_date
           FROM nfl_news_status n JOIN poll p ON p.source = n.source AND n.last_seen_at = p.at
           WHERE n.first_seen_at <= %(now)s AND n.gsis_id IS NOT NULL
             AND p.at >= %(now)s - CASE n.source WHEN 'espn' THEN make_interval(hours => %(espn)s)
                                                 ELSE make_interval(hours => %(sleeper)s) END""",
        {"now": now.to_pydatetime(), "espn": ESPN_MAX_AGE_HOURS, "sleeper": SLEEPER_MAX_AGE_HOURS}).fetchall()
    df = pd.DataFrame(rows, columns=NEWS_COLUMNS)
    for c in ("source_updated_at", "first_seen_at"):
        df[c] = pd.to_datetime(df[c], utc=True)
    return df


def apply_news(injuries: pd.DataFrame, depth: pd.DataFrame, news: pd.DataFrame, games: pd.DataFrame,
               now: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The report and charts as of `now` with the news applied (see the module docstring)."""
    if news is None or news.empty:
        return injuries, depth
    sides = pd.concat([games[["season", "week", "kickoff_utc", "home", "margin"]].rename(columns={"home": "team"}),
                       games[["season", "week", "kickoff_utc", "away", "margin"]].rename(columns={"away": "team"})])
    upcoming = sides[(sides["kickoff_utc"] > now) & sides["margin"].isna()].sort_values("kickoff_utc")
    nxt = {t: (int(r.season), int(r.week), r.kickoff_utc) for t, r in
           upcoming.groupby("team").first().iterrows()}
    played = sides[sides["kickoff_utc"] <= now]
    prev = played.groupby("team")["kickoff_utc"].max().to_dict()

    inj = injuries.copy()
    key = ["season", "week", "team", "gsis_id"]
    idx = {tuple(k): i for i, k in zip(inj.index, inj[key].to_numpy())}
    added = []
    for r in news[news["source"] == "espn"].itertuples(index=False):
        team = _fr(r.team)
        if team not in nxt:
            continue
        season, week, kick = nxt[team]
        dated = r.source_updated_at if pd.notna(r.source_updated_at) else None
        inactive = (r.fantasy_status == INACTIVE_STATUS and dated is not None
                    and dated >= kick - pd.Timedelta(minutes=INACTIVES_FROM_MINUTES))
        recent = dated is not None and team in prev and dated > prev[team]
        if not (inactive or r.status in ("Injured Reserve", "Suspension") or recent):
            continue
        if inactive or r.status in ESPN_OUT:
            new, force = "Out", True
        elif r.status in ("Doubtful", "Questionable"):
            new, force = r.status, False
        else:
            continue
        k = (season, week, team, r.gsis_id)
        if k in idx:
            i = idx[k]
            if force or not isinstance(inj.at[i, "report_status"], str):
                inj.at[i, "report_status"] = new
        else:
            added.append({"season": season, "week": week, "team": team, "gsis_id": r.gsis_id,
                          "position": r.position, "report_status": new, "practice_status": None})
    if added:
        inj = pd.concat([inj, pd.DataFrame(added)], ignore_index=True)

    dep = depth
    charts = []
    sl = news[(news["source"] == "sleeper") & news["depth_order"].isin([1, 2]) & (news["position"] == "QB")]
    for team, g in sl.groupby(sl["team"].map(_fr)):
        if team not in nxt or nxt[team][0] < TIMESTAMPED_DEPTH_FROM:
            continue
        stamped = depth[(depth["team"] == team) & (depth["week"] < 0)]
        latest = stamped["dt"].max() if len(stamped) else pd.NaT
        qb1 = g[g["depth_order"] == 1]
        if qb1.empty:
            continue
        seen = qb1["first_seen_at"].iloc[0]
        if pd.notna(latest) and seen <= latest:
            continue
        for r in g.itertuples(index=False):
            charts.append({"season": nxt[team][0], "week": -1, "dt": seen, "team": team, "rank": int(r.depth_order),
                           "gsis_id": r.gsis_id})
    if charts:
        dep = pd.concat([depth, pd.DataFrame(charts)], ignore_index=True)
    return inj, dep


def ol_multipliers(games: pd.DataFrame, pg: pd.DataFrame, refresh: bool | set[int] = False) -> "pd.Series":
    """MS-066 OL-b for each player-game row: the lineman's pass-protection multiplier (1 for other groups
    and for linemen outside the window)."""
    import numpy as np

    from .availability_adj import load_snaps
    from .ms066 import dropbacks, ridge_multiplier
    from .player_data import pfr_passing

    seasons = list(range(2013, int(games["season"].max()) + 1))
    press = pfr_passing(seasons, refresh).groupby(["game_id", "team"])[["pressured"]].sum()
    rate = (press["pressured"] / dropbacks(seasons).reindex(press.index)).dropna()
    rid = ridge_multiplier(games, load_snaps(seasons, refresh), rate, sign=-1.0)
    ol = (pg["group"] == "ol").to_numpy()
    return np.where(ol, [rid.get((g, p), 1.0) for g, p in zip(pg["game_id"], pg["player"])], 1.0)


def head_coaches() -> dict[tuple[str, str], str]:
    """(game_id, team) -> head coach for the game (nflverse schedules, upcoming games included)."""
    from ..eval.data import load_schedules
    from ..eval.run_benchmarks import last_season

    sch = load_schedules(last_season())
    hc = {}
    for side in ("home", "away"):
        hc.update({(gid, _fr(t)): c for gid, t, c in zip(sch["game_id"], sch[f"{side}_team"], sch[f"{side}_coach"])})
    return hc


def v12_table(games: pd.DataFrame, last: int, starters: pd.DataFrame, inactives: bool,
              injuries: pd.DataFrame | None = None, refresh: bool | set[int] = False,
              hc: dict | None = None, ol_pm: bool = False, player_value: bool = False,
              value_v4: bool = False) -> pd.DataFrame:
    """game_id plus the home-minus-away memory-matched availability (receivers by target share) and the
    QB-head coach pairing, for every game in `games` from 2013 on (point in time). `player_value` (ratings-v1.4,
    design_v1_4.py) adds AVAIL_VALUE, the (p - a) x player value term (player_values_v1_4.py). `ol_pm` (ratings-v1.3,
    design_v1_3.py): each lineman's role times his pass-protection multiplier (MS-066 OL-b). `value_v4` (ratings-v4,
    design_v4.py) adds AVAIL_V4 beside the memory features: (p - a) x MS-106 value (value_history.team_terms)."""
    from .design_v1_2 import NEW_PAIR_GAMES

    usage = load_usage(list(range(2013, last + 1)), refresh)
    pg = player_games(games, last, refresh, inactives=inactives, role_shares=usage[usage["group"] == "skill"],
                      injuries=injuries)
    if ol_pm:
        pg = pg.assign(b=pg["b"].to_numpy() * ol_multipliers(games, pg, refresh))
    mem = memory_features(pg, MEMORY_HALF_LIFE).to_dict("index")
    value = {}
    if player_value:
        from .ms067 import game_stats
        from .player_value import player_positions
        from .player_values_v1_4 import load, team_terms

        need = pg[pg["season"] >= 2016]
        gs = game_stats(list(range(2015, last + 1)), games, refresh)
        value = team_terms(need, games, gs, player_positions(), load())
    value4 = {}
    if value_v4:
        from .value_history import team_terms as v4_terms

        value4 = v4_terms(pg)
    st = starters.merge(games[["game_id", "game_type"]], on="game_id", how="left")
    starts = pair_starts(st, hc if hc is not None else head_coaches())
    zero = dict.fromkeys(MEM_FEATURES, 0.0)
    rows = []
    for g in games[games["season"] >= 2013].itertuples(index=False):
        h, a = mem.get((g.game_id, g.home), zero), mem.get((g.game_id, g.away), zero)
        sh, sa = starts.get((g.game_id, g.home)), starts.get((g.game_id, g.away))
        new = lambda s: float(s is not None and s < NEW_PAIR_GAMES)  # noqa: E731
        row = {"game_id": g.game_id, **{f: h[f] - a[f] for f in MEM_FEATURES}, PAIRING: new(sh) - new(sa)}
        if player_value:
            row[AVAIL_VALUE] = value.get((g.game_id, g.home), 0.0) - value.get((g.game_id, g.away), 0.0)
        if value_v4:
            row[AVAIL_V4] = value4.get((g.game_id, g.home), 0.0) - value4.get((g.game_id, g.away), 0.0)
        rows.append(row)
    return pd.DataFrame(rows)
