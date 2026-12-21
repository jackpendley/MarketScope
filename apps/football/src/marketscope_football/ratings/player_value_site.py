"""Player values for the site (MS-067b, ADR-093; ADR-105): rows for nfl_player_values.

- season: what each player did, MS-067b's one-season value (2016-25), from season_values_ms067b.json (built once from
  MS-067b's local table, committed; CC-BY-SA 4.0). Relative within a position; QB values are compressed about 2.8x.
- forecast: what to expect, MS-067b's forecast value as of now, from the frozen window values
  (player_values_v1_4.json) and the box-score rates over the previous 365 days. Recomputed daily.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.player_value_site build   # season file, once
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .design_ms067b import GROUPS
from .player_values_v1_4 import NOTICE, load, point_values

SEASON_FILE = Path(__file__).resolve().parent / "season_values_ms067b.json"
MIN_FILE_PLAYS = 100  # player-seasons kept in the file
MIN_RANK_PLAYS = 200  # ranked within a position (MS-067's MIN_PLAYS)


def build_season_file(path: Path = SEASON_FILE) -> int:
    """MS-067b's season values (local table) with each player's main team, to a committed file."""
    from ..eval.run_benchmarks import prepare
    from .ms067 import game_stats
    from .ms067b import TABLE

    v = pd.read_parquet(TABLE)
    v = v[(v["plays"] >= MIN_FILE_PLAYS) & v["group"].isin(GROUPS)]
    games, _, _ = prepare()
    gs = game_stats(sorted(v["season"].unique().tolist()), games)
    team = gs.groupby(["season", "player", "team"])["plays"].sum().reset_index() \
        .sort_values("plays").drop_duplicates(["season", "player"], keep="last").set_index(["season", "player"])["team"]
    rows = [{"player": r.player, "season": int(r.season), "group": r.group, "team": team.get((r.season, r.player)),
             "plays": int(r.plays), "games": int(r.games), "ppg": round(float(r.par_per_game), 4),
             "war": round(float(r.war), 4)} for r in v.itertuples(index=False)]
    rows.sort(key=lambda r: (r["season"], r["group"], r["player"]))
    path.write_text(json.dumps({"license": "CC-BY-SA-4.0", "notice": NOTICE, "source": "reports/ms067b-player-value.md",
                                "rows": rows}, separators=(",", ":")) + "\n")
    return len(rows)


def _rank(df: pd.DataFrame, keys: list[str]) -> pd.Series:
    ok = df["plays"] >= MIN_RANK_PLAYS
    r = df[ok].groupby(keys)["ppg"].rank(ascending=False, method="min")
    return r.reindex(df.index)


def season_rows(names: dict, path: Path = SEASON_FILE) -> pd.DataFrame:
    df = pd.DataFrame(json.loads(path.read_text())["rows"])
    df["rank"] = _rank(df, ["season", "group"])
    df["name"] = df["player"].map(names).fillna(df["player"])
    return df


def forecast_rows(now: datetime, season: int, games: pd.DataFrame, pos: dict, names: dict,
                  refresh: bool | set[int] = False) -> pd.DataFrame:
    """Every player with snaps in the 365 days before `now`: his forecast value as of now (points per game above
    replacement), snaps and games in that window, and his latest team."""
    from .ms067 import game_stats, window_sums

    doc = load()
    if str(season) not in doc["seasons"]:
        return pd.DataFrame()
    gs = game_stats([season - 1, season], games, refresh)
    ts = pd.Timestamp(now)
    recent = gs[(gs["kickoff"] < ts) & (gs["kickoff"] >= ts - timedelta(days=365)) & (gs["plays"] > 0)]
    recent = recent[recent["player"].map(pos).isin(GROUPS)]
    latest = recent.sort_values("kickoff").drop_duplicates("player", keep="last").set_index("player")["team"]
    q = pd.DataFrame({"player": sorted(recent["player"].unique()), "kickoff": ts})
    if q.empty:
        return pd.DataFrame()
    ws = window_sums(gs, q)
    out = pd.DataFrame({"player": q["player"], "season": season, "group": q["player"].map(pos),
                        "team": q["player"].map(latest), "plays": ws["plays"].fillna(0).astype(int),
                        "games": ws["games"].fillna(0).astype(int),
                        "ppg": point_values(doc, season, q, gs, pos).round(4), "war": None})
    out["rank"] = _rank(out, ["group"])
    out["name"] = out["player"].map(names).fillna(out["player"])
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        print(f"{build_season_file()} player-seasons")
