"""MS-063: do quarterbacks and missing starters deserve more weight? Runs the design pre-registered in
design_ms063.py (merged before any candidate was computed) -> reports/ms063-qbs-and-starters.md.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms063

Part A adds each candidate on its own to ratings-v1.1's game layer (recorded walk-forward matrix, OLS on
2016-22) and applies the MS-032 rule on 2023-24. Part B measures the closing line and v1.1 in the games
the candidates describe. Part C repeats the play-caller candidate on sourced team-weeks. Sections
marked "exploratory" were added after the design and claim nothing.
"""

from __future__ import annotations

import argparse
import csv
import math
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval import design as ed
from ..eval.data import load_schedules
from ..eval.run_benchmarks import last_season, prepare
from ..schedules import FRANCHISE
from .design_ms063 import (CANDIDATES, ESTABLISHED_GAMES, INEXPERIENCED_DROPBACKS, MANY_OUT, MIN_GAMES, MIN_T,
                           NEW_PAIR_GAMES, STARTER_SHARE)
from .factors import context_rows
from .observations import STAFF_CSV
from .qb import load_qb_games
from .rosters import RosterStatus, load_roster_status
from .study_matrix import OUT_P, bootstrap_mean, ols, paired, player_games, predict, v11_matrix

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms063-qbs-and-starters.md"
SEASONS = list(range(2016, 2027))  # 2016-22 fit, 2023-24 validation, 2025 seen, 2026 retrospective
B1_GATE = 150


def _fr(t):
    return FRANCHISE.get(t, t)


def established(starters: pd.DataFrame, roster: RosterStatus) -> pd.Series:
    """The established starter per (game_id, team): most first dropbacks in the team's previous
    ESTABLISHED_GAMES games this season (ties: the more recent); with fewer than MIN_GAMES this season,
    last season's main starter if he is still on the roster, else this season's, else None."""
    out = {}
    season_starts: dict[tuple[str, int], list[str]] = defaultdict(list)
    for r in starters.sort_values(["kickoff_utc", "game_id"]).itertuples(index=False):
        mine = season_starts[(r.team, r.season)]

        def main(qbs: list[str]) -> str | None:
            if not qbs:
                return None
            c = Counter(qbs)
            top = max(c.values())
            return next(q for q in reversed(qbs) if c[q] == top)  # ties: the more recent
        if len(mine) >= MIN_GAMES:
            e = main(mine[-ESTABLISHED_GAMES:])
        else:
            prev = main(season_starts.get((r.team, r.season - 1), []))
            status = roster.lookup(r.season, r.week, r.team, prev) if prev else None
            on_roster = prev is not None and (status is None or not roster.departed(r.season, r.week, r.team, prev))
            e = prev if on_roster else main(mine)
        out[(r.game_id, r.team)] = e
        if isinstance(r.actual_qb, str):
            mine.append(r.actual_qb)
    return pd.Series(out)


def pair_starts(starters: pd.DataFrame, coach: dict[tuple[str, str], str | None]) -> dict[tuple[str, str], int]:
    """(game_id, team) -> regular-season starts the expected starter made before this game with the team's
    coach for this game (head coach or play-caller, whichever `coach` maps), counted from the first season
    `coach` covers."""
    starts: Counter = Counter()
    out = {}
    for r in starters.sort_values(["kickoff_utc", "game_id"]).itertuples(index=False):
        c = coach.get((r.game_id, r.team))
        out[(r.game_id, r.team)] = starts[(r.exp_qb, c)] if isinstance(r.exp_qb, str) and c else None
        if isinstance(r.actual_qb, str) and c and r.game_type == "REG":
            starts[(r.actual_qb, c)] += 1
    return out


def team_features(games: pd.DataFrame, starters: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """Point-in-time MS-063 inputs per (game_id, team)."""
    last = int(games["season"].max())
    roster = RosterStatus(load_roster_status(list(range(min(starters["season"]), last + 1))))
    st = starters.merge(games[["game_id", "game_type"]], on="game_id", how="left")
    est = established(st, roster)

    # Career dropbacks before each game (play-by-play from 2012).
    qbg = load_qb_games(list(range(int(st["season"].min()), last + 1)))
    k = games.set_index("game_id")["kickoff_utc"]
    qbg = qbg.assign(kickoff=qbg["game_id"].map(k)).dropna(subset=["kickoff"]).sort_values("kickoff")
    career: dict[str, list[tuple]] = defaultdict(list)
    for pid, g in qbg.groupby("passer_id"):
        career[pid] = list(zip(g["kickoff"], g["dropbacks"].cumsum()))

    def dropbacks_before(pid, t) -> int:
        h = career.get(pid, [])
        n = 0
        for kt, cum in h:
            if kt >= t:
                break
            n = cum
        return int(n)

    # Head coaches (nflverse schedules, 2012 on) and offensive play-callers (coaching_staff.csv, 2016 on).
    sch = load_schedules(last_season())
    hc = {}
    for side in ("home", "away"):
        hc.update({(gid, _fr(t)): c for gid, t, c in zip(sch["game_id"], sch[f"{side}_team"], sch[f"{side}_coach"])})
    ctx = context_rows(sch)
    caller = {(r.game_id, r.team): r.off_playcaller for r in ctx.itertuples(index=False)}
    basis = {}
    for r in csv.DictReader(STAFF_CSV.read_text().splitlines()):
        if r["offense_playcaller"] in ("True", True):
            sourced = bool(r["playcaller_basis"]) and all(b != "rule" for b in r["playcaller_basis"].split(" | "))
            for w in range(int(r["from_week"]), int(r["to_week"]) + 1):
                basis[(int(r["season"]), _fr(r["team"]), w)] = sourced
    hc_starts, caller_starts = pair_starts(st, hc), pair_starts(st, caller)

    out = pd.DataFrame({"game_id": st["game_id"], "season": st["season"], "week": st["week"], "team": st["team"],
                        "exp_qb": st["exp_qb"], "actual_qb": st["actual_qb"], "p_exp": st["p_exp"]})
    out["established"] = [est.get((g, t)) for g, t in zip(out["game_id"], out["team"])]
    out["qb_missing"] = [float(isinstance(e, str) and x != e) for x, e in zip(out["exp_qb"], out["established"])]
    out["exp_dropbacks"] = [dropbacks_before(q, t) if isinstance(q, str) else 0
                            for q, t in zip(st["exp_qb"], st["kickoff_utc"])]
    out["qb_inexperienced"] = (out["exp_dropbacks"] < INEXPERIENCED_DROPBACKS).astype(float)
    out["hc_starts"] = [hc_starts.get((g, t)) for g, t in zip(out["game_id"], out["team"])]
    out["caller_starts"] = [caller_starts.get((g, t)) for g, t in zip(out["game_id"], out["team"])]
    out["qb_hc_new"] = [float(s is not None and s < NEW_PAIR_GAMES) for s in out["hc_starts"]]
    out["qb_caller_new"] = [float(s is not None and s < NEW_PAIR_GAMES) for s in out["caller_starts"]]
    out["caller_sourced"] = [basis.get((s, t, w)) for s, t, w in zip(out["season"], out["team"], out["week"])]

    # Regular starters out (non-QB, at least STARTER_SHARE of snaps over his last three games played).
    reg = pg[(pg["b"] >= STARTER_SHARE) & (pg["p"] >= OUT_P)]
    cnt = reg.groupby(["game_id", "team"]).size()
    out["starters_out"] = [float(cnt.get((g, t), 0)) for g, t in zip(out["game_id"], out["team"])]
    out["many_out"] = ((out["starters_out"] + out["qb_missing"]) >= MANY_OUT).astype(float)
    return out


def game_diffs(X: pd.DataFrame, games: pd.DataFrame, tf: pd.DataFrame) -> pd.DataFrame:
    """Home minus away for each candidate feature, joined to the matrix."""
    t = tf.set_index(["game_id", "team"])
    g = games.set_index("game_id").loc[X.index]
    out = {}
    for name, (feat, _, _) in CANDIDATES.items():
        col = feat.removesuffix("_diff")
        h = np.array([t[col].get((gid, home), 0.0) for gid, home in zip(g.index, g["home"])], float)
        a = np.array([t[col].get((gid, away), 0.0) for gid, away in zip(g.index, g["away"])], float)
        out[feat] = h - a
    return X.join(pd.DataFrame(out, index=X.index))


def holm(pvals: dict[str, float]) -> dict[str, float]:
    order = sorted(pvals, key=pvals.get)
    m, out, run = len(order), {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * pvals[k]))
        out[k] = run
    return out


def p_two_sided(t: float) -> float:
    return math.erfc(abs(t) / math.sqrt(2))


def fmt(r: pd.Series, k: str, d: int) -> str:
    return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"


def ci(v: tuple[float, float, float], d: int = 2) -> str:
    return f"{v[0]:+.{d}f} ({v[1]:+.{d}f} to {v[2]:+.{d}f})"


def side_frame(X: pd.DataFrame, games: pd.DataFrame, tf: pd.DataFrame) -> pd.DataFrame:
    """One row per team-game in X: the team's features, its result, the close and v1.1 from its side."""
    g = games.set_index("game_id").loc[X.index]
    t = tf.set_index(["game_id", "team"])
    rows = []
    for gid, r in g.iterrows():
        x = X.loc[gid]
        for team, opp, s in ((r["home"], r["away"], 1.0), (r["away"], r["home"], -1.0)):
            if (gid, team) not in t.index or (gid, opp) not in t.index:
                continue
            me, them = t.loc[(gid, team)], t.loc[(gid, opp)]
            rows.append({"game_id": gid, "season": int(r["season"]), "team": team,
                         "margin": s * r["margin"], "close": s * r["close_margin"], "model": s * x["margin"],
                         "qb_missing": me["qb_missing"], "opp_qb_missing": them["qb_missing"],
                         "out": me["starters_out"] + me["qb_missing"], "opp_out": them["starters_out"] + them["qb_missing"],
                         "many_out": me["many_out"], "opp_many_out": them["many_out"]})
    return pd.DataFrame(rows)


def record_lines(df: pd.DataFrame, label: str) -> list[str]:
    """Straight-up and against-the-spread records from the team's side, and how often it was the underdog."""
    if df.empty:
        return [f"| {label} | 0 | – | – | – |"]
    w, l, t = int((df["margin"] > 0).sum()), int((df["margin"] < 0).sum()), int((df["margin"] == 0).sum())
    ats = df["margin"] - df["close"]
    aw, al, ap = int((ats > 0).sum()), int((ats < 0).sum()), int((ats == 0).sum())
    dog = float((df["close"] < 0).mean())
    su = f"{w}-{l}" + (f"-{t}" if t else "")
    return [f"| {label} | {len(df)} | {su} ({w / max(w + l, 1):.0%}) | {aw}-{al}" + (f"-{ap}" if ap else "")
            + f" ({aw / max(aw + al, 1):.0%}) | {dog:.0%} |"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    X, starters, params = v11_matrix(games, sigma, SEASONS)
    layer = params["game"]
    base_cols = list(layer["w"])
    from .margin_dist import MarginDistribution
    md = params["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None

    pg = player_games(games, int(games["season"].max()))
    tf = team_features(games, starters, pg)
    X = game_diffs(X, games, tf)
    tune, val = X[X["season"].isin(ed.TUNING_SEASONS)], X[X["season"].isin(ed.VALIDATION_SEASONS)]
    seen, retro = X[X["season"] == 2025], X[X["season"] == 2026]

    # The matrix reproduces v1.1's frozen layer (same features, same OLS).
    b0, _ = ols(tune, base_cols)
    w0 = np.array([layer["w"][c] for c in base_cols] + [layer["c"]])
    assert np.allclose(b0, w0, rtol=1e-3, atol=1e-3), (b0, w0)
    ref = "ratings-v1.1"

    rows = []
    for name, (feat, sign, why) in CANDIDATES.items():
        cols = base_cols + [feat]
        beta, se = ols(tune, cols)
        t = beta[len(base_cols)] / se[len(base_cols)]
        c_lo, c_hi = beta[len(base_cols)] - 1.96 * se[len(base_cols)], beta[len(base_cols)] + 1.96 * se[len(base_cols)]
        res = {}
        for label, frame in (("val", val), ("seen", seen), ("retro", retro)):
            res[label] = paired(predict(frame, base_cols, b0, ref, dist, sigma),
                                predict(frame, cols, beta, name, dist, sigma), ref)
        touched = val[val[feat] != 0]
        sub = (paired(predict(touched, base_cols, b0, ref, dist, sigma), predict(touched, cols, beta, name, dist, sigma), ref)
               if len(touched) >= 5 else None)
        keep = bool(np.sign(t) == sign and abs(t) >= MIN_T and res["val"]["d_margin_mae"] <= 0
                    and res["val"]["d_log_loss"] <= 0)
        rows.append({"name": name, "feat": feat, "why": why, "coef": beta[len(base_cols)], "lo": c_lo, "hi": c_hi,
                     "t": t, "p": p_two_sided(t), "sign_ok": bool(np.sign(t) == sign), "res": res, "sub": sub,
                     "touched": len(touched), "share_tune": float((tune[feat] != 0).mean()), "keep": keep})
    adj = holm({r["name"]: r["p"] for r in rows})

    # Part C: the play-caller candidate on sourced team-weeks only (both teams' callers sourced).
    src = tf.set_index(["game_id", "team"])["caller_sourced"]
    g = games.set_index("game_id")
    both = np.array([bool(src.get((gid, g.at[gid, "home"]))) and bool(src.get((gid, g.at[gid, "away"]))) for gid in X.index])
    Xs = X[both]
    tune_s, val_s = Xs[Xs["season"].isin(ed.TUNING_SEASONS)], Xs[Xs["season"].isin(ed.VALIDATION_SEASONS)]
    bs, ses = ols(tune_s, base_cols + ["qb_caller_new_diff"])
    b0s, _ = ols(tune_s, base_cols)
    part_c = {"games_tune": len(tune_s), "games_val": len(val_s), "coef": bs[len(base_cols)],
              "t": bs[len(base_cols)] / ses[len(base_cols)],
              "val": paired(predict(val_s, base_cols, b0s, ref, dist, sigma),
                            predict(val_s, base_cols + ["qb_caller_new_diff"], bs, "sourced", dist, sigma), ref)}

    # Part B: the close and v1.1 in the games the candidates describe (2016-24; 2025 labelled seen).
    sf = side_frame(X, games, tf)
    sf = sf[sf["close"].notna()]
    hist, s25 = sf[sf["season"].between(2016, 2024)], sf[sf["season"] == 2025]

    def b1(frame):
        f = frame[(frame["qb_missing"] == 1) & (frame["opp_qb_missing"] == 0)]
        return f, bootstrap_mean((f["margin"] - f["close"]).to_numpy()), bootstrap_mean((f["margin"] - f["model"]).to_numpy())

    def b2(frame):
        f = frame[(frame["many_out"] == 1) & (frame["out"] > frame["opp_out"])]
        return f, bootstrap_mean((f["margin"] - f["close"]).to_numpy()), bootstrap_mean((f["margin"] - f["model"]).to_numpy())
    b1h, b1c, b1m = b1(hist)
    b2h, b2c, b2m = b2(hist)
    b1s, b1sc, b1sm = b1(s25)
    b1_claim = len(b1h) >= B1_GATE and (b1c[1] > 0 or b1c[2] < 0)

    # Exploratory (not pre-registered): does the QB term carry more weight when the starter is missing?
    tune_x = tune.assign(qb_x_missing=tune["qb"] * (tune["qb_missing_diff"] != 0))
    bx, sex = ols(tune_x, base_cols + ["qb_x_missing"])
    # Exploratory: missing-QB games by the size of the rating drop (expected minus established).
    drop_lines = explore_qb_drop(hist, X, games, tf)

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    L = ["# MS-063: do quarterbacks and missing starters deserve more weight?", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in "
         "`ratings/design_ms063.py` (merged as d1bfbde before any candidate was computed). Model estimates and "
         "analysis of closing lines, not betting advice._", "",
         "## Result", ""]
    kept = [r["name"] for r in rows if r["keep"]]
    L += [f"**{'Kept: ' + ', '.join(kept) if kept else 'No candidate passed the rule'}.** "
          f"Rule (MS-032's, for new factors): the 2016–22 coefficient has the expected sign with |t| ≥ {MIN_T:g} "
          "(HC1), and on 2023–24, paired against ratings-v1.1, Δ margin MAE ≤ 0 and Δ log loss ≤ 0. Six candidates, "
          "so about half a false pass is expected by chance; Holm-adjusted p-values are shown as well.", "",
          f"B1 (the close when a team's starting QB is missing, 2016–24): **{'claim' if b1_claim else 'no claim'}**, "
          f"{len(b1h)} games, actual minus closing margin from that team's side {ci(b1c)} points.", "",
          "## Part A: each candidate added to ratings-v1.1 (fit 2016–22, validate 2023–24)", "",
          "| Candidate | Team-games affected (2016–22) | Coef (pts) | 95% CI | t | Holm p | Δ margin MAE 2023–24 | Δ log loss | Kept |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['name']} | {r['share_tune']:.1%} of games | {r['coef']:+.2f} | {r['lo']:+.2f} to {r['hi']:+.2f} | "
                 f"{r['t']:+.1f} | {adj[r['name']]:.3f} | {fmt(r['res']['val'], 'margin_mae', 3)} | "
                 f"{fmt(r['res']['val'], 'log_loss', 4)} | {'**yes**' if r['keep'] else 'no'} |")
    L += ["", "Definitions: " + "; ".join(f"**{r['name']}** ({r['feat']}, home minus away): {r['why']}" for r in rows) + ".", "",
          "Within the 2023–24 games each candidate touches (reported, not part of the rule):", "",
          "| Candidate | Games | Δ margin MAE | Δ log loss |", "|---|---|---|---|"]
    for r in rows:
        if r["sub"] is not None:
            L.append(f"| {r['name']} | {r['touched']} | {fmt(r['sub'], 'margin_mae', 3)} | {fmt(r['sub'], 'log_loss', 4)} |")
    L += ["", "2025 (seen: ratings-v1's one-time test season) and 2026 to date (retrospective), labelled, not tests:", "",
          "| Candidate | 2025 Δ MAE | 2025 Δ log loss | 2026 Δ MAE | 2026 Δ log loss |", "|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['name']} | {fmt(r['res']['seen'], 'margin_mae', 3)} | {fmt(r['res']['seen'], 'log_loss', 4)} | "
                 f"{fmt(r['res']['retro'], 'margin_mae', 3)} | {fmt(r['res']['retro'], 'log_loss', 4)} |")
    L += ["", "## Part B: the closing line and the model in those games (2016–24)", "",
          "Residual = actual margin minus the closing (or model) margin, from the side of the team with the problem; "
          "negative means that team did worse than the close expected (the close under-adjusted). 95% game bootstrap.", "",
          "| Games | n | Actual − close | Actual − ratings-v1.1 |", "|---|---|---|---|",
          f"| B1: starting QB missing (opponent's isn't) | {len(b1h)} | {ci(b1c)} | {ci(b1m)} |",
          f"| B2: {MANY_OUT}+ starters out, more than the opponent | {len(b2h)} | {ci(b2c)} | {ci(b2m)} |",
          f"| B1 in 2025 (seen) | {len(b1s)} | {ci(b1sc)} | {ci(b1sm)} |", "",
          f"B1 gate: at least {B1_GATE} games ({'met' if len(b1h) >= B1_GATE else 'not met'}). The 2016–22 model "
          "residual is in-sample (v1.1 was fitted on those seasons); 2023–24 alone is out of sample.", "",
          "### Records (the college statistic, NFL 2016–24)", "",
          "| Team | Games | Straight up | Against the close | Underdog |", "|---|---|---|---|---|",
          *record_lines(hist[(hist["qb_missing"] == 1) & (hist["opp_qb_missing"] == 0)], "Starting QB missing (opponent's isn't)"),
          *record_lines(hist[hist["qb_missing"] == 1], "Starting QB missing (all)"),
          *record_lines(hist[hist["many_out"] == 1], f"{MANY_OUT}+ starters out (QB counts as one)"),
          *record_lines(hist[(hist["many_out"] == 1) & (hist["out"] > hist["opp_out"])], f"{MANY_OUT}+ out, more than the opponent"),
          *record_lines(hist[(hist["qb_missing"] == 0) & (hist["many_out"] == 0)], "Neither"), "",
          "Straight-up records mostly measure that these teams are underdogs; the against-the-close column is what "
          "says whether the market adjusted enough.", "",
          "## Part C: QB–play-caller pairing on sourced team-weeks", "",
          f"Play-callers are sourced for part of the team-weeks and default to the coordinator elsewhere (ADR-031). "
          f"On games where both teams' callers are sourced ({part_c['games_tune']} in 2016–22, {part_c['games_val']} in "
          f"2023–24): coefficient {part_c['coef']:+.2f} (t {part_c['t']:+.1f}); 2023–24 Δ margin MAE "
          f"{fmt(part_c['val'], 'margin_mae', 3)}, Δ log loss {fmt(part_c['val'], 'log_loss', 4)}.", "",
          "## Exploratory (added after the design; claims nothing)", "",
          f"QB term × starting QB missing, added to v1.1 on 2016–22: {bx[len(base_cols)]:+.3f} (t "
          f"{bx[len(base_cols)] / sex[len(base_cols)]:+.1f}) on top of the QB weight {b0[base_cols.index('qb')]:+.3f}. "
          "Positive would mean the rating gap between starter and backup counts for more than the model gives it.", "",
          *drop_lines, ""]
    args.out.write_text("\n".join(L))
    print("\n".join(L[:30]))


def explore_qb_drop(hist: pd.DataFrame, X: pd.DataFrame, games: pd.DataFrame, tf: pd.DataFrame) -> list[str]:
    """v1.1's QB effect in missing-starter games by the size of that effect, with the close's residual."""
    g = games.set_index("game_id")
    sub = hist[(hist["qb_missing"] == 1) & (hist["opp_qb_missing"] == 0)].copy()
    if sub.empty:
        return []
    qb_w = None
    from .version import V1_1
    import json
    qb_w = json.loads(V1_1.params_path.read_text())["model"]["game"]["w"]["qb"]
    sign = np.where(sub["team"].to_numpy() == g.loc[sub["game_id"], "home"].to_numpy(), 1.0, -1.0)
    sub["qb_pts"] = sign * qb_w * X.loc[sub["game_id"], "qb"].to_numpy()  # net QB term, team's side
    sub["bucket"] = pd.cut(sub["qb_pts"], [-np.inf, -4, -2, 0, np.inf], labels=["< −4", "−4 to −2", "−2 to 0", "≥ 0"])
    L = ["Starting QB missing (2016–24) by the model's net QB term for that team (points):", "",
         "| Net QB term | Games | Actual − close | Actual − ratings-v1.1 |", "|---|---|---|---|"]
    for b, f in sub.groupby("bucket", observed=True):
        L.append(f"| {b} | {len(f)} | {ci(bootstrap_mean((f['margin'] - f['close']).to_numpy()))} | "
                 f"{ci(bootstrap_mean((f['margin'] - f['model']).to_numpy()))} |")
    return L


if __name__ == "__main__":
    main()
