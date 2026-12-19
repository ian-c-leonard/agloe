"""Check the dinners the travelers chose when Sunday's jazz moves."""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agloe import answers, compiler, optimizer, report
from agloe.changes import review
from agloe.file import load
from tests.stories import EXAMPLES
from tests.test_time_preference import ranked_alike

TABLES = EXAMPLES.parent / "docs" / "walkthrough" / "three-tables"
TRIP = TABLES / "sunday.json"


def times(starts: optimizer.Starts) -> list[str]:
    return [
        datetime.fromtimestamp(t, ZoneInfo("America/Chicago")).strftime("%H:%M") for _, t in starts
    ]


def test_the_three_suggestions_move_even_though_the_old_plan_still_works() -> None:
    doc = json.loads(TRIP.read_bytes())
    changed = load(doc)
    found = ranked_alike(changed)
    assert times(found.starts) == ["18:00"] * 3
    assert found.rival is not None
    assert times(found.rival.starts) == ["18:45"] * 3

    assert doc["facts"].pop()["id"] == "earlier-set"
    assert times(ranked_alike(load(doc)).starts) == ["18:45"] * 3


@pytest.mark.parametrize(
    ("show", "supper", "end"),
    [
        ("20:44", "18:45", None),
        ("20:45", "18:45", "20:45"),
        ("20:46", "18:45", "20:45"),
        ("20:45", "18:30", "20:30"),
    ],
)
def test_keep_the_other_two_tables(show: str, supper: str, end: str | None, tmp_path: Path) -> None:
    doc = json.loads(TRIP.read_bytes())
    earlier = next(f for f in doc["facts"] if f["id"] == "earlier-set")
    earlier["starts_at"] = earlier["starts_at"].replace("20:45", show)
    if supper == "18:45":
        # A missing start can still work. Compare the sample with a separate check below.
        tried = {times(p[3])[1] for p in optimizer.plans_that_work(load(doc))}
        assert (
            tried
            == {
                "20:44": {"18:00", "18:22", "18:44"},
                "20:45": {"18:00", "18:22", "18:45"},
                "20:46": {"18:00", "18:23", "18:46"},
            }[show]
        )
    path = tmp_path / "trip.json"
    original = json.dumps(doc)
    path.write_text(original)

    trial = json.loads((TABLES / "keep.json").read_bytes())
    sunday = next(f for f in trial["facts"] if f["option"] == "sun")
    if supper == "18:30":
        sunday["starts_at"] = sunday["starts_at"].replace("18:45", supper)
        sunday["source"]["text"] = "Try a quarter hour to spare."
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(trial))
    after = json.loads(review(path, proposal, None, True))["after"]
    assert path.read_text() == original
    doc["facts"].extend(trial["facts"])
    file = load(doc)
    checked = answers.check(file)
    assert checked == compiler.check(file)
    assert report.as_json(file, checked) == after
    if end is None:
        assert after["answer"] == "INFEASIBLE"
        assert {"try-sun", "earlier-set", "sun-length"} <= set(after["conflict"])
        return
    assert after["answer"] == "FEASIBLE"
    assert after["verify"] == ["try-sat", "try-sun", "try-mon"]
    steps = after["itinerary"]
    assert [(s["option"], s["start"][11:16]) for s in steps] == [
        ("sat", "18:45"),
        ("sun", supper),
        ("set", show),
        ("mon", "18:45"),
    ]
    assert steps[1]["end"][11:16] == end
