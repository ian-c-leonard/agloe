"""A cutoff for reaching an airport leaves a second question about being free to board."""

import json
import shlex
from pathlib import Path

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.changes import review
from agloe.file import asking, load
from tests.test_changes import FLIGHT, STORY


def test_the_person_at_the_gate_still_needs_time_to_board(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(FLIGHT.read_bytes())
    addition = STORY / "boarding.json"
    seen = json.loads(review(trip, addition, None, True))
    assert seen["before"]["answer"] == seen["after"]["answer"] == "FEASIBLE"
    review(trip, addition, seen["expect"], True)
    lines = (STORY / "boarding.md").read_text().splitlines()
    questions = [
        shlex.split(line.removesuffix("\\"))[1]
        for line in lines
        if line.strip().startswith("--variant")
    ]
    doc = json.loads(trip.read_bytes())
    start = next(f for f in doc["facts"] if f["id"] == "call-start")
    assert start["starts_at"] == "2027-05-15T16:30:00-05:00[America/Chicago]"
    for clock, expected in (
        ("16:30:00", Answer.INFEASIBLE),
        ("16:24:59", Answer.FEASIBLE),
        ("16:25:00", Answer.FEASIBLE),
        ("16:25:01", Answer.INFEASIBLE),
    ):
        start["starts_at"] = f"2027-05-15T{clock}-05:00[America/Chicago]"
        file = asking(load(doc), questions)
        found = compiler.check(file)
        assert report.as_json(file, found) == report.as_json(file, answers.check(file))
        alone, both = found.variants
        assert alone.report.answer is Answer.FEASIBLE
        assert both.report.answer is expected
