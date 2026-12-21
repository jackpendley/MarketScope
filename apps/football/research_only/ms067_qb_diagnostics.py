"""MS-067 QB diagnostics (research only, exploratory; never imported by the product).

Jack's question: the best QB is worth only ~1.3 WAR and Tagovailoa ranks among the 2025 leaders. Is that the
football or the method? Six checks, none of which changes MS-067's registered result:

1. Window: the reported "2025" value is the three-season window 2023-25. Raw EPA per dropback by season.
2. Single-season plus-minus (window of one) at the registered lambda.
3. Planted-effect recovery: on the real 2023-25 lineups, plant known effects (QBs sd 0.10 EPA/play, everyone
   else sd 0.02), add play noise with the observed sd, refit at the registered lambda; the slope of recovered on
   planted is the compression.
4. Natural experiment: team-seasons that changed their primary QB. The offense's opponent-adjusted EPA per play
   with each QB against the values' predicted difference (slope 1 if values are in real points per play).
5. Replacement: backups' actual per-play value (from check 4's teams) against the replacement level MS-067 uses.
6. A separate penalty for QBs: grouped cross-validation over the QB penalty with the others' fixed.

    cd apps/football && PYTHONPATH=src .venv/bin/python research_only/ms067_qb_diagnostics.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from marketscope_football.pbp import load_season
from marketscope_football.ratings.player_value import (
    _solve, design, plays, player_positions, points_per_win, values)
from marketscope_football.ratings.ms067 import TABLE
from marketscope_football.ratings.qb import player_names

OUT = Path(__file__).resolve().parents[1] / "reports" / "ms067-qb-diagnostics.md"
LAM = 3000.0
SEASONS = list(range(2016, 2026))
RNG = np.random.default_rng(2026)


def qb_plays(seasons) -> pd.DataFrame:
    """Pass and run plays with the dropback QB's id, team, game, qb_epa and EPA."""
    frames = []
    for s in seasons:
        d = load_season(s).filter(((pl.col("qb_dropback") == 1) | (pl.col("rush") == 1))
                                  & pl.col("play_type").is_in(["pass", "run"]) & pl.col("epa").is_not_null())
        frames.append(d.select("season", "game_id", "posteam", "defteam", "epa", "qb_epa", "qb_dropback",
                               "passer_id").to_pandas())
    d = pd.concat(frames, ignore_index=True)
    # nflverse's passer_id is the dropback player, scrambles and sacks included.
    return d.rename(columns={"passer_id": "qb"})


def ridge_groups(X, y, n_players, pen_players: np.ndarray) -> np.ndarray:
    XtX, Xty = (X.T @ X).toarray(), X.T @ y
    pen = np.full(len(Xty), 1e-6)
    pen[:n_players] = pen_players
    A = XtX.copy()
    A[np.diag_indices_from(A)] += pen
    return np.linalg.solve(A, Xty)


def fit_season(d: pd.DataFrame, qb_cols: set, qb_lam: float = LAM) -> pd.DataFrame:
    dz = design(d)
    pen = np.full(dz.n_players, LAM)
    for p, i in dz.off_index.items():
        if p in qb_cols:
            pen[i] = qb_lam
    v = values(dz, ridge_groups(dz.X, d["epa"].to_numpy(float), dz.n_players, pen))
    return v[v["side"] == "offense"].set_index("player")["value"]


def check3(d: pd.DataFrame, qbs: set) -> dict:
    dz = design(d)
    is_qb = np.zeros(dz.n_players, bool)
    for p, i in dz.off_index.items():
        is_qb[i] = p in qbs
    resid_sd = float(d["epa"].std())
    out = {}
    for lam in (300.0, 1000.0, 3000.0):
        slopes_q, slopes_o = [], []
        for _ in range(3):
            truth = np.where(is_qb, RNG.normal(0, 0.10, dz.n_players), RNG.normal(0, 0.02, dz.n_players))
            y = dz.X[:, :dz.n_players] @ truth + RNG.normal(0, resid_sd, dz.X.shape[0])
            b = ridge_groups(dz.X, y, dz.n_players, np.full(dz.n_players, lam))[:dz.n_players]
            # Weighted by plays so that a 20-snap backup doesn't dominate.
            n = np.asarray(dz.X[:, :dz.n_players].sum(axis=0)).ravel()
            for mask, acc in ((is_qb, slopes_q), (~is_qb, slopes_o)):
                m = mask & (n >= 200)
                acc.append(float(np.sum(n[m] * truth[m] * b[m]) / np.sum(n[m] * truth[m] ** 2)))
        out[lam] = (np.mean(slopes_q), np.mean(slopes_o))
    return out


def check6(d: pd.DataFrame, qbs: set, mults=(1.0, 1 / 3, 1 / 10, 1 / 30), pos: dict | None = None,
           group: str | None = None) -> dict:
    """Out-of-fold change in squared error per play when one group's penalty is LAM x m (offense and defense
    columns of that group; QBs by default), everyone else at LAM."""
    dz = design(d)
    if group is not None:
        qbs = {p for p, g in pos.items() if g == group}
    games = np.unique(dz.games)
    fold_of = dict(zip(games, RNG.integers(0, 5, len(games))))
    f = np.array([fold_of[g] for g in dz.games])
    y = d["epa"].to_numpy(float)
    is_qb = np.zeros(dz.n_players, bool)
    for p, i in list(dz.off_index.items()) + list(dz.def_index.items()):
        is_qb[i] = p in qbs
    sse = dict.fromkeys(mults, 0.0)
    for k in range(5):
        tr, te = f != k, f == k
        Xtr = dz.X[tr]
        XtX, Xty = (Xtr.T @ Xtr).toarray(), Xtr.T @ y[tr]
        for m in mults:
            pen = np.where(is_qb, LAM * m, LAM)
            full = np.full(len(Xty), 1e-6)
            full[:dz.n_players] = pen
            A = XtX.copy()
            A[np.diag_indices_from(A)] += full
            b = np.linalg.solve(A, Xty)
            sse[m] += float(((y[te] - dz.X[te] @ b) ** 2).sum())
    base = sse[1.0]
    return {m: (sse[m] - base) / len(y) for m in mults}


def switches(qp: pd.DataFrame, vals: dict, repl: dict) -> pd.DataFrame:
    """Team-seasons with two or more primary QBs (most dropbacks in the game; >= 2 games each): opponent-adjusted
    offensive EPA per play in each QB's games, against the value difference."""
    prim = qp[qp["qb_dropback"] == 1].groupby(["season", "game_id", "posteam"])["qb"].agg(
        lambda s: s.value_counts().index[0] if s.notna().any() else None).rename("primary").reset_index()
    team = qp.groupby(["season", "game_id", "posteam", "defteam"]).agg(epa=("epa", "sum"), n=("epa", "size")).reset_index()
    dpp = team.groupby(["season", "defteam"]).agg(ea=("epa", "sum"), na=("n", "sum"))
    team = team.merge(prim, on=["season", "game_id", "posteam"])
    team = team.join(dpp, on=["season", "defteam"])
    # The opponent's EPA per play allowed in its other games.
    team["opp"] = (team["ea"] - team["epa"]) / (team["na"] - team["n"])
    team["adj"] = team["epa"] / team["n"] - team["opp"]
    rows = []
    for (s, t), g in team.groupby(["season", "posteam"]):
        by = g.groupby("primary").agg(games=("game_id", "size"), plays=("n", "sum"),
                                      adj=("adj", lambda x: float(np.average(x, weights=g.loc[x.index, "n"]))))
        by = by[by["games"] >= 2].sort_values("games", ascending=False)
        if len(by) < 2:
            continue
        a = by.index[0]
        for b in by.index[1:]:
            va, vb = vals.get((s, a)), vals.get((s, b))
            rows.append({"season": s, "team": t, "starter": a, "other": b, "g_a": by.at[a, "games"],
                         "g_b": by.at[b, "games"], "obs": by.at[a, "adj"] - by.at[b, "adj"],
                         "pred": (va if va is not None else repl[s]) - (vb if vb is not None else repl[s]),
                         "w": 1 / (1 / by.at[a, "plays"] + 1 / by.at[b, "plays"]),
                         "b_in_values": vb is not None})
    return pd.DataFrame(rows)


def slope(df: pd.DataFrame, x: str, y: str = "obs", reps: int = 2000) -> tuple[float, float, float]:
    def fit(f):
        return float(np.sum(f["w"] * f[x] * f[y]) / np.sum(f["w"] * f[x] ** 2))
    keys = df[["season", "team"]].drop_duplicates().to_numpy()
    est, boot = fit(df), []
    idx = {tuple(k): df[(df["season"] == k[0]) & (df["team"] == k[1])] for k in keys}
    for _ in range(reps):
        pick = keys[RNG.integers(0, len(keys), len(keys))]
        boot.append(fit(pd.concat([idx[tuple(k)] for k in pick])))
    return est, float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))


def main() -> None:
    names = player_names()
    pos = player_positions()
    qbs = {p for p, g in pos.items() if g == "QB"}
    nm = lambda p: names.get(p, p)  # noqa: E731
    lines = ["# MS-067 QB diagnostics (exploratory)", "",
             "_Research only. Lineups: nflverse participation (2023–25 FTN Data via nflverse, CC-BY-SA 4.0). "
             "Nothing here changes MS-067's registered result (ADR-091); a revised method is pre-registered before "
             "it is tested in the model._", ""]

    qp = qb_plays(SEASONS)
    raw = qp[qp["qb_dropback"] == 1].groupby(["season", "qb"]).agg(dropbacks=("qb_epa", "size"),
                                                                   epa_db=("qb_epa", "mean")).reset_index()
    print("raw done", flush=True)

    # Check 2 (and inputs to 4-5): single-season plus-minus, registered lambda and the QB-penalty variant.
    d_all = plays(SEASONS)
    single, single_lo = {}, {}
    for s in SEASONS:
        ds = d_all[d_all["season"] == s].reset_index(drop=True)
        single[s] = fit_season(ds, qbs)
        single_lo[s] = fit_season(ds, qbs, LAM / 10)
        print(f"season {s} fitted", flush=True)
    vt = pd.read_parquet(TABLE)
    window = {(r.season, r.player): r.value for r in vt[vt["group"] == "QB"].itertuples()}

    # Check 1 and 2 table: 2025's top window values, with each season's raw and single-season values.
    top = vt[(vt["group"] == "QB") & (vt["season"] == 2025)].sort_values("par_per_game", ascending=False).head(12)
    lines += ["## 1–2. What the 2025 value is made of", "",
              "The reported 2025 value is the plus-minus over the window 2023–25 (three seasons, equally weighted). "
              "Raw = the QB's own EPA per dropback (nflverse `qb_epa`); single = a one-season plus-minus at λ 3000; "
              "per-play values, positive is good.", "",
              "| QB | Window 2023–25 | Raw 2023 | Raw 2024 | Raw 2025 | Single 2025 | Single 2025, QB λ 300 | Dropbacks 2025 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    rawi = raw.set_index(["season", "qb"])
    for r in top.itertuples():
        def rv(s):
            return f"{rawi.at[(s, r.player), 'epa_db']:+.3f}" if (s, r.player) in rawi.index else "–"
        db = int(rawi.at[(2025, r.player), "dropbacks"]) if (2025, r.player) in rawi.index else 0
        lines.append(f"| {nm(r.player)} | {r.value:+.3f} | {rv(2023)} | {rv(2024)} | {rv(2025)} | "
                     f"{single[2025].get(r.player, np.nan):+.3f} | {single_lo[2025].get(r.player, np.nan):+.3f} | {db} |")
    s25 = single[2025][single[2025].index.isin(qbs)]
    n25 = rawi.xs(2025, level="season")["dropbacks"]
    s25 = s25[s25.index.isin(n25[n25 >= 250].index)].sort_values(ascending=False)
    lines += ["", "Single-season 2025 leaders (≥ 250 dropbacks): " +
              ", ".join(f"{nm(p)} {v:+.3f}" for p, v in s25.head(8).items()) + ".", ""]

    # Check 3: compression on the real design.
    d3 = d_all[d_all["season"].between(2023, 2025)].reset_index(drop=True)
    c3 = check3(d3, qbs)
    lines += ["## 3. How much the ridge compresses a known effect", "",
              "Real 2023–25 lineups; planted per-play effects (QBs sd 0.10, others sd 0.02) plus play noise with "
              "the observed EPA sd; refitted; slope of recovered on planted for players with ≥ 200 plays (1 = no "
              "compression; mean of 3 draws).", "", "| λ | QBs | Everyone else |", "| --- | --- | --- |"]
    lines += [f"| {lam:g} | {q:.2f} | {o:.2f} |" for lam, (q, o) in c3.items()]
    print("check 3 done", flush=True)

    # Check 6: does cross-validation want a lighter QB penalty?
    c6 = check6(d3, qbs)
    lines += ["", "## 6. A separate penalty for QBs (grouped 5-fold CV, 2023–25)", "",
              "Change in out-of-fold squared error per play against the registered single λ 3000 (negative is better).",
              "", "| QB λ | Δ MSE per play |", "| --- | --- |"]
    lines += [f"| {LAM * m:g} | {v:+.6f} |" for m, v in c6.items()]
    lines += ["", "Every group, one at a time (the others at λ 3000), Δ MSE per play ×10⁶:", "",
              "| Group | λ 1000 | λ 300 | λ 100 |", "| --- | --- | --- | --- |"]
    for grp in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"):
        cg = check6(d3, qbs, pos=pos, group=grp)
        lines.append(f"| {grp} | " + " | ".join(f"{cg[m] * 1e6:+.0f}" for m in (1 / 3, 1 / 10, 1 / 30)) + " |")
        print(f"check 6 {grp}", flush=True)

    # Checks 4-5: QB changes within a team-season.
    repl_raw = {}
    for s in SEASONS:
        r = raw[(raw["season"] == s) & raw["qb"].isin(qbs) & (raw["dropbacks"] >= 50)].sort_values("dropbacks",
                                                                                                    ascending=False)
        repl_raw[s] = float(np.average(r.iloc[32:]["epa_db"], weights=r.iloc[32:]["dropbacks"]))
    vals_single = {(s, p): v for s in SEASONS for p, v in single[s].items()}
    vals_lo = {(s, p): v for s in SEASONS for p, v in single_lo[s].items()}
    vals_raw = {(r.season, r.qb): r.epa_db for r in raw.itertuples()}
    sw = switches(qp, vals_single, {s: 0.0 for s in SEASONS})
    sw["pred_lo"] = [vals_lo.get((s, a), 0.0) - vals_lo.get((s, b), 0.0) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    sw["pred_window"] = [window.get((s, a), np.nan) - window.get((s, b), np.nan) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    prev = lambda vals, s, p, r: vals.get((s - 1, p), r)  # noqa: E731
    sw["oos_single"] = [prev(vals_single, s, a, 0.0) - prev(vals_single, s, b, 0.0) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    sw["oos_lo"] = [prev(vals_lo, s, a, 0.0) - prev(vals_lo, s, b, 0.0) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    sw["oos_window"] = [window.get((s - 1, a), np.nan) - window.get((s - 1, b), np.nan) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    sw["oos_raw"] = [vals_raw.get((s - 1, a), repl_raw[s - 1] if s - 1 in repl_raw else np.nan)
                     - vals_raw.get((s - 1, b), repl_raw[s - 1] if s - 1 in repl_raw else np.nan)
                     for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    sw["pred_raw"] = [vals_raw.get((s, a), repl_raw[s]) - vals_raw.get((s, b), repl_raw[s]) for s, a, b in zip(sw["season"], sw["starter"], sw["other"])]
    lines += ["", "## 4. QB changes within a season: do the values predict the offense's change?", "",
              f"{len(sw)} pairs in {sw[['season', 'team']].drop_duplicates().shape[0]} team-seasons, 2016–25: the "
              "most-used QB against each other QB with ≥ 2 games as the primary passer. Observed = difference in the "
              "offense's EPA per play (adjusted for the opponent's defense in its other games). Slope of observed on "
              "predicted, weighted by plays; intervals resample team-seasons. A slope near 1 means the values are "
              "in real points per play; above 1, they are compressed; below 1, inflated. In-sample (the values "
              "use the same games), which favours a slope of 1.", "",
              "| Predictor | Slope | 95% interval | Pairs |", "| --- | --- | --- | --- |"]
    for label, col, f in (("Single-season plus-minus, λ 3000 (registered)", "pred", sw),
                          ("Single-season plus-minus, QB λ 300", "pred_lo", sw),
                          ("MS-067 window value (2018–25)", "pred_window", sw.dropna(subset=["pred_window"])),
                          ("Raw EPA per dropback (the QB takes all passing credit)", "pred_raw", sw)):
        est, lo, hi = slope(f, col)
        lines.append(f"| {label} | {est:.2f} | {lo:.2f} to {hi:.2f} | {len(f)} |")
    lines += ["", "Out of sample: the same pairs, each QB valued by his previous season only (a QB with no previous "
              "value gets replacement: 0 for the plus-minus, the 33+ ranked QBs' raw mean for raw EPA). This is the "
              "scale a forecast needs.", "", "| Predictor (previous season) | Slope | 95% interval | Pairs |",
              "| --- | --- | --- | --- |"]
    for label, col in (("Single-season plus-minus, λ 3000", "oos_single"), ("Single-season plus-minus, QB λ 300", "oos_lo"),
                       ("MS-067 window value", "oos_window"), ("Raw EPA per dropback", "oos_raw")):
        f = sw.dropna(subset=[col])
        f = f[f["season"] > SEASONS[0] + (2 if col == "oos_window" else 0)]
        est, lo, hi = slope(f, col)
        lines.append(f"| {label} | {est:.2f} | {lo:.2f} to {hi:.2f} | {len(f)} |")
    obs_mean = float(np.average(sw["obs"], weights=sw["w"]))
    lines += ["", f"Mean observed drop from the most-used QB to the other: {obs_mean:+.3f} EPA per play.", ""]
    print("check 4 done", flush=True)

    # Check 5: replacement.
    lines += ["## 5. Replacement level", "",
              "MS-067's QB replacement: the mean plus-minus of QBs ranked below 32nd by plays. Because backups play "
              "little, the ridge shrinks them toward average, so replacement sits near zero.", "",
              "| Season | MS-067 replacement (per play) | Raw EPA per dropback, QBs ranked 33+ | Raw, top 32 |",
              "| --- | --- | --- | --- |"]
    for s in SEASONS[2:]:
        x = vt[(vt["group"] == "QB") & (vt["season"] == s) & (vt["plays"] >= 50)].sort_values("plays", ascending=False)
        r = raw[(raw["season"] == s) & raw["qb"].isin(qbs) & (raw["dropbacks"] >= 50)].sort_values("dropbacks", ascending=False)
        lines.append(f"| {s} | {x.iloc[32:]['value'].mean():+.3f} | {repl_raw[s]:+.3f} | "
                     f"{np.average(r.iloc[:32]['epa_db'], weights=r.iloc[:32]['dropbacks']):+.3f} |")

    # Check 7: a descriptive 2025 season value next to MS-067's (forecast-scale) value.
    from marketscope_football.eval.run_benchmarks import prepare
    ppw = points_per_win(prepare()[0], SEASONS)
    pof = d_all[d_all["season"] == 2025].explode("off").groupby("off").agg(plays=("game_id", "size"), games=("game_id", "nunique"))
    q25 = pof[pof.index.isin(qbs)].join(single_lo[2025].rename("v"), how="inner").sort_values("plays", ascending=False)
    q25 = q25[q25["plays"] >= 50]
    repl_lo = float(np.average(q25.iloc[32:]["v"], weights=q25.iloc[32:]["plays"]))
    q25["par_g"] = (q25["v"] - repl_lo) * q25["plays"] / q25["games"]
    q25["war"] = q25["par_g"] * q25["games"] / ppw
    r25 = raw[raw["season"] == 2025].set_index("qb")
    q25["raw_war"] = [(r25.at[p, "epa_db"] - repl_raw[2025]) * r25.at[p, "dropbacks"] / ppw if p in r25.index else np.nan
                      for p in q25.index]
    reg = vt[(vt["group"] == "QB") & (vt["season"] == 2025)].set_index("player")
    show = q25[q25["plays"] >= 250].sort_values("war", ascending=False)
    lines += ["", "## 7. Two kinds of value: what he did, and what to expect", "",
              "Descriptive 2025 season value: one-season plus-minus with the QB penalty cross-validation prefers "
              f"(λ 300), replacement = the QBs ranked 33+ by plays under the same fit ({repl_lo:+.3f} per play), "
              f"{ppw:.1f} points per win. Raw-credit WAR gives the QB all of his dropbacks' EPA above the 33+ ranked "
              "QBs' (an upper bound: section 4 shows the offense moves by about 0.55 of it in-season). MS-067's WAR "
              "is the registered window value (forecast scale).", "",
              "| QB (≥ 250 plays) | Season value per play | Points per game above replacement | WAR, season | WAR, raw credit | WAR, MS-067 |",
              "| --- | --- | --- | --- | --- | --- |"]
    for p, r in show.head(15).iterrows():
        lines.append(f"| {nm(p)} | {r.v:+.3f} | {r.par_g:+.2f} | {r.war:.1f} | {r.raw_war:.1f} | "
                     f"{reg.at[p, 'war'] if p in reg.index else float('nan'):.1f} |")
    tua = [p for p in show.index if nm(p) == "Tua Tagovailoa"]
    if tua:
        rank = list(show.index).index(tua[0]) + 1
        lines += ["", f"Tua Tagovailoa ranks {rank} of {len(show)} by 2025 season value "
                      f"({show.at[tua[0], 'war']:.1f} WAR), against 2nd by MS-067's window value."]
    OUT.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
