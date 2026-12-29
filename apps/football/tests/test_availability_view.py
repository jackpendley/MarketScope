"""The matchup injuries view (MS-061): every listed player, the terms of the estimate, the IR arithmetic and
the QBs, on a synthetic season with a stub model."""

from types import SimpleNamespace

import pandas as pd
import pytest

from marketscope_football.ratings import availability_view as av
from marketscope_football.ratings.availability_adj import absences
from marketscope_football.ratings.version import V1_1

T0 = pd.Timestamp("2026-09-13 17:00", tz="UTC")
W = {"qb": 0.5, "avail_ol": -0.7, "avail_skill": -0.9, "avail_db": -0.5}
SIDE = {"KC": -1.2, "NE": 0.4}
RATING = {"QB1": 0.10, "QB2": -0.08, "NQB": 0.02, "NQB2": -0.12}


def season():
    g = pd.DataFrame({"game_id": [f"2026_0{w}_NE_KC" for w in range(1, 6)], "season": 2026, "game_type": "REG",
                      "week": range(1, 6), "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(5)],
                      "home": "KC", "away": "NE", "neutral": False})
    g["margin"] = [3.0, -7.0, 10.0, 1.0, None]
    return g


def setup(monkeypatch, unplayed_from=5):
    g = season()
    g.loc[g["week"] >= unplayed_from, "margin"] = None
    played = g["game_id"][:4]
    snaps = pd.DataFrame(
        [(gid, "KC", p, grp, sh) for i, gid in enumerate(played)
         for p, grp, sh in (("T1", "ol", 1.0), ("C1", "db", 0.9 if i < 3 else 0.0), ("GONE", "ol", 0.8),
                            ("W1", "skill", 0.7 if i == 0 else 0.0))],
        columns=["game_id", "team", "player", "group", "share"])
    inj = pd.DataFrame([(2026, 5, "KC", "T1", "OL", "Questionable", "Limited Participation in Practice"),
                        (2026, 5, "NE", "NQB", "QB", "Questionable", "Limited Participation in Practice")],
                       columns=["season", "week", "team", "gsis_id", "position", "report_status", "practice_status"])
    detail = pd.DataFrame(
        [(2026, w, "KC", p, p, pos, st, code) for w in range(1, 6) for p, pos, st, code in (
            ("T1", "T", "ACT", "A01"),
            ("C1", "CB", "RES" if w >= 4 else "ACT", "R01" if w >= 4 else "A01"),
            ("W1", "WR", "RES" if w >= 2 else "ACT", "R48" if w == 5 else ("R01" if w >= 2 else "A01")),
            ("QB1", "QB", "RES" if w == 5 else "ACT", "R01" if w == 5 else "A01"),
            ("QB2", "QB", "ACT", "A01"),
            ("GONE", "G", "ACT", "A01")) if not (p == "GONE" and w == 5)]
        + [(2026, w, "NE", p, p, "QB", "ACT", "A01") for w in range(1, 6) for p in ("NQB", "NQB2")],
        columns=["season", "week", "team", "gsis_id", "name", "position", "status", "code"])
    rosters = detail[["season", "week", "team", "gsis_id", "status"]]
    monkeypatch.setattr(av, "load_snaps", lambda *a, **k: snaps)
    monkeypatch.setattr(av, "load_injury_status", lambda *a, **k: inj)
    monkeypatch.setattr(av, "load_roster_status", lambda *a, **k: rosters)
    monkeypatch.setattr(av, "load_roster_detail", lambda *a, **k: detail)
    monkeypatch.setattr(av, "load_reserve", lambda *a, **k: pd.DataFrame(columns=["season", "week", "team", "gsis_id"]))
    monkeypatch.setattr(av, "player_names", lambda: {})
    model = SimpleNamespace(layer=SimpleNamespace(w=W), qb=SimpleNamespace(
        tracker=SimpleNamespace(rating=lambda pid, t: RATING.get(pid, -0.1)),
        side=lambda game_id, team, t: SIDE[team]))
    starters = pd.DataFrame([("2026_05_NE_KC", "KC", "QB2", None, 1.0, "QB1"),
                             ("2026_05_NE_KC", "NE", "NQB", "NQB2", 0.637, "NQB")],
                            columns=["game_id", "team", "exp_qb", "alt_qb", "p_exp", "prev_qb"])
    rows = pd.DataFrame(av.view_rows(model, g, g.iloc[[4]], starters, V1_1)).set_index(["team", "player_id"])
    return g, snaps, inj, rosters, rows


def test_the_non_qb_terms_add_up_to_the_estimates_absences(monkeypatch):
    g, snaps, inj, rosters, rows = setup(monkeypatch)
    t = absences(g, snaps, inj, pd.DataFrame(columns=["season", "week", "team", "gsis_id"]), rosters=rosters)
    kc = t[(t["game_id"] == "2026_05_NE_KC") & (t["team"] == "KC")].iloc[0]
    expected = sum(W.get(f, 0.0) * kc[f] for f in kc.index if f.startswith("avail_"))
    assert rows.loc["KC"].query("qb_role.isna()")["impact"].sum() == pytest.approx(expected)
    assert rows.loc[("KC", "GONE"), "source"] == "departed" and rows.loc[("KC", "GONE"), "roster_status"] == "ABSENT"
    assert rows.loc[("KC", "GONE"), "position"] == "G"  # from his last roster row


def test_injured_reserve_shows_games_missed_and_the_four_game_minimum(monkeypatch):
    *_, rows = setup(monkeypatch)
    c1 = rows.loc[("KC", "C1")]
    assert c1["reserve_label"] == "Injured reserve" and c1["reserve_since_week"] == 4
    assert c1["games_missed"] == 1 and c1["games_until_eligible"] == 3
    assert c1["past_regular_season"]  # one regular-season game left, three still to miss
    assert c1["significant"]  # a starter (90% of his last games played) who misses
    assert c1["impact"] == pytest.approx(W["avail_db"] * 0.9 * 2 / 3)  # two of the last three team games
    w1 = rows.loc[("KC", "W1")]
    assert w1["reserve_label"] == "Injured reserve, designated to return"
    assert w1["games_missed"] == 3 and w1["games_until_eligible"] == 1 and w1["past_regular_season"]
    assert w1["impact"] == 0 and not w1["in_model"]  # out of the three-game window: the ratings carry it


def test_a_questionable_starter_counts_but_is_not_significant(monkeypatch):
    *_, rows = setup(monkeypatch)
    t1 = rows.loc[("KC", "T1")]
    assert t1["report_status"] == "Questionable" and t1["p_miss"] == pytest.approx(0.323)
    assert t1["starter_share"] == pytest.approx(1.0) and not t1["significant"]


def test_quarterbacks_carry_the_qb_term_and_flag_a_changed_or_uncertain_starter(monkeypatch):
    *_, rows = setup(monkeypatch)
    qb2, qb1 = rows.loc[("KC", "QB2")], rows.loc[("KC", "QB1")]
    assert qb2["qb_role"] == "expected" and qb2["impact"] == pytest.approx(W["qb"] * SIDE["KC"]) and qb2["significant"]
    assert qb1["qb_role"] == "previous starter" and qb1["p_miss"] == 1.0 and not qb1["significant"]
    assert qb1["reserve_label"] == "Injured reserve"
    nqb, alt = rows.loc[("NE", "NQB")], rows.loc[("NE", "NQB2")]
    assert nqb["p_miss"] == pytest.approx(0.363) and nqb["significant"]  # Questionable starter
    assert alt["qb_role"] == "alternate" and alt["p_miss"] == pytest.approx(0.637) and alt["impact"] == 0


def test_every_qb_on_the_roster_is_stored_with_his_rating(monkeypatch):
    *_, rows = setup(monkeypatch)
    qbs = rows[rows["qb_role"].notna()]
    assert qbs["qb_rating"].notna().all()
    # The model's own alternate keeps the role; KC's other QB is on injured reserve and isn't offered.
    assert dict(zip(qbs.index, qbs["qb_role"])) == {
        ("KC", "QB2"): "expected", ("KC", "QB1"): "previous starter", ("NE", "NQB"): "expected",
        ("NE", "NQB2"): "alternate"}


def test_the_alternate_is_the_healthy_backup_who_started_last_else_the_depth_chart():
    healthy = ["B", "C", "D"]
    assert av.backup_qb(healthy, ["C", "B", "A"], ["A", "D"]) == "B"  # A isn't available
    assert av.backup_qb(healthy, ["A"], ["A", "D"]) == "D"
    assert av.backup_qb(healthy, [], []) is None


def test_a_certain_starters_backups_are_stored(monkeypatch):
    """Geno Smith's case: the estimate is sure of him, and the site needs the others when he gets hurt."""
    g, *_ = setup(monkeypatch)
    detail = pd.DataFrame([(2026, 5, "NE", p, p, "QB", "ACT", "A01") for p in ("NQB", "NQB2", "NQB3")]
                          + [(2026, 5, "NE", "HURT", "HURT", "QB", "RES", "R01")],
                          columns=["season", "week", "team", "gsis_id", "name", "position", "status", "code"])
    monkeypatch.setattr(av, "load_roster_detail", lambda *a, **k: detail)
    monkeypatch.setattr(av, "load_roster_status",
                        lambda *a, **k: detail[["season", "week", "team", "gsis_id", "status"]])
    model = SimpleNamespace(layer=SimpleNamespace(w=W), qb=SimpleNamespace(
        tracker=SimpleNamespace(rating=lambda pid, t: RATING.get(pid, -0.1)),
        side=lambda game_id, team, t: SIDE[team]))
    cols = ["game_id", "team", "exp_qb", "alt_qb", "p_exp", "prev_qb", "dc1", "dc2", "actual_qb"]
    starters = pd.DataFrame(
        [("2026_03_NE_KC", "NE", "NQB3", None, 1.0, "NQB", "NQB", "NQB2", "NQB3"),
         ("2026_04_NE_KC", "NE", "NQB", None, 1.0, "NQB3", "NQB", "NQB2", "NQB"),
         ("2026_05_NE_KC", "NE", "NQB", "NQB2", 1.0, "NQB", "NQB", "NQB2", None)], columns=cols)
    rows = pd.DataFrame(av.view_rows(model, g, g.iloc[[4]], starters, V1_1))
    ne = rows[(rows["team"] == "NE")].set_index("player_id")
    assert ne["qb_role"].dropna().to_dict() == {"NQB": "expected", "NQB3": "alternate", "NQB2": "backup"}
    assert ne.loc["NQB3", "p_miss"] == 1.0 and ne.loc["NQB3", "impact"] == 0  # the estimate gave him no weight
    assert not ne.loc[["NQB2", "NQB3", "HURT"], "significant"].any()


def test_codes_without_a_documented_meaning_are_shown_as_codes():
    assert av.reserve_label("R04") == "Physically unable to perform"
    assert av.reserve_label("R59") == "Reserve list (R59)"
    assert av.reserve_label(None) is None
    assert av.unit("LT") == "other" and av.unit("T") == "ol" and av.unit("QB") == "qb" and av.unit("K") == "st"


def test_value_when_playing_is_the_group_weight_times_his_role(monkeypatch):
    *_, rows = setup(monkeypatch)
    assert rows.loc[("KC", "C1"), "value_when_playing"] == pytest.approx(0.5 * 0.9)
    assert rows.loc[("KC", "W1"), "value_when_playing"] == pytest.approx(0.9 * 0.7)  # long out, still worth it
    assert pd.isna(rows.loc[("KC", "QB2"), "value_when_playing"])


def test_games_missed_counts_unplayed_games_before_this_one(monkeypatch):
    *_, rows = setup(monkeypatch, unplayed_from=4)  # week 4 not played yet when week 5 is estimated
    assert rows.loc[("KC", "C1"), "games_missed"] == 1 and rows.loc[("KC", "W1"), "games_missed"] == 3


def test_return_rates_by_eligibility_designation_and_role():
    rates = {"rates": [{"eligibility": "first eligible game", "designated": False, "starter": True, "n": 600,
                        "rate": 0.14},
                       {"eligibility": "3+ games past", "designated": True, "starter": True, "n": 178, "rate": 0.33}]}
    assert av.return_rate(4, False, True, rates) == {"rate": 0.14, "n": 600}
    assert av.return_rate(8, True, True, rates) == {"rate": 0.33, "n": 178}
    assert av.return_rate(2, False, True, rates) is None
    assert av.return_rate(4, False, True)["n"] > 0  # the committed MS-064 rates
