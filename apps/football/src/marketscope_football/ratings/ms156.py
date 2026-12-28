"""MS-156 runner (design_ms156.py): player values relative to the team.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms156

Reads MS-106's local run (fixtures/model/local/ms106/) and the Big Data Bowl charted rates (MS-113's loaders,
ADR-129: local files, noncommercial). Writes fixtures/model/local/ms156/{season_values,units}.parquet and
reports/ms156-team-relative.md. Nothing is fitted beyond the team components themselves.
"""

from __future__ import annotations

import pickle
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106 as m6
from .design_ms106 import MIN_RANK_PLAYS, POINTS_PER_WIN
from .design_ms156 import (APPLY_GROUPS, BOOTSTRAP, EXCESS_LIMIT, MIN_BLOCK_SNAPS, MIN_PLAYS, NAMED, NAMED_LINES, SEED,
                           SHUFFLES)

CACHE = m6.CACHE.parent / "ms156"
REPORT = Path(__file__).resolve().parents[3] / "reports" / "ms156-team-relative.md"
GROUPS = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")


def _pkl(name: str):
    with open(m6.CACHE / f"{name}.pkl", "rb") as fh:
        return pickle.load(fh)


def with_team(sv: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """Season values with each player's main team (most snaps) that season."""
    main = (pg[pg["snaps"] > 0].groupby(["player", "season", "team"])["snaps"].sum().reset_index()
            .sort_values("snaps").drop_duplicates(["player", "season"], keep="last")
            .set_index(["player", "season"])["team"])
    x = sv.copy()
    x["team"] = main.reindex(pd.MultiIndex.from_arrays([x["player"], x["season"]])).to_numpy()
    return x


def r2_team(v: np.ndarray, team: np.ndarray) -> float:
    d = pd.DataFrame({"v": v, "t": team})
    m = d.groupby("t")["v"].transform("mean")
    tot = ((d["v"] - d["v"].mean()) ** 2).sum()
    return float(1 - ((d["v"] - m) ** 2).sum() / tot) if tot > 0 else np.nan


def team_share(x: pd.DataFrame, col: str, rng: np.random.Generator) -> tuple[float, float]:
    """(team-season share of the regulars' spread, its mean when teams are shuffled within season)."""
    ts = (x["team"] + "_" + x["season"].astype(str)).to_numpy()
    obs = r2_team(x[col].to_numpy(), ts)
    null = []
    for _ in range(SHUFFLES):
        sh = x.assign(ts=ts).groupby("season")["ts"].transform(lambda t: rng.permutation(t.to_numpy())).to_numpy()
        null.append(r2_team(x[col].to_numpy(), sh))
    return obs, float(np.mean(null))


def components(reg: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """F's team component c_t per (group, season, team) from one group-season's regulars."""
    w = reg["plays"].to_numpy(float)
    v = reg["per_play"].to_numpy(float)
    m = float(np.average(v, weights=w))
    t = reg.assign(wv=v * w).groupby("team").agg(wv=("wv", "sum"), w=("plays", "sum"), n=("per_play", "size"))
    t["m_t"] = t["wv"] / t["w"]
    within = reg["per_play"] - reg["team"].map(t["m_t"])
    sigma2 = float((within ** 2).sum() / max(len(reg) - len(t), 1))
    obs = float(t["m_t"].var(ddof=1))
    null = []
    for _ in range(SHUFFLES):
        sh = reg.assign(team=rng.permutation(reg["team"].to_numpy()), wv=v * w)
        s = sh.groupby("team").agg(wv=("wv", "sum"), w=("plays", "sum"))
        null.append(float((s["wv"] / s["w"]).var(ddof=1)))
    tau2 = max(obs - float(np.mean(null)), 0.0)
    t["lam"] = tau2 / (tau2 + sigma2 / t["n"]) if tau2 > 0 else 0.0
    t["c"] = t["lam"] * (t["m_t"] - m)
    return t[["m_t", "n", "lam", "c"]].assign(m=m, tau2=tau2, sigma2=sigma2).reset_index()


def mover_pairs(x: pd.DataFrame, col: str) -> pd.DataFrame:
    reg = x[x["plays"] >= MIN_PLAYS][["player", "season", "group", "team", col]]
    nxt = reg.assign(season=reg["season"] - 1)
    j = reg.merge(nxt, on=["player", "season", "group"], suffixes=("", "_next"))
    return j[j["team"] != j["team_next"]]


def corr(a, b) -> float:
    return float(np.corrcoef(a, b)[0, 1]) if len(a) > 10 else np.nan


def movers_corr(x: pd.DataFrame, col: str) -> float:
    m = mover_pairs(x.assign(per_play=x[col]), "per_play")
    return corr(m["per_play"], m["per_play_next"])


def t1(x: pd.DataFrame, comp: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Movers: next value at the new team on (own part, old team part), per group and pooled, player bootstrap."""
    key = comp.set_index(["group", "season", "team"])
    mv = mover_pairs(x, "per_play")
    mv = mv[mv["group"].isin(APPLY_GROUPS)].copy()
    idx = pd.MultiIndex.from_arrays([mv["group"], mv["season"], mv["team"]])
    mv["team_part"] = key["m_t"].reindex(idx).to_numpy() - key["m"].reindex(idx).to_numpy()
    mv["own_part"] = mv["per_play"] - key["m_t"].reindex(idx).to_numpy()
    mv = mv.dropna(subset=["team_part", "own_part"])

    def fit(d: pd.DataFrame) -> np.ndarray:
        A = np.column_stack([np.ones(len(d)), d["own_part"], d["team_part"]])
        return np.linalg.lstsq(A, d["per_play_next"].to_numpy(float), rcond=None)[0][1:]

    rows = []
    for name, d in [*((g, mv[mv["group"] == g]) for g in APPLY_GROUPS), ("pooled", mv)]:
        if len(d) < 20:
            continue
        b = fit(d)
        players = d["player"].unique()
        draws = []
        for _ in range(BOOTSTRAP):
            counts = pd.Series(rng.choice(players, len(players))).value_counts()
            dd = d.loc[d.index.repeat(d["player"].map(counts).fillna(0).astype(int))]
            if len(dd) > 10:
                draws.append(fit(dd))
        lo, hi = np.percentile(np.array(draws), [2.5, 97.5], axis=0)
        rows.append({"group": name, "movers": len(d), "own part": b[0], "own lo": lo[0], "own hi": hi[0],
                     "old team part": b[1], "team lo": lo[1], "team hi": hi[1]})
    return pd.DataFrame(rows)


def charted_rates() -> pd.Series:
    """MS-113's charted pass-protection rate per (player, season): 2021 (PFF) and 2023-25 (NGS rookies)."""
    from . import ms113_charted as ch
    from .player_data import bdb_2021_blocking, bdb_2027_player_play
    from .player_value import player_positions

    plays = _pkl("plays")
    db = plays[plays["kind"] == "db"][["game_id", "play_id"]]
    rates = ch.split_rates(ch.blocking_labels(bdb_2021_blocking(), bdb_2027_player_play(), db, player_positions()))
    r = rates[(rates["group"] == "OL") & (rates["n"] >= MIN_BLOCK_SNAPS)]
    return r.set_index(["player", "edition"])["rate"]


def spearman(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a, b], axis=1).dropna()
    return float(j.iloc[:, 0].rank().corr(j.iloc[:, 1].rank())) if len(j) > 5 else np.nan


def main() -> None:
    from .ms113 import panel, percentile
    from .player_value import player_positions
    from .qb import player_names

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    rng = np.random.default_rng(SEED)
    sv = pd.read_parquet(m6.CACHE / "season_values.parquet")
    x = with_team(sv, _pkl("player_games")).dropna(subset=["team"])

    comp = []
    for (g, s), d in x[x["group"].isin(APPLY_GROUPS) & (x["plays"] >= MIN_PLAYS)].groupby(["group", "season"]):
        comp.append(components(d, rng).assign(group=g, season=s))
    comp = pd.concat(comp, ignore_index=True)
    key = comp.set_index(["group", "season", "team"])["c"]
    c = key.reindex(pd.MultiIndex.from_arrays([x["group"], x["season"], x["team"]])).fillna(0.0).to_numpy()
    f = x.assign(per_play_ms106=x["per_play"], war_ms106=x["war"], team_component=c)
    f["per_play"] = f["per_play_ms106"] - f["team_component"]
    f["war"] = f["war_ms106"] - f["team_component"] * f["plays"] / POINTS_PER_WIN
    plays_t = f.groupby(["group", "season", "team"])["plays"].sum()
    units = comp.assign(plays=plays_t.reindex(pd.MultiIndex.from_arrays([comp["group"], comp["season"],
                                                                          comp["team"]])).to_numpy())
    units["unit_points"] = units["c"] * units["plays"]

    # T1, U1, U2, U3 and the reported checks.
    diag = t1(x, comp, rng)
    mv_old = mover_pairs(f.assign(per_play=f["per_play_ms106"]), "per_play")
    mv_new = mover_pairs(f, "per_play")
    mv_old, mv_new = mv_old[mv_old["group"].isin(APPLY_GROUPS)], mv_new[mv_new["group"].isin(APPLY_GROUPS)]
    u1_old, u1_new = corr(mv_old["per_play"], mv_old["per_play_next"]), corr(mv_new["per_play"], mv_new["per_play_next"])
    rates = charted_rates()
    ol = f[f["group"] == "OL"].set_index(["player", "season"])
    u2_new, u2_old = spearman(ol["per_play"], -rates), spearman(ol["per_play_ms106"], -rates)
    u2_n = len(pd.concat([ol["per_play"], rates], axis=1).dropna())
    share = []
    for g in GROUPS:
        reg = f[(f["group"] == g) & (f["plays"] >= MIN_PLAYS)]
        o_old, n_old = team_share(reg, "per_play_ms106", rng)
        o_new, n_new = team_share(reg, "per_play", rng) if g in APPLY_GROUPS else (o_old, n_old)
        share.append({"group": g, "MS-106": o_old, "F": o_new, "by chance": n_new, "F excess": o_new - n_new,
                      "movers MS-106": movers_corr(f[f["group"] == g], "per_play_ms106"),
                      "movers F": movers_corr(f[f["group"] == g], "per_play")})
    share = pd.DataFrame(share)
    u3 = bool((share[share["group"].isin(APPLY_GROUPS)]["F excess"] <= EXCESS_LIMIT).all())
    rules = {"U1": u1_new >= u1_old, "U2": u2_new >= u2_old, "U3": u3}

    pos = player_positions()
    pan = panel(pos)
    idx = pd.MultiIndex.from_arrays([pan["player"], pan["season"]])
    p_new = percentile(f)
    p_old = percentile(f.assign(war=f["war_ms106"]))
    pair = pd.DataFrame({"new": p_new.reindex(idx).to_numpy(), "old": p_old.reindex(idx).to_numpy(),
                         "group": pan["group"].to_numpy()}).dropna()

    CACHE.mkdir(parents=True, exist_ok=True)
    f.to_parquet(CACHE / "season_values.parquet")
    units.to_parquet(CACHE / "units.parquet")
    write_report(code, rules, diag, share, (u1_new, u1_old, len(mv_new)), (u2_new, u2_old, u2_n), pair, f, units,
                 player_names())
    print("rules:", rules, flush=True)


def _t(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def write_report(code, rules, diag, share, u1, u2, pair, f, units, names) -> None:
    ships = all(rules.values())
    d = diag.copy()
    d["own part"] = [f"{v:+.2f} ({lo:+.2f} to {hi:+.2f})" for v, lo, hi in zip(diag["own part"], diag["own lo"],
                                                                             diag["own hi"])]
    d["old team part"] = [f"{v:+.2f} ({lo:+.2f} to {hi:+.2f})" for v, lo, hi in zip(diag["old team part"],
                                                                                  diag["team lo"], diag["team hi"])]
    d = d[["group", "movers", "own part", "old team part"]]
    s = share.copy()
    for c in ("MS-106", "F", "by chance"):
        s[c] = s[c].map(lambda v: f"{v:.2f}")
    s["F excess"] = s["F excess"].map(lambda v: f"{v:+.2f}")
    for c in ("movers MS-106", "movers F"):
        s[c] = s[c].map(lambda v: "–" if pd.isna(v) else f"{v:+.2f}")
    by = pair.groupby("group")[["new", "old"]].mean().round(3).reset_index()
    named = []
    inv = {v: k for k, v in names.items()}
    last = int(f["season"].max())
    for nm in NAMED:
        p = inv.get(nm)
        r = f[(f["player"] == p) & (f["season"] == last)]
        if r.empty:
            continue
        r = r.iloc[0]
        grp = f[(f["season"] == last) & (f["group"] == r["group"]) & (f["plays"] >= MIN_RANK_PLAYS)]
        rank = lambda col: int((grp[col] > r[col]).sum() + 1)  # noqa: E731
        named.append({"player": nm, "group": r["group"], "team": r["team"], f"{last} WAR MS-106": f"{r['war_ms106']:+.2f}",
                      "WAR F": f"{r['war']:+.2f}", "rank MS-106": rank("war_ms106"), "rank F": rank("war"),
                      "team component per 100 plays": f"{100 * r['team_component']:+.3f}"})
    lines = units[(units["group"] == "OL") & (units["season"] == last)].sort_values("unit_points", ascending=False)
    lines = lines.assign(rank=range(1, len(lines) + 1))
    show = lines[lines["team"].isin(NAMED_LINES) | (lines["rank"] <= 5)]
    out = ["# MS-156: player values relative to the team\n",
           f"_Pre-registered in `ratings/design_ms156.py` (14ac50b) before any MS-156 quantity was computed. Code {code}. "
           "MS-106 season values 2016–25 (the site's); OL charted rates from NFL Big Data Bowl data via Kaggle "
           "(non-commercial, ADR-129). Model estimates._\n",
           "## Decision\n",
           f"- **U1, movers' year to year (rule F ≥ MS-106):** {u1[0]:+.3f} against {u1[1]:+.3f} ({u1[2]} mover "
           f"pairs, OL/DL/LB/DB pooled). {'Passes' if rules['U1'] else 'Fails'}.",
           f"- **U2, OL against charted pass protection (rule F ≥ MS-106):** Spearman {u2[0]:+.3f} against "
           f"{u2[1]:+.3f} ({u2[2]} lineman-seasons, 2021 and 2023–25). {'Passes' if rules['U2'] else 'Fails'}.",
           f"- **U3, team share at most {EXCESS_LIMIT:.2f} above chance after F:** {'passes' if rules['U3'] else 'fails'}"
           " (table below).",
           f"- **Outcome:** {'the site switches to F for OL, DL, LB and DB' if ships else 'the site keeps MS-106; F is a published result'}.\n",
           "## T1: does the shared part travel with movers?\n",
           "Next season's value at the new team on the player's own part (his value minus his old team-season's mean "
           "of the group's regulars) and his old team's part (that mean minus the league's). Player bootstrap.\n",
           _t(d), "",
           "## Team share and movers, by group\n", _t(s), "",
           "## Reported: the All-Pro + Pro Bowl panel (mean percentile by WAR)\n",
           f"F {pair['new'].mean():.3f} against MS-106 {pair['old'].mean():.3f} ({len(pair)} player-seasons). Pro "
           "Bowl voting leans toward good teams, so this isn't a rule.\n", _t(by), "",
           f"## Named players, {last}\n", _t(pd.DataFrame(named)) if named else "_none_", "",
           f"## {last} line units (points over the season)\n",
           _t(pd.DataFrame({"rank": show["rank"], "team": show["team"],
                            "line unit": show["unit_points"].map(lambda v: f"{v:+.1f}"),
                            "shrink λ": show["lam"].map(lambda v: f"{v:.2f}")})), ""]
    REPORT.write_text("\n".join(out) + "\n")
    print(f"wrote {REPORT}", flush=True)


if __name__ == "__main__":
    main()
