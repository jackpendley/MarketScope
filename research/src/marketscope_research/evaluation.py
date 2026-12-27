"""Evaluation boundaries and the confirmation family (research/PREREGISTRATION.md Addendum V).

Sensitivities only: no registered primary, sample or decision rule changes.

- FROZEN_AT: when each addendum that fixed a confirmation rule landed on `main` (commit time, UTC;
  conservative because it is later than the authoring time).
- frozen_first: the positions whose decision came after that freeze.
- mean_bootstrap: a mean with a 95% interval from resampling a cluster column (games by default, weeks
  for the shared-shock sensitivity), plus the draws for a two-sided bootstrap p-value.
- holm: Holm's step-down adjustment across the confirmation family.
- mean_sensitivity / slope_sensitivity: one confirmation primary with its registered game interval, the
  week-block interval and the frozen-first subset; sensitivity_lines renders them; record_family stores
  the primary's p-value for the Holm summary (run_confirmation_summary.py).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

import json
from pathlib import Path

from .football_studies import RESAMPLES, SEED
from .lake import store

FAMILY = store.REPO / "research/reports/confirmation-family.json"

FROZEN_AT = {
    "C": "2026-10-20T03:26:37Z", "D": "2026-10-20T03:26:37Z",
    "G": "2026-10-21T02:36:54Z", "H": "2026-10-21T02:36:54Z",
    "I": "2026-10-21T03:00:16Z", "J": "2026-10-21T03:09:32Z",
    "K": "2026-10-21T04:16:29Z", "L": "2026-10-21T04:16:29Z",
    "O": "2026-10-21T23:47:45Z",
    "P": "2026-10-22T17:07:52Z", "Q": "2026-10-22T17:07:52Z", "R": "2026-10-22T17:07:52Z",
    "S": "2026-10-22T17:07:52Z",
    "U": "2026-10-22T19:31:35Z",
}


def frozen_at(addendum: str) -> pd.Timestamp:
    return pd.Timestamp(FROZEN_AT[addendum])


def frozen_first(df: pd.DataFrame, decision_col: str, addendum: str) -> pd.DataFrame:
    """Rows whose decision time is strictly after the addendum's freeze."""
    return df[pd.to_datetime(df[decision_col], utc=True) > frozen_at(addendum)]


@dataclass(frozen=True)
class Boot:
    value: float
    low: float
    high: float
    n: int
    clusters: int
    p: float  # two-sided bootstrap p-value: 2 * min(share of draws <= 0, share >= 0), capped at 1


def mean_bootstrap(df: pd.DataFrame, col: str, cluster: str = "event_id", resamples: int = RESAMPLES) -> Boot:
    """Mean of `col` over rows, resampling whole clusters with replacement (5,000 draws, seed 2026)."""
    g = df.groupby(cluster)[col].agg(["sum", "count"])
    s, c = g["sum"].to_numpy(float), g["count"].to_numpy(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(g), (resamples, len(g)))
    boots = s[idx].sum(axis=1) / c[idx].sum(axis=1)
    lo, hi = np.nanquantile(boots, [0.025, 0.975])
    return Boot(float(s.sum() / c.sum()), float(lo), float(hi), len(df), len(g), boot_p(boots))


def boot_p(draws: np.ndarray) -> float:
    draws = draws[~np.isnan(draws)]
    if not len(draws):
        return 1.0
    return float(min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean())))


def holm(pvalues: dict[str, float], alpha: float = 0.05) -> dict[str, bool]:
    """Which hypotheses Holm's step-down procedure rejects at family-wise `alpha`."""
    order = sorted(pvalues, key=pvalues.get)
    m, out, stopped = len(order), {}, False
    for i, k in enumerate(order):
        stopped = stopped or pvalues[k] > alpha / (m - i)
        out[k] = not stopped
    return out


def ols_ci(df: pd.DataFrame, y: str, xs: list[str], cluster: str = "event_id",
           resamples: int = RESAMPLES) -> list[Boot]:
    """OLS coefficients of y on xs (with an intercept), each with a 95% interval from resampling whole
    clusters (5,000 draws, seed 2026)."""
    groups = [g for _, g in df.groupby(cluster)]
    X_all = np.column_stack([np.ones(len(df))] + [df[x].to_numpy(float) for x in xs])
    yv = df[y].to_numpy(float)

    def fit(X, yy):
        return np.linalg.lstsq(X, yy, rcond=None)[0][1:] if np.linalg.matrix_rank(X) == X.shape[1] else \
            np.full(len(xs), np.nan)

    pos = {k: np.flatnonzero(df[cluster].to_numpy() == k) for k in df[cluster].unique()}
    keys = sorted(pos)  # deterministic regardless of row order
    rng = np.random.default_rng(SEED)
    draws = np.empty((resamples, len(xs)))
    for b in range(resamples):
        rows = np.concatenate([pos[keys[i]] for i in rng.integers(0, len(keys), len(keys))])
        draws[b] = fit(X_all[rows], yv[rows])
    est = fit(X_all, yv)
    out = []
    for j in range(len(xs)):
        lo, hi = np.nanquantile(draws[:, j], [0.025, 0.975])
        out.append(Boot(float(est[j]), float(lo), float(hi), len(df), len(groups), boot_p(draws[:, j])))
    return out


@dataclass(frozen=True)
class Sensitivity:
    """A confirmation primary (Addendum V): `game` is the registered interval and decides; `week` resamples
    weeks (shared shocks); `frozen` is the frozen-first subset (None when it is empty)."""

    game: Boot
    week: Boot
    frozen: Boot | None
    addendum: str
    null: float = 0.0


def _shift(b: Boot, null: float) -> Boot:
    return Boot(b.value + null, b.low + null, b.high + null, b.n, b.clusters, b.p)


def mean_sensitivity(df: pd.DataFrame, col: str, *, addendum: str, decision_col: str, week_col: str = "week",
                     cluster: str = "event_id", null: float = 0.0) -> Sensitivity:
    """A mean (or share) primary. `null` is the value the claim is tested against (0.5 for a lead share):
    p-values test the mean minus `null`."""
    d = df.assign(_v=df[col].astype(float) - null)
    game = mean_bootstrap(d, "_v", cluster)
    week = mean_bootstrap(d, "_v", week_col)
    ff = frozen_first(d, decision_col, addendum)
    frozen = mean_bootstrap(ff, "_v", cluster) if len(ff) else None
    return Sensitivity(_shift(game, null), _shift(week, null), _shift(frozen, null) if frozen else None, addendum, null)


def slope_sensitivity(df: pd.DataFrame, y: str, x: str, *, addendum: str, decision_col: str,
                      week_col: str = "week", cluster: str = "event_id") -> Sensitivity:
    """A regression-slope primary (OLS of y on x with an intercept)."""
    game = ols_ci(df, y, [x], cluster)[0]
    week = ols_ci(df, y, [x], week_col)[0]
    ff = frozen_first(df, decision_col, addendum)
    frozen = ols_ci(ff, y, [x], cluster)[0] if ff[cluster].nunique() >= 3 else None
    return Sensitivity(game, week, frozen, addendum)


def _fmt(b: Boot | None, digits: int) -> str:
    if b is None:
        return "–"
    return f"{b.value:+.{digits}f} ({b.low:+.{digits}f} to {b.high:+.{digits}f})"


def sensitivity_lines(label: str, s: Sensitivity, digits: int = 3) -> list[str]:
    """Markdown table: the registered interval, the week-block interval and the frozen-first subset."""
    def row(name, b, weeks):
        return (f"| {name} | {_fmt(b, digits)} | {'–' if b is None else b.n} | "
                f"{'–' if b is None else (weeks if weeks is not None else b.clusters)} | {'–' if b is None else f'{b.p:.3f}'} |")
    return [f"**{label}**", "",
            "| Interval | Estimate (95% CI) | Rows | Clusters | Two-sided p |", "|---|---|---|---|---|",
            row("Games resampled (registered; decides)", s.game, None),
            row("Weeks resampled (shared weekly shocks)", s.week, None),
            row(f"Frozen first: decided after {frozen_at(s.addendum):%Y-%m-%d %H:%M} UTC (Addendum {s.addendum})",
                s.frozen, None), ""]


# Printed in the 2026 confirmation reports (Addendum AY).
SEEN_FIRST = {
    "props": "**Seen before this ran:** the final test (Addendum AR) had already opened 2026 prop prices from week 10 on, from another feed. This rule was frozen before that.",
    "main": "**Seen before this ran:** an exploratory scan (`reports/mass-scan-exploration.md`) had read these markets' prices through week 15. AC-1's and AC-2's rules were frozen before that.",
}


def seen_first(phase: str, what: str) -> list[str]:
    return [SEEN_FIRST[what], ""] if phase == "confirmation" else []


def record_family(key: str, *, study: str, primary: str, addendum: str, p: float, value: float, low: float,
                  high: float, claimed: bool, report: str, games: int | None = None, weeks: int | None = None,
                  direct: Boot | None = None, path: Path = FAMILY) -> dict:
    """Upsert one confirmation primary's result for the Holm summary. `claimed` is the registered rule's
    verdict; p is the two-sided p-value Addendum V uses (for a two-interval primary, the larger one).
    `direct` is a two-interval primary's second interval (Addendum R's direct-scored mean)."""
    entry = {"study": study, "primary": primary, "addendum": addendum, "p": round(float(p), 6),
             "value": round(float(value), 6), "low": round(float(low), 6), "high": round(float(high), 6),
             "claimed": bool(claimed), "games": games, "weeks": weeks, "report": report}
    if direct is not None:
        entry["direct"] = {"value": round(float(direct.value), 6), "low": round(float(direct.low), 6),
                           "high": round(float(direct.high), 6), "n": int(direct.n)}
    data = json.loads(path.read_text()) if path.exists() else {}
    data[key] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(data.items())), indent=2) + "\n")
    return entry

