"""MS-182: touchdown picks two public accounts post, read from X's official API and priced before kickoff (ADR-188).

    X_BEARER_TOKEN=... PICK_ACCOUNTS=first,second ODDS_API_KEY=... PICKS_DATABASE_URL=... python -m marketscope_research.pick_watch [--minutes 320]

Runs in GitHub Actions, so it needs no open session. Every five minutes it asks for posts newer than the last one it read (X charges for
each post returned, so an empty answer is free), finds the picks, prices each at the fair chance of `pick_log` or `team_first`, and stores
them in `posted_picks`. Those are the only tables it writes: `posted_picks` and `pick_watch_state`. `send:pick-alerts` then sends the
phone alert. A pick that isn't good yet is priced again until kickoff, because Pinnacle posts late and prices move. Logs are public: counts only, never a name, a price or a key.

Worth an alert: the best price at the owner's books is at least 5% better than fair. Prices longer than +1000 first have their chance cut
by 17%, because on past seasons those won 5.8% of the time where the fair price said 7.0%. Neither account has a proven advantage.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg

from . import live_props as lp
from . import pick_log as pl
from . import team_first as tf
from .lake import theoddsapi as api
from .market_history import AUS_NAMES
from .props_v2 import player_key

SEARCH = "https://api.x.com/2/tweets/search/recent"
EVERY = 300  # seconds between looks
FIRST_LOOK = pd.Timedelta(hours=36)  # how far back the very first look reads
AHEAD = pd.Timedelta(days=5)  # a pick is for the team's next game, and no later than this
STAY = pd.Timedelta(hours=48)  # keep running while a game is this close
MARKETS = ("player_anytime_td", "player_1st_td", "totals", "spreads")
MONTHLY_CREDITS = 6_000
SOON, OFTEN, SELDOM = pd.Timedelta(hours=3), pd.Timedelta(minutes=15), pd.Timedelta(hours=2)  # open picks are priced again: often near kickoff
WORTH, LONG, CUT = 0.05, 11.0, 0.83
CLOSE = pd.Timedelta(minutes=20)
GRADE_AFTER = pd.Timedelta(hours=12)
MOST_FAILURES = 12
PBP = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{}.parquet"

PRICE = r"\+(?P<price>\d{3,5})"
WORD = r"(?!(?:First|1st|Team|TD|Anytime)\b)[A-Z][\w.’'\-]*"
NAME = rf"(?P<name>{WORD}(?: {WORD}){{1,3}})"
PLAIN = re.compile(rf"^{NAME} {PRICE} \((?P<units>\d*\.?\d+)u\)", re.I)
UNITS = re.compile(rf"(?P<units>\d*\.?\d+)U {NAME}(?: \((?P<team>[A-Z]{{2,3}})\))?,?(?P<kind>[^+\n]*?){PRICE}(?: via (?P<book>[A-Za-z]+))?")
HEADING = re.compile(r"^(?P<text>[^+\n]*(?:touchdown|td|team) scorers?\b[^+\n]*)$", re.I)
ALL_VIA = re.compile(r"all via ([A-Za-z]+)", re.I)
TEAM_TAGS = {"LAR": "LA", "JAC": "JAX", "WSH": "WAS", "ARZ": "ARI", "TAM": "TB"}
NICKNAMES = {full.rsplit(" ", 1)[1].lower(): tag for full, tag in AUS_NAMES.items() if " " in full and tag not in ("OAK", "SD", "STL") and full.rsplit(" ", 1)[1] not in ("Team", "Redskins")}


@dataclass(frozen=True)
class Pick:
    player: str
    market: str  # first or team_first
    price: float  # decimal
    units: float
    team: str | None = None
    book: str | None = None


def kind_of(words: str) -> str | None:
    """first, team_first, or None for a bet this doesn't follow (anytime, next, 5th, 2+)."""
    w = words.lower()
    if re.search(r"anytime|next|last|\b(?!1st)\d+(?:nd|rd|th)\b|2\+", w):
        return None
    if re.search(r"\bteam\b", w) or any(re.search(rf"\b{n}\b", w) for n in NICKNAMES):
        return "team_first"
    return "first"


def read_post(text: str) -> list[Pick]:
    """The picks in one post. Live bets, defenses and other kinds of bet are left out."""
    if re.search(r"\blive (?:play|bet)", text, re.I):
        return []
    out, heading, all_via = [], "first", None
    for line in (x.strip() for x in text.splitlines()):
        if "+" not in line:
            h = HEADING.match(line)
            if h:
                via = ALL_VIA.search(line)
                heading, all_via = kind_of(h["text"]), via[1] if via else None
            continue
        plain = PLAIN.match(line)
        for m in [plain] if plain else UNITS.finditer(line):
            g = m.groupdict()
            words = (g.get("kind") or "").strip(" ,")
            market = kind_of(words) if re.search(r"td|touchdown", words, re.I) else heading
            if market is None or "D/ST" in line or re.search(r"D/?ST\b", g["name"]):
                continue
            name, team = g["name"], g.get("team") or (re.search(r"\(([A-Z]{2,3})\)", words) or [None, None])[1]
            team = TEAM_TAGS.get(team, team)
            first, _, tail = name.rpartition(" ")
            if tail.lower() in NICKNAMES and " " in first:  # "Gunnar Helm Titans"
                name, team = first, NICKNAMES[tail.lower()]
            out.append(Pick(name, market, lp.decimal(int(g["price"])), float(g["units"]), team, g.get("book") or all_via))
    return list({(player_key(p.player), p.market): p for p in out}.values())


class Posts:
    """X's recent search with an app-only token. Errors never carry the token or the account."""

    def __init__(self, token: str):
        self.token = token

    def since(self, account: str, last: str | None, now: pd.Timestamp) -> list[dict]:
        start = {"since_id": last} if last and pl.posted_at(last)[1] > now - pd.Timedelta(days=6) else {"start_time": (now - FIRST_LOOK).strftime("%Y-%m-%dT%H:%M:%SZ")}
        params = {"query": f"from:{account} -is:retweet", "max_results": "100", "tweet.fields": "note_tweet", **start}
        request = urllib.request.Request(f"{SEARCH}?{urllib.parse.urlencode(params)}", headers={"Authorization": f"Bearer {self.token}", "User-Agent": "python-client"})
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                found = json.loads(r.read()).get("data", [])
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"X answered {e.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            raise RuntimeError("X didn't answer") from None
        return sorted(({"id": p["id"], "text": (p.get("note_tweet") or {}).get("text") or p["text"]} for p in found), key=lambda p: int(p["id"]))


def worth(fair: float, price: float) -> float:
    """What a price is worth for each dollar, after the cut for long prices."""
    return fair * (CUT if price > LONG else 1.0) * price - 1


def lowest(fair: float) -> float:
    """The lowest price that `worth` still calls 5% better than fair."""
    short = (1 + WORTH) / fair
    return short if short <= LONG else max(LONG + 0.01, short / CUT)


def priced(event: dict, pick: Pick, now: pd.Timestamp, teams: dict[str, str]) -> dict:
    """The fair chance, the best price at the owner's books, and whether it is worth an alert."""
    who = player_key(pick.player)
    if pick.market == "first":
        f = pl.fair({"timestamp": now.isoformat(), "data": event}, who)
        fair = f["pinnacle"] if not np.isnan(f["pinnacle"]) else f["books"]
        best, book = f["best"], f["best_book"] or None
    else:
        d = tf.fair(event, now, teams, json.loads(tf.RULE.read_text()))
        row = d[d["key"] == who] if len(d) else d
        fair, best, book = float(row["p"].iloc[0]) if len(row) else np.nan, np.nan, None
    if np.isnan(fair):
        return {"fair": None, "best": None if np.isnan(best) else best, "book": book, "lowest": None, "alert": False}
    # No feed has a team's first touchdown, so the posted price stands in for the best one.
    offer = pick.price if pick.market == "team_first" else best
    return {"fair": fair, "best": None if np.isnan(best) else best, "book": book, "lowest": lowest(fair), "alert": bool(not np.isnan(offer) and worth(fair, offer) >= WORTH)}


def spelled(pick: Pick, teams: dict[str, str]) -> Pick:
    """The pick with a misspelled name corrected to the one player it must be: same team if the post names it."""
    key = player_key(pick.player)
    near = [] if key in teams else difflib.get_close_matches(key, [k for k, t in teams.items() if pick.team in (None, t)], n=2, cutoff=0.88)
    return replace(pick, player=near[0].title()) if len(near) == 1 else pick


def games_for(pick: Pick, games: list[dict], teams: dict[str, str]) -> list[dict]:
    """The team's next game. Without a team, every game of the next 36 hours, soonest first."""
    team = pick.team or teams.get(player_key(pick.player))
    if team:
        return [g for g in games if team in (g["home"], g["away"])][:1]
    return [g for g in games if g["lead"] <= pd.Timedelta(hours=36)]


class Store:
    """The watcher's reads and writes. `posted_picks` and `pick_watch_state` are the only tables it changes."""

    def __init__(self, conn: psycopg.Connection):
        self.c = conn

    def last(self, account: int) -> str | None:
        r = self.c.execute("SELECT last_post_id FROM pick_watch_state WHERE account = %s", (account,)).fetchone()
        return r[0] if r else None

    def spent(self, now: pd.Timestamp) -> int:
        return self.c.execute("SELECT coalesce(sum(credits), 0) FROM pick_watch_state WHERE month = %s", (now.strftime("%Y-%m"),)).fetchone()[0]

    def seen(self, account: int, last: str | None, credits: int, now: pd.Timestamp) -> None:
        self.c.execute("""INSERT INTO pick_watch_state AS s (account, last_post_id, checked_at, month, credits) VALUES (%s, %s, %s, %s, %s)
                          ON CONFLICT (account) DO UPDATE SET last_post_id = coalesce(excluded.last_post_id, s.last_post_id), checked_at = excluded.checked_at,
                            month = excluded.month, credits = excluded.credits + CASE WHEN s.month = excluded.month THEN s.credits ELSE 0 END""",
                       (account, last, now.to_pydatetime(), now.strftime("%Y-%m"), credits))

    def games(self, now: pd.Timestamp) -> list[dict]:
        rows = self.c.execute("""SELECT id, provider_event_id, home_team, away_team, commence_time_utc FROM events
                                 WHERE commence_time_utc > %s AND commence_time_utc <= %s ORDER BY commence_time_utc, id""", (now.to_pydatetime(), (now + AHEAD).to_pydatetime())).fetchall()
        return [{"id": i, "feed": f, "home": AUS_NAMES.get(h), "away": AUS_NAMES.get(a), "lead": pd.Timestamp(k) - now} for i, f, h, a, k in rows]

    def teams(self) -> dict[str, str]:
        """Each player's team now. Two players with one name are left out."""
        d = pd.DataFrame(self.c.execute("""SELECT player_name, team FROM nfl_player_values WHERE kind = 'current' AND team IS NOT NULL
                                           AND season = (SELECT max(season) FROM nfl_player_values WHERE kind = 'current')""").fetchall(), columns=["name", "team"])
        d = d.assign(key=d["name"].map(player_key)).drop_duplicates("key", keep=False)
        return dict(zip(d["key"], d["team"]))

    def add(self, account: int, post: str, game, pick: Pick, p: dict, now: pd.Timestamp) -> None:
        self.c.execute("""INSERT INTO posted_picks (account, post_id, posted_at, event_id, player, player_key, market, book, price, units, fair, fair_now, checked_at, best_price, best_book, lowest_price, worth_alert)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                       (account, post, pl.posted_at(post)[1].to_pydatetime(), game, pick.player, player_key(pick.player), pick.market, pick.book, pick.price, pick.units,
                        p["fair"], p["fair"], now.to_pydatetime(), p["best"], p["book"], p["lowest"], p["alert"]))

    def closing(self, now: pd.Timestamp) -> list[tuple]:
        """Picks whose game starts within 20 minutes and have no closing chance yet: id, feed id, player, market."""
        return self.c.execute("""SELECT p.id, e.provider_event_id, p.player, p.market FROM posted_picks p JOIN events e ON e.id = p.event_id
                                 WHERE p.close_fair IS NULL AND e.commence_time_utc > %s AND e.commence_time_utc <= %s ORDER BY 2, 1""", (now.to_pydatetime(), (now + CLOSE).to_pydatetime())).fetchall()

    def open(self, now: pd.Timestamp) -> list[tuple]:
        """Picks not sent yet whose last look is old enough: id, feed id, player, market, posted price."""
        return self.c.execute("""SELECT p.id, e.provider_event_id, p.player, p.market, p.price FROM posted_picks p JOIN events e ON e.id = p.event_id
                                 WHERE p.notified_at IS NULL AND NOT p.worth_alert AND e.commence_time_utc > %s
                                   AND p.checked_at <= CASE WHEN e.commence_time_utc <= %s THEN %s::timestamptz ELSE %s::timestamptz END ORDER BY e.commence_time_utc, 1""",
                              tuple(x.to_pydatetime() for x in (now, now + SOON, now - OFTEN, now - SELDOM))).fetchall()

    def update(self, pick: int, p: dict, now: pd.Timestamp) -> None:
        self.c.execute("""UPDATE posted_picks SET fair = coalesce(fair, %s), fair_now = %s, checked_at = %s, best_price = %s, best_book = %s, lowest_price = %s, worth_alert = %s
                          WHERE id = %s""", (p["fair"], p["fair"], now.to_pydatetime(), p["best"], p["book"], p["lowest"], p["alert"], pick))

    def close(self, pick: int, fair: float) -> None:
        self.c.execute("UPDATE posted_picks SET close_fair = %s WHERE id = %s", (fair, pick))

    def ungraded(self, now: pd.Timestamp) -> pd.DataFrame:
        """Picks on finished games: the player's id, and whether the game's snap counts are in and have them."""
        rows = self.c.execute("""SELECT p.id, p.player_key, p.market, g.game_id, g.season,
                                   ARRAY(SELECT DISTINCT player || '|' || coalesce(gsis_id, '') || '|' || team FROM nfl_player_game_snaps s WHERE s.game_id = g.game_id)
                                 FROM posted_picks p JOIN nfl_games g ON g.event_id = p.event_id
                                 WHERE p.result IS NULL AND g.home_score IS NOT NULL AND g.kickoff_utc < %s""", ((now - GRADE_AFTER).to_pydatetime(),)).fetchall()
        return pd.DataFrame(rows, columns=["id", "key", "market", "game_id", "season", "snaps"])

    def grade(self, pick: int, result: str) -> None:
        self.c.execute("UPDATE posted_picks SET result = %s WHERE id = %s", (result, pick))


def graded(d: pd.DataFrame, pbp: pd.DataFrame) -> dict[int, str]:
    """won, lost or void for each pick that can be told. A player without a snap is void; a game without plays or snaps waits."""
    first = tf.firsts(pbp)
    game_first = pbp[(pbp["touchdown"] == 1) & pbp["td_player_id"].notna()].drop_duplicates("game_id").set_index("game_id")["td_player_id"]
    out = {}
    for r in d.itertuples():
        if r.game_id not in set(pbp["game_id"]) or not r.snaps:
            continue
        who = [x.rsplit("|", 2) for x in r.snaps]
        mine = [(gsis, team) for name, gsis, team in who if player_key(name) == r.key]
        if not mine:
            out[r.id] = "void"
        elif len(mine) == 1 and mine[0][0]:
            gsis, team = mine[0]
            scorer = game_first.get(r.game_id) if r.market == "first" else next(iter(first[(first["game_id"] == r.game_id) & (first["team"] == team)]["scorer"]), None)
            out[r.id] = "won" if scorer == gsis else "lost"
    return out


class Prices:
    """One game's current prices, asked for at most once a look, inside the monthly limit."""

    def __init__(self, client, left: int):
        self.client, self.left, self.spent, self.kept = client, left, 0, {}

    def game(self, feed: str) -> dict | None:
        if feed not in self.kept:
            if self.spent + len(MARKETS) > self.left:
                return None
            body, cost, _ = self.client.get(f"/events/{feed}/odds", (("bookmakers", ",".join(api.BOOKS)), ("markets", ",".join(MARKETS)), ("oddsFormat", "decimal")))
            self.spent += len(MARKETS) if cost is None else cost
            self.kept[feed] = json.loads(body)
        return self.kept[feed]


def look(store: Store, posts: Posts, client, accounts: list[str], now: pd.Timestamp) -> dict:
    """One look at every account. Each account is saved on its own, so a failure never loses the other's picks."""
    found = {"posts": 0, "picks": 0, "unplaced": 0, "alerts": 0, "credits": 0}
    prices = Prices(client, MONTHLY_CREDITS - store.spent(now))
    games, teams = store.games(now), None
    for account, name in enumerate(accounts, 1):
        new, before = posts.since(name, store.last(account), now), prices.spent
        for post in new:
            for pick in read_post(post["text"]):
                teams = teams if teams is not None else store.teams()
                pick, placed = spelled(pick, teams), None
                possible = games_for(pick, games, teams)
                for g in possible:
                    answer = prices.game(g["feed"])
                    if answer is None:
                        break
                    p = priced(answer, pick, now, {**teams, **({player_key(pick.player): pick.team} if pick.team else {})})
                    if p["fair"] is not None or len(possible) == 1:
                        placed = (g, p)
                        break
                if placed is None:
                    found["unplaced"] += 1
                    continue
                store.add(account, post["id"], placed[0]["id"], pick, placed[1], now)
                found["picks"] += 1
                found["alerts"] += placed[1]["alert"]
        store.seen(account, new[-1]["id"] if new else None, prices.spent - before, now)
        found["posts"] += len(new)
    before = prices.spent
    again, last = store.open(now), store.closing(now)
    teams = store.teams() if teams is None and (again or last) else teams
    for pick, feed, player, market, price in again:
        answer = prices.game(feed)
        if answer is not None:
            p = priced(answer, Pick(player, market, price, 1.0), now, teams)
            store.update(pick, p, now)
            found["alerts"] += p["alert"]
    for pick, feed, player, market in last:
        answer = prices.game(feed)
        p = priced(answer, Pick(player, market, 2.0, 1.0), now, teams) if answer else {"fair": None}
        if p["fair"] is not None:
            store.close(pick, p["fair"])
    if prices.spent > before:
        store.seen(1, None, prices.spent - before, now)
    return {**found, "credits": prices.spent}


def results(store: Store, now: pd.Timestamp) -> int:
    d = store.ungraded(now)
    if d.empty:
        return 0
    cols = ["game_id", "touchdown", "td_team", "td_player_id"]
    pbp = pd.concat([pd.read_parquet(PBP.format(int(y)), columns=cols) for y in d["season"].unique()])
    done = graded(d, pbp)
    for pick, result in done.items():
        store.grade(pick, result)
    return len(done)


def send() -> None:
    """The collector's own sender: quiet hours, devices and encryption live there."""
    subprocess.run(["pnpm", "--silent", "--filter", "@marketscope/collector", "send:pick-alerts"], cwd=Path(__file__).resolve().parents[3], check=True, timeout=120)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=0, help="keep looking this long; 0 looks once")
    args = ap.parse_args()
    accounts = [x.strip().lstrip("@") for x in os.environ["PICK_ACCOUNTS"].split(",") if x.strip()]
    if not accounts or any(not re.fullmatch(r"\w{1,15}", a) for a in accounts):
        ap.error("PICK_ACCOUNTS must be X usernames with commas between them")
    posts, client = Posts(os.environ["X_BEARER_TOKEN"]), api.Client(os.environ["ODDS_API_KEY"], base=lp.LIVE)
    end, failures, again = time.monotonic() + 60 * args.minutes, 0, False
    with psycopg.connect(os.environ["PICKS_DATABASE_URL"], autocommit=True, connect_timeout=15, prepare_threshold=None) as conn:
        store = Store(conn)
        try:
            print(f"Results filled: {results(store, pd.Timestamp.now(tz='UTC'))}", flush=True)
        except (OSError, ValueError):
            print("Results wait: the plays couldn't be read.", flush=True)
        while True:
            now = pd.Timestamp.now(tz="UTC")
            try:
                found = look(store, posts, client, accounts, now)
                failures = 0
                if any(found.values()):
                    print(" ".join(f"{k}={v}" for k, v in found.items()), flush=True)
                send()
            except (RuntimeError, api.HistoryError, subprocess.SubprocessError) as e:
                failures += 1
                print(f"Look failed ({failures} in a row): {type(e).__name__}", flush=True)
                if failures >= MOST_FAILURES or not args.minutes:
                    raise SystemExit(1) from None
            again = any(g["lead"] <= STAY for g in store.games(now))
            if time.monotonic() + EVERY > end or not again:
                break
            time.sleep(EVERY)
    if os.environ.get("GITHUB_OUTPUT") and again and args.minutes:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write("handover=yes\n")


if __name__ == "__main__":
    main()
