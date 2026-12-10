"""Whose cost a purchase is: a split shares a price among PERSONs, and a cap can name a PERSON."""

from collections.abc import Sequence
from fractions import Fraction
from random import Random

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError
from agloe.reference import Unknown, shares_of
from tests.stories import (
    OUTSIDE,
    Document,
    before_ways_left,
    booking,
    budget,
    cap,
    every_right,
    lock,
    needs_right,
    offer,
    stays,
    trip,
)
from tests.test_caps import at as timed
from tests.test_where_a_path_ends import checked

EVERYONE = ["alex", "sam", "jo"]


def limit(person: str, most: str, id: str | None = None) -> Document:
    """A DECISION: at most this much of what the TRIP buys is the PERSON's cost."""
    amount, currency = most.split()
    whole = {"amount": amount, "currency": currency}
    return {"id": id or f"{person}-limit", "person": person, "spend_at_most": whole}


def split(of: str | None = None, id: str | None = None, **parts: int) -> Document:
    """A DECISION that shares a price evenly, or in these parts, of one record or of every
    purchase that no split of its own names."""
    return in_parts(of, parts, id)


def in_parts(of: str | None, parts: dict[str, int], id: str | None = None) -> Document:
    """A split of a record in these parts, or evenly where there are none."""
    shared: Document = (
        {"parts": [{"person": person, "parts": count} for person, count in parts.items()]}
        if parts
        else {"evenly": True}
    )
    if of is not None:
        shared["of"] = of
    return {"id": id or f"split-{of or 'everything'}", "split": shared}


def a_room(
    *more: Document,
    decisions: Sequence[Document] = (),
    price: str = "200.00 USD",
    locked: Sequence[str] = EVERYONE,
) -> File:
    """A night that needs a right, and one room left that holds all three. The FILE lists
    every right, and one BUDGET pays for everybody."""
    facts = [
        *timed("night", 23),
        needs_right("night"),
        offer("night", 1, id="rooms", price=price, holds=3),
        every_right("night", "rooms"),
        *more,
    ]
    return trip(
        EVERYONE,
        ["hotel"],
        [stays("night", "hotel")],
        facts,
        [lock("night", *locked), *decisions],
        rights=True,
        budgets=[budget("trip-money", *EVERYONE)],
    )


def a_booked_room(
    *decisions: Document, paid: str | None = "300.00 USD", source: str | None = None
) -> File:
    """A night that one BOOKING covers for all three, with what it paid and from where."""
    facts = [
        *timed("night", 23),
        needs_right("night"),
        booking("night", *EVERYONE, id="the-room", paid=paid, budget=source),
    ]
    return trip(
        EVERYONE,
        ["hotel"],
        [stays("night", "hotel")],
        facts,
        [lock("night", *EVERYONE), *decisions],
        rights=True,
        budgets=[budget("trip-money", *EVERYONE)],
    )


def problems(*decisions: Document) -> str:
    with pytest.raises(FileError) as refused:
        a_room(decisions=decisions)
    return str(refused.value)


def asked(file: File) -> list[list[Unknown]]:
    return [[needed.unknown for needed in enough] for enough in checked(file).missing]


def the_caps(file: File) -> list[str]:
    """The lines of the report in words under "The caps:"."""
    text = before_ways_left(report.as_text(file, checked(file)))
    rows = text.split("The caps:\n", 1)[1].split("\n\n", 1)[0]
    return [line.strip() for line in rows.splitlines()]


# ------------------------------- What a FILE holds -------------------------------


def test_a_cap_on_a_person_names_a_person_of_the_file() -> None:
    assert "kim" in problems(limit("kim", "70.00 USD"))


def test_a_person_has_at_most_one_cap_in_each_currency() -> None:
    found = problems(limit("jo", "70.00 USD"), limit("jo", "80.00 USD", id="jo-again"))
    assert "another DECISION already caps the cost of jo in USD" in found
    a_room(decisions=[limit("jo", "70.00 USD"), limit("jo", "60.00 EUR", id="jo-euros")])


def test_a_split_names_a_booking_or_an_offer_of_the_file() -> None:
    assert "nowhere is no BOOKING or OFFER of this FILE" in problems(split("nowhere"))
    assert "kim" in problems(split("rooms", kim=1))


def test_a_split_names_each_person_once() -> None:
    twice = split("rooms", alex=1)
    twice["split"]["parts"].append({"person": "alex", "parts": 2})
    assert "alex is named more than once" in problems(twice)


def test_a_file_holds_one_split_about_a_record_and_one_about_every_purchase() -> None:
    found = problems(split("rooms"), split("rooms", id="again", jo=1))
    assert "another DECISION already splits the price of rooms" in found
    found = problems(split(), split(id="again", jo=1))
    assert "another DECISION already splits every purchase" in found
    a_room(decisions=[split(), split("rooms", jo=1)])


def test_a_newer_split_replaces_the_older() -> None:
    newer = split("rooms", id="newer", alex=2, jo=1)
    newer["replaces"] = ["split-rooms"]
    file = a_room(decisions=[split("rooms"), newer])
    assert file.split_of("rooms") is not None
    assert file.split_of("rooms").id == "newer"  # type: ignore[union-attr]


def test_a_part_is_a_whole_number_from_one() -> None:
    with pytest.raises(FileError):
        a_room(decisions=[split("rooms", jo=0)])


# ------------------------------- Whose cost it is -------------------------------


def test_a_split_shares_a_price_evenly_or_in_parts() -> None:
    evenly = a_room(decisions=[split("rooms")])
    assert shares_of(evenly, "rooms", EVERYONE, False) == dict.fromkeys(EVERYONE, Fraction(1, 3))
    parts = a_room(decisions=[split("rooms", alex=2, jo=1)])
    assert shares_of(parts, "rooms", EVERYONE, False) == {
        "alex": Fraction(2, 3),
        "jo": Fraction(1, 3),
    }


def test_a_part_can_be_for_a_person_the_purchase_is_not_for() -> None:
    file = a_room(decisions=[split("rooms", sam=1)])
    assert shares_of(file, "rooms", ["alex", "jo"], False) == {"sam": Fraction(1)}


def test_without_a_split_only_a_purchase_for_one_person_alone_says_whose_cost_it_is() -> None:
    file = a_room()
    assert shares_of(file, "rooms", ["jo"], False) == {"jo": Fraction(1)}
    assert shares_of(file, "rooms", ["alex", "jo"], False) is None
    assert shares_of(file, "rooms", ["jo"], True) is None


def test_a_split_about_a_record_comes_before_the_one_about_every_purchase() -> None:
    file = a_room(decisions=[split(), split("rooms", jo=1)])
    assert shares_of(file, "rooms", EVERYONE, False) == {"jo": Fraction(1)}


# ------------------------------- The answers -------------------------------


def test_a_share_is_exact() -> None:
    # A third of 200.00 is 66 2/3: a cap of 66.66 is passed, and one of 66.67 is not.
    over = a_room(decisions=[limit("jo", "66.66 USD"), split()])
    assert checked(over).answer is Answer.INFEASIBLE
    within = a_room(decisions=[limit("jo", "66.67 USD"), split()])
    assert checked(within).answer is Answer.FEASIBLE
    assert the_caps(within) == [
        "jo-limit: at most 66.67 USD of what is jo's cost: nothing paid; 66 2/3 still to buy;"
        " 1/300 left"
    ]


def test_nobody_knows_a_share_that_no_split_states() -> None:
    file = a_room(decisions=[limit("jo", "70.00 USD")])
    assert checked(file).answer is Answer.UNDETERMINED
    assert asked(file) == [[Unknown("split", "night", about="rooms")]]


def test_a_person_that_a_split_gives_no_part_bears_none_of_it() -> None:
    file = a_room(decisions=[limit("jo", "0.00 USD"), split("rooms", alex=1)])
    assert checked(file).answer is Answer.FEASIBLE


def test_a_cap_counts_only_purchases_in_its_own_currency() -> None:
    file = a_room(decisions=[limit("jo", "0.00 EUR"), split()])
    assert checked(file).answer is Answer.FEASIBLE


def test_whose_cost_a_booking_is_does_not_depend_on_whose_card_paid() -> None:
    file = a_booked_room(limit("jo", "100.00 USD"), split(), source="trip-money")
    assert checked(file).answer is Answer.FEASIBLE
    assert the_caps(file) == [
        "jo-limit: at most 100.00 USD of what is jo's cost: 100.00 paid; 0.00 still to buy;"
        " 0.00 left"
    ]
    over = a_booked_room(limit("jo", "99.99 USD"), split(), source="trip-money")
    assert checked(over).answer is Answer.INFEASIBLE


def test_a_payment_from_none_of_the_budgets_counts_for_nothing() -> None:
    file = a_booked_room(limit("jo", "0.00 USD"), split(), source=OUTSIDE)
    assert checked(file).answer is Answer.FEASIBLE


def test_a_payment_whose_budget_nobody_knows_counts_in_full_at_worst() -> None:
    file = a_booked_room(limit("jo", "100.00 USD"), split())
    assert the_caps(file) == [
        "jo-limit: at most 100.00 USD of what is jo's cost: 100.00 paid, counting the payments"
        " of the-room that name no BUDGET; 0.00 still to buy; at least 0.00 left"
    ]
    over = a_booked_room(limit("jo", "99.99 USD"), split())
    assert checked(over).answer is Answer.UNDETERMINED
    assert asked(over) == [[Unknown("charged", "night", about="the-room")]]


def test_a_booking_that_states_no_payment_is_asked_about_where_a_capped_person_bears_it() -> None:
    file = a_booked_room(limit("jo", "100.00 USD"), split(), paid=None)
    assert asked(file) == [[Unknown("charged", "night", about="the-room")]]
    unsplit = a_booked_room(limit("jo", "100.00 USD"), paid=None)
    assert sorted(asked(unsplit), key=str) == [
        [Unknown("charged", "night", about="the-room")],
        [Unknown("split", "night", about="the-room")],
    ]
    nobody = a_booked_room(limit("jo", "100.00 USD"), split("the-room", alex=1), paid=None)
    assert checked(nobody).answer is Answer.FEASIBLE


def test_a_booking_whose_split_nobody_states_counts_in_full_for_each_who_might_bear_it() -> None:
    file = a_booked_room(limit("jo", "300.00 USD"), source="trip-money")
    assert the_caps(file) == [
        "jo-limit: at most 300.00 USD of what is jo's cost: 300.00 paid, counting all of"
        " the-room, as nobody has said how it splits; 0.00 still to buy; 0.00 left"
    ]


def test_a_cap_on_a_budget_and_one_on_a_person_both_hold() -> None:
    file = a_room(decisions=[cap("trip-money", "150.00 USD"), limit("jo", "70.00 USD"), split()])
    assert checked(file).answer is Answer.INFEASIBLE
    file = a_room(decisions=[cap("trip-money", "200.00 USD"), limit("jo", "70.00 USD"), split()])
    assert checked(file).answer is Answer.FEASIBLE


# ------------------------------- Both checkers -------------------------------


def shared_visits(rng: Random) -> File:
    """Two visits at one PLACE with BOOKINGs, OFFERs whose places some share, caps on PERSONs
    and splits. Nothing about time is unknown. Rights, prices, charges and splits can be."""
    options = [stays("tour", "dock"), stays("talk", "dock")]
    facts: list[Document] = []
    decisions: list[Document] = []
    records: list[str] = []
    for number, option in enumerate(("tour", "talk")):
        facts += timed(option, 10 + 2 * number)
        if rng.random() < 0.8:
            facts.append(needs_right(option))
        for count in range(rng.randrange(0, 2)):
            paid = rng.choice([None, "0 USD", "3 USD", "6 USD"])
            source = (
                rng.choice([None, "trip-money", OUTSIDE]) if paid else rng.choice([None, OUTSIDE])
            )
            covered = rng.sample(EVERYONE, rng.randrange(1, 4))
            ticket = f"{option}-ticket-{count}"
            facts.append(booking(option, *covered, id=ticket, paid=paid, budget=source))
            records.append(ticket)
        offers = [f"{option}-offer-{count}" for count in range(rng.randrange(0, 3))]
        for name in offers:
            price = rng.choice(["0 USD", "3 USD", "6 USD", None])
            facts.append(
                offer(option, rng.choice([1, 2]), id=name, price=price, holds=rng.randrange(1, 4))
            )
            records.append(name)
        if rng.random() < 0.6:
            facts.append(every_right(option, *offers))
        if rng.random() < 0.8:
            decisions.append(lock(option, *rng.sample(EVERYONE, rng.randrange(1, 4))))
    decisions += [
        limit(person, f"{rng.randrange(0, 8)} USD") for person in EVERYONE if rng.random() < 0.5
    ]
    if rng.random() < 0.2:
        decisions.append(cap("trip-money", f"{rng.randrange(0, 10)} USD"))
    if rng.random() < 0.4:
        decisions.append(split())
    for record in records:
        if rng.random() < 0.3:
            persons = rng.sample(EVERYONE, rng.randrange(0, 3))
            decisions.append(in_parts(record, {person: rng.randrange(1, 4) for person in persons}))
    budgets = [budget("trip-money", *EVERYONE)]
    return trip(EVERYONE, ["dock"], options, facts, decisions, rights=True, budgets=budgets)


def test_the_solver_gives_the_reference_checkers_report_for_trips_with_shared_costs() -> None:
    rng = Random(5050)
    seen: set[Answer] = set()
    capped = 0
    for _ in range(200):
        file = shared_visits(rng)
        series = list(answers.reports(file))
        assert list(compiler.reports(file)) == series
        found = series[-1]
        assert isinstance(found, Report)
        assert compiler.check(file) == found
        seen.add(found.answer)
        capped += bool(file.person_caps)
    assert seen == set(Answer)
    assert capped > 150
