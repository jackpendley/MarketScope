"""MS-177: invented slips that packages/shared/src/same-game.ts must judge as the study's own code does.

    python -m marketscope_research.export_same_game
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import same_game as sg

RULE = Path(__file__).with_name("same_game_rule.json")
CASES = Path(__file__).parents[3] / "packages/shared/fixtures/same-game-cases.json"
SEED, SLIPS = 2026, 240
# kind -> the site's bet and position
AS_BET = {"margin": ("spread", None), "total": ("total", None), "points": ("team_points", None), "pass": ("passing_yards", "QB"), "rec1": ("receiving_yards", "WR"),
          "rec2": ("receiving_yards", "TE"), "rush": ("rushing_yards", "RB"), "td_run": ("anytime_td", "RB"), "td_catch": ("anytime_td", "WR"), "td_qb": ("anytime_td", "QB")}


def slip(rng: np.random.Generator, game: int) -> pd.DataFrame:
    """2 or 3 legs from one invented game. `s` is the side taken: 1 for home, over or yes."""
    home_favored, rows = rng.random() < 0.5, []
    kinds = rng.choice(sg.KINDS, rng.integers(2, 4))
    for n, kind in enumerate(kinds):
        home = bool(kind in ("margin", "total") or rng.random() < 0.5)
        td = kind.startswith("td")
        role = {"pass": "qb", "td_qb": "qb", "rush": "rb", "td_run": "rb"}.get(kind, "wr" if kind in ("rec1", "td_catch") else "te")
        who = "game" if kind in ("margin", "total") else ("home" if home else "away") if kind == "points" else f"{'home' if home else 'away'} {role}{rng.integers(1, 3) if role != 'qb' else ''}"
        rows.append({"game_id": f"{game:03d}", "season": 2022, "week": 1, "kind": kind, "leg": kind, "who": who, "team": "home" if home else "away", "home": home,
                     "favorite": 1 if home_favored else -1, "first": True, "p": round(rng.uniform(0.1, 0.45) if td else rng.uniform(0.3, 0.7), 4), "y": 0.0, "z": 0.0,
                     "s": 1 if td else int(rng.choice([-1, 1])), "n": n})
    return pd.DataFrame(rows)


def judge(legs: pd.DataFrame, rule: dict) -> list[float] | None:
    """The fair and the cautious chance by the study's own pairing, or None when the site mustn't judge it. legs: `ordered`."""
    pr, k = sg.pairs(legs), len(legs)
    if len(pr) < k * (k - 1) / 2 or not pr["key"].isin(rule["links"]).all() or not all(rule["families"][str(f)]["passes"] for f in pr["family"]):
        return None
    s, m = legs["s"].to_numpy(), np.eye(k)
    for x in pr.itertuples():
        m[x.i, x.j] = m[x.j, x.i] = rule["links"][x.key] * x.sign * s[x.i] * s[x.j]
    p = np.where(s > 0, legs["p"], 1 - legs["p"])
    by = np.argsort(-p, kind="stable")  # the site reads a slip likeliest leg first
    chance = float(sg.together(p[by][None], m[np.ix_(by, by)][None])[0])
    return [round(chance, 12), round(chance * min(1, *(rule["families"][str(f)]["low"] for f in pr["family"])), 12)]


def as_leg(r) -> dict:
    bet, position = AS_BET[r.kind]
    side = None if r.kind == "margin" or r.kind.startswith("td") else "over" if r.s > 0 else "under"
    team = None if r.kind == "total" else ("home" if r.s > 0 else "away") if r.kind == "margin" else r.team
    line = None if r.kind.startswith("td") else 0.5
    return {"bet": bet, "team": team, "side": side, "line": line, "player": r.who if position else None, "position": position,
            "chance": round(r.p if r.s > 0 else 1 - r.p, 4), **({"mainLine": 70.5 if r.kind == "rec1" else 20.5} if r.kind.startswith("rec") else {})}


def cases(rule: dict) -> list[dict]:
    rng, out = np.random.default_rng(SEED), []
    for game in range(SLIPS):
        legs = sg.ordered(slip(rng, game))
        out.append({"homeFavored": bool(legs["favorite"].iloc[0] > 0), "legs": [as_leg(r) for r in legs.sort_values("n").itertuples()], "want": judge(legs, rule)})
    return out


def main() -> None:
    c = cases(json.loads(RULE.read_text()))
    CASES.write_text(json.dumps({"note": "Invented slips. Written by research export_same_game.py.", "tolerance": 1e-9, "cases": c}))
    print(len(c), "slips,", sum(x["want"] is not None for x in c), "judged")


if __name__ == "__main__":
    main()
