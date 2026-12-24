"""A decision can come due earlier even when cancelling still costs nothing."""

import json
from pathlib import Path

import pytest

from agloe.changes import review
from tests.stories import EXAMPLES, FOUND_LATER, any_time, at
from tests.test_counted_times import TWO_DAYS_BEFORE
from tests.test_deadlines import ALL, FREE, MONDAY, WEDNESDAY, a_night, a_ticket, term
from tests.test_preview_fees import opening

EARLIER = EXAMPLES.parent / "docs/walkthrough/fees/check-in.json"
HEADING = "BOOKINGs with different DEADLINEs"


def test_when_waiting_until_ten_costs_189_dollars(tmp_path: Path) -> None:
    trip = tmp_path / "friday.json"
    original = (EXAMPLES / "the-room/two-days-before-the-night.json").read_bytes()
    trip.write_bytes(original)
    pair = json.loads(review(trip, EARLIER, None, True))
    for side, time in [("before", "23:30"), ("after", "21:30")]:
        report = pair[side]
        assert report["answer"] == "FEASIBLE"
        assert report["cancelling_now"][0]["costs"] == []
        assert report["deadlines"][0]["at"] == f"2027-05-12T{time}:00-05:00[America/Chicago]"
    draft = review(trip, EARLIER, None, False).partition("Records to append")[0]
    assert trip.read_bytes() == original
    applied = review(trip, EARLIER, pair["expect"], False).partition("Records added")[0]
    for words in (draft, applied):
        assert HEADING in words
        assert "Before — 11:30 pm (America/Chicago) on Wednesday 12 May 2027" in words
        assert "After — 9:30 pm (America/Chicago) on Wednesday 12 May 2027" in words
        assert words.count("2 days before Night at the hotel starts") == 2
        assert words.count("room, the BOOKING for Night at the hotel") == 2
        assert words.count("nothing → 189.00 USD") == 2
        assert "skydeck-ticket" not in words
        assert "What cancelling costs now" not in words


def test_one_fee_moves_and_one_does_not(tmp_path: Path) -> None:
    doc = a_night(term(FREE), term(ALL, WEDNESDAY), now=MONDAY)
    terms = [term(FREE), {"from": TWO_DAYS_BEFORE, "accepted": False}]
    doc["facts"][3]["booking"]["changing"] = terms
    earlier = {"id": "earlier", "option": "night", "starts_at": at(20), "at": FOUND_LATER}
    words = opening(tmp_path, doc, earlier)
    assert "8:00 pm (America/Chicago) on Thursday 13 May" in words
    assert "189.00" not in words
    assert "nothing → the seller accepts no change" in words
    assert "fee" in words


@pytest.mark.parametrize("timed", [True, False])
def test_a_time_can_be_found_or_lost(tmp_path: Path, timed: bool) -> None:
    doc = a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE))
    fixed = doc["facts"][0]
    doc["facts"][0] = fixed if timed else any_time("night")
    change = any_time("night") if timed else fixed
    words = opening(tmp_path, doc, {**change, "id": "new", "at": FOUND_LATER})
    assert "Time used for both — time unknown" in words
    assert "2 days before night starts (not known yet" in words
    side = "Before" if timed else "After"
    assert f"{side} — 11:30 pm (America/Chicago) on Thursday 13 May" in words


def test_a_tick_of_the_clock_does_not_move_the_terms(tmp_path: Path) -> None:
    doc = a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE), now=MONDAY)
    tick = {"id": "later", "now": at(23, 30, day=13), "at": FOUND_LATER}
    words = opening(tmp_path, doc, tick)
    assert "nothing → 189.00 USD" in words
    assert HEADING not in words


def test_the_deadline_can_depend_on_a_choice_that_is_still_open(tmp_path: Path) -> None:
    hours = {"length": "PT2H", "before": "start", "of": "night"}
    doc = a_night(term(FREE), term(ALL, hours), now=MONDAY)
    flexible = {**any_time("night"), "id": "flexible", "at": FOUND_LATER}
    words = opening(tmp_path, doc, flexible)
    assert "Before — 9:30 pm (America/Chicago)" in words
    assert "After — 2 h before night starts (the time depends on the plan)" in words


def test_only_the_new_receipt_has_a_deadline(tmp_path: Path) -> None:
    doc = a_night(term(FREE), now=MONDAY)
    second = a_ticket("another", term(FREE), term(None, WEDNESDAY))
    words = opening(tmp_path, doc, second)
    deadline = words.split(HEADING)[1].partition("Check payments")[0]
    assert "Before —" not in deadline
    assert "After — 6:00 pm (America/Chicago)" in deadline
    assert "another, the BOOKING for night" in deadline
    assert "nothing → the FILE does not say" in deadline
    assert "room," not in words


def test_a_later_fixed_term_of_the_same_booking_stays_out_of_the_comparison(
    tmp_path: Path,
) -> None:
    until = term([("90.00", "USD")], TWO_DAYS_BEFORE)
    doc = a_night(term(FREE), until, term(ALL, at(12, day=14)), now=MONDAY)
    earlier = {"id": "earlier", "option": "night", "starts_at": at(19), "at": FOUND_LATER}
    words = opening(tmp_path, doc, earlier)
    assert words.count("nothing → 90.00 USD") == 2
    assert "189.00" not in words
