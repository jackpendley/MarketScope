"""MS-114 C3 (design_ms114.py): the point-in-time value history, and each team-game's missing value and news.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.value_history

Reads the published model's cached run (MS-113's if its rules switched the site, else MS-106's): forecast quality
per player-game, forecast replacement, half-life and calibration. Writes, locally (values derived from FTN and Big
Data Bowl data; never committed):
- fixtures/model/local/value_history.parquet: one row per (team-game, player on the team), with as_of = kickoff,
  q, expected_plays, value (points per game above replacement), played;
- fixtures/model/local/team_game_absences.parquet: per (game_id, team): missing value M, news, news by group,
  stars missed. The research package's MS-114 runner reads it.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106 as m6
from .design_ms114 import GROUP_SPLIT, MIN_EXPECTED_PLAYS, STAR_SHARE, VALUE_SEASONS

LOCAL = m6.CACHE.parent
MS113 = LOCAL / "ms113"


def published() -> tuple[Path, dict]:
    """(cache dir, run record) of the model the site publishes after MS-113's decision."""
    run113 = MS113 / "run.json"
    if run113.exists():
        run = json.loads(run113.read_text())
        if run["rules"]["R1"] and run["rules"]["R4"]:
            return MS113, run
    return m6.CACHE, json.loads((m6.CACHE / "run.json").read_text())


def history(pg: pd.DataFrame, fq: pd.DataFrame, games: pd.DataFrame, run: dict) -> pd.DataFrame:
    """C3 rows. pg: player games (game_id, team, player, group, kickoff, snaps, season); fq: forecast quality per
    (game_id, player); games: game_id, season, kickoff_utc, home, away, home_score (unplayed games are skipped:
    nobody has missed them yet)."""
    lam = 0.5 ** (1.0 / float(run["half_life"]))
    rep = run["replacement_forecast"]
    calib = run.get("calibration", [1.0, 1.0])
    side = {g: ("offense" if g in ("QB", "RB", "WR", "TE", "OL") else "defense") for g in GROUP_SPLIT}
    qmap = fq.set_index(["game_id", "player"])["q"].to_dict()
    g = games[games["season"].isin(VALUE_SEASONS) & games["home_score"].notna()]  # played games only
    sched = {}
    for r in g.itertuples(index=False):
        for t in (r.home, r.away):
            sched.setdefault((r.season, t), []).append((r.kickoff_utc, r.game_id))
    p = pg[pg["season"].isin(VALUE_SEASONS) & pg["group"].isin(list(GROUP_SPLIT))].sort_values("kickoff")
    played = {(gid, pl_): s > 0 for gid, pl_, s in zip(p["game_id"], p["player"], p["snaps"])}
    rows = []
    for (s, pl_), grp in p[p["snaps"] > 0].groupby(["season", "player"]):
        group = grp["group"].iat[0]
        stints = []  # (team, first kickoff) in order
        for t, k in zip(grp["team"], grp["kickoff"]):
            if not stints or stints[-1][0] != t:
                stints.append((t, k))
        snaps_by_game = dict(zip(grp["game_id"], grp["snaps"]))
        num = den = 0.0
        q_last = np.nan
        for i, (team, start) in enumerate(stints):
            end = stints[i + 1][1] if i + 1 < len(stints) else pd.Timestamp.max.tz_localize("UTC")
            for kick, gid in sorted(sched.get((s, team), [])):
                if kick < start or kick >= end:
                    continue
                exp = num / den if den > 0 else np.nan
                q = qmap.get((gid, pl_), q_last)
                did = bool(played.get((gid, pl_), False))
                if np.isfinite(exp) or did:
                    scale = calib[0] if side[group] == "offense" else calib[1]
                    rows.append((gid, team, pl_, group, kick, q, exp, did,
                                 (q - rep.get(group, 0.0)) * scale * exp if np.isfinite(exp) else np.nan))
                if did:
                    q_last = qmap.get((gid, pl_), q_last)
                    x = snaps_by_game.get(gid, 0.0)
                    num, den = lam * num + x, lam * den + 1.0
    return pd.DataFrame(rows, columns=["game_id", "team", "player", "group", "as_of", "q", "expected_plays",
                                       "played", "value"])


def team_games(h: pd.DataFrame) -> pd.DataFrame:
    """Per (game_id, team): missing value M, news vs the previous game, news by group, stars missed (first game
    missed and later)."""
    h = h.copy()
    h["season"] = h["game_id"].str[:4].astype(int)
    first = h.groupby(["season", "team"])["as_of"].transform("min") == h["as_of"]
    h = h[h["expected_plays"] >= MIN_EXPECTED_PLAYS].sort_values("as_of").copy()
    first_team_game = first.loc[h.index]
    h["missed"] = (~h["played"]).astype(float)
    h["prev_missed"] = h.groupby(["season", "team", "player"])["missed"].shift()
    h["news"] = (h["missed"] - h["prev_missed"].fillna(0.0)) * h["value"]
    h.loc[first_team_game, "news"] = np.nan
    start = h.sort_values("as_of").drop_duplicates(["season", "player"])
    nonqb = start[start["group"] != "QB"]
    cut = nonqb.groupby("season")["value"].quantile(1 - STAR_SHARE)
    stars = set(zip(nonqb["season"], nonqb["player"])) & {
        (s, p_) for s, p_, v in zip(nonqb["season"], nonqb["player"], nonqb["value"]) if v >= cut.get(s, np.inf)}
    h["star"] = [(s, p_) in stars for s, p_ in zip(h["season"], h["player"])]
    h["split"] = h["group"].map(GROUP_SPLIT)
    key = ["game_id", "team"]
    out = h.groupby(key).agg(M=("value", lambda v: float((v * h.loc[v.index, "missed"]).sum())),
                             news=("news", lambda v: float(v.sum()) if v.notna().any() else np.nan))
    by = h.pivot_table(index=key, columns="split", values="news", aggfunc="sum")
    by.columns = [f"news_{c}" for c in by.columns]
    star_first = h[h["star"] & (h["missed"] == 1) & (h["prev_missed"] != 1)].groupby(key).size()
    star_later = h[h["star"] & (h["missed"] == 1) & (h["prev_missed"] == 1)].groupby(key).size()
    out = out.join(by).join(star_first.rename("stars_first_missed")).join(star_later.rename("stars_later_missed"))
    return out.fillna({"stars_first_missed": 0, "stars_later_missed": 0}).reset_index()


def team_terms(pg: pd.DataFrame, path: Path | None = None) -> dict:
    """ratings-v4's AVAIL_V4 per (game_id, team) (design_v4.py): the sum over the availability layer's non-QB rows
    (study_matrix.player_games: p, idx, missed_idx) of (p - a) x v, with a = MS-064's learned share (half-life 2)
    and v = the value history's value for that player at that game (0 when not listed, before VALUE_FROM, or with
    no expected plays yet)."""
    from .design_v1_2 import MEMORY_HALF_LIFE
    from .design_v4 import VALUE_FROM
    from .ms064 import learned

    v = pd.read_parquet(path or LOCAL / "value_history.parquet").set_index(["game_id", "team", "player"])["value"]
    x = pg[pg["season"] >= VALUE_FROM]
    if x.empty:
        return {}
    a = np.array([learned(m, i, MEMORY_HALF_LIFE) for m, i in zip(x["missed_idx"], x["idx"])])
    vals = v[~v.index.duplicated()].reindex(pd.MultiIndex.from_arrays([x["game_id"], x["team"], x["player"]]))
    term = (x["p"].to_numpy(float) - a) * vals.fillna(0.0).to_numpy(float)
    return pd.Series(term).groupby([x["game_id"].to_numpy(), x["team"].to_numpy()]).sum().to_dict()


def main() -> None:
    from ..eval.run_benchmarks import prepare

    cache, run = published()
    print(f"published model: {cache.name} (code {run.get('code')})", flush=True)
    games, _, _ = prepare()
    with open((cache if (cache / "player_games.pkl").exists() else m6.CACHE) / "player_games.pkl", "rb") as fh:
        pg = pd.read_pickle(fh)
    fq = pd.read_parquet(cache / "forecast_q.parquet")
    h = history(pg, fq, games, run)
    h.to_parquet(LOCAL / "value_history.parquet")
    tg = team_games(h)
    tg.to_parquet(LOCAL / "team_game_absences.parquet")
    print(f"value history: {len(h)} rows; team-games: {len(tg)}", flush=True)


if __name__ == "__main__":
    main()
