"""MS-147: what each odds plan costs beside what the rules would have returned (ADR-155).

    python -m marketscope_research.plan_costs --rehearse   # the 2023-24 rehearsals, which flatter the rules
    python -m marketscope_research.plan_costs --final      # after run_final_test and run_follow_ups

Hypothetical arithmetic on flat stakes, not betting advice. Value is what a bet was worth at Pinnacle's last price, which is far
less noisy than profit. It assumes every listed price could be bet, so the real figure is lower.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

from .lake import theoddsapi as api
from .live_props import MOST_PER_GAME
from .run_football_studies import table

PLANS = {"Free": (0, 500), "$30": (30, 20_000), "$59": (59, 100_000), "$119": (119, 5_000_000)}  # the-odds-api.com, 2026-12-26
MONTHS = 5  # monthly payments that cover a regular season and the first playoff rounds
SEASON_GAMES, MONTH_GAMES = 285, 80  # all games with playoffs; five full weeks
LOOKS = {"One look, 6 hours before": 1, "The final test's four looks": 4, "Every 15 minutes, last 12 hours": 49, "Every 5 minutes, last 12 hours": 145}
STAKES = (10, 25, 50, 100)
LEVEL = 0.975  # the final test's intervals
FINAL_GAMES = 285 + 272  # 2025 with playoffs, 2026 regular season


@dataclass(frozen=True)
class Rule:
    name: str
    per_season: float  # bets
    value: float       # per unit at Pinnacle's last price
    low: float
    high: float
    sd: float          # of one bet's profit
    proven: bool


def rule(name: str, value: tuple, real: tuple, n: int, seasons: float, proven: bool) -> Rule:
    """value: (mean, low, high). real: (low, high), from which one bet's spread is worked out."""
    z = NormalDist().inv_cdf(0.5 + LEVEL / 2)
    return Rule(name, n / seasons, *value, (real[1] - real[0]) / (2 * z) * math.sqrt(n), proven)


# reports/final-test-rehearsal.md and reports/follow-ups-rehearsal.md.
REHEARSED = [
    rule("Player props", (0.010, 0.007, 0.013), (0.020, 0.078), 5062, 2, False),
    rule("Player props, the short list", (0.024, 0.014, 0.034), (-0.025, 0.155), 589, 2, False),
    rule("First touchdowns", (0.154, 0.066, 0.240), (-0.069, 0.353), 1423, 2, False),
    rule("Anytime touchdowns", (0.017, 0.012, 0.023), (-0.057, 0.127), 1439, 2, False),
    rule("Monday totals", (0.019, 0.005, 0.032), (0.045, 0.302), 257, 4, False),
]


def finished(studies: Path) -> list[Rule]:
    first, then = (json.loads((studies / f).read_text()) for f in ("final-test.json", "follow-ups.json"))
    found = [("Player props", first["AR-1"], first["AR-1"]["passes"]), ("Player props, the short list", then["short"], then["short"]["claimed"]),
             ("First touchdowns", first["AR-2"], first["AR-2"]["passes"]), ("Anytime touchdowns", then["anytime"], then["anytime"]["claimed"]),
             ("Monday totals", then["totals"], then["totals"]["claimed"])]
    return [rule(name, tuple(r["value"][k] for k in ("value", "low", "high")), (r["real"]["low"], r["real"]["high"]), r["real"]["n"],
                 FINAL_GAMES / SEASON_GAMES, bool(ok)) for name, r, ok in found if r["value"] and r["real"]]


def plan_for(looks: int) -> tuple[str, int]:
    """The cheapest plan that covers a routine's busiest month, and that month's credits."""
    credits = looks * MOST_PER_GAME * MONTH_GAMES
    return next(k for k, (_, most) in PLANS.items() if credits <= most), credits


def break_even(r: Rule, dollars: float, value: float | None = None) -> float | None:
    """The flat stake whose average return in a season equals the plan's cost."""
    v = r.value if value is None else value
    return dollars * MONTHS / (r.per_season * v) if v > 0 else None


def season(r: Rule, stake: float, dollars: float) -> tuple[float, float]:
    """(average, one season in six is worse than this), after the plan."""
    mean = r.per_season * r.value * stake - dollars * MONTHS
    return mean, mean - stake * r.sd * math.sqrt(r.per_season)


def money(x: float | None) -> str:
    return "never" if x is None else f"{'-' if round(x) < 0 else ''}${abs(round(x)):,}"


def report(rules: list[Rule], title: str) -> str:
    plan = plan_for(LOOKS["The final test's four looks"])[0]
    cost = PLANS[plan][0]
    say = lambda r: r.name + (" (proven)" if r.proven else "")  # noqa: E731
    paid = [p for p, (d, _) in PLANS.items() if d]
    return "\n".join([
        f"# {title}", "", "Hypothetical, not betting advice. It assumes every price could be bet at the listed odds.", "",
        "## The plan each routine needs", "",
        table([[k, f"{plan_for(n)[1]:,}", plan_for(n)[0], money(PLANS[plan_for(n)[0]][0] * MONTHS)] for k, n in LOOKS.items()],
              ["Routine", "Credits in the busiest month", "Plan", "Cost of a season"]), "",
        "## Smallest flat bet that pays for the plan, on average (in brackets: at the low end of the value's range)", "",
        table([[say(r), round(r.per_season), f"{r.value:+.1%}", *(f"{money(break_even(r, PLANS[p][0]))} ({money(break_even(r, PLANS[p][0], r.low))})" for p in paid)] for r in rules],
              ["Rule", "Bets a season", "Value a bet", *paid]), "",
        f"## A season on the {plan} plan: average, and what one season in six is worse than", "",
        table([[say(r), *(f"{money(season(r, s, cost)[0])} ({money(season(r, s, cost)[1])})" for s in STAKES)] for r in rules],
              ["Rule", *(f"${s} a bet" for s in STAKES)]), "",
        "Each rule is on its own. The short list's bets are also in the props rule, so the two don't add up. "
        "Monday totals needs no paid plan: our free collection already covers game lines, except at Caesars.", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true")
    mode.add_argument("--final", action="store_true")
    args = ap.parse_args()
    studies = api.root_dir() / "studies"
    if args.final and not all((studies / f).exists() for f in ("final-test.json", "follow-ups.json")):
        ap.error("run_final_test --final and run_follow_ups --final come first")
    print(report(REHEARSED, "Plan costs on the 2023–24 rehearsals, which flatter the rules") if args.rehearse
          else report(finished(studies), "Plan costs beside the final test's results, 2025–26"))


if __name__ == "__main__":
    main()
