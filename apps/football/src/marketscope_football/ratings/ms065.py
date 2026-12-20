"""MS-065: do usage shares find the skill players who matter better than snap shares do? Runs the design
pre-registered in design_ms065.py -> reports/ms065-usage-shares.md.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms065
"""

from __future__ import annotations

import argparse
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import nflreadpy as nfl
import numpy as np
import pandas as pd

from ..eval import design as ed
from ..eval.run_benchmarks import prepare
from ..schedules import FRANCHISE
from .availability_adj import SNAPS_FROM, absences, load_reserve
from .design import BURN_IN_FROM
from .design_ms065 import HIGH_SHARE, MIN_T, RECENT_GAMES
from .margin_dist import MarginDistribution
from .ms063 import holm, p_two_sided
from .observations import per_season
from .qb import load_injury_status, player_names
from .rosters import load_roster_status
from .study_matrix import OUT_P, ols, paired, predict, v11_matrix

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms065-usage-shares.md"
SEASONS = list(range(2016, 2027))
REF = "ratings-v1.1"
SKILL, RB = {"WR", "TE"}, {"RB", "FB"}


def load_usage(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """game_id, team, player (gsis), group (skill or rb), share: a WR/TE's share of the team's targets,
    an RB's share of the team's carries plus targets (nflverse weekly player stats)."""
    def fetch(s):
        d = nfl.load_player_stats([s]).select("game_id", "team", "player_id", "position", "targets",
                                              "carries").to_pandas()
        d["team"] = d["team"].map(lambda t: FRANCHISE.get(t, t))
        d[["targets", "carries"]] = d[["targets", "carries"]].fillna(0)
        tot = d.groupby(["game_id", "team"]).agg(t=("targets", "sum"), c=("carries", "sum"))
        d = d.join(tot, on=["game_id", "team"])
        skill = d[d["position"].isin(SKILL)]
        rb = d[d["position"].isin(RB)]
        out = pd.concat([
            pd.DataFrame({"game_id": skill["game_id"], "team": skill["team"], "player": skill["player_id"],
                          "group": "skill", "share": (skill["targets"] / skill["t"].where(skill["t"] > 0)).fillna(0.0)}),
            pd.DataFrame({"game_id": rb["game_id"], "team": rb["team"], "player": rb["player_id"], "group": "rb",
                          "share": ((rb["carries"] + rb["targets"]) / (rb["t"] + rb["c"]).where(rb["t"] + rb["c"] > 0)).fillna(0.0)}),
        ])
        return out.dropna(subset=["player"]).drop_duplicates(["game_id", "player"])
    return per_season("usage", seasons, fetch, refresh)


def usage_absences(games: pd.DataFrame, last: int, detail: list | None = None) -> pd.DataFrame:
    """v1.1's availability layer (same window, P(miss), reserve and departure checks) on usage shares."""
    seasons = list(range(SNAPS_FROM, last + 1))
    g = games[games["season"] >= SNAPS_FROM]
    return absences(g, load_usage(seasons), load_injury_status(list(range(BURN_IN_FROM, last + 1))),
                    load_reserve(seasons), recent=RECENT_GAMES, rosters=load_roster_status(seasons), detail=detail)


def fmt(r: pd.Series, k: str, d: int) -> str:
    return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    X, _, params = v11_matrix(games, sigma, SEASONS)
    layer = params["game"]
    base = list(layer["w"])
    md = params["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    tune0 = X[X["season"].isin(ed.TUNING_SEASONS)]
    b0, se0 = ols(tune0, base)
    assert np.allclose(b0, [layer["w"][c] for c in base] + [layer["c"]], rtol=1e-3, atol=1e-3)

    last = int(games["season"].max())
    det: list[dict] = []
    ua = usage_absences(games, last, det).set_index(["game_id", "team"])
    g = games.set_index("game_id").loc[X.index]
    zero = {"avail_skill": 0.0, "avail_rb": 0.0}
    t = ua[["avail_skill", "avail_rb"]].to_dict("index")
    h = pd.DataFrame([t.get((gid, x), zero) for gid, x in zip(g.index, g["home"])], index=X.index)
    a = pd.DataFrame([t.get((gid, x), zero) for gid, x in zip(g.index, g["away"])], index=X.index)
    d = h - a
    X = X.assign(avail_skill_q=d["avail_skill"], avail_rb_q=d["avail_rb"])
    tune, val = X[X["season"].isin(ed.TUNING_SEASONS)], X[X["season"].isin(ed.VALIDATION_SEASONS)]

    def score(cols, beta, frame, name):
        return paired(predict(frame, base, b0, REF, dist, sigma), predict(frame, cols, beta, name, dist, sigma), REF)

    q_cols = [c if c != "avail_skill" else "avail_skill_q" for c in base]
    bq, seq = ols(tune, q_cols)
    iq = q_cols.index("avail_skill_q")
    r_cols = base + ["avail_rb_q"]
    br, ser = ols(tune, r_cols)
    ir = len(base)
    t_r = br[ir] / ser[ir]
    t_q, t_snap = bq[iq] / seq[iq], b0[base.index("avail_skill")] / se0[base.index("avail_skill")]
    res = {}
    for label, seasons in (("val", ed.VALIDATION_SEASONS), ("seen", (2025,)), ("retro", (2026,))):
        f = X[X["season"].isin(seasons)]
        res[label] = (score(q_cols, bq, f, "Q"), score(r_cols, br, f, "R"))
    keep_q = bool(res["val"][0]["d_margin_mae"] <= 0 and res["val"][0]["d_log_loss"] <= 0)
    keep_r = bool(t_r <= -MIN_T and res["val"][1]["d_margin_mae"] <= 0 and res["val"][1]["d_log_loss"] <= 0)
    adj = holm({"Q": p_two_sided(t_q), "R": p_two_sided(t_r)})

    # Games with a high-usage receiver out (reported).
    dd = pd.DataFrame(det)
    hi = dd[(dd["group"] == "skill") & (dd["share"] >= HIGH_SHARE) & (dd["p_miss"] >= OUT_P)]
    hi_games = sorted(set(hi["game_id"]) & set(val.index))
    sub = score(q_cols, bq, val.loc[hi_games], "Q") if len(hi_games) >= 5 else None

    # Illustration: value when playing for 2026's receivers out of the upcoming games, by snaps and by targets.
    illus = illustration(games, bq[iq], b0[base.index("avail_skill")])

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    L = ["# MS-065: usage shares for skill players", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in `ratings/design_ms065.py` "
         "(merged before any feature was computed). Model estimates, not betting advice._", "",
         "## Result", "",
         f"- **Q, receivers by target share instead of snap share: {'passes' if keep_q else 'does not pass'}.** 2023–24 vs "
         f"ratings-v1.1: Δ margin MAE {fmt(res['val'][0], 'margin_mae', 3)}, Δ log loss {fmt(res['val'][0], 'log_loss', 4)}.",
         f"- **R, running backs by touch share (added): {'passes' if keep_r else 'does not pass'}.** 2016–22 coefficient "
         f"{br[ir]:+.2f} (t {t_r:+.1f}, needs ≤ −{MIN_T:g}); 2023–24 Δ margin MAE {fmt(res['val'][1], 'margin_mae', 3)}, "
         f"Δ log loss {fmt(res['val'][1], 'log_loss', 4)}.", "",
         "## In-sample (2016–22)", "",
         "| Feature | Weight (pts per starter-equivalent) | HC1 t | Holm p |", "|---|---|---|---|",
         f"| WR/TE by snap share (ratings-v1.1) | {b0[base.index('avail_skill')]:+.2f} | {t_snap:+.1f} | – |",
         f"| WR/TE by target share (Q) | {bq[iq]:+.2f} | {t_q:+.1f} | {adj['Q']:.3f} |",
         f"| RB by touch share (R, added) | {br[ir]:+.2f} | {t_r:+.1f} | {adj['R']:.3f} |", "",
         "A target share of 1 would be a receiver who gets every target, so the weights are not on the same scale as "
         "snap shares (a full-time receiver plays about 90% of snaps but sees about 20–25% of targets).", "",
         "## Out of sample and labelled seasons", "",
         "| Seasons | Q: Δ margin MAE | Q: Δ log loss | R: Δ margin MAE | R: Δ log loss |", "|---|---|---|---|---|"]
    for label, name in (("val", "2023–24 (the rule)"), ("seen", "2025 (seen)"), ("retro", "2026 to date (retrospective)")):
        q, r = res[label]
        L.append(f"| {name} | {fmt(q, 'margin_mae', 3)} | {fmt(q, 'log_loss', 4)} | {fmt(r, 'margin_mae', 3)} | "
                 f"{fmt(r, 'log_loss', 4)} |")
    if sub is not None:
        L += ["", f"Q in the 2023–24 games where either team has a WR/TE with a recent target share ≥ {HIGH_SHARE:.0%} out "
                  f"({len(hi_games)} games): Δ margin MAE {fmt(sub, 'margin_mae', 3)}, Δ log loss {fmt(sub, 'log_loss', 4)}."]
    L += ["", "## Illustration: what each measure says a missing receiver is worth (2026, not a test)", "",
          "Value when playing = weight × his share over his last three games played. v1.1 uses snaps; Q uses targets.", "",
          *illus, ""]
    args.out.write_text("\n".join(L))
    print("\n".join(L[:12]))


def illustration(games: pd.DataFrame, w_q: float, w_snap: float) -> list[str]:
    from .availability_adj import load_snaps
    from .availability_view import load_roster_detail

    season = int(games["season"].max())
    det = load_roster_detail([season])
    last_week = int(det["week"].max())
    out = det[(det["week"] == last_week) & (det["status"] == "RES") & det["position"].isin(SKILL)]
    usage = load_usage([season])
    snaps = load_snaps([season])
    k = games.set_index("game_id")["kickoff_utc"]
    names = player_names()
    rows = []
    for r in out.itertuples(index=False):
        u = usage[(usage["player"] == r.gsis_id) & (usage["team"] == r.team)].assign(k=lambda x: x["game_id"].map(k))
        s = snaps[(snaps["player"] == r.gsis_id) & (snaps["team"] == r.team) & (snaps["share"] > 0)].assign(
            k=lambda x: x["game_id"].map(k))
        if u.empty or s.empty:
            continue
        tq = float(u.sort_values("k")["share"].tail(3).mean())
        ts = float(s.sort_values("k")["share"].tail(3).mean())
        rows.append((names.get(r.gsis_id, r.name), r.team, r.position, ts, abs(w_snap) * ts, tq, abs(w_q) * tq))
    rows.sort(key=lambda x: -x[6])
    L = ["| Player | Team | Pos | Snap share | Value by snaps (pts) | Target share | Value by targets (pts) |",
         "|---|---|---|---|---|---|---|"]
    for n, t, p, ts, vs, tq, vq in rows[:12]:
        L.append(f"| {n} | {t} | {p} | {ts:.0%} | {vs:.2f} | {tq:.0%} | {vq:.2f} |")
    if not rows:
        L.append("| – | – | – | – | – | – | – |")
    return L if not math.isnan(w_q) else []


if __name__ == "__main__":
    main()
