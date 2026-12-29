"""Order of the scheduled jobs' steps (MS-165): the news is polled right before the estimates that read it."""

import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"


def steps(name: str) -> list[str]:
    """Each step's text, in order (no YAML library in the job's requirements)."""
    body = re.sub(r"(?m)^\s*#.*\n", "", (WORKFLOWS / name).read_text()).split("    steps:\n", 1)[1]
    return re.split(r"(?m)^      - ", body)[1:]


@pytest.mark.parametrize("workflow", ["football-data.yml", "postgame.yml"])
def test_espn_is_polled_once_right_before_the_estimates(workflow):
    all_steps = steps(workflow)
    polls = [i for i, s in enumerate(all_steps) if "ingest news" in s]
    predictions = [i for i, s in enumerate(all_steps) if "ingest predictions" in s]
    assert len(polls) == 1 and predictions[0] == polls[0] + 1
    assert predictions == list(range(polls[0] + 1, polls[0] + 1 + len(predictions)))  # nothing slow in between
    poll = all_steps[polls[0]]
    assert "vars.NEWS_ESPN == 'on'" in poll  # the repository's opt-in (ADR-083)
    assert "--sources espn" in poll and "--job-key" not in poll  # the hourly key: at most one poll an hour
    assert "continue-on-error: true" in poll and "timeout-minutes:" in poll  # never blocks the estimates
    first = all_steps[predictions[0]]
    condition = re.search(r"if: (.*)", first).group(1)
    assert condition in poll  # polled only when the estimates run
