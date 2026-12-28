"""MS-158 export (design_ms158.py): each 2020-24 game's news and its timing, for the research runner
(marketscope_research.run_ms158), which reads the paid price history.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms158

Needs MS-114's value history first (ratings.value_history). Writes fixtures/model/local/ms158_news.parquet: per game
the kickoff, the earlier of the two teams' final injury report times, MS-114's news N (home minus away, with its
QB part), and N_inactive, the surprise the inactive list resolves: sum of value x (1[inactive] - P_MISS(final
status)) over players with MIN_EXPECTED_PLAYS expected plays.
"""

from __future__ import annotations

import nflreadpy as nfl
import pandas as pd

from .availability_adj import P_MISS
from .design_ms158 import MIN_EXPECTED_PLAYS, SEASONS
from .rosters import load_roster_status
from .value_history import LOCAL


def report_times(inj: pd.DataFrame) -> pd.Series:
    """(season, week, team) -> the final report's time: the median date_modified of the team-week's rows (most rows
    share the release time; later edits to single rows don't move it)."""
    t = pd.to_datetime(inj["date_modified"], utc=True, errors="coerce")
    return inj.assign(t=t).dropna(subset=["t"]).groupby(["season", "week", "team"])["t"].median()


def surprise(h: pd.DataFrame, inj: pd.DataFrame, rosters: pd.DataFrame, games: pd.DataFrame) -> pd.Series:
    """(game_id, team) -> sum v x (inactive - P_MISS(final status))."""
    wk = games.set_index("game_id")[["season", "week"]]
    x = h[h["expected_plays"] >= MIN_EXPECTED_PLAYS].join(wk, on="game_id")
    status = inj.set_index(["season", "week", "team", "gsis_id"])["report_status"]
    status = status[~status.index.duplicated(keep="last")]
    ina = rosters[rosters["status"] == "INA"].set_index(["season", "week", "team", "gsis_id"]).index
    key = pd.MultiIndex.from_arrays([x["season"], x["week"], x["team"], x["player"]])
    p = status.reindex(key).map(lambda s: P_MISS.get(s, 0.0) if isinstance(s, str) else 0.0).to_numpy()
    inactive = key.isin(ina).astype(float)
    x = x.assign(s=x["value"].fillna(0.0).to_numpy() * (inactive - p))
    return x.groupby(["game_id", "team"])["s"].sum()


def main() -> None:
    from ..eval.run_benchmarks import prepare
    from ..schedules import FRANCHISE

    games, _, _ = prepare()
    g = games[games["season"].isin(SEASONS) & games["home_score"].notna()].copy()
    h = pd.read_parquet(LOCAL / "value_history.parquet")
    tg = pd.read_parquet(LOCAL / "team_game_absences.parquet").set_index(["game_id", "team"])
    inj = nfl.load_injuries(list(SEASONS)).to_pandas()
    inj["team"] = inj["team"].map(lambda t: FRANCHISE.get(t, t))
    inj = inj[inj["game_type"] == "REG"] if "game_type" in inj else inj
    rosters = load_roster_status(list(SEASONS))
    rt = report_times(inj)
    sur = surprise(h[h["game_id"].isin(g["game_id"])], inj, rosters, games)
    rows = []
    for r in g.itertuples(index=False):
        def part(team, col):
            v = tg[col].get((r.game_id, team)) if col in tg else None
            return float(v) if v is not None and pd.notna(v) else float("nan")
        times = [rt.get((r.season, r.week, t)) for t in (r.home, r.away)]
        times = [t for t in times if t is not None and t < r.kickoff_utc]
        rows.append({"game_id": r.game_id, "season": r.season, "week": r.week, "kickoff_utc": r.kickoff_utc,
                     "home": r.home, "away": r.away, "report_time": min(times) if times else pd.NaT,
                     "N": part(r.home, "news") - part(r.away, "news"),
                     "N_qb": (0.0 if pd.isna(part(r.home, "news_QB")) else part(r.home, "news_QB"))
                     - (0.0 if pd.isna(part(r.away, "news_QB")) else part(r.away, "news_QB")),
                     "N_inactive": float(sur.get((r.game_id, r.home), 0.0) - sur.get((r.game_id, r.away), 0.0))})
    out = pd.DataFrame(rows)
    out.to_parquet(LOCAL / "ms158_news.parquet")
    print(f"ms158 news: {len(out)} games; with a report time {out['report_time'].notna().sum()}; "
          f"with N {out['N'].notna().sum()}", flush=True)


if __name__ == "__main__":
    main()
