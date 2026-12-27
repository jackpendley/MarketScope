"""MS-105: a player-projection model against prop prices, 2026 (research/PREREGISTRATION.md Addendum AG).

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_props_model --phase fit \
        --out reports/props-model-fit.md
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_props_model --phase discovery \
        --out reports/props-model-discovery.md

`fit` reads football data only and freezes the models (gitignored, next to the lake; their fingerprint is in the
report). `discovery` refuses to run without them. Analysis, not betting advice. Reports never carry prices.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import evaluation as evl
from . import player_data as data
from . import player_features as pf
from . import player_model as pm
from . import props, provenance, results
from .data import connect
from .lake import props as prop_store
from .lake import store
from .run_arizona_value import boot, pct
from .run_football_studies import table
from .run_props import STAT_NAMES

FROZEN = "props_model_ms105.pkl"
MIN_VALUE = 0.05
OTHER_VALUES = (0.03, 0.10)
NEEDED = 160
MAX_UNSCORED = 0.40
CLIP = (0.02, 0.98)
# Addendum AH: the model shrunk toward the market. The weights are fitted on weeks 1-9 and frozen for week 10 on.
BLEND_VALUE = 0.02
BLEND_TRIED = (0.0, 0.02, 0.04)
BLEND_FILE = Path(__file__).with_name("props_blend_ms105.json")


def frozen_path() -> Path:
    return store.lake_dir().parent / FROZEN


def _train(job: tuple[str, pd.DataFrame]) -> tuple[str, dict]:
    stat, e = job
    s = pm.select(e, stat)
    return stat, {**s, "check": pm.check(s["past"], stat, s["width"]), "model": pm.fit(e, stat, s["params"]), "rows": len(e)}


def importance(m: dict, stat: str) -> list[tuple[str, float]]:
    """How much worse the 2025 projections get when one feature is shuffled (a model fitted through 2024)."""
    past = m["past"]
    test = past[past["season"] == pm.CHECK]
    fitted = pm.fit(m["train_2024"], stat, m["params"])
    rng = np.random.default_rng(pm.SEED)
    y = test[stat].clip(lower=0)
    base = pm.mean_poisson_deviance(y, pm.predict(fitted, test, stat))
    out = []
    for c in pf.features(stat):
        x = test.copy()
        x[c] = rng.permutation(x[c].to_numpy())
        out.append((c, float(pm.mean_poisson_deviance(y, pm.predict(fitted, x, stat)) / base - 1)))
    return sorted(out, key=lambda x: -x[1])


def run_fit(out: str) -> None:
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = data.games(conn)
    games = games[games["season"] < 2026]
    d = pf.played(data.read("stats", data.SEASONS), data.read("snaps", data.SEASONS))
    inj = data.read("injuries", data.SEASONS).rename(columns={"gsis_id": "player_id"})
    f = pf.build(d, games[["game_id", "home_team", "neutral_site", "roof", "spread", "total"]], inj)
    jobs = [(s, pf.eligible(f, s)) for s in pf.STATS]
    with ProcessPoolExecutor(4) as ex:
        models = dict(ex.map(_train, jobs))
    rows, cal, top = [], [], []
    for s, e in jobs:
        m, c = models[s], models[s]["check"]
        p = m["params"]
        rows.append([STAT_NAMES[s], m["rows"], f"{p['max_leaf_nodes']} / {p['min_samples_leaf']} / {p['max_iter']}", m["width"],
                     c["n"], f"{c['mae']:.2f} vs {c['base_mae']:.2f}", f"{c['deviance']:.3f} vs {c['base_deviance']:.3f}",
                     f"{c['bias']:+.2f}", f"{c['log_loss']:.4f} vs {c['base_log_loss']:.4f}"])
        cal.append([STAT_NAMES[s], *[f"{100 * a:.0f}% → {100 * b:.0f}%" for a, b, _ in c["calibration"]]])
        imp = importance({**m, "train_2024": e[e["season"] < pm.CHECK]}, s)
        top.append([STAT_NAMES[s], "; ".join(f"`{k}` {100 * v:.1f}%" for k, v in imp[:6])])
        m["past"] = m["past"][["season", "game_id", "player_id", "mean", s]]
    blob = pickle.dumps(models)
    frozen_path().write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    commit, dirty = provenance.git_state()
    lines = ["# Player projections for props: the frozen fit (MS-105)", "",
             f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}`"
             f"{' (uncommitted changes)' if dirty else ''}._", "",
             "Pre-registered in `research/PREREGISTRATION.md`, Addendum AG. This step reads football data only: no prop "
             "price had been compared with a projection when it was written.", "",
             f"**Data:** {len(f):,} player-games, 2016–2025. Players who took offensive snaps and recorded nothing are "
             f"included as zeros. **Frozen models:** SHA-256 `{sha[:16]}`.", "",
             "## Settings (2022–24, rolling) and the 2025 check", "",
             table(rows, ["Model", "Training games", "Leaves / smallest leaf / trees", "Kernel width", "2025 games",
                          "Mean error vs weighted average", "Poisson deviance vs weighted average", "Bias",
                          "Over/under log loss vs a constant"]), "",
             "The plain weighted average is each player's own average at a 10-game half-life.", "",
             "## Calibration in 2025", "",
             "Projected chance of going over a line near the projection → how often it happened, in fifths.", "",
             table(cal, ["Model", "Lowest", "Second", "Middle", "Fourth", "Highest"]), "",
             "## Which features matter", "",
             "Rise in 2025 deviance when one feature is shuffled. Features that move together share credit.", "",
             table(top, ["Model", "Largest six"]), "",
             "_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    Path(out).write_text("\n".join(lines))
    rec = provenance.run_record("MS-105 player projections (fit)",
                                [{"kind": p.name, "sha256": provenance.file_sha256(p)} for p in data.files()], [], [],
                                {"phase": "fit", "frozen_sha256": sha,
                                 "chosen": {s: {"params": m["params"], "width": m["width"]} for s, m in models.items()}})
    provenance.write_run_record(out, rec)
    print("\n".join(lines))


def market(p: props.Props, key, line: float, t: pd.Timestamp) -> tuple[float, str] | None:
    """P(over): the sharp books' no-vig price, else the mean of at least three retail books'."""
    f = p.fair(key, line, t)
    if f is not None:
        return f, "sharp"
    r, n = p.retail_fair(key, line, t, without="")
    return (r, "retail") if r is not None and n >= props.MIN_BOOKS else None


def best(p: props.Props, key, line: float, t: pd.Timestamp, over: float) -> dict[str, tuple[float, str]]:
    """The best counted retail price on each side (AE's rules: in band, stands 5 minutes, not an error)."""
    out = {}
    for i, side in enumerate(props.SIDES):
        prob = (over, 1 - over)[i]
        ok = [(x[i], b) for b in props.RETAIL if (x := p.quoted(key, line, b, t)) and props.in_band(x[i])
              and prob * x[i] - 1 <= props.MAX_EDGE and p.stands(key, line, b, side, t, x[i])]
        if ok:
            out[side] = max(ok)
    return out


def study_fixture(job: tuple[str, pd.Timestamp]) -> list[dict]:
    """Market probabilities and best prices only; projections are joined afterward."""
    fixture, kickoff = job
    p = props.Props(pd.read_parquet(prop_store.directory() / f"fixture={fixture}.parquet"))
    out = []
    for key in sorted(p.quotes):
        for h in (24, 1):
            t = kickoff - pd.Timedelta(hours=h)
            line = props.test_line(p, key, t)
            m = None if line is None else market(p, key, line, t)
            if m is None:
                continue
            row = {"event_id": fixture, "player_id": key[0], "stat": key[1], "h": h, "line": line, "market": m[0],
                   "source": m[1]}
            close = market(p, key, line, kickoff - props.EPS)
            row["close"], row["close_source"] = close or (None, None)
            row["retail"] = p.retail_fair(key, line, t, "")[0]
            row["sharp"], row["sharp_close"] = p.fair(key, line, t), p.fair(key, line, kickoff - props.EPS)
            for side, (price, book) in best(p, key, line, t, m[0]).items():
                row[side], row[f"{side}_book"] = price, book
            out.append(row)
    return out


def logit(p):
    p = np.clip(p, *CLIP)
    return np.log(p / (1 - p))


def offset_fit(x: np.ndarray, off: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    """Logistic regression of y on [1, x] with `off` at fixed weight 1, by Newton's method."""
    X = np.column_stack([np.ones(len(x)), x])
    w = np.ones(len(x)) if w is None else w
    b = np.zeros(2)
    for _ in range(25):
        p = 1 / (1 + np.exp(-(off + X @ b)))
        step = np.linalg.solve((X * (w * p * (1 - p))[:, None]).T @ X, X.T @ (w * (y - p)))
        b += step
        if np.abs(step).max() < 1e-9:
            break
    return b


def offset_boot(d: pd.DataFrame) -> evl.Boot:
    x, off, y = (d["diff"].to_numpy(), logit(d["market"].to_numpy()), d["won"].to_numpy(float))
    code, games = pd.factorize(d["event_id"])
    rng = np.random.default_rng(evl.SEED)
    draws = np.array([offset_fit(x, off, y, np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games))[code]
                                 .astype(float))[1] for _ in range(evl.RESAMPLES)])
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return evl.Boot(float(offset_fit(x, off, y)[1]), float(lo), float(hi), len(d), len(games), evl.boot_p(draws))


def value_bets(d: pd.DataFrame, least: float) -> pd.DataFrame:
    """AG-3's bets: every side worth at least `least` at the model's probability."""
    out = []
    for r in d.to_dict("records"):
        for side, prob, close in (("over", r["model"], r["close"]), ("under", 1 - r["model"], None if pd.isna(r["close"]) else 1 - r["close"])):
            price = r.get(side)
            if price is None or pd.isna(price) or prob * price - 1 < least:
                continue
            value = None if close is None or pd.isna(close) else close * price - 1
            now = (r["market"] if side == "over" else 1 - r["market"]) * price - 1
            real = None if pd.isna(r["actual"]) else props.profit(side, r["line"], price, r["actual"])
            out.append({"event_id": r["event_id"], "stat": r["stat"], "side": side, "value": value, "value_d": now,
                        "claimed": prob * price - 1, "real": real, "absent": r["absent"]})
    return pd.DataFrame(out, columns=["event_id", "stat", "side", "value", "value_d", "claimed", "real", "absent"])


def num(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{b.value:+.3f} ({b.low:+.3f} to {b.high:+.3f})"


def slope(d: pd.DataFrame, y: str = "move", x: str = "gap") -> evl.Boot | None:
    d = d.dropna(subset=[x, y])
    return evl.ols_ci(d, y, [x])[0] if len(d) > 30 and d["event_id"].nunique() > 5 else None


def weights(d: pd.DataFrame) -> tuple[float, float]:
    a, b = offset_fit(d["diff"].to_numpy(), logit(d["market"].to_numpy()), d["won"].to_numpy(float))
    return float(a), float(b)


def blended(d: pd.DataFrame, a: float, b: float) -> pd.DataFrame:
    """The market's log odds plus the model's disagreement at weight b."""
    return d.assign(blend=1 / (1 + np.exp(-(logit(d["market"].to_numpy()) + a + b * d["diff"].to_numpy()))))


def project(conn, models: dict, weeks: pd.DataFrame) -> pd.DataFrame:
    """2026 projections with the frozen models, one row per player, game and stat."""
    games = data.games(conn)
    line = data.market_24h(conn)
    now = games[games["season"] == 2026].drop(columns=["spread", "total"]).merge(line, on="game_id", how="left")
    now = now[now["game_id"].isin(weeks["game_id"])]
    games = pd.concat([games[games["season"] < 2026], now], ignore_index=True)
    stats = pd.concat([data.read("stats", data.SEASONS), pd.read_parquet(data.path("stats", 2026), columns=data.STAT_COLS)])
    snaps = pd.concat([data.read("snaps", data.SEASONS), data.snaps_2026(conn)])
    inj = pd.concat([data.read("injuries", data.SEASONS).rename(columns={"gsis_id": "player_id"}), data.injuries_2026(conn)])
    f = pf.build(pf.played(stats, snaps), games[["game_id", "home_team", "neutral_site", "roof", "spread", "total"]], inj)
    f = f[f["season"] == 2026]
    out = []
    for stat, m in models.items():
        e = pf.eligible(f, stat)
        absent = e["absent_carries"] if stat == "rushing_yards" else e["absent_targets"]
        out.append(pd.DataFrame({"game_id": e["game_id"], "key": e["key"], "stat": stat, "mean": pm.predict(m["model"], e, stat),
                                 "average": e[f"{stat}_10"], "actual": e[stat], "absent": absent}))
    out = pd.concat(out, ignore_index=True)
    return out.drop_duplicates(["game_id", "key", "stat"], keep=False)


def discovery(args) -> None:
    blob = frozen_path().read_bytes()
    models = pickle.loads(blob)
    man = store.read_manifest(store.lake_dir())
    man["kickoff"] = pd.to_datetime(man["kickoff"], utc=True)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        g = data.games(conn)
        g = g[(g["season"] == 2026) & g["event_id"].notna()]
        if args.phase == "confirmation" and not (g["game_type"].eq("SB") & g["final"]).any():
            raise SystemExit("Confirmation runs once, after the last game (Addendum AG).")
        early = (g["week"] <= 9) & (g["game_type"] == "REG")
        man = man.drop(columns=[c for c in ("week", "season", "game_type", "game_id") if c in man]).merge(
            g[early if args.phase == "discovery" else ~early][["game_id", "event_id", "week"]], on="event_id")
        proj = project(conn, models, g[early] if args.phase == "discovery" else g)
    man = man.sort_values("kickoff")
    with ProcessPoolExecutor(6) as ex:
        rows = [r for x in ex.map(study_fixture, list(man[["fixture_id", "kickoff"]].itertuples(index=False, name=None))) for r in x]
    d = pd.DataFrame(rows)
    listing = json.loads((store.lake_dir().parent / "v4_players_sport14.json").read_text())["participants"]
    names = {str(x["playerId"]): x["playerName"] for t in listing.values() for x in t["players"]}
    d["key"] = d["player_id"].map(lambda i: props.name_key(names[str(i)]) if str(i) in names else None)
    d = d.merge(man[["fixture_id", "game_id", "week"]].rename(columns={"fixture_id": "event_id"}), on="event_id")
    offered = d.groupby("h").size().to_dict()
    d = d.merge(proj, on=["game_id", "key", "stat"])
    for stat, m in models.items():
        i = d["stat"] == stat
        d.loc[i, "model"] = pm.p_over(m["past"], stat, d.loc[i, "mean"].to_numpy(), d.loc[i, "line"].to_numpy(), m["width"])
        d.loc[i, "naive"] = pm.p_over(m["past"], stat, d.loc[i, "average"].clip(lower=pm.FLOOR).to_numpy(),
                                      d.loc[i, "line"].to_numpy(), m["width"])
    d["gap"] = d["model"] - d["market"]
    d["move"] = d["close"] - d["market"]
    d["won"] = d["actual"] > d["line"]
    d["diff"] = logit(d["model"].to_numpy()) - logit(d["market"].to_numpy())
    day, hour = d[d["h"] == 24].copy(), d[d["h"] == 1].copy()

    one = slope(day)
    two = offset_boot(hour)
    bets = value_bets(day, MIN_VALUE)
    three = boot(bets)
    ps = {"AG-1": one.p if one else 1.0, "AG-2": two.p, "AG-3": three.p if three else 1.0}
    holm = evl.holm(ps)
    unscored = float(bets["value"].isna().mean()) if len(bets) else 0.0

    def verdict(k: str, b: evl.Boot | None) -> str:
        if b is None:
            return "inconclusive: too few props"
        if k == "AG-3" and (b.n < NEEDED or unscored > MAX_UNSCORED):
            return (f"inconclusive: {b.n} positions, fewer than the {NEEDED} it needs" if b.n < NEEDED
                    else f"inconclusive: {unscored:.0%} of positions have no market price at the close")
        ok = b.low > 0 and holm[k]
        if args.phase == "discovery":
            return "**passes discovery**" if ok else "**fails discovery**" + (" (the interval lies below 0)" if b.high < 0 else "")
        return "**claim**" if ok else "no claim"

    verdicts = {"AG-1": verdict("AG-1", one), "AG-2": verdict("AG-2", two), "AG-3": verdict("AG-3", three)}

    # The gap and the move share the 24-hour market price, so noise in it alone tilts AG-1's slope up. Take the gap
    # from retail prices and the move from sharp prices, and that noise is no longer shared.
    split = day.dropna(subset=["retail", "sharp", "sharp_close"]).assign(
        gap=lambda x: x["model"] - x["retail"], move=lambda x: x["sharp_close"] - x["sharp"])
    # An average of model and market. In discovery each week's weight comes from earlier weeks only; confirmation
    # uses the weights frozen on all of weeks 1-9 (Addendum AH).
    if args.phase == "discovery":
        blend = []
        for w in sorted(hour["week"].unique()):
            past, now = hour[hour["week"] < w], hour[hour["week"] == w]
            if len(past) >= 300:
                blend.append(blended(now, *weights(past)))
        blend = pd.concat(blend)
        a, b = weights(hour)
        BLEND_FILE.write_text(json.dumps({"a": round(a, 6), "b": round(b, 6), "props": len(hour), "weeks": "1-9"}, indent=1) + "\n")
        frozen = {"a": a, "b": b}
    else:
        frozen = json.loads(BLEND_FILE.read_text())
        blend = blended(hour, frozen["a"], frozen["b"])
    mixed = {t: value_bets(blend.assign(model=blend["blend"]), t) for t in BLEND_TRIED}
    chosen = mixed[BLEND_VALUE].dropna(subset=["real"])
    profit = boot(chosen.assign(value=chosen["real"]))

    def loss(x: pd.DataFrame, c: str) -> str:
        return f"{pm.log_loss(np.clip(x[c].to_numpy(float), *CLIP), x['won'].to_numpy(bool)):.4f}" if len(x) else "–"

    def real(x: pd.DataFrame) -> str:
        x = x.dropna(subset=["real"])
        return pct(boot(x.assign(value=x["real"])))

    groups = lambda x: [("**All (registered)**", x)] + [(STAT_NAMES[k], v) for k, v in x.groupby("stat")]
    bet_rows = [[label, len(x), pct(boot(x)), real(x)] for label, x in
                [*groups(bets), *[(k.capitalize(), v) for k, v in bets.groupby("side")],
                 ("Teammate share absent of 10% or more", bets[bets["absent"] >= 0.10]),
                 *[(f"Minimum value {v:.0%}", value_bets(day, v)) for v in OTHER_VALUES]]]
    sharp_only = hour[hour["source"] == "sharp"]
    did = provenance.frame_sha256(pd.DataFrame({"f": list(man["fixture_id"]), "h": [provenance.file_sha256(
        prop_store.directory() / f"fixture={x}.parquet") for x in man["fixture_id"]]}))
    commit, dirty = provenance.git_state()
    cal = hour.assign(q=pd.qcut(hour["model"], 5, labels=False)).groupby("q").agg(
        n=("won", "size"), model=("model", "mean"), market=("market", "mean"), won=("won", "mean"))
    parts = [
        f"# A player-projection model against prop prices: {args.phase} (MS-105)", "",
        f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}`"
        f"{' (uncommitted changes)' if dirty else ''} · reproduce with `marketscope_research.run_props_model --phase {args.phase}`._", "",
        "Pre-registered in `research/PREREGISTRATION.md`, Addendum AG, before any code was written. The models were frozen "
        "first (`reports/props-model-fit.md`). Intervals: 95%, 5,000 game bootstrap resamples, seed 2026; Holm across the "
        "three tests. **Analysis, not betting advice.**", "",
        f"**Sample:** {man['fixture_id'].nunique()} games. {len(day):,} props at 24 hours (of {offered.get(24, 0):,} with a "
        f"market price) and {len(hour):,} at 1 hour (of {offered.get(1, 0):,}) belong to a player who played and had enough "
        "recent opportunities to project.", "", *evl.seen_first(args.phase, "props"),
        "| Test | Result (95%) | Verdict |", "| --- | --- | --- |",
        f"| AG-1: does the price move toward the model? (slope) | {num(one)} | {verdicts['AG-1']} |",
        f"| AG-2: does the model add to the market on results? (b) | {num(two)} | {verdicts['AG-2']} |",
        f"| AG-3: value at the close of what it would bet | {pct(three)}, {len(bets)} bets | {verdicts['AG-3']} |", "",
        "## AG-1: price movement", "",
        table([[label, x["move"].notna().sum(), num(slope(x))] for label, x in groups(day)]
              + [["Teammate share absent of 10% or more", int((day["absent"] >= 0.10).sum()), num(slope(day[day["absent"] >= 0.10]))]],
              ["Props", "With a close", "Slope (95%)"]), "",
        f"- **Is that slope real, or shared noise? (added after registration)** The registered slope can lean upward by "
        f"itself: a 24-hour price that is off by chance looks far from the model and then corrects. Measuring the gap from "
        f"retail prices and the move from sharp prices removes most of that: {num(slope(split))} over {len(split):,} props.", "",
        "## AG-2: results", "",
        table([[label, len(x), num(offset_boot(x)) if len(x) > 200 else "–", loss(x, "market"), loss(x, "model"), loss(x, "naive")]
               for label, x in [*groups(hour), ("Sharp price available", sharp_only)]],
              ["Props", "Count", "b (95%)", "Log loss: market", "Model alone", "Weighted average alone"]), "",
        f"- **Blend of the two,** weighted on earlier weeks only ({len(blend):,} props): log loss {loss(blend, 'blend')} "
        f"against the market's {loss(blend, 'market')}.", "",
        "Projected chance of going over against what happened, in fifths of the model's probability:", "",
        table([[int(r.n), f"{100 * r.model:.1f}%", f"{100 * r.market:.1f}%", f"{100 * r.won:.1f}%"] for r in cal.itertuples()],
              ["Props", "Model", "Market", "Went over"]), "",
        "## AG-3: value at the close", "",
        table(bet_rows, ["Bets", "Count", "Value at the close (95%)", "Actual results, never a claim"]), "",
        f"- **What the model thought they were worth:** {100 * bets['claimed'].mean():.1f}% on average, against "
        f"{100 * bets['value_d'].mean():.1f}% at the market's own probability at that moment.",
        f"- **Left out of the test:** {unscored:.0%} of bets, with no market price at that line at the close.", "",
        "## AH-1: betting the blend instead" if args.phase == "confirmation" else
        "## Betting the blend instead (exploratory, added after registration)", "",
        f"The model's disagreement counts for only about {100 * frozen['b']:.0f}% of its size (b above), which is why betting "
        "it at face value loses. These bets use the blended probability at 1 hour, at the best counted price"
        + (", each week with a weight fitted on earlier weeks. Three thresholds were tried, so read the best one with care. "
           "Addendum AH registers 2% for week 10 onward." if args.phase == "discovery" else
           f", with the weights frozen on weeks 1–9. Registered in Addendum AH: "
           f"{'**claim**' if profit and profit.low > 0 else 'no claim'}."), "",
        table([[f"{t:.0%}" + (" (registered in Addendum AH)" if t == BLEND_VALUE else ""), len(x),
                f"{100 * (x['side'] == 'under').mean():.0f}%", f"{100 * x['claimed'].mean():+.1f}%", real(x)]
               for t, x in mixed.items()],
              ["Minimum value", "Bets", "Unders", "Value the blend expected", "Profit per unit (95%)"]), "",
        "## What this can't see", "",
        "Whether these prices could really be bet (Addendum AF decides that), prop limits, news after the final injury "
        "report, and players on injured reserve, who don't appear on that report. Props on players who didn't play are void "
        "and left out.", "",
        "_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    Path(args.out).write_text("\n".join(parts))
    record = {}
    if args.phase == "confirmation" and profit:
        verdicts["AH-1"], holm["AH-1"] = ("**claim**" if profit.low > 0 else "no claim"), profit.low > 0
    for k, b in (("AG-1", one), ("AG-2", two), ("AG-3", three), ("AH-1", profit)):
        if b is None or k not in verdicts:
            continue
        results.record_result(k if args.phase == "discovery" else f"{k}-confirmation", b.value, b.low, b.high, positions=b.n,
                              games=b.clusters, weeks=None, dataset=f"props-{did[:16]}", report=args.out)
        record[k] = {"value": b.value, "low": b.low, "high": b.high, "p": b.p, "n": b.n, "games": b.clusters,
                     "holm": bool(holm[k]), "verdict": verdicts[k].replace("*", "")}
        if args.phase == "confirmation":
            evl.record_family(f"MS-105 {k}", study="MS-105", primary=k, addendum=k[:2], p=b.p, value=b.value, low=b.low,
                              high=b.high, claimed=verdicts[k] == "**claim**", report=args.out, games=b.clusters, weeks=None)
    rec = provenance.run_record("MS-105 player projections against props",
                                [{"kind": "prop histories", "dataset_id": f"props-{did[:16]}", "fixtures": len(man)},
                                 *[{"kind": p.name, "sha256": provenance.file_sha256(p)} for p in data.files()]], [], [],
                                {"phase": args.phase, "frozen_sha256": hashlib.sha256(blob).hexdigest()})
    provenance.write_run_record(args.out, {**rec, "results": record})
    print("\n".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("fit", "discovery", "confirmation"), required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.phase == "fit":
        if frozen_path().exists():
            raise SystemExit(f"{frozen_path().name} exists: the fit is frozen (Addendum AG).")
        run_fit(args.out)
    else:
        discovery(args)


if __name__ == "__main__":
    main()
