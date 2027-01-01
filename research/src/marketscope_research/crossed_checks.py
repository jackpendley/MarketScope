"""MS-174: is the value in crossed prices real? Checks on 2023-24 that can't change the rule (Addendum BM). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.crossed_checks --out reports/crossed-prices-checks.md

Stale or doubled Pinnacle prices, a few games or players, a last price that shares a snapshot with the bet, Pinnacle's prices dealt to the wrong games, and the
second calculation in `check_crossed`. Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import check_crossed as cc
from . import crossed as cr
from . import prop_gaps as pg
from . import provenance
from . import run_crossed as rc
from . import run_final_test as ft
from . import small_markets as sm
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table

DEALS, RANDOM = 20, 20_000
COMPARED = {"both": "Found by both", "only here": "Only in the second", "only in crossed.py": "Only in the first", "h differs": "A different look", "opposite differs": "A different Pinnacle price",
            "real differs": "A different result", "exact differs": "A different value", "line differs": "A different line", "price differs": "A different price", "book differs": "A different book"}


def dealt(q: pd.DataFrame, seed: int) -> pd.DataFrame:
    """The same quotes with each of Pinnacle's two-sided prices swapped for one at the same look, market and line in another game."""
    p = q[q["book"] == sm.SHARP]
    w = p[p["side1"]].merge(p[~p["side1"]][[*sm.ON, "price"]], on=sm.ON, suffixes=("", "_two"))
    w = w.assign(u=np.random.default_rng(seed).random(len(w))).sort_values(["h", "market", "line", "u"])
    s = w.groupby(["h", "market", "line"])[["game_id", "price", "price_two"]].shift(1)
    ok = s["game_id"].notna() & (s["game_id"] != w["game_id"])
    fake = pd.concat([w.assign(side1=k, price=s[c])[ok] for k, c in ((True, "price"), (False, "price_two"))])
    return pd.concat([q[q["book"] != sm.SHARP], fake[list(q)]], ignore_index=True)


def doubled(root: Path) -> pd.DataFrame:
    """Lines Pinnacle listed twice at two prices in one answer: game_id, h, market."""
    import duckdb

    files = cc.files([p for pull in ("props", "extra") for s in ft.OPENED for p in sorted((root / "raw" / pull / str(s)).glob("*.json.gz"))])
    db = duckdb.connect()
    db.execute(cc.MACROS)
    db.execute(cc.PRICES.format(files=files, answer=cc.ANSWER))
    return db.execute("""SELECT game AS game_id, h, market, coalesce(other.b, CASE WHEN market = 'team_totals' THEN o.description ELSE bare(o.description) END, '') AS who, abs(coalesce(o.point, 0)) AS size
        FROM price LEFT JOIN other ON other.a = bare(o.description) WHERE book = 'pinnacle' GROUP BY game, h, market, o."name", o.description, other.b, o.point HAVING count(DISTINCT o.price) > 1""").df().drop_duplicates()


def hourly(f: ft.Football) -> pd.DataFrame:
    """Player stats at every hour bought, from 24 to 1."""
    hours = {"stats": tuple(sorted({*cr.LOOKS["stats"], *api.HOURLY_HOURS}, reverse=True))}
    d = [sm.quotes(ft.untagged(api.load(p, ft.OPENED)), f.kickoff, dict.fromkeys(cr.MARKETS, "stats"), tuple(cr.MARKETS), hours) for p in ("props", "hourly")]
    return pd.concat(d, ignore_index=True).drop_duplicates([*sm.ON, "side1", "book"])


def around(b: pd.DataFrame, q: pd.DataFrame, step: float) -> pd.DataFrame:
    """The bet's price and Pinnacle's opposite price `step` hours later (earlier if negative): `mine` and `theirs`."""
    k = [*sm.ON, "side1"]
    x = b.assign(h=b["h"] - step)[[*k, "book"]]
    p = q[q["book"] == sm.SHARP].assign(side1=lambda d: ~d["side1"])
    return x.merge(q[[*k, "book", "price"]], on=[*k, "book"], how="left").rename(columns={"price": "mine"}).merge(p[[*k, "price"]], on=k, how="left").rename(columns={"price": "theirs"})[["mine", "theirs"]].set_axis(b.index)


def moved_right(q: pd.DataFrame, r: dict[str, np.ndarray]) -> pd.DataFrame:
    """At the last look, where Pinnacle posts several lines: its real price on each other line beside the one moved from its evenest line."""
    p = sm.sharp(q[q["h"] == cr.LAST]).merge(cr.last_lines(q), on=cr.BET)
    p = p[(p["line"] != p["close_line"]) & p["market"].isin(list(r)) & (p["market"].isin(cr.SHIFTED) | (p["close_line"] > 0))]
    p = p[p["p"].between(0.2, 0.8)].copy()  # where bets are made
    p["ours"] = [(cr.shifted if m in cr.SHIFTED else pg.moved)(a, c, t, r[m]) for m, a, c, t in zip(p["market"], p["close_p"], p["close_line"], p["line"])]
    return p.assign(error=p["ours"] - p["p"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        f, actual = rc.results(conn, ft.OPENED)
    q = rc.load(ft.OPENED, f.games, False)
    r = cr.spread_out(q, actual)
    b = cr.settle(cr.bets(q), q, actual, r)
    second, _ = cc.compare(cc.run(), b)
    row, L = rc.row, []

    def block(title: str, rows: list[tuple[str, pd.DataFrame]], say: str = "") -> None:
        L.extend([f"## {title}", "", *([say, ""] if say else []), table(rc.HEAD, [row(n, d) for n, d in rows]), ""])

    block("The bets", [("**All, the rule as registered**", b), ("Without the last look", b[b["h"] > cr.LAST])],
          "Value never counts a bet made at the last look, because the same snapshot would choose it and judge it.")
    later = (b["updated"] - b["sharp_updated"]) / pd.Timedelta(minutes=1)
    last = q[(q["book"] == sm.SHARP) & (q["h"] == cr.LAST)].assign(side1=lambda d: ~d["side1"])[[*cr.BET, "line", "side1", "price"]].rename(columns={"price": "end"})
    end = b.merge(last, on=[*cr.BET, "line", "side1"], how="left")["end"].set_axis(b.index).where(b["h"] > cr.LAST)
    block("Is Pinnacle's price stale?", [
        ("The book's quote read within a minute of Pinnacle's", b[later.abs() <= 1]), ("The book's read 1 to 20 minutes later", b[later > 1]), ("The book's read 1 to 20 minutes earlier", b[later < -1]),
        ("Pinnacle's price the same at the last look", b[end == b["opposite"]]), ("It moved toward the bet", b[end > b["opposite"]]), ("It moved away from the bet", b[end < b["opposite"]])],
        "The feed gives the time it last read each book's market, not the time a price last changed. The last three rows need the same line still posted.")
    h = hourly(f)
    s = b[(b["group"] == "stats") & b["h"].isin([12.0, 6.0])]
    before, after = around(s, h, -1), around(s, h, 1)
    seen = before.notna().all(axis=1)
    they, book = before["theirs"] != s["opposite"], before["mine"] != s["price"]
    up = after["mine"] >= s["price"] - 1e-6
    block("What opened the gap, and does it last an hour?", [
        ("Player stats first crossed at 12 or 6 hours", s), ("In the hour before, only Pinnacle moved", s[seen & they & ~book]), ("Only the book moved", s[seen & ~they & book]), ("Both", s[seen & they & book]),
        ("Neither: already crossed an hour before", s[seen & ~they & ~book]), ("Line not posted at both an hour before", s[~seen]), ("Still up an hour later", s[up]), ("Worse or gone an hour later", s[~up])])
    twice = doubled(api.root_dir())
    hit = b.assign(size=b["line"].abs()).merge(twice.assign(twice=True), on=["game_id", "h", "market", "who", "size"], how="left")["twice"].notna().to_numpy()
    n = b.dropna(subset=["real"])
    by_game, by_player = n.groupby("game_id")["real"].sum(), n[n["who"] != ""].groupby("who")
    block("A few games, players or lines?", [
        ("Pinnacle's line listed twice at two prices", b[hit]), ("One bet per game and player or team, the first", b.sort_values(["h", "locked"], ascending=False, kind="stable").drop_duplicates(["game_id", "who"])),
        ("One bet per game, the first", b.sort_values(["h", "locked"], ascending=False, kind="stable").drop_duplicates("game_id")), ("Without the 5 most profitable games", b[~b["game_id"].isin(by_game.nlargest(5).index)]),
        ("Without the 10 players with the most value", b[~b["who"].isin(by_player["value"].sum().nlargest(10).index)]), ("Without the 10 most profitable players", b[~b["who"].isin(by_player["real"].sum().nlargest(10).index)])],
        f"{n['game_id'].nunique()} of {len(f.games)} games have a bet, at most {n.groupby('game_id').size().max()} in one. {by_player.ngroups} players or teams, at most {by_player.size().max()} bets on one. Leaving out the best games or players must lower the figures: the question is whether anything is left.")
    deals = [cr.settle(cr.bets(dealt(q, i)), q, actual, r).dropna(subset=["real"]) for i in range(DEALS)]
    listed = q[q["book"].isin(sm.MINE) & q["price"].between(cr.SHORTEST, cr.LONGEST) & (q["h"] > cr.LAST)].sample(RANDOM, random_state=ft.SEED).assign(opposite=np.nan, locked=np.nan, claimed=np.nan)
    block("Would any price look good this way?", [("Pinnacle's prices dealt to the wrong games, first deal", deals[0]), (f"{RANDOM:,} listed prices drawn at random", cr.settle(listed, q, actual, r))],
          f"With Pinnacle's prices at the first five looks and the last dealt to other games at the same line, crossed prices carry no information, and the method must show a loss. Over {DEALS} deals the value averaged {100 * np.mean([d['value'].mean() for d in deals]):+.1f}% "
          f"(from {100 * min(d['value'].mean() for d in deals):+.1f}% to {100 * max(d['value'].mean() for d in deals):+.1f}%) and the profit {100 * np.mean([d['real'].mean() for d in deals]):+.1f}%.")
    m = moved_right(q, r)
    L += ["## Is a moved line priced right?", "", "At the last look Pinnacle sometimes posts more than one line. Its real chance on the other lines, beside the chance moved from its evenest line as Addendum BM does. A plus means the moved chance is too high for the over or home side.", "",
          table(["Market", "Lines", "Average error", "Average size of the error"], [[rc.LABELS.get(k, k), f"{len(d):,}", f"{100 * d['error'].mean():+.1f} points", f"{100 * d['error'].abs().mean():.1f} points"] for k, d in [("All", m), *m.groupby("market")]]), "",
          "## The second calculation", "", "`check_crossed` finds the bets again from the raw answers with DuckDB and shares no code with the first.", "", table(["Compared", "Bets"], [[COMPARED.get(k, k.capitalize()), v] for k, v in second.items()]), ""]
    now, commit = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), provenance.git_state(ft.REPO)[0]
    out = "\n".join(["# Is the value in crossed prices real? Checks on 2023–24 (MS-174)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.crossed_checks`._", "",
                     "Addendum BM lists these checks. They can't change the rule or prove it. 95% intervals, resampling games. **Analysis, not betting advice.**", "", *L,
                     "_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])
    args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
