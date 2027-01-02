"""MS-187: what losing a sportsbook costs, books moving against Pinnacle, the opening kickoff, and player roles (Addendum BW). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.limits_and_kickoff --out reports/limits-and-kickoff.md

Exploratory, on seasons other tests have opened. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import good_prices as gp
from . import player_data as data
from . import player_features as pf
from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from . import run_real_value as rr
from . import run_touchdown_prices as rt
from . import touchdown_prices as td
from .data import connect
from .football_studies import RESAMPLES, SEED
from .lake import theoddsapi as api
from .props_v2 import player_key
from .run_early_totals import table
from .run_props_v2 import BOOKS, boot, pct
from .run_small_markets import SEASONS, load
from .small_markets import MINE

MOVE = 0.005
ROOM = (0.01, 0.005)
GAMES, PRIOR = 16, 4.0
LIKELY = 0.60
KICKOFFS = tuple(range(2016, 2025))
MARKETS = {"h2h": "Moneylines", "spreads": "Spreads", "totals": "Totals"}


# --- A. losing a book -----------------------------------------------------------------------------------------------------

def book_sets() -> list[tuple[str, tuple[str, ...]]]:
    name = lambda b: BOOKS.get(b, b)  # noqa: E731
    return [("**All five**", MINE), *((f"Without {name(b)}", tuple(x for x in MINE if x != b)) for b in MINE), *((f"Only {name(b)}", (b,)) for b in MINE)]


def room(a: pd.DataFrame, s: pd.DataFrame, least: float) -> float:
    """The share of alerts where a second book had the same side at `least` or more, at the same snapshot."""
    on = [*gp.KEYS, "at"]
    n = s[s["value"] >= least].groupby(on)["book"].nunique()
    return float((n.reindex(pd.MultiIndex.from_frame(a[on])).fillna(0).to_numpy() >= 2).mean())


# --- B. a book moving against Pinnacle --------------------------------------------------------------------------------------

def moves(s: pd.DataFrame, least: float = MOVE) -> pd.Series:
    """Which of the two moved in the last 15 minutes, as seen from our side of the bet."""
    x = rv.signals(s)
    sign = np.where(s["side1"], 1.0, -1.0)
    pin, own = x["pin15"].to_numpy() * sign, x["own15"].to_numpy() * sign
    toward, away = pin >= least - 1e-12, own <= -least + 1e-12
    still = np.abs(own) < least - 1e-12
    return pd.Series(np.select([toward & away, toward & still, away & ~toward], ["both", "pinnacle", "book"], "neither"), s.index)


# --- C. the opening kickoff -------------------------------------------------------------------------------------------------

def logit(p):
    p = np.asarray(p, float)
    return np.log(p / (1 - p))


def receive_forecast(g: pd.DataFrame, games: int = GAMES, prior: float = PRIOR) -> np.ndarray:
    """g: date order, home, away, home_received. The home team's chance of receiving, from each team's earlier games only."""
    past: dict[str, list[float]] = {}
    out = []
    for home, away, got in zip(g["home"], g["away"], g["home_received"]):
        share = [(sum(past.get(t, [])[-games:]) + 0.5 * prior) / (len(past.get(t, [])[-games:]) + prior) for t in (home, away)]
        out.append(1 / (1 + np.exp(-(logit(share[0]) - logit(share[1])))))
        past.setdefault(home, []).append(float(got))
        past.setdefault(away, []).append(1.0 - float(got))
    return np.array(out)


def openings() -> pd.DataFrame:
    """One row per game: who received the opening kickoff, which team scored the first touchdown, and the closing spread (home favored is positive)."""
    cols = ["game_id", "play_id", "game_date", "season_type", "home_team", "away_team", "home_opening_kickoff", "spread_line", "touchdown", "td_team"]
    with ThreadPoolExecutor(4) as pool:
        d = pd.concat(pool.map(lambda y: pd.read_parquet(data.directory() / f"play_by_play_{y}.parquet", columns=cols), KICKOFFS), ignore_index=True)
    g = d.drop_duplicates("game_id")[["game_id", "game_date", "season_type", "home_team", "away_team", "home_opening_kickoff", "spread_line"]]
    first = d[(d["touchdown"] == 1) & d["td_team"].notna()].sort_values(["game_id", "play_id"]).drop_duplicates("game_id").set_index("game_id")["td_team"]
    g = g.dropna(subset=["home_opening_kickoff"]).rename(columns={"home_team": "home", "away_team": "away", "home_opening_kickoff": "home_received"})
    g = g.sort_values(["game_date", "game_id"]).reset_index(drop=True)
    scorer = g["game_id"].map(first)
    return g.assign(season=g["game_id"].str[:4].astype(int), home_first=np.where(scorer.isna(), np.nan, (scorer == g["home"]).astype(float)), p=receive_forecast(g))


def first_score_fit(g: pd.DataFrame) -> tuple[float, float, float]:
    """The receiving team's chance of the first touchdown in an even game, with a 95% interval from resampled games."""
    d = g.dropna(subset=["home_first", "spread_line"])
    x = np.column_stack([np.where(d["home_received"] == 1, 1.0, -1.0), d["spread_line"] / 7, np.ones(len(d))])
    y = d["home_first"].to_numpy()

    def fit(w: np.ndarray) -> float:
        b = np.zeros(3)
        for _ in range(8):  # Newton's method
            p = 1 / (1 + np.exp(-x @ b))
            b = b + np.linalg.solve((x * (w * p * (1 - p))[:, None]).T @ x + 1e-6 * np.eye(3), x.T @ (w * (y - p)))
        return 1 / (1 + np.exp(-b[0]))

    rng = np.random.default_rng(SEED)
    draws = [fit(np.bincount(rng.integers(0, len(y), len(y)), minlength=len(y)).astype(float)) for _ in range(1000)]
    return fit(np.ones(len(y))), float(np.quantile(draws, 0.025)), float(np.quantile(draws, 0.975))


# --- C3 and D. real touchdown prices ----------------------------------------------------------------------------------------

def people() -> pd.DataFrame:
    """Everyone with an offensive snap: game_id, player_id, key, team, position."""
    snaps = data.read("snaps", SEASONS)
    snaps["player"] = snaps["player"].map(player_key)
    d = pf.played(data.read("stats", SEASONS), snaps)
    return d[["game_id", "player_id", "key", "team", "position"]].drop_duplicates(["game_id", "key"], keep=False)


def held_out(q: pd.DataFrame, total: pd.DataFrame, actual: pd.DataFrame, per_point: pd.Series) -> dict[str, pd.DataFrame]:
    """MS-134's estimates, each season's fitted on the other one."""
    out: dict[str, list] = {"any": [], "share": []}
    for train, test in (SEASONS, SEASONS[::-1]):
        got, _ = rt.estimates(q, total, actual, per_point[train], (train,))
        for k in out:
            out[k].append(got[k][got[k]["game_id"].str[:4] == str(test)][["game_id", "h", "who", "p"]])
    return {k: pd.concat(v, ignore_index=True) for k, v in out.items()}


def roles(fair: pd.DataFrame, who: pd.DataFrame) -> pd.DataFrame:
    """Adds `role`: first, second, or third and lower of his team's backs or receivers, by Pinnacle's chance at each look."""
    d = fair.merge(who.rename(columns={"key": "who"})[["game_id", "who", "team", "position"]], on=["game_id", "who"])
    d["position"] = d["position"].replace({"HB": "RB", "FB": "RB"})
    d = d[d["position"].isin(["RB", "WR", "TE"])].copy()
    n = d.groupby(["game_id", "h", "team", "position"])["p"].rank(ascending=False, method="first").clip(upper=3).astype(int)
    words = {1: "first", 2: "second", 3: "third or lower"}
    d["role"] = np.where(d["position"] == "TE", "Tight ends", d["position"].map({"RB": "Back", "WR": "Receiver"}).fillna("") + ", " + n.map(words))
    return d


def ratio_text(b) -> str:
    return "–" if b is None else f"{b.value:.2f} ({b.low:.2f} to {b.high:.2f})"


def ratio_gap(d: pd.DataFrame, a: pd.Series, b: pd.Series, hit: str) -> str:
    """Touchdowns ÷ expected in group a less the same in group b, resampling games."""
    parts = [d.assign(x=d[hit] * m, e=d["p"] * m).groupby("game_id")[["x", "e"]].sum() for m in (a, b)]
    g = parts[0].join(parts[1], lsuffix="1", rsuffix="2", how="outer").fillna(0).to_numpy(float)
    f = lambda s: s[..., 0] / s[..., 1] - s[..., 2] / s[..., 3]  # noqa: E731
    draws = g[np.random.default_rng(SEED).integers(0, len(g), (RESAMPLES, len(g)))].sum(axis=1)
    low, high = np.quantile(f(draws), [0.025, 0.975])
    return f"{f(g.sum(axis=0)):+.2f} ({low:+.2f} to {high:+.2f})"


def sides(d: pd.DataFrame, g: pd.DataFrame, who: pd.DataFrame) -> pd.DataFrame:
    """Adds `likely`, the chance the player's team receives the opening kickoff, and `received`, whether it did."""
    if "team" not in d:
        d = d.merge(who.rename(columns={"key": "who"})[["game_id", "who", "team"]], on=["game_id", "who"])
    d = d.merge(g[["game_id", "home", "p", "home_received"]].rename(columns={"p": "home_p"}), on="game_id")
    home = d["team"] == d["home"]
    return d.assign(likely=np.where(home, d["home_p"], 1 - d["home_p"]), received=np.where(home, d["home_received"], 1 - d["home_received"]) == 1)


def groups(d: pd.DataFrame) -> list[tuple[str, pd.Series]]:
    return [("Forecast to receive (60% or more)", d["likely"] >= LIKELY), ("In between", d["likely"].between(1 - LIKELY, LIKELY, inclusive="neither")),
            ("Forecast to kick (40% or less)", d["likely"] <= 1 - LIKELY)]


def after_toss(last: pd.DataFrame) -> pd.DataFrame:
    """Fair first-touchdown chances once the toss is known: each season's ratios come from the other one (Amendment 1)."""
    out = []
    for train, test in (SEASONS, SEASONS[::-1]):
        old, new = (last[last["game_id"].str[:4] == str(y)] for y in (train, test))
        r = {k: x["first"].sum() / x["p"].sum() for k, x in old.groupby("received")}
        out.append(new.assign(p=new["p"] * new["received"].map(r).astype(float)))
    return pd.concat(out, ignore_index=True)


def by_season(d: pd.DataFrame, f) -> list[str]:
    return [f(d[d["game_id"].str[:4] == str(y)]) for y in SEASONS]


# --- the report ---------------------------------------------------------------------------------------------------------------

def value_part(games: pd.DataFrame) -> list[str]:
    c = rr.cross_fitted(rr.seasons(rr.OPENED, games), games.set_index("game_id")[["margin", "points"]])
    live = pd.concat([c[y].assign(value=rv.predict(c[y], rv.fit_second(pd.concat([c[o] for o in rr.OPENED if o < y])))) for y in rr.TESTED], ignore_index=True)
    a = rv.alerts(live)
    rows = []
    for name, books in book_sets():
        x = rv.alerts(live[live["book"].isin(books)])
        units = x["converted"].sum()
        rows.append([name, len(x), f"{units:+.2f}", rg.show(rg.interval(x, "converted"))])
    spread_out = ", ".join(f"{100 * room(a, live, t):.0f}% at {100 * t:g}% or more" for t in ROOM)
    beat = [[n, int(x["converted"].notna().sum()), f"{100 * (x['converted'].dropna() > 0).mean():.0f}%"]
            for n, x in [("**All alerts**", a), *((MARKETS[m], a[a["market"] == m]) for m in MARKETS)]]

    every = pd.concat([c[y].assign(value=rv.predict(c[y], rv.fit_second(pd.concat([c[o] for o in rr.OPENED if o != y])))) for y in rr.OPENED], ignore_index=True)
    every = every.assign(group=moves(every), extra=every["converted"] - every["value"])
    first = every.sort_values(["at", "value", "book"], ascending=[True, False, True], kind="stable").drop_duplicates([*gp.KEYS, "group"])
    words = {"both": "Pinnacle moved toward our side, the book away from it", "pinnacle": "Pinnacle moved toward our side, the book didn't move",
             "book": "Only the book moved, away from our side", "neither": "Neither"}
    against = []
    for k, n in words.items():
        x = first[first["group"] == k]
        against.append([n, len(x), f"{100 * x['value'].mean():+.2f}%", rg.show(rg.interval(x, "converted")), rg.show(rg.interval(x, "extra"))])
    return ["## A. What losing a sportsbook costs", "", "The live rule's alerts on 2023–24, two seasons together, at Jack's five books.", "",
            table(["Books", "Alerts", "Total value, units", "Value each"], rows), "",
            f"**Room to spread out:** when an alert appeared, a second book had the same side {spread_out}.", "",
            "**What a book sees:** the share of alerts that beat Pinnacle's last price.", "", table(["Alerts", "With a close", "Beat it"], beat), "",
            "## B. Books moving against Pinnacle", "", "Prices the rule's first step calls 0.5% good or better, 2020–24. The last column is value the rule doesn't already predict.", "",
            table(["Last 15 minutes", "Prices", "Predicted value", "Value at the close", "Beyond the prediction"], against), ""]


def kickoff_part(g: pd.DataFrame, q: pd.DataFrame, fair: dict[str, pd.DataFrame], actual: pd.DataFrame, who: pd.DataFrame) -> list[str]:
    t = g[(g["season"] >= 2018) & (g["season_type"] == "REG")]
    y, p = t["home_received"].to_numpy(float), t["p"].to_numpy()
    gain = boot(t.assign(gain=td.loss(0.5, y) - td.loss(p, y)), "gain")
    best = np.maximum(p, 1 - p)
    right = np.where(p >= 0.5, y, 1 - y)
    sure = [[f"{100 * c:.0f}% or more", int((best >= c).sum()), f"{100 * (best >= c).mean():.0f}%", f"{100 * best[best >= c].mean():.0f}%", f"{100 * right[best >= c].mean():.0f}%"] for c in (0.5, 0.6, 0.7)]
    even, low, high = first_score_fit(g)

    last = sides(fair["share"][fair["share"]["h"] == td.LAST].merge(actual, on=["game_id", "who"]), g, who)
    show = lambda m: [f"{int(m.sum()):,}", ratio_text(td.ratio(last[m], "p", "first")), *by_season(last[m], lambda x: ratio_text(td.ratio(x, "p", "first")))]  # noqa: E731
    did = [("Team received (hindsight)", last["received"]), ("Team kicked off (hindsight)", ~last["received"])]
    ratios = [[n, *show(m)] for n, m in [*groups(last), *did]]
    gaps = [["Forecast to receive, less forecast to kick", ratio_gap(last, groups(last)[0][1], groups(last)[2][1], "first")],
            ["Received, less kicked (hindsight)", ratio_gap(last, last["received"], ~last["received"], "first")]]

    money = []
    for label, kw in (("Every listed player", {"least": -1.0, "most": 99.0, "max_price": 1e9}), ("Worth 5% to 30% (MS-134)", {})):
        b = sides(td.settle(td.bets(q, "first", fair["share"], **kw), actual, "first"), g, who)
        money += [[label, n, *by_season(b[m], lambda x: pct(boot(x, "real"))), pct(boot(b[m], "real")), int(b.loc[m, "real"].notna().sum())] for n, m in groups(b)]
    at_last = {"15 minutes before, toss unknown": last, "Same prices, toss known": after_toss(last)}
    toss = []
    for label, f in at_last.items():
        b = td.settle(td.bets(q, "first", f[td.KEY + ["p"]]), actual, "first").merge(last[["game_id", "who", "received"]], on=["game_id", "who"])
        for n, m in (("All", b["received"].notna()), ("Team received", b["received"]), ("Team kicked off", ~b["received"])):
            x = b[m].dropna(subset=["real"])
            toss.append([label, n, len(x), f"{100 * x['claimed'].mean():+.1f}%" if len(x) else "–", *by_season(x, lambda z: pct(boot(z, "real"))), pct(boot(x, "real"))])
    return ["## C. Who gets the ball first", "", f"**Can it be predicted?** {len(t):,} regular-season games, 2018–24. Log loss gained over a coin toss: {gain.value:+.4f} ({gain.low:+.4f} to {gain.high:+.4f}).", "",
            table(["Forecast for the likelier team", "Games", "Share of games", "Said", "Happened"], sure), "",
            f"**Does it matter?** In an even game, the team that receives scores the first touchdown {100 * even:.1f}% of the time ({100 * low:.1f} to {100 * high:.1f}), 2016–24.", "",
            "**Do first-touchdown prices know?** First touchdowns ÷ what Pinnacle-based fair prices expected, 15 minutes before kickoff:", "",
            table(["Player's team", "Players", "Both seasons", "2023", "2024"], ratios), "", table(["Difference", "Both seasons"], gaps), "",
            "**Profit** at the best of five books, first look:", "", table(["Players", "Team", "2023", "2024", "Both", "Bets"], money), "",
            "**If you could bet after the coin toss** (Amendment 1, added after seeing the tables above). Worth 5% to 30% at the best of five books. It assumes the price of 15 minutes before kickoff is still there, which this data can't show.", "",
            table(["Prices", "Side", "Bets", "Value expected", "Profit, 2023", "Profit, 2024", "Both"], toss), ""]


def role_part(q: pd.DataFrame, fair: pd.DataFrame, actual: pd.DataFrame, who: pd.DataFrame) -> list[str]:
    f = roles(fair, who)
    last = f[f["h"] == td.LAST].merge(actual, on=["game_id", "who"])
    b = td.settle(td.bets(q, "any", fair, least=-1.0, most=99.0, max_price=1e9), actual, "any").merge(f[[*td.KEY, "role"]], on=td.KEY)
    rows = []
    for r in sorted(f["role"].unique()):
        x, m = last[last["role"] == r], b[b["role"] == r]
        rows.append([r, f"{len(x):,}", ratio_text(td.ratio(x, "p", "any")), *by_season(m, lambda z: pct(boot(z, "real"))), pct(boot(m, "real"))])
    return ["## D. Player roles in anytime-touchdown prices", "", "Touchdowns ÷ what Pinnacle expected, then profit on every listed player at the best of five books, first look.", "",
            table(["Role", "Players", "Touchdowns ÷ expected", "Profit, 2023", "Profit, 2024", "Both"], rows), ""]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, recent = rg.load_games(conn, 2003, rr.OPENED[-1]), load(conn)[0]
    kickoff = recent.set_index("game_id")["kickoff"]
    q = pd.concat([td.quotes(api.load(p, SEASONS), kickoff) for p in ("props", "touchdowns")], ignore_index=True)
    who, pbp, g = people(), data.plays(SEASONS), openings()
    actual = td.outcomes(pbp, who)
    points = (recent["home_score"] + recent["away_score"]).groupby(recent["season"]).sum()
    scored = pbp[pbp["touchdown"] == 1].groupby(pbp["game_id"].str[:4].astype(int)).size()
    fair = held_out(q, rt.totals(kickoff), actual, scored / points)
    commit = provenance.git_state(ft.REPO)[0]
    L = ["# Book limits, opposite moves and the opening kickoff (MS-187)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.limits_and_kickoff`._", "",
         "Rules: `research/PREREGISTRATION.md`, Addendum BW. **Exploratory, on opened seasons: nothing here is a claim. Analysis, not betting advice.** 95% intervals, resampling games.", "",
         *value_part(games), *kickoff_part(g, q, fair, actual, who), *role_part(q, fair["any"], actual, who),
         "_Plays, stats and closing spreads: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    text = "\n".join(L)
    if args.out:
        args.out.write_text(text)
        provenance.write_run_record(args.out, provenance.run_record("ms187-limits-and-kickoff", inputs=[
            {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api props and touchdowns", "rows": len(q)}, {"table": "nflverse games with an opening kickoff", "rows": len(g)}]))
    print(text)


if __name__ == "__main__":
    main()
