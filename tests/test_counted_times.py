"""A term that states its time from another moment, as a seller does: 48 hours before check-in,
or 24 hours after booking. Where the FILE fixes that moment, so is the time. Where it does not,
nobody knows the time yet, and the report says so."""

import json
from typing import Any, cast

import pytest

from agloe import answers, report
from agloe.answers import check, costs_now, deadlines, unknown_now
from agloe.file import Booking, Counted, instant, load
from agloe.view import trip
from tests.stories import EXAMPLES, FOUND, Document, any_time, at
from tests.test_deadlines import ALL, FREE, MONDAY, a_night, problems, term, words
from tests.test_offer_terms import bet_as_json, offer_line, refundable, stake_line, usd

# The night starts at 11:30 pm on Saturday 15 May.
TWO_DAYS_BEFORE = {"length": "P2D", "before": "start", "of": "night"}
A_DAY_AFTER = {"length": "PT24H", "after": "purchase"}
SUNDAY_EVENING = "2027-05-09T20:00:00-05:00[America/Chicago]"
DAY_AFTER_SUNDAY = "2027-05-10T20:00:00-05:00[America/Chicago]"


def made_at(document: Document, when: str) -> Document:
    """The FILE, with the room bought at that time."""
    room = next(fact for fact in document["facts"] if fact["id"] == "room")
    room["booking"]["made_at"] = when
    return document


def found_out(document: Document, when: str) -> Document:
    """The FILE, with the room found out at that time."""
    next(fact for fact in document["facts"] if fact["id"] == "room")["at"] = when
    return document


def room(document: Document) -> Booking:
    file = load(document)
    return next(fact for fact in file.facts if isinstance(fact, Booking) and fact.id == "room")


def terms_as_json(document: Document) -> dict[str, Any]:
    file = load(document)
    return report.as_json(file, check(file))


# The format.


def test_a_term_can_count_from_the_start_of_an_option() -> None:
    first, second = room(a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE))).cancelling
    assert first.from_purchase
    assert second.counted == Counted("P2D", 2, 0, False, "start", "night")
    assert second.since == instant(at(23, 30, day=13))


def test_a_day_is_a_day_on_the_clock_of_the_moment_it_counts_from() -> None:
    """Two days before 11:30 pm is 11:30 pm two days earlier, though the clocks went forward
    in between. 48 hours before it is an hour earlier."""
    days, hours = (
        room(set_on_a_spring_night(a_night(term(FREE), term(ALL, length)))).cancelling[1].since
        for length in (TWO_DAYS_BEFORE, {**TWO_DAYS_BEFORE, "length": "PT48H"})
    )
    assert days == instant("2027-03-13T23:30:00-06:00[America/Chicago]")
    assert hours == instant("2027-03-13T22:30:00-06:00[America/Chicago]")


def set_on_a_spring_night(document: Document) -> Document:
    """The FILE, with the night on Monday 15 March, just after the clocks went forward."""
    night = next(fact for fact in document["facts"] if fact["id"] == "night-time")
    night["starts_at"] = "2027-03-15T23:30:00-05:00[America/Chicago]"
    return document


def test_a_term_can_count_from_the_end_of_an_option() -> None:
    """The night starts at 11:30 pm and takes 8 hours: it ends at 7:30 am on Sunday."""
    after_it = {"length": "PT2H", "after": "end", "of": "night"}
    (_, second) = room(a_night(term(FREE), term(ALL, after_it))).cancelling
    assert second.since == instant(at(9, 30, day=16))


def test_a_term_can_count_from_when_the_booking_was_made() -> None:
    document = made_at(a_night(term(FREE), term(ALL, A_DAY_AFTER)), SUNDAY_EVENING)
    found_out(document, SUNDAY_EVENING)
    assert room(document).made == instant(SUNDAY_EVENING)
    assert room(document).cancelling[1].since == instant(DAY_AFTER_SUNDAY)
    # Without that time, nobody knows when the term starts.
    (_, second) = room(a_night(term(FREE), term(ALL, A_DAY_AFTER))).cancelling
    assert second.unknown and second.since is None


def test_a_start_that_no_fact_fixes_leaves_the_time_unknown() -> None:
    for start in (any_time("night"), None):
        document = a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE))
        document["facts"] = [fact for fact in document["facts"] if fact["id"] != "night-time"]
        document["facts"] += [] if start is None else [start]
        assert room(document).cancelling[1].unknown


def test_the_form_of_a_counted_time() -> None:
    refused = [
        {"length": "P1D", "after": "purchase"},
        {"length": "PT1H", "before": "purchase"},
        {"length": "PT1H", "after": "purchase", "of": "night"},
        {"length": "PT1H", "before": "start"},
        {"length": "PT1H", "before": "start", "after": "end", "of": "night"},
        {"length": "1 day", "before": "start", "of": "night"},
    ]
    for stated in refused:
        assert "/facts/3/booking/cancelling/1/from" in problems(
            a_night(term(FREE), term(ALL, stated))
        ), stated
    nowhere = {"length": "PT1H", "before": "start", "of": "nowhere"}
    assert "/facts/3/booking/cancelling/1/from: nowhere" in problems(
        a_night(term(FREE), term(ALL, nowhere))
    )


def test_the_terms_stay_in_the_order_of_time() -> None:
    later = {"length": "P3D", "before": "start", "of": "night"}
    assert "/facts/3/booking/cancelling/2: it does not start after the term before it" in problems(
        a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE), term(FREE, later))
    )
    # Two times that count from one moment by the hour are told apart, though nobody knows it.
    first, second = ({**A_DAY_AFTER, "length": length} for length in ("PT24H", "PT2H"))
    assert "/facts/3/booking/cancelling/2: it does not start after the term before it" in problems(
        a_night(term(FREE), term(ALL, first), term(FREE, second))
    )
    # A time that counts from a moment nobody knows yet cannot be told apart from another.
    document = a_night(term(FREE), term(ALL, A_DAY_AFTER), term(FREE, at(9, 0, day=1)))
    assert [each.unknown for each in room(document).cancelling] == [False, True, False]


def test_a_booking_is_made_no_later_than_it_is_found_out() -> None:
    later = "2027-05-01T09:00:00-05:00[America/Chicago]"
    assert later > FOUND
    assert "/facts/3: it is found out before it is made" in problems(
        made_at(a_night(term(FREE), term(ALL, A_DAY_AFTER)), later)
    )


# The report.


def test_a_deadline_says_how_the_file_states_its_time() -> None:
    document = a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE), now=MONDAY)
    assert (
        "\n  11:30 pm on Thursday 13 May 2027 (2 days before night starts): a term"
        " for cancelling room, the BOOKING for night, starts."
    ) in words(document)
    (deadline,) = terms_as_json(document)["deadlines"]
    assert deadline["at"] == at(23, 30, day=13)
    assert deadline["stated"] == TWO_DAYS_BEFORE


def test_a_deadline_whose_time_nobody_knows_is_listed_apart() -> None:
    document = a_night(term(FREE), term(ALL, A_DAY_AFTER), now=MONDAY)
    text = words(document)
    assert text.endswith(
        "\nDEADLINEs whose time nobody knows yet, so nobody knows whether they have passed:\n"
        "  24 h after room was made (not known yet, since room does not say when it was made):"
        " a term for cancelling room, the BOOKING for night, starts. Cancelling"
        " costs 189.00 USD in it, and nothing in the term before it. At STAKE: 189.00 USD.\n"
        "\nWhat cancelling costs now:\n"
        "  room, the BOOKING for night: not known yet, since a term whose time"
        " nobody knows yet may have started\n"
        "\nNo terms for changing are stated for room.\n"
    )
    found = terms_as_json(document)
    (deadline,) = found["deadlines"]
    assert (deadline["at"], deadline["stated"]) == (None, A_DAY_AFTER)
    assert found["cancelling_now"][0]["term_known"] is False
    file = load(document)
    assert unknown_now(file, "cancelling") == ("room",)
    assert costs_now(file, "cancelling") == (("room", None),)


def test_a_start_that_no_fact_fixes_is_named() -> None:
    document = a_night(term(FREE), term(ALL, TWO_DAYS_BEFORE))
    document["facts"] = [fact for fact in document["facts"] if fact["id"] != "night-time"]
    document["facts"].append(any_time("night"))
    assert (
        "\n  2 days before night starts (not known yet, since no FACT fixes when"
        " night starts): a term for cancelling room"
    ) in words(document)


def test_a_deadline_whose_time_nobody_knows_has_passed_where_a_later_one_has() -> None:
    document = a_night(term(FREE), term(ALL, A_DAY_AFTER), term(FREE, at(9, 0, day=1)))
    assert [each.at for each in deadlines(load(document))] == [instant(at(9, 0, day=1)), None]
    document["facts"].append({"id": "today", "now": MONDAY, "at": FOUND})
    file = load(document)
    assert deadlines(file) == ()
    assert unknown_now(file, "cancelling") == ()
    assert costs_now(file, "cancelling") == (("room", ()),)


def test_the_example_says_when_the_ticket_was_bought() -> None:
    document = json.loads((EXAMPLES / "the-room" / "bought-on-sunday-evening.json").read_text())
    file = load(document)
    first = answers.every_deadline(file)[0]
    assert isinstance(first, answers.Deadline)
    assert (first.at, first.counted) == (
        instant(DAY_AFTER_SUNDAY),
        Counted("PT24H", 0, 86400, True, "purchase"),
    )


# What a place of an OFFER costs to take back, and the STAKE of a BET.


def test_an_offer_states_a_term_that_counts_from_when_a_place_is_bought() -> None:
    document = refundable(
        cancelling=[{"costs": [usd("0.00")]}, {"from": A_DAY_AFTER, "costs": [usd("16.00")]}]
    )
    assert (
        "Cancelling costs nothing from when it is bought, then costs 16.00 USD from 24 h after it"
        " is bought."
    ) in offer_line(document)
    offer_terms = terms_as_json(document)["offer_terms"][0]["cancelling"]
    assert offer_terms[1] == {"from": None, "costs": [usd("16.00")], "stated": A_DAY_AFTER}


def test_the_stake_depends_on_when_the_place_is_bought() -> None:
    """Sam has to buy before 5:00 pm on Thursday, and the length comes out at 9:00 am on
    Friday. A place bought on Monday costs 16 dollars to cancel by then, one bought on Thursday
    afternoon nothing."""
    document = refundable(
        cancelling=[{"costs": [usd("0.00")]}, {"from": A_DAY_AFTER, "costs": [usd("16.00")]}]
    )
    assert stake_line(document) == (
        "At STAKE: unknown. When a term for cancelling a place of skydeck-tickets starts depends"
        " on when the place is bought."
    )
    assert {key: bet_as_json(document)[key] for key in ("stake", "term_known")} == {
        "stake": None,
        "term_known": False,
    }


@pytest.mark.parametrize(
    ("length", "line"),
    [
        (
            "PT1H",
            "At STAKE: 16.00 USD, what cancelling a place of skydeck-tickets costs then, by its"
            " terms.",
        ),
        (
            "PT100H",
            "Nothing is at STAKE: by the terms of skydeck-tickets, cancelling costs nothing then.",
        ),
    ],
)
def test_the_stake_is_known_where_it_is_the_same_whenever_the_place_is_bought(
    length: str, line: str
) -> None:
    """Bought by Thursday, a place costs 16 dollars to cancel an hour later, so by Friday it
    does. 100 hours after Monday is Friday afternoon: cancelling still costs nothing then."""
    later = {**A_DAY_AFTER, "length": length}
    document = refundable(
        cancelling=[{"costs": [usd("0.00")]}, {"from": later, "costs": [usd("16.00")]}]
    )
    assert stake_line(document) == line


# The page.


def test_a_page_is_sent_how_the_file_states_the_time_of_a_term() -> None:
    document = a_night(
        term(FREE), term(ALL, TWO_DAYS_BEFORE), term(FREE, {**A_DAY_AFTER, "length": "PT200H"})
    )
    file = load(document)
    sent = trip.shown(file, check(file))
    assert sent is not None
    rights = cast(list[Document], sent["rights"])
    (booking,) = [each for right in rights for each in right["bookings"]]
    assert [each["since"] for each in booking["terms"]["cancelling"]] == [
        None,
        "11:30 pm (UTC-5) on Thursday 13 May 2027 (2 days before night starts)",
        "200 h after room was made (not known yet, since room does not say when it was made)",
    ]
