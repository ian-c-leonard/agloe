"""A start in a window: an OPTION happens inside one of the windows that a FACT states."""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from itertools import product
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, Start, Window, instant, load
from agloe.reference import Constraint, Step, broken, in_world, worst_case
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    cutoff,
    lasts,
    lasts_between,
    lock,
    starts_at,
    stays,
    trip,
    trip_ends,
    trip_starts,
    window,
    within,
)
from tests.test_cross_check import every_length, random_trip, works_on_the_grid
from tests.test_objects import a_trip_with_objects, four_on_a_shuttle, with_objects
from tests.test_view_calendar import sent_for
from tests.test_view_options import all_options


def a_day(
    *facts: Any, decisions: tuple[Any, ...] = (), persons: tuple[str, ...] = ("sam",)
) -> File:
    """A visit and lunch at one PLACE. A LOCK puts everybody in the visit."""
    options = [stays("visit", "tower"), stays("lunch", "tower")]
    locks = [lock("visit", *persons), *decisions]
    return trip(list(persons), ["tower"], options, list(facts), locks)


ONE_HOUR = [lasts("visit", "PT1H"), cutoff("visit", "PT0S")]
TWO_HOURS = [lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
LUNCH = [starts_at("lunch", 12), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S")]
WITH_LUNCH = (lock("lunch", "sam"),)


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def times(file: File) -> list[tuple[str | None, int, int | None]]:
    """Each step of the plan shown: the OPTION, its start and its end."""
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    return [(step.option, step.start, step.end) for step in found.itinerary]


def hour(hours: int, minutes: int = 0) -> int:
    return instant(at(hours, minutes))


# The format.


def test_a_fact_states_the_windows_of_an_option() -> None:
    stated = within("visit", window(at(10), at(16), at(17)), window(ends_by=at(20)))
    file = a_day(*ONE_HOUR, stated)
    assert file.start("visit") == Start(
        "visit-time",
        "visit",
        None,
        (Window(hour(10), hour(16), hour(17)), Window(None, None, hour(20))),
    )
    assert file.start("visit").times() == [hour(10), hour(16), hour(17), hour(20)]  # pyright: ignore[reportOptionalMemberAccess]


def test_a_window_states_at_least_one_time_and_a_fact_at_least_one_window() -> None:
    with pytest.raises(FileError) as refused:
        a_day(*ONE_HOUR, within("visit", {}))
    assert "/facts/2: fits no known shape" in str(refused.value)
    with pytest.raises(FileError) as refused:
        a_day(*ONE_HOUR, within("visit"))
    assert "/facts/2: fits no known shape" in str(refused.value)


def test_the_times_of_a_window_come_in_order() -> None:
    for stated, problem in (
        (window(at(10), at(9)), "the latest start is before the earliest start"),
        (window(at(10), ends_by=at(9)), "the latest end is before the earliest start"),
        (window(latest=at(10), ends_by=at(9)), "the latest end is before the latest start"),
    ):
        with pytest.raises(FileError) as refused:
            a_day(*ONE_HOUR, within("visit", stated))
        assert f"/facts/2/starts_within/0: {problem}" in str(refused.value)
    # The same time for all three is a window: a start at 10:00 am of an OPTION of no length.
    a_day(*ONE_HOUR, within("visit", window(at(10), at(10), at(10))))


def test_a_later_start_of_whatever_kind_outranks_the_earlier() -> None:
    again = {"id": "again", "option": "visit", "starts_at": at(10), "at": FOUND}
    first = within("visit", window(at(10)))
    file = a_day(*ONE_HOUR, first, again)
    assert [(each.fact.id, each.by) for each in file.outranked] == [(first["id"], "again")]


def test_a_time_of_a_window_is_a_real_time() -> None:
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_day(*ONE_HOUR, within("visit", window(wrong)))
    assert f"/facts/2/starts_within/0: {wrong} is not a real date and time" in str(refused.value)


# What a window asks.


def test_an_option_starts_no_earlier_than_its_earliest_start() -> None:
    """The TRIP starts at 8:00 am, and the visit opens at 10:00 am."""
    file = a_day(*ONE_HOUR, within("visit", window(at(10))), decisions=(trip_starts(8),))
    assert times(file) == [("visit", hour(10), hour(11))]
    # With no window it starts with the TRIP.
    plain = a_day(*ONE_HOUR, any_time("visit"), decisions=(trip_starts(8),))
    assert times(plain) == [("visit", hour(8), hour(9))]


def test_an_option_starts_no_later_than_its_latest_start() -> None:
    """Last entry is at 12:30 pm, and lunch is at noon: the visit comes before lunch."""
    stated = within("visit", window(latest=at(12, 30)))
    file = a_day(*ONE_HOUR, *LUNCH, stated, decisions=WITH_LUNCH)
    assert times(file) == [("visit", hour(11), hour(12)), ("lunch", hour(12), hour(13))]
    # Last entry at 9:00 am, and the TRIP starts at 9:30 am.
    too_late = a_day(
        *ONE_HOUR, within("visit", window(latest=at(9))), decisions=(trip_starts(9, 30),)
    )
    found = checked(too_late)
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == ("visit-time", "lock-visit", "trip-start")
    # The very time of the latest start is in time.
    just = a_day(
        *ONE_HOUR, within("visit", window(latest=at(9, 30))), decisions=(trip_starts(9, 30),)
    )
    assert times(just) == [("visit", hour(9, 30), hour(10, 30))]


def test_an_option_is_over_by_its_latest_end() -> None:
    """The visit takes two hours and closes at 11:00 am."""
    closes = within("visit", window(ends_by=at(11)))
    found = checked(a_day(*TWO_HOURS, closes, decisions=(trip_starts(10),)))
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == ("visit-length", "visit-time", "lock-visit", "trip-start")
    assert times(a_day(*TWO_HOURS, closes, decisions=(trip_starts(9),))) == [
        ("visit", hour(9), hour(11))
    ]


def test_the_latest_start_and_the_latest_end_both_hold() -> None:
    """Last entry at 10:30 am, closing at 11:00 am, and the TRIP starts at 10:15 am."""
    stated = within("visit", window(latest=at(10, 30), ends_by=at(11)))
    short = [lasts("visit", "PT30M"), cutoff("visit", "PT0S")]
    assert times(a_day(*short, stated, decisions=(trip_starts(10, 15),))) == [
        ("visit", hour(10, 15), hour(10, 45))
    ]
    assert checked(a_day(*ONE_HOUR, stated, decisions=(trip_starts(10, 15),))).answer is (
        Answer.INFEASIBLE
    )
    assert checked(a_day(*short, stated, decisions=(trip_starts(10, 45),))).answer is (
        Answer.INFEASIBLE
    )


def test_an_option_happens_inside_one_of_several_windows() -> None:
    """Open 10 to 12 and 2 to 5. The TRIP starts at 10:30 am, and lunch is at noon."""
    two = within("visit", window(at(10), ends_by=at(12)), window(at(14), ends_by=at(17)))
    file = a_day(*TWO_HOURS, *LUNCH, two, decisions=(*WITH_LUNCH, trip_starts(10, 30)))
    assert times(file) == [("lunch", hour(12), hour(13)), ("visit", hour(14), hour(16))]
    # An hour fits in the morning window, and the first window that works is the one taken.
    morning = a_day(*ONE_HOUR, *LUNCH, two, decisions=(*WITH_LUNCH, trip_starts(10, 30)))
    assert times(morning) == [("visit", hour(11), hour(12)), ("lunch", hour(12), hour(13))]


def test_the_windows_are_tried_in_the_order_the_fact_states_them() -> None:
    """Both windows work. The one that the FACT states first is the one taken."""
    morning, afternoon = window(at(10), ends_by=at(12)), window(at(14), ends_by=at(17))
    late = a_day(*ONE_HOUR, within("visit", afternoon, morning), decisions=(trip_starts(10, 30),))
    assert times(late) == [("visit", hour(14), hour(15))]
    early = a_day(*ONE_HOUR, within("visit", morning, afternoon), decisions=(trip_starts(10, 30),))
    assert times(early) == [("visit", hour(10, 30), hour(11, 30))]


def test_the_order_of_what_a_person_does_is_chosen_before_the_windows() -> None:
    """The visit is listed before lunch, so the plan with the visit first comes first.

    The afternoon window is stated first, and with the visit before lunch it cannot work.
    So the visit is in the morning window, though the afternoon would work after lunch.
    """
    two = within("visit", window(at(14), ends_by=at(17)), window(at(10), ends_by=at(12)))
    file = a_day(*ONE_HOUR, *LUNCH, two, decisions=(*WITH_LUNCH, trip_starts(10, 30)))
    assert times(file) == [("visit", hour(11), hour(12)), ("lunch", hour(12), hour(13))]


def test_two_windows_can_overlap() -> None:
    two = within("visit", window(at(10), at(11)), window(at(10, 30), at(12)))
    file = a_day(*ONE_HOUR, two, decisions=(trip_starts(11, 30),))
    assert times(file) == [("visit", hour(11, 30), hour(12, 30))]


def test_an_unknown_length_has_the_limit_that_the_window_leaves() -> None:
    """Open from 10:00 am, closing at noon, and nobody has said how long the visit takes."""
    file = a_day(cutoff("visit", "PT0S"), within("visit", window(at(10), ends_by=at(12))))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    ((needed,),) = found.missing
    assert (needed.unknown.what, needed.unknown.option, needed.at_most) == (
        "duration",
        "visit",
        7200,
    )


def test_a_fixed_start_is_as_it_was() -> None:
    fixed = [starts_at("visit", 10), *ONE_HOUR]
    assert times(a_day(*fixed)) == [("visit", hour(10), hour(11))]


def test_the_trip_keeps_its_own_limits_beside_a_window() -> None:
    """Open until 6:00 pm, and the TRIP ends at 11:00 am."""
    stated = within("visit", window(at(9), ends_by=at(18)))
    file = a_day(*TWO_HOURS, stated, decisions=(trip_starts(8), trip_ends(11)))
    assert times(file) == [("visit", hour(9), hour(11))]
    assert checked(
        a_day(*TWO_HOURS, stated, decisions=(trip_starts(8), trip_ends(10, 59)))
    ).answer is (Answer.INFEASIBLE)


# ROBUST.


def test_a_length_that_can_run_past_the_latest_end_is_not_robust() -> None:
    """The visit takes one to three hours, starts at 10:00 am and closes at noon."""
    facts = [lasts_between("visit", "PT1H", "PT3H"), cutoff("visit", "PT0S")]
    file = a_day(*facts, within("visit", window(at(10), at(10), ends_by=at(12))))
    found = checked(file)
    assert (found.answer, found.robust) == (Answer.FEASIBLE, False)
    (late,) = found.at_worst
    assert (late.constraint, late.option, late.late) == (Constraint.START, "visit", 3600)
    lines = [line.strip() for line in report.as_text(file, found).splitlines()]
    marks = [line for line in lines if line.startswith("! ")]
    assert marks == ["! This would end 1 h after the latest end of its window."]
    # Two hours at most: over by noon whatever happens.
    sure = [lasts_between("visit", "PT1H", "PT2H"), cutoff("visit", "PT0S")]
    assert checked(a_day(*sure, within("visit", window(at(10), at(10), ends_by=at(12))))).robust


def test_a_robust_plan_takes_the_window_that_holds_the_longest_length() -> None:
    """One to three hours. The morning window has two hours, and the afternoon has three."""
    facts = [lasts_between("visit", "PT1H", "PT3H"), cutoff("visit", "PT0S")]
    two = within("visit", window(at(10), ends_by=at(12)), window(at(14), ends_by=at(17)))
    found = checked(a_day(*facts, two))
    assert (found.answer, found.robust) == (Answer.FEASIBLE, True)
    assert [(step.option, step.start) for step in found.itinerary] == [("visit", hour(14))]


# The words.


def record(file: File) -> str:
    found = checked(file)
    clock = report.clock_for(file, found)
    return report._record(file, clock, "visit-time")  # pyright: ignore[reportPrivateUsage]


START = (trip_starts(8),)  # so that a plan with nothing fixed is timed on the day of the story


def test_a_window_in_words() -> None:
    day = "on Saturday 15 May 2027"
    for stated, words in (
        (window(at(10)), f"visit starts no earlier than 10:00 am {day}"),
        (window(latest=at(16)), f"visit starts no later than 4:00 pm {day}"),
        (window(ends_by=at(17)), f"visit is over by 5:00 pm {day}"),
        (
            window(at(10), at(16), at(17)),
            f"visit starts no earlier than 10:00 am {day} and no later than 4:00 pm and is over"
            " by 5:00 pm",
        ),
        (
            window(at(10), ends_by=at(9, day=16)),
            f"visit starts no earlier than 10:00 am {day} and is over by 9:00 am on 16 May",
        ),
    ):
        assert record(a_day(*ONE_HOUR, within("visit", stated), decisions=START)) == words
    two = within("visit", window(at(10), ends_by=at(12)), window(at(14), ends_by=at(17)))
    assert record(a_day(*ONE_HOUR, two, decisions=START)) == (
        f"visit happens inside one of 2 windows: it starts no earlier than 10:00 am {day} and is"
        f" over by 12:00 pm; or it starts no earlier than 2:00 pm {day} and is over by 5:00 pm"
    )


def test_the_times_of_a_window_are_on_the_clock_of_the_report() -> None:
    """The window closes in November, when the clocks have gone back."""
    winter = "2027-11-15T09:00:00-06:00[America/Chicago]"
    file = a_day(*ONE_HOUR, within("visit", window(at(10), ends_by=winter)))
    assert record(file) == (
        "visit starts no earlier than 10:00 am (UTC-5) on Saturday 15 May 2027 and is over by"
        " 9:00 am (UTC-6) on 15 November"
    )


# Against a search that tries every start.


def test_the_timing_finds_a_plan_whenever_some_start_on_the_grid_works() -> None:
    rng = Random(20261129)
    seen: set[bool] = set()
    with_several = 0
    for _ in range(300):
        file = random_trip(rng, leave_out=0, with_windows=0.8)
        found = answers.check(file)
        feasible = found.answer is Answer.FEASIBLE
        assert feasible == works_on_the_grid(file, [worst_case(file)])
        if feasible:
            assert broken(file, worst_case(file), found.itinerary) == []
        seen.add(feasible)
        with_several += any(
            isinstance(fact, Start) and len(fact.windows) > 1 for fact in file.facts
        )
    assert seen == {True, False}
    assert with_several > 40


def test_the_longest_lengths_decide_robust_with_windows() -> None:
    rng = Random(81)
    seen: set[bool | None] = set()
    for _ in range(250):
        file = random_trip(rng, leave_out=0, contingent=0.6, with_windows=0.8)
        found = answers.check(file)
        feasible = found.answer is Answer.FEASIBLE
        assert feasible == works_on_the_grid(file, [worst_case(file)])
        if not feasible:
            continue
        lengths = every_length(file)
        assert found.robust == works_on_the_grid(file, lengths)
        assert bool(found.at_worst) != found.robust
        if found.robust:
            for world in lengths:
                assert broken(file, world, in_world(world, found.itinerary)) == []
        seen.add(found.robust)
    assert seen == {True, False}


def test_both_checkers_agree_on_trips_with_windows() -> None:
    rng = Random(82)
    answered: set[Answer] = set()
    for number in range(300):
        file = random_trip(
            rng,
            0.15,
            contingent=0.3,
            with_ways=0.5,
            with_wants=0.4,
            with_times=0.4,
            with_ends=0.3,
            with_rights=0.3 if number % 3 == 0 else 0,
            with_windows=0.8,
        )
        found = answers.check(file)
        assert compiler.check(file) == found
        answered.add(found.answer)
    assert answered == set(Answer)


def test_an_option_with_no_limit_to_its_length_fits_a_window_with_no_latest_end() -> None:
    """Last entry is at noon, and nobody has said how long the visit takes."""
    file = a_day(cutoff("visit", "PT0S"), within("visit", window(latest=at(12))), decisions=START)
    assert times(file) == [("visit", hour(8), None)]
    # A latest end is another matter: the visit is over by no time that anybody knows.
    closes = within("visit", window(latest=at(12), ends_by=at(17)))
    found = checked(a_day(cutoff("visit", "PT0S"), closes, decisions=START))
    assert found.answer is Answer.UNDETERMINED
    ((needed,),) = found.missing
    assert (needed.unknown.what, needed.at_most) == ("duration", 9 * 3600)


# The search skips work in two ways. Each is checked against a search that skips nothing.


def every_combination(
    windows: Sequence[Sequence[tuple[int | None, int | None] | None]],
    can_hold: Callable[[Sequence[tuple[int | None, int | None]]], bool],
) -> Iterator[tuple[tuple[int | None, int | None], ...]]:
    """One window for each OPTION, in every combination, with nothing left out early."""
    ASKED.append(len(windows))
    for chosen in product(*windows):
        if all(limits is not None for limits in chosen):
            yield cast(tuple[tuple[int | None, int | None], ...], chosen)


ASKED: list[int] = []


def test_the_combinations_of_windows_come_in_the_order_of_the_rule() -> None:
    """Two OPTIONs with two windows each. The last OPTION changes first."""
    first, second = [(1, 2), (3, 4)], [(5, 6), None, (7, 8)]
    found = list(reference.choices_of_windows([first, second], lambda chosen: True))
    assert found == [((1, 2), (5, 6)), ((1, 2), (7, 8)), ((3, 4), (5, 6)), ((3, 4), (7, 8))]
    # A first window that leaves no timing is passed over with every combination after it.
    tried: list[tuple[tuple[int | None, int | None], ...]] = []

    def not_the_first(chosen: Sequence[tuple[int | None, int | None]]) -> bool:
        tried.append(tuple(chosen))
        return chosen[0] != (1, 2)

    found = list(reference.choices_of_windows([first, second], not_the_first))
    assert found == [((3, 4), (5, 6)), ((3, 4), (7, 8))]
    assert tried == [((1, 2),), ((3, 4),), ((3, 4), (5, 6)), ((3, 4), (7, 8))]
    # With no OPTION that has windows there is one choice: nothing.
    none: list[list[tuple[int, int] | None]] = []
    assert list(reference.choices_of_windows(none, lambda chosen: False)) == [()]


def test_leaving_combinations_out_early_changes_no_report(monkeypatch: pytest.MonkeyPatch) -> None:
    rng = Random(83)
    trips = [
        random_trip(rng, 0.1, contingent=0.3, with_ways=0.4, with_times=0.5, with_windows=0.9)
        for _ in range(150)
    ]
    quick = [answers.check(file) for file in trips]
    with monkeypatch.context() as slow:
        slow.setattr(reference, "choices_of_windows", every_combination)
        assert [answers.check(file) for file in trips] == quick
    assert ASKED  # the slow way did run
    assert {found.answer for found in quick} == set(Answer)


def a_weekend(sights: int) -> File:
    """Sights of two hours for Alex and Sam, each open on three days from 10:00 am to 5:00 pm."""
    people = ["alex", "sam"]
    facts: list[Any] = []
    for number in range(sights):
        days = [window(at(10, day=day), ends_by=at(17, day=day)) for day in (15, 16, 17)]
        name = f"sight-{number}"
        facts += [within(name, *days), lasts(name, "PT2H"), cutoff(name, "PT0S")]
    options = [stays(f"sight-{number}", "town") for number in range(sights)]
    locks = [lock(f"sight-{number}", *people) for number in range(sights)]
    return trip(people, ["town"], options, facts, [*locks, trip_starts(8)])


def test_a_weekend_that_is_too_full_is_answered() -> None:
    """Three sights fit on a day, so nine fit on the weekend and ten do not.

    The model that looks for the first plan takes minutes to prove that ten do not fit.
    The plain question is asked first where an OPTION has windows, and it says so at once.
    """
    nine = compiler.check(a_weekend(9))
    assert nine.answer is Answer.FEASIBLE
    days = [(step.start - hour(0)) // 86400 for step in nine.itinerary]
    assert days == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    ten = compiler.check(a_weekend(10))
    assert ten.answer is Answer.INFEASIBLE
    # Every sight is part of why: its window, its length and its LOCK.
    assert len(ten.conflict) == 30
    assert compiler.shown(a_weekend(10), worst_case(a_weekend(10))) is None


def test_a_step_in_two_windows_is_late_by_the_lesser_of_the_two() -> None:
    """Two windows hold the start at 10:00 am. One closes at noon, the other at 1:00 pm."""
    facts = [lasts_between("visit", "PT1H", "PT4H"), cutoff("visit", "PT0S")]
    two = within(
        "visit", window(at(10), at(10), ends_by=at(12)), window(at(10), at(10), ends_by=at(13))
    )
    found = checked(a_day(*facts, two))
    assert (found.answer, found.robust) == (Answer.FEASIBLE, False)
    (late,) = found.at_worst
    assert (late.constraint, late.late) == (Constraint.START, 3600)


# After the review of the code.


def test_a_start_tied_to_nothing_counts_from_1970_where_its_window_lets_it() -> None:
    """One window from 11:00 pm on 31 December 1969 until 2:00 am, and no time for the TRIP.

    The rule times the visit from the first second of 1970, not from the start of its
    window. A window that closes before 1970 is another matter: the visit is as late as
    that window lets it be.
    """

    def utc(day: str, hours: int) -> str:
        return f"{day}T{hours:02d}:00:00+00:00[UTC]"

    around = within("visit", window(utc("1969-12-31", 23), ends_by=utc("1970-01-01", 2)))
    assert times(a_day(*ONE_HOUR, around)) == [("visit", 0, 3600)]
    before = within("visit", window(utc("1969-12-31", 20), ends_by=utc("1969-12-31", 23)))
    assert times(a_day(*ONE_HOUR, before)) == [("visit", -2 * 3600, -3600)]
    # With a time for the TRIP, the visit counts from that time, and from its window's
    # earliest start where that is later.
    with_a_start = a_day(*ONE_HOUR, within("visit", window(at(10))), decisions=START)
    assert times(with_a_start) == [("visit", hour(10), hour(11))]


def test_a_step_that_several_windows_let_start_says_so_in_its_mark() -> None:
    """Both windows let the visit start at 10:00 am. One closes at 11:00 am, the other at noon."""
    facts = [lasts_between("visit", "PT1H", "PT3H"), cutoff("visit", "PT0S")]
    two = within(
        "visit", window(at(10), at(10), ends_by=at(11)), window(at(10), at(10), ends_by=at(12))
    )
    file = a_day(*facts, two)
    found = checked(file)
    lines = [line.strip() for line in report.as_text(file, found).splitlines()]
    assert [line for line in lines if line.startswith("! ")] == [
        "! This would end 1 h after the latest end of every window that lets it start then."
    ]


def with_opening_hours(file: File) -> File:
    """The same FILE, with each start at any time inside 10:00 am to 5:00 pm on three days."""
    days = tuple(
        Window(instant(at(10, day=day)), None, instant(at(17, day=day))) for day in (15, 16, 17)
    )
    facts = tuple(
        replace(fact, windows=days) if isinstance(fact, Start) and fact.at is None else fact
        for fact in file.facts
    )
    return replace(file, facts=facts)


def test_the_search_for_an_order_of_an_object_stops_early_with_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Four travelers, eleven sessions with opening hours, and a voucher that one requires.

    Whichever window holds a session, it starts no earlier than the earliest of them. So
    the search knows the earliest that each step can start, and stops at the first plan
    that none can come before. Without that limit it timed the plan 831,636 times.
    """
    timed = [0]
    plain = reference._times  # pyright: ignore[reportPrivateUsage]

    def counted(*given: Any, **named: Any) -> list[int] | None:
        timed[0] += 1
        return plain(*given, **named)

    monkeypatch.setattr(reference, "_times", counted)
    found = compiler.check(with_opening_hours(four_on_a_shuttle()))
    assert found.answer is Answer.FEASIBLE
    assert timed[0] < 200
    sessions = [step for step in found.itinerary if step.option not in (None, "shuttle")]
    assert min(step.start for step in sessions) == hour(10)


def with_windows_on_the_grid(rng: Random, file: File) -> File:
    """The same FILE, with most starts at any time inside one or two windows on the grid."""

    def one() -> Window:
        first = hour(9) + 900 * rng.randrange(-4, 3)
        latest = first + 900 * rng.randrange(0, 4)
        ends_by = latest + 900 * rng.randrange(1, 8)
        kept = [rng.random() < 0.6 for _ in range(3)]
        if not any(kept):
            kept[rng.randrange(3)] = True
        return Window(
            first if kept[0] else None, latest if kept[1] else None, ends_by if kept[2] else None
        )

    facts = tuple(
        replace(fact, windows=tuple(one() for _ in range(rng.choice([1, 1, 2]))))
        if isinstance(fact, Start) and fact.at is None and rng.random() < 0.7
        else fact
        for fact in file.facts
    )
    return replace(file, facts=facts)


def test_both_checkers_agree_on_trips_with_windows_and_objects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also with every combination of windows tried, and nothing left out early."""
    rng = Random(84)
    trips = [
        with_objects(
            rng,
            random_trip(rng, 0.1, ["alex", "sam"], with_ways=0.6, with_times=0.4, with_windows=0.8),
        )
        for _ in range(50)
    ]
    trips += [
        with_windows_on_the_grid(rng, a_trip_with_objects(rng, leave_out=0.1)) for _ in range(80)
    ]
    quick = [answers.check(file) for file in trips]
    assert [compiler.check(file) for file in trips] == quick
    with monkeypatch.context() as slow:
        slow.setattr(reference, "choices_of_windows", every_combination)
        assert [answers.check(file) for file in trips] == quick
    assert {found.answer for found in quick} == set(Answer)
    with_a_window = [
        found
        for file, found in zip(trips, quick, strict=True)
        if any(isinstance(fact, Start) and fact.windows for fact in file.facts)
    ]
    assert len(with_a_window) > 50
    assert sum(bool(found.objects) for found in with_a_window) > 5


def test_a_hand_over_is_inside_the_window_of_its_option() -> None:
    """The story of the bags at the hotel: the desk hands them over from 2:50 pm to 3:30 pm.

    Alex reaches the hotel at 2:45 pm and waits five minutes until the desk opens.
    """
    document = json.loads((EXAMPLES / "the-bags" / "they-collect-them.json").read_text())
    desk = within("collect-bags", window(at(14, 50), ends_by=at(15, 30)))
    document["facts"] = [
        {**desk, "id": "collect-time"} if fact["id"] == "collect-time" else fact
        for fact in document["facts"]
    ]
    file = load(document)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    (collect,) = [step for step in found.itinerary if step.option == "collect-bags"]
    assert (collect.start, collect.handed) == (hour(14, 50), (("bags", "alex"),))
    # A desk that opens at 3:00 pm is too late for the flight.
    late = within("collect-bags", window(at(15), ends_by=at(15, 30)))
    document["facts"] = [
        {**late, "id": "collect-time"} if fact["id"] == "collect-time" else fact
        for fact in document["facts"]
    ]
    assert checked(load(document)).answer is Answer.INFEASIBLE
    # A desk that closes at 2:40 pm, before Alex can be there: the bags stay at the hotel.
    closed = within("collect-bags", window(ends_by=at(14, 40)))
    document["facts"] = [
        {**closed, "id": "collect-time"} if fact["id"] == "collect-time" else fact
        for fact in document["facts"]
    ]
    assert checked(load(document)).answer is not Answer.FEASIBLE


def test_the_page_is_sent_the_offset_of_a_time_of_a_window_that_the_clocks_show_twice() -> None:
    """A window from 1:15 am to 1:15 am on the night the clocks go back: an hour apart."""
    first = "2027-11-07T01:15:00-05:00[America/Chicago]"
    again = "2027-11-07T01:15:00-06:00[America/Chicago]"
    file = a_day(*ONE_HOUR, within("visit", window(first, again)))
    sent = sent_for(file, checked(file))
    (stated,) = next(option for option in sent["options"] if option["id"] == "visit")["windows"]
    assert stated == {
        "earliest": {"at": "2027-11-07T01:15:00", "offset": "UTC-5"},
        "latest": {"at": "2027-11-07T01:15:00", "offset": "UTC-6"},
        "ends_by": None,
    }
    # The card then tells the two apart, as the report does, and names the time zone: the
    # window is the only time that the part shows.
    (shown,) = all_options([sent])
    assert " Times are on the clocks of America/Chicago." in shown["says"]
    visit = next(option for option in shown["options"] if option["id"] == "visit")
    assert visit["when"] == (
        "Starts no earlier than 1:15 am (UTC-5) on Sunday 7 November 2027 and no later than"
        " 1:15 am (UTC-6)."
    )
    assert record(file) == (
        "visit starts no earlier than 1:15 am (UTC-5) on Sunday 7 November 2027 and no later"
        " than 1:15 am (UTC-6)"
    )


def test_a_step_with_no_end_is_over_by_no_latest_end() -> None:
    """Nobody has said how long the visit takes. In the worst case it has no end."""
    closes = within("visit", window(at(10), ends_by=at(17)))
    file = a_day(cutoff("visit", "PT0S"), closes, decisions=START)
    step = Step("visit", "tower", "tower", ("sam",), hour(10), None)
    found = broken(file, worst_case(file), (step,))
    assert [(each.constraint, each.late) for each in found] == [(Constraint.START, None)]
    # A window with no latest end holds the same step.
    open_ended = a_day(cutoff("visit", "PT0S"), within("visit", window(at(10))), decisions=START)
    assert broken(open_ended, worst_case(open_ended), (step,)) == []


def test_the_mark_names_one_window_where_only_one_lets_the_step_start_then() -> None:
    """Open 10 to 12 and 2 to 5. The visit starts at 10:00 am and can take three hours."""
    facts = [lasts_between("visit", "PT1H", "PT3H"), cutoff("visit", "PT0S")]
    two = within("visit", window(at(10), at(10), ends_by=at(12)), window(at(14), ends_by=at(17)))
    file = a_day(*facts, two, decisions=START)
    found = checked(file)
    assert found.robust is True  # the afternoon window holds three hours
    morning_only = within(
        "visit", window(at(10), at(10), ends_by=at(12)), window(at(14), ends_by=at(15))
    )
    file = a_day(*facts, morning_only, decisions=START)
    found = checked(file)
    assert (found.answer, found.robust) == (Answer.FEASIBLE, False)
    lines = [line.strip() for line in report.as_text(file, found).splitlines()]
    assert [line for line in lines if line.startswith("! ")] == [
        "! This would end 1 h after the latest end of its window."
    ]


def test_a_start_tied_to_nothing_counts_from_a_trip_that_starts_before_1970() -> None:
    eight_pm = "1969-12-31T20:00:00+00:00[UTC]"
    file = a_day(
        *ONE_HOUR, any_time("visit"), decisions=({"id": "trip-start", "trip_starts_at": eight_pm},)
    )
    assert times(file) == [("visit", -4 * 3600, -3 * 3600)]


def test_the_page_is_sent_offsets_where_the_times_of_a_window_have_two() -> None:
    """The window opens in May and closes in November, when the clocks have gone back.

    No LOCK names the visit, so the plan leaves it out and the report does not rely on its
    window. The page is sent the window all the same, with the offset of each time.
    """
    winter = "2027-11-15T09:00:00-06:00[America/Chicago]"
    facts = [*ONE_HOUR, within("visit", window(at(10), ends_by=winter)), *LUNCH]
    options = [stays("visit", "tower"), stays("lunch", "tower")]
    file = trip(["sam"], ["tower"], options, facts, [lock("lunch", "sam")])
    found = checked(file)
    assert [step.option for step in found.itinerary] == ["lunch"]
    sent = sent_for(file, found)
    (stated,) = next(option for option in sent["options"] if option["id"] == "visit")["windows"]
    assert (stated["earliest"]["offset"], stated["ends_by"]["offset"]) == ("UTC-5", "UTC-6")
