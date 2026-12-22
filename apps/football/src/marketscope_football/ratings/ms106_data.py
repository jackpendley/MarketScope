"""MS-106 data (design_ms106.py): lineup plays with pressure and involvement, penalties charged to players, a
player-game frame with every box-score numerator and denominator, sample-size shrinkage (B2) and role and market
features (B1).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import polars as pl

from ..pbp import load_season
from .design_ms106 import FEATURES, GROUPS, ROLE_FEATURES, UNDRAFTED_PICK
from .player_value import _fr

OFFENSE = ("QB", "RB", "WR", "TE", "OL")
DEFENSE = ("DL", "LB", "DB")
SIDE = {**dict.fromkeys(OFFENSE, "offense"), **dict.fromkeys(DEFENSE, "defense")}


# ---------- plays ----------

def plays(seasons: list[int]) -> pd.DataFrame:
    """Dropbacks and designed runs with all 22 players (2016-25): game_id, play_id, season, week, off_team,
    def_team, home, epa, situation (down, ydstogo, yardline_100, wp), shotgun, no_huddle, kind ('db' or 'run'),
    was_pressure, target, carrier, off and def (lists of gsis ids)."""
    from .player_data import participation, participation_detail, play_values

    frames = []
    for s in seasons:
        frames.append(load_season(s).filter(
            ((pl.col("qb_dropback") == 1) | (pl.col("rush") == 1)) & pl.col("play_type").is_in(["pass", "run"])
            & pl.col("epa").is_not_null() & pl.col("down").is_not_null()).select(
            "game_id", "play_id", "season", "week", "posteam", "defteam", "home_team", "epa", "down", "ydstogo",
            "yardline_100", "wp", "shotgun", "no_huddle", "qb_dropback", "qb_scramble").to_pandas())
    d = pd.concat(frames, ignore_index=True)
    d = d.merge(participation(seasons), on=["game_id", "play_id"], how="inner")
    d = d.merge(participation_detail(seasons), on=["game_id", "play_id"], how="left")
    pv = play_values(seasons)[["game_id", "play_id", "receiver_player_id", "rusher_player_id"]]
    d = d.merge(pv, on=["game_id", "play_id"], how="left")
    d["kind"] = np.where(d["qb_dropback"] == 1, "db", "run")
    d["target"] = np.where(d["kind"] == "db", d["receiver_player_id"], None)
    d["carrier"] = np.where(d["kind"] == "run", d["rusher_player_id"], None)
    d["home"] = (d["posteam"] == d["home_team"]).astype(float)
    d["off_team"], d["def_team"] = d["posteam"].map(_fr), d["defteam"].map(_fr)
    d["off"] = d["offense_players"].str.split(";")
    d["def"] = d["defense_players"].str.split(";")
    return d.drop(columns=["offense_players", "defense_players", "posteam", "defteam", "home_team",
                           "receiver_player_id", "rusher_player_id", "qb_dropback", "qb_scramble"])


def team_play_mix(seasons: list[int]) -> pd.DataFrame:
    """Per team-game: dropbacks, designed runs, offensive EPA per play (dropbacks + runs) from the pinned
    play-by-play (any season, 2026 included)."""
    frames = []
    for s in seasons:
        frames.append(load_season(s).filter(
            ((pl.col("qb_dropback") == 1) | (pl.col("rush") == 1)) & pl.col("play_type").is_in(["pass", "run"])
            & pl.col("epa").is_not_null()).group_by("game_id", "posteam").agg(
            pl.col("qb_dropback").sum().alias("team_db"), (1 - pl.col("qb_dropback")).sum().alias("team_runs"),
            pl.col("epa").mean().alias("epa_per_play"), pl.len().alias("n_plays")).to_pandas())
    d = pd.concat(frames, ignore_index=True)
    d["team"] = d["posteam"].map(_fr)
    return d.drop(columns=["posteam"])


# ---------- penalties ----------

def penalty_points(seasons: list[int]) -> pd.DataFrame:
    """Per player-game: pen_epa, the points his accepted penalties on plays that didn't count (no_play) cost his
    side (the play's EPA from his side; negative = cost), and pen_n."""
    from .player_data import penalty_players

    frames = []
    for s in seasons:
        frames.append(load_season(s).filter((pl.col("play_type") == "no_play") & (pl.col("penalty") == 1)
                                            & pl.col("epa").is_not_null())
                      .select("game_id", "play_id", "posteam", "defteam", "epa").to_pandas())
    d = pd.concat(frames, ignore_index=True)
    d["posteam"], d["defteam"] = d["posteam"].map(_fr), d["defteam"].map(_fr)
    d = d.merge(penalty_players(seasons), on=["game_id", "play_id"], how="inner")
    off = d["penalty_team"] == d["posteam"]
    d["pen_epa"] = np.where(off, d["epa"], -d["epa"])
    d["team"] = d["penalty_team"]
    out = d.groupby(["game_id", "team", "player"]).agg(pen_epa=("pen_epa", "sum"), pen_n=("pen_epa", "size"))
    return out.reset_index()


# ---------- player-game frame ----------

def player_games(seasons: list[int], games: pd.DataFrame, refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per player-game: MS-067's box-score columns plus every numerator and denominator of design_ms106.FEATURES,
    snaps on his side ('snaps'), his team's play mix, season, week and kickoff."""
    from .ms067 import game_stats
    from .player_data import ngs_pass_rec, pfr_full, receptions

    g = game_stats(seasons, games, refresh).rename(columns={"plays": "snaps"})
    pf = pfr_full(seasons, refresh)
    new = ["bad_throws", "pfr_carries", "ybc", "rush_yac", "rush_bt", "rec_broken_tackles", "drops_pfr",
           "air_completed", "yac_allowed", "rating_x_tgt", "blitzes", "hurries"]
    g = g.merge(pf.groupby(["game_id", "player"], as_index=False)[new].sum(), on=["game_id", "player"], how="left")
    g = g.merge(receptions(seasons, refresh).groupby(["game_id", "player"], as_index=False)["receptions"].sum(),
                on=["game_id", "player"], how="left")
    kw = {}
    for r in games.itertuples(index=False):
        kw[(r.season, r.week, r.home)] = kw[(r.season, r.week, r.away)] = r.game_id
    ng = ngs_pass_rec(seasons, refresh)
    ng["game_id"] = [kw.get((s, w, t)) for s, w, t in zip(ng["season"], ng["week"], ng["team"])]
    ngc = ["ngs_pass_att", "ttt_x_att", "aggr_x_att", "ngs_tgt", "sep_x_tgt", "ngs_rec", "yacoe_x_rec"]
    g = g.merge(ng.dropna(subset=["game_id"]).groupby(["game_id", "player"], as_index=False)[ngc].sum(),
                on=["game_id", "player"], how="left")
    pen = penalty_points(seasons)
    g = g.merge(pen.groupby(["game_id", "player"], as_index=False)[["pen_epa", "pen_n"]].sum(),
                on=["game_id", "player"], how="left")
    mix = team_play_mix(seasons)
    g = g.merge(mix[["game_id", "team", "team_db", "team_runs"]], on=["game_id", "team"], how="left")
    opp = games.set_index("game_id")[["home", "away"]]
    g["opp"] = np.where(g["team"] == g["game_id"].map(opp["home"]), g["game_id"].map(opp["away"]),
                        g["game_id"].map(opp["home"]))
    g = g.merge(mix[["game_id", "team", "team_db", "team_runs"]].rename(
        columns={"team": "opp", "team_db": "opp_db", "team_runs": "opp_runs"}), on=["game_id", "opp"], how="left")
    num = [c for c in g.columns if c not in ("game_id", "team", "player", "season", "kickoff", "opp")]
    g[num] = g[num].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    # Team line measures while he played (OL): the team's PFR yards before contact per carry and pressures per
    # dropback in the game, weighted by his snaps.
    tm = g.groupby(["game_id", "team"]).agg(t_ybc=("ybc", "sum"), t_car=("pfr_carries", "sum"),
                                            t_press=("pressured", "sum"))
    g = g.join(tm, on=["game_id", "team"])
    has_car, has_db = g["t_car"] > 0, (g["team_db"] > 0) & (g["season"] >= 2018)
    g["team_ybc_x_snaps"] = np.where(has_car, g["t_ybc"] / g["t_car"].where(has_car, 1) * g["snaps"], 0.0)
    g["team_car_x_snaps"] = np.where(has_car, g["snaps"], 0.0)
    g["team_press_x_snaps"] = np.where(has_db, g["t_press"] / g["team_db"].where(has_db, 1) * g["snaps"], 0.0)
    g["team_db_x_snaps"] = np.where(has_db, g["snaps"], 0.0)
    return g.drop(columns=["t_ybc", "t_car", "t_press"])


def add_derived(g: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """Columns that need the player's side: pass_snaps and run_snaps (his snaps x his offense's, or the opposing
    offense's, dropback and designed-run shares), side_plays (his team's plays on his side), touches,
    broken_tackles, tackle_att, drops (PFR from 2018, FTN before)."""
    g = g.copy()
    g["group"] = g["player"].map(pos)
    g["side"] = g["group"].map(SIDE)
    off = g["side"] == "offense"
    g["side_plays"] = g.groupby(["game_id", "team", "side"])["snaps"].transform("max")
    db = np.where(off, g["team_db"], g["opp_db"])
    runs = np.where(off, g["team_runs"], g["opp_runs"])
    tot = db + runs
    share = np.divide(db, tot, out=np.zeros(len(g)), where=tot > 0)
    g["pass_snaps"] = g["snaps"] * share
    g["run_snaps"] = g["snaps"] * (1 - share) * (tot > 0)
    g["touches"] = g["carries"] + g["receptions"]
    g["broken_tackles"] = g["rush_bt"] + g["rec_broken_tackles"]
    g["tackle_att"] = g["tackles_pfr"] + g["missed"]
    g["drops"] = np.where(g["season"] >= 2018, g["drops_pfr"], g["drops"])
    return g


# ---------- shrinkage (B2) ----------

def feature_specs() -> dict[str, list[tuple[str, str, str]]]:
    return {g: list(FEATURES[g]) for g in GROUPS}


def reliability(pg: pd.DataFrame, seasons: tuple, min_den: float = 5.0) -> dict:
    """(group, feature) -> (pooled rate m, k): k = the denominator at which split-half reliability (odd vs even
    weeks, Spearman-Brown) is one half, from player-seasons in `seasons` with at least min_den in both halves.
    Features with no data there or reliability <= 0 get no entry (dropped)."""
    sub = pg[pg["season"].isin(seasons)].copy()
    sub["half"] = sub["week"] % 2
    out = {}
    for grp, feats in feature_specs().items():
        g = sub[sub["group"] == grp]
        for name, num, den in feats:
            if num not in g or den not in g:
                continue
            h = g.groupby(["player", "season", "half"])[[num, den]].sum().unstack("half")
            if h.empty or 0 not in h[den] or 1 not in h[den]:
                continue
            ok = (h[den][0] >= min_den) & (h[den][1] >= min_den)
            if ok.sum() < 20:
                continue
            a = h[num][0][ok] / h[den][0][ok]
            b = h[num][1][ok] / h[den][1][ok]
            r = float(np.corrcoef(a, b)[0, 1])
            if not np.isfinite(r) or r <= 0:
                continue
            rho = 2 * r / (1 + r)
            nbar = float((h[den][0][ok] + h[den][1][ok]).mean())
            tot = g.groupby(["player", "season"])[[num, den]].sum()
            m = float(tot[num].sum() / tot[den].sum()) if tot[den].sum() > 0 else 0.0
            out[(grp, name)] = (m, nbar * (1 - rho) / rho)
    return out


def shrunk_features(sums: pd.DataFrame, rel: dict) -> pd.DataFrame:
    """Per row (sums of numerators and denominators, with 'group'): each kept feature as
    (num + k m) / (den + k). Features without a reliability entry are NaN (dropped)."""
    out = pd.DataFrame(index=sums.index)
    for grp, feats in feature_specs().items():
        rows = sums["group"] == grp
        for name, num, den in feats:
            if (grp, name) not in rel:
                continue
            m, k = rel[(grp, name)]
            n = pd.to_numeric(sums.loc[rows, num], errors="coerce").fillna(0.0) if num in sums else 0.0
            dd = pd.to_numeric(sums.loc[rows, den], errors="coerce").fillna(0.0) if den in sums else 0.0
            out.loc[rows, name] = (n + k * m) / (dd + k)
    return out


def kept_features(rel: dict) -> dict[str, list[str]]:
    return {g: [n for n, _, _ in FEATURES[g] if (g, n) in rel] for g in GROUPS}


# ---------- role and market (B1) ----------

def role_features(pg: pd.DataFrame, seasons: list[int], players: set | None = None) -> pd.DataFrame:
    """(player, season) -> ROLE_FEATURES at the season's start: log draft pick (undrafted 260), cap share of the
    contract in force (OverTheCap; none = 0), age on Sep 1, log career snaps before the season (snap counts from
    the earliest cached season), last season's snap share (his snaps / his team's plays on his side)."""
    from .player_data import contracts, draft_and_birth

    dr = draft_and_birth().drop_duplicates("gsis_id").set_index("gsis_id")
    ct = contracts()
    snaps = pg.groupby(["player", "season"])["snaps"].sum()
    # His share of his main team's plays on his side over the whole season (games he missed count as zero).
    team_tot = pg.drop_duplicates(["game_id", "team", "side"]).groupby(["team", "season", "side"])["side_plays"].sum()
    main = pg.groupby(["player", "season", "team", "side"])["snaps"].sum().reset_index() \
        .sort_values("snaps").drop_duplicates(["player", "season"], keep="last")
    team_side = pd.Series([team_tot.get((t, s, sd), 0.0) for t, s, sd in zip(main["team"], main["season"], main["side"])],
                          index=pd.MultiIndex.from_arrays([main["player"], main["season"]]))
    rows = []
    who = players if players is not None else set(pg["player"].unique())
    by_player = {p: g for p, g in ct[ct["gsis_id"].isin(who)].groupby("gsis_id")}
    career = snaps.groupby(level=0).cumsum() - snaps  # snaps before each season present in pg
    for p in who:
        pick = dr["draft_pick"].get(p, np.nan)
        dy = dr["draft_year"].get(p, np.nan)
        born = pd.to_datetime(dr["birth_date"].get(p, None), errors="coerce")
        cp = by_player.get(p)
        for s in seasons:
            if cp is not None:
                live = cp[(cp["year_signed"] <= s) & (cp["year_signed"] + cp["years"] > s)]
                cap = float(live.sort_values("year_signed")["apy_cap_pct"].iloc[-1]) if len(live) else 0.0
            else:
                cap = 0.0
            drafted = np.isfinite(pick) and (not np.isfinite(dy) or dy <= s)
            age = (pd.Timestamp(year=s, month=9, day=1) - born).days / 365.25 if pd.notna(born) else np.nan
            prev = snaps.get((p, s - 1), 0.0)
            prev_tot = team_side.get((p, s - 1), 0.0)
            car_before = career.get((p, s))
            if car_before is None:
                car_before = float(snaps[p][snaps[p].index < s].sum()) if p in snaps.index.get_level_values(0) \
                    else 0.0
            rows.append((p, s, np.log(pick if drafted else UNDRAFTED_PICK), cap, age, np.log1p(car_before),
                         prev / prev_tot if prev_tot > 0 else 0.0))
    return pd.DataFrame(rows, columns=["player", "season", *ROLE_FEATURES]).set_index(["player", "season"])
