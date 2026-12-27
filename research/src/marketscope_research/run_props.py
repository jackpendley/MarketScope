"""MS-096: player props on free history, 2026 (research/PREREGISTRATION.md Addendum AE). Reads the local prop
histories (lake/props.py), nflverse weekly player stats, and the database read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_props --phase discovery \
        --out reports/props-discovery.md

Analysis, not betting advice. Reports carry summaries, never prices.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import evaluation as evl
from . import props, provenance, results
from .data import _frame, connect
from .lake import props as prop_store
from .lake import store
from .run_arizona_value import NAMES, boot, frame, pct, summary_row
from .run_football_studies import table

NEEDED = {"AE-1": 34, "AE-2": 3062}
MAX_UNSCORED = 0.40
THRESHOLDS = (0.01, 0.03, 0.05)
STATS_URL = "https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_2026.parquet"
STAT_NAMES = {"receptions": "Receptions", "receiving_yards": "Receiving yards", "rushing_yards": "Rushing yards",
              "passing_yards": "Passing yards"}


def study_fixture(job: tuple[str, pd.Timestamp]) -> dict:
    fixture, kickoff = job
    d = pd.read_parquet(prop_store.directory() / f"fixture={fixture}.parquet")
    p = props.Props(d)
    out: dict = {"fixture": fixture, "kickoff": kickoff, "books": sorted(d["book"].unique()), "props": len(p.quotes)}
    out["AE-1"], out["errors"] = props.crossed(p, kickoff)
    for e in THRESHOLDS:
        out[f"edge {e:.0%}"] = props.crossed(p, kickoff, e)[0]
    out["AE-2"] = props.unders(p, kickoff)
    return out


def player_stats() -> tuple[pd.DataFrame, Path]:
    path = store.lake_dir().parents[2] / "nflverse" / "local" / "stats_player_week_2026.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(STATS_URL, path)
    return pd.read_parquet(path), path


def verdict(phase: str, b: evl.Boot | None, needed: int, unscored: float = 0.0) -> str:
    if b is None or b.n < needed:
        return f"inconclusive: {0 if b is None else b.n} positions, fewer than the {needed} it needs"
    if unscored > MAX_UNSCORED:
        return f"inconclusive: {unscored:.0%} of positions have no sharp price at the close"
    if phase == "discovery":
        return "**passes discovery**" if b.low > 0 else "**fails discovery**" + (
            " (the interval lies below 0)" if b.high < 0 else "")
    return "**claim**" if b.low > 0 else "no claim"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("discovery", "confirmation"), required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    man = store.read_manifest(store.lake_dir())
    man["kickoff"] = pd.to_datetime(man["kickoff"], utc=True)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = _frame(conn, """SELECT game_id, event_id::text, week, game_type, home_score IS NOT NULL AS final
                                FROM nfl_games WHERE season = 2026 AND event_id IS NOT NULL""")
        snaps = _frame(conn, """SELECT game_id, player AS player_name, offense_snaps + defense_snaps + st_snaps AS snaps
                                FROM nfl_player_game_snaps WHERE season = 2026""")
    if args.phase == "confirmation" and not (games["game_type"].eq("SB") & games["final"]).any():
        raise SystemExit("Confirmation runs once, after the last game (Addendum AE).")
    man = man.merge(games, on="event_id")
    early = (man["week"] <= 9) & (man["game_type"] == "REG")
    man = man[early if args.phase == "discovery" else ~early].sort_values("kickoff")
    lacking = [f for f in man["fixture_id"] if not (prop_store.directory() / f"fixture={f}.parquet").exists()]
    if lacking:
        raise SystemExit(f"{len(lacking)} games have no prop file; run marketscope_research.lake.props first.")

    with ProcessPoolExecutor(6) as ex:
        runs = list(ex.map(study_fixture, list(man[["fixture_id", "kickoff"]].itertuples(index=False, name=None))))

    stats, stats_path = player_stats()
    actual = props.results(stats, snaps)
    listing = json.loads((store.lake_dir().parent / "v4_players_sport14.json").read_text())["participants"]
    names = {str(x["playerId"]): x["playerName"] for t in listing.values() for x in t["players"]}
    game_id = man.set_index("fixture_id")["game_id"]
    snapped = {(r.game_id, props.name_key(r.player_name)) for r in snaps.itertuples() if r.snaps == 0}

    def grade(d: pd.DataFrame) -> tuple[pd.DataFrame, Counter]:
        got, why = [], Counter()
        for r in d.itertuples():
            name = names.get(r.player_id)
            key = (game_id[r.event_id], props.name_key(name)) if name else None
            a = actual.get(key) if key else None
            why["graded" if a else "no name" if name is None else "did not play" if key in snapped else "not matched"] += 1
            got.append(a[r.stat] if a else None)
        return d.assign(actual=got), why

    record, parts, verdicts = {}, [], {}

    # AE-1
    d, why = grade(frame(runs, "AE-1"))
    b, scored = boot(d), d.dropna(subset=["value"])
    unscored = 1 - len(scored) / len(d) if len(d) else 0.0
    verdicts["AE-1"] = verdict(args.phase, b, NEEDED["AE-1"], unscored)
    known = d.dropna(subset=["actual"])
    real = boot(known.assign(value=[props.profit(r.side, r.line, r.price, r.actual) for r in known.itertuples()]))
    rows = [summary_row("**All (registered)**", d)]
    rows += [summary_row(STAT_NAMES[k], x) for k, x in d.groupby("stat")]
    rows += [summary_row(k.capitalize(), x) for k, x in d.groupby("side")]
    rows += [summary_row(NAMES[k], x) for k, x in d.groupby("book")]
    rows += [summary_row(f"{h} h before", d[d["h"] == h]) for h in props.HORIZONS]
    rows += [summary_row(f"Minimum value {e:.0%}", frame(runs, f"edge {e:.0%}")) for e in THRESHOLDS]
    other = d.dropna(subset=["retail"])
    three = other[other["retail_books"] >= 3]
    parts += ["## AE-1: crossed prop prices", "",
              f"**Result:** {verdicts['AE-1']}. Mean value at the close {pct(b)} over {len(scored)} positions in "
              f"{scored['event_id'].nunique()} games.", "",
              table(rows, ["Positions", "Count", "Games", "Value at the decision", "Value at the close (95%)"]), "",
              f"- **Left out:** {len(d) - len(scored)} positions ({unscored:.0%}) whose line no sharp book quoted at the "
              f"close; {sum(x['errors'] for x in runs)} prices worth more than 10%, treated as errors.",
              f"- **How long prices stood:** median {d['stood'].median():.1f} hours before the decision and "
              f"{d['stands'].median():.1f} hours after it.",
              f"- **Actual results, never a claim:** {pct(real)} per unit over {len(known)} graded positions.",
              f"- **Did the sharp price just stand still? (post hoc)** No: it had changed by the close for "
              f"{int(scored['moved'].sum())} of {len(scored)} positions, worth {pct(boot(scored[scored['moved']]))}.",
              f"- **What the other retail books said at the close (post hoc):** {pct(boot(other.assign(value=other['retail'])))} "
              f"over {len(other)} positions; {pct(boot(three.assign(value=three['retail'])))} over the {len(three)} with at "
              "least three other books.",
              f"- **Noise found:** {100 * float((scored['value'] - scored['value_d']).std()):.1f}% per position from "
              "decision to close.", ""]

    # AE-2
    u, uwhy = grade(frame(runs, "AE-2"))
    g = u.dropna(subset=["actual"])

    def side(x: pd.DataFrame, s: str) -> evl.Boot | None:
        x = x.dropna(subset=[s])
        return boot(x.assign(value=[props.profit(s, r.line, getattr(r, s), r.actual) for r in x.itertuples()]))

    bu = side(g, "under")
    verdicts["AE-2"] = verdict(args.phase, bu, NEEDED["AE-2"])
    groups = [("**All (registered: unders)**", g)] + [(STAT_NAMES[k], x) for k, x in g.groupby("stat")]
    trows = []
    for label, x in groups:
        n = x["under"].notna().sum()
        hit = (x["actual"] < x["line"]).mean()
        trows.append([label, int(n), f"{100 * hit:.1f}%", pct(side(x, "under")), pct(side(x, "over"))])
    both = u.dropna(subset=["over", "under"])
    margin = 1 / both["over"] + 1 / both["under"] - 1
    parts += ["## AE-2: unders at the best price", "",
              f"**Result:** {verdicts['AE-2']}. Profit per unit {pct(bu)} over {bu.n if bu else 0} unders in "
              f"{bu.clusters if bu else 0} games.", "",
              table(trows, ["Props", "Unders bet", "Went under", "Unders, profit per unit (95%)", "Overs beside them"]), "",
              f"- **Grading:** {uwhy['graded']} of {len(u)} props graded; {uwhy['no name']} have a player ID without a "
              f"name, {uwhy['did not play']} didn't play (void), {uwhy['not matched']} had no match in the box score.",
              f"- **Best-price margin:** median {100 * margin.median():.2f}% after the best price on each side; below 0 in "
              f"{100 * (margin < 0).mean():.1f}% of props.", ""]

    did = provenance.frame_sha256(pd.DataFrame({"f": [x["fixture"] for x in runs], "h": [provenance.file_sha256(
        prop_store.directory() / f"fixture={x['fixture']}.parquet") for x in runs]}))
    for key, x in (("AE-1", b), ("AE-2", bu)):
        if x is None:
            continue
        results.record_result(key if args.phase == "discovery" else f"{key}-confirmation", x.value, x.low, x.high,
                              positions=x.n, games=x.clusters, weeks=None, dataset=f"props-{did[:16]}", report=args.out)
        record[key] = {"value": x.value, "low": x.low, "high": x.high, "p": x.p, "n": x.n, "games": x.clusters,
                       "verdict": verdicts[key].replace("*", "")}
        if args.phase == "confirmation":
            evl.record_family(f"MS-096 {key}", study="MS-096", primary=key, addendum="AE", p=x.p, value=x.value,
                              low=x.low, high=x.high, claimed="claim" in verdicts[key] and "no" not in verdicts[key],
                              report=args.out, games=x.clusters, weeks=None)
    cover = Counter(k for x in runs for k in x["books"])
    commit, dirty = provenance.git_state()
    head = [f"# Player props on free history: {args.phase} (MS-096)", "",
            f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}`"
            f"{' (uncommitted changes)' if dirty else ''} · reproduce with `marketscope_research.run_props --phase "
            f"{args.phase}`._", "",
            "Pre-registered in `research/PREREGISTRATION.md`, Addendum AE, merged before any of these prices were "
            "downloaded. Intervals: 5,000 game bootstrap resamples, seed 2026. **Analysis, not betting advice.**", "",
            f"**Sample:** {len(man)} games, {sum(x['props'] for x in runs)} player-stat pairs.", "",
            *evl.seen_first(args.phase, "props")]
    tail = ["## Coverage", "", table([[NAMES.get(k, {"circasports": "Circa", "bookmaker.eu": "Bookmaker"}.get(k, k.capitalize())), n]
                                      for k, n in cover.most_common()], ["Book", "Games with props"]), "",
            "## What this can't see", "",
            "Prop limits are low, and winning prop bettors are limited quickly. We have no prop snapshots of our own, so "
            "nothing here checks that the feed's prices could really be bet.", "",
            "_Player results: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    Path(args.out).write_text("\n".join(head + parts + tail))
    rec = provenance.run_record(
        "MS-096 player props", [{"kind": "prop histories", "dataset_id": f"props-{did[:16]}", "fixtures": len(runs)},
                                {"kind": "nflverse stats_player_week_2026", "sha256": provenance.file_sha256(stats_path)}],
        [], [], {"phase": args.phase})
    provenance.write_run_record(args.out, {**rec, "results": record})
    print(json.dumps({"verdicts": verdicts, "results": record, "AE-1 grading": why, "AE-2 grading": uwhy}, indent=1))


if __name__ == "__main__":
    main()
