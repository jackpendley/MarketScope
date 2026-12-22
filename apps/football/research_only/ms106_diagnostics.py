"""MS-106 diagnostics: why the site's player values rank the players Jack questioned where they do (exploratory,
research only; run before MS-106 was designed, 2026-12-22). Nothing here is a registered result.

For each named player it breaks the site's forecast value (MS-067b, ADR-093) into its parts as of 2026-12-22 12:00 UTC:
the frozen 2023-25 window value (c1), the box-score model's value from the last 365 days (c2), the blend weight
w = n / (n + 400), the group's replacement level, and the plays per game that turn a per-play value into points per
game. It also shows 2026 weekly snap shares (PFR snap counts) for the role questions, and the box-score rates the
model read, unshrunk.

    cd apps/football && PYTHONPATH=src .venv/bin/python research_only/ms106_diagnostics.py
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_football.eval.run_benchmarks import prepare
from marketscope_football.ratings.design_ms067 import PRIOR_PLAYS
from marketscope_football.ratings.ms067 import FEATURES, feature_frame, game_stats, predict_spm, window_sums
from marketscope_football.ratings.player_data import snap_counts
from marketscope_football.ratings.player_value import player_positions
from marketscope_football.ratings.player_values_v1_4 import _models_from, load
from marketscope_football.ratings.qb import player_names

NOW = pd.Timestamp(datetime(2026, 12, 22, 12, tzinfo=timezone.utc))
OUT = Path(__file__).resolve().parents[1] / "reports" / "ms106-diagnostics.md"
NAMED = ["Jaxson Dart", "Malik Willis", "Kyren Williams", "Blake Corum", "Emmett Johnson", "Kenneth Walker III",
         "Audric Estime", "Kenny Gainwell", "Ty Johnson", "Samaje Perine", "Ray Davis", "James Cook", "Jahmyr Gibbs",
         "Alec Pierce", "Darnell Washington", "Dalton Kincaid", "Trey McBride", "Brock Bowers", "Isaiah Likely",
         "Tucker Kraft", "Trent Williams", "Quenton Nelson", "Penei Sewell", "O'Cyrus Torrence", "Graham Barton",
         "Patrick Mahomes", "Josh Allen"]
ROLE = [["Kyren Williams", "Blake Corum"], ["Alec Pierce"], ["Jaxson Dart"], ["Darnell Washington"],
        ["Emmett Johnson", "Kenneth Walker III"], ["Ray Davis", "Ty Johnson", "James Cook"]]


def table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(lines)


def main() -> None:
    games, _, _ = prepare()
    pos, names = player_positions(), player_names()
    inv: dict[str, list[str]] = {}
    for k, v in names.items():
        inv.setdefault(v, []).append(k)
    ids = [i for n in NAMED for i in inv.get(n, []) if pos.get(i) in FEATURES]
    gs = game_stats([2025, 2026], games)
    entry = load()["seasons"]["2026"]
    c1, reps, models = entry["c1"], entry["replacement"], _models_from(entry["spm"])
    q = pd.DataFrame({"player": ids, "kickoff": NOW})
    qq = q.assign(group=q["player"].map(pos)).join(window_sums(gs, q))
    qq = qq[qq["plays"] > 0]
    c2 = predict_spm(models, feature_frame(qq, pos).assign(season=2026)).reindex(qq.index)
    cur = gs[(gs["season"] == 2026) & (gs["plays"] > 0)].groupby("player").agg(g=("game_id", "nunique"),
                                                                                 p=("plays", "sum"))
    rows = []
    for i, r in qq.iterrows():
        n, c1v, c2v, rep = r["plays"], c1.get(r["player"], np.nan), c2[i], reps.get(r["group"], 0.0)
        w = n / (n + PRIOR_PLAYS)
        v = w * c2v + (1 - w) * c1v if np.isfinite(c1v) and np.isfinite(c2v) else (c2v if np.isfinite(c2v) else c1v)
        per_game = n / r["games"] if r["games"] else 0.0
        rows.append({"player": names[r["player"]], "group": r["group"], "snaps 365d": int(n),
                     "games 365d": int(r["games"]), "games 2026": int(cur["g"].get(r["player"], 0)),
                     "snaps 2026": int(cur["p"].get(r["player"], 0)), "c1 window": f"{c1v:+.4f}" if np.isfinite(c1v) else "none",
                     "c2 box score": f"{c2v:+.4f}", "w": f"{w:.2f}", "blend": f"{v:+.4f}",
                     "replacement": f"{rep:+.4f}", "plays/game": f"{per_game:.1f}",
                     "points/game": f"{(v - rep) * per_game:+.2f}"})
    feats = feature_frame(qq, pos)
    rates = []
    for g in ("QB", "RB", "TE", "WR"):
        sub = feats[feats["group"] == g]
        cols = [f for f, _, _ in FEATURES[g]]
        for r in sub.itertuples(index=False):
            d = r._asdict()
            rates.append({"player": names[d["player"]], "group": g, "snaps 365d": int(d["plays"]),
                          **{c: f"{d[c]:.3f}" for c in cols if c in d and d[c] == d[c]}})
    sc = snap_counts([2026])
    sc["week"] = sc["game_id"].str[5:7].astype(int)
    tp = sc.groupby(["game_id", "team"])["offense_snaps"].transform("max")
    sc["pct"] = (100 * sc["offense_snaps"] / tp).round(0)
    role = []
    for grp in ROLE:
        pid = [i for n in grp for i in inv.get(n, [])]
        t = sc[sc["player"].isin(pid)].assign(player=lambda x: x["player"].map(names))
        role.append(table(t.pivot_table(index="player", columns="week", values="pct").fillna("–")
                          .astype(object).reset_index()))
    text = f"""# MS-106 diagnostics: the site's player values, taken apart

_Exploratory, research only (`research_only/ms106_diagnostics.py`), run before MS-106 was designed. Values as of
{NOW:%Y-%m-%d %H:%M} UTC from MS-067b's forecast value (ADR-093), the number the `/players` board ranks._

## How a forecast value is built

points per game = (blend − replacement) × plays per game, where blend = w × c2 + (1 − w) × c1, w = n / (n + 400),
n = snaps in the last 365 days, c1 = the frozen 2023–25 lineup value, c2 = the box-score model's value from the last
365 days' rates (unshrunk), and plays per game = snaps / games over the same 365 days.

{table(pd.DataFrame(rows))}

## Box-score rates the model read (last 365 days, not shrunk for sample size)

{table(pd.DataFrame(rates).fillna(""))}

## 2026 offensive snap share by week (%)

{chr(10).join(role)}

## What this shows

1. **Small samples go in raw.** A rate from 76 snaps (Dart) or a few dozen targets (Ty Johnson's receiving EPA per
   target) enters the box-score model as if it were a full season's.
2. **The window value ignores its own sample size.** Willis's +0.046 per play comes from a few hundred backup snaps
   in 2023–25 and still gets 42% weight against 560 snaps of below-average 2026 play.
3. **Role is a 365-day average.** Plays per game mixes late 2025 with 2026, so Kyren Williams keeps his 2025 role
   after Corum took most snaps (74–83% in weeks 12–15), and Pierce's "5 games" are 3 from 2025 and 2 from 2026.
4. **One EPA plus-minus spreads shared credit.** Linemen who play every snap with the same quarterback share his
   value, so whole lines rank together (Buffalo, Tampa Bay, the Rams); it is also why quarterback values are
   compressed about 2.8× (ADR-093).
5. **Blocking isn't measured.** The tight-end box-score model reads receiving only (Washington's c2 is +0.0004),
   and nothing individual reaches linemen beyond snap share and a team pressure split.
6. **The board ranks per game when playing.** A player with 2 games this season ranks beside one with 14.
"""
    OUT.write_text(text)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
