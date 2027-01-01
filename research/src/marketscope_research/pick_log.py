"""MS-145: does someone who posts first-touchdown picks get good prices? One row per pick, with the fair price at the moment it was posted.

    ODDS_API_KEY=... python -m marketscope_research.pick_log add "Synthetic Player" +1300 1 <link to the post> --team Bears
    ODDS_API_KEY=... python -m marketscope_research.pick_log close      # after kickoff: the fair price 15 minutes before it
    python -m marketscope_research.pick_log result 3 won
    python -m marketscope_research.pick_log report

A second account gets its own log, never mixed with the first: `pick_log --log second add ...`, and `--log second` before every other command.

A post's number holds its exact time, so a pick can be logged days later: the paid history answers with prices as they stood then.
A pick costs at most 31 credits when added and 30 at the close. Prices are for the owner's own screen: the log and the raw answers stay in
<ODDS_HISTORY_DIR>/live/picks, or picks-second (gitignored). It looks up only the games picked, and nothing here changes the final test.

How it will be read, set before the first pick (ADR-153): the average value of the posted prices at the fair price when posted, after the
Super Bowl. Above zero with its whole 95% range, the prices are good; below zero, they are not; otherwise it isn't settled.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import touchdown_prices as td
from .lake import theoddsapi as api
from .live_props import TD_RULE, american, decimal
from .props_v2 import player_key
from .run_early_totals import table

STARTS = pd.Timestamp("2026-12-27T08:00Z")
MARKETS = ("player_anytime_td", "player_1st_td", "totals")
COST = api.PER_MARKET * len(MARKETS)
POWER, LISTED = 1.398, 15  # fitted on 2023-24: a book's chances are (1/price)^POWER, scaled to add up to one, where it lists 15 players or more
CLOSE = pd.Timedelta(minutes=15)
COLUMNS = ["n", "post", "posted", "event", "kickoff", "game", "who", "price", "stake", "pinnacle", "books", "best", "best_book", "close_pinnacle", "close_books", "result"]


def posted_at(post: str) -> tuple[str, pd.Timestamp]:
    """The post's number, from a link or on its own, and its time in UTC."""
    found = re.search(r"\b(\d{17,20})\b", post)
    if not found:
        raise ValueError("give the link to the post, or its number")
    return found[1], pd.Timestamp((int(found[1]) >> 22) + 1288834974657, unit="ms", tz="UTC")


def next_game(events: list[dict], team: str, at: pd.Timestamp) -> dict:
    """The named team's first game after the post."""
    ahead = [e for e in events if team.lower() in f"{e['home_team']} {e['away_team']}".lower() and pd.Timestamp(e["commence_time"]) > at]
    if not ahead:
        raise ValueError(f"no coming game for {team} at that time")
    first = min(ahead, key=lambda e: e["commence_time"])
    if len({e["id"] for e in ahead if e["commence_time"] == first["commence_time"]}) > 1:
        raise ValueError(f"{team} fits more than one team")
    return first


def all_books(q: pd.DataFrame) -> pd.Series:
    """Each player's chance of the first touchdown: the middle of what the books without Pinnacle say, margins removed."""
    f = q[(q["market"] == "first") & q["yes"] & (q["book"] != td.SHARP)]
    f = f[f.groupby("book")["who"].transform("size") >= LISTED]
    w = (1 / f["price"]) ** POWER
    return (w / w.groupby(f["book"]).transform("sum")).groupby(f["who"]).median()


def fair(response: dict, who: str) -> dict:
    """What one answer says about a player: chance from Pinnacle, chance from the other books, and the best price at the owner's books."""
    event = response["data"]
    out = {"pinnacle": np.nan, "books": np.nan, "best": np.nan, "best_book": ""}
    rows = api.parse(response, lambda *_: event["id"])
    if not rows:
        return out
    d = api.frame(rows)
    kickoff = pd.Series({event["id"]: pd.Timestamp(event["commence_time"])})
    q = td.quotes(d, kickoff, ((kickoff.iloc[0] - pd.Timestamp(response["timestamp"])) / pd.Timedelta(hours=1),))
    a, total = td.sharp(q, "any"), d[(d["book"] == td.SHARP) & (d["market"] == "totals") & (d["side"] == "OVER")]["point"]
    a = a[a["who"] == who]
    if len(a) and len(total):
        any_ = float(a["raw"].iloc[0] - TD_RULE["margin_share"] * a["margin"].iloc[0])
        out["pinnacle"] = float(TD_RULE["scale"] * td.first_shape(any_, float(total.iloc[0]) * TD_RULE["touchdowns_per_point"]))
    out["books"] = float(all_books(q).get(who, np.nan))
    mine = q[(q["market"] == "first") & q["yes"] & (q["who"] == who) & q["book"].isin(TD_RULE["books"])].sort_values(["price", "book"], ascending=[False, True])
    if len(mine):
        out["best"], out["best_book"] = float(mine["price"].iloc[0]), str(mine["book"].iloc[0])
    return out


def ask(client, folder: Path, event: str, at: pd.Timestamp) -> tuple[dict, int]:
    """One game's prices as they stood at `at`. The raw answer is kept, so asking again is free."""
    file = folder / f"{event}_{api.stamp(at)}.json.gz"
    if file.exists():
        return json.loads(gzip.decompress(file.read_bytes())), 0
    body, cost, _ = client.get(f"/events/{event}/odds", (("date", api.iso(at)), ("bookmakers", ",".join(api.BOOKS)), ("markets", ",".join(MARKETS)), ("oddsFormat", "decimal")))
    file.write_bytes(gzip.compress(body, 6))
    return json.loads(body), COST if cost is None else cost


def log_folder(live: Path, name: str | None) -> Path:
    """Where an account's log is kept: `picks` for the first, `picks-<name>` for another."""
    if name is not None and not re.fullmatch(r"[a-z0-9]{1,20}", name):
        raise ValueError("a log's name is letters and numbers only")
    return live / (f"picks-{name}" if name else "picks")


def read(folder: Path) -> pd.DataFrame:
    f = folder / "log.csv"
    d = pd.read_csv(f, dtype={"post": str, "event": str, "result": str, "best_book": str}) if f.exists() else pd.DataFrame(columns=COLUMNS)
    return d.astype({"result": object})


def write(folder: Path, d: pd.DataFrame) -> None:
    spare = folder / "log.csv.new"
    d[COLUMNS].to_csv(spare, index=False)
    spare.replace(folder / "log.csv")


def add(folder: Path, client, player: str, price: int, stake: float, post: str, team: str) -> tuple[pd.Series, int]:
    number, at = posted_at(post)
    if at < STARTS:
        raise ValueError(f"the log starts with posts from {STARTS:%Y-%m-%d %H:%M} UTC: earlier picks already have results")
    d, who = read(folder), player_key(player)
    if ((d["post"] == number) & (d["who"] == who)).any():
        raise ValueError(f"{player} from that post is already logged")
    body, cost, _ = client.get("/events", (("date", api.iso(at)),))
    e = next_game(json.loads(body)["data"], team, at)
    answer, more = ask(client, folder, e["id"], at)
    row = {"n": 1 + int(d["n"].max() if len(d) else 0), "post": number, "posted": at.isoformat(timespec="seconds"), "event": e["id"], "kickoff": e["commence_time"],
           "game": f"{e['away_team']} at {e['home_team']}", "who": who, "price": decimal(price), "stake": stake, **fair(answer, who)}
    new = pd.DataFrame([row]).reindex(columns=COLUMNS)
    write(folder, pd.concat([d, new], ignore_index=True) if len(d) else new)
    return new.iloc[0], (1 if cost is None else cost) + more


def close(folder: Path, client, now: pd.Timestamp) -> tuple[int, int]:
    """The fair price 15 minutes before kickoff, for every started game that lacks it. Returns picks filled and credits spent."""
    d, spent, filled = read(folder), 0, 0
    for i in d.index[(pd.to_datetime(d["kickoff"], utc=True) < now) & d["close_pinnacle"].isna() & d["close_books"].isna()]:
        answer, cost = ask(client, folder, d.at[i, "event"], pd.Timestamp(d.at[i, "kickoff"]) - CLOSE)
        spent, f = spent + cost, fair(answer, d.at[i, "who"])
        d.loc[i, ["close_pinnacle", "close_books"]] = [f["pinnacle"], f["books"]]
        filled += not (np.isnan(f["pinnacle"]) and np.isnan(f["books"]))
        write(folder, d)
    return filled, spent


def valued(d: pd.DataFrame) -> pd.DataFrame:
    """value: what the posted price was worth at the fair price then. Pinnacle's where it has one, otherwise the other books'."""
    d = d.assign(fair=d["pinnacle"].astype(float).fillna(d["books"].astype(float)), late=d["close_pinnacle"].astype(float).fillna(d["close_books"].astype(float)))
    return d.assign(value=d["fair"] * d["price"] - 1, close_value=d["late"] * d["price"] - 1, best_value=d["fair"] * d["best"] - 1)


def average(d: pd.DataFrame, col: str) -> str:
    """The mean with a 95% range, resampling games."""
    g = d.dropna(subset=[col]).groupby("event")[col].agg(["sum", "size"]).to_numpy(float)
    if not len(g):
        return "–"
    mean = f"{100 * g[:, 0].sum() / g[:, 1].sum():+.1f}%"
    if len(g) < 10:
        return f"{mean} (too few games for a range)"
    s = g[np.random.default_rng(20261227).integers(0, len(g), (5000, len(g)))].sum(axis=1)
    low, high = np.quantile(s[:, 0] / s[:, 1], [0.025, 0.975])
    return f"{mean} ({100 * low:+.1f}% to {100 * high:+.1f}%)"


def report(d: pd.DataFrame) -> str:
    if d.empty:
        return "No picks logged yet."
    d = valued(d)
    share = lambda x: "–" if pd.isna(x) else f"{100 * x:+.0f}%"  # noqa: E731
    odds = lambda x: "–" if pd.isna(x) else american(x)  # noqa: E731
    rows = [[r.n, r.posted[:10], r.who.title(), odds(r.price), odds(1 / r.fair) + ("" if pd.notna(r.pinnacle) else " *" if pd.notna(r.books) else ""), share(r.value), odds(r.best),
             share(r.close_value), r.result if isinstance(r.result, str) else "open"] for r in d.itertuples()]
    done = d[d["result"].isin(["won", "lost"])]
    units = np.where(done["result"] == "won", (done["price"] - 1) * done["stake"], -done["stake"]).sum()
    return "\n".join([table(["#", "Posted", "Player", "His price", "Fair price", "Value", "Best at my books", "Value at the close", "Result"], rows), "",
                      "\\* Pinnacle had no price, so the other books' prices were used.", "",
                      f"{len(d)} picks. Average value when posted: {average(d, 'value')}; at the best of my books: {average(d, 'best_value')}; at the close: {average(d, 'close_value')}.",
                      f"Results: {int((done['result'] == 'won').sum())}-{int((done['result'] == 'lost').sum())}, {units:+.1f} units. Every first-touchdown price on 2023-24 averaged about -13%."])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", help="a name for another account's own log")
    do = ap.add_subparsers(dest="do", required=True)
    a = do.add_parser("add")
    for name, kind in (("player", str), ("price", int), ("stake", float), ("post", str)):
        a.add_argument(name, type=kind)
    a.add_argument("--team", required=True, help="a word from the team's name, such as Vikings")
    do.add_parser("close")
    r = do.add_parser("result")
    r.add_argument("n", type=int)
    r.add_argument("result", choices=("won", "lost", "void"))
    do.add_parser("report")
    args = ap.parse_args()
    folder = log_folder(api.root_dir() / "live", args.log)
    folder.mkdir(parents=True, exist_ok=True)
    if args.do == "add":
        row, spent = add(folder, api.Client(os.environ["ODDS_API_KEY"]), args.player, args.price, args.stake, args.post, args.team)
        print(f"Logged number {row['n']}: {row['game']}. {spent} credits.")
        if pd.isna(row["pinnacle"]) and pd.isna(row["books"]):
            print(f"No book had a first-touchdown price for \"{row['who']}\" at that moment. Check the spelling.")
    elif args.do == "close":
        filled, spent = close(folder, api.Client(os.environ["ODDS_API_KEY"]), pd.Timestamp.now(tz="UTC"))
        print(f"Closing prices for {filled} picks. {spent} credits.")
    elif args.do == "result":
        d = read(folder)
        if args.n not in set(d["n"]):
            ap.error(f"no pick number {args.n}")
        d.loc[d["n"] == args.n, "result"] = args.result
        write(folder, d)
    print("\n" + report(read(folder)))


if __name__ == "__main__":
    main()
