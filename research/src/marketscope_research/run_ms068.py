"""MS-068 runner (Addendum X): model edge vs the close and the opener, sizing, a line-movement model and a
systems catalog, 2016-2026 -> reports/ms068-model-edge.md. Read-only.

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_margins
    cd research && PYTHONPATH=src STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_ms068
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from . import market_history as mh
from . import ms068 as M
from . import sharp_market as sm
from .data import _frame, connect

ROOT = Path(__file__).resolve().parents[3]
MARGINS = ROOT / "fixtures" / "model" / "local" / "ms068_margins.parquet"
OPEN_TEST = (2019, 2020, 2021, 2026)
CLOSE_TEST = M.TEST_SEASONS
KS = (1, 2, 3, 4, 5)
MS = (0.5, 1.0, 1.5)
LEAD = pd.Timedelta(days=6)
FEATURES = ["edge_open", "open_line", "open_total", "d3", "d7", "home_fav", "division", "rest_diff", "primetime",
            "week", "home_last", "away_last"]


def load(conn) -> pd.DataFrame:
    m = pd.read_parquet(MARGINS)
    m["kickoff_utc"] = pd.to_datetime(m["kickoff_utc"], utc=True)
    games = mh.games_frame(conn)
    sbr = mh.load(games)
    sbr = sbr.dropna(subset=["game_id"]).drop_duplicates("game_id")
    m = m.merge(sbr[["game_id", "open_home_spread", "open_total"]], on="game_id", how="left")
    m = m.rename(columns={"open_home_spread": "open_line"})
    # 2026: Pinnacle's line at kickoff - 6 days (MS-057's decision time), as a home margin.
    ev = _frame(conn, """SELECT game_id, event_id::text AS event_id FROM nfl_games
                         WHERE season = 2026 AND event_id IS NOT NULL""")
    moves = _frame(conn, """SELECT event_id::text, bookmaker_key, changed_at, point::float8 AS point, price1, price2,
                                   limit1::float8 AS limit1
                            FROM line_moves WHERE market_type = 'spreads' AND bookmaker_key = 'pinnacle'""")
    moves["changed_at"] = pd.to_datetime(moves["changed_at"], utc=True)
    tl = sm.timelines(moves)
    kick = m.set_index("game_id")["kickoff_utc"]
    pin = {}
    for gid, eid in zip(ev["game_id"], ev["event_id"]):
        book = tl.get(eid, {}).get("pinnacle")
        q = book.at(kick[gid] - LEAD) if book is not None and gid in kick.index else None
        if q is not None:
            pin[gid] = -q.point
    is26 = m["season"] == 2026
    m.loc[is26, "open_line"] = m.loc[is26, "game_id"].map(pin)
    return derive(m)


def derive(m: pd.DataFrame) -> pd.DataFrame:
    """Columns computed from the openers and closes (MS-068's features); idempotent, so a caller that swaps in other
    openers (the Addendum AA confirmation) calls it again."""
    m = m.copy()
    m["close_line"] = m["nflverse_close_margin"]
    m["close_total"] = m["nflverse_close_total"]
    m["edge_close"] = m["close_margin"] - m["close_line"]
    m["edge_open"] = m["open_margin"] - m["open_line"]
    m["move"] = m["close_line"] - m["open_line"]
    m["d3"] = M.key_distance(m["open_line"].to_numpy(), 3.0)
    m["d7"] = M.key_distance(m["open_line"].to_numpy(), 7.0)
    m["home_fav"] = (m["open_line"] > 0).astype(float)
    m["division"] = m["division"].astype(float)
    m["rest_diff"] = (m["home_rest"] - m["away_rest"]).astype(float).fillna(0.0)
    et = m["kickoff_utc"].dt.tz_convert("America/New_York")
    m["primetime"] = (et.dt.hour >= 19).astype(float)
    last = M.last_result_vs_close(m)
    m["home_last"] = [last.get((g, t), 0.0) for g, t in zip(m["game_id"], m["home"])]
    m["away_last"] = [last.get((g, t), 0.0) for g, t in zip(m["game_id"], m["away"])]
    return m[m["actual_margin"].notna()].sort_values("kickoff_utc").reset_index(drop=True)


def ci(r: dict, d: int = 3, pct: bool = False) -> str:
    f = (lambda v: f"{100 * v:+.1f}%") if pct else (lambda v: f"{v:+.{d}f}")
    return f"{f(r['value'])} ({f(r['lo'])} to {f(r['hi'])})"


def mean(col):
    return lambda d: float(d[col].mean()) if len(d) else np.nan


def cover_rate(d):
    s = d[d["ret"] != 0]
    return float((s["ret"] > 0).mean()) if len(s) else np.nan


def e1(df: pd.DataFrame) -> tuple[dict, list]:
    d = df[df["season"].isin(CLOSE_TEST) & df["close_line"].notna()].copy()
    d = d[d["actual_margin"] != d["close_line"]]
    d["y"] = (d["actual_margin"] > d["close_line"]).astype(float)
    slope = M.season_block(d, lambda x: M.logistic_slope(x["edge_close"].to_numpy(), x["y"].to_numpy()))
    rows = []
    for k in KS:
        b = M.bets(df[df["season"].isin(CLOSE_TEST)], "edge_close", "close_line", k)
        r = M.season_block(b, mean("ret"))
        rows.append({"k": k, "n": len(b), "cover": cover_rate(b), **r,
                     "ex": M.season_block(b[b["season"] <= 2024], mean("ret"))})
    adj = M.holm({r["k"]: r["p"] for r in rows})
    for r in rows:
        r["holm"] = adj[r["k"]]
    return slope, rows


def e2(df: pd.DataFrame) -> tuple[dict, list]:
    d = df[df["season"].isin(OPEN_TEST) & df["open_line"].notna() & df["close_line"].notna()]
    slope = M.season_block(d, lambda x: M.ols_slope(x["edge_open"].to_numpy(), x["move"].to_numpy()))
    rows = []
    for k in KS:
        b = M.bets(d, "edge_open", "open_line", k, close_col="close_line")
        r = M.season_block(b, mean("ret"))
        rows.append({"k": k, "n": len(b), "cover": cover_rate(b), **r, "clv": M.season_block(b, mean("clv"))})
    adj = M.holm({r["k"]: r["p"] for r in rows})
    for r in rows:
        r["holm"] = adj[r["k"]]
    return slope, rows


def e3(df: pd.DataFrame) -> list:
    """Sizing on every game with an opener, the edge's side at the opener (descriptive)."""
    d = df[df["open_line"].notna() & df["close_line"].notna()].copy()
    d = d[d["edge_open"] != 0]
    d["side"] = np.sign(d["edge_open"])
    d["ret"] = M.result(d["actual_margin"].to_numpy(), d["open_line"].to_numpy(), d["side"].to_numpy())
    p_side = pd.Series(np.nan, index=d.index)
    for s in OPEN_TEST:
        tr = d[(d["season"] < s) & (d["ret"] != 0)]
        te = d[d["season"] == s]
        if tr.empty or te.empty:
            continue
        x = tr["edge_open"].abs().to_numpy()
        y = (tr["ret"] > 0).astype(float).to_numpy()
        X = np.column_stack([np.ones_like(x), x])
        b = np.zeros(2)
        for _ in range(50):
            p = 1 / (1 + np.exp(-(X @ b)))
            b += np.linalg.solve(X.T @ (X * (p * (1 - p))[:, None]) + 1e-9 * np.eye(2), X.T @ (y - p))
        p_side[te.index] = 1 / (1 + np.exp(-(b[0] + b[1] * te["edge_open"].abs().to_numpy())))
    t = d[d["season"].isin(OPEN_TEST) & p_side.notna()].copy()
    t["p"] = p_side[t.index]
    rets = t["ret"].to_numpy()
    out = []
    out.append(("flat 1 unit", M.bankroll(rets, units=np.ones(len(t)))))
    out.append(("proportional (|edge| / 3, capped at 2)", M.bankroll(rets, units=np.minimum(t["edge_open"].abs() / 3, 2).to_numpy())))
    kf = M.kelly_fraction(t["p"].to_numpy())
    out.append(("quarter-Kelly (calibrated, cap 2%)", {**M.bankroll(rets, stakes_frac=kf),
                                                        "bets": int((kf > 0).sum())}))
    return [(n, r, len(t)) for n, r in out]


def d3(df: pd.DataFrame) -> dict:
    d = df[df["open_line"].notna() & df["close_line"].notna() & df["open_total"].notna()
           | (df["season"] == 2026) & df["open_line"].notna()].copy()
    d["open_total"] = d["open_total"].fillna(d["close_total"])  # 2026: no free total opener; the close stands in
    preds = {name: pd.Series(np.nan, index=d.index) for name in ("hgb", "ridge", "hgb_market", "ridge_market")}
    for s in OPEN_TEST:
        tr, te = d[d["season"] < s], d[d["season"] == s]
        if tr.empty or te.empty:
            continue
        for name, cols in (("hgb", FEATURES), ("ridge", FEATURES), ("hgb_market", FEATURES[1:]),
                           ("ridge_market", FEATURES[1:])):
            Xtr, Xte = tr[cols].to_numpy(float), te[cols].to_numpy(float)
            if name.startswith("ridge"):
                sc = StandardScaler().fit(Xtr)
                mdl = Ridge(alpha=10.0).fit(sc.transform(Xtr), tr["move"])
                preds[name][te.index] = mdl.predict(sc.transform(Xte))
            else:
                mdl = HistGradientBoostingRegressor(max_depth=3, max_iter=200, learning_rate=0.05, random_state=2026)
                preds[name][te.index] = mdl.fit(Xtr, tr["move"]).predict(Xte)
    t = d[d["season"].isin(OPEN_TEST)].copy()
    for k, v in preds.items():
        t[f"pred_{k}"] = v[t.index]
    t = t.dropna(subset=["pred_hgb"])
    rows = []
    for m in MS:
        b = t[t["pred_hgb"].abs() >= m].copy()
        b["side"] = np.sign(b["pred_hgb"])
        b["clv"] = M.clv(b["open_line"].to_numpy(), b["close_line"].to_numpy(), b["side"].to_numpy())
        b["ret"] = M.result(b["actual_margin"].to_numpy(), b["open_line"].to_numpy(), b["side"].to_numpy())
        rows.append({"m": m, "n": len(b), **M.season_block(b, mean("clv")), "ret": M.season_block(b, mean("ret")),
                     "cover": cover_rate(b)})
    adj = M.holm({r["m"]: r["p"] for r in rows})
    for r in rows:
        r["holm"] = adj[r["m"]]
    big = t[t["move"].abs() >= 0.5]
    acc = {k: float((np.sign(big[f"pred_{k}"]) == np.sign(big["move"])).mean()) for k in preds}
    mae = {k: float((t[f"pred_{k}"] - t["move"]).abs().mean()) for k in preds}
    mae["no move"] = float(t["move"].abs().mean())
    return {"rows": rows, "acc": acc, "mae": mae, "n": len(t)}


def d4(df: pd.DataFrame) -> list:
    rows = []
    op = df[df["season"].isin(OPEN_TEST) & df["open_line"].notna() & df["close_line"].notna()].copy()
    cl = df[df["season"].isin(CLOSE_TEST) & df["close_line"].notna()].copy()
    side_c = np.sign(cl["edge_close"])
    dog = ((side_c > 0) & (cl["close_line"] < 0)) | ((side_c < 0) & (cl["close_line"] > 0))

    def add(name, frame, line, side, seasons, hindsight=False, close=None):
        b = frame.assign(side=side).copy()
        b = b[b["side"] != 0]
        b["ret"] = M.result(b["actual_margin"].to_numpy(), b[line].to_numpy(), b["side"].to_numpy())
        if close is not None:
            b["clv"] = M.clv(b[line].to_numpy(), b[close].to_numpy(), b["side"].to_numpy())
        rows.append({"name": name, "span": seasons, "n": len(b), "cover": cover_rate(b), **M.season_block(b, mean("ret")),
                     "clv": M.season_block(b, mean("clv")) if close is not None else None, "hindsight": hindsight})

    s_o = np.sign(op["edge_open"])
    cross = M.crosses_key(op["open_line"].to_numpy(), op["open_margin"].to_numpy())
    sel = (op["edge_open"].abs() >= 3) & cross
    add("1. Open edge ≥ 3 crossing 3 or 7", op[sel], "open_line", s_o[sel], "2019–21, 2026", close="close_line")
    sel = (cl["edge_close"] >= 3) & (cl["close_line"] < 0)
    add("2. Home underdog with close edge ≥ 3", cl[sel], "close_line", 1.0, "2019–26")
    sel = (cl["edge_close"].abs() >= 3) & dog & (cl["division"] > 0)
    add("3. Divisional underdog with close edge ≥ 3", cl[sel], "close_line", side_c[sel], "2019–26")
    s_oc = np.sign(op["edge_close"])
    against = s_oc * (op["close_line"] - op["open_line"]) <= -1
    sel = against & (op["edge_close"].abs() >= 3)
    add("4. Line moved ≥ 1 against the model; close edge still ≥ 3 (bet at the close)", op[sel], "close_line",
        s_oc[sel], "2019–21, 2026")
    tot = df[df["season"].isin((2019, 2020, 2021)) & df["open_total"].notna()].copy()
    tot["tedge"] = tot["model_total"] - tot["open_total"]
    tb = tot[tot["tedge"].abs() >= 3].copy()
    tb["side"] = np.sign(tb["tedge"])
    diff = tb["side"] * (tb["actual_total"] - tb["open_total"])
    tb["ret"] = np.where(diff > 0, M.WIN, np.where(diff < 0, -1.0, 0.0))
    tb["clv"] = tb["side"] * (tb["close_total"] - tb["open_total"])
    rows.append({"name": "5. Model total vs the opening total ≥ 3 (over/under)", "span": "2019–21", "n": len(tb),
                 "cover": cover_rate(tb), **M.season_block(tb, mean("ret")), "clv": M.season_block(tb, mean("clv")),
                 "hindsight": False})
    sel = (cl["edge_close"].abs() >= 2) & dog & (cl["primetime"] > 0)
    add("6. Primetime underdog with close edge ≥ 2", cl[sel], "close_line", side_c[sel], "2019–26")
    sel = ((cl["close_line"] >= 7) & (cl["edge_close"] <= -3)) | ((cl["close_line"] <= -7) & (cl["edge_close"] >= 3))
    add("7. Favorite of 7+ with close edge ≥ 3 against it", cl[sel], "close_line", side_c[sel], "2019–26")
    toward = s_o * (op["close_line"] - op["open_line"]) >= 1
    sel = (op["edge_open"].abs() >= 3) & toward
    add("8. Open edge ≥ 3 and the line then moved ≥ 1 toward it (HINDSIGHT upper bound, not a system)", op[sel],
        "open_line", s_o[sel], "2019–21, 2026", hindsight=True, close="close_line")
    adj = M.holm({r["name"]: r["p"] for r in rows if not r["hindsight"]})
    for r in rows:
        r["holm"] = adj.get(r["name"])
    return rows


def robustness(df: pd.DataFrame) -> list[str]:
    """Reported beside the rule, not part of it: open-line tests have only four seasons, too few clusters for
    the season-block bootstrap to give a reliable p-value, so the per-season values and a game bootstrap are
    shown for the slope and the main opener rows."""
    d = df[df["season"].isin(OPEN_TEST) & df["open_line"].notna() & df["close_line"].notna()]
    L = ["Robustness (reported, not part of the rule). With four seasons the season-block bootstrap has too few "
         "clusters for a reliable p-value, so each season is shown and a game bootstrap beside it:", "",
         "| Season | Games | Slope of move on edge | CLV, \\|edge\\| ≥ 3 | Return, \\|edge\\| ≥ 3 | Return, \\|edge\\| ≥ 5 (bets) |",
         "|---|---|---|---|---|---|"]
    for s, g in d.groupby("season"):
        b3, b5 = M.bets(g, "edge_open", "open_line", 3, "close_line"), M.bets(g, "edge_open", "open_line", 5, "close_line")
        L.append(f"| {s} | {len(g)} | {M.ols_slope(g['edge_open'].to_numpy(), g['move'].to_numpy()):+.3f} | "
                 f"{b3['clv'].mean():+.2f} | {100 * b3['ret'].mean():+.1f}% | {100 * b5['ret'].mean():+.1f}% ({len(b5)}) |")
    sl = M.game_boot(d, lambda x: M.ols_slope(x["edge_open"].to_numpy(), x["move"].to_numpy()))
    b3 = M.bets(d, "edge_open", "open_line", 3, "close_line")
    b5 = M.bets(d, "edge_open", "open_line", 5, "close_line")
    r3, r5 = M.game_boot(b3, mean("ret")), M.game_boot(b5, mean("ret"))
    L += ["", f"Game bootstrap: slope {sl[0]:+.3f} to {sl[1]:+.3f}; return at \\|edge\\| ≥ 3 {100 * r3[0]:+.1f}% to "
              f"{100 * r3[1]:+.1f}%; at \\|edge\\| ≥ 5 {100 * r5[0]:+.1f}% to {100 * r5[1]:+.1f}% ({len(b5)} bets)."]
    return L


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "research" / "reports" / "ms068-model-edge.md"))
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        df = load(conn)
    s1, r1 = e1(df)
    s2, r2 = e2(df)
    r3 = e3(df)
    r_d3 = d3(df)
    r4 = d4(df)
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = hashlib.sha256(MARGINS.read_bytes()).hexdigest()[:12]
    cov = df.groupby("season").agg(games=("game_id", "size"), with_open=("open_line", "count"))
    claim = lambda r, h=None: "**claim**" if (r["lo"] > 0 and (h is None or h <= 0.05)) else "no claim"  # noqa: E731
    L = ["# MS-068: model edge, line movement and systems, 2016–2026", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · margins sha256 `{sha}`. Pre-registered in "
         "`research/PREREGISTRATION.md` Addendum X (61caa0d) and the evaluation protocol (a9d5b45), both merged before "
         "any outcome was computed. Analysis of historical lines; hypothetical results, not betting advice._", "",
         "Openers: Sportsbook Reviews 2016–21 (research only, local) and Pinnacle at kickoff − 6 days for 2026; closes: "
         "nflverse. Model margins out of sample (each season's layer fitted on earlier seasons only); the opener-time "
         "margin uses ratings only. Returns at −110; intervals resample whole seasons; Holm within each family.", "",
         "| Season | Games | With an opener |", "|---|---|---|",
         *[f"| {s} | {int(r.games)} | {int(r.with_open)} |" for s, r in cov.iterrows()], "",
         "## E1: model edge against the close (2019–26)", "",
         f"Primary, logistic slope of \"home covers\" on the edge: {ci(s1, 4)} per point of edge, {s1['n']} games: "
         f"{claim(s1)}.", "",
         "| Bet the edge's side when \\|edge\\| ≥ | Bets | Cover rate | Return per bet | Holm p | Without 2025–26 | |",
         "|---|---|---|---|---|---|---|"]
    for r in r1:
        L.append(f"| {r['k']} | {r['n']} | {r['cover']:.1%} | {ci(r, pct=True)} | {r['holm']:.3f} | {ci(r['ex'], pct=True)} | "
                 f"{claim(r, r['holm'])} |")
    L += ["", "## E2: model edge at the opener (2019–21, 2026)", "",
          f"Primary, OLS slope of the move (close − open) on the opener-time edge: {ci(s2, 3)} points per point of edge, "
          f"{s2['n']} games: {claim(s2)} (MS-057's 2026 slope was +0.122).", "",
          *robustness(df), ""
          "| \\|edge\\| ≥ | Bets | CLV (points) | Cover rate at the opener | Return per bet | Holm p | |",
          "|---|---|---|---|---|---|---|"]
    for r in r2:
        L.append(f"| {r['k']} | {r['n']} | {ci(r['clv'], 2)} | {r['cover']:.1%} | {ci(r, pct=True)} | {r['holm']:.3f} | "
                 f"{claim(r, r['holm'])} |")
    L += ["", "## E3: sizing (descriptive)", "",
          "Every game with an opener, the edge's side at the opener; P(cover) calibrated on earlier seasons only.", "",
          "| Stakes | Bets | Return per unit staked | Log growth | Max drawdown |", "|---|---|---|---|---|"]
    for n, r, k in r3:
        L.append(f"| {n} | {r.get('bets', k)} | {100 * r['return_per_unit']:+.1f}% | {r['log_growth']:+.3f} | "
                 f"{100 * r['max_drawdown']:.0f}% |")
    L += ["", "## D3: line-movement model (2019–21, 2026)", "",
          f"{r_d3['n']} games. Move MAE: " + ", ".join(f"{k} {v:.2f}" for k, v in r_d3["mae"].items()) +
          ". Direction right on moves ≥ 0.5: " + ", ".join(f"{k} {v:.1%}" for k, v in r_d3["acc"].items()) + ".", "",
          "| Bet the predicted move's side at the opener when \\|pred\\| ≥ | Bets | CLV (points) | Return per bet | Holm p | |",
          "|---|---|---|---|---|---|"]
    for r in r_d3["rows"]:
        L.append(f"| {r['m']} | {r['n']} | {ci(r, 2)} | {ci(r['ret'], pct=True)} | {r['holm']:.3f} | {claim(r, r['holm'])} |")
    L += ["", "## D4: systems catalog", "",
          "| System | Seasons | Bets | Cover rate | Return per bet | CLV (points) | Holm p | |", "|---|---|---|---|---|---|---|---|"]
    for r in r4:
        L.append(f"| {r['name']} | {r['span']} | {r['n']} | {r['cover']:.1%} | {ci(r, pct=True)} | "
                 f"{ci(r['clv'], 2) if r['clv'] else '–'} | {'–' if r['holm'] is None else format(r['holm'], '.3f')} | "
                 f"{'hindsight' if r['hindsight'] else claim(r, r['holm'])} |")
    L += ["", "A claim needs the season-block interval above 0 and, within a family, a Holm p ≤ 0.05. Break-even at −110 "
          "is a 52.4% cover rate. CLV is not profit: a positive CLV with a negative return is the market moving toward a "
          "number that still loses.", ""]
    Path(args.out).write_text("\n".join(L))
    print("\n".join(L[8:60]))


if __name__ == "__main__":
    main()
