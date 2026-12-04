"""The price of one place, shared between BUDGETs: Alex's card pays 150 dollars of a room,
and Sam's card pays 50.

A place for PERSONs can be paid from several BUDGETs, each of which lists a PERSON in it,
in amounts that add up to its price. A report pays each price from one BUDGET wherever a way
to pay does that, and shares a price only where none does.
"""

import json
from collections.abc import Sequence
from decimal import Decimal
from itertools import combinations, product
from random import Random

from agloe import report
from agloe.answers import Answer, Cover, Report
from agloe.file import File, Money
from agloe.reference import World, worst_case
from tests.stories import budget, cap
from tests.test_offers_for_objects import a_crossing, car_deck
from tests.test_shared_places import EUROS, checked, night, rooms

CARDS = [budget("alex-card", "alex"), budget("sam-card", "sam"), EUROS]


def usd(amount: str) -> Money:
    return Money(Decimal(amount), "USD")


def paid(found: Report) -> list[tuple[str | None, str | None, tuple[tuple[str, Money], ...]]]:
    """Each PERSON's place in the plan: the PERSON, the BUDGET that pays, and the BUDGETs that
    share its price with what each pays."""
    return [(cover.person, cover.budget, cover.shared_by) for cover in found.rights]


def two_cards(alex: str, sam: str) -> File:
    """One room for three at 200 dollars. Alex's card and Sam's card have these caps."""
    caps = [cap("alex-card", alex), cap("sam-card", sam)]
    return night(rooms(1, 3), budgets=CARDS, caps=caps)


# ------------------------------- Who pays what -------------------------------


def test_two_cards_share_the_price_of_a_room_that_neither_can_pay_alone() -> None:
    found = checked(two_cards("150.00 USD", "150.00 USD"))
    assert found.answer is Answer.FEASIBLE
    split = (("alex-card", usd("150.00")), ("sam-card", usd("50.00")))
    assert paid(found) == [("alex", None, split), ("sam", None, split), ("kim", None, split)]


def test_one_card_pays_the_whole_price_wherever_one_can() -> None:
    found = checked(two_cards("250.00 USD", "150.00 USD"))
    assert paid(found) == [(person, "alex-card", ()) for person in ("alex", "sam", "kim")]
    found = checked(two_cards("150.00 USD", "250.00 USD"))
    assert paid(found) == [(person, "sam-card", ()) for person in ("alex", "sam", "kim")]


def test_the_cards_together_are_short() -> None:
    found = checked(two_cards("100.00 USD", "90.00 USD"))
    assert found.answer is Answer.INFEASIBLE
    assert {"alex-card-cap", "sam-card-cap"} <= set(found.conflict)


def test_one_person_pays_for_a_room_from_two_cards() -> None:
    cards = [budget("card", "alex"), budget("other-card", "alex"), EUROS]
    file = night(
        rooms(1, 1),
        persons=("alex",),
        budgets=cards,
        caps=[cap("card", "120.00 USD"), cap("other-card", "120.00 USD")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert paid(found) == [("alex", None, (("card", usd("120.00")), ("other-card", usd("80.00"))))]


def test_a_shared_price_leaves_a_way_to_pay_for_the_places_after_it() -> None:
    """Two rooms for two. Only the shared money pays for Kim's room, so it keeps 200 for it.

    Alex and Sam share the first room, and Kim has the second. The shared money could pay all
    of the first room, and then nothing would pay for Kim's. So it pays 50 dollars of the
    first, and Sam's card pays the other 150.
    """
    pots = [budget("both", "alex", "sam", "kim"), budget("sam-card", "sam")]
    file = night(
        rooms(2, 2), budgets=pots, caps=[cap("both", "250.00 USD"), cap("sam-card", "150.00 USD")]
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    split = (("both", usd("50.00")), ("sam-card", usd("150.00")))
    assert paid(found) == [("alex", None, split), ("sam", None, split), ("kim", "both", ())]


def test_a_budget_that_lists_nobody_in_the_place_does_not_share_its_price() -> None:
    """Kim's card lists only Kim, and Kim is not in the room for two that Alex and Sam share."""
    pots = [
        budget("alex-card", "alex"),
        budget("sam-card", "sam"),
        budget("kim-card", "kim"),
        EUROS,
    ]
    caps = [cap("alex-card", "100.00 USD"), cap("sam-card", "50.00 USD")]
    file = night(rooms(1, 2), persons=("alex", "sam"), budgets=pots, caps=caps)
    assert checked(file).answer is Answer.INFEASIBLE


def test_a_place_for_an_object_is_paid_from_one_budget() -> None:
    """Two BUDGETs that list the car can each pay 50 dollars of its place at 90. None is paid."""
    pots = [
        budget("alex-money", "alex", objects=["car"]),
        budget("sam-money", "sam", objects=["car"]),
    ]
    caps = [cap("alex-money", "50.00 USD"), cap("sam-money", "50.00 USD")]
    short = a_crossing(car_deck(), budgets=pots, caps=caps)
    assert checked(short).answer is not Answer.FEASIBLE
    enough = a_crossing(car_deck(), budgets=pots, caps=[cap("alex-money", "90.00 USD"), caps[1]])
    found = checked(enough)
    assert found.answer is Answer.FEASIBLE
    assert [(c.object, c.budget, c.shared_by) for c in found.rights] == [("car", "alex-money", ())]


def test_a_cap_counts_what_its_budget_pays_of_a_shared_price() -> None:
    found = checked(two_cards("150.00 USD", "150.00 USD"))
    rows = {row.cap: (row.to_buy, row.left) for row in found.caps}
    assert rows == {"alex-card-cap": (1_500_000, 0), "sam-card-cap": (500_000, 1_000_000)}


# ------------------------------- In words -------------------------------


def test_the_report_says_what_each_budget_pays() -> None:
    file = two_cards("150.00 USD", "150.00 USD")
    text = report.as_text(file, checked(file))
    assert (
        "    ! alex, sam and kim still have to buy a right to this, from rooms, for 200.00 USD a"
        " place, of which alex-card pays 150.00 USD and sam-card pays 50.00 USD: alex, sam and"
        " kim share one place."
    ) in text.splitlines()
    as_json = json.loads(json.dumps(report.as_json(file, checked(file))))
    (buying,) = as_json["to_buy"]
    assert buying["budget"] is None
    assert buying["shared_by"] == [
        {"budget": "alex-card", "amount": "150.00", "currency": "USD"},
        {"budget": "sam-card", "amount": "50.00", "currency": "USD"},
    ]


def test_a_conflict_says_that_budgets_can_share_a_price() -> None:
    file = two_cards("100.00 USD", "90.00 USD")
    lines = report.as_text(file, checked(file)).splitlines()
    assert any(
        "Several such BUDGETs can share the price of a place for PERSONs." in line for line in lines
    )


# ------------------------------- Against every way to pay -------------------------------


def every_way_to_share(file: File, persons: Sequence[str]) -> tuple[bool, bool]:
    """Whether some way to put these PERSONs into places and to pay for them keeps every cap,
    and whether one does that pays each price from one BUDGET.

    It tries every place for every PERSON, and every way to pay for each place in whole
    dollars: from each BUDGET that lists somebody in it and holds dollars. That is the eleventh
    and twelfth CONSTRAINTs as the rules word them, with no search of the reference checker's
    own. The prices and the caps are whole dollars, so a way to pay in smaller amounts that
    works gives one in whole dollars that works too.
    """
    world = worst_case(file)
    slots = [(each, number) for each in file.offers("hotel") for number in range(each.places)]
    found = False
    for seating in product(range(len(slots)), repeat=len(persons)):
        members: dict[int, list[str]] = {}
        for person, slot in zip(persons, seating, strict=True):
            members.setdefault(slot, []).append(person)
        if any(len(who) > slots[slot][0].holds for slot, who in members.items()):
            continue
        # Each place: its price in dollars and the BUDGETs that may pay it.
        owed: list[tuple[int, list[str]]] = []
        for slot, who in members.items():
            price = slots[slot][0].price
            assert price is not None and price.currency == "USD"
            listing = [
                b.id for b in file.budgets if "USD" in b.currencies and set(b.persons) & set(who)
            ]
            owed.append((int(price.amount), listing))
        whole = [[((pot, dollars),) for pot in listing] for dollars, listing in owed]
        if any(within(file, world, ways) for ways in product(*whole)):
            return True, True
        if not found:
            shared = [splits(dollars, listing) for dollars, listing in owed]
            found = any(within(file, world, ways) for ways in product(*shared))
    return found, False


def who_can_stay(file: File) -> list[tuple[str, ...]]:
    """Each set of PERSONs who can stay the night: those whom the LOCK names, and perhaps
    others, who can pay for a room they share."""
    locked = file.locks[0].persons
    others = [person.id for person in file.persons if person.id not in locked]
    return [
        tuple(person.id for person in file.persons if person.id in locked or person.id in more)
        for size in range(len(others) + 1)
        for more in combinations(others, size)
    ]


def within(file: File, world: World, ways: Sequence[tuple[tuple[str, int], ...]]) -> bool:
    """Whether paying these whole dollars from these BUDGETs keeps every cap."""
    spent: dict[str, int] = {}
    for way in ways:
        for pot, dollars in way:
            spent[pot] = spent.get(pot, 0) + dollars
    return all(
        spent.get(each.budget, 0) * 10**4 + (world.spent.get(key, 0) or 0) <= each.limit.units
        for key, each in file.caps.items()
    )


def splits(dollars: int, payers: Sequence[str]) -> list[tuple[tuple[str, int], ...]]:
    """Every way to pay so many whole dollars from these BUDGETs."""
    ways: list[tuple[tuple[str, int], ...]] = []
    for amounts in product(range(dollars + 1), repeat=len(payers)):
        if sum(amounts) == dollars:
            ways.append(tuple((pot, n) for pot, n in zip(payers, amounts, strict=True) if n))
    return ways


def a_night_with_cards(rng: Random) -> File:
    """Rooms at whole dollars, three cards that list some of the PERSONs, and their caps."""
    pots = [
        budget(name, *rng.sample(["alex", "sam", "kim"], rng.randrange(1, 4)))
        for name in ("a", "b", "c")
    ]
    offers = [
        rooms(
            rng.randrange(1, 3), rng.randrange(1, 4), price=f"{rng.randrange(2, 6)}.00 USD", id=name
        )
        for name in ("big", "small")[: rng.randrange(1, 3)]
    ]
    caps = [
        cap(pot, f"{rng.randrange(1, 5)}.00 USD") for pot in ("a", "b", "c") if rng.random() < 0.9
    ]
    persons = tuple(rng.sample(["alex", "sam", "kim"], rng.randrange(1, 4)))
    return night(*offers, persons=persons, budgets=[*pots, EUROS], caps=caps)


def test_a_way_to_pay_is_found_whenever_one_exists() -> None:
    """FEASIBLE where some way to pay keeps every cap, and a price is shared only where no
    way pays each price from one BUDGET. The way shown keeps every cap."""
    rng = Random(9100)
    seen: set[Answer] = set()
    shared = 0
    for _ in range(300):
        file = a_night_with_cards(rng)
        found = checked(file)
        seen.add(found.answer)
        working = [
            persons for persons in who_can_stay(file) if every_way_to_share(file, persons)[0]
        ]
        assert (found.answer is Answer.FEASIBLE) == bool(working)
        if found.answer is not Answer.FEASIBLE:
            continue
        persons = found.itinerary[0].persons
        assert len(persons) == min(map(len, working))
        whole = every_way_to_share(file, persons)[1]
        assert any(cover.shared_by for cover in found.rights) == (not whole)
        shared += not whole
        assert keeps_every_cap(file, found.rights)
    assert seen == {Answer.FEASIBLE, Answer.INFEASIBLE}
    assert shared > 40


def keeps_every_cap(file: File, rights: Sequence[Cover]) -> bool:
    """Whether the places of a plan are paid in full, from BUDGETs that may pay them, within
    every cap. A place that several PERSONs share is paid once."""
    spent: dict[str, int] = {}
    seen: set[tuple[str, str, int | None, str | None]] = set()
    for cover in rights:
        if not cover.to_buy or cover.price is None:
            continue
        key = (cover.option, cover.by, cover.place, None if cover.place else cover.person)
        if key in seen:
            continue
        seen.add(key)
        place = (cover.option, cover.by, cover.place)
        sharers = (
            {each.person for each in rights if (each.option, each.by, each.place) == place}
            if cover.place is not None
            else {cover.person}
        )
        ways = cover.shared_by or (((cover.budget, cover.price),) if cover.budget else ())
        if cover.shared_by and sum(money.units for _, money in ways) != cover.price.units:
            return False
        for pot, money in ways:
            listed = next(each for each in file.budgets if each.id == pot).persons
            if not set(listed) & sharers:
                return False
            spent[pot] = spent.get(pot, 0) + money.units
    return all(spent.get(each.budget, 0) <= each.limit.units for each in file.caps.values())
