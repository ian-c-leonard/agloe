"""The time of a term, and the time at which something about an OPTION can first be known,
move with the plan where they count by hours, minutes and seconds from the start of an OPTION
that the FILE does not fix: "free to cancel until 2 hours before the boat leaves", or "the
length of the visit is posted 2 hours before it". Each plan with that OPTION gives the time.
The report words a DEADLINE of such a term as the FILE counts it, and a BET looks at the time
that the plan of its case gives."""

import json
from typing import Any, cast

import pytest

from agloe import report
from agloe.answers import Answer
from agloe.file import Booking, KnownFrom, Offer, load
from tests.stories import EXAMPLES
from tests.test_moving_offer_times import adding, the_boat
from tests.test_times_of_day import checked

HOUR = 3600
TICKET = EXAMPLES / "a-ticket" / "posted-two-hours-before.json"
SEAT = EXAMPLES / "booked-a-day-ahead" / "free-to-cancel-until-two-hours-before.json"
MADE = "2027-05-10T10:00:00-05:00[America/Chicago]"

type Document = dict[str, Any]


def a_seat(since: object) -> Document:
    """Sam's seat on the boat, booked on Monday: free to cancel, and 25.00 USD from this time."""
    terms = [
        {"costs": [{"amount": "0.00", "currency": "USD"}]},
        {"from": since, "costs": [{"amount": "25.00", "currency": "USD"}]},
    ]
    seat = {"options": ["boat"], "covers": ["sam"], "made_at": MADE, "cancelling": terms}
    return {"id": "sams-seat", "booking": seat, "at": MADE}


TWO_HOURS_BEFORE = {"length": "PT2H", "before": "start", "of": "boat"}


def seat_of(document: Document) -> Booking:
    file = load(document)
    return next(f for f in file.facts if isinstance(f, Booking) and f.id == "sams-seat")


def the_ticket(**changed: Document) -> Document:
    """The Skydeck story: the visit starts between 9:00 and 10:00 am on Saturday, its length is
    posted 2 hours before it starts, and a place costs 16.00 USD to cancel from 24 hours
    before it. ``changed`` gives FACTs other values."""
    document = cast("Document", json.loads(TICKET.read_text()))
    document["facts"] = [{**each, **changed.get(each["id"], {})} for each in document["facts"]]
    return document


# Which times move.


def test_a_term_counted_by_hours_from_a_start_the_plan_times_moves_with_it() -> None:
    (free, then) = seat_of(adding(the_boat(), a_seat(TWO_HOURS_BEFORE))).cancelling
    assert (free.moves, then.since, then.moves) == (None, None, ("boat", -2 * HOUR))


@pytest.mark.parametrize(
    ("since", "moving"),
    [
        ({"length": "P1D", "before": "start", "of": "boat"}, None),
        ({"length": "PT1H", "before": "end", "of": "boat"}, ("boat", 1800)),
        ({"length": "PT24H", "after": "purchase"}, None),
    ],
    ids=["a day", "from the end", "from the purchase"],
)
def test_which_terms_move(since: Document, moving: tuple[str, int] | None) -> None:
    """A day counts on the clock, so nobody knows that time yet. The boat takes an hour and a
    half. A term counted from when the BOOKING was made has a fixed time."""
    (_, then) = seat_of(adding(the_boat(), a_seat(since))).cancelling
    assert then.moves == moving


def test_a_term_counted_from_a_fixed_start_is_fixed() -> None:
    boat = {"starts_within": None, "starts_at": "2027-05-14T15:00:00-05:00[America/Chicago]"}
    (_, then) = seat_of(
        adding(the_boat(**{"boat-times": boat}), a_seat(TWO_HOURS_BEFORE))
    ).cancelling
    assert (then.since is not None, then.moves) == (True, None)


def test_a_time_posted_hours_before_a_start_the_plan_times_moves_with_it() -> None:
    file = load(the_ticket())
    said = next(f for f in file.facts if isinstance(f, KnownFrom))
    assert (said.at, said.moves) == (None, ("skydeck", -2 * HOUR))
    tickets = next(f for f in file.facts if isinstance(f, Offer) and f.id == "skydeck-tickets")
    assert tickets.cancelling[1].moves == ("skydeck", -24 * HOUR)


# What the report says of a term that moves.


def test_the_deadline_of_a_term_that_moves_is_listed_as_the_file_counts_it() -> None:
    file = load(adding(the_boat(), a_seat(TWO_HOURS_BEFORE)))
    found = checked(file)
    words = report.as_text(file, found)
    head = "DEADLINEs whose time moves with the plan: each plan gives it.\n"
    line = (
        "  2 h before River boat tour starts: a term for cancelling sams-seat, the BOOKING for"
        " River boat tour, starts."
    )
    assert head in words and line in words
    assert words.index(head) < words.index(line)
    deadlines = cast("list[Document]", report.as_json(file, found)["deadlines"])
    (term,) = [each for each in deadlines if each.get("booking") == "sams-seat"]
    assert (term["at"], term["moves"]) == (None, True)


def test_the_example_of_a_seat_is_that_file() -> None:
    assert json.loads(SEAT.read_text()) == adding(the_boat(), a_seat(TWO_HOURS_BEFORE))


def test_what_cancelling_costs_now_waits_for_the_plan() -> None:
    file = load(adding(the_boat(), a_seat(TWO_HOURS_BEFORE)))
    found = checked(file)
    assert (
        "  sams-seat, the BOOKING for River boat tour: not known yet, since a term whose time"
        " moves with the plan may have started\n"
    ) in report.as_text(file, found)
    (now,) = cast("list[Document]", report.as_json(file, found)["cancelling_now"])
    assert (now["term_known"], now["term_moves"]) == (False, True)


def test_a_term_counted_in_days_is_still_not_known_yet() -> None:
    file = load(adding(the_boat(), a_seat({"length": "P1D", "before": "start", "of": "boat"})))
    words = report.as_text(file, checked(file))
    assert "since a term whose time nobody knows yet may have started" in words
    assert "1 day before River boat tour starts (not known yet, since no FACT fixes" in words


def test_the_terms_of_an_offer_say_that_they_move() -> None:
    file = load(the_ticket())
    found = checked(file)
    offers = cast("list[Document]", report.as_json(file, found)["offer_terms"])
    (tickets,) = [each for each in offers if each["offer"] == "skydeck-tickets"]
    assert [term.get("moves") for term in tickets["cancelling"]] == [None, True]
    assert "then costs 16.00 USD from 24 h before Skydeck visit starts." in report.as_text(
        file, found
    )


# A BET looks at the times that the plan of its case gives.


def test_the_plan_gives_when_the_length_is_posted_and_what_is_at_stake() -> None:
    """The plan starts the visit at 9:00 am, so its length is posted at 7:00 am. A place bought
    before Thursday costs 16.00 USD to cancel by then: 24 hours before the visit has passed."""
    file = load(the_ticket())
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    (bet,) = [bet for case in found.missing for needed in case for bet in needed.bets]
    assert bet.known == "skydeck-programme"
    assert bet.starts == (("skydeck", 1810389600),)
    words = report.as_text(file, found)
    assert (
        "can first be known at 7:00 am on Saturday 15 May 2027 (2 h before Skydeck visit"
        " starts): skydeck-programme states it."
    ) in words
    assert "At STAKE: 16.00 USD, what cancelling a place of skydeck-tickets costs then" in words
    (case,) = cast("list[list[Document]]", report.as_json(file, found)["missing"])
    (sent,) = cast("list[Document]", case[0]["bets"])
    assert sent["known_from"] == "skydeck-programme" and "known_from_fact" not in sent
    assert sent["stake"] == [{"amount": "16.00", "currency": "USD"}]


def test_a_time_counted_from_an_option_outside_the_plan_only_might_make_a_bet() -> None:
    """The length is posted 2 hours before a briefing that nobody goes to: nobody knows when."""
    document = the_ticket(
        **{
            "skydeck-programme": {
                "duration_known_from": {"length": "PT2H", "before": "start", "of": "briefing"}
            }
        }
    )
    document["options"].append({"id": "briefing", "name": "Briefing", "place": "willis-tower"})
    briefing = {"id": "briefing-time", "option": "briefing", "starts_any_time": True}
    document["facts"].insert(1, {**briefing, "at": "2027-05-02T09:00:00-05:00[America/Chicago]"})
    file = load(document)
    found = checked(file)
    (bet,) = [bet for case in found.missing for needed in case for bet in needed.bets]
    assert bet.known is None
    words = report.as_text(file, found)
    assert (
        "skydeck-programme says that how long Skydeck visit takes can first be known 2 h before"
        " Briefing starts."
    ) in words
