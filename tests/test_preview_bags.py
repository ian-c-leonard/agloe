"""A plan can still work by having somebody else collect the bags."""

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
    needs_no_right,
    refuses_object,
    starts_at,
    stays,
)

HEADING = "Who takes an OBJECT in the ITINERARIES shown"


@pytest.mark.parametrize("optional", [False, True])
def test_the_gallery_changes_who_takes_the_bags(tmp_path: Path, optional: bool) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "change.json"
    day = json.loads((EXAMPLES / "the-bags" / "jo-hands-them-over.json").read_bytes())
    day["options"].append(stays("gallery", "art-institute"))
    day["facts"].extend(
        [
            starts_at("gallery", 14, 50),
            lasts("gallery", "PT10M"),
            cutoff("gallery", "PT0S"),
            needs_no_right("gallery"),
        ]
    )
    questions: list[str] = []
    if optional:
        for person in ("alex", "sam"):
            pin = {"id": "visit-" + person, "lock": "gallery", "persons": [person]}
            questions.append(json.dumps({"id": person + "-visits", "name": person, "pins": [pin]}))
    else:
        day["decisions"].append(lock("gallery", "alex"))
    trip.write_text(json.dumps(day))
    change = dict(refuses_object("gallery", "bags"), at=FOUND_LATER)
    notice.write_text(json.dumps({"facts": [change]}))
    words = review(trip, notice, None, False, questions).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 1 + len(questions)
    assert HEADING in words
    assert "agrees and has any permission needed" in words
    scope = "VARIANT alex-visits" if optional else "TRIP"
    assert f"{scope} — Coffee with Jo — the bags — Alex → Sam" in words
    assert words.count("Coffee with Jo") == 1
    assert json.loads(trip.read_bytes()) == day
    data = json.loads(review(trip, notice, None, True, questions))
    for side in ("before", "after"):
        if side == "after":
            day["facts"].append(change)
        file = asking(load(day), questions)
        found = answers.check(file)
        assert compiler.check(file) == found
        assert data[side] == report.as_json(file, found)


def test_the_same_handover_or_no_handover_is_not_a_new_recipient(tmp_path: Path) -> None:
    trip = EXAMPLES / "the-bags" / "jo-hands-them-over.json"
    notice = tmp_path / "change.json"
    for refused in (False, True):
        change = dict(refuses_object("flight", "bags", refused), at=FOUND_LATER)
        notice.write_text(json.dumps({"facts": [change]}))
        words = review(trip, notice, None, False)
        assert HEADING not in words
