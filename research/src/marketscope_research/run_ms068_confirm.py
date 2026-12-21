"""MS-068 confirmation on 2022-25 openers from free sources (PREREGISTRATION.md Addendum AA).

    STUDY_DATABASE_URL=... PYTHONPATH=src .venv/bin/python -m marketscope_research.run_ms068_confirm \
        --out reports/ms068-confirmation.md

Needs MS-068's inputs (apps/football ratings.export_margins; Sportsbook Reviews pages), AusSportsBetting's nfl.xlsx
(fixtures/aussportsbetting/local/) and the ESPN pull (fixtures/espn/local/). Read-only; reports aggregates only.
"""

from __future__ import annotations

import argparse
import math
import os
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import espn_odds as eo
from . import market_history as mh
from . import ms068 as M
from . import provenance
from .run_ms068 import FEATURES, MS, derive, load

CONFIRM = (2022, 2023, 2024, 2025)
BRIDGE = (2019, 2020, 2021)
DISCOVERY_OPEN = (2019, 2020, 2021, 2026)
CLOSE_AGREEMENT, COVERAGE = 0.85, 0.90
RESAMPLES, SEED = 2000, 2026
ESPN_BOOK = "ESPN BET"


def week_bootstrap(df: pd.DataFrame, stat) -> dict:
    """stat(df) with a 95% interval and two-sided p from resampling season-weeks (Addendum AA)."""
    point = stat(df)
    keys = df["season"].astype(str) + "-" + df["week"].astype(str)
    groups = {k: df[keys == k] for k in keys.unique()}
    names = list(groups)
    rng = np.random.default_rng(SEED)
    draws = []
    for _ in range(RESAMPLES):
        pick = rng.integers(0, len(names), len(names))
        v = stat(pd.concat([groups[names[i]] for i in pick]))
        if np.isfinite(v):
            draws.append(v)
    draws = np.array(draws)
    lo, hi = np.percentile(draws, [2.5, 97.5]) if len(draws) else (math.nan, math.nan)
    p = min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean())) if len(draws) else math.nan
    return {"value": point, "lo": float(lo), "hi": float(hi), "p": float(p), "n": len(df)}


def espn_openers(games: pd.DataFrame, book: str = ESPN_BOOK) -> pd.DataFrame:
    """game_id, open and close home margin and totals from ESPN's book `book`, matched to nflverse by teams within
    two days (flipped when ESPN lists the other team at home)."""
    e = eo.load()
    e = e[e["book"] == book].copy()
    e["kick"] = pd.to_datetime(e["date"], utc=True)
    g = games.assign(k=pd.to_datetime(games["kickoff_utc"], utc=True))
    out = []
    for flip in (False, True):
        left = ("away", "home") if flip else ("home", "away")
        j = e.merge(g, left_on=list(left), right_on=["home_team", "away_team"])
        j = j[(j["k"] - j["kick"]).abs() < pd.Timedelta(days=2)]
        sign = -1.0 if flip else 1.0
        out.append(pd.DataFrame({"game_id": j["game_id"], "open_home_spread": sign * j["open_home_margin"],
                                 "close_home_spread": sign * j["close_home_margin"], "open_total": j["open_total"]}))
    return pd.concat(out).drop_duplicates("game_id")


def eligibility(src: pd.DataFrame, games: pd.DataFrame, seasons) -> dict:
    """season -> (close agreement within 0.5, opener coverage, eligible)."""
    j = games.merge(src[["game_id", "open_home_spread", "close_home_spread"]], on="game_id", how="left")
    j["nfl"] = -j["nflverse_close_home_spread"]
    out = {}
    for s in seasons:
        f = j[j["season"] == s]
        c = f.dropna(subset=["close_home_spread", "nfl"])
        agree = float(((c["close_home_spread"] - c["nfl"]).abs() <= 0.5).mean()) if len(c) else 0.0
        cover = float(f["open_home_spread"].notna().mean()) if len(f) else 0.0
        out[s] = (agree, cover, agree >= CLOSE_AGREEMENT and cover >= COVERAGE)
    return out


def with_openers(m: pd.DataFrame, src: pd.DataFrame, seasons) -> pd.DataFrame:
    """MS-068's frame with `src`'s opener (and opening total) in `seasons`, derived columns recomputed."""
    m = m.copy()
    o = src.set_index("game_id")
    sel = m["season"].isin(seasons)
    m.loc[sel, "open_line"] = m.loc[sel, "game_id"].map(o["open_home_spread"])
    m.loc[sel, "open_total"] = m.loc[sel, "game_id"].map(o["open_total"])
    return derive(m)


def slope(d):
    return M.ols_slope(d["edge_open"].to_numpy(), d["move"].to_numpy())


def e2_family(d: pd.DataFrame, boot=week_bootstrap) -> dict:
    d = d[d["open_line"].notna() & d["close_line"].notna()]
    b5 = M.bets(d, "edge_open", "open_line", 5.0, close_col="close_line")
    return {"E2": boot(d, slope), "E2-5": boot(b5, lambda x: float(x["ret"].mean()) if len(x) else np.nan),
            "E2-5 clv": boot(b5, lambda x: float(x["clv"].mean()) if len(x) else np.nan), "games": len(d), "bets5": len(b5)}


def d3_family(m: pd.DataFrame, test: tuple, train_ok, boot=week_bootstrap) -> dict:
    """Boosting move model fitted on every earlier season with an eligible opener (train_ok(season)), scored on
    `test`; CLV of the predicted side when |prediction| >= m."""
    d = m[m["open_line"].notna() & m["close_line"].notna()].copy()
    d["open_total"] = d["open_total"].fillna(d["close_total"])
    pred = pd.Series(np.nan, index=d.index)
    for s in test:
        tr = d[(d["season"] < s) & d["season"].map(train_ok)]
        te = d[d["season"] == s]
        if tr.empty or te.empty:
            continue
        mdl = HistGradientBoostingRegressor(max_depth=3, max_iter=200, learning_rate=0.05, random_state=2026)
        pred[te.index] = mdl.fit(tr[FEATURES].to_numpy(float), tr["move"]).predict(te[FEATURES].to_numpy(float))
    t = d[d["season"].isin(test)].assign(pred=pred).dropna(subset=["pred"])
    out = {}
    for mm in MS:
        b = t[t["pred"].abs() >= mm].copy()
        b["side"] = np.sign(b["pred"])
        b["clv"] = M.clv(b["open_line"].to_numpy(), b["close_line"].to_numpy(), b["side"].to_numpy())
        out[f"D3-{mm}"] = boot(b, lambda x: float(x["clv"].mean()) if len(x) else np.nan)
    big = t[t["move"].abs() >= 0.5]
    out["accuracy"] = float((np.sign(big["pred"]) == np.sign(big["move"])).mean()) if len(big) else np.nan
    return out


def holm(ps: dict) -> dict:
    order = sorted(ps, key=ps.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, ps[k] * (len(order) - i)))
        out[k] = run
    return out


def fmt(r: dict, pct: bool = False, d: int = 3) -> str:
    f = (lambda v: f"{100 * v:+.1f}%") if pct else (lambda v: f"{v:+.{d}f}")
    return f"{f(r['value'])} ({f(r['lo'])} to {f(r['hi'])})"


def main() -> None:
    from .data import connect

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("reports/ms068-confirmation.md"))
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        base = load(conn)
        games = mh.games_frame(conn, 2016, 2026)
    aus = mh.aus_load(games).dropna(subset=["game_id"]).drop_duplicates("game_id")
    espn = espn_openers(games)
    el_aus = eligibility(aus, games, CONFIRM)
    el_espn = eligibility(espn, games, (2023, 2024, 2025))
    primary_src = {s: "AusSportsBetting" for s in (2022, 2023, 2024) if el_aus[s][2]}
    if el_espn[2025][2]:
        primary_src[2025] = "ESPN BET"
    prim = pd.concat([aus[aus["season"].isin([s for s, v in primary_src.items() if v == "AusSportsBetting"])],
                      espn[espn["game_id"].isin(games.loc[games["season"] == 2025, "game_id"])] if 2025 in primary_src
                      else espn.iloc[0:0]])
    m = with_openers(base, prim, tuple(primary_src))
    conf = m[m["season"].isin(primary_src)]

    # The confirmation family.
    e2 = e2_family(conf)
    d3 = d3_family(m, tuple(primary_src), lambda s: s <= 2021 or s in primary_src)
    fam = {"AA-E2": e2["E2"], "AA-E2-5": e2["E2-5"], **{f"AA-D3-{k}": d3[f"D3-{k}"] for k in MS}}
    adj = holm({k: r["p"] for k, r in fam.items()})
    met = {k: bool(adj[k] < 0.05 and fam[k]["lo"] > 0) for k in fam}
    season_blocks = {"AA-E2": M.season_block(conf[conf["open_line"].notna()], slope)}

    # Reported: per season, bridge, sensitivities, pooled, E1 at the close.
    per_season = {s: e2_family(conf[conf["season"] == s]) for s in primary_src}
    bridge_m = with_openers(base, aus, BRIDGE)
    bridge = e2_family(bridge_m[bridge_m["season"].isin(BRIDGE)])
    bridge_d3 = d3_family(bridge_m, BRIDGE, lambda s: s <= 2021)
    sens = {}
    espn_m = with_openers(m, espn, (2023, 2024, 2025))
    sens["ESPN BET wherever it has an opener (2023–25)"] = e2_family(
        espn_m[espn_m["season"].isin((2023, 2024, 2025)) & espn_m["game_id"].isin(espn["game_id"])])
    betr = with_openers(m, aus, (2025,))
    sens["AusSportsBetting 2025 (betr)"] = e2_family(betr[betr["season"] == 2025])
    pooled_m = m[m["season"].isin(DISCOVERY_OPEN + tuple(primary_src))]
    pooled = e2_family(pooled_m)
    close = m[m["season"].isin(CONFIRM) & m["close_line"].notna()]
    close = close[close["actual_margin"] != close["close_line"]].copy()
    close["y"] = (close["actual_margin"] > close["close_line"]).astype(float)
    e1 = week_bootstrap(close, lambda x: M.logistic_slope(x["edge_close"].to_numpy(), x["y"].to_numpy()))

    L = ["# MS-068 confirmation: 2022–25 openers from free sources (Addendum AA)", "",
         "_Pre-registered in research/PREREGISTRATION.md Addendum AA (861b5fa) before any 2022–25 outcome was computed. "
         "Openers: AusSportsBetting (aussportsbetting.com/data/, personal research use, never redistributed) and ESPN's "
         "per-game odds (one approved pull), both local only; closes from nflverse. Hypothetical analysis, not betting "
         "advice._", "", "## Opener sources", "",
         "| Season | AusSportsBetting: close within 0.5 / coverage | ESPN BET: close within 0.5 / coverage | Primary |",
         "| --- | --- | --- | --- |"]
    for s in CONFIRM:
        a = el_aus[s]
        e = el_espn.get(s)
        L.append(f"| {s} | {a[0]:.0%} / {a[1]:.0%}{' ✓' if a[2] else ''} | "
                 + (f"{e[0]:.0%} / {e[1]:.0%}{' ✓' if e[2] else ''}" if e else "–") + f" | {primary_src.get(s, 'left out')} |")
    L += ["", "## The confirmation family (pooled, primary openers; week-clustered bootstrap; Holm across five)", "",
          f"{e2['games']} games, {e2['bets5']} with |edge| ≥ 5.", "",
          "| Claim | Estimate (95% interval) | Holm p | Confirmation |", "| --- | --- | --- | --- |"]
    for k, r in fam.items():
        L.append(f"| {k} | {fmt(r, pct=k == 'AA-E2-5')} | {adj[k]:.3f} | {'met' if met[k] else 'not met'} |")
    L += ["", f"AA-E2's season-block interval (four seasons, reported only): {fmt(season_blocks['AA-E2'])}.",
          f"Move direction predicted correctly on moves of 0.5+: {d3['accuracy']:.0%}.", "",
          "## Each season (primary openers)", "", "| Season | Games | E2 slope | |edge| ≥ 5: bets, return |",
          "| --- | --- | --- | --- |"]
    for s, r in per_season.items():
        L.append(f"| {s} | {r['games']} | {fmt(r['E2'])} | {r['bets5']}, {fmt(r['E2-5'], pct=True)} |")
    L += ["", "## Bridge: 2019–21 with AusSportsBetting's opener in place of Sportsbook Reviews'", "",
          f"E2 slope {fmt(bridge['E2'])}; |edge| ≥ 5: {bridge['bets5']} bets, return {fmt(bridge['E2-5'], pct=True)}; "
          + "; ".join(f"D3-{k} CLV {fmt(bridge_d3[f'D3-{k}'])}" for k in MS)
          + ". MS-068's discovery (Sportsbook Reviews, with 2026): E2 slope +0.38 (+0.16 to +0.58).", "",
          "## Sensitivities", ""]
    for name, r in sens.items():
        L.append(f"- **{name}:** {r['games']} games, E2 slope {fmt(r['E2'])}; |edge| ≥ 5: {r['bets5']} bets, "
                 f"return {fmt(r['E2-5'], pct=True)}.")
    L += ["", "## All opener seasons pooled (2019–21, 2026 and the primary 2022–25; descriptive)", "",
          f"{pooled['games']} games. E2 slope {fmt(pooled['E2'])}; |edge| ≥ 5: {pooled['bets5']} bets, return "
          f"{fmt(pooled['E2-5'], pct=True)}, CLV {fmt(pooled['E2-5 clv'])} points.", "",
          "## E1 at the close, 2022–25 (as Addendum X)", "",
          f"Logistic slope of covering the close on the close-time edge: {fmt(e1)} ({e1['n']} games).", ""]
    args.out.write_text("\n".join(L))
    record = provenance.run_record(
        "ms068-confirmation",
        inputs=[{"table": "nfl_games", "seasons": list(range(2016, 2027)), "games": len(games)},
                {"file": "fixtures/aussportsbetting/local/nfl.xlsx", "games": len(aus)},
                {"dir": "fixtures/espn/local", "games": len(espn)}],
        extra={"family": {k: {**fam[k], "holm": adj[k], "met": met[k]} for k in fam},
               "primary": {str(k): v for k, v in primary_src.items()}}, variants_tested=len(fam))
    provenance.write_run_record(args.out, record)
    print("\n".join(L[:30]))


if __name__ == "__main__":
    main()
