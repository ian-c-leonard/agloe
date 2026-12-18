"""A traveler needs one answer for the return and the talk together."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.cli import main
from agloe.file import asking, load
from tests.stories import EXAMPLES

DESK = Path(__file__).parents[1] / "docs" / "walkthrough" / "return"


def test_a_pin_for_alex_does_not_require_alex_to_be_the_driver(
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = EXAMPLES / "a-driver" / "the-driver-comes-along.json"
    pin = {"id": "ride", "lock": "drive-out", "persons": ["alex"]}
    question = json.dumps({"id": "ask", "name": "Alex goes to the dunes", "pins": [pin]})
    assert main(["check", str(path), "--json", "--variant", question]) == 0
    variant = json.loads(capsys.readouterr().out)["variants"][0]["report"]
    assert variant["answer"] == "FEASIBLE"
    assert variant["itinerary"][0]["persons"] == ["alex", "sam"]
    assert variant["requirements"] == [
        {"option": option, "capability": "drive-manual", "of": "one", "persons": ["sam"]}
        for option in ("drive-out", "drive-back")
    ]


def test_both_separate_answers_can_pass_even_when_the_day_cannot(
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = DESK / "trip.json"
    original = path.read_bytes()
    questions = [(DESK / f"{name}.json").read_text() for name in ("duty", "visit", "both")]
    args = [arg for question in questions for arg in ("--variant", question)]
    assert main(["check", str(path), "--json", *args]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert path.read_bytes() == original
    file = asking(load(json.loads(original)), questions)
    found = answers.check(file)
    assert compiler.check(file) == found
    assert shown == report.as_json(file, found)
    assert shown["answer"] == "FEASIBLE"
    duty, visit, both = (row["report"] for row in shown["variants"])
    assert duty["answer"] == visit["answer"] == "FEASIBLE"
    assert duty["itinerary"][0]["option"] == "return"
    assert duty["itinerary"][0]["start"][11:16] == "10:30"
    assert visit["itinerary"][0]["option"] == "talk"
    assert all(row.get("option") != "return" for row in visit["itinerary"])
    for plan in (visit, duty):
        assert plan["itinerary"][-1]["rights"] == {"sam": "ticket"}
    assert both["answer"] == "INFEASIBLE"
    assert {"stay", "hand-back", "ride"} <= set(both["conflict"])


@pytest.mark.parametrize("time,answer", [("11:15", "FEASIBLE"), ("11:16", "UNDETERMINED")])
def test_a_new_slot_still_has_to_leave_time_for_the_walk(time: str, answer: str) -> None:
    document = json.loads((DESK / "trip.json").read_bytes())
    start = f"2027-05-16T{time}:00-05:00[America/Chicago]"
    slots = next(row for row in document["facts"] if row["id"] == "return-time")
    document["facts"].append(
        {
            "id": "another-slot",
            "option": "return",
            "starts_within": [
                *slots["starts_within"],
                {"earliest_start": start, "latest_start": start},
            ],
            "at": "2027-05-13T09:30:00-05:00[America/Chicago]",
            "source": {"text": "Suppose the desk adds a slot.", "evidence": "assumed"},
            "replaces": ["return-time"],
        }
    )
    file = asking(load(document), [(DESK / "both.json").read_text()])
    found = answers.check(file)
    assert compiler.check(file) == found
    shown = report.as_json(file, found)
    both = cast(dict[str, Any], shown)["variants"][0]["report"]
    assert both["answer"] == answer
    if answer == "FEASIBLE":
        assert both["itinerary"][1]["start"] == start
        assert "another-slot" in both["verify"]
    else:
        assert any(
            missing.get("at_most") == "PT14M" for group in both["missing"] for missing in group
        )
