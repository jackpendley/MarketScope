"""MS-183: fantasy apps' lines that differ from Pinnacle's (research/PREREGISTRATION.md Addenda BS and BU). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_fantasy_lines --fit --out reports/fantasy-rule.md     # part 1, once: 2023 chooses, 2024 checks
    STUDY_DATABASE_URL=... python -m marketscope_research.run_fantasy_lines --names                                 # picks on names no roster has; no result is shown
    STUDY_DATABASE_URL=... python -m marketscope_research.run_fantasy_lines --final --out reports/fantasy-lines.md  # BS-1, once, after the other sealed tests

Pinnacle's chance is moved from its line to the app's with the shape frozen in fantasy_rule.json. Analysis of past prices, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import nbinom, norm

from . import evaluation as evl
from . import props_v2 as pv
from . import provenance
from . import run_crossed as rc
from . import run_final_test as ft
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_next_tests import once
from .run_prizepicks import BREAK_EVEN, FLEX5, LEAST, ONCE, SURE, app_lines

RULE = Path(__file__).parent / "fantasy_rule.json"
RECORD = rc.STUDIES / "fantasy-lines.json"
BEFORE = {**rc.BEFORE, "run_crossed": rc.RECORD.name}
APP = "prizepicks"
NAMES = {"prizepicks": "PrizePicks", "underdog": "Underdog", "pick6": "Pick6", "dabble_us_dfs": "Dabble", "parlayplay": "ParlayPlay"}
MOST_GAP = 0.10
ENOUGH = 100  # fewer moved lines than this can't choose a shape
OFF, POOR = 0.03, 0.50
ALL3 = {3: 6.0}
UNSHAPED = ("carries",)  # Pinnacle hardly priced rush attempts in 2023-24, so they count only on its own line


# --- the shapes: a whole-number result around Pinnacle's line ----------------------------------------------------------------

def below(shape: str, k, mean, line, par):
    """P(result <= k)."""
    if shape == "normal":
        return norm.cdf((k + 0.5 - mean) / (par[0] * line ** par[1]))
    return nbinom.cdf(k, par[0], par[0] / (par[0] + mean))


def over(shape: str, to, mean, line, par):
    """P(result > to), leaving out a result that lands on a whole-number line."""
    under = below(shape, np.ceil(to) - 1, mean, line, par)
    more = 1 - below(shape, np.floor(to), mean, line, par)
    return more / np.maximum(more + under, 1e-12)


def centre(shape: str, p, line, par) -> np.ndarray:
    """The mean at which the chance above Pinnacle's line is Pinnacle's."""
    p, line = np.asarray(p, float), np.asarray(line, float)
    lo, hi = (line - 400 if shape == "normal" else np.full_like(line, 1e-6)), line * 4 + 400
    for _ in range(60):
        mid = (lo + hi) / 2
        high = over(shape, line, mid, line, par) > p
        lo, hi = np.where(high, lo, mid), np.where(high, mid, hi)
    return (lo + hi) / 2


def moved(shape: str, p, line, to, par) -> np.ndarray:
    """Pinnacle's chance of more at `line`, moved to the line `to`. Its own chance where the lines are the same."""
    p, line, to = (np.asarray(x, float) for x in (p, line, to))
    got = over(shape, to, centre(shape, p, line, par), line, par)
    return np.where(line == to, p, got)


def at_line(stat: str, rule: dict[str, dict], p, line, to) -> np.ndarray:
    """Pinnacle's chance at `to`; empty at another line when the stat has no shape."""
    if stat in rule:
        return moved(rule[stat]["shape"], p, line, to, rule[stat]["numbers"])
    return np.where(np.asarray(line, float) == np.asarray(to, float), np.asarray(p, float), np.nan)


def unlikely(x: np.ndarray, shape: str, d: pd.DataFrame) -> float:
    """How unlikely the results are (minus the log likelihood) with these numbers, which are searched on a log scale where they must be positive."""
    par = (np.exp(x[0]), x[1]) if shape == "normal" else (np.exp(x[0]),)
    line, k = d["line"].to_numpy(float), d["actual"].to_numpy(float)
    mean = centre(shape, d["p"], line, par)
    chance = below(shape, k, mean, line, par) - below(shape, k - 1, mean, line, par)
    return float(-np.log(np.maximum(chance, 1e-9)).sum())


def fit_shape(shape: str, d: pd.DataFrame) -> tuple[float, ...]:
    start = [np.log(max(d["line"].median(), 1) ** 0.5), 0.5] if shape == "normal" else [np.log(5.0)]
    x = minimize(unlikely, start, args=(shape, d), method="Nelder-Mead", options={"xatol": 1e-3, "fatol": 1e-2}).x
    return (float(np.exp(x[0])), float(x[1])) if shape == "normal" else (float(np.exp(x[0])),)


# --- Pinnacle's lines ------------------------------------------------------------------------------------------------------

def pinnacle(q: pd.DataFrame) -> pd.DataFrame:
    """Its evenest line at each look."""
    p = q[(q["book"] == pv.SHARP) & (q["line"] > 0)]
    return p.assign(even=(p["p"] - 0.5).abs()).sort_values(["even", "line"], kind="stable").drop_duplicates(pv.KEY)[[*pv.KEY, "line", "p"]]


def own_moves(q: pd.DataFrame, actual: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pinnacle's last line with the result, and each earlier line of its own that differed, as `to`."""
    p = pinnacle(q)
    a = actual[[*ONCE, "actual"]].drop_duplicates(ONCE).dropna()
    last = p[p["h"] == pv.HOURS[-1]].drop(columns="h").merge(a, on=ONCE)
    m = last.merge(p[p["h"] > pv.HOURS[-1]][[*ONCE, "h", "line"]].rename(columns={"line": "to"}), on=ONCE)
    m = m[(m["to"] != m["line"]) & (m["to"] != m["actual"])]
    return last, m.assign(over=(m["actual"] > m["to"]).astype(float))


def log_loss(p, won) -> float:
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return float(-(np.log(np.where(np.asarray(won) == 1, p, 1 - p))).mean())


def fit(q: pd.DataFrame, actual: pd.DataFrame) -> dict[str, dict]:
    """For each stat, the shape that best moves Pinnacle's last price to its own earlier lines (2023 only)."""
    last, moves = own_moves(q, actual)
    out = {}
    for stat, d in last.groupby("stat"):
        m, got = moves[moves["stat"] == stat], {}
        for shape in ("normal", "count"):
            par = fit_shape(shape, d)
            got[shape] = (par, log_loss(moved(shape, m["p"], m["line"], m["to"], par), m["over"]) if len(m) else np.inf)
        shape = "count" if len(m) >= ENOUGH and got["count"][1] < got["normal"][1] else "normal"
        out[str(stat)] = {"shape": shape, "numbers": [round(x, 5) for x in got[shape][0]], "lines": len(d), "moved": len(m), "log_loss": {k: round(v[1], 5) for k, v in got.items()}}
    return out


def honest(q: pd.DataFrame, actual: pd.DataFrame, rule: dict[str, dict]) -> pd.DataFrame:
    """Pinnacle's own moved lines: the likelier side's average chance and the share it won, for each stat."""
    _, m = own_moves(q, actual)
    m = m[m["stat"].isin(list(rule))]
    p = np.concatenate([[]] + [moved(rule[s]["shape"], d["p"], d["line"], d["to"], rule[s]["numbers"]) for s, d in m.groupby("stat")])
    m = pd.concat([d for _, d in m.groupby("stat")]).assign(chance=np.maximum(p, 1 - p), won=lambda x: np.where(p >= 0.5, x["over"], 1 - x["over"]))
    return m.groupby("stat").agg(moved=("won", "size"), chance=("chance", "mean"), won=("won", "mean"))


# --- the rule --------------------------------------------------------------------------------------------------------------

def both_ways(d: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """PrizePicks' lines that offer more and less, and how many were left out: a line offered one way can carry its own payout."""
    on = ["game_id", "at", "market", "player", "point"]
    mine = d["book"].astype(str) == APP
    sides = d[mine].astype({c: str for c in ("game_id", "market", "side", "player")}).groupby(on)["side"].transform("nunique")
    alone = sides.index[sides < 2]
    return d.drop(alone), int(d.loc[alone].astype({c: str for c in ("game_id", "market", "player")})[on].drop_duplicates().shape[0])


def priced(lines: pd.DataFrame, q: pd.DataFrame, rule: dict[str, dict]) -> tuple[pd.DataFrame, int]:
    """Every app line with Pinnacle's chance there, its likelier side, and how many differ by too much to be believed."""
    m = lines[lines["stat"].isin([*rule, *UNSHAPED])].merge(pinnacle(q).rename(columns={"line": "pin_line"}), on=pv.KEY)
    parts = [d.assign(there=at_line(s, rule, d["p"], d["pin_line"], d["line"])) for s, d in m.groupby("stat")]
    m = pd.concat(parts, ignore_index=True) if parts else m.assign(there=[])
    m = m[m["there"].notna()]
    far = (m["there"] - m["p"]).abs() > MOST_GAP
    m = m[~far].reset_index(drop=True)
    return m.assign(side=np.where(m["there"] >= 0.5, "over", "under"), chance=np.maximum(m["there"], 1 - m["there"])), int(far.sum())


def picks(m: pd.DataFrame, least: float = LEAST, most: float = 1.01) -> pd.DataFrame:
    """The first look at which a side is worth it, once per player and stat."""
    s = m[m["chance"].between(least, most, inclusive="left")]
    return s.sort_values("h", ascending=False, kind="stable").drop_duplicates(ONCE).reset_index(drop=True)


def settle(p: pd.DataFrame, actual: pd.DataFrame, q: pd.DataFrame, rule: dict[str, dict]) -> pd.DataFrame:
    """`won` is empty for a push or a player with no result. `close` is the pick's chance at Pinnacle's last look."""
    p = p.merge(actual[[*ONCE, "actual"]].drop_duplicates(ONCE), on=ONCE, how="left")
    beat = np.where(p["side"] == "over", p["actual"] - p["line"], p["line"] - p["actual"])
    p["won"] = np.where(np.isnan(beat) | (beat == 0), np.nan, (beat > 0).astype(float))
    p["above"] = p["won"] - BREAK_EVEN
    last = pinnacle(q)
    last = last[last["h"] == pv.HOURS[-1]].drop(columns="h").rename(columns={"line": "last_line", "p": "last_p"})
    p = p.merge(last, on=ONCE, how="left").assign(close=np.nan)
    for s in p["stat"].unique():
        at = (p["stat"] == s) & p["last_p"].notna()
        p.loc[at, "close"] = at_line(s, rule, p.loc[at, "last_p"], p.loc[at, "last_line"], p.loc[at, "line"])
    p["close"] = np.where(p["side"] == "over", p["close"], 1 - p["close"])
    return p


def entries(p: pd.DataFrame, size: int, pays: dict[int, float], draws: int = 200, seed: int = 2026) -> tuple[evl.Boot | None, int]:
    """Average profit per unit of entries of `size` picks from different games of one week, drawn at random. The range resamples weeks."""
    rng, got = np.random.default_rng(seed), []
    for w, d in p.dropna(subset=["won"]).groupby(p["game_id"].str[:7]):
        by = [x["won"].to_numpy() for _, x in d.groupby("game_id")]
        if len(by) >= size:
            got.append((w, np.mean([pays.get(int(sum(rng.choice(by[i]) for i in rng.choice(len(by), size, replace=False))), 0.0) - 1 for _ in range(draws)])))
    d = pd.DataFrame(got, columns=["week", "profit"])
    return (evl.mean_bootstrap(d, "profit", "week") if len(d) >= 5 else None), len(d)


# --- the reports -----------------------------------------------------------------------------------------------------------

HEAD = ["Picks", "Count", "Decided", "Chance given", "Won (95%)", "Chance at Pinnacle's last look"]


def share(p: pd.DataFrame, col: str) -> str:
    d = p.dropna(subset=[col])
    if d["game_id"].nunique() < 10:
        return "–"
    b = evl.mean_bootstrap(d, col, "game_id")
    return f"{100 * b.value:.1f}% ({100 * b.low:.1f} to {100 * b.high:.1f})"


def row(label: str, p: pd.DataFrame) -> list:
    return [label, f"{len(p):,}", f"{int(p['won'].notna().sum()):,}", f"{100 * p['chance'].mean():.1f}%" if len(p) else "–", share(p, "won"), share(p, "close")]


def read(d: pd.DataFrame, q: pd.DataFrame, kickoff: pd.Series, rule: dict[str, dict]) -> tuple[dict[str, pd.DataFrame], dict]:
    """Each app's priced lines, and what was left out."""
    d, alone = both_ways(ft.untagged(d))
    got = {a: priced(app_lines(d, kickoff, a), q, rule) for a in NAMES if (d["book"].astype(str) == a).any()}
    return {a: m for a, (m, _) in got.items()}, {"one_way": alone, "too_far": {a: n for a, (_, n) in got.items()}}


def verdict(p: pd.DataFrame) -> evl.Boot | None:
    d = p.dropna(subset=["above"])
    return evl.mean_bootstrap(d, "above", "game_id") if d["game_id"].nunique() >= 10 else None


def final_report(apps: dict[str, pd.DataFrame], left: dict, lost: int, actual: pd.DataFrame, q: pd.DataFrame, rule: dict[str, dict], title: str, commit: str, now: str) -> tuple[str, dict]:
    done = {a: settle(picks(m), actual, q, rule) for a, m in apps.items()}
    p = done[APP]
    b = verdict(p)
    passes = bool(b and b.low > 0)
    shown = "too few to say" if b is None else f"{100 * b.value:+.1f} points ({100 * b.low:+.1f} to {100 * b.high:+.1f})"
    near, high = (settle(picks(apps[APP], *x), actual, q, rule) for x in ((BREAK_EVEN, LEAST), (SURE,)))
    same = p["line"] == p["pin_line"]
    rows = [row("**PrizePicks, 55% or more (BS-1)**", p), *(row(y, x) for y, x in p.groupby(p["game_id"].str[:4])), *(row(s, x) for s, x in p.groupby("stat")), *(row(f"{h:g} hours before kickoff", x) for h, x in p.groupby("h")),
            row("More", p[p["side"] == "over"]), row("Less", p[p["side"] == "under"]), row("Same line as Pinnacle's", p[same]), row("A different line", p[~same]),
            row("Worth 54.3 to 55%", near), row("Worth 57% or more", high), *(row(f"{NAMES[a]}, 55% or more", x) for a, x in done.items() if a != APP)]
    kinds = [(name, *entries(p, n, pays)) for name, n, pays in (("Five flexible picks", 5, FLEX5), ("Three picks that must all win", 3, ALL3))]
    out = "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_fantasy_lines`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addenda BS and BU. 95% ranges, resampling games. **Analysis, not betting advice.**", "",
        f"**BS-1, wins less the 54.3% that five flexible picks need: {shown} on {int(p['won'].notna().sum()):,} picks. {'It passes' if passes else 'Not proven'}.**", "",
        table(HEAD, rows), "", "Only the sentence above the table is a test. Everything in the table is shown beside it and never claimed.", "",
        "## Whole entries, drawn at random from one week's picks (never claimed)", "",
        table(["Entry", "Average profit per entry (95%, resampling weeks)", "Weeks"], [[k, "–" if x is None else f"{100 * x.value:+.1f}% ({100 * x.low:+.1f} to {100 * x.high:+.1f})", w] for k, x, w in kinds]), "",
        f"Left out: {left['one_way']:,} PrizePicks lines offered one way only; {sum(left['too_far'].values()):,} lines at all apps more than 10 points from Pinnacle's own chance. {lost} picks are on a name that is on no roster.", "",
        "The source calls these apps' prices \"indicative only\". Whether an app changes a payout, refuses an entry or limits a winner isn't in the data.", "", "_Results: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])
    return out, {"BS-1": {"passes": passes, "picks": len(p), "decided": int(p["won"].notna().sum()), "above": [b.value, b.low, b.high] if b else None}}


def fit_report(rule: dict, check: pd.DataFrame, apps: dict[str, pd.DataFrame], commit: str, now: str) -> str:
    stats = rule["stats"]
    pct = lambda x: f"{100 * x:.1f}%"  # noqa: E731
    both = pd.concat([x.assign(app=a) for a, x in apps.items()], ignore_index=True)
    return "\n".join(["# Moving Pinnacle's chance to a fantasy app's line (MS-183, part 1)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_fantasy_lines --fit`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BS and its Amendment A. Chosen on 2023, checked on 2024; no 2025 or 2026 price is read. **Development, no claim. Analysis, not betting advice.**", "",
        "## The shape chosen on 2023", "", "Log loss at Pinnacle's own earlier lines that differ from its last; lower is better.", "",
        table(["Stat", "Lines", "Moved lines", "Normal", "Count", "Chosen"], [[s, f"{v['lines']:,}", f"{v['moved']:,}", f"{v['log_loss']['normal']:.4f}", f"{v['log_loss']['count']:.4f}", v["shape"]] for s, v in stats.items()]), "",
        "## Are the moved chances honest on 2024?", "", "Pinnacle's own moved lines, for the side it makes likelier.", "",
        table(["Stat", "Moved lines", "Chance given", "Won"], [[s, f"{int(r.moved):,}", pct(r.chance), pct(r.won)] for s, r in check.iterrows()]), "",
        "## The apps' lines on 2024", "", table(HEAD, [*(row(f"**{NAMES[a]}, 55% or more**", x) for a, x in apps.items()), *(row(f"Both, {s}", x) for s, x in both.groupby("stat"))]), "",
        f"Dropped: {', '.join(rule['dropped']) or 'none'}. A stat is dropped only if its 2024 picks won less than half **and** its moved chances are off by more than 3 points. Pinnacle hardly priced rush attempts in these seasons, so they have no shape and count only where the app's line is Pinnacle's own.", "",
        "_Results: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])


# --- the runs ----------------------------------------------------------------------------------------------------------------

def choose(check: pd.DataFrame, p: pd.DataFrame) -> list[str]:
    """The stats whose 2024 picks won less than half and whose moved chances are off by more than 3 points."""
    won = p.groupby("stat")["won"].mean()
    return [str(s) for s, r in check.iterrows() if s in won.index and won[s] < POOR and abs(r["chance"] - r["won"]) > OFF]


def run_fit(args, commit: str, now: str) -> str:
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        f = ft.football(conn, ft.OPENED)
    q = pv.quotes(ft.untagged(api.load("props", ft.OPENED)), f.kickoff)
    year = q["game_id"].str[:4]
    stats = fit(q[year == "2023"], f.actual)
    q = q[year == "2024"]
    check = honest(q, f.actual, stats)
    d = pd.concat([api.load(k, [2024]).astype({"book": str}) for k in ("fantasy", "apps")], ignore_index=True)
    apps, _ = read(d, q, f.kickoff, stats)
    apps = {a: settle(picks(m), f.actual, q, stats) for a, m in apps.items() if a in (APP, "underdog")}
    dropped = choose(check, pd.concat(apps.values(), ignore_index=True))
    rule = {"stats": stats, "dropped": dropped}
    RULE.write_text(json.dumps(rule, indent=2) + "\n")
    return fit_report(rule, check, apps, commit, now)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("fit", "names", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.fit:
        once(RULE, args.out, ap)
    else:
        left = [k for k, name in BEFORE.items() if not (rc.STUDIES / name).exists()]
        if left and args.final:
            ap.error(f"{', '.join(left)} must run first (Addendum BS)")
        if args.final:
            once(RECORD, args.out, ap)
        if not RULE.exists():
            ap.error("run --fit first")
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.fit:
        out = run_fit(args, commit, now)
        args.out.write_text(out)
        print(out)
        return
    rule = json.loads(RULE.read_text())
    stats = {s: v for s, v in rule["stats"].items() if s not in rule["dropped"]}
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if not ft.season_over(conn):
            ap.error("2026 games of weeks 1 to 17 are still to be played (Addendum BU)")
        f = ft.football(conn, ft.SEALED)
    q = pv.quotes(ft.untagged(api.load("props", ft.SEALED, final_test=True)), f.kickoff)
    apps, left_out = read(api.load("apps", ft.SEALED, final_test=True), q, f.kickoff, stats)
    p = picks(apps[APP])
    bad = p[ft.unmatched(p, "key", f.known)]
    if args.names:
        print(f"{len(p)} picks, {len(bad)} with a name on no roster: {bad['key'].value_counts().to_dict()}")
        return
    if len(p) and len(bad) / len(p) > ft.MOST_UNMATCHED:
        raise SystemExit(f"{len(bad)} of {len(p)} picks have a name that is on no roster. Fix the names first.")
    out, record = final_report(apps, left_out, len(bad), f.actual, q, stats, "PrizePicks' lines against Pinnacle's, 2025–26 (MS-183)", commit, now)
    args.out.write_text(out)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms183-fantasy-lines", inputs=[{"table": "nfl_games", "rows": len(f.games)}, {"table": "the-odds-api apps", "rows": sum(len(m) for m in apps.values())}], extra=record))
    print(out)


if __name__ == "__main__":
    main()
