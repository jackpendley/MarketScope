"""MS-187: do sportsbooks still take first-touchdown bets after the coin toss, and at what price? (Addendum BW, Amendment 1)

    ODDS_API_KEY=... python -m marketscope_research.toss_watch --hours 1 --cap 120          # watches every game kicking off within the hour
    python -m marketscope_research.toss_watch --received JAX KC                             # afterward: how prices moved, free

One credit a look at a game: every minute from 20 minutes before the scheduled kickoff, every 30 seconds from 6 minutes before, until 8 minutes after it or until
every book has closed the bet. Prices are kept in <ODDS_HISTORY_DIR>/live/toss (gitignored). It never reads who scored, prints no prices, and sends no alerts.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pandas as pd

from . import live_props as lp
from .lake import theoddsapi as api
from .market_history import AUS_NAMES
from .props_v2 import player_key
from .run_early_totals import table
from .run_props_v2 import BOOKS
from .small_markets import MINE, SHARP
from .team_first import rosters

MARKET = "player_1st_td"
START, CLOSE_UP, END = 20.0, 6.0, -8.0  # minutes before the scheduled kickoff
MOST_A_GAME = 42
KEEP_LEFT = 5_000
BEFORE = 10.0  # the toss hasn't happened yet


def next_wait(lead: float) -> float | None:
    """Seconds until a game's next look, given the minutes left before kickoff. None when it is over."""
    if lead <= END:
        return None
    return 60 * (lead - START) if lead > START else 60.0 if lead > CLOSE_UP else 30.0


def read(body: bytes) -> pd.DataFrame:
    """One row per book and player: the price of scoring the game's first touchdown."""
    rows = [(b["key"], player_key(o.get("description") or o["name"]), float(o["price"]), m.get("last_update")) for b in json.loads(body).get("bookmakers", [])
            for m in b["markets"] if m["key"] == MARKET for o in m["outcomes"] if o["name"] != "No"]
    return pd.DataFrame(rows, columns=["book", "key", "price", "updated"])


def rest(seconds: float, now=lambda: pd.Timestamp.now(tz="UTC"), nap=time.sleep) -> None:
    """Waits by the clock in short naps, so a computer that slept carries on at the right time."""
    until = now() + pd.Timedelta(seconds=seconds)
    while (left := (until - now()) / pd.Timedelta(seconds=1)) > 0:
        nap(min(left, 20))


def stay_awake() -> None:
    """Keeps a Mac from dozing off through a game's looks. Closing the lid still stops it."""
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-i", "-t", str(round(60 * (START - END)))])


def watch(client, games: list[dict], folder: Path, cap: int, now=lambda: pd.Timestamp.now(tz="UTC"), sleep=rest, awake=stay_awake) -> tuple[int, dict[str, int]]:
    """Looks at each game in turn. Returns the credits spent and the looks made. Stops a game once it has started and no book of Jack's posts the bet twice in a row."""
    folder.mkdir(parents=True, exist_ok=True)
    start = {e["id"]: pd.Timestamp(e["commence_time"]) for e in games}
    due = {i: start[i] - pd.Timedelta(minutes=START) for i in start}
    gone, looks, spent = dict.fromkeys(start, 0), dict.fromkeys(start, 0), 0
    while due:
        i = min(due, key=due.get)
        wait = (due[i] - now()) / pd.Timedelta(seconds=1)
        if wait > 0:
            sleep(wait)
        at = now()
        pause = next_wait((start[i] - at) / pd.Timedelta(minutes=1))
        if pause is None or looks[i] >= MOST_A_GAME:
            del due[i]
            continue
        if spent + 1 > cap:
            break
        due[i] = at + pd.Timedelta(seconds=pause)
        if looks[i] == 0:
            awake()
        looks[i] += 1
        spent += 1  # counted before it is paid for
        try:
            body, cost, left = client.get(f"/events/{i}/odds", (("bookmakers", ",".join([SHARP, *MINE])), ("markets", MARKET), ("oddsFormat", "decimal")))
        except Exception as e:  # noqa: BLE001  one failed look must not end the others; the message could hold the key
            print(f"A look failed ({type(e).__name__}).")
            continue
        spent += max((cost or 0) - 1, 0)
        (folder / f"{i}_{at:%Y%m%dT%H%M%S}.json.gz").write_bytes(gzip.compress(body, 6))
        d = read(body)
        gone[i] = 0 if d["book"].isin(MINE).any() else gone[i] + 1
        if left is not None and left < KEEP_LEFT:
            break
        if at > start[i] and gone[i] >= 2:
            del due[i]
    return spent, looks


def load(folder: Path) -> pd.DataFrame:
    """Every look kept: event, minutes before the scheduled kickoff, both teams, book, player, price."""
    out = []
    for f in sorted(folder.glob("*.json.gz")):
        body = gzip.decompress(f.read_bytes())
        e, at = json.loads(body), pd.to_datetime(f.name.split("_")[1].split(".")[0], utc=True)
        out.append(read(body).assign(event=e["id"], home=e["home_team"], away=e["away_team"], lead=(pd.Timestamp(e["commence_time"]) - at) / pd.Timedelta(minutes=1)))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def changes(d: pd.DataFrame, teams: dict[str, str], received: set[str]) -> pd.DataFrame:
    """Each player's last price at each book by the scheduled kickoff against his last one 10 or more minutes before it, as a change in 1 ÷ price."""
    d = d[d["lead"] >= 0].sort_values("lead", ascending=False)
    on = ["event", "book", "key"]
    early = d[d["lead"] >= BEFORE].drop_duplicates(on, keep="last").set_index(on)["price"].rename("early")
    x = d.drop_duplicates(on, keep="last").join(early, on=on, how="inner")
    x = x.assign(team=x["key"].map(teams)).dropna(subset=["team"])
    return x.assign(change=x["early"] / x["price"] - 1, got=x["team"].isin(received))


def report(d: pd.DataFrame, teams: dict[str, str], received: set[str]) -> str:
    x = changes(d, teams, received)
    playing = {AUS_NAMES.get(t, t) for t in pd.concat([d["home"], d["away"]]).unique()}
    unknown = sorted(t for t in received if t not in playing)
    last = d.groupby(["book", "event"])["lead"].min()
    rows = []
    for b, g in x.groupby("book"):
        a, k = g[g["got"]]["change"], g[~g["got"]]["change"]
        rows.append([BOOKS.get(b, b), g["event"].nunique(), f"{last[b].median():+.1f}", f"{100 * a.mean():+.1f}%", f"{100 * k.mean():+.1f}%", len(g)])
    note = f"\nNot in these games: {', '.join(unknown)}." if unknown else ""
    return table(["Book", "Games", "Last seen, minutes before kickoff", "Chance priced in, received", "Kicked off", "Prices"], rows) + note


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float)
    ap.add_argument("--cap", type=int, help="the most credits this run may cost")
    ap.add_argument("--received", nargs="+", metavar="TEAM", help="the teams that received the opening kickoff")
    args = ap.parse_args()
    folder, now = api.root_dir() / "live" / "toss", pd.Timestamp.now(tz="UTC")
    if args.received:
        d = load(folder)
        print(report(d, rosters(now.year if now.month >= 8 else now.year - 1), set(args.received)) if len(d) else "No games watched yet.")
        return
    if args.hours is None or args.cap is None:
        ap.error("give --hours and --cap, or --received")
    client = api.Client(os.environ["ODDS_API_KEY"], base=lp.LIVE)
    games = lp.soon(json.loads(client.get("/events", ())[0]), now, args.hours)
    spent, looks = watch(client, games, folder, args.cap)
    print(f"{len(games)} games, {sum(looks.values())} looks, {spent} credits.")


if __name__ == "__main__":
    main()
