"""WANTs to spend less: what a plan spends, what that delivers, and how plans are ranked by it."""

from collections.abc import Sequence
from fractions import Fraction
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer_report
from agloe.file import File, FileError, Spends, load
from agloe.optimizer import (
    TooLarge,
    by_spending,
    delivered,
    keeping,
    plans_that_work,
    rank,
    ranked_plans,
    spending,
)
from agloe.reference import spent, worst_case
from tests.stories import (
    Document,
    booking,
    budget,
    every,
    every_right,
    lasts,
    lock,
    must,
    needs_right,
    offer,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_document,
)
from tests.test_liked_shares import shares
from tests.test_rooms_for_the_weekend import rooms, weekend

DOLLAR = 10_000  # ten-thousandths in a dollar


def spends_less(
    id: str,
    fine: str,
    too_much: str,
    *likes: str,
    on: str | None = None,
    currency: str = "USD",
) -> Document:
    """A WANT to spend less: what is fine to spend and what is too much, liked by these."""
    asked: Document = {"currency": currency, "fine": fine, "too_much": too_much}
    if on is not None:
        asked["on"] = on
    holders = [{"person": person, "degree": "like"} for person in likes]
    return {"id": id, "name": id, "itinerary": {"spends": asked}, "holders": holders}


def a_tour(*facts: Document, wants: Sequence[Document], persons: Sequence[str] = ("sam",)) -> File:
    """A tour at 10:00 am for an hour, that needs a right, with these FACTs and WANTs."""
    stated = [starts_at("tour", 10), lasts("tour", "PT1H"), needs_right("tour"), *facts]
    return trip(
        list(persons), ["dock"], [stays("tour", "dock")], stated, [], wants=wants, rights=True
    )


def refused(document: Document) -> str:
    with pytest.raises(FileError) as problem:
        load(document)
    return str(problem.value)


# ------------------------------------- What a FILE holds --------------------------------------


def test_a_want_to_spend_less_names_a_currency_and_what_is_fine_and_what_is_too_much() -> None:
    file = a_tour(wants=[must("tour-it", "sam"), spends_less("cheap", "20.00", "35.50", "sam")])
    assert file.wants[1].spends == Spends("USD", None, 200_000, 355_000, None, 2)
    assert [want.id for want in file.spending] == ["cheap"]
    assert not file.wants[1].delivered

    def document(*wants: Document) -> Document:
        stated = [starts_at("tour", 10), lasts("tour", "PT1H")]
        return trip_document(["sam"], ["dock"], [stays("tour", "dock")], stated, [], wants=wants)

    same = spends_less("cheap", "20.00", "20.00", "sam")
    assert refused(document(same)) == (
        "/wants/0: what is fine to spend is not less than what is too much"
    )
    assert refused(document(spends_less("cheap", "1", "2", "sam", on="nothing"))) == (
        "/wants/0: nothing is not a WANT in this FILE"
    )
    # It can name a WANT that an OPTION delivers, and no other.
    whole = spends_less("whole", "1", "2", "sam")
    assert refused(document(whole, spends_less("cheap", "1", "2", "sam", on="whole"))) == (
        "/wants/1: no OPTION delivers whole"
    )
    # Nobody wants to spend more: it is a like, or a PERSON does not mind.
    as_a_must = spends_less("cheap", "1", "2")
    as_a_must["holders"] = [{"person": "sam", "degree": 10}]
    assert refused(document(as_a_must)) == (
        "/wants/0/holders/0/degree: 10 is not one of ['like', 0]"
    )


# ---------------------------------- What a plan delivers ----------------------------------


def test_a_plan_delivers_the_share_of_the_way_from_too_much_down_to_fine() -> None:
    asked = Spends("USD", None, 280 * DOLLAR, 400 * DOLLAR)
    assert [by_spending(asked, amount * DOLLAR) for amount in (0, 260, 280)] == [10, 10, 10]
    assert by_spending(asked, 340 * DOLLAR) == 5
    assert by_spending(asked, 320 * DOLLAR) == Fraction(20, 3)
    assert [by_spending(asked, amount * DOLLAR) for amount in (400, 450)] == [0, 0]
    # Nobody knows what it spends: it delivers nothing.
    assert by_spending(asked, None) == 0


# ------------------------------------ What a plan spends ------------------------------------


CHEAP_WEEKEND = spends_less("cheap", "100.00", "200.00", "alex")


def test_a_place_that_several_share_is_bought_once() -> None:
    # Alex and Jo share a room for two on Saturday, for 150 dollars, or take two rooms for one
    # at 60 dollars each.
    file = weekend(
        rooms("double", "saturday", places=1, holds=2, price="150.00 USD"),
        rooms("single", "saturday", places=2, holds=1, price="60.00 USD"),
        stays={"saturday": ("alex", "jo")},
        wants=(CHEAP_WEEKEND,),
    )
    together = (("alex", "jo"),)
    assert ranked_plans(file) == [(together, (), (120 * DOLLAR,))]
    # Alex would rather share with Jo: that keeps a like, and spends 30 dollars more. Neither
    # plan holds anything needless.
    liked = (shares("with-jo", "jo", likes=("alex",)), CHEAP_WEEKEND)
    sharing = weekend(
        rooms("double", "saturday", places=1, holds=2, price="150.00 USD"),
        rooms("single", "saturday", places=2, holds=1, price="60.00 USD"),
        stays={"saturday": ("alex", "jo")},
        wants=liked,
    )
    assert ranked_plans(sharing) == [
        (together, (("with-jo", "alex"),), (150 * DOLLAR,)),
        (together, (), (120 * DOLLAR,)),
    ]
    assert compiler.rank(sharing, 2) == rank(sharing, 2)


def test_every_booking_counts_and_a_price_in_another_currency_does_not() -> None:
    # Sam has paid 12 dollars for a tour, and can buy a ride for 8 euros or 10 dollars.
    paid = booking("tour", "sam", paid="12.00 USD", budget="money")
    rides = [offer("tour", 1, id="ride-in-euros", price="8.00 EUR"), offer("tour", 1, id="ride")]
    wants = [must("tour-it", "sam"), spends_less("cheap", "10.00", "30.00", "sam")]
    file = a_tour(paid, *rides, satisfies("tour", "tour-it"), wants=wants)
    (plan,) = plans_that_work(file)
    # The BOOKING gives Sam the right: only it counts.
    assert plan[2] == (12 * DOLLAR,)
    # A BOOKING that states no payment: nobody knows what is spent.
    unknown = a_tour(booking("tour", "sam"), satisfies("tour", "tour-it"), wants=wants)
    assert plans_that_work(unknown)[0][2] == (None,)
    assert compiler.rank(unknown) == rank(unknown)


def test_a_want_that_names_another_counts_only_what_is_bought_for_it() -> None:
    # The tour gets Sam home. A lunch at 5 dollars is something else.
    stated = [
        starts_at("lunch", 12),
        lasts("lunch", "PT1H"),
        needs_right("lunch"),
        offer("lunch", 1, price="5.00 USD"),
        offer("tour", 1, price="25.00 USD"),
        satisfies("tour", "home"),
        every("home"),
        satisfies("lunch", "eat"),
    ]
    wants = [
        must("home", "sam"),
        must("eat", "sam"),
        spends_less("cheap-home", "20.00", "30.00", "sam", on="home"),
        spends_less("cheap", "20.00", "40.00", "sam"),
    ]
    options = [stays("tour", "dock"), stays("lunch", "dock")]
    timed = [starts_at("tour", 10), lasts("tour", "PT1H"), needs_right("tour")]
    file = trip(["sam"], ["dock"], options, [*timed, *stated], [], wants=wants, rights=True)
    (plan,) = plans_that_work(file)
    assert plan[2] == (25 * DOLLAR, 30 * DOLLAR)
    # 5 of 10 for a cheap way home, and 5 of 10 for a cheap TRIP.
    gives = delivered(file, *plan)["sam"]
    assert (gives["cheap-home"], gives["cheap"]) == (5, 5)
    found = rank(file)
    assert found is not None
    assert compiler.rank(file) == found
    words = optimizer_report.as_text(file, found)
    assert (
        "What this plan spends, for each WANT to spend less:\n"
        "  cheap-home: 25.00 USD\n"
        "  cheap: 30.00 USD\n"
    ) in words


def test_the_plan_shown_relies_on_what_settles_what_it_spends() -> None:
    """The COMPILER's report on the plan shown first relies on what settles what the plan
    spends, as on what settles a cap. That is each BOOKING in the scope of a WANT to spend
    less, and what keeps out of a scope a BOOKING, or a place that the plan buys, that costs
    something there."""
    # Sam takes the tour home and has lunch. Sam has also paid for the museum, which has
    # nothing to do with getting home, and does not go.
    stated = [
        starts_at("tour", 10),
        lasts("tour", "PT1H"),
        needs_right("tour"),
        offer("tour", 1, price="25.00 USD"),
        satisfies("tour", "home"),
        every("home"),
        starts_at("lunch", 12),
        lasts("lunch", "PT1H"),
        needs_right("lunch"),
        offer("lunch", 1, price="5.00 USD"),
        satisfies("lunch", "eat"),
        starts_at("museum", 14),
        lasts("museum", "PT1H"),
        needs_right("museum"),
        booking("museum", "sam", paid="15.00 USD"),
        satisfies("museum", "home", 0),
    ]
    wants = [
        must("home", "sam"),
        must("eat", "sam"),
        spends_less("cheap-home", "20.00", "30.00", "sam", on="home"),
        spends_less("cheap", "20.00", "60.00", "sam"),
    ]
    options = [stays("tour", "dock"), stays("lunch", "dock"), stays("museum", "dock")]
    file = trip(["sam"], ["dock"], options, stated, [], wants=wants, rights=True)
    found = rank(file)
    assert found is not None
    assert compiler.rank(file) == found
    assert found.spent == (25 * DOLLAR, 45 * DOLLAR)
    assert [step.option for step in found.report.itinerary] == ["tour", "lunch"]
    relies_on = found.report.relies_on
    # What the museum paid counts for a cheap TRIP. Only the FACT about the museum keeps it
    # out of a cheap way home, and only the COMPLETE set keeps lunch out.
    assert {"museum-booking", "museum-gives-home", "every-home"} <= set(relies_on)
    # The TRIP itself asks nothing about what is spent, and its report relies on none of them.
    assert not {"museum-booking", "museum-gives-home", "every-home"} & set(
        answers.check(file).relies_on
    )


def dollars_or_euros(*decisions: Document) -> File:
    """Sam can pay for the tour in dollars or in euros, and would rather spend little of each:
    10.00 is fine and 50.00 too much, in either."""
    fares = [
        offer("tour", 1, id="in-dollars", price="30.00 USD"),
        offer("tour", 1, id="in-euros", price="25.00 EUR"),
        satisfies("tour", "tour-it"),
    ]
    wants = [
        must("tour-it", "sam"),
        spends_less("few-dollars", "10.00", "50.00", "sam"),
        spends_less("few-euros", "10.00", "50.00", "sam", currency="EUR"),
    ]
    pots = [budget("money", "sam"), budget("euros", "sam", holds=["EUR"])]
    stated = [starts_at("tour", 10), lasts("tour", "PT1H"), needs_right("tour"), *fares]
    options = [stays("tour", "dock")]
    return trip(
        ["sam"], ["dock"], options, stated, list(decisions), wants=wants, rights=True, budgets=pots
    )


def test_a_plan_can_spend_less_in_one_scope_and_more_in_another() -> None:
    file = dollars_or_euros()
    # Neither plan spends no more than the other in each scope.
    tour = (("sam",),)
    assert ranked_plans(file) == [(tour, (), (0, 25 * DOLLAR)), (tour, (), (30 * DOLLAR, 0))]
    found = rank(file, 2)
    assert compiler.rank(file, 2) == found
    assert found is not None
    # Unranked, both WANTs weigh as much: 25 euros deliver 50/8 of 10, and 30 dollars 5.
    assert found.spent == (0, 25 * DOLLAR)


def test_a_person_can_choose_between_two_plans_that_differ_only_in_what_they_spend() -> None:
    # Sam would rather spend few euros than few dollars, and has not said by how much.
    ranking = ranks("sam", "tour-it", "few-euros", "few-dollars")
    file = dollars_or_euros(ranking)
    found = rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    # Both plans have Sam on the tour. Paying in dollars comes first under the middle weights,
    # and paying in euros is better where few euros weigh much more than few dollars.
    assert found.spent == (30 * DOLLAR, 0)
    assert found.rival is not None
    assert (found.rival.who, found.rival.spent) == (found.who, (0, 25 * DOLLAR))
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    (question,) = first["rival"]["questions"]
    dollars = [{"want": "few-dollars", "degree": 5}, {"want": "few-euros", "degree": 10}]
    euros = [{"want": "few-dollars", "degree": 10}, {"want": "few-euros", "degree": "25/4"}]
    assert question == {
        "person": "sam",
        "shown": {"options": ["tour"], "delivers": dollars},
        "rival": {"options": ["tour"], "delivers": euros},
    }
    # Sam would rather pay in euros. The answer goes into the FILE as a choice between two
    # plans with the same OPTIONs, and the plan that pays in euros is now first for sure.
    answer = {
        "id": "sam-chose",
        "person": "sam",
        "chose": question["rival"],
        "over": question["shown"],
    }
    answered = dollars_or_euros(ranking, answer)
    (choice,) = answered.choices
    assert choice.chose.degree("few-euros") == Fraction(25, 4)
    assert choice.over.degree("few-euros") == 10
    settled = rank(answered, 2)
    assert settled is not None
    assert compiler.rank(answered, 2) == settled
    assert (settled.sure, settled.spent, settled.rival) == (True, (0, 25 * DOLLAR), None)


# -------------------------------- Both OPTIMIZERs agree --------------------------------------

PRICES = ["20.00 USD", "30.00 USD", "45.00 USD", "12.50 USD", "10.00 EUR", None]
ENDS = [("20.00", "60.00"), ("30.00", "100.00"), ("50.00", "80.00"), ("0", "45.00")]


def a_trip_with_prices(rng: Random) -> File:
    """Two or three OPTIONs at the dock, some at once, that need rights from OFFERs at
    several prices, with a WANT or two to spend less and some other WANTs.

    A place can hold two PERSONs, and an OFFER can sell places for two OPTIONs. A BOOKING
    can cover a PERSON already, with what it paid or with nothing stated.
    """
    persons = rng.choice([["alex"], ["alex", "sam"], ["alex", "sam"], ["alex", "sam", "jo"]])
    count = rng.choice([2, 3])
    ids = [f"option-{number}" for number in range(count)]
    facts: list[Document] = []
    decisions: list[Document] = []
    # Each OFFER, with the OPTIONs it sells places for.
    sold: list[tuple[str, list[str]]] = []
    for id in ids:
        facts += [starts_at(id, 9 + rng.randrange(3)), lasts(id, rng.choice(["PT30M", "PT90M"]))]
        if rng.random() < 0.85:
            facts.append(needs_right(id))
        for count_of in range(rng.randrange(1, 4)):
            name = f"{id}-offer-{count_of}"
            also = [other for other in ids if other != id][:1] if rng.random() < 0.15 else []
            facts.append(
                offer(
                    id,
                    rng.choice([1, 2, 3]),
                    id=name,
                    price=rng.choice(PRICES),
                    holds=rng.choice([1, 1, 2]),
                    also=also,
                )
            )
            sold.append((name, [id, *also]))
        if rng.random() < 0.2:
            paid = rng.choice([None, "15.00 USD", "40.00 USD"])
            covered = rng.sample(persons, 1)
            facts.append(booking(id, *covered, id=f"{id}-booked", paid=paid, budget="money"))
        if rng.random() < 0.3:
            decisions.append(lock(id, *rng.sample(persons, 1)))
    for id in ids:
        if rng.random() < 0.5:
            facts.append(every_right(id, *(name for name, some in sold if id in some)))
    wants: list[Document] = []
    fun = ["fun-one", "fun-two"][: rng.choice([1, 2])]
    for want in fun:
        musts = [person for person in persons if rng.random() < 0.25]
        likes = [person for person in persons if person not in musts and rng.random() < 0.7]
        if not musts and not likes:
            likes = persons[:1]
        wants.append(must(want, *musts, likes=likes))
        for id in ids:
            degree = rng.choice([None, 0, 4, 7, 10])
            if degree is not None:
                facts.append(satisfies(id, want, degree))
        if rng.random() < 0.5:
            facts.append(every(want))
    for number in range(rng.choice([1, 1, 2])):
        fine, too_much = rng.choice(ENDS)
        likes = [person for person in persons if rng.random() < 0.8] or persons[:1]
        on = rng.choice([None, *fun])
        currency = rng.choice(["USD", "USD", "EUR"])
        wants.append(
            spends_less(f"cheap-{number}", fine, too_much, *likes, on=on, currency=currency)
        )
    if len(persons) > 1 and rng.random() < 0.3:
        first, second = rng.sample(persons, 2)
        wants.append(shares("together", second, likes=(first,)))
    for person in persons:
        held = [
            want["id"]
            for want in wants
            if any(holder["person"] == person for holder in want["holders"])
        ]
        rng.shuffle(held)
        if held and rng.random() < 0.8:
            decisions.append(ranks(person, *held))
    pots = [budget("money", *persons), budget("euros", *persons, holds=["EUR"])]
    options = [stays(id, "dock") for id in ids]
    return trip(
        persons, ["dock"], options, facts, decisions, wants=wants, rights=True, budgets=pots
    )


def test_both_optimizers_rank_plans_by_what_they_spend_alike() -> None:
    """On random small TRIPs with WANTs to spend less, the solver ranks as the reference does.

    What the plan shown first spends is what its ITINERARY spends, with that as the most.
    """
    rng = Random(20261205)
    ranked = differ = 0
    for _ in range(120):
        file = a_trip_with_prices(rng)
        try:
            found = rank(file, 3)
        except TooLarge:
            continue
        assert compiler.rank(file, 3) == found
        if found is None:
            continue
        ranked += 1
        plans = [(found.who, found.keeps, found.spent), *(each.plan for each in found.next)]
        differ += len({(who, keeps) for who, keeps, _ in plans}) < len(plans)
        limited = spending(keeping(file, found.keeps), found.spent)
        itinerary = found.report.itinerary
        assert spent(limited, worst_case(limited), itinerary) == found.spent
    assert ranked > 50
    assert differ > 0


def test_both_checkers_keep_to_the_most_a_plan_spends_alike() -> None:
    """On random small TRIPs with a most for each WANT to spend less, both checkers give the
    same report."""
    rng = Random(5150)
    seen: set[answers.Answer] = set()
    for _ in range(150):
        file = a_trip_with_prices(rng)
        mosts = tuple(
            rng.choice([None, 0, 20 * DOLLAR, 45 * DOLLAR, 60 * DOLLAR, 90 * DOLLAR])
            for _ in file.spending
        )
        limited = spending(file, mosts)
        found = answers.check(limited)
        assert compiler.check(limited) == found
        seen.add(found.answer)
    assert seen == set(answers.Answer)
