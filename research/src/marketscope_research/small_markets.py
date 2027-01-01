"""MS-127: smaller markets priced better than Pinnacle (Addendum AO, merged before results were read). Pure functions.

One row per quote pair. `who` is the player or team ('' for game markets); `one`/`two` are the prices of side 1 and side 2.
Side 1 is over, yes or home; for spreads `line` is the home spread.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .good_prices import fair
from .props import name_key
from .props_v2 import ALIASES, FRESH, MAX_EDGE, MAX_MARGIN

MINE = ("draftkings", "fanduel", "betmgm", "williamhill_us", "hardrockbet")
US = (*MINE, "betrivers", "espnbet")
SHARP = "pinnacle"
GROUPS = {"player_reception_longest": "longest", "player_anytime_td": "touchdown", "team_totals": "team", "h2h_h1": "half",
          "spreads_h1": "half", "totals_h1": "half", "alternate_spreads": "alternate", "alternate_totals": "alternate"}
PLAYERS = ("player_reception_longest", "player_anytime_td")
SPREADS = ("spreads_h1", "alternate_spreads")
FIRST = {"OVER": True, "YES": True, "HOME": True, "UNDER": False, "NO": False, "AWAY": False}
HOURS = {"longest": (48.0, 24.0, 12.0, 6.0, 1.5, 0.25), "touchdown": (48.0, 24.0, 12.0, 6.0, 1.5, 0.25), "team": (24.0, 6.0, 0.25),
         "half": (24.0, 6.0, 0.25), "alternate": (24.0, 6.0, 0.25)}
LEAST, MOST, MOST_TD = 1.5, 3.0, 5.0
ON = ["game_id", "h", "market", "who", "line"]
ONCE = ["game_id", "market", "who", "side1"]


def quotes(d: pd.DataFrame, kickoff: pd.Series, groups: dict[str, str] = GROUPS, players: tuple[str, ...] = PLAYERS,
           hours: dict[str, tuple[float, ...]] = HOURS, keep: tuple[str, ...] = ()) -> pd.DataFrame:
    """One row per side, book and exact line. A lone side is kept: only Pinnacle needs both.

    `groups`, `players`, `hours` and `keep` (extra columns) let another study read more markets; the defaults are Addendum AO's."""
    d = d[d["market"].isin(list(groups)) & (d["at"] - d["updated"] <= FRESH)]
    d = d.astype({c: "str" for c in ("game_id", "book", "market", "side")}).assign(player=d["player"].astype(object).where(d["player"].notna(), ""))
    lead = ((d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)).to_numpy(float)
    d["group"], h = d["market"].map(groups), np.full(len(d), np.nan)
    for g, asked in hours.items():
        here, asked = (d["group"] == g).to_numpy(), np.array(asked)
        near = np.abs(lead[here][:, None] - asked[None, :]).argmin(axis=1)
        h[here] = np.where(np.abs(lead[here] - asked[near]) <= 0.5, asked[near], np.nan)
    d = d.assign(h=h)[~np.isnan(h) & (lead > 0)]
    keys = {n: ALIASES.get(name_key(n), name_key(n)) for n in d["player"].unique()}
    d["who"] = np.where(d["market"].isin(players), d["player"].map(keys), d["player"])
    d["side1"] = d["side"].map(FIRST).astype(bool)
    flip = np.where(d["market"].isin(SPREADS) & ~d["side1"], -1.0, 1.0)
    d["line"] = d["point"].fillna(0.0).astype(float) * flip + 0.0  # + 0.0 turns -0.0 into 0.0
    d["price"] = d["price"].astype(float)
    return d[["game_id", "group", "h", "market", "who", "line", "side1", "book", "price", *keep]].drop_duplicates([*ON, "side1", "book"], keep="last")


def sharp(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's P(side 1), where it posts both sides with a sane margin."""
    p = q[q["book"] == SHARP]
    w = p[p["side1"]].set_index(ON)["price"].rename("one").to_frame().join(p[~p["side1"]].set_index(ON)["price"].rename("two"), how="inner")
    margin = 1 / w["one"] + 1 / w["two"] - 1
    w = w[(margin > 0) & (margin <= MAX_MARGIN)]
    return w.assign(p=fair(w["one"], w["two"]))["p"].reset_index()


def better(q: pd.DataFrame, least: float, books: tuple[str, ...] = MINE) -> pd.DataFrame:
    """The first look at which a price is worth `least` at Pinnacle's price; the best one then."""
    s = q[q["book"].isin(books)].merge(sharp(q), on=ON)
    s = s[s["price"].between(LEAST - 1e-6, np.where(s["group"] == "touchdown", MOST_TD, MOST) + 1e-6)]
    s["claimed"] = np.where(s["side1"], s["p"], 1 - s["p"]) * s["price"] - 1
    s = s[s["claimed"].between(least, MAX_EDGE)].sort_values(["h", "claimed", "book", "line"], ascending=[False, False, True, True], kind="stable")
    return s.drop_duplicates(ONCE).drop(columns="p").reset_index(drop=True)


def settle(b: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame) -> pd.DataFrame:
    """Adds the actual profit `real` and, for bets before the last look, `value` at Pinnacle's price then.

    actual: game_id, market, who, result. A result is compared with the line: over or yes above it, home margin + spread above 0."""
    last = sharp(q)
    last = last[last["h"] == 0.25].drop(columns="h").rename(columns={"p": "close"})
    b = b.merge(actual, on=["game_id", "market", "who"], how="left").merge(last, on=["game_id", "market", "who", "line"], how="left")
    beat = np.select([b["market"].isin(SPREADS), b["market"].isin(["h2h_h1"]), b["market"] == "player_anytime_td"],
                     [b["result"] + b["line"], b["result"], b["result"] - 0.5], b["result"] - b["line"])
    beat = np.where(b["side1"], beat, -beat)
    b["real"] = np.select([np.isnan(beat), beat > 0, beat < 0], [np.nan, b["price"] - 1, -1.0], 0.0)
    b["value"] = np.where(b["h"] > 0.25, np.where(b["side1"], b["close"], 1 - b["close"]) * b["price"] - 1, np.nan)
    return b


def results(pbp: pd.DataFrame, games: pd.DataFrame, played: pd.DataFrame, teams: dict[str, str]) -> pd.DataFrame:
    """Every market's result per game and player or team.

    pbp: nflverse plays. games: game_id, home_team, away_team, home_score, away_score. played: game_id, player_id, key for
    everyone with an offensive snap (one row per name in a game). teams: abbreviation -> the provider's team name."""
    out = []
    half = pbp[pbp["qtr"] <= 2].groupby("game_id")[["total_home_score", "total_away_score"]].max()
    margin, total = half["total_home_score"] - half["total_away_score"], half["total_home_score"] + half["total_away_score"]
    for market, r in (("spreads_h1", margin), ("h2h_h1", margin), ("totals_h1", total)):
        out.append(pd.DataFrame({"game_id": half.index, "market": market, "who": "", "result": r.to_numpy(float)}))
    for market, r in (("alternate_spreads", games["home_score"] - games["away_score"]), ("alternate_totals", games["home_score"] + games["away_score"])):
        out.append(pd.DataFrame({"game_id": games["game_id"], "market": market, "who": "", "result": r.to_numpy(float)}))
    for side in ("home", "away"):
        out.append(pd.DataFrame({"game_id": games["game_id"], "market": "team_totals", "who": games[f"{side}_team"].map(teams), "result": games[f"{side}_score"].to_numpy(float)}))
    catches = pbp[(pbp["complete_pass"] == 1) & pbp["receiver_player_id"].notna()]
    long = catches.groupby(["game_id", "receiver_player_id"])["receiving_yards"].max()
    tds = pbp[(pbp["touchdown"] == 1) & pbp["td_player_id"].notna()].groupby(["game_id", "td_player_id"]).size()
    who = pd.MultiIndex.from_frame(played[["game_id", "player_id"]])
    for market, r in (("player_reception_longest", long), ("player_anytime_td", tds)):
        out.append(pd.DataFrame({"game_id": played["game_id"], "market": market, "who": played["key"], "result": r.reindex(who).fillna(0).to_numpy(float)}))
    return pd.concat(out, ignore_index=True)
