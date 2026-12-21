"""MS-073: favorite–longshot bias at the NFL close (research/PREREGISTRATION.md Addendum Y).

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_longshot \
        --phase {discovery,confirmation} --out reports/favorite-longshot-<phase>.md

Read-only. Discovery reads results for 2016–22 only (the query itself stops at 2022); confirmation reads
2023 onward, plus the 2026 lake venues (Y5). Y1 is the only claim rule; Y2–Y5 are descriptive.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_research import provenance, quant
from marketscope_research.data import _frame, connect

PHASES = {"discovery": (2016, 2022), "confirmation": (2023, 2026)}
METHODS = ("multiplicative", "power", "shin")
RESAMPLES = 2000
SEED = 2026
MIN_SEASON_BLOCKS = 7  # Addendum Y: fewer seasons than this -> bootstrap whole season-weeks
BANDS = ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0))
FAV, DOG = 0.70, 0.30
VENUES = ("pinnacle", "circasports", "caesars", "draftkings", "fanduel", "hardrockbet", "bookmaker.eu",
          "kalshi", "novig.us", "prophetx")
VENUE_LABELS = {"pinnacle": "Pinnacle", "circasports": "Circa", "caesars": "Caesars", "draftkings": "DraftKings",
                "fanduel": "FanDuel", "hardrockbet": "Hard Rock", "bookmaker.eu": "Bookmaker",
                "kalshi": "Kalshi (exchange)", "novig.us": "Novig (exchange)", "prophetx": "ProphetX (exchange)",
                "polymarket": "Polymarket (exchange; lake add-on)"}
# Added after Addendum Y's runs (MS-075a, ADR-102): reported beside the registered venues on the same games, never
# part of the "every venue priced" sample, which stays defined by VENUES.
EXTRA_VENUES = ("polymarket",)


# --- statistics ---------------------------------------------------------------------------------------

def logit(p: np.ndarray) -> np.ndarray:
    return np.log(p / (1 - p))


def fit_logistic(x: np.ndarray, y: np.ndarray, iters: int = 50) -> tuple[float, float]:
    """Intercept and slope of P(y = 1) = σ(a + b·x), by Newton–Raphson."""
    X = np.column_stack([np.ones_like(x), x])
    beta = np.array([0.0, 1.0])
    for _ in range(iters):
        mu = 1 / (1 + np.exp(-(X @ beta)))
        w = mu * (1 - mu)
        step = np.linalg.solve(X.T @ (X * w[:, None]), X.T @ (y - mu))
        beta = beta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    return float(beta[0]), float(beta[1])


def cluster_bootstrap(frame: pd.DataFrame, cluster: str, stat: Callable[[pd.DataFrame], float],
                      resamples: int = RESAMPLES, seed: int = SEED) -> tuple[float, float]:
    """95% percentile interval of `stat`, resampling whole clusters with replacement."""
    groups = [g.index.to_numpy() for _, g in frame.groupby(cluster, sort=True)]
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(resamples):
        pick = rng.integers(0, len(groups), len(groups))
        values.append(stat(frame.loc[np.concatenate([groups[k] for k in pick])]))
    lo, hi = np.percentile(values, [2.5, 97.5])
    return float(lo), float(hi)


def claim_cluster(frame: pd.DataFrame) -> str:
    """Addendum Y: season blocks with seven or more seasons, season-weeks otherwise."""
    return "season" if frame["season"].nunique() >= MIN_SEASON_BLOCKS else "season_week"


def slope(frame: pd.DataFrame, col: str = "p_shin") -> float:
    return fit_logistic(logit(frame[col].to_numpy()), frame["home_win"].to_numpy(float))[1]


def log_loss(p: pd.Series, y: pd.Series) -> pd.Series:
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


# --- data ----------------------------------------------------------------------------------------------

def fair_probabilities(home_decimal: float, away_decimal: float) -> dict[str, float]:
    implied = [1 / home_decimal, 1 / away_decimal]
    if sum(implied) <= 1:  # no margin (exchanges): proportional normalization only (Addendum Y, Y5)
        return {m: implied[0] / sum(implied) for m in METHODS}
    return {m: quant.devig(implied, m)[0] for m in METHODS}


def prepare(games: pd.DataFrame) -> pd.DataFrame:
    """Addendum Y's game set: both prices, a margin, a final result that is not a tie."""
    g = games.dropna(subset=["home_ml", "away_ml", "home_score", "away_score"]).copy()
    g["d_home"] = g["home_ml"].map(quant.american_to_decimal)
    g["d_away"] = g["away_ml"].map(quant.american_to_decimal)
    g["booksum"] = 1 / g["d_home"] + 1 / g["d_away"]
    excluded_no_margin = int((g["booksum"] <= 1).sum())
    g = g[(g["booksum"] > 1) & (g["home_score"] != g["away_score"])].copy()
    probs = pd.DataFrame([quant_probs(h, a) for h, a in zip(g["d_home"], g["d_away"])], index=g.index)
    g = g.join(probs)
    g["home_win"] = (g["home_score"] > g["away_score"]).astype(int)
    g["season_week"] = g["season"].astype(str) + "-" + g["week"].astype(str)
    g.attrs["excluded_no_margin"] = excluded_no_margin
    return g.reset_index(drop=True)


def quant_probs(home_decimal: float, away_decimal: float) -> dict[str, float]:
    implied = [1 / home_decimal, 1 / away_decimal]
    return {f"p_{m}": quant.devig(implied, m)[0] for m in METHODS}


def load_games(conn, phase: str) -> pd.DataFrame:
    lo, hi = PHASES[phase]
    df = _frame(conn, """
        SELECT game_id, season, week, game_type, event_id::text AS event_id,
               nflverse_close_home_moneyline AS home_ml, nflverse_close_away_moneyline AS away_ml,
               home_score, away_score
        FROM nfl_games
        WHERE season BETWEEN %s AND %s AND home_score IS NOT NULL""", (lo, hi))
    check_phase(df, phase)
    return df


def check_phase(df: pd.DataFrame, phase: str) -> None:
    lo, hi = PHASES[phase]
    if len(df) and (df["season"].min() < lo or df["season"].max() > hi):
        raise SystemExit(f"{phase} may read seasons {lo}–{hi} only")


# --- analyses ------------------------------------------------------------------------------------------

def y1(g: pd.DataFrame) -> dict:
    a, b = fit_logistic(logit(g["p_shin"].to_numpy()), g["home_win"].to_numpy(float))
    season = cluster_bootstrap(g, "season", slope)
    week = cluster_bootstrap(g, "season_week", slope)
    claim_by = claim_cluster(g)
    ci = season if claim_by == "season" else week
    return {"n": len(g), "intercept": a, "slope": b, "season_ci": season, "week_ci": week, "claim_by": claim_by,
            "excludes_1": ci[0] > 1 or ci[1] < 1, "direction": "favorite–longshot" if b > 1 else "reverse"}


def y2(g: pd.DataFrame) -> dict:
    cl = claim_cluster(g)
    out = {"methods": {}, "differences": {}}
    for m in METHODS:
        p = g[f"p_{m}"]
        out["methods"][m] = {"log_loss": float(log_loss(p, g["home_win"]).mean()),
                             "brier": float(((p - g["home_win"]) ** 2).mean()),
                             "slope": slope(g, f"p_{m}")}
    for other in ("power", "shin"):
        d = log_loss(g["p_multiplicative"], g["home_win"]) - log_loss(g[f"p_{other}"], g["home_win"])
        frame = g.assign(_d=d)
        out["differences"][other] = {"mean": float(d.mean()),
                                     "ci": cluster_bootstrap(frame, cl, lambda f: float(f["_d"].mean()))}
    return out


def favorite_frame(g: pd.DataFrame) -> pd.DataFrame:
    home_fav = g["p_shin"] >= 0.5
    return g.assign(p_fav=np.where(home_fav, g["p_shin"], 1 - g["p_shin"]),
                    fav_win=np.where(home_fav, g["home_win"], 1 - g["home_win"]))


def y3(g: pd.DataFrame) -> list[dict]:
    f = favorite_frame(g)
    cl = claim_cluster(g)
    rows = []
    for lo, hi in BANDS:
        band = f[(f["p_fav"] >= lo) & (f["p_fav"] < hi)].reset_index(drop=True)
        if band.empty:
            continue
        gap = lambda x: float((x["fav_win"] - x["p_fav"]).mean())  # noqa: E731
        rows.append({"band": f"{int(lo * 100)}–{int(hi * 100)}%" if hi < 1 else f"{int(lo * 100)}%+",
                     "n": len(band), "price": float(band["p_fav"].mean()), "won": float(band["fav_win"].mean()),
                     "gap": gap(band), "ci": cluster_bootstrap(band, cl, gap)})
    return rows


def sides(g: pd.DataFrame) -> pd.DataFrame:
    """Both sides of every game: Shin probability, decimal price, won."""
    home = pd.DataFrame({"p": g["p_shin"], "d": g["d_home"], "won": g["home_win"], "season": g["season"],
                         "season_week": g["season_week"]})
    away = pd.DataFrame({"p": 1 - g["p_shin"], "d": g["d_away"], "won": 1 - g["home_win"], "season": g["season"],
                         "season_week": g["season_week"]})
    return pd.concat([home, away], ignore_index=True)


def y4(g: pd.DataFrame) -> list[dict]:
    s = sides(g)
    cl = claim_cluster(g)
    out = []
    for label, sel in ((f"Every side with Shin p ≥ {FAV:.2f}", s["p"] >= FAV),
                       (f"Every side with Shin p ≤ {DOG:.2f}", s["p"] <= DOG)):
        b = s[sel].reset_index(drop=True)
        ret = lambda x: float((x["won"] * x["d"] - 1).mean())  # noqa: E731
        out.append({"rule": label, "n": len(b), "won": float(b["won"].mean()), "price": float(b["p"].mean()),
                    "return": ret(b), "ci": cluster_bootstrap(b, cl, ret),
                    "fair_return": float((b["p"] * b["d"] - 1).mean())})
    return out


def lake_venues(results: pd.DataFrame) -> pd.DataFrame:
    """Y5: each venue's last active moneyline before kickoff, 2026, games every venue priced."""
    from marketscope_research import cross_market as cm
    from marketscope_research.lake import store
    con = store.connect()
    manifest = con.execute("SELECT fixture_id, event_id, kickoff FROM manifest").df()
    manifest["kickoff"] = pd.to_datetime(manifest["kickoff"], utc=True)
    manifest = manifest[manifest["event_id"].isin(results["event_id"].dropna())]
    rows = []
    for f in manifest.itertuples():
        lad = con.execute("SELECT * FROM ladder_all WHERE fixture_id = ? AND market_type = 'moneyline'",
                          [f.fixture_id]).df()
        lad["created_at"] = pd.to_datetime(lad["created_at"], utc=True)
        cands = cm.book_candidates(lad)
        t = f.kickoff - pd.Timedelta(seconds=1)
        for venue in VENUES + EXTRA_VENUES:
            line = cm.line_at(cands, venue, "moneyline", t)
            if line is not None:
                rows.append({"event_id": f.event_id, "venue": venue, "d_home": line.d1, "d_away": line.d2})
    v = pd.DataFrame(rows)
    if v.empty:
        return v
    complete = v[v["venue"].isin(VENUES)].groupby("event_id")["venue"].nunique()
    v = v[v["event_id"].isin(complete[complete == len(VENUES)].index)]
    v = v.merge(results[["event_id", "season", "week", "season_week", "home_win", "p_shin"]]
                .rename(columns={"p_shin": "p_nflverse"}), on="event_id")
    v["p_shin"] = [fair_probabilities(h, a)["shin"] for h, a in zip(v["d_home"], v["d_away"])]
    v["margin"] = 1 / v["d_home"] + 1 / v["d_away"] - 1
    return v.reset_index(drop=True)


def y5(v: pd.DataFrame) -> list[dict]:
    out = []
    for venue in VENUES + EXTRA_VENUES:
        d = v[v["venue"] == venue].reset_index(drop=True)
        if d.empty:
            continue
        same_fav = float(((d["p_shin"] >= 0.5) == (d["p_nflverse"] >= 0.5)).mean())
        out.append({"venue": venue, "n": len(d), "margin": float(d["margin"].median()), "slope": slope(d),
                    "ci": cluster_bootstrap(d, "season_week", slope), "same_favorite": same_fav,
                    "bands": y3(d.assign(season=2026))})
    return out


# --- report --------------------------------------------------------------------------------------------

def f3(x: float) -> str:
    return f"{x:.3f}"


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:+.{digits}f}%" if x else f"{100 * x:.{digits}f}%"


def ci_s(ci: tuple[float, float], fmt: Callable[[float], str] = f3) -> str:
    return f"{fmt(ci[0])} to {fmt(ci[1])}"


def table(rows: list[list[str]], header: list[str]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def y1_verdict(phase: str, r1: dict) -> str:
    if phase == "discovery":
        if r1["excludes_1"]:
            return f"**Claim met:** the interval excludes 1 ({r1['direction']} direction)."
        return ("**No claim:** the interval includes 1. Not detected at this power (minimum detectable change in "
                "slope about 0.18); this is not evidence of no bias.")
    found = r1.get("discovered")
    if not found:
        return "**Nothing to confirm:** discovery made no claim. Reported as a second, independent estimate."
    if r1["excludes_1"] and r1["direction"] == found:
        return f"**Confirmation met:** the interval excludes 1 in the discovered ({found}) direction."
    return (f"**Confirmation not met:** discovery found the {found} direction; this interval does not exclude 1 "
            "in that direction (minimum detectable change about 0.24).")


def render(phase: str, g: pd.DataFrame, r1: dict, r2: dict, r3: list, r4: list, without: dict | None,
           r5: list | None, sha: str) -> str:
    lo, hi = PHASES[phase]
    claim_ci = r1["season_ci"] if r1["claim_by"] == "season" else r1["week_ci"]
    verdict = y1_verdict(phase, r1)
    out = [f"# MS-073 favorite–longshot bias at the close: {phase} ({lo}–{hi})", "",
           f"Pre-registered in research/PREREGISTRATION.md Addendum Y (commit {sha}). Read-only. "
           "Prices are nflverse's closing moneylines; probabilities are devigged with Shin unless stated. "
           "A close is a benchmark, not a price anyone could be sure to take: every return here is hypothetical "
           "analysis, not advice.", "",
           f"Games: {r1['n']:,} (final, not tied, both prices with a margin; "
           f"{g.attrs.get('excluded_no_margin', 0)} excluded for no margin).", "",
           "## Y1 calibration slope (primary)", "",
           "Logistic regression of home win on logit(Shin p). A slope above 1 is the favorite–longshot bias "
           "(favorites win more often than their price says); below 1 is the reverse.", "",
           table([[f3(r1["slope"]), f3(r1["intercept"]), ci_s(r1["season_ci"]), ci_s(r1["week_ci"])]],
                 ["Slope", "Intercept", "Season-block 95%", "Week-block 95%"]), "",
           f"Claim interval: {'season-block' if r1['claim_by'] == 'season' else 'week-block'} "
           f"({ci_s(claim_ci)}). {verdict}", ""]
    width = lambda ci: ci[1] - ci[0]  # noqa: E731
    if r1["claim_by"] == "season" and width(r1["season_ci"]) < width(r1["week_ci"]):
        out += ["Note (reporting only, the rule is unchanged): the season-block interval is narrower than the week-block "
                f"one. With {g['season'].nunique()} blocks a block bootstrap tends to run narrow, so the week-block "
                "interval is the more cautious reading.", ""]
    if without:
        out += [f"Without 2026 (incomplete): slope {f3(without['slope'])}, week-block {ci_s(without['week_ci'])}, "
                f"{without['n']:,} games.", ""]
    out += ["## Y2 where the margin sits (descriptive)", "",
            table([[m, f"{r2['methods'][m]['log_loss']:.5f}", f"{r2['methods'][m]['brier']:.5f}",
                    f3(r2["methods"][m]["slope"])] for m in METHODS],
                  ["Devig", "Log loss", "Brier", "Calibration slope"]), "",
            "Log-loss advantage over proportional (positive = better than proportional):", "",
            table([[k, f"{v['mean']:+.5f}", ci_s(v["ci"], lambda x: f"{x:+.5f}")] for k, v in r2["differences"].items()],
                  ["Method", "Mean per game", "95% interval"]), "",
            "## Y3 calibration by price (descriptive)", "",
            table([[b["band"], f"{b['n']:,}", f"{100 * b['price']:.1f}%", f"{100 * b['won']:.1f}%",
                    pct(b["gap"]), ci_s(b["ci"], pct)] for b in r3],
                  ["Favorite's price", "Games", "Mean Shin p", "Won", "Won − price", "95% interval"]), "",
            "## Y4 is it a strategy? (descriptive, at the closing price)", "",
            table([[b["rule"], f"{b['n']:,}", f"{100 * b['won']:.1f}%", f"{100 * b['price']:.1f}%",
                    pct(b["return"]), ci_s(b["ci"], pct), pct(b["fair_return"])] for b in r4],
                  ["Rule", "Sides", "Won", "Mean Shin p", "Return per unit", "95% interval",
                   "Return if prices were fair"]), ""]
    if r5 is not None:
        out += ["## Y5 venues, 2026 (descriptive)", "",
                "Each venue's last active moneyline before kickoff from the research lake, on the games every "
                "venue priced. Shin where the two prices carry a margin, proportional otherwise.", "",
                table([[VENUE_LABELS[v["venue"]], f"{v['n']}", f"{100 * v['margin']:.2f}%", f3(v["slope"]),
                        ci_s(v["ci"]), f"{100 * v['same_favorite']:.1f}%"] for v in r5],
                      ["Venue", "Games", "Median margin", "Slope", "Week-block 95%", "Same favorite as nflverse"]),
                ""]
    out += ["Intervals: 2,000 bootstrap resamples (seed 2026) of whole seasons (seven or more seasons) or whole "
            "season-weeks (Addendum Y)."]
    return "\n".join(out) + "\n"


def discovered_direction(record: Path) -> str | None:
    """The direction discovery claimed, from its run record; None if it made no claim."""
    import json
    if not record.exists():
        raise SystemExit(f"Run discovery first: {record} is missing.")
    y = json.loads(record.read_text())["y1"]
    return y["direction"] if y["excludes_1"] else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--phase", choices=PHASES, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    with connect(dsn) as conn:
        g = prepare(load_games(conn, args.phase))
    r1, r2, r3, r4 = y1(g), y2(g), y3(g), y4(g)
    without = r5 = None
    if args.phase == "confirmation":
        r1["discovered"] = discovered_direction(Path(args.out).with_name("favorite-longshot-discovery.run.json"))
        w = g[g["season"] < 2026].reset_index(drop=True)
        without = {"n": len(w), "slope": slope(w), "week_ci": cluster_bootstrap(w, "season_week", slope)}
        r5 = y5(lake_venues(g))
    sha, _ = provenance.git_state()
    Path(args.out).write_text(render(args.phase, g, r1, r2, r3, r4, without, r5, sha[:7] if sha else "?"))
    record = provenance.run_record(
        "ms073-favorite-longshot", inputs=[{"table": "nfl_games", "seasons": list(PHASES[args.phase]),
                                             "games": len(g)}],
        extra={"phase": args.phase, "y1": r1}, variants_tested=1)
    provenance.write_run_record(args.out, record)
    print(f"Y1 slope {r1['slope']:.3f}, claim interval excludes 1: {r1['excludes_1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
