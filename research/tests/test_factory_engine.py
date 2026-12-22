"""MS-109: the engine finds a planted edge, finds nothing in noise, and counts games, not bets."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research.factory import engine as en


def make(edge: float, seed: int = 0, games: int = 400, conds: int = 24, copies: int = 1) -> en.Slate:
    """Random conditions in groups of two; bets that meet conditions 0 and 2 are worth `edge` more."""
    rng = np.random.default_rng(seed)
    game = np.repeat(np.arange(games), copies)
    masks = np.repeat(rng.random((games, conds)) < 0.5, copies, axis=0)
    value = np.repeat(rng.normal(0, 0.15, games), copies) + edge * (masks[:, 0] & masks[:, 2])
    cell = en.Cell("totals", "best", 24, game, np.zeros(len(game), int), value, np.zeros(len(game)),
                   [f"c{i}" for i in range(conds)], np.arange(conds) // 2, masks)
    return en.Slate("test", np.arange(games) < games // 2, 20, 20, [cell])


def run(slate):
    luck = en.Luck(len(slate.early))
    s = en.scan(slate, luck)
    return s, luck, en.threshold(s["t_early"].to_numpy(), luck)


def test_a_planted_edge_is_found_merged_and_validated():
    slate = make(0.12)
    s, _, c = run(slate)
    assert c is not None
    kept = en.merge(s[s["t_early"] >= c], slate)
    ok = en.benjamini_hochberg(en.later_p(kept, slate))
    best = kept[ok].sort_values("t_early", ascending=False).iloc[0]
    assert {0, 2} <= set(en.conditions(best))
    assert len(kept) < (s["t_early"] >= c).sum()


def test_noise_rarely_passes():
    validated = 0
    for seed in range(12):
        slate = make(0.0, seed=seed + 1)
        s, _, c = run(slate)
        if c is not None:
            kept = en.merge(s[s["t_early"] >= c], slate)
            validated += int(en.benjamini_hochberg(en.later_p(kept, slate)).sum() > 0)
    assert validated <= 2


def test_repeating_a_games_bets_adds_no_evidence():
    one, _, _ = run(make(0.05))
    ten, _, _ = run(make(0.05, copies=10))
    assert len(one) == len(ten)
    assert ten["t_early"].to_numpy() == pytest.approx(one["t_early"].to_numpy(), rel=1e-3)


def test_systems_use_one_condition_per_group_and_enough_games():
    slate = make(0.0)
    s, _, _ = run(slate)
    groups = slate.cells[0].groups
    for r in s.sample(200, random_state=1).itertuples():
        g = groups[en.conditions(r)]
        assert len(set(g)) == len(g)
    assert (s[["games_early", "games_later"]].min() >= 20).all()
    assert (s["c2"] < 0).sum() == 24


def test_generated_counts_every_rule():
    from itertools import combinations

    groups = np.array([0, 0, 0, 1, 1, 2, 3, 3])
    cell = make(0.0, conds=8).cells[0]
    cell.groups = groups
    rules = [c for w in (1, 2, 3) for c in combinations(range(8), w) if len(set(groups[list(c)])) == w]
    assert en.generated(cell) == len(rules)


def test_a_system_matches_a_direct_calculation():
    slate = make(0.1)
    s, _, _ = run(slate)
    r = s[(s["c1"] == 0) & (s["c2"] == 2) & (s["c3"] == 5)].iloc[0]
    cell = slate.cells[0]
    m = en.chosen(cell, r) & slate.early[cell.game]
    x = cell.value[m]
    assert r["games_early"] == m.sum()
    assert r["early"] == pytest.approx(x.mean(), abs=1e-5)
    assert r["t_early"] == pytest.approx(x.mean() / (x.std() / len(x) ** 0.5), rel=1e-3)


def test_a_condition_that_changes_nothing_is_not_a_new_system():
    slate = make(0.0, conds=6)
    before = len(run(slate)[0])
    cell = slate.cells[0]
    cell.masks = np.column_stack([cell.masks, np.ones(len(cell.game), bool)])
    cell.names, cell.groups = [*cell.names, "always"], np.r_[cell.groups, 99]
    assert len(run(slate)[0]) == before + 1  # "always" alone, and nothing it is added to


def test_shrinkage_pulls_noisy_estimates_harder():
    rng = np.random.default_rng(3)
    true = rng.normal(-0.04, 0.01, 4000)
    se = np.where(np.arange(4000) % 2, 0.01, 0.05)
    s = pd.DataFrame({"mean": true + rng.normal(0, se), "se": se, "prior": -0.04})
    est, spread = en.shrink(s)
    assert spread == pytest.approx(0.01, abs=0.003)
    noisy = se == 0.05
    assert est[noisy].std() < est[~noisy].std()
    top = np.argsort(-est)[:200]
    assert est[top].mean() == pytest.approx(true[top].mean(), abs=0.002)


def test_ids_ignore_condition_order():
    a = en.system_id("prices", "spreads", "best", 24, ["home", "underdog"])
    assert a == en.system_id("prices", "spreads", "best", 24, ["underdog", "home"])
    assert a != en.system_id("prices", "spreads", "best", 48, ["home", "underdog"])


def test_benjamini_hochberg():
    assert list(en.benjamini_hochberg(np.array([0.001, 0.9, 0.04, 0.3]))) == [True, False, True, False]
    assert not en.benjamini_hochberg(np.array([0.5, 0.9])).any()
