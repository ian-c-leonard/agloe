"""A CONTROLLABLE duration: the planners choose how long an OPTION takes, within a range."""

from collections.abc import Iterator
from dataclasses import replace
from itertools import product
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import Duration, File, FileError
from tests.stories import (
    any_time,
    at,
    cutoff,
    lasts,
    lasts_as_chosen,
    lasts_between,
    starts_at,
    stays,
    takes,
    trip,
    trip_ends,
    way_between,
    window,
    within,
)
from tests.test_cross_check import QUARTER, random_trip
from tests.test_objects import a_trip_with_objects
from tests.test_view_calendar import sent_for, shown
from tests.test_windows import LUNCH, START, WITH_LUNCH, a_day, checked, hour, times

ENTRY = cutoff("visit", "PT0S")
WHENEVER = (any_time("visit"), ENTRY)
RANK = {Answer.INFEASIBLE: 0, Answer.UNDETERMINED: 1, Answer.FEASIBLE: 2}


def chosen(shortest: str | None = None, longest: str | None = None) -> Any:
    """The planners choose how long the visit takes."""
    return lasts_as_chosen("visit", shortest, longest)


def the_range(shortest: int, longest: int | None) -> Duration:
    return Duration("visit-length", "visit", shortest, longest, contingent=False, controllable=True)


# The format.


def test_a_fact_states_the_range_in_which_the_planners_choose() -> None:
    for stated, ends in (
        (chosen("PT1H", "PT3H"), (3600, 10800)),
        (chosen("PT1H"), (3600, None)),
        (chosen(longest="PT3H"), (0, 10800)),
        (chosen("PT2H", "PT2H"), (7200, 7200)),
        (chosen("PT0S"), (0, None)),
    ):
        assert a_day(stated, *WHENEVER).duration("visit") == the_range(*ends)


def test_a_controllable_range_states_at_least_one_end() -> None:
    with pytest.raises(FileError) as refused:
        a_day({"id": "visit-length", "option": "visit", "controllable_duration": {}})
    assert "/facts/0: fits no known shape" in str(refused.value)


def test_the_shortest_value_of_a_controllable_range_is_no_longer_than_the_longest() -> None:
    with pytest.raises(FileError) as refused:
        a_day(chosen("PT3H", "PT1H"))
    assert "/facts/0: the shortest duration is longer than the longest" in str(refused.value)


def test_an_option_has_one_duration_of_whatever_kind() -> None:
    for other in (lasts("visit", "PT1H"), lasts_between("visit", "PT1H", "PT2H"), chosen("PT1H")):
        with pytest.raises(FileError) as refused:
            a_day(chosen("PT1H"), {**other, "id": "again"})
        assert "/facts/1: another FACT already states this about visit" in str(refused.value)


def test_a_way_has_no_controllable_duration() -> None:
    """How long a WAY takes is an exact value, or the world decides."""
    walk = way_between("walk", "hotel", "tower")
    stated = {"id": "walk-length", "way": "walk", "controllable_duration": {"shortest": "PT5M"}}
    with pytest.raises(FileError) as refused:
        trip(["sam"], ["hotel", "tower"], [stays("visit", "tower")], [stated], [], ways=[walk])
    assert "/facts/0: fits no known shape" in str(refused.value)
    trip(
        ["sam"], ["hotel", "tower"], [stays("visit", "tower")], [takes("walk", "PT5M")], [], [walk]
    )


# What it means.


def test_a_plan_takes_the_shortest_value() -> None:
    file = a_day(chosen("PT1H", "PT3H"), *WHENEVER, decisions=START)
    assert times(file) == [("visit", hour(8), hour(9))]


def test_with_no_longest_value_a_plan_takes_the_shortest() -> None:
    file = a_day(chosen("PT1H"), *WHENEVER, decisions=START)
    assert times(file) == [("visit", hour(8), hour(9))]


def test_with_no_shortest_value_a_plan_gives_the_option_no_time() -> None:
    file = a_day(chosen(longest="PT3H"), *WHENEVER, decisions=START)
    assert times(file) == [("visit", hour(8), hour(8))]


def test_the_trip_works_where_the_shortest_value_fits() -> None:
    """The visit is open from 10:00 am and over by noon."""
    hours = within("visit", window(at(10), ends_by=at(12)))
    assert times(a_day(chosen("PT2H", "PT4H"), hours, ENTRY)) == [("visit", hour(10), hour(12))]
    too_long = checked(a_day(chosen("PT2H1S", "PT4H"), hours, ENTRY))
    assert too_long.answer is Answer.INFEASIBLE
    assert "visit-length" in too_long.conflict


def test_the_longest_value_plays_no_part_in_the_report() -> None:
    hours = within("visit", window(at(10), ends_by=at(12)))
    reports = [
        checked(a_day(stated, hours, ENTRY, *LUNCH, decisions=WITH_LUNCH))
        for stated in (chosen("PT1H"), chosen("PT1H", "PT1H"), chosen("PT1H", "PT9H"))
    ]
    assert reports[0] == reports[1] == reports[2]
    assert reports[0].answer is Answer.FEASIBLE


def test_a_controllable_duration_is_not_unknown() -> None:
    """With no word on the length, nobody knows that the visit is over when the TRIP ends."""
    ends = (*START, trip_ends(20))
    assert checked(a_day(*WHENEVER, decisions=ends)).answer is Answer.UNDETERMINED
    for stated in (chosen("PT1H"), chosen(longest="PT3H"), chosen("PT1H", "PT3H")):
        found = checked(a_day(stated, *WHENEVER, decisions=ends))
        assert found.answer is Answer.FEASIBLE
        assert "visit-length" in found.relies_on


def test_the_world_does_not_change_a_length_that_the_planners_choose() -> None:
    """The visit starts at 10:00 am and lunch at noon. Three hours would run into lunch."""
    visit = (starts_at("visit", 10), ENTRY)
    planned = checked(a_day(chosen("PT1H", "PT3H"), *visit, *LUNCH, decisions=WITH_LUNCH))
    assert (planned.answer, planned.robust, planned.at_worst) == (Answer.FEASIBLE, True, ())
    left_to_the_world = a_day(
        lasts_between("visit", "PT1H", "PT3H"), *visit, *LUNCH, decisions=WITH_LUNCH
    )
    assert checked(left_to_the_world).robust is False


# Against the same FILE with each length stated exactly.


def with_chosen_lengths(rng: Random, file: File, how_often: float = 0.7) -> File:
    """The same FILE, where the planners choose how long some of its OPTIONs take.

    The stated length becomes the shortest value of the range, or the range states none. Its
    longest value is up to half an hour more, or the range states none.
    """
    options = {option.id for option in file.options}
    facts: list[Any] = []
    for fact in file.facts:
        if isinstance(fact, Duration) and fact.option in options and rng.random() < how_often:
            shortest = rng.choice([fact.shortest, fact.shortest, 0])
            longest = rng.choice([None, shortest, shortest + QUARTER, shortest + 2 * QUARTER])
            fact = Duration(
                fact.id, fact.option, shortest, longest, contingent=False, controllable=True
            )
        facts.append(fact)
    return replace(file, facts=tuple(facts))


def at_every_length(file: File) -> Iterator[File]:
    """The FILE with each CONTROLLABLE duration stated exactly, at every value on the grid.

    The first has every one at its shortest value. A range with no longest value goes up to
    half an hour more than its shortest.
    """
    ranges = [fact for fact in file.facts if isinstance(fact, Duration) and fact.controllable]
    values = [
        range(
            fact.shortest,
            (fact.shortest + 2 * QUARTER if fact.longest is None else fact.longest) + 1,
            QUARTER,
        )
        for fact in ranges
    ]
    for lengths in product(*values):
        exact = dict(zip((fact.id for fact in ranges), lengths, strict=True))
        yield replace(
            file,
            facts=tuple(
                replace(fact, shortest=exact[fact.id], longest=exact[fact.id], controllable=False)
                if fact.id in exact
                else fact
                for fact in file.facts
            ),
        )


def no_longer_value_helps(file: File, some: Random | None = None) -> tuple[Answer, int, int]:
    """Checks one FILE against itself with every exact length, and says what it found:
    the answer, how many longer choices it checked, and how many of them answer worse.

    The report is the one of the FILE with each shortest value stated exactly. No longer
    value gives a better answer, or a ROBUST plan where the shortest gives none. With
    ``some``, at most six of the longer choices are checked: every length at its longest,
    and five more that it picks.
    """
    found = answers.check(file)
    assert compiler.check(file) == found
    shortest, *longer = at_every_length(file)
    assert answers.check(shortest) == found
    if some is not None and len(longer) > 6:
        longer = [longer[-1], *some.sample(longer[:-1], 5)]
    worse = 0
    for other in longer:
        at_that = answers.check(other)
        assert RANK[at_that.answer] <= RANK[found.answer]
        if at_that.answer is Answer.FEASIBLE and at_that.robust:
            assert found.robust
        worse += at_that.answer is not found.answer or at_that.robust != found.robust
    if found.answer is Answer.FEASIBLE:
        for step in found.itinerary:
            length = None if step.option is None else file.duration(step.option)
            if length is not None and length.controllable:
                assert step.end == step.start + length.shortest
    return found.answer, len(longer), worse


def test_no_longer_value_makes_a_trip_work() -> None:
    rng = Random(20261130)
    answered: set[Answer] = set()
    compared = worse = 0
    for number in range(260):
        plain = random_trip(
            rng,
            0.1,
            contingent=0.3,
            with_ways=0.6,
            with_wants=0.4 if number % 2 else 0,
            with_times=0.5,
            with_windows=0.5,
        )
        answer, others, harder = no_longer_value_helps(with_chosen_lengths(rng, plain))
        answered.add(answer)
        compared += others
        worse += harder
    assert answered == set(Answer)
    # The lengths matter in these trips: 87 of the 788 longer choices answer worse.
    assert compared > 700
    assert worse > 60


def test_no_longer_value_makes_a_trip_with_objects_work() -> None:
    """A longer OPTION brings what it carries later, and ends a hand-over no sooner."""
    rng = Random(20261131)
    some = Random(7)
    answered: set[Answer] = set()
    compared = worse = 0
    for _ in range(100):
        file = with_chosen_lengths(rng, a_trip_with_objects(rng, leave_out=0.1))
        answer, others, harder = no_longer_value_helps(file, some)
        answered.add(answer)
        compared += others
        worse += harder
    assert answered == set(Answer)
    # Here 24 of the 346 longer choices answer worse.
    assert compared > 300
    assert worse > 15


# The words.


def record(file: File) -> str:
    found = checked(file)
    clock = report.clock_for(file, found)
    return report._record(file, clock, "visit-length")  # pyright: ignore[reportPrivateUsage]


def test_a_controllable_duration_in_words() -> None:
    for stated, words in (
        (
            chosen("PT1H30M", "PT3H"),
            "visit takes between 1 h 30 min and 3 h, as the planners choose",
        ),
        (chosen("PT1H30M"), "visit takes 1 h 30 min or longer, as the planners choose"),
        (chosen(longest="PT3H"), "visit takes 3 h or less, as the planners choose"),
        (chosen("PT0S", "PT3H"), "visit takes 3 h or less, as the planners choose"),
        (chosen("PT0S"), "visit takes as long as the planners choose"),
        (chosen("PT1H", "PT1H"), "visit takes between 1 h and 1 h, as the planners choose"),
    ):
        assert record(a_day(stated, *WHENEVER, decisions=START)) == words
    # The other kinds are worded as they were.
    assert record(a_day(lasts("visit", "PT1H"), *WHENEVER, decisions=START)) == "visit takes 1 h"
    ranged = lasts_between("visit", "PT1H", "PT2H")
    assert record(a_day(ranged, *WHENEVER, decisions=START)) == "visit takes between 1 h and 2 h"


SHOWS = "This plan shows the shortest length that the FILE allows"


def said_of_the_plan(file: File) -> tuple[list[str], object]:
    """The report's sentence about lengths that the planners choose, and the JSON's list."""
    found = checked(file)
    lines = [line for line in report.as_text(file, found).splitlines() if SHOWS in line]
    return lines, report.as_json(file, found).get("controllable")


def test_the_report_says_that_the_plan_shows_the_shortest_length() -> None:
    file = a_day(chosen("PT1H", "PT3H"), *WHENEVER, decisions=START)
    assert said_of_the_plan(file) == (
        [f"The planners choose how long visit takes. {SHOWS}."],
        ["visit"],
    )


def test_the_report_names_each_option_whose_length_the_planners_choose() -> None:
    """Lunch comes first in the plan, and the visit first in the FILE."""
    lunch = [starts_at("lunch", 12), lasts_as_chosen("lunch", "PT1H", "PT2H")]
    file = a_day(
        chosen(longest="PT3H"), *WHENEVER, *lunch, cutoff("lunch", "PT0S"), decisions=WITH_LUNCH
    )
    assert said_of_the_plan(file) == (
        [
            f"The planners choose how long visit and lunch take. {SHOWS} for each."
            " For visit, that is no time at all."
        ],
        ["visit", "lunch"],
    )


def test_the_report_says_nothing_of_a_length_that_is_not_in_the_plan() -> None:
    """Nobody has to go to lunch, so the plan leaves it out."""
    lunch = [starts_at("lunch", 12), lasts_as_chosen("lunch", "PT1H", "PT2H")]
    file = a_day(
        lasts("visit", "PT1H"), *WHENEVER, *lunch, cutoff("lunch", "PT0S"), decisions=START
    )
    assert said_of_the_plan(file) == ([], None)
    assert [option for option, _, _ in times(file)] == ["visit"]


# The page.


def test_the_page_is_sent_the_kind_of_length() -> None:
    for stated, (shortest, longest) in (
        (chosen("PT1H", "PT3H"), (3600, 10800)),
        (chosen("PT1H"), (3600, None)),
        (chosen(longest="PT3H"), (0, 10800)),
    ):
        file = a_day(stated, *WHENEVER, decisions=START)
        sent = sent_for(file, checked(file))
        visit = next(option for option in sent["options"] if option["id"] == "visit")
        assert visit["length"] == {
            "shortest": shortest,
            "longest": longest,
            "contingent": False,
            "controllable": True,
        }


def test_a_step_of_a_length_that_the_planners_choose_has_no_later_end() -> None:
    """The visit starts at 10:00 am and lunch at noon. Where the world decides in a range
    of one to three hours, the visit can end as late as 1:00 pm. Where the planners choose,
    it ends when the plan says."""

    def later_ends(*length: Any, reported: bool = True) -> dict[str, object]:
        file = a_day(*length, starts_at("visit", 10), ENTRY, *LUNCH, decisions=WITH_LUNCH)
        sent = cast("dict[str, Any]", shown(file, checked(file) if reported else None))
        return {step["option"]: step["latest"] for step in sent["steps"]}

    for stated in (chosen("PT1H", "PT3H"), chosen("PT1H")):
        assert later_ends(stated) == {"visit": None, "lunch": None}
        # The page draws the OPTIONs that a LOCK names before any report.
        assert later_ends(stated, reported=False) == {"visit": None, "lunch": None}
    one_o_clock = {"at": "2027-05-15T13:00:00", "offset": None}
    for reported in (True, False):
        left_to_the_world = later_ends(lasts_between("visit", "PT1H", "PT3H"), reported=reported)
        assert left_to_the_world == {"visit": one_o_clock, "lunch": None}
