"""WANTs to spend less: what a plan spends, what that delivers, and how plans are ranked by it."""

import json
import pickle
from collections.abc import Sequence
from fractions import Fraction
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer_report
from agloe.file import File, FileError, Spends, asking, load
from agloe.optimizer import (
    TooLarge,
    UnknownPrice,
    by_spending,
    delivered,
    keeping,
    plans_that_work,
    rank,
    ranked_plans,
    spending,
)
from agloe.reference import Besides, spent, worst_case
from tests.stories import (
    OUTSIDE,
    Document,
    at_most,
    booking,
    budget,
    every,
    every_right,
    holding,
    lasts,
    lock,
    must,
    needs_no_right,
    needs_right,
    offer,
    ranks,
    rate,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_document,
    wanted,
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
    asked: Document = {"money": {"currency": currency, "fine": fine, "too_much": too_much}}
    if on is not None:
        asked["of"] = on
    holders = [holding(person, "like") for person in likes]
    return wanted({"id": id, "name": id, "itinerary": {"less": asked}, "holders": holders})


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
    as_a_must["holders"] = [holding("sam", 10)]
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
    assert ranked_plans(file) == [(together, (), (120 * DOLLAR,), (), ())]
    # Alex would rather share with Jo: that keeps a like, and spends 30 dollars more. Neither
    # plan holds anything needless. Plan order puts the one that spends less first.
    liked = (shares("with-jo", "jo", likes=("alex",)), CHEAP_WEEKEND)
    sharing = weekend(
        rooms("double", "saturday", places=1, holds=2, price="150.00 USD"),
        rooms("single", "saturday", places=2, holds=1, price="60.00 USD"),
        stays={"saturday": ("alex", "jo")},
        wants=liked,
    )
    assert ranked_plans(sharing) == [
        (together, (), (120 * DOLLAR,), (), ()),
        (together, (("with-jo", "alex"),), (150 * DOLLAR,), (), ()),
    ]
    assert compiler.rank(sharing, 2) == rank(sharing, 2)


def test_every_booking_counts() -> None:
    # Sam has paid 12 dollars for a tour, and can buy a ride for 8 euros or 10 dollars.
    paid = booking("tour", "sam", paid="12.00 USD", budget="money")
    rides = [offer("tour", 1, id="ride-in-euros", price="8.00 EUR"), offer("tour", 1, id="ride")]
    wants = [must("tour-it", "sam"), spends_less("cheap", "10.00", "30.00", "sam")]
    file = a_tour(paid, *rides, satisfies("tour", "tour-it"), wants=wants)
    (plan,) = plans_that_work(file)
    # The BOOKING gives Sam the right: only it counts.
    assert plan[2] == (12 * DOLLAR,)
    # A BOOKING that states no payment: nobody knows what it paid, and the plan spends
    # nothing besides it. Nobody knows what it spends in all, so it delivers nothing.
    unknown = a_tour(booking("tour", "sam"), satisfies("tour", "tour-it"), wants=wants)
    (plan,) = plans_that_work(unknown)
    assert plan[2] == (Besides(0, ("tour-booking",)),)
    assert delivered(unknown, *plan)["sam"]["cheap"] == 0
    assert compiler.rank(unknown) == rank(unknown)
    # A payment from none of the FILE's BUDGETs counts for nothing, as it counts toward no
    # cap, whether it states its amount or not: the plan spends nothing, and delivers all of
    # the WANT.
    own = booking("tour", "sam", paid="12.00 USD", budget=OUTSIDE)
    paid_own = a_tour(own, *rides, satisfies("tour", "tour-it"), wants=wants)
    assert plans_that_work(paid_own)[0][2] == (0,)
    hidden = booking("tour", "sam", budget=OUTSIDE)
    hidden_own = a_tour(hidden, satisfies("tour", "tour-it"), wants=wants)
    (plan,) = plans_that_work(hidden_own)
    assert plan[2] == (0,)
    assert delivered(hidden_own, *plan)["sam"]["cheap"] == 10
    assert compiler.rank(hidden_own) == rank(hidden_own)
    # Where one part of a BOOKING came from none of the FILE's BUDGETs and the other from a
    # BUDGET, only the second counts.
    split = booking("tour", "sam", payments=[("5.00 USD", OUTSIDE), ("7.00 USD", None)])
    paid_split = a_tour(split, *rides, satisfies("tour", "tour-it"), wants=wants)
    assert plans_that_work(paid_split)[0][2] == (7 * DOLLAR,)
    assert compiler.rank(paid_split) == rank(paid_split)


def a_seat_and_a_museum(*facts: Document, wants: Sequence[Document]) -> File:
    """Sam has to take a tour, with a seat from the operator at 30 dollars, listed first, or
    from a reseller at 20. Sam booked a museum earlier."""
    options = [stays("tour", "dock"), stays("museum", "dock")]
    stated = [
        *(starts_at(option, hour) for option, hour in (("tour", 10), ("museum", 13))),
        *(lasts(option, "PT1H") for option in ("tour", "museum")),
        *(needs_right(option) for option in ("tour", "museum")),
        offer("tour", 1, id="operator", price="30.00 USD"),
        offer("tour", 1, id="reseller", price="20.00 USD"),
        satisfies("tour", "tour-it"),
        *facts,
    ]
    return trip(
        ["sam"], ["dock"], options, stated, [], wants=[must("tour-it", "sam"), *wants], rights=True
    )


def test_plans_compare_by_what_they_spend_besides_what_nobody_knows_a_booking_paid() -> None:
    """Every plan spends what a BOOKING paid, so where nobody knows what it paid, plans are
    compared by what else they spend: the same amount in both cancels, whatever it is."""
    hidden = booking("museum", "sam")
    stated = booking("museum", "sam", paid="12.00 USD")
    for wants in ([cheaper("cheap", "sam")], [spends_less("cheap", "25.00", "45.00", "sam")]):
        known = rank(a_seat_and_a_museum(stated, wants=wants))
        assert known is not None
        assert known.spent == (32 * DOLLAR,)
        file = a_seat_and_a_museum(hidden, wants=wants)
        found = rank(file)
        assert found is not None
        # It buys the reseller's seat, as where the museum's price is stated.
        assert found.spent == (Besides(20 * DOLLAR, ("museum-booking",)),)
        assert found.report.itinerary == known.report.itinerary
        assert compiler.rank(file) == found
    # Nobody knows what the plan spends in all, so it delivers nothing of a WANT that names
    # amounts, and the report says that finding out what the museum cost could raise it.
    assert delivered(file, *found.plan)["sam"]["cheap"] == 0
    assert any(isinstance(each, UnknownPrice) for each in found.unknowns)
    text = optimizer_report.as_text(file, found, None, ())
    assert "  cheap: 20.00 USD, besides what museum-booking paid, which nobody knows" in text
    shape = cast("dict[str, Any]", optimizer_report.as_json(file, found, None, ()))
    assert shape["first"]["spends"] == [
        {
            "want": "cheap",
            "amount": {"amount": "20.00", "currency": "USD"},
            "besides": ["museum-booking"],
        }
    ]
    # A seat whose price nobody knows is in one plan and not in the other: nobody knows which
    # spends less, and an amount comes before what nobody knows.
    unpriced = a_seat_and_a_museum(hidden, offer("tour", 1, id="friend", price=None), wants=wants)
    assert {plan[2] for plan in plans_that_work(unpriced)} == {
        (Besides(20 * DOLLAR, ("museum-booking",)),)
    }


def test_an_amount_besides_what_nobody_knows_is_the_same_only_as_such_an_amount() -> None:
    """It is less or more than another amount as the amount alone, and the same only as an
    amount besides what the same BOOKINGs paid."""
    some = Besides(20, ("museum-booking",))
    assert some < 21 and some > 19 and some <= 20
    assert some != 20
    assert [20].count(some) == 0  # 20 is not the same as it either
    assert some == Besides(20, ("museum-booking",))
    assert some != Besides(20, ("hotel-booking",))
    assert len({some, Besides(20, ("museum-booking",)), 20}) == 2
    assert pickle.loads(pickle.dumps(some)) == some
    assert some - 1 == 19 and type(some - 1) is int


def a_tour_and_a_boat_ride(cheap: Document) -> File:
    """Sam has to take a tour or a boat ride, and could take both, the ride after the tour,
    with a seat from the operator at 30 dollars or from a reseller at 20. The ride delivers
    less than the tour."""
    options = [stays("tour", "dock"), stays("boat", "dock")]
    stated = [
        *(starts_at(option, hour) for option, hour in (("tour", 10), ("boat", 13))),
        *(lasts(option, "PT1H") for option in ("tour", "boat")),
        needs_no_right("tour"),
        needs_right("boat"),
        offer("boat", 1, id="operator", price="30.00 USD"),
        offer("boat", 1, id="reseller", price="20.00 USD"),
        every_right("boat", "operator", "reseller"),
        satisfies("tour", "tour-it"),
        satisfies("boat", "tour-it", 7),
        every("tour-it"),
    ]
    wants = [must("tour-it", "sam"), cheap]
    return trip(["sam"], ["dock"], options, stated, [], wants=wants, rights=True)


def rides(ranking: Any, left_out: Any) -> bool:
    """Whether the solver's model of the plans, without this plan, has a plan with the tour
    and the ride."""
    search = ranking._model([left_out])[0]
    search.model.add(search.takes[0][0] + search.takes[0][1] == 2)
    return search.any() is not None


def test_a_plan_needless_by_what_it_delivers_is_left_out_whatever_it_spends() -> None:
    """Where what a plan spends weighs nothing, a plan with the tour and the ride holds
    something needless whatever seat it buys: the plan with the tour alone gives Sam no
    less. Once the plan with the operator's seat is found to, the solver's model of the plans
    leaves out the plan with the reseller's seat too. Where what a plan spends weighs
    something, it does not: there, the cheaper seat could have made the ride worth it."""
    for cheap, left_out in (
        (cheaper("cheap", "sam"), True),
        (spends_less("cheap", "25.00", "45.00", "sam"), False),
    ):
        file = a_tour_and_a_boat_ride(cheap)
        plans = {plan[0]: plan for plan in plans_that_work(file)}
        alone = plans[("sam",), ()]
        who, keeps, _, starts, lengths = plans[("sam",), ("sam",)]
        dear = (who, keeps, (30 * DOLLAR,), starts, lengths)
        ranking = compiler._Ranking(file)  # pyright: ignore[reportPrivateUsage]
        assert rides(ranking, dear)
        assert ranking._needless(dear, [alone])  # pyright: ignore[reportPrivateUsage]
        assert rides(ranking, dear) is not left_out
        assert compiler.rank(file) == rank(file)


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
    10.00 is fine and 50.00 too much, in either. Nobody has said what one currency is worth in
    the other, so nobody knows what a plan spends in the scope of the currency it does not pay
    in."""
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
    # Neither plan spends no more than the other in each scope: what nobody knows is more.
    tour = (("sam",),)
    assert ranked_plans(file) == [
        (tour, (), (30 * DOLLAR, None), (), ()),
        (tour, (), (None, 25 * DOLLAR), (), ()),
    ]
    found = rank(file, 2)
    assert compiler.rank(file, 2) == found
    assert found is not None
    # Unranked, both WANTs weigh as much: 25 euros deliver 50/8 of 10, and 30 dollars 5. Each
    # plan delivers nothing of the other WANT.
    assert found.spent == (None, 25 * DOLLAR)


def test_a_person_can_choose_between_two_plans_that_differ_only_in_what_they_spend() -> None:
    # Sam would rather spend few dollars than few euros, and has not said by how much.
    ranking = ranks("sam", "tour-it", "few-dollars", "few-euros")
    file = dollars_or_euros(ranking)
    found = rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    # Both plans have Sam on the tour. Paying in dollars comes first under the middle weights,
    # and paying in euros is better where few euros weigh nearly as much as few dollars.
    assert found.spent == (30 * DOLLAR, None)
    assert found.rival is not None
    assert (found.rival.who, found.rival.spent) == (found.who, (None, 25 * DOLLAR))
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    (question,) = first["rival"]["questions"]
    dollars = [{"want": "few-dollars", "degree": 5}, {"want": "few-euros", "degree": 0}]
    euros = [{"want": "few-dollars", "degree": 0}, {"want": "few-euros", "degree": "25/4"}]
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
    assert choice.over.degree("few-euros") == 0
    settled = rank(answered, 2)
    assert settled is not None
    assert compiler.rank(answered, 2) == settled
    assert (settled.sure, settled.spent, settled.rival) == (True, (None, 25 * DOLLAR), None)


# -------------------------------- Both OPTIMIZERs agree --------------------------------------

PRICES = ["20.00 USD", "30.00 USD", "45.00 USD", "12.50 USD", "10.00 EUR", None]
ENDS = [("20.00", "60.00"), ("30.00", "100.00"), ("50.00", "80.00"), ("0", "45.00"), None]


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
            source = rng.choice(["money", OUTSIDE])
            facts.append(booking(id, *covered, id=f"{id}-booked", paid=paid, budget=source))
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
        ends = rng.choice(ENDS)
        likes = [person for person in persons if rng.random() < 0.8] or persons[:1]
        on = rng.choice([None, *fun])
        currency = rng.choice(["USD", "USD", "EUR"])
        fine, too_much = ("1", "2") if ends is None else ends
        want = spends_less(f"cheap-{number}", fine, too_much, *likes, on=on, currency=currency)
        if ends is None:
            # Only that less is better.
            for amount in ("fine", "too_much"):
                del want["itinerary"]["less"]["money"][amount]
        wants.append(want)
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
    # What a euro is worth in dollars, and a dollar in euros, where a FACT says.
    if rng.random() < 0.6:
        facts.append(rate("EUR", "USD", rng.choice(["1.0842", "1.30", "2"])))
    if rng.random() < 0.4:
        facts.append(rate("USD", "EUR", rng.choice(["0.9223", "0.85"])))
    pots = [budget("money", *persons), budget("euros", *persons, holds=["EUR"])]
    options = [stays(id, "dock") for id in ids]
    return trip(
        persons, ["dock"], options, facts, decisions, wants=wants, rights=True, budgets=pots
    )


def test_a_ranking_ends_with_an_answer_where_the_solver_once_ended_the_process() -> None:
    """In OR-Tools 9.15, the solver ended the whole process on this TRIP with "Infeasible
    solution!", where a question of the ranking told it a choice as an assumption. Each
    question now holds its choices by fixing their values, and the solver ranks as the
    reference does."""
    file = a_trip_with_prices(Random(1329))
    assert compiler.rank(file, 3) == rank(file, 3)


def test_both_optimizers_rank_plans_by_what_they_spend_alike() -> None:
    """On random small TRIPs with WANTs to spend less, the solver ranks as the reference does.

    What the plan shown first spends is what its ITINERARY spends, with that as the most.
    """
    rng = Random(20261205)
    ranked = differ = without = priced = rated = converted = besides = 0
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
        without += bool(found.no_amounts)
        priced += any(isinstance(each, UnknownPrice) for each in found.unknowns)
        rated += any(
            isinstance(each, UnknownPrice) and isinstance(each.price_of, tuple)
            for each in found.unknowns
        )
        converted += any(want.spends.rates for want in file.spending if want.spends is not None)
        plans = [
            (found.who, found.keeps, found.spent, found.starts),
            *(each.plan for each in found.next),
        ]
        differ += len({(who, keeps) for who, keeps, *_ in plans}) < len(plans)
        besides += any(isinstance(each, Besides) for plan in plans for each in plan[2])
        limited = spending(keeping(file, found.keeps), found.spent)
        itinerary = found.report.itinerary
        assert spent(limited, worst_case(limited), itinerary) == found.spent
    assert ranked > 50
    assert differ > 0
    assert without > 5
    # Some of them could rise where a price that nobody knows is found out, and some where
    # a rate that nobody has stated is. Some count a price in another currency at a rate.
    assert priced > 10
    assert rated > 5
    assert converted > 30
    # Some spend an amount besides what a BOOKING paid that nobody knows: one that states no
    # payment, since a payment from none of the FILE's BUDGETs counts for nothing.
    assert besides > 4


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


# --------------------------------- A WANT with no amounts -----------------------------------


def cheaper(id: str, *likes: str, on: str | None = None) -> Document:
    """A WANT to spend less in dollars that names no amounts: these PERSONs have said only that
    less is better."""
    asked: Document = {"money": {"currency": "USD"}}
    if on is not None:
        asked["of"] = on
    holders = [holding(person, "like") for person in likes]
    return wanted({"id": id, "name": id, "itinerary": {"less": asked}, "holders": holders})


def two_tours(*wants: Document, decisions: Sequence[Document] = ()) -> File:
    """Sam has to take a tour: the early one at 30 dollars, listed first, or the late one at
    20 dollars."""
    options = [stays("early", "dock"), stays("late", "dock")]
    stated = [
        starts_at("early", 9),
        starts_at("late", 14),
        *(lasts(option, "PT1H") for option in ("early", "late")),
        *(needs_right(option) for option in ("early", "late")),
        offer("early", 1, price="30.00 USD"),
        offer("late", 1, price="20.00 USD"),
        satisfies("early", "tour-it"),
        satisfies("late", "tour-it"),
        every("tour-it"),
    ]
    return trip(
        ["sam"],
        ["dock"],
        options,
        stated,
        list(decisions),
        wants=[must("tour-it", "sam"), *wants],
        rights=True,
    )


def test_a_want_to_spend_less_can_say_only_that_less_is_better() -> None:
    file = a_tour(
        offer("tour", 1, price="8.50 USD"), wants=[must("tour-it", "sam"), cheaper("cheap", "sam")]
    )
    # It writes what a plan spends with as many decimal places as the FILE's prices.
    assert file.wants[1].spends == Spends("USD", None, None, None, None, 2)
    assert not file.wants[1].weighs
    assert file.wants[0].weighs

    def document(*wants: Document, decisions: Sequence[Document] = ()) -> Document:
        stated = [starts_at("tour", 10), lasts("tour", "PT1H")]
        options = [stays("tour", "dock")]
        return trip_document(["sam"], ["dock"], options, stated, list(decisions), wants=wants)

    # Both amounts, or neither.
    one = spends_less("cheap", "1", "2", "sam")
    del one["itinerary"]["less"]["money"]["too_much"]
    assert "too_much" in refused(document(one))
    # Nobody saw a DEGREE OF SATISFACTION of it, so a choice cannot say one.
    seen = {
        "id": "sam-chose",
        "person": "sam",
        "chose": {"options": [], "delivers": [{"want": "cheap", "degree": 10}]},
        "over": {"options": ["tour"], "delivers": [{"want": "cheap", "degree": 0}]},
    }
    assert refused(document(cheaper("cheap", "sam"), decisions=[seen])) == (
        "/decisions/0/chose: cheap names no amounts, so no plan delivers a DEGREE OF"
        " SATISFACTION of it\n"
        "/decisions/0/over: cheap names no amounts, so no plan delivers a DEGREE OF"
        " SATISFACTION of it"
    )


def test_a_want_with_no_amounts_weighs_nothing_and_breaks_ties() -> None:
    # Sam ranks spending less first, but has not said what is fine and what is too much. So
    # it weighs nothing: Sam's SCORE is the same for both tours.
    file = two_tours(cheaper("cheap", "sam"), decisions=[ranks("sam", "cheap", "tour-it")])
    found = rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    # Of two plans with the same total, the one that spends less comes first, though the dear
    # tour is listed first.
    assert (found.who, found.spent, found.sure) == (((), ("sam",)), (20 * DOLLAR,), True)
    assert dict(found.scores) == {"sam": 100}
    assert [(each.who, each.spent) for each in found.next] == [((("sam",), ()), (30 * DOLLAR,))]
    assert found.no_amounts == (("cheap", ("sam",)),)
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: sam has not said, for cheap, what is fine to spend and what is too much. Until"
        " sam does, it weighs nothing against sam's other WANTs, and only breaks ties: of two"
        " plans that come out the same, the one that spends less comes first.\n"
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["no_amounts"] == [{"want": "cheap", "persons": ["sam"]}]
    # A WANT with amounts breaks ties as well: both tours cost what is fine.
    fine = two_tours(spends_less("cheap", "40.00", "60.00", "sam"))
    found = rank(fine, 2)
    assert found is not None
    assert compiler.rank(fine, 2) == found
    assert (found.who, found.spent, found.no_amounts) == (((), ("sam",)), (20 * DOLLAR,), ())


# ---------------------------------- A price that nobody knows ----------------------------------


def test_a_price_that_nobody_knows_could_raise_the_best_score() -> None:
    # Sam can buy a seat for the tour at 25 dollars, or one whose price nobody knows.
    seats = [
        offer("tour", 1, id="seat", price="25.00 USD"),
        offer("tour", 1, id="other-seat", price=None),
    ]
    wants = [must("tour-it", "sam"), spends_less("cheap", "10.00", "30.00", "sam")]
    file = a_tour(*seats, satisfies("tour", "tour-it"), wants=wants)
    found = rank(file)
    assert found is not None
    assert compiler.rank(file) == found
    # The plan buys the seat at 25 dollars: it delivers 5/2 of spending less.
    assert found.spent == (25 * DOLLAR,)
    # Where the other seat costs nothing, the plan that buys it delivers 10.
    (unknown,) = found.unknowns
    assert isinstance(unknown, UnknownPrice)
    assert (unknown.price_of, found.best + unknown.rise) == ("other-seat", 100)
    words = optimizer_report.as_text(file, found)
    assert "  by up to " in words and ", if a place of other-seat costs nothing\n" in words
    assert "The question that could change a SCORE the most: what a place of other-seat" in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["unknowns"] == [
        {"kind": "price", "price_of": "other-seat", "rise": str(unknown.rise)}
    ]
    assert first["questions"][0] == {
        "kind": "price",
        "change": str(unknown.rise),
        "price_of": "other-seat",
    }
    # Where it is the only seat, and Sam only likes the tour, no plan with Sam on the tour
    # works until somebody knows its price: in the worst case nobody can pay it. Finding it
    # out raises no plan that works already.
    liked = [must("tour-it", likes=["sam"]), wants[1]]
    alone = a_tour(seats[1], satisfies("tour", "tour-it"), wants=liked)
    found = rank(alone)
    assert found is not None
    assert compiler.rank(alone) == found
    assert (found.who, found.unknowns) == (((),), ())


def test_what_a_booking_paid_could_raise_the_best_score() -> None:
    # Sam's BOOKING for the tour states no payment, so every plan spends what nobody knows.
    wants = [must("tour-it", "sam"), spends_less("cheap", "10.00", "30.00", "sam")]
    file = a_tour(booking("tour", "sam"), satisfies("tour", "tour-it"), wants=wants)
    found = rank(file)
    assert found is not None
    assert compiler.rank(file) == found
    (unknown,) = found.unknowns
    assert isinstance(unknown, UnknownPrice)
    assert unknown.price_of == "tour-booking"
    words = optimizer_report.as_text(file, found)
    assert ", if tour-booking paid nothing\n" in words
    assert "what tour-booking paid. The best SCORE could rise by up to" in words
    # A payment from none of the FILE's BUDGETs counts for nothing, with no amount stated
    # too, so nothing is left that could raise the best SCORE.
    hidden = booking("tour", "sam", budget=OUTSIDE)
    own = a_tour(hidden, satisfies("tour", "tour-it"), wants=wants)
    found = rank(own)
    assert found is not None
    assert compiler.rank(own) == found
    assert found.unknowns == ()
    # A WANT to spend less with no amounts weighs nothing, so no price could raise it.
    plain = cheaper("cheap", "sam")
    without = a_tour(booking("tour", "sam"), satisfies("tour", "tour-it"), wants=[wants[0], plain])
    found = rank(without)
    assert found is not None
    assert found.unknowns == ()


def test_a_variant_and_a_fix_say_what_their_plans_spend() -> None:
    """The plan that comes first for a VARIANT, and for a fix of an INFEASIBLE TRIP, says what
    it spends for each WANT to spend less, as the plan of the TRIP does."""
    cheap = spends_less("cheap", "20", "40", "sam")
    pin = {"id": "pin-early", "lock": "early", "persons": ["sam"]}
    early = {"id": "early-tour", "name": "the early tour", "pins": [pin]}
    file = asking(two_tours(cheap), [json.dumps(early)])
    ranked = compiler.rank(file.without_variants())
    assert ranked is not None
    beside = compiler.side_by_side(file)
    shape = optimizer_report.as_json(file, ranked, None, beside)
    (supposed,) = cast("list[dict[str, Any]]", shape["variants"])
    none: list[str] = []
    thirty = [{"want": "cheap", "amount": {"amount": "30", "currency": "USD"}, "besides": none}]
    assert supposed["first"]["spends"] == thirty
    text = optimizer_report.as_text(file, ranked, None, beside)
    assert "VARIANT early-tour: the early tour" in text
    assert text.count("  cheap: spends 30 USD") == 2  # the plan ranked 2nd, and the VARIANT's
    both = two_tours(
        cheap, at_most(1, "tour-it", "sam"), decisions=[lock("early", "sam"), lock("late", "sam")]
    )
    found = compiler.check(both)
    assert found.answer is answers.Answer.INFEASIBLE
    mended = compiler.repair(both)
    fixes = cast("dict[str, Any]", optimizer_report.as_json(both, found, mended, ())["repair"])
    twenty = [{"want": "cheap", "amount": {"amount": "20", "currency": "USD"}, "besides": none}]
    assert [fix["first"]["spends"] for fix in fixes["fixes"]] == [twenty, thirty]
    assert "  cheap: spends 20 USD" in optimizer_report.as_text(both, found, mended, ())
