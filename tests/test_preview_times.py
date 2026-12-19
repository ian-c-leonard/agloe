"""The same activity can move without changing the answer or any choice of OPTION."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import asking, load
from tests.stories import (
    EXAMPLES,
    FOUND_LATER,
    at,
    cutoff,
    lasts,
    lock,
    starts_at,
    stays,
    trip_document,
    window,
    within,
)

STORY = EXAMPLES.parent / "docs" / "walkthrough" / "alternatives"
EVENING = EXAMPLES / "an-evening-out" / "blues-first.json"
QUESTIONS = [(STORY / f"{name}.json").read_text() for name in ("bar", "roof")]
HEADING = "Times that differ between the ITINERARIES shown"


def test_a_different_hour_only_in_the_plan_with_dinner(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(EVENING.read_bytes())
    notice = STORY / "earlier-table.json"
    words = review(trip, notice, None, False, QUESTIONS).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 3
    assert HEADING in words
    assert words.count("Dinner at the deep-dish place") == 1
    assert "VARIANT roof — Dinner at the deep-dish place (dinner-pizzeria) — Sam" in words
    assert "Start — 7:00 pm (America/Chicago) on Saturday 15 May 2027 → 6:00 pm" in words
    assert "End — 8:30 pm (America/Chicago) on Saturday 15 May 2027 → 7:30 pm" in words
    assert "Arrive" not in words
    data = json.loads(review(trip, notice, None, True, QUESTIONS))
    day = json.loads(trip.read_bytes())
    for side in ("before", "after"):
        if side == "after":
            day["facts"].extend(json.loads(notice.read_bytes())["facts"])
        file = asking(load(day), QUESTIONS)
        found = answers.check(file)
        assert compiler.check(file) == found
        assert data[side] == report.as_json(file, found)
    assert trip.read_bytes() == EVENING.read_bytes()
    applied = review(trip, notice, data["expect"], False, QUESTIONS)
    assert HEADING in applied
    assert json.loads(trip.read_bytes()) == day


def test_an_earlier_cutoff_for_the_same_flight(tmp_path: Path) -> None:
    change = tmp_path / "change.json"
    fact = dict(cutoff("flight", "PT1H"), id="earlier", at=FOUND_LATER, replaces=["bag-drop"])
    change.write_text(json.dumps({"facts": [fact]}))
    path = EXAMPLES / "flight-home" / "works.json"
    words = review(path, change, None, False).split("Records to append")[0]
    assert "TRIP — Flight home (flight) — Alex and Sam" in words
    assert "At O'Hare by 4:15 pm (America/Chicago) on Saturday 15 May 2027 → 4:00 pm" in words
    assert "Start —" not in words and "End —" not in words


def test_a_flexible_time_moves_but_the_previous_hour_still_works(tmp_path: Path) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "proposal.json"
    day = trip_document(
        ["sam"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 17), lasts("visit", "PT1H"), cutoff("visit", "PT0S")],
        [lock("visit", "sam")],
    )
    trip.write_text(json.dumps(day))
    earlier = dict(
        within("visit", window(at(16), at(17))),
        id="extended",
        at=FOUND_LATER,
        replaces=["visit-time"],
    )
    notice.write_text(json.dumps({"facts": [earlier]}))
    words = review(trip, notice, None, False).split("Records to append")[0]
    assert "Start — 5:00 pm (America/Chicago) on Saturday 15 May 2027 → 4:00 pm" in words
    assert "within a window" in words
    assert "still work" in words
    assert "must move" not in words


@pytest.mark.parametrize("notice", ["notice.json", "dinner.json"])
def test_a_lost_plan_or_a_risk_is_not_a_different_scheduled_time(notice: str) -> None:
    words = review(EVENING, STORY / notice, None, False, QUESTIONS)
    assert HEADING not in words


def test_the_same_clock_reading_in_the_repeated_hour(tmp_path: Path) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "proposal.json"
    start = "2027-11-07T01:15:00-05:00[America/Chicago]"
    first = dict(starts_at("visit", 1), starts_at=start)
    day = trip_document(
        ["sam"],
        ["hall"],
        [stays("visit", "hall")],
        [first, lasts("visit", "PT5M"), cutoff("visit", "PT0S")],
        [lock("visit", "sam")],
    )
    trip.write_text(json.dumps(day))
    second = dict(
        first,
        starts_at=start.replace("-05:00", "-06:00"),
        id="later",
        at=FOUND_LATER,
        replaces=["visit-time"],
    )
    notice.write_text(json.dumps({"facts": [second]}))
    words = review(trip, notice, None, False).split("Records to append")[0]
    assert "1:15 am (America/Chicago, UTC-5)" in words
    assert "1:15 am (America/Chicago, UTC-6)" in words


@pytest.mark.parametrize(
    ("old", "new", "shown"),
    [
        (
            "PT0S",
            "PT30M",
            "No early arrival shown → At hall by 11:45 pm (America/Chicago) on Friday 14 May 2027",
        ),
        (
            "PT30M",
            "PT0S",
            "At hall by 11:45 pm (America/Chicago) on Friday 14 May 2027 → no early arrival shown",
        ),
        (
            "PT15M",
            "PT30M",
            "At hall by 12:00 am (America/Chicago) on Saturday 15 May 2027 → "
            "11:45 pm (America/Chicago) on Friday 14 May 2027",
        ),
    ],
)
def test_the_deadline_can_be_the_day_before(tmp_path: Path, old: str, new: str, shown: str) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "proposal.json"
    day = trip_document(
        ["sam"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 0, 15), lasts("visit", "PT1H"), cutoff("visit", old)],
        [lock("visit", "sam")],
    )
    trip.write_text(json.dumps(day))
    change = dict(cutoff("visit", new), id="now", at=FOUND_LATER, replaces=["visit-cutoff"])
    notice.write_text(json.dumps({"facts": [change]}))
    words = review(trip, notice, None, False).split("Records to append")[0]
    assert shown in words
    assert "Start —" not in words and "End —" not in words


def test_only_the_end_of_dinner_moves(tmp_path: Path) -> None:
    notice = tmp_path / "proposal.json"
    change = dict(
        lasts("dinner-pizzeria", "PT1H"), id="shorter", at=FOUND_LATER, replaces=["pizzeria-length"]
    )
    notice.write_text(json.dumps({"facts": [change]}))
    words = review(EVENING, notice, None, False, QUESTIONS).split("Records to append")[0]
    assert "End — 8:30 pm (America/Chicago) on Saturday 15 May 2027 → 8:00 pm" in words
    assert "Start —" not in words


def test_same_instant_on_another_clock(tmp_path: Path) -> None:
    notice = tmp_path / "proposal.json"
    change = dict(
        starts_at("dinner-pizzeria", 19),
        starts_at="2027-05-16T00:00:00+00:00[UTC]",
        id="utc",
        at=FOUND_LATER,
        replaces=["pizzeria-time"],
    )
    notice.write_text(json.dumps({"facts": [change]}))
    words = review(EVENING, notice, None, False, QUESTIONS)
    assert HEADING not in words


def test_an_instant_with_a_different_party_is_shown_once(tmp_path: Path) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "proposal.json"
    day = trip_document(
        ["sam", "alex"],
        ["hall"],
        [stays("meet", "hall")],
        [starts_at("meet", 17), lasts("meet", "PT0S"), cutoff("meet", "PT0S")],
        [lock("meet", "sam")],
    )
    trip.write_text(json.dumps(day))
    earlier = dict(starts_at("meet", 16), id="earlier", at=FOUND_LATER, replaces=["meet-time"])
    joins = dict(lock("meet", "alex"), id="alex-joins")
    notice.write_text(json.dumps({"facts": [earlier], "decisions": [joins]}))
    words = review(trip, notice, None, False).split("Records to append")[0]
    assert "sam → sam and alex" in words
    assert words.count("5:00 pm (America/Chicago) on Saturday 15 May 2027 → 4:00 pm") == 1


def test_learning_the_end_of_a_visit(tmp_path: Path) -> None:
    trip, notice = tmp_path / "trip.json", tmp_path / "proposal.json"
    day = trip_document(
        ["sam"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 17), cutoff("visit", "PT0S")],
        [lock("visit", "sam")],
    )
    trip.write_text(json.dumps(day))
    notice.write_text(json.dumps({"facts": [lasts("visit", "PT1H")]}))
    words = review(trip, notice, None, False).split("Records to append")[0]
    assert "End — Unknown → 6:00 pm (America/Chicago) on Saturday 15 May 2027" in words
    assert "Start —" not in words
