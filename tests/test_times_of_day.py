"""A WANT about the time of day: each PERSON for whom it is a must takes part in no OPTION that
SATISFIES another WANT and starts outside the times it states. "Dinner not before 7 pm." Where
the planners choose when such an OPTION starts, they choose a time within them."""

from datetime import date
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, TimeOfDay, instant
from tests.stories import (
    any_time,
    at,
    cutoff,
    does_not_mind,
    every,
    holding,
    lasts,
    lock,
    satisfies,
    stays,
    trip,
    wanted,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_limits_each_day import ONE_A_DAY, at_local, on

NOBODY_MUST = does_not_mind("dinner", "sam")


def late(
    earliest: str | None = None,
    latest: str | None = None,
    *persons: str,
    of: str = "dinner",
    zone: str = "America/Chicago",
    id: str = "late",
    first: str | None = None,
    last: str | None = None,
) -> Any:
    """A WANT about the time of day, a must for these PERSONs: Sam by default. ``first`` and
    ``last`` are the first and the last date on which such a dinner can start."""
    times = {"not_before": earliest, "not_after": latest, "first_day": first, "last_day": last}
    starts = {"of": of, "time_zone": zone, **{k: v for k, v in times.items() if v is not None}}
    holders = [holding(person, 10) for person in persons or ("sam",)]
    return wanted({"id": id, "name": id, "itinerary": {"starts": starts}, "holders": holders})


def dinners(
    *starts: Any,
    wants: tuple[Any, ...] = (NOBODY_MUST, late("19:00")),
    complete: bool = True,
    said: tuple[str, ...] | None = None,
    more: tuple[Any, ...] = (),
) -> File:
    """Dinners in one town, each an hour long, with Sam LOCKed into each.

    ``starts`` holds the FACT about when each starts, and the dinner is named by it. A FACT
    says of each that it SATISFIES the WANT for a dinner, or of those in ``said`` only, and
    with ``complete`` that these are all that do.
    """
    names = [fact["option"] for fact in starts]
    facts: list[Any] = []
    for name, start in zip(names, starts, strict=True):
        facts += [start, lasts(name, "PT1H"), cutoff(name, "PT0S")]
        if said is None or name in said:
            facts.append(satisfies(name, "dinner"))
    if complete:
        facts.append(every("dinner"))
    return trip(
        ["sam"],
        ["town"],
        [stays(name, "town") for name in names],
        [*facts, *more],
        [lock(name, "sam") for name in names],
        wants=list(wants),
    )


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def shown(found: Report) -> list[tuple[str | None, str]]:
    """Each step of the plan with the time it starts at, on the clocks of Chicago."""
    return [
        (step.option, at_local(step.start)) for step in found.itinerary if step.option is not None
    ]


# The format.


def test_a_want_can_be_about_the_time_of_day() -> None:
    file = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, late("19:00", "21:30")))
    assert file.wants[1].time_of_day == TimeOfDay(
        "dinner", "America/Chicago", 19 * 3600, 21 * 3600 + 1800
    )
    assert not file.wants[1].delivered


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"time_zone": "Mars/Olympus"}, "Mars/Olympus is not a time zone"),
        ({"of": "nowhere"}, "nowhere"),
        ({"not_before": "7 pm"}, "/wants/1/itinerary"),
        ({"not_before": "24:00"}, "/wants/1/itinerary"),
    ],
)
def test_a_want_about_the_time_of_day_is_refused_where_it_is_wrong(
    changed: dict[str, str], problem: str
) -> None:
    want = late("19:00")
    want["itinerary"]["starts"].update(changed)
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert problem in str(refused.value)


def test_a_want_about_the_time_of_day_states_a_time() -> None:
    want = late("19:00")
    del want["itinerary"]["starts"]["not_before"]
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert "/wants/1/itinerary" in str(refused.value)


@pytest.mark.parametrize("degree", ["like", "dislike", -10])
def test_a_want_about_the_time_of_day_is_a_must_or_at_zero(degree: object) -> None:
    want = late("19:00")
    want["holders"][0]["degree"] = degree
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert "/wants/1" in str(refused.value)


def test_it_names_a_want_that_an_option_can_deliver() -> None:
    want = late("19:00", of="few-dinner")
    limit = {
        "id": "few-dinner",
        "name": "few",
        "itinerary": {"at_most": {"times": 1, "of": "dinner"}},
    }
    limit = wanted({**limit, "holders": [holding("sam", 10)]})
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, limit, want))
    assert "/wants/2: no OPTION delivers few-dinner" in str(refused.value)


# The times.


def moment(hour: int, minute: int = 0, day: int = 15) -> int:
    return instant(at(hour, minute, day))


@pytest.mark.parametrize(
    ("earliest", "latest", "keeps", "breaks"),
    [
        # From 7 pm until midnight.
        (19 * 3600, None, [(19, 0), (23, 59)], [(18, 59), (0, 30)]),
        # From midnight until 9 pm, 9 pm itself included.
        (None, 21 * 3600, [(0, 0), (21, 0)], [(21, 1), (23, 0)]),
        # From 7 pm until 9 pm.
        (19 * 3600, 21 * 3600, [(19, 0), (20, 0), (21, 0)], [(18, 0), (22, 0)]),
        # From 10 pm until 2 am: the times run past midnight.
        (22 * 3600, 2 * 3600, [(22, 0), (23, 30), (1, 0), (2, 0)], [(2, 1), (12, 0), (21, 59)]),
    ],
)
def test_an_option_keeps_to_the_times_on_the_date_on_which_it_starts(
    earliest: int | None,
    latest: int | None,
    keeps: list[tuple[int, int]],
    breaks: list[tuple[int, int]],
) -> None:
    starts = TimeOfDay("dinner", "America/Chicago", earliest, latest)
    assert all(starts.keeps(moment(hour, minute)) for hour, minute in keeps)
    assert not any(starts.keeps(moment(hour, minute)) for hour, minute in breaks)


def test_a_time_that_the_clocks_skip_is_read_with_the_offset_before_the_skip() -> None:
    """In Chicago the clocks go from 2:00 am to 3:00 am on 14 March 2027. 2:30 am is read as
    2:30 am with the offset before the skip: the time that the clocks show as 3:30 am."""
    starts = TimeOfDay("dinner", "America/Chicago", 2 * 3600 + 1800, None)
    shows = instant("2027-03-14T03:15:00-05:00[America/Chicago]")
    assert not starts.keeps(shows)
    assert starts.keeps(shows + 15 * 60)


# The checkers.


def test_the_planners_choose_a_time_within_the_times() -> None:
    """The tavern takes a table from 5 pm to 9 pm: dinner is at 7 pm."""
    found = checked(dinners(within("tavern", window(at(17), at(21)))))
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("tavern", "15 19:00")]


def test_an_option_that_starts_at_any_time_starts_within_the_times() -> None:
    found = checked(dinners(any_time("tavern"), wants=(NOBODY_MUST, late("19:00", "21:00"))))
    assert found.answer is Answer.FEASIBLE
    start = found.itinerary[0].start
    assert TimeOfDay("dinner", "America/Chicago", 19 * 3600, 21 * 3600).keeps(start)


def test_times_that_run_past_midnight() -> None:
    """A late show from 10 pm to 2 am. The club opens at 8 pm and lets the last ones in at 1 am."""
    file = dinners(
        within("club", window(at(20), at(1, day=16))),
        wants=(NOBODY_MUST, late("22:00", "02:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("club", "15 22:00")]


def test_a_fixed_start_outside_the_times_rules_out_every_plan() -> None:
    file = dinners(on("tavern", 15, 18))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert is_one_conflict(file, ("tavern-time", "tavern-gives-dinner", "late", "lock-tavern"))


def test_a_window_outside_the_times_rules_out_every_plan() -> None:
    found = checked(dinners(within("tavern", window(at(17), at(18, 30)))))
    assert found.answer is Answer.INFEASIBLE


def test_it_asks_nothing_of_a_holder_at_zero() -> None:
    want = late("19:00")
    want["holders"][0]["degree"] = 0
    assert checked(dinners(on("tavern", 15, 18), wants=(NOBODY_MUST, want))).answer is (
        Answer.FEASIBLE
    )


def test_it_asks_nothing_of_an_option_that_satisfies_no_such_want() -> None:
    found = checked(dinners(on("tavern", 15, 19), on("cafe", 15, 17), said=("tavern",)))
    assert found.answer is Answer.FEASIBLE


def test_where_nobody_knows_whether_it_satisfies_the_want_the_trip_depends_on_it() -> None:
    file = dinners(on("tavern", 15, 19), on("cafe", 15, 17), said=("tavern",), complete=False)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if cafe does not SATISFY dinner." in report.as_text(file, found)


def test_the_plan_relies_on_the_fact_that_says_every_option_for_the_want() -> None:
    file = dinners(on("tavern", 15, 19), on("cafe", 15, 17), said=("tavern",))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert "every-dinner" in found.relies_on


def test_a_limit_for_each_day_and_the_times_together() -> None:
    """One dinner a day, not before 7 pm. The diner can be on the 15th or on the 16th."""
    file = dinners(
        on("tavern", 15, 19),
        within("diner", window(at(17), at(21)), window(at(17, day=16), at(21, day=16))),
        wants=(NOBODY_MUST, ONE_A_DAY, late("19:00")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("tavern", "15 19:00"), ("diner", "16 19:00")]


def test_a_want_that_another_replaces_takes_the_times_of_day_with_it() -> None:
    newer = wanted(
        {"id": "supper", "name": "supper", "holders": [holding("sam", 0)], "replaces": ["dinner"]}
    )
    file = dinners(on("tavern", 15, 18), wants=(NOBODY_MUST, late("19:00"), newer))
    assert checked(file).answer is Answer.FEASIBLE


def test_the_report_says_what_the_want_rules_out() -> None:
    file = dinners(on("tavern", 15, 18), wants=(NOBODY_MUST, late("19:00", "21:00")))
    assert (
        "  late: late is a must for sam: to take part in no OPTION that SATISFIES dinner and"
        " starts before 7:00 pm or after 9:00 pm, by the clocks of America/Chicago"
    ) in report.as_text(file, checked(file)).splitlines()


# The dates.


MAY_16 = "2027-05-16"


def test_a_want_about_when_an_option_starts_can_name_its_dates() -> None:
    file = dinners(on("tavern", 16, 19), wants=(NOBODY_MUST, late(first="2027-05-15", last=MAY_16)))
    starts = file.wants[1].time_of_day
    assert starts is not None
    assert (starts.earliest, starts.latest) == (None, None)
    assert (starts.first, starts.last) == (
        date(2027, 5, 15).toordinal(),
        date(2027, 5, 16).toordinal(),
    )


@pytest.mark.parametrize(
    ("first", "last", "problem"),
    [
        ("2027-05-17", MAY_16, "the last day is before the first day"),
        ("2027-02-30", None, "2027-02-30 is not a real date"),
        ("16 May", None, "/wants/1/itinerary"),
    ],
)
def test_dates_that_cannot_hold_are_refused(first: str, last: str | None, problem: str) -> None:
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 16, 19), wants=(NOBODY_MUST, late(first=first, last=last)))
    assert problem in str(refused.value)


@pytest.mark.parametrize(
    ("first", "last", "keeps", "breaks"),
    [
        (16, 16, [(16, 0, 0), (16, 23, 59)], [(15, 23, 59), (17, 0, 0)]),
        (16, None, [(16, 0, 0), (20, 12, 0)], [(15, 23, 59)]),
        (None, 16, [(1, 12, 0), (16, 23, 59)], [(17, 0, 0)]),
    ],
)
def test_an_option_keeps_to_the_dates_by_the_date_on_which_it_starts(
    first: int | None,
    last: int | None,
    keeps: list[tuple[int, int, int]],
    breaks: list[tuple[int, int, int]],
) -> None:
    starts = TimeOfDay(
        "dinner",
        "America/Chicago",
        None,
        None,
        first=None if first is None else date(2027, 5, first).toordinal(),
        last=None if last is None else date(2027, 5, last).toordinal(),
    )
    assert all(starts.keeps(moment(hour, minute, day)) for day, hour, minute in keeps)
    assert not any(starts.keeps(moment(hour, minute, day)) for day, hour, minute in breaks)


def test_the_planners_choose_a_date_within_the_dates() -> None:
    """The diner takes a table on the 15th or on the 16th: dinner is on the 16th, at 7 pm."""
    file = dinners(
        within("diner", window(at(17), at(21)), window(at(17, day=16), at(21, day=16))),
        wants=(NOBODY_MUST, late("19:00", first=MAY_16, last=MAY_16)),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert shown(found) == [("diner", "16 19:00")]


def test_a_date_far_from_every_other_time_is_reached() -> None:
    """Nothing else in the FILE is near 30 June: the tavern is open at any time, and the cafe,
    on 15 May, serves no dinner."""
    late_on = (NOBODY_MUST, late(first="2027-06-30", last="2027-06-30"))
    found = checked(
        dinners(on("cafe", 15, 12), any_time("tavern"), said=("tavern",), wants=late_on)
    )
    assert found.answer is Answer.FEASIBLE
    tavern = next(step.start for step in found.itinerary if step.option == "tavern")
    assert instant("2027-06-30T00:00:00-05:00[America/Chicago]") <= tavern
    assert tavern < instant("2027-07-01T00:00:00-05:00[America/Chicago]")


def test_a_fixed_start_on_another_date_rules_out_every_plan() -> None:
    file = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, late(first=MAY_16, last=MAY_16)))
    assert checked(file).answer is Answer.INFEASIBLE
    assert is_one_conflict(file, ("tavern-time", "tavern-gives-dinner", "late", "lock-tavern"))


def test_the_report_names_the_dates() -> None:
    file = dinners(
        on("tavern", 15, 19), wants=(NOBODY_MUST, late("19:00", first=MAY_16, last=MAY_16))
    )
    assert (
        "  late: late is a must for sam: to take part in no OPTION that SATISFIES dinner and"
        " starts before 7:00 pm, or on another date than Sunday 16 May 2027, by the clocks of"
        " America/Chicago"
    ) in report.as_text(file, checked(file)).splitlines()


@pytest.mark.parametrize(
    ("first", "last", "words"),
    [
        ("2027-05-15", MAY_16, "on a date before Saturday 15 May 2027 or after Sunday 16 May 2027"),
        ("2027-05-15", None, "on a date before Saturday 15 May 2027"),
        (None, MAY_16, "on a date after Sunday 16 May 2027"),
    ],
)
def test_the_report_names_a_first_or_a_last_date(
    first: str | None, last: str | None, words: str
) -> None:
    file = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, late(first=first, last=last)))
    text = report.as_text(file, checked(file))
    assert f"SATISFIES dinner and starts {words}, by the clocks of America/Chicago" in text


def test_both_checkers_agree_on_dated_times_of_day_at_random() -> None:
    """Dinners on the 15th, the 16th or any day, and WANTs that name dates, with times or not."""
    rng = Random(40)
    days = [None, "2027-05-14", "2027-05-15", MAY_16, "2027-05-17", "2027-05-20"]
    clock = [None, "12:00", "19:00", "21:00"]
    for _ in range(40):
        starts: list[Any] = []
        for number in range(rng.randint(1, 3)):
            name = f"dinner{number}"
            day = rng.choice([15, 16])
            kind = rng.random()
            if kind < 0.4:
                starts.append(on(name, day, rng.randrange(24), rng.choice([0, 30])))
            elif kind < 0.8:
                first, last = rng.randrange(24), rng.randint(0, 30)
                last += first
                closes = at(last % 24, day=day + last // 24)
                starts.append(within(name, window(at(first, day=day), closes)))
            else:
                starts.append(any_time(name))
        first_day, last_day = rng.choice(days), rng.choice(days)
        if first_day is None and last_day is None:
            first_day = rng.choice(days[1:])
        if first_day is not None and last_day is not None and last_day < first_day:
            first_day, last_day = last_day, first_day
        wants: list[Any] = [
            NOBODY_MUST,
            late(rng.choice(clock), rng.choice(clock), first=first_day, last=last_day),
        ]
        if rng.random() < 0.3:
            wants.append(ONE_A_DAY)
        try:
            file = dinners(*starts, wants=tuple(wants))
        except FileError:
            continue
        checked(file)


def test_both_checkers_agree_on_times_of_day_at_random() -> None:
    """Dinners with fixed starts, windows or any time, and times of day of every kind."""
    rng = Random(27)
    clock = ["00:00", "02:00", "06:30", "12:00", "17:00", "19:00", "21:00", "23:59"]
    for _ in range(40):
        starts: list[Any] = []
        for number in range(rng.randint(1, 3)):
            name = f"dinner{number}"
            day = rng.choice([15, 16])
            kind = rng.random()
            if kind < 0.4:
                starts.append(on(name, day, rng.randrange(24), rng.choice([0, 30])))
            elif kind < 0.8:
                first, last = rng.randrange(24), rng.randint(0, 6)
                last += first
                closes = at(last % 24, day=day + last // 24)
                starts.append(within(name, window(at(first, day=day), closes)))
            else:
                starts.append(any_time(name))
        earliest, latest = rng.choice([*clock, None]), rng.choice([*clock, None])
        if earliest is None and latest is None:
            earliest = rng.choice(clock)
        wants: list[Any] = [NOBODY_MUST, late(earliest, latest)]
        if rng.random() < 0.3:
            wants.append(ONE_A_DAY)
        try:
            file = dinners(*starts, wants=tuple(wants))
        except FileError:
            continue
        checked(file)
