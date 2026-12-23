"""MS-131: how long a good prop price lasts. Prices only: results are never read.

    python -m marketscope_research.gap_life --out reports/gap-life.md

Twenty 2024 games, every 5 minutes over the last three hours (`lake.theoddsapi --pull minutes`). A gap is the frozen rule's: a
price on Jack's books 2% to 10% better than Pinnacle's no-vig price at the same line. Descriptive; it makes no claim.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import provenance
from . import props_v2 as pv
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import BOOKS
from .small_markets import MINE

REPO = Path(__file__).resolve().parents[3]
LEAST, STEP = 0.02, 5
ID = ["game_id", "key", "stat", "side", "line", "book"]
AFTER = (5, 10, 15, 30, 60)


def gaps(q: pd.DataFrame) -> pd.DataFrame:
    """Every look at every price on Jack's books at a line Pinnacle posts. `m`: minutes before kickoff."""
    pin = q[q["book"] == pv.SHARP][["game_id", "h", "key", "stat", "line", "p"]]
    r = q[q["book"].isin(MINE)].drop(columns="p").merge(pin, on=["game_id", "h", "key", "stat", "line"])
    s = pd.concat([r.assign(side=k, price=r[k], chance=r["p"] if k == "over" else 1 - r["p"]) for k in ("over", "under")], ignore_index=True)
    s = s[s["price"].between(pv.LEAST - 1e-6, pv.MOST + 1e-6)]
    claimed = s["chance"] * s["price"] - 1
    return s.assign(m=(s["h"] * 60).round().astype(int), good=(claimed >= LEAST) & (claimed <= pv.MAX_EDGE))[[*ID, "m", "price", "chance", "good"]]


def spells(s: pd.DataFrame, looks: dict[str, list[int]]) -> pd.DataFrame:
    """One row per run of good looks that began after the first look: how many minutes it was seen for, and what ended it.

    looks: the minutes before kickoff at which each game was looked at, first to last."""
    out = []
    for key, g in s.groupby(ID, sort=False):
        at = {m: (p, c, ok) for m, p, c, ok in zip(g["m"], g["price"], g["chance"], g["good"])}
        start = last = None
        times = looks[key[0]]
        known = False  # whether the price has been seen not good yet: otherwise the start is unknown
        for m in times:
            now = at.get(m)
            if now and now[2]:
                if start is None and known:
                    start = m
                last = m
                continue
            known = True
            if start is not None:
                then = at[last]
                why = "quote or line gone" if now is None else "the book moved" if now[0] != then[0] and now[1] == then[1] else \
                      "Pinnacle moved" if now[0] == then[0] else "both moved"
                out.append((*key, start, start - m, True, why))
            start = last = None
        if start is not None:
            out.append((*key, start, start - times[-1], False, "still there at the last look"))
    return pd.DataFrame(out, columns=[*ID, "began", "gone_by", "ended", "why"])


def alive(x: pd.DataFrame, minutes: int) -> float:
    """Share still good `minutes` after it was first seen (Kaplan-Meier: a gap still open at the last look counts until then)."""
    share = 1.0
    for t in sorted(x.loc[x["ended"], "gone_by"].unique()):
        if t > minutes:
            break
        share *= 1 - ((x["gone_by"] == t) & x["ended"]).sum() / (x["gone_by"] >= t).sum()
    return share


def lag(d: pd.DataFrame) -> pd.Series:
    """Median minutes between a book's own update time and the snapshot."""
    d = d.astype({"book": str})
    return ((d["at"] - d["updated"]) / pd.Timedelta(minutes=1)).groupby(d["book"]).median()


def report(x: pd.DataFrame, games: int, late: pd.Series, commit: str, now: str) -> str:
    head = ["Gaps", "Count", *[f"Still there after {t} min" for t in AFTER]]
    row = lambda n, g: [n, len(g), *[f"{100 * alive(g, t):.0f}%" for t in AFTER]]  # noqa: E731
    return "\n".join([
        "# How long does a good prop price last? (MS-131)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.gap_life`._", "",
        f"{games} games from 2024, looked at every {STEP} minutes over the last three hours. A gap is a price on DraftKings, FanDuel, BetMGM, Caesars or Hard Rock "
        "2% to 10% better than Pinnacle's no-vig price at the same line. **No results were read, and nothing here is a claim.**", "",
        table(head, [row("**All**", x), *[row(BOOKS[k], g) for k, g in x.groupby("book")]]), "",
        f"New gaps per game in those three hours: {len(x) / games:.0f}. Gaps already open at the first look are left out.", "",
        "## What ended them", "", table(["", "Share"], [[k, f"{100 * v:.0f}%"] for k, v in x["why"].value_counts(normalize=True).items()]), "",
        "## How old the feed's prices are", "", table(["Book", "Median age at the snapshot, minutes"], [[{"pinnacle": "Pinnacle", **BOOKS}[k], f"{late[k]:.1f}"] for k in ("pinnacle", *MINE)]), "",
        "## What this can't see", "", "Whether the price was really in the app, and the largest bet allowed. A gap that opened and closed between two looks is missed.", ""])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    d = api.load("minutes", [2024])
    d = d[d["market"].isin(list(pv.MARKETS))]
    kickoff = d.groupby("game_id", observed=True)["commence"].max()
    kickoff.index = kickoff.index.astype(str)
    s = gaps(pv.quotes(d, kickoff, api.MINUTE_HOURS))
    looks = {g: sorted(m.unique(), reverse=True) for g, m in s.groupby("game_id")["m"]}
    x = spells(s, looks)
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(x, len(looks), lag(d), commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))
    provenance.write_run_record(args.out, provenance.run_record("ms131-gap-life", inputs=[{"table": "the-odds-api minutes", "rows": len(d)}], extra={"gaps": len(x)}))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
