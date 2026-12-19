"""The handover protects the intended length, including a gap only the traveler asked for."""

import json
from datetime import datetime

import pytest

from agloe.cli import main
from tests.stories import EXAMPLES

TRIP = EXAMPLES / "a-long-soak" / "dinner-at-half-past-seven.json"
STORY = EXAMPLES.parent / "docs" / "walkthrough" / "soak"
TRIAL = STORY / "two-hours.json"


def test_only_the_assumed_length_differs_from_the_real_trip() -> None:
    original = json.loads(TRIP.read_bytes())
    trial = json.loads(TRIAL.read_bytes())
    length = trial["facts"].pop()
    assert trial == original
    assert length["source"]["evidence"] == "assumed"
    assert length["replaces"] == ["soak-length"]
    assert length["option"] == "soak" and length["duration"] == "PT2H"
    (given,) = (f for f in original["facts"] if f["id"] == "soak-length")
    assert given["controllable_duration"] == {"shortest": "PT1H", "longest": "PT4H"}


@pytest.mark.parametrize(("table", "minutes"), [("1845", -15), ("1900", 0), ("1915", 15)])
def test_what_the_earlier_table_leaves_kai(
    table: str, minutes: int, capsys: pytest.CaptureFixture[str]
) -> None:
    proposal = STORY / f"{table}.json"
    change = json.loads(proposal.read_bytes())["facts"]
    assert len(change) == 1 and change[0]["source"]["evidence"] == "assumed"
    for path in TRIP, TRIAL:
        original = path.read_bytes()
        assert main(["preview", str(path), str(proposal), "--json"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert path.read_bytes() == original
        assert not result["written"] and result["before"]["answer"] == "FEASIBLE"
        before, after = result["before"], result["after"]
        soak, dinner = before["itinerary"]
        assert soak["end"][11:16] == ("19:00" if path == TRIAL else "18:00")
        assert dinner["start"][11:16] == "19:30"
        if path == TRIAL and minutes < 0:
            assert after["answer"] == "INFEASIBLE"
            continue
        assert after["answer"] == "FEASIBLE"
        visit, table_time = after["itinerary"]
        assert visit == soak
        assert table_time["start"][11:16].replace(":", "") == table
        finish = datetime.fromisoformat(visit["end"].split("[")[0])
        start = datetime.fromisoformat(table_time["start"].split("[")[0])
        assert (start - finish).total_seconds() == 60 * (minutes if path == TRIAL else minutes + 60)
