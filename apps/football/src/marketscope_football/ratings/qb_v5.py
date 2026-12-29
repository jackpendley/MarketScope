"""ratings-v5's QB terms (design_v5.py, MS-162): v3's QB feature split into an expected change of starter and the same
starter's drift, and the first-start term. `build` writes the committed list of QBs who started a game in 1999-2011
(nflverse play-by-play, the starter tables' rule: the QB on the team's first dropback), once:

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.qb_v5 build
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from .design import BURN_IN_FROM
from .design_v5 import DEBUT_HISTORY_FROM

EARLY_STARTS_PATH = Path(__file__).with_name("qb_starts_1999_2011.json")
SPLIT = ("qb_change", "qb_same")
DEBUT = "qb_debut"


def early_starters() -> set[str]:
    return set(json.loads(EARLY_STARTS_PATH.read_text())["starters"])


def debut_sides(starters: pd.DataFrame, games: pd.DataFrame, earlier: set[str]) -> pd.Series:
    """P(the team's starter makes his first career start), by (game_id, team). A start counts once its game has
    kicked off before this one and has an actual starter (completed games only); `earlier` holds the QBs with a start
    before the table begins. Teams kicking off at the same time don't see each other's starters."""
    kick = games.set_index("game_id")["kickoff_utc"]
    st = starters.assign(kick=starters["game_id"].map(kick)).sort_values(["kick", "game_id", "team"])
    seen = set(earlier)
    side: dict[tuple[str, str], float] = {}
    for _, slot in st.groupby("kick", sort=True):
        for r in slot.itertuples(index=False):
            def first(q) -> float:
                return float(isinstance(q, str) and q not in seen)
            p = float(r.p_exp) if pd.notna(r.p_exp) else 1.0
            side[(r.game_id, r.team)] = p * first(r.exp_qb) + (1 - p) * first(r.alt_qb)
        seen.update(q for q in slot["actual_qb"] if isinstance(q, str))
    return pd.Series(side, dtype=float)


def debut_table(starters: pd.DataFrame, games: pd.DataFrame, earlier: set[str]) -> pd.DataFrame:
    """game_id, qb_debut: home minus away of debut_sides."""
    home = games.set_index("game_id")["home"]
    out: dict[str, float] = {}
    for (gid, team), v in debut_sides(starters, games, earlier).items():
        out[gid] = out.get(gid, 0.0) + (v if team == home.get(gid) else -v)
    return pd.DataFrame({"game_id": list(out), DEBUT: list(out.values())})


class QBSplit:
    """qb_change and qb_same from the model's QB adjuster (the same tracker state as its qb feature, so the two sum to
    it exactly). A side is a change when its expected starter is not the team's previous starter."""

    def __init__(self, adjuster, starters: pd.DataFrame):
        self.adj = adjuster
        self.prev = {(r.game_id, r.team): (r.exp_qb, r.prev_qb) for r in starters.itertuples(index=False)}

    def _parts(self, g, team: str) -> tuple[float, float]:
        v = self.adj.side(g.game_id, team, g.kickoff_utc)
        exp, prev = self.prev.get((g.game_id, team), (None, None))
        change = isinstance(prev, str) and exp != prev
        return (v, 0.0) if change else (0.0, v)

    def features(self, g) -> dict[str, float]:
        hc, hs = self._parts(g, g.home)
        ac, as_ = self._parts(g, g.away)
        return {"qb_change": hc - ac, "qb_same": hs - as_}


def build() -> None:
    import nflreadpy as nfl

    from .qb import qb_ids, starters_from_dropbacks

    qbs = qb_ids()
    starters: set[str] = set()
    for s in range(DEBUT_HISTORY_FROM, BURN_IN_FROM):
        p = nfl.load_pbp([s]).to_pandas()
        p = p[(p["qb_dropback"] == 1) & p["passer_id"].notna()][["game_id", "play_id", "posteam", "passer_id"]]
        st = starters_from_dropbacks(p, qbs)
        starters.update(st["starter_id"].dropna())
        print(s, len(st), len(starters), flush=True)
    EARLY_STARTS_PATH.write_text(json.dumps({
        "source": "nflverse play-by-play (CC-BY 4.0), the QB on each team's first dropback",
        "seasons": f"{DEBUT_HISTORY_FROM}-{BURN_IN_FROM - 1}", "starters": sorted(starters)}, indent=2) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
