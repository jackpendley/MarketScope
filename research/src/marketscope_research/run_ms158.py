"""MS-158 runner (design_ms158.py with Amendment A, design_ms158a.py): the market's price of a player, timed on the
paid price history. Read-only; local inputs only; no price is written anywhere (the report shows slopes and counts).

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.value_history
    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms158
    cd research && PYTHONPATH=src .venv/bin/python -m marketscope_research.run_ms158

Inputs: fixtures/model/local/ms158_news.parquet; the paid main pull 2020-24 (lake.theoddsapi.load, which refuses the
sealed seasons); ratings-v1.1's margin distribution (apps/web/lib/generated/margin-distributions.json).
Output: reports/ms158-timed-player-price.md.
"""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms068 as M
from .lake import theoddsapi as oddsapi

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / "fixtures" / "model" / "local"
REPORT = ROOT / "research" / "reports" / "ms158-timed-player-price.md"
RATINGS = ROOT / "apps" / "football" / "src" / "marketscope_football" / "ratings"
DIST = ROOT / "apps" / "web" / "lib" / "generated" / "margin-distributions.json"


def _design(name: str):
    spec = importlib.util.spec_from_file_location(name, RATINGS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


D = _design("design_ms158")


class FairMargin:
    """No-vig home cover probability at a home line -> the fair home margin, through ratings-v1.1's margin
    distribution (pushes excluded), by interpolation on a fine grid of margins for each half-point line."""

    def __init__(self, version: str = "ratings-v1.1", step: float = 0.02):
        doc = json.loads(DIST.read_text())
        d, kmax, sup = doc["versions"][version], doc["keyMax"], doc["support"]
        self.k = np.arange(-sup, sup + 1)
        w = np.ones(len(self.k))
        inside = np.abs(self.k) <= kmax
        w[inside] = np.asarray(d["weights"])[np.abs(self.k[inside])]
        self.w, self.scale = w, d["scale"]
        self.grid = np.arange(-45.0, 45.0 + step, step)
        z = (self.k[None, :] - self.grid[:, None]) / self.scale
        p = np.exp(-0.5 * z ** 2) * self.w[None, :]
        self.pmf = p / p.sum(axis=1, keepdims=True)
        self.curves: dict[float, np.ndarray] = {}

    def curve(self, line: float) -> np.ndarray:
        if line not in self.curves:
            win = self.pmf[:, self.k + line > 0].sum(axis=1)
            push = self.pmf[:, self.k + line == 0].sum(axis=1)
            self.curves[line] = win / (1 - push)
        return self.curves[line]

    def margin(self, p: float, line: float) -> float:
        c = self.curve(float(line))
        return float(np.interp(p, c, self.grid)) if c[0] <= p <= c[-1] else math.nan


def snapshots(book: str, seasons, fm: FairMargin) -> pd.DataFrame:
    """Per (game, snapshot): the home line, the no-vig home share at it and its fair margin (A1)."""
    cols = ["game_id", "at", "commence", "book", "market", "side", "point", "price"]
    out = []
    for s in seasons:
        d = oddsapi.load("main", [s], columns=cols)
        d = d[(d["book"] == book) & (d["market"] == "spreads") & d["side"].isin(["HOME", "AWAY"])]
        d = d[d["at"] < d["commence"]]
        w = d.pivot_table(index=["game_id", "at"], columns="side", values=["point", "price"], aggfunc="last",
                          observed=True)
        w.columns = [f"{a}_{b}" for a, b in w.columns]
        w = w.dropna().reset_index()
        w = w[(w["point_HOME"] + w["point_AWAY"]).abs() < 1e-6]
        inv_h, inv_a = 1 / w["price_HOME"], 1 / w["price_AWAY"]
        w["p_home"] = inv_h / (inv_h + inv_a)
        w["line"] = w["point_HOME"].astype(float)
        w["fair"] = [fm.margin(p, ln) for p, ln in zip(w["p_home"], w["line"])]
        out.append(w[["game_id", "at", "line", "fair"]].assign(season=s))
    x = pd.concat(out, ignore_index=True)
    x["game_id"] = x["game_id"].astype(str)
    return x.sort_values(["game_id", "at"])


def at_time(snaps: pd.DataFrame, times: pd.Series, fixed: pd.Series | None = None) -> pd.Series:
    """Fair margin of each game's latest snapshot at or before its time (within STALE_MINUTES); with `fixed`, only
    snapshots at that game's fixed line count (the registered version, reported)."""
    t = pd.DataFrame({"game_id": times.index, "t": times.to_numpy()}).dropna()
    t["t"] = pd.to_datetime(t["t"], utc=True).astype("datetime64[ms, UTC]")
    s = snaps if fixed is None else snaps[snaps["line"] == snaps["game_id"].map(fixed)]
    s = s.dropna(subset=["fair"])[["game_id", "at", "fair"]].sort_values("at")
    m = pd.merge_asof(t.sort_values("t"), s, left_on="t", right_on="at", by="game_id", direction="backward")
    m.loc[(m["t"] - m["at"]) > pd.Timedelta(minutes=D.STALE_MINUTES), "fair"] = np.nan
    return m.set_index("game_id")["fair"].reindex(times.index)


def moves(news: pd.DataFrame, snaps: pd.DataFrame) -> pd.DataFrame:
    g = news.set_index("game_id").copy()
    first = snaps.groupby("game_id")["at"].min()
    last = snaps.groupby("game_id")["at"].max()
    g = g[g.index.isin(first.index)]
    kick = pd.to_datetime(g["kickoff_utc"], utc=True)
    rt = pd.to_datetime(g["report_time"], utc=True)
    times = {"open": first.reindex(g.index), "pre_report": rt - pd.Timedelta(minutes=D.REPORT_LEAD_MINUTES),
             "post_report": rt + pd.Timedelta(minutes=D.REPORT_AFTER_MINUTES),
             "pre_inactives": kick - pd.Timedelta(minutes=D.INACTIVES_LEAD_MINUTES), "close": last.reindex(g.index)}
    fair = {k: at_time(snaps, v) for k, v in times.items()}
    opening = snaps.sort_values("at").groupby("game_id")["line"].first()
    fixed = {k: at_time(snaps, times[k], opening) for k in ("open", "close")}
    g["move_total"] = fair["close"] - fair["open"]
    g["move_A"] = fair["pre_report"] - fair["open"]
    g["move_B"] = fair["post_report"] - fair["pre_report"]
    g["move_C"] = fair["pre_inactives"] - fair["post_report"]
    g["move_D"] = fair["close"] - fair["pre_inactives"]
    g["move_total_fixed"] = fixed["close"] - fixed["open"]
    return g.reset_index()


def slope(d: pd.DataFrame, y: str, x: str) -> float:
    d = d[[x, y]].dropna()
    return M.ols_slope(d[x].to_numpy(float), d[y].to_numpy(float)) if len(d) > 10 else math.nan


def boot(df: pd.DataFrame, y: str, x: str) -> dict:
    d = df[[x, y, "season"]].dropna()
    point = slope(d, y, x)
    rng = np.random.default_rng(D.SEED)
    n = len(d)
    draws = np.array([slope(d.iloc[rng.integers(0, n, n)], y, x) for _ in range(D.BOOTSTRAP)]) if n > 10 else np.array([])
    draws = draws[np.isfinite(draws)]
    if not len(draws):
        return {"value": point, "lo": math.nan, "hi": math.nan, "p": math.nan, "n": n}
    lo, hi = np.percentile(draws, [2.5, 97.5])
    p = min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean()))
    return {"value": point, "lo": float(lo), "hi": float(hi), "p": float(p), "n": n}


def fmt(r: dict) -> str:
    return "–" if not np.isfinite(r["value"]) else f"{r['value']:+.3f} ({r['lo']:+.3f} to {r['hi']:+.3f}), {r['n']} games"


def table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main() -> None:
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    news = pd.read_parquet(LOCAL / "ms158_news.parquet")
    news["game_id"] = news["game_id"].astype(str)
    fm = FairMargin()
    g = moves(news, snapshots(D.BOOK, D.SEASONS, fm))
    retail = moves(news, snapshots(D.BOOK_RETAIL, D.SEASONS, fm))
    disc, conf = g[g["season"].isin(D.DISCOVERY)], g[g["season"].isin(D.CONFIRMATION)]
    res = {"M1": (boot(disc, "move_total", "N"), boot(conf, "move_total", "N")),
           "M2": (boot(disc, "move_D", "N_inactive"), boot(conf, "move_D", "N_inactive"))}
    adj = M.holm({k: v[0]["p"] for k, v in res.items()})
    rows = []
    for k, (dr, cr) in res.items():
        claim = (adj[k] <= D.FAMILY_ALPHA and dr["lo"] * dr["hi"] > 0 and np.sign(cr["value"]) == np.sign(dr["value"])
                 and cr["lo"] * cr["hi"] > 0)
        rows.append({"rule": k, "discovery b (2020–22)": fmt(dr), "Holm p": f"{adj[k]:.3f}",
                     "confirmation b (2023–24)": fmt(cr), "market scale −b": f"{-cr['value']:.2f}",
                     "1 inside?": "yes" if cr["lo"] <= -1 <= cr["hi"] else "no", "claim": "yes" if claim else "no"})
    allg = g[g["season"].isin(D.SEASONS)]
    total = slope(allg, "move_total", "N")
    windows = []
    for w, label in (("A", "open → final report"), ("B", "final report (−30 min to +3 h)"),
                     ("C", "weekend, to 100 min before kickoff"), ("D", "inactive list, last 100 minutes")):
        b = boot(allg, f"move_{w}", "N")
        windows.append({"window": label, "slope on N (2020–24)": fmt(b),
                        "share of open-to-close": "–" if not np.isfinite(total) or total == 0
                        else f"{b['value'] / total:.0%}"})
    rob = [("Pinnacle, 2020–24 pooled", boot(allg, "move_total", "N")),
           ("DraftKings, 2020–24 pooled", boot(retail, "move_total", "N")),
           ("without QB news", boot(allg.assign(N=allg["N"] - allg["N_qb"]), "move_total", "N")),
           (f"N capped at ±{D.NEWS_CAP:g}", boot(allg.assign(N=allg["N"].clip(-D.NEWS_CAP, D.NEWS_CAP)), "move_total", "N")),
           ("2020–21 (10–20 minute snapshots)", boot(g[g["season"] <= 2021], "move_total", "N")),
           ("2022–24 (15-minute snapshots)", boot(g[g["season"] >= 2022], "move_total", "N")),
           ("registered fixed line, games keeping it (labeled)", boot(allg, "move_total_fixed", "N")),
           ("inactive list: DraftKings", boot(retail, "move_D", "N_inactive"))]
    kept = {w: int(allg[f"move_{w}"].notna().sum()) for w in ("total", "A", "B", "C", "D", "total_fixed")}
    out = ["# MS-158: the market's price of a player, timed\n",
           f"_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms158.py` (0a07bbf) with "
           f"Amendment A (`design_ms158a.py`) before any move was computed. Code {code}. Pinnacle's fair home margin "
           "from each snapshot's line and no-vig price (The Odds API paid history, 2020–24, local; no price is shown). "
           "Values: MS-106 via MS-114's value history. Model estimates._\n",
           "## Rules\n",
           "- **M1:** the open-to-close move against MS-114's news N (value lost since the previous game, home minus "
           "away). A market that prices players as our values do has b = −1; the opener is Sunday evening, after the "
           "previous game, so news from that game already known then is in the opener.",
           "- **M2:** the move in the last 100 minutes against the surprise the inactive list resolves (inactive minus "
           "the final report's P(miss), times value).\n", table(pd.DataFrame(rows)), "",
           "## Where the week's news is priced (reported)\n", table(pd.DataFrame(windows)), "",
           "## Robustness (b on the open-to-close move; M2's row on the inactive window)\n",
           table(pd.DataFrame({"variant": [r[0] for r in rob], "b": [fmt(r[1]) for r in rob]})), "",
           f"Games with a move: open to close {kept['total']}, A {kept['A']}, B {kept['B']}, C {kept['C']}, "
           f"D {kept['D']}; at the fixed opening line {kept['total_fixed']}. A window is missing when the book had no "
           f"snapshot in the {D.STALE_MINUTES} minutes before its boundary or no report time exists.\n"]
    REPORT.write_text("\n".join(out) + "\n")
    print(f"wrote {REPORT}")
    print(table(pd.DataFrame(rows)))


if __name__ == "__main__":
    main()
