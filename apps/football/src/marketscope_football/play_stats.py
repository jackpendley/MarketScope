"""Season rates rebuilt from public play-by-play, lineups and charting (MS-161, ADR-169): EPA, success and explosive
plays, routes, yards per route, target share, drops, catchable and turnover-worthy throws.

Regular season only. Spikes, kneels, two-point tries and plays wiped out by a penalty are left out. A scramble is a
dropback, so it counts for the passer and never as a carry.

ROUTES are an estimate. Lineups say who was on the field for each dropback (nflverse participation, published after a
season). Against charted roles from 2021 (NFL Big Data Bowl), a wide receiver on the field ran a route 99.8% of the
time, a tight end 87% and a back 82%; ROUTE_FACTOR applies those rates to everyone. In season there are no lineups, so
on-field dropbacks come from snap counts through the frozen ROUTE_FILE, fitted on earlier seasons only. Rebuild it once
a year, when nflverse has published the finished season's lineups, and run Prettier on it:

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.play_stats
"""

from __future__ import annotations

import json
from pathlib import Path

import nflreadpy as nfl
import numpy as np
import pandas as pd
import polars as pl

from . import snap_source
from .ratings.design_ms161 import ROUTE_FIT_FROM, ROUTE_MIN_DROPBACKS
from .ratings.ms161_data import fit_lean, lean_matrix
from .schedules import FRANCHISE

ROUTE_FACTOR = {"WR": 0.998, "TE": 0.866, "RB": 0.816}
ROUTE_FILE = Path(__file__).resolve().parent / "ratings" / "route_rates.json"
LINEUPS_FROM, FTN_FROM = 2016, 2022
EXPLOSIVE_PASS, EXPLOSIVE_RUN = 20, 10
POSITION = {"HB": "RB", "FB": "RB"}

PBP = ["game_id", "play_id", "week", "season_type", "play_type", "posteam", "qb_dropback", "qb_spike",
       "two_point_attempt", "epa", "qb_epa", "success", "yards_gained", "sack", "pass_attempt", "passer_id",
       "rusher_player_id", "receiver_player_id", "complete_pass"]

# role -> {key: more is better}
RATES = {
    "passing": {"epaPerDropback": True, "successRate": True, "explosiveRate": True, "sackRate": False,
                "catchable": True, "turnoverWorthy": False},
    "rushing": {"epaPerCarry": True, "successRate": True, "explosiveRate": True},
    "receiving": {"yardsPerRoute": True, "targetsPerRoute": True, "routes": False, "routeShare": True,
                  "targetShare": True, "epaPerTarget": True, "successRate": True, "dropRate": False},
}


def usable(pbp: pd.DataFrame) -> pd.DataFrame:
    d = pbp[(pbp["season_type"] == "REG") & pbp["play_type"].isin(["pass", "run"]) & (pbp["qb_spike"] != 1)
            & (pbp["two_point_attempt"] != 1) & pbp["epa"].notna()]
    return d.assign(posteam=d["posteam"].replace(FRANCHISE), play_id=d["play_id"].astype(float))


def _pct(hit: pd.Series, by: pd.Series) -> pd.Series:
    return 100 * hit.astype(float).groupby(by).mean()


def charted(d: pd.DataFrame, ftn: pd.DataFrame | None) -> pd.DataFrame:
    """Pass attempts with FTN's flags; empty before 2022."""
    if ftn is None or ftn.empty:
        return pd.DataFrame()
    f = ftn.assign(play_id=ftn["nflverse_play_id"].astype(float)).rename(columns={"nflverse_game_id": "game_id"})
    a = d[(d["pass_attempt"] == 1) & (d["sack"] != 1)]
    flags = ["is_interception_worthy", "is_throw_away", "is_catchable_ball", "is_drop"]
    a = a.merge(f[["game_id", "play_id", *flags]].drop_duplicates(["game_id", "play_id"]), on=["game_id", "play_id"])
    return a.assign(**{c: a[c].fillna(False).astype(bool) for c in flags})


def passing(d: pd.DataFrame, ch: pd.DataFrame) -> pd.DataFrame:
    b = d[(d["qb_dropback"] == 1) & d["passer_id"].notna()]
    by = b["passer_id"]
    out = pd.DataFrame({"epaPerDropback": b["qb_epa"].groupby(by).mean(), "successRate": _pct(b["success"] == 1, by),
                        "explosiveRate": _pct(b["yards_gained"] >= EXPLOSIVE_PASS, by),
                        "sackRate": _pct(b["sack"] == 1, by)})
    if len(ch):
        aimed = ch[~ch["is_throw_away"]]
        out["catchable"] = _pct(aimed["is_catchable_ball"], aimed["passer_id"])
        out["turnoverWorthy"] = _pct(ch["is_interception_worthy"], ch["passer_id"])
    return out


def rushing(d: pd.DataFrame) -> pd.DataFrame:
    r = d[(d["play_type"] == "run") & (d["qb_dropback"] != 1) & d["rusher_player_id"].notna()]
    by = r["rusher_player_id"]
    return pd.DataFrame({"epaPerCarry": r["epa"].groupby(by).mean(), "successRate": _pct(r["success"] == 1, by),
                         "explosiveRate": _pct(r["yards_gained"] >= EXPLOSIVE_RUN, by)})


def on_field(d: pd.DataFrame, lineups: pd.DataFrame) -> pd.Series:
    """Dropbacks each player was on the field for."""
    b = d.loc[d["qb_dropback"] == 1, ["game_id", "play_id"]]
    j = b.merge(lineups.assign(play_id=lineups["play_id"].astype(float)), on=["game_id", "play_id"])
    p = j["offense_players"].str.split(";").explode()
    return p[p.notna() & (p != "")].value_counts().rename("routes")


def box(d: pd.DataFrame, snaps: pd.DataFrame) -> pd.DataFrame:
    """Per player: snaps, snaps x team dropback share (pass_snaps), targets, carries, and his team's plays, dropbacks
    and targets in the games he played. `snaps`: game_id, team, player, group, offense_snaps."""
    b = d["qb_dropback"] == 1
    team = d.assign(db=b, tgt=b & d["receiver_player_id"].notna()).groupby(["game_id", "posteam"]) \
        .agg(side_plays=("db", "size"), team_db=("db", "sum"), team_targets=("tgt", "sum")).reset_index() \
        .rename(columns={"posteam": "team"})
    g = snaps[snaps["offense_snaps"] > 0].merge(team, on=["game_id", "team"])
    for name, col, rows in (("targets", "receiver_player_id", d[b]), ("carries", "rusher_player_id", d[~b])):
        n = rows.groupby(["game_id", col]).size().rename(name).reset_index().rename(columns={col: "player"})
        g = g.merge(n, on=["game_id", "player"], how="left")
        g[name] = g[name].fillna(0.0)
    g["pass_snaps"] = g["offense_snaps"] * g["team_db"] / g["side_plays"]
    g = g.rename(columns={"offense_snaps": "snaps"})
    sums = ["snaps", "pass_snaps", "targets", "carries", "side_plays", "team_db", "team_targets"]
    return g.groupby("player").agg(group=("group", "last"), **{c: (c, "sum") for c in sums})


def estimate(bx: pd.DataFrame, season: int, frozen: dict) -> pd.Series:
    """On-field dropbacks from snap counts. Empty for a season the frozen file isn't for."""
    out = []
    if frozen["season"] == season:
        prev = pd.DataFrame(frozen["last"], index=["lean", "snaps"]).T
        prev.index = pd.MultiIndex.from_arrays([prev.index, [season - 1] * len(prev)])
        for g, m in frozen["groups"].items():
            r = bx[bx["group"] == g]
            x = lean_matrix(r.reset_index(names="player").assign(season=season), prev, m["mean"])
            out.append(pd.Series(np.clip(x @ np.array(m["beta"]), 0.0, 1.5) * r["pass_snaps"].to_numpy(), r.index))
    return pd.concat(out).rename("routes") if out else pd.Series(dtype=float, name="routes")


def receiving(d: pd.DataFrame, ch: pd.DataFrame, bx: pd.DataFrame, field: pd.Series, yards: pd.Series) -> pd.DataFrame:
    """`field`: dropbacks on the field; `yards`: official receiving yards."""
    t = d[(d["qb_dropback"] == 1) & d["receiver_player_id"].notna()]
    by = t["receiver_player_id"]
    out = pd.DataFrame({"epaPerTarget": t["epa"].groupby(by).mean(), "successRate": _pct(t["success"] == 1, by)})
    if len(ch):
        c = ch[ch["is_catchable_ball"] | ch["is_drop"]]
        out["dropRate"] = _pct(c["is_drop"], c["receiver_player_id"])
    b = bx.reindex(out.index)
    out["targetShare"] = 100 * b["targets"] / b["team_targets"]
    r = (field.reindex(out.index) * b["group"].map(ROUTE_FACTOR).astype(float)).astype(float)
    r = r.where(r >= 1)
    out["routes"] = r.round()
    out["routeShare"] = 100 * r / b["team_db"]
    out["yardsPerRoute"] = yards.reindex(out.index) / r
    out["targetsPerRoute"] = 100 * b["targets"] / r
    return out


# ---------- one season ----------

def _snaps(season: int, ids: pd.Series) -> pd.DataFrame:
    s = snap_source.load(season, pl.from_pandas(ids.rename("gsis_id").rename_axis("pfr_player_id").reset_index())).to_pandas()
    s = s[s["game_type"] == "REG"]
    return pd.DataFrame({"game_id": s["game_id"], "team": s["team"].replace(FRANCHISE),
                         "player": s["gsis_id"], "group": s["position"].replace(POSITION),
                         "offense_snaps": s["offense_snaps"].astype(float)}).dropna(subset=["player"])


def _lineups(season: int) -> pd.DataFrame | None:
    """The season's lineups, or None while nflverse hasn't published them."""
    if season < LINEUPS_FROM:
        return None
    try:
        p = nfl.load_participation([season])
    except (ValueError, ConnectionError):
        return None
    return p.select(pl.col("nflverse_game_id").alias("game_id"), "play_id", "offense_players").to_pandas()


def _season(season: int, ids: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = usable(nfl.load_pbp([season]).select(PBP).to_pandas())
    return d, box(d, _snaps(season, ids))


def rates(season: int, ids: pd.Series, yards: pd.Series, newest: int) -> dict[str, pd.DataFrame]:
    """role -> one row per player (gsis id) and one column per key of RATES. `newest` is the season in progress, which
    has no lineups yet."""
    d, bx = _season(season, ids)
    ftn = nfl.load_ftn_charting([season]).to_pandas() if season >= FTN_FROM else None
    ch = charted(d, ftn)
    lineups = _lineups(season) if season < newest else None
    field = on_field(d, lineups) if lineups is not None else estimate(bx, season, json.loads(ROUTE_FILE.read_text()))
    return {"passing": passing(d, ch), "rushing": rushing(d), "receiving": receiving(d, ch, bx, field, yards)}


def build_route_file(season: int, ids: pd.Series) -> dict:
    """The in-season estimate for `season`, from the lineups of every season since ROUTE_FIT_FROM - 1 (for its
    `last`)."""
    frames = []
    for s in range(ROUTE_FIT_FROM - 1, season):
        lineups = _lineups(s)
        if lineups is None:
            raise SystemExit(f"nflverse has no lineups for {s} yet")
        d, bx = _season(s, ids)
        bx = bx[bx["group"].isin(ROUTE_FACTOR)]
        frames.append(bx.assign(season=s, routes=on_field(d, lineups).reindex(bx.index).fillna(0.0)).reset_index())
        nfl.clear_cache()
    done = pd.concat(frames, ignore_index=True)
    done = done[done["pass_snaps"] >= ROUTE_MIN_DROPBACKS].assign(lean=lambda t: t["routes"] / t["pass_snaps"])
    prev = done.set_index(["player", "season"])[["lean", "snaps"]]
    groups = {}
    for g in ROUTE_FACTOR:
        mean, beta = fit_lean(done[(done["group"] == g) & (done["season"] >= ROUTE_FIT_FROM)], prev)
        groups[g] = {"mean": round(mean, 6), "beta": [round(float(b), 6) for b in beta]}
    last = done[done["season"] == season - 1].sort_values("player")
    return {"license": "CC-BY-SA 4.0, derived from FTN Data via nflverse", "season": season, "groups": groups,
            "last": {r.player: [round(r.lean, 4), int(r.snaps)] for r in last.itertuples()}}


def pfr_ids() -> pd.Series:
    ids = nfl.load_players().select("pfr_id", "gsis_id").drop_nulls().unique("pfr_id").to_pandas()
    return ids.set_index("pfr_id")["gsis_id"]


if __name__ == "__main__":
    out = build_route_file(nfl.get_current_season(), pfr_ids())
    ROUTE_FILE.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{ROUTE_FILE.name}: season {out['season']}, {len(out['last'])} players")
