"""MS-075: Polymarket in the research lake, coverage and agreement (descriptive; ADR-102).

    .venv/bin/python -m marketscope_research.run_polymarket_coverage --out reports/polymarket-coverage.md

Reads only the research lake: the core dataset and the Polymarket add-on (moneylines). No game result is
read, so a later pre-registered test on Polymarket prices starts with its outcomes unseen. Committed
reports carry summaries, never raw prices (OddsPapi terms; Polymarket's terms, ADR-102).
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from marketscope_research import provenance, quant
from marketscope_research.lake import addons, store

HORIZONS = (48, 24, 6, 1)
VENUES = ("polymarket", "kalshi", "novig.us", "prophetx", "pinnacle")
RETAIL = ("draftkings", "fanduel", "caesars", "hardrockbet")
LABELS = {"polymarket": "Polymarket", "kalshi": "Kalshi", "novig.us": "Novig", "prophetx": "ProphetX",
          "pinnacle": "Pinnacle", "draftkings": "DraftKings", "fanduel": "FanDuel", "caesars": "Caesars",
          "hardrockbet": "Hard Rock", "circasports": "Circa", "bookmaker.eu": "Bookmaker"}
POLYMARKET_RATE = 0.05  # sports taker fee per share: rate × p × (1 − p); makers pay none (docs, 2026-12-21)
KALSHI_RATE = 0.07      # as in MS-051 (exchanges.py)
PROPHETX_FEE = 0.02     # of net winnings, as in MS-051
HOME, AWAY = 141, 142


# --- pure pieces (unit-tested) -------------------------------------------------------------------------

def net_decimal(book: str, decimal: float) -> float:
    """The decimal price a taker actually gets after the venue's fee (Novig and sportsbooks: none)."""
    if book in ("polymarket", "kalshi"):
        p = 1 / decimal
        rate = POLYMARKET_RATE if book == "polymarket" else KALSHI_RATE
        return 1 / (p + rate * p * (1 - p))
    if book == "prophetx":
        return 1 + (decimal - 1) * (1 - PROPHETX_FEE)
    return decimal


def two_way(d_home: float, d_away: float) -> tuple[float, float]:
    """(overround, proportional no-vig home probability) of one venue's two prices."""
    q = [1 / d_home, 1 / d_away]
    return quant.overround(q), q[0] / sum(q)


def best_hold(prices: dict, books: tuple[str, ...], net: bool = True) -> float | None:
    """Σ 1/best − 1 over the two sides, taking each side's best (after fees) among `books`."""
    best = []
    for o in (HOME, AWAY):
        ds = [net_decimal(b, prices[(b, o)][0]) if net else prices[(b, o)][0] for b in books if (b, o) in prices]
        if not ds:
            return None
        best.append(max(ds))
    return sum(1 / d for d in best) - 1


def stale_cases(pin: pd.DataFrame, pm: pd.DataFrame, thresholds=(0.005, 0.01, 0.02),
                window: pd.Timedelta = pd.Timedelta(seconds=60)) -> pd.DataFrame:
    """A moneyline analogue of K1 (Addendum K), counted on decision-time prices only. `pin` is Pinnacle's
    no-vig home probability (Shin) at each change, indexed by time; `pm` is Polymarket's entries. A case:
    Pinnacle's probability moves by at least the threshold, and `window` later Polymarket's price on the
    side Pinnacle moved toward is unchanged, active, at −125 or better with size at least 100. `value_now`
    is its value after the fee at Pinnacle's new no-vig price, which the rule could see; no close is read."""
    rows, prev = [], None
    for t, ph in pin.items():
        if prev is not None:
            dp = ph - prev
            side = HOME if dp > 0 else AWAY
            s = pm[pm["outcome_id"] == side]
            before = s[s["created_at"] <= t]
            if not before.empty:
                last = before.iloc[-1]
                moved = ((s["created_at"] > t) & (s["created_at"] <= t + window)).any()
                ok = (bool(last["active"]) and not moved and last["price"] >= 1.8
                      and (0 if pd.isna(last["limit"]) else last["limit"]) >= 100)
                fair = ph if side == HOME else 1 - ph
                for thr in thresholds:
                    if abs(dp) >= thr and ok:
                        rows.append({"thr": thr, "value_now": fair * net_decimal("polymarket", last["price"]) - 1})
        prev = ph
    return pd.DataFrame(rows, columns=["thr", "value_now"])


def power_check(con, manifest: pd.DataFrame) -> pd.DataFrame:
    e = con.execute("""SELECT fixture_id, book, outcome_id, created_at, price, active, "limit"
                       FROM entries_all WHERE market_id = 141 AND book IN ('pinnacle', 'polymarket')""").df()
    e["created_at"] = pd.to_datetime(e["created_at"], utc=True)
    out = []
    for f in manifest.itertuples():
        g = e[(e["fixture_id"] == f.fixture_id) & (e["created_at"] >= f.kickoff - pd.Timedelta(days=14))]
        pg = g[g["book"] == "pinnacle"]
        price = pg.pivot_table(index="created_at", columns="outcome_id", values="price", aggfunc="last").sort_index()
        act = pg.pivot_table(index="created_at", columns="outcome_id", values="active", aggfunc="last").sort_index()
        if price.shape[1] < 2:
            continue
        price, act = price.ffill(), act.ffill()
        live = (act[HOME].astype(bool) & act[AWAY].astype(bool)) & price.notna().all(axis=1)
        price = price[live]
        pin = pd.Series([quant.devig([1 / a, 1 / b], "shin")[0] for a, b in zip(price[HOME], price[AWAY])],
                        index=price.index)
        c = stale_cases(pin, g[g["book"] == "polymarket"].sort_values("created_at"))
        c["fixture"] = f.fixture_id
        out.append(c)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["thr", "value_now", "fixture"])


# --- loading and the report ----------------------------------------------------------------------------

def load(con, manifest: pd.DataFrame) -> pd.DataFrame:
    """Each (fixture, horizon, book, outcome)'s last moneyline entry at or before the decision time, by an
    as-of join in DuckDB (exchange histories run to millions of rows)."""
    books = VENUES + RETAIL
    probes = pd.DataFrame([{"fixture_id": f.fixture_id, "h": h, "t": f.kickoff - pd.Timedelta(hours=h),
                            "book": b, "outcome_id": o}
                           for f in manifest.itertuples() for h in HORIZONS for b in books for o in (HOME, AWAY)])
    con.register("probes", probes)
    return con.execute("""
        WITH e AS (SELECT fixture_id, book, outcome_id, created_at, price, active, "limit"
                   FROM entries_all WHERE market_id = 141)
        SELECT p.fixture_id, p.h, p.t, p.book, p.outcome_id, e.created_at, e.price, e.active, e."limit"
        FROM probes p ASOF JOIN e
          ON p.fixture_id = e.fixture_id AND p.book = e.book AND p.outcome_id = e.outcome_id
         AND p.t >= e.created_at""").df()


def pct(x: float, digits: int = 1) -> str:
    return "–" if x is None or pd.isna(x) else f"{100 * x:.{digits}f}%"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    con = store.connect()
    manifest = con.execute("SELECT fixture_id, kickoff FROM manifest").df()
    manifest["kickoff"] = pd.to_datetime(manifest["kickoff"], utc=True)
    pm = addons.read_manifest("polymarket")
    last = load(con, manifest)
    last["created_at"] = pd.to_datetime(last["created_at"], utc=True)
    last = last[last["active"]]  # a suspended outcome has no price; nothing is carried past a suspension

    rows, holds = [], []
    for (fid, h), g in last.groupby(["fixture_id", "h"]):
        t = pd.Timestamp(g["t"].iloc[0]).tz_convert("UTC") if pd.Timestamp(g["t"].iloc[0]).tzinfo else \
            pd.Timestamp(g["t"].iloc[0], tz="UTC")
        px = {(r.book, r.outcome_id): (r.price, r.created_at) for r in g.itertuples()}
        size = {(r.book, r.outcome_id): r.limit for r in g.itertuples()}
        pin = (px.get(("pinnacle", HOME)), px.get(("pinnacle", AWAY)))
        p_pin = quant.devig([1 / pin[0][0], 1 / pin[1][0]], "shin")[0] if all(pin) else None
        for v in VENUES:
            a, b = px.get((v, HOME)), px.get((v, AWAY))
            if not (a and b):
                continue
            over, p = two_way(a[0], b[0])
            sizes = [x for x in (size[(v, HOME)], size[(v, AWAY)]) if x is not None and not pd.isna(x)]
            rows.append({"fixture": fid, "h": h, "venue": v, "quoted": True, "over": over,
                         "over_net": two_way(net_decimal(v, a[0]), net_decimal(v, b[0]))[0],
                         "diff": None if p_pin is None else p - p_pin,
                         "age": (t - max(a[1], b[1])).total_seconds() / 60,
                         "size": float(np.median(sizes)) if sizes and v != "pinnacle" else None})
        ex = ("kalshi", "novig.us", "prophetx")
        holds.append({"fixture": fid, "h": h,
                      "ex": best_hold(px, ex), "ex_pm": best_hold(px, ex + ("polymarket",)),
                      "all": best_hold(px, ex + RETAIL + ("pinnacle",)),
                      "all_pm": best_hold(px, ex + RETAIL + ("pinnacle", "polymarket")),
                      "pm_best": _pm_best_sides(px, ex + RETAIL + ("pinnacle",))})
    r, hd = pd.DataFrame(rows), pd.DataFrame(holds)
    out = render(manifest, pm, r, hd, power_check(con, manifest))
    with open(args.out, "w") as fh:
        fh.write(out)
    provenance.write_run_record(args.out, provenance.run_record(
        "ms075-polymarket-coverage",
        inputs=[{"lake": store.dataset_id(store.read_manifest()), "games": len(manifest)},
                {"addon": addons.dataset_id("polymarket"), "games": len(pm)}],
        variants_tested=0))
    print(f"{len(manifest)} games, {len(pm)} with the Polymarket add-on")
    return 0


def _pm_best_sides(px: dict, others: tuple[str, ...]) -> float | None:
    """Share of the two sides where Polymarket, after its fee, beats every other book's price."""
    n, best = 0, 0
    for o in (HOME, AWAY):
        if ("polymarket", o) not in px:
            continue
        others_d = [net_decimal(b, px[(b, o)][0]) for b in others if (b, o) in px]
        if not others_d:
            continue
        n += 1
        best += net_decimal("polymarket", px[("polymarket", o)][0]) > max(others_d)
    return best / n if n else None


def render(manifest: pd.DataFrame, pm: pd.DataFrame, r: pd.DataFrame, hd: pd.DataFrame,
           pw: pd.DataFrame) -> str:
    covered = pm[pm["rows"] > 0]
    first = pd.to_datetime(covered["first_entry"], utc=True)
    kick = manifest.set_index("fixture_id").loc[covered["fixture_id"], "kickoff"].to_numpy()
    lead_days = (pd.Series(kick, index=covered.index) - first).dt.total_seconds() / 86400
    out = [f"# MS-075 Polymarket in the research lake: coverage and agreement, 2026 ({len(manifest)} games)", "",
           "Descriptive (ADR-102). Polymarket moneylines from OddsPapi's free history, stored as a lake add-on beside "
           "the core dataset, which is unchanged. No game result is read. Prices are summarized, never listed. "
           "Polymarket's fee is its published sports taker fee, 0.05 × p × (1 − p) per share; Kalshi 0.07 × p × (1 − p), "
           "ProphetX 2% of net winnings, Novig none (as in MS-051). Not advice.", "",
           "## Coverage", "",
           "| Games in the lake | With Polymarket history | Both sides | Median entries per game | "
           "Median first entry, days before kickoff |",
           "|---|---|---|---|---|",
           f"| {len(manifest)} | {len(covered)} | {int((covered['outcomes_missing'] == '').sum())} | "
           f"{int(covered['rows'].median()) if len(covered) else 0:,} | "
           f"{lead_days.median():.1f} |", ""]
    q = r
    out += ["## Two-way margin and agreement with Pinnacle, by horizon", "",
            "Margin is the venue's two prices summed as probabilities, minus 1: before fees and after the taker's fee. "
            "Agreement is the venue's no-vig home probability minus Pinnacle's (Shin), in percentage points.", "",
            "| Venue | Before kickoff | Games quoted | Median margin | After fees | Median gap to Pinnacle (abs.) | "
            "Over 3 points | Median minutes since last change |",
            "|---|---|---|---|---|---|---|---|"]
    for v in VENUES:
        for h in HORIZONS:
            s = q[(q["venue"] == v) & (q["h"] == h)]
            if s.empty:
                out.append(f"| {LABELS[v]} | {h} h | 0 | – | – | – | – | – |")
                continue
            d = s["diff"].dropna().abs()
            gap = "–" if v == "pinnacle" else f"{100 * d.median():.1f}"
            over3 = "–" if v == "pinnacle" else pct((d > 0.03).mean(), 0)
            out.append(f"| {LABELS[v]} | {h} h | {len(s)} | {pct(s['over'].median(), 2)} | "
                       f"{pct(s['over_net'].median(), 2)} | {gap} | {over3} | {s['age'].median():.0f} |")
    out += ["", "## Line shopping: does adding Polymarket lower the best-price margin?", "",
            "Best price on each side after fees, with and without Polymarket. Exchanges: Kalshi, Novig, ProphetX. All: "
            "those plus Pinnacle and the four retail books. Only games where every set quotes both sides.", "",
            "| Before kickoff | Games | Exchanges | Exchanges + Polymarket | All books | All books + Polymarket | "
            "Sides where Polymarket is strictly best |",
            "|---|---|---|---|---|---|---|"]
    for h in HORIZONS:
        s = hd[(hd["h"] == h)].dropna(subset=["ex", "ex_pm", "all", "all_pm"])
        if s.empty:
            out.append(f"| {h} h | 0 | – | – | – | – | – |")
            continue
        out.append(f"| {h} h | {len(s)} | {pct(s['ex'].median(), 2)} | {pct(s['ex_pm'].median(), 2)} | "
                   f"{pct(s['all'].median(), 2)} | {pct(s['all_pm'].median(), 2)} | {pct(s['pm_best'].mean(), 0)} |")
    sz = q[(q["venue"] != "pinnacle")].groupby("venue")["size"].median()
    out += ["", "## Size at the top of the book", "",
            "OddsPapi's size field for the best price, median over games and horizons. Units are as each venue serves "
            "them (shares or contracts at about $1 each on the prediction markets), so compare within a venue more than "
            "across venues.", "", "| Venue | Median size |", "|---|---|"]
    out += [f"| {LABELS[v]} | {sz.get(v, float('nan')):,.0f} |" for v in VENUES if v != "pinnacle"]
    out += ["", "## Power check: would K1 on Polymarket be worth registering?", "",
            "A moneyline analogue of K1 (Addendum K): Pinnacle's no-vig probability moves, and 60 s later Polymarket "
            "still shows its earlier price on the side Pinnacle moved toward (−125 or better, size at least 100). "
            "Counted on decision-time prices only: the value is after Polymarket's fee at Pinnacle's new no-vig price, "
            "which the rule could see. No close and no result is read.", "",
            "| Pinnacle move | Cases | Games | Median value at the decision | Value above 0 |",
            "|---|---|---|---|---|"]
    for thr, s in pw.groupby("thr"):
        out.append(f"| {100 * thr:.1f} points or more | {len(s):,} | {s['fixture'].nunique()} | "
                   f"{pct(s['value_now'].median(), 1)} | {pct((s['value_now'] > 0).mean(), 0)} |")
    out += ["", "K1 scores value at Pinnacle's no-vig close, and Pinnacle's current price is close to an unbiased forecast "
            "of its close. A rule whose cases are already worth about −3% when they are taken has a known sign, so "
            "the test is not registered (MS-075b, ADR-102): it would add a foregone result to the trials ledger. "
            "The 2-point row is closest to 0 but has 21 cases in 17 games, too few to decide anything. MS-051's K1 found "
            "Kalshi, whose fee is similar, at −2.5%.",
            "", "## What this does not show", "",
            "- Whether any Polymarket price was worth taking at the close or in results: none is read.",
            "- Fills at size, delays or account limits. The prices are OddsPapi's record of each venue's best price.",
            "- Spreads and totals: the add-on holds moneylines only.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    raise SystemExit(main())
