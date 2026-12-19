"""A start the report shows can move, but the next flight still sets a limit."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import load
from tests.stories import EXAMPLES

TRIP = EXAMPLES / "the-bags" / "they-collect-them.json"
PICKUP = EXAMPLES.parent / "docs" / "walkthrough" / "pickup"


@pytest.mark.parametrize("name", ["by-the-limit", "a-minute-later"])
def test_the_walk_back_and_the_train_limit_the_pickup(name: str, tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    original = TRIP.read_bytes()
    path.write_bytes(original)
    proposal = PICKUP / f"{name}.json"
    preview = json.loads(review(path, proposal, None, True))
    assert path.read_bytes() == original
    before, after = preview["before"], preview["after"]
    assert before["starts_to_choose"] == ["collect-bags"]
    pickup = next(s for s in before["itinerary"] if s.get("option") == "collect-bags")
    assert pickup["start"][11:16] == "14:45"
    assert pickup["end"][11:16] == "14:50"

    # Compare the whole proposed report with both checkers, including the assumption.
    doc = json.loads(original)
    additions = json.loads(proposal.read_bytes())["facts"]
    doc["facts"].extend(additions)
    file = load(doc)
    checked = answers.check(file)
    assert checked == compiler.check(file)
    assert report.as_json(file, checked) == after
    assert after["verify"] == ["try-pickup"]
    assert "starts_to_choose" not in after
    if name == "a-minute-later":
        assert additions[0]["starts_at"][11:16] == "14:56"
        assert after["answer"] == "INFEASIBLE"
        assert {"try-pickup", "bag-drop", "blue-line-length"} <= set(after["conflict"])
        return

    assert after["answer"] == "FEASIBLE"
    steps = [step for step in after["itinerary"] if "alex" in step["persons"]]
    assert [(s.get("option", s.get("way")), s["start"][11:16], s["end"][11:16]) for s in steps] == [
        ("museum-visit", "13:00", "14:30"),
        ("walk", "14:30", "14:45"),
        ("collect-bags", "14:55", "15:00"),
        ("walk", "15:00", "15:15"),
        ("blue-line", "15:15", "16:15"),
        ("flight", "17:00", "19:30"),
    ]
    assert steps[2]["hands_over"] == {"bags": "alex"}
