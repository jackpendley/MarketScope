"""MS-064: long absences and returns. Runs the design pre-registered in design_ms064.py (merged as 5dadd88
before any feature was computed) -> reports/ms064-long-absences.md and ratings/ir_return_rates.json (Part
C's rates, for the injuries view).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms064
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval import design as ed
from ..eval.run_benchmarks import prepare
from .availability_adj import load_snaps
from .availability_view import IR_CODES, load_roster_detail
from .design_ms064 import BASE_GAMES, HALF_LIFE_GRID, LONG_ABSENCE, STARTER_SHARE
from .margin_dist import MarginDistribution
from .study_matrix import OUT_P, bootstrap_mean, ols, paired, player_games, predict, v11_matrix, wilson

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms064-long-absences.md"
RATES = Path(__file__).with_name("ir_return_rates.json")
SEASONS = list(range(2016, 2027))
GROUPS = ("ol", "skill", "front7", "db")
REF = "ratings-v1.1"

assert BASE_GAMES == 3  # player_games' role is the mean over the last three games played


def learned(missed_idx: tuple, idx: int, h: float) -> float:
    """Share of the team's rating learned from games he missed: sum of (1 - r) r^(k-1), k games ago."""
    if math.isinf(h) or not missed_idx:
        return 0.0
    r = 2 ** (-1 / h)
    return float(sum((1 - r) * r ** (idx - j - 1) for j in missed_idx))


def memory_features(pg: pd.DataFrame, h: float, credit: bool = True) -> pd.DataFrame:
    """avail_mem_<group> per (game_id, team): sum of b x (p - a), floored at 0 without the return credit."""
    a = np.array([learned(m, i, h) for m, i in zip(pg["missed_idx"], pg["idx"])])
    term = pg["b"].to_numpy() * (pg["p"].to_numpy() - a)
    if not credit:
        term = np.maximum(term, 0.0)
    f = pg[["game_id", "team", "group"]].assign(term=term)
    f = f[f["group"].isin(GROUPS)]
    wide = f.pivot_table(index=["game_id", "team"], columns="group", values="term", aggfunc="sum", fill_value=0.0)
    return wide.reindex(columns=list(GROUPS), fill_value=0.0).add_prefix("avail_mem_")


def game_diffs(X: pd.DataFrame, games: pd.DataFrame, team_feats: pd.DataFrame) -> pd.DataFrame:
    g = games.set_index("game_id").loc[X.index]
    cols = list(team_feats.columns)
    zero = dict.fromkeys(cols, 0.0)
    t = team_feats.to_dict("index")
    h = pd.DataFrame([t.get((gid, x), zero) for gid, x in zip(g.index, g["home"])], index=X.index)
    a = pd.DataFrame([t.get((gid, x), zero) for gid, x in zip(g.index, g["away"])], index=X.index)
    return X.drop(columns=[c for c in cols if c in X]).join(h - a)


def fmt(r: pd.Series, k: str, d: int) -> str:
    return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"


def ci(v, d: int = 2) -> str:
    return f"{v[0]:+.{d}f} ({v[1]:+.{d}f} to {v[2]:+.{d}f})"


def flagged_games(pg: pd.DataFrame) -> set[str]:
    """Games where either team has a regular starter out LONG_ABSENCE+ straight team games, or back this
    game (expected to play) after missing 3+."""
    reg = pg[pg["b"] >= STARTER_SHARE]
    long_out = reg[(reg["p"] >= OUT_P) & (reg["run"] >= LONG_ABSENCE)]
    back = reg[(reg["p"] < 0.5) & (reg["run"] >= 3)]
    return set(long_out["game_id"]) | set(back["game_id"])


def diagnostic(pg: pd.DataFrame, X: pd.DataFrame, games: pd.DataFrame, played: set) -> list[str]:
    """Part B: v1.1's residual from the team's side by how long a regular starter had been out, and after
    a return. Rows are team-games (weights: the starters' roles); bootstrap over team-games."""
    g = games.set_index("game_id")
    X = X[X["season"].between(2016, 2024)]
    resid = (X["actual_margin"] - X["margin"]).to_dict()
    home = g["home"].to_dict()

    def side(gid, team):
        r = resid.get(gid)
        return None if r is None else (r if home[gid] == team else -r)
    reg = pg[(pg["b"] >= STARTER_SHARE) & pg["game_id"].isin(set(X.index))].copy()
    reg["resid"] = [side(gid, t) for gid, t in zip(reg["game_id"], reg["team"])]
    reg = reg[reg["resid"].notna()]
    out = reg[reg["p"] >= OUT_P].copy()
    out["bucket"] = pd.cut(out["run"], [-1, 0, 2, 5, 1000], labels=["first game out", "1–2 missed before", "3–5 missed before",
                                                                     "6+ missed before"])
    reg["plays"] = [(gid, t, p) in played for gid, t, p in zip(reg["game_id"], reg["team"], reg["player"])]
    back1 = reg[reg["plays"] & (reg["run"] >= 3)]
    # Second game back: the player's next team game after a return game, played again.
    nxt = reg.set_index(["team", "season", "player", "idx"])
    back2_rows = []
    for r in back1.itertuples(index=False):
        k = (r.team, r.season, r.player, r.idx + 1)
        if k in nxt.index:
            row = nxt.loc[k]
            if bool(row["plays"]):
                back2_rows.append({"game_id": row["game_id"], "team": r.team, "b": row["b"], "resid": row["resid"]})
    back2 = pd.DataFrame(back2_rows, columns=["game_id", "team", "b", "resid"])
    still = reg[(reg["p"] < 0.5) & (reg["run"] == 0)]  # playing, not coming back from anything

    def agg(f):
        t = f.groupby(["game_id", "team"]).agg(resid=("resid", "first"), w=("b", "sum"))
        return len(t), bootstrap_mean(t["resid"].to_numpy(), t["w"].to_numpy())
    L = ["| Team-games with a regular starter (non-QB, ≥ 50% of snaps when playing) … | Team-games | v1.1 residual (pts, team's side) |",
         "|---|---|---|"]
    for b, f in out.groupby("bucket", observed=True):
        n, v = agg(f)
        L.append(f"| out, {b} | {n} | {ci(v)} |")
    for label, f in (("back after missing 3+ (first game)", back1), ("back after missing 3+ (second game)", back2),
                     ("none of these (all regular starters playing; reference)", None)):
        if f is None:
            tg = still.groupby(["game_id", "team"]).size().index
            excl = set(map(tuple, out[["game_id", "team"]].to_numpy())) | set(map(tuple, back1[["game_id", "team"]].to_numpy()))
            keys = [k for k in tg if k not in excl]
            v = bootstrap_mean(np.array([side(*k) for k in keys], float))
            L.append(f"| {label} | {len(keys)} | {ci(v)} |")
            continue
        n, v = agg(f) if len(f) else (0, (math.nan,) * 3)
        L.append(f"| {label} | {n} | {ci(v)} |")
    return L


def ir_returns(games: pd.DataFrame, last: int) -> tuple[pd.DataFrame, list[str], dict]:
    """Part C: for each player-week on injured reserve with a team game that week, did he play the team's
    next game? Returns the rows, report lines and the rates the view uses (4-game era)."""
    seasons = list(range(2016, last + 1))
    det = load_roster_detail(seasons)
    snaps = load_snaps(seasons)
    played = set(zip(snaps["game_id"], snaps["team"], snaps["player"]))
    share = snaps[snaps["share"] > 0]
    k = games.set_index("game_id")["kickoff_utc"]
    hist = defaultdict(list)
    for (t, p), gg in share.assign(kick=share["game_id"].map(k)).dropna(subset=["kick"]).sort_values("kick").groupby(["team", "player"]):
        hist[(t, p)] = list(zip(gg["kick"], gg["share"]))
    tg = pd.concat([games[["game_id", "season", "week", "kickoff_utc", "home"]].rename(columns={"home": "team"}),
                    games[["game_id", "season", "week", "kickoff_utc", "away"]].rename(columns={"away": "team"})])
    tg = tg[tg["season"].isin(seasons) & games.set_index("game_id").loc[tg["game_id"], "margin"].notna().to_numpy()]
    sched = {key: list(zip(g["week"], g["game_id"], g["kickoff_utc"]))
             for key, g in tg.sort_values("kickoff_utc").groupby(["season", "team"])}
    ir = det[(det["status"] == "RES") & det["code"].isin(IR_CODES)]
    ir_set = {(r.season, r.week, r.team, r.gsis_id): r.code for r in ir.itertuples(index=False)}
    rows = []
    for (season, team, pid), f in ir.groupby(["season", "team", "gsis_id"]):
        weeks = sorted(set(f["week"]))
        games_t = sched.get((season, team), [])
        start = None
        for i, (wk, gid, kick) in enumerate(games_t):
            code = ir_set.get((season, wk, team, pid))
            if code is None:
                start = None
                continue
            if start is None:
                start = i
            if (gid, team, pid) in played:  # on IR in the weekly file but played: data lag, skip
                continue
            missed = i - start + 1
            if i + 1 >= len(games_t):
                continue
            nwk, ngid, nkick = games_t[i + 1]
            before = [s for t, s in hist.get((team, pid), []) if t < kick][-3:]
            b = float(np.mean(before)) if before else 0.0
            rows.append({"season": season, "team": team, "player": pid, "week": wk, "code": code, "missed": missed,
                         "b": b, "next_played": (ngid, team, pid) in played})
        del weeks
    df = pd.DataFrame(rows)

    def era(s):
        return "2016–19 (8 weeks, designated)" if s <= 2019 else "2020–21 (3 games)" if s <= 2021 else "2022 on (4 games)"

    def minimum(s):
        return 8 if s <= 2019 else 3 if s <= 2021 else 4

    df["era"] = df["season"].map(era)
    rel = df["missed"] - df["season"].map(minimum)
    df["eligibility"] = pd.cut(rel, [-100, -1, 0, 2, 1000],
                               labels=["not yet eligible", "first eligible game", "1–2 games past", "3+ games past"])
    df["designated"] = df["code"].eq("R48")
    df["starter"] = df["b"] >= STARTER_SHARE

    def rate(f):
        n, kk = len(f), int(f["next_played"].sum())
        lo, hi = wilson(kk, n)
        return n, kk, lo, hi
    L = ["| Era | On IR, at the next game … | Designated to return | Player-weeks | Played the next game | 95% CI |",
         "|---|---|---|---|---|---|"]
    for (e, el, d), f in df.groupby(["era", "eligibility", "designated"], observed=True):
        n, kk, lo, hi = rate(f)
        if n:
            L.append(f"| {e} | {el} | {'yes' if d else 'no'} | {n} | {kk / n:.1%} | {lo:.1%} to {hi:.1%} |")
    cur = df[df["season"] >= 2022]
    L += ["", "Regular starters only (≥ 50% of snaps before the stint), 2022 on:", "",
          "| At the next game … | Designated | Player-weeks | Played the next game | 95% CI |", "|---|---|---|---|---|"]
    rates = {"seasons": f"2022-{last}", "minimum_games": 4, "rates": []}
    for (el, d, s), f in cur.groupby(["eligibility", "designated", "starter"], observed=True):
        n, kk, lo, hi = rate(f)
        if not n:
            continue
        rates["rates"].append({"eligibility": str(el), "designated": bool(d), "starter": bool(s), "n": n,
                               "played_next": kk, "rate": kk / n, "low": lo, "high": hi})
        if s:
            L.append(f"| {el} | {'yes' if d else 'no'} | {n} | {kk / n:.1%} | {lo:.1%} to {hi:.1%} |")
    return df, L, rates


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    X, _, params = v11_matrix(games, sigma, SEASONS)
    layer = params["game"]
    base_cols = list(layer["w"])
    md = params["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    last = int(games["season"].max())
    pg = player_games(games, last)
    tune_v = X[X["season"].isin(ed.TUNING_SEASONS)]
    b0, _ = ols(tune_v, base_cols)
    w0 = np.array([layer["w"][c] for c in base_cols] + [layer["c"]])
    assert np.allclose(b0, w0, rtol=1e-3, atol=1e-3), (b0, w0)

    mem_cols = [f"avail_mem_{g}" for g in GROUPS]
    cand_cols = [c for c in base_cols if not c.startswith("avail_")] + mem_cols
    grid = []
    frames = {}
    for h in HALF_LIFE_GRID:
        Xh = game_diffs(X, games, memory_features(pg, h))
        tune = Xh[Xh["season"].isin(ed.TUNING_SEASONS)]
        beta, se = ols(tune, cand_cols)
        mae = float(np.mean(np.abs(tune["actual_margin"] - tune[cand_cols + ["home"]].to_numpy(float) @ beta)))
        grid.append({"h": h, "mae": mae, "beta": beta, "se": se})
        frames[h] = Xh
    base_mae = float(np.mean(np.abs(tune_v["actual_margin"] - tune_v[base_cols + ["home"]].to_numpy(float) @ b0)))
    best = min(grid, key=lambda r: r["mae"])
    h = best["h"]
    Xh, beta, se = frames[h], best["beta"], best["se"]
    Xn = game_diffs(X, games, memory_features(pg, h, credit=False))
    bn, sen = ols(Xn[Xn["season"].isin(ed.TUNING_SEASONS)], cand_cols)

    def compare(frame_b, frame_c, cols, beta_c, name):
        return paired(predict(frame_b, base_cols, b0, REF, dist, sigma), predict(frame_c, cols, beta_c, name, dist, sigma), REF)
    out = {}
    flagged = flagged_games(pg)
    for label, seasons in (("val", ed.VALIDATION_SEASONS), ("seen", (2025,)), ("retro", (2026,))):
        mb, mc, mn = (f[f["season"].isin(seasons)] for f in (X, Xh, Xn))
        out[label] = compare(mb, mc, cand_cols, beta, "memory-matched")
        out[label + "_nocredit"] = compare(mb, mn, cand_cols, bn, "no return credit")
        sub = [gid for gid in mb.index if gid in flagged]
        out[label + "_sub"] = (compare(mb.loc[sub], mc.loc[sub], cand_cols, beta, "memory-matched"), len(sub))
    adopted = bool(out["val"]["d_margin_mae"] <= 0 and out["val"]["d_log_loss"] <= 0)

    # Exploratory (after the design; claims nothing): every half-life out of sample, and season by season.
    explore = ["| Half-life (games) | 2023–24 Δ margin MAE | Δ log loss |", "|---|---|---|"]
    for r in grid:
        f = frames[r["h"]]
        e = compare(X[X["season"].isin(ed.VALIDATION_SEASONS)], f[f["season"].isin(ed.VALIDATION_SEASONS)], cand_cols,
                    r["beta"], "h")
        explore.append(f"| {'∞' if math.isinf(r['h']) else format(r['h'], 'g')} | {fmt(e, 'margin_mae', 3)} | "
                       f"{fmt(e, 'log_loss', 4)} |")
    explore += ["", "| Season | Games | Δ margin MAE (with credit) | Δ margin MAE (no credit) |", "|---|---|---|---|"]
    for season in (2023, 2024, 2025, 2026):
        mb, mc, mn = (f[f["season"] == season] for f in (X, Xh, Xn))
        a, b = compare(mb, mc, cand_cols, beta, "m"), compare(mb, mn, cand_cols, bn, "n")
        explore.append(f"| {season}{' (seen)' if season == 2025 else ' (retrospective)' if season == 2026 else ''} | "
                       f"{int(a['games'])} | {fmt(a, 'margin_mae', 3)} | {fmt(b, 'margin_mae', 3)} |")

    snaps = load_snaps(list(range(2016, last + 1)))
    played = set(zip(snaps["game_id"], snaps["team"], snaps["player"]))
    diag = diagnostic(pg, X, games, played)
    _, ir_lines, rates = ir_returns(games, last)
    RATES.write_text(json.dumps(rates, indent=2) + "\n")

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    hl = "∞ (never learned within a season)" if math.isinf(h) else f"{h:g} games"
    L = ["# MS-064: long absences and returns", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in `ratings/design_ms064.py` "
         "(merged as 5dadd88 before any feature was computed). Model estimates, not betting advice._", "",
         "## Result", "",
         f"**{'Passes' if adopted else 'Does not pass'} the rule** (2023–24, paired against ratings-v1.1: Δ margin MAE ≤ 0 "
         f"and Δ log loss ≤ 0). Memory-matched availability with half-life {hl}: Δ margin MAE "
         f"{fmt(out['val'], 'margin_mae', 3)}, Δ log loss {fmt(out['val'], 'log_loss', 4)}, "
         f"{int(out['val']['games'])} games.", "",
         ("Passing makes it a candidate for a future pre-registered version, never a change to ratings-v1.1; its "
          "honest test is the live forward test." if adopted else
          "ratings-v1.1's three-game window stays; the diagnostic below says how much that costs."), "",
         "## Part A: memory-matched availability", "",
         "Each non-QB player who has played for the team this season counts b × (p − a): b his role when active "
         "(mean snap share over his last three games played), p his probability of missing (v1.1's), a the share of "
         "the team's rating already learned from games he missed (half-life h games). It replaces v1.1's four "
         "availability features; everything else is v1.1's.", "",
         "In-sample (2016–22) margin MAE by half-life (v1.1: {:.4f}):".format(base_mae), "",
         "| Half-life (games) | In-sample MAE | " + " | ".join(mem_cols) + " |", "|---|---|" + "---|" * len(mem_cols)]
    for r in grid:
        n0 = len(cand_cols) - len(mem_cols)
        label = "∞" if math.isinf(r["h"]) else f"{r['h']:g}"
        L.append(f"| {label}{' ←' if r is best else ''} | {r['mae']:.4f} | "
                 + " | ".join(f"{r['beta'][n0 + i]:+.2f} (t {r['beta'][n0 + i] / r['se'][n0 + i]:+.1f})" for i in range(len(mem_cols))) + " |")
    v = lambda r: f"{fmt(r, 'margin_mae', 3)} | {fmt(r, 'log_loss', 4)}"  # noqa: E731
    L += ["", "| Comparison with ratings-v1.1 | Games | Δ margin MAE | Δ log loss |", "|---|---|---|---|",
          f"| **2023–24 (the rule)** | {int(out['val']['games'])} | {v(out['val'])} |",
          f"| 2023–24, without the return credit | {int(out['val_nocredit']['games'])} | {v(out['val_nocredit'])} |",
          f"| 2023–24, games with a long absence or a return | {out['val_sub'][1]} | {v(out['val_sub'][0])} |",
          f"| 2025 (seen; labelled, not a test) | {int(out['seen']['games'])} | {v(out['seen'])} |",
          f"| 2025, games with a long absence or a return | {out['seen_sub'][1]} | {v(out['seen_sub'][0])} |",
          f"| 2026 to date (retrospective) | {int(out['retro']['games'])} | {v(out['retro'])} |",
          f"| 2026, games with a long absence or a return | {out['retro_sub'][1]} | {v(out['retro_sub'][0])} |", "",
          f"A long absence: a regular starter (≥ 50% of snaps when playing) out {LONG_ABSENCE}+ straight team games; a return: "
          "back (expected to play) after missing 3+.", "",
          "## Part B: ratings-v1.1's errors by absence length (2016–24, descriptive)", "",
          "Residual = actual margin minus v1.1's margin from the team's side (negative: the model was too kind to the team). "
          "Weighted by the starters' roles; 95% bootstrap over team-games. 2016–22 is in-sample for v1.1. The return "
          "rows condition on the player actually playing (hindsight), so they describe, they don't test.", "",
          *diag, "",
          "## Part C: how often players on injured reserve play the next game", "",
          "Weekly rosters (nflverse) and snap counts. A player-week on IR whose team plays the next game; played = any "
          "snap. Not a forecast for any player: the view shows these as \"of players in his situation\".", "",
          *ir_lines, "",
          "nflverse publishes reserve-list codes from 2020 (4% of reserve rows before), so the eight-week designations "
          "of 2016–19 can't be separated. A player must be designated to return before he can be activated; the weekly "
          "files sometimes skip the designation when it and the activation fall in the same week.", "",
          "## Exploratory (added after the design; claims nothing)", "",
          "The half-life was chosen in-sample; here every half-life is scored on 2023–24, and the chosen one season by "
          "season (2025 is seen, 2026 retrospective).", "",
          *explore, ""]
    args.out.write_text("\n".join(L))
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
