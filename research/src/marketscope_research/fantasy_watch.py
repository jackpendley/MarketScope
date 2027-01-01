"""MS-185: keep a record of fantasy picks worth more than they cost, in the cloud (Addendum BT, ADR-191).

    FANTASY_DATABASE_URL=... ODDS_API_KEY=... python -m marketscope_research.fantasy_watch --minutes 320

Every hour from 48 to 6 hours before kickoff, then every 10 minutes. A look costs at most 24 credits a game and is written at full price before
it is paid for, so a crash can't pay twice or pass the month's limit. It writes only `fantasy_looks`. It sends nothing and prints counts only:
its logs are public. **The picks stay unread until Addendum BS has run.**
"""

from __future__ import annotations

import argparse
import json
import os
import time

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from . import fantasy_live as f
from .lake import theoddsapi as api
from .live_props import LIVE

LOOKS = (*range(48 * 60, 6 * 60, -60), *range(6 * 60, 0, -10))  # planned minutes before kickoff
MOST = {"2027-01": 75_000}  # credits a month, as Jack approved; a month that isn't here spends nothing
COST, KEEP_LEFT = len(f.ASKED), 5_000
BAR = 0.542  # each pick of six flexible ones
FOLLOWED = ["app", "market", "key", "side", "line", "multiplier"]
MOST_FAILURES = 6


def due(kickoff: pd.Timestamp, now: pd.Timestamp) -> int | None:
    """The look a game is due now, or nothing when it is more than 48 hours away or has started."""
    lead = (kickoff - now) / pd.Timedelta(minutes=1)
    return min((x for x in LOOKS if x >= lead), default=None) if 0 < lead <= LOOKS[0] else None


def wait(kickoffs: list[pd.Timestamp], now: pd.Timestamp) -> float | None:
    """Seconds until the next planned look at any of these games."""
    leads = [(k - now) / pd.Timedelta(minutes=1) for k in kickoffs]
    waits = [lead - max(x for x in LOOKS if x < lead) for lead in leads if lead > LOOKS[-1]]
    return 60 * min(waits) if waits else None


class Store:
    """`fantasy_looks` is the only table it changes."""

    def __init__(self, conn: psycopg.Connection):
        self.c = conn

    def games(self, now: pd.Timestamp) -> list[tuple]:
        """Games in reach: id, feed id, kickoff."""
        rows = self.c.execute("""SELECT id, provider_event_id, commence_time_utc FROM events WHERE commence_time_utc > %s AND commence_time_utc <= %s
                                 ORDER BY commence_time_utc, id""", (now.to_pydatetime(), (now + pd.Timedelta(minutes=LOOKS[0])).to_pydatetime())).fetchall()
        return [(i, feed, pd.Timestamp(k)) for i, feed, k in rows]

    def claim(self, event, look: int, now: pd.Timestamp) -> bool:
        """Write the look at full price. False when it was already made or the month's credits don't cover it."""
        return self.c.execute("""INSERT INTO fantasy_looks (event_id, look, checked_at, credits_used)
                                 SELECT %(e)s, %(l)s, %(t)s, %(c)s
                                 WHERE (SELECT coalesce(sum(credits_used), 0) FROM fantasy_looks WHERE checked_at >= date_trunc('month', %(t)s::timestamptz, 'UTC')) + %(c)s <= %(m)s
                                 ON CONFLICT DO NOTHING RETURNING look""",
                              {"e": event, "l": look, "t": now.to_pydatetime(), "c": COST, "m": MOST.get(now.strftime("%Y-%m"), 0)}).fetchone() is not None

    def followed(self, event) -> list[dict]:
        """Every pick kept at an earlier look at this game."""
        return [r[0] for r in self.c.execute("""SELECT DISTINCT jsonb_build_object('app', p->'app', 'market', p->'market', 'key', p->'key', 'side', p->'side', 'line', p->'line', 'multiplier', p->'multiplier')
                                                FROM fantasy_looks, jsonb_array_elements(picks) p WHERE event_id = %s""", (event,)).fetchall()]

    def save(self, event, look: int, credits: int, sides: int, picks: list[dict]) -> None:
        self.c.execute("UPDATE fantasy_looks SET credits_used = %s, sides = %s, picks = %s WHERE event_id = %s AND look = %s", (credits, sides, Jsonb(picks), event, look))


def kept(d: pd.DataFrame, followed: list[dict], now: pd.Timestamp) -> tuple[int, list[dict]]:
    """How many sides could be priced, and the picks to store: those at the bar now, and every one kept before, offered or not."""
    p = f.picks(d, now)
    p = p.assign(key=p["player"].map(f.player_key), multiplier=p["multiplier"].astype(object).where(p["multiplier"].notna(), None))
    named = lambda r: tuple(r[c] for c in FOLLOWED)  # noqa: E731
    before = {named(x) for x in followed}
    out, done = [], set()
    for r in p.to_dict("records"):
        if r["chance"] * (r["multiplier"] or 1) >= BAR or named(r) in before:
            done.add(named(r))
            out.append({**{c: r[c] for c in FOLLOWED}, "chance": round(r["chance"], 4), "lowest": round(r["lowest"], 4), "sharps": int(r["sharps"]), "same": int(r["same_line"]), "offered": True})
    fresh = f.fair(d[now - d["updated"] <= f.FRESH])
    for x in sorted(before - done, key=str):
        x = dict(zip(FOLLOWED, x))
        seen = f.at_line(fresh[(fresh["market"] == x["market"]) & (fresh["key"] == x["key"])], x["market"], x["side"], x["line"])
        sharp = pd.Series([p for b, (p, _) in seen.items() if b in f.SHARP], dtype=float)
        enough = len(sharp) >= f.SHARPS
        still = d[(d["book"] == x["app"]) & (d["market"] == x["market"]) & (d["key"] == x["key"]) & (d["side"] == x["side"]) & (d["line"] == x["line"])]
        out.append({**x, "chance": round(float(sharp.median()), 4) if enough else None, "lowest": round(float(sharp.min()), 4) if enough else None, "sharps": len(sharp),
                    "same": sum(line == x["line"] for b, (_, line) in seen.items() if b in f.SHARP),
                    "offered": any(m == (x["multiplier"] or 1) for m in still["multiplier"].fillna(1.0))})
    return len(p), out


def look(store: Store, client, now: pd.Timestamp) -> dict:
    """One pass over the games that are due."""
    found = {"looks": 0, "picks": 0, "credits": 0, "failed": 0}
    for event, feed, kickoff in store.games(now):
        planned = due(kickoff, now)
        if planned is None or not store.claim(event, planned, now):
            continue
        try:
            body, cost, left = client.get(f"/events/{feed}/odds", [("bookmakers", ",".join([*f.SHARP, *f.OTHERS, *f.APPS])), ("markets", ",".join(f.ASKED)), ("oddsFormat", "decimal"), ("includeMultipliers", "true")])
        except (RuntimeError, api.HistoryError, OSError):
            found["failed"] += 1  # the claim keeps its full price, and its picks stay null
            continue
        d = pd.DataFrame(f.read(json.loads(body)), columns=f.COLUMNS)
        sides, p = kept(d, store.followed(event), now) if len(d) else (0, [])
        store.save(event, planned, COST if cost is None else cost, sides, p)
        found["looks"] += 1
        found["picks"] += sum(x["offered"] and (x["chance"] or 0) * (x["multiplier"] or 1) >= BAR for x in p)
        found["credits"] += COST if cost is None else cost
        if left is not None and left < KEEP_LEFT:
            raise SystemExit("Too few credits left in the plan: stopped.")
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=0, help="keep looking this long; 0 looks once")
    args = ap.parse_args()
    client = api.Client(os.environ["ODDS_API_KEY"], base=LIVE)
    end, failures, games = time.monotonic() + 60 * args.minutes, 0, []
    while True:
        now = pd.Timestamp.now(tz="UTC")
        try:  # a connection for each pass: most of the time is spent waiting
            with psycopg.connect(os.environ["FANTASY_DATABASE_URL"], autocommit=True, connect_timeout=15, prepare_threshold=None) as conn:
                store = Store(conn)
                found = look(store, client, now)
                games = store.games(now)
            failures = failures + 1 if found["failed"] and not found["looks"] else 0
            if found["looks"] or found["failed"]:
                print(" ".join(f"{k}={v}" for k, v in found.items()), flush=True)
        except psycopg.Error as e:
            failures += 1
            print(f"Look failed ({failures} in a row): {type(e).__name__}", flush=True)
        if failures >= MOST_FAILURES or (failures and not args.minutes):
            raise SystemExit(1)
        pause = wait([k for _, _, k in games], pd.Timestamp.now(tz="UTC")) if games else None
        pause = min(max(pause or 600, 5), 600)
        if time.monotonic() + pause > end or not games:
            break
        time.sleep(pause + 1)
    if os.environ.get("GITHUB_OUTPUT") and games and args.minutes:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write("handover=yes\n")


if __name__ == "__main__":
    main()
