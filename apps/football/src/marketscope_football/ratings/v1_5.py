"""ratings-v1.5 against ratings-v1.1 at 6, 4, 2 and 1 days before kickoff, as pre-registered in design_v1_5.py ->
reports/ratings-v1.5.md, and P_LEFT_HURT -> ratings/starter_chance_v1_5.json (frozen: a rerun refuses). Both versions read
the same inputs, each cut to what was public at the estimate's time, so only the starter rule differs.

    PYTHONPATH=src STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_football.ratings.v1_5 snapshots  # read-only, once
    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v1_5 run
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.run_benchmarks import prepare
from ..eval.walkforward import slots
from ..schedules import FRANCHISE
from .availability_adj import AvailabilityAdjuster, absences, load_snaps
from .design import BURN_IN_FROM
from .design_v1_5 import (CHANCE_FROM, CHANCE_SEASONS, GAME_HOURS, LEADS, MARGIN_SEASONS, ROSTER_LEADS, SEASONS,
                          SEEN_SEASON, UNTIMED_REPORT_HOURS, VERSION)
from .export_early import snapshot
from .live import build_model
from .observations import CACHE_DIR, per_season
from .qb import QBAdjuster, expected_starters, load_depth, load_injury_status, load_pbp_starters, load_qb_games, \
    player_names, team_games
from .rosters import INACTIVE, RESERVE, load_roster_status
from .starter_rule import CHANCE_FILE, load_left_hurt, next_starts, r7
from .version import V1_1, params_sha256

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v1.5.md"
SNAPSHOTS = CACHE_DIR / "injury_snapshots_2026.parquet"  # nfl_injury_reports, our own first-seen times
REF = V1_1.version
KEY = ["season", "week", "team", "gsis_id"]
REPORT_COLS = [*KEY, "position", "report_status", "practice_status"]
CHANGES = ("back", "hurt", "replacement")
ERAS = ((2016, 2022, "2016–22"), (2023, 2024, "2023–24"), (2025, 2025, "2025 (seen)"), (2026, 2026, "2026"))
BOOTSTRAP, SEED = 2000, 2026


# ---- inputs as they stood ------------------------------------------------------------------------------------

def export_snapshots() -> None:
    import psycopg

    with psycopg.connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute("""SELECT season, week, team, gsis_id, position, report_status, practice_status, first_seen_at
                           FROM nfl_injury_reports WHERE season = 2026 ORDER BY id""")
            df = pd.DataFrame(cur.fetchall(), columns=[*REPORT_COLS, "public"])
    df["public"] = pd.to_datetime(df["public"], utc=True)
    df.to_parquet(SNAPSHOTS)
    print(f"{len(df)} report rows, {int(df['public'].notna().sum())} with a time")


def report_times(modified: pd.Series, season: int) -> pd.Series:
    """nflverse's last-modified times; 2016-20 are Pacific times labeled UTC (design)."""
    t = pd.to_datetime(modified, utc=True)
    if season > 2020:
        return t
    return t.dt.tz_localize(None).dt.tz_localize("America/Los_Angeles", ambiguous=False,
                                                 nonexistent="shift_forward").dt.tz_convert("UTC")


def load_reports() -> pd.DataFrame:
    """Every injury-report row with the time it became public (NaT = unknown)."""
    import nflreadpy as nfl

    def fetch(s):
        d = nfl.load_injuries([s]).to_pandas()
        return pd.DataFrame({"season": d["season"].astype(int), "week": d["week"].astype(int),
                             "team": d["team"].map(lambda t: FRANCHISE.get(t, t)), "gsis_id": d["gsis_id"],
                             "position": d["position"], "report_status": d["report_status"],
                             "practice_status": d["practice_status"], "public": report_times(d["date_modified"], s)})
    timed = per_season("injuries_timed", [s for s in SEASONS if s < SEEN_SEASON], fetch)
    untimed = load_injury_status([*range(BURN_IN_FROM, min(SEASONS)), SEEN_SEASON]).assign(public=pd.NaT)
    parts = [untimed[[*REPORT_COLS, "public"]], timed, pd.read_parquet(SNAPSHOTS)]
    df = pd.concat([p.assign(public=pd.to_datetime(p["public"], utc=True).dt.as_unit("us")) for p in parts],
                   ignore_index=True)
    return df.dropna(subset=["gsis_id"])


def visible_reports(reports: pd.DataFrame, tg: pd.DataFrame, lead: pd.Timedelta) -> pd.DataFrame:
    """Each game's report as public `lead` before its kickoff: the latest version of each row by then."""
    d = reports.merge(tg[["season", "week", "team", "kickoff_utc"]], on=["season", "week", "team"])
    public = d["public"].fillna(d["kickoff_utc"] - pd.Timedelta(hours=UNTIMED_REPORT_HOURS))
    d = d.assign(public=public)[public <= d["kickoff_utc"] - lead]
    return d.sort_values("public", kind="stable").drop_duplicates(KEY, keep="last")[REPORT_COLS].reset_index(drop=True)


def visible_rosters(rosters: pd.DataFrame, tg: pd.DataFrame, own_week: bool) -> pd.DataFrame:
    """Each game's roster: the team's latest from an earlier week that season; with `own_week`, its own week's when there
    is one, with the game-day inactive list masked."""
    weeks = {k: np.array(sorted(set(g))) for k, g in rosters.groupby(["season", "team"])["week"]}
    pick = []
    for r in tg.itertuples(index=False):
        ws = weeks.get((r.season, r.team), np.array([]))
        ws = ws[ws <= r.week] if own_week else ws[ws < r.week]
        if len(ws):
            pick.append((r.season, r.team, int(ws[-1]), r.week))
    pick = pd.DataFrame(pick, columns=["season", "team", "week", "game_week"])
    d = rosters.merge(pick, on=["season", "team", "week"])
    d.loc[(d["week"] == d["game_week"]) & (d["status"] == INACTIVE), "status"] = "ACT"
    return d.assign(week=d["game_week"])[[*KEY, "status"]]


def visible_charts(depth: pd.DataFrame, tg: pd.DataFrame) -> pd.DataFrame:
    """Weekly charts (no publication time) moved to the team's next game: a game sees the latest earlier week's.
    Timestamped charts are cut by the rule's own lead."""
    weekly, stamped = depth[depth["week"] >= 0], depth[depth["week"] < 0]
    weeks = {k: np.array(sorted(set(g))) for k, g in weekly.groupby(["season", "team"])["week"]}
    pick = []
    for r in tg.itertuples(index=False):
        ws = weeks.get((r.season, r.team), np.array([]))
        ws = ws[ws < r.week]
        if len(ws):
            pick.append((r.season, r.team, int(ws[-1]), r.week))
    pick = pd.DataFrame(pick, columns=["season", "team", "week", "game_week"])
    d = weekly.merge(pick, on=["season", "team", "week"])
    return pd.concat([d.assign(week=d["game_week"])[depth.columns], stamped], ignore_index=True)


class Inputs:
    """Everything the test reads, as nflverse and our snapshots have it."""

    def __init__(self, games: pd.DataFrame):
        last = int(games["season"].max())
        seasons = list(range(BURN_IN_FROM, last + 1))
        self.games = games[games["season"].isin(seasons) & games["margin"].notna()]
        self.tg = team_games(self.games, load_pbp_starters(seasons))
        self.reports, self.rosters = load_reports(), load_roster_status(seasons)
        self.depth, self.hurt = load_depth(seasons), load_left_hurt(seasons)
        self.snaps = load_snaps(list(range(2013, last + 1)))
        self.qb_games = load_qb_games(seasons)

    def chances(self) -> dict[int, float]:
        """P_LEFT_HURT for each test season, from the seasons before it."""
        n = next_starts(self.hurt, self.tg)
        return {s: float(n[(n["season"] >= CHANCE_FROM) & (n["season"] < s)]["started"].mean()) for s in SEASONS}


def starters_at(x: Inputs, lead: int, own_week: bool, chances: dict[int, float]) -> dict[str, pd.DataFrame]:
    """Each version's expected starters `lead` days before every game, and R7 with one change left out."""
    dt = pd.Timedelta(days=lead)
    reports, rosters = visible_reports(x.reports, x.tg, dt), visible_rosters(x.rosters, x.tg, own_week)
    depth = visible_charts(x.depth, x.tg)
    chance = {**dict.fromkeys(range(BURN_IN_FROM, min(SEASONS)), 1.0), **chances}
    past = visible_reports(x.reports, x.tg, pd.Timedelta(0))  # finished games' reports, as of their own kickoff

    def new(changes=frozenset(CHANGES)):
        return r7(x.tg, depth, reports, rosters, x.hurt, chance, lead=dt, past_injuries=past, past_rosters=x.rosters,
                  changes=changes)
    out = {REF: expected_starters(x.tg, depth, reports, rule="R6", rosters=rosters, lead=dt), VERSION: new()}
    return out | {f"without {c}": new(frozenset(CHANGES) - {c}) for c in CHANGES}


def scored_games(tg: pd.DataFrame, lead: int) -> pd.DataFrame:
    """Team-games with an earlier game that season; `ok`: both teams' previous games were over at the estimate's time."""
    d = tg[tg["actual_qb"].notna() & tg["season"].isin(SEASONS)].sort_values(["kickoff_utc", "game_id", "team"]).copy()
    prev = d.groupby(["season", "team"])["kickoff_utc"].shift()
    d["ok"] = prev + pd.Timedelta(hours=GAME_HOURS) <= d["kickoff_utc"] - pd.Timedelta(days=lead)
    d["earlier"] = prev.notna()
    d["ok"] = d.groupby("game_id")["ok"].transform("all") & (d.groupby("game_id")["ok"].transform("size") == 2)
    d["earlier"] = d.groupby("game_id")["earlier"].transform("all")
    return d[d["earlier"]]


# ---- margins ---------------------------------------------------------------------------------------------------

def margins(x: Inputs, games: pd.DataFrame, sigma: float, tables: dict[int, dict[str, pd.DataFrame]],
            scored: dict[int, pd.DataFrame]) -> pd.DataFrame:
    """Both versions' margin and home chance for every scored game at every lead, from the model's state at that time."""
    model, _, _ = build_model(games, sigma, spec=V1_1)
    layer, dist = model.layer, model.dist
    model.avail, model.qb.starters = None, {}  # replaced per lead below; smaller copies
    avail, sides = {}, {}
    for lead in LEADS:
        dt = pd.Timedelta(days=lead)
        rosters = visible_rosters(x.rosters, x.tg, False)
        reserve = rosters[rosters["status"].isin(RESERVE)][KEY]
        since = x.games[x.games["season"] >= 2013]
        avail[lead] = AvailabilityAdjuster(absences(since, x.snaps, visible_reports(x.reports, x.tg, dt), reserve,
                                                    rosters=rosters))
        sides[lead] = {v: QBAdjuster(model.qb.tracker.p, tables[lead][v], x.qb_games.iloc[:0], layer.n_pass)
                       for v in (REF, VERSION)}
    wanted = {lead: set(s.loc[s["ok"], "game_id"]) for lead, s in scored.items()}
    before_last, last_slot, rows = None, None, []
    for season, week in slots(x.games):
        slot = x.games[(x.games["season"] == season) & (x.games["week"] == week)]
        if season in SEASONS and last_slot is not None:
            states = {}
            for lead in LEADS:
                for g in slot[slot["game_id"].isin(wanted[lead])].itertuples(index=False):
                    t = g.kickoff_utc - pd.Timedelta(days=lead)
                    over = last_slot["kickoff_utc"] + pd.Timedelta(hours=GAME_HOURS) <= t
                    k = tuple(last_slot.loc[over, "game_id"])
                    if k not in states:
                        m = snapshot(model if over.all() else before_last)
                        if not over.all():
                            m.engine.begin(int(last_slot["season"].iloc[0]), int(last_slot["week"].iloc[0]))
                            if over.any():
                                m.update(last_slot[over])
                        m.engine.begin(season, week)
                        states[k] = m
                    m = states[k]
                    f = {**m.engine.features(g.home, g.away, bool(g.neutral), layer), **avail[lead].features(g)}
                    row = {"lead": lead, "game_id": g.game_id, "season": season, "week": week, "actual_margin": g.margin,
                           "home_win": g.home_win}
                    for v, adj in sides[lead].items():
                        adj.tracker = m.qb.tracker
                        row[v] = float(layer.margin({**f, "qb": adj.feature(g)}, bool(g.neutral)))
                    rows.append(row)
        before_last, last_slot = snapshot(model), slot
        model.update(slot)
    d = pd.DataFrame(rows)
    for v in (REF, VERSION):
        d[f"p {v}"] = dist.p_home(d[v].to_numpy())
    return d


# ---- scores -------------------------------------------------------------------------------------------------------

def interval(diff: pd.Series, week: pd.Series, total: bool = False) -> tuple[float, float]:
    """95% bootstrap interval of the mean (or sum) of paired differences, resampling season-weeks."""
    g = pd.DataFrame({"d": diff.to_numpy(float), "w": week.to_numpy()}).groupby("w")["d"].agg(["sum", "size"]).to_numpy(float)
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, len(g), (BOOTSTRAP, len(g)))
    s, n = g[pick, 0].sum(axis=1), g[pick, 1].sum(axis=1)
    lo, hi = np.percentile(s if total else s / n, [2.5, 97.5])
    return float(lo), float(hi)


def named(scored: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per scored team-game: did each table name the starter, and the squared error of its chances."""
    d = scored[scored["ok"]].set_index(["game_id", "team"])[["season", "week", "actual_qb"]]
    for name, t in tables.items():
        e = t.set_index(["game_id", "team"])[["exp_qb", "alt_qb", "p_exp"]].reindex(d.index)
        d[f"hit {name}"] = (e["exp_qb"] == d["actual_qb"]).astype(int)
        p = np.where(e["exp_qb"] == d["actual_qb"], e["p_exp"], np.where(e["alt_qb"] == d["actual_qb"], 1 - e["p_exp"], 0))
        d[f"brier {name}"] = (1 - p) ** 2
        d[f"exp {name}"], d[f"p {name}"] = e["exp_qb"], e["p_exp"]
    return d


def week_key(d: pd.DataFrame) -> pd.Series:
    return d["season"].astype(int) * 100 + d["week"].astype(int)


def starter_row(d: pd.DataFrame, new: str = VERSION) -> dict:
    a, b = d[f"hit {REF}"], d[f"hit {new}"]
    lo, hi = interval(b - a, week_key(d), total=True)
    return {"n": len(d), "ref": int(a.sum()), "new": int(b.sum()), "fixed": int(((b == 1) & (a == 0)).sum()),
            "broken": int(((b == 0) & (a == 1)).sum()), "lo": lo, "hi": hi,
            "brier": float((d[f"brier {new}"] - d[f"brier {REF}"]).mean())}


def margin_row(d: pd.DataFrame) -> dict:
    err = {v: (d["actual_margin"] - d[v]).abs() for v in (REF, VERSION)}
    diff = err[VERSION] - err[REF]
    y = np.where(d["actual_margin"] > 0, 1.0, np.where(d["actual_margin"] < 0, 0.0, 0.5))
    ll = {v: -(y * np.log(d[f"p {v}"]) + (1 - y) * np.log(1 - d[f"p {v}"])) for v in (REF, VERSION)}
    lo, hi = interval(diff, week_key(d))
    return {"n": len(d), "ref": err[REF].mean(), "new": err[VERSION].mean(), "d": diff.mean(), "lo": lo, "hi": hi,
            "ll": (ll[VERSION] - ll[REF]).mean(), "changed": int(((d[VERSION] - d[REF]).abs() > 1e-9).sum())}


def decide(starters: dict[tuple[int, bool], dict], margin: dict) -> dict[str, bool]:
    """The pre-registered rule: S at every lead (and with this week's roster at ROSTER_LEADS), and M pooled."""
    s = all(r["new"] >= r["ref"] for r in starters.values())
    m = bool(margin["d"] <= 0)
    return {"starters": s, "margin": m, "pass": s and m}


# ---- report ----------------------------------------------------------------------------------------------------------

def s_line(label: str, r: dict) -> str:
    return (f"| {label} | {r['n']:,} | {r['ref'] / r['n']:.1%} ({r['n'] - r['ref']} misses) | "
            f"{r['new'] / r['n']:.1%} ({r['n'] - r['new']} misses) | {r['fixed']} fixed, {r['broken']} broken | "
            f"{r['new'] - r['ref']:+d} ({r['lo']:+.0f} to {r['hi']:+.0f}) | {r['brier']:+.4f} |")


def m_line(label: str, r: dict) -> str:
    return (f"| {label} | {r['n']:,} | {r['changed']} | {r['ref']:.3f} | {r['new']:.3f} | {r['d']:+.4f} ({r['lo']:+.4f} to "
            f"{r['hi']:+.4f}) | {r['ll']:+.5f} |")


S_HEAD = [f"| | Team-games | {REF} | {VERSION} | Calls that changed | Net (95% interval) | Δ probability score |",
          "|---|---|---|---|---|---|---|"]
M_HEAD = ["| | Games | Changed | v1.1 MAE | v1.5 MAE | Δ MAE (95% interval) | Δ log loss |", "|---|---|---|---|---|---|---|"]


def run() -> None:
    if CHANCE_FILE.exists() or REPORT.exists():
        raise SystemExit("ratings-v1.5 has been tested (its chance or report exists): the design allows one run.")
    t0 = time.time()
    games, sigma, _ = prepare()
    x = Inputs(games)
    chances = x.chances()
    n = next_starts(x.hurt, x.tg)
    live = n[n["season"].isin(CHANCE_SEASONS)]["started"]
    p_live = float(live.mean())
    tables = {(lead, own): starters_at(x, lead, own, chances)
              for lead in LEADS for own in ((False, True) if lead in ROSTER_LEADS else (False,))}
    scored = {lead: scored_games(x.tg, lead) for lead in LEADS}
    calls = {k: named(scored[k[0]], t) for k, t in tables.items()}
    gate_s = {k: starter_row(d) for k, d in calls.items()}
    print(f"starters scored ({time.time() - t0:.0f}s)", flush=True)
    m = margins(x, games, sigma, {lead: tables[(lead, False)] for lead in LEADS}, scored)
    gated = m[m["season"].isin(MARGIN_SEASONS)]
    pooled = margin_row(gated)
    verdict = decide(gate_s, pooled)

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    names = player_names()
    label = {(lead, own): f"{lead} day{'s' if lead > 1 else ''}" + (", this week's roster visible" if own else "")
             for lead, own in calls}
    L = ["# ratings-v1.5: a better starter rule, tested days before kickoff (MS-166)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · code `{code}`. Design pre-registered in "
         "`ratings/design_v1_5.py`. Model estimates, not betting advice._", "",
         "## Result", "",
         f"**{'Passed' if verdict['pass'] else 'Failed'}.** Starters at least as good at every lead: "
         f"{'yes' if verdict['starters'] else 'NO'}. Margin error not worse, pooled: "
         f"{'yes' if verdict['margin'] else 'NO'} ({pooled['d']:+.4f} points, {pooled['lo']:+.4f} to {pooled['hi']:+.4f}).", "",
         "ESPN's part of the rule isn't tested: our ESPN history starts on 2026-12-20. It can only be judged forward.", "",
         "## Naming the starter, 2016–26 (the rule's first half)", "",
         "Every team-game with an earlier game that season whose teams' previous games were over. The probability score is "
         "the squared error of the chance given to the actual starter (lower is better).", "",
         *S_HEAD, *[s_line(label[k], r) for k, r in gate_s.items()], "",
         "Left out because a previous game wasn't over yet: " + ", ".join(
             f"{int((~s['ok']).sum()) // 2:,} games at {lead} day{'s' if lead > 1 else ''}" for lead, s in scored.items()) + ".", "",
         "### By era", "", *S_HEAD,
         *[s_line(f"{name}, {label[(lead, False)]}", starter_row(calls[(lead, False)].query("@a <= season <= @b")))
           for a, b, name in ERAS for lead in LEADS],
         *[s_line(f"without 2025, {label[(lead, False)]}", starter_row(calls[(lead, False)].query("season != @SEEN_SEASON")))
           for lead in LEADS], "",
         "### Each change left out (reported only)", "",
         f"The row shows R7 without that change, against {REF}. back = rule 1, hurt = rule 3, replacement = rule 4.", "",
         *S_HEAD, *[s_line(f"without {c}, {label[(lead, False)]}", starter_row(calls[(lead, False)], f"without {c}"))
                    for c in CHANGES for lead in LEADS], "",
         "## Margin error (the rule's second half)", "",
         "Paired by game. Both versions share every weight and every other input, so only games with a changed starter or "
         "chance differ. 2016–22 fitted the weights, for both alike.", "", *M_HEAD,
         m_line("**All leads, without 2025 (decides)**", pooled),
         *[m_line(f"{label[(lead, False)]}, without 2025", margin_row(gated[gated["lead"] == lead])) for lead in LEADS],
         *[m_line(f"{name}, all leads", margin_row(m[m["season"].between(a, b)])) for a, b, name in ERAS],
         m_line("Changed games only, all leads, without 2025", margin_row(gated[(gated[VERSION] - gated[REF]).abs() > 1e-9])), "",
         "## The chance for a starter who left hurt", "",
         f"Live value: {p_live:.3f} ({int(live.sum())} of {len(live)} started their team's next game, "
         f"{CHANCE_SEASONS[0]}–{str(CHANCE_SEASONS[-1])[2:]}). In the test each season used only earlier ones: " +
         ", ".join(f"{s}: {c:.2f}" for s, c in chances.items()) + ".", "",
         "## 2026: calls that changed", "", "| Lead | Week | Team | v1.1 | v1.5 | Started |", "|---|---|---|---|---|---|"]
    for lead in LEADS:
        d = calls[(lead, False)].reset_index()
        d = d[(d["season"] == 2026) & (d[f"exp {REF}"] != d[f"exp {VERSION}"])]
        L += [f"| {lead} | {r['week']} | {r['team']} | {names.get(r[f'exp {REF}'], '–')} | {names.get(r[f'exp {VERSION}'], '–')} | "
              f"{names.get(r['actual_qb'], '–')} |" for _, r in d.iterrows()]
    REPORT.write_text("\n".join([*L, ""]))
    CHANCE_FILE.write_text(json.dumps({"p_left_hurt": p_live, "started": int(live.sum()), "games": len(live), "seasons":
                                       [CHANCE_SEASONS[0], CHANCE_SEASONS[-1]], "design": f"design_v1_5.py ({code})"}, indent=2) + "\n")
    m.to_parquet(CACHE_DIR / "v1_5_margins.parquet")
    print("\n".join(L[4:22]))
    print(f"done in {time.time() - t0:.0f}s")


def record() -> None:
    """The run's margin result as a committed model-run record (the site's /model page), from its saved margins."""
    path = CACHE_DIR / "v1_5_margins.parquet"
    m = pd.read_parquet(path)
    m = m[m["season"].isin(MARGIN_SEASONS)]
    r = margin_row(m)
    ran = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0)
    out = {"model_version": VERSION, "run_kind": "validation", "seasons": f"{SEASONS[0]}-{SEASONS[-1]}",
           "games": int(m["game_id"].nunique()),
           "metrics": {REF: {"margin_mae": r["ref"], "d_margin_mae": 0.0, "d_margin_mae_lo": 0.0, "d_margin_mae_hi": 0.0},
                       VERSION: {"margin_mae": r["new"], "d_margin_mae": r["d"], "d_margin_mae_lo": r["lo"],
                                 "d_margin_mae_hi": r["hi"], "d_log_loss": r["ll"]}},
           "params_sha256": params_sha256(V1_1.params_path), "code_sha": json.loads(CHANCE_FILE.read_text())["design"][-8:-1],
           "notes": "pre-registered check vs ratings-v1.1: estimates 6, 4, 2 and 1 days before kickoff, without 2025",
           "ran_at": ran.isoformat()}
    path = REPORT.parent / "model_runs" / f"{VERSION}-validation-{SEASONS[0]}-{str(SEASONS[-1])[2:]}.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["snapshots", "run", "record"])
    {"snapshots": export_snapshots, "run": run, "record": record}[ap.parse_args().step]()
