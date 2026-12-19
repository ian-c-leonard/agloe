"""An OFFER can state when it goes on sale. Its places can be bought from then.

The place has to be obtainable by first use. A report lists the time among the DEADLINEs,
and the WARNING about the purchase says from when the place can be bought.
"""

from dataclasses import replace
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Opening, Report, openings
from agloe.file import File, FileError, Offer, instant
from tests.stories import at, before_ways_left, booking, every_right, now, offer
from tests.test_cross_check import random_trip
from tests.test_offers import a_boat_tour

TUESDAY = at(9, day=11)  # when the OFFER of these stories goes on sale: 9:00 am on 11 May
THURSDAY = at(17, day=13)  # when it expires: 5:00 pm on 13 May
MONDAY = now(9, day=10)
WEDNESDAY = now(9, day=12)


def tour(*more: Any, expires: str | None = THURSDAY) -> File:
    """Alex has a ticket for the boat tour and Sam has none. Two places go on sale on Tuesday."""
    on_sale = offer("tour", 2, opens=TUESDAY, expires=expires)
    return a_boat_tour(booking("tour", "alex"), on_sale, *more)


def said(file: File) -> str:
    return report.as_text(file, answers.check(file))


def as_json(file: File) -> dict[str, Any]:
    return report.as_json(file, answers.check(file))


# The format.


def test_an_offer_states_when_it_goes_on_sale() -> None:
    (on_sale,) = [fact for fact in tour().facts if isinstance(fact, Offer)]
    assert (on_sale.opens, on_sale.expires) == (instant(TUESDAY), instant(THURSDAY))
    plain = a_boat_tour(offer("tour", 2))
    assert next(fact for fact in plain.facts if isinstance(fact, Offer)).opens is None


def test_an_offer_goes_on_sale_at_a_real_time_and_before_it_expires() -> None:
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_boat_tour(offer("tour", 2, opens=wrong))
    assert f"{wrong} is not a real date and time" in str(refused.value)
    for late in (THURSDAY, at(18, day=13)):
        with pytest.raises(FileError) as refused:
            a_boat_tour(offer("tour", 2, opens=late, expires=THURSDAY))
        assert "the OFFER goes on sale only once it has expired" in str(refused.value)


@pytest.mark.parametrize(
    "hour, minute, result", [(9, 59, "FEASIBLE"), (10, 0, "FEASIBLE"), (10, 1, "INFEASIBLE")]
)
def test_a_ticket_must_be_obtainable_by_first_use(hour: int, minute: int, result: str) -> None:
    for selling, clock in [(at(hour, minute), MONDAY), (TUESDAY, now(hour, minute))]:
        file = a_boat_tour(
            offer("tour", 2, opens=selling), every_right("tour", "tour-offer"), clock
        )
        found = answers.check(file)
        assert compiler.check(file) == found
        assert found.answer.value == result


def test_a_late_offer_cannot_displace_one_that_is_on_sale_in_time() -> None:
    late = offer("tour", 2, opens=at(9, day=16))
    assert answers.check(a_boat_tour(late)).answer.value == "UNDETERMINED"
    file = a_boat_tour(late, offer("tour", 2, id="other"))
    found = answers.check(file)
    assert compiler.check(file) == found
    assert [right.by for right in found.rights] == ["other", "other"]


def unlabelled(found: Report) -> Report:
    """The Report without what it says of the plans beside each DEADLINE."""
    return replace(found, in_no_plan=())


def test_opening_an_offer_in_time_changes_no_answer() -> None:
    """Random trips, with and without a time at which each OFFER goes on sale."""
    rng = Random(1911)
    timed = 0
    for _ in range(200):
        file = random_trip(rng, 0.15, with_wants=0.3, with_rights=0.6)
        facts: list[object] = []
        for fact in file.facts:
            if isinstance(fact, Offer) and rng.random() < 0.7:
                fact = replace(fact, opens=rng.choice([0, 10**9]))
                timed += 1
            facts.append(fact)
        on_sale = replace(file, facts=tuple(facts))  # pyright: ignore[reportArgumentType]
        # Only the DEADLINEs that it adds can differ: whether a plan has anybody in them.
        assert unlabelled(compiler.check(on_sale)) == unlabelled(compiler.check(file))
        assert unlabelled(answers.check(on_sale)) == unlabelled(answers.check(file))
    assert timed > 50


# What a report says.


def test_a_purchase_says_from_when_the_place_can_be_bought() -> None:
    words = said(tour(MONDAY))
    assert (
        "    ! sam still has to buy a right to this, from tour-offer, for 10.00 USD from money,"
        " on sale from 9:00 am on Tuesday 11 May 2027, before 5:00 pm on Thursday 13 May 2027.\n"
    ) in words
    assert (
        "  tour-offer: an OFFER has 2 places for tour that can be bought from 9:00 am on"
        " Tuesday 11 May 2027 until 5:00 pm on Thursday 13 May 2027, for 10.00 USD each\n"
    ) in words
    # With no time of expiry, it says only from when.
    open_ended = said(tour(MONDAY, expires=None))
    assert "from money, on sale from 9:00 am on Tuesday 11 May 2027.\n" in open_ended
    # Once it is on sale, the words are as for any OFFER.
    on_sale = said(tour(WEDNESDAY))
    assert "on sale from" not in on_sale and "can be bought from" not in on_sale
    assert "from money, before 5:00 pm on Thursday 13 May 2027.\n" in on_sale


def test_going_on_sale_is_a_deadline_until_the_time_now_passes_it() -> None:
    words = said(tour(MONDAY))
    assert (
        "DEADLINEs after that time, earliest first:\n"
        "  9:00 am on Tuesday 11 May 2027: tour-offer, the OFFER for tour, goes on sale. The"
        " chance to buy up to 2 places at 10.00 USD each begins.\n"
        "  5:00 pm on Thursday 13 May 2027: tour-offer, the OFFER for tour, expires. The chance"
        " to buy up to 2 places at 10.00 USD each ends.\n"
    ) in words
    # At the time it states, it is on sale already.
    assert openings(tour(now(9, day=11))) == ()
    assert [each["kind"] for each in as_json(tour(WEDNESDAY))["deadlines"]] == ["expiry"]
    # With no time now, nobody knows whether it has gone on sale: it is listed.
    assert openings(tour()) == (Opening(instant(TUESDAY), "tour-offer"),)
    assert "  9:00 am on Tuesday 11 May 2027: tour-offer, the OFFER for tour, goes on sale." in (
        said(tour())
    )


def test_a_file_whose_only_time_is_when_an_offer_goes_on_sale_has_the_last_part() -> None:
    file = tour(expires=None)
    words = before_ways_left(said(file))
    assert "This FILE does not state the time now." in words
    assert "goes on sale. The chance to buy up to 2 places at 10.00 USD each begins." in words
    # It names the OFFER that states no time of expiry, as for any report with this part.
    assert words.endswith("\nNo time of expiry is stated for tour-offer.\n")


def test_the_report_as_json_has_the_time_an_offer_goes_on_sale() -> None:
    assert as_json(tour(MONDAY))["deadlines"] == [
        {
            "at": TUESDAY,
            "kind": "opening",
            "offer": "tour-offer",
            "options": ["tour"],
            "places": 2,
            "price": {"amount": "10.00", "currency": "USD"},
        },
        {
            "at": THURSDAY,
            "kind": "expiry",
            "offer": "tour-offer",
            "options": ["tour"],
            "places": 2,
            "price": {"amount": "10.00", "currency": "USD"},
        },
    ]


def by_the_ferry(*more: Any, opens: str = at(12, 1)) -> File:
    """The lighthouse and the ferry office share a pier. Jo needs a ticket to visit."""
    from tests.stories import (
        any_time,
        cutoff,
        lasts,
        lock,
        needs_no_right,
        needs_right,
        stays,
        trip,
        window,
        within,
    )

    facts = [
        any_time("visit"),
        lasts("visit", "PT0S"),
        cutoff("visit", "PT0S"),
        needs_right("visit"),
        offer("visit", 1, opens=opens),
        within("ferry", window(earliest=at(11), latest=at(12))),
        lasts("ferry", "PT30M"),
        cutoff("ferry", "PT0S"),
        needs_no_right("ferry"),
        *more,
    ]
    return trip(
        ["jo"],
        ["pier"],
        [stays("visit", "pier"), stays("ferry", "pier")],
        facts,
        [lock("visit", "jo"), lock("ferry", "jo")],
        rights=True,
    )


def test_a_sale_after_the_last_possible_ferry_rules_out_only_one_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = by_the_ferry()
    world = reference.worst_case(file)
    who = (("jo",), ("jo",))
    with monkeypatch.context() as patch:

        def unexpected(*args: Any, **kwargs: Any) -> None:
            pytest.fail("no choice of routes could make the ticket available")

        patch.setattr(reference, "_travel", unexpected)
        assert reference.scheduled(file, world, who, ((0, 1),)) is None
    assert reference.scheduled(file, world, who, ((1, 0),)) is not None
    assert reference.scheduled(file, reference.best_case(file), who, ((0, 1),)) is not None
    assert compiler.check(file) == answers.check(file)


def test_a_ticket_in_hand_or_on_sale_by_noon_can_still_work() -> None:
    for file in (
        by_the_ferry(booking("visit", "jo")),
        by_the_ferry(offer("visit", 1, id="other")),
        by_the_ferry(opens=at(12)),
    ):
        world = reference.worst_case(file)
        assert reference.scheduled(file, world, (("jo",), ("jo",)), ((0, 1),)) is not None
        assert compiler.check(file) == answers.check(file)


def test_a_flexible_visit_waits_for_the_ticket_window() -> None:
    from tests.stories import any_time, cutoff, lasts, lock, needs_right, stays, trip

    facts = [
        any_time("visit"),
        lasts("visit", "PT1H"),
        cutoff("visit", "PT0S"),
        needs_right("visit"),
        offer("visit", 1, opens=at(12)),
    ]
    file = trip(
        ["jo"], ["park"], [stays("visit", "park")], facts, [lock("visit", "jo")], rights=True
    )
    found = answers.check(file)
    assert compiler.check(file) == found
    assert found.itinerary[0].start >= instant(at(12))


def test_a_package_can_cover_the_second_stop_only_after_a_separate_first_ticket() -> None:
    from tests.stories import cutoff, lasts, lock, needs_right, starts_at, stays, trip

    options = ["first", "second"]
    facts = [offer("first", 1, opens=at(11), also=["second"])]
    for hour, option in zip([10, 12], options, strict=True):
        facts += [
            starts_at(option, hour),
            lasts(option, "PT1H"),
            cutoff(option, "PT0S"),
            needs_right(option),
            every_right(option, "first-offer"),
        ]
    for extra, result in [([], "INFEASIBLE"), ([booking("first", "jo")], "FEASIBLE")]:
        file = trip(
            ["jo"],
            ["park"],
            [stays(option, "park") for option in options],
            [*facts, *extra],
            [lock(option, "jo") for option in options],
            rights=True,
        )
        found = answers.check(file)
        assert compiler.check(file) == found
        assert found.answer.value == result


def test_a_plan_that_still_has_to_buy_relies_on_now_even_without_an_expiry() -> None:
    file = a_boat_tour(offer("tour", 2), MONDAY)
    assert "today" in answers.check(file).relies_on
    assert compiler.check(file) == answers.check(file)


def test_a_sale_after_the_day_of_first_use_is_too_late_on_any_date() -> None:
    from tests.test_counted_offer_times import untimed_tour

    file = untimed_tour(
        every_right("tour", "tour-offer"), opens={"length": "P1D", "after": "start", "of": "tour"}
    )
    found = answers.check(file)
    assert found.answer.value == "INFEASIBLE"
    assert compiler.check(file) == found
