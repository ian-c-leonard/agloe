"""Wherever the FILE cannot tell whether an OFFER has expired, nobody knows: at best it is open,
and at worst it has expired. That is so where nobody knows yet when it expires, where its
expiry moves with the plan and the FILE states no time now, and in a plan without the OPTION
that its expiry counts from. A case of the report asks that it is open, and says why the FILE
cannot tell. An OFFER that states when it expires, in a FILE that states no time now, is the
same rule: its case says before which time it holds."""

import json
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import FileError, load
from agloe.reference import Unknown
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    budget,
    every_right,
    lasts,
    lock,
    needs_no_right,
    needs_right,
    now,
    offer,
    starts_at,
    stays,
    trip_document,
    window,
    within,
)
from tests.test_moving_offer_times import adding, seats, the_boat
from tests.test_times_of_day import checked, shown

STORY = EXAMPLES / "booked-a-day-ahead"
OPEN = Unknown("open", "boat", about="boat-seats")
A_DAY_BEFORE = {"length": "P1D", "before": "start", "of": "boat"}

type Document = dict[str, Any]


def asked(found: answers.Report) -> list[list[Unknown]]:
    """The unknown FACTs of each case of an UNDETERMINED report."""
    return [[needed.unknown for needed in case] for case in found.missing]


def with_late_seats(document: Document) -> Document:
    """The same FILE with two more seats at 40.00 USD that can be booked until 5:00 pm on
    Thursday 13 May, and no other right."""
    late = offer("boat", 2, id="late-seats", expires=at(17, day=13), price="40.00 USD")
    changed = adding(document, late)
    for fact in changed["facts"]:
        if fact["id"] == "only-these-seats":
            fact["complete"]["offers"] = ["boat-seats", "late-seats"]
    return changed


# Which OFFERs the FILE cannot tell have expired.


@pytest.mark.parametrize(
    ("changed", "listed"),
    [
        ({}, False),
        ({"today": None}, True),
        ({"boat-seats": seats(A_DAY_BEFORE)}, True),
        ({"boat-seats": seats(A_DAY_BEFORE), "today": None}, True),
        ({"boat-seats": seats(at(10, day=13))}, False),
        ({"boat-seats": seats(at(10, day=13)), "today": None}, False),
        ({"boat-seats": seats(None)}, False),
    ],
    ids=[
        "moves, with the time now",
        "moves, with no time now",
        "not known yet",
        "not known yet, with no time now",
        "fixed",
        "fixed, with no time now",
        "no expiry",
    ],
)
def test_which_offers_might_have_expired(changed: dict[str, object], listed: bool) -> None:
    """Where the seats expire 24 hours before the boat and the FILE states the time now, the
    time now tells in every plan that takes a seat: each has the boat. A fixed expiry with no
    time now cuts time into stretches instead."""
    file = load(the_boat(**changed))
    assert (OPEN in reference.unknowns(file)) is listed


def test_the_worst_case_has_every_such_offer_expired_and_the_best_case_none() -> None:
    for changed in ({"today": None}, {"boat-seats": seats(A_DAY_BEFORE)}):
        file = load(the_boat(**changed))
        assert "boat-seats" in reference.worst_case(file).closed
        assert reference.best_case(file).closed == frozenset()


# The report asks that the OFFER is open, and says why.


def test_with_no_time_now_nobody_knows_whether_the_seats_have_gone() -> None:
    file = load(the_boat(today=None))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert asked(found) == [[OPEN]]
    assert (
        "The trip works if boat-seats has not expired (it expires 24 h before River boat tour"
        " starts, and the FILE states no time now).\n"
    ) in report.as_text(file, found)
    (case,) = cast("list[list[Document]]", report.as_json(file, found)["missing"])
    assert case == [
        {
            "what": "open",
            "option": "boat",
            "offer": "boat-seats",
            "why": "no time now",
            "at_most": None,
        }
    ]


def test_the_example_without_the_time_now_is_that_file() -> None:
    stated = json.loads((STORY / "nobody-said-what-day-it-is.json").read_text())
    assert stated == the_boat(today=None)


def test_an_expiry_nobody_knows_yet_is_asked_about_with_what_it_waits_for() -> None:
    file = load(the_boat(**{"boat-seats": seats(A_DAY_BEFORE)}))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert asked(found) == [[OPEN]]
    words = report.as_text(file, found)
    assert (
        "boat-seats has not expired (it expires 1 day before River boat tour starts, not known"
        " yet, since no FACT fixes when River boat tour starts)"
    ) in words
    (case,) = cast("list[list[Document]]", report.as_json(file, found)["missing"])
    assert case[0]["why"] == "not known yet"


def test_a_fixed_expiry_with_no_time_now_is_the_same_rule_in_its_own_words() -> None:
    """With no time now, the seats that expire at 5:00 pm on Thursday can be booked only before
    then, and nobody knows whether those that expire 24 hours before the boat can be booked at
    all: either case is enough."""
    file = load(with_late_seats(the_boat(today=None)))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "late-seats" in reference.worst_case(file).closed
    words = report.as_text(file, found)
    assert "  1. boat-seats has not expired (it expires 24 h before River boat tour starts" in words
    assert "  2. It is before 5:00 pm on Thursday 13 May 2027 (America/Chicago).\n" in words


def test_a_seat_that_still_can_be_booked_needs_nothing_else() -> None:
    """With the time now stated, the seats that expire on Thursday at 5:00 pm can still be
    booked at 2:00 pm, whatever the others do."""
    found = checked(load(with_late_seats(the_boat(**{"boat-seats": seats(A_DAY_BEFORE)}))))
    assert found.answer is Answer.FEASIBLE
    assert [cover.by for cover in found.rights] == ["late-seats"]


def test_another_right_gives_no_number_of_places_that_might_have_expired() -> None:
    file = load(the_boat(**{"only-these-seats": None, "boat-seats": seats(A_DAY_BEFORE)}))
    found = checked(file)
    words = report.as_text(file, found)
    assert (
        "A right to River boat tour is found for Sam, in addition to the places on OFFER." in words
    )


# In a plan without the OPTION that the expiry counts from.


def picnic_seats(*facts: Document) -> Document:
    """The seats on the boat can be booked until an hour before a picnic at the dock, which
    needs no right."""
    document = the_boat(
        **{"boat-seats": seats({"length": "PT1H", "before": "start", "of": "picnic"})}
    )
    document["options"].append(stays("picnic", "dock"))
    return adding(document, needs_no_right("picnic"), *facts)


def test_without_a_time_for_the_picnic_nobody_knows_whether_the_seats_have_gone() -> None:
    file = load(picnic_seats())
    assert OPEN in reference.unknowns(file)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert asked(found) == [[OPEN], [Unknown("start", "picnic")]]
    words = report.as_text(file, found)
    assert (
        "  1. boat-seats, whose expiry counts from an OPTION outside the plan, has not expired.\n"
        in (words)
    )
    assert words.count("whose expiry counts from an OPTION outside the plan") == 1
    (case, _) = cast("list[list[Document]]", report.as_json(file, found)["missing"])
    assert case[0]["why"] == "outside the plan"


def test_with_a_time_for_the_picnic_sam_goes_on_it() -> None:
    found = checked(load(picnic_seats(any_time("picnic"))))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("boat", "14 10:00"), ("picnic", "14 11:30")]
    assert "today" in found.relies_on


def test_a_picnic_too_early_leaves_the_seats_gone() -> None:
    """The picnic is at noon on Thursday, so the seats could be booked until 11:00 am: the time
    now is later."""
    noon = {"id": "picnic-time", "option": "picnic", "starts_at": at(12, day=13), "at": FOUND}
    found = checked(load(picnic_seats(noon)))
    assert found.answer is Answer.INFEASIBLE
    assert "today" in found.conflict


# Both checkers agree.


def an_expiry(rng: Random, names: list[str], name: str) -> str | Document | None:
    """When an OFFER expires: fixed, counted by hours or by days from an OPTION, or never."""
    side = rng.choice(["before", "after"])
    length = rng.choice(["PT0S", "PT1H", "PT3H", "P1D"])
    return rng.choice(
        [
            {"length": length, side: rng.choice(["start", "end"]), "of": rng.choice(names)},
            {"length": rng.choice(["PT1H", "PT24H"]), "before": "start", "of": name},
            at(rng.randint(6, 18), day=rng.choice([14, 15])),
            None,
        ]
    )


def _a_trip(rng: Random) -> Document:
    count = rng.randint(2, 3)
    names = [f"o{number}" for number in range(count)]
    options = [stays(name, rng.choice(["a", "b"])) for name in names]
    facts: list[Document] = []
    for name in names:
        if rng.random() < 0.85:
            facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H"])))
        kind = rng.random()
        if kind < 0.25:
            facts.append(starts_at(name, rng.randint(8, 18)))
        elif kind < 0.65:
            first = rng.randint(8, 16)
            facts.append(within(name, window(at(first), at(first + 2))))
        elif kind < 0.9:
            facts.append(any_time(name))
    for name in names:
        if rng.random() < 0.3:
            facts.append(needs_no_right(name))
            continue
        facts.append(needs_right(name))
        offered = rng.randint(1, 2)
        for number in range(offered):
            expires = an_expiry(rng, names, name)
            id = f"{name}-offer-{number}"
            price = rng.choice(["0.00 USD", "10.00 USD"])
            facts.append(offer(name, rng.randint(1, 2), id=id, expires=expires, price=price))
        if rng.random() < 0.6:
            facts.append(
                every_right(name, *(f"{name}-offer-{number}" for number in range(offered)))
            )
    if rng.random() < 0.5:
        facts.append(now(rng.randint(5, 17), day=rng.choice([14, 15])))
    decisions = [
        lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
        for name in names
        if rng.random() < 0.6
    ]
    return trip_document(
        ["alex", "sam"],
        ["a", "b"],
        options,
        facts,
        decisions,
        [],
        rights=True,
        budgets=[budget("money", "alex", "sam")],
    )


def test_both_checkers_agree_where_an_offer_might_have_expired() -> None:
    rng = Random(270)
    asking = 0
    for _ in range(40):
        try:
            file = load(_a_trip(rng))
        except FileError:
            continue
        asking += any(each.what == "open" for each in reference.unknowns(file))
        assert compiler.check(file) == answers.check(file)
    assert asking > 10
