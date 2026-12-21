"""MS-077: do MarketScope Ratings find the champion? 2003-2025 (research/PREREGISTRATION.md Addendum AB).

Descriptive by registration (the playoffs are too few games for a claim). Read-only: rating snapshots come
from the database (`DATABASE_URL`, SELECT only); games, Elo, SRS, market-implied ratings and the close come
from the evaluation harness; the bracket probabilities come from the MS-034 simulation.

    cd apps/football && PYTHONPATH=src DATABASE_URL=... .venv/bin/python -m \
        marketscope_football.ratings.champion_study --out reports/champion-lens.md
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

SEASONS = tuple(range(2003, 2026))
ERAS = {"A 2003–15": range(2003, 2016), "B 2016–22": range(2016, 2023), "C 2023–25": range(2023, 2026)}
VERSIONS = ("ratings-v1.1", "ratings-v1")  # shown version, then the sensitivity
PLAYOFF_TYPES = ("WC", "DIV", "CON", "SB")
CHECKPOINTS = ("preseason", "week 9", "end of regular season", "before the Super Bowl", "final (hindsight)")
SIMS, SEED, RESAMPLES = 10_000, 2026, 2000
EPS = 1e-12


# ---- seasons, champions, checkpoints --------------------------------------------------------------------

def last_regular_week(games: pd.DataFrame, season: int) -> int:
    return int(games.loc[(games["season"] == season) & (games["game_type"] == "REG"), "week"].max())


def season_result(games: pd.DataFrame, season: int) -> dict:
    """Champion, runner-up and the playoff field (franchise codes) from final scores."""
    po = games[(games["season"] == season) & games["game_type"].isin(PLAYOFF_TYPES) & games["margin"].notna()]
    sb = po[po["game_type"] == "SB"].iloc[0]
    champ, runner = (sb["home"], sb["away"]) if sb["margin"] > 0 else (sb["away"], sb["home"])
    return {"champion": champ, "runner_up": runner, "field": sorted(set(po["home"]) | set(po["away"])),
            "sb_week": int(sb["week"])}


def checkpoint_weeks(games: pd.DataFrame, season: int) -> dict[str, int]:
    sb = season_result(games, season)["sb_week"]
    return {"preseason": 0, "week 9": 9, "end of regular season": last_regular_week(games, season),
            "before the Super Bowl": sb - 1, "final (hindsight)": sb}


def ranks(values: dict[str, float], higher_is_better: bool = True) -> dict[str, int]:
    order = sorted(values, key=lambda t: -values[t] if higher_is_better else values[t])
    return {t: i + 1 for i, t in enumerate(order)}


# ---- D2 benchmark tables at a checkpoint ---------------------------------------------------------------

def record_tables(games: pd.DataFrame, season: int, through_week: int) -> tuple[dict, dict]:
    """Win percentage (ties broken by point differential) and point differential per game."""
    g = games[(games["season"] == season) & (games["week"] <= through_week) & games["margin"].notna()]
    rows = pd.concat([
        pd.DataFrame({"team": g["home"], "res": g["home_win"], "pd": g["margin"]}),
        pd.DataFrame({"team": g["away"], "res": 1 - g["home_win"], "pd": -g["margin"]}),
    ])
    agg = rows.groupby("team").agg(win=("res", "mean"), pd=("pd", "mean"))
    win = {t: r.win + 1e-6 * r.pd for t, r in agg.iterrows()}  # ties in win% broken by point differential
    return win, agg["pd"].to_dict()


def ridge_table(games: pd.DataFrame, season: int, through_week: int, target: str, half_life: float,
                lam: float) -> dict:
    from ..eval import design as d
    from ..eval.benchmarks import ridge_ratings

    done = games[games["margin"].notna()]
    upto = done[(done["season"] < season) | ((done["season"] == season) & (done["week"] <= through_week))]
    as_of = upto["kickoff_utc"].max() + pd.Timedelta(days=1)
    h = upto[upto["kickoff_utc"] >= as_of - pd.Timedelta(days=d.RIDGE_WINDOW_DAYS)]
    r, _ = ridge_ratings(h, target, as_of, half_life, lam)
    return r


def elo_tables(games: pd.DataFrame, wanted: set[tuple[int, int]]) -> dict[tuple[int, int], dict]:
    """538-style Elo after each wanted (season, week), replayed from the harness's first season."""
    from ..eval.benchmarks import Elo538

    elo, out = Elo538(), {}
    done = games[games["margin"].notna()]
    for (season, week), slot in done.groupby(["season", "week"], sort=True):
        elo.update(slot)
        if (season, week) in wanted:
            out[(season, week)] = dict(elo.elo)
    return out


def classic_table(games: pd.DataFrame, obs: pd.DataFrame, season: int, through_week: int) -> dict:
    from .kenpom_classic import classic_ratings, season_team_games

    if through_week == 0:
        return {}
    c = classic_ratings(season_team_games(games, obs, season, through_week))
    return dict(zip(c["team"], c["adj_em"]))


# ---- D3 playoff games -----------------------------------------------------------------------------------

def rating_predictions(games: pd.DataFrame, snaps: pd.DataFrame, hfa: float, dist) -> pd.DataFrame:
    """Ratings-only margin for every scored game: AdjEM difference from the snapshot after the previous
    week, plus the home advantage (none at a neutral site); win probability from the margin distribution."""
    em = snaps.set_index(["season", "week", "team"])["adj_em"]
    g = games[games["season"].isin(SEASONS) & games["margin"].notna()].copy()
    prev = g["week"] - 1
    h = em.reindex(pd.MultiIndex.from_arrays([g["season"], prev, g["home"]])).to_numpy()
    a = em.reindex(pd.MultiIndex.from_arrays([g["season"], prev, g["away"]])).to_numpy()
    g["margin_pred"] = h - a + np.where(g["neutral"], 0.0, hfa)
    g = g[g["margin_pred"].notna()]
    return pd.DataFrame({"model": "MarketScope Ratings", "game_id": g["game_id"], "season": g["season"],
                         "week": g["week"], "margin": g["margin_pred"], "p_home": dist.p_home(g["margin_pred"]),
                         "actual_margin": g["margin"], "home_win": g["home_win"]})


def per_game_losses(p: pd.DataFrame) -> pd.DataFrame:
    y, q = p["home_win"].to_numpy(float), np.clip(p["p_home"].to_numpy(float), EPS, 1 - EPS)
    picked = np.where(y == 0.5, 0.5, ((p["margin"].to_numpy() > 0) == (y == 1.0)).astype(float))
    return p.assign(abs_err=(p["margin"] - p["actual_margin"]).abs(),
                    log_loss=-(y * np.log(q) + (1 - y) * np.log(1 - q)),
                    brier=(q - y) ** 2, picked=picked)


METRICS = ("picked", "abs_err", "log_loss", "brier")


def season_block_ci(df: pd.DataFrame, col: str, rng: np.random.Generator) -> tuple[float, float, float]:
    """Mean of `col` with a season-block bootstrap interval (whole seasons resampled)."""
    by = df.groupby("season")[col].agg(["sum", "count"])
    s, n = by["sum"].to_numpy(), by["count"].to_numpy()
    idx = rng.integers(0, len(by), size=(RESAMPLES, len(by)))
    boot = s[idx].sum(axis=1) / n[idx].sum(axis=1)
    return float(s.sum() / n.sum()), float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))


def game_ci(x: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    idx = rng.integers(0, len(x), size=(RESAMPLES, len(x)))
    boot = x[idx].mean(axis=1)
    return float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))


def compare(scored: pd.DataFrame, reference: str = "MarketScope Ratings") -> pd.DataFrame:
    """Each model's metrics and its paired difference from the reference, on the games every model scored."""
    wide = {m: g.set_index("game_id") for m, g in scored.groupby("model")}
    common = sorted(set.intersection(*(set(g.index) for g in wide.values())))
    ref = wide[reference].loc[common]
    rows = []
    for m, g in wide.items():
        g = g.loc[common]
        row = {"model": m, "games": len(common)}
        for k in METRICS:
            rng = np.random.default_rng(SEED)
            row[k] = season_block_ci(g.reset_index(), k, rng)
            if m != reference:
                diff = g.reset_index()[["season"]].assign(d=(g[k] - ref[k]).to_numpy())
                row[f"d_{k}"] = season_block_ci(diff, "d", np.random.default_rng(SEED))
                row[f"d_{k}_game"] = game_ci(diff["d"].to_numpy(), np.random.default_rng(SEED))
        rows.append(row)
    return pd.DataFrame(rows)


# ---- D4 bracket probabilities ---------------------------------------------------------------------------

@dataclass
class Bracket:
    season: int
    sb_p: dict
    conf_p: dict
    playoff_p: dict
    field_matches: bool


def bracket_probabilities(games: pd.DataFrame, obs: pd.DataFrame, spec, burn_in_from: int = 2002) -> list[Bracket]:
    """Replay the frozen filter from `burn_in_from` and simulate each season's playoffs from the state after
    its last regular-season week (every regular-season result known)."""
    from .engine import Engine, continuity, load_params
    from .margin_dist import MarginDistribution
    from .observations import playcallers
    from .outputs import complete_slots
    from .project import load_sim_params, outcome_table, season_inputs
    from .simulate import TEAMS, simulate

    units, st, layer = load_params("model", spec.params_path)
    md = json.loads(spec.params_path.read_text())["model"]["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"])
    teams = sorted(set(games.loc[games["season"] >= burn_in_from, "home"]))
    sf, wf = continuity(games[games["season"] >= burn_in_from], playcallers())
    eng = Engine(teams, units, st, obs, sf, wf)
    shim = SimpleNamespace(engine=eng, layer=layer, qb=None, dist=dist)
    table = outcome_table(shim, load_sim_params(spec)["game_scale"])
    done = complete_slots(games[games["margin"].notna() & (games["season"] >= burn_in_from)], obs)
    out = []
    slots = list(done.groupby(["season", "week"], sort=True))
    for k, ((season, week), slot) in enumerate(slots):
        eng.begin(season, week)
        for g in slot.itertuples(index=False):
            eng.observe(g)
        if season not in SEASONS or week != last_regular_week(games, season):
            continue
        reg = games[(games["season"] == season) & (games["game_type"] == "REG")]
        inp = season_inputs(shim, games, season, set(reg["game_id"]))
        res = simulate(inp, table, SIMS, np.random.default_rng([SEED, season]), True).summary()
        field = season_result(games, season)["field"]
        sim_field = sorted(t for t, p in zip(TEAMS, res["playoff_p"]) if p > 0.5)
        out.append(Bracket(season, dict(zip(TEAMS, res["sb_p"])), dict(zip(TEAMS, res["conf_p"])),
                           dict(zip(TEAMS, res["playoff_p"])), sim_field == field))
    return out


# ---- D5 diagnostics -------------------------------------------------------------------------------------

def diagnostics(games: pd.DataFrame, snaps: pd.DataFrame, season: int, team: str) -> dict:
    lw = last_regular_week(games, season)
    s = snaps[(snaps["season"] == season) & (snaps["team"] == team)].set_index("week")
    reg = games[(games["season"] == season) & (games["game_type"] == "REG")].sort_values("kickoff_utc")
    side = [(r.home_qb_id if r.home == team else r.away_qb_id) for r in reg.itertuples() if team in (r.home, r.away)]
    side = [q for q in side if isinstance(q, str)]
    main = max(set(side), key=side.count) if side else None
    return {
        "qb_starters": len(set(side)),
        "main_qb_share": side.count(main) / len(side) if side else float("nan"),
        "last_game_other_qb": bool(side) and side[-1] != main,
        "late_change": float(s.loc[lw, "adj_em"] - s.loc[lw - 6, "adj_em"]),
        "st_share": float(s.loc[lw, "adj_st"] / s.loc[lw, "adj_em"]) if s.loc[lw, "adj_em"] else float("nan"),
    }


# ---- data -----------------------------------------------------------------------------------------------

def load_snapshots(version: str) -> pd.DataFrame:
    from ..db import connect

    with connect() as conn:
        rows = conn.execute("""SELECT season, week, team, adj_em, adj_em_rank, adj_st FROM rating_snapshots
                               WHERE model_version = %s AND season BETWEEN %s AND %s""",
                            (version, SEASONS[0], SEASONS[-1])).fetchall()
    return pd.DataFrame(rows, columns=["season", "week", "team", "adj_em", "adj_em_rank", "adj_st"])


# ---- report helpers -------------------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def share_cell(rks: list[int], top: int) -> str:
    k, n = sum(r <= top for r in rks), len(rks)
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * lo:.0f}–{100 * hi:.0f}%)"


def summary_rows(label: str, rks: list[int]) -> str:
    return (f"| {label} | {share_cell(rks, 1)} | {share_cell(rks, 3)} | {share_cell(rks, 5)} | "
            f"{np.median(rks):.0f} |")


def ci(t: tuple, digits: int = 3, signed: bool = False) -> str:
    f = f"{{:{'+' if signed else ''}.{digits}f}}"
    return f"{f.format(t[0])} ({f.format(t[1])} to {f.format(t[2])})" if len(t) == 3 else \
        f"{f.format(t[0])} to {f.format(t[1])}"


def era_of(season: int) -> str:
    return next(k for k, r in ERAS.items() if season in r)


# ---- main -----------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/champion-lens.md")
    ap.add_argument("--json", default="reports/champion-lens.json")
    args = ap.parse_args(argv)

    from ..eval.run_benchmarks import benchmark_factories, prepare
    from ..eval.walkforward import run_models
    from .engine import Engine, continuity, load_params
    from .margin_dist import MarginDistribution
    from .observations import load_observations, playcallers
    from .outputs import home_advantage_points
    from .version import V1, V1_1

    games, sigma, _ = prepare()
    games = games[games["season"] <= SEASONS[-1]]
    obs = load_observations(list(range(2002, date.today().year + 1)), "model")
    results = {s: season_result(games, s) for s in SEASONS}
    cps = {s: checkpoint_weeks(games, s) for s in SEASONS}
    snaps = {v: load_snapshots(v) for v in VERSIONS}
    lines: list[str] = []
    out_json: dict = {"generated": date.today().isoformat(), "seasons": [SEASONS[0], SEASONS[-1]]}

    # D1 -----------------------------------------------------------------------------------------------
    d1 = {}
    for v in VERSIONS:
        rank = snaps[v].set_index(["season", "week", "team"])["adj_em_rank"]
        d1[v] = pd.DataFrame([{"season": s, "champion": results[s]["champion"], "runner_up": results[s]["runner_up"],
                               **{cp: int(rank[(s, w, results[s]["champion"])]) for cp, w in cps[s].items()},
                               "runner_up_end": int(rank[(s, cps[s]["end of regular season"], results[s]["runner_up"])]),
                               "no1_final": rank.xs((s, cps[s]["final (hindsight)"]), level=["season", "week"])
                               .idxmin()} for s in SEASONS])
    shown = d1[VERSIONS[0]]

    # D2 -----------------------------------------------------------------------------------------------
    factories, tuned = benchmark_factories(games, sigma, verbose=False)
    want = {(s, cps[s][cp]) for s in SEASONS for cp in ("end of regular season", "final (hindsight)")}
    elo = elo_tables(games, want)
    d2_rows = []
    for s in SEASONS:
        champ = results[s]["champion"]
        for cp in ("end of regular season", "final (hindsight)"):
            w = cps[s][cp]
            win, pdiff = record_tables(games, s, w)
            tables = {
                "MarketScope Ratings": snaps[VERSIONS[0]].query("season == @s and week == @w")
                .set_index("team")["adj_em"].to_dict(),
                "Win %": win, "Point differential": pdiff,
                "SRS (ridge)": ridge_table(games, s, w, "margin", *tuned["SRS (ridge)"][1:3]),
                "Elo (538)": elo[(s, w)],
                "Classic KenPom": classic_table(games, obs, s, w),
                "Market-implied ratings": ridge_table(games, s, w, "close_margin",
                                                      *tuned["market-implied ratings"][1:3]),
            }
            for name, t in tables.items():
                t = {k: v for k, v in t.items() if k in set(snaps[VERSIONS[0]]["team"])}
                d2_rows.append({"season": s, "checkpoint": cp, "lens": name, "rank": ranks(t).get(champ)})
    d2 = pd.DataFrame(d2_rows)

    # D3 -----------------------------------------------------------------------------------------------
    units, st, layer = load_params("model", V1_1.params_path)
    probe = Engine(sorted(set(games["home"])), units, st, obs.iloc[:0], {}, {})
    hfa = home_advantage_points(probe, layer)
    md = json.loads(V1_1.params_path.read_text())["model"]["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"])
    factories.pop("naive home field")
    bench = run_models(games, factories, SEASONS, allow_test=True)
    scored = pd.concat([bench.merge(games[["game_id", "game_type"]], on="game_id")
                        .drop(columns=[c for c in ("total", "actual_total") if c in bench.columns]),
                        rating_predictions(games, snaps[VERSIONS[0]], hfa, dist)
                        .merge(games[["game_id", "game_type"]], on="game_id")], ignore_index=True)
    scored = per_game_losses(scored)
    playoff = scored[scored["game_type"] != "REG"]
    regular = scored[scored["game_type"] == "REG"]
    d3 = {"playoffs 2003–25": compare(playoff), "playoffs without 2025": compare(playoff[playoff["season"] != 2025]),
          "regular season 2003–25": compare(regular)}
    for era, r in ERAS.items():
        d3[f"playoffs, era {era}"] = compare(playoff[playoff["season"].isin(r)])

    # D4 -----------------------------------------------------------------------------------------------
    brackets = bracket_probabilities(games, obs, V1_1)
    d4 = []
    for b in brackets:
        res = results[b.season]
        field = res["field"]
        champ, runner = res["champion"], res["runner_up"]
        sb = {t: b.sb_p[t] for t in field}
        d4.append({"season": b.season, "field_matches": b.field_matches, "field": len(field),
                   "p_champion": sb[champ], "uniform": 1 / len(field),
                   "rank_by_p": ranks(sb)[champ],
                   "top_team": max(sb, key=sb.get), "top_p": max(sb.values()),
                   "p_finalists": (b.conf_p[champ], b.conf_p[runner]),
                   "sb_by_team": sb})
    d4 = pd.DataFrame(d4)

    # D5 -----------------------------------------------------------------------------------------------
    missed = shown[shown["end of regular season"] > 3].to_dict("records")
    d5 = pd.DataFrame([{"season": r["season"], "champion": r["champion"], "rank_end": r["end of regular season"],
                        **diagnostics(games, snaps[VERSIONS[0]], r["season"], r["champion"])} for r in missed])

    write_report(args.out, shown, d1[VERSIONS[1]], d2, d3, d4, d5, hfa)
    out_json.update(champion_ranks=shown.to_dict(orient="records"),
                    playoffs={k: [{c: (list(x) if isinstance(x, tuple) else x) for c, x in r.items()
                                   if not (isinstance(x, float) and np.isnan(x))} for r in v.to_dict("records")]
                              for k, v in d3.items()},
                    brackets=d4.drop(columns=["sb_by_team"]).assign(p_finalists=d4["p_finalists"].map(list))
                    .to_dict(orient="records"))
    Path(args.json).write_text(json.dumps(out_json, indent=1, default=float) + "\n")
    print(f"wrote {args.out} and {args.json}")


def write_report(path: str, shown: pd.DataFrame, v1: pd.DataFrame, d2: pd.DataFrame, d3: dict,
                 d4: pd.DataFrame, d5: pd.DataFrame, hfa: float) -> None:
    L = [
        "# MS-077: do MarketScope Ratings find the champion? (2003–2025)",
        "",
        f"_Generated by `marketscope_football.ratings.champion_study` on {date.today().isoformat()}. Pre-registered "
        "in `research/PREREGISTRATION.md` Addendum AB, which was committed before any result. **Descriptive:** about "
        "265 playoff games and 23 champions cannot support a claim (Addendum AB's power statement), so every number "
        "comes with an interval and no result changes a rating._",
        "",
        "Eras: **A** 2003–15, outside the 2016–22 fit window (the 2003–15 archive, ADR-097). **B** 2016–22, the fit "
        "window (in-sample for parameters). **C** 2023–25, validation and test (2025 labeled). Ratings: ratings-v1.1, "
        "the displayed version.",
        "",
        "## D1. The champion's rank by checkpoint",
        "",
        "Shares are champions ranked #1, top 3 and top 5 by AdjEM, with Wilson 95% intervals. The final checkpoint "
        "includes the playoff games, so it is hindsight. The end of the regular season is the predictive one.",
        "",
        "| Checkpoint | #1 | Top 3 | Top 5 | Median rank |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cp in CHECKPOINTS:
        L.append(summary_rows(cp, shown[cp].tolist()))
    L += ["", "**By era**, end of regular season and final:", "",
          "| Era | Seasons | End of regular season: #1 / top 3 / top 5 | Final: #1 / top 3 / top 5 |",
          "| --- | --- | --- | --- |"]
    for era, r in ERAS.items():
        e = shown[shown["season"].isin(r)]
        cell = lambda col: " / ".join(str(int((e[col] <= k).sum())) for k in (1, 3, 5))  # noqa: E731
        L.append(f"| {era} | {len(e)} | {cell('end of regular season')} | {cell('final (hindsight)')} |")
    L += ["", "**Every season** (rank of the champion by AdjEM; the runner-up's rank at the end of the regular "
          "season; the team ranked #1 after the Super Bowl):", "",
          "| Season | Champion | Pre | Wk 9 | End reg. | Before SB | Final | Runner-up (end reg.) | Final #1 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for x in shown.to_dict("records"):
        L.append(f"| {x['season']} | {x['champion']} | {x['preseason']} | {x['week 9']} | "
                 f"{x['end of regular season']} | {x['before the Super Bowl']} | {x['final (hindsight)']} | "
                 f"{x['runner_up']} ({x['runner_up_end']}) | {x['no1_final']} |")
    L += ["", f"**Sensitivity, ratings-v1:** #1 at the end of the regular season "
          f"{int((v1['end of regular season'] == 1).sum())}/{len(v1)}, top 5 "
          f"{int((v1['end of regular season'] <= 5).sum())}; final #1 {int((v1['final (hindsight)'] == 1).sum())}, "
          f"top 5 {int((v1['final (hindsight)'] <= 5).sum())}.", ""]

    L += ["## D2. The same lens on other tables", "",
          "The champion's rank in each table, all 23 seasons. Elo, SRS and market-implied ratings are point-in-time "
          "as in the evaluation harness: Elo with 538's published constants, SRS and market-implied ratings tuned on "
          "2016–22. The market-implied table is a benchmark only (rule 7).", "",
          "| Table | End reg.: #1 | Top 3 | Top 5 | Median | Final: #1 | Top 3 | Top 5 | Median |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for lens, g in d2.groupby("lens", sort=False):
        cells = []
        for cp in ("end of regular season", "final (hindsight)"):
            rk = g[g["checkpoint"] == cp]["rank"].dropna().astype(int).tolist()
            cells += [share_cell(rk, 1), share_cell(rk, 3), share_cell(rk, 5), f"{np.median(rk):.0f}"]
        L.append(f"| {lens} | " + " | ".join(cells) + " |")

    L += ["", "## D3. Every playoff game", "",
          f"Each model predicts each game from its state before the game. MarketScope Ratings: the AdjEM difference "
          f"from the snapshot after the previous week plus a {hfa:.2f}-point home edge (none at a neutral site), win "
          "probability from the frozen key-number margin distribution. Intervals: season-block bootstrap "
          f"({RESAMPLES:,} resamples); differences are the model minus the ratings (negative = the model is better "
          "on error metrics, positive = better on winners called). The game-bootstrap interval of each difference is "
          "in brackets.", ""]
    for name, t in d3.items():
        L += [f"**{name}** ({int(t['games'].iloc[0])} games)", "",
              "| Model | Winners called | Margin MAE | Log loss | Brier | Δ called | Δ MAE | Δ log loss |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for x in t.to_dict("records"):
            dd = lambda k, dg: ("–" if not isinstance(x.get(f"d_{k}"), tuple) else  # noqa: E731
                                f"{ci(x[f'd_{k}'], dg, True)} [{ci(x[f'd_{k}_game'], dg, True)}]")
            L.append(f"| {x['model']} | {100 * x['picked'][0]:.1f}% | {x['abs_err'][0]:.2f} | "
                     f"{x['log_loss'][0]:.3f} | {x['brier'][0]:.3f} | {dd('picked', 3)} | {dd('abs_err', 2)} | "
                     f"{dd('log_loss', 3)} |")
        L.append("")

    ok = d4[d4["field_matches"]]
    ll = -np.log(ok["p_champion"].clip(EPS)).mean()
    ll_u = -np.log(ok["uniform"]).mean()
    rng = np.random.default_rng(SEED)
    diff = (-np.log(ok["p_champion"].clip(EPS)) + np.log(ok["uniform"])).to_numpy()
    lo, hi = game_ci(diff, rng)
    L += ["## D4. The champion's probability before the playoffs", "",
          f"The MS-034 season simulation ({SIMS:,} seasons per year, ratings-v1.1) run from the end of each regular "
          "season. It replays the filter from 2002, which differs from the stored 2016+ ratings by at most 0.15 "
          f"points. The simulated playoff field matched the real one in {int(d4['field_matches'].sum())} of "
          f"{len(d4)} seasons"
          + ("" if d4["field_matches"].all() else
             f" (left out: {', '.join(str(s) for s in d4.loc[~d4['field_matches'], 'season'])})") + ".", "",
          f"- **Log loss of the champion's probability:** {ll:.3f} against {ll_u:.3f} for a uniform guess among the "
          f"field. Difference {ll - ll_u:+.3f} (seasons resampled: {lo:+.3f} to {hi:+.3f}).",
          f"- **The champion's rank by probability among the field:** #1 in {int((ok['rank_by_p'] == 1).sum())}, "
          f"top 3 in {int((ok['rank_by_p'] <= 3).sum())} of {len(ok)}; median {ok['rank_by_p'].median():.0f}.",
          f"- **Mean probability given to the eventual champion:** {100 * ok['p_champion'].mean():.1f}% "
          f"(uniform {100 * ok['uniform'].mean():.1f}%); to the favorite: {100 * ok['top_p'].mean():.1f}%.", "",
          "| Season | Champion | P(champion) | Rank in field | Favorite | P(favorite) | P(reach SB): champion / runner-up |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    champs = dict(zip(shown["season"], shown["champion"]))
    for r in d4.itertuples(index=False):
        L.append(f"| {r.season}{'' if r.field_matches else ' (field differs)'} | {champs[r.season]} | "
                 f"{100 * r.p_champion:.1f}% | {r.rank_by_p} | {r.top_team} | {100 * r.top_p:.1f}% | "
                 f"{100 * r.p_finalists[0]:.0f}% / {100 * r.p_finalists[1]:.0f}% |")
    allp = pd.DataFrame([{"p": p, "won": t == champs[r.season]} for r in ok.itertuples(index=False)
                         for t, p in r.sb_by_team.items()])
    bins = pd.cut(allp["p"], [0, 0.05, 0.10, 0.20, 0.35, 1.0])
    cal = allp.groupby(bins, observed=True).agg(teams=("won", "size"), mean_p=("p", "mean"), won=("won", "sum"))
    L += ["", "**Calibration** (every playoff team, pooled):", "", "| P(champion) | Teams | Mean P | Champions | Expected |",
          "| --- | --- | --- | --- | --- |"]
    for b, r in cal.iterrows():
        L.append(f"| {b} | {int(r.teams)} | {100 * r.mean_p:.1f}% | {int(r.won)} | {r.teams * r.mean_p:.1f} |")

    L += ["", "## D5. Diagnostics: champions outside the top 3 at the end of the regular season (exploratory)", "",
          "QB counts come from nflverse's schedule QB field, which is occasionally wrong (ratings-v1.1 audit). "
          "'Last game other QB' flags a final regular-season start by someone other than the season's main "
          "starter: rest or injury. Late change: AdjEM after the last regular-season week minus six weeks earlier. "
          "Special teams' share: AdjST over AdjEM at the end of the regular season.", "",
          "| Season | Champion | Rank | QB starters | Main QB share | Last game other QB | Late change | ST share |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in d5.itertuples(index=False):
        L.append(f"| {r.season} | {r.champion} | {r.rank_end} | {r.qb_starters} | {100 * r.main_qb_share:.0f}% | "
                 f"{'yes' if r.last_game_other_qb else 'no'} | {r.late_change:+.1f} | {r.st_share:+.2f} |")
    L += ["", "These are a list, not tests (Addendum AB). A pattern becomes a candidate factor only through its own "
          "pre-registration and the factor rule on all games."]
    Path(path).write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
