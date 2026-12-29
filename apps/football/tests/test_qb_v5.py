"""ratings-v5's QB terms (qb_v5.py): first starts use only earlier games, and the split sums to v3's qb feature."""

from types import SimpleNamespace

import pandas as pd

from marketscope_football.ratings.design_v5 import QB_FEATURES
from marketscope_football.ratings.qb_v5 import QBSplit, debut_sides, debut_table
from marketscope_football.ratings.v1_2 import COLS_V5

T = pd.Timestamp("2024-09-08 17:00", tz="UTC")
GAMES = pd.DataFrame({"game_id": ["g1", "g2", "g3"], "home": ["A", "C", "A"], "away": ["B", "D", "C"],
                      "kickoff_utc": [T, T, T + pd.Timedelta(days=7)]})


def starters(rows):
    return pd.DataFrame(rows, columns=["game_id", "team", "exp_qb", "alt_qb", "p_exp", "prev_qb", "actual_qb"])


def test_first_start_counts_only_earlier_games_and_the_history():
    st = starters([("g1", "A", "q1", "q9", 1.0, None, "q1"), ("g1", "B", "vet", None, 1.0, None, "vet"),
                   ("g2", "C", "q1", None, 1.0, None, None), ("g2", "D", "q4", None, 1.0, None, "q4"),
                   ("g3", "A", "q1", None, 0.5, "q1", None), ("g3", "C", "q4", "q5", 0.5, "q3", None)])
    s = debut_sides(st, GAMES, earlier={"vet"})
    assert s[("g1", "A")] == 1.0 and s[("g1", "B")] == 0.0  # 'vet' started before the table
    assert s[("g2", "C")] == 1.0  # same kickoff as g1: q1's start there isn't known yet
    assert s[("g2", "D")] == 1.0  # his own game doesn't count as an earlier start
    assert s[("g3", "A")] == 0.0  # q1 started in g1; a missing alt_qb counts 0
    assert s[("g3", "C")] == 0.5  # q4 started in g2 (for D); q5 never started
    t = debut_table(st, GAMES, {"vet"}).set_index("game_id")["qb_debut"]
    assert (t["g1"], t["g2"], t["g3"]) == (1.0, 0.0, -0.5)


class FakeAdj:
    def side(self, game_id, team, t):
        return {"A": 2.0, "B": -1.5}[team]

    def feature(self, g):
        return self.side(g.game_id, g.home, g.kickoff_utc) - self.side(g.game_id, g.away, g.kickoff_utc)


def test_split_sums_to_the_qb_feature():
    st = starters([("g1", "A", "new", "old", 1.0, "old", None), ("g1", "B", "x", None, 1.0, "x", None)])
    g = SimpleNamespace(game_id="g1", home="A", away="B", kickoff_utc=T)
    f = QBSplit(FakeAdj(), st).features(g)
    assert f == {"qb_change": 2.0, "qb_same": 1.5}
    assert f["qb_change"] + f["qb_same"] == FakeAdj().feature(g)


def test_v5_columns_replace_qb():
    assert "qb" not in COLS_V5 and all(c in COLS_V5 for c in QB_FEATURES)
