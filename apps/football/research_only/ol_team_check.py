"""Exploratory (not a registered test): does team performance inflate individual linemen's values on the site?

    cd apps/football && PYTHONPATH=src .venv/bin/python research_only/ol_team_check.py

Reads MS-106's local run (fixtures/model/local/ms106/: season values, player games, plays) and writes
reports/ol-team-check.md. Three checks per position group, regulars only (MIN_PLAYS in the season):
1. Team share: R^2 of season value per play on team-season indicators, against the same R^2 after shuffling
   players between teams within each season and group (the share a purely individual value would show by chance,
   since a team has only a few regulars per group).
2. Team offense: correlation of value per play with the team's offensive EPA per play (defense groups: with the
   team's EPA per play allowed, negated).
3. Movers: year-to-year correlation of value per play for regulars who changed teams against those who stayed. A
   value that belongs to the team doesn't travel with the player.
"""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT.parents[1] / "fixtures" / "model" / "local" / "ms106"
REPORT = ROOT / "reports" / "ol-team-check.md"
MIN_PLAYS = 500
SHUFFLES = 500
SEED = 2026
OFFENSE = ("QB", "RB", "WR", "TE", "OL")
GROUPS = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")


def _pkl(name: str):
    with open(CACHE / f"{name}.pkl", "rb") as fh:
        return pickle.load(fh)


def r2_team(v: pd.Series, team: pd.Series) -> float:
    """Between-team share of variance (one-way ANOVA R^2)."""
    d = pd.DataFrame({"v": v.to_numpy(), "t": team.to_numpy()})
    m = d.groupby("t")["v"].transform("mean")
    return float(1 - ((d["v"] - m) ** 2).sum() / ((d["v"] - d["v"].mean()) ** 2).sum())


def main() -> None:
    sv = pd.read_parquet(CACHE / "season_values.parquet")
    pg = _pkl("player_games")
    plays = _pkl("plays")
    main_team = (pg[pg["snaps"] > 0].groupby(["player", "season", "team"])["snaps"].sum().reset_index()
                 .sort_values("snaps").drop_duplicates(["player", "season"], keep="last")
                 .set_index(["player", "season"])["team"])
    x = sv[sv["plays"] >= MIN_PLAYS].copy()
    x["team"] = main_team.reindex(pd.MultiIndex.from_arrays([x["player"], x["season"]])).to_numpy()
    x = x.dropna(subset=["team"])
    x["ts"] = x["team"] + "_" + x["season"].astype(str)
    off = plays.groupby(["off_team", "season"])["epa"].mean()
    dfn = plays.groupby(["def_team", "season"])["epa"].mean()
    rng = np.random.default_rng(SEED)
    rows = []
    for g in GROUPS:
        y = x[x["group"] == g]
        r2 = r2_team(y["per_play"], y["ts"])
        null = []
        for _ in range(SHUFFLES):
            shuffled = y.groupby("season")["ts"].transform(lambda t: rng.permutation(t.to_numpy()))
            null.append(r2_team(y["per_play"], shuffled))
        key = pd.MultiIndex.from_arrays([y["team"], y["season"]])
        team_epa = off.reindex(key).to_numpy() if g in OFFENSE else -dfn.reindex(key).to_numpy()
        corr = float(np.corrcoef(y["per_play"], team_epa)[0, 1])
        nxt = y[["player", "season", "team", "per_play"]].merge(
            y[["player", "season", "team", "per_play"]].assign(season=lambda d: d["season"] - 1),
            on=["player", "season"], suffixes=("", "_next"))
        moved = nxt[nxt["team"] != nxt["team_next"]]
        stayed = nxt[nxt["team"] == nxt["team_next"]]
        cor = lambda d: float(np.corrcoef(d["per_play"], d["per_play_next"])[0, 1]) if len(d) > 10 else np.nan  # noqa: E731
        rows.append({"group": g, "regular seasons": len(y), "team share R2": r2,
                     "by chance (shuffled)": float(np.mean(null)), "excess": r2 - float(np.mean(null)),
                     "corr with team EPA/play": corr, "stayers y2y": cor(stayed), "stayers n": len(stayed),
                     "movers y2y": cor(moved), "movers n": len(moved)})
    t = pd.DataFrame(rows)
    fmt = {"team share R2": "{:.2f}", "by chance (shuffled)": "{:.2f}", "excess": "{:+.2f}",
           "corr with team EPA/play": "{:+.2f}", "stayers y2y": "{:+.2f}", "movers y2y": "{:+.2f}"}
    show = t.copy()
    for c, f in fmt.items():
        show[c] = show[c].map(lambda v, f=f: "–" if pd.isna(v) else f.format(v))
    lines = ["| " + " | ".join(show.columns) + " |", "|" + "---|" * len(show.columns)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in show.itertuples(index=False)]
    ol = t.set_index("group").loc["OL"]
    out = ["# Do team results inflate individual linemen? (exploratory)", "",
           "_Not a registered test. MS-106 season values (the site's), regulars with at least "
           f"{MIN_PLAYS} plays in the season, 2016–25. Model estimates._", "",
           "- **Team share:** how much of the spread in a group's values is explained by which team-season the player "
           "was on, against the share expected by chance when players are shuffled between teams (a team has only a "
           "few regulars per group, so the chance share is well above zero).",
           "- **Team EPA:** correlation of value per play with the team's offensive EPA per play (defense: EPA allowed, "
           "negated).",
           "- **Movers:** year-to-year correlation for regulars who changed teams against those who stayed. A value "
           "that belongs to the team doesn't follow the player to a new team.", "",
           *lines, "",
           f"For linemen: team share {ol['team share R2']:.2f} against {ol['by chance (shuffled)']:.2f} by chance; "
           f"correlation with team offense {ol['corr with team EPA/play']:+.2f}; year to year "
           f"{ol['stayers y2y']:+.2f} for stayers and {ol['movers y2y']:+.2f} for movers ({int(ol['movers n'])}).", ""]
    REPORT.write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
