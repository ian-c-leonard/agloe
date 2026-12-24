"""A report writes its smallest sets as lists only where that says exactly the same.

Alex has dinner in River North, the show, then dessert by the club. Either dinner might serve
deep-dish pizza and either dessert place might have dessert, and nobody knows how long before
the show people must be at the club. So the trip works in four cases: each asks about the
show, one dinner and one dessert.
"""

import json
from collections.abc import Iterator, Sequence
from pathlib import Path
from random import Random
from typing import Any

import pytest

from agloe import compiler, report
from agloe.answers import Answer, Missing, Report
from agloe.file import File, load
from agloe.lists import Lists
from tests.stories import FOUND, Document, before_ways_left, budget, cap, made, needs_right, offer
from tests.test_cross_check import random_trip
from tests.test_offers_for_objects import a_trip_with_offers
from tests.test_offers_that_expire import generated, with_a_cap
from tests.test_where_a_path_ends import checked

MENUS = Path(__file__).parent.parent / "examples" / "a-must" / "depends-on-two-menus.json"


def menus(
    *facts: Document, decisions: Sequence[Document] = (), budgets: Sequence[Document] = ()
) -> File:
    """The FILE of the example, with more FACTs, DECISIONs and BUDGETs."""
    document = json.loads(MENUS.read_text())
    walk_up: set[str] = set()
    if any("needs_right" in each for each in facts):
        walk_up.add("tavern-is-walk-up")
    document["facts"] = [each for each in document["facts"] if each["id"] not in walk_up]
    document["facts"] += facts
    document["decisions"] += [made(each, document["persons"][0]["id"]) for each in decisions]
    if budgets:
        document["budgets"] = list(budgets)
    return load(document)


def text(thing: object) -> str:
    return json.dumps(thing, sort_keys=True)


def every_case(listed: dict[str, Any]) -> list[tuple[list[str], str]]:
    """Every case again from the lists of a report as JSON, each with its plan."""
    cases = [([text(each) for each in listed["all_of"]], listed.get("plan"))]
    for entries in listed["one_from_each"]:
        cases = [
            ([*things, *(text(each) for each in entry["needs"])], entry.get("plan", plan))
            for things, plan in cases
            for entry in entries
        ]
    return sorted((sorted(things), text(plan)) for things, plan in cases)


def not_in_lists(*_: object) -> None:
    """No set is written in lists."""


def as_listed_and_not(
    file: File, found: Report, monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, Any]:
    """The report as JSON, and as it is where no set is written in lists."""
    listed = report.as_json(file, found)
    with monkeypatch.context() as patched:
        patched.setattr(report, "_in_lists", not_in_lists)
        return listed, report.as_json(file, found)


def made_again(
    file: File, monkeypatch: pytest.MonkeyPatch, found: Report | None = None
) -> dict[str, Any]:
    """The lists of the report: every case comes back from them, with its plan, and no other."""
    listed, every = as_listed_and_not(file, found or checked(file), monkeypatch)
    assert "missing" not in listed
    assert "plans" not in listed
    plans = every.get("plans", [None] * len(every["missing"]))
    cases = [
        ([text(each) for each in case], plan)
        for case, plan in zip(every["missing"], plans, strict=True)
    ]
    assert every_case(listed["missing_in_lists"]) == sorted(
        (sorted(things), text(plan)) for things, plan in cases
    )
    return listed["missing_in_lists"]


def test_four_cases_are_what_every_case_holds_and_two_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = menus()
    listed = made_again(file, monkeypatch)
    assert listed["all_of"] == [{"what": "cutoff", "option": "blues-show", "at_most": None}]
    assert [
        [entry["needs"][0]["option"] for entry in each] for each in listed["one_from_each"]
    ] == [
        ["dinner-tavern", "dinner-pub"],
        ["gelato", "diner-pie"],
    ]
    assert before_ways_left(report.as_text(file, checked(file))).splitlines()[2:10] == [
        "The trip works in any of 4 cases. In each, all of these hold, and one entry of each of"
        " the 2 lists below:",
        "  - People need not be at the blues club long before Blues show starts.",
        "List 1, one entry of these 2:",
        "  1. Dinner at the tavern SATISFIES deep-dish pizza.",
        "  2. Dinner at the pub SATISFIES deep-dish pizza.",
        "List 2, one entry of these 2:",
        "  1. Gelato next door SATISFIES dessert after the show.",
        "  2. Pie at the diner SATISFIES dessert after the show.",
    ]


def test_writing_lists_does_not_also_write_each_combination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The four dinners and desserts share a cutoff. Only the five parts need wording."""
    file = menus()
    found = checked(file)
    expected = report.as_text(file, found)
    original = report._case  # pyright: ignore[reportPrivateUsage]

    def part(
        at: File, enough: Sequence[Missing], timed: bool = True, alone: bool | None = None
    ) -> str:
        assert len(enough) == 1, "the report wrote a whole case it would discard"
        return original(at, enough, timed, alone)

    def expand(*_: object) -> None:
        pytest.fail("the report built every combination again just to count them")

    monkeypatch.setattr(report, "_case", part)
    monkeypatch.setattr(Lists, "cases", expand)
    assert report.as_text(file, found) == expected
    assert "in any of 4 cases" in expected


def test_a_plan_goes_with_the_list_that_decides_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dinner at the tavern takes a place bought from an OFFER. Dinner at the pub does not."""
    file = menus(
        needs_right("dinner-tavern"),
        offer("dinner-tavern", 4, price="40.00 USD"),
        decisions=[cap("alex-money", "100.00 USD")],
        budgets=[budget("alex-money", "alex")],
    )
    listed = made_again(file, monkeypatch)
    assert "plan" not in listed
    dinners, desserts = listed["one_from_each"]
    assert [entry["needs"][0]["option"] for entry in dinners] == ["dinner-tavern", "dinner-pub"]
    assert [len(entry["plan"]["buys"]) for entry in dinners] == [1, 0]
    assert all("plan" not in entry for entry in desserts)
    lines = before_ways_left(report.as_text(file, checked(file))).splitlines()
    heading = "List 1, one entry of these 2. Under each is one plan for the cases that take it:"
    assert heading in lines
    under = lines[lines.index(heading) + 2]
    assert under.startswith("     One plan that works then: Alex buys a place from dinner-tavern-")


def test_a_plan_that_is_the_same_in_each_case_comes_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = menus(
        decisions=[cap("alex-money", "100.00 USD")], budgets=[budget("alex-money", "alex")]
    )
    listed = made_again(file, monkeypatch)
    assert listed["plan"]["buys"] == []
    assert all("plan" not in entry for each in listed["one_from_each"] for entry in each)
    lines = before_ways_left(report.as_text(file, checked(file))).splitlines()
    at = lines.index("In each case:")
    assert lines[at + 1].startswith("  One plan that works then: nobody buys a place")


def test_cases_that_are_one_list_and_share_nothing_are_listed_as_they_are() -> None:
    """The show's doors open 10 minutes before it starts, and the gelato bar has dessert."""
    doors = {
        "id": "show-doors",
        "option": "blues-show",
        "arrive_before_start": "PT10M",
        "at": FOUND,
    }
    gelato = {
        "id": "gelato-has-it",
        "option": "gelato",
        "satisfies": {"want": "dessert", "degree": 9},
        "at": FOUND,
    }
    file = menus(doors, gelato)
    listed: Any = report.as_json(file, checked(file))
    assert "missing_in_lists" not in listed
    assert [[each["option"] for each in case] for case in listed["missing"]] == [
        ["dinner-tavern"],
        ["dinner-pub"],
    ]


def random_files() -> Iterator[File]:
    """Random trips: plain ones, ones with OFFERs, OBJECTs and caps, and ones whose OFFERs
    expire in a FILE that states no time now, with a cap, so that each case holds before a
    time and comes with a plan."""
    rng = Random(2027)
    for _ in range(150):
        yield random_trip(rng, 0.3, with_wants=0.5, with_rights=0.5, with_ways=0.3)
    for number in range(60):
        yield a_trip_with_offers(rng, number)
    for file in map(with_a_cap, generated(100, with_now=False, seed=23)):
        if all(each.budget in {pot.id for pot in file.budgets} for each in file.caps.values()):
            yield file


def test_random_reports_in_lists_say_exactly_what_their_cases_say(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Wherever a report writes its cases in lists, every case comes back from them with its
    plan, and in words each thing that every case holds has a line, and each list a heading."""
    written = planned = timed = 0
    for file in random_files():
        found = compiler.check(file)
        if found.answer is not Answer.UNDETERMINED:
            continue
        if "missing_in_lists" not in report.as_json(file, found):
            continue
        listed = made_again(file, monkeypatch, found)
        written += 1
        planned += any("plan" in entry for entry in listed["one_from_each"][0])
        timed += "time" in text(listed)
        words = report.as_text(file, found).splitlines()
        assert sum(line.startswith("  - ") for line in words) == len(listed["all_of"])
        heads = [line for line in words if line.startswith("List ")]
        assert len(heads) == len(listed["one_from_each"])
    assert written > 40
    assert planned > 5
    assert timed > 5
