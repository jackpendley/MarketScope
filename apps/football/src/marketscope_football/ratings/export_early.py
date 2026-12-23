"""Model margins and totals as they stood on the Monday and Tuesday before each game (research/PREREGISTRATION.md
Addendum AM), written to fixtures/model/local/ms119_early.parquet (gitignored).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_early

Two moments per game: Monday 12:00 UTC and Tuesday 15:00 UTC of its week. Each uses only games that had finished by
then (kickoff + 4 hours), so on Monday the two teams of the Monday night game keep their older ratings. Availability
isn't used: this week's injuries aren't known. The quarterback term assumes the starter of the team's last game; before
a team's first playoff game, the starter of most of its last four, because regulars rest in week 18. Week 1 has no
quarterback term. Every weight is fitted on earlier seasons only.
"""

from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_football.eval.run_benchmarks import prepare
from marketscope_football.eval.walkforward import slots
from marketscope_football.ratings.engine import FEATURES
from marketscope_football.ratings.live import build_model
from marketscope_football.ratings.version import V1_2

OUT = Path(__file__).resolve().parents[5] / "fixtures" / "model" / "local" / "ms119_early.parquet"
FIRST_FIT, FIRST_OUT, LAST_OUT = 2016, 2020, 2024
GAME_LENGTH = pd.Timedelta(hours=4)
RATINGS = [*FEATURES, "home"]


def moments(kickoff: pd.Timestamp) -> dict[str, pd.Timestamp]:
    """Monday 12:00 and Tuesday 15:00 UTC before a kickoff, counting Tuesday to Monday night as one NFL week."""
    t = kickoff.tz_convert("UTC").normalize() + pd.Timedelta(hours=15)
    t -= pd.Timedelta(days=(t.weekday() - 1) % 7)
    tuesday = t if t < kickoff else t - pd.Timedelta(days=7)
    return {"monday": tuesday - pd.Timedelta(hours=27), "tuesday": tuesday}


def snapshot(model):
    """A copy of the model's state; the shared observation table and quarterback rows aren't copied."""
    obs, rows, model.engine.obs, model.qb.rows = model.engine.obs, model.qb.rows, None, None
    try:
        out = copy.deepcopy(model)
    finally:
        model.engine.obs, model.qb.rows = obs, rows
    out.engine.obs, out.qb.rows = obs, rows
    return out


def assumed_starter(history: list[tuple], t: pd.Timestamp, season: int, playoffs: bool) -> str | None:
    """history: (kickoff, season, week type, starter) of a team's games in order; only finished ones count."""
    past = [h for h in history if h[0] + GAME_LENGTH <= t and h[1] == season and h[3] is not None]
    if not past:
        return None
    if playoffs and past[-1][2]:  # the last one was a regular-season game
        return Counter(reversed([h[3] for h in past[-4:]])).most_common(1)[0][0]
    return past[-1][3]


def features(model, g, history: dict, t: pd.Timestamp) -> dict[str, float]:
    f = model.engine.features(g.home, g.away, bool(g.neutral), model.layer)
    f["home"] = 0.0 if g.neutral else 1.0
    f["raw_total"] = model.engine.raw_total(g.home, g.away, bool(g.neutral))
    playoffs = g.game_type != "REG"
    side = []
    for team in (g.home, g.away):
        qb = assumed_starter(history.get(team, []), t, g.season, playoffs)
        tr = model.qb.tracker
        side.append(0.0 if qb is None else model.qb.n_pass * (tr.rating(qb, g.kickoff_utc) - tr.baseline(team, g.kickoff_utc)))
    return {**f, "qb": side[0] - side[1], "qb_sum": side[0] + side[1]}


def early(games: pd.DataFrame, model, starters: pd.DataFrame, last: int = LAST_OUT) -> pd.DataFrame:
    done = games[games["margin"].notna() & (games["season"] >= 2012) & (games["season"] <= last)]
    actual = {(r.game_id, r.team): r.actual_qb for r in starters.itertuples(index=False)}
    history: dict[str, list[tuple]] = {}
    for g in done.sort_values("kickoff_utc").itertuples(index=False):
        for team in (g.home, g.away):
            qb = actual.get((g.game_id, team))
            history.setdefault(team, []).append((g.kickoff_utc, g.season, g.game_type == "REG", qb if isinstance(qb, str) else None))
    before_last, last_slot, out = None, None, []
    for season, week in slots(done):
        slot = done[(done["season"] == season) & (done["week"] == week)]
        if season >= FIRST_FIT:
            when = pd.DataFrame([moments(k) for k in slot["kickoff_utc"]], index=slot.index)
            for name in when:
                for t, index in when.groupby(name).groups.items():
                    seen = last_slot[last_slot["kickoff_utc"] + GAME_LENGTH <= t]
                    m = snapshot(before_last)
                    m.engine.begin(int(last_slot["season"].iloc[0]), int(last_slot["week"].iloc[0]))
                    if len(seen):
                        m.update(seen)
                    m.engine.begin(season, week)
                    out += [{"game_id": g.game_id, "season": season, "week": week, "when": name, "t": t,
                             "actual_margin": g.margin, "actual_total": g.total, **features(m, g, history, t)}
                            for g in slot.loc[index].itertuples(index=False)]
        before_last, last_slot = snapshot(model), slot
        model.update(slot)
    return pd.DataFrame(out)


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, cols: list[str], y: str) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(train[cols].to_numpy(float), train[y].to_numpy(float), rcond=None)
    return test[cols].to_numpy(float) @ beta


def weigh(x: pd.DataFrame) -> pd.DataFrame:
    """Rolling-origin margins and totals, with and without the quarterback term."""
    x = x.assign(one=1.0)
    parts = []
    for (s, when), test in x[x["season"] >= FIRST_OUT].groupby(["season", "when"]):
        train = x[(x["season"] < s) & (x["when"] == when)]
        parts.append(test.assign(
            margin=fit_predict(train, test, [*RATINGS, "qb"], "actual_margin"),
            margin_no_qb=fit_predict(train, test, RATINGS, "actual_margin"),
            total=fit_predict(train, test, ["one", "raw_total", "qb_sum"], "actual_total"),
            total_no_qb=fit_predict(train, test, ["one", "raw_total"], "actual_total")))
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    games, sigma, _ = prepare()
    model, starters, _ = build_model(games, sigma, spec=V1_2)
    model.avail, model.extras = None, ()
    d = weigh(early(games, model, starters))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cols = ["game_id", "season", "week", "when", "t", "margin", "margin_no_qb", "total", "total_no_qb"]
    d[cols].to_parquet(OUT)
    for when, g in d.groupby("when"):
        err = {c: round(float((g[f"actual_{c.split('_')[0]}"] - g[c]).abs().mean()), 3) for c in cols[5:]}
        print(when, len(g), "games, mean absolute error", err)


if __name__ == "__main__":
    main()
