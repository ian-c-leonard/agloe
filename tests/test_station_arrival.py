"""A visit to the station before a play can leave too little time afterward."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.cli import main
from agloe.file import asking, load

STATION = Path(__file__).parents[1] / "docs" / "walkthrough" / "station"
QUESTIONS = [(STATION / f"{part}.json").read_text() for part in ("desk", "early", "after")]


def test_which_visit_to_the_station_counts(capsys: pytest.CaptureFixture[str]) -> None:
    path = STATION / "trip.json"
    args = [arg for question in QUESTIONS for arg in ("--variant", question)]
    assert main(["check", str(path), "--json", *args]) == 0
    shown = json.loads(capsys.readouterr().out)
    file = asking(load(json.loads(path.read_bytes())), QUESTIONS)
    found = answers.check(file)
    assert compiler.check(file) == found
    assert shown == report.as_json(file, found)
    desk, early, after = (row["report"] for row in shown["variants"])
    assert desk["answer"] == early["answer"] == "FEASIBLE"
    for person in ("alex", "sam"):
        steps = [s for s in early["itinerary"] if person in s["persons"]]
        assert [s.get("option", s.get("way")) for s in steps] == [
            "early",
            "walk",
            "play",
            "walk",
            "inside",
            "bags",
        ]
        assert steps[3]["end"][11:16] == "18:30"
        assert steps[4]["end"][11:16] == "18:35"
    assert after["answer"] == "UNDETERMINED"
    assert after["missing"] == [
        [{"what": "other ways", "from": "hall", "to": "station", "at_most": "PT10M"}]
    ]


@pytest.mark.parametrize(
    ("walk", "inside", "desk", "preferred"),
    [
        (20, 4, "FEASIBLE", "UNDETERMINED"),
        (20, 5, "FEASIBLE", "UNDETERMINED"),
        (20, 6, "UNDETERMINED", "UNDETERMINED"),
        (10, 5, "FEASIBLE", "FEASIBLE"),
        (11, 5, "FEASIBLE", "UNDETERMINED"),
    ],
)
def test_both_walks_matter(walk: int, inside: int, desk: str, preferred: str) -> None:
    day = json.loads((STATION / "trip.json").read_text())
    facts = {fact["id"]: fact for fact in day["facts"]}
    facts["walk-time"]["duration"] = f"PT{walk}M"
    facts["inside-time"]["duration"] = f"PT{inside}M"
    file = asking(load(day), [QUESTIONS[0], QUESTIONS[2]])
    found = answers.check(file)
    assert compiler.check(file) == found
    assert [v.report.answer.value for v in found.variants] == [desk, preferred]


def test_the_guide_links_to_the_station_example() -> None:
    guide = STATION.parents[2] / "skills" / "check-a-change" / "SKILL.md"
    assert "(../../docs/walkthrough/station/README.md)" in guide.read_text()
    for part in ("trip", "desk", "early", "after"):
        assert f"({part}.json)" in (STATION / "README.md").read_text()
