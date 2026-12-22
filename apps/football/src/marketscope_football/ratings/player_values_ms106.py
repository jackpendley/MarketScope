"""MS-106 player values for the site (design_ms106.py section D, ADR-127): rows for nfl_player_values.

- season, 2016-25: what each player did, MS-106's one-season lineup values (season_values_ms106.json, built once
  from the run's local tables; CC-BY-SA 4.0). Points above replacement, WAR and components.
- season, current season: to date, the box-score model alone (no lineups until after the season), recomputed
  daily from the frozen inputs in player_values_ms106.json.
- current, current season: forecast quality per play (the 2023-25 window value updated by this season's box
  scores) above replacement, times expected plays next game (recent games, half-life from the run).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.player_values_ms106 build   # once, after ms106
"""

from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106_data as md
from .design_ms106 import GROUPS, MIN_RANK_PLAYS, POINTS_PER_WIN, RECENT_TEAM_GAMES, ROLE_FEATURES, ROOKIE_PLAYS
from .ms106 import CACHE, box_values, penalty_rates

HERE = Path(__file__).resolve().parent
SEASON_FILE = HERE / "season_values_ms106.json"
FROZEN_FILE = HERE / "player_values_ms106.json"
MIN_FILE_PLAYS = 100
COMPONENTS = ("PR:off", "PR:def", "PE:off", "PE:tgt", "PE:def", "RU:off", "RU:car", "RU:def", "PEN")
NOTICE = ("Player values derived from nflverse participation (2016-22 NGS-sourced; 2023-25 FTN Data via nflverse, "
          "CC-BY-SA 4.0) and nflverse/PFR/NGS player statistics. Published under CC-BY-SA 4.0 "
          "(https://creativecommons.org/licenses/by-sa/4.0/). MarketScope MS-106. Model estimates.")


def _r(x: float, nd: int = 5) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def _load_cache(name: str):
    return pickle.loads((CACHE / f"{name}.pkl").read_bytes())


# ---------- build (once) ----------

def build() -> tuple[int, int]:
    """Both committed files from the MS-106 run's local tables (fixtures/model/local/ms106/)."""
    run = json.loads((CACHE / "run.json").read_text())
    pg, rel, role, spm, sv, wv = (_load_cache(n) for n in ("player_games", "reliability", "role", "spm",
                                                            "season_values", "window_values"))
    rep_s, rep_f = run["replacement_season"], run["replacement_forecast"]
    team = pg[pg["snaps"] > 0].groupby(["player", "season", "team"])["snaps"].sum().reset_index() \
        .sort_values("snaps").drop_duplicates(["player", "season"], keep="last").set_index(["player", "season"])["team"]
    rows = []
    for s, v in sv.items():
        for p, r in v[v["plays"] >= MIN_FILE_PLAYS].iterrows():
            above = r["per_play"] - rep_s.get(r["group"], 0.0)
            pts = above * r["plays"]
            games = int(r["games"]) if np.isfinite(r["games"]) else 0
            comps = {c: _r(r[c] * r["plays"], 2) for c in COMPONENTS if c in r and np.isfinite(r[c]) and r[c] != 0}
            rows.append({"player": p, "season": int(s), "group": r["group"], "team": team.get((p, s)),
                         "plays": int(r["plays"]), "games": games, "ppg": _r(pts / games if games else 0.0, 4),
                         "war": _r(pts / POINTS_PER_WIN, 4), "quality": _r(above, 6), "components": comps})
    rows.sort(key=lambda r: (r["season"], r["group"], r["player"]))
    SEASON_FILE.write_text(json.dumps({"license": "CC-BY-SA-4.0", "notice": NOTICE,
                                       "source": "reports/ms106-player-value.md", "code": run["code"],
                                       "replacement": rep_s, "rows": rows}, separators=(",", ":")) + "\n")
    cur = max(spm)
    hist = pg[pg["season"].between(2016, 2025)]
    share = {}
    for g in GROUPS:
        h = hist[hist["group"] == g]
        tot = h["snaps"].sum()
        share[g] = {c: float(h[c].sum() / tot) for c in ("pass_snaps", "run_snaps", "targets", "carries")}
    r26 = role.xs(cur, level="season")
    w = wv[cur - 1]
    frozen = {
        "license": "CC-BY-SA-4.0", "notice": NOTICE, "design": "ratings/design_ms106.py", "code": run["code"],
        "season": int(cur), "kappa": run["kappa"][str(cur)], "half_life": run["half_life"],
        "replacement_season": rep_s, "replacement_current": rep_f, "exposure_share": share,
        "reliability": [[g, n, m, k] for (g, n), (m, k) in sorted(rel.items())],
        "spm": {"|".join(cls): {"cols": cols, "mu": [_r(x, 8) for x in mu.reindex(cols)],
                                "sd": [_r(x, 8) for x in sd.reindex(cols)], "coef": [float(x) for x in coef]}
                for cls, (cols, mu, sd, coef) in spm[cur].items()},
        "role": {p: [_r(x, 6) for x in r] for p, r in r26[list(ROLE_FEATURES)].iterrows()},
        "window": {p: [_r(r["per_play"], 6), int(r["plays"])] for p, r in w.iterrows() if np.isfinite(r["per_play"])},
    }
    FROZEN_FILE.write_text(json.dumps(frozen, separators=(",", ":"), sort_keys=True) + "\n")
    return len(rows), len(frozen["window"])


# ---------- frozen inputs ----------

def load(path: Path = FROZEN_FILE) -> dict:
    doc = json.loads(path.read_text())
    doc["rel"] = {(g, n): (m, k) for g, n, m, k in doc["reliability"]}
    doc["models"] = {tuple(k.split("|")): (v["cols"], pd.Series(v["mu"], index=v["cols"], dtype=float),
                                           pd.Series(v["sd"], index=v["cols"], dtype=float), np.array(v["coef"]))
                     for k, v in doc["spm"].items()}
    doc["role_df"] = pd.DataFrame.from_dict(doc["role"], orient="index", columns=list(ROLE_FEATURES), dtype=float)
    return doc


def season_file_rows(names: dict, path: Path = SEASON_FILE) -> pd.DataFrame:
    df = pd.DataFrame(json.loads(path.read_text())["rows"])
    df["name"] = df["player"].map(names).fillna(df["player"])
    return _rank_season(df)


def _rank_season(df: pd.DataFrame) -> pd.DataFrame:
    ok = df["plays"] >= MIN_RANK_PLAYS
    df["rank"] = df[ok].groupby(["season", "group"])["war"].rank(ascending=False, method="min").reindex(df.index)
    return df


# ---------- live (daily) ----------

def live_values(pg: pd.DataFrame, doc: dict) -> pd.DataFrame:
    """Per player with current-season games in `pg` (player-game frame through the latest final game, with
    add_derived's columns): season value to date and current value. The same arithmetic as the runner's current
    view (ms106.main)."""
    rel, models, role = doc["rel"], doc["models"], doc["role_df"]
    kept = md.kept_features(rel)
    num = [c for c in pg.columns if pg[c].dtype.kind in "fi" and c not in ("season", "week")]
    tot = pg.groupby("player")[num].sum()
    tot["group"] = pg.groupby("player")["group"].first()
    feat = md.shrunk_features(tot, rel)
    role_now = role.reindex(tot.index)
    bv = box_values(models, tot, feat, role_now, kept, penalty_rates(tot, rel))
    # Prior: the 2023-25 window value, else the role-and-market prediction at typical exposures.
    win = pd.DataFrame.from_dict(doc["window"], orient="index", columns=["per_play", "plays"])
    prior = win["per_play"].reindex(tot.index)
    n_w = win["plays"].reindex(tot.index).astype(float)
    miss = prior.index[prior.isna()]
    if len(miss):
        pseudo = pd.DataFrame(index=miss)
        pseudo["group"] = tot.loc[miss, "group"]
        pseudo["snaps"] = 1000.0
        for c in ("pass_snaps", "run_snaps", "targets", "carries"):
            pseudo[c] = [doc["exposure_share"][g][c] * 1000.0 for g in pseudo["group"]]
        pen_m = {g: m for (g, n), (m, _) in rel.items() if n == "penalty_epa"}
        pseudo["pen_epa"] = [pen_m.get(g, 0.0) * 1000.0 for g in pseudo["group"]]
        ro = box_values(models, pseudo, feat.reindex(miss), role.reindex(miss), kept, penalty_rates(pseudo, rel),
                        only_role=True)
        prior.loc[miss] = ro["per_play"]
        n_w.loc[miss] = ROOKIE_PLAYS
    kap = tot["group"].map(doc["kappa"])
    n_c = tot["snaps"]
    q = (kap * n_w * prior + n_c * bv["per_play"].fillna(0)) / (kap * n_w + n_c)
    lam = 0.5 ** (1.0 / doc["half_life"])
    played = pg[pg["snaps"] > 0].sort_values("kickoff")
    exp_next = {}
    for p, grp in played.groupby("player"):
        num_e = den_e = 0.0
        for x in grp["snaps"]:
            num_e, den_e = lam * num_e + x, lam * den_e + 1
        exp_next[p] = num_e / den_e
    latest = played.drop_duplicates("player", keep="last").set_index("player")["team"]
    team_recent = {t: set(sorted(g["game_id"].unique())[-RECENT_TEAM_GAMES:]) for t, g in pg.groupby("team")}
    games_of = played.groupby("player")["game_id"].apply(set)
    out = pd.DataFrame({"group": tot["group"], "team": latest, "plays": n_c, "q": q,
                        "expected_plays": pd.Series(exp_next), "per_play": bv["per_play"]})
    out["games"] = played.groupby("player")["game_id"].nunique()
    out["games"] = out["games"].fillna(0).astype(int)
    out["recent"] = [bool(games_of.get(p, set()) & team_recent.get(t, set())) if isinstance(t, str) else False
                     for p, t in zip(out.index, out["team"])]
    rs, rc = doc["replacement_season"], doc["replacement_current"]
    out["season_quality"] = out["per_play"] - out["group"].map(rs)
    out["war"] = out["season_quality"] * out["plays"] / POINTS_PER_WIN
    out["season_ppg"] = out["war"] * POINTS_PER_WIN / out["games"].where(out["games"] > 0)
    out["current_quality"] = out["q"] - out["group"].map(rc)
    out["current_value"] = out["current_quality"] * out["expected_plays"]
    for c in ("PR:off", "PR:def", "PE:off", "PE:tgt", "PE:def", "RU:off", "RU:car", "RU:def", "PEN"):
        if c in bv:
            out[c] = bv[c] * out["plays"]
    elig = out["plays"] >= MIN_RANK_PLAYS
    out["season_rank"] = out[elig].groupby("group")["war"].rank(ascending=False, method="min")
    out["current_rank"] = out[out["recent"]].groupby("group")["current_value"].rank(ascending=False, method="min")
    return out[out["group"].isin(GROUPS)]


def live_rows(now, games: pd.DataFrame, pos: dict, names: dict, refresh: bool | set[int] = False
              ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(season rows, current rows) for the frozen file's season as of `now`."""
    doc = load()
    s = doc["season"]
    pg = md.add_derived(md.player_games([s - 1, s], games, refresh), pos)
    pg = pg[pg["group"].isin(GROUPS) & (pg["season"] == s) & (pg["kickoff"] < pd.Timestamp(now))]
    if pg.empty:
        return pd.DataFrame(), pd.DataFrame()
    v = live_values(pg, doc)
    v["name"] = [names.get(p, p) for p in v.index]
    comps = [c for c in COMPONENTS if c in v]
    v["components"] = [{c: round(float(r[c]), 2) for c in comps if np.isfinite(r[c]) and abs(r[c]) >= 0.005}
                       for _, r in v.iterrows()]
    base = v.reset_index().rename(columns={"index": "player"})
    base["season"] = s
    season = base.assign(ppg=base["season_ppg"].fillna(0.0), quality=base["season_quality"], rank=base["season_rank"],
                         expected_plays=np.nan)
    current = base.assign(ppg=base["current_value"].fillna(0.0), quality=base["current_quality"],
                          rank=base["current_rank"], war=np.nan, components=None)
    return season, current


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        print(f"{build()} (season rows, window players)")
