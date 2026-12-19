"""An earlier flight may change the question while the answer stays UNDETERMINED."""

import json
from pathlib import Path

from agloe.changes import review
from tests.stories import EXAMPLES
from tests.test_changes import FLIGHT, STORY

EARLIER = STORY / "earlier.json"


def test_the_transfer_limit_is_in_the_preview_before_the_full_reports() -> None:
    top, rest = review(FLIGHT, EARLIER, None, False).split("Records to append")
    route = "there are other WAYs from the Art Institute to O'Hare that take 45 min or less"
    assert top.count("Check whether") == 1
    assert f"Check whether {route}." in top
    assert f"The trip works if {route}." in rest


def test_only_the_visit_needs_a_faster_cab(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    doc = json.loads((FLIGHT.parent / "depends-on-the-cab.json").read_bytes())
    visit = doc["decisions"].pop(0)
    assert visit["lock"] == "museum-visit"
    trip.write_text(json.dumps(doc))
    pin = {"id": "together", "lock": visit["lock"], "persons": visit["persons"]}
    ask = json.dumps({"id": "visit", "name": "Keep the visit", "pins": [pin]})
    top = review(trip, EARLIER, None, False, [ask]).split("Records to append")[0]
    assert "FEASIBLE → FEASIBLE" in top
    assert "UNDETERMINED → UNDETERMINED" in top
    assert top.count("Check whether") == 2
    for side, minutes in (("before", 45), ("after", 15)):
        assert (
            f"VARIANT visit {side} — Check whether Cab to O'Hare takes {minutes} min or less."
            in top
        )


def test_no_advance_time_is_different_from_two_unknown_times(tmp_path: Path) -> None:
    # The train gets in at 4:30. At 4:15 we would need to check the cab as well.
    trip = tmp_path / "trip.json"
    doc = json.loads((FLIGHT.parent / "depends-on-the-cab.json").read_bytes())
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "bag-drop"]
    start = next(f for f in doc["facts"] if f["id"] == "flight-time")
    start["starts_at"] = "2027-05-15T16:15:00-05:00[America/Chicago]"
    trip.write_text(json.dumps(doc))
    top = review(trip, EARLIER, None, False).split("Records to append")[0]
    assert "UNDETERMINED → UNDETERMINED" in top
    assert top.count("Check whether") == 1
    assert "Check whether nobody has to be at O'Hare before Flight home starts." in top
    shown = json.loads(review(trip, EARLIER, None, True))
    assert len(shown["before"]["missing"][0]) == 2
    assert shown["after"]["missing"][0][0]["at_most"] == "PT0S"


def test_a_time_without_a_limit_stays_in_the_report(tmp_path: Path) -> None:
    path = FLIGHT.parent / "the-flight-has-no-time-yet.json"
    addition = tmp_path / "extra.json"
    addition.write_text(json.dumps({"places": [{"id": "pier", "name": "Pier"}]}))
    top, rest = review(path, addition, None, False).split("Records to append")
    assert "UNDETERMINED → UNDETERMINED" in top
    assert "Check whether" not in top
    assert "The trip works if Flight home can start at any time." in rest


def test_a_limit_with_a_bet_points_to_the_risk(tmp_path: Path) -> None:
    path = EXAMPLES / "a-ticket" / "nobody-said-when-the-length-comes-out.json"
    addition = tmp_path / "extra.json"
    addition.write_text(json.dumps({"places": [{"id": "pier", "name": "Pier"}]}))
    top, rest = review(path, addition, None, False).split("Records to append")
    assert top.count("Check whether Skydeck visit takes 1 h 55 min or less.") == 2
    assert top.count("See the BETs in the full report.") == 2
    assert "At STAKE" in rest
