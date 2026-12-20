"""MS-043 sharp-market study S1–S5 (research/PREREGISTRATION.md, Addendum C). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_sharp_market \
        --phase discovery --out reports/sharp-market-discovery.md

--phase confirmation re-runs the same code on weeks 7–14 once those games are imported.
"""

from __future__ import annotations

import argparse
import os
import subprocess
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import provenance, results
from . import sharp_market as sm
from .data import _frame, connect
from .run_football_studies import ci, table

PHASES = {
    "discovery": (pd.Timestamp("2026-09-01", tz="UTC"), sm.DISCOVERY_END),
    "confirmation": (sm.DISCOVERY_END, sm.CONFIRMATION_END),
}
NAMES = {"pinnacle": "Pinnacle", "circa": "Circa", "bookmaker_eu": "Bookmaker.eu",
         "draftkings": "DraftKings", "fanduel": "FanDuel", "williamhill_us": "Caesars",
         "hardrockbet": "Hard Rock"}


def load(conn, start: pd.Timestamp, end: pd.Timestamp):
    games = _frame(conn, """
        SELECT e.id::text AS event_id, e.commence_time_utc AS kickoff, g.week,
               (g.home_score - g.away_score)::float8 AS margin
        FROM events e JOIN nfl_games g ON g.event_id = e.id
        WHERE g.season = 2026 AND g.game_type = 'REG' AND g.home_score IS NOT NULL
          AND e.commence_time_utc >= %s AND e.commence_time_utc < %s""", (start, end))
    games["kickoff"] = pd.to_datetime(games["kickoff"], utc=True)
    moves = _frame(conn, """
        SELECT event_id::text, bookmaker_key, market_type, changed_at, point::float8 AS point,
               price1, price2, limit1::float8 AS limit1
        FROM line_moves WHERE event_id = ANY(%s::uuid[])""", (list(games["event_id"]),))
    moves["changed_at"] = pd.to_datetime(moves["changed_at"], utc=True)
    return games, moves


def pct(x: float) -> str:
    return "–" if x is None or np.isnan(x) else f"{100 * x:.1f}%"


def verdict(e, gate: bool, claim: str, threshold: float = 0.0, phase: str = "discovery") -> str:
    tag = " (discovery result; needs confirmation on weeks 7–14)" if phase == "discovery" else " (confirmation)"
    if not gate or e is None:
        return "inconclusive (gate not met)"
    if e.low > threshold:
        return f"**{claim}**{tag}"
    if e.high < threshold:
        return f"**the opposite direction**{tag}"
    return "not distinguishable: no claim"


def addendum_v(games: pd.DataFrame, pairs: pd.DataFrame, ev: pd.DataFrame, out3: pd.DataFrame,
               r1: dict, r2: dict, r2b: dict, r3: dict, report: str) -> list[str]:
    """Confirmation sensitivities (Addendum V): week-block intervals, the frozen-first subset, the family
    p-values for the Holm summary, and the generated card results. The registered results above decide."""
    week = games.set_index("event_id")["week"]
    kick = games.set_index("event_id")["kickoff"]
    pin = pairs[(pairs["ref"] == "pinnacle") & (pairs["lead"] != "tie")]
    s1 = pin.assign(first=(pin["lead"] == "ref").astype(float), week=pin["event_id"].map(week),
                    decided_at=pin["event_id"].map(kick) - pd.to_timedelta(pin["hours_out"], unit="h"))
    s2 = ev.assign(week=ev["event_id"].map(week), decided_at=ev["pin_t"] + sm.DECISION_DELAY)
    s3 = out3.assign(week=out3["event_id"].map(week))
    specs = [("S1", "S1 Pinnacle lead share", s1, "first", "C", 0.5, r1["gate"]),
             ("S2", "S2 stale-retail CLV (points)", s2, "clv", "C", 0.0, r2["gate"]),
             ("S2b", "S2b CLV at −110 or better (points)", s2[s2["price"] >= -110], "clv", "D", 0.0, True),
             ("S3", "S3 steam continuation (points)", s3, "continuation", "C", 0.0, r3["gate"])]
    lines = ["## Addendum V sensitivities (confirmation)", "",
             "The registered game-bootstrap results above decide. Beside them: an interval from resampling weeks "
             "(shared weekly shocks) and the frozen-first subset, the cases decided after the addendum that fixed "
             "the rule landed on `main`. Retrospective reconstructions from provider history, not real-time "
             "observations.", ""]
    for key, label, df, col, add, null, gate in specs:
        if df.empty:
            lines += [f"**{label}:** no cases.", ""]
            continue
        s = evl.mean_sensitivity(df, col, addendum=add, decision_col="decided_at", null=null)
        lines += evl.sensitivity_lines(label, s)
        evl.record_family(f"MS-043 {key}", study="MS-043", primary=label, addendum=add, p=s.game.p,
                          value=s.game.value, low=s.game.low, high=s.game.high,
                          claimed=bool(gate and s.game.low > null), report=report,
                          games=s.game.clusters, weeks=s.week.clusters)
        results.record_result(f"{key}-confirmation", s.game.value, s.game.low, s.game.high,
                              digits=3 if key == "S1" else 2, positions=s.game.n, games=s.game.clusters,
                              weeks=s.week.clusters, report=report)
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=PHASES, default="discovery")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    with connect(dsn) as conn:
        games, moves = load(conn, *PHASES[args.phase])

    kicks = games.set_index("event_id")["kickoff"]
    margins = games.set_index("event_id")["margin"]
    spreads = moves[moves["market_type"] == "spreads"]
    with_pin = spreads.loc[spreads["bookmaker_key"] == "pinnacle", "event_id"].unique()
    spreads = spreads[spreads["event_id"].isin(with_pin)]
    tl = sm.timelines(spreads)
    closes = {e: c for e, b in tl.items() if (c := sm.close_line(b.get("pinnacle"), kicks[e])) is not None}

    totals = moves[moves["market_type"] == "totals"]
    tl_t = sm.timelines(totals[totals["event_id"].isin(totals.loc[totals["bookmaker_key"] == "pinnacle", "event_id"])])
    closes_t = {e: c for e, b in tl_t.items() if (c := sm.close_line(b.get("pinnacle"), kicks[e])) is not None}

    # S1
    pairs = sm.s1_pairs(tl, kicks)
    r1 = sm.s1(pairs)
    follow = sm.follow_times(tl, kicks)
    # S2
    ev = sm.s2_events(tl, kicks, closes)
    r2 = sm.s2(ev)
    ev5 = sm.s2_events(tl, kicks, closes, delay=pd.Timedelta(minutes=5))
    ev_t = sm.s2_events(tl_t, kicks, closes_t, market="totals")
    cover = sm.hypothetical_cover(ev, margins)
    r2b = sm.s2b(ev, margins)
    # S3
    episodes = sm.steam_episodes(tl, kicks)
    out3 = sm.s3_outcomes(episodes, tl, closes)
    r3 = sm.s3(out3)
    out3_t = sm.s3_outcomes(sm.steam_episodes(tl_t, kicks), tl_t, closes_t, market="totals")
    # S4/S5
    pc = sm.pinnacle_changes(tl, closes)

    def mean_ci(df, col):
        return ci(sm.ratio_bootstrap(df, col)) if len(df) else "–"

    if len(ev):
        head = [sm.clv(sd, a, b) for sd, a, b in zip(ev["side"], ev["line"], ev["pin_to"])]
        cont = [sm.clv(sd, b, closes[e]) for sd, b, e in zip(ev["side"], ev["pin_to"], ev["event_id"])]
    else:
        head = cont = []
    price_rows = []
    for label, mask in (("−110 or better", ev["price"] >= -110), ("−111 to −125", ev["price"] < -110)):
        d = ev[mask]
        c = sm.hypothetical_cover(d, margins) if len(d) else {"cover_rate": np.nan, "break_even": np.nan}
        price_rows.append([label, len(d), mean_ci(d, "clv") if len(d) else "–", pct(c["cover_rate"]),
                           pct(c["break_even"])])

    commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    start, end = PHASES[args.phase]
    pin = r1["pinnacle"]

    s1_rows = [[NAMES[r], r1[r]["pairs"], r1[r]["ties"], ci(r1[r]["share"], 3, signed=False)
                if r1[r]["share"] else "–"] for r in sm.REFERENCE]
    follow_rows = []
    for k in sm.RETAIL:
        f = follow[follow["retail"] == k]["minutes"]
        if len(f) == 0:
            continue
        followed = f.dropna()
        follow_rows.append([NAMES[k], len(f), pct((f <= 5).mean()), pct((f <= 15).mean()), pct((f <= 60).mean()),
                            pct(f.isna().mean()),
                            f"{followed.median():.0f} min" if len(followed) else "–"])
    s2_book = [[NAMES[k], len(d), f"{d['clv'].mean():+.2f}", f"{d['stale_min'].median():.0f} min"]
               for k, d in ev.groupby("retail")] if len(ev) else []

    parts = [
        f"# Sharp-market study S1–S5: {args.phase} (MS-043)", "",
        f"_Generated {now} · commit `{commit}` · reproduce with "
        f"`research/src/marketscope_research/run_sharp_market.py --phase {args.phase}`._", "",
        "Design pre-registered in `research/PREREGISTRATION.md` (Addendum C, committed before this code as "
        "`dd570b1`). Data: `line_moves` (minute-level main lines, ADR-052). CLV is in points against "
        "Pinnacle's line at kickoff. 95% intervals resample games (5,000 draws, seed 2026). "
        "Timing describes which book changed its number first, not who bet. Hypothetical results are analysis, "
        "not betting advice.", "",
        f"**Sample:** regular-season games kicking off {start:%Y-%m-%d} to {end - pd.Timedelta(days=1):%Y-%m-%d}: "
        f"{len(games)} final games, {len(tl)} with a Pinnacle spread history, {len(closes)} with a usable close.", "",
        "## S1: who moves first? (primary: Pinnacle vs retail)", "",
        f"Matched identical spread changes (same a → b within 60 minutes). Gate: {sm.S1_MIN_PAIRS} Pinnacle–retail "
        f"pairs ({'met' if r1['gate'] else 'not met'}).", "",
        table(s1_rows, ["Reference book", "Pairs with retail", "Same-second ties", "Share where the reference moved first"]),
        "",
        f"**Primary result:** {verdict(pin['share'], r1['gate'], 'Pinnacle leads retail', 0.5, args.phase)}.", "",
        "Exploratory, Pinnacle's share by time to kickoff: "
        + ", ".join(f"{k} {pct(v)}" for k, v in r1["by_hours"].items())
        + "; by size: " + ", ".join(f"{k} pt {pct(v)}" for k, v in r1["by_size"].items()) + ".", "",
        "Exploratory, how retail books follow a Pinnacle change (books that were at Pinnacle's old number):", "",
        table(follow_rows, ["Retail book", "Pinnacle changes", "≤ 5 min", "≤ 15 min", "≤ 60 min",
                            "Never before kickoff", "Median when followed"]), "",
        "## S2: stale retail lines (primary: CLV of taking the old number)", "",
        f"Events: a retail book still posting Pinnacle's old number 60 seconds after Pinnacle moved, on the side "
        f"Pinnacle moved toward, at −125 or better. {r2['events']} events in {r2['games']} games. Gate: "
        f"{sm.S2_MIN_EVENTS} events in {sm.S2_MIN_GAMES} games ({'met' if r2['gate'] else 'not met'}).", "",
        f"Mean CLV: {ci(r2['clv'])} points. **Primary result:** "
        f"{verdict(r2['clv'], r2['gate'], 'stale retail lines carry positive CLV', phase=args.phase)}.", "",
        "Exploratory:", "",
        f"- Decision 5 minutes after Pinnacle's move: {len(ev5)} events, mean CLV {mean_ci(ev5, 'clv')}.",
        f"- Moves crossing or landing on 3 or 7: {int(ev['key'].sum()) if len(ev) else 0} events, mean CLV "
        f"{mean_ci(ev[ev['key']], 'clv') if len(ev) else '–'}; others {mean_ci(ev[~ev['key']], 'clv') if len(ev) else '–'}.",
        f"- Totals, same rule: {len(ev_t)} events, mean CLV {mean_ci(ev_t, 'clv')}.",
        f"- **Hypothetical** cover rate of the S2 bets against actual results: {pct(cover['cover_rate'])} of "
        f"{cover['bets']} decided bets (pushes excluded), versus a break-even of {pct(cover['break_even'])} at the "
        "posted prices. One season's results are noisy; CLV is the yardstick.", "",
        table(s2_book, ["Retail book", "Events", "Mean CLV (points)", "Median time the old number stayed up"]), "",
        "### S2 robustness (added after seeing the primary result; not pre-registered)", "",
        "By construction the old number starts better than Pinnacle's new one, so S2's CLV splits into that head "
        "start plus Pinnacle's own move from its new number to the close (negative when it moves back). "
        "Points-based CLV also ignores what the retail book charged for the old number.", "",
        f"- Head start over Pinnacle's new number: {mean_ci(ev.assign(head=head), 'head') if len(ev) else '–'} points; "
        f"Pinnacle's continuation from its new number to the close: "
        f"{mean_ci(ev.assign(cont=cont), 'cont') if len(ev) else '–'} points.",
        "",
        table(price_rows, ["Retail price on the side taken", "Events", "Mean CLV (points)",
                           "Hypothetical cover rate", "Break-even at those prices"]), "",
        "### S2b: standard prices only (Addendum D; registered after discovery, tested on confirmation)", "",
        (f"Events at −110 or better: {r2b['events']}. Mean CLV {ci(r2b['clv'])} points; mean hypothetical "
         f"(cover − break-even) per decided bet {ci(r2b['edge'], 3)}. "
         + ("**Primary (confirmation):** "
            + verdict(r2b["clv"], True, "standard-price stale lines carry positive CLV", phase=args.phase)
            if args.phase == "confirmation" else
            "Discovery numbers motivated this hypothesis, so they are not evidence for it.")), "",
        "## S3: steam (primary: does Pinnacle keep moving to the close?)", "",
        f"Steam: 3 of the 7 books move the spread the same way within 10 minutes. {len(episodes)} episodes; "
        f"{r3['episodes']} with Pinnacle on the board at the decision time and a usable close. Gate: "
        f"{sm.S3_MIN_EPISODES} ({'met' if r3['gate'] else 'not met'}).", "",
        f"Continuation from 60 s after the third move to the close: {ci(r3['continuation'])} points in the steam "
        f"direction. **Primary result:** {verdict(r3['continuation'], r3['gate'], 'steam continues to the close', phase=args.phase)}.", "",
        "Exploratory:", "",
        f"- CLV at the best line among retail books that had not moved (−125 or better): "
        f"{mean_ci(out3.dropna(subset=['retail_clv']), 'retail_clv')} points "
        f"({int(out3['retail_clv'].notna().sum())} episodes).",
        f"- A reference book among the first three movers in {pct(out3['reference_in_first_three'].mean()) if len(out3) else '–'} "
        "of episodes.",
        f"- Totals: {len(out3_t)} episodes, continuation {mean_ci(out3_t, 'continuation')}.", "",
        "## S4 and S5: limits and key numbers (exploratory, descriptive)", "",
        f"Pinnacle spread changes: {len(pc)}. Reversed by the close (the closing line back at or beyond the old number):",
        "",
        table([
            ["Limit above the game's median", int((pc["high_limit"] == True).sum()), pct(pc.loc[pc["high_limit"] == True, "reversed"].mean())],  # noqa: E712
            ["Limit at or below the median", int((pc["high_limit"] == False).sum()), pct(pc.loc[pc["high_limit"] == False, "reversed"].mean())],  # noqa: E712
            ["Crossing or landing on 3 or 7", int(pc["key"].sum()), pct(pc.loc[pc["key"], "reversed"].mean())],
            ["Other changes", int((~pc["key"]).sum()), pct(pc.loc[~pc["key"], "reversed"].mean())],
        ], ["Pinnacle changes", "Count", "Reversed by the close"]) if len(pc) else "No Pinnacle changes.", "",
        "Retail follow-through on key-number moves (S5): within 60 minutes "
        f"{pct((follow.loc[follow['key'], 'minutes'] <= 60).mean()) if len(follow) else '–'} versus "
        f"{pct((follow.loc[~follow['key'], 'minutes'] <= 60).mean()) if len(follow) else '–'} for other moves.", "",
        "## What this can't see", "",
        "Who bet or why; Circa's limits (not reported); exchange order books; moves more than 14 days before "
        "kickoff. Points-based CLV ignores price beyond the −125 bound. One season of history.", "",
    ]
    if args.phase == "confirmation":
        parts += addendum_v(games, pairs, ev, out3, r1, r2, r2b, r3, args.out)
    with open(args.out, "w") as f:
        f.write("\n".join(parts))
    provenance.write_run_record(args.out, provenance.run_record(
        "MS-043 sharp-market study", [{"kind": "db", "table": "line_moves (spreads, totals)", "rows": len(moves),
                                       "sha256": provenance.frame_sha256(moves)},
                                      {"kind": "db", "table": "nfl_games", "rows": len(games),
                                       "sha256": provenance.frame_sha256(games)}],
        extra={"phase": args.phase}))
    print("\n".join(p for p in parts if "Primary result" in p or p.startswith("**Sample")))


if __name__ == "__main__":
    main()
