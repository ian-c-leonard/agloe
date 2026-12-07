"""A BET: a place has to be bought before anybody can know a FACT that can make it clash."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Bet, Cover, Report
from agloe.file import (
    Booking,
    File,
    FileError,
    KnownFrom,
    Lock,
    Money,
    Now,
    Payment,
    Want,
    instant,
)
from agloe.reference import Unknown, World, any_works, first_shown, with_this_long
from tests.stories import (
    FOUND,
    any_time,
    at,
    booking,
    budget,
    can,
    cannot,
    cap,
    complete,
    cutoff,
    ends_at,
    every,
    every_requirement,
    every_right,
    every_transfer,
    every_use,
    has_object,
    known_from,
    lasts,
    lock,
    moves,
    must,
    needs_no_right,
    needs_right,
    needs_right_for,
    now,
    offer,
    requires,
    requires_object,
    satisfies,
    starts_at,
    starts_from,
    stays,
    takes,
    trip,
    trip_ends,
    way,
    way_between,
)

SUNDAY = at(9, day=9)
MONDAY = now(9, day=10)
WEDNESDAY = at(9, day=12)
THURSDAY = at(17, day=13)  # when the OFFER of these stories expires: 5:00 pm on 13 May
FRIDAY = at(9, day=14)  # when the length of the visit can first be known
TEN = Money(Decimal("10.00"), "USD")


def a_visit(*more: Any, persons: tuple[str, ...] = ("alex", "sam")) -> File:
    """A visit at 10:00 am and lunch at 12:00 pm, at one PLACE. LOCKs put everybody in both.

    The visit needs a ticket, and Alex has one. Nobody has said how long the visit takes.
    """
    facts = [
        starts_at("visit", 10),
        cutoff("visit", "PT0S"),
        needs_right("visit"),
        booking("visit", "alex"),
        starts_at("lunch", 12),
        lasts("lunch", "PT1H"),
        cutoff("lunch", "PT0S"),
        needs_no_right("lunch"),
        *more,
    ]
    decisions = [lock("visit", *persons), lock("lunch", *persons)]
    options = [stays("visit", "tower"), stays("lunch", "tower")]
    return trip(list(persons), ["tower"], options, facts, decisions, rights=True)


def on_offer(expires: str | None = THURSDAY, places: int = 2, id: str | None = None) -> Any:
    return offer("visit", places, id=id, expires=expires)


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def said(file: File) -> list[str]:
    return report.as_text(file, checked(file)).splitlines()


# The format.


def test_a_fact_says_when_something_about_an_option_can_first_be_known() -> None:
    file = a_visit(
        known_from("visit", "duration", FRIDAY),
        known_from("lunch", "start", WEDNESDAY),
        known_from("lunch", "cutoff", THURSDAY),
    )
    assert [fact for fact in file.facts if isinstance(fact, KnownFrom)] == [
        KnownFrom("visit-duration-known", "visit", "duration", instant(FRIDAY)),
        KnownFrom("lunch-start-known", "lunch", "start", instant(WEDNESDAY)),
        KnownFrom("lunch-cutoff-known", "lunch", "cutoff", instant(THURSDAY)),
    ]
    assert file.known_from("visit", "duration") == KnownFrom(
        "visit-duration-known", "visit", "duration", instant(FRIDAY)
    )
    assert file.known_from("visit", "start") is None
    assert file.known_from("lunch", "duration") is None


def test_a_later_fact_about_such_a_time_outranks_the_earlier() -> None:
    again = {"id": "again", "option": "visit", "duration_known_from": WEDNESDAY, "at": FOUND}
    file = a_visit(known_from("visit", "duration", FRIDAY), again)
    assert [(each.fact.id, each.by) for each in file.outranked] == [
        ("visit-duration-known", "again")
    ]
    assert file.known_from("visit", "duration") == KnownFrom(
        "again", "visit", "duration", instant(WEDNESDAY)
    )
    # One for each thing that can be known, and one for each OPTION.
    a_visit(
        known_from("visit", "duration", FRIDAY),
        known_from("visit", "start", FRIDAY),
        known_from("visit", "cutoff", FRIDAY),
        known_from("lunch", "duration", FRIDAY),
    )


def test_such_a_fact_names_an_option_of_the_file_and_a_real_time() -> None:
    with pytest.raises(FileError) as refused:
        a_visit(known_from("dinner", "duration", FRIDAY))
    assert "dinner is not an OPTION in this FILE" in str(refused.value)
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_visit(known_from("visit", "duration", wrong))
    assert f"{wrong} is not a real date and time" in str(refused.value)


def test_a_fact_states_one_such_time_and_nothing_else() -> None:
    both = {
        "id": "both",
        "option": "visit",
        "duration": "PT1H",
        "duration_known_from": FRIDAY,
        "at": FOUND,
    }
    with pytest.raises(FileError) as refused:
        a_visit(both)
    assert "/facts/8: fits no known shape" in str(refused.value)


def test_a_file_can_state_the_answer_and_when_it_could_first_be_known() -> None:
    """Nothing reads the time then: no plan relies on it, and the report is as without it."""
    stated = [lasts("visit", "PT1H"), on_offer(), MONDAY]
    with_it = a_visit(*stated, known_from("visit", "duration", FRIDAY))
    found, plain = checked(with_it), checked(a_visit(*stated))
    assert found.answer is Answer.FEASIBLE
    assert found == plain
    assert "visit-duration-known" not in found.relies_on
    assert report.as_text(with_it, found) == report.as_text(a_visit(*stated), plain)


def test_no_conflict_holds_such_a_fact() -> None:
    """Lunch starts before the visit can end, whatever anybody comes to know."""
    late = known_from("lunch", "duration", FRIDAY)
    file = a_visit(lasts("visit", "PT3H"), on_offer(), MONDAY, late)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "lunch-duration-known" not in found.conflict


def test_the_fact_in_words_as_a_record() -> None:
    file = a_visit(on_offer(), MONDAY, known_from("visit", "duration", FRIDAY))
    clock = report.clock_for(file, checked(file))
    record = report._record(file, clock, "visit-duration-known")  # pyright: ignore[reportPrivateUsage]
    assert record == "how long visit takes can first be known at 9:00 am on Friday 14 May 2027"
    for what, words in (
        ("start", "when visit starts"),
        ("cutoff", "how long before visit starts people must be at tower"),
    ):
        other = a_visit(on_offer(), MONDAY, known_from("visit", what, FRIDAY))
        record = report._record(other, clock, f"visit-{what}-known")  # pyright: ignore[reportPrivateUsage]
        assert record == f"{words} can first be known at 9:00 am on Friday 14 May 2027"


# The evidence: which place is a BET.


def bets(file: File) -> list[Bet]:
    """Every BET of the report, which both checkers give alike."""
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    return [bet for enough in found.missing for needed in enough for bet in needed.bets]


def held(*places: tuple[str, str]) -> tuple[Cover, ...]:
    """Places that a plan has bought, each a PERSON and an OFFER: 10 dollars from the money.

    The OFFER "boat-offer" is for the OPTION boat, and so on. Any other OFFER is for the visit.
    """
    return tuple(
        Cover(
            offer.removesuffix("-offer") if offer.endswith("-offer") else "visit",
            person,
            offer,
            True,
            TEN,
            "money",
        )
        for person, offer in places
    )


def a_bet(**changed: Any) -> Bet:
    """Sam's place for the visit, bought on Thursday, with lunch at noon: the BET of the story."""
    usual = Bet(
        person="sam",
        option="visit",
        offer="visit-offer",
        expires=instant(THURSDAY),
        known="visit-duration-known",
        at=instant(FRIDAY),
        over=2 * 3600,
        before=instant(THURSDAY),
        record="lock-lunch",
        whose="sam",
        bought=held(("sam", "visit-offer")),
    )
    return replace(usual, **changed)


def test_a_place_bought_before_the_length_can_be_known_is_a_bet() -> None:
    """The visit works with lunch for up to two hours, and Sam has to buy on Thursday."""
    file = a_visit(on_offer(), MONDAY, known_from("visit", "duration", FRIDAY))
    found = checked(file)
    (needed,) = found.missing[0]
    assert (needed.unknown.what, needed.unknown.option, needed.at_most) == (
        "duration",
        "visit",
        7200,
    )
    assert needed.bets == (a_bet(),)
    # Alex holds a BOOKING, and a place that is bought already is no BET.
    assert [bet.person for bet in needed.bets] == ["sam"]


def test_the_very_time_of_the_expiry_is_too_late() -> None:
    at_the_expiry = known_from("visit", "duration", THURSDAY)
    assert bets(a_visit(on_offer(), MONDAY, at_the_expiry)) == [a_bet(at=instant(THURSDAY))]


def test_a_length_that_can_be_known_before_the_expiry_leaves_no_bet() -> None:
    a_second_before = "2027-05-13T16:59:59-05:00[America/Chicago]"
    assert bets(a_visit(on_offer(), MONDAY, known_from("visit", "duration", a_second_before))) == []
    assert bets(a_visit(on_offer(), MONDAY, known_from("visit", "duration", WEDNESDAY))) == []
    # A time before the time now is before every expiry that is still to come.
    assert bets(a_visit(on_offer(), MONDAY, known_from("visit", "duration", SUNDAY))) == []


def test_with_no_fact_about_when_the_place_might_be_a_bet() -> None:
    """The first time at which it is one is the time the OFFER expires."""
    assert bets(a_visit(on_offer(), MONDAY)) == [a_bet(known=None, at=instant(THURSDAY))]


def test_only_a_fact_about_this_length_counts() -> None:
    """When the start of the visit, or the length of lunch, can be known says nothing here."""
    others = [known_from("visit", "start", FRIDAY), known_from("lunch", "duration", FRIDAY)]
    others.append(known_from("visit", "cutoff", FRIDAY))
    assert bets(a_visit(on_offer(), MONDAY, *others)) == [a_bet(known=None, at=instant(THURSDAY))]


def test_an_offer_that_states_no_expiry_leaves_no_bet() -> None:
    late = known_from("visit", "duration", FRIDAY)
    assert bets(a_visit(on_offer(expires=None), MONDAY, late)) == []
    assert bets(a_visit(on_offer(expires=None), MONDAY)) == []


def test_a_person_who_can_wait_for_a_later_offer_has_no_bet() -> None:
    """A second seller is open until Friday evening, after the length can be known."""
    evening = at(17, day=14)
    second = on_offer(expires=evening, id="at-the-door")
    late = known_from("visit", "duration", FRIDAY)
    assert bets(a_visit(on_offer(), second, MONDAY, late)) == []
    # With no FACT about when, the first time at which Sam cannot wait is Friday evening.
    assert bets(a_visit(on_offer(), second, MONDAY)) == [
        a_bet(known=None, at=instant(evening), before=instant(evening))
    ]
    # A second seller who closes before the length can be known is no help.
    early = on_offer(expires=WEDNESDAY, id="early")
    assert bets(a_visit(early, on_offer(), MONDAY, late)) == [
        a_bet(offer="early", expires=instant(WEDNESDAY), bought=held(("sam", "early")))
    ]


def test_another_place_of_the_same_offer_does_not_let_a_person_wait() -> None:
    """Two places are on OFFER and Sam needs one: the other place expires with it."""
    late = known_from("visit", "duration", FRIDAY)
    assert bets(a_visit(on_offer(places=5), MONDAY, late)) == [a_bet()]


def test_each_person_who_has_to_buy_has_a_bet() -> None:
    late = known_from("visit", "duration", FRIDAY)
    file = a_visit(on_offer(places=2), MONDAY, late, persons=("alex", "sam", "jo"))
    both = held(("sam", "visit-offer"), ("jo", "visit-offer"))
    assert bets(file) == [a_bet(bought=both), a_bet(person="jo", whose="jo", bought=both)]


def test_a_file_that_states_no_time_now_has_the_bet_in_the_case_of_its_stretch() -> None:
    file = a_visit(on_offer(), known_from("visit", "duration", FRIDAY))
    found = checked(file)
    limited = [
        (needed.at_most, until, needed.bets)
        for enough, until in zip(found.missing, found.before, strict=True)
        for needed in enough
        if needed.at_most is not None
    ]
    assert limited == [(7200, instant(THURSDAY), (a_bet(),))]


def test_a_length_with_no_limit_has_no_bet() -> None:
    """A crossing to an island, and then a meal there at any time: any length would do."""
    facts = [starts_at("crossing", 10), cutoff("crossing", "PT0S"), needs_right("crossing")]
    facts += [booking("crossing", "alex"), offer("crossing", 2, expires=THURSDAY), MONDAY]
    facts += [any_time("meal"), lasts("meal", "PT1H"), cutoff("meal", "PT0S")]
    facts += [needs_no_right("meal"), known_from("crossing", "duration", FRIDAY)]
    facts += [starts_from("alex", "hotel"), starts_from("sam", "hotel")]
    file = trip(
        ["alex", "sam"],
        ["hotel", "island"],
        [moves("crossing", "hotel", "island"), stays("meal", "island")],
        facts,
        [lock("crossing", "alex", "sam"), lock("meal", "alex", "sam")],
        rights=True,
    )
    found = checked(file)
    asked = [(needed.unknown.what, needed.at_most) for enough in found.missing for needed in enough]
    assert ("duration", None) in asked
    assert bets(file) == []


# What a place clashes with.


def a_morning(*more: Any, wants: Sequence[Any] = (), decisions: Sequence[Any] = ()) -> File:
    """Sam alone: a visit at 10:00 am that needs a ticket, with its length unknown.

    The OFFER expires on Thursday and the length can first be known on Friday. Each story
    adds what the visit can clash with.
    """
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit")]
    facts += [on_offer(), MONDAY, known_from("visit", "duration", FRIDAY), *more]
    options = [stays("visit", "tower"), stays("lunch", "tower"), stays("show", "tower")]
    return trip(
        ["sam"],
        ["tower", "hotel"],
        options,
        facts,
        [lock("visit", "sam"), *decisions],
        ways=[way_between("walk", "tower", "hotel")],
        wants=wants,
        rights=True,
    )


def at_noon(option: str, hour: int = 12) -> list[Any]:
    """An OPTION of one hour at noon, or at another hour, that needs no right."""
    return [
        starts_at(option, hour),
        lasts(option, "PT1H"),
        cutoff(option, "PT0S"),
        needs_no_right(option),
    ]


def test_a_place_can_clash_with_a_must() -> None:
    """Sam wants a show, and the only one is at noon."""
    wants = [must("a-show", "sam")]
    facts = [*at_noon("show"), satisfies("show", "a-show"), every("a-show")]
    assert bets(a_morning(*facts, wants=wants)) == [a_bet(record="a-show")]


def test_a_place_can_clash_with_where_the_trip_ends() -> None:
    """Sam has to end the TRIP at the hotel by 1:00 pm, half an hour's walk from the tower."""
    wants = [ends_at("hotel", "sam")]
    facts = [takes("walk", "PT30M"), starts_from("sam", "tower")]
    file = a_morning(*facts, wants=wants, decisions=[trip_ends(13)])
    assert bets(file) == [a_bet(over=9000, record="ending")]


def test_a_buyer_who_cannot_take_part_at_all_clashes_with_nothing_else() -> None:
    """The TRIP ends at 1:00 pm: a visit of more than three hours is not over by then."""
    file = a_morning(decisions=[trip_ends(13)])
    assert bets(file) == [a_bet(over=3 * 3600, record=None, whose=None)]


def test_the_clash_that_starts_at_the_shortest_length_is_the_one_named() -> None:
    """Lunch at noon clashes from two hours, and the end of the TRIP from five."""
    file = a_morning(*at_noon("lunch"), decisions=[lock("lunch", "sam"), trip_ends(15)])
    assert bets(file) == [a_bet()]
    # A show at 11:00 am clashes sooner, though the FILE lists it later.
    sooner = a_morning(
        *at_noon("lunch"),
        *at_noon("show", 11),
        decisions=[lock("lunch", "sam"), lock("show", "sam"), trip_ends(15)],
    )
    assert bets(sooner) == [a_bet(over=3600, record="lock-show")]


def test_where_several_things_clash_from_one_length_the_first_in_the_file_is_named() -> None:
    wants = [must("a-meal", "sam")]
    meal = [*at_noon("lunch"), satisfies("lunch", "a-meal"), every("a-meal")]
    twice = {"id": "again", "lock": "lunch", "persons": ["sam"]}
    # The must and two LOCKs all ask for lunch at noon. The first LOCK in the FILE is named.
    file = a_morning(*meal, wants=wants, decisions=[twice, lock("lunch", "sam")])
    assert bets(file) == [a_bet(record="again")]
    # The must alone.
    assert bets(a_morning(*meal, wants=wants)) == [a_bet(record="a-meal")]


def test_a_place_can_clash_with_what_the_trip_asks_of_another_person() -> None:
    """Only Alex can drive Sam to the boat, and Alex has a briefing first, of unknown length."""
    file = the_driver()
    found = bets(file)
    assert found == [
        Bet(
            person="sam",
            option="boat",
            offer="boat-offer",
            expires=instant(THURSDAY),
            known="briefing-duration-known",
            at=instant(FRIDAY),
            over=3600,
            before=instant(THURSDAY),
            record="lock-briefing",
            whose="alex",
            bought=held(("sam", "boat-offer")),
        )
    ]


def test_a_later_place_clashes_with_the_lock_on_the_option_whose_length_is_unknown() -> None:
    """Sam also has a boat at 3:00 pm: a visit of more than five hours clashes with it."""
    boat = [starts_at("boat", 15), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    boat += [needs_right("boat"), offer("boat", 1, expires=THURSDAY)]
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [*at_noon("lunch"), *boat, MONDAY, known_from("visit", "duration", FRIDAY)]
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower"), stays("boat", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam"), lock("boat", "sam")],
        rights=True,
    )
    both = held(("sam", "visit-offer"), ("sam", "boat-offer"))
    assert bets(file) == [
        a_bet(bought=both),
        a_bet(option="boat", offer="boat-offer", over=5 * 3600, record="lock-visit", bought=both),
    ]


def test_an_access_cutoff_is_a_length_too() -> None:
    file = a_walk_to_lunch()
    found = checked(file)
    (needed,) = found.missing[0]
    assert (needed.unknown.what, needed.unknown.option, needed.at_most) == ("cutoff", "lunch", 1200)
    assert needed.bets == (a_bet(known="lunch-cutoff-known", over=1200),)


def test_the_length_of_a_way_has_no_bet() -> None:
    """Lunch is a walk away, and nobody has said how long the walk takes."""
    facts = [starts_at("visit", 10), lasts("visit", "PT1H"), cutoff("visit", "PT0S")]
    facts += [needs_right("visit"), booking("visit", "alex"), on_offer(), MONDAY]
    facts += [starts_at("lunch", 12), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S")]
    facts += [needs_no_right("lunch"), complete("tower", "park")]
    file = trip(
        ["alex", "sam"],
        ["tower", "park"],
        [stays("visit", "tower"), stays("lunch", "park")],
        facts,
        [lock("visit", "alex", "sam"), lock("lunch", "alex", "sam")],
        ways=[way("walk", "tower", "park")],
        rights=True,
    )
    found = checked(file)
    (needed,) = found.missing[0]
    assert (needed.unknown.what, needed.unknown.way, needed.at_most) == ("duration", "walk", 3600)
    assert needed.bets == ()


# The places that the plan has bought by the time the length can be known.


def test_what_a_place_paid_counts_against_a_cap_as_in_the_plan() -> None:
    """The cap leaves room for Sam's place and no more. The clash is still the one with lunch."""
    late = known_from("visit", "duration", FRIDAY)
    assert bets(a_capped_visit("20.00 USD", late)) == [a_bet()]
    # A cap that Sam's place does not fit under leaves no plan at all, and so no BET.
    assert checked(a_capped_visit("15.00 USD", late)).answer is not Answer.FEASIBLE
    assert bets_of(checked(a_capped_visit("15.00 USD", late))) == []


def a_capped_visit(most: str, *more: Any) -> File:
    """The visit and lunch, with what Alex paid stated and a cap on the money."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit")]
    facts += [booking("visit", "alex", paid="10.00 USD", budget="money"), on_offer(), MONDAY]
    facts += [starts_at("lunch", 12), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S")]
    facts += [needs_no_right("lunch"), every_right("visit", "visit-offer"), *more]
    return trip(
        ["alex", "sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [lock("visit", "alex", "sam"), lock("lunch", "alex", "sam"), cap("money", most)],
        rights=True,
    )


def bets_of(found: Report) -> list[Bet]:
    return [bet for enough in found.missing for needed in enough for bet in needed.bets]


def a_show_and_a_meal(*more: Any, meal: int, show: int, known: str | None = FRIDAY) -> File:
    """Sam alone: a visit at 10:00 am, a meal with a LOCK, and a show that is a must.

    The visit and the meal each need a ticket for 10 dollars, and the cap is 20 dollars.
    The show at 2:00 pm is free. Another show needs a ticket for 10 dollars, which the
    cap has no room for beside the meal. So the TRIP works while the visit is over by
    2:00 pm. ``meal`` and ``show`` are the hours of the meal and of the other show, and
    each story says when their tickets expire.
    """
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [starts_at("meal", meal), lasts("meal", "PT1H"), cutoff("meal", "PT0S")]
    facts += [needs_right("meal"), *at_noon("show", 14), satisfies("show", "a-show")]
    facts += [starts_at("other-show", show), lasts("other-show", "PT1H")]
    facts += [cutoff("other-show", "PT0S"), needs_right("other-show")]
    facts += [satisfies("other-show", "a-show"), every("a-show"), MONDAY, *more]
    if known is not None:
        facts.append(known_from("visit", "duration", known))
    options = [stays(each, "tower") for each in ("visit", "meal", "show", "other-show")]
    return trip(
        ["sam"],
        ["tower"],
        options,
        facts,
        [lock("visit", "sam"), lock("meal", "sam"), cap("money", "20.00 USD")],
        wants=[must("a-show", "sam")],
        rights=True,
    )


def test_a_place_that_can_wait_is_not_bought_by_then() -> None:
    """Dinner is at 7:00 pm, and the other show at 4:00 pm has tickets at any time.

    The tickets for dinner are on OFFER until Saturday. So on Friday the money for dinner
    is not spent, and Sam and the show alone can still take the 4:00 pm show: the visit
    clashes with the show only where it runs past 4:00 pm.
    """
    saturday = at(9, day=15)
    tickets = [offer("meal", 1, expires=saturday), offer("other-show", 1)]
    file = a_show_and_a_meal(*tickets, meal=19, show=16)
    (needed,) = checked(file).missing[0]
    assert needed.at_most == 4 * 3600
    assert needed.bets == (a_bet(over=6 * 3600, record="a-show"),)
    # Where the tickets for dinner expire on Thursday, the plan has bought one by Friday.
    # Then the cap has nothing left for the 4:00 pm show. Dinner is a BET as well.
    early = [offer("meal", 1, expires=THURSDAY), offer("other-show", 1)]
    both = held(("sam", "visit-offer"), ("sam", "meal-offer"))
    dinner = a_bet(option="meal", offer="meal-offer", over=9 * 3600, record="lock-visit")
    assert bets(a_show_and_a_meal(*early, meal=19, show=16)) == [
        a_bet(over=4 * 3600, record="a-show", bought=both),
        replace(dinner, bought=both),
    ]


def test_with_no_fact_about_when_a_later_expiry_can_be_the_first_time_of_a_bet() -> None:
    """Breakfast is at 7:00 am, and the other show is at 8:00 am, before the visit.

    Its tickets expire on Friday evening. Until then Sam can wait for the length of the
    visit and take the early show if the visit runs long. From then on that show is
    closed, and a visit of more than four hours clashes with the show at 2:00 pm.
    """
    evening = at(17, day=14)
    tickets = [offer("meal", 1), offer("other-show", 1, expires=evening)]
    clash = a_bet(over=4 * 3600, record="a-show")
    nobody_says = a_show_and_a_meal(*tickets, meal=7, show=8, known=None)
    assert bets(nobody_says) == [replace(clash, known=None, at=instant(evening))]
    # Known on Friday morning: no BET. Known on Saturday morning: a BET.
    assert bets(a_show_and_a_meal(*tickets, meal=7, show=8)) == []
    saturday = at(9, day=15)
    assert bets(a_show_and_a_meal(*tickets, meal=7, show=8, known=saturday)) == [
        replace(clash, at=instant(saturday))
    ]


def test_a_plan_that_takes_a_place_for_an_object_is_not_looked_at() -> None:
    """Sam brings a bike to the visit, and the bike needs a place of its own."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [*at_noon("lunch"), MONDAY, known_from("visit", "duration", FRIDAY)]
    facts += [has_object("sam", "bike"), requires_object("visit", "bike")]
    facts += [needs_right_for("visit", "bike"), every_use("bike"), every_transfer("bike")]
    facts.append(offer("visit", 1, id="bike-places", objects=["bike"], expires=THURSDAY))
    facts.append(needs_right_for("lunch", "bike", needed=False))
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam")],
        rights=True,
        budgets=[budget("money", "sam", objects=["bike"])],
        objects=["bike"],
        object_rights=True,
    )
    found = checked(file)
    (needed,) = found.missing[0]
    assert (needed.unknown.what, needed.at_most) == ("duration", 7200)
    assert needed.bets == ()


# The search for a clash skips work in three ways. Each is checked against a search that
# skips nothing.


def the_driver() -> File:
    """Only Alex can drive Sam to the boat, and Alex has a briefing first, of unknown length."""
    facts = [starts_at("briefing", 9), cutoff("briefing", "PT0S"), needs_no_right("briefing")]
    facts += [starts_at("ride", 10), lasts("ride", "PT30M"), cutoff("ride", "PT0S")]
    facts += [needs_no_right("ride"), requires("ride", "driving"), every_requirement("driving")]
    facts += [can("alex", "driving"), cannot("sam", "driving")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts += [needs_right("boat"), offer("boat", 1, expires=THURSDAY), MONDAY]
    facts += [starts_from("alex", "hotel"), starts_from("sam", "hotel")]
    facts.append(known_from("briefing", "duration", FRIDAY))
    options = [
        stays("briefing", "hotel"),
        moves("ride", "hotel", "harbor"),
        stays("boat", "harbor"),
    ]
    return trip(
        ["sam", "alex"],
        ["hotel", "harbor"],
        options,
        facts,
        [lock("briefing", "alex"), lock("boat", "sam")],
        rights=True,
        capabilities=["driving"],
    )


def stories() -> list[File]:
    """FILEs with one length that has a limit, and a place that expires before it is known."""
    late = known_from("visit", "duration", FRIDAY)
    meal = [*at_noon("lunch"), satisfies("lunch", "a-meal"), every("a-meal")]
    tickets = [offer("meal", 1, expires=THURSDAY), offer("other-show", 1)]
    return [
        a_visit(on_offer(), MONDAY, late),
        a_visit(on_offer(places=2), MONDAY, late, persons=("alex", "sam", "jo")),
        a_capped_visit("20.00 USD", late),
        a_morning(decisions=[trip_ends(13)]),
        a_morning(*at_noon("lunch"), decisions=[lock("lunch", "sam"), trip_ends(15)]),
        a_morning(
            *meal,
            wants=[must("a-meal", "sam")],
            decisions=[{"id": "again", "lock": "lunch", "persons": ["sam"]}, lock("lunch", "sam")],
        ),
        a_morning(
            takes("walk", "PT30M"),
            starts_from("sam", "tower"),
            wants=[ends_at("hotel", "sam")],
            decisions=[trip_ends(13)],
        ),
        the_driver(),
        a_show_and_a_meal(*tickets, meal=19, show=16),
        a_show_and_a_meal(offer("meal", 1), offer("other-show", 1), meal=7, show=8),
    ]


type Looked = tuple[File, Unknown, int, int, str, str]


def looked_at(file: File) -> list[Looked]:
    """Each place that the search for a clash looks at, as ``answers._clash`` is given it.

    The FILE is the one at the time the length can first be known, with the places bought
    that the plan could not wait with. Then come the unknown length, its limit, a length
    that no limit is longer than, and the OPTION and the PERSON of the place.
    """
    found = compiler.check(file)
    (needed,) = [needed for enough in found.missing for needed in enough if needed.at_most]
    unknown, limit = needed.unknown, needed.at_most
    assert limit is not None and unknown.option is not None
    world = with_this_long(file, unknown, limit)
    plan = compiler.shown(file, world)
    assert plan is not None
    bought = [cover for cover in answers._covers(file, world, plan) if cover.to_buy]  # pyright: ignore[reportPrivateUsage]
    known = file.known_from(unknown.option, unknown.what)
    assert known is not None and known.at is not None
    expires = {each.id: each.expires for each in file.dated_offers()}
    by_then = [
        cover
        for cover in bought
        if (ends := expires.get(cover.by)) is not None and ends <= known.at
    ]
    later = answers._once_bought(file, by_then, known.at)  # pyright: ignore[reportPrivateUsage]
    beyond = answers._beyond(file)  # pyright: ignore[reportPrivateUsage]
    return [
        (later, unknown, limit, beyond, cover.option, cover.person)
        for cover in bought
        if cover.person is not None
    ]


def holds(looked: Looked, kept: tuple[tuple[str, str], ...], seconds: int, with_it: bool) -> bool:
    """Whether these things work at a length, with the buyer in the OPTION of the place or not."""
    file, unknown, _, _, option, person = looked
    left = answers.asking(file, kept, (option, person) if with_it else None)
    return compiler.works(left, with_this_long(left, unknown, seconds))


def others(looked: Looked) -> list[tuple[str, str]]:
    """What the TRIP asks beside the place, in the FILE's order."""
    file, _, _, _, option, person = looked
    own = {each.id for each in file.decisions if isinstance(each, Lock) and each.option == option}
    return [each for each in answers.asked_of(file) if not (each[0] in own and each[1] == person)]


def test_a_longer_length_never_makes_anything_work_that_did_not() -> None:
    """Every five minutes from the limit on: once a thing fails, it fails from then on."""
    switches = 0
    for file in stories():
        for looked in looked_at(file):
            _, _, limit, beyond, _, _ = looked
            for kept in ((), *((each,) for each in others(looked))):
                for with_it in (True, False):
                    works = [
                        holds(looked, kept, seconds, with_it)
                        for seconds in range(limit, beyond + 300, 300)
                    ]
                    assert works == sorted(works, reverse=True), (kept, with_it)
                    switches += works[0] and not works[-1]
    assert switches >= 10  # the stories do have things that stop working


def test_the_clash_is_the_one_that_a_search_with_no_short_cut_finds() -> None:
    """Each thing is taken over the whole range of lengths, by itself and with the place."""

    def fails_from(looked: Looked, kept: tuple[tuple[str, str], ...], with_it: bool) -> int | None:
        _, _, limit, beyond, _, _ = looked
        if holds(looked, kept, beyond, with_it):
            return None
        assert holds(looked, kept, limit, with_it)
        under, over = limit, beyond
        while over - under > 1:
            middle = (under + over) // 2
            if holds(looked, kept, middle, with_it):
                under = middle
            else:
                over = middle
        return over

    clashes = 0
    for file in stories():
        for looked in looked_at(file):
            later, unknown, limit, beyond, option, person = looked
            found: list[tuple[int, int, tuple[str, str] | None]] = []
            at_all = fails_from(looked, (), True)
            if at_all is not None:
                found.append((at_all, 0, None))
            for place, each in enumerate(others(looked), 1):
                with_it, alone = (
                    fails_from(looked, (each,), True),
                    fails_from(looked, (each,), False),
                )
                if with_it is not None and (alone is None or alone > with_it):
                    found.append((with_it, place, each))
            slow = None if not found else (min(found)[0] - 1, min(found)[2])
            quick = answers._clash(later, unknown, limit, beyond, option, person, compiler.works)  # pyright: ignore[reportPrivateUsage]
            assert quick == slow
            clashes += slow is not None
    assert clashes >= len(stories())


# The parts that the search is made of.


def test_what_the_trip_asks_is_each_person_of_each_lock_and_of_each_must() -> None:
    wants = [must("a-show", "sam", never=["alex"]), must("a-meal", "alex", "sam")]
    file = a_visit(on_offer(), MONDAY)
    file = replace(
        file,
        wants=tuple(
            Want(want["id"], want["name"], musts, must_nots)
            for want, musts, must_nots in (
                (wants[0], ("sam",), ("alex",)),
                (wants[1], ("alex", "sam"), ()),
            )
        ),
    )
    assert answers.asked_of(file) == [
        ("lock-visit", "alex"),
        ("lock-visit", "sam"),
        ("lock-lunch", "alex"),
        ("lock-lunch", "sam"),
        ("a-show", "sam"),
        ("a-meal", "alex"),
        ("a-meal", "sam"),
    ]
    # Asking for some of it keeps those PERSONs, and every must-not.
    left = answers.asking(file, [("lock-lunch", "sam"), ("a-meal", "alex")], ("visit", "sam"))
    locks = [each for each in left.decisions if isinstance(each, Lock)]
    assert locks == [Lock("lock-lunch", "lunch", ("sam",)), Lock("(the place)", "visit", ("sam",))]
    assert [(want.id, want.musts, want.must_nots) for want in left.wants] == [
        ("a-show", (), ("alex",)),
        ("a-meal", ("alex",), ()),
    ]
    # Asking for nothing leaves no LOCK, and whatever else the FILE holds.
    nothing = answers.asking(file, [])
    assert [each for each in nothing.decisions if isinstance(each, Lock)] == []
    assert nothing.facts == file.facts and nothing.persons == file.persons
    capped = a_capped_visit("20.00 USD")
    assert [type(each).__name__ for each in answers.asking(capped, []).decisions] == ["Cap"]


def test_the_places_that_could_not_wait_are_bookings_at_the_later_time() -> None:
    """Each is paid as the plan pays it. A place that is still on OFFER then is left there."""
    saturday = at(9, day=15)
    file = a_show_and_a_meal(
        offer("meal", 1, expires=saturday), offer("other-show", 1), meal=19, show=16
    )
    later = looked_at(file)[0][0]  # the same FILE for the visit and for dinner
    now = later.now()
    assert now is not None and now.at == instant(FRIDAY)
    made = [fact for fact in later.facts if fact not in file.facts and not isinstance(fact, Now)]
    paid = (Payment(TEN, "money"),)
    assert made == [Booking("(the place of visit-offer for sam)", ("visit",), ("sam",), paid)]
    assert later.expired == {"visit-offer"}
    # The plan works then as it works now, at the limit: four hours.
    unknown = Unknown("duration", "visit")
    for check in (compiler.works, any_works):
        assert check(later, with_this_long(later, unknown, 4 * 3600))
        assert not check(later, with_this_long(later, unknown, 4 * 3600 + 1))


def test_a_world_can_keep_one_person_from_the_places_of_an_offer() -> None:
    """That is how "the PERSON cannot wait" is asked, and both searches read it alike."""
    second = on_offer(expires=at(17, day=14), id="at-the-door")
    file = a_visit(on_offer(), second, MONDAY, persons=("alex", "sam", "jo"))
    world = with_this_long(file, Unknown("duration", "visit"), 3600)
    assert ("visit-offer", "sam") in world.payable and ("at-the-door", "jo") in world.payable

    def without(*pairs: tuple[str, str]) -> World:
        return replace(world, payable=world.payable - set(pairs))

    for check, shown in ((compiler.works, compiler.shown), (any_works, first_shown)):
        # Sam and Jo each need a place, and each OFFER has two.
        assert check(file, world)
        assert check(file, without(("visit-offer", "sam")))
        both = without(("visit-offer", "sam"), ("at-the-door", "sam"))
        assert not check(file, both)
        # Jo is kept from nothing: only Sam is.
        plan = shown(file, without(("visit-offer", "sam")))
        assert plan is not None
        covers = answers._covers(file, without(("visit-offer", "sam")), plan)  # pyright: ignore[reportPrivateUsage]
        assert {(cover.person, cover.by) for cover in covers if cover.to_buy} == {
            ("sam", "at-the-door"),
            ("jo", "visit-offer"),
        }


# The words and the JSON.

LATE = known_from("visit", "duration", FRIDAY)
A_BET = (
    "visit is a BET for sam: with nothing else found out, sam has to buy a place for it before"
    " 5:00 pm on Thursday 13 May 2027 to keep that limit, and how long visit takes can first be"
    " known at 9:00 am on Friday 14 May 2027: visit-duration-known states it. This plan takes"
    " the place from visit-offer, which expires at 5:00 pm on Thursday 13 May 2027."
)
BOUGHT = (
    " This holds with nothing else found out, and with these places bought by then and no other"
    " place of an OFFER that has expired: "
)
HOLDS = f"{BOUGHT}one for sam from visit-offer for 10.00 USD from money."
STAKE = "At STAKE: unknown. The FILE states no terms for cancelling a place of visit-offer."
ONE_KIND = (
    "The report looks for one kind of BET: a place for a PERSON, from an OFFER that expires,"
    " that a longer length of time keeps the PERSON from using, at all or together with one"
    " LOCK or one must. Other BETs may exist."
)


def clash(file: File) -> str:
    """The second line of the one BET of a report, without its last sentence."""
    lines = [line.strip() for line in said(file)]
    (line,) = [line for line in lines if BOUGHT in line]
    return line[: line.index(BOUGHT)]


def test_a_bet_in_words() -> None:
    assert said(a_visit(on_offer(), MONDAY, LATE))[:8] == [
        "UNDETERMINED: the FILE does not say enough to tell.",
        "",
        "The trip works if visit takes 2 h or less.",
        f"  {A_BET}",
        f"  If visit takes longer than 2 h, sam cannot take part in both visit and lunch.{HOLDS}",
        f"  {STAKE}",
        "",
        ONE_KIND,
    ]


def test_a_place_that_might_be_a_bet_in_words() -> None:
    assert said(a_visit(on_offer(), MONDAY))[3:6] == [
        "  visit might be a BET for sam: nobody has said when anybody can first know how long"
        " visit takes. If that is at 5:00 pm on Thursday 13 May 2027, it is one: with nothing"
        " else found out, sam then has to buy a place for it before 5:00 pm on Thursday 13 May"
        " 2027 to keep that limit. If the length can be known sooner, the report finds no BET."
        " This plan takes the place from visit-offer, which expires at 5:00 pm on Thursday 13"
        " May 2027.",
        "  In that case, if visit takes longer than 2 h, sam cannot take part in both visit and"
        f" lunch.{HOLDS}",
        f"  {STAKE}",
    ]
    # A second seller is open until Friday evening: only then is it too late to wait.
    second = on_offer(expires=at(17, day=14), id="at-the-door")
    first = said(a_visit(on_offer(), second, MONDAY))[3]
    assert "If that is at 5:00 pm on Friday 14 May 2027, it is one: with nothing" in first
    assert "has to buy a place for it before 5:00 pm on Friday 14 May 2027 to keep" in first
    assert "from visit-offer, which expires at 5:00 pm on Thursday 13 May 2027." in first


def test_the_time_to_buy_before_is_not_the_time_of_the_clash() -> None:
    """The early show's tickets expire on Friday evening, and the visit's on Thursday.

    From Friday evening the visit clashes with the show. Sam has to buy the visit's place
    before Thursday evening all the same: no OFFER for the visit is open after that.
    """
    tickets = [offer("meal", 1), offer("other-show", 1, expires=at(17, day=14))]
    lines = said(a_show_and_a_meal(*tickets, meal=7, show=8, known=None))
    (first,) = [line for line in lines if " might be a BET for " in line]
    assert "If that is at 5:00 pm on Friday 14 May 2027, it is one: with nothing" in first
    assert "has to buy a place for it before 5:00 pm on Thursday 13 May 2027 to keep" in first


def test_a_bet_is_under_its_case_where_a_report_has_several() -> None:
    lines = said(a_visit(on_offer(), LATE))
    start = lines.index(
        "  2. visit takes 2 h or less, and it is before 5:00 pm on Thursday 13 May 2027"
        " (America/Chicago)."
    )
    assert lines[start + 1 : start + 6] == [
        f"     {A_BET}",
        "     If visit takes longer than 2 h, sam cannot take part in both visit and"
        f" lunch.{HOLDS}",
        f"     {STAKE}",
        "",
        ONE_KIND,
    ]


def test_each_kind_of_clash_in_words() -> None:
    show = [*at_noon("show"), satisfies("show", "a-show"), every("a-show")]
    a_must = a_morning(*show, wants=[must("a-show", "sam")])
    assert clash(a_must) == (
        "If visit takes longer than 2 h, sam cannot take part in visit and also take part in"
        " an OPTION that SATISFIES a-show."
    )
    walk = [takes("walk", "PT30M"), starts_from("sam", "tower")]
    an_ending = a_morning(*walk, wants=[ends_at("hotel", "sam")], decisions=[trip_ends(13)])
    assert clash(an_ending) == (
        "If visit takes longer than 2 h 30 min, sam cannot take part in visit and also end the"
        " TRIP at hotel."
    )
    at_all = a_morning(decisions=[trip_ends(13)])
    assert clash(at_all) == "If visit takes longer than 3 h, sam cannot take part in visit."
    assert clash(the_driver()) == (
        "If briefing takes longer than 1 h, sam cannot take part in boat if alex is to take"
        " part in briefing."
    )
    # A limit of no time at all.
    at_once = a_morning(*at_noon("lunch", 10), decisions=[lock("lunch", "sam")])
    assert said(at_once)[2] == "The trip works if visit takes no time."
    assert clash(at_once) == (
        "If visit takes any time at all, sam cannot take part in both visit and lunch."
    )


def a_walk_to_lunch(walk: str = "PT10M") -> File:
    """The visit ends at 11:30 am, lunch is a walk of ten minutes away, and nobody has said
    how early people must be there."""
    facts = [starts_at("visit", 10), lasts("visit", "PT1H30M"), cutoff("visit", "PT0S")]
    facts += [needs_right("visit"), booking("visit", "alex"), on_offer(), MONDAY]
    facts += [starts_at("lunch", 12), lasts("lunch", "PT1H"), needs_no_right("lunch")]
    facts += [takes("walk", walk), known_from("lunch", "cutoff", FRIDAY)]
    return trip(
        ["alex", "sam"],
        ["tower", "park"],
        [stays("visit", "tower"), stays("lunch", "park")],
        facts,
        [lock("visit", "alex", "sam"), lock("lunch", "alex", "sam")],
        ways=[way("walk", "tower", "park")],
        rights=True,
    )


def test_a_bet_on_an_access_cutoff_in_words() -> None:
    lines = said(a_walk_to_lunch())
    assert (
        lines[2] == "The trip works if people must be at park 20 min or less before lunch starts."
    )
    assert lines[3] == (
        "  visit is a BET for sam: with nothing else found out, sam has to buy a place for it"
        " before 5:00 pm on Thursday 13 May 2027 to keep that limit, and how long before lunch"
        " starts people must be at park can first be known at 9:00 am on Friday 14 May 2027:"
        " lunch-cutoff-known states it. This plan takes the place from visit-offer, which"
        " expires at 5:00 pm on Thursday 13 May 2027."
    )
    assert clash(a_walk_to_lunch()) == (
        "If people must be at park more than 20 min before lunch starts, sam cannot take part"
        " in both visit and lunch."
    )
    # The walk takes thirty minutes: people can be there no earlier than lunch starts.
    slow = a_walk_to_lunch(walk="PT30M")
    assert said(slow)[2] == "The trip works if nobody has to be at park before lunch starts."
    assert clash(slow) == (
        "If people must be at park before lunch starts, sam cannot take part in both visit and"
        " lunch."
    )


def test_the_one_line_about_other_bets_comes_once_and_only_with_a_bet() -> None:
    three = a_visit(on_offer(places=2), MONDAY, LATE, persons=("alex", "sam", "jo"))
    lines = said(three)
    assert lines.count(ONE_KIND) == 1
    # Each BET counts both places as bought by then, each with the PERSON it is for.
    both = (
        f"{BOUGHT}one for sam from visit-offer for 10.00 USD from money and one for jo from"
        " visit-offer for 10.00 USD from money."
    )
    assert [line.endswith(both) for line in lines[3:9]] == [False, True, False] * 2
    assert [line[:24] for line in lines if " is a BET for " in line] == [
        "  visit is a BET for sam",
        "  visit is a BET for jo:",
    ]
    for none in (
        a_visit(on_offer(), MONDAY, known_from("visit", "duration", WEDNESDAY)),
        a_visit(lasts("visit", "PT1H"), on_offer(), MONDAY, LATE),
        a_visit(lasts("visit", "PT3H"), on_offer(), MONDAY, LATE),
    ):
        assert not any("BET" in line for line in said(none))


def test_the_times_of_a_bet_are_on_the_clock_of_the_report() -> None:
    """The length can first be known in November, when the clocks have gone back."""
    winter = "2027-11-15T09:00:00-06:00[America/Chicago]"
    first = said(a_visit(on_offer(), MONDAY, known_from("visit", "duration", winter)))[3]
    assert "which expires at 5:00 pm (UTC-5) on Thursday 13 May 2027." in first
    assert "can first be known at 9:00 am (UTC-6) on Monday 15 November 2027:" in first


def test_a_bet_as_json() -> None:
    file = a_visit(on_offer(), MONDAY, LATE)
    out = report.as_json(file, checked(file))
    assert out["missing"] == [
        [
            {
                "what": "duration",
                "option": "visit",
                "at_most": "PT2H",
                "bets": [
                    {
                        "person": "sam",
                        "option": "visit",
                        "offer": "visit-offer",
                        "expires": THURSDAY,
                        "known_from": "visit-duration-known",
                        "at": FRIDAY,
                        "before": THURSDAY,
                        "longer_than": "PT2H",
                        "clashes_with": {"lock": "lock-lunch", "person": "sam"},
                        "bought_by_then": [
                            {
                                "person": "sam",
                                "offer": "visit-offer",
                                "price": {"amount": "10.00", "currency": "USD"},
                                "budget": "money",
                            }
                        ],
                        "if_a_right_is_needed": False,
                        "since": None,
                        "stake": None,
                    }
                ],
            }
        ]
    ]
    assert out["other_bets_may_exist"] is True

    def bet_of(file: File) -> Any:
        out = report.as_json(file, checked(file))
        return cast(Any, out["missing"])[0][0]["bets"][0]

    might = bet_of(a_visit(on_offer(), MONDAY))
    assert (might["known_from"], might["at"]) == (None, THURSDAY)
    show = [*at_noon("show"), satisfies("show", "a-show"), every("a-show")]
    a_must = bet_of(a_morning(*show, wants=[must("a-show", "sam")]))
    assert a_must["clashes_with"] == {"want": "a-show", "person": "sam"}
    assert bet_of(a_morning(decisions=[trip_ends(13)]))["clashes_with"] is None
    assert bet_of(the_driver())["clashes_with"] == {"lock": "lock-briefing", "person": "alex"}
    # A case with no BET has no such list, and the report does not speak of other BETs.
    early = a_visit(on_offer(), MONDAY, known_from("visit", "duration", WEDNESDAY))
    none = report.as_json(early, checked(early))
    assert "bets" not in cast(Any, none["missing"])[0][0]
    assert "other_bets_may_exist" not in none


# More of the evidence.


def test_with_no_fact_about_when_the_first_time_of_a_bet_is_the_earliest() -> None:
    """Another OFFER expires on Friday evening. The place is a BET from Thursday on."""
    evening = at(17, day=14)
    table = offer("lunch", 2, id="a-table", expires=evening)
    assert bets(a_visit(on_offer(), table, MONDAY)) == [a_bet(known=None, at=instant(THURSDAY))]


def test_a_person_can_wait_for_an_offer_that_states_no_expiry() -> None:
    at_the_door = on_offer(expires=None, id="at-the-door")
    assert bets(a_visit(on_offer(), at_the_door, MONDAY, LATE)) == []
    assert bets(a_visit(on_offer(), at_the_door, MONDAY)) == []


def test_only_the_buyer_is_kept_from_the_places_that_expire() -> None:
    """Sam and Jo need a place each. Thursday's OFFER has two, and Friday evening's has one.

    Either of them can wait for the place of Friday evening while the other buys on
    Thursday. So neither place is a BET by itself.
    """
    one_later = on_offer(expires=at(17, day=14), id="at-the-door", places=1)
    file = a_visit(on_offer(), one_later, MONDAY, LATE, persons=("alex", "sam", "jo"))
    assert bets(file) == []


def test_a_thing_that_fails_by_itself_is_no_clash() -> None:
    """Alex's visit is not over when the TRIP ends. Sam's boat has nothing to do with it."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_no_right("visit")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts += [needs_right("boat"), offer("boat", 1, expires=THURSDAY), MONDAY, LATE]
    file = trip(
        ["alex", "sam"],
        ["tower", "pier"],
        [stays("visit", "tower"), stays("boat", "pier")],
        facts,
        [lock("visit", "alex"), lock("boat", "sam"), trip_ends(14)],
        rights=True,
    )
    (needed,) = checked(file).missing[0]
    assert (needed.unknown.option, needed.at_most) == ("visit", 4 * 3600)
    assert needed.bets == ()


def test_a_clash_that_starts_later_does_not_take_the_place_of_an_earlier_one() -> None:
    """The show at 11:00 am comes first in the FILE and clashes first."""
    file = a_morning(
        *at_noon("show", 11),
        *at_noon("lunch"),
        decisions=[lock("show", "sam"), lock("lunch", "sam")],
    )
    assert bets(file) == [a_bet(over=3600, record="lock-show")]


def test_at_all_comes_before_a_thing_that_clashes_from_the_same_length() -> None:
    """A meeting at noon takes no time, and the TRIP ends at noon."""
    meeting = [starts_at("lunch", 12), lasts("lunch", "PT0S"), cutoff("lunch", "PT0S")]
    meeting.append(needs_no_right("lunch"))
    file = a_morning(*meeting, decisions=[lock("lunch", "sam"), trip_ends(12)])
    assert bets(file) == [a_bet(record=None, whose=None)]
    # With no end of the TRIP, the meeting is what the visit clashes with.
    assert bets(a_morning(*meeting, decisions=[lock("lunch", "sam")])) == [a_bet()]


def test_a_place_is_paid_from_the_budget_of_the_plan() -> None:
    """A second BUDGET has a cap that the place does not fit under, and the plan leaves it."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit")]
    facts += [booking("visit", "alex", paid="10.00 USD", budget="money"), on_offer(), MONDAY]
    facts += [*at_noon("lunch"), every_right("visit", "visit-offer"), LATE]
    file = trip(
        ["alex", "sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [
            lock("visit", "alex", "sam"),
            lock("lunch", "alex", "sam"),
            cap("spare", "5.00 USD", id="cap-spare"),
            cap("money", "20.00 USD"),
        ],
        budgets=[budget("spare", "alex", "sam"), budget("money", "alex", "sam")],
        rights=True,
    )
    assert bets(file) == [a_bet()]


def test_a_person_is_kept_only_from_the_offers_for_the_option_of_the_place() -> None:
    """Sam also has a boat at 3:00 pm. For the visit a second seller is open until Friday.

    Sam can wait with the visit, and still has to buy the boat on Thursday.
    """
    boat = [starts_at("boat", 15), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    boat += [needs_right("boat"), offer("boat", 1, expires=THURSDAY)]
    second = on_offer(expires=at(17, day=14), id="at-the-door")
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [second, *at_noon("lunch"), *boat, MONDAY, LATE]
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower"), stays("boat", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam"), lock("boat", "sam")],
        rights=True,
    )
    boat = a_bet(option="boat", offer="boat-offer", over=5 * 3600, record="lock-visit")
    assert bets(file) == [replace(boat, bought=held(("sam", "visit-offer"), ("sam", "boat-offer")))]


def test_the_plan_is_the_one_at_the_limit() -> None:
    """Sam holds a ticket for the visit. A free show is at 11:00 am, and one at 2:00 pm
    needs a ticket.

    A short visit leaves time for the free show. The limit is four hours, with the show
    at 2:00 pm, and the plan at that limit buys its ticket.
    """
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit")]
    facts += [booking("visit", "sam"), *at_noon("show", 11), satisfies("show", "a-show")]
    facts += [starts_at("late-show", 14), lasts("late-show", "PT1H"), cutoff("late-show", "PT0S")]
    facts += [needs_right("late-show"), offer("late-show", 1, expires=THURSDAY)]
    facts += [satisfies("late-show", "a-show"), every("a-show"), MONDAY, LATE]
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("show", "tower"), stays("late-show", "tower")],
        facts,
        [lock("visit", "sam")],
        wants=[must("a-show", "sam")],
        rights=True,
    )
    (needed,) = checked(file).missing[0]
    assert needed.at_most == 4 * 3600
    late_show = a_bet(option="late-show", offer="late-show-offer", over=4 * 3600)
    bought = held(("sam", "late-show-offer"))
    assert needed.bets == (replace(late_show, record="lock-visit", bought=bought),)


def test_an_object_that_a_booking_covers_does_not_stop_the_look() -> None:
    """Sam brings a bike to the visit, and a BOOKING covers the bike there."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [*at_noon("lunch"), MONDAY, LATE, has_object("sam", "bike")]
    facts += [requires_object("visit", "bike"), needs_right_for("visit", "bike")]
    facts += [every_use("bike"), every_transfer("bike")]
    facts.append(booking("visit", "bike", id="bike-ticket"))
    facts.append(needs_right_for("lunch", "bike", needed=False))
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam")],
        rights=True,
        objects=["bike"],
        object_rights=True,
    )
    assert bets(file) == [a_bet()]


# After the second review of the code.


def a_discount(*more: Any) -> File:
    """Sam alone, with 30 dollars: a visit and a lunch that each cost 20 dollars at the door.

    Lunch costs 10 dollars until Wednesday morning, and the visit costs 10 dollars until
    Thursday evening. So Sam needs one of the two discounts. Before Wednesday Sam can take
    the one for lunch and wait with the visit. From Wednesday on only the visit's is left.
    """
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit")]
    facts += [on_offer(places=1), offer("visit", 1, id="visit-at-the-door", price="20.00 USD")]
    facts += [starts_at("lunch", 12), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S")]
    facts += [needs_right("lunch"), offer("lunch", 1, id="lunch-early", expires=WEDNESDAY)]
    facts += [offer("lunch", 1, id="lunch-at-the-door", price="20.00 USD"), LATE, *more]
    return trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam"), cap("money", "30.00 USD")],
        rights=True,
    )


def test_a_bet_holds_from_the_start_of_its_stretch_in_a_file_with_no_time_now() -> None:
    found = checked(a_discount())
    cases = [
        (until, [bet for needed in enough for bet in needed.bets])
        for enough, until in zip(found.missing, found.before, strict=True)
        if any(needed.at_most == 7200 for needed in enough)
    ]
    # Lunch at the door is on OFFER at any time, so the plan has not bought it by Friday.
    assert cases == [
        (instant(THURSDAY), [a_bet(since=instant(WEDNESDAY))]),
        (instant(WEDNESDAY), []),
    ]
    lines = said(a_discount())
    (first,) = [line for line in lines if " is a BET for " in line]
    assert first.endswith(
        "which expires at 5:00 pm on Thursday 13 May 2027. This holds if it is 9:00 am on"
        " Wednesday 12 May 2027 or later."
    )
    as_json = report.as_json(a_discount(), found)
    in_json = [
        bet["since"]
        for enough in cast(Any, as_json["missing"])
        for needed in enough
        for bet in needed.get("bets", [])
    ]
    assert in_json == [WEDNESDAY]
    # With the time now stated, the BET is about that time and gives no other.
    on_wednesday = a_discount(now(12, day=12))
    assert [bet.since for bet in bets(on_wednesday)] == [None]
    assert not any("This holds if it is" in line for line in said(on_wednesday))
    assert bets(a_discount(MONDAY)) == []


def test_the_same_bet_in_the_stretch_just_before_holds_from_the_start_of_that_stretch() -> None:
    """A table for lunch is on OFFER until Wednesday, and nobody needs it."""
    table = offer("lunch", 2, id="a-table", expires=WEDNESDAY)
    found = checked(a_visit(on_offer(), table, LATE))
    limited = [
        (until, needed.bets)
        for enough, until in zip(found.missing, found.before, strict=True)
        for needed in enough
        if needed.at_most is not None
    ]
    # One case, before Thursday. Its BET holds before Wednesday too: at any time.
    assert limited == [(instant(THURSDAY), (a_bet(),))]


def test_a_place_that_is_bought_only_if_the_option_needs_a_right_says_so() -> None:
    """Nobody has said whether the visit needs a right."""

    def open_to_all(file: File) -> File:
        return replace(file, facts=tuple(f for f in file.facts if f.id != "visit-needs-right"))

    known = open_to_all(a_visit(on_offer(), MONDAY, LATE))
    assert bets(known) == [a_bet()]
    assert said(known)[3].startswith(
        "  visit is a BET for sam if it needs a right: with nothing else found out, sam then"
        " has to buy a place for it before 5:00 pm on Thursday 13 May 2027 to keep that limit,"
        " and how long visit takes"
    )
    might = open_to_all(a_visit(on_offer(), MONDAY))
    assert (
        "If that is at 5:00 pm on Thursday 13 May 2027, it is one if it needs a right: with"
        " nothing else found out, sam then has to buy a place for it before"
    ) in said(might)[3]
    as_json = cast(Any, report.as_json(known, checked(known))["missing"])[0][0]["bets"][0]
    assert as_json["if_a_right_is_needed"] is True


def test_the_places_bought_by_then_are_named_in_words_and_as_json() -> None:
    """Sam also has a boat at 3:00 pm, with a ticket that expires on Thursday too."""
    boat = [starts_at("boat", 15), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    boat += [needs_right("boat"), offer("boat", 1, expires=THURSDAY)]
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S"), needs_right("visit"), on_offer()]
    facts += [*at_noon("lunch"), *boat, MONDAY, LATE]
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower"), stays("boat", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam"), lock("boat", "sam")],
        rights=True,
    )
    lines = said(file)
    both = (
        "one for sam from visit-offer for 10.00 USD from money and one for sam from boat-offer"
        " for 10.00 USD from money."
    )
    assert [line.endswith(f"{BOUGHT}{both}") for line in lines[3:9]] == [
        False,
        True,
        False,
        False,
        True,
        False,
    ]
    as_json = cast(Any, report.as_json(file, checked(file))["missing"])[0][0]["bets"]
    assert [[place["offer"] for place in bet["bought_by_then"]] for bet in as_json] == [
        ["visit-offer", "boat-offer"]
    ] * 2


def test_an_offer_can_expire_at_the_very_start_of_1970() -> None:
    """The time that a computer counts from is a time like any other."""

    def utc(day: str, hour: int = 0) -> str:
        return f"{day}T{hour:02d}:00:00+00:00[UTC]"

    facts: list[Any] = [
        {"id": "visit-time", "option": "visit", "starts_at": utc("1970-01-03", 10), "at": FOUND},
        cutoff("visit", "PT0S"),
        needs_right("visit"),
        offer("visit", 1, expires=utc("1970-01-01")),
        {"id": "lunch-time", "option": "lunch", "starts_at": utc("1970-01-03", 12), "at": FOUND},
        lasts("lunch", "PT1H"),
        cutoff("lunch", "PT0S"),
        needs_no_right("lunch"),
        {"id": "today", "now": utc("1969-12-29", 9), "at": FOUND},
    ]
    file = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        facts,
        [lock("visit", "sam"), lock("lunch", "sam")],
        rights=True,
    )
    assert bets(file) == [a_bet(expires=0, known=None, at=0, before=0)]


def test_the_start_of_a_stretch_is_the_expiry_just_before_it() -> None:
    """Another place for lunch, at a price that Sam cannot pay, is on OFFER until Tuesday."""
    tuesday = at(9, day=11)
    dear = offer("lunch", 1, id="lunch-with-a-view", price="50.00 USD", expires=tuesday)
    found = checked(a_discount(dear))
    since = [bet.since for enough in found.missing for needed in enough for bet in needed.bets]
    assert since == [instant(WEDNESDAY)]


def test_a_stretch_that_starts_at_the_first_time_a_file_can_state_starts_at_no_time() -> None:
    """A table was on OFFER until the first time a FILE can state: it has expired at any time."""
    first = "0001-01-01T00:00:00+00:00[UTC]"
    table = offer("lunch", 2, id="a-table", expires=first)
    found = checked(a_visit(on_offer(), table, LATE))
    assert [bet.since for enough in found.missing for needed in enough for bet in needed.bets] == [
        None
    ]
