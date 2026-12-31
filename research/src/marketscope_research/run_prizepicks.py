"""MS-180: have PrizePicks' lines fallen far enough behind Pinnacle's, 2024? (research/PREREGISTRATION.md Addendum BR). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_prizepicks --coverage            # how many lines each app has by week; no result is read
    STUDY_DATABASE_URL=... python -m marketscope_research.run_prizepicks --out reports/prizepicks-2024.md   # BR-1, once

A pick is judged only where Pinnacle's own line is the same or harder for that side, so its chance is never overstated. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import props_v2 as pv
from . import provenance
from . import run_final_test as ft
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_next_tests import once
from .run_props_v2 import football, load_games

RECORD = ft.RECORD.parent / "prizepicks-2024.json"
APP, BESIDE = "prizepicks", "underdog"
LEAST, BREAK_EVEN, SURE = 0.55, 0.543, 0.57
ONCE = ["game_id", "key", "stat"]
FLEX5 = {5: 10.0, 4: 2.0, 3: 0.4}
READ = ["game_id", "at", "book", "market", "side", "player", "point", "price", "updated"]


def app_lines(d: pd.DataFrame, kickoff: pd.Series, app: str = APP) -> pd.DataFrame:
    """One line per look, player and stat. The apps pay a fixed table, so their quoted prices are ignored. Two lines at once are ambiguous and dropped."""
    d = d[(d["book"].astype(str) == app) & (d["at"] - d["updated"] <= pv.FRESH)]
    d = d.astype({c: str for c in ("game_id", "book", "market", "side", "player")})
    lead = ((d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)).to_numpy(float)
    asked = np.array(api.FANTASY_HOURS, float)
    h = asked[np.abs(lead[:, None] - asked[None, :]).argmin(axis=1)] if len(d) else asked[:0]
    d = d.assign(h=h, stat=d["market"].map(pv.MARKETS), key=[pv.player_key(n) for n in d["player"]])[(np.abs(lead - h) <= 0.5) & (lead > 0)]
    d = d[["game_id", "h", "key", "stat", "point"]].drop_duplicates()
    return d.drop_duplicates(pv.KEY, keep=False).rename(columns={"point": "line"}).astype({"line": float}).reset_index(drop=True)


def picks(lines: pd.DataFrame, q: pd.DataFrame, least: float = LEAST, most: float = 1.01) -> pd.DataFrame:
    """The first look at which a side is worth `least` at a Pinnacle line that is the same or harder for it, once per player and stat."""
    pin = q[q["book"] == pv.SHARP][[*pv.KEY, "line", "p"]].rename(columns={"line": "pin_line"})
    pin = pin.assign(even=(pin["p"] - 0.5).abs()).sort_values(["even", "pin_line"], kind="stable").drop_duplicates(pv.KEY).drop(columns="even")
    m = lines.merge(pin, on=pv.KEY)
    more = m[m["pin_line"] >= m["line"]].assign(side="over", chance=lambda x: x["p"])
    less = m[m["pin_line"] <= m["line"]].assign(side="under", chance=lambda x: 1 - x["p"])
    s = pd.concat([more, less], ignore_index=True)
    s = s[s["chance"].between(least, most, inclusive="left")]
    s = s[~s.duplicated(pv.KEY, keep=False)]
    return s.sort_values("h", ascending=False, kind="stable").drop_duplicates(ONCE).reset_index(drop=True)


def settle(p: pd.DataFrame, actual: pd.DataFrame, q: pd.DataFrame) -> pd.DataFrame:
    """`won` is empty for a push or a player with no result. `close` is Pinnacle's chance at its last look, at the line the pick was judged at."""
    p = p.merge(actual[[*ONCE, "actual"]].drop_duplicates(ONCE), on=ONCE, how="left")
    beat = np.where(p["side"] == "over", p["actual"] - p["line"], p["line"] - p["actual"])
    p["won"] = np.where(np.isnan(beat) | (beat == 0), np.nan, (beat > 0).astype(float))
    p["above"] = p["won"] - BREAK_EVEN
    last = pv.last_sharp(q).rename(columns={"line": "pin_line"})
    p = p.merge(last, on=[*ONCE, "pin_line"], how="left", suffixes=("", "_last"))
    p["close"] = np.where(p["side"] == "over", p["close"], 1 - p["close"])
    return p


def interval(p: pd.DataFrame, col: str) -> evl.Boot | None:
    d = p.dropna(subset=[col])
    return evl.mean_bootstrap(d, col, "game_id") if d["game_id"].nunique() >= 10 else None


def flex(p: pd.DataFrame, week: pd.Series, draws: int = 200, seed: int = 2026) -> tuple[float, int]:
    """Average profit per unit of five flexible picks from five games of one week, drawn at random, and how many weeks had enough."""
    rng, got, weeks = np.random.default_rng(seed), [], 0
    d = p.dropna(subset=["won"])
    for _, w in d.groupby(d["game_id"].map(week)):
        by = [x["won"].to_numpy() for _, x in w.groupby("game_id")]
        if len(by) < 5:
            continue
        weeks += 1
        for _ in range(draws):
            hit = sum(rng.choice(by[i]) for i in rng.choice(len(by), 5, replace=False))
            got.append(FLEX5.get(int(hit), 0.0) - 1)
    return (float(np.mean(got)) if got else float("nan")), weeks


def row(label: str, p: pd.DataFrame) -> list:
    b = interval(p, "won")
    pct = lambda x: "–" if x is None else f"{100 * x.value:.1f}% ({100 * x.low:.1f} to {100 * x.high:.1f})"  # noqa: E731
    return [label, f"{len(p):,}", int(p["won"].notna().sum()), f"{100 * p['chance'].mean():.1f}%" if len(p) else "–", pct(b), pct(interval(p, "close"))]


def report(lines: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, beside: pd.DataFrame, week: pd.Series, commit: str) -> tuple[str, dict]:
    p = settle(picks(lines, q), actual, q)
    b = interval(p, "above")
    passes = bool(b and b.low > 0)
    near, high = (settle(picks(lines, q, *x), actual, q) for x in ((BREAK_EVEN, LEAST), (SURE,)))
    pin = q[q["book"] == pv.SHARP][[*pv.KEY, "line"]].rename(columns={"line": "pin_line"}).drop_duplicates(pv.KEY)
    both = lines.merge(pin, on=pv.KEY)
    gap = (both["line"] - both["pin_line"]).abs()
    profit, weeks = flex(p, week)
    rows = [row("**Worth 55% or more (BR-1)**", p), *(row(f"{k}", x) for k, x in p.groupby("stat")), *(row(f"{h:g} hours before kickoff", x) for h, x in p.groupby("h")),
            *(row(f"{s}", x) for s, x in p.groupby("side")), row("Worth 54.3 to 55%", near), row("Worth 57% or more", high), row("Underdog, worth 55% or more", settle(picks(beside, q), actual, q))]
    shown = "too few to say" if b is None else f"{100 * b.value:+.1f} points ({100 * b.low:+.1f} to {100 * b.high:+.1f})"
    out = "\n".join(["# PrizePicks' lines against Pinnacle's, 2024 (MS-180)", "", f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_prizepicks`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BR. 95% intervals, resampling games. **Analysis, not betting advice. One season that other questions have used: a lead at most.**", "",
        f"**BR-1, wins less the 54.3% that five flexible picks need: {shown} on {int(p['won'].notna().sum()):,} picks. {'It passes' if passes else 'Not proven'}.**", "",
        table(["Picks", "Count", "Decided", "Pinnacle's chance, at least", "Won", "Pinnacle's chance at the last look"], rows), "",
        f"- **Lines both posted:** {len(both):,}, in {both['game_id'].nunique()} games. The same number {100 * (gap == 0).mean():.0f}% of the time; a full unit or more apart {100 * (gap >= 1).mean():.0f}%." if len(both) else "- No line was posted by both.",
        f"- **Five flexible picks from different games of one week, drawn at random:** {100 * profit:+.1f}% per entry on average, over {weeks} weeks." if weeks else "- No week had picks in five games.", "",
        "Only the line above the table is a test. The rest is shown beside it and never claimed. The Odds API calls these apps' prices \"indicative only\"; whether an app changes a payout or refuses an entry isn't in the data.", "",
        "_Results: nflverse (CC-BY 4.0)._", ""])
    return out, {"BR-1": {"passes": passes, "picks": len(p), "decided": int(p["won"].notna().sum()), "above": [b.value, b.low, b.high] if b else None}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if not args.coverage:
        once(RECORD, args.out, ap)
    year = api.FANTASY_SEASON
    d = api.load("fantasy", [year], columns=READ)
    if d.empty:
        ap.error("the fantasy lines haven't been bought and built")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn)
    now = games[games["season"] == year].set_index("game_id")
    lines, beside = (app_lines(d, now["kickoff"], a) for a in (APP, BESIDE))
    if args.coverage:
        for name, x in ((APP, lines), (BESIDE, beside)):
            print(name, x.groupby(x["game_id"].map(now["week"])).size().to_dict())
        return
    q = pv.quotes(api.load("props", [year], columns=READ), now["kickoff"])
    _, actual = football(games)
    out, record = report(lines, q, actual, beside, now["week"], provenance.git_state(ft.REPO)[0])
    RECORD.write_text(json.dumps(record, indent=1))
    args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
