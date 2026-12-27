"""MS-152: do coaches' words about a player's role say anything the prices don't? 2023–24 (Addendum BD).

    .venv/bin/python -m marketscope_research.coach_quotes fetch --days 20231103 20231104      # GDELT's open files, one day at a time (about 25 seconds each)
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.coach_quotes counts       # quotes only: no snaps share, result or price
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.coach_quotes study --out reports/coach-quotes.md

Quotes: the GDELT Project's Global Quotation Graph. Their text stays in fixtures/gdelt/local (gitignored); reports carry counts. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import gzip
import http.client
import json
import os
import re
import threading
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import player_data as data
from . import prop_situations as ps
from . import props_v2 as pv
from . import provenance
from .data import _frame, connect
from .exchange_orders import interval
from .lake import store
from .lake import theoddsapi as api
from .props import name_key
from .run_early_totals import table

REPO = Path(__file__).resolve().parents[3]
STAFF = REPO / "apps/football/data/coaching_staff.csv"
HOST, FILE = "data.gdeltproject.org", "/gdeltv3/gqg/{}.gqg.json.gz"
LOCAL = threading.local()
SEASONS = (2023, 2024)
FROM, TO = 12, 28              # hours UTC after the day begins
LOOKS = (48.0, 24.0, 12.0, 6.0, 1.5)
AHEAD = pd.Timedelta(days=5)   # a quote is about the team's next game, if it is this close
BASE, BASE_LEAST = 4, 2
ENOUGH = 200
POSITIONS = ("QB", "RB", "FB", "WR", "TE")
TEAMS = {"ARI": "cardinals", "ATL": "falcons", "BAL": "ravens", "BUF": "bills", "CAR": "panthers", "CHI": "bears", "CIN": "bengals", "CLE": "browns", "DAL": "cowboys", "DEN": "broncos",
         "DET": "lions", "GB": "packers", "HOU": "texans", "IND": "colts", "JAX": "jaguars", "KC": "chiefs", "LA": "rams", "LAC": "chargers", "LV": "raiders", "MIA": "dolphins",
         "MIN": "vikings", "NE": "patriots", "NO": "saints", "NYG": "giants", "NYJ": "jets", "PHI": "eagles", "PIT": "steelers", "SEA": "seahawks", "SF": "49ers", "TB": "buccaneers",
         "TEN": "titans", "WAS": "commanders"}
FOOTBALL = re.compile(r"\b(nfl|fantasy|bucs|" + "|".join(TEAMS.values()) + r")\b", re.I)
SPEECH = re.compile(r"\b(said|says|told|added|explained|noted|stated|admitted|acknowledged|confirmed|revealed|continued|according to)\b", re.I)
COACH = re.compile(r"\b(coach|coordinator|hc|oc)\b", re.I)

# Written from one day of quotes (2023-11-03) and football usage, before any quote was joined to a snap, a result or a price.
WORK = r"(touches|carries|snaps|targets|reps|opportunities|looks|playing time|work)"
UP = re.compile("|".join([
    r"\b(bigger|larger|expanded|increased|greater|significant|more of a|big|huge) (role|workload)\b",
    r"\brole (will|is going to|should|could|can|continues to) (grow|increase|expand)", r"\b(increase|expand) (his|the) (role|workload|" + WORK + ")",
    r"\bmore " + WORK, r"\bmore involved\b", r"\b(get|getting|feed|feeding) him (the (ball|football|rock)|involved|going|more|in space)\b", r"\bfeed him\b",
    r"\bget the (ball|football) (to him|in(to)? his hands)\b", r"\bball in his hands\b",
    r"\bno (more )?(restrictions?|limitations?|limits|pitch count|snap count)\b", r"\b(full go|full workload|full load|not on a (pitch|snap) count)\b", r"\bcut him loose\b",
    r"\bevery[- ]down\b", r"\b(bell[- ]?cow|workhorse|lead back|number one (back|receiver|running back))\b",
    r"\b(he'?s|he is|he'?ll be|he will be|is|be) (the|our|a) (starter|starting (quarterback|running back|receiver|tight end)|guy)\b", r"\b(he'?s|he is|he'?ll|he will|(?-i:(?!It|That|This|There|What|Which|Practice|Game)[A-Z][a-z]+)('s| is| will)) (be |going to )*start(ing)?\b(?! to\b| \w+ing\b| off\b)",
    r"\bearned (more|the right|an opportunity|a (bigger|larger) role|it)\b", r"\bhave to get him\b", r"\bneed to get him\b"]), re.I)
DOWN = re.compile("|".join([
    r"\b(pitch|snap) count\b", r"\beas(e|ing) (him|his way) (back|in|along)", r"\blimit(ed|ing)? (him\b|(his|the) (role|workload|number|" + WORK + "))", r"\blimited (role|" + WORK + ")",
    r"\bmanag(e|ing) (him\b|(his|the) (role|workload|" + WORK + "))", r"\b(by committee|committee)\b", r"\b(rotate|rotating|rotation)\b", r"\bhot hand\b",
    r"\b(smaller|reduced|lesser|diminished) (role|workload)\b", r"\b(fewer|less) " + WORK, r"\b(overload|overdo|overwork) (him|it)\b", r"\bsmart (with|about) (him|his|how)\b",
    r"\bnot (going to )?(play|give him) (a lot|much|every)\b", r"\bsplit(ting)? (the )?" + WORK]), re.I)
NOT_DOWN = re.compile(r"\b(no|no more|no longer (on )?a|not on a|isn'?t on a|without a) (pitch|snap) count\b|\bno limit\w*\b|\bnot (going to )?limit\w*\b", re.I)
NOT_UP = re.compile(r"\b(not|isn'?t|won'?t|don'?t know if he'?ll|if he'?ll) (going to )?(be the |our )?(start|starter)\b", re.I)


def says(quote: str) -> str | None:
    """up, down or neutral. None if it says both."""
    up, down = bool(UP.search(NOT_UP.sub(" ", quote))), bool(DOWN.search(NOT_DOWN.sub(" ", quote)))
    return None if up and down else "up" if up else "down" if down else "neutral"


# --- GDELT -----------------------------------------------------------------------------------------------------------------

def folder() -> Path:
    return store.lake_dir().parents[2] / "gdelt" / "local"


def about_football(a: dict) -> bool:
    return bool(FOOTBALL.search(a.get("title", "") + " " + re.sub(r"[-_/]", " ", a["url"])))


def minute(stamp: str) -> tuple[int, list[dict]]:
    """One minute's file, football articles in English only: bytes read (0: no file, -1: failed) and articles. Each thread keeps one connection."""
    for wait in (0, 1, 5):
        time.sleep(wait)
        try:
            if getattr(LOCAL, "conn", None) is None:
                LOCAL.conn = http.client.HTTPSConnection(HOST, timeout=20)
            LOCAL.conn.request("GET", FILE.format(stamp), headers={"User-Agent": "python-client"})
            r = LOCAL.conn.getresponse()
            raw = r.read()
            if r.status == 404:
                return 0, []
            if r.status == 200:
                return len(raw), [a for line in gzip.decompress(raw).splitlines() if b'"ENGLISH"' in line and about_football(a := json.loads(line))]
        except (OSError, http.client.HTTPException, EOFError, ValueError):  # a dropped connection or a broken file
            pass
        if LOCAL.conn is not None:
            LOCAL.conn.close()
        LOCAL.conn = None
    return -1, []


def fetch(day: str) -> str:
    out = folder() / f"{day}.jsonl.gz"
    if out.exists():
        return f"{day}: already here"
    start = datetime.strptime(day, "%Y%m%d")
    stamps = [(start + timedelta(minutes=m)).strftime("%Y%m%d%H%M00") for m in range(FROM * 60, TO * 60)]
    with ThreadPoolExecutor(12) as pool:
        got = list(pool.map(minute, stamps))
    if (failed := sum(n < 0 for n, _ in got)) > 5:
        return f"{day}: {failed} files failed, nothing saved"
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out.with_suffix(".tmp"), "wt") as f:
        f.writelines(json.dumps(a) + "\n" for _, rows in got for a in rows)
    out.with_suffix(".tmp").rename(out)
    return f"{day}: {sum(n > 0 for n, _ in got)} files, {sum(len(r) for _, r in got):,} articles, {failed} failed"


# --- who is speaking, about whom -----------------------------------------------------------------------------------------------

def plain(text: str) -> str:
    return text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')


def cased(text: str) -> str:
    """Letters and spaces, capitals kept: a player called Love or Young must not match the ordinary word."""
    return re.sub(r"[^A-Za-z ]", "", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().replace("-", " "))


def named(text: str, last: str) -> bool:
    return re.search(rf"\b{last}\b", cased(text)) is not None


def surname(name: str) -> str:
    """The last name as written: 'Amon-Ra St. Brown' gives 'Brown', 'Marvin Mims Jr.' gives 'Mims'."""
    last = name_key(name).split()[-1]
    return next(w for w in reversed(cased(name).split()) if w.lower() == last)


class Week:
    """One team's coaches and players for its next game."""

    def __init__(self, game_id: str, team: str, coaches: list[str], players: pd.DataFrame):
        self.game_id, self.team = game_id, team
        self.coaches = {surname(c): name_key(c) for c in coaches}
        lasts = players["name"].map(surname)
        self.players = {k: g["key"].tolist() for k, g in players.groupby(lasts)}

    def speaker(self, context: str, headline: str) -> bool:
        """A coach's last name with a verb of speech, and something that ties it to this team: his full name, the word coach, or the team in the headline."""
        if not SPEECH.search(context):
            return False
        for last, full in self.coaches.items():
            if named(context, last):
                if full in name_key(context) or COACH.search(context):
                    return True
                if last not in self.players and re.search(rf"\b{TEAMS[self.team]}\b", headline, re.I):
                    return True
        return False

    def about(self, *texts: str) -> str | None:
        """The one player named, looking in the quote, then beside it, then in the headline."""
        for text in texts:
            hit = {k for last, keys in self.players.items() if last not in self.coaches and named(text, last) for k in keys}
            if len(hit) > 1:  # full names settle it
                full = {k for k in hit if k in name_key(text)}
                return full.pop() if len(full) == 1 else None
            if hit:
                return hit.pop()
        return None


def read(articles: list[dict], weeks: list[Week]) -> list[dict]:
    """Every quote by a coach about one of his players."""
    out = []
    for a in articles:
        headline = plain(a.get("title", "")) + " " + re.sub(r"[-_/]", " ", a["url"])
        for q in a["quotes"]:
            quote, pre, post = (plain(q[k]) for k in ("quote", "pre", "post"))
            context = pre + " " + post
            if len(quote) < 20 or not SPEECH.search(context):
                continue
            teams = [w for w in weeks if w.speaker(context, headline)]
            if len(teams) > 1:
                teams = [w for w in teams if re.search(rf"\b{TEAMS[w.team]}\b", headline, re.I)]
            if len(teams) != 1 or not (who := teams[0].about(quote, context, a.get("title", ""))) or not (what := says(quote)):
                continue
            out.append({"game_id": teams[0].game_id, "team": teams[0].team, "key": who, "at": a["date"], "says": what, "words": name_key(quote)[:60]})
    return out


def one_day(job: tuple[Path, list[tuple[pd.Timestamp, pd.Timestamp, Week]]]) -> list[dict]:
    path, weeks = job
    by_minute = defaultdict(list)
    with gzip.open(path, "rt") as f:
        for line in f:
            a = json.loads(line)
            by_minute[a["date"]].append(a)
    out = []
    for at, articles in by_minute.items():
        t = pd.Timestamp(at)
        out += read(articles, [w for a, b, w in weeks if a <= t < b])
    return out


def upcoming(games: pd.DataFrame, listed: pd.DataFrame, staff: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp, Week]]:
    """For each team and game: from when a quote is about it, kickoff, and who was there."""
    out, people = [], dict(tuple(listed.groupby(["season", "week", "team"])))
    for team in TEAMS:
        g = games[(games["home_team"] == team) | (games["away_team"] == team)].sort_values("kickoff")
        before = g["kickoff"].shift().fillna(pd.Timestamp(0, tz="UTC"))
        for r, prior in zip(g.itertuples(), before):
            s = staff[(staff["season"] == r.season) & (staff["team"] == team) & (staff["from_week"] <= r.week) & (staff["to_week"] >= r.week)]
            if (r.season, r.week, team) in people:
                out.append((max(prior, r.kickoff - AHEAD), r.kickoff, Week(r.game_id, team, s["coach_name"].tolist(), people[(r.season, r.week, team)])))
    return out


def player_weeks(q: pd.DataFrame) -> pd.DataFrame:
    """One row per player and game. Repeats of the same words count once, at the first time seen."""
    if q.empty:
        return pd.DataFrame(columns=["game_id", "team", "key", "says", "at", "quotes"])
    q = q.sort_values("at").drop_duplicates(["game_id", "key", "words"])
    n = q.pivot_table(index=["game_id", "team", "key"], columns="says", values="words", aggfunc="size", fill_value=0).reindex(columns=["up", "down", "neutral"], fill_value=0)
    net = n["up"] - n["down"]
    n["says"] = np.select([net > 0, net < 0, n["up"] == 0], ["up", "down", "neutral"], "mixed")
    n = n[n["says"] != "mixed"]
    first = q.groupby(["game_id", "team", "key", "says"])["at"].min()
    n["quotes"] = n[["up", "down", "neutral"]].sum(axis=1)
    return n.reset_index()[["game_id", "team", "key", "says", "quotes"]].join(first, on=["game_id", "team", "key", "says"])


# --- what happened -----------------------------------------------------------------------------------------------------------

def usage(snaps: pd.DataFrame) -> pd.DataFrame:
    """Share of the offense's snaps, less his average over his last four games that season (at least two)."""
    s = snaps[(snaps["offense_snaps"] > 0) & snaps["position"].isin(POSITIONS)].assign(key=lambda d: d["player"].map(name_key)).sort_values("week")
    s = s.drop_duplicates(["game_id", "team", "key"], keep=False)
    usual = s.groupby(["season", "team", "key"])["offense_pct"].transform(lambda x: x.shift().rolling(BASE, min_periods=BASE_LEAST).mean())
    return s.assign(change=100 * (s["offense_pct"] - usual)).dropna(subset=["change"])[["game_id", "team", "key", "position", "change"]]


def difference(d: pd.DataFrame, col: str = "change", level: float = 0.975) -> tuple[float, float, float] | None:
    """Up less down, resampling games."""
    if min((d["says"] == "up").sum(), (d["says"] == "down").sum()) < 10:
        return None
    t = d[d["says"].isin(["up", "down"])].pivot_table(index="game_id", columns="says", values=col, aggfunc=["sum", "count"], fill_value=0)
    a = np.stack([t[(f, s)].to_numpy(float) for s in ("up", "down") for f in ("sum", "count")], axis=1)
    i = np.random.default_rng(2026).integers(0, len(a), (5000, len(a)))
    s = a[i].sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        low, high = np.nanquantile(s[:, 0] / s[:, 1] - s[:, 2] / s[:, 3], [(1 - level) / 2, (1 + level) / 2])
    s = a.sum(0)
    return float(s[0] / s[1] - s[2] / s[3]), float(low), float(high)


def bets(w: pd.DataFrame, c: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """The first look after the quote was seen, at the best price: over for up, under for down."""
    w = w[w["says"].isin(["up", "down"])].assign(lead=lambda d: (d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1), side=lambda d: d["says"].map({"up": "over", "down": "under"}))
    b = w.merge(c, on=["game_id", "key", "side"])
    return b[b["h"] <= b["lead"]].sort_values("h", ascending=False, kind="stable").drop_duplicates(["game_id", "key", "stat"])


def pts(x) -> str:
    return "–" if x is None else f"{x[0]:+.1f} ({x[1]:+.1f} to {x[2]:+.1f})"


def pct(x) -> str:
    return "–" if x is None else f"{100 * x[0]:+.1f}% ({100 * x[1]:+.1f} to {100 * x[2]:+.1f})"


# --- running it ------------------------------------------------------------------------------------------------------------------

def context(conn) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    games = _frame(conn, """SELECT game_id, season, week, kickoff_utc AS kickoff, home_team, away_team FROM nfl_games
                            WHERE season = ANY(%s) AND game_type = 'REG' AND home_score IS NOT NULL""", (list(SEASONS),))
    games["kickoff"] = pd.to_datetime(games["kickoff"], utc=True)
    snaps, hurt = data.read("snaps", SEASONS), data.read("injuries", SEASONS)
    listed = pd.concat([snaps[snaps["offense_snaps"] > 0].rename(columns={"player": "name"})[["season", "week", "team", "position", "name"]],
                        hurt[hurt["game_type"] == "REG"].rename(columns={"full_name": "name"})[["season", "week", "team", "position", "name"]]])
    listed = listed[listed["position"].isin(POSITIONS)].assign(key=lambda d: d["name"].map(name_key)).drop_duplicates(["season", "week", "team", "key"])
    return games, snaps, listed


def quotes(games: pd.DataFrame, listed: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    staff = pd.read_csv(STAFF)
    weeks = upcoming(games, listed, staff[staff["role"].isin(["HC", "OC"])])
    files = sorted(p for p in folder().glob("*.jsonl.gz") if int(p.name[:4]) - (p.name[4:6] < "03") in SEASONS)  # January belongs to the season before
    jobs = []
    for p in files:
        day = pd.Timestamp(p.name[:8], tz="UTC")
        jobs.append((p, [x for x in weeks if x[1] > day and x[0] < day + pd.Timedelta(days=2)]))
    with ProcessPoolExecutor(6) as pool:
        q = pd.DataFrame([r for rows in pool.map(one_day, jobs) for r in rows])
    return q.assign(at=pd.to_datetime(q["at"], utc=True)), len(files)


def count_table(w: pd.DataFrame) -> str:
    return table(["Said", *map(str, SEASONS), "Both"], [[s, *(f"{((w['says'] == s) & (w['game_id'].str[:4] == str(y))).sum():,}" for y in SEASONS), f"{(w['says'] == s).sum():,}"] for s in ("up", "down", "neutral")])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["fetch", "counts", "study"])
    ap.add_argument("--days", nargs="+", default=[])
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.mode == "fetch":
        for day in args.days:
            print(fetch(day), flush=True)
        return
    if set(SEASONS) & {2025, 2026}:
        ap.error("2025 and 2026 are sealed")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, snaps, listed = context(conn)
        schedule = ps.load_games(conn) if args.mode == "study" else None
    q, days = quotes(games, listed)
    w = player_weeks(q)
    counts = count_table(w)
    if args.mode == "counts":
        print(f"{days} days, {len(q):,} quotes by coaches about one of their players\n\n{counts}")
        return
    if not args.out:
        ap.error("--out is needed")
    kickoff = games.set_index("game_id")["kickoff"]
    u = w.merge(usage(snaps), on=["game_id", "team", "key"])
    p = pv.quotes(api.load("props", SEASONS), kickoff)
    _, actual = ps.football(schedule)
    b = bets(w, ps.candidates(p, LOOKS).merge(actual, on=["game_id", "key", "stat"]), kickoff)
    b["value"] = pv.profit(b["side"], b["line"], b["price"], b["actual"])
    b["closing"] = ps.pg.closing(b, p, ps.pg.ratios(actual, ps.pg.last_prices(p))) * b["price"] - 1
    b = b.dropna(subset=["value"])
    report(args.out, w, u, b, counts, days, len(q))


def report(out: Path, w: pd.DataFrame, u: pd.DataFrame, b: pd.DataFrame, counts: str, days: int, n: int) -> None:
    commit, _ = provenance.git_state(REPO)
    one, two = difference(u), interval(b)
    sided = u["says"].isin(["up", "down"])
    thin = " Fewer than 200 player-weeks, so a miss is inconclusive." if sided.sum() < ENOUGH else ""
    say = lambda x: "**holds**" if x is not None and x[1] > 0 else "**doesn't hold**"  # noqa: E731
    season = lambda d: d["game_id"].str[:4]  # noqa: E731
    mean = lambda d: interval(d.assign(value=d["change"]))  # noqa: E731
    rows = [[f"{s.capitalize()}", f"{len(x):,}", pts(mean(x))] for s in ("up", "down", "neutral") for x in [u[u["says"] == s]]]
    rows += [[f"Up less down, {y}", f"{(sided & (season(u) == str(y))).sum():,}", pts(difference(u[season(u) == str(y)]))] for y in SEASONS]
    money = [[name, f"{len(x):,}", pct(interval(x)), pct(interval(x.assign(value=x["closing"])))]
             for name, x in (("All", b), ("Up: overs", b[b["says"] == "up"]), ("Down: unders", b[b["says"] == "down"]), *((str(y), b[season(b) == str(y)]) for y in SEASONS))]
    out.write_text("\n".join(["# Do coaches' words about a player's role say anything the prices don't? (MS-152)", "",
        f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.coach_quotes`._", "",
        f"Rules: `research/PREREGISTRATION.md`, Addendum BD. {days} days of news, {n:,} quotes. 97.5% intervals, resampling games. **Analysis, not betting advice.**", "",
        f"- **BD-1, playing time:** {pts(one)} points of snap share, up less down, on {sided.sum():,} player-weeks. It {say(one)}.{thin}",
        f"- **BD-2, prices:** {pct(two)} per unit on {len(b):,} bets. It {say(two)}.{thin}", "",
        "## What was found", "", "Player-weeks with at least one quote:", "", counts, "",
        "## Playing time against his last four games", "", table(["Said", "Player-weeks", "Points of snap share"], rows), "",
        "## Player props at the first look after the quote", "", table(["Bets", "Count", "Profit per unit", "Value at Pinnacle's last price"], money), "",
        "_Quotes: the GDELT Project (https://www.gdeltproject.org). Snap counts: PFR via nflverse; schedules and stats: nflverse (CC-BY 4.0)._", ""]))
    provenance.write_run_record(out, provenance.run_record("ms152-coach-quotes", inputs=[{"table": "gdelt quotes", "rows": n}], extra={"player_weeks": len(w), "bets": len(b)}))
    print(out.read_text())


if __name__ == "__main__":
    main()
