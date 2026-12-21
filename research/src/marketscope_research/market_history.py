"""Opening and closing lines for 2016-21 (MS-068's market history): Sportsbook Reviews' NFL odds archive
(sportsbookreviewsonline.com, "Open" and "Close" for each game), matched to nflverse games.

Research only. The archive pages are downloaded once into fixtures/sbr/local/ (gitignored) and never
committed; reports carry aggregates only. The archive states no data licence, and its terms page has no
data-use clause, so it is treated like the OddsPapi lake: local, cited, never redistributed.

Format: two rows per game (visitor then home; "N" for both at a neutral site). The favourite's row holds the
spread in Open/Close and the other row the total; "pk" is a pick'em. Spreads are converted to the home team's
expected margin (nflverse's convention): a home favourite of 3.5 is +3.5, an away favourite of 3.5 is -3.5.
Team names are matched to the nflverse schedule by date and opponent, which settles "LosAngeles"
(Rams 2016, Chargers or Rams after) and typos ("Washingtom").

    STUDY_DATABASE_URL=... python -m marketscope_research.market_history   # download, match, report coverage
"""

from __future__ import annotations

import html
import os
import re
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "fixtures" / "sbr" / "local"
URL = "https://www.sportsbookreviewsonline.com/scoresoddsarchives/nfl-odds-{season}-{next:02d}/"
SEASONS = tuple(range(2016, 2022))
NAMES = {  # SBR name -> candidate nflverse franchise codes (the schedule picks one)
    "Arizona": {"ARI"}, "Atlanta": {"ATL"}, "Baltimore": {"BAL"}, "Buffalo": {"BUF"}, "Carolina": {"CAR"},
    "Chicago": {"CHI"}, "Cincinnati": {"CIN"}, "Cleveland": {"CLE"}, "Dallas": {"DAL"}, "Denver": {"DEN"},
    "Detroit": {"DET"}, "GreenBay": {"GB"}, "Houston": {"HOU"}, "Indianapolis": {"IND"}, "Jacksonville": {"JAX"},
    "KCChiefs": {"KC"}, "Kansas": {"KC"}, "KansasCity": {"KC"}, "LAChargers": {"LAC"}, "LARams": {"LA"},
    "LVRaiders": {"LV", "OAK"}, "LasVegas": {"LV", "OAK"}, "LosAngeles": {"LA", "LAC"}, "Miami": {"MIA"}, "Minnesota": {"MIN"},
    "NYGiants": {"NYG"}, "NYJets": {"NYJ"}, "NewEngland": {"NE"}, "NewOrleans": {"NO"}, "Oakland": {"LV", "OAK"},
    "Philadelphia": {"PHI"}, "Pittsburgh": {"PIT"}, "SanDiego": {"LAC", "SD"}, "SanFrancisco": {"SF"}, "Seattle": {"SEA"},
    "Tampa": {"TB"}, "TampaBay": {"TB"}, "Tennessee": {"TEN"}, "Washingtom": {"WAS"}, "Washington": {"WAS"},
}


def page(season: int) -> str:
    path = CACHE / f"nfl-odds-{season}.html"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(URL.format(season=season, next=(season + 1) % 100),
                                     headers={"User-Agent": "MarketScope research (github.com/jackpendley/MarketScope)"})
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
            path.write_bytes(r.read())
    return path.read_text(errors="replace")


def _num(v: str) -> float | None:
    v = v.strip().lower()
    if v in ("pk", "pick", "p"):
        return 0.0
    try:
        return float(v)
    except ValueError:
        return None


def parse(text: str, season: int) -> pd.DataFrame:
    """One row per game: date, away/home SBR names, scores, open/close home spread and total."""
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
        c = [html.unescape(re.sub("<[^>]+>", "", x)).strip() for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(c) >= 12 and c[0].isdigit():
            rows.append(c)
    out = []
    for v, h in zip(rows[0::2], rows[1::2]):
        mmdd = int(v[0])
        month, day = divmod(mmdd, 100)
        d = date(season + (1 if month < 8 else 0), month, day)
        vo, vc, ho, hc = (_num(x) for x in (v[9], v[10], h[9], h[10]))

        def split(a, b, home_row_is_b=True):
            """(home spread as home margin, total) from the two rows' numbers: the smaller is the spread."""
            if a is None or b is None:
                return None, None
            if a < b:  # the visitor's row holds the spread: the visitor is favoured
                return -a, b
            return b, a  # the home row holds the spread: the home team is favoured
        so, to = split(vo, ho)
        sc, tc = split(vc, hc)
        out.append({"season": season, "date": d, "away_name": v[3], "home_name": h[3], "neutral": v[2] == "N",
                    "away_score": _num(v[8]), "home_score": _num(h[8]),
                    "open_home_spread": so, "close_home_spread": sc, "open_total": to, "close_total": tc})
    return pd.DataFrame(out)


def match(sbr: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Adds game_id by date (ET, +-1 day) and teams; for a neutral site the listed home may differ, so both
    orientations are tried and the spread is flipped to nflverse's home team when needed."""
    g = games.copy()
    g["d"] = pd.to_datetime(g["kickoff_utc"], utc=True).dt.tz_convert("America/New_York").dt.date
    by_day = {k: v for k, v in g.groupby("d")}
    ids, flips = [], []
    for r in sbr.itertuples(index=False):
        hit, flip = None, False
        for dd in (r.date, r.date - timedelta(days=1), r.date + timedelta(days=1)):
            day = by_day.get(dd)
            if day is None:
                continue
            for x in day.itertuples(index=False):
                if x.home_team in NAMES.get(r.home_name, set()) and x.away_team in NAMES.get(r.away_name, set()):
                    hit = x.game_id
                elif x.home_team in NAMES.get(r.away_name, set()) and x.away_team in NAMES.get(r.home_name, set()):
                    hit, flip = x.game_id, True
                if hit:
                    break
            if hit:
                break
        ids.append(hit)
        flips.append(flip)
    out = sbr.assign(game_id=ids, flipped=flips)
    for c in ("open_home_spread", "close_home_spread"):
        out[c] = out[c].where(~out["flipped"], -out[c])
    return out


def load(games: pd.DataFrame) -> pd.DataFrame:
    frames = [match(parse(page(s), s), games) for s in SEASONS]
    return pd.concat(frames, ignore_index=True)


def coverage(lines: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Per season: games, matched, with an opener, and the close's agreement with nflverse's close."""
    j = lines.dropna(subset=["game_id"]).merge(
        games[["game_id", "nflverse_close_home_spread", "nflverse_close_total"]], on="game_id", how="left")
    # nfl_games keeps the close as the home spread as posted (negative = home favoured): flip it to a margin.
    j["nflverse_close_margin"] = -j["nflverse_close_home_spread"]
    j["close_diff"] = (j["close_home_spread"] - j["nflverse_close_margin"]).abs()
    rows = []
    for s, f in lines.groupby("season"):
        m = j[j["season"] == s]
        rows.append({"season": s, "games": len(f), "matched": int(f["game_id"].notna().sum()),
                     "with_open": int(m["open_home_spread"].notna().sum()),
                     "close_within_0_5": float((m["close_diff"] <= 0.5).mean()),
                     "same_favourite": float((m["close_home_spread"] * m["nflverse_close_margin"] >= 0).mean())})
    return pd.DataFrame(rows)


def games_frame(conn) -> pd.DataFrame:
    df = pd.DataFrame(conn.execute(
        """SELECT game_id, season, kickoff_utc, home_team, away_team, nflverse_close_home_spread, nflverse_close_total
           FROM nfl_games WHERE season BETWEEN 2016 AND 2021 AND game_type IS NOT NULL""").fetchall(),
        columns=["game_id", "season", "kickoff_utc", "home_team", "away_team", "nflverse_close_home_spread",
                 "nflverse_close_total"])
    return df.astype({"nflverse_close_home_spread": float, "nflverse_close_total": float})


def main() -> None:
    from .data import connect

    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = games_frame(conn)
    lines = load(games)
    print(coverage(lines, games).to_string(index=False))


if __name__ == "__main__":
    main()
