"""A place that several PERSONs share: a room for two, a car for five, a taxi for four.

An OFFER says how many PERSONs one place holds. Each PERSON who shares a place has a right from
it, the price is for the place, and a BUDGET that lists one of them pays for it. A WANT to share
says who shares a place with whom, or who shares none with whom.
"""

import json
from collections.abc import Sequence
from decimal import Decimal
from itertools import combinations, product

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, Money, Offer, load
from agloe.reference import (
    itineraries,
    one_way_each,
    shared,
    unknowns,
    with_these_at_best,
    worst_case,
)
from tests.stories import (
    EXAMPLES,
    FOUND,
    Document,
    booking,
    budget,
    cap,
    every_right,
    lasts,
    lock,
    must,
    named,
    needs_right,
    offer,
    starts_at,
    stays,
    trip,
)

PEOPLE = ["alex", "sam", "kim"]
# Every PERSON is listed on a BUDGET, so that the FILE says who pays for each of them. This one
# holds no dollars, so it pays for no room.
EUROS = budget("euros", *PEOPLE, holds=["EUR"])


def rooms(places: int, holds: int, price: str | None = "200.00 USD", id: str = "rooms") -> Document:
    """An OFFER of hotel rooms, each for so many PERSONs."""
    document = offer("hotel", places, id=id, price=price)
    document["offer"]["holds"] = holds
    return document


def sharing(
    id: str, *persons: str, never: Sequence[str] = (), named: Sequence[str] = ()
) -> Document:
    """A WANT to share a place with the PERSONs ``named``: a must for these PERSONs, and a
    must-not for those in ``never``. Without ``named``, it names its holders."""
    document = must(id, *persons, never=never)
    document["itinerary"] = {"shares_with": list(named or (*persons, *never))}
    return document


def night(
    *offers: Document,
    persons: tuple[str, ...] = ("alex", "sam", "kim"),
    budgets: list[Document] | None = None,
    caps: Sequence[Document] = (),
    sold_out: bool = True,
    wants: Sequence[Document] = (),
    more: Sequence[Document] = (),
) -> File:
    """A night at the hotel, with these OFFERs, for these PERSONs LOCKed into it.

    The hotel needs a right. With ``sold_out``, its rights are COMPLETE: only the OFFERs sell
    one, and the BOOKINGs in ``more``.
    """
    facts = [
        starts_at("hotel", 20),
        lasts("hotel", "PT12H"),
        needs_right("hotel"),
        *offers,
        *more,
    ]
    if sold_out:
        facts.append(every_right("hotel", *(each["id"] for each in offers)))
    return trip(
        PEOPLE,
        ["town"],
        [stays("hotel", "town")],
        facts,
        [lock("hotel", *persons), *caps],
        rights=True,
        budgets=budgets,
        wants=wants,
    )


def checked(file: File) -> Report:
    """The reference checker's Report, once the COMPILER has given the same one."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def bought(found: Report) -> list[tuple[str | None, str, int | None, str | None]]:
    """Each PERSON's place in the plan: the PERSON, the OFFER, its number and the BUDGET."""
    return [(cover.person, cover.by, cover.place, cover.budget) for cover in found.rights]


# ------------------------------- What a FILE holds -------------------------------


def test_an_offer_says_how_many_persons_a_place_holds() -> None:
    file = night(rooms(2, 2))
    found = next(fact for fact in file.facts if isinstance(fact, Offer))
    assert (found.places, found.holds, found.price) == (2, 2, Money(Decimal("200.00"), "USD"))
    beds = night(offer("hotel", 3, id="beds"))
    assert next(fact for fact in beds.facts if isinstance(fact, Offer)).holds == 1


def test_an_offer_for_objects_does_not_say_how_many_persons_a_place_holds() -> None:
    document: Document = {
        "persons": named("alex"),
        "places": named("town"),
        "budgets": [],
        "objects": named("bike"),
        "options": [stays("hotel", "town")],
        "ways": [],
        "wants": [],
        "facts": [
            {
                "id": "racks",
                "offer": {"options": ["hotel"], "places": 1, "holds": 2, "for_objects": ["bike"]},
                "at": FOUND,
            }
        ],
        "decisions": [],
    }
    with pytest.raises(FileError) as refused:
        load(document)
    assert str(refused.value) == (
        "/facts/0: an OFFER for OBJECTs does not say how many PERSONs a place holds"
    )


def test_a_place_holds_at_least_one_person() -> None:
    document = rooms(1, 0)
    with pytest.raises(FileError):
        night(document)


# ------------------------------- Who shares a place -------------------------------


def test_two_share_a_room_and_the_third_has_one_of_their_own() -> None:
    found = checked(night(rooms(2, 2)))
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "rooms", 1, "money"),
        ("sam", "rooms", 1, "money"),
        ("kim", "rooms", 2, "money"),
    ]


def test_three_in_one_room_that_holds_three() -> None:
    found = checked(night(rooms(1, 3)))
    assert found.answer is Answer.FEASIBLE
    assert {cover.place for cover in found.rights} == {1}


def test_a_room_for_two_cannot_hold_three() -> None:
    file = night(rooms(1, 2))
    assert checked(file).answer is Answer.INFEASIBLE
    world = worst_case(file)
    seats, held = shared(file, world, "hotel", PEOPLE)
    assert seats == {"alex": ("rooms", 1), "sam": ("rooms", 1)}
    assert held == 2


def test_the_price_is_for_the_place() -> None:
    """Two rooms at 200 cost 400, whether three or four PERSONs share them."""
    within = night(rooms(2, 2), caps=[cap("money", "400.00 USD")])
    assert checked(within).answer is Answer.FEASIBLE
    over = night(rooms(2, 2), caps=[cap("money", "399.99 USD")])
    assert checked(over).answer is Answer.INFEASIBLE
    one_room = night(rooms(1, 3), caps=[cap("money", "200.00 USD")])
    assert checked(one_room).answer is Answer.FEASIBLE


def test_a_person_whom_no_budget_lists_joins_a_place_that_another_pays_for() -> None:
    """Only Alex's BUDGET lists anybody. Sam and Kim share Alex's room for nothing more."""
    file = night(rooms(1, 3), budgets=[budget("alex-card", "alex"), EUROS])
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "rooms", 1, "alex-card"),
        ("sam", "rooms", 1, "alex-card"),
        ("kim", "rooms", 1, "alex-card"),
    ]


def test_a_budget_pays_for_a_place_where_it_lists_somebody_who_comes_later() -> None:
    """Kim comes last in the FILE, and only Kim's BUDGET lists anybody. Alex starts the room."""
    file = night(rooms(1, 3), budgets=[budget("kim-card", "kim"), EUROS])
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "rooms", 1, "kim-card"),
        ("sam", "rooms", 1, "kim-card"),
        ("kim", "rooms", 1, "kim-card"),
    ]


def test_a_parents_budget_pays_for_the_childrens_room() -> None:
    """The parents' BUDGET lists the children. Alex, a parent, is in another room."""
    file = night(
        rooms(1, 1, id="parents-room"),
        rooms(1, 2, id="kids-room"),
        budgets=[budget("parents", "alex", "sam", "kim")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "parents-room", None, "parents"),
        ("sam", "kids-room", 1, "parents"),
        ("kim", "kids-room", 1, "parents"),
    ]


def test_a_room_that_nobody_in_it_can_pay_for_is_not_paid() -> None:
    """Only Alex's BUDGET pays, and Alex's room holds two. Kim's room has nobody to pay for it."""
    file = night(rooms(2, 2), budgets=[budget("alex-card", "alex"), EUROS])
    assert checked(file).answer is Answer.INFEASIBLE
    seats, held = shared(file, worst_case(file), "hotel", PEOPLE)
    assert (seats, held) == ({"alex": ("rooms", 1), "sam": ("rooms", 1)}, 2)


def test_two_offers_and_the_cheaper_one_is_shared() -> None:
    """A twin at 150 for two and a single at 120. Within a cap of 270, Alex and Sam share."""
    file = night(
        rooms(1, 2, price="150.00 USD", id="twin"),
        rooms(1, 1, price="120.00 USD", id="single"),
        caps=[cap("money", "270.00 USD")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "twin", 1, "money"),
        ("sam", "twin", 1, "money"),
        ("kim", "single", None, "money"),
    ]


def conditional(file: File) -> Document:
    """The purchases as a reader of JSON sees them."""
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    return json.loads(json.dumps(report.as_json(file, found)))


@pytest.mark.parametrize("other", ["sam", "kim"])
def test_count_the_places_in_a_conditional_plan(other: str) -> None:
    """Breakfast is open. The price alone cannot tell who shares with Alex."""
    file = night(
        rooms(2, 2),
        caps=[cap("money", "450.00 USD")],
        wants=[must("breakfast", "sam"), sharing("pair", "alex", other)],
    )
    (plan,) = conditional(file)["plans"]
    assert [(b["person"], b["place_number"]) for b in plan["buys"]] == [
        (person, 1 if person in ("alex", other) else 2) for person in PEOPLE
    ]
    assert plan["caps"][0]["to_buy"] == "400.00"


def test_a_shared_room_can_be_paid_for_by_one_guest() -> None:
    """Only Alex can pay in dollars. The unknown price is per room."""
    pair = ("alex", "sam")

    def hotel(price: str | None) -> File:
        return night(
            rooms(1, 2, price),
            persons=pair,
            budgets=[budget("money", "alex"), EUROS],
            caps=[cap("money", "200.00 USD")],
        )

    file = hotel(None)
    said = conditional(file)
    assert [b["place_number"] for b in said["missing"][0][0]["buys"]] == [1, 1]
    assert [b["place_number"] for b in said["plans"][0]["buys"]] == [1, 1]
    words = report.as_text(file, checked(file))
    assert "the price of 1 place from rooms can be paid for alex and sam" in words
    assert "can each pay" not in words
    assert checked(hotel("200.00 USD")).answer is Answer.FEASIBLE
    assert checked(hotel("200.01 USD")).answer is Answer.INFEASIBLE


def test_the_hotel_quotes_the_same_price_for_both_rooms() -> None:
    story = EXAMPLES / "rooms-to-share" / "how-much-for-both-rooms.json"
    doc = json.loads(story.read_bytes())
    (offer,) = [fact["offer"] for fact in doc["facts"] if fact["id"] == "rooms"]
    for price, answer in [("225.00", Answer.FEASIBLE), ("225.01", Answer.INFEASIBLE)]:
        offer["prices"] = [{"amount": price, "currency": "USD"}]
        assert checked(load(doc)).answer is answer


def test_repeat_numbers_in_different_offers_are_different_purchases() -> None:
    file = night(
        rooms(1, 2, id="twin"),
        rooms(1, 2, id="another"),
        caps=[cap("money", "450.00 USD")],
        wants=[must("breakfast", "sam")],
    )
    (plan,) = conditional(file)["plans"]
    assert [(b["offer"], b["place_number"]) for b in plan["buys"]] == [
        ("twin", 1),
        ("twin", 1),
        ("another", 1),
    ]
    assert plan["caps"][0]["to_buy"] == "400.00"


def test_without_a_complete_set_a_full_room_leaves_the_trip_undetermined() -> None:
    """A room for two is left. One more right for any one of the three is enough."""
    file = night(rooms(1, 2), sold_out=False)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[need.unknown.person for need in case] for case in found.missing] == [
        ["alex"],
        ["sam"],
        ["kim"],
    ]
    assert file.places_on_offer("hotel") == 2


# ------------------------------- Who shares with whom -------------------------------


def test_a_want_to_share_names_persons_of_the_file() -> None:
    with pytest.raises(FileError) as refused:
        night(rooms(2, 2), wants=[sharing("pair", "alex", named=["alex", "jo"])])
    assert "jo" in str(refused.value)


def test_a_want_to_share_can_be_a_must_not() -> None:
    file = night(rooms(2, 2), wants=[sharing("apart", never=["kim"], named=["alex"])])
    (want,) = file.wants
    assert (want.must_nots, want.shares_with, want.delivered) == (("kim",), ("alex",), False)
    assert want.sharing() == (frozenset(), frozenset({frozenset({"kim", "alex"})}))
    ending = must("ending", never=["kim"])
    ending["itinerary"] = {"ends_at": "town"}
    with pytest.raises(FileError):
        night(rooms(2, 2), wants=[ending])


def test_alex_and_kim_share_where_alex_would_share_with_sam() -> None:
    found = checked(night(rooms(2, 2), wants=[sharing("pair", "alex", "kim")]))
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "rooms", 1, "money"),
        ("sam", "rooms", 2, "money"),
        ("kim", "rooms", 1, "money"),
    ]


def test_one_must_share_is_enough_for_two() -> None:
    """The WANT is a must for Kim alone: Kim shares with Alex, and Alex does not mind."""
    found = checked(night(rooms(2, 2), wants=[sharing("pair", "kim", named=["alex"])]))
    assert [cover.place for cover in found.rights] == [1, 2, 1]


def test_a_must_not_keeps_two_apart() -> None:
    found = checked(night(rooms(2, 2), wants=[sharing("apart", never=["sam"], named=["alex"])]))
    assert found.answer is Answer.FEASIBLE
    assert [cover.place for cover in found.rights] == [1, 2, 1]
    file = night(rooms(1, 3), wants=[sharing("apart", never=["kim"], named=["alex"])])
    assert checked(file).answer is Answer.INFEASIBLE


def test_three_who_must_share_cannot_share_a_room_for_two() -> None:
    file = night(
        rooms(1, 2, id="twin"),
        rooms(3, 1, id="single"),
        wants=[sharing("all", "alex", "sam", "kim")],
    )
    assert checked(file).answer is Answer.INFEASIBLE
    two = night(
        rooms(1, 2, id="twin"),
        rooms(3, 1, id="single"),
        wants=[sharing("pair", "alex", "kim")],
    )
    found = checked(two)
    assert bought(found) == [
        ("alex", "twin", 1, "money"),
        ("sam", "single", None, "money"),
        ("kim", "twin", 1, "money"),
    ]


def test_a_must_to_share_asks_nothing_where_no_place_holds_two() -> None:
    """Every place holds one PERSON, so nobody can share one, and the WANT asks nothing."""
    file = night(rooms(3, 1), wants=[sharing("pair", "alex", "sam")])
    assert checked(file).answer is Answer.FEASIBLE


def test_a_must_to_share_asks_nothing_of_a_person_with_a_booking() -> None:
    """Alex has a BOOKING of their own. Sam and Kim share the room on OFFER."""
    file = night(
        rooms(1, 2),
        wants=[sharing("pair", "alex", "sam")],
        more=[booking("hotel", "alex", id="alex-room")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert bought(found) == [
        ("alex", "alex-room", None, None),
        ("sam", "rooms", 1, "money"),
        ("kim", "rooms", 1, "money"),
    ]


def test_a_must_to_share_is_broken_where_no_place_for_two_can_be_paid_for() -> None:
    """The twin rooms are priced in pounds, which no BUDGET holds. The singles can be paid."""
    offers = (rooms(1, 2, price="150.00 GBP", id="twin"), rooms(3, 1, id="single"))
    assert checked(night(*offers)).answer is Answer.FEASIBLE
    file = night(*offers, wants=[sharing("pair", "alex", "sam")])
    assert checked(file).answer is Answer.INFEASIBLE


# ------------------------------- Against every choice -------------------------------


@pytest.mark.parametrize(
    ("offers", "wants"),
    [
        ([rooms(1, 2)], []),
        ([rooms(1, 1)], []),
        ([rooms(2, 1)], []),
        # Nobody can pay for the single room, so it serves nobody.
        ([rooms(1, 2, id="twin"), rooms(1, 1, price="150.00 GBP", id="single")], []),
        # Kim does not share with Alex, so a right for Sam is not enough.
        ([rooms(1, 3)], [sharing("apart", never=["kim"], named=["alex"])]),
        # All three must share, and a room holds two: one of them has to have another right.
        ([rooms(1, 2), rooms(1, 1, id="single")], [sharing("all", "alex", "sam", "kim")]),
    ],
)
def test_the_rights_a_report_asks_for_are_the_fewest_that_are_enough(
    offers: list[Document], wants: list[Document]
) -> None:
    """The FILE does not list every right. The report asks for as few more as are enough.

    A slow search of every set of unknown FACTs finds the same sets, in the same order.
    """
    file = night(*offers, sold_out=False, wants=wants)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    every = unknowns(file)
    enough = [
        some
        for size in range(1, len(every) + 1)
        for some in combinations(every, size)
        if one_way_each(some) and itineraries(file, with_these_at_best(file, some))
    ]
    least = min(len(some) for some in enough)
    asked = [[need.unknown for need in case] for case in found.missing]
    assert asked == [list(some) for some in enough if len(some) == least]


def every_sharing(file: File) -> bool:
    """Whether some way to put the PERSONs into places, and to pay for them, works.

    It tries every place for every PERSON, and every BUDGET for every place: the CONSTRAINTs as
    the rules word them, with no search of the reference checker's own. Two PERSONs whom a
    WANT asks to share take the same place where an OFFER's places hold several, and two whom
    it asks not to share take different places.
    """
    world = worst_case(file)
    offers = [each for each in file.offers("hotel")]
    slots = [(each, number) for each in offers for number in range(each.places)]
    together: set[frozenset[str]] = {pair for want in file.wants for pair in want.sharing()[0]}
    apart: set[frozenset[str]] = {pair for want in file.wants for pair in want.sharing()[1]}
    if not any(each.holds > 1 for each in offers):
        together = set()
    for seating in product(range(len(slots)), repeat=len(PEOPLE)):
        members: dict[int, list[str]] = {}
        for person, slot in zip(PEOPLE, seating, strict=True):
            members.setdefault(slot, []).append(person)
        if any(len(who) > slots[slot][0].holds for slot, who in members.items()):
            continue
        seat = dict(zip(PEOPLE, seating, strict=True))
        if any(len({seat[person] for person in pair}) > 1 for pair in together):
            continue
        if any(len({seat[person] for person in pair}) < 2 for pair in apart):
            continue
        payers: list[list[str | None]] = []
        for slot, who in members.items():
            place = slots[slot][0]
            price = place.price
            if price is None or not price.amount:
                payers.append([None])
                continue
            payers.append(
                [
                    b.id
                    for b in file.budgets
                    if price.currency in b.currencies and set(b.persons) & set(who)
                ]
            )
        for chosen in product(*payers):
            spent: dict[tuple[str, str], int] = {}
            for (slot, _), payer in zip(members.items(), chosen, strict=True):
                price = slots[slot][0].price
                if payer is not None and price is not None:
                    key = (payer, price.currency)
                    spent[key] = spent.get(key, 0) + price.units
            if all(
                spent.get(key, 0) + (world.spent.get(key, 0) or 0) <= each.limit.units
                for key, each in file.caps.items()
            ):
                return True
    return False


@pytest.mark.parametrize(
    ("holds", "listed", "most"),
    [
        (holds, listed, most)
        for holds in [(1, 1), (2, 1), (2, 2), (3, 1)]
        for listed in [("alex",), ("kim",), ("sam", "kim"), ("alex", "sam", "kim")]
        for most in [None, "200.00 USD", "300.00 USD", "400.00 USD"]
    ],
)
def test_the_reference_checker_finds_a_way_to_share_whenever_one_exists(
    holds: tuple[int, int], listed: tuple[str, ...], most: str | None
) -> None:
    file = night(
        rooms(1, holds[0], price="200.00 USD", id="big"),
        rooms(2, holds[1], price="100.00 USD", id="small"),
        budgets=[budget("card", *listed), EUROS],
        caps=[] if most is None else [cap("card", most)],
    )
    found = checked(file)
    assert (found.answer is Answer.FEASIBLE) == every_sharing(file)
    assert (found.answer is Answer.INFEASIBLE) == (not every_sharing(file))
    if found.answer is Answer.FEASIBLE:
        held: dict[tuple[str, int | str | None], list[str | None]] = {}
        for cover in found.rights:
            held.setdefault((cover.by, cover.place or cover.person), []).append(cover.person)
        sizes = {each.id: each.holds for each in file.offers("hotel")}
        assert all(len(who) <= sizes[offer] for (offer, _), who in held.items())


WANTS_TO_SHARE: list[list[Document]] = [
    [sharing("pair", "alex", "kim")],
    [sharing("apart", never=["sam"], named=["alex"])],
    [sharing("all", "alex", "sam", "kim")],
    [sharing("pair", "kim", named=["alex"]), sharing("apart", never=["sam"], named=["kim"])],
    [sharing("pair", "alex", "sam", never=["kim"])],
]


@pytest.mark.parametrize(
    ("holds", "listed", "most", "wants"),
    [
        (holds, listed, most, wants)
        for holds in [(1, 1), (2, 1), (2, 2), (3, 1)]
        for listed in [("kim",), ("alex", "sam", "kim")]
        for most in [None, "300.00 USD"]
        for wants in range(len(WANTS_TO_SHARE))
    ],
)
def test_the_reference_checker_finds_a_way_to_share_as_the_wants_ask_whenever_one_exists(
    holds: tuple[int, int], listed: tuple[str, ...], most: str | None, wants: int
) -> None:
    file = night(
        rooms(1, holds[0], price="200.00 USD", id="big"),
        rooms(2, holds[1], price="100.00 USD", id="small"),
        budgets=[budget("card", *listed), EUROS],
        caps=[] if most is None else [cap("card", most)],
        wants=WANTS_TO_SHARE[wants],
    )
    found = checked(file)
    assert (found.answer is Answer.FEASIBLE) == every_sharing(file)
    assert (found.answer is Answer.INFEASIBLE) == (not every_sharing(file))
    if found.answer is Answer.FEASIBLE:
        seat = {cover.person: (cover.by, cover.place or cover.person) for cover in found.rights}
        sharing_offers = any(each.holds > 1 for each in file.offers("hotel"))
        for want in file.wants:
            together, apart = want.sharing()
            for pair in together if sharing_offers else ():
                assert len({seat[person] for person in pair}) == 1
            for pair in apart:
                assert len({seat[person] for person in pair}) == 2


def test_an_extra_right_cannot_force_jo_over_her_share_of_the_room() -> None:
    story = EXAMPLES / "rooms-to-share" / "a-third-of-the-room.json"
    doc = json.loads(story.read_bytes())
    doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "no-other-room"]
    file = load(doc)
    assert checked(file).answer is Answer.FEASIBLE
    for count in range(4):
        for additional in combinations(("alex", "sam", "jo"), count):
            extras = [reference.Unknown("another right", "night", person=p) for p in additional]
            world = with_these_at_best(file, extras)
            assert reference.any_works(file, world), additional
            assert compiler.works(file, world), additional

    doc["facts"].extend(
        [
            booking("night", "alex", id="other", paid="10.00 USD", budget="trip-money"),
            every_right("night", "rooms"),
        ]
    )
    booked = load(doc)
    found = checked(booked)
    assert found.answer is Answer.FEASIBLE
    assert [(right.person, right.by) for right in found.rights] == [
        (person, "rooms") for person in ("alex", "sam", "jo")
    ]
    text = report.as_text(booked, found)
    assert "10.00 USD" in text and "200.00 USD" in text
