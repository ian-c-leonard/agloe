"""What to check before acting on a report."""

import json
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import FileError, load
from tests.stories import EXAMPLES, flight_home


def train(evidence: str) -> dict[str, Any]:
    return {
        "id": "estimate",
        "option": "blue-line",
        "duration": "PT60M",
        "at": "2027-05-09T09:00:00-05:00[America/Chicago]",
        "source": {"text": "Usual journey", "evidence": evidence},
    }


def test_the_operator_confirmation_holds_against_a_later_estimate() -> None:
    doc = flight_home()
    length = next(f for f in doc["facts"] if f["id"] == "train-length")
    length.update(duration="PT90M", source={"text": "Operator timetable", "evidence": "confirmed"})
    doc["facts"].append(train("estimated"))
    file = load(doc)
    found = answers.check(file)
    assert compiler.check(file) == found
    assert found.answer.value == "UNDETERMINED"
    shape = report.as_json(file, found)
    assert shape["outranked"] == [{"fact": "estimate", "by": "train-length", "replaced_by": []}]
    assert shape["sources"] == [
        {"fact": f["id"], "at": f["at"], **f["source"]} for f in [length, doc["facts"][-1]]
    ]
    text = report.as_text(file, found)
    assert "Operator timetable" in text and "Usual journey" in text
    assert "FACTs that a FACT found out later outranks" not in text
    doc["facts"][-1]["source"]["evidence"] = "confirmed"
    assert compiler.check(load(doc)).answer.value == "FEASIBLE"


@pytest.mark.parametrize("level", ["assumed", "estimated"])
def test_even_a_robust_plan_can_need_verification(level: str) -> None:
    doc = flight_home()
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "train-length"] + [train(level)]
    file = load(doc)
    found = answers.check(file)
    shape = report.as_json(file, found)
    assert shape["robust"] is True
    assert shape["verify"] == ["estimate"]
    assert "Verify" in report.as_text(file, found).splitlines()[0]
    doc["facts"][-1]["source"] = {"evidence": level}
    with pytest.raises(FileError):
        load(doc)


@pytest.mark.parametrize(
    ("start", "count", "partial", "answer"),
    [("15:00", 2, [], "INFEASIBLE"), ("15:01", 1, ["2027-05-14"], "FEASIBLE")],
)
def test_the_first_night_starts_at_three(
    start: str, count: int, partial: list[str], answer: str
) -> None:
    doc = json.loads((EXAMPLES / "eight-hours-each-night/the-early-hike.json").read_text())
    decision = doc["decisions"][0]
    decision["trip_starts_at"] = decision["trip_starts_at"].replace("12:00", start)
    file = load(doc)
    found = answers.check(file)
    assert found.answer.value == answer
    assert report.as_json(file, found)["day_coverage"] == [
        {
            "want": "eight-hours",
            "zone": "America/Chicago",
            "count": count,
            "first": "2027-05-15" if partial else "2027-05-14",
            "last": "2027-05-15",
            "partial": partial,
        }
    ]
    if partial:
        assert "Excluded partial stretches on 2027-05-14" in report.as_text(file, found)
