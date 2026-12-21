"""Opening and closing lines for 2016-21 (MS-068's market history): Sportsbook Reviews' NFL odds archive
(sportsbookreviewsonline.com, "Open" and "Close" for each game), matched to nflverse games.

Research only. The archive pages are downloaded once into fixtures/sbr/local/ (gitignored) and never
committed; reports carry aggregates only. The archive states no data license, and its terms page has no
data-use clause, so it is treated like the OddsPapi lake: local, cited, never redistributed.

Format: two rows per game (visitor then home; "N" for both at a neutral site). The favorite's row holds the
spread in Open/Close and the other row the total; "pk" is a pick'em. Spreads are converted to the home team's
expected margin (nflverse's convention): a home favorite of 3.5 is +3.5, an away favorite of 3.5 is -3.5.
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
            if a < b:  # the visitor's row holds the spread: the visitor is favored
                return -a, b
            return b, a  # the home row holds the spread: the home team is favored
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
    # nfl_games keeps the close as the home spread as posted (negative = home favored): flip it to a margin.
    j["nflverse_close_margin"] = -j["nflverse_close_home_spread"]
    j["close_diff"] = (j["close_home_spread"] - j["nflverse_close_margin"]).abs()
    rows = []
    for s, f in lines.groupby("season"):
        m = j[j["season"] == s]
        rows.append({"season": s, "games": len(f), "matched": int(f["game_id"].notna().sum()),
                     "with_open": int(m["open_home_spread"].notna().sum()),
                     "close_within_0_5": float((m["close_diff"] <= 0.5).mean()),
                     "same_favorite": float((m["close_home_spread"] * m["nflverse_close_margin"] >= 0).mean())})
    return pd.DataFrame(rows)


def games_frame(conn, first: int = 2016, last: int = 2021) -> pd.DataFrame:
    df = pd.DataFrame(conn.execute(
        """SELECT game_id, season, kickoff_utc, home_team, away_team, nflverse_close_home_spread, nflverse_close_total
           FROM nfl_games WHERE season BETWEEN %s AND %s AND game_type IS NOT NULL""", (first, last)).fetchall(),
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


# AusSportsBetting's nfl.xlsx (aussportsbetting.com/data/): open, min, max and close for the line, total and moneyline,
# 2006 on. Downloaded by hand by Jack on 2026-12-21 (the site blocks automated access) into
# fixtures/aussportsbetting/local/ (gitignored). Its Notes sheet: personal use only, not to be made available on
# another website, link to aussportsbetting.com/data/; sources Pinnacle 2014-Feb 2018, bet365 Sep 2018-Feb 2025,
# betr from Sep 2025. Aggregates only in reports.
AUS_FILE = ROOT / "fixtures" / "aussportsbetting" / "local" / "nfl.xlsx"
AUS_NAMES = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL", "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR", "Chicago Bears": "CHI", "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL", "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX", "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV", "Oakland Raiders": "OAK", "Los Angeles Chargers": "LAC", "San Diego Chargers": "SD",
    "Los Angeles Rams": "LA", "St. Louis Rams": "STL", "St Louis Rams": "STL", "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN", "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT", "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB", "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
    "Washington Football Team": "WAS", "Washington Redskins": "WAS", "Washington": "WAS",
}
# nflverse keeps the franchise's current code for some relocated teams in some tables; accept either.
SAME_TEAM = {"OAK": {"OAK", "LV"}, "LV": {"LV", "OAK"}, "SD": {"SD", "LAC"}, "STL": {"STL", "LA"}}


def aus_parse(d: pd.DataFrame) -> pd.DataFrame:
    """One row per game: date, home/away codes, home opening and closing line as the home team's expected margin
    (the sheet's Home Line is the home handicap: -6.5 means the home team is favored by 6.5, margin +6.5), totals."""
    out = pd.DataFrame({
        "date": pd.to_datetime(d["Date"]).dt.date,
        "home_code": d["Home Team"].map(AUS_NAMES), "away_code": d["Away Team"].map(AUS_NAMES),
        "home_name": d["Home Team"], "away_name": d["Away Team"],
        "open_home_spread": -pd.to_numeric(d["Home Line Open"], errors="coerce"),
        "close_home_spread": -pd.to_numeric(d["Home Line Close"], errors="coerce"),
        "open_total": pd.to_numeric(d["Total Score Open"], errors="coerce"),
        "close_total": pd.to_numeric(d["Total Score Close"], errors="coerce"),
        "neutral": d["Neutral Venue?"].astype(str).str.upper().eq("Y"),
    })
    out["season"] = [x.year - (x.month < 8) for x in out["date"]]
    return out


def aus_match(aus: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Adds game_id by date (ET, +-1 day) and teams; a game listed the other way round (neutral sites) is flipped."""
    g = games.copy()
    g["d"] = pd.to_datetime(g["kickoff_utc"], utc=True).dt.tz_convert("America/New_York").dt.date
    by_day = {k: v for k, v in g.groupby("d")}
    ids, flips = [], []
    for r in aus.itertuples(index=False):
        hit, flip = None, False
        hs, as_ = SAME_TEAM.get(r.home_code, {r.home_code}), SAME_TEAM.get(r.away_code, {r.away_code})
        for dd in (r.date, r.date - timedelta(days=1), r.date + timedelta(days=1)):
            for x in (by_day.get(dd) if dd in by_day else pd.DataFrame()).itertuples(index=False):
                if x.home_team in hs and x.away_team in as_:
                    hit = x.game_id
                elif x.home_team in as_ and x.away_team in hs:
                    hit, flip = x.game_id, True
                if hit:
                    break
            if hit:
                break
        ids.append(hit)
        flips.append(flip)
    out = aus.assign(game_id=ids, flipped=flips)
    for c in ("open_home_spread", "close_home_spread"):
        out[c] = out[c].where(~out["flipped"], -out[c])
    return out


def aus_load(games: pd.DataFrame, path: Path = AUS_FILE) -> pd.DataFrame:
    return aus_match(aus_parse(pd.read_excel(path, sheet_name="Data")), games)
