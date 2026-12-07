"""An OFFER can state when it goes on sale and when it expires as a seller does: "on sale 30
days before the concert", "bookable until two days before the visit". Where the FILE fixes that
moment, so is the time. Where it does not, nobody knows the time yet, and the report says so."""

from typing import Any

import pytest

from agloe import answers, report
from agloe.answers import Expiry, Opening, expiries, openings, with_no_expiry
from agloe.file import Counted, File, FileError, Offer, instant
from tests.stories import (
    Document,
    any_time,
    at,
    before_ways_left,
    booking,
    cutoff,
    lasts,
    lock,
    needs_right,
    now,
    offer,
    stays,
    trip,
)
from tests.test_offers import EVERYONE, a_boat_tour

# The tour starts at 10:00 am on Saturday 15 May and ends at 11:00 am.
TWO_DAYS_BEFORE = {"length": "P2D", "before": "start", "of": "tour"}
FOUR_DAYS_BEFORE = {"length": "P4D", "before": "start", "of": "tour"}
MONDAY = now(9, day=10)


def tour(*more: Document, **times: str | Document) -> File:
    """Alex has a ticket for the boat tour, and two places are on offer at these times."""
    return a_boat_tour(booking("tour", "alex"), offer("tour", 2, **times), *more)  # pyright: ignore[reportArgumentType]


def untimed_tour(*more: Document, **times: str | Document) -> File:
    """The same tour, but its start is one that a plan chooses: no FACT fixes it."""
    facts = [
        any_time("tour"),
        lasts("tour", "PT1H"),
        cutoff("tour", "PT0S"),
        needs_right("tour"),
        booking("tour", "alex"),
        offer("tour", 2, **times),  # pyright: ignore[reportArgumentType]
        *more,
    ]
    return trip(
        EVERYONE,
        ["dock"],
        [stays("tour", "dock")],
        facts,
        [lock("tour", "alex", "sam")],
        rights=True,
    )


def the_offer(file: File) -> Offer:
    return next(fact for fact in file.facts if isinstance(fact, Offer))


def said(file: File) -> str:
    return before_ways_left(report.as_text(file, answers.check(file)))


def as_json(file: File) -> dict[str, Any]:
    return report.as_json(file, answers.check(file))


# The format.


def test_an_offer_can_count_its_times_from_the_start_of_an_option() -> None:
    found = the_offer(tour(opens=FOUR_DAYS_BEFORE, expires=TWO_DAYS_BEFORE))
    assert (found.opens, found.expires) == (instant(at(10, day=11)), instant(at(10, day=13)))
    assert found.expires_counted == Counted("P2D", 2, 0, False, "start", "tour")
    after_it = {"length": "PT30M", "after": "end", "of": "tour"}
    assert the_offer(tour(expires=after_it)).expires == instant(at(11, 30))


def test_an_offer_counts_from_no_purchase() -> None:
    bought = {"length": "PT24H", "after": "purchase"}
    for time in ("opens", "expires"):
        with pytest.raises(FileError) as refused:
            tour(**{time: bought})
        assert f"/facts/5/offer/{time}: only a term counts from the purchase" in str(refused.value)


def test_an_offer_goes_on_sale_before_it_expires_where_the_two_can_be_told_apart() -> None:
    with pytest.raises(FileError) as refused:
        tour(opens=TWO_DAYS_BEFORE, expires=FOUR_DAYS_BEFORE)
    assert "the OFFER goes on sale only once it has expired" in str(refused.value)
    by_the_hour = {"length": "PT2H", "before": "start", "of": "tour"}
    with pytest.raises(FileError) as refused:
        untimed_tour(opens=by_the_hour, expires={**by_the_hour, "length": "PT3H"})
    assert "the OFFER goes on sale only once it has expired" in str(refused.value)
    # Days on the clock of a moment that nobody knows yet cannot be told apart from hours.
    untimed_tour(opens=TWO_DAYS_BEFORE, expires={**TWO_DAYS_BEFORE, "length": "PT48H"})


def test_a_start_that_a_plan_chooses_leaves_the_times_unknown() -> None:
    found = the_offer(untimed_tour(opens=FOUR_DAYS_BEFORE, expires=TWO_DAYS_BEFORE))
    assert (found.opens, found.expires) == (None, None)
    assert found.expires_counted is not None and found.opens_counted is not None


# What the times change.


def test_the_places_of_an_offer_whose_expiry_nobody_knows_can_be_bought() -> None:
    file = untimed_tour(MONDAY, expires=TWO_DAYS_BEFORE)
    assert file.expired == frozenset()
    assert [each.id for each in file.offers("tour")] == ["tour-offer"]
    # It is not named among the OFFERs that state no time of expiry.
    assert with_no_expiry(file) == ()


def test_an_offer_whose_expiry_counts_from_a_known_moment_expires_then() -> None:
    assert tour(now(9, day=13), expires=TWO_DAYS_BEFORE).expired == frozenset()
    assert tour(now(10, day=13), expires=TWO_DAYS_BEFORE).expired == {"tour-offer"}


# The report.


def test_a_deadline_of_an_offer_says_how_the_file_states_its_time() -> None:
    file = tour(MONDAY, opens=FOUR_DAYS_BEFORE, expires=TWO_DAYS_BEFORE)
    assert (
        "\nDEADLINEs after that time, earliest first:\n"
        "  10:00 am on Tuesday 11 May 2027 (4 days before tour starts): tour-offer, the OFFER for"
        " tour, goes on sale. The chance to buy up to 2 places at 10.00 USD each begins.\n"
        "  10:00 am on Thursday 13 May 2027 (2 days before tour starts): tour-offer, the OFFER for"
        " tour, expires. The chance to buy up to 2 places at 10.00 USD each ends.\n"
    ) in said(file)
    opening, expiry = as_json(file)["deadlines"]
    assert (opening["kind"], opening["stated"]) == ("opening", FOUR_DAYS_BEFORE)
    assert (expiry["at"], expiry["stated"]) == (at(10, day=13), TWO_DAYS_BEFORE)


def test_a_deadline_of_an_offer_whose_time_nobody_knows_is_listed_apart() -> None:
    file = untimed_tour(MONDAY, opens=FOUR_DAYS_BEFORE, expires=TWO_DAYS_BEFORE)
    assert openings(file) == (Opening(None, "tour-offer", the_offer(file).opens_counted),)
    assert expiries(file) == (Expiry(None, "tour-offer", the_offer(file).expires_counted),)
    assert (
        "\nDEADLINEs whose time nobody knows yet, so nobody knows whether they have passed:\n"
        "  4 days before tour starts (not known yet, since no FACT fixes when tour starts):"
        " tour-offer, the OFFER for tour, goes on sale. The chance to buy up to 2 places at"
        " 10.00 USD each begins.\n"
        "  2 days before tour starts (not known yet, since no FACT fixes when tour starts):"
        " tour-offer, the OFFER for tour, expires. The chance to buy up to 2 places at 10.00 USD"
        " each ends.\n"
    ) in said(file)
    assert "No time of expiry is stated" not in said(file)
    assert [each["at"] for each in as_json(file)["deadlines"]] == [None, None]


def test_an_unknown_time_of_going_on_sale_has_passed_where_the_offer_has_expired() -> None:
    file = untimed_tour(now(9, day=14), opens=FOUR_DAYS_BEFORE, expires=at(9, day=13))
    assert file.expired == {"tour-offer"}
    assert openings(file) == ()


def test_a_file_whose_only_time_counts_from_another_moment_has_the_last_part() -> None:
    """A FILE that states no time now, no terms and no other time of an OFFER."""
    assert "\nThis FILE does not state the time now." in said(untimed_tour(expires=TWO_DAYS_BEFORE))


def test_an_offer_says_how_the_file_states_its_times() -> None:
    """The line for the OFFER among what the plan relies on."""
    assert (
        "\n  tour-offer: an OFFER has 2 places for tour that can be bought from 10:00 am on Tuesday"
        " 11 May 2027 (4 days before tour starts) until 10:00 am on Thursday 13 May 2027 (2 days"
        " before tour starts), for 10.00 USD each\n"
    ) in said(tour(MONDAY, opens=FOUR_DAYS_BEFORE, expires=TWO_DAYS_BEFORE))
