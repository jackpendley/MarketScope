"""MS-174: does real money on an exchange say which crossed prices are right? 2026 weeks 1-9, exploratory (Addendum BM, last section). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.crossed_exchanges [--out reports/crossed-exchanges.md]

Game lines (spreads, totals, moneylines, every line) come from the research lake. Four player stats come from the props files beside it and need
`lake.exchange_props` first (free); without it the report covers game lines only and says so. Week 10 on is never opened. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import crossed as cr
from . import provenance
from . import run_final_test as ft
from .data import _frame, connect
from .exchange_orders import FEED, HOUR, SIDES, Side, net, sharp
from .good_prices import fair
from .lake import exchange_props, props, store
from .props_v2 import HOURS
from .run_early_totals import table

BOOKS = ("draftkings", "fanduel", "betmgm", "caesars", "hardrockbet")
VENUES = ("novig", "prophetx", "kalshi")
MONEY, OTHER = 250.0, (100.0, 1000.0)
LAST_WEEK = 9
VENUE = {FEED[v]: v for v in VENUES}  # the feed's name for each exchange -> ours


def look(series: dict, kickoff: int, hour: float) -> list[dict]:
    """Every crossed price at one moment, with the best exchange price on its other side after fees, by the money behind it."""
    t, out = kickoff - int(hour * HOUR), []
    now = {k: (float(s.at(t)), float(s.at(t, s.size))) for k, s in series.items()}
    for (book, market, line, side), (price, _) in now.items():
        if book not in BOOKS or np.isnan(price) or not cr.SHORTEST - 1e-6 <= price <= cr.LONGEST + 1e-6:
            continue
        one, two = SIDES[market]
        other = two if side == one else one
        opposite = now.get(("pinnacle", market, line, other), (np.nan, 0))[0]
        locked = cr.locked(price, opposite)
        if not cr.ZERO < locked <= cr.TOP:
            continue
        r = {"h": hour, "market": market, "line": line, "side1": side == one, "book": book, "price": price, "opposite": opposite, "locked": locked}
        for least in (MONEY, *OTHER):
            offers = [float(net(v, now[k][0])) for v in VENUES if (k := (FEED[v], market, line, other)) in now and now[k][1] >= least and not np.isnan(now[k][0])]
            r[f"ex{least:g}"] = max(offers, default=np.nan)
        out.append(r)
    return out


def one_game(job: tuple[str, pd.Timestamp]) -> pd.DataFrame:
    fixture, kickoff = job
    con = store.connect()
    con.execute("SET threads = 1")
    feeds = ["pinnacle", *BOOKS, *(FEED[v] for v in VENUES)]
    d = con.execute(f"""SELECT book, market_type, handicap::DOUBLE AS handicap, outcome_name, epoch_ns(created_at::TIMESTAMP) AS t, price, active, "limit"::DOUBLE AS size
                        FROM ladder WHERE fixture_id = ? AND book IN ({','.join('?' * len(feeds))}) AND created_at < ?""", [fixture, *feeds, kickoff.to_pydatetime()]).df()
    series = {k: Side(*(g[c].to_numpy() for c in ("t", "price", "active", "size"))) for k, g in d.groupby(["book", "market_type", "handicap", "outcome_name"], sort=False)}
    k = kickoff.value
    b = pd.DataFrame([r for h in HOURS for r in look(series, k, h)])
    if b.empty:
        return b
    b = b.sort_values(["h", "locked", "book", "line"], ascending=[False, False, True, True], kind="stable").drop_duplicates(["market", "side1"]).reset_index(drop=True)
    end = []
    for r in b.itertuples():
        one, two = SIDES[r.market]
        p = float(sharp(series[("pinnacle", r.market, r.line, one)], series[("pinnacle", r.market, r.line, two)]).at(k - int(cr.LAST * HOUR))) if ("pinnacle", r.market, r.line, one) in series and ("pinnacle", r.market, r.line, two) in series else np.nan
        end.append(p if r.side1 else 1 - p)
    return b.assign(game_id=fixture, value=np.where(b["h"] > cr.LAST, np.array(end) * b["price"] - 1, np.nan))


def props_look(d: pd.DataFrame, ex: pd.DataFrame, kickoff: pd.Timestamp, hour: float) -> pd.DataFrame:
    """The same for player stats. d: changes of price (props.COLUMNS); ex: exchange states at the looks (exchange_props.COLUMNS)."""
    k = ["player_id", "stat", "line", "side"]
    now = d[d["at"] <= kickoff - pd.Timedelta(hours=hour)].sort_values("at", kind="stable").drop_duplicates([*k, "book"], keep="last")
    now = now[now["active"] & (now["price"] > 1)]
    turn = lambda x: x.assign(side=x["side"].map({"over": "under", "under": "over"}))  # noqa: E731
    b = now[now["book"].isin(BOOKS)].merge(turn(now[now["book"] == "pinnacle"])[[*k, "price"]].rename(columns={"price": "opposite"}), on=k)
    b["locked"] = cr.locked(b["price"], b["opposite"])
    b = b[(b["locked"] > cr.ZERO) & (b["locked"] <= cr.TOP) & b["price"].between(cr.SHORTEST - 1e-6, cr.LONGEST + 1e-6)].assign(h=hour)
    e = turn(ex[ex["h"] == hour])
    e = e.assign(net=[float(net(VENUE[v], p)) for v, p in zip(e["book"], e["price"])])
    for least in (MONEY, *OTHER):
        b = b.merge(e[e["size"] >= least].groupby(k)["net"].max().rename(f"ex{least:g}").reset_index(), on=k, how="left")
    return b


def props_game(d: pd.DataFrame, ex: pd.DataFrame, kickoff: pd.Timestamp) -> pd.DataFrame:
    """One game's crossed player stats, once per player, stat and side, valued at Pinnacle's price at the last look on the same line."""
    b = pd.concat([props_look(d, ex, kickoff, h) for h in exchange_props.LOOKS], ignore_index=True)
    b = b.sort_values(["h", "locked", "book", "line"], ascending=[False, False, True, True], kind="stable").drop_duplicates(["player_id", "stat", "side"])
    end = d[(d["book"] == "pinnacle") & (d["at"] <= kickoff - pd.Timedelta(hours=cr.LAST))].sort_values("at", kind="stable").drop_duplicates(["player_id", "stat", "line", "side"], keep="last")
    w = end[end["active"]].pivot(index=["player_id", "stat", "line"], columns="side", values="price").reindex(columns=["over", "under"]).dropna()
    b = b.merge(w.assign(p=fair(w["over"], w["under"]))["p"].reset_index(), on=["player_id", "stat", "line"], how="left")
    p = np.where(b["side"] == "over", b["p"], 1 - b["p"])
    return b.assign(value=np.where(b["h"] > cr.LAST, p * b["price"] - 1, np.nan), market=b["stat"], side1=b["side"] == "over")


def props_all(m: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Every game with both files, and how many there were."""
    out = []
    for r in m.itertuples():
        a, b = props.directory() / f"fixture={r.fixture_id}.parquet", exchange_props.directory() / f"fixture={r.fixture_id}.parquet"
        if a.exists() and b.exists():
            out.append(props_game(pd.read_parquet(a), pd.read_parquet(b), pd.Timestamp(r.kickoff)).assign(game_id=r.fixture_id))
    return (pd.concat(out, ignore_index=True) if out else pd.DataFrame()), len(out)


def confirmed(b: pd.DataFrame, least: float) -> pd.Series:
    """'yes' if the exchange's other side would also lock in a profit, 'no' if it wouldn't, 'none' without that much money at the line."""
    e = b[f"ex{least:g}"]
    return pd.Series(np.select([e.isna(), cr.locked(b["price"], e) > cr.ZERO], ["none", "yes"], "no"), index=b.index)


def gap(b: pd.DataFrame, c: pd.Series) -> tuple[float, float, float] | None:
    """Mean value where the exchange agrees less where it doesn't, resampling games."""
    x = b.assign(c=c).dropna(subset=["value"])
    g = pd.concat([x[x["c"] == k].groupby("game_id")["value"].agg(["sum", "count"]) for k in ("yes", "no")], axis=1).fillna(0).to_numpy(float)
    if min(g[:, 1].sum(), g[:, 3].sum()) < 10:
        return None
    s = g[np.random.default_rng(ft.SEED).integers(0, len(g), (ft.RESAMPLES, len(g)))].sum(axis=1)
    with np.errstate(invalid="ignore"):
        low, high = np.nanquantile(s[:, 0] / s[:, 1] - s[:, 2] / s[:, 3], [0.025, 0.975])
    t = g.sum(axis=0)
    return float(t[0] / t[1] - t[2] / t[3]), float(low), float(high)


def tables(b: pd.DataFrame) -> list[str]:
    text = lambda d: ft.text(ft.mean(d, "value", 0.95))  # noqa: E731
    row = lambda n, d: [n, len(d), d["value"].notna().sum(), text(d)]  # noqa: E731
    rows = [row("**All crossed prices**", b)] + [row(x.replace("_", " ").capitalize(), d) for x, d in b.groupby("market")]
    for least in (MONEY, *OTHER):
        c = confirmed(b, least)
        rows += [row(f"${least:,.0f}+ on an exchange, which agrees", b[c == "yes"]), row(f"${least:,.0f}+ on an exchange, which doesn't", b[c == "no"]), row(f"No exchange with ${least:,.0f}+ at the line", b[c == "none"])]
    diff = [[f"${x:,.0f}", "too few" if (d := gap(b, confirmed(b, x))) is None else f"{100 * d[0]:+.1f} points ({100 * d[1]:+.1f} to {100 * d[2]:+.1f})"] for x in (MONEY, *OTHER)]
    return [table(["Crossed prices", "Count", "With a value", "Value at Pinnacle's last price"], rows), "", table(["Money behind it", "Value where the exchange agrees, less where it doesn't"], diff), ""]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    m = store.read_manifest(store.lake_dir())
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        g = _frame(conn, "SELECT event_id::text AS event_id, week FROM nfl_games WHERE season = 2026 AND game_type = 'REG' AND week <= %s AND event_id IS NOT NULL", (LAST_WEEK,))
    m = m[m["event_id"].isin(set(g["event_id"]))]
    with ProcessPoolExecutor(6) as pool:
        b = pd.concat([x for x in pool.map(one_game, [(r.fixture_id, pd.Timestamp(r.kickoff)) for r in m.itertuples()]) if len(x)], ignore_index=True)
    p, n = props_all(m)
    now, commit = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), provenance.git_state(ft.REPO)[0]
    out = "\n".join(["# Does an exchange know which crossed prices are right? 2026, weeks 1–9 (MS-174)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.crossed_exchanges`._", "",
        "Addendum BM, last section and Amendment 1. **Exploratory: nothing here is claimed. Analysis, not betting advice.** Exchanges: Novig, ProphetX and Kalshi, after fees. 95% intervals, resampling games. "
        "The free feed can be late (Addendum BA), which makes old prices look available, so these values flatter.", "",
        f"## Game lines, {len(m)} games", "", *tables(b), f"## Player stats, {n} games", "",
        *(tables(p) if len(p) else ["Not answered yet: `lake.exchange_props` hasn't been run, and the files on disk have no exchange prices for player stats."]), ""])
    if args.out:
        args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
