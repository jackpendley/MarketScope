"""MS-144: the rain rule on upcoming games. All forecasts and prices here are synthetic."""

import pandas as pd

from marketscope_research import mos_forecasts as mos
from marketscope_research import rain_under as ru

T = pd.Timestamp
NIGHT = {"game_id": "g", "kickoff": T("2026-12-25T01:15Z"), "roof": "outdoors", "stadium_id": "PHI00"}


class Fake:
    def __init__(self, chance=80, temp=50):
        self.rows, self.asked = (chance, temp), []

    def get(self, station, model, start, end):
        self.asked.append((station, model, start, end))
        chance, temp = self.rows
        return ("station,model,runtime,ftime,tmp,wsp,p06\n" + "".join(f"{station},GFS,2026-12-23 12:00:00,{t},{temp},8,{p}\n" for t, p in
                (("2026-12-25", ""), ("2026-12-25 03:00:00", ""), ("2026-12-25 06:00:00", chance)))).encode()


def games(*rows):
    return pd.DataFrame(rows or [NIGHT])


def test_the_forecast_is_the_run_of_the_day_before_and_must_be_out():
    assert ru.ready(games(), T("2026-12-23T15:59Z")).empty
    assert len(ru.ready(games(), T("2026-12-23T16:00Z"))) == 1
    assert ru.ready(games(), T("2026-12-25T02:00Z")).empty  # already kicked off
    assert ru.ready(games({**NIGHT, "roof": "dome"}, {**NIGHT, "stadium_id": "LON00"}), T("2026-12-24T12:00Z")).empty


def test_rain_cold_and_missing():
    g = ru.ready(games({**NIGHT}, {**NIGHT, "game_id": "h"}), T("2026-12-24T12:00Z"))
    a = Fake()
    assert ru.wet(g, a) == ({"g", "h"}, []) and len(a.asked) == 1  # one request for two games at one airport and run
    assert a.asked[0][:2] == ("KPHL", "GFS") and a.asked[0][2] <= T("2026-12-23T12:00Z") <= a.asked[0][3]
    assert ru.wet(g, Fake(chance=49))[0] == set() and ru.wet(g, Fake(temp=34))[0] == set()
    assert ru.wet(g, Fake(chance=999)) == (set(), ["g", "h"])
    assert ru.wet(g.iloc[:0], None) == (set(), [])
    assert mos.run_time(g["kickoff"], "day").iloc[0] == T("2026-12-23T12:00Z")


def test_the_bet_is_the_highest_total_from_the_latest_look_at_the_five_books():
    old, new = T("2026-12-24T18:00Z"), T("2026-12-24T22:00Z")
    q = pd.DataFrame([("g", "draftkings", 44.0, -110, old), ("g", "draftkings", 41.5, -110, new), ("g", "betmgm", 42.0, -115, new),
                      ("g", "hardrockbet", 42.0, -105, new), ("g", "fanduel", 42.0, 100, old), ("g", "pinnacle", 45.0, -110, new)],
                     columns=["game_id", "book", "point", "price", "observed_at"])
    b = ru.best_under(q).iloc[0]
    assert (b["book"], b["point"], b["price"]) == ("fanduel", 42.0, 100)
    assert ru.best_under(q[q["book"] != "fanduel"]).iloc[0]["book"] == "hardrockbet"
