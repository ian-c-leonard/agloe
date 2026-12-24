"""A proposal can change what cancelling costs without moving a single step."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import load
from tests.stories import EXAMPLES, FOUND_LATER, Document
from tests.test_deadlines import ALL, FREE, MONDAY, TUESDAY, WEDNESDAY, a_night, a_ticket, term

DESK = EXAMPLES.parent / "docs/walkthrough/fees/desk.json"
ROOM = EXAMPLES / "the-room/a-change.json"


def test_the_same_plan_can_cost_more_to_cancel_or_change(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(ROOM.read_bytes())
    shown = json.loads(review(trip, DESK, None, True))
    assert shown["before"]["itinerary"] == shown["after"]["itinerary"]
    assert shown["impact"]["before"] == shown["impact"]["after"]
    for key, cost in (("cancelling_now", "189.00"), ("changing_now", "25.00")):
        assert shown["before"][key][0]["costs"] == []
        assert shown["after"][key][0]["costs"] == [{"amount": cost, "currency": "USD"}]
    draft = review(trip, DESK, None, False).split("Records to append")[0]
    assert trip.read_bytes() == ROOM.read_bytes()
    applied = review(trip, DESK, shown["expect"], False).split("Records added")[0]
    assert json.loads(trip.read_bytes())["facts"][-1]["id"] == "desk"
    for words in (draft, applied):
        assert "Before — 9:00 am (America/Chicago) on Monday 10 May 2027 (FACT today)" in words
        assert (
            "After — 6:00 pm (America/Chicago) on Wednesday 12 May 2027 (FACT desk, confirmed)"
            in words
        )
        assert "What cancelling costs now:" in words
        assert "room, the BOOKING for Night at the hotel: nothing → 189.00 USD" in words
        assert "The fee for a change now, apart from any difference in price:" in words
        assert "room, the BOOKING for Night at the hotel: nothing → 25.00 USD" in words
        assert "skydeck-ticket" not in words


def opening(tmp_path: Path, doc: Document, fact: Document) -> str:
    trip, more = tmp_path / "trip.json", tmp_path / "proposal.json"
    trip.write_text(json.dumps(doc))
    more.write_text(json.dumps({"facts": [fact]}))
    for side in (doc, {**doc, "facts": [*doc["facts"], fact]}):
        file = load(side)
        assert report.as_json(file, answers.check(file)) == report.as_json(
            file, compiler.check(file)
        )
    return review(trip, more, None, False).split("Records to append")[0]


@pytest.mark.parametrize(
    ("last", "result"),
    [
        (term(None, WEDNESDAY), "the FILE does not say"),
        ({"from": WEDNESDAY, "accepted": False}, "the seller accepts no cancellation"),
        (term([("8.00", "CAD"), ("23.00", "USD")], WEDNESDAY), "8.00 CAD and 23.00 USD"),
    ],
)
def test_distinguish_silence_refusal_and_several_currencies(
    tmp_path: Path, last: Document, result: str
) -> None:
    doc = a_night(term(FREE), last, now=MONDAY)
    later = {"id": "later", "now": WEDNESDAY, "at": FOUND_LATER}
    words = opening(tmp_path, doc, later)
    assert f"nothing → {result}" in words
    assert "fee for a change" not in words


def test_when_the_clock_is_missing_do_not_assume_the_first_term(tmp_path: Path) -> None:
    fact: Document = {"id": "guess", "now": MONDAY, "at": FOUND_LATER}
    fact["source"] = {"evidence": "assumed", "text": "Monday morning"}
    words = opening(tmp_path, a_night(term(FREE), term(ALL, WEDNESDAY)), fact)
    assert "Before — time unknown" in words
    assert "(FACT guess, assumed)" in words
    assert "time unknown → nothing" in words
    for constant in (term(FREE), term(ALL), {"accepted": False}):
        assert "BOOKING" not in opening(tmp_path, a_night(constant), fact)


def test_no_comparison_when_the_effective_cost_is_the_same(tmp_path: Path) -> None:
    doc = a_night(term(FREE), term(ALL, WEDNESDAY), now=MONDAY)
    words = opening(tmp_path, doc, {"id": "later", "now": TUESDAY, "at": FOUND_LATER})
    assert "What cancelling costs now:" not in words


def test_the_same_amounts_in_another_order_do_not_change_the_cost(tmp_path: Path) -> None:
    doc = a_night(
        term([("8.00", "CAD"), ("23.00", "USD")]),
        term([("23", "USD"), ("8", "CAD")], WEDNESDAY),
        now=MONDAY,
    )
    words = opening(tmp_path, doc, {"id": "later", "now": WEDNESDAY, "at": FOUND_LATER})
    assert "What cancelling costs now:" not in words


def test_finding_out_when_the_visit_starts_can_settle_the_charge(tmp_path: Path) -> None:
    counted = {"length": "P2D", "before": "start", "of": "night"}
    doc = a_night(term(FREE), term(ALL, counted), now=MONDAY)
    when = doc["facts"].pop(0)
    words = opening(tmp_path, doc, when)
    assert "UNDETERMINED → FEASIBLE" in words
    assert f"{report.UNKNOWN_NOW} → nothing" in words


def test_no_change_accepted_even_for_a_room_outside_the_plan(tmp_path: Path) -> None:
    doc = a_night(now=MONDAY)
    doc["decisions"] = []
    doc["facts"][3]["booking"]["changing"] = [term(FREE), {"from": TUESDAY, "accepted": False}]
    words = opening(tmp_path, doc, {"id": "later", "now": TUESDAY, "at": FOUND_LATER})
    assert "no steps" in words
    assert "nothing → the seller accepts no change" in words


def test_a_clock_proposal_that_loses_to_the_desk_cannot_change_the_fee(tmp_path: Path) -> None:
    doc = a_night(term(FREE), term(ALL, WEDNESDAY), now=MONDAY)
    doc["facts"][-1]["source"] = {"evidence": "confirmed", "text": "Desk clock"}
    fact: Document = {"id": "later", "now": WEDNESDAY, "at": FOUND_LATER}
    fact["source"] = {"evidence": "assumed", "text": "Try waiting"}
    assert "What cancelling costs now:" not in opening(tmp_path, doc, fact)


def test_a_revised_receipt_can_leave_a_fee_unstated(tmp_path: Path) -> None:
    path = tmp_path / "stay.json"
    path.write_bytes(ROOM.read_bytes())
    expected = json.loads(review(path, DESK, None, True))["expect"]
    review(path, DESK, expected, False)
    correction = DESK.with_name("terms.json")
    words = review(path, correction, None, False).split("Records to append")[0]
    assert words.count("FACT desk, confirmed") == 1
    assert "Time used for both — 6:00 pm (America/Chicago)" in words
    assert "Before — room, the BOOKING for Night at the hotel: 189.00 USD" in words
    assert "After — desk-terms, the BOOKING for Night at the hotel: 95.00 USD" in words
    assert "Before — room, the BOOKING for Night at the hotel: 25.00 USD" in words
    assert "After — desk-terms, the BOOKING for Night at the hotel: no terms stated" in words
    assert "skydeck-ticket" not in words
    assert "189.00 USD →" not in words
    assert "Check payments and refunds separately." in words


def test_a_second_booking_for_the_same_night_does_not_replace_the_first(tmp_path: Path) -> None:
    doc = a_night(term(ALL), now=MONDAY)
    extra = a_ticket("extra", term(FREE))
    words = opening(tmp_path, doc, extra)
    assert "After — extra, the BOOKING for night: nothing" in words
    assert "room, the BOOKING" not in words and "189.00 USD →" not in words
