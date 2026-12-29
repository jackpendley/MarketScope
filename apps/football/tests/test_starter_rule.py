"""Rule R7 and ratings-v1.5's test harness (MS-166, design_v1_5.py), on synthetic teams and quarterbacks."""

import copy
import json

import pandas as pd
import pytest

from marketscope_football.ratings import v1_5
from marketscope_football.ratings.design_v1_5 import LEADS, VERSION
from marketscope_football.ratings.engine import KalmanRatings, load_params
from marketscope_football.ratings.margin_dist import MarginDistribution
from marketscope_football.ratings.qb import QBAdjuster, QBParams, expected_starters
from marketscope_football.ratings.starter_rule import espn_reports, left_hurt, next_starts, r7
from marketscope_football.ratings.version import V1_1

T0 = pd.Timestamp("2026-10-04 17:00", tz="UTC")
DAY = pd.Timedelta(days=1)
DNP, LIMITED, FULL = ("Did Not Participate In Practice", "Limited Participation in Practice",
                      "Full Participation in Practice")


def team_games(qbs, season=2026):
    return pd.DataFrame({"game_id": [f"g{i + 1}" for i in range(len(qbs))], "season": season,
                         "week": range(1, len(qbs) + 1), "kickoff_utc": [T0 + 7 * i * DAY for i in range(len(qbs))],
                         "team": "KC", "actual_qb": qbs})


def charts(*rows):
    """(week the chart precedes, QB1, QB2): published three days before that week's game."""
    return pd.DataFrame([{"season": 2026, "week": -1, "dt": T0 + (7 * (w - 1) - 3) * DAY, "team": "KC", "rank": i + 1,
                          "gsis_id": q} for w, *qbs in rows for i, q in enumerate(qbs)])


def report(*rows):
    return pd.DataFrame([{"season": 2026, "week": w, "team": "KC", "gsis_id": q, "position": "QB", "report_status": s,
                          "practice_status": p} for w, q, s, p in rows],
                        columns=["season", "week", "team", "gsis_id", "position", "report_status", "practice_status"])


def rosters(*rows):
    return pd.DataFrame([{"season": 2026, "week": w, "team": "KC", "gsis_id": q, "status": s} for w, q, s in rows],
                        columns=["season", "week", "team", "gsis_id", "status"])


HURT = pd.DataFrame([("g2", "KC", "A")], columns=["game_id", "team", "starter_id"])
NOBODY = HURT.iloc[:0]


def last(tg, ch, rep, ros=None, hurt=NOBODY, chance=0.6, lead=1, **kw):
    out = r7(tg, ch, rep, rosters() if ros is None else ros, hurt, chance, lead=lead * DAY, **kw).iloc[-1]
    return out["exp_qb"], out["alt_qb"], out["p_exp"]


def test_a_qb_inactive_and_hurt_last_game_needs_evidence_of_a_return():
    """Drake Maye's case: B started for the hurt A, and the chart still has A first."""
    tg, ch = team_games(["A", "B", None]), charts((1, "A", "B"), (2, "A", "B"), (3, "A", "B"))
    was_out = (2, "A", "Out", DNP)
    r6 = expected_starters(tg, ch, report(was_out), rule="R6", rosters=rosters(), lead=DAY)
    assert r6["exp_qb"].iloc[-1] == "A"
    assert last(tg, ch, report(was_out), lead=6)[0] == "B"
    assert last(tg, ch, report(was_out, (3, "A", None, DNP)), lead=3)[0] == "B"
    assert last(tg, ch, report(was_out, (3, "A", None, LIMITED)), lead=3)[0] == "A"
    assert last(tg, ch, report(was_out, (3, "X", "Questionable", FULL)))[0] == "A"  # statuses are final without him
    assert last(tg, ch, report(was_out, (3, "X", "Questionable", FULL)), lead=6)[0] == "B"  # too early to be final
    assert last(tg, ch, report(was_out, (3, "A", "Doubtful", LIMITED)))[0] == "B"
    # The inactive list needs an injury with it: a healthy scratch isn't hurt.
    ina = rosters((2, "A", "INA"), (2, "B", "ACT"))
    assert last(tg, ch, report((2, "A", "Questionable", LIMITED)), ina, lead=6)[0] == "B"
    assert last(tg, ch, report((2, "A", None, FULL)), ina, lead=6)[0] == "A"
    assert last(tg, ch, report(), ina, lead=6)[0] == "A"


def test_a_starter_who_left_hurt_gets_the_chance_until_his_status_is_known():
    """Geno Smith's case."""
    tg, ch = team_games(["A", "A", None]), charts((1, "A", "B"))
    assert last(tg, ch, report(), hurt=HURT, lead=6) == ("A", "B", 0.6)
    assert last(tg, ch, report(), hurt=HURT, chance=0.4, lead=6) == ("B", "A", 0.6)
    assert last(tg, ch, report(), hurt=HURT, chance={2026: 0.7}, lead=6) == ("A", "B", 0.7)
    assert last(tg, ch, report((3, "A", None, LIMITED)), hurt=HURT, lead=3)[2] == 0.6
    assert last(tg, ch, report((3, "A", None, FULL)), hurt=HURT, lead=3) == ("A", "B", 1.0)
    assert last(tg, ch, report((3, "A", "Questionable", LIMITED)), hurt=HURT)[2] == 0.637
    assert last(tg, ch, report((3, "A", "Out", DNP)), hurt=HURT)[0] == "B"
    assert last(tg, ch, report((3, "X", "Out", DNP)), hurt=HURT)[2] == 1.0  # final, and he isn't listed
    assert last(tg, ch, report(), lead=6)[2] == 1.0
    # Hurt two games ago doesn't count, and a chart that names someone else wins.
    assert last(team_games(["A", "A", "A", None]), ch, report(), hurt=HURT, lead=6)[2] == 1.0
    assert last(tg, charts((1, "A", "B"), (3, "B", "A")), report(), hurt=HURT)[::2] == ("B", 1.0)


def test_the_replacement_is_the_healthy_backup_who_started_last():
    tg, ch = team_games(["C", "D", "A", None]), charts((1, "A", "B"))
    a_out = (4, "A", "Out", DNP)
    assert expected_starters(tg, ch, report(a_out), rule="R6", rosters=rosters(), lead=DAY)["exp_qb"].iloc[-1] == "B"
    assert last(tg, ch, report(a_out))[0] == "D"
    assert last(tg, ch, report(a_out, (4, "D", "Out", DNP)))[0] == "C"
    gone = rosters(*[(3, q, "ACT") for q in "AB"])  # C and D have left the team
    assert last(tg, ch, report(a_out), gone)[0] == "B"
    assert last(tg, ch, report(a_out), changes=frozenset({"back", "hurt"}))[0] == "B"


def test_a_seasons_first_game_and_an_ordinary_week_are_r6s():
    tg, ch = team_games(["A", "A", "A"]), charts((1, "A", "B"))
    r6 = expected_starters(tg, ch, report(), rule="R6", rosters=rosters(), lead=DAY)
    new = r7(tg, ch, report(), rosters(), NOBODY, 0.6, lead=DAY)
    pd.testing.assert_frame_equal(r6, new, check_dtype=False)


def test_a_live_estimate_uses_its_own_time_but_v1_1s_chart_lead():
    tg = team_games(["A", "B", None])
    rep, ch = report((2, "A", "Out", DNP), (3, "X", "Out", DNP)), charts((3, "A", "B"))
    kick = tg["kickoff_utc"].iloc[-1]
    assert last(tg, ch, rep, now=kick - 5 * DAY)[0] == "B"  # five days out, no status is final
    assert last(tg, ch, rep, now=kick - pd.Timedelta(hours=2))[0] == "A"


def test_only_espn_out_and_injured_reserve_quarterbacks_count():
    games = pd.DataFrame({"season": 2026, "week": [2, 3], "kickoff_utc": [T0, T0 + 7 * DAY], "home": "KC", "away": "NE",
                          "margin": [3.0, None]})
    def status(position="QB", updated=T0 + DAY, back=None, status="Out", source="espn"):
        news = pd.DataFrame([{"source": source, "gsis_id": "A", "team": "KC", "position": position, "status": status,
                              "source_updated_at": updated, "return_date": back}])
        got = espn_reports(report((3, "A", None, LIMITED)), news, games, T0 + 2 * DAY)
        assert len(got) == 1
        return got["report_status"].iloc[0]
    old = T0 - 5 * DAY
    assert status() == "Out"
    assert status(updated=old) is None  # he may have played since
    assert status(updated=old, back="2026-10-20") == "Out" and status(updated=old, back="2026-10-11") is None
    assert status(status="Injured Reserve", updated=old) == "Out"
    assert status(status="Questionable", back="2026-12-20") is None  # a return date alone means nothing
    assert status(status="Doubtful") is None and status(position="WR") is None and status(source="sleeper") is None


def test_left_hurt_needs_the_note_no_return_and_another_quarterback():
    def play(i, passer=None, text="", team="NYJ"):
        return {"game_id": "g", "play_id": i, "posteam": team, "desc": text, "qb_dropback": int(passer is not None),
                "passer": passer, "passer_id": passer}
    note = "NYJ-7-G.Smith was injured during the play."
    qbs = {"G.Smith", "C.Klubnik"}
    def hurt(*plays):
        return left_hurt(pd.DataFrame(plays), qbs)["starter_id"].tolist()
    assert hurt(play(1, "G.Smith"), play(2, "G.Smith", note), play(3, "C.Klubnik")) == ["G.Smith"]
    assert hurt(play(1, "G.Smith", note), play(2, "C.Klubnik"), play(3, "G.Smith")) == []  # he came back
    assert hurt(play(1, "G.Smith"), play(2, "C.Klubnik")) == []  # benched, or hurt without a note
    assert hurt(play(1, "G.Smith"), play(2, "G.Smith", note)) == []  # the game ended
    assert hurt(play(1, "G.Smith"), play(2, "G.Smith", note), play(3, "R.Back")) == []  # a trick play
    assert hurt(play(1, "G.Smith"), play(2, "G.Smith", "NYJ-9-C.Klubnik was injured."), play(3, "C.Klubnik")) == []


def test_next_starts_counts_the_next_game_that_season_only():
    tg = pd.concat([team_games(["A", "A", "B"]), team_games(["A"], 2027).assign(
        game_id="n1", kickoff_utc=T0 + 365 * DAY)])
    hurt = pd.DataFrame([("g1", "KC", "A"), ("g2", "KC", "A"), ("g3", "KC", "B")], columns=HURT.columns)
    assert next_starts(hurt, tg)["started"].tolist() == [True, False]


# ---- the test harness reads nothing later than the estimate ------------------------------------------------------

def small_league():
    """Weeks 1-3 of a made-up 2026: KC-NE on Sundays, LV-DEN on Monday nights; the last KC-NE game is the target."""
    rows, tg = [], []
    qb = {"KC": ["K1", "K2", "K1"], "NE": ["N1", "N1", "N2"], "LV": ["L1"] * 3, "DEN": ["D1"] * 3}
    for w in range(1, 4):
        for h, a, late in (("KC", "NE", 0), ("LV", "DEN", 31)):
            k, gid = T0 + 7 * (w - 1) * DAY + pd.Timedelta(hours=late), f"2026_0{w}_{a}_{h}"
            rows.append({"game_id": gid, "season": 2026, "week": w, "game_type": "REG", "kickoff_utc": k, "home": h, "away": a,
                         "neutral": False, "margin": 3.0 * w, "total": 40.0, "home_win": 1.0})
            tg += [{"game_id": gid, "season": 2026, "week": w, "kickoff_utc": k, "team": t, "actual_qb": qb[t][w - 1]}
                   for t in (h, a)]
    games, tg = pd.DataFrame(rows), pd.DataFrame(tg).sort_values(["kickoff_utc", "game_id", "team"]).reset_index(drop=True)
    target = T0 + 14 * DAY
    x = object.__new__(v1_5.Inputs)
    x.games, x.tg = games, tg
    rep = [(2, "KC", "K1", "Out", DNP, T0 + 5 * DAY), (3, "KC", "K1", None, LIMITED, target - 3 * DAY),
           (3, "KC", "K1", "Questionable", FULL, target - 1.5 * DAY)]
    x.reports = pd.DataFrame([{"season": 2026, "week": w, "team": t, "gsis_id": q, "position": "QB", "report_status": s,
                               "practice_status": p, "public": at} for w, t, q, s, p, at in rep])
    x.rosters = pd.DataFrame([{"season": 2026, "week": w, "team": t, "gsis_id": q, "status": "ACT"} for w in (1, 2, 3)
                              for t in qb for q in {*qb[t], f"{t}-WR"}])
    x.depth = pd.DataFrame([{"season": 2026, "week": -1, "dt": T0 - 2 * DAY, "team": t, "rank": i + 1, "gsis_id": q}
                            for t in qb for i, q in enumerate(dict.fromkeys(qb[t]))])
    x.hurt = pd.DataFrame([("2026_02_NE_KC", "NE", "N1")], columns=["game_id", "team", "starter_id"])
    x.snaps = pd.DataFrame([{"game_id": g, "team": t, "player": f"{t}-WR", "group": "skill", "share": 1.0}
                            for g, t in zip(tg["game_id"], tg["team"])])
    x.qb_games = pd.DataFrame([{"game_id": g, "team": t, "passer_id": q, "dropbacks": 35, "sw": 35.0,
                                "swx": 35 * {"1": 0.15, "2": -0.15}[q[1]]} for g, t, q in
                               zip(tg["game_id"], tg["team"], tg["actual_qb"])])
    cols = [f"{c}_{v}" for c in ("pass", "rush", "succ", "ppd") for v in ("epa", "n")]
    obs = pd.DataFrame([{"game_id": g, "team": t, "st_epa": 0.5, "drives": 11.0,
                         **{c: (30.0 if c.endswith("_n") else 0.08) for c in cols}} for g, t in zip(tg["game_id"], tg["team"])])
    return x, obs, target


def run_harness(x, obs, monkeypatch):
    p = json.loads(V1_1.params_path.read_text())["model"]
    units, st, layer = load_params("model", V1_1.params_path)

    def model(*args, **kwargs):
        none = pd.DataFrame(columns=["game_id", "team", "exp_qb", "alt_qb", "p_exp", "actual_qb"])
        qb = QBAdjuster(QBParams(**p["qb"]), none, x.qb_games, layer.n_pass)
        return KalmanRatings("ratings-v1.1", ["KC", "NE", "LV", "DEN"], (units, st, layer), obs, {}, {}, 13.0, qb=qb,
                             dist=MarginDistribution(p["margin_dist"]["scale"], p["margin_dist"]["weights"])), None, obs
    monkeypatch.setattr(v1_5, "build_model", model)
    tables = {lead: v1_5.starters_at(x, lead, False, dict.fromkeys(v1_5.SEASONS, 0.6)) for lead in LEADS}
    scored = {lead: v1_5.scored_games(x.tg, lead) for lead in LEADS}
    m = v1_5.margins(x, x.games, 13.0, tables, scored).set_index(["lead", "game_id"])
    return tables, scored, m


def plant_later(x, obs, target, lead):
    """Change everything dated after T = target - lead: reports, charts, this week's rosters, and games not yet over."""
    t = target - lead * DAY
    y, o = copy.deepcopy(x), obs.copy()
    late = y.reports["public"] > t
    y.reports.loc[late, ["report_status", "practice_status"]] = ["Out", DNP]
    extra = pd.DataFrame([{"season": 2026, "week": 3, "team": s, "gsis_id": q, "position": "QB", "report_status": "Out",
                           "practice_status": DNP, "public": t + pd.Timedelta(minutes=1)} for s, q in (("KC", "K2"), ("NE", "N1"))])
    y.reports = pd.concat([y.reports, extra], ignore_index=True)
    y.rosters.loc[y.rosters["week"] == 3, "status"] = "RES"
    chart = pd.DataFrame([{"season": 2026, "week": -1, "dt": t + pd.Timedelta(minutes=1), "team": s, "rank": 1, "gsis_id": "ZZ"}
                          for s in ("KC", "NE")])
    y.depth = pd.concat([y.depth, chart], ignore_index=True)
    over = y.games["kickoff_utc"] + pd.Timedelta(hours=5) <= t
    open_games = set(y.games.loc[~over, "game_id"])
    y.games.loc[~over, ["margin", "home_win"]] = [-40.0, 0.0]
    y.tg.loc[y.tg["game_id"].isin(open_games), "actual_qb"] = "ZZ"
    y.qb_games.loc[y.qb_games["game_id"].isin(open_games), "swx"] = -60.0
    y.snaps.loc[y.snaps["game_id"].isin(open_games), "share"] = 0.1
    o.loc[o["game_id"].isin(open_games), ["pass_epa", "rush_epa", "st_epa"]] = -9.0
    y.hurt = pd.concat([y.hurt, pd.DataFrame([(g, "KC", "K1") for g in open_games], columns=y.hurt.columns)])
    return y, o


@pytest.mark.parametrize("lead", LEADS)
def test_nothing_later_than_the_estimate_is_read(lead, monkeypatch):
    x, obs, target = small_league()
    gid = "2026_03_NE_KC"
    before = run_harness(x, obs, monkeypatch)
    after = run_harness(*plant_later(x, obs, target, lead), monkeypatch)
    cols = ["exp_qb", "alt_qb", "p_exp", "prev_qb"]
    for name in before[0][lead]:
        a, b = (h[0][lead][name].set_index(["game_id", "team"]).loc[gid, cols] for h in (before, after))
        pd.testing.assert_frame_equal(a, b, check_dtype=False)
    for v in (v1_5.REF, VERSION, f"p {VERSION}"):
        assert after[2].loc[(lead, gid), v] == pytest.approx(before[2].loc[(lead, gid), v], abs=1e-12)
    # The plant is strong enough: the same changes dated before the estimate do move it.
    peek = run_harness(*plant_later(x, obs, target, 20), monkeypatch)
    assert abs(peek[2].loc[(lead, gid), VERSION] - before[2].loc[(lead, gid), VERSION]) > 0.1


def test_the_harness_follows_the_reports_as_they_come_out(monkeypatch):
    x, obs, _ = small_league()
    tables, scored, m = run_harness(x, obs, monkeypatch)
    kc = {lead: tables[lead][VERSION].set_index(["game_id", "team"]).loc[("2026_03_NE_KC", "KC")] for lead in LEADS}
    # K1 was out in week 2: K2 holds the job until K1 practices (limited, three days before).
    assert [kc[lead]["exp_qb"] for lead in LEADS] == ["K2", "K2", "K1", "K1"]
    assert all(tables[lead][v1_5.REF].set_index(["game_id", "team"]).loc[("2026_03_NE_KC", "KC"), "exp_qb"] == "K1"
               for lead in LEADS)  # R6 follows the chart
    ne = tables[6][VERSION].set_index(["game_id", "team"]).loc[("2026_03_NE_KC", "NE")]
    assert (ne["exp_qb"], ne["p_exp"]) == ("N1", 0.6)
    # Monday night's teams play again six days and a few hours later: six days before, last week's game was over.
    assert scored[6]["ok"].all() and len(scored[6]) == 8


def test_a_game_is_not_scored_before_its_teams_previous_games_are_over():
    tg = team_games(["A", "A"]).assign(kickoff_utc=[T0, T0 + 4 * DAY])
    tg = pd.concat([tg, tg.assign(team="NE")])
    assert not v1_5.scored_games(tg, 4)["ok"].any() and v1_5.scored_games(tg, 2)["ok"].all()


def test_pacific_times_labeled_utc_are_read_later_and_untimed_rows_only_at_one_day():
    t = pd.Series([pd.Timestamp("2018-10-05 12:00", tz="UTC")])
    assert v1_5.report_times(t, 2018).iloc[0] == pd.Timestamp("2018-10-05 19:00", tz="UTC")
    assert v1_5.report_times(t, 2023).iloc[0] == t.iloc[0]
    tg = team_games(["A", "A"])
    rows = report((2, "A", "Out", DNP)).assign(public=pd.Series([pd.NaT], dtype="datetime64[us, UTC]"))
    assert len(v1_5.visible_reports(rows, tg, DAY)) == 1 and len(v1_5.visible_reports(rows, tg, 2 * DAY)) == 0


def test_the_decision_needs_every_lead_and_the_margin():
    def s(new, ref=10):
        return {"new": new, "ref": ref}
    good = {(lead, False): s(10) for lead in LEADS}
    assert v1_5.decide(good, {"d": 0.0})["pass"]
    assert not v1_5.decide(good, {"d": 0.0001})["pass"]
    assert not v1_5.decide({**good, (2, True): s(9)}, {"d": -1.0})["pass"]
