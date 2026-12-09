"""A WANT about when an OPTION is over can ask that it is not over before a time: "not up
before 7", "not back before Friday". Where the planners choose how long such an OPTION takes,
they choose a length that keeps to it, the shortest with which the plan works. Where the world
chooses, a plan that works may rely on any length of the range, and a ROBUST plan holds with
the shortest."""

from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import File, FileError, TimeOfDay, instant
from tests.stories import (
    any_time,
    at,
    at_most,
    cutoff,
    does_not_mind,
    every,
    holding,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lock,
    satisfies,
    stays,
    trip,
    wanted,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_limits_each_day import ONE_A_DAY, on
from tests.test_times_of_day import NOBODY_MUST, checked, late, moment

CHICAGO = "America/Chicago"


def not_before(
    earliest: str | None,
    *persons: str,
    of: str = "dinner",
    id: str = "not-before",
    latest: str | None = None,
    first: str | None = None,
) -> Any:
    """A WANT about when an OPTION is over: not before this time, a must for these PERSONs,
    Sam by default. ``latest`` is a time it is over by too, and ``first`` the date of the
    time, or the date it is not over before where there is no time."""
    ends: dict[str, str] = {"of": of, "time_zone": CHICAGO}
    for key, value in (("not_before", earliest), ("not_after", latest), ("first_day", first)):
        if value is not None:
            ends[key] = value
    holders = [holding(person, 10) for person in persons or ("sam",)]
    return wanted({"id": id, "name": id, "itinerary": {"ends": ends}, "holders": holders})


def a_dinner(*facts: Any, wants: tuple[Any, ...]) -> File:
    """A dinner that Sam is LOCKed into, with these FACTs about when it starts and how long it
    takes."""
    return trip(
        ["sam"],
        ["town"],
        [stays("dinner-1", "town")],
        [*facts, cutoff("dinner-1", "PT0S"), satisfies("dinner-1", "dinner"), every("dinner")],
        [lock("dinner-1", "sam")],
        wants=list(wants),
    )


def taken(found: Any) -> list[tuple[int, int | None]]:
    """The start and the length of each OPTION of the plan."""
    return [
        (step.start, None if step.end is None else step.end - step.start)
        for step in found.itinerary
        if step.option is not None
    ]


HOUR = 3600


# The format.


def test_a_want_can_ask_that_an_option_is_not_over_before_a_time() -> None:
    file = a_dinner(
        on("dinner-1", 15, 19), lasts("dinner-1", "PT1H"), wants=(NOBODY_MUST, not_before("21:00"))
    )
    assert file.wants[1].time_of_day == TimeOfDay("dinner", CHICAGO, 21 * HOUR, None, True)


def test_it_can_name_a_date() -> None:
    file = a_dinner(
        on("dinner-1", 15, 19),
        lasts("dinner-1", "PT1H"),
        wants=(NOBODY_MUST, not_before(None, first=SUNDAY)),
    )
    timing = TimeOfDay("dinner", CHICAGO, None, None, True, first=SUNDAY_IS)
    assert file.wants[1].time_of_day == timing


def test_its_first_date_comes_no_later_than_its_last() -> None:
    want = not_before("07:00", first=SUNDAY)
    want["itinerary"]["ends"]["last_day"] = "2027-05-15"
    with pytest.raises(FileError):
        a_dinner(on("dinner-1", 15, 19), lasts("dinner-1", "PT1H"), wants=(NOBODY_MUST, want))


SUNDAY = "2027-05-16"
SUNDAY_IS = 740117  # as ``day_of`` numbers 16 May 2027


# The time.

SEVEN = TimeOfDay("night", CHICAGO, 7 * HOUR, None, True)


@pytest.mark.parametrize(
    ("start", "minutes", "keeps"),
    [
        # From 10 pm to 7:30 am, and to 7 am: not over before 7 am.
        ((22, 0), 9 * 60 + 30, True),
        ((22, 0), 9 * 60, True),
        # From 10 pm to 6 am: over before 7 am.
        ((22, 0), 8 * 60, False),
        # From 7 am, it is not over before 7 am, however short.
        ((7, 0), 0, True),
        # From 7:30 am to 8 am: over long before 7 am comes again. A breakfast does not keep
        # to "not up before 7": the WANT is about the night.
        ((7, 30), 30, False),
    ],
)
def test_an_option_is_not_over_before_the_first_such_time_after_it_starts(
    start: tuple[int, int], minutes: int, keeps: bool
) -> None:
    begins = moment(*start)
    assert SEVEN.keeps(begins, begins + minutes * 60) is keeps


def test_an_option_that_nobody_knows_the_end_of_might_be_over_before_it() -> None:
    assert not SEVEN.keeps(moment(22), None)


def test_a_date_holds_the_time_whenever_the_option_starts() -> None:
    sunday = TimeOfDay("night", CHICAGO, None, None, True, first=SUNDAY_IS)
    assert sunday.keeps(moment(9), instant(at(0, day=16)))
    assert not sunday.keeps(moment(9), instant(at(23, 59, day=15)))


# The checkers.


def test_the_planners_choose_a_length_that_keeps_to_it() -> None:
    """Dinner starts at 7 pm and takes between one hour and four, as the planners choose, and
    Sam wants it not over before 9 pm: it takes two hours, the shortest that keeps to that."""
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_as_chosen("dinner-1", "PT1H", "PT4H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(19), 2 * HOUR)]


def test_the_length_is_chosen_before_the_start() -> None:
    """Dinner can start from 5 pm to 9 pm. Starting at 9 pm, an hour keeps to "not over before
    9 pm". So it takes an hour, and the earliest start that keeps to that is 8 pm."""
    file = a_dinner(
        within("dinner-1", window(at(17), at(21))),
        lasts_as_chosen("dinner-1", "PT1H", "PT4H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    assert taken(checked(file)) == [(moment(20), HOUR)]


def test_a_length_that_cannot_reach_it_rules_out_every_plan() -> None:
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_as_chosen("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, not_before("23:00")),
    )
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    records = ("dinner-1-time", "dinner-1-length", "dinner-1-gives-dinner", "not-before")
    assert is_one_conflict(file, (*records, "lock-dinner-1"))


def test_a_fixed_length_starts_late_enough() -> None:
    file = a_dinner(
        within("dinner-1", window(at(17), at(21))),
        lasts("dinner-1", "PT1H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    assert taken(checked(file)) == [(moment(20), HOUR)]


def test_a_plan_may_rely_on_any_length_the_world_may_choose() -> None:
    """Dinner takes between one hour and three, as the world chooses. A plan can rely on two
    hours, and it is not ROBUST: with one hour it would be over before 9 pm."""
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_between("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(19), 2 * HOUR)]
    assert found.robust is False
    assert found.at_worst
    assert "not-before" in report.as_text(file, found)


def test_a_robust_plan_holds_with_the_shortest_length() -> None:
    """Starting at 8 pm, dinner is not over before 9 pm however long it takes."""
    file = a_dinner(
        within("dinner-1", window(at(19), at(20))),
        lasts_between("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.robust is True
    assert taken(found)[0][0] == moment(20)


def test_an_unknown_length_might_be_long_enough() -> None:
    """Nobody knows how long dinner takes: in the worst case it might be over at once, and
    in the best case it takes as long as the plan needs."""
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))), wants=(NOBODY_MUST, not_before("21:00"))
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    said = "The trip works if the FILE says how long dinner-1 takes, and the plan works with it."
    assert said in report.as_text(file, found)


def test_a_length_comes_before_what_follows() -> None:
    """A night from 10 pm, as long as the planners choose, then breakfast for an hour: not up
    before 7 am, the night takes nine hours, and breakfast starts at 7 am."""
    file = trip(
        ["sam"],
        ["town"],
        [stays("night", "town"), stays("breakfast", "town")],
        [
            on("night", 15, 22),
            lasts_as_chosen("night", "PT6H", "PT12H"),
            any_time("breakfast"),
            lasts("breakfast", "PT1H"),
            *(cutoff(name, "PT0S") for name in ("night", "breakfast")),
            satisfies("night", "sleep"),
            satisfies("breakfast", "breakfast-time"),
            every("sleep"),
            every("breakfast-time"),
        ],
        [lock("night", "sam"), lock("breakfast", "sam")],
        wants=[
            does_not_mind("sleep", "sam"),
            does_not_mind("breakfast-time", "sam"),
            not_before("07:00", of="sleep"),
            late("07:00", "07:00", of="breakfast-time"),
        ],
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(22), 9 * HOUR), (moment(7, day=16), HOUR)]


def test_a_latest_end_holds_the_length_back() -> None:
    """The night has to be over by 6 am too: no length keeps to both."""
    file = a_dinner(
        on("dinner-1", 15, 22),
        lasts_as_chosen("dinner-1", "PT6H", "PT12H"),
        wants=(NOBODY_MUST, not_before("07:00", latest="06:00")),
    )
    assert checked(file).answer is Answer.INFEASIBLE


def test_a_date_with_no_time() -> None:
    """Not over before Sunday begins: a stay from Saturday 6 pm, as long as the planners choose
    between one hour and two days, takes six hours."""
    file = a_dinner(
        on("dinner-1", 15, 18),
        lasts_as_chosen("dinner-1", "PT1H", "PT48H"),
        wants=(NOBODY_MUST, not_before(None, first=SUNDAY)),
    )
    assert taken(checked(file)) == [(moment(18), 6 * HOUR)]


def test_it_asks_nothing_of_a_holder_at_zero() -> None:
    want = not_before("23:00")
    want["holders"][0]["degree"] = 0
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_as_chosen("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, want),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(19), HOUR)]


def test_a_limit_on_the_time_spent_counts_the_length_the_plan_relies_on() -> None:
    """At most an hour and a half of dinner on the whole trip: a dinner that has to run from
    7 pm to 9 pm spends two."""
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_as_chosen("dinner-1", "PT1H", "PT4H"),
        wants=(NOBODY_MUST, not_before("21:00"), at_most_time("PT1H30M")),
    )
    assert checked(file).answer is Answer.INFEASIBLE


def at_most_time(seconds: str, each_day: bool = False) -> Any:
    """A limit on the time Sam spends in dinners, on the whole trip or each day."""
    return at_most(seconds, "dinner", "sam", id="at-most", each_day=each_day)


# Both checkers, and the shortest length.


def random_file(rng: Random) -> File:
    """One to three dinners, each with a start, a length of each kind and a WANT about when it
    is over, and some with a time to start or a limit for each day too."""
    clock = ["00:00", "06:30", "07:00", "12:00", "19:00", "21:00", "22:30"]
    options: list[Any] = []
    facts: list[Any] = []
    for number in range(rng.randint(1, 3)):
        name = f"dinner{number}"
        day = rng.choice([15, 16])
        kind = rng.random()
        if kind < 0.3:
            facts.append(on(name, day, rng.randrange(24), rng.choice([0, 30])))
        elif kind < 0.8:
            first, last = rng.randrange(24), rng.randint(0, 6)
            last += first
            closes = at(last % 24, day=day + last // 24)
            facts.append(within(name, window(at(first, day=day), closes)))
        else:
            facts.append(any_time(name))
        length = rng.random()
        shortest = rng.choice(["PT0S", "PT30M", "PT1H", "PT3H"])
        longest = rng.choice(["PT3H", "PT9H", "PT23H", "PT30H"])
        if length < 0.3:
            facts.append(lasts(name, rng.choice(["PT30M", "PT1H", "PT3H", "PT23H"])))
        elif length < 0.6:
            facts.append(lasts_as_chosen(name, shortest, longest))
        elif length < 0.9:
            facts.append(lasts_between(name, shortest, longest))
        facts += [cutoff(name, "PT0S"), satisfies(name, "dinner")]
        options.append(stays(name, "town"))
    wants: list[Any] = [
        NOBODY_MUST,
        not_before(
            rng.choice(clock),
            latest=rng.choice([None, None, *clock]),
            first=rng.choice([None, None, None, "2027-05-15", SUNDAY]),
        ),
    ]
    if rng.random() < 0.3:
        wants.append(late(rng.choice(clock), rng.choice([*clock, None])))
    if rng.random() < 0.3:
        wants.append(ONE_A_DAY)
    if rng.random() < 0.2:
        wants.append(at_most_time(rng.choice(["PT2H", "PT8H"]), each_day=rng.random() < 0.5))
    names = [option["id"] for option in options]
    return trip(
        ["sam"],
        ["town"],
        options,
        [*facts, every("dinner")],
        [lock(name, "sam") for name in names],
        wants=wants,
    )


@pytest.mark.parametrize("seed", range(40))
def test_both_checkers_agree_at_random(seed: int) -> None:
    file = random_file(Random(seed))
    found = answers.check(file)
    assert compiler.check(file) == found


def one_fixed_dinner(rng: Random, longest: str | None = None) -> File:
    """A dinner that starts at a fixed time and takes as long as the planners choose, with a
    WANT about when it is over, and maybe a limit on the time it takes. ``longest`` is the most
    it can take instead of a random one."""
    shortest = rng.choice(["PT0S", "PT30M", "PT1H", "PT3H"])
    clock = ["00:00", "06:30", "07:00", "12:00", "19:00", "21:00", "22:30"]
    wants: list[Any] = [
        NOBODY_MUST,
        not_before(
            rng.choice(clock),
            latest=rng.choice([None, None, *clock]),
            first=rng.choice([None, None, None, "2027-05-15", SUNDAY]),
        ),
    ]
    if rng.random() < 0.2:
        wants.append(at_most_time(rng.choice(["PT2H", "PT8H"])))
    return a_dinner(
        on("dinner-1", 15, rng.randrange(24), rng.choice([0, 30])),
        lasts_as_chosen("dinner-1", shortest, longest or rng.choice(["PT9H", "PT23H", "PT30H"])),
        wants=tuple(wants),
    )


@pytest.mark.parametrize("seed", range(60))
def test_no_length_the_planners_choose_is_longer_than_it_has_to_be(seed: int) -> None:
    """The length the planners choose is the shortest with which the plan works: where it
    could be no longer than a second less, no plan works."""
    file = one_fixed_dinner(Random(seed))
    found = checked(file)
    if found.answer is not Answer.FEASIBLE:
        return
    ((_, length),) = taken(found)
    duration = file.duration_given("dinner-1")
    assert length is not None
    assert duration is not None
    if length == duration.shortest:
        return
    shorter = one_fixed_dinner(Random(seed), longest=f"PT{length - 1}S")
    assert answers.check(shorter).answer is not Answer.FEASIBLE
