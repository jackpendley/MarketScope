"""The site's copy of each version's margin distribution is current (apps/web/lib/generated)."""

import json

import pytest

from marketscope_football.ratings import margin_dist as md


def test_web_file_matches_the_params():
    doc = json.loads(md.WEB_FILE.read_text())
    want = md.web_document()
    assert (doc["keyMax"], doc["support"]) == (want["keyMax"], want["support"])
    assert doc["versions"].keys() == want["versions"].keys()
    for v, d in want["versions"].items():
        assert doc["versions"][v]["scale"] == pytest.approx(d["scale"])
        assert doc["versions"][v]["weights"] == pytest.approx(d["weights"])
