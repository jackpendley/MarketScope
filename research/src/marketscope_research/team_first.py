"""MS-159: what a team's first touchdown should pay (research/PREREGISTRATION.md Addendum BG, BG-2 and BG-3).

    STUDY_DATABASE_URL=... python -m marketscope_research.team_first --out reports/team-first-touchdown.md   # 2023-24, runs once and freezes the formula
    ODDS_API_KEY=... python -m marketscope_research.team_first --hours 24 --cap 30                           # fair prices now, 3 credits a game
    python -m marketscope_research.team_first --seen "Player Name" +6600 BetMGM [MOST]                      # keep a price from an app, free

"First team touchdown" pays when the player scores his own team's first touchdown, whatever the other team did before. The odds feed doesn't sell it for the NFL, so a
book's price can only be read in its app. Saved prices go to <ODDS_HISTORY_DIR>/live (gitignored). Fair prices are model estimates for the owner's screen, not advice.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from . import live_props as lp
from . import player_data as data
from . import provenance
from . import touchdown_prices as td
from .data import connect
from .lake import theoddsapi as api
from .market_history import AUS_NAMES
from .props_v2 import player_key
from .run_early_totals import table

RULE = Path(__file__).parent / "team_first_rule.json"
MARKETS = ("player_anytime_td", "totals", "spreads")
WORTH = 0.20  # shown beside the fair price: errors in the estimate are large for long prices
LEAST_CHANCE = 0.02
FRESH_HOURS = 6


def implied(total, home_spread) -> tuple:
    """Expected points for home and away. home_spread is negative when home is favored."""
    return (total - home_spread) / 2, (total + home_spread) / 2


def shape(p_any, points, per_point: float) -> np.ndarray:
    """The chance of scoring the team's first touchdown, before the fitted correction."""
    return td.first_shape(p_any, np.asarray(points, float) * per_point)


def logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def fit_line(p, hit) -> list[float]:
    x, y = logit(p), np.asarray(hit, float)
    return [float(v) for v in minimize(lambda b: td.loss(1 / (1 + np.exp(-(b[0] + b[1] * x))), y).mean(), [0.0, 1.0], method="Nelder-Mead").x]


def apply(how: str, fit, p) -> np.ndarray:
    return fit * np.asarray(p, float) if how == "scale" else 1 / (1 + np.exp(-(fit[0] + fit[1] * logit(p))))


FIT = {"scale": td.fit_scale, "line": fit_line}


def lines(d: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """Pinnacle's total and home spread at each look: game_id, h, total, spread."""
    d = d[(d["book"].astype(str) == td.SHARP) & (d["market"].isin(["totals", "spreads"])) & d["side"].isin(["OVER", "HOME"])].astype({"game_id": str, "market": str})
    lead = (d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)
    out = [d[(lead >= h) & (lead <= h + 1)].sort_values("at").drop_duplicates(["game_id", "market"], keep="last").assign(h=h) for h in td.HOURS]
    w = pd.concat(out).pivot(index=["game_id", "h"], columns="market", values="point").astype(float)
    return w.rename(columns={"totals": "total", "spreads": "spread"}).dropna().reset_index()


def firsts(pbp: pd.DataFrame) -> pd.DataFrame:
    """The first touchdown of each team in each game, defense and returns included: game_id, team, scorer."""
    t = pbp[(pbp["touchdown"] == 1) & pbp["td_team"].notna()].drop_duplicates(["game_id", "td_team"])
    return t.rename(columns={"td_team": "team", "td_player_id": "scorer"})[["game_id", "team", "scorer"]]


def study(d: pd.DataFrame) -> dict:
    """d: game_id, season, shape, hit at the last look. Each season is scored with the other's fit."""
    held = {}
    for how, fit in FIT.items():
        held[how] = pd.concat([d[d["season"] == a].assign(p=lambda x, b=b: apply(how, fit(d.loc[d["season"] == b, "shape"], d.loc[d["season"] == b, "hit"]), x["shape"]))
                               for a, b in ((2023, 2024), (2024, 2023))])
    loss = {k: float(td.loss(x["p"], x["hit"]).mean()) for k, x in held.items()}
    how = min(loss, key=loss.get)
    check = td.ratio(held[how], "p", "hit")
    return {"how": how, "loss": loss, "held": held[how], "check": check, "usable": td.usable(check), "fit": FIT[how](d["shape"], d["hit"])}


def report(s: dict, commit: str, now: str) -> str:
    x = s["held"].assign(band=pd.qcut(s["held"]["p"], 5, labels=False))
    bands = [[["lowest fifth", "second", "third", "fourth", "highest fifth"][int(i)], f"{len(g):,}", f"{100 * g['p'].mean():.1f}%", f"{100 * g['hit'].mean():.1f}%"] for i, g in x.groupby("band")]
    c = s["check"]
    return "\n".join(["# A fair price for a team's first touchdown, 2023–24 (MS-159)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.team_first`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BG (BG-2). Built from Pinnacle's anytime price, total and spread 15 minutes before kickoff; each season is scored with the other's fit. "
        "**A model estimate on opened seasons: no claim, and not betting advice.**", "",
        f"**Touchdowns over expected: {c.value:.2f} ({c.low:.2f} to {c.high:.2f}) on {c.n:,} players in {c.clusters:,} games. {'Usable' if s['usable'] else 'Not usable'}.** "
        f"Correction kept: {s['how']} (held-out log loss {s['loss'][s['how']]:.5f}; the other {max(s['loss'].values()):.5f}).", "",
        table(["Players by chance", "Players", "Expected", "Happened"], bands), "",
        "No price history exists for this market, so this can't say whether any book's price is good.", "", "_Plays and player stats: nflverse (CC-BY 4.0)._", ""])


def fair(event: dict, now: pd.Timestamp, teams: dict[str, str], rule: dict) -> pd.DataFrame:
    """Every player with a two-sided Pinnacle anytime price: key, team, p."""
    rows = api.parse({"timestamp": now.isoformat(), "data": event}, lambda *_: event["id"])
    d = api.frame(rows) if rows else pd.DataFrame()
    if d.empty:
        return d
    kickoff = pd.Series({event["id"]: pd.Timestamp(event["commence_time"])})
    a = td.sharp(td.quotes(d, kickoff, ((kickoff.iloc[0] - now) / pd.Timedelta(hours=1),)), "any")
    s = d[d["book"].astype(str) == td.SHARP]
    total, spread = (s[(s["market"].astype(str) == m) & (s["side"].astype(str) == k)]["point"] for m, k in (("totals", "OVER"), ("spreads", "HOME")))
    if a.empty or total.empty or spread.empty:
        return pd.DataFrame()
    home, away = AUS_NAMES[event["home_team"]], AUS_NAMES[event["away_team"]]
    points = dict(zip((home, away), implied(float(total.iloc[0]), float(spread.iloc[0]))))
    a = a.assign(key=a["who"], team=a["who"].map(teams))
    a = a[a["team"].isin(list(points))]
    raw = shape(a["raw"] - lp.TD_RULE["margin_share"] * a["margin"], a["team"].map(points), rule["touchdowns_per_point"])
    a["p"] = apply(rule["how"], rule["fit"], raw)
    return a.assign(game=f"{event['away_team']} at {event['home_team']}", event=event["id"], kickoff=event["commence_time"], seen=now.isoformat(timespec="seconds"))[
        ["key", "team", "p", "game", "event", "kickoff", "seen"]].sort_values("p", ascending=False).reset_index(drop=True)


def rosters(season: int) -> dict[str, str]:
    """Each player's latest team this season. Two players with one name are left out."""
    s = data.read("stats", (season,)).sort_values("week").drop_duplicates("player_id", keep="last")
    s = s.assign(key=s["player_display_name"].map(player_key)).drop_duplicates("key", keep=False)
    return dict(zip(s["key"], s["team"]))


def shown(d: pd.DataFrame) -> str:
    d = d[d["p"] >= LEAST_CHANCE]
    return table(["Player", "Team", "Chance (model estimate)", "Fair price", f"{100 * WORTH:.0f}% better than fair"],
                 [[r.key.title(), r.team, f"{100 * r.p:.1f}%", lp.at_least(1 / r.p), lp.at_least((1 + WORTH) / r.p)] for r in d.itertuples()])


def keep(folder: Path, args: list[str], now: pd.Timestamp) -> str:
    """Saves one price seen in an app beside the latest fair chance."""
    key, price, book, most = player_key(args[0]), lp.decimal(int(args[1])), args[2], float(args[3]) if len(args) > 3 else None
    f = folder / "team-first-fair.csv"
    d = pd.read_csv(f) if f.exists() else pd.DataFrame(columns=["key", "seen", "kickoff"])
    d = d[(d["key"] == key) & (pd.to_datetime(d["kickoff"], utc=True) > now) & (now - pd.to_datetime(d["seen"], utc=True) <= pd.Timedelta(hours=FRESH_HOURS))]
    if d.empty:
        raise ValueError(f"no fair price for {args[0]} from the last {FRESH_HOURS} hours: run --hours first")
    r = d.sort_values("seen").iloc[-1]
    log = folder / "team-first-prices.csv"
    pd.DataFrame([{**{c: r[c] for c in ("event", "game", "kickoff", "key", "team")}, "at": now.isoformat(timespec="seconds"), "book": book, "price": price, "p": r["p"], "most": most}]).to_csv(
        log, mode="a", header=not log.exists(), index=False)
    n = len(pd.read_csv(log))
    return f"{args[0]}: {100 * (r['p'] * price - 1):+.0f}% against our estimate of {lp.at_least(1 / r['p'])}. {n} price{'s' if n > 1 else ''} saved."


def develop(out: Path, ap: argparse.ArgumentParser) -> None:
    from . import run_touchdown_prices as rt
    if RULE.exists():
        ap.error("the formula is frozen (Addendum BG)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, _ = rt.load(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = td.quotes(api.load("props", rt.SEASONS), kickoff)
    a = td.sharp(q, "any").query("h == @td.LAST")
    main_lines = pd.concat([pd.read_parquet(f, columns=["game_id", "at", "book", "market", "side", "point"]).astype({"book": str, "market": str, "side": str, "game_id": str})
                            for y in rt.SEASONS for f in sorted((api.root_dir() / "main" / f"season={y}").glob("*.parquet"))])
    stats = data.read("stats", rt.SEASONS)
    who = rt.played().merge(stats[["game_id", "player_id", "team"]].drop_duplicates(["game_id", "player_id"]), on=["game_id", "player_id"])
    pbp = pd.concat([pd.read_parquet(data.directory() / f"play_by_play_{y}.parquet", columns=["game_id", "touchdown", "td_team", "td_player_id"]) for y in rt.SEASONS])
    d = a.merge(lines(main_lines, kickoff), on=["game_id", "h"]).merge(who, left_on=["game_id", "who"], right_on=["game_id", "key"]).merge(games[["game_id", "season", "home_team"]], on="game_id")
    d = d.merge(firsts(pbp), on=["game_id", "team"], how="left")
    home, away = implied(d["total"], d["spread"])
    per_point = lp.TD_RULE["touchdowns_per_point"]
    d["shape"] = shape(d["raw"] - lp.TD_RULE["margin_share"] * d["margin"], np.where(d["team"] == d["home_team"], home, away), per_point)
    d["hit"] = (d["scorer"] == d["player_id"]).astype(float)
    s = study(d)
    commit, now = provenance.git_state(root())[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    text = report(s, commit, now)
    out.write_text(text)
    if s["usable"]:
        RULE.write_text(json.dumps({"how": s["how"], "fit": np.round(s["fit"], 4).tolist(), "touchdowns_per_point": per_point}, indent=2) + "\n")
    print(text)


def root() -> Path:
    return Path(__file__).resolve().parents[3]


def main() -> None:
    folder, now = api.root_dir() / "live", pd.Timestamp.now(tz="UTC")
    argv = sys.argv[1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--hours", type=float)
    ap.add_argument("--cap", type=int, help="the most credits this run may cost")
    ap.add_argument("--seen", nargs="+", metavar=("PLAYER", "PRICE"), help="player, American price, book and optionally the largest bet allowed")
    if "--seen" in argv:  # argparse would take a price such as -115 for an option
        rest = argv[argv.index("--seen") + 1:]
        if not 3 <= len(rest) <= 4:
            ap.error("--seen needs a player, a price, a book and optionally the largest bet")
        print(keep(folder, rest, now))
        return
    args = ap.parse_args(argv)
    if args.out:
        develop(args.out, ap)
        return
    if args.hours is None or args.cap is None:
        ap.error("give --hours and --cap, or --out, or --seen")
    if not RULE.exists():
        ap.error("the formula hasn't been checked and frozen yet")
    rule = json.loads(RULE.read_text())
    client = api.Client(os.environ["ODDS_API_KEY"], base=lp.LIVE)
    games = lp.soon(json.loads(client.get("/events", ())[0]), now, args.hours)
    teams = rosters(now.year if now.month >= 8 else now.year - 1)
    folder.mkdir(parents=True, exist_ok=True)
    spent, left = 0, None
    for e in games:
        if spent + len(MARKETS) > args.cap:
            print(f"Stopped: another game could pass the cap of {args.cap} credits.")
            break
        body, cost, left = client.get(f"/events/{e['id']}/odds", (("bookmakers", td.SHARP), ("markets", ",".join(MARKETS)), ("oddsFormat", "decimal")))
        spent += len(MARKETS) if cost is None else cost
        at = pd.Timestamp.now(tz="UTC")
        (folder / f"tf_{e['id']}_{api.stamp(at)}.json.gz").write_bytes(gzip.compress(body, 6))
        d = fair(json.loads(body), at, teams, rule)
        if d.empty:
            print(f"{e['away_team']} at {e['home_team']}: Pinnacle has no anytime touchdown prices yet.\n")
            continue
        log = folder / "team-first-fair.csv"
        d.to_csv(log, mode="a", header=not log.exists(), index=False)
        print(f"{d['game'].iloc[0]}\n\n{shown(d)}\n")
    print(f"{len(games)} games. This cost {spent} credits; {left if left is not None else 'unknown'} left. Compare with \"first team touchdown\" in the app, not \"first touchdown\".")


if __name__ == "__main__":
    main()
