"""A penciled hour for lunch can hide a question only the artist can answer."""

import json

import pytest

from agloe.cli import main
from tests.stories import EXAMPLES

TRIP = EXAMPLES / "a-day" / "depends-on-the-walk.json"
PORTRAIT = EXAMPLES.parent / "docs" / "walkthrough" / "portrait"


@pytest.mark.parametrize(
    ("question", "minutes", "answer"),
    [
        ("walk", 60, "INFEASIBLE"),
        ("meet", 50, "FEASIBLE"),
        ("ready", 55, "FEASIBLE"),
        ("later", 56, "INFEASIBLE"),
    ],
)
def test_how_soon_alex_needs_the_portrait(
    question: str, minutes: int, answer: str, capsys: pytest.CaptureFixture[str]
) -> None:
    original = TRIP.read_bytes()
    path = PORTRAIT / f"{question}.json"
    walk, *trial = json.loads(path.read_bytes())["facts"]
    assert walk["way"] == "walk-to-dock" and walk["duration"] == "PT20M"
    assert walk["source"]["evidence"] == "confirmed"
    if minutes == 60:
        assert trial == []
    else:
        (stop,) = trial
        assert stop["replaces"] == ["lunch-length"]
        assert stop["option"] == "lunch" and stop["duration"] == f"PT{minutes}M"
        assert stop["source"]["evidence"] == "assumed"

    assert main(["preview", str(TRIP), str(path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert not result["written"] and TRIP.read_bytes() == original
    before, after = result["before"], result["after"]
    assert before["answer"] == "UNDETERMINED"
    assert before["missing"] == [[{"what": "duration", "way": "walk-to-dock", "at_most": "PT15M"}]]
    assert after["answer"] == answer
    if answer == "FEASIBLE":
        lunch, to_dock, boat = after["itinerary"][4:7]
        leave, arrive = {50: ("13:20", "13:40"), 55: ("13:25", "13:45")}[minutes]
        assert lunch["option"] == "lunch" and lunch["end"][11:16] == leave
        assert to_dock["way"] == "walk-to-dock" and to_dock["end"][11:16] == arrive
        assert boat["option"] == "boat-tour" and boat["start"][11:16] == "14:00"
