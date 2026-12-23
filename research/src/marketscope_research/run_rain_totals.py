"""MS-144: rain and wind forecasts against closing totals, 2000–2026 (research/PREREGISTRATION.md Addendum AW). Read-only.

    python -m marketscope_research.run_rain_totals --out reports/rain-totals.md     # needs mos_forecasts first; AW-1 and AW-2 are read once

Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import mos_forecasts as mos
from . import provenance
from .evaluation import Boot
from .run_early_totals import table

RECORD = mos.REPO / "research/reports/rain-totals.json"
SEED, RESAMPLES, LEVEL = 2026, 5000, 0.975
RAIN, WARM, WINDY, RECENT = 50.0, 35.0, 10.0, 2018
KNOTS = 1.15078
HOUR = pd.Timedelta(hours=1)
NO_PRICE = -110
POSSIBLE = {"p06": (0, 100), "tmp": (-60, 130), "wsp": (0, 80)}  # the archive writes some missing values as 99 or 999


# --- the forecast -----------------------------------------------------------------------------------------------------

def forecast(g: pd.DataFrame, m: pd.DataFrame, lead: str) -> pd.DataFrame:
    """Adds `rain` (highest 6-hour chance over the game), `temp` and `wind_mph`, from the one run Addendum AW names.
    A 6-hour chance stamped t covers the six hours before t."""
    g = g.assign(run=mos.run_time(g["kickoff"], lead))
    m = m.assign(**{c: pd.to_numeric(m[c], errors="coerce").where(lambda x, a=a, b=b: x.between(a, b)) for c, (a, b) in POSSIBLE.items()})
    j = g[["game_id", "station", "run", "kickoff"]].merge(m, left_on=["station", "run"], right_on=["station", "runtime"])
    after = j["ftime"] - j["kickoff"]
    overlap = np.minimum(after, 3 * HOUR) - np.maximum(after - 6 * HOUR, pd.Timedelta(0))
    rain = j[(overlap >= HOUR) & j["p06"].notna()].groupby("game_id")["p06"].max()
    during = j[(after >= -HOUR) & (after <= 4 * HOUR)].groupby("game_id")[["tmp", "wsp"]].mean()
    return g.assign(rain=g["game_id"].map(rain), temp_f=g["game_id"].map(during["tmp"]), wind_mph=g["game_id"].map(during["wsp"]) * KNOTS)


def archive() -> pd.DataFrame:
    d = pd.concat([pd.read_parquet(p) for p in sorted(mos.FOLDER.glob("K*.parquet"))], ignore_index=True)
    return d.drop_duplicates(["station", "runtime", "ftime"])


def flags(g: pd.DataFrame) -> pd.DataFrame:
    """Missing forecasts stay missing: the game leaves the comparison."""
    known = g["rain"].notna() & g["temp_f"].notna()
    return g.assign(wet=((g["rain"] >= RAIN) & (g["temp_f"] >= WARM)).where(known), windy=(g["wind_mph"] >= WINDY).where(g["wind_mph"].notna()))


# --- the results ------------------------------------------------------------------------------------------------------

def under(points: pd.Series, total: pd.Series, odds: pd.Series) -> np.ndarray:
    """Profit per unit on the under. Points on the total are a push."""
    o = odds.fillna(NO_PRICE).to_numpy(float)
    win = np.where(o > 0, o / 100, 100 / np.abs(o))
    return np.where(points < total, win, np.where(points > total, -1.0, 0.0))


def settled(g: pd.DataFrame) -> pd.DataFrame:
    g = g.dropna(subset=["home_score", "away_score", "total_line"])
    points = g["home_score"] + g["away_score"]
    return g.assign(points=points, miss=points - g["total_line"], under=under(points, g["total_line"], g["under_odds"]))


def _boot(point: float, draws: np.ndarray, n: int, games: int, level: float) -> Boot:
    low, high = np.quantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return Boot(float(point), float(low), float(high), n, games, float(min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean()))))


def gap(g: pd.DataFrame, flag: str, level: float = LEVEL) -> Boot | None:
    """Points less the closing total: flagged games less the season's others, seasons weighted by their flagged games."""
    g = g[g[flag].notna()]
    parts = [(s.loc[s[flag] == True, "miss"].to_numpy(float), s.loc[s[flag] == False, "miss"].to_numpy(float)) for _, s in g.groupby("season")]  # noqa: E712
    parts = [(a, b) for a, b in parts if len(a) and len(b)]
    n = sum(len(a) for a, _ in parts)
    if n < 10:
        return None
    rng, draws = np.random.default_rng(SEED), np.zeros(RESAMPLES)
    for a, b in parts:
        draws += len(a) / n * (rng.choice(a, (RESAMPLES, len(a))).mean(axis=1) - rng.choice(b, (RESAMPLES, len(b))).mean(axis=1))
    return _boot(sum(len(a) / n * (a.mean() - b.mean()) for a, b in parts), draws, n, len(g), level)


def profit(g: pd.DataFrame, level: float = LEVEL) -> Boot | None:
    """Mean profit on the under, resampling games within season."""
    if len(g) < 10:
        return None
    rng, draws = np.random.default_rng(SEED), np.zeros(RESAMPLES)
    for _, s in g.groupby("season"):
        x = s["under"].to_numpy(float)
        draws += rng.choice(x, (RESAMPLES, len(x))).sum(axis=1) / len(g)
    return _boot(g["under"].mean(), draws, len(g), len(g), level)


def verdict(g: pd.DataFrame, flag: str) -> dict:
    hit = g[g[flag] == True]  # noqa: E712
    points, money, recent = gap(g, flag), profit(hit), hit.loc[hit["season"] >= RECENT, "under"].mean()
    return {"points": points, "profit": money, "recent": float(recent), "passes": bool(points and money and points.high < 0 and money.low > 0 and recent > 0)}


# --- the report -------------------------------------------------------------------------------------------------------

def pts(b: Boot | None) -> str:
    return "–" if b is None else f"{b.value:+.1f} ({b.low:+.1f} to {b.high:+.1f})"


def pct(b: Boot | None) -> str:
    return "–" if b is None else f"{100 * b.value:+.1f}% ({100 * b.low:+.1f} to {100 * b.high:+.1f})"


def line(name: str, g: pd.DataFrame, flag: str) -> list[str]:
    hit = g[g[flag] == True]  # noqa: E712
    won, lost = (hit["under"] > 0).sum(), (hit["under"] < 0).sum()
    return [name, f"{len(hit):,}", f"{won / max(won + lost, 1):.1%}", pts(gap(g, flag, 0.95)), pct(profit(hit, 0.95)), f"{(hit['under'].groupby(hit['season']).sum() > 0).sum()} of {hit['season'].nunique()}"]


HEAD = ["Under when", "Games", "Won", "Points against the total (95%)", "Profit per unit (95%)", "Winning seasons"]


def others(g: pd.DataFrame) -> pd.DataFrame:
    known = g["wet"].notna()
    return g.assign(
        rain30=((g["rain"] >= 30) & (g["temp_f"] >= WARM)).where(known), rain70=((g["rain"] >= 70) & (g["temp_f"] >= WARM)).where(known),
        wind15=(g["wind_mph"] >= 15).where(g["wind_mph"].notna()), wet_calm=((g["wet"] == True) & (g["windy"] == False)).where(known),  # noqa: E712
        dry_windy=((g["wet"] == False) & (g["windy"] == True)).where(known), both=((g["wet"] == True) & (g["windy"] == True)).where(known),  # noqa: E712
        snow=((g["rain"] >= RAIN) & (g["temp_f"] < WARM)).where(known), cold=(g["temp_f"] < 32).where(g["temp_f"].notna()))


NAMES = {"wet": "Rain 50%+ (AW-1)", "windy": "Wind 10+ mph (AW-2)", "rain30": "Rain 30%+", "rain70": "Rain 70%+", "wind15": "Wind 15+ mph", "wet_calm": "Rain, no wind",
         "dry_windy": "Wind, no rain", "both": "Rain and wind", "snow": "Snow likely (50%+, under 35°F)", "cold": "Below freezing"}
ERAS = ((2000, 2005), (2006, 2011), (2012, 2017), (2018, 2022), (2023, 2026))


def report(day: pd.DataFrame, morning: pd.DataFrame, seen: pd.DataFrame, v: dict[str, dict], commit: str, now: str) -> str:
    first = [[NAMES[f], f"{(day[f] == True).sum():,}", pts(v[f]["points"]), pct(v[f]["profit"]), f"{100 * v[f]['recent']:+.1f}%", "**passes**" if v[f]["passes"] else "**not proven**"] for f in ("wet", "windy")]  # noqa: E712
    eras = [line(f"{NAMES[f]}, {a}–{b}", day[day["season"].between(a, b)], f) for f in ("wet", "windy") for a, b in ERAS]
    return "\n".join(["# Rain and wind forecasts against closing totals, 2000–2026 (MS-144)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_rain_totals`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum AW. These are largely the games the rain claim was found on, so this checks it and does not confirm it. **Analysis, not betting advice.**", "",
        table(["Test, forecast the day before", "Games", "Points against the total (97.5%)", "Profit on the under (97.5%)", f"Profit since {RECENT}", "Verdict"], first), "",
        f"{len(day):,} outdoor games; {day['wet'].isna().sum()} without a rain forecast and {day['windy'].isna().sum()} without a wind forecast are left out.", "",
        "## Beside it (never claimed)", "", "By era:", "", table(HEAD, eras), "", "Other conditions, forecast the day before:", "",
        table(HEAD, [line(n, day, f) for f, n in NAMES.items() if f not in ("wet", "windy")]), "", "Forecast on the morning of the game:", "",
        table(HEAD, [line(NAMES[f], morning, f) for f in ("wet", "windy")]), "", "Weather at the game itself, which nobody knew beforehand:", "",
        table(HEAD, [line(n, seen, f) for f, n in (("wet", "Rain in the league's description"), ("windy", "Measured wind 10+ mph"))]), "",
        "By season, rain 50%+:", "", table(["Season", "Bets", "Won", "Lost", "Units"], [[str(y), str(len(x)), str((x["under"] > 0).sum()), str((x["under"] < 0).sum()), f"{x['under'].sum():+.1f}"]
                                                                                 for y, x in day[day["wet"] == True].groupby("season")]), "",  # noqa: E712
        "_Forecasts: US National Weather Service MOS, archived by the Iowa Environmental Mesonet. Scores, closing totals, prices and game weather: nflverse (CC-BY 4.0)._", ""])


def observed(g: pd.DataFrame) -> pd.DataFrame:
    text = pd.read_csv(mos.FOLDER / "game_weather_text.csv").set_index("game_id")["weather"].fillna("").str.split("Temp").str[0].str.strip()
    t = g["game_id"].map(text).fillna("")
    fell = t.str.contains("rain|shower|drizzle|storm", case=False) & ~t.str.contains(r"no rain|chance|possible|snow|threat|0%", case=False)
    return g.assign(wet=fell.astype(object).where(t != ""), windy=(g["wind"] >= WINDY).where(g["wind"].notna()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("this test has already been run once")
    g = settled(mos.outdoor(mos.schedule()))
    m = archive()
    day, morning = (others(flags(forecast(g, m, lead))) for lead in ("day", "morning"))
    v = {f: verdict(day, f) for f in ("wet", "windy")}
    now, commit = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), provenance.git_state(mos.REPO)[0]
    text = report(day, morning, observed(g), v, commit, now)
    args.out.write_text(text)
    RECORD.write_text(json.dumps({k: {"passes": x["passes"], "recent": x["recent"], "points": x["points"].__dict__, "profit": x["profit"].__dict__} for k, x in v.items()}, indent=1) + "\n")
    print(text)


if __name__ == "__main__":
    main()
