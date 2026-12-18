"""A payment that is still to pay: a BOOKING can say when the rest of its price is due."""

import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from agloe import compiler, report
from agloe.answers import Answer
from agloe.file import Booking, FileError, Money, load
from tests.stories import Document, at, booking, budget, cap, lock, needs_right, stays, trip
from tests.test_caps import a_tour
from tests.test_caps import at as timed
from tests.test_caps import in_words as cap_words
from tests.test_receipts import RECEIPTS, SUMS, a_tour_and_a_talk, in_words
from tests.test_where_a_path_ends import checked
from tests.test_whose_cost import EVERYONE, limit, split, the_caps


def due(paid: Document, when: object, part: int = 0) -> Document:
    """The same BOOKING, with one of its payments still to pay at this time."""
    paid["booking"]["paid"][part]["due"] = when
    return paid


EXAMPLES = Path(__file__).parent.parent / "examples"
AT_THE_TOUR = {"length": "PT0S", "after": "start", "of": "tour"}


def test_a_payment_can_say_when_it_is_due() -> None:
    """Alex pays for the tour at the dock when it starts, and Jo paid for the talk already."""
    file = a_tour_and_a_talk(
        due(booking("tour", "alex", paid="32.00 USD", by="alex"), AT_THE_TOUR),
        due(booking("talk", "sam", id="sam-talk", paid="8.50 USD"), at(9)),
        booking("talk", "jo", id="jo-talk", paid="8.50 USD", by="jo"),
    )
    tour = file.booking("tour", "alex")
    assert tour is not None and tour.paid is not None
    assert tour.paid[0].still_to_pay and tour.paid[0].due_counted is not None
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    words = in_words(file)
    assert words[words.index(RECEIPTS) + 1 : words.index(RECEIPTS) + 4] == [
        "  tour-booking: 32.00 USD, still to pay at 10:00 am on Saturday 15 May 2027 (when tour"
        " starts), by alex",
        "  sam-talk: 8.50 USD, still to pay at 9:00 am on Saturday 15 May 2027",
        "  jo-talk: 8.50 USD, paid by jo",
    ]
    assert words[words.index(SUMS) + 1].startswith(
        "  USD: 8.50 paid; 40.50 still to pay (tour-booking and sam-talk); "
    )
    money = report.as_json(file, found)["money"]
    assert isinstance(money, dict)
    paid = cast("list[dict[str, object]]", money["paid"])
    assert [each["due"] for each in paid] == [
        {"at": "2027-05-15T10:00:00-05:00[America/Chicago]", "stated": AT_THE_TOUR},
        {"at": "2027-05-15T09:00:00-05:00[America/Chicago]"},
        None,
    ]
    assert money["totals"][0]["paid"] == "8.50"
    assert money["totals"][0]["to_pay"] == "40.50"
    assert report.as_json(file, compiler.check(file)) == report.as_json(file, found)


def test_a_due_time_can_count_from_the_end_of_an_option() -> None:
    file = a_tour_and_a_talk(
        due(
            booking("tour", "alex", paid="32.00 USD"),
            {"length": "P1D", "after": "end", "of": "talk"},
        )
    )
    words = in_words(file)
    assert words[words.index(RECEIPTS) + 1] == (
        "  tour-booking: 32.00 USD, still to pay at 1:00 pm on Sunday 16 May 2027 (1 day after"
        " talk ends)"
    )


def test_nobody_knows_when_it_is_due_where_the_file_does_not_fix_that_moment() -> None:
    """The room is paid for at the hotel when the night starts, and nobody has said when."""
    raw = json.loads(Path(EXAMPLES, "the-room", "paid-at-the-hotel.json").read_text())
    raw["facts"] = [fact for fact in raw["facts"] if fact["id"] != "night-time"]
    file = load(raw)
    room = next(fact for fact in file.facts if isinstance(fact, Booking) and fact.id == "room")
    assert room.paid is not None
    part = room.paid[0]
    assert part.still_to_pay and part.due is None
    clock = report.Clock(file.zone, False)
    assert report.payment_due(file, clock, room, part) == (
        "when Night at the hotel starts (not known yet, since no FACT fixes when Night at the"
        " hotel starts)"
    )


@pytest.mark.parametrize("clash", [True, False])
def test_the_room_remains_due_when_the_next_morning_falls_apart(clash: bool) -> None:
    doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
    facts = {fact["id"]: fact for fact in doc["facts"]}
    if clash:
        facts["skydeck-time"]["starts_at"] = facts["breakfast-time"]["starts_at"]
    else:
        doc["facts"].remove(facts["skydeck-time"])
    file = load(doc)
    found = checked(file)
    assert found.answer is (Answer.INFEASIBLE if clash else Answer.UNDETERMINED)
    shape = report.as_json(file, found)
    assert "money" not in shape
    assert shape["still_to_pay"] == [
        {
            "booking": "room",
            "amount": "189.00",
            "currency": "USD",
            "by": "alex",
            "budget": None,
            "outside_budgets": False,
            "due": {
                "at": facts["night-time"]["starts_at"],
                "stated": {"length": "PT0S", "after": "start", "of": "night"},
            },
        }
    ]
    words = report.as_text(file, found)
    assert words.count("189.00 USD, still to pay at 11:30 pm") == 1
    assert "when Night at the hotel starts), by Alex" in words
    assert "The money of this plan" not in words


def test_an_unknown_balance_is_outstanding_but_a_deposit_and_a_zero_charge_are_not() -> None:
    doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
    doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "night-time"]
    room = next(fact["booking"] for fact in doc["facts"] if fact["id"] == "room")
    paid = room["paid"]
    paid.append({"amount": "10.00", "currency": "USD"})
    paid.append({**paid[0], "amount": "0"})
    paid.append({"outside_budgets": True, "due": at(9)})
    file = load(doc)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    shape = report.as_json(file, found)
    first, other = cast("list[Document]", shape["still_to_pay"])
    assert first["amount"] == "189.00" and first["due"]["at"] is None
    assert other["amount"] is None and other["due"]["at"] == at(9)
    words = report.as_text(file, found)
    assert "189.00 USD, still to pay when Night at the hotel starts (not known yet" in words
    assert "an amount that the FILE does not state, still to pay" in words
    assert words.count("still to pay") == 2
    paid.pop()
    del paid[0]["due"]
    settled = load(doc)
    assert "still_to_pay" not in report.as_json(settled, checked(settled))


def test_a_payment_still_to_pay_counts_toward_a_cap_as_one_that_is_paid() -> None:
    """Sam pays 30 dollars at the dock, from the trip money, which may spend 50: a second
    ticket at 32 dollars does not fit, whether the first is paid or still to pay."""
    ticket = due(booking("tour", "sam", paid="30 USD", budget="trip-money"), AT_THE_TOUR)
    more = booking("tour", "jo", id="jos", paid="15 USD", budget="trip-money")
    file = a_tour(ticket, more, caps=[cap("trip-money", "50 USD")])
    assert checked(file).answer is Answer.FEASIBLE
    row = cap_words(file)[-1]
    assert row == (
        "  trip-money-cap: at most 50 USD from trip-money: 15 paid; 30 still to pay; 0 still"
        " to buy; 5 left"
    )
    (row_as_json,) = cast("list[dict[str, object]]", report.as_json(file, checked(file))["caps"])
    assert (row_as_json["paid"], row_as_json["to_pay"], row_as_json["left"]) == ("15", "30", "5")
    over = a_tour(
        ticket,
        due(booking("tour", "jo", id="jos", paid="25 USD", budget="trip-money"), at(9)),
        caps=[cap("trip-money", "50 USD")],
    )
    conflict = checked(over)
    assert conflict.answer is Answer.INFEASIBLE
    # Both charges explain the conflict. The amount owed is still just the two payments.
    shape = report.as_json(over, conflict)
    assert shape["still_to_pay"] == shape["payments"]
    assert report.known_money(over, conflict) == [{"currency": "USD", "paid": "0", "to_pay": "55"}]


def test_a_due_time_is_a_time_or_counts_from_an_option_and_not_from_the_purchase() -> None:
    def problems(when: object) -> str:
        with pytest.raises(FileError) as refused:
            a_tour_and_a_talk(due(booking("tour", "alex", paid="32.00 USD"), when))
        return str(refused.value)

    assert "only a term counts from the purchase" in problems(
        {"length": "PT1H", "after": "purchase"}
    )
    assert "not an OPTION" in problems({"length": "PT0S", "after": "start", "of": "dinner"})
    assert "fits no known shape" in problems("tomorrow")
    paid = a_tour_and_a_talk(booking("tour", "alex", paid="32.00 USD"))
    found = paid.booking("tour", "alex")
    assert found is not None and found.paid is not None
    assert not found.paid[0].still_to_pay
    assert found.paid[0].money == Money(Decimal("32.00"), "USD")


def test_a_budget_lists_alex_and_still_the_payment_reads_like_any_other() -> None:
    pots = [budget("trip-money", "alex", "sam", "jo")]
    file = a_tour_and_a_talk(
        due(booking("tour", "alex", paid="0 USD", by="alex"), AT_THE_TOUR), budgets=pots
    )
    words = in_words(file)
    assert words[words.index(RECEIPTS) + 1] == (
        "  tour-booking: nothing, still to pay at 10:00 am on Saturday 15 May 2027 (when tour"
        " starts), by alex"
    )


def test_a_cap_on_a_person_counts_their_share_of_what_is_still_to_pay() -> None:
    """The room for all three is paid for at the hotel when the night starts. A third is
    Jo's cost, whether it is paid or still to pay."""
    room = booking("night", *EVERYONE, id="the-room", paid="300.00 USD", budget="trip-money")
    facts = [*timed("night", 23), needs_right("night"), due(room, at(23))]
    decisions = [lock("night", *EVERYONE), limit("jo", "100.00 USD"), split()]
    pots = [budget("trip-money", *EVERYONE)]
    stay = [stays("night", "hotel")]
    file = trip(EVERYONE, ["hotel"], stay, facts, decisions, rights=True, budgets=pots)
    assert checked(file).answer is Answer.FEASIBLE
    assert the_caps(file) == [
        "jo-limit: at most 100.00 USD of what is jo's cost: 100.00 paid or still to pay; 0.00"
        " still to buy; 0.00 left"
    ]
    tight = [lock("night", *EVERYONE), limit("jo", "99.99 USD"), split()]
    over = trip(EVERYONE, ["hotel"], stay, facts, tight, rights=True, budgets=pots)
    assert checked(over).answer is Answer.INFEASIBLE
