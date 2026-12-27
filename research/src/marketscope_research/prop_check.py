"""MS-146: are the prop prices in the free history real? (research/PREREGISTRATION.md Addenda AF and AY)
Our own stored responses (The Odds API, receptions, within 9 hours of kickoff) against OddsPapi's history.

    STUDY_DATABASE_URL=... python -m marketscope_research.prop_check --counts
    ODDSPAPI_API_KEY=... STUDY_DATABASE_URL=... python -m marketscope_research.lake.props --snapshotted
    STUDY_DATABASE_URL=... python -m marketscope_research.prop_check --out reports/prop-price-check.md

A check of the data, not of a strategy: it prints match rates and counts, never a value at the close, a profit
or a player's result. Runs once, when at least 30 games have a stored response and are final.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import props, provenance
from .data import _frame, connect
from .lake import props as prop_store
from .lake import store
from .lake import theoddsapi as api
from .props_v2 import player_key
from .run_football_studies import table

NEEDED_GAMES, NEEDED_PRICES, USABLE = 30, 30, 0.80
WITHIN = pd.Timedelta(minutes=5)
# Our feed's key -> the history's.
BOOKS = {"draftkings": "draftkings", "fanduel": "fanduel", "betmgm": "betmgm", "hardrockbet": "hardrockbet",
         "espnbet": "thescore", "betrivers": "betrivers", "pinnacle": "pinnacle"}
NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "hardrockbet": "Hard Rock",
         "thescore": "theScore", "betrivers": "BetRivers", "pinnacle": "Pinnacle"}
TWO_DECIMALS = {"fanduel", "betrivers", "betmgm", "ballybet"}  # the history rounds these books' prices to two decimals
# Names the two feeds spell differently, found by comparing names only.
ALIASES = {"woody marks": "joquavious marks", "ben yurosek": "benjamin yurosek", "chig okonkwo": "chigoziem okonokwo",
           "jacory croskey merritt": "jacory merritt"}
RECORD = api.root_dir() / "studies" / "prop-check.json"


def person(name: str) -> str:
    k = player_key(name)
    return ALIASES.get(k, k)


def decimal(american: int) -> float:
    return 1 + (american / 100 if american > 0 else 100 / -american)


def same(book: str, american: int, history: float) -> bool:
    """Equal once the history's rounding is allowed for (Addendum AY)."""
    return abs(decimal(american) - history) <= (0.0051 if book in TWO_DECIMALS else 0.0011)


def snapshot(payload: dict) -> dict[tuple[str, str, float, str], int]:
    """(book, player key, line, side) -> American price, for the books both feeds can have."""
    return {(BOOKS[b["key"]], person(o["description"]), float(o["point"]), o["name"].lower()): int(o["price"])
            for b in payload["bookmakers"] if b["key"] in BOOKS
            for m in b["markets"] if m["key"] == "player_receptions" for o in m["outcomes"]
            if o.get("point") is not None and o["name"].lower() in props.SIDES}


def shown(side: props.Side, book: str, american: int, t: pd.Timestamp) -> bool:
    """Was this price active at any time within five minutes of t?"""
    i, j = max(side.index(t - WITHIN), 0), side.index(t + WITHIN)
    return any(side.active[k] and same(book, american, float(side.price[k])) for k in range(i, j + 1))


def crossed_at(p: props.Props, t: pd.Timestamp, books: set[str]) -> list[dict]:
    """AE-1's rule at one moment, among the books both feeds have: the best counted price per player and side."""
    out = []
    for key in sorted(p.quotes):
        best: dict[str, dict] = {}
        for line in p.quotes[key]:
            over = p.fair(key, line, t)
            if over is None:
                continue
            for book in props.RETAIL:
                prices = p.quoted(key, line, book, t) if book in books else None
                if prices is None:
                    continue
                for side, price, prob in zip(props.SIDES, prices, (over, 1 - over), strict=True):
                    value = prob * price - 1
                    if (props.in_band(price) and props.MIN_EDGE <= value <= props.MAX_EDGE
                            and value > best.get(side, {"edge": 0})["edge"] and p.stands(key, line, book, side, t, price)):
                        best[side] = {"player_id": key[0], "side": side, "line": line, "book": book, "price": price, "edge": value}
        out += best.values()
    return out


def compare(payload: dict, at: pd.Timestamp, changes: pd.DataFrame, names: dict[str, str]) -> tuple[list[dict], list[dict], dict]:
    """One game: (every price at a line both have, crossed prices, what was left out)."""
    ours = snapshot(payload)
    p = props.Props(changes[changes["stat"] == "receptions"])
    keys = {pid: person(names[pid]) for pid, _ in p.quotes if pid in names}
    ids: dict[str, list[str]] = {}
    for pid, k in keys.items():
        ids.setdefault(k, []).append(pid)
    players = {k for _, k, _, _ in ours}
    left = {"players of ours not in the history": sum(k not in ids for k in players),
            "names two players share": sum(len(v) > 1 for v in ids.values()), "prices at a line the history lacks": 0,
            "crossed prices of players not in our snapshot": 0}
    every = []
    for (book, k, line, side), price in ours.items():
        if len(ids.get(k, [])) != 1:
            continue
        s = p.quotes[(ids[k][0], "receptions")]
        h = s[line].get(book, {}).get(side) if line in s else None
        if h is None or h.index(at + WITHIN) < 0:
            left["prices at a line the history lacks"] += 1
            continue
        every.append({"book": book, "match": shown(h, book, price, at)})
    crossed = []
    for r in crossed_at(p, at, {b for b, *_ in ours}):
        k = keys.get(r["player_id"])
        if k not in players or len(ids[k]) != 1:
            left["crossed prices of players not in our snapshot"] += 1
            continue
        mine = ours.get((r["book"], k, r["line"], r["side"]))
        crossed.append({"book": r["book"], "match": mine is not None and same(r["book"], mine, r["price"]),
                        "why": "no such line" if mine is None else "another price"})
    return every, crossed, left


def verdict(crossed: pd.DataFrame) -> str:
    if len(crossed) < NEEDED_PRICES:
        return f"undecided: {len(crossed)} crossed prices, fewer than the {NEEDED_PRICES} it needs"
    share = crossed["match"].mean()
    return f"{'usable' if share >= USABLE else 'AE-1 is unusable'}: {share:.0%} of crossed prices match, and {USABLE:.0%} is needed"


def by_book(d: pd.DataFrame) -> str:
    rows = [["All", f"{len(d):,}", f"{d['match'].mean():.0%}" if len(d) else "–"]]
    rows += [[NAMES[b], f"{len(x):,}", f"{x['match'].mean():.0%}"] for b, x in d.groupby("book")]
    return table(rows, ["Book", "Prices", "Match"])


def report(every: pd.DataFrame, crossed: pd.DataFrame, left: dict, games: int, now: str, commit: str) -> str:
    miss = crossed.loc[~crossed["match"].astype(bool), "why"].value_counts()
    return "\n".join([
        "# Are the prop prices in the free history real? (MS-146)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.prop_check`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addenda AF and AY. A check of the data: no value at the close, profit or player result was computed.", "",
        f"**Result:** {verdict(crossed)}. {games} games.", "", "## Every price in our snapshots, at a line the history also has", "", by_book(every), "",
        "## Crossed prices: does our snapshot show the history's price?", "", by_book(crossed), "",
        f"- **Misses:** {', '.join(f'{n} {k}' for k, n in miss.items()) or 'none'}.",
        *(f"- **Left out, {k}:** {n}." for k, n in left.items()), ""])


def stored(conn, final: bool = True) -> pd.DataFrame:
    """Our stored responses, one per game, with the game each belongs to."""
    return _frame(conn, f"""
        SELECT g.game_id, g.event_id::text, g.home_score IS NOT NULL AS final, p.received_at, p.payload
        FROM ingestion_runs r JOIN ingestion_payloads p ON p.ingestion_run_id = r.id
        JOIN events e ON e.provider_event_id = p.payload->>'id'
        JOIN nfl_games g ON g.event_id = e.id
        WHERE r.job_key LIKE 'props:receptions:%%' AND r.status = 'completed'
        {'AND g.home_score IS NOT NULL' if final else ''} ORDER BY p.received_at""")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--counts", action="store_true", help="how many games are ready; compares nothing")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = stored(conn, final=False)
    ready = games[games["final"]]
    print(json.dumps({"event": "prop_check.games", "stored": len(games), "final": len(ready), "needed": NEEDED_GAMES}))
    if args.counts:
        return
    if RECORD.exists() or not args.out:
        ap.error("this check has already been run once" if RECORD.exists() else "--out is needed")
    if len(ready) < NEEDED_GAMES:
        ap.error(f"it runs once {NEEDED_GAMES} games are ready (Addendum AF)")
    fixtures = store.read_manifest(store.lake_dir()).set_index("event_id")["fixture_id"]
    files = {e: prop_store.directory() / f"fixture={fixtures.get(e)}.parquet" for e in ready["event_id"]}
    if lacking := [e for e, f in files.items() if not f.exists()]:
        ap.error(f"{len(lacking)} games have no history file: run marketscope_research.lake build, then lake.props --snapshotted")
    listing = json.loads((store.lake_dir().parent / "v4_players_sport14.json").read_text())["participants"]
    names = {str(x["playerId"]): x["playerName"] for t in listing.values() for x in t["players"]}
    every, crossed, left = [], [], {}
    for r in ready.itertuples():
        a, b, c = compare(r.payload, pd.Timestamp(r.received_at), pd.read_parquet(files[r.event_id]), names)
        every, crossed = every + a, crossed + b
        left = {k: left.get(k, 0) + n for k, n in c.items()}
    e, c = pd.DataFrame(every, columns=["book", "match"]), pd.DataFrame(crossed, columns=["book", "match", "why"])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(e, c, left, len(ready), now, provenance.git_state()[0])
    args.out.write_text(out)
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps({"at": now, "games": len(ready), "verdict": verdict(c)}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
