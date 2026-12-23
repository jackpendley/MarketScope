"""MS-114 runner, market side (apps/football/src/marketscope_football/ratings/design_ms114.py, sections C1, C2, C5):
how often absences are large, the market's price of a player, and whether the close or the model misprices
absences. Read-only; local inputs only.

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_margins
    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.value_history
    cd research && PYTHONPATH=src .venv/bin/python -m marketscope_research.run_ms114

Inputs: fixtures/model/local/{ms068_margins,team_game_absences}.parquet (football exports), the AusSportsBetting
spreadsheet and the Sportsbook Reviews pages (local, research only). Output: reports/ms114-absences.md (aggregates).
"""

from __future__ import annotations

import importlib.util
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import market_history as mh
from . import ms068 as M

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / "fixtures" / "model" / "local"
REPORT = ROOT / "research" / "reports" / "ms114-absences.md"
DESIGN = ROOT / "apps" / "football" / "src" / "marketscope_football" / "ratings" / "design_ms114.py"


def design():
    """The frozen design's constants (one source of truth; the module has no imports beyond __future__)."""
    spec = importlib.util.spec_from_file_location("design_ms114", DESIGN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


D = design()
SPLITS = sorted(set(D.GROUP_SPLIT.values()))


def game_frame(margins: pd.DataFrame, tg: pd.DataFrame, lines: pd.DataFrame) -> pd.DataFrame:
    """One row per game with home-minus-away news (N, by split) and missing value (D), the open-to-close move,
    residuals against the close and the model, and the number of stars each team newly missed."""
    t = tg.set_index(["game_id", "team"])
    g = margins.copy()
    for side in ("home", "away"):
        key = pd.MultiIndex.from_arrays([g["game_id"], g[side]])
        part = t.reindex(key)
        g[f"news_{side}"] = part["news"].to_numpy()
        g[f"M_{side}"] = part["M"].to_numpy()
        for s in SPLITS:
            col = f"news_{s}"
            g[f"{col}_{side}"] = part[col].to_numpy() if col in part else np.nan
        g[f"stars_first_{side}"] = part["stars_first_missed"].to_numpy()
        g[f"stars_later_{side}"] = part["stars_later_missed"].to_numpy()
    g["N"] = g["news_home"] - g["news_away"]
    g["D"] = g["M_home"].fillna(0) - g["M_away"].fillna(0)
    for s in SPLITS:
        g[f"N_{s}"] = g[f"news_{s}_home"].fillna(0) - g[f"news_{s}_away"].fillna(0)
    g = g.merge(lines, on="game_id", how="left")
    g["move"] = g["close_home_spread"] - g["open_home_spread"]
    g["resid_close"] = g["actual_margin"] - g["close_home_spread"]
    g["resid_model"] = g["actual_margin"] - g["close_margin"]
    return g


def slope(df: pd.DataFrame, y: str, x: str) -> float:
    d = df[[x, y]].dropna()
    return M.ols_slope(d[x].to_numpy(float), d[y].to_numpy(float)) if len(d) > 10 else math.nan


def multi(df: pd.DataFrame, y: str, xs: list[str]) -> dict:
    d = df[xs + [y]].dropna()
    if len(d) <= len(xs) + 5:
        return dict.fromkeys(xs, math.nan)
    A = np.column_stack([np.ones(len(d))] + [d[x].to_numpy(float) for x in xs])
    b = np.linalg.lstsq(A, d[y].to_numpy(float), rcond=None)[0]
    return dict(zip(xs, b[1:]))


def interval(df: pd.DataFrame, stat) -> dict:
    out = M.season_block(df, stat, resamples=D.SEASON_RESAMPLES, seed=D.SEED)
    lo, hi = M.game_boot(df, stat, resamples=D.BOOTSTRAP, seed=D.SEED)
    out.update(game_lo=float(lo), game_hi=float(hi))
    return out


def power(df: pd.DataFrame) -> dict:
    """C1: slope of the model residual on D, its standard error, and the minimum detectable slope (80%, 5%)."""
    d = df[["D", "resid_model"]].dropna()
    x, y = d["D"].to_numpy(float), d["resid_model"].to_numpy(float)
    b = M.ols_slope(x, y)
    resid = y - y.mean() - b * (x - x.mean())
    se = math.sqrt(resid.var(ddof=2) / ((x - x.mean()) ** 2).sum())
    return {"n": len(d), "slope": b, "se": se, "mde": 2.8 * se}


def main() -> None:
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    margins = pd.read_parquet(LOCAL / "ms068_margins.parquet")
    margins["kickoff_utc"] = pd.to_datetime(margins["kickoff_utc"], utc=True)
    tg = pd.read_parquet(LOCAL / "team_game_absences.parquet")
    games = margins.rename(columns={"home": "home_team", "away": "away_team"})
    aus = mh.aus_load(games).dropna(subset=["game_id"]).drop_duplicates("game_id")
    g = game_frame(margins, tg, aus[["game_id", "open_home_spread", "close_home_spread"]])
    g = g[g["season"].isin(D.VALUE_SEASONS)]
    out = [f"# MS-114: absences, the market's price of a player, and mispricing\n",
           f"_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms114.py` before any quantity "
           f"was computed. Code {code}. Lines: AusSportsBetting (and Sportsbook Reviews for robustness), local and "
           f"research only; only aggregates are shown. Values: the published player model._\n"]

    # ---------- C1 ----------
    rows = []
    for s, x in g.groupby("season"):
        rows.append({"season": s, "games": len(x), "D at least 1": f"{(x['D'].abs() >= 1).mean():.0%}",
                     "at least 2": f"{(x['D'].abs() >= 2).mean():.0%}", "at least 3": f"{(x['D'].abs() >= 3).mean():.0%}",
                     "mean M per team": f"{pd.concat([x['M_home'], x['M_away']]).mean():.2f}"})
    pw = power(g[g["season"] <= 2025])
    stars = g.assign(first=g["stars_first_home"].fillna(0) + g["stars_first_away"].fillna(0),
                     later=g["stars_later_home"].fillna(0) + g["stars_later_away"].fillna(0))
    star_rows = []
    for label, col in (("first game missed", "first"), ("later games", "later")):
        for side in ("home", "away"):
            sel = stars[stars[f"stars_{'first' if col == 'first' else 'later'}_{side}"].fillna(0) > 0]
            sign = 1 if side == "home" else -1
            r = sign * sel["resid_model"].dropna()
            if len(r) > 5:
                lo, hi = M.game_boot(pd.DataFrame({"r": r}), lambda d: d["r"].mean())
                star_rows.append({"games": f"{label}, {side} team", "n": len(r),
                                  "v1.2 residual for the team missing the star": f"{r.mean():+.2f} ({lo:+.2f} to {hi:+.2f})"})
    out += ["## C1: how often absences are large\n",
            "D = home minus away missing value (points per game above replacement, players with 10+ expected plays); "
            "the columns are the share of games with D at least 1, 2 or 3 points either way.\n",
            M_table(pd.DataFrame(rows)), "",
            f"Power (2019–25, {pw['n']} games): slope of v1.2's residual on D {pw['slope']:+.3f} (SE {pw['se']:.3f}); "
            f"the smallest slope this sample detects at 80% power is ±{pw['mde']:.2f} points per point of D.\n",
            "Stars (top 10% of non-QBs by season-start value): the team missing one, from its own side "
            "(negative = it did worse than v1.2 expected).\n", M_table(pd.DataFrame(star_rows)), ""]

    # ---------- C2 ----------
    family, res = {}, {}
    for period, seasons in (("discovery", D.DISCOVERY), ("confirmation", D.CONFIRMATION), ("forward", D.FORWARD)):
        x = g[g["season"].isin(seasons) & g["move"].notna() & g["N"].notna()]
        if len(x) < 30:
            continue
        res[(period, "pooled")] = interval(x, lambda d: slope(d, "move", "N"))
        for s in SPLITS:
            res[(period, s)] = interval(x, lambda d, s=s: multi(d, "move", [f"N_{t}" for t in SPLITS])[f"N_{s}"])
    for k in ["pooled"] + SPLITS:
        if ("discovery", k) in res:
            family[k] = res[("discovery", k)]["p"]
    adj = M.holm(family)
    rows = []
    for k in ["pooled"] + SPLITS:
        disc, conf = res.get(("discovery", k)), res.get(("confirmation", k))
        if disc is None:
            continue
        claim = (adj[k] <= D.FAMILY_ALPHA and disc["lo"] * disc["hi"] > 0 and conf is not None
                 and np.sign(conf["value"]) == np.sign(disc["value"]) and conf["lo"] * conf["hi"] > 0)
        fwd = res.get(("forward", k))
        rows.append({"news": k, "discovery b": f"{disc['value']:+.3f} ({disc['lo']:+.3f} to {disc['hi']:+.3f}), "
                     f"{disc['n']} games",
                     "Holm p": f"{adj[k]:.3f}",
                     "confirmation b": "–" if conf is None else
                     f"{conf['value']:+.3f} ({conf['lo']:+.3f} to {conf['hi']:+.3f}), {conf['n']} games",
                     "confirmation, game bootstrap": "–" if conf is None else
                     f"{conf['game_lo']:+.3f} to {conf['game_hi']:+.3f}",
                     "market scale −b (confirmation)": "–" if conf is None else f"{-conf['value']:.2f}",
                     "scale 1 inside?": "–" if conf is None else ("yes" if conf["lo"] <= -1 <= conf["hi"] else "no"),
                     "2026 (forward)": "–" if fwd is None else f"{fwd['value']:+.3f}, {fwd['n']} games",
                     "claim": "yes" if claim else "no"})
    out += ["## C2: the market's price of a player (rule)\n",
            "Move = closing − opening home margin; N = home minus away value lost since each team's previous game. "
            "A market that prices players as our values do has b = −1. Intervals: season blocks (the rule; with three or four "
            "seasons they are coarse, so the game bootstrap is shown too). The opener is the "
            "first posted line, often after the previous game, so news already known then (an injury in that game) is "
            "in the opener, not the move: b is the price of news after the open, a lower bound on the market's full "
            "price of a player.\n",
            M_table(pd.DataFrame(rows)), ""]
    robust = []
    x = g[g["season"].isin(D.DISCOVERY + D.CONFIRMATION) & g["move"].notna()]
    robust.append(("2019–25 pooled", slope(x, "move", "N")))
    robust.append(("without QB news", slope(x.assign(N=x["N"] - x["N_QB"]), "move", "N")))
    robust.append(("N capped at ±5", slope(x.assign(N=x["N"].clip(-D.NEWS_CAP, D.NEWS_CAP)), "move", "N")))
    sbr = mh.load(games).dropna(subset=["game_id"]).drop_duplicates("game_id")
    xs = g.drop(columns=["open_home_spread", "close_home_spread"]).merge(
        sbr[["game_id", "open_home_spread", "close_home_spread"]], on="game_id")
    xs["move"] = xs["close_home_spread"] - xs["open_home_spread"]
    robust.append(("Sportsbook Reviews lines, 2019–21", slope(xs[xs["season"].isin(D.DISCOVERY)], "move", "N")))
    out += ["Robustness (b):\n", M_table(pd.DataFrame({"variant": [r[0] for r in robust],
                                                        "b": [f"{r[1]:+.3f}" for r in robust]})), ""]

    # ---------- C5 ----------
    y = g[g["season"] <= 2025]
    c5a = interval(y.dropna(subset=["resid_close"]), lambda d: slope(d, "resid_close", "D"))
    c5b = interval(y.dropna(subset=["resid_model"]), lambda d: slope(d, "resid_model", "D"))
    big = g[g["N"].abs() >= 1].dropna(subset=["move"])
    aligned = (-np.sign(big["N"]) * big["move"]).mean() if len(big) else math.nan
    out += ["## C5: mispricing (reported)\n",
            f"- **C5a, the close:** slope of (actual − close) on D {c5a['value']:+.3f} (season blocks {c5a['lo']:+.3f} "
            f"to {c5a['hi']:+.3f}; games {c5a['game_lo']:+.3f} to {c5a['game_hi']:+.3f}), {c5a['n']} games 2019–25. "
            "Zero means the close prices absences in full on our scale.",
            f"- **C5b, the model (v1.2):** slope of (actual − model) on D {c5b['value']:+.3f} (season blocks "
            f"{c5b['lo']:+.3f} to {c5b['hi']:+.3f}). Negative would mean v1.2 under-prices absences.",
            f"- **C5c (descriptive):** in {len(big)} games with |N| ≥ 1, the line moved {aligned:+.2f} points on "
            "average in the direction of the news. That is what news after the opener was worth to the line, not a "
            "betting result.", ""]
    REPORT.write_text("\n".join(out) + "\n")
    print(f"wrote {REPORT}")


def M_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_none_"
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
