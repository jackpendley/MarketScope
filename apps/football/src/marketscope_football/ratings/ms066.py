"""MS-066: player value for every position group from free advanced data. Runs the design pre-registered in
design_ms066.py (4181a49, merged before any candidate was computed) -> reports/ms066-player-value.md.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms066

Deviations recorded before anything was computed (they are in the report too):
- K-a: nflfastR publishes no field-goal make probability. The expected make probability is a logistic
  model of make on kick distance fitted on all attempts in earlier seasons (2012 on), refitted each season.
- Standardization constants come from the previous season; a source's first season (PFR's 2018) has none,
  so its multipliers are 1 that season (the candidate equals the base there).
- The ridge plus-minus standardizes within its own window (the design's "OL with QUALIFY_SNAPS snaps in
  the window"), not by the previous season.
"""

from __future__ import annotations

import argparse
import math
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.run_benchmarks import prepare
from ..eval.walkforward import walk_forward
from .availability_adj import load_snaps
from .design_ms066 import (FIT_SEASONS, K, M_HI, M_LO, MIN_T, QUALIFY_SNAPS, RIDGE_LAMBDA, TEAM_HALF_LIFE,
                           VALIDATION_SEASONS, WINDOW_DAYS)
from .design_v1_2 import MEMORY_HALF_LIFE
from .factors import RecordingKalman
from .live import build_model
from .margin_dist import MarginDistribution
from .ms063 import holm, p_two_sided
from .ms064 import learned
from .ms065 import load_usage
from .player_data import (contracts, ff_opportunity, kicks, ngs_rushing, pfr_defense, pfr_passing, pfr_rushing,
                          player_stats, snap_counts)
from .study_matrix import ols, paired, player_games, predict
from .v1_2 import COLS, base_params
from .version import V1_2

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms066-player-value.md"
SEASONS = list(range(2017, 2027))  # 2017 warms the windows; 2018-22 fit, 2023-24 validate, 2025-26 labelled
REF = "base (ratings-v1.2 refitted on 2018-22)"
WINDOW = pd.Timedelta(days=WINDOW_DAYS)


# ---- Inputs --------------------------------------------------------------------------------------

def base_matrix(games: pd.DataFrame, sigma: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """ratings-v1.2's recorded walk-forward features for 2017-26 (2025 is seen; labelled in the report)."""
    model, starters, _ = build_model(games, sigma, spec=V1_2, params=base_params(), cls=RecordingKalman)
    preds = walk_forward(games, model, SEASONS, allow_test=True)
    X = pd.DataFrame(model.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    X = X.join(preds.set_index("game_id")[["season", "week", "actual_margin", "home_win", "actual_total"]])
    return X, starters


def kickoffs(games: pd.DataFrame) -> pd.Series:
    return games.set_index("game_id")["kickoff_utc"]


def _ns(times: pd.Series) -> np.ndarray:
    return pd.DatetimeIndex(pd.to_datetime(times, utc=True)).as_unit("ns").asi8  # nanoseconds, like Timestamp.value


def _window(h: tuple, t) -> tuple[float, float]:
    """Sums of num and exp over a player's games in [t - WINDOW, t) from cumulative arrays."""
    times, cn, ce = h
    hi = np.searchsorted(times, pd.Timestamp(t).value, side="left")
    lo = np.searchsorted(times, (pd.Timestamp(t) - WINDOW).value, side="left")
    n = (cn[hi - 1] if hi else 0.0) - (cn[lo - 1] if lo else 0.0)
    e = (ce[hi - 1] if hi else 0.0) - (ce[lo - 1] if lo else 0.0)
    return float(n), float(e)


def rolling_multiplier(events: pd.DataFrame, queries: pd.DataFrame, k: float, sign: float,
                       qualify: pd.DataFrame | None = None) -> np.ndarray:
    """m = clip(1 + z/2) for each query (player, kickoff, season): the player's rate over the previous
    WINDOW (sum num / sum exp, shrunk toward the previous season's qualified mean with k units of exposure),
    standardized by that season's mean and sd. `events`: player, kickoff, season, num, exp. `qualify`
    (player, season, snaps) picks the qualified players; default: exposure >= the median of the season."""
    ev = events[events["exp"] > 0].sort_values(["player", "kickoff"])
    season_tot = ev.groupby(["player", "season"])[["num", "exp"]].sum().reset_index()
    if qualify is not None:
        season_tot = season_tot.merge(qualify, on=["player", "season"], how="inner")
        season_tot = season_tot[season_tot["snaps"] >= QUALIFY_SNAPS]
    else:
        med = season_tot.groupby("season")["exp"].transform("median")
        season_tot = season_tot[season_tot["exp"] >= med]
    rate = season_tot["num"] / season_tot["exp"]
    consts = rate.groupby(season_tot["season"]).agg(["mean", "std"]).to_dict("index")
    by_player = {p: (_ns(g["kickoff"]), np.cumsum(g["num"].to_numpy()), np.cumsum(g["exp"].to_numpy()))
                 for p, g in ev.groupby("player")}
    out = np.ones(len(queries))
    for i, (p, t, s) in enumerate(zip(queries["player"], queries["kickoff"], queries["season"])):
        c = consts.get(s - 1)
        h = by_player.get(p)
        if c is None or not c["std"] or h is None:
            continue
        n, e = _window(h, t)
        shrunk = (n + k * c["mean"]) / (e + k)
        out[i] = min(max(1 + sign * (shrunk - c["mean"]) / c["std"] / 2, M_LO), M_HI)
    return out


def contract_multiplier(queries: pd.DataFrame, snaps_season: pd.DataFrame) -> np.ndarray:
    """Market prior: log APY share of the cap of the contract in force, standardized within the group's
    qualified players of the previous season; no contract: the group's 10th percentile."""
    c = contracts()
    c = c.assign(years=c["years"].fillna(1).clip(lower=1))
    rows = []
    for (p, s) in set(zip(queries["player"], queries["season"])) | set(zip(snaps_season["player"], snaps_season["season"])):
        rows.append((p, s))
    keys = pd.DataFrame(rows, columns=["player", "season"])
    cc = c.rename(columns={"gsis_id": "player"}).merge(keys, on="player")
    ok = ((cc["year_signed"] < cc["season"]) & (cc["season"] <= cc["year_signed"] + cc["years"] - 1)) | \
         ((cc["year_signed"] == cc["season"]) & (cc["draft_year"] == cc["season"]))
    cc = cc[ok].sort_values("year_signed").drop_duplicates(["player", "season"], keep="last")
    apy = cc.set_index(["player", "season"])["apy_cap_pct"].to_dict()
    q = snaps_season[snaps_season["snaps"] >= QUALIFY_SNAPS]
    stats = {}
    for (g, s), grp in q.groupby(["group", "season"]):
        vals = np.log([apy[(p, s)] for p in grp["player"] if apy.get((p, s), 0) > 0])
        if len(vals) >= 10:
            stats[(g, s)] = (vals.mean(), vals.std(), np.percentile(vals, 10))
    out = np.ones(len(queries))
    for i, (p, s, g) in enumerate(zip(queries["player"], queries["season"], queries["group"])):
        st = stats.get((g, s - 1))
        if st is None or not st[1]:
            continue
        v = apy.get((p, s))
        lv = math.log(v) if v and v > 0 else st[2]
        out[i] = min(max(1 + (lv - st[0]) / st[1] / 2, M_LO), M_HI)
    return out


def season_snaps(sc: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """player, season, group, snaps (offense or defense by group)."""
    s = sc.merge(games[["game_id", "season"]], on="game_id")
    s["snaps"] = np.where(s["group"].isin(["ol", "skill", "rb", "qb"]), s["offense_snaps"], s["defense_snaps"])
    return s.groupby(["player", "season", "group"], as_index=False)["snaps"].sum()


def ridge_multiplier(games: pd.DataFrame, shares: pd.DataFrame, outcome: pd.Series, sign: float,
                     defense_effects: bool = True) -> dict[tuple[str, str], float]:
    """OL plus-minus: for each (season, week) slot, a ridge regression of the team-game outcome on each
    lineman's snap share with opponent-defense-season effects, over the previous two seasons plus the
    current one before the slot. Returns (game_id, player) -> m for the slot's games."""
    g = games[games["season"] >= min(SEASONS)].copy()
    sides = pd.concat([g[["game_id", "season", "week", "kickoff_utc", "home", "away"]].rename(columns={"home": "team", "away": "opp"}),
                       g[["game_id", "season", "week", "kickoff_utc", "away", "home"]].rename(columns={"away": "team", "home": "opp"})])
    sides = sides.join(outcome.rename("y"), on=["game_id", "team"]).dropna(subset=["y"])
    ol = shares[shares["group"] == "ol"]
    snaps_tg = {k: dict(zip(v["player"], v["share"])) for k, v in ol.groupby(["game_id", "team"])}
    out = {}
    slots = sorted(set(zip(g["season"], g["week"])))
    for season, week in slots:
        if season < FIT_SEASONS[0]:
            continue
        win = sides[(sides["season"] >= season - 2) & ((sides["season"] < season) | (sides["week"] < week))]
        if len(win) < 100:
            continue
        players = sorted({p for k in zip(win["game_id"], win["team"]) for p in snaps_tg.get(k, {})})
        pidx = {p: i for i, p in enumerate(players)}
        opps = sorted({f"{o}:{s}" for o, s in zip(win["opp"], win["season"])}) if defense_effects else []
        oidx = {o: len(players) + i for i, o in enumerate(opps)}
        A = np.zeros((len(win), len(players) + len(opps)))
        for r, (gid, team, opp, s) in enumerate(zip(win["game_id"], win["team"], win["opp"], win["season"])):
            for p, sh in snaps_tg.get((gid, team), {}).items():
                A[r, pidx[p]] = sh
            if defense_effects:
                A[r, oidx[f"{opp}:{s}"]] = 1.0
        y = win["y"].to_numpy(float)
        y = y - y.mean()
        theta = np.linalg.solve(A.T @ A + RIDGE_LAMBDA * np.eye(A.shape[1]), A.T @ y)[:len(players)]
        exposure = A[:, :len(players)].sum(axis=0)  # games-equivalent; ~ snaps / 65
        qual = exposure >= QUALIFY_SNAPS / 65.0
        if qual.sum() < 20:
            continue
        mu, sd = theta[qual].mean(), theta[qual].std()
        m = {p: min(max(1 + sign * (theta[i] - mu) / sd / 2, M_LO), M_HI) for p, i in pidx.items()}
        # The slot's games: every player the window knows gets his multiplier (others stay 1).
        for gid in g.loc[(g["season"] == season) & (g["week"] == week), "game_id"]:
            out.update({(gid, p): v for p, v in m.items()})
    return out


# ---- Features ---------------------------------------------------------------------------------------

def team_game_diff(games_idx: pd.Index, games: pd.DataFrame, team_vals: dict) -> np.ndarray:
    g = games.set_index("game_id").loc[games_idx]
    return np.array([team_vals.get((gid, h), 0.0) - team_vals.get((gid, a), 0.0)
                     for gid, h, a in zip(g.index, g["home"], g["away"])])


def memory_group(pg: pd.DataFrame, group: str, b: np.ndarray) -> dict:
    """(game_id, team) -> sum of b x (p - a) for one group (MS-064's term, half-life as v1.2)."""
    sel = (pg["group"] == group).to_numpy()
    sub = pg[sel]
    a = np.array([learned(m, i, MEMORY_HALF_LIFE) for m, i in zip(sub["missed_idx"], sub["idx"])])
    term = b[sel] * (sub["p"].to_numpy() - a)
    return pd.Series(term, index=pd.MultiIndex.from_arrays([sub["game_id"], sub["team"]])).groupby(level=[0, 1]).sum().to_dict()


def ew_team(values: pd.DataFrame, half_life: float) -> dict:
    """(game_id, team) -> exponentially weighted mean of the team's earlier games' `v` (by kickoff)."""
    r = 2 ** (-1 / half_life)
    out, state = {}, {}
    for row in values.sort_values("kickoff").itertuples(index=False):
        s = state.get(row.team)
        out[(row.game_id, row.team)] = s[0] / s[1] if s and s[1] > 0 else np.nan
        num, den = (s if s else (0.0, 0.0))
        if not np.isnan(row.v):
            state[row.team] = (r * num + row.v, r * den + 1.0)
    return out


def fg_poe(seasons: list[int]) -> pd.DataFrame:
    """Field-goal points over expected per attempt (deviation: a logistic make-by-distance model fitted on
    all earlier seasons' attempts, refitted each season)."""
    kk = kicks(list(range(2012, max(seasons) + 1)))
    g = kk.copy()
    g["season"] = g["game_id"].str[:4].astype(int)
    rows = []
    for s in seasons:
        prior = g[g["season"] < s]
        cur = g[g["season"] == s]
        if prior.empty or cur.empty:
            continue
        x, y = prior["distance"].to_numpy(), prior["made"].to_numpy()
        b = np.zeros(2)
        for _ in range(50):  # Newton-Raphson logistic regression on (1, distance)
            X = np.column_stack([np.ones_like(x), x])
            p = 1 / (1 + np.exp(-(X @ b)))
            H = X.T @ (X * (p * (1 - p))[:, None])
            b = b + np.linalg.solve(H, X.T @ (y - p))
        pc = 1 / (1 + np.exp(-(b[0] + b[1] * cur["distance"].to_numpy())))
        rows.append(cur.assign(poe=3 * (cur["made"].to_numpy() - pc)))
    return pd.concat(rows, ignore_index=True)


def player_value_term(starters_like: pd.DataFrame, events: pd.DataFrame, k: float, games: pd.DataFrame) -> dict:
    """(game_id, team) -> expected player's shrunk rate minus the mean of those who played the team's previous
    three games (the QB term's construction, for CPOE, sack rate and kicking). `starters_like`: game_id, team,
    kickoff, exp (expected player), played (who played). `events`: player, kickoff, num, exp."""
    ev = events[events["exp"] > 0].sort_values(["player", "kickoff"])
    hist = {p: (_ns(g["kickoff"]), np.cumsum(g["num"].to_numpy()), np.cumsum(g["exp"].to_numpy()))
            for p, g in ev.groupby("player")}
    mu = float(ev["num"].sum() / ev["exp"].sum())

    def rate(p, t):
        h = hist.get(p)
        if h is None:
            return mu
        n, e = _window(h, t)
        return (n + k * mu) / (e + k)
    out, recent = {}, defaultdict(list)
    for r in starters_like.sort_values("kickoff").itertuples(index=False):
        prev = recent[r.team][-3:]
        if isinstance(r.exp, str) and prev:
            out[(r.game_id, r.team)] = rate(r.exp, r.kickoff) - float(np.mean([rate(p, r.kickoff) for p in prev]))
        if isinstance(r.played, str):
            recent[r.team].append(r.played)
    return out


# ---- Run ------------------------------------------------------------------------------------------

def fmt(r: pd.Series, k: str, d: int) -> str:
    return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    last = int(games["season"].max())
    params = __import__("json").loads(V1_2.params_path.read_text())["model"]
    md = params["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    X, starters = base_matrix(games, sigma)
    kick = kickoffs(games)
    seasons = list(range(2013, last + 1))

    # v1.2's player-game table (receivers' role by target share), and the inputs of every candidate.
    usage = load_usage(seasons)
    pg = player_games(games, last, inactives=True, role_shares=usage[usage["group"] == "skill"])
    pg["kickoff"] = pg["game_id"].map(kick)
    sc = snap_counts(seasons)
    snaps_s = season_snaps(sc, games)
    qual = snaps_s.groupby(["player", "season"], as_index=False)["snaps"].sum()
    sc_k = sc.assign(kickoff=sc["game_id"].map(kick), season=sc["game_id"].str[:4].astype(int))
    dfn = pfr_defense(seasons).merge(sc_k[["game_id", "player", "defense_snaps", "kickoff", "season"]],
                                     on=["game_id", "player"], how="inner")
    pbp_pd = pass_defensed(seasons)
    dfn = dfn.merge(pbp_pd, on=["game_id", "player"], how="left").fillna({"pd": 0.0})
    ps = player_stats(seasons)
    ps["kickoff"] = ps["game_id"].map(kick)
    ps["season"] = ps["game_id"].str[:4].astype(int)
    xfp = ff_opportunity(seasons)
    team_xfp = xfp.groupby(["game_id", "team"])["xfp"].sum()

    feats: dict[str, dict] = {}  # candidate -> {"group": ..., "col": ..., "values": array over X.index}
    base_cols = list(COLS)

    def role_candidate(name, group, b):
        vals = team_game_diff(X.index, games, memory_group(pg, group, b))
        feats[name] = {"group": group, "col": f"avail_mem_{group}", "values": vals, "new": False}

    def q(group):
        sub = pg[pg["group"] == group]
        return sub[["player", "kickoff"]].assign(season=sub["season"].to_numpy(), group=group)

    b0 = pg["b"].to_numpy()

    def with_m(group, m):
        b = b0.copy()
        b[(pg["group"] == group).to_numpy()] *= m
        return b

    # OL
    print("OL candidates", flush=True)
    m_ol_k = contract_multiplier(q("ol"), snaps_s)
    role_candidate("OL-a market prior", "ol", with_m("ol", m_ol_k))
    shares = load_snaps(seasons)
    press = pfr_passing(seasons).groupby(["game_id", "team"])[["pressured"]].sum()
    drop = dropbacks(seasons)
    press_rate = (press["pressured"] / drop.reindex(press.index)).dropna()
    rid = ridge_multiplier(games, shares, press_rate, sign=-1.0)
    qq = q("ol")
    m_ol_p = np.array([rid.get((gid, p), 1.0) for gid, p in zip(pg.loc[pg["group"] == "ol", "game_id"], qq["player"])])
    role_candidate("OL-b pass-protection plus-minus", "ol", with_m("ol", m_ol_p))
    rr = pfr_rushing(seasons).groupby(["game_id", "team"])[["carries", "ybc"]].sum()
    ybc = (rr["ybc"] / rr["carries"].where(rr["carries"] > 0)).dropna()
    rid2 = ridge_multiplier(games, shares, ybc, sign=1.0)
    m_ol_r = np.array([rid2.get((gid, p), 1.0) for gid, p in zip(pg.loc[pg["group"] == "ol", "game_id"], qq["player"])])
    role_candidate("OL-c run-block plus-minus", "ol", with_m("ol", m_ol_r))
    role_candidate("OL-d market prior x pass protection", "ol", with_m("ol", np.clip(m_ol_k * m_ol_p, M_LO, M_HI)))

    # Front seven and DBs
    print("defense candidates", flush=True)
    ev = lambda num, exp: dfn.assign(num=num, exp=exp)[["player", "kickoff", "season", "num", "exp"]]  # noqa: E731
    for grp, tag in (("front7", "F7"), ("db", "DB")):
        role_candidate(f"{tag}-a market prior", grp, with_m(grp, contract_multiplier(q(grp), snaps_s)))
    role_candidate("F7-b pressures per snap", "front7",
                   with_m("front7", rolling_multiplier(ev(dfn["pressures"], dfn["defense_snaps"]), q("front7"), K["snaps"], 1.0, qual)))
    role_candidate("F7-c stops per snap", "front7",
                   with_m("front7", rolling_multiplier(ev(dfn["tackles"] - dfn["missed"], dfn["defense_snaps"]), q("front7"),
                                                       K["snaps"], 1.0, qual)))
    role_candidate("DB-b coverage yards allowed per snap", "db",
                   with_m("db", rolling_multiplier(ev(dfn["yards_allowed"], dfn["defense_snaps"]), q("db"), K["snaps"], -1.0, qual)))
    role_candidate("DB-c interceptions and passes defensed per snap", "db",
                   with_m("db", rolling_multiplier(ev(dfn["ints"] + dfn["pd"], dfn["defense_snaps"]), q("db"), K["snaps"], 1.0, qual)))

    # WR/TE roles and multipliers
    print("receiver candidates", flush=True)
    wr = ps[ps["position"].isin(["WR", "TE"])].copy()
    tt = ps.groupby(["game_id", "team"])[["targets"]].sum()
    ta = ps.assign(ay=ps["receiving_air_yards"].clip(lower=0)).groupby(["game_id", "team"])["ay"].sum()
    wr = wr.join(tt.rename(columns={"targets": "team_t"}), on=["game_id", "team"]).join(ta.rename("team_ay"), on=["game_id", "team"])
    wr["tshare"] = (wr["targets"] / wr["team_t"].where(wr["team_t"] > 0)).fillna(0.0)
    wr["ashare"] = (wr["receiving_air_yards"].clip(lower=0) / wr["team_ay"].where(wr["team_ay"] > 0)).fillna(0.0)
    xw = xfp.join(team_xfp.rename("team_xfp"), on=["game_id", "team"])
    xw["share"] = (xw["xfp"] / xw["team_xfp"].where(xw["team_xfp"] > 0)).fillna(0.0)
    for name, shares_df in (
            ("WR-a air-yards share", wr.assign(share=wr["ashare"])),
            ("WR-b WOPR", wr.assign(share=1.5 * wr["tshare"] + 0.7 * wr["ashare"])),
            ("WR-c expected-fantasy-points share", xw[xw["player"].isin(set(wr["player"]))])):
        rs = shares_df[["game_id", "player", "share"]].assign(group="skill")
        pg_r = player_games(games, last, inactives=True, role_shares=rs)
        role_candidate(name, "skill", _align(pg, pg_r))
    eff = ps[ps["position"].isin(["WR", "TE"])].assign(num=lambda d: d["receiving_epa"].fillna(0.0), exp=lambda d: d["targets"])
    role_candidate("WR-d target share x EPA per target", "skill",
                   with_m("skill", rolling_multiplier(eff[["player", "kickoff", "season", "num", "exp"]], q("skill"),
                                                      K["targets"], 1.0)))
    role_candidate("WR-e target share x market prior", "skill", with_m("skill", contract_multiplier(q("skill"), snaps_s)))

    # RB (new group)
    print("RB candidates", flush=True)
    rb_roles = {}
    rbx = xw[["game_id", "player", "share"]].assign(group="rb")
    rb_roles["RB-a expected-fantasy-points share"] = (rbx, None)
    tc = ps.groupby(["game_id", "team"])["carries"].sum()
    rbc = ps.join(tc.rename("team_c"), on=["game_id", "team"])
    rbc = rbc.assign(share=(rbc["carries"] / rbc["team_c"].where(rbc["team_c"] > 0)).fillna(0.0), group="rb")
    ng = ngs_rushing(seasons)
    kw = {}
    for r in games.itertuples(index=False):
        kw[(r.season, r.week, r.home)] = kw[(r.season, r.week, r.away)] = r.kickoff_utc
    ng["kickoff"] = [kw.get((s, w, t), pd.NaT) for s, w, t in zip(ng["season"], ng["week"], ng["team"])]
    ng = ng.dropna(subset=["kickoff"])
    rb_roles["RB-b carry share x RYOE"] = (rbc[["game_id", "player", "share", "group"]],
                                           ng.assign(num=ng["ryoe"], exp=ng["attempts"])[["player", "kickoff", "season", "num", "exp"]])
    tou = usage[usage["group"] == "rb"]
    rb_roles["RB-c touch share x market prior"] = (tou[["game_id", "player", "share", "group"]], "contract")
    for name, (rs, mult) in rb_roles.items():
        pg_r = player_games(games, last, inactives=True, role_shares=rs[["game_id", "player", "share", "group"]])
        pg_r["kickoff"] = pg_r["game_id"].map(kick)
        b = pg_r["b"].to_numpy().copy()
        sel = (pg_r["group"] == "rb").to_numpy()
        qr = pg_r[sel][["player", "kickoff"]].assign(season=pg_r.loc[sel, "season"].to_numpy(), group="rb")
        if isinstance(mult, pd.DataFrame):
            b[sel] *= rolling_multiplier(mult, qr, K["carries"], 1.0)
        elif mult == "contract":
            b[sel] *= contract_multiplier(qr, snaps_s)
        vals = team_game_diff(X.index, games, memory_group(pg_r, "rb", b))
        feats[name] = {"group": "rb", "col": "avail_mem_rb", "values": vals, "new": True}

    # QB features
    print("QB, kicker and team candidates", flush=True)
    st = starters.assign(kickoff=starters["game_id"].map(kick)).rename(columns={"exp_qb": "exp", "actual_qb": "played"})
    cp = ps[ps["attempts"] > 0].assign(num=lambda d: d["passing_cpoe"].fillna(0.0) * d["attempts"], exp=lambda d: d["attempts"])
    feats["QB-a CPOE"] = {"group": "qb", "col": "qb_cpoe", "new": True, "sign": 1,
                          "values": team_game_diff(X.index, games, player_value_term(st, cp[["player", "kickoff", "num", "exp"]],
                                                                                     K["dropbacks"], games))}
    pp = pfr_passing(seasons).assign(kickoff=lambda d: d["game_id"].map(kick))
    sk = pp.assign(num=pp["sacked"], exp=pp["pressured"])[["player", "kickoff", "num", "exp"]]
    feats["QB-b pressure-to-sack rate"] = {"group": "qb2", "col": "qb_sack", "new": True, "sign": -1,
                                           "values": team_game_diff(X.index, games, player_value_term(st, sk, K["attempts"], games))}
    # Kicker
    fp = fg_poe(seasons)
    fp["kickoff"] = fp["game_id"].map(kick)
    kicker_games = fp.groupby(["game_id", "team"])["player"].agg(lambda s: s.mode().iloc[0]).reset_index()
    kst = _kicker_starters(games, kicker_games, kick)
    feats["K-a field-goal points over expected"] = {
        "group": "k", "col": "kicker_poe", "new": True, "sign": 1,
        "values": team_game_diff(X.index, games, player_value_term(kst, fp.assign(num=fp["poe"], exp=1.0)[["player", "kickoff", "num", "exp"]],
                                                                   K["attempts"], games))}
    # Team features
    tv = team_rates(games, press, drop, seasons, kick)
    feats["T-a pass rush vs pass protection"] = {"group": "team_p", "col": "pressure_diff", "new": True, "sign": -1,
                                                 "values": team_game_diff(X.index, games, tv["pressure"])}
    feats["T-b explosive plays"] = {"group": "team_x", "col": "explosive_diff", "new": True, "sign": 1,
                                    "values": team_game_diff(X.index, games, tv["explosive"])}

    # Fit, choose per group in-sample, validate the choice.
    tune = X[X["season"].isin(FIT_SEASONS)]
    val = X[X["season"].isin(VALIDATION_SEASONS)]
    bb, _ = ols(tune, base_cols)
    rows = []
    for name, f in feats.items():
        Xc = X.copy()
        Xc[f["col"]] = f["values"]
        cols = list(base_cols) if not f["new"] else base_cols + [f["col"]]
        t_ = Xc.loc[tune.index]
        beta, se = ols(t_, cols)
        i = cols.index(f["col"])
        mae = float(np.mean(np.abs(t_["actual_margin"] - t_[cols + ["home"]].to_numpy(float) @ beta)))
        rows.append({"name": name, "group": f["group"], "col": f["col"], "new": f["new"], "sign": f.get("sign", -1),
                     "cols": cols, "beta": beta, "coef": beta[i], "t": beta[i] / se[i], "mae": mae, "X": Xc})
    base_mae = float(np.mean(np.abs(tune["actual_margin"] - tune[base_cols + ["home"]].to_numpy(float) @ bb)))
    chosen = {}
    for r in rows:
        if r["group"] not in chosen or r["mae"] < chosen[r["group"]]["mae"]:
            chosen[r["group"]] = r
    adj = holm({g: p_two_sided(r["t"]) for g, r in chosen.items()})
    base_val = predict(val, base_cols, bb, REF, dist, sigma)
    results = {}
    for r in rows:
        v = r["X"].loc[val.index]
        results[r["name"]] = paired(base_val, predict(v, r["cols"], r["beta"], r["name"], dist, sigma), REF)
        for lab, ss in (("2025 (seen)", [2025]), ("2026 (retro)", [2026])):
            fr = X[X["season"].isin(ss)]
            results[(r["name"], lab)] = paired(predict(fr, base_cols, bb, REF, dist, sigma),
                                               predict(r["X"].loc[fr.index], r["cols"], r["beta"], r["name"], dist, sigma), REF)
    kept = []
    for g, r in chosen.items():
        rv = results[r["name"]]
        ok = rv["d_margin_mae"] <= 0 and rv["d_log_loss"] <= 0
        if r["new"]:
            ok = ok and np.sign(r["t"]) == r["sign"] and abs(r["t"]) >= MIN_T
        r["kept"] = bool(ok)
        if ok:
            kept.append(r["name"])

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    L = ["# MS-066: player value for every position", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in `ratings/design_ms066.py` "
         "(4181a49, merged before any candidate was computed). Model estimates, not betting advice._", "",
         "## Result", "",
         f"**Kept: {', '.join(kept) if kept else 'none'}.** Per group, the candidate with the lowest 2018–22 in-sample margin "
         "MAE was chosen before any validation; it is kept only if on 2023–24, paired against ratings-v1.2 refitted on 2018–22, "
         f"Δ margin MAE ≤ 0 and Δ log loss ≤ 0 (new features also need the expected sign with |t| ≥ {MIN_T:g}).", "",
         "| Group | Chosen candidate | Coef | t | Holm p | Δ margin MAE 2023–24 | Δ log loss | Kept |", "|---|---|---|---|---|---|---|---|"]
    for g, r in chosen.items():
        rv = results[r["name"]]
        L.append(f"| {g} | {r['name']} | {r['coef']:+.2f} | {r['t']:+.1f} | {adj[g]:.3f} | {fmt(rv, 'margin_mae', 3)} | "
                 f"{fmt(rv, 'log_loss', 4)} | {'**yes**' if r['kept'] else 'no'} |")
    L += ["", f"## Every candidate (in-sample 2018–22; base MAE {base_mae:.4f})", "",
          "| Group | Candidate | In-sample MAE | Coef | t | 2023–24 Δ MAE | 2025 Δ MAE (seen) | 2026 Δ MAE (retro) |",
          "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["group"], r["mae"])):
        L.append(f"| {r['group']} | {r['name']}{' ←' if chosen[r['group']] is r else ''} | {r['mae']:.4f} | {r['coef']:+.2f} | "
                 f"{r['t']:+.1f} | {fmt(results[r['name']], 'margin_mae', 3)} | "
                 f"{fmt(results[(r['name'], '2025 (seen)')], 'margin_mae', 3)} | {fmt(results[(r['name'], '2026 (retro)')], 'margin_mae', 3)} |")
    L += ["", "The 2023–24 values of candidates not chosen are reported after the choice was fixed; they are not part of any rule.", "",
          "## Deviations recorded before computation", "",
          "- K-a: nflfastR publishes no make probability; a logistic make-by-distance model fitted on earlier seasons is used.",
          "- Standardization by the previous season: a source's first season (PFR 2018) has multipliers of 1.",
          "- The ridge plus-minus standardizes within its own window.", "",
          "## External checks of the OL and front-seven measures", "",
          "In `reports/ms066-external-checks.md` (`research_only/ms066_external.py`; research-only data, never in the "
          "product): each free OL measure against a play-level pass-protection plus-minus from on-field lineups.", ""]
    args.out.write_text("\n".join(L))
    print("\n".join(L[:20]))


def _align(pg: pd.DataFrame, pg_r: pd.DataFrame) -> np.ndarray:
    """b from another player_games run, aligned to pg's rows by (game_id, team, player); 0 when absent."""
    m = pg_r.set_index(["game_id", "team", "player"])["b"]
    return np.array([m.get(k, 0.0) for k in zip(pg["game_id"], pg["team"], pg["player"])])


def _kicker_starters(games, kicker_games, kick) -> pd.DataFrame:
    """game_id, team, kickoff, exp (the team's most recent kicker before the game), played (this game's)."""
    played = kicker_games.set_index(["game_id", "team"])["player"].to_dict()
    sides = pd.concat([games[["game_id", "home"]].rename(columns={"home": "team"}),
                       games[["game_id", "away"]].rename(columns={"away": "team"})])
    sides["kickoff"] = sides["game_id"].map(kick)
    last, rows = {}, []
    for r in sides.sort_values("kickoff").itertuples(index=False):
        rows.append({"game_id": r.game_id, "team": r.team, "kickoff": r.kickoff, "exp": last.get(r.team),
                     "played": played.get((r.game_id, r.team))})
        if played.get((r.game_id, r.team)):
            last[r.team] = played[(r.game_id, r.team)]
    return pd.DataFrame(rows)


def dropbacks(seasons: list[int]) -> pd.Series:
    from ..pbp import load_season
    import polars as pl

    out = []
    for s in seasons:
        d = load_season(s).filter(pl.col("qb_dropback") == 1).group_by("game_id", "posteam").len().to_pandas()
        out.append(d)
    d = pd.concat(out)
    from ..schedules import FRANCHISE
    d["team"] = d["posteam"].map(lambda t: FRANCHISE.get(t, t))
    return d.groupby(["game_id", "team"])["len"].sum().astype(float)


def pass_defensed(seasons: list[int]) -> pd.DataFrame:
    from ..pbp import load_season
    import polars as pl

    out = []
    for s in seasons:
        d = load_season(s).filter(pl.col("pass_defense_1_player_id").is_not_null()) \
            .group_by("game_id", "pass_defense_1_player_id").len().to_pandas()
        out.append(d)
    d = pd.concat(out)
    return pd.DataFrame({"game_id": d["game_id"], "player": d["pass_defense_1_player_id"], "pd": d["len"].astype(float)})


def team_rates(games, press, drop, seasons, kick) -> dict:
    """(game_id, team) -> T-a and T-b team features before each game (exponentially weighted, earlier games)."""
    from ..pbp import load_season
    import polars as pl
    from ..schedules import FRANCHISE

    pr = (press["pressured"] / drop.reindex(press.index)).dropna()
    ex = []
    for s in seasons:
        d = load_season(s).filter((pl.col("pass") == 1) | (pl.col("rush") == 1)).group_by("game_id", "posteam").agg(
            (pl.col("yards_gained") >= 20).mean().alias("x")).to_pandas()
        ex.append(d)
    ex = pd.concat(ex)
    ex["team"] = ex["posteam"].map(lambda t: FRANCHISE.get(t, t))
    expl = ex.set_index(["game_id", "team"])["x"]
    sides = pd.concat([games[["game_id", "home", "away"]].rename(columns={"home": "team", "away": "opp"}),
                       games[["game_id", "away", "home"]].rename(columns={"away": "team", "home": "opp"})])
    sides["kickoff"] = sides["game_id"].map(kick)
    off_p = ew_team(sides.assign(v=[pr.get((g, t), np.nan) for g, t in zip(sides["game_id"], sides["team"])]), TEAM_HALF_LIFE)
    def_p = ew_team(sides.assign(v=[pr.get((g, o), np.nan) for g, o in zip(sides["game_id"], sides["opp"])]), TEAM_HALF_LIFE)
    off_x = ew_team(sides.assign(v=[expl.get((g, t), np.nan) for g, t in zip(sides["game_id"], sides["team"])]), TEAM_HALF_LIFE)
    def_x = ew_team(sides.assign(v=[expl.get((g, o), np.nan) for g, o in zip(sides["game_id"], sides["opp"])]), TEAM_HALF_LIFE)
    pressure, explosive = {}, {}
    for g, t, o in zip(sides["game_id"], sides["team"], sides["opp"]):
        a, b = off_p.get((g, t), np.nan), def_p.get((g, o), np.nan)
        pressure[(g, t)] = 0.0 if np.isnan(a) or np.isnan(b) else (a + b) / 2  # pressure this offense should face
        c, d = off_x.get((g, t), np.nan), def_x.get((g, o), np.nan)
        explosive[(g, t)] = 0.0 if np.isnan(c) or np.isnan(d) else (c + d) / 2
    return {"pressure": pressure, "explosive": explosive}


if __name__ == "__main__":
    main()
