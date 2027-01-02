"""MS-186: which book to trust on player stats, 2023-24 (research/PREREGISTRATION.md Addendum BV). Exploratory: no claim.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.prop_yardstick --out reports/prop-yardstick.md

Every player-stat rule here measures a price against Pinnacle. This asks whether FanDuel, or the two together, would be a better measure.
Read-only. Analysis of historical prices, not betting advice; the report carries no prices.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import props_v2 as pv
from . import provenance
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_model import logit
from .run_props_v2 import BOOKS, NAMES, SEASONS, football, load_games, num, pct

REPO = Path(__file__).resolve().parents[3]
PIN, FD = "pinnacle", "fanduel"
OTHERS = (*pv.RETAIL, "betonlineag")
LABEL = {**BOOKS, "pinnacle": "Pinnacle", "betonlineag": "BetOnline"}
BUY = ("draftkings", "betmgm", "williamhill_us", "hardrockbet")
LEAST = 0.02
MOVE, WINDOW, CROWD = 0.01, 30, 4  # a move: one point within half an hour, at four books or more
ID = ["game_id", "key", "stat", "line"]
DRAWS, SEED = 5000, 2026


def expit(x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-x))


def wide(q: pd.DataFrame) -> pd.DataFrame:
    """One row per prop, line and look; one column of no-vig P(over) per book."""
    on = [*ID, "h"]
    return q.drop_duplicates([*on, "book"]).pivot(index=on, columns="book", values="p").reset_index()


def log_loss(p: np.ndarray, won: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return -np.where(won, np.log(p), np.log(1 - p))


def closer(w: pd.DataFrame, a: str, b: str = PIN) -> pd.DataFrame:
    """Rows both price, with a result: log loss of `a` less `b`, in thousandths (below zero: `a` was closer)."""
    d = w.dropna(subset=[a, b, "actual"])
    d = d[d["actual"] != d["line"]]
    won = (d["actual"] > d["line"]).to_numpy()
    return d.assign(diff=1000 * (log_loss(d[a].to_numpy(), won) - log_loss(d[b].to_numpy(), won)))


def slope(x: np.ndarray, y: np.ndarray, games: np.ndarray) -> tuple[float, float, float]:
    """Slope through zero of y on x, resampling games."""
    g = pd.DataFrame({"g": games, "xy": x * y, "xx": x * x}).groupby("g").sum()
    xy, xx = g["xy"].to_numpy(), g["xx"].to_numpy()
    i = np.random.default_rng(SEED).integers(0, len(g), (DRAWS, len(g)))
    draws = xy[i].sum(axis=1) / xx[i].sum(axis=1)
    return float(xy.sum() / xx.sum()), *map(float, np.quantile(draws, [0.025, 0.975]))


def follows(w: pd.DataFrame, a: str, b: str = PIN) -> dict:
    """How much of the gap between two books each one closes by the next look, where both still post the line."""
    hours = sorted(w["h"].unique(), reverse=True)
    after = dict(zip(hours, hours[1:]))
    now = w.dropna(subset=[a, b])[[*ID, "h", a, b]]
    d = now.assign(next=now["h"].map(after)).merge(now.rename(columns={"h": "next", a: "a2", b: "b2"}), on=[*ID, "next"])
    gap, g = (d[b] - d[a]).to_numpy(), d["game_id"].to_numpy()
    return {"n": len(d), "a": slope(gap, (d["a2"] - d[a]).to_numpy(), g), "b": slope(-gap, (d["b2"] - d[b]).to_numpy(), g)}


def first_movers(w: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """The public chart's measure, on the 5-minute looks: when half the books had moved, which ones already had?"""
    books = [b for b in (PIN, *OTHERS) if b in w]
    counts = {b: [0, 0] for b in books}
    moves = 0
    for _, g in w.groupby(ID, sort=False):
        g = g.sort_values("h", ascending=False)
        m = (g["h"] * 60).round().to_numpy(int)
        x = g[books].to_numpy(float)
        t = 0
        while t < len(m) - 1:
            later = (m >= m[t] - WINDOW) & (m < m[t])
            if not later.any():  # the line was away for more than half an hour
                t += 1
                continue
            best = None
            for sign in (1, -1):
                change = sign * (x[later] - x[t])
                hit = change >= MOVE - 1e-9
                when = np.where(hit.any(axis=0), hit.argmax(axis=0), 10**6)
                here = ~np.isnan(x[t]) & (~np.isnan(x[later])).any(axis=0)
                movers = (when < 10**6).sum()
                if here.sum() >= CROWD and movers >= max(CROWD, int(np.ceil(here.sum() / 2))) and (best is None or movers > best[0]):
                    best = (movers, when, here)
            if best is None:
                t += 1
                continue
            _, when, here = best
            need = int(np.ceil(here.sum() / 2))
            half = np.sort(when[here])[need - 1]
            moves += 1
            for i, b in enumerate(books):
                if here[i]:
                    counts[b][1] += 1
                    counts[b][0] += int(when[i] <= half)
            t = int(np.flatnonzero(later)[-1]) + 1
    return pd.DataFrame([(b, a, n) for b, (a, n) in counts.items()], columns=["book", "moved", "priced"]), moves


def weight(d: pd.DataFrame, a: str, b: str = PIN) -> float:
    """The weight on `a`, in log odds, with the least log loss."""
    la, lb = logit(d[a].to_numpy()), logit(d[b].to_numpy())
    won = (d["actual"] > d["line"]).to_numpy()
    grid = np.arange(0, 1.0001, 0.05)
    return float(grid[np.argmin([log_loss(expit(k * la + (1 - k) * lb), won).mean() for k in grid])])


def bought(q: pd.DataFrame, w: pd.DataFrame, yard: str, books: tuple[str, ...] = BUY) -> pd.DataFrame:
    """The first price at `books` worth 2% to 10% by one yardstick, once per player, stat and side."""
    s = pd.concat([q[q["book"].isin(books)].assign(side=k, price=lambda x, k=k: x[k]) for k in ("over", "under")], ignore_index=True)
    s = s[s["price"].between(pv.LEAST - 1e-6, pv.MOST + 1e-6)][[*ID, "h", "book", "side", "price"]]
    s = s.merge(w[[*ID, "h", PIN, FD]].dropna(), on=[*ID, "h"])
    over = s["side"] == "over"
    worth = {b: np.where(over, s[b], 1 - s[b]) * s["price"] - 1 for b in (PIN, FD)}
    s["claimed"] = {"pinnacle": worth[PIN], "fanduel": worth[FD], "average": (worth[PIN] + worth[FD]) / 2, "both": np.minimum(worth[PIN], worth[FD])}[yard]
    s = s[s["claimed"].between(LEAST, pv.MAX_EDGE)].sort_values(["h", "claimed", "book"], ascending=[False, False, True], kind="stable")
    return s.drop_duplicates(["game_id", "key", "stat", "side"]).reset_index(drop=True)


def settled(b: pd.DataFrame, w: pd.DataFrame, actual: pd.DataFrame) -> pd.DataFrame:
    last = w[w["h"] == pv.HOURS[-1]].dropna(subset=[PIN, FD])
    b = b.merge(actual, on=["game_id", "key", "stat"], how="left").merge(last[ID].assign(close=(last[PIN] + last[FD]) / 2), on=ID, how="left")
    b["real"] = pv.profit(b["side"], b["line"], b["price"], b["actual"])
    b["value"] = np.where(b["h"] == pv.HOURS[-1], np.nan, np.where(b["side"] == "over", b["close"], 1 - b["close"]) * b["price"] - 1)
    return b.dropna(subset=["real"])


def boot(d: pd.DataFrame, col: str) -> evl.Boot | None:
    d = d.dropna(subset=[col])
    return evl.mean_bootstrap(d, col, "game_id") if d["game_id"].nunique() >= 10 else None


def share(x: tuple[float, float, float]) -> str:
    return f"{100 * x[0]:.0f}% ({100 * x[1]:.0f} to {100 * x[2]:.0f})"


def report(w: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, minute: pd.DataFrame, commit: str, now: str) -> str:
    season = w["game_id"].str[:4]
    out = ["# Which book to trust on player stats (MS-186)", "",
           f"Addendum BV, commit `{commit}`, {now}. **Exploratory, on 2023–24, which other tests have opened: nothing here is a claim. Analysis, not betting advice.** "
           "Every comparison is at the exact same line. 95% intervals resample games.", "", "## 1. Whose chances were closer to what happened?", "",
           "Log loss less Pinnacle's, in thousandths. Below zero: that book was closer than Pinnacle.", ""]
    rows = []
    for b in OTHERS:
        d = closer(w, b)
        rows.append([LABEL[b], len(d), num3(boot(d, "diff")), *[num3(boot(d[d["game_id"].str[:4] == str(y)], "diff")) for y in SEASONS]])
    out += [table(["Book", "Lines and looks", "Both seasons", *map(str, SEASONS)], rows), "", "FanDuel, by look and by stat:", ""]
    f = closer(w, FD)
    rows = [[f"{h:g} hours before", len(x), num3(boot(x, "diff"))] for h, x in sorted(f.groupby("h"), key=lambda t: -t[0])]
    rows += [[NAMES[s], len(x), num3(boot(x, "diff"))] for s, x in f.groupby("stat")]
    out += [table(["", "Lines", "FanDuel less Pinnacle"], rows), "", "## 2. Who follows whom?", "",
            "Of the gap between the two books, how much each closed by the next look. The one that closes less is leading.", ""]
    rows = []
    for b in OTHERS:
        x = follows(w, b)
        rows.append([LABEL[b], x["n"], share(x["a"]), share(x["b"])])
    out += [table(["Book", "Pairs", "It moved toward Pinnacle", "Pinnacle moved toward it"], rows), "", "## 3. Who moves first?", ""]
    m, n = first_movers(minute)
    m = m.assign(s=m["moved"] / m["priced"]).sort_values("s", ascending=False)
    out += [f"{n} moves in {minute['game_id'].nunique()} games of 2024, looked at every 5 minutes for the last three hours. Share of the time each book had already moved when half of them had.", "",
            table(["Book", "Already moved", "Moves it priced"], [[LABEL[r.book], f"{100 * r.s:.0f}%", r.priced] for r in m.itertuples()]), "", "## 4. Better together?", ""]
    d = w.dropna(subset=[PIN, FD, "actual"])
    d = d[d["actual"] != d["line"]]
    rows = []
    for fit, test in (SEASONS, SEASONS[::-1]):
        a, t = d[season.loc[d.index] == str(fit)], d[season.loc[d.index] == str(test)]
        k = weight(a, FD)
        for label, z in ((f"fitted on {fit}", k), ("half and half", 0.5)):
            mix = t.assign(mix=expit(z * logit(t[FD].to_numpy()) + (1 - z) * logit(t[PIN].to_numpy())))
            rows.append([f"{test}, {label}", f"{100 * z:.0f}%", num3(boot(closer(mix, "mix"), "diff"))])
    out += ["Log loss of the mix less Pinnacle's, in thousandths, on the season it wasn't fitted on.", "", table(["Season scored", "Weight on FanDuel", "Mix less Pinnacle"], rows), "", "## 5. Does it pay?", "",
            "First price at DraftKings, BetMGM, Caesars or Hard Rock worth 2% to 10% by each yardstick, only where Pinnacle and FanDuel both post the line.", ""]
    rows = []
    for yard, label in (("pinnacle", "Pinnacle"), ("fanduel", "FanDuel"), ("average", "The average of the two"), ("both", "Both agree")):
        b = settled(bought(q, w, yard), w, actual)
        rows.append([label, len(b), pct(boot(b, "real")), *[pct(boot(b[b["game_id"].str[:4] == str(y)], "real")) for y in SEASONS], pct(boot(b, "value"))])
    b = settled(bought(q, w, "pinnacle", (FD,)), w, actual)
    rows.append(["FanDuel's own prices, by Pinnacle", len(b), pct(boot(b, "real")), *[pct(boot(b[b["game_id"].str[:4] == str(y)], "real")) for y in SEASONS], pct(boot(b, "value"))])
    out += [table(["Yardstick", "Bets", "Profit per unit", *map(str, SEASONS), "Value at the last look"], rows), ""]
    return "\n".join(out)


def num3(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{b.value:+.2f} ({b.low:+.2f} to {b.high:+.2f})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pv.quotes(api.load("props", SEASONS), kickoff)
    minute = wide(pv.quotes(api.load("minutes", (2024,)), kickoff, api.MINUTE_HOURS))
    _, actual = football(games)
    w = wide(q).merge(actual, on=["game_id", "key", "stat"], how="left")
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(w, q, actual, minute, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))
    provenance.write_run_record(args.out, provenance.run_record("ms186-prop-yardstick", inputs=[{"table": "the-odds-api props", "rows": len(q)}]))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
