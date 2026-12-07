"""A time of a window that counts by hours, minutes and seconds from the start of an OPTION that
the FILE does not fix moves with the plan: "the shuttle leaves between 15 minutes and an hour
after the boat tour gets back", where the planners choose when the tour starts. Each plan in
which both happen gives that time. In a plan without the other OPTION, nobody knows it: at
worst the window holds nothing, and at best that time sets no limit."""

import json
from pathlib import Path
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import File, FileError, Window, instant, load
from agloe.view import trip as view
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    cutoff,
    lasts,
    lasts_between,
    lock,
    moves,
    starts_at,
    starts_from,
    stays,
    takes,
    trip,
    trip_document,
    trip_ends,
    trip_starts,
    way_between,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_tied_starts import counts, moment
from tests.test_times_of_day import checked

STORY = EXAMPLES / "the-shuttle-after-the-tour"

TOUR = 90 * 60  # how long the tour takes


def after(length: str, moment: str, of: str = "tour") -> dict[str, str]:
    return {"length": length, "after": moment, "of": of}


def shuttle_within(*windows: dict[str, Any]) -> dict[str, Any]:
    """A FACT: the shuttle leaves inside one of these windows."""
    return {"id": "shuttle-time", "option": "shuttle", "starts_within": list(windows), "at": FOUND}


WITHIN_THE_HOUR = shuttle_within(
    {"earliest_start": after("PT15M", "end"), "latest_start": after("PT1H", "end")}
)


def shuttle_after_tour(
    *facts: dict[str, Any],
    locked: tuple[str, ...] = ("tour", "shuttle"),
    decisions: tuple[dict[str, Any], ...] = (),
) -> File:
    """Sam takes a boat tour at the dock, which takes 1 h 30 min, and then the shuttle to the
    airport, which takes an hour. These FACTs and DECISIONs say the rest."""
    return trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport"), stays("flight", "airport")],
        [lasts("tour", "PT1H30M"), lasts("shuttle", "PT1H"), lasts("flight", "PT2H"), *facts],
        [*(lock(option, "sam") for option in locked), *decisions],
    )


def flight_at(hour: int) -> list[dict[str, Any]]:
    """The flight leaves at this hour, and people are at the airport 45 min before it."""
    return [starts_at("flight", hour), cutoff("flight", "PT45M")]


def starts(file: File) -> dict[str | None, int]:
    return {step.option: step.start for step in checked(file).itinerary}


# Which FACTs move with the plan.


def test_a_window_that_counts_from_another_option_moves_with_the_plan() -> None:
    """The tour can start at any time, so each plan gives the times of the shuttle's window."""
    file = shuttle_after_tour(any_time("tour"), WITHIN_THE_HOUR)
    stated = file.start("shuttle")
    assert stated is not None
    assert stated.windows == (
        Window(
            counted=(
                counts("PT15M", "after", "end", "tour"),
                counts("PT1H", "after", "end", "tour"),
                None,
            ),
            moves=(("tour", TOUR + 15 * 60), ("tour", TOUR + 3600), None),
        ),
    )
    assert (file.untimed, file.tied, file.anchors) == ((), (), frozenset({"tour"}))


def test_a_window_keeps_a_time_that_the_file_fixes() -> None:
    file = shuttle_after_tour(
        any_time("tour"),
        shuttle_within({"earliest_start": at(11), "latest_start": after("PT1H", "start")}),
    )
    stated = file.start("shuttle")
    assert stated is not None
    (held,) = stated.windows
    assert (held.earliest, held.latest, held.moves) == (
        instant(at(11)),
        None,
        (None, ("tour", 3600), None),
    )


@pytest.mark.parametrize(
    "facts",
    [
        # A day counts on the clock of the moment, and the plan gives that moment no clock.
        [shuttle_within({"latest_start": after("P1D", "start")})],
        # The tour ends when it ends: nobody knows it before the day.
        [lasts_between("tour", "PT1H", "PT2H"), WITHIN_THE_HOUR],
        # One time of the window could move and the other cannot.
        [
            shuttle_within(
                {"earliest_start": after("PT15M", "end"), "latest_start": after("P1D", "end")}
            )
        ],
    ],
)
def test_other_times_of_a_window_are_not_known_yet(facts: list[dict[str, Any]]) -> None:
    file = trip(
        ["sam"],
        ["dock", "airport"],
        [stays("tour", "dock"), moves("shuttle", "dock", "airport")],
        [
            *(
                lasts("tour", "PT1H")
                for _ in [0]
                if not any(f["id"] == "tour-length" for f in facts)
            ),
            any_time("tour"),
            *facts,
        ],
        [],
    )
    assert [each.fact.id for each in file.untimed] == ["shuttle-time"]
    assert file.start("shuttle") is None


def test_leaving_out_the_length_of_the_other_sets_the_fact_aside() -> None:
    """Taken away, the tour's length is unknown, and so is when it ends."""
    file = shuttle_after_tour(any_time("tour"), WITHIN_THE_HOUR)
    left = file.without("tour-length")
    assert [each.fact.id for each in left.untimed] == ["shuttle-time"]
    assert left.untimed[0].waits == (
        counts("PT15M", "after", "end", "tour"),
        counts("PT1H", "after", "end", "tour"),
    )
    assert left.start("shuttle") is None
    assert file.without("shuttle-length").start("shuttle") == file.start("shuttle")


def test_a_window_whose_times_count_from_one_moment_keeps_them_in_order() -> None:
    document = json.loads((STORY / "leaves-within-the-hour.json").read_text())
    (stated,) = [fact for fact in document["facts"] if fact["id"] == "shuttle-time"]
    stated["starts_within"][0]["latest_start"] = {
        "length": "PT10M",
        "after": "end",
        "of": "boat-tour",
    }
    with pytest.raises(FileError) as refused:
        load(document)
    assert "/starts_within/0: the latest start is before the earliest start" in str(refused.value)


# The checkers.


def test_the_plan_gives_the_window_its_times() -> None:
    """The tour can start from 10 am, and nothing else holds the plan: it is timed as early as
    it can be, and the shuttle as early as the window lets it after the tour."""
    file = shuttle_after_tour(within("tour", window(at(10), at(14))), WITHIN_THE_HOUR)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert starts(file) == {"tour": moment(10), "shuttle": moment(11, 45)}
    assert "shuttle-time" in found.relies_on


def test_a_latest_start_keeps_the_other_close() -> None:
    """The flight leaves at 5 pm, so the shuttle leaves by 3:15 pm, and the tour gets back no
    more than an hour before that and no less than 15 minutes: the tour starts as late as it
    can, at 1:30 pm."""
    file = shuttle_after_tour(
        within("tour", window(at(10), at(14))),
        WITHIN_THE_HOUR,
        *flight_at(17),
        locked=("tour", "shuttle", "flight"),
    )
    assert starts(file) == {"tour": moment(13, 30), "shuttle": moment(15, 15), "flight": moment(17)}


@pytest.mark.parametrize(("hours", "answer"), [(3, Answer.FEASIBLE), (2, Answer.INFEASIBLE)])
def test_a_latest_end_counts_with_the_length_of_the_option(hours: int, answer: Answer) -> None:
    """The shuttle leaves once the tour is over, and is over within so many hours after the
    tour starts. It takes an hour: three hours leave it half an hour, and two leave it none."""
    file = shuttle_after_tour(
        within("tour", window(at(10), at(14))),
        shuttle_within(
            {"earliest_start": after("PT0S", "end"), "latest_end": after(f"PT{hours}H", "start")}
        ),
        *flight_at(17),
        locked=("tour", "shuttle", "flight"),
    )
    assert checked(file).answer is answer
    if answer is Answer.FEASIBLE:
        assert starts(file) == {
            "tour": moment(13, 45),
            "shuttle": moment(15, 15),
            "flight": moment(17),
        }


def test_a_window_that_moves_can_leave_no_time() -> None:
    """The TRIP ends at noon: the tour is over at 11:30 am at the earliest, and the shuttle
    leaves 15 minutes later and takes an hour."""
    file = shuttle_after_tour(
        within("tour", window(at(10), at(14))), WITHIN_THE_HOUR, decisions=(trip_ends(12),)
    )
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert {"shuttle-time", "tour-time", "tour-length", "shuttle-length"} <= set(found.conflict)
    assert is_one_conflict(file, found.conflict)


def test_without_the_other_option_nobody_knows_the_time() -> None:
    """No FACT says when the tour starts, and only the shuttle is LOCKed. A plan with the tour
    needs the tour's start, and one without it needs the window's times."""
    file = shuttle_after_tour(WITHIN_THE_HOUR, locked=("shuttle",))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    said = report.as_text(file, found)
    assert "1. tour can start at any time." in said
    assert (
        "2. The times of the windows of shuttle that count from an OPTION outside the plan set no"
        " limit."
    ) in said


def test_another_window_holds_where_the_other_does_not_happen() -> None:
    """The shuttle also leaves between 2 pm and 3 pm. Without the tour, that window holds it."""
    file = shuttle_after_tour(
        shuttle_within(
            {"earliest_start": after("PT15M", "end"), "latest_start": after("PT1H", "end")},
            window(at(14), at(15)),
        ),
        locked=("shuttle",),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.option for step in found.itinerary] == ["shuttle"]


def test_at_best_only_the_time_that_nobody_knows_sets_no_limit() -> None:
    """The shuttle leaves two hours after the tour starts, and by 1 pm. The TRIP starts at 2 pm:
    in no world can the shuttle leave by 1 pm, with the tour or without it."""
    file = shuttle_after_tour(
        shuttle_within({"earliest_start": after("PT2H", "start"), "latest_start": at(13)}),
        locked=("shuttle",),
        decisions=(trip_starts(14),),
    )
    assert checked(file).answer is Answer.INFEASIBLE


def test_a_window_that_moves_limits_a_length_with_no_fixed_time() -> None:
    """Sam looks round the dock, takes a ferry of unknown length to the pier, and meets a
    guide there within two hours after the look round starts. Nothing in the FILE is at a
    fixed time, yet the ferry has to take two hours or less."""
    file = trip(
        ["sam"],
        ["dock", "pier"],
        [stays("look", "dock"), moves("ferry", "dock", "pier"), stays("guide", "pier")],
        [
            starts_from("sam", "dock"),
            any_time("look"),
            lasts("look", "PT0S"),
            any_time("ferry"),
            {
                "id": "guide-time",
                "option": "guide",
                "starts_within": [{"latest_end": after("PT2H", "start", "look")}],
                "at": FOUND,
            },
            lasts("guide", "PT0S"),
            *(cutoff(option, "PT0S") for option in ("look", "ferry", "guide")),
        ],
        [lock(option, "sam") for option in ("look", "ferry", "guide")],
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if ferry takes 2 h or less." in report.as_text(file, found)


# The report and the page.


def test_the_report_says_how_the_file_states_the_window() -> None:
    file = load(json_of(STORY / "leaves-within-the-hour.json"))
    assert (
        "  shuttle-time: Hotel shuttle to O'Hare starts no earlier than 15 min after Architecture"
        " boat tour ends and no later than 1 h after Architecture boat tour ends"
    ) in report.as_text(file, checked(file)).splitlines()


def test_a_page_is_sent_how_the_file_counts_the_window() -> None:
    file = load(json_of(STORY / "leaves-within-the-hour.json"))
    sent = view.shown(file, checked(file))
    assert sent is not None
    options = {each["id"]: each for each in cast("list[dict[str, Any]]", sent["options"])}
    shuttle = options["shuttle"]
    assert shuttle["windows"] == [{"earliest": None, "latest": None, "ends_by": None}]
    assert shuttle["windows_counted"] == [
        {
            "earliest": "15 min after Architecture boat tour ends",
            "latest": "1 h after Architecture boat tour ends",
            "ends_by": None,
        }
    ]
    assert (shuttle["tied"], shuttle["untimed"]) == (None, [])


# Both checkers.


def test_both_checkers_agree_at_random() -> None:
    """Two PERSONs and up to four OPTIONs in two PLACEs, each with a fixed start, windows, any
    time or no start. Some windows count their times from another's start or end, and the
    other need not be in the plan."""
    rng = Random(6)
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
            if kind < 0.45 and others:
                facts.append(_moving_windows(rng, name, others))
            elif kind < 0.6:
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
        try:
            file = load(document)
        except FileError:
            continue  # the times of a window out of order
        assert compiler.check(file) == answers.check(file)


def _moving_windows(rng: Random, option: str, others: list[str]) -> dict[str, Any]:
    """A FACT: the OPTION starts inside one or two windows, each with one to three times, each
    fixed or counted from the start or the end of another OPTION."""
    windows: list[dict[str, Any]] = []
    for _ in range(rng.randint(1, 2)):
        held: dict[str, Any] = {}
        for key in rng.sample(["earliest_start", "latest_start", "latest_end"], rng.randint(1, 3)):
            if rng.random() < 0.3:
                held[key] = at(rng.randint(9, 17))
            else:
                side = rng.choice(["before", "after"])
                length = rng.choice(["PT0S", "PT15M", "PT1H", "PT3H"])
                held[key] = {
                    "length": length,
                    side: rng.choice(["start", "end"]),
                    "of": rng.choice(others),
                }
        windows.append(held)
    return {"id": f"{option}-time", "option": option, "starts_within": windows, "at": FOUND}


def json_of(path: Path) -> Any:
    return json.loads(path.read_text())
