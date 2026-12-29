"""The site restates a stored estimate for another quarterback from the model's own QB term (MS-165): the result
must equal what the model gives with that quarterback entered. Synthetic teams and quarterbacks run through the
real ratings-v1.1 parameters; the cases are written for the site's test (apps/web/lib/quarterbacks.test.ts).

Regenerate after a change to the shown version: `PYTHONPATH=src python tests/test_qb_restatement.py`."""

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from marketscope_football.ratings.engine import KalmanRatings, load_params
from marketscope_football.ratings.live import estimates
from marketscope_football.ratings.margin_dist import MarginDistribution, web_document
from marketscope_football.ratings.qb import QBAdjuster, QBParams
from marketscope_football.ratings.version import V1_1

FILE = Path(__file__).resolve().parents[2] / "web" / "lib" / "generated" / "synthetic-qb-cases.json"
T = pd.Timestamp("2026-12-27 18:00", tz="UTC")
GAME = pd.DataFrame([{"game_id": "2026_17_AWY_HOM", "season": 2026, "week": 17, "home": "HOM", "away": "AWY",
                      "neutral": False, "kickoff_utc": T + pd.Timedelta(days=7)}])
# passer -> (dropbacks, EPA a dropback against the league): a star, a starter, an ordinary and a poor backup
PLAYED = {"HOM": {"H1": (500, 0.20), "H2": (120, -0.20)}, "AWY": {"A1": (400, 0.02), "A2": (60, -0.05)}}

ABSENCES = ("avail_ol", "avail_skill", "avail_front7", "avail_db")


def model_estimate(home: tuple, away: tuple) -> tuple[dict, dict]:
    """(the model's estimate, each QB's rating) with these (starter, alternate, chance) entered."""
    p = json.loads(V1_1.params_path.read_text())["model"]
    units, st, layer = load_params("model", V1_1.params_path)
    starters = pd.DataFrame([{"game_id": "2026_17_AWY_HOM", "team": t, "exp_qb": e, "alt_qb": a, "p_exp": c,
                              "actual_qb": None} for t, (e, a, c) in (("HOM", home), ("AWY", away))])
    no_games = pd.DataFrame(columns=["game_id", "team", "passer_id", "dropbacks", "sw", "swx"])
    qb = QBAdjuster(QBParams(**p["qb"]), starters, no_games, layer.n_pass)
    for team, passers in PLAYED.items():
        qb.tracker.update(T, team, [(q, n, float(n), n * x) for q, (n, x) in passers.items()])
    obs = pd.DataFrame(columns=["game_id", "team", "st_epa", "drives",
                                *(f"{c}_{x}" for c in ("pass", "rush", "succ", "ppd") for x in ("epa", "n"))])
    model = KalmanRatings("ratings-v1.1", ["HOM", "AWY"], (units, st, layer), obs, {}, {}, 13.0, qb=qb,
                          avail=SimpleNamespace(features=lambda g: dict.fromkeys(ABSENCES, -0.3)),
                          dist=MarginDistribution(p["margin_dist"]["scale"], p["margin_dist"]["weights"]))
    e = estimates(model, GAME, starters).iloc[0]
    t = GAME["kickoff_utc"].iloc[0]
    return ({"margin": float(e["expected_margin"]), "pHome": float(e["p_home"])},
            {q: float(qb.tracker.rating(q, t)) for team in PLAYED.values() for q in team})


def cases() -> dict:
    out = []
    for name, home, away, swap in (
            ("the home star is out", ("H1", None, 1.0), ("A1", None, 1.0), ("HOM", "H2")),
            ("the away starter is out", ("H1", None, 1.0), ("A1", None, 1.0), ("AWY", "A2")),
            ("a questionable starter sits", ("H1", "H2", 0.637), ("A1", None, 1.0), ("HOM", "H2")),
            ("a questionable starter plays", ("H1", "H2", 0.637), ("A1", None, 1.0), ("HOM", "H1"))):
        stored, ratings = model_estimate(home, away)
        team, qb = swap
        entered = (qb, None, 1.0)
        own, _ = model_estimate(entered if team == "HOM" else home, entered if team == "AWY" else away)
        out.append({"name": name, "used": {"HOM": home, "AWY": away}, "ratings": ratings, "stored": stored,
                    "team": team, "enters": qb, "model": own})
    return {"source": "SYNTHETIC quarterbacks through the real ratings-v1.1 parameters: apps/football/tests/"
                      "test_qb_restatement.py", "version": V1_1.version, "cases": out}


@pytest.mark.parametrize("c", cases()["cases"], ids=lambda c: c["name"])
def test_restating_the_qb_term_equals_the_models_own_estimate(c):
    points = web_document()["versions"]["ratings-v1.1"]["qbPoints"]
    starter, alternate, chance = c["used"][c["team"]]
    used = chance * c["ratings"][starter] + (1 - chance) * (c["ratings"][alternate] if alternate else 0.0)
    side = 1 if c["team"] == "HOM" else -1
    restated = c["stored"]["margin"] + side * points * (c["ratings"][c["enters"]] - used)
    assert restated == pytest.approx(c["model"]["margin"], abs=1e-9)
    assert abs(c["model"]["margin"] - c["stored"]["margin"]) > 0.2  # the swap matters


def test_the_sites_copy_of_the_cases_is_current():
    want = json.loads(json.dumps(cases()))
    got = json.loads(FILE.read_text())
    assert [c["name"] for c in got["cases"]] == [c["name"] for c in want["cases"]]
    for g, w in zip(got["cases"], want["cases"]):
        assert g["used"] == w["used"] and (g["team"], g["enters"]) == (w["team"], w["enters"])
        assert g["ratings"] == pytest.approx(w["ratings"])
        assert g["stored"] == pytest.approx(w["stored"]) and g["model"] == pytest.approx(w["model"])


if __name__ == "__main__":
    FILE.write_text(json.dumps(cases(), indent=2) + "\n")
    print(f"wrote {FILE}")
