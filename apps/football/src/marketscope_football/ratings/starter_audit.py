"""Expected-starter and availability audit (MS-060) -> reports/starter-audit.md.

How often each starter rule names the actual starting QB, why ratings-v1's rule R5 misses, what the
live forward test showed on the Matchups page, and how much non-QB absence weight ratings-v1 left
uncounted. Reads nflverse files from the cache; with DATABASE_URL (read-only) it also audits the
stored forward-test estimates.

    PYTHONPATH=src [DATABASE_URL=...] .venv/bin/python -m marketscope_football.ratings.starter_audit [--refresh]
"""

from __future__ import annotations

import argparse
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..eval.run_benchmarks import prepare
from .availability_adj import FEATURES as AVAIL_FEATURES, SNAPS_FROM, absences, load_reserve, load_snaps
from .design import BURN_IN_FROM
from .qb import TIMESTAMPED_DEPTH_FROM, expected_starters, load_depth, load_injury_status, load_pbp_starters, \
    player_names, team_games
from .rosters import RosterStatus, load_roster_status

REPORT = Path(__file__).resolve().parents[3] / "reports" / "starter-audit.md"
ERAS = ((2016, 2022, "2016–22"), (2023, 2024, "2023–24"), (2025, 2025, "2025"), (2026, 2026, "2026"))
RULES = (("R5", "R5 (ratings-v1)"), ("R6-availability", "R6, availability only"), ("R6", "R6 (ratings-v1.1)"))

FORWARD_SQL = """
SELECT DISTINCT ON (p.model_version, p.game_id) p.model_version, p.game_id, p.predicted_at, p.kickoff_utc,
       p.home_qb, p.away_qb
FROM model_predictions p
WHERE p.predicted_at < p.kickoff_utc
ORDER BY p.model_version, p.game_id, p.predicted_at DESC
"""


def era(season: int) -> str | None:
    return next((name for a, b, name in ERAS if a <= season <= b), None)


def miss_cause(r, roster: RosterStatus, earlier: set[str]) -> str:
    """Why R5's expected starter wasn't the actual one (first matching reason)."""
    if r.first_game:
        return "first game of the season"
    if r.prev_qb != r.prev_pbp:
        return "schedule misrecorded the previous starter"
    if r.status in ("Out", "Doubtful"):
        return "starter Out/Doubtful; another replacement started"
    s = roster.lookup(r.season, r.week, r.team, r.prev_qb)
    if s == "RES":
        return "previous starter on a reserve list (IR, PUP, suspended)"
    if roster.departed(r.season, r.week, r.team, r.prev_qb):
        return "previous starter had left the team"
    if r.status == "Questionable":
        return "Questionable starter didn't play"
    if r.dc1 == r.actual_qb and r.dc1 != r.prev_qb:
        return ("timestamped depth chart named him (benching or return)" if r.season >= TIMESTAMPED_DEPTH_FROM
                else "weekly depth chart named him (benching or return)")
    if r.actual_qb in earlier:
        return "an earlier starter returned (no chart or report signal)"
    return "no pre-game signal (late decision or game-day inactive)"


def starter_tables(games: pd.DataFrame, refresh: bool | set[int]) -> tuple[pd.DataFrame, RosterStatus]:
    """One row per played team-game since 2016: the actual starter (play-by-play), the schedule's QB
    field, and each rule's expected starter. R5 runs on the schedule field, as ratings-v1 does; R6 on
    play-by-play starters, as ratings-v1.1 does."""
    seasons = list(range(BURN_IN_FROM, int(games["season"].max()) + 1))
    g = games[games["season"] >= BURN_IN_FROM]
    tg_sched, tg_pbp = team_games(g), team_games(g, load_pbp_starters(seasons, refresh))
    depth, inj = load_depth(seasons, refresh), load_injury_status(seasons, refresh)
    rosters = load_roster_status(seasons, refresh)
    base = tg_pbp.copy()
    base["schedule_qb"] = tg_sched["actual_qb"].to_numpy()
    for rule, _ in RULES:
        tg = tg_sched if rule == "R5" else tg_pbp
        es = expected_starters(tg, depth, inj, rule=rule, rosters=rosters)
        base[f"exp_{rule}"] = es["exp_qb"].to_numpy()
        if rule == "R5":
            base[["prev_qb", "first_game", "dc1", "dc2", "status"]] = es[["prev_qb", "first_game", "dc1", "dc2", "status"]].to_numpy()
        elif rule == "R6":
            base["prev_pbp"] = es["prev_qb"].to_numpy()
    played = g.loc[g["margin"].notna(), "game_id"]
    base = base[base["actual_qb"].notna() & base["game_id"].isin(played) & (base["season"] >= 2016)].copy()
    base["era"] = base["season"].map(era)
    return base, RosterStatus(rosters)


def schedule_lines(t: pd.DataFrame) -> list[str]:
    bad = t["schedule_qb"] != t["actual_qb"]
    out = ["| Season | Team-games | Schedule QB field wrong |", "|---|---|---|"]
    for season, g in bad.groupby(t["season"]):
        out.append(f"| {season} | {len(g)} | {int(g.sum())} ({g.mean():.1%}) |")
    return out


def accuracy_lines(t: pd.DataFrame) -> list[str]:
    names = [n for *_, n in ERAS]
    out = ["| Rule | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for rule, label in RULES:
        hit = t[f"exp_{rule}"] == t["actual_qb"]
        cells = [f"{hit[t['era'] == n].mean():.1%} ({int((~hit[t['era'] == n]).sum())} misses)" for n in names]
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    n = t.groupby("era").size()
    out.append("| team-games | " + " | ".join(str(int(n.get(x, 0))) for x in names) + " |")
    return out


def cause_frame(t: pd.DataFrame, roster: RosterStatus) -> pd.DataFrame:
    earlier, seen = {}, {}
    for r in t.sort_values(["kickoff_utc", "game_id"]).itertuples(index=False):
        earlier[(r.game_id, r.team)] = set(seen.get((r.team, r.season), set()))
        seen.setdefault((r.team, r.season), set()).add(r.actual_qb)
    miss = t[t["exp_R5"] != t["actual_qb"]].copy()
    miss["cause"] = [miss_cause(r, roster, earlier[(r.game_id, r.team)]) for r in miss.itertuples(index=False)]
    miss["r6_right"] = miss["exp_R6"] == miss["actual_qb"]
    return miss


def cause_lines(miss: pd.DataFrame) -> list[str]:
    names = [n for *_, n in ERAS]
    ct = pd.crosstab(miss["cause"], miss["era"]).reindex(columns=names, fill_value=0)
    fixed = miss.groupby("cause")["r6_right"].sum()
    out = ["| Why R5 missed | " + " | ".join(names) + " | R6 right |", "|---|" + "---|" * (len(names) + 1)]
    for cause, row in ct.sort_values(names[0], ascending=False).iterrows():
        out.append(f"| {cause} | " + " | ".join(str(int(v)) for v in row) + f" | {int(fixed.get(cause, 0))} of {int(row.sum())} |")
    return out


def forward_lines(games: pd.DataFrame, t: pd.DataFrame, miss: pd.DataFrame, names: dict) -> list[str]:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        return ["_Not run: set DATABASE_URL (read-only) to audit the stored estimates._"]
    import psycopg

    with psycopg.connect(dsn) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(FORWARD_SQL)
            est = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    est_latest = est
    rows = []
    for e in est.itertuples(index=False):
        for side in ("home", "away"):
            rows.append({"model_version": e.model_version, "game_id": e.game_id, "side": side, "shown": getattr(e, f"{side}_qb"),
                         "lead_h": (pd.Timestamp(e.kickoff_utc) - pd.Timestamp(e.predicted_at)).total_seconds() / 3600})
    est = pd.DataFrame(rows)
    side_team = games.set_index("game_id")[["home", "away"]]
    est["team"] = [side_team.at[g, s] if g in side_team.index else None for g, s in zip(est["game_id"], est["side"])]
    j = est.merge(t[["game_id", "team", "season", "week", "actual_qb", "exp_R6"]], on=["game_id", "team"])
    out = []
    for version, g in j.groupby("model_version"):
        wrong = g[g["shown"] != g["actual_qb"]]
        out += [f"**{version}:** the last estimate before kickoff named the actual starter for {1 - len(wrong) / len(g):.1%} "
                f"of {len(g)} team-games (median {g['lead_h'].median():.0f} h before kickoff).", ""]
        if len(wrong):
            causes = miss.set_index(["game_id", "team"])["cause"]
            out += ["| Week | Team | Shown | Started | Hours before kickoff | Why | R6 today |", "|---|---|---|---|---|---|---|"]
            for r in wrong.sort_values(["week", "team"]).itertuples(index=False):
                cause = causes.get((r.game_id, r.team), "estimate made before the data changed (R5 with final data is right)")
                out.append(f"| {r.week} | {r.team} | {names.get(r.shown, r.shown)} | {names.get(r.actual_qb, r.actual_qb)} | "
                           f"{r.lead_h:.0f} | {cause} | {'right' if r.exp_R6 == r.actual_qb else 'wrong'} |")
            out.append("")
    out += upcoming_lines(games, est_latest, names)
    return out


def upcoming_lines(games: pd.DataFrame, est: pd.DataFrame, names: dict) -> list[str]:
    """Games not yet played: the QB the latest stored estimate shows vs R6 on today's files."""
    seasons = list(range(BURN_IN_FROM, int(games["season"].max()) + 1))
    g = games[games["season"] >= BURN_IN_FROM]
    es = expected_starters(team_games(g, load_pbp_starters(seasons)), load_depth(seasons), load_injury_status(seasons),
                           rule="R6", rosters=load_roster_status(seasons)).set_index(["game_id", "team"])
    todo = games[games["margin"].isna()].set_index("game_id")
    rows = []
    for e in est[est["game_id"].isin(todo.index)].itertuples(index=False):
        for side in ("home", "away"):
            team = todo.at[e.game_id, side]
            r6 = es["exp_qb"].get((e.game_id, team))
            shown = getattr(e, f"{side}_qb")
            if r6 != shown:
                rows.append(f"| {e.game_id} | {team} | {e.model_version} | {names.get(shown, shown)} | {names.get(r6, r6)} |")
    head = ["", "**Upcoming games** where the latest stored estimate's QB differs from R6 on today's files:", ""]
    if not rows:
        return head[:2] + [" none.", ""]
    return head + ["| Game | Team | Version | Shown now | R6 today |", "|---|---|---|---|---|", *rows, ""]


def absence_lines(games: pd.DataFrame, refresh: bool | set[int]) -> list[str]:
    last = int(games["season"].max())
    seasons = list(range(SNAPS_FROM, last + 1))
    g = games[games["season"] >= 2016]
    args = (load_snaps(seasons, refresh), load_injury_status(list(range(BURN_IN_FROM, last + 1)), refresh),
            load_reserve(seasons, refresh))
    g = g[g["margin"].notna()]
    v1 = absences(g, *args)
    v11 = absences(g, *args, rosters=load_roster_status(seasons, refresh))
    cols = list(AVAIL_FEATURES)
    season = v1["game_id"].str[:4].astype(int).map(era)
    a, b = v1[cols].sum(axis=1), v11[cols].sum(axis=1)
    out = ["| Era | Absence counted by ratings-v1 | Added by v1.1 (departed players) | Team-games changed |", "|---|---|---|---|"]
    for name in [n for *_, n in ERAS]:
        m = season == name
        out.append(f"| {name} | {a[m].sum():,.0f} | +{(b - a)[m].sum():,.0f} ({(b - a)[m].sum() / a[m].sum():.1%}) | "
                   f"{int(((b - a)[m] > 1e-9).sum())} of {int(m.sum())} |")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-read the current season's nflverse files")
    ap.add_argument("--out", default=str(REPORT))
    args = ap.parse_args()
    games, _, _ = prepare(refresh=args.refresh)
    refresh = {int(games["season"].max())} if args.refresh else False
    t, roster = starter_tables(games, refresh)
    miss = cause_frame(t, roster)
    names = player_names()
    ran = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    L = ["# Expected starters and availability: audit (MS-060)", "",
         f"_Generated {ran} · code `{sha}`. Starters: nflverse schedules (actual), depth charts, final injury reports and "
         "weekly rosters. Regular season and playoffs, every team-game with a known starter._", "",
         "## Who actually started", "",
         "The actual starter is the QB who took his team's first dropback (play-by-play). nflverse's schedule QB fields, "
         "which ratings-v1 reads as the actual starter, are filled with a projected starter before the game and aren't "
         "always corrected afterwards:", "",
         *schedule_lines(t), "",
         "## Who starts at QB", "",
         "Share of team-games where the rule names the actual starter. R5 is ratings-v1's rule (ADR-036), run on the "
         "schedule QB fields as ratings-v1 does. R6 runs on play-by-play starters and adds reserve lists and departures "
         "from the roster, and from 2025 the timestamped depth chart's QB1 (design_v1_1.py). 2016–22 is the clean "
         "comparison; later seasons were seen while choosing R6.", "",
         *accuracy_lines(t), "",
         "## Why R5 missed", "",
         "First matching reason, from data available before kickoff (the game-day inactive list is not).", "",
         *cause_lines(miss), "",
         "## The live forward test (stored estimates)", "",
         "The QB each stored estimate showed on the Matchups page, from its last estimate before kickoff, against the actual "
         "starter. An estimate is a snapshot: news after it (an Out designation on Friday's report, a benching) "
         "reaches the page only at the next run.", "",
         *forward_lines(games, t, miss, names),
         "## Non-QB absences", "",
         "Expected absences in starter-equivalents (sum over position groups and team-games). ratings-v1 counted "
         "injury-report statuses and reserve lists; a starter who was released or traded still counted as playing.", "",
         *absence_lines(games, refresh), ""]
    Path(args.out).write_text("\n".join(L))
    print("\n".join(L[8:16]))


if __name__ == "__main__":
    main()
