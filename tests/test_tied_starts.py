"""A fixed start that counts by hours, minutes and seconds from the start of an OPTION that the
FILE does not fix moves with the plan: "the shuttle leaves 30 minutes after the boat tour gets
back", where the planners choose when the tour starts. Each plan in which both happen gives
the tied OPTION its start. In a plan without the other OPTION, nobody knows when it starts."""

import json
from pathlib import Path
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import Counted, End, File, Start, Tied, counted, instant, load
from agloe.view import trip as view
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    cutoff,
    ends,
    every,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lock,
    moves,
    satisfies,
    starts_at,
    starts_from,
    stays,
    takes,
    trip,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_limits_each_day import NOBODY_MUST, ONE_A_DAY
from tests.test_times_of_day import checked

STORY = EXAMPLES / "the-shuttle-after-the-tour"


def counts(length: str, side: str, moment: str, option: str) -> Counted:
    days, seconds = counted(length)
    return Counted(length, days, seconds, side == "after", moment, option)


def tied(
    option: str, length: str, side: str, moment: str, of: str, *, end: bool = False
) -> dict[str, Any]:
    """A FACT: the OPTION starts, or with ``end`` ends, so long before or after the start or
    the end of another."""
    key, id = ("ends_at", f"{option}-end") if end else ("starts_at", f"{option}-time")
    stated = {"length": length, side: moment, "of": of}
    return {"id": id, "option": option, key: stated, "at": FOUND}


SHUTTLE = tied("shuttle", "PT30M", "after", "end", "tour")


def tour_and_shuttle(*facts: dict[str, Any], locked: tuple[str, ...] = ("tour", "shuttle")) -> File:
    """Sam takes a boat tour at the dock, which takes 1 h 30 min, and then the shuttle to the
    airport, which takes an hour. These FACTs say the rest."""
    return trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport")],
        [lasts("tour", "PT1H30M"), lasts("shuttle", "PT1H"), *facts],
        [lock(option, "sam") for option in locked],
    )


def moment(hour: int, minute: int = 0, day: int = 15) -> int:
    return instant(at(hour, minute, day))


# Which FACTs move with the plan.


def test_a_start_that_counts_from_the_end_of_one_with_an_exact_length_is_tied() -> None:
    file = tour_and_shuttle(within("tour", window(at(10), at(14))), SHUTTLE)
    stated = Start("shuttle-time", "shuttle", None, counted=counts("PT30M", "after", "end", "tour"))
    assert file.tied == (Tied(stated, "shuttle", "tour", 2 * 3600),)
    assert (file.untimed, file.start("shuttle")) == ((), None)


def test_a_start_that_counts_from_a_start_is_tied() -> None:
    file = tour_and_shuttle(any_time("tour"), tied("shuttle", "PT2H", "after", "start", "tour"))
    assert [(each.option, each.to, each.seconds) for each in file.tied] == [
        ("shuttle", "tour", 7200)
    ]


def test_a_fixed_end_ties_the_start_of_an_option_with_an_exact_length() -> None:
    """The shuttle gets in 3 h after the tour starts, and takes an hour: it leaves 2 h after."""
    file = tour_and_shuttle(
        any_time("tour"), tied("shuttle", "PT3H", "after", "start", "tour", end=True)
    )
    (tie,) = file.tied
    assert isinstance(tie.fact, End)
    assert (tie.option, tie.to, tie.seconds) == ("shuttle", "tour", 7200)
    assert file.end("shuttle") is None


@pytest.mark.parametrize(
    "facts",
    [
        # A day counts on the clock of the moment, and the plan gives that moment no clock.
        [any_time("tour"), tied("shuttle", "P1D", "after", "start", "tour")],
        # The tour ends when it ends: nobody knows it before the day, or the plan chooses it.
        [any_time("tour"), lasts_between("tour", "PT1H", "PT2H"), SHUTTLE],
        [any_time("tour"), lasts_as_chosen("tour", "PT1H", "PT2H"), SHUTTLE],
        # A fixed end of an OPTION with a fixed start: its length would move with the plan.
        [
            any_time("tour"),
            tied("shuttle", "PT3H", "after", "start", "tour", end=True),
            starts_at("shuttle", 12),
        ],
    ],
)
def test_other_times_that_count_from_such_a_moment_are_not_known_yet(
    facts: list[dict[str, Any]],
) -> None:
    lengths = {fact["id"] for fact in facts if fact["id"].endswith("-length")}
    file = trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport")],
        [*(lasts(option, "PT1H") for option in ("tour",) if "tour-length" not in lengths), *facts],
        [],
    )
    assert file.tied == ()
    assert len(file.untimed) == 1


def test_a_start_of_an_option_with_a_fixed_end_is_not_known_yet() -> None:
    file = trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport")],
        [lasts("tour", "PT1H"), any_time("tour"), SHUTTLE, ends("shuttle", 17)],
        [],
    )
    assert file.tied == ()
    assert [each.fact.id for each in file.untimed] == ["shuttle-time"]


# The checkers.


def test_the_plan_gives_the_tied_start() -> None:
    """The tour can start from 10 am to 2 pm, and the flight leaves the airport at 5 pm:
    the shuttle has to be there by then."""
    file = tour_and_shuttle(
        within("tour", window(at(10), at(14))),
        SHUTTLE,
        locked=("tour", "shuttle"),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    tour, shuttle = found.itinerary
    assert shuttle.start == tour.start + 2 * 3600
    assert "shuttle-time" in found.relies_on


def test_the_example_shows_the_tour_as_late_as_it_can_be() -> None:
    file = load(json_of(STORY / "works.json"))
    found = checked(file)
    starts = {step.option: step.start for step in found.itinerary}
    assert (starts["boat-tour"], starts["shuttle"]) == (moment(13, 15), moment(15, 15))


def test_a_conflict_names_the_tie() -> None:
    file = load(json_of(STORY / "cannot-work.json"))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "shuttle-time" in found.conflict
    assert "tour-length" in found.conflict
    assert is_one_conflict(file, found.conflict)


def test_a_plan_takes_the_other_option_to_give_the_start() -> None:
    """Only the shuttle is LOCKed: Sam takes the tour too, or nobody knows when it leaves."""
    file = tour_and_shuttle(within("tour", window(at(10), at(14))), SHUTTLE, locked=("shuttle",))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.option for step in found.itinerary] == ["tour", "shuttle"]


def test_without_the_other_option_nobody_knows_the_start() -> None:
    """No FACT says when the tour starts: in the worst case it cannot happen, and so the
    shuttle has no time."""
    file = tour_and_shuttle(SHUTTLE, locked=("shuttle",))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "tour can start at any time" in report.as_text(file, found)


def test_two_people_keep_the_tie_between_them() -> None:
    """Alex takes the tour, and Sam a cab that leaves 15 minutes after the tour starts and
    must reach the airport by 1 pm."""
    file = trip(
        ["alex", "sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("cab", "dock", "airport"), stays("flight", "airport")],
        [
            lasts("tour", "PT1H30M"),
            within("tour", window(at(10), at(14))),
            tied("cab", "PT15M", "after", "start", "tour"),
            lasts("cab", "PT45M"),
            starts_at("flight", 13),
            lasts("flight", "PT2H"),
            cutoff("flight", "PT0S"),
        ],
        [lock("tour", "alex"), lock("cab", "sam"), lock("flight", "sam")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    starts = {step.option: step.start for step in found.itinerary}
    assert starts["cab"] == starts["tour"] + 15 * 60
    assert starts["cab"] + 45 * 60 <= moment(13)


def test_a_tie_holds_through_a_chain() -> None:
    """Breakfast is any time, the walk starts when breakfast ends, and the tour starts 10
    minutes after the walk ends. A fixed lunch at noon follows the tour."""
    file = trip(
        ["sam"],
        ["hotel", "dock"],
        [stays("breakfast", "hotel"), moves("walk", "hotel", "dock"), stays("tour", "dock")],
        [
            any_time("breakfast"),
            lasts("breakfast", "PT45M"),
            tied("walk", "PT0S", "after", "end", "breakfast"),
            lasts("walk", "PT20M"),
            tied("tour", "PT10M", "after", "end", "walk"),
            lasts("tour", "PT1H30M"),
            cutoff("tour", "PT10M"),
        ],
        [lock("breakfast", "sam"), lock("tour", "sam")],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    starts = {step.option: step.start for step in found.itinerary}
    assert starts["walk"] == starts["breakfast"] + 45 * 60
    assert starts["tour"] == starts["walk"] + 30 * 60


@pytest.mark.parametrize(("hours", "answer"), [(2, Answer.INFEASIBLE), (24, Answer.FEASIBLE)])
def test_a_limit_for_each_day_counts_the_tied_start(hours: int, answer: Answer) -> None:
    """Sam has at most one dinner a day. The second dinner is so many hours after the first,
    which can start at any time on the 15th."""
    file = trip(
        ["sam"],
        ["town"],
        [stays("first", "town"), stays("second", "town")],
        [
            within("first", window(at(18), at(21))),
            lasts("first", "PT1H"),
            tied("second", f"PT{hours}H", "after", "start", "first"),
            lasts("second", "PT1H"),
            satisfies("first", "dinner"),
            satisfies("second", "dinner"),
            every("dinner"),
        ],
        [lock("first", "sam"), lock("second", "sam")],
        wants=[NOBODY_MUST, ONE_A_DAY],
    )
    assert checked(file).answer is answer


def test_leaving_out_the_length_of_the_other_unties_the_start() -> None:
    """Taken away, the tour's length is unknown, and so is when it ends."""
    file = tour_and_shuttle(within("tour", window(at(10), at(14))), SHUTTLE)
    left = file.without("tour-length")
    assert (left.tied, [each.fact.id for each in left.untimed]) == ((), ["shuttle-time"])
    assert file.without("shuttle-time").tied == ()


def test_leaving_out_a_fixed_end_ties_the_start() -> None:
    file = trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport")],
        [lasts("tour", "PT1H"), any_time("tour"), SHUTTLE, ends("shuttle", 17)],
        [],
    )
    assert [each.option for each in file.without("shuttle-end").tied] == ["shuttle"]


# The report and the page.


def test_the_report_says_how_the_file_states_the_tied_start() -> None:
    file = load(json_of(STORY / "works.json"))
    assert (
        "  shuttle-time: Hotel shuttle to O'Hare starts 30 min after Architecture boat tour ends"
    ) in report.as_text(file, checked(file)).splitlines()


def test_a_page_is_sent_the_tie() -> None:
    file = load(json_of(STORY / "works.json"))
    sent = view.shown(file, checked(file))
    assert sent is not None
    options = {each["id"]: each for each in cast("list[dict[str, Any]]", sent["options"])}
    assert options["shuttle"]["tied"] == {
        "record": "shuttle-time",
        "ends": False,
        "counted": "30 min after Architecture boat tour ends",
        "of": "boat-tour",
    }
    assert options["shuttle"]["start"] is None
    assert "shuttle-time" in options["shuttle"]["records"]
    assert options["boat-tour"]["tied"] is None


def test_a_tie_limits_a_length_with_no_fixed_time() -> None:
    """Sam looks round the dock, takes a ferry of unknown length to the pier, and meets a
    guide there two hours after the look round starts. Nothing in the FILE is at a fixed time,
    yet the ferry has to take two hours or less."""
    file = trip(
        ["sam"],
        ["dock", "pier"],
        [stays("look", "dock"), moves("ferry", "dock", "pier"), stays("guide", "pier")],
        [
            starts_from("sam", "dock"),
            any_time("look"),
            lasts("look", "PT0S"),
            any_time("ferry"),
            tied("guide", "PT2H", "after", "start", "look"),
            lasts("guide", "PT0S"),
            *(cutoff(option, "PT0S") for option in ("look", "ferry", "guide")),
        ],
        [lock(option, "sam") for option in ("look", "ferry", "guide")],
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if ferry takes 2 h or less." in report.as_text(file, found)


# Both checkers.


def test_both_checkers_agree_at_random() -> None:
    """Two PERSONs and up to four OPTIONs in two PLACEs, each with a fixed start, windows, any
    time or no start, and some tied to another's start or end."""
    rng = Random(4)
    for _ in range(60):
        count = rng.randint(2, 4)
        names = [f"o{number}" for number in range(count)]
        options = [
            stays(name, "a") if rng.random() < 0.5 else moves(name, "a", "b") for name in names
        ]
        facts: list[dict[str, Any]] = []
        for number, name in enumerate(names):
            facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])))
            kind = rng.random()
            others = names[:number] + names[number + 1 :]
            if kind < 0.35 and others:
                length = rng.choice(["PT0S", "PT15M", "PT1H", "PT3H"])
                side = rng.choice(["before", "after"])
                facts.append(
                    tied(name, length, side, rng.choice(["start", "end"]), rng.choice(others))
                )
            elif kind < 0.55:
                facts.append(starts_at(name, rng.randint(8, 18)))
            elif kind < 0.8:
                first = rng.randint(8, 16)
                facts.append(within(name, window(at(first), at(first + rng.randint(0, 3)))))
            elif kind < 0.93:
                facts.append(any_time(name))
        decisions = [
            lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
            for name in names
            if rng.random() < 0.6
        ]
        facts += [takes("walk", "PT20M"), *(cutoff(name, "PT10M") for name in names)]
        document = trip_document(
            ["alex", "sam"], ["a", "b"], options, facts, decisions, [way_between("walk", "a", "b")]
        )
        file = load(document)
        assert compiler.check(file) == answers.check(file)


def json_of(path: Path) -> Any:
    return json.loads(path.read_text())
