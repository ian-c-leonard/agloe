"""A room for the weekend that several PERSONs share: the same PERSONs hold it every night.

An OFFER for several OPTIONs can say how many PERSONs one place holds. The PERSONs who hold a
place are those who take it in one of its OPTIONs or more. Each of them takes it in each of
its OPTIONs where they need a right, unless they take there another such place that they
hold. A BUDGET that lists one of them pays for it.
"""

import json
from collections.abc import Mapping, Sequence
from itertools import combinations, product
from random import Random

import pytest

from agloe import reference, report
from agloe.answers import Answer, Report
from agloe.file import File, Offer
from tests.stories import (
    FOUND,
    Document,
    at,
    budget,
    cap,
    every_right,
    lock,
    must,
    needs_right,
    trip,
)
from tests.test_where_a_path_ends import checked

PEOPLE = ["alex", "sam", "jo"]
NIGHTS = ["friday", "saturday", "sunday"]
# Every PERSON is listed on a BUDGET, so that the FILE says who pays for each of them. This one
# holds no dollars, so it pays for no room.
EUROS = budget("euros", *PEOPLE, holds=["EUR"])


def rooms(
    id: str, *nights: str, places: int = 1, holds: int = 2, price: str = "300.00 USD"
) -> Document:
    """An OFFER of rooms for these nights together, each room for so many PERSONs."""
    amount, currency = price.split()
    offered: Document = {
        "options": list(nights),
        "places": places,
        "holds": holds,
        "prices": [{"amount": amount, "currency": currency}],
    }
    return {"id": id, "offer": offered, "at": FOUND}


def sharing(id: str, *persons: str, never: Sequence[str] = ()) -> Document:
    """A WANT to share a place with each other: a must for these PERSONs, and a must-not for
    those in ``never``."""
    document = must(id, *persons, never=never)
    document["itinerary"] = {"shares_with": [*persons, *never]}
    return document


def weekend(
    *offers: Document,
    stays: Mapping[str, Sequence[str]],
    budgets: Sequence[Document] | None = None,
    caps: Sequence[Document] = (),
    wants: Sequence[Document] = (),
    every_night: Sequence[str] = NIGHTS,
) -> File:
    """Nights at the hotel, each LOCKed for the PERSONs that ``stays`` gives it, in the order
    of ``every_night``.

    Each night needs a right, and only these OFFERs sell one: its rights are COMPLETE.
    """
    nights = [night for night in every_night if night in stays]
    facts: list[Document] = []
    for day, night in enumerate(nights, start=14):
        facts += [
            {"id": f"{night}-time", "option": night, "starts_at": at(22, 0, day), "at": FOUND},
            {"id": f"{night}-length", "option": night, "duration": "PT9H", "at": FOUND},
            needs_right(night),
        ]
    facts += offers
    facts += [
        every_right(night, *(each["id"] for each in offers if night in each["offer"]["options"]))
        for night in nights
    ]
    return trip(
        PEOPLE,
        ["hotel"],
        [{"id": night, "name": f"{night} night", "place": "hotel"} for night in nights],
        facts,
        [lock(night, *stays[night]) for night in nights] + list(caps),
        rights=True,
        budgets=[budget("card", *PEOPLE), EUROS] if budgets is None else list(budgets),
        wants=wants,
    )


def held(found: Report) -> dict[tuple[str, int | str], set[str]]:
    """Who holds each place that the plan takes, by its OFFER and its number.

    A place of an OFFER whose places hold one PERSON has no number, and goes by its PERSON.
    """
    places: dict[tuple[str, int | str], set[str]] = {}
    for cover in found.rights:
        if cover.person is not None:
            key = (cover.by, cover.person if cover.place is None else cover.place)
            places.setdefault(key, set()).add(cover.person)
    return places


# ------------------------------- One room for two -------------------------------


def test_two_people_share_one_room_for_the_weekend_and_it_is_bought_once() -> None:
    file = weekend(
        rooms("the-weekend", "friday", "saturday"),
        stays={"friday": ["alex", "jo"], "saturday": ["alex", "jo"]},
        caps=[cap("card", "300.00 USD")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    uses = [(cover.option, cover.person, cover.place, cover.again) for cover in found.rights]
    assert uses == [
        ("friday", "alex", 1, None),
        ("friday", "jo", 1, None),
        ("saturday", "alex", 1, "friday"),
        ("saturday", "jo", 1, "friday"),
    ]
    ((bought,),) = [(row.to_buy,) for row in found.caps]
    assert bought == 3_000_000


def test_jo_comes_on_saturday_and_shares_the_room_bought_for_friday() -> None:
    """Jo holds the room too, so the card that pays for Jo alone can pay for it."""
    file = weekend(
        rooms("the-weekend", "friday", "saturday"),
        stays={"friday": ["alex"], "saturday": ["alex", "jo"]},
        budgets=[budget("jos-card", "jo"), EUROS],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    uses = [(cover.option, cover.person, cover.budget, cover.again) for cover in found.rights]
    assert uses == [
        ("friday", "alex", "jos-card", None),
        ("saturday", "alex", "jos-card", "friday"),
        ("saturday", "jo", "jos-card", "friday"),
    ]
    assert held(found) == {("the-weekend", 1): {"alex", "jo"}}


@pytest.mark.parametrize("open_fact", ["price", "funding", "breakfast"])
def test_jo_holds_the_room_even_when_the_plan_buys_it_before_jo_arrives(open_fact: str) -> None:
    offer = rooms("the-weekend", "friday", "saturday")
    if open_fact == "price":
        del offer["offer"]["prices"]
    budgets = [budget("card", "jo"), EUROS]
    if open_fact == "funding":
        # Alex has no dollars, and nobody has said how Jo can pay.
        budgets = [budget("card", "sam"), budget("euros", "alex", holds=["EUR"])]
    file = weekend(
        offer,
        stays={"friday": ["alex"], "saturday": ["alex", "jo"]},
        budgets=budgets,
        caps=[cap("card", "300.00 USD")],
        wants=[must("breakfast", "jo")] if open_fact == "breakfast" else [],
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    said = json.loads(json.dumps(report.as_json(file, found)))
    words = report.as_text(file, found)
    assert said["plans"]
    for plan in said["plans"]:
        assert [(b["person"], b["option"], b["place_number"]) for b in plan["buys"]] == [
            ("alex", "friday", 1),
            ("jo", "friday", 1),
        ]
        if open_fact == "breakfast":
            assert plan["caps"][0]["to_buy"] == "300.00"
            assert all(b["budget"] == "card" for b in plan["buys"])
    if open_fact == "price":
        assert [b["person"] for b in said["missing"][0][0]["buys"]] == ["alex", "jo"]
        assert "the price of 1 place from the-weekend can be paid for alex and jo" in words
    if open_fact == "funding":
        assert [b["person"] for b in said["missing"][0][0]["buys"]] == ["jo"]
        assert "within its caps (one from the-weekend for 300.00 USD)" in words


def test_the_same_people_hold_the_room_every_night() -> None:
    """Two people stay each night, but three in all. The room for two would hold all three."""
    file = weekend(
        rooms("the-weekend", "friday", "saturday"),
        stays={"friday": ["alex", "sam"], "saturday": ["sam", "jo"]},
    )
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    # A second room is enough.
    two = weekend(
        rooms("the-weekend", "friday", "saturday", places=2),
        stays={"friday": ["alex", "sam"], "saturday": ["sam", "jo"]},
    )
    found = checked(two)
    assert found.answer is Answer.FEASIBLE
    assert sorted(map(sorted, held(found).values())) == [["alex", "sam"], ["jo"]]


def test_a_room_that_two_hold_on_different_nights_is_still_for_two() -> None:
    """Alex stays on Friday and Jo on Saturday. They hold the one room for two between them."""
    file = weekend(
        rooms("the-weekend", "friday", "saturday", holds=2),
        stays={"friday": ["alex"], "saturday": ["jo"]},
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert held(found) == {("the-weekend", 1): {"alex", "jo"}}


def test_alex_holds_two_rooms_and_shares_each_with_somebody_else() -> None:
    """Sam comes on Friday and Jo on Saturday, and only Alex can pay for a room."""
    stays = {"friday": ["alex", "sam"], "saturday": ["alex", "jo"]}
    budgets = [budget("card", "alex"), EUROS]
    one = weekend(rooms("the-weekend", "friday", "saturday"), stays=stays, budgets=budgets)
    assert checked(one).answer is Answer.INFEASIBLE
    two = weekend(
        rooms("the-weekend", "friday", "saturday", places=2), stays=stays, budgets=budgets
    )
    found = checked(two)
    assert found.answer is Answer.FEASIBLE
    assert sorted(map(sorted, held(found).values())) == [["alex", "jo"], ["alex", "sam"]]
    rooms_taken = {(cover.option, cover.person): cover.place for cover in found.rights}
    assert rooms_taken["friday", "alex"] == rooms_taken["friday", "sam"]
    assert rooms_taken["saturday", "alex"] == rooms_taken["saturday", "jo"]
    assert rooms_taken["friday", "alex"] != rooms_taken["saturday", "alex"]


def test_two_who_must_not_share_can_hold_two_rooms_together() -> None:
    """Only Alex can pay, and Alex and Jo are not to share a room. Both hold both rooms,
    and on each night each takes another one."""
    file = weekend(
        rooms("the-weekend", "friday", "saturday", places=2),
        stays={"friday": ["alex", "jo"], "saturday": ["alex", "jo"]},
        budgets=[budget("card", "alex"), EUROS],
        wants=[sharing("apart", never=["alex", "jo"])],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert sorted(map(sorted, held(found).values())) == [["alex", "jo"], ["alex", "jo"]]
    for night in ("friday", "saturday"):
        here = {cover.person: cover.place for cover in found.rights if cover.option == night}
        assert here["alex"] != here["jo"]


def test_holding_both_rooms_does_not_mean_staying_together() -> None:
    file = weekend(
        rooms("the-weekend", "friday", "saturday", places=2),
        stays={"friday": ["alex", "jo"], "saturday": ["alex", "jo"]},
        budgets=[budget("card", "alex"), EUROS],
        caps=[cap("card", "600.00 USD")],
        wants=[sharing("apart", never=["alex", "jo"]), must("breakfast", "alex")],
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    words = report.as_text(file, found)
    assert "alex and jo share a place" not in words
    assert "alex and jo hold place 1 from the-weekend" in words
    assert "alex and jo hold place 2 from the-weekend" in words
    assert all(plan.caps[0].to_buy == 6_000_000 for plan in found.plans)


def test_somebody_comes_for_a_night_to_pay_for_the_room_they_share() -> None:
    """Sam stays on Sunday and can pay for no room. Alex can, and comes too, though nothing
    asks Alex to."""
    file = weekend(
        rooms("sunday-rooms", "sunday", holds=2, price="100.00 USD"),
        stays={"sunday": ["sam"]},
        budgets=[budget("card", "alex"), EUROS],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    (sunday,) = [step for step in found.itinerary if step.option == "sunday"]
    assert sunday.persons == ("alex", "sam")


def test_a_want_to_share_puts_two_in_the_same_room_every_night() -> None:
    offers = (rooms("the-weekend", "friday", "saturday", places=2),)
    stays = {"friday": ["alex", "sam", "jo"], "saturday": ["alex", "sam", "jo"]}
    file = weekend(*offers, stays=stays, wants=[sharing("jo-and-alex", "jo", "alex")])
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert sorted(map(sorted, held(found).values())) == [["alex", "jo"], ["sam"]]
    apart = weekend(*offers, stays=stays, wants=[sharing("apart", never=["sam", "alex"])])
    found = checked(apart)
    assert found.answer is Answer.FEASIBLE
    assert not any({"alex", "sam"} <= who for who in held(found).values())


def test_the_purchase_names_everybody_who_holds_the_room() -> None:
    from agloe import report

    file = weekend(
        rooms("the-weekend", "friday", "saturday"),
        stays={"friday": ["alex"], "saturday": ["alex", "jo"]},
    )
    text = report.as_text(file, checked(file))
    assert (
        "! alex still has to buy a right to this and saturday night, from the-weekend, for "
        "300.00 USD a place from card: one place would cover alex and jo." in text
    )
    assert (
        "! alex and jo have a right to this with the place from the-weekend bought for "
        "friday night." in text
    )


# ----------------------- Every way, tried one by one -----------------------


def every_way(file: File) -> bool:
    """Whether some way to give each PERSON a place each night, and to pay, keeps the rules.

    It tries every place for every PERSON on every night: the CONSTRAINTs as the rules word
    them, with no search of the checkers' own. The PERSONs who hold a place are those who
    take it on one of its nights or more. A place holds no more of them than it says. A
    PERSON who holds a place of an OFFER for several nights takes on each of its nights a
    place of such an OFFER that they hold. A BUDGET that lists a PERSON who holds a place
    pays for it, and no cap is passed. Two whom a WANT asks to share take the same place on
    each night that both stay, where an OFFER's places hold several, and two whom it asks
    not to share never take the same one. Those whom a LOCK names stay, and anybody else may
    stay too: to pay for a room they share.
    """
    offers = [fact for fact in file.facts if isinstance(fact, Offer)]
    slots = [(offer, number) for offer in offers for number in range(offer.places)]
    locked = {option.id: set[str]() for option in file.options}
    for each in file.locks:
        locked[each.option].update(each.persons)
    asked = {option.id: file.sharing(option.id) for option in file.options}
    seat: dict[tuple[str, str], int] = {}

    def holders() -> dict[int, set[str]]:
        found: dict[int, set[str]] = {}
        for (_, person), slot in seat.items():
            found.setdefault(slot, set()).add(person)
        return found

    def fits() -> bool:
        members = holders()
        return all(len(who) <= slots[slot][0].holds for slot, who in members.items())

    def keeps(option: str) -> bool:
        together, apart = asked[option]
        here = {person: slot for (night, person), slot in seat.items() if night == option}
        for pair in together:
            if pair <= here.keys() and len({here[person] for person in pair}) > 1:
                return False
        return not any(
            pair <= here.keys() and len({here[person] for person in pair}) == 1 for pair in apart
        )

    def whole() -> bool:
        members = holders()
        for (night, person), slot in seat.items():
            several = [
                other
                for other, who in members.items()
                if person in who
                and len(slots[other][0].options) > 1
                and night in slots[other][0].options
            ]
            if several and slot not in several:
                return False
        spent: dict[str, int] = {}
        for slot, who in members.items():
            price = slots[slot][0].price
            if price is None or not price.amount:
                continue
            payers = [
                each.id
                for each in file.budgets
                if price.currency in each.currencies and set(each.persons) & who
            ]
            if "card" not in payers:
                return False
            spent["card"] = spent.get("card", 0) + price.units
        return all(spent.get(key[0], 0) <= limit.limit.units for key, limit in file.caps.items())

    def go(number: int, needing: list[tuple[str, str]]) -> bool:
        if number == len(needing):
            return whole()
        night, person = needing[number]
        for slot, (offer, _) in enumerate(slots):
            if night not in offer.options:
                continue
            seat[night, person] = slot
            last = number + 1 == len(needing) or needing[number + 1][0] != night
            if fits() and (not last or keeps(night)) and go(number + 1, needing):
                return True
            del seat[night, person]
        return False

    stays = [
        [
            [person for person in PEOPLE if person in locked[option.id] or person in more]
            for size in range(len(PEOPLE) + 1)
            for more in combinations(PEOPLE, size)
            if not locked[option.id].intersection(more)
        ]
        for option in file.options
    ]
    for who in product(*stays):
        needing = [
            (option.id, person)
            for option, here in zip(file.options, who, strict=True)
            for person in here
        ]
        if go(0, needing):
            return True
    return False


def a_weekend(rng: Random) -> File:
    """Three nights at most, three PERSONs, and two or three OFFERs of rooms."""
    stays: dict[str, list[str]] = {}
    for night in NIGHTS:
        who = [person for person in PEOPLE if rng.random() < 0.6]
        if who:
            stays[night] = who
    if not stays:
        stays["saturday"] = ["alex"]
    nights = [night for night in NIGHTS if night in stays]
    offers: list[Document] = []
    for number in range(rng.choice([1, 2, 2, 3])):
        start = rng.randrange(len(nights))
        sold = nights[start : start + rng.choice([1, 2, 2])]
        price = rng.choice(["100.00 USD", "200.00 USD", "300.00 USD"])
        holds = rng.choice([1, 2, 2, 3])
        places = rng.choice([1, 1, 2])
        offers.append(rooms(f"rooms-{number}", *sold, places=places, holds=holds, price=price))
    payers = [person for person in PEOPLE if rng.random() < 0.6]
    caps = [cap("card", rng.choice(["300.00 USD", "500.00 USD"]))] if rng.random() < 0.4 else []
    wants: list[Document] = []
    pair = rng.sample(PEOPLE, 2)
    if rng.random() < 0.3:
        wants.append(sharing("together", *pair))
    elif rng.random() < 0.3:
        wants.append(sharing("apart", never=pair))
    return weekend(
        *offers,
        stays=stays,
        budgets=[budget("card", *payers), EUROS],
        caps=caps,
        wants=wants,
    )


@pytest.mark.parametrize("seed", range(80))
def test_the_checkers_find_a_way_whenever_one_exists(seed: int) -> None:
    file = a_weekend(Random(seed))
    found = checked(file)
    assert found.answer in (Answer.FEASIBLE, Answer.INFEASIBLE)
    assert (found.answer is Answer.FEASIBLE) == every_way(file)
    if found.answer is Answer.FEASIBLE:
        sizes = {fact.id: fact.holds for fact in file.facts if isinstance(fact, Offer)}
        assert all(len(who) <= sizes[offer] for (offer, _), who in held(found).items())
        for option in file.options:
            together, apart = file.sharing(option.id)
            here = {
                cover.person: (cover.by, cover.place or cover.person)
                for cover in found.rights
                if cover.option == option.id
            }
            for pair in together:
                if pair <= here.keys():
                    assert len({here[person] for person in pair}) == 1
            for pair in apart:
                if pair <= here.keys():
                    assert len({here[person] for person in pair}) == 2


def test_each_place_of_a_way_is_held_by_somebody_who_takes_it() -> None:
    """The ways are worth trying: some work, and some do not."""
    answers = {checked(a_weekend(Random(seed))).answer for seed in range(12)}
    assert answers == {Answer.FEASIBLE, Answer.INFEASIBLE}


def every_way_to_hold_and_take(
    needing: Mapping[str, Sequence[str]],
    linked: Sequence[Offer],
    choices: Sequence[Sequence[tuple[frozenset[str], ...]]],
) -> list[tuple[dict[str, tuple[frozenset[str], ...]], dict[tuple[str, str], tuple[str, int]]]]:
    """Each choice of who holds the places, and each way to take them, by trying every one, in
    the order of the rules: each PERSON who takes part with no right of their own takes one
    place they hold for that OPTION, and each place held is taken by each of its holders."""
    found: list[
        tuple[dict[str, tuple[frozenset[str], ...]], dict[tuple[str, str], tuple[str, int]]]
    ] = []
    for picked in product(*choices):
        holders = {offer.id: groups for offer, groups in zip(linked, picked, strict=True)}
        candidates = {
            (option, person): [
                (offer.id, number)
                for offer in linked
                if option in offer.options
                for number, group in enumerate(holders[offer.id])
                if person in group
            ]
            for option, persons in needing.items()
            for person in persons
        }
        keys = [key for key, theirs in candidates.items() if theirs]
        held = {
            (offer.id, number, person)
            for offer in linked
            for number, group in enumerate(holders[offer.id])
            for person in group
        }
        for chosen in product(*(candidates[key] for key in keys)):
            taken = dict(zip(keys, chosen, strict=True))
            if {(*place, person) for (_, person), place in taken.items()} == held:
                found.append((holders, taken))
    return found


@pytest.mark.parametrize("seed", range(300))
def test_the_ways_to_hold_and_take_places_are_those_of_trying_every_one(seed: int) -> None:
    """The reference checker leaves out each choice of who holds the places that has no way to
    take them, and finds the same ways in the same order as trying every one."""
    rng = Random(seed)
    persons = ["alex", "sam", "jo"][: rng.randint(1, 3)]
    options = [f"night-{number}" for number in range(rng.randint(2, 5))]
    needing = {option: [person for person in persons if rng.random() < 0.6] for option in options}
    linked = [
        Offer(f"offer-{number}", tuple(rng.sample(options, rng.randint(2, len(options)))), 2)
        for number in range(rng.randint(1, 4))
    ]
    choices: list[list[tuple[frozenset[str], ...]]] = []
    for _ in linked:
        groups = [frozenset(chosen) for size in (1, 2) for chosen in combinations(persons, size)]
        ways = [
            tuple(rng.sample(groups, min(len(groups), rng.randint(1, 2))))
            for _ in range(rng.randint(1, 3))
        ]
        choices.append([*ways, ()])
    holdings = reference._holdings  # pyright: ignore[reportPrivateUsage]
    ways_to_take = reference._ways_to_take  # pyright: ignore[reportPrivateUsage]
    found = [
        (holders, taken)
        for holders in holdings(needing, linked, choices)
        for taken in ways_to_take(needing, linked, holders)
    ]
    assert found == every_way_to_hold_and_take(needing, linked, choices)


def test_a_long_stay_sold_only_in_blocks_of_nights_is_checked_at_once() -> None:
    """Alex stays nine nights, and the hotel sells only blocks of two to five nights in a row:
    26 OFFERs, each for several nights. Most ways to choose which of them Alex holds leave a
    block that Alex takes on no night, and the checkers try none of those."""
    nights = [f"night-{number}" for number in range(9)]
    blocks = [
        rooms(f"from-{first}-for-{length}", *nights[first : first + length], holds=1, places=2)
        for length in range(2, 6)
        for first in range(len(nights) - length + 1)
    ]
    file = weekend(*blocks, stays={night: ["alex"] for night in nights}, every_night=nights)
    assert len(blocks) == 26
    assert checked(file).answer is Answer.FEASIBLE
