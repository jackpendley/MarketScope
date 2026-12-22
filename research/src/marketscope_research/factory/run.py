"""Run the system factory (Addendum AJ). Read-only on the database, except with --store.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.factory.run --out reports/system-factory.md

`--store` also writes each run and its best systems to FACTORY_DATABASE_URL (factory/store.py), as the nightly job does.
Writes every system to fixtures/factory/local/<slate>.parquet (gitignored) and a summary beside the report.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import market_history as mh
from .. import provenance
from ..data import connect
from . import engine as en
from . import slates, store

REPO = Path(__file__).resolve().parents[4]
LOCAL = REPO / "fixtures/factory/local"
SLATES = ("prices", "openers", "closing")
MOST_PROMOTED = 10


def table(head: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    return "\n".join([*lines, *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)])


def describe(slate: en.Slate, s: pd.DataFrame) -> pd.DataFrame:
    """Readable names, family and permanent ID for each system."""
    out = s.reset_index(drop=True).copy()
    for key in ("market", "source", "hours"):
        out[key] = [getattr(slate.cells[c], key) for c in out["cell"]]
    conds, fams, ids = [], [], []
    for r in out.itertuples():
        cell = slate.cells[r.cell]
        i = en.conditions(r)
        names = [cell.names[x] for x in i]
        conds.append(names)
        fams.append(slates.family([cell.group_names[cell.groups[x]] for x in i]))
        ids.append(en.system_id(slate.name, r.market, r.source, r.hours, names))
    return out.assign(slate=slate.name, conditions=conds, family=fams, id=ids)


def evaluate(slate: en.Slate) -> tuple[pd.DataFrame, dict]:
    luck = en.Luck(len(slate.early))
    s = en.scan(slate, luck)
    t = s["t_early"].to_numpy()
    c = en.threshold(t, luck)
    s["estimate"], spread = en.shrink(s)
    s["passed"] = t >= c if c is not None else False
    s["kept"] = s["validated"] = False
    s["p_later"] = np.nan
    if c is not None:
        kept = en.merge(s[s["passed"]], slate)
        p = en.later_p(kept, slate)
        s.loc[kept.index, "kept"] = True
        s.loc[kept.index, "p_later"] = p
        s.loc[kept.index, "validated"] = en.benjamini_hochberg(p)
    s = describe(slate, s)
    worlds = luck.passing()
    at = lambda x: int(round((x - en.LEAST_T) / 0.05))  # noqa: E731
    tops = s.nlargest(max(1, len(s) // 100), "t_early")
    info = {"games": int(len(slate.early)), "games_early": int(slate.early.sum()), "generated": sum(en.generated(c) for c in slate.cells),
            "systems": int(len(s)), "threshold": c,
            "passed": int(s["passed"].sum()), "luck_passed": None if c is None else float(worlds[:, at(c)].mean()),
            "above_2": int((t >= 2).sum()), "luck_above_2": float(worlds[:, at(2.0)].mean()),
            "luck_above_2_high": float(np.quantile(worlds[:, at(2.0)], 0.95)),
            "best_t": float(t.max()), "luck_best_t_high": float(np.quantile(luck.best, 0.95)),
            "kept": int(s["kept"].sum()), "validated": int(s["validated"].sum()), "true_spread": spread,
            "average": float(s["mean"].mean()), "top_early": float(tops["early"].mean()), "top_later": float(tops["later"].mean()),
            "families": {f: {"systems": int(len(x)), "passed": int(x["passed"].sum()), "kept": int(x["kept"].sum()),
                             "validated": int(x["validated"].sum()), "best_estimate": float(x["estimate"].max())}
                         for f, x in s.groupby("family")}}
    return s, info


def pct(x: float) -> str:
    return "–" if x is None or pd.isna(x) else f"{100 * x:+.1f}%"


def report(results: dict, info: dict, now: str, commit: str) -> str:
    total = sum(i["systems"] for i in info.values())
    L = ["# System factory: first registered run (MS-109)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.factory.run`._", "",
         f"**{sum(i['generated'] for i in info.values()):,} rules generated; {total:,} are distinct and have enough games.** Rules: `research/PREREGISTRATION.md`, Addendum AJ. A system that validates is a candidate for "
         "paper trading, not a claim. **Analysis, not betting advice.**", "", "## The funnel", "",
         table(["Slate", "Games", "Generated", "Systems", "t of 2+: real, luck (95% of worlds below)", "Best t: real, luck (95%)", "Passed", "Expected by luck",
                "After merging", "Validated"],
               [[k, i["games"], f"{i['generated']:,}", f"{i['systems']:,}", f"{i['above_2']:,}, {i['luck_above_2']:,.0f} ({i['luck_above_2_high']:,.0f})",
                 f"{i['best_t']:.1f}, {i['luck_best_t_high']:.1f}", f"{i['passed']:,}",
                 "–" if i["luck_passed"] is None else f"{i['luck_passed']:,.0f}", i["kept"], i["validated"]] for k, i in info.items()]), "",
         "Merging and validation only happen to systems that pass. `closing` is the control group.", "",
         "## Did the best early systems keep working?", "",
         table(["Slate", "Average system", "Top 1%, early", "The same systems, later", "Spread of true edges"],
               [[k, pct(i["average"]), pct(i["top_early"]), pct(i["top_later"]), pct(i["true_spread"])] for k, i in info.items()]), "",
         "## By family", "",
         table(["Slate", "Family", "Systems", "Passed", "After merging", "Validated", "Best shrunk estimate"],
               [[k, f, f"{x['systems']:,}", f"{x['passed']:,}", x["kept"], x["validated"], pct(x["best_estimate"])]
                for k, i in info.items() for f, x in i["families"].items()]), ""]
    for k, s in results.items():
        v = s[s["kept"]].sort_values(["validated", "estimate"], ascending=False).head(15)
        L += [f"## {k}: strongest after merging", ""]
        if v.empty:
            L += ["None passed the early period.", ""]
            continue
        L += [table(["System", "Early", "Later", "p later", "Estimate", "Validated"],
                    [[f"{r.market}, {r.source}{'' if pd.isna(r.hours) else f', {int(r.hours)} h'}: {' + '.join(r.conditions)}",
                      f"{pct(r.early)} ({r.games_early})", f"{pct(r.later)} ({r.games_later})", f"{r.p_later:.3f}", pct(r.estimate),
                      "yes" if r.validated else "no"] for r in v.itertuples()]), ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--slates", default=",".join(SLATES))
    ap.add_argument("--store", action="store_true")
    args = ap.parse_args()
    want, built = args.slates.split(","), []
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = slates.load_games(conn, 2003, 2026)
        ratings = slates.Ratings(conn, games)
        if "prices" in want:
            now = games[(games["season"] == 2026) & games["margin"].notna() & games["event_id"].notna()]
            built.append(slates.prices(games, slates.load_moves(conn, list(now["event_id"])), ratings))
        if "openers" in want:
            built.append(slates.openers(games, ratings, conn, Path(os.environ.get("AUS_FILE", mh.AUS_FILE))))
    if "closing" in want:
        built.append(slates.closing(games))
    LOCAL.mkdir(parents=True, exist_ok=True)
    results, info = {}, {}
    for slate in built:
        results[slate.name], info[slate.name] = evaluate(slate)
        results[slate.name].drop(columns=["cell", "c1", "c2", "c3"]).to_parquet(LOCAL / f"{slate.name}.parquet")
    commit, _ = provenance.git_state(REPO)
    if args.store:
        done = games[games["margin"].notna()]
        last = {"prices": 2026, "openers": 2024, "closing": 2024}
        for name, s in results.items():
            through = done.loc[done["season"] <= last[name], "kickoff"].max().to_pydatetime()
            n = store.write(os.environ["FACTORY_DATABASE_URL"], name, s, info[name], commit[:7], through)
            print(f"stored {name}: {n} systems")
    text = report(results, info, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), commit)
    print(text)
    if args.out:
        args.out.write_text(text)
        provenance.write_run_record(args.out, provenance.run_record("ms109-system-factory", inputs=[
            {"table": "nfl_games", "rows": len(games)}], extra={"slates": json.loads(json.dumps(info))}))


if __name__ == "__main__":
    main()
