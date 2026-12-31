"""MS-175: the side Pinnacle has moved toward by noon on game day (Addendum BN, merged before this code). Pure functions.

Lines are kept in the home or over frame, as in good_prices.py. A chance is side 1's (home or over), without a push, at Pinnacle's line at the
noon look. "First" always means the first price in our files, never the opening line.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import good_prices as gp
from .real_value import chance
from .small_markets import MINE

ZONE = "America/New_York"
NOON = pd.Timedelta(hours=12)
BEFORE_EARLY = pd.Timedelta(hours=2)    # games that kick off at or before noon are read this long before kickoff
FOLLOWED = 4
RETAIL = gp.RETAIL                      # "other books having followed" counts these
SAME = 1e-9                             # two equal prices can differ by rounding once converted
ON = ["game_id", "market"]


def read_times(kickoff: pd.Series) -> pd.DataFrame:
    """When each game is read: noon Eastern on its day, or 2 hours before a kickoff at or before noon."""
    noon = (kickoff.dt.tz_convert(ZONE).dt.normalize().dt.tz_localize(None) + NOON).dt.tz_localize(ZONE).dt.tz_convert("UTC")
    early = kickoff <= noon
    return pd.DataFrame({"ask": noon.where(~early, kickoff - BEFORE_EARLY), "early": early})


def fair_quotes(q: pd.DataFrame) -> pd.DataFrame:
    return q.assign(p=gp.fair(q["d1"], q["d2"])).dropna(subset=["p"]).drop_duplicates([*ON, "book", "at"])


def known_by(q: pd.DataFrame, ask: pd.Series) -> pd.DataFrame:
    """Everything stored at or before each game's reading time. The functions below see nothing else."""
    return q[q["at"] <= q["game_id"].map(ask)]


def moved_to(conv: gp.Converter, d: pd.DataFrame, line: pd.Series) -> pd.Series:
    """Each row's chance at `line`. Rows are grouped by market because each has its own table."""
    out = pd.Series(np.nan, d.index)
    for market, m in d.groupby("market"):
        out[m.index] = chance(conv, market, m["point"], m["p"], line[m.index])
    return out


def leans(known: pd.DataFrame, ask: pd.Series, conv: gp.Converter) -> pd.DataFrame:
    """One row per game and market with a usable noon look: Pinnacle then, its move since the first stored price, and whether the side ever flipped.

    `move` is in side 1's chance, 0 when there is no lean."""
    pin = known[known["book"] == "pinnacle"].sort_values([*ON, "at"], kind="stable").reset_index(drop=True)
    noon = pin.drop_duplicates(ON, keep="last")
    noon = noon[(noon["game_id"].map(ask) - noon["at"] <= gp.FRESH) & (noon["at"] - noon["updated"] <= gp.FRESH)]
    noon = noon[[*ON, "at", "commence", "point", "p"]]
    path = pin[[*ON, "at", "point", "p"]].merge(noon[[*ON, "point"]].rename(columns={"point": "line"}), on=ON)
    path["here"] = moved_to(conv, path, path["line"])
    by = path.groupby(ON, sort=False)
    gap = path["here"] - by["here"].transform("first")
    path["lean"] = np.where(gap.abs() <= SAME, 0.0, np.sign(gap))
    path["gap"] = gap.where(path["lean"] != 0, 0.0)
    g = by.agg(first_at=("at", "first"), move=("gap", "last"), looks=("at", "size"), up=("lean", "max"), down=("lean", "min")).reset_index()
    g["steady"] = np.where(g["move"] > 0, g["down"] >= 0, g["up"] <= 0) & (g["move"] != 0)
    return noon.merge(g.drop(columns=["up", "down"]), on=ON)


def followers(known: pd.DataFrame, looks: pd.DataFrame, conv: gp.Converter) -> pd.DataFrame:
    """How many retail books moved up and down since their own first stored price, by the noon look, at Pinnacle's line then."""
    r = known[known["book"].isin(RETAIL)].sort_values([*ON, "book", "at"], kind="stable")
    keys = [*ON, "book"]
    first = r.drop_duplicates(keys)[[*keys, "point", "p"]]
    now = r.merge(looks[[*ON, "at", "point"]].rename(columns={"point": "line"}), on=[*ON, "at"])
    now = now[now["at"] - now["updated"] <= gp.FRESH].drop_duplicates(keys)[[*keys, "point", "p", "line"]].reset_index(drop=True)
    then = now[[*keys, "line"]].merge(first, on=keys)
    d = moved_to(conv, now, now["line"]) - moved_to(conv, then, then["line"])
    return now.assign(ups=d > SAME, downs=d < -SAME).groupby(ON)[["ups", "downs"]].sum().reset_index()


def best_prices(known: pd.DataFrame, looks: pd.DataFrame, conv: gp.Converter) -> tuple[pd.DataFrame, int]:
    """Both sides of every noon look at the best of Jack's five books, and how many prices looked like errors."""
    at = known.merge(looks[[*ON, "at"]], on=[*ON, "at"])
    r = gp.with_pinnacle(at[at["book"].isin([*MINE, "pinnacle"])].drop(columns="p"), conv)
    r = r[r["book"].isin(MINE) & (r["at"] - r["updated"] <= gp.FRESH) & ((r["point"] - r["point_pin"]).abs() <= gp.MAX_FROM_PINNACLE)]
    errors = int((r["value"] > gp.MAX_VALUE).sum())
    r = r[r["value"] <= gp.MAX_VALUE].sort_values(["value", "book"], ascending=[False, True], kind="stable").drop_duplicates(gp.KEYS)
    return r[[*ON, "at", "commence", "book", "point", "side1", "decimal", "value", "gap", "p"]].reset_index(drop=True), errors


def sides(q: pd.DataFrame, ask: pd.Series, conv: gp.Converter) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """(both sides at each noon look with its lean, the looks themselves, errors passed over)."""
    known = known_by(fair_quotes(q), ask)
    looks = leans(known, ask, conv)
    looks = looks.merge(followers(known, looks, conv), on=ON, how="left").fillna({"ups": 0, "downs": 0})
    best, errors = best_prices(known, looks, conv)
    s = best.merge(looks[[*ON, "first_at", "move", "looks", "steady", "ups", "downs"]], on=ON)
    s["leaned"] = (s["move"] != 0) & (s["side1"] == (s["move"] > 0))
    s["followed"] = np.where(s["move"] > 0, s["ups"], s["downs"]).astype(int)
    return s.drop(columns=["ups", "downs"]), looks, errors


def dealt(s: pd.DataFrame, col: str, draws: int = 1000, seed: int = gp.SEED) -> tuple[float, float, float, float, int]:
    """Lean directions dealt to the wrong games, within market and season. (true mean, mean of deals, 2.5% and 97.5% of deals, bets), on
    games where both sides had a price and a close."""
    w = s[s["steady"]].pivot_table(index=["season", "market", "game_id"], columns="side1", values=col).dropna()
    true = s[s["steady"] & s["leaned"]].set_index(["season", "market", "game_id"])["side1"].reindex(w.index).to_numpy(bool)
    one, two = w[True].to_numpy(float), w[False].to_numpy(float)
    groups = [g.to_numpy() for _, g in pd.Series(range(len(w))).groupby([w.index.get_level_values("season"), w.index.get_level_values("market")])]
    rng, got = np.random.default_rng(seed), []
    for _ in range(draws):
        side = true.copy()
        for g in groups:
            side[g] = true[rng.permutation(g)]
        got.append(np.where(side, one, two).mean())
    return float(np.where(true, one, two).mean()), float(np.mean(got)), *map(float, np.quantile(got, [0.025, 0.975])), len(w)
