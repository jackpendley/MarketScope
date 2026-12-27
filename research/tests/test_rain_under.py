"""MS-144: the rain rule on upcoming games. All forecasts and prices here are synthetic."""

import http.client
from pathlib import Path

import pandas as pd
import pytest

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


class Clock:
    """Time that moves only when the code waits or a connection hangs."""

    def __init__(self, monkeypatch, answer):
        self.now, self.tries, self.waits = 0.0, 0, []
        clock = self

        class Link:
            def __init__(self, host, timeout):
                self.timeout = timeout

            def request(self, *a, **k):
                clock.tries += 1

            def getresponse(self):
                return answer(clock, self.timeout)

        def sleep(s):
            self.waits.append(s)
            self.now += s
        monkeypatch.setattr(http.client, "HTTPSConnection", Link)
        monkeypatch.setattr(mos.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(mos.time, "sleep", sleep)


def hang(clock, timeout):
    clock.now += timeout
    raise TimeoutError("The handshake operation timed out")


def busy(clock, timeout):
    return type("R", (), {"status": 429, "read": lambda self: b""})()


SUNDAY = [{**NIGHT, "game_id": s, "stadium_id": s} for s in ("PHI00", "BOS00", "BUF00", "BAL00", "CHI98", "CLE00", "KAN00", "GNB00")]


@pytest.mark.parametrize("answer", [hang, busy])
def test_a_dead_archive_ends_in_time_and_leaves_every_game_unknown(monkeypatch, answer):
    c = Clock(monkeypatch, answer)
    g = ru.ready(games(*SUNDAY), T("2026-12-24T12:00Z"))
    assert ru.wet(g) == (set(), sorted(x["game_id"] for x in SUNDAY))
    assert c.now <= ru.WITHIN + len(SUNDAY) * mos.PAUSE and max(c.waits) <= 20


def test_one_unreachable_airport_leaves_the_others_alone():
    class Partly(Fake):
        def get(self, station, *a):
            if station == "KBUF":
                raise mos.Unavailable("KBUF")
            return super().get(station, *a)
    g = ru.ready(games(NIGHT, {**NIGHT, "game_id": "b", "stadium_id": "BUF00"}), T("2026-12-24T12:00Z"))
    assert ru.wet(g, Partly()) == ({"g"}, ["b"])


def test_the_one_time_download_still_waits_long(monkeypatch):
    c = Clock(monkeypatch, hang)
    with pytest.raises(SystemExit):
        mos.Archive().get("KPHL", "GFS", T("2026-12-23T11:00Z"), T("2026-12-23T13:00Z"))
    assert c.waits == [900, 900, 900, 1800, 3600] and c.tries == 6


def test_grading_runs_before_the_rain_rule():
    steps = (Path(__file__).parents[2] / ".github/workflows/paper-portfolio.yml").read_text()
    assert steps.index("paper grade") < steps.index("paper place-rain")
    assert "timeout-minutes: 5" in steps[steps.index("- name: Rain rule"):]
