"""Score every one- to three-condition system and compare the results with luck (Addendum AJ).

A cell holds one market, price source and time before kickoff: a table of candidate bets, at most one per game and
side. A system is a set of conditions on that table. Each game's bets are summed first, so a game is one observation
however many bets it carries.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

WORLDS, VALIDATION_WORLDS = 200, 2000
FDR, LEAST_T, MAX_OVERLAP = 0.10, 1.5, 0.5
SD_FLOOR = 0.01  # per game: a price barely moves in its last hour, and a zero spread isn't certainty
GRID = np.arange(LEAST_T, 12.0, 0.05)
CHUNK = 4000
SEED = 2026


@dataclass
class Cell:
    market: str
    source: str
    hours: int | None
    game: np.ndarray    # index of the game in the slate, sorted
    side: np.ndarray    # 0 home or over, 1 away or under
    value: np.ndarray   # profit per unit, by the slate's measure
    prior: np.ndarray   # what the bet looked worth before anything was selected
    names: list[str]
    groups: np.ndarray  # one group number per condition, in order
    masks: np.ndarray   # bets x conditions, bool


@dataclass
class Slate:
    name: str
    early: np.ndarray   # per game: True in the early period
    least_early: int
    least_later: int
    cells: list[Cell] = field(default_factory=list)


def system_id(slate: str, market: str, source: str, hours: int | None, conditions: list[str]) -> str:
    text = "|".join([slate, market, source, str(hours), *sorted(conditions)])
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def signs(games: int, worlds: int, seed: int = SEED) -> np.ndarray:
    """worlds x games of random +-1: one flip per game, shared by every system."""
    return np.random.default_rng(seed).choice(np.array([-1, 1], np.float32), (worlds, games))


def by_game(rows: np.ndarray, starts: np.ndarray) -> np.ndarray:
    return np.add.reduceat(rows, starts, axis=0)


def moments(total: np.ndarray, count: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(mean per bet, standard error, each game's deviation) from games x systems sums and bet counts."""
    n = np.maximum(count.sum(0), 1)
    mean = total.sum(0) / n
    dev = total - mean * count
    played = (count > 0).sum(0)
    return mean, np.sqrt(np.maximum((dev**2).sum(0), played * SD_FLOOR**2)) / n, dev


def _pairs(groups: np.ndarray) -> np.ndarray:
    i, j = np.triu_indices(len(groups), 1)
    return np.column_stack([i, j])[groups[i] != groups[j]]


def _extend(sets: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Every (i, j) with every later k of another group."""
    if not len(sets):
        return np.empty((0, 3), int)
    k = np.arange(len(groups))
    ok = (k[None, :] > sets[:, 1:2]) & (groups[None, :] != groups[sets[:, 1]][:, None]) & (
        groups[None, :] != groups[sets[:, 0]][:, None])
    r, c = np.nonzero(ok)
    return np.column_stack([sets[r], c])


def generated(cell: Cell) -> int:
    """How many one- to three-condition rules the cell's conditions make, before any are left out."""
    e = [1, 0, 0, 0]
    for n in np.bincount(cell.groups):
        for k in (3, 2, 1):
            e[k] += e[k - 1] * int(n)
    return sum(e[1:])


class Luck:
    """How often systems with no edge reach each t, over all worlds."""

    def __init__(self, games: int, worlds: int = WORLDS):
        self.flip = signs(games, worlds)
        self.counts = np.zeros((worlds, len(GRID) + 1), np.int64)
        self.best = np.full(worlds, -np.inf)

    def add(self, dev: np.ndarray, se_sum: np.ndarray, games: np.ndarray) -> None:
        t = (self.flip[:, games] @ dev) / se_sum
        self.best = np.maximum(self.best, t.max(axis=1))
        w, s = np.nonzero(t >= LEAST_T)
        at = np.minimum(((t[w, s] - LEAST_T) / 0.05).astype(int), len(GRID))
        np.add.at(self.counts, (w, at), 1)

    def passing(self) -> np.ndarray:
        """worlds x thresholds: systems at or above each grid value."""
        return self.counts[:, ::-1].cumsum(axis=1)[:, ::-1][:, : len(GRID)]


def scan(slate: Slate, luck: Luck) -> pd.DataFrame:
    """Every distinct system with enough games in both periods."""
    out = []
    for c, cell in enumerate(slate.cells):
        if not len(cell.game):
            continue
        starts = np.r_[0, np.flatnonzero(np.diff(cell.game)) + 1]
        games = cell.game[starts]
        early = slate.early[games]
        masks = cell.masks.astype(np.float32)
        v, prior = cell.value.astype(np.float32)[:, None], cell.prior.astype(np.float32)[:, None]
        mark = np.random.default_rng(SEED).random((1, len(v)))
        seen: set[float] = set()
        sets = np.arange(masks.shape[1])[:, None]
        while len(sets):
            alive = []
            for a in range(0, len(sets), CHUNK):
                part = sets[a : a + CHUNK]
                m = masks[:, part[:, 0]].copy()
                for x in range(1, part.shape[1]):
                    m *= masks[:, part[:, x]]
                count = by_game(m, starts)
                has = count > 0
                ok = (has[early].sum(0) >= slate.least_early) & (has[~early].sum(0) >= slate.least_later)
                if not ok.any():
                    continue
                part, m, count = part[ok], m[:, ok], count[:, ok]
                alive.append(part)
                # A condition that changes no bet makes the same system again: keep the simplest.
                key = np.round((mark @ m)[0], 6)
                new = np.zeros(len(key), bool)
                for q, k in enumerate(key):
                    if k not in seen:
                        seen.add(k)
                        new[q] = True
                part, m, count = part[new], m[:, new], count[:, new]
                if not len(part):
                    continue
                total = by_game(m * v, starts)
                me, se, dev = moments(total[early], count[early])
                ml, sl, _ = moments(total[~early], count[~early])
                mean, s, _ = moments(total, count)
                luck.add(dev, se * np.maximum(count[early].sum(0), 1), games[early])
                full = np.full((len(part), 3), -1)
                full[:, : part.shape[1]] = part
                out.append(pd.DataFrame({
                    "cell": c, "c1": full[:, 0], "c2": full[:, 1], "c3": full[:, 2],
                    "games_early": (count[early] > 0).sum(0), "early": me, "t_early": me / se,
                    "games_later": (count[~early] > 0).sum(0), "later": ml, "t_later": ml / sl,
                    "bets": count.sum(0).astype(int), "mean": mean, "se": s, "prior": (m * prior).sum(0) / m.sum(0)}))
            sets = np.concatenate(alive) if alive else np.empty((0, 1), int)
            width = sets.shape[1]
            if width == 1:
                kept = np.zeros(len(cell.groups), bool)
                kept[sets[:, 0]] = True
                sets = _pairs(cell.groups)
                sets = sets[kept[sets].all(axis=1)]
            elif width == 2:
                sets = _extend(sets, cell.groups)
                sets = sets[kept[sets].all(axis=1)]
            else:
                break
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def threshold(t: np.ndarray, luck: Luck, rate: float = FDR) -> float | None:
    """The lowest t where luck alone would supply at most `rate` of what passes."""
    real = (t[None, :] >= GRID[:, None]).sum(1)
    expected = luck.passing().mean(0)
    ok = (real > 0) & (expected <= rate * real)
    return float(GRID[np.argmax(ok)]) if ok.any() else None


def conditions(r) -> list[int]:
    return [int(x) for x in (r.c1, r.c2, r.c3) if x >= 0]


def chosen(cell: Cell, r) -> np.ndarray:
    return cell.masks[:, conditions(r)].all(axis=1)


def merge(systems: pd.DataFrame, slate: Slate, most: float = MAX_OVERLAP) -> pd.DataFrame:
    """Strongest first, drop systems sharing more than `most` of their bets (game and side) with one kept."""
    kept, bets = [], np.zeros((0, 2 * len(slate.early)), np.float32)
    for r in systems.sort_values("t_early", ascending=False).itertuples():
        cell = slate.cells[r.cell]
        m = chosen(cell, r)
        x = np.zeros(bets.shape[1], np.float32)
        x[2 * cell.game[m] + cell.side[m]] = 1
        if len(kept):
            both = bets @ x
            if (both / (bets.sum(1) + x.sum() - both)).max() > most:
                continue
        kept.append(r.Index)
        bets = np.vstack([bets, x])
    return systems.loc[kept]


def later_p(systems: pd.DataFrame, slate: Slate, worlds: int = VALIDATION_WORLDS) -> np.ndarray:
    """One-sided p for a positive mean in the later period, from `worlds` random sign flips."""
    flip, out = signs(len(slate.early), worlds, SEED + 1), []
    for r in systems.itertuples():
        cell = slate.cells[r.cell]
        m = chosen(cell, r) & ~slate.early[cell.game]
        total = np.bincount(cell.game[m], cell.value[m], len(slate.early))
        count = np.bincount(cell.game[m], minlength=len(slate.early))
        dev = total - total.sum() / count.sum() * count
        out.append((1 + (flip @ dev.astype(np.float32) >= total.sum()).sum()) / (worlds + 1))
    return np.array(out)


def benjamini_hochberg(p: np.ndarray, rate: float = FDR) -> np.ndarray:
    if not len(p):
        return np.zeros(0, bool)
    order = np.argsort(p)
    ok = p[order] <= rate * np.arange(1, len(p) + 1) / len(p)
    out = np.zeros(len(p), bool)
    if ok.any():
        out[order[: np.flatnonzero(ok).max() + 1]] = True
    return out


def shrink(s: pd.DataFrame) -> tuple[np.ndarray, float]:
    """Empirical Bayes: each mean pulled toward the slate's line of mean on prior, by its own noise. Returns the
    estimates and the spread of true edges around that line."""
    x, y, w = s["prior"].to_numpy(float), s["mean"].to_numpy(float), 1 / s["se"].to_numpy(float) ** 2
    if np.ptp(x) > 1e-9:
        b, a = np.polyfit(x, y, 1, w=np.sqrt(w))
        line = a + b * x
    else:
        line = np.full(len(y), np.average(y, weights=w))
    tau2 = max(0.0, float(np.average((y - line) ** 2 - 1 / w, weights=w)))
    return line + tau2 / (tau2 + 1 / w) * (y - line), tau2**0.5
