"""A limit for each day: at most so many OPTIONs that SATISFY a WANT and start on one day."""

from dataclasses import replace
from datetime import UTC, datetime
from itertools import pairwise, permutations, product
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer, Report
from agloe.file import (
    AtMost,
    EachDay,
    File,
    FileError,
    date_changes,
    day_of,
    instant,
    local,
    stretch_of,
)
from agloe.reference import Remaining, best_cases, broken, worst_case
from tests.stories import (
    FOUND,
    any_time,
    at,
    at_most,
    cutoff,
    does_not_mind,
    ends_at,
    every,
    every_transfer,
    every_use,
    hands_over,
    lasts,
    lasts_between,
    lies_at,
    lock,
    moves,
    requires_object,
    satisfies,
    stays,
    takes,
    trip,
    way_between,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

ONE_A_DAY = at_most(1, "dinner", "sam", each_day=True)
NOBODY_MUST = does_not_mind("dinner", "sam")


def on(option: str, day: int, hour: int, minute: int = 0) -> Any:
    """A FACT: the OPTION starts at this time on this day of May 2027, in Chicago."""
    return {
        "id": f"{option}-time",
        "option": option,
        "starts_at": at(hour, minute, day),
        "at": FOUND,
    }


def dinners(
    *starts: Any,
    length: str = "PT1H",
    decisions: tuple[Any, ...] = (),
    wants: tuple[Any, ...] = (NOBODY_MUST, ONE_A_DAY),
    persons: tuple[str, ...] = ("sam",),
    unlocked: tuple[str, ...] = (),
    more: tuple[Any, ...] = (),
) -> File:
    """Dinners in one town, each an hour long, with Sam LOCKed into each.

    ``starts`` holds the FACT about when each starts, and the dinner is named by it. A FACT
    says of each that it SATISFIES the WANT for a dinner, and that these are all that do.
    """
    names = [fact["option"] for fact in starts]
    options = [stays(name, "town") for name in names]
    facts: list[Any] = []
    for name, start in zip(names, starts, strict=True):
        facts += [start, lasts(name, length), cutoff(name, "PT0S"), satisfies(name, "dinner")]
    locks = [lock(name, *persons) for name in names if name not in unlocked]
    return trip(
        list(persons),
        ["town"],
        options,
        [*facts, every("dinner"), *more],
        [*locks, *decisions],
        wants=list(wants),
    )


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def shown(found: Report) -> list[tuple[str | None, str]]:
    """Each step of the plan with the time it starts at, as a FILE writes it."""
    return [
        (step.option, at_local(step.start)) for step in found.itinerary if step.option is not None
    ]


def at_local(moment: int) -> str:
    """A time in May 2027 on the clocks of Chicago: the day, the hour and the minute."""
    for day, hour, minute in product(range(10, 22), range(24), (0, 15, 30, 45, 59)):
        if instant(at(hour, minute, day)) == moment:
            return f"{day} {hour:02d}:{minute:02d}"
    return f"second {moment}"


# The format.


def test_a_limit_can_be_for_each_day() -> None:
    file = dinners(on("tavern", 15, 19), on("diner", 16, 19))
    assert file.wants[1].at_most == AtMost(1, "dinner", EachDay(0, 0, "America/Chicago"))
    whole = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, at_most(1, "dinner", "sam")))
    assert whole.wants[1].at_most == AtMost(1, "dinner")


@pytest.mark.parametrize(
    "each_day",
    [
        "day",
        "",
        1,
        None,
        True,
        ["day"],
        {"from": "00:00", "time_zone": "America/Chicago"},
        {"from": "00:00", "until": "24:00", "time_zone": "America/Chicago"},
        {"from": "00:00", "until": "00:00", "time_zone": "America/Chicago", "per": "day"},
    ],
)
def test_a_limit_is_for_each_day_or_for_the_whole_trip(each_day: object) -> None:
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"] = each_day
    with pytest.raises(FileError) as said:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, limit))
    assert "/wants/1/itinerary" in str(said.value)


@pytest.mark.parametrize("named", [{"per": "day"}, {"time_zone": "America/Chicago"}])
def test_a_limit_for_each_day_names_its_stretch_and_no_day_of_its_own(named: object) -> None:
    """There is no day that a limit means where it names none: a time zone alone, or a
    limit "per day", is refused."""
    limit = at_most(1, "dinner", "sam")
    limit["itinerary"]["at_most"].update(named)
    with pytest.raises(FileError, match="/wants/1/itinerary"):
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, limit))


# What it means, where a FACT fixes each start.


def test_a_limit_for_each_day_counts_the_options_that_start_on_one_day() -> None:
    one_day = dinners(on("tavern", 15, 12), on("diner", 15, 20))
    found = checked(one_day)
    assert found.answer is Answer.INFEASIBLE
    # The day of an OPTION comes from the FACT about its start, so the conflict holds both.
    assert found.conflict == (
        "tavern-time",
        "tavern-gives-dinner",
        "diner-time",
        "diner-gives-dinner",
        "few-dinner",
        "lock-tavern",
        "lock-diner",
    )
    assert is_one_conflict(one_day, found.conflict)
    two_days = checked(dinners(on("tavern", 15, 20), on("diner", 16, 20)))
    assert two_days.answer is Answer.FEASIBLE
    assert "few-dinner" in two_days.relies_on
    # The same two dinners are one too many for a limit on the whole TRIP.
    whole = (NOBODY_MUST, at_most(1, "dinner", "sam"))
    assert checked(dinners(on("tavern", 15, 20), on("diner", 16, 20), wants=whole)).answer is (
        Answer.INFEASIBLE
    )


def test_a_day_from_midnight_until_midnight_ends_at_midnight() -> None:
    """11:45 pm and 12:15 am are half an hour apart and on two days."""
    apart = dinners(on("tavern", 15, 23, 45), on("diner", 16, 0, 15), length="PT15M")
    assert checked(apart).answer is Answer.FEASIBLE
    # Midnight in Chicago is 5:00 am in UTC: these two are on one day there, and on two here.
    assert checked(dinners(on("tavern", 15, 23), on("diner", 16, 1))).answer is Answer.FEASIBLE
    # And these two are on two days in UTC, and on one day here.
    assert checked(dinners(on("tavern", 15, 18), on("diner", 15, 20))).answer is (Answer.INFEASIBLE)


def each_day_from(since: str, until: str, **days: str) -> Any:
    """ONE_A_DAY, with a stretch of each day from one time until another in Chicago, and the
    first or the last of its days where they are given."""
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"].update({"from": since, "until": until, **days})
    return limit


def test_a_late_supper_counts_on_the_day_whose_stretch_holds_its_start() -> None:
    """A day from 5 am until 5 am: a supper at 12:30 am is on the day before, with that day's
    dinner, and from midnight until midnight it is on the next."""
    late = (on("tavern", 15, 19), on("diner", 16, 0, 30))
    from_five = checked(dinners(*late, wants=(NOBODY_MUST, each_day_from("05:00", "05:00"))))
    assert from_five.answer is Answer.INFEASIBLE
    assert checked(dinners(*late)).answer is Answer.FEASIBLE


def test_an_option_that_starts_between_two_stretches_counts_on_no_day() -> None:
    """The evenings from 5 pm until 11 pm: a lunch at noon counts on no day, and a supper at
    11:30 pm neither."""
    evenings = (NOBODY_MUST, each_day_from("17:00", "23:00"))
    lunch = (on("tavern", 15, 12), on("diner", 15, 19))
    assert checked(dinners(*lunch, wants=evenings)).answer is Answer.FEASIBLE
    supper = (on("tavern", 15, 19), on("diner", 15, 23, 30))
    assert checked(dinners(*supper, wants=evenings)).answer is Answer.FEASIBLE
    two = (on("tavern", 15, 17), on("diner", 15, 22, 59))
    assert checked(dinners(*two, wants=evenings)).answer is Answer.INFEASIBLE


def test_a_limit_for_each_day_counts_from_its_first_day_up_to_its_last() -> None:
    two = (on("tavern", 15, 12), on("diner", 15, 19))
    later = each_day_from("00:00", "00:00", first_day="2027-05-16")
    assert checked(dinners(*two, wants=(NOBODY_MUST, later))).answer is Answer.FEASIBLE
    sooner = each_day_from("00:00", "00:00", last_day="2027-05-14")
    assert checked(dinners(*two, wants=(NOBODY_MUST, sooner))).answer is Answer.FEASIBLE
    that_day = each_day_from("00:00", "00:00", first_day="2027-05-15", last_day="2027-05-15")
    assert checked(dinners(*two, wants=(NOBODY_MUST, that_day))).answer is Answer.INFEASIBLE


def test_the_planners_choose_a_start_between_two_stretches() -> None:
    """The diner can start from 6 pm until 11:30 pm, and the tavern is at 7 pm. Each evening
    from 5 pm until 11 pm holds one dinner, so the diner starts at 11 pm, after the evening."""
    file = dinners(
        on("tavern", 15, 19),
        within("diner", window(at(18, 0, 15), at(23, 30, 15))),
        wants=(NOBODY_MUST, each_day_from("17:00", "23:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("tavern", "15 19:00"), ("diner", "15 23:00")]


def test_an_option_counts_on_the_day_on_which_it_starts() -> None:
    """A dinner from 11:00 pm to 2:00 am counts on its first day and not on its second."""
    late = on("tavern", 15, 23)
    assert checked(dinners(late, on("diner", 16, 20), length="PT3H")).answer is Answer.FEASIBLE
    assert checked(dinners(on("grill", 15, 12), late, length="PT3H")).answer is Answer.INFEASIBLE


def test_a_limit_for_each_day_can_allow_several() -> None:
    two = (NOBODY_MUST, at_most(2, "dinner", "sam", each_day=True))
    starts = (on("tavern", 15, 12), on("diner", 15, 16), on("grill", 15, 20))
    assert checked(dinners(*starts, wants=two)).answer is Answer.INFEASIBLE
    assert checked(dinners(*starts[:2], on("grill", 16, 20), wants=two)).answer is Answer.FEASIBLE


def test_a_limit_for_each_day_stops_nobody_but_those_for_whom_it_is_a_must() -> None:
    wants = [does_not_mind("dinner", "sam", "alex"), ONE_A_DAY]
    starts = (on("tavern", 15, 12), on("diner", 15, 20))
    options = [stays("tavern", "town"), stays("diner", "town")]
    alone = [lock("tavern", "alex"), lock("diner", "alex")]
    file = trip(["sam", "alex"], ["town"], options, _facts_of(starts), alone, wants=wants)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.persons for step in found.itinerary] == [("alex",), ("alex",)]


def _facts_of(starts: tuple[Any, ...]) -> list[Any]:
    facts: list[Any] = []
    for start in starts:
        name = start["option"]
        facts += [start, lasts(name, "PT1H"), cutoff(name, "PT0S"), satisfies(name, "dinner")]
    return [*facts, every("dinner")]


# Where the planners choose the start, they choose the day.


def test_an_option_at_any_time_moves_to_a_day_that_has_room() -> None:
    """Two dinners at any time after a show at 5:00 pm. The second one starts the next day."""
    show = [on("show", 15, 17), lasts("show", "PT2H"), cutoff("show", "PT0S")]
    options = [stays(name, "town") for name in ("show", "tavern", "diner")]
    facts = [*show, satisfies("show", "dinner", 0)]
    for name in ("tavern", "diner"):
        facts += [any_time(name), lasts(name, "PT1H"), cutoff(name, "PT0S")]
        facts.append(satisfies(name, "dinner"))
    locks = [lock(name, "sam") for name in ("show", "tavern", "diner")]

    def planned(*wants: Any, decisions: tuple[Any, ...] = ()) -> Report:
        stated = [*facts, every("dinner")]
        return checked(
            trip(["sam"], ["town"], options, stated, [*locks, *decisions], wants=list(wants))
        )

    plain = planned(NOBODY_MUST)
    assert shown(plain) == [("show", "15 17:00"), ("tavern", "15 19:00"), ("diner", "15 20:00")]
    daily = planned(NOBODY_MUST, ONE_A_DAY)
    assert daily.answer is Answer.FEASIBLE
    assert shown(daily) == [("show", "15 17:00"), ("tavern", "15 19:00"), ("diner", "16 00:00")]
    # A limit that the plan keeps anyway changes no time of it.
    roomy = planned(NOBODY_MUST, at_most(2, "dinner", "sam", each_day=True))
    assert roomy.itinerary == plain.itinerary
    # Where the TRIP ends at midnight, a dinner moves to the day before the show.
    ends = {"id": "trip-end", "trip_ends_at": at(23, 59, 15)}
    early = planned(NOBODY_MUST, ONE_A_DAY, decisions=(ends,))
    assert early.answer is Answer.FEASIBLE
    assert [step.option for step in early.itinerary] == ["tavern", "show", "diner"]
    assert day_of(early.itinerary[0].start, "America/Chicago") == (
        day_of(early.itinerary[1].start, "America/Chicago") - 1
    )
    # Where the TRIP also starts that morning, there is one day and two dinners.
    starts = {"id": "trip-start", "trip_starts_at": at(9, 0, 15)}
    none = planned(NOBODY_MUST, ONE_A_DAY, decisions=(starts, ends))
    assert none.answer is Answer.INFEASIBLE
    assert {"few-dinner", "trip-start", "trip-end"} <= set(none.conflict)


def test_a_window_is_cut_at_midnight() -> None:
    """One dinner is at 8:00 pm. The other can start from 10:00 pm to 2:00 am."""
    across = within("diner", window(at(22, 0, 15), at(2, 0, 16)))
    found = checked(dinners(on("tavern", 15, 20), across))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("tavern", "15 20:00"), ("diner", "16 00:00")]
    # A window that ends before midnight leaves the second dinner no other day.
    before = within("diner", window(at(22, 0, 15), at(23, 0, 15)))
    assert checked(dinners(on("tavern", 15, 20), before)).answer is Answer.INFEASIBLE


def test_an_option_with_windows_on_two_days_takes_the_day_that_has_room() -> None:
    either = within(
        "diner", window(at(18, 0, 15), at(21, 0, 15)), window(at(18, 0, 16), at(21, 0, 16))
    )
    found = checked(dinners(on("tavern", 15, 19), either))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("tavern", "15 19:00"), ("diner", "16 18:00")]
    free = checked(dinners(on("tavern", 14, 19), either))
    assert shown(free) == [("tavern", "14 19:00"), ("diner", "15 18:00")]


# Against a search that tries every day.


# Stretches of each day, from and until, that a limit can name.
STRETCHES = [
    ("00:00", "00:00"),
    ("05:00", "05:00"),
    ("15:00", "06:00"),
    ("17:00", "23:00"),
    ("12:00", "12:00"),
]


def a_few_days(rng: Random, plain: bool = True) -> File:
    """Three to five dinners for Sam on a few days, in one town.

    A dinner starts at a fixed time on one of two days, or at any time, or in one or two
    windows, of which some run past midnight. Sam is LOCKed into most of them. A FACT says
    of most that they SATISFY the WANT for a dinner. The TRIP has a start or an end half
    the time. Sam takes part in at most one or two dinners that start on one day: from
    midnight until midnight, or half the time another stretch, sometimes from the second
    day on.

    Without ``plain`` there is more: three or four dinners in two towns with a ride of an
    hour between them, Alex beside Sam with a limit of his own, a dinner whose start nobody
    stated, and a dinner that takes between one hour and three.
    """
    most = [3, 3, 4, 5] if plain else [3, 3, 4]
    names = [f"dinner-{number}" for number in range(rng.choice(most))]
    facts: list[Any] = []
    locks: list[Any] = []
    for name in names:
        kind = rng.random()
        if not plain and kind < 0.1:
            pass  # nobody stated when it starts
        elif kind < 0.45:
            facts.append(on(name, rng.choice([15, 15, 16]), rng.choice([0, 12, 20, 23])))
        elif kind < 0.75:
            facts.append(any_time(name))
        else:
            windows: list[Any] = []
            for _ in range(rng.choice([1, 1, 2])):
                day, hour = rng.choice([15, 16]), rng.choice([12, 22])
                windows.append(window(at(hour, 0, day), at((hour + 4) % 24, 0, day + (hour > 19))))
            facts.append(within(name, *windows))
        length = lasts(name, rng.choice(["PT1H", "PT1H", "PT3H"]))
        if not plain and rng.random() < 0.2:
            length = lasts_between(name, "PT1H", "PT3H")
        facts += [length, cutoff(name, "PT0S")]
        degree = rng.choice([10, 10, 10, 0, None])
        if degree is not None:
            facts.append(satisfies(name, "dinner", degree))
        if rng.random() < 0.85:
            who = ["sam"] if plain else rng.choice([["sam"], ["sam"], ["alex"], ["sam", "alex"]])
            locks.append(lock(name, *who))
    if rng.random() < 0.7:
        facts.append(every("dinner"))
    decisions = list(locks)
    if rng.random() < 0.3:
        decisions.append({"id": "trip-start", "trip_starts_at": at(rng.choice([0, 12]), 0, 15)})
    if rng.random() < 0.3:
        decisions.append({"id": "trip-end", "trip_ends_at": at(rng.choice([6, 23]), 59, 16)})
    limit = at_most(rng.choice([1, 1, 2]), "dinner", "sam", each_day=True)
    if rng.random() < 0.5:
        since, until = rng.choice(STRETCHES)
        stretch = limit["itinerary"]["at_most"]["each_day"]
        stretch.update({"from": since, "until": until})
        if rng.random() < 0.2:
            stretch["first_day"] = "2027-05-16"
    if plain:
        options = [stays(name, "town") for name in names]
        return trip(["sam"], ["town"], options, facts, decisions, wants=[NOBODY_MUST, limit])
    options = [stays(name, rng.choice(["town", "town", "shore"])) for name in names]
    wants = [does_not_mind("dinner", "sam", "alex"), limit]
    if rng.random() < 0.5:
        wants.append(at_most(1, "dinner", "alex", id="alex-few", each_day=True))
    ride = way_between("ride", "town", "shore")
    facts.append(takes("ride", "PT1H"))
    return trip(
        ["sam", "alex"], ["town", "shore"], options, facts, decisions, ways=[ride], wants=wants
    )


def test_both_checkers_agree_on_trips_with_a_limit_for_each_day() -> None:
    rng = Random(20261142)
    answered: set[Answer] = set()
    moved = conflicts = 0
    for _ in range(250):
        file = a_few_days(rng)
        found = answers.check(file)
        assert compiler.check(file) == found
        answered.add(found.answer)
        if found.answer is Answer.FEASIBLE:
            assert broken(file, worst_case(file), found.itinerary) == []
            # The day of some dinner is another than with no limit.
            plain = answers.check(replace(file, wants=file.wants[:1]))
            moved += plain.itinerary != found.itinerary
        if found.answer is Answer.INFEASIBLE and "few-dinner" in found.conflict:
            assert is_one_conflict(file, found.conflict)
            conflicts += 1
    assert answered == set(Answer)
    assert moved > 20
    assert conflicts > 10


def test_both_checkers_agree_where_there_is_travel_and_more_is_unknown() -> None:
    rng = Random(20261145)
    answered: set[Answer] = set()
    rides = starts = conflicts = 0
    for _ in range(150):
        file = a_few_days(rng, plain=False)
        found = answers.check(file)
        assert compiler.check(file) == found
        answered.add(found.answer)
        rides += any(step.way is not None for step in found.itinerary)
        starts += any(each.unknown.what == "start" for case in found.missing for each in case)
        conflicts += any(want in found.conflict for want in ("few-dinner", "alex-few"))
        if found.answer is Answer.FEASIBLE and found.robust:
            assert broken(file, worst_case(file), found.itinerary) == []
    assert answered == set(Answer)
    # Of the 150 trips, 47 have a plan with the ride in it, 35 depend on a start that nobody
    # stated, and 8 have a conflict that holds a limit.
    assert rides > 35
    assert starts > 25
    assert conflicts > 4


def test_more_days_to_try_change_no_report(monkeypatch: pytest.MonkeyPatch) -> None:
    """The search tries so many days on for an OPTION with no latest start, and no more.

    With three times as many days, the reports are the same.
    """
    rng = Random(20261143)
    files = [a_few_days(rng) for _ in range(50)]
    usual = [answers.check(file) for file in files]

    def three_times_as_many(counted: int, timed: int = 0, over: int = 0, longer: int = 0) -> int:
        return 9 * counted + 6 * timed + 9 * over + 6 * longer + 9

    monkeypatch.setattr(reference, "most_days_on", three_times_as_many)
    assert [answers.check(file) for file in files] == usual


def works_by_trying_every_day(file: File) -> bool:
    """Whether Sam can do every dinner he is LOCKed into, by trying every order and day.

    This is for a FILE of ``dinners`` with a fixed start or a start at any time for each,
    and Sam LOCKed into all. It knows nothing of the rule for start times. It goes through
    every order of the dinners and, for each dinner at any time, every piece of time from a
    week before the first fixed start to a week after the last, cut where a date changes and
    where the stretch of a limit starts and ends. In each piece a dinner starts as early as
    the dinner before it allows.
    """
    limits = [want.at_most for want in file.wants if want.at_most is not None]
    stretches = [limit.stretch for limit in limits if limit.stretch is not None]
    terms = worst_case(file).terms
    fixed = [terms[option.id].fixed_start for option in file.options]
    known = [moment for moment in fixed if moment is not None] or [instant(at(12))]
    first, last = min(known) - 7 * 86_400, max(known) + 7 * 86_400
    changes = {mark for each in stretches for mark in date_changes(each.zone, first + 1, last)}
    for each in stretches:
        for day in range(day_of(first, each.zone) - 1, day_of(last, each.zone) + 1):
            changes.update(mark for mark in stretch_of(each, day) if first < mark <= last)
    marks = [first, *sorted(changes), last + 1]
    days = list(pairwise(marks))
    lengths = [terms[option.id].shortest for option in file.options]
    free = [index for index, moment in enumerate(fixed) if moment is None]
    for order in permutations(range(len(fixed))):
        for chosen in product(days, repeat=len(free)):
            held = dict(zip(free, chosen, strict=True))
            clock = -(10**18)
            starts: dict[int, int] = {}
            for index in order:
                at_fixed = fixed[index]
                if at_fixed is not None:
                    start = at_fixed
                    if start < clock:
                        break
                else:
                    opens, closes = held[index]
                    start = max(clock, opens)
                    if start >= closes:
                        break
                starts[index] = start
                clock = start + lengths[index]
            else:
                kept = True
                for limit in limits:
                    each = limit.stretch
                    assert each is not None
                    on = [stretch_holding(each, starts[index]) for index in range(len(fixed))]
                    taken = [day for day in on if day is not None]
                    kept = kept and all(taken.count(day) <= (limit.times or 0) for day in taken)
                if kept:
                    return True
    return False


def stretch_holding(each: EachDay, moment: int) -> int | None:
    """The day whose stretch holds a time, worked out from the stretches of its date and the
    date before it."""
    near = day_of(moment, each.zone)
    for day in (near - 1, near):
        opens, closes = stretch_of(each, day)
        if opens <= moment < closes:
            return day
    return None


def test_the_search_finds_a_day_whenever_trying_every_day_does() -> None:
    rng = Random(20261144)
    feasible = 0
    for _ in range(150):
        count = rng.choice([2, 3, 3, 4])
        starts: list[Any] = []
        for number in range(count):
            name = f"dinner-{number}"
            if rng.random() < 0.5:
                starts.append(on(name, rng.choice([15, 15, 16]), rng.choice([0, 12, 20, 23])))
            else:
                starts.append(any_time(name))
        limit = at_most(rng.choice([1, 1, 2]), "dinner", "sam", each_day=True)
        since, until = rng.choice(STRETCHES)
        limit["itinerary"]["at_most"]["each_day"].update({"from": since, "until": until})
        wants: list[Any] = [NOBODY_MUST, limit]
        if rng.random() < 0.3:
            utc = at_most(rng.choice([1, 2]), "dinner", "sam", each_day=True, id="few-utc")
            since, until = rng.choice(STRETCHES)
            utc["itinerary"]["at_most"]["each_day"].update(
                {"from": since, "until": until, "time_zone": rng.choice(["UTC", "Asia/Tokyo"])}
            )
            wants.append(utc)
        file = dinners(*starts, length=rng.choice(["PT1H", "PT3H"]), wants=tuple(wants))
        found = checked(file)
        works = works_by_trying_every_day(file)
        assert (found.answer is Answer.FEASIBLE) == works
        feasible += works
    assert 30 < feasible < 140


def test_a_trip_on_more_days_than_the_solver_cuts_time_into_gets_the_same_report() -> None:
    """A dinner can start in May 2027 or in May 2037. That is more days than the solver
    tells apart, so its search hands the TRIP to the reference checker's."""
    later = "2037-05-15T18:00:00-05:00[America/Chicago]"
    either = within("diner", window(at(18, 0, 15), at(21, 0, 15)), window(later, later))
    file = dinners(on("tavern", 15, 19), either)
    with pytest.raises(compiler.DoesNotFit):
        compiler.works(file, worst_case(file))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.option for step in found.itinerary] == ["tavern", "diner"]
    assert found.itinerary[1].start == instant(later)


def test_the_days_to_try_start_from_the_plain_day_then_go_on_then_back() -> None:
    """An OPTION can start from Thursday to Sunday, and the plain timing puts it on Friday
    evening. The days to try are Friday, then Saturday and Sunday, then Thursday."""
    days_to_start_on = reference._days_to_start_on  # pyright: ignore[reportPrivateUsage]
    chicago = ("America/Chicago",)
    first, last = instant(at(12, 0, 13)), instant(at(20, 0, 16))
    friday = instant(at(18, 0, 14))
    midnight = [instant(at(0, 0, day)) for day in (14, 15, 16)]
    assert days_to_start_on(chicago, [(first, last)], friday) == [
        (midnight[0], midnight[1] - 1),
        (midnight[1], midnight[2] - 1),
        (midnight[2], last),
        (first, midnight[0] - 1),
    ]
    # Two clocks: a piece lies on one day by each.
    both = ("America/Chicago", "Asia/Tokyo")
    pieces = days_to_start_on(both, [(friday, instant(at(18, 0, 15)))], friday)
    assert [at_local(since) for since, _ in pieces] == ["14 18:00", "15 00:00", "15 10:00"]
    assert days_to_start_on(chicago, [(last, first)], friday) == []
    # Two stretches far apart, and a plain start in neither: the nearest piece comes first.
    later = instant(at(9, 0, 25))
    pieces = days_to_start_on(chicago, [(first, midnight[0] - 1), (later, later + 3600)], friday)
    assert pieces == [(first, midnight[0] - 1), (later, later + 3600)]


SECONDS_TO_LOOK_AT = [
    (zone, moment + shift)
    for zone in ("UTC", "Etc/GMT+1", "Etc/GMT-1", "Etc/GMT-14", "Etc/GMT+12", "Asia/Kolkata")
    for moment in (-62_135_596_800, 253_402_300_799)
    for shift in (-14 * 3600, 2 * 3600, 12 * 3600)
]


@pytest.mark.parametrize(("zone", "moment"), SECONDS_TO_LOOK_AT)
def test_the_day_changes_where_a_look_at_every_second_says(zone: str, moment: int) -> None:
    """Near the first and the last second of the years 1 to 9999 the clocks of a zone first
    show a date, and show one no more. Each second of four hours around such a time says
    which day it is on, as the limit counts it."""
    first, last = moment - 2 * 3600, moment + 2 * 3600
    seen = [
        each
        for each in range(first, last + 1)
        if reference.day_in(zone, each) != reference.day_in(zone, each - 1)
    ]
    assert reference.day_changes(zone, first, last) == seen


def test_no_clock_is_a_whole_day_ahead_of_utc_or_behind_it() -> None:
    """The search for a day to hold an OPTION to counts on this."""
    from agloe.file import _zone, _zone_names  # pyright: ignore[reportPrivateUsage]

    furthest = max(
        abs(offset.total_seconds())
        for name in _zone_names()
        for zone in [_zone(name)]
        for year in (2, *range(1800, 2101))
        for month in (1, 7)
        for offset in [datetime(year, month, 1, tzinfo=UTC).astimezone(zone).utcoffset()]
        if offset is not None
    )
    assert 15 * 3600 < furthest < 86_400


def test_the_day_is_on_the_clocks_that_the_limit_names() -> None:
    """Dinner at 10:00 pm and at 1:00 am in Chicago are on two days there and on one in
    UTC. An unused show whose time a FACT states in UTC comes first in the FILE, so it
    decides the clocks of the report. It decides nothing about the limit."""
    late = (on("tavern", 15, 22), on("diner", 16, 1))
    show = [
        stays("show", "town"),
        {
            "id": "show-time",
            "option": "show",
            "starts_at": "2027-05-15T12:00:00+00:00[UTC]",
            "at": FOUND,
        },
        lasts("show", "PT1H"),
        cutoff("show", "PT0S"),
        satisfies("show", "dinner", 0),
    ]
    plain = dinners(*late)
    with_the_show = trip(
        ["sam"],
        ["town"],
        [show[0], stays("tavern", "town"), stays("diner", "town")],
        [*show[1:], *_facts_of(late)],
        [lock("tavern", "sam"), lock("diner", "sam")],
        wants=[NOBODY_MUST, ONE_A_DAY],
    )
    assert (plain.zone, with_the_show.zone) == ("America/Chicago", "UTC")
    assert checked(plain).answer is Answer.FEASIBLE
    assert checked(with_the_show).answer is Answer.FEASIBLE
    # The limit by the clocks of UTC: one day, and the conflict needs no other record.
    utc = at_most(1, "dinner", "sam", each_day=True)
    utc["itinerary"]["at_most"]["each_day"]["time_zone"] = "UTC"
    found = checked(dinners(*late, wants=(NOBODY_MUST, utc)))
    assert found.answer is Answer.INFEASIBLE
    assert is_one_conflict(dinners(*late, wants=(NOBODY_MUST, utc)), found.conflict)


def test_a_limit_for_each_day_names_a_time_zone_from_the_database() -> None:
    for part in ("from", "until", "time_zone"):
        limit = at_most(1, "dinner", "sam", each_day=True)
        del limit["itinerary"]["at_most"]["each_day"][part]
        with pytest.raises(FileError, match="/wants/1/itinerary"):
            dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, limit))
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"]["time_zone"] = "Mars/Olympus"
    with pytest.raises(FileError, match="Mars/Olympus is not a time zone"):
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, limit))


def a_crossing_closed_for_days(day: int = 22) -> File:
    """Sam has dinner on 10 May, and a second dinner at any time, and must end the TRIP at
    the shore. Nobody crosses to the shore from 10 May to the given day."""
    starts = (on("pizza", 10, 18), any_time("steak"))
    closed = {
        "id": "no-crossing",
        "complete": {
            "from": "town",
            "to": "shore",
            "leaving": {"earliest": at(0, 0, 10), "latest": at(23, 59, day)},
        },
        "at": FOUND,
    }
    return trip(
        ["sam"],
        ["town", "shore"],
        [stays("pizza", "town"), stays("steak", "town")],
        [*_facts_of(starts), closed],
        [lock("pizza", "sam"), lock("steak", "sam")],
        wants=[NOBODY_MUST, ONE_A_DAY, ends_at("shore", "sam")],
    )


def test_days_further_away_change_no_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The crossing is closed for days, and the TRIP depends on a way that is found. The
    search for a day reaches past the end of the closed span, so a search that goes further
    changes nothing."""
    files = [a_crossing_closed_for_days(day) for day in (12, 17, 22, 28)]
    usual = [checked(file) for file in files]
    assert {found.answer for found in usual} == {Answer.UNDETERMINED}

    def far(counted: int, timed: int = 0, over: int = 0, longer: int = 0) -> int:
        return 20 * counted + 20 * timed + 20 * over + 20 * longer + 20

    monkeypatch.setattr(reference, "most_days_on", far)
    assert [answers.check(file) for file in files] == usual


def test_a_long_stay_ties_a_dinner_to_a_time_far_away() -> None:
    """Nobody crosses to the shore until 10 June. Before the crossing Sam stays two weeks in
    town, and before that has a second dinner at any time. The first dinner is on 10 May.
    In the world in which a crossing is found, the second dinner moves on to the next day,
    and the stay follows it. The crossing waits until it opens again."""
    starts = (on("pizza", 10, 18), any_time("steak"))
    closed = {
        "id": "no-crossing",
        "complete": {
            "from": "town",
            "to": "shore",
            "leaving": {
                "earliest": at(0, 0, 10),
                "latest": "2027-06-10T23:59:59-05:00[America/Chicago]",
            },
        },
        "at": FOUND,
    }
    trek = [any_time("trek"), lasts("trek", "PT336H"), cutoff("trek", "PT0S")]
    trek.append(satisfies("trek", "dinner", 0))
    file = trip(
        ["sam"],
        ["town", "shore"],
        [stays("pizza", "town"), stays("steak", "town"), stays("trek", "town")],
        [*_facts_of(starts), *trek, closed],
        [
            *(lock(name, "sam") for name in ("pizza", "steak", "trek")),
            {"id": "trip-start", "trip_starts_at": at(0, 0, 10)},
            {"id": "trip-end", "trip_ends_at": "2027-06-15T23:59:59-05:00[America/Chicago]"},
        ],
        wants=[NOBODY_MUST, ONE_A_DAY, ends_at("shore", "sam")],
    )
    assert checked(file).answer is Answer.UNDETERMINED
    world = next(iter(best_cases(Remaining(file))))
    plan = reference.first_shown(file, world)
    assert plan is not None
    when = {step.option: local(step.start, "America/Chicago") for step in plan}
    assert (when["steak"].month, when["steak"].day, when["trek"].day) == (5, 11, 11)
    assert broken(file, world, plan) == []


def test_a_day_in_the_first_year() -> None:
    """Two dinners on 1 January of the year 1, by the clocks of UTC+1. The second one can
    start late enough to be on the next day there."""
    first = "0001-01-01T21:00:00+00:00[UTC]"
    late = within(
        "diner", window("0001-01-01T22:00:00+00:00[UTC]", "0001-01-02T00:00:00+00:00[UTC]")
    )
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"]["time_zone"] = "Etc/GMT-1"
    starts = ({"id": "tavern-time", "option": "tavern", "starts_at": first, "at": FOUND}, late)
    found = checked(dinners(*starts, wants=(NOBODY_MUST, limit)))
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[1].start - found.itinerary[0].start == 2 * 3600


def test_an_order_that_a_limit_changes_is_listed_by_the_rule() -> None:
    """Alex's second dinner moves to midnight, when Sam's visit starts too. The visit comes
    first in the listing: it is free at that instant and ranks before the dinner."""
    chicago = "2027-05-{}T{}:00-05:00[America/Chicago]".format
    limit = at_most(1, "dinner", "alex", each_day=True)
    facts: list[Any] = [
        {"id": "a-time", "option": "a", "starts_at": chicago("16", "00:00"), "at": FOUND},
        {"id": "b-time", "option": "b", "starts_at": chicago("16", "00:00"), "at": FOUND},
        any_time("n"),
        lasts("n", "PT0S"),
        on("d", 15, 22),
        lasts("d", "PT30M"),
        lies_at("k", "town"),
        requires_object("a", "k"),
        requires_object("b", "k"),
        every_use("k"),
        every_transfer("k"),
        satisfies("n", "dinner"),
        satisfies("d", "dinner"),
        every("dinner"),
        hands_over("d", "k"),
    ]
    file = trip(
        ["alex", "sam"],
        ["town", "hill"],
        [stays("d", "town"), moves("a", "town", "hill"), stays("b", "town"), stays("n", "town")],
        facts,
        [lock("a", "alex"), lock("b", "sam"), lock("n", "alex"), lock("d", "alex")],
        wants=[does_not_mind("dinner", "alex"), limit],
        objects=["k"],
    )
    found = checked(file)
    assert [step.option for step in found.itinerary] == ["d", "b", "n", "a"]


def in_the_year_1(*times: str) -> list[str]:
    """Times on 1 January of the year 1, in UTC."""
    return [f"0001-01-01T{each}:00+00:00[UTC]" for each in times]


def test_the_day_changes_where_the_clocks_first_show_a_date() -> None:
    """By the clocks of Etc/GMT+1, an hour behind UTC, the year 1 starts at 1:00 am in UTC.
    Before that the clocks show no date, and the day is another one. So one dinner at 12:05
    am and another at 1:00 am or later are on two days."""
    early, opens, closes, starts, ends = in_the_year_1("00:05", "00:30", "01:30", "00:00", "02:00")
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"]["time_zone"] = "Etc/GMT+1"
    file = dinners(
        {"id": "a-time", "option": "a", "starts_at": early, "at": FOUND},
        within("b", window(opens, closes)),
        length="PT15M",
        wants=(NOBODY_MUST, limit),
        decisions=({"id": "start", "trip_starts_at": starts}, {"id": "end", "trip_ends_at": ends}),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[1].start == instant(in_the_year_1("01:00")[0])


def test_two_dinners_on_the_first_day_by_the_clocks_of_utc() -> None:
    early, opens, closes = in_the_year_1("10:00", "12:00", "13:00")
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"]["time_zone"] = "UTC"
    file = dinners(
        {"id": "a-time", "option": "a", "starts_at": early, "at": FOUND},
        within("b", window(opens, closes)),
        length="PT15M",
        wants=(NOBODY_MUST, limit),
    )
    assert checked(file).answer is Answer.INFEASIBLE


def test_a_long_retreat_can_start_on_any_day_before_the_trip_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Supper is on 1 January, and a retreat of 42 days that counts as a dinner can start
    at any time. The TRIP ends on 1 May, so the retreat starts on 20 March at the latest.
    Each day up to then can hold it."""
    utc = "2027-{}T{}:00+00:00[UTC]".format
    limit = at_most(1, "dinner", "sam", each_day=True)
    limit["itinerary"]["at_most"]["each_day"]["time_zone"] = "UTC"
    trek = [any_time("retreat"), lasts("retreat", "PT1008H"), cutoff("retreat", "PT0S")]
    file = trip(
        ["sam"],
        ["town"],
        [stays("supper", "town"), stays("retreat", "town")],
        [
            {
                "id": "supper-time",
                "option": "supper",
                "starts_at": utc("01-01", "19:00"),
                "at": FOUND,
            },
            lasts("supper", "PT1H"),
            cutoff("supper", "PT0S"),
            satisfies("supper", "dinner"),
            *trek,
            satisfies("retreat", "dinner"),
            every("dinner"),
        ],
        [
            lock("supper", "sam"),
            lock("retreat", "sam"),
            {"id": "start", "trip_starts_at": utc("01-01", "00:00")},
            {"id": "end", "trip_ends_at": utc("05-01", "00:00")},
        ],
        wants=[NOBODY_MUST, limit],
    )
    days_to_start_on = reference._days_to_start_on  # pyright: ignore[reportPrivateUsage]
    tried: list[tuple[int, int]] = []

    def noted(
        zones: tuple[str, ...],
        stretches: list[tuple[int, int]],
        plain: int,
        clocks: tuple[tuple[str, int, int], ...] = (),
    ) -> list[tuple[int, int]]:
        pieces = days_to_start_on(zones, stretches, plain, clocks)
        tried.extend(pieces)
        return pieces

    monkeypatch.setattr(reference, "_days_to_start_on", noted)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    # The retreat moves to 2 January, and the search held every day up to 20 March ready.
    assert found.itinerary[1].start == instant(utc("01-02", "00:00"))
    last = instant(utc("03-20", "00:00"))
    assert (last, last) in tried
    assert len({since for since, _ in tried}) == 79


def test_a_week_of_dinners_at_any_time() -> None:
    """Sam has four dinners, a stay of 18 hours and one of 30, all at any time, in a TRIP of
    a week, and must end it at the shore. Nobody crosses there until the last day."""
    names = ["d0", "d1", "d2", "d3"]
    facts: list[Any] = []
    for name in names:
        facts += [any_time(name), lasts(name, "PT1H"), cutoff(name, "PT0S")]
        facts.append(satisfies(name, "dinner"))
    for name, length in (("s18", "PT18H"), ("s30", "PT30H")):
        facts += [any_time(name), lasts(name, length), cutoff(name, "PT0S")]
        facts.append(satisfies(name, "dinner", 0))
    leaving = {"earliest": at(0, 0, 10), "latest": at(23, 59, 15)}
    closed = {
        "id": "no-crossing",
        "complete": {"from": "town", "to": "shore", "leaving": leaving},
        "at": FOUND,
    }
    everything = [*names, "s18", "s30"]
    file = trip(
        ["sam"],
        ["town", "shore"],
        [stays(name, "town") for name in everything],
        [*facts, every("dinner"), closed],
        [
            *(lock(name, "sam") for name in everything),
            {"id": "start", "trip_starts_at": at(0, 0, 10)},
            {"id": "end", "trip_ends_at": at(23, 59, 16)},
        ],
        wants=[NOBODY_MUST, ONE_A_DAY, ends_at("shore", "sam")],
    )
    assert checked(file).answer is Answer.UNDETERMINED


# Where the date changes.

ODD_CLOCKS = [
    ("UTC", (2027, 5, 14)),
    ("America/Chicago", (2027, 3, 12)),  # the clocks go forward at 2:00 am
    ("America/Chicago", (2027, 11, 5)),  # and back
    ("America/St_Johns", (2006, 10, 27)),  # back at 12:01 am: a date comes twice
    ("America/St_Johns", (2006, 3, 31)),  # forward at 12:01 am
    ("Pacific/Apia", (2011, 12, 28)),  # a date that never was
    ("America/Sao_Paulo", (2017, 10, 13)),  # forward at midnight
    ("America/Sao_Paulo", (2018, 2, 16)),  # back at midnight
    ("America/Havana", (2022, 11, 4)),  # back at 1:00 am
    ("Australia/Lord_Howe", (2027, 4, 2)),  # back by half an hour
]


@pytest.mark.parametrize(("zone", "day"), ODD_CLOCKS)
def test_the_date_changes_where_a_look_at_every_minute_says(
    zone: str, day: tuple[int, int, int]
) -> None:
    first = int(datetime(*day, tzinfo=UTC).timestamp())
    last = first + 4 * 86_400
    # Every offset in these years is one of whole minutes, and so is every time at which
    # the clocks move. So the date changes at whole minutes only.
    seen = [
        moment
        for moment in range(first, last + 1, 60)
        if day_of(moment, zone) != day_of(moment - 1, zone)
    ]
    assert date_changes(zone, first, last) == seen
    assert len(seen) >= 3


def test_a_date_can_come_twice_and_a_date_can_be_left_out() -> None:
    first = int(datetime(2006, 10, 28, 12, tzinfo=UTC).timestamp())
    changes = date_changes("America/St_Johns", first, first + 86_400)
    days = [day_of(moment, "America/St_Johns") for moment in changes]
    # 29 October starts, a minute later the clocks show 28 October again, and an hour on
    # 29 October starts once more.
    assert [day - days[0] for day in days] == [0, -1, 0]
    assert [after - before for before, after in pairwise(changes)] == [60, 3540]
    first = int(datetime(2011, 12, 30, tzinfo=UTC).timestamp())
    (change,) = date_changes("Pacific/Apia", first, first + 86_400)
    assert day_of(change, "Pacific/Apia") - day_of(change - 1, "Pacific/Apia") == 2
    assert date_changes("UTC", first + 1, first + 86_399) == []
    assert date_changes("UTC", first, first - 1) == []


# The words.


def test_a_limit_for_each_day_in_words() -> None:
    file = dinners(on("tavern", 15, 20), on("diner", 16, 20))
    said = report.as_text(file, checked(file))
    assert (
        "  few-dinner: few-dinner is a must for sam: to take part in at most 1 OPTION that"
        " SATISFIES dinner on any one day, from 12:00 am until 12:00 am the next day by the"
        " clocks of America/Chicago"
    ) in said


# The page.


def test_the_page_is_sent_that_a_limit_is_for_each_day() -> None:
    file = dinners(on("tavern", 15, 20), on("diner", 16, 20))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    assert sent["wants"][1]["at_most"] == {
        "times": 1,
        "duration": None,
        "of": "dinner",
        "each_day": {
            "from": "00:00",
            "until": "00:00",
            "time_zone": "America/Chicago",
            "first_day": None,
            "last_day": None,
        },
    }
    (shown_wants,) = all_wants([sent])
    assert shown_wants["wants"][1]["holds"] == (
        "sam must take part in at most 1 OPTION that SATISFIES dinner on any one day, from"
        " 12:00 am until 12:00 am the next day by the clocks of America/Chicago."
    )
