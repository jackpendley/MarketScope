"""Free news feeds (MS-062, ADR-081): player status between the official reports, logged forward.

- ESPN's public injuries feed (site.api.espn.com, no key, one request for the league): each listed
  player's status (Out, Questionable, Injured Reserve, Active after a return...), the injury, ESPN's
  estimated return date and a short note that usually names the reporter. Polled hourly.
- Sleeper's public player feed (api.sleeper.app, no key, about 15 MB): depth-chart order and injury
  status for every rostered player. Sleeper asks that it be read at most once a day.

Sleeper documents its API; ESPN's site API is undocumented and may change (Jack's fantasy-copilot
reads the same endpoints, ADR-081). We keep only what the site shows (status, injury,
return date, a short note, depth order), never redistribute the feeds, poll lightly, and attribute the
source on the page. A row is written when a player's entry changes; an unchanged entry only moves its
last_seen_at, so first_seen_at says when we first saw each state. The rows present in the latest poll
are a source's current view. ESPN lists only
the 25 most recently updated players per team (every team is at the limit), so a player who isn't there is unknown,
not healthy: apply_news only ever adds to the official report. Nothing here feeds a model: a version that uses these must be
pre-registered and is tested forward (ADR-080).
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from datetime import date, datetime, timezone

ESPN_INJURIES = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries"
SLEEPER_PLAYERS = "https://api.sleeper.app/v1/players/nfl"
USER_AGENT = "MarketScope/1.0 (portfolio research; github.com/jackpendley/MarketScope)"
ESPN_TEAMS = {"LAR": "LA", "WSH": "WAS"}  # ESPN abbreviation -> nflverse
SLEEPER_TEAMS = {"LAR": "LA"}
NOTE_MAX = 280

COLUMNS = ("source", "player_key", "gsis_id", "player_name", "team", "position", "status", "depth_order", "injury",
           "return_date", "note", "source_updated_at", "fantasy_status")


def fetch_json(url: str, timeout: float = 30.0):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https URLs above)
        return json.load(r)


def _norm(name: str | None) -> str:
    """Name key for matching across sources: lower case, letters only, suffixes dropped."""
    s = re.sub(r"[^a-z ]", "", str(name or "").lower())
    return " ".join(w for w in s.split() if w not in {"jr", "sr", "ii", "iii", "iv", "v"})


def _ts(v) -> datetime | None:
    if not v:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc)
    return datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def espn_rows(payload: dict, espn_to_gsis: dict[str, str], by_name: dict[tuple[str, str], str]) -> list[dict]:
    rows = []
    for team in payload.get("injuries", []):
        for e in team.get("injuries", []):
            a = e.get("athlete") or {}
            key = str(a["id"]) if a.get("id") else None  # the athlete id, else from his player-card link
            if key is None:
                href = next((link.get("href", "") for link in a.get("links", []) if "/id/" in link.get("href", "")), "")
                m = re.search(r"/id/(\d+)", href)
                key = m.group(1) if m else None
            t = (a.get("team") or {}).get("abbreviation")
            if key is None or t is None:
                continue
            t = ESPN_TEAMS.get(t, t)
            d = e.get("details") or {}
            injury = " ".join(x for x in (d.get("type"), d.get("detail") if d.get("detail") not in (None, "Not Specified", d.get("type")) else None) if x) or None
            name = a.get("displayName")
            rows.append({"source": "espn", "player_key": key,
                         "gsis_id": espn_to_gsis.get(key) or by_name.get((t, _norm(name))),
                         "player_name": name, "team": t, "position": (a.get("position") or {}).get("abbreviation"),
                         "status": e.get("status"), "depth_order": None, "injury": injury,
                         "return_date": _date(d.get("returnDate")), "note": (e.get("shortComment") or "")[:NOTE_MAX] or None,
                         "source_updated_at": _ts(e.get("date")),
                         # INACTIVE marks the game-day inactive list (announced 90 minutes before kickoff).
                         "fantasy_status": (d.get("fantasyStatus") or {}).get("abbreviation")})
    return rows


def sleeper_rows(payload: dict, by_name: dict[tuple[str, str], str]) -> list[dict]:
    """Rostered QBs (depth order) and every rostered player Sleeper lists with an injury status."""
    rows = []
    for key, p in payload.items():
        t = p.get("team")
        if not t or not (p.get("position") == "QB" or p.get("injury_status")):
            continue
        t = SLEEPER_TEAMS.get(t, t)
        name = p.get("full_name") or f"{p.get('first_name', '')} {p.get('last_name', '')}".strip()
        gsis = (p.get("gsis_id") or "").strip() or by_name.get((t, _norm(name)))
        qb_depth = p.get("depth_chart_order") if p.get("depth_chart_position") == "QB" else None
        rows.append({"source": "sleeper", "player_key": str(key), "gsis_id": gsis, "player_name": name, "team": t,
                     "position": p.get("position"), "status": p.get("injury_status") or p.get("status"),
                     "depth_order": qb_depth, "injury": p.get("injury_body_part"), "return_date": None,
                     "note": None, "source_updated_at": None, "fantasy_status": None})
    return rows


def content_hash(r: dict) -> str:
    """What makes an entry a new state: team, status, depth, injury, return date, note and fantasy status
    (appended only when set, so entries logged before it was kept keep their hash)."""
    parts = [r["team"], r["status"], r["depth_order"], r["injury"], r["return_date"], r["note"]]
    if r.get("fantasy_status"):
        parts.append(r["fantasy_status"])
    return hashlib.sha256(json.dumps([str(x) for x in parts]).encode()).hexdigest()[:16]
