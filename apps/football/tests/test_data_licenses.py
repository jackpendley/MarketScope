"""Every advanced-data loader has a license class, and research-only sources never reach product code."""

import inspect
import re
from pathlib import Path

from marketscope_football import data_licenses as dl
from marketscope_football.ratings import player_data

SRC = Path(dl.__file__).parent


def test_every_player_data_loader_is_registered():
    loaders = {n for n, f in inspect.getmembers(player_data, inspect.isfunction)
               if f.__module__ == player_data.__name__ and not n.startswith("_")}
    assert loaders == set(dl.LOADERS)
    assert set(dl.LOADERS.values()) <= {dl.CC_BY, dl.MODEL_INPUT, dl.SHARE_ALIKE, dl.NONCOMMERCIAL}


def test_no_product_module_reads_a_research_only_source():
    offenders = [str(p.relative_to(SRC)) for p in SRC.rglob("*.py") if p.name != "data_licenses.py"
                 and any(call in p.read_text() for call in dl.RESEARCH_ONLY_CALLS)]
    assert offenders == []


def test_every_source_of_the_advanced_stats_is_registered():
    calls = {c for f in ("advanced_stats.py", "play_stats.py", "snap_source.py")
             for c in re.findall(r"nfl\.(load_\w+)", (SRC / f).read_text())}
    assert calls == set(dl.SITE_DISPLAY)
    assert set(dl.SITE_DISPLAY.values()) <= {dl.CC_BY, dl.MODEL_INPUT, dl.SHARE_ALIKE}
