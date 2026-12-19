"""A different group can make the same hours work. Check each question on its own."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import asking, load
from tests.stories import (
    EXAMPLES,
    FOUND_LATER,
    cutoff,
    lasts,
    lock,
    starts_at,
    stays,
    trip_document,
)

STORY = EXAMPLES.parent / "docs/walkthrough/driver"
DRIVE = EXAMPLES / "a-driver/the-driver-comes-along.json"
HEADING = "Who takes part when the times stay the same"


def test_sam_can_still_go_even_when_alex_can_drive(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(DRIVE.read_bytes())
    change = STORY / "alex.json"
    questions = [(STORY / "together.json").read_text()]
    words = review(trip, change, None, False, questions).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 2
    assert HEADING in words
    assert "Check who planned to go." in words
    assert "Times that differ" not in words
    assert "TRIP — Drive to the dunes (drive-out) — Alex and Sam → Alex" in words
    assert "TRIP — Drive back to the hotel (drive-back) — Alex and Sam → Alex" in words
    assert "VARIANT together" not in words.split(HEADING)[1]
    data = json.loads(review(trip, change, None, True, questions))
    assert trip.read_bytes() == DRIVE.read_bytes()
    doc = json.loads(trip.read_bytes())
    for side in ("before", "after"):
        if side == "after":
            doc["facts"].extend(json.loads(change.read_bytes())["facts"])
        file = asking(load(doc), questions)
        result = answers.check(file)
        assert compiler.check(file) == result
        assert report.as_json(file, result) == data[side]
        assert [s["persons"] for s in data[side]["itinerary"]] == [
            ["alex", "sam"] if side == "before" else ["alex"]
        ] * 2
        (together,) = data[side]["variants"]
        assert [s["persons"] for s in together["report"]["itinerary"]] == [["alex", "sam"]] * 2
    assert HEADING in review(trip, change, data["expect"], False, questions)
    assert json.loads(trip.read_bytes()) == doc


def test_keeping_sam_can_require_a_third_person() -> None:
    questions = [(STORY / "together.json").read_text()]
    change = STORY / "jo.json"
    words = review(DRIVE, change, None, False, questions).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 2
    assert words.count("Alex and Sam → Alex and Jo") == 2
    assert words.count("Alex and Sam → Alex, Sam and Jo") == 2
    doc = json.loads(DRIVE.read_bytes())
    doc["facts"].extend(json.loads(change.read_bytes())["facts"])
    file = asking(load(doc), questions)
    found = answers.check(file)
    assert found == compiler.check(file)
    data = json.loads(review(DRIVE, change, None, True, questions))
    assert data["after"] == report.as_json(file, found)
    (together,) = data["after"]["variants"]
    assert [leg["persons"] for leg in together["report"]["requirements"]] == [["jo"], ["jo"]]


def test_the_driver_changes_only_in_one_hypothetical_outing(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    day = json.loads(DRIVE.read_bytes())
    pins = [{key: d[key] for key in ("id", "lock", "persons")} for d in day["decisions"]]
    day["decisions"] = []
    trip.write_text(json.dumps(day))
    questions = [
        json.dumps({"id": "drive", "name": "Alex goes", "pins": pins}),
        (STORY / "together.json").read_text(),
    ]
    words = review(trip, STORY / "alex.json", None, False, questions).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 3
    assert HEADING in words
    changes = words.split(HEADING)[1]
    assert changes.count("VARIANT drive —") == 2
    assert "TRIP —" not in changes
    assert "VARIANT together —" not in changes


@pytest.mark.parametrize("earlier", [True, False])
def test_a_second_guest_with_the_same_name_is_distinct(tmp_path: Path, earlier: bool) -> None:
    trip, change = tmp_path / "trip.json", tmp_path / "proposal.json"
    day = trip_document(
        ["alex"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 17), lasts("visit", "PT0S"), cutoff("visit", "PT0S")],
        [lock("visit", "alex")],
    )
    trip.write_text(json.dumps(day))
    proposal = {
        "persons": [{"id": "guest", "name": "alex"}],
        "decisions": [dict(lock("visit", "guest"), id="guest-joins")],
    }
    if earlier:
        proposal["facts"] = [
            dict(starts_at("visit", 16), id="early", at=FOUND_LATER, replaces=["visit-time"])
        ]
    change.write_text(json.dumps(proposal))
    words = review(trip, change, None, False).split("Records to append")[0]
    assert words.count("alex (alex) → alex (alex) and alex (guest)") == 1
    assert (HEADING in words) != earlier
    assert ("Times that differ" in words) == earlier
