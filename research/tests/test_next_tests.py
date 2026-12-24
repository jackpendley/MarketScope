"""MS-143: the two follow-up tests. All games, players and prices here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_final_test as ft
from marketscope_research import run_next_tests as nt
from marketscope_research import touchdown_prices as td
from tests.test_final_test import quote


def test_only_big_gaps_at_the_two_books_count_and_the_price_paid_is_worse():
    def q(book, over, h=6.0):
        return pd.DataFrame([quote("g", h, "pinnacle", 0.5), {**quote("g", h, book, 0.5), "over": over}])
    b = nt.big_gaps(q("betmgm", 2.10))
    assert b["price"].tolist() == [pytest.approx(2.06)] and b["claimed"].iloc[0] == pytest.approx(0.05)
    assert nt.big_gaps(q("betmgm", 2.06)).empty and nt.big_gaps(q("fanduel", 2.10)).empty and nt.big_gaps(q("hardrockbet", 2.10, 24.0)).empty


def touchdowns(us_knows: bool, games: int = 500, seed: int = 3):
    """Each player's true chance. Pinnacle sees it with noise; the US books see it with other noise, or see nothing Pinnacle doesn't."""
    rng, rows, hits = np.random.default_rng(seed), [], []
    for i in range(games):
        for k in range(8):
            true = rng.normal(-0.9, 0.7)
            sharp = true + rng.normal(0, 0.35)
            other = true + rng.normal(0, 0.35) if us_knows else sharp + rng.normal(0, 0.35)
            row = {"game_id": f"g{i:03d}", "h": 6.0, "who": f"p{k}", "market": "any"}
            p, u = 1 / (1 + np.exp(-sharp)), 1 / (1 + np.exp(-other))
            rows += [{**row, "book": "pinnacle", "yes": True, "price": 1 / (p + 0.03)}, {**row, "book": "pinnacle", "yes": False, "price": 1 / (1 - p + 0.03)}]
            rows += [{**row, "book": b, "yes": True, "price": 1 / u} for b in ("fanduel", "betmgm")]
            hits.append({"game_id": row["game_id"], "who": row["who"], "any": float(rng.random() < 1 / (1 + np.exp(-true)))})
    return pd.DataFrame(rows), pd.DataFrame(hits)


def test_the_blend_passes_when_the_other_books_know_something_and_not_otherwise():
    rule = {"margin_share": 0.5, "power": 1.0, "pinnacle_weight": 0.5}
    good = nt.weighted(nt.gain(nt.both(*touchdowns(True)), rule), "better", nt.LEVEL)
    bad = nt.weighted(nt.gain(nt.both(*touchdowns(False)), rule), "better", nt.LEVEL)
    assert good.n == 4000 and nt.below(good) and not nt.below(bad)
    assert not nt.below(None)


def test_a_player_seen_at_several_looks_counts_once_and_needs_two_books():
    t, hits = touchdowns(True, games=12)
    d = nt.both(pd.concat([t, t.assign(h=1.5)]), hits)
    assert len(d) == 192 and d["w"].sum() == pytest.approx(96)
    assert nt.both(t[t["book"] != "betmgm"], hits).empty


def test_the_blend_fit_finds_the_margin_split():
    t, hits = touchdowns(True, games=1500)
    fit = nt.fit_blend(nt.both(t, hits))
    assert 0.8 <= fit["power"] <= 1.3 and 0.0 <= fit["margin_share"] <= 1.5


def test_the_frozen_blend_and_the_registered_numbers():
    import json
    assert json.loads(nt.BLEND.read_text()) == {"margin_share": 0.5805, "power": 1.1828, "pinnacle_weight": 0.5, "min_books": 2}
    assert (nt.BOOKS, nt.LEAST, nt.WORSE, nt.LEVEL) == (("betmgm", "hardrockbet"), 0.04, 0.04, 0.975)
    assert nt.MIN_BOOKS == 2 and td.SHARP == "pinnacle" and ft.SEALED == (2025, 2026)
