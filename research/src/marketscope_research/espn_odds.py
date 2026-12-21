"""ESPN's per-game odds (opening and closing spread and total by book) for MS-068's opener confirmation.

ESPN's public site API keeps each book's opening line from November 2023 (ESPN BET; DraftKings in 2026; several
books in late 2023); earlier seasons carry closes only. Jack approved one throttled pull on 2026-12-21 (ADR-083 limits
the routine poll to about 25 requests a day): 2023 weeks 10+, 2024, 2025, and four 2026 weeks to check ESPN's "open"
against our own Pinnacle and DraftKings history. Research only: raw responses are cached in fixtures/espn/local/
(gitignored) and never committed; reports carry aggregates only.

    PYTHONPATH=src .venv/bin/python -m marketscope_research.espn_odds pull    # resumable; one request every 3 s
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "fixtures" / "espn" / "local"
UA = "MarketScope research (github.com/jackpendley/MarketScope)"
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype={t}&week={w}&dates={s}"
ODDS = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events/{e}/competitions/{e}/odds"
PAUSE_S = 3.0
# (season, season type, weeks): 2 = regular season, 3 = postseason (week 4 is the Pro Bowl, skipped).
PULL = [(2023, 2, range(10, 19)), (2023, 3, (1, 2, 3, 5)), (2024, 2, range(1, 19)), (2024, 3, (1, 2, 3, 5)),
        (2025, 2, range(1, 19)), (2025, 3, (1, 2, 3, 5)), (2026, 2, range(11, 15))]
TEAM = {"WSH": "WAS", "LAR": "LA"}  # ESPN -> nflverse; the rest agree


def _get(url: str, path: Path) -> dict:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (fixed https host)
            path.write_bytes(r.read())
        time.sleep(PAUSE_S)
    return json.loads(path.read_text())


def events(season: int, stype: int, week: int) -> list[dict]:
    sb = _get(SCOREBOARD.format(t=stype, w=week, s=season), CACHE / "scoreboard" / f"{season}-{stype}-{week}.json")
    out = []
    for e in sb.get("events", []):
        comp = e["competitions"][0]
        teams = {c["homeAway"]: c["team"]["abbreviation"] for c in comp["competitors"]}
        out.append({"event": e["id"], "season": season, "date": comp["date"], "home": TEAM.get(teams["home"], teams["home"]),
                    "away": TEAM.get(teams["away"], teams["away"])})
    return out


def _spread(side: dict, key: str) -> float | None:
    v = (side.get(key) or {}).get("pointSpread", {}).get("american") if isinstance(side.get(key), dict) else None
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return 0.0 if str(v).upper() in ("PK", "EVEN") else None


def _total(item: dict, key: str) -> float | None:
    v = (item.get(key) or {}).get("total", {}).get("american") if isinstance(item.get(key), dict) else None
    try:
        return float(str(v).lstrip("ou")) if v not in (None, "") else None
    except ValueError:
        return None


def parse_odds(doc: dict) -> list[dict]:
    """One row per pregame book: home opening and closing spread as the home team's expected margin (ESPN posts the
    home handicap, so -6.5 means the home team is favored by 6.5 and its margin is +6.5), and the totals."""
    rows = []
    for it in doc.get("items", []):
        name = it.get("provider", {}).get("name", "")
        if "live" in name.lower():
            continue
        h = it.get("homeTeamOdds", {}) or {}
        so, sc = _spread(h, "open"), _spread(h, "close")
        rows.append({"book": name, "open_home_margin": -so if so is not None else None,
                     "close_home_margin": -sc if sc is not None else None,
                     "open_total": _total(it, "open"), "close_total": _total(it, "close")})
    return rows


def pull() -> pd.DataFrame:
    rows, n = [], 0
    for season, stype, weeks in PULL:
        for w in weeks:
            for ev in events(season, stype, w):
                path = CACHE / "odds" / f"{ev['event']}.json"
                n += not path.exists()
                for r in parse_odds(_get(ODDS.format(e=ev["event"]), path)):
                    rows.append({**ev, **r})
            print(f"{season} type {stype} week {w}: {len(rows)} book rows", flush=True)
    print(f"{n} new odds requests")
    return pd.DataFrame(rows)


def load() -> pd.DataFrame:
    """Cached rows only (no network)."""
    rows = []
    for sb in sorted((CACHE / "scoreboard").glob("*.json")):
        season, stype, week = (int(x) for x in sb.stem.split("-"))
        for ev in events(season, stype, week):
            path = CACHE / "odds" / f"{ev['event']}.json"
            if path.exists():
                rows += [{**ev, **r} for r in parse_odds(json.loads(path.read_text()))]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    if sys.argv[1:] == ["pull"]:
        pull()
