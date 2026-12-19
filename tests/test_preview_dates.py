"""A change to a TRIP boundary can take a whole night out of a daily minimum."""

import json
from pathlib import Path

import pytest

from agloe.changes import review
from tests.stories import EXAMPLES

NIGHTS = EXAMPLES / "eight-hours-each-night"
ZONE = "-05:00[America/Chicago]"
AT = "2027-05-09T09:00:00" + ZONE
TITLE = "Dates covered by eight hours in bed each night (eight-hours)"
FRIDAY = "Friday 14 May 2027"
SATURDAY = "Saturday 15 May 2027"
BOTH = f"{FRIDAY} through {SATURDAY}"


def move(start: str, end: str) -> str:
    return json.dumps(
        {
            "decisions": [
                {"id": "release-start", "undoes": "trip-start", "by": "jo", "at": AT},
                {"id": "release-end", "undoes": "trip-end", "by": "jo", "at": AT},
                {"id": "arrive", "trip_starts_at": start + ":00" + ZONE, "by": "jo", "at": AT},
                {"id": "leave", "trip_ends_at": end + ":00" + ZONE, "by": "jo", "at": AT},
            ]
        }
    )


def test_one_minute_excludes_the_night_before_the_hike(tmp_path: Path) -> None:
    trip, change = tmp_path / "trip.json", tmp_path / "later.json"
    doc = json.loads((NIGHTS / "the-early-hike.json").read_text())
    doc["decisions"][0]["trip_starts_at"] = "2027-05-14T15:00:00" + ZONE
    original = json.dumps(doc)
    trip.write_text(original)
    change.write_text(move("2027-05-14T15:01", "2027-05-16T14:00"))
    shown = json.loads(review(trip, change, None, True))
    assert shown["before"]["day_coverage"][0]["count"] == 2
    assert shown["after"]["day_coverage"][0]["partial"] == ["2027-05-14"]
    preview = review(trip, change, None, False)
    assert trip.read_text() == original
    applied = review(trip, change, shown["expect"], False)
    for words in (preview, applied):
        top, rest = words.split("Records ", 1)
        assert top.startswith("INFEASIBLE → FEASIBLE")
        assert top.count(TITLE) == 1
        assert f"Before — {BOTH}." in top
        assert "from 3:00 pm until 6:00 am the next day by the clocks of America/Chicago" in top
        assert (
            f"After — {SATURDAY}. No minimum for the partial stretch starting on {FRIDAY}." in top
        )
        assert "6 h for Friday night at the inn" in rest


@pytest.mark.parametrize(
    ("start", "end", "dates"),
    [
        ("2027-05-14T11:00", "2027-05-16T06:00", None),
        (
            "2027-05-14T12:00",
            "2027-05-16T05:59",
            f"{FRIDAY}. No minimum for the partial stretch starting on {SATURDAY}.",
        ),
        (
            "2027-05-14T15:01",
            "2027-05-16T05:59",
            "no full stretches. No minimum for the partial stretches starting on "
            f"{FRIDAY} and {SATURDAY}.",
        ),
        ("2027-05-13T15:00", "2027-05-15T14:00", f"Thursday 13 May 2027 through {FRIDAY}."),
    ],
)
def test_compare_dates_even_when_the_count_or_the_answer_stays_the_same(
    tmp_path: Path, start: str, end: str, dates: str | None
) -> None:
    change = tmp_path / "change.json"
    change.write_text(move(start, end))
    top = review(NIGHTS / "works.json", change, None, False).split("Records to append")[0]
    if dates is None:
        assert TITLE not in top
    else:
        assert TITLE in top and f"Before — {BOTH}." in top and f"After — {dates}" in top


def test_adding_a_minimum_can_leave_no_full_nights(tmp_path: Path) -> None:
    trip, change = tmp_path / "trip.json", tmp_path / "minimum.json"
    doc = json.loads((NIGHTS / "works.json").read_text())
    doc["decisions"][0]["trip_starts_at"] = "2027-05-14T15:01:00" + ZONE
    doc["decisions"][1]["trip_ends_at"] = "2027-05-16T05:59:00" + ZONE
    change.write_text(json.dumps({"wants": [doc["wants"].pop()]}))
    trip.write_text(json.dumps(doc))
    top = review(trip, change, None, False).split("Records to append")[0]
    assert TITLE in top and "Before — no such minimum." in top
    assert "After — no full stretches." in top and f"{FRIDAY} and {SATURDAY}" in top


def test_a_new_request_can_replace_a_minimum_entirely(tmp_path: Path) -> None:
    change = tmp_path / "replace.json"
    replacement = {
        "id": "late-start",
        "name": "a late start",
        "replaces": ["eight-hours"],
        "holders": [{"person": "jo", "degree": "like", "by": "jo", "at": AT}],
        "by": "jo",
        "at": AT,
    }
    change.write_text(json.dumps({"wants": [replacement]}))
    top = review(NIGHTS / "works.json", change, None, False).split("Records to append")[0]
    assert TITLE in top and f"Before — {BOTH}." in top
    assert "After — no such minimum." in top
    assert "no full stretches" not in top
