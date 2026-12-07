"""A time at which an OFFER expires or goes on sale that counts by hours, minutes and seconds
from the start of an OPTION that the FILE does not fix moves with the plan: "seats can be
booked until 24 hours before the boat leaves", where the planners choose which boat to take.
Where the FILE states the time now, the OFFER has expired in each plan that gives it a time no
later than that, so a plan that takes one of its places starts the boat late enough. In a plan
without that OPTION, and in a FILE that states no time now, nothing says that it has
expired."""

import copy
import json
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import File, FileError, Offer, load
from agloe.view import trip as view
from tests.stories import (
    EXAMPLES,
    any_time,
    at,
    booking,
    budget,
    cap,
    cutoff,
    every_right,
    has_object,
    lasts,
    lock,
    moves,
    needs_no_right,
    needs_right,
    needs_right_for,
    now,
    offer,
    refuses_object,
    starts_at,
    stays,
    takes,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_tied_starts import counts, moment
from tests.test_times_of_day import checked, shown

STORY = EXAMPLES / "booked-a-day-ahead"
DAY = 24 * 3600

type Document = dict[str, Any]


def the_boat(**changed: object) -> Document:
    """The river boat leaves at 10:00 am or 3:00 pm on Friday 14 May, or at 10:00 am on Saturday,
    and Sam is LOCKed into it. Its seats can be booked until 24 hours before it leaves, and
    the time now is 2:00 pm on Thursday. ``changed`` leaves out a record with None, or gives a
    FACT other values: a mapping of what it states instead."""
    path = STORY / "the-afternoon-boat.json"
    document = cast("Document", json.loads(path.read_text()))
    for key in ("facts", "decisions"):
        kept: list[Document] = []
        for each in document[key]:
            said = changed.get(each["id"], {})
            if said is None:
                continue
            merged = {**each, **cast("Document", said)}
            kept.append({key: value for key, value in merged.items() if value is not None})
        document[key] = kept
    return document


def seats(expires: object, **more: object) -> Document:
    """The OFFER of seats, which expires at this time instead."""
    stated = {"options": ["boat"], "places": 10, **more}
    if expires is not None:
        stated["expires"] = expires
    stated["prices"] = [{"amount": "25.00", "currency": "USD"}]
    return {"offer": stated}


def adding(document: Document, *facts: Document) -> Document:
    """The same FILE with these FACTs added before the one that states the time now."""
    changed = copy.deepcopy(document)
    changed["facts"] = [*changed["facts"][:-1], *facts, changed["facts"][-1]]
    return changed


def the_seats(file: File) -> Offer:
    """The OFFER of seats on the boat."""
    return next(f for f in file.facts if isinstance(f, Offer) and f.id == "boat-seats")


# Which times of an OFFER move with the plan.


def test_an_expiry_counted_by_hours_from_a_start_the_plan_times_moves_with_it() -> None:
    file = load(the_boat())
    (found,) = file.moving_offers
    assert (found.id, found.expires, found.expires_moves) == ("boat-seats", None, ("boat", -DAY))
    assert found.expires_counted == counts("PT24H", "before", "start", "boat")
    assert (found.opens, found.opens_moves) == (None, None)


@pytest.mark.parametrize(
    ("expires", "moving"),
    [
        ({"length": "P1D", "before": "start", "of": "boat"}, None),
        ({"length": "PT1H", "before": "end", "of": "boat"}, ("boat", 1800)),
        ({"length": "PT0S", "after": "start", "of": "boat"}, ("boat", 0)),
    ],
    ids=["a day", "from the end", "at the start"],
)
def test_which_expiries_move(expires: Document, moving: tuple[str, int] | None) -> None:
    """A day counts on the clock, so nobody knows that time yet. The boat takes an hour and a
    half, so an hour before it gets back is half an hour after it leaves."""
    file = load(the_boat(**{"boat-seats": seats(expires)}))
    stated = the_seats(file)
    assert stated.expires_moves == moving
    assert file.moving_offers == (() if moving is None else (stated,))


def test_an_expiry_counted_from_a_fixed_start_is_fixed() -> None:
    boat = {"starts_within": None, "starts_at": at(15, day=14)}
    file = load(the_boat(**{"boat-times": boat}))
    stated = the_seats(file)
    assert (stated.expires, file.moving_offers) == (moment(15, day=13), ())


def test_when_an_offer_goes_on_sale_moves_too() -> None:
    later = {"length": "PT48H", "before": "start", "of": "boat"}
    file = load(the_boat(**{"boat-seats": seats(None, opens=later)}))
    stated = the_seats(file)
    assert stated.opens_moves == ("boat", -2 * DAY)
    assert file.moving_offers == ()


def test_leaving_out_the_length_stops_an_expiry_from_the_end_moving() -> None:
    expires = {"length": "PT1H", "before": "end", "of": "boat"}
    file = load(the_boat(**{"boat-seats": seats(expires)}))
    assert file.moving_offers
    assert file.without("boat-length").moving_offers == ()


# What the plan does.


def test_sam_takes_the_afternoon_boat_since_the_morning_seats_are_gone() -> None:
    found = checked(load(the_boat()))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("boat", "14 15:00")]
    assert "today" in found.relies_on


def test_a_seat_bought_already_lets_sam_take_the_morning_boat() -> None:
    document = adding(the_boat(), booking("boat", "sam", id="sams-seat"))
    found = checked(load(document))
    assert shown(found) == [("boat", "14 10:00")]
    assert "today" not in found.relies_on


def test_with_no_time_now_nothing_says_that_the_seats_have_gone() -> None:
    found = checked(load(the_boat(today=None)))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("boat", "14 10:00")]


def test_too_late_for_any_boat_is_infeasible_and_the_time_now_is_in_the_conflict() -> None:
    late = {"now": at(16, day=14), "at": at(16, day=14)}
    found = checked(load(the_boat(today=late)))
    assert found.answer is Answer.INFEASIBLE
    assert "today" in found.conflict
    assert "boat-seats" in found.conflict


def test_an_expiry_counted_from_an_option_outside_the_plan_says_nothing() -> None:
    """The seats expire an hour before the picnic, and nobody goes on the picnic: nothing says
    that they have expired."""
    document = the_boat(
        **{"boat-seats": seats({"length": "PT1H", "before": "start", "of": "picnic"})}
    )
    document["options"].append(stays("picnic", "dock"))
    document = adding(document, any_time("picnic"), needs_no_right("picnic"))
    found = checked(load(document))
    assert shown(found) == [("boat", "14 10:00")]
    assert "today" not in found.relies_on


def test_a_later_boat_where_the_seats_are_shared() -> None:
    document = the_boat(
        **{"boat-seats": seats({"length": "PT24H", "before": "start", "of": "boat"}, holds=2)}
    )
    document["persons"].append({"id": "alex", "name": "Alex"})
    document["budgets"][0]["persons"].append("alex")
    document["decisions"][0]["persons"] = ["sam", "alex"]
    found = checked(load(document))
    assert shown(found) == [("boat", "14 15:00")]


def test_a_later_boat_where_a_cap_counts_the_seats() -> None:
    document = the_boat()
    document["decisions"].append(
        {**cap("sams-money", "30.00 USD"), "by": "sam", "at": at(9, day=10)}
    )
    found = checked(load(document))
    assert shown(found) == [("boat", "14 15:00")]


def test_a_later_boat_where_one_place_is_for_the_boat_and_lunch() -> None:
    document = the_boat(
        **{
            "boat-seats": seats(
                {"length": "PT24H", "before": "start", "of": "boat"}, options=["boat", "lunch"]
            )
        }
    )
    document["options"].append(stays("lunch", "dock"))
    document = adding(document, any_time("lunch"), lasts("lunch", "PT1H"), needs_right("lunch"))
    document["decisions"].append({**lock("lunch", "sam"), "by": "sam", "at": at(9, day=10)})
    document["facts"] = [each for each in document["facts"] if each["id"] != "only-these-seats"]
    document = adding(
        document, every_right("boat", "boat-seats"), every_right("lunch", "boat-seats")
    )
    found = checked(load(document))
    assert ("boat", "14 15:00") in shown(found)


def test_a_later_boat_where_the_seat_is_for_a_bike() -> None:
    """Sam's bike needs a place of its own on the boat, and those places can be booked until
    24 hours before the boat leaves too. Sam has a seat already."""
    bikes = {"length": "PT24H", "before": "start", "of": "boat"}
    document = adding(
        the_boat(),
        booking("boat", "sam", id="sams-seat"),
        has_object("sam", "bike"),
        needs_right_for("boat", "bike"),
        refuses_object("boat", "bike", refused=False),
        {**offer("boat", 2, id="bike-places", objects=["bike"], expires=bikes, price="5.00 USD")},
    )
    document["objects"] = [{"id": "bike", "name": "the bike"}]
    document["budgets"][0]["objects"] = ["bike"]
    found = checked(load(document))
    assert shown(found) == [("boat", "14 15:00")]


# What the report says.


def test_the_deadline_moves_with_the_plan() -> None:
    file = load(the_boat())
    words = report.as_text(file, checked(file))
    assert "DEADLINEs whose time moves with the plan: each plan gives it.\n" in words
    assert (
        "  24 h before River boat tour starts: boat-seats, the OFFER for River boat tour" in words
    )
    assert "not known yet" not in words
    (deadline,) = cast("list[Document]", report.as_json(file, checked(file))["deadlines"])
    assert (deadline["at"], deadline["moves"], deadline["kind"]) == (None, True, "expiry")


def test_the_page_says_how_long_before_the_boat_the_seats_can_be_bought() -> None:
    file = load(the_boat())
    sent = view.shown(file, checked(file))
    said = json.dumps(sent)
    assert "24 h before River boat tour starts" in said
    assert "not known yet" not in said


# Both checkers agree.


def _a_trip(rng: Random) -> Document:
    count = rng.randint(2, 3)
    names = [f"o{number}" for number in range(count)]
    options = [stays(name, "a") if rng.random() < 0.5 else moves(name, "a", "b") for name in names]
    facts: list[Document] = []
    for name in names:
        if rng.random() < 0.85:
            facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])))
        kind = rng.random()
        if kind < 0.25:
            facts.append(starts_at(name, rng.randint(8, 18)))
        elif kind < 0.6:
            first = rng.randint(8, 16)
            facts.append(within(name, window(at(first), at(first + rng.randint(0, 3)))))
        elif kind < 0.9:
            facts.append(any_time(name))
    for name in names:
        if rng.random() >= 0.6:
            facts.append(needs_no_right(name))
            continue
        facts.append(needs_right(name))
        offered = rng.randint(1, 2)
        for number in range(offered):
            side = rng.choice(["before", "after"])
            length = rng.choice(["PT0S", "PT30M", "PT1H", "PT3H"])
            expires = rng.choice(
                [
                    {"length": length, side: rng.choice(["start", "end"]), "of": rng.choice(names)},
                    {"length": length, "before": "start", "of": name},
                    at(rng.randint(6, 18)),
                    None,
                ]
            )
            price = rng.choice(["10.00 USD", "0.00 USD", "30.00 USD"])
            places, holds = rng.randint(1, 2), rng.choice([1, 1, 2])
            id = f"{name}-offer-{number}"
            facts.append(offer(name, places, id=id, expires=expires, holds=holds, price=price))
        if rng.random() < 0.3:
            facts.append(booking(name, rng.choice(["alex", "sam"]), id=f"{name}-booking"))
        if rng.random() < 0.6:
            facts.append(
                every_right(name, *(f"{name}-offer-{number}" for number in range(offered)))
            )
    if rng.random() < 0.85:
        facts.append(now(rng.randint(5, 17), rng.choice([0, 30])))
    decisions = [
        lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
        for name in names
        if rng.random() < 0.6
    ]
    if rng.random() < 0.3:
        decisions.append(cap("money", rng.choice(["10.00 USD", "30.00 USD", "50.00 USD"])))
    facts += [takes("walk", "PT20M"), *(cutoff(name, "PT10M") for name in names)]
    ways = [way_between("walk", "a", "b")]
    return trip_document(
        ["alex", "sam"],
        ["a", "b"],
        options,
        facts,
        decisions,
        ways,
        rights=True,
        budgets=[budget("money", "alex", "sam")],
    )


def test_both_checkers_agree_on_offers_whose_expiry_moves() -> None:
    rng = Random(260)
    moving = 0
    for _ in range(40):
        try:
            file = load(_a_trip(rng))
        except FileError:
            continue
        moving += bool(file.moving_offers)
        assert compiler.check(file) == answers.check(file)
    assert moving > 10
