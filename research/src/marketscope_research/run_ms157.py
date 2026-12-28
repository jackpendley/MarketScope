"""MS-157 runner (apps/football/src/marketscope_football/ratings/design_ms157.py): are starting quarterbacks valued
properly? Read-only; local inputs only.

    (once per build) cd apps/football && [MARKETSCOPE_PBP_BUILD=7] PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms157
    cd research && PYTHONPATH=src .venv/bin/python -m marketscope_research.run_ms157

Inputs: fixtures/model/local/ms157_{v1_1,v3}_{games,starters}.parquet; MS-068's margins and the AusSportsBetting
spreadsheet for openers (Q5, local, research only). Output: reports/ms157-starting-qbs.md (aggregates and the
largest swings by name).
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
REPORT = ROOT / "research" / "reports" / "ms157-starting-qbs.md"
DESIGN = ROOT / "apps" / "football" / "src" / "marketscope_football" / "ratings" / "design_ms157.py"


def design():
    spec = importlib.util.spec_from_file_location("design_ms157", DESIGN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


D = design()


def flags(st: pd.DataFrame, order: pd.Series) -> pd.DataFrame:
    """Per team-game: change, anticipated change and first start (design definitions)."""
    st = st.assign(kick=st["game_id"].map(order)).sort_values(["kick", "game_id"]).copy()
    has = st["actual_qb"].notna() & st["prev_qb"].notna()
    st["change"] = has & (st["actual_qb"] != st["prev_qb"])
    st["anticipated"] = st["change"] & (st["exp_qb"] == st["actual_qb"]) & (st["p_exp"] >= D.P_EXPECTED)
    seen: set[str] = set()
    first = []
    for q in st["actual_qb"]:
        first.append(isinstance(q, str) and q not in seen)
        if isinstance(q, str):
            seen.add(q)
    st["first_start"] = first
    st["expected_wrong"] = st["actual_qb"].notna() & (st["exp_qb"] != st["actual_qb"])
    return st


def boot(df: pd.DataFrame, stat, seed: int = D.SEED) -> dict:
    """Point, game-bootstrap 95% interval and two-sided bootstrap p against 0."""
    point = stat(df)
    rng = np.random.default_rng(seed)
    n = len(df)
    draws = np.array([stat(df.iloc[rng.integers(0, n, n)]) for _ in range(D.BOOTSTRAP)])
    draws = draws[np.isfinite(draws)]
    p = 2 * min((draws <= 0).mean(), (draws >= 0).mean()) if len(draws) else math.nan
    lo, hi = np.percentile(draws, [2.5, 97.5]) if len(draws) else (math.nan, math.nan)
    return {"value": point, "lo": float(lo), "hi": float(hi), "p": float(min(1.0, p)), "n": n}


def slope(d: pd.DataFrame, y: str, x: str) -> float:
    d = d[[x, y]].dropna()
    return M.ols_slope(d[x].to_numpy(float), d[y].to_numpy(float)) if len(d) > 10 else math.nan


def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = pd.read_parquet(LOCAL / f"ms157_{tag}_games.parquet")
    st = pd.read_parquet(LOCAL / f"ms157_{tag}_starters.parquet")
    g["resid"] = g["actual_margin"] - g["margin"]
    g["close_minus_model"] = g["close_margin"] - g["margin"]
    g["resid_close"] = g["actual_margin"] - g["close_margin"]
    # First starts need every start since FIRST_START_FROM, so the flags are set on the whole starter table (the
    # filter's burn-in, 2012 on) before it is cut to the scored games.
    order = (st["season"] * 100 + st["week"]).groupby(st["game_id"]).first()
    f = flags(st[st["season"] >= D.FIRST_START_FROM], order)
    return g, f[f["game_id"].isin(g["game_id"])]


def team_rows(g: pd.DataFrame, st: pd.DataFrame) -> pd.DataFrame:
    """Starter rows with the game's residuals from that team's side."""
    x = st.merge(g[["game_id", "season", "home", "away", "resid", "resid_close", "qb_contrib"]], on="game_id",
                 suffixes=("_st", ""))
    x["sign"] = np.where(x["team"] == x["home"], 1.0, -1.0)
    x["team_resid"] = x["sign"] * x["resid"]
    x["team_resid_close"] = x["sign"] * x["resid_close"]
    return x


def fmt(r: dict, d: int = 3) -> str:
    return f"{r['value']:+.{d}f} ({r['lo']:+.{d}f} to {r['hi']:+.{d}f}), {r['n']} games"


def main() -> None:
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    out = ["# MS-157: are starting quarterbacks valued properly?\n",
           f"_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms157.py` (c1fee67) before any "
           f"quantity was computed. Code {code}. Model estimates; walk-forward; 2016–22 is in-sample for the weights, "
           "2025 was ratings-v1's one-time test season (seen). Openers from AusSportsBetting, local and research only._\n"]
    results, extra = {}, {}
    for version, tag in (("ratings-v1.1", "v1_1"), ("ratings-v3", "v3")):
        g, st = load(tag)
        tr = team_rows(g, st)
        ant = set(st.loc[st["anticipated"], "game_id"])
        q1 = g[g["game_id"].isin(ant) & g["season"].isin(D.RULE_SEASONS)]
        results[f"Q1 {version}"] = boot(q1, lambda d: slope(d, "resid", "qb_contrib"))
        deb = tr[tr["first_start"] & tr["season"].isin(D.SEASONS)]
        results[f"Q2 {version}"] = boot(deb, lambda d: float(d["team_resid"].mean()))
        se = None
        if len(q1) > 10:
            x = q1["qb_contrib"].to_numpy(float)
            y = q1["resid"].to_numpy(float)
            b = M.ols_slope(x, y)
            e = y - y.mean() - b * (x - x.mean())
            se = math.sqrt(e.var(ddof=2) / ((x - x.mean()) ** 2).sum())
        anyc = set(st.loc[st["change"], "game_id"])
        ch = tr[tr["game_id"].isin(anyc) & tr["change"]]
        extra[version] = {
            "q1_n": len(q1), "q1_mde": 2.8 * se if se else math.nan,
            "q2_mde": 2.8 * deb["team_resid"].std(ddof=1) / math.sqrt(len(deb)) if len(deb) > 1 else math.nan,
            "q1_season": M.season_block(q1, lambda d: slope(d, "resid", "qb_contrib"), resamples=D.BOOTSTRAP,
                                        seed=D.SEED),
            "q3_close_minus_model": boot(q1, lambda d: slope(d, "close_minus_model", "qb_contrib")),
            "q3_resid_close": boot(q1, lambda d: slope(d, "resid_close", "qb_contrib")),
            "q3_debut_close": boot(deb.dropna(subset=["team_resid_close"]), lambda d: float(d["team_resid_close"].mean())),
            "q4": {"changes": len(ch), "wrong_share": float(ch["expected_wrong"].mean()) if len(ch) else math.nan,
                   "mae_wrong": float(ch.loc[ch["expected_wrong"], "team_resid"].abs().mean()),
                   "mae_right": float(ch.loc[~ch["expected_wrong"], "team_resid"].abs().mean())},
            "veterans_as_first": int((deb["season"] <= 2016).sum()),
            "g": g, "st": st, "debuts": len(deb)}
    adj = M.holm({k: v["p"] for k, v in results.items()})
    rows = []
    for k, r in results.items():
        q, version = k.split(" ", 1)
        if q == "Q1":
            claim = adj[k] <= D.FAMILY_ALPHA and r["lo"] > 0
            meaning = "under-valued" if r["value"] > 0 else "over-valued"
        else:
            claim = adj[k] <= D.FAMILY_ALPHA and r["hi"] < 0
            meaning = "debuts over-rated" if r["value"] < 0 else "debuts under-rated"
        rows.append({"rule": q, "version": version, "estimate (game bootstrap)": fmt(r, 3 if q == "Q1" else 2),
                     "Holm p": f"{adj[k]:.3f}", "direction": meaning, "claim": "yes" if claim else "no"})
    table = M_table(pd.DataFrame(rows))
    out += ["## Rules\n",
            "- **Q1:** in games where the model correctly expected a QB change (2023–26), the slope of the residual "
            "(actual − model) on the model's QB contribution. 0 = the QB term is the right size; above 0 = a change "
            "matters more than the model says.",
            "- **Q2:** in a QB's first career start (2016–26), the debuting team's mean residual. Below 0 = the model "
            "rates debuts too high.\n", table, ""]
    for version, e in extra.items():
        sb = e["q1_season"]
        out += [f"## {version}: detail\n",
                f"- **Q1 sample:** {e['q1_n']} games; season-block interval {sb['lo']:+.3f} to {sb['hi']:+.3f}; the "
                f"smallest slope this sample detects at 80% power is ±{e['q1_mde']:.2f}.",
                f"- **Q2 sample:** {e['debuts']} first starts; the detectable mean is ±{e['q2_mde']:.2f} points "
                f"({e['veterans_as_first']} of them in 2016, where a veteran's last start before 2012 would count).",
                f"- **Q3, the close:** slope of (close − model) on the QB contribution {fmt(e['q3_close_minus_model'])} "
                "(above 0: the close moves more than the model for the same change); slope of (actual − close) on it "
                f"{fmt(e['q3_resid_close'])} (0: the close prices it right). First starts against the close: "
                f"{fmt(e['q3_debut_close'], 2)}.",
                f"- **Q4, who starts:** in {e['q4']['changes']} team-games with a change, the model expected someone "
                f"else {e['q4']['wrong_share']:.0%} of the time; mean absolute residual {e['q4']['mae_wrong']:.1f} "
                f"when it was wrong against {e['q4']['mae_right']:.1f} when right.", ""]
    out += q5(extra["ratings-v3"]["g"], extra["ratings-v3"]["st"])
    REPORT.write_text("\n".join(out) + "\n")
    print(f"wrote {REPORT}")
    print(table)


def q5(g: pd.DataFrame, st: pd.DataFrame) -> list[str]:
    """The biggest QB swings (ratings-v3), with the close-minus-open move where an opener exists."""
    names = {}
    for c in ("exp_qb_name", "actual_qb_name", "prev_qb_name"):
        if c in st:
            names.update(dict(zip(st[c.removesuffix("_name")], st[c])))
    ch = st[st["anticipated"]].merge(g[["game_id", "season", "home", "away", "qb_contrib", "resid", "close_margin"]],
                                     on="game_id", suffixes=("_st", ""))
    ch["team_qb"] = np.where(ch["team"] == ch["home"], 1.0, -1.0) * ch["qb_contrib"]
    # The contribution is the game's (home minus away): name a team's swing only when the other team didn't change.
    both = st[st["change"]].groupby("game_id").size()
    ch = ch[ch["game_id"].map(both).fillna(0) < 2]
    try:
        margins = pd.read_parquet(LOCAL / "ms068_margins.parquet")
        aus = mh.aus_load(margins.rename(columns={"home": "home_team", "away": "away_team"})) \
            .dropna(subset=["game_id"]).drop_duplicates("game_id").set_index("game_id")
        ch["open"] = aus["open_home_spread"].reindex(ch["game_id"]).to_numpy()
    except Exception:  # the spreadsheet is local; without it the move is left out
        ch["open"] = np.nan
    ch["move"] = np.where(ch["team"] == ch["home"], 1.0, -1.0) * (ch["close_margin"] - ch["open"])
    top = ch.reindex(ch["team_qb"].abs().sort_values(ascending=False).index).head(15)
    rows = [{"game": r.game_id, "team": r.team, "starter": names.get(r.actual_qb, r.actual_qb),
             "for": names.get(r.prev_qb, r.prev_qb), "model's QB term (team)": f"{r.team_qb:+.1f}",
             "line move open→close (team)": "–" if not np.isfinite(r.move) else f"{r.move:+.1f}"}
            for r in top.itertuples(index=False)]
    return ["## Q5: the largest anticipated QB swings (ratings-v3)\n",
            "Points of the team's margin the model gave the change; the line's open-to-close move from that team's "
            "side, where an opener exists (news before the open isn't in it). Games where both teams changed "
            "starters are left out, since the model's QB term is the net of the two.\n", M_table(pd.DataFrame(rows)), ""]


def M_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_none_"
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
