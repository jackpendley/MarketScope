"""Build ratings/pro_bowl_2016_2025.csv: Pro Bowl selections for the 2016-2025 seasons, from Wikipedia's game pages
("2017 Pro Bowl" ... "2026 Pro Bowl Games"), matched to gsis ids through nflverse rosters. Facts used only to
validate player values (MS-113 R4, beside the All-Pro panel); never a model input.

Selections are the Starter(s) and Reserve(s) columns (the original vote). Alternates (injury, Super Bowl and
declined replacements) are kept with selection = "alternate" so a check can include or exclude them.

    cd apps/football && PYTHONPATH=src .venv/bin/python research_only/pro_bowl_build.py
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import nflreadpy as nfl
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "src" / "marketscope_football" / "ratings" / "pro_bowl_2016_2025.csv"
SEASONS = range(2016, 2026)
UA = "MarketScope research (https://github.com/jackpendley/MarketScope)"
COLUMNS = ("starter", "reserve", "alternate")


def page(season: int) -> str:
    game = season + 1
    return f"{game} Pro Bowl Games" if game >= 2023 else f"{game} Pro Bowl"


def wikitext(title: str) -> str:
    q = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "wikitext", "format": "json",
                                "formatversion": 2, "redirects": 1})
    req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["parse"]["wikitext"]


def _clean(cell: str) -> str:
    cell = re.sub(r"<ref[^>]*/>", "", cell)
    cell = re.sub(r"<ref[^>]*>.*?</ref>", "", cell, flags=re.S)
    return re.sub(r"\{\{ref label[^}]*\}\}", "", cell)


def _link_text(link: str) -> str:
    return link.split("|")[-1].strip()


def _entries(cell: str) -> list[tuple[str, str]]:
    """(player, team) in one roster cell: the first two wikilinks of each <br>-separated entry."""
    out = []
    for part in re.split(r"<br\s*/?>", _clean(cell)):
        links = re.findall(r"\[\[([^\]]+)\]\]", part)
        if links:
            out.append((_link_text(links[0]), _link_text(links[1]) if len(links) > 1 else ""))
    return out


def parse(text: str) -> list[dict]:
    """Rows (conference, position, selection, name) from the AFC and NFC roster tables."""
    rows = []
    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^=+\s*(AFC|NFC)[^=\n]*=+\s*$", text, flags=re.M)]
    for i, (start, conf) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        section = text[start:end]
        for table in re.findall(r"\{\|.*?\n\|\}", section, flags=re.S):
            if "Reserve" not in table:
                continue
            for row in table.split("\n|-")[1:]:
                cells = [c[1:] for c in re.split(r"\n(?=\|)", "\n" + row.strip()) if c.startswith("|")]
                if len(cells) < 2:
                    continue
                pos = _link_text(re.findall(r"\[\[([^\]]+)\]\]", cells[0])[0]) if "[[" in cells[0] else \
                    cells[0].split("|")[-1].strip()
                for sel, cell in zip(COLUMNS, cells[1:4]):
                    rows += [{"conference": conf, "position": pos, "selection": sel, "player": n, "club": c}
                             for n, c in _entries(cell)]
    return rows


def _norm(name: str) -> str:
    name = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    name = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", name)
    return re.sub(r"[^a-z]", "", name)


# Wikipedia position (lowercase substring) -> the side of the ball, used to separate players who share a name
SIDES = {"quarterback": "O", "running back": "O", "fullback": "O", "wide receiver": "O", "tight end": "O",
         "tackle": "O", "guard": "O", "center": "O", "defensive": "D", "linebacker": "D", "interior": "D",
         "edge": "D", "cornerback": "D", "safety": "D", "back": "O"}
OFFENSE = {"QB", "RB", "FB", "WR", "TE", "T", "G", "C", "OT", "OG", "OL"}


def _side(position: str) -> str | None:
    pos = position.lower()
    if "defensive" in pos:
        return "D"
    return next((v for k, v in SIDES.items() if k in pos), None)


def _team(club: str, teams: pd.DataFrame) -> set[str]:
    """Team abbreviations for a roster cell's club text ("Kansas City", "LA Chargers", "NY Giants")."""
    club = re.sub(r"^LA ", "Los Angeles ", re.sub(r"^NY ", "New York ", club.strip()))
    hits = teams[teams["team_name"].str.startswith(club)] if club else teams.iloc[:0]
    return set(hits["team_abbr"]) if hits["team_name"].nunique() == 1 else set()


def match(rows: pd.DataFrame, season: int) -> pd.Series:
    """gsis id per row: the season's rosters by name, then the players table among players active that season;
    a shared name is separated by side of the ball (offense, defense); special teams stay ambiguous."""
    r = nfl.load_rosters([season]).to_pandas()
    p = nfl.load_players().to_pandas()
    r = r.assign(k=r["full_name"].map(_norm), side=r["position"].map(lambda x: "O" if x in OFFENSE else "D"))
    p = p.dropna(subset=["gsis_id"])
    p = p[(p["rookie_season"].fillna(0) <= season) & (p["last_season"].fillna(9999) >= season)]
    p = p.assign(k=p["display_name"].map(_norm), side=p["position"].map(lambda x: "O" if x in OFFENSE else "D"))
    teams = nfl.load_teams(current=False).to_pandas()  # with the clubs that moved
    out = []
    for name, position, club in zip(rows["player"], rows["position"], rows["club"]):
        k, side, team = _norm(name), _side(position), _team(club, teams)
        found = None
        for table in (r, p):
            cand = table[table["k"] == k].drop_duplicates("gsis_id")
            if len(cand) > 1 and side:
                cand = cand[cand["side"] == side]
            if len(cand) > 1 and team and "team" in cand:
                cand = cand[cand["team"].isin(team)]
            if len(cand) == 1:
                found = cand["gsis_id"].iat[0]
                break
        if found is None and team:  # a first-name variant (Pat / Patrick): last name, team and side
            last = _norm(name.split()[-1] if not re.fullmatch(r"(Jr|Sr|II|III|IV)\.?", name.split()[-1])
                         else name.split()[-2])
            cand = r[(r["last_name"].map(_norm) == last) & r["team"].isin(team) & (r["side"] == side)]
            cand = cand.drop_duplicates("gsis_id")
            if len(cand) == 1:
                found = cand["gsis_id"].iat[0]
        out.append(found)
    return pd.Series(out, index=rows.index)


def main() -> None:
    frames = []
    for s in SEASONS:
        d = pd.DataFrame(parse(wikitext(page(s))))
        d.insert(0, "season", s)
        d["gsis_id"] = match(d, s)
        frames.append(d)
    out = pd.concat(frames, ignore_index=True)
    missing = out[out["gsis_id"].isna()]
    if len(missing):
        print(missing.to_string(), file=sys.stderr)
    header = ("# Pro Bowl selections 2016-2025 seasons (starter, reserve, alternate), parsed from Wikipedia's game pages\n"
              "# (https://en.wikipedia.org/wiki/2026_Pro_Bowl_Games etc.) by research_only/pro_bowl_build.py. Facts used\n"
              "# only to validate player values (MS-113 R4); never a model input.\n")
    OUT.write_text(header + out.to_csv(index=False))
    print(f"{len(out)} rows, {out['gsis_id'].notna().sum()} matched -> {OUT}")


if __name__ == "__main__":
    main()
