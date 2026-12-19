"""A WANT about the time of day by which an OPTION is over: each PERSON for whom it is a must
takes part in no OPTION that SATISFIES another WANT and runs past the time it states. "The show
over by 10:30 pm." Where the planners choose when such an OPTION starts, they choose a time
from which it is over in time."""

from datetime import date
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import File, FileError, TimeOfDay, instant
from tests.stories import (
    any_time,
    at,
    cutoff,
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
from tests.test_times_of_day import NOBODY_MUST, checked, dinners, late, moment

CHICAGO = "America/Chicago"


def over_by(
    latest: str | None,
    *persons: str,
    of: str = "dinner",
    id: str = "over",
    last: str | None = None,
) -> Any:
    """A WANT about the time of day by which an OPTION is over, a must for these PERSONs: Sam
    by default. ``last`` is the date on which the OPTION is over by that time, or by the end
    of that date where ``latest`` is None."""
    ends: dict[str, str] = {"of": of, "time_zone": CHICAGO}
    if latest is not None:
        ends["not_after"] = latest
    if last is not None:
        ends["last_day"] = last
    holders = [holding(person, 10) for person in persons or ("sam",)]
    return wanted({"id": id, "name": id, "itinerary": {"ends": ends}, "holders": holders})


def by(latest: str) -> tuple[Any, ...]:
    """The WANTs of a dinner that is to be over by this time, and nothing else."""
    return (NOBODY_MUST, over_by(latest))


# The format.


def test_a_want_can_be_about_when_an_option_is_over() -> None:
    file = dinners(on("tavern", 15, 19), wants=by("22:30"))
    assert file.wants[1].time_of_day == TimeOfDay("dinner", CHICAGO, None, 22 * 3600 + 1800, True)
    assert not file.wants[1].delivered


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"time_zone": "Mars/Olympus"}, "Mars/Olympus is not a time zone"),
        ({"of": "nowhere"}, "nowhere"),
        ({"not_after": "10:30 pm"}, "/wants/1/itinerary"),
        ({"not_before": "7 am"}, "/wants/1/itinerary"),
    ],
)
def test_a_want_about_when_an_option_is_over_is_refused_where_it_is_wrong(
    changed: dict[str, str], problem: str
) -> None:
    want = over_by("22:30")
    want["itinerary"]["ends"].update(changed)
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert problem in str(refused.value)


def test_it_states_its_time() -> None:
    want = over_by("22:30")
    del want["itinerary"]["ends"]["not_after"]
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert "/wants/1/itinerary" in str(refused.value)


@pytest.mark.parametrize("degree", ["like", "dislike", -10])
def test_it_is_a_must_or_at_zero(degree: object) -> None:
    want = over_by("22:30")
    want["holders"][0]["degree"] = degree
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert "/wants/1" in str(refused.value)


# The time.

HALF_PAST_TEN = TimeOfDay("show", CHICAGO, None, 22 * 3600 + 1800, True)


@pytest.mark.parametrize(
    ("start", "minutes", "keeps"),
    [
        # From 8:00 pm to 9:30 pm, and from 9:00 pm to 10:30 pm: over in time.
        ((20, 0), 90, True),
        ((21, 0), 90, True),
        # From 9:30 pm to 11:00 pm: it runs past 10:30 pm.
        ((21, 30), 90, False),
        # From 10:30 pm, it has no time at all.
        ((22, 30), 1, False),
        ((22, 30), 0, True),
        # From 11:00 pm to 12:30 am: it is over long before 10:30 pm comes again.
        ((23, 0), 90, True),
        # From 11:00 pm, it has until 10:30 pm the next day.
        ((23, 0), 23 * 60 + 30, True),
        ((23, 0), 23 * 60 + 31, False),
    ],
)
def test_an_option_is_over_by_the_first_such_time_after_it_starts(
    start: tuple[int, int], minutes: int, keeps: bool
) -> None:
    begins = moment(*start)
    assert HALF_PAST_TEN.keeps(begins, begins + minutes * 60) is keeps


def test_an_option_that_nobody_knows_the_end_of_runs_past_it() -> None:
    assert not HALF_PAST_TEN.keeps(moment(20), None)


def test_an_option_that_takes_a_day_or_more_runs_past_it() -> None:
    """In Chicago the clocks go back from 2:00 am to 1:00 am on 7 November 2027. From just
    after 10:30 pm on the 6th, 10:30 pm comes again 25 hours later. A day is still too long."""
    begins = instant("2027-11-06T22:31:00-05:00[America/Chicago]")
    assert HALF_PAST_TEN.by(begins) == begins - 60 + 25 * 3600
    assert HALF_PAST_TEN.keeps(begins, begins + 86_399)
    assert not HALF_PAST_TEN.keeps(begins, begins + 86_400)


def test_a_time_that_the_clocks_skip_is_read_with_the_offset_before_the_skip() -> None:
    """In Chicago the clocks go from 2:00 am to 3:00 am on 14 March 2027. 2:30 am is read as
    2:30 am with the offset before the skip: the time that the clocks show as 3:30 am."""
    skipped = TimeOfDay("show", CHICAGO, None, 2 * 3600 + 1800, True)
    begins = instant("2027-03-13T23:00:00-06:00[America/Chicago]")
    assert skipped.by(begins) == instant("2027-03-14T03:30:00-05:00[America/Chicago]")


# The checkers.


def test_the_planners_choose_a_start_from_which_it_is_over_in_time() -> None:
    """The tavern takes a table from 5 pm to 9 pm, and Sam wants dinner not before 7 pm and
    over by 8:30 pm: an hour from 7:00 pm to 7:30 pm will do, and dinner is at 7 pm."""
    file = dinners(within("tavern", window(at(17), at(21))), wants=(*by("20:30"), late("19:00")))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[0].start == moment(19)


def test_the_planners_choose_a_start_after_the_time() -> None:
    """The club lets people in from 10 pm until 2 am for an hour's set. At 10 pm the set would
    run past 10:30 pm, so it starts just after 10:30 pm: then it has until 10:30 pm the next
    day."""
    file = dinners(within("club", window(at(22), at(2, day=16))), wants=by("22:30"))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[0].start == moment(22, 30) + 1


def test_a_fixed_start_that_runs_past_the_time_rules_out_every_plan() -> None:
    file = dinners(on("tavern", 15, 22), wants=by("22:30"))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    records = ("tavern-time", "tavern-length", "tavern-gives-dinner", "over", "lock-tavern")
    assert is_one_conflict(file, records)


def test_with_a_want_about_the_start_no_start_may_be_left() -> None:
    """Dinner starts between 7:15 pm and 7:45 pm, and is over by 8 pm: an hour's dinner has
    no start that keeps both. Just after 8 pm, it would have until 8 pm the next day, but the
    WANT about the start rules that out."""
    file = dinners(
        within("tavern", window(at(17), at(21))), wants=(*by("20:00"), late("19:15", "19:45"))
    )
    assert checked(file).answer is Answer.INFEASIBLE


def test_an_option_whose_start_is_free_is_timed_to_be_over_in_time() -> None:
    file = dinners(any_time("tavern"), wants=(*by("22:30"), late("21:00")))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    start = found.itinerary[0].start
    assert HALF_PAST_TEN.keeps(start, start + 3600)


def test_it_asks_nothing_of_a_holder_at_zero() -> None:
    want = over_by("22:30")
    want["holders"][0]["degree"] = 0
    file = dinners(on("tavern", 15, 22), wants=(NOBODY_MUST, want))
    assert checked(file).answer is Answer.FEASIBLE


def test_where_nobody_knows_whether_it_satisfies_the_want_the_trip_depends_on_it() -> None:
    file = dinners(
        on("tavern", 15, 19),
        on("cafe", 15, 22),
        said=("tavern",),
        complete=False,
        wants=by("22:30"),
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if cafe does not SATISFY dinner." in report.as_text(file, found)


def test_the_plan_relies_on_the_fact_that_says_every_option_for_the_want() -> None:
    file = dinners(on("tavern", 15, 19), on("cafe", 15, 22), said=("tavern",), wants=by("22:30"))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert "every-dinner" in found.relies_on


def a_show(*facts: Any, wants: tuple[Any, ...] = by("22:30")) -> File:
    """A show that Sam is LOCKed into, which SATISFIES dinner, with these FACTs."""
    return trip(
        ["sam"],
        ["town"],
        [stays("show", "town")],
        [*facts, cutoff("show", "PT0S"), satisfies("show", "dinner"), every("dinner")],
        [lock("show", "sam")],
        wants=list(wants),
    )


def test_the_longest_an_option_can_take() -> None:
    """Nobody knows how long the 8 pm show takes: it works up to two and a half hours."""
    file = a_show(on("show", 15, 20))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if show takes 2 h 30 min or less." in report.as_text(file, found)


def test_an_option_that_the_world_can_make_longer_is_not_robust() -> None:
    file = a_show(on("show", 15, 20), lasts_between("show", "PT1H", "PT3H"))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.robust is False


def test_the_planners_choose_how_long_it_takes() -> None:
    file = a_show(on("show", 15, 20), lasts_as_chosen("show", "PT1H", "PT3H"))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[0].end == moment(21)


def test_a_want_that_another_replaces_takes_it_with_it() -> None:
    newer = wanted(
        {"id": "supper", "name": "supper", "holders": [holding("sam", 0)], "replaces": ["dinner"]}
    )
    file = dinners(on("tavern", 15, 22), wants=(*by("22:30"), newer))
    assert checked(file).answer is Answer.FEASIBLE


def test_the_report_says_what_the_want_rules_out() -> None:
    file = dinners(on("tavern", 15, 22), wants=by("22:30"))
    assert (
        "  over: over is a must for sam: to take part in no OPTION that SATISFIES dinner and"
        " runs past 10:30 pm, by the clocks of America/Chicago"
    ) in report.as_text(file, checked(file)).splitlines()


# The last date.

SUNDAY = "2027-05-16"
ON_SUNDAY = date(2027, 5, 16).toordinal()
BY_SUNDAY = TimeOfDay("show", CHICAGO, None, None, True, last=ON_SUNDAY)


def test_a_fixed_call_leaves_too_little_time_for_dinner_before_sundays_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sam's call starts at 6:01 pm. The kitchen opens at 6:30. Each takes an hour.
    Even sitting down as the call ends puts dinner one minute past Sunday's 8 pm limit.
    The two LOCKs settle it before choosing anyone else who might take part.
    """
    file = dinners(
        on("call", 16, 18, 1),
        within("cafe", window(at(18, 30, day=16))),
        said=("cafe",),
        wants=(NOBODY_MUST, over_by("20:00", last=SUNDAY)),
    )

    def unexpected(*args: object) -> None:
        pytest.fail("No choice of who else takes part can leave Sam an hour for dinner")

    with monkeypatch.context() as patch:
        patch.setattr(reference, "_who_takes_part", unexpected)
        assert not reference.can_work(reference.Remaining(file))
    assert checked(file).answer is Answer.INFEASIBLE


@pytest.mark.parametrize(
    ("minute", "earlier", "last"),
    [(0, False, SUNDAY), (1, True, SUNDAY), (1, False, None)],
)
def test_dinner_can_fit_at_the_limit_before_the_call_or_after_eight(
    minute: int, earlier: bool, last: str | None
) -> None:
    """Without a date, a dinner starting after eight can finish by the next eight."""
    windows = [window(at(18, 30, day=16))]
    if earlier:
        windows.append(window(at(17, day=16), at(17, day=16)))
    file = dinners(
        on("call", 16, 18, minute),
        within("cafe", *windows),
        said=("cafe",),
        wants=(NOBODY_MUST, over_by("20:00", last=last)),
    )
    assert checked(file).answer is Answer.FEASIBLE


def test_a_want_about_when_an_option_is_over_can_name_its_last_date() -> None:
    """ "Back by 10:30 pm on Sunday 16 May", and "back by Sunday 16 May"."""
    file = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, over_by("22:30", last=SUNDAY)))
    by_then = TimeOfDay("dinner", CHICAGO, None, 22 * 3600 + 1800, True, last=ON_SUNDAY)
    assert file.wants[1].time_of_day == by_then
    file = dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, over_by(None, last=SUNDAY)))
    assert file.wants[1].time_of_day == TimeOfDay(
        "dinner", CHICAGO, None, None, True, last=ON_SUNDAY
    )


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"last_day": "2027-02-30"}, "/itinerary/ends/last_day: 2027-02-30 is not a real date"),
        ({"last_day": "Sunday"}, "/wants/1/itinerary"),
        ({"first_day": "2027-05-17"}, "/wants/1/itinerary/ends: the last day is before the first"),
    ],
)
def test_a_last_date_that_cannot_hold_is_refused(changed: dict[str, str], problem: str) -> None:
    want = over_by(None, last=SUNDAY)
    want["itinerary"]["ends"].update(changed)
    with pytest.raises(FileError) as refused:
        dinners(on("tavern", 15, 19), wants=(NOBODY_MUST, want))
    assert problem in str(refused.value)


@pytest.mark.parametrize(
    ("start", "end", "keeps"),
    [
        # Over by the end of Sunday, whenever it starts.
        ((20, 0, 15), (23, 59, 16), True),
        ((20, 0, 15), (0, 0, 17), True),
        ((20, 0, 15), (0, 1, 17), False),
        # Three days at the coast, from Thursday noon until Sunday noon.
        ((12, 0, 13), (12, 0, 16), True),
    ],
)
def test_an_option_is_over_by_the_end_of_the_last_date(
    start: tuple[int, int, int], end: tuple[int, int, int], keeps: bool
) -> None:
    assert BY_SUNDAY.keeps(moment(*start), moment(*end)) is keeps


def test_an_option_that_nobody_knows_the_end_of_runs_past_the_date() -> None:
    assert not BY_SUNDAY.keeps(moment(20), None)


def test_with_a_time_it_is_over_by_that_time_on_the_last_date() -> None:
    by_then = TimeOfDay("show", CHICAGO, None, 22 * 3600 + 1800, True, last=ON_SUNDAY)
    assert by_then.keeps(moment(23, day=15), moment(22, 30, day=16))
    assert not by_then.keeps(moment(23, day=15), moment(22, 31, day=16))
    # It does not wait for 10:30 pm to come again, as a WANT with no date does.
    assert not by_then.keeps(moment(23, day=16), moment(23, 30, day=16))


def test_an_option_that_takes_days_keeps_to_a_last_date() -> None:
    """Sam is at the coast for three days from Thursday noon, and back by Sunday. A WANT
    with no date rules out anything that takes a day or more."""
    back = (NOBODY_MUST, over_by(None, last=SUNDAY))
    assert checked(a_show(on("show", 13, 12), lasts("show", "PT72H"), wants=back)).answer is (
        Answer.FEASIBLE
    )
    assert checked(a_show(on("show", 13, 12), lasts("show", "PT85H"), wants=back)).answer is (
        Answer.INFEASIBLE
    )
    assert checked(a_show(on("show", 13, 12), lasts("show", "PT72H"))).answer is (Answer.INFEASIBLE)


def test_a_fixed_end_after_the_last_date_rules_out_every_plan() -> None:
    file = dinners(on("tavern", 16, 23, 30), wants=(NOBODY_MUST, over_by(None, last=SUNDAY)))
    assert checked(file).answer is Answer.INFEASIBLE
    records = ("tavern-time", "tavern-length", "tavern-gives-dinner", "over", "lock-tavern")
    assert is_one_conflict(file, records)


def test_the_planners_choose_a_start_from_which_it_is_over_by_the_date() -> None:
    """The diner takes a table from 5 pm on Saturday until 9 pm on Monday. Sam wants dinner
    not before 7 pm on a date from Sunday, and over by 8:30 pm on Sunday: it is at 7 pm on
    Sunday."""
    wants = (NOBODY_MUST, late("19:00", first=SUNDAY), over_by("20:30", last=SUNDAY))
    found = checked(dinners(within("diner", window(at(17), at(21, day=17))), wants=wants))
    assert found.answer is Answer.FEASIBLE
    assert found.itinerary[0].start == moment(19, day=16)


@pytest.mark.parametrize("last", ["2027-05-01", "2027-06-30"])
def test_a_last_date_far_from_every_other_time_is_reached(last: str) -> None:
    """The tavern is open at any time, and the cafe, on 15 May, serves no dinner. Dinner is
    on the date that Sam names, over by 11:30 pm."""
    wants = (NOBODY_MUST, late(first=last), over_by("23:30", last=last))
    found = checked(dinners(on("cafe", 15, 12), any_time("tavern"), said=("tavern",), wants=wants))
    assert found.answer is Answer.FEASIBLE
    tavern = next(step.start for step in found.itinerary if step.option == "tavern")
    assert instant(f"{last}T00:00:00-05:00[America/Chicago]") <= tavern
    assert tavern <= instant(f"{last}T22:30:00-05:00[America/Chicago]")


@pytest.mark.parametrize(
    ("latest", "words"),
    [("22:30", "10:30 pm on Sunday 16 May 2027"), (None, "the end of Sunday 16 May 2027")],
)
def test_the_report_names_the_last_date(latest: str | None, words: str) -> None:
    file = dinners(on("tavern", 17, 19), wants=(NOBODY_MUST, over_by(latest, last=SUNDAY)))
    text = report.as_text(file, checked(file))
    assert f"SATISFIES dinner and runs past {words}, by the clocks of America/Chicago" in text


def test_both_checkers_agree_on_last_dates_at_random() -> None:
    """Dinners of every length, each to be over by a date, with a time or not, and some with
    a time or a date to start, another time to be over by or a limit for each day too."""
    rng = Random(2028)
    days = ["2027-05-14", "2027-05-15", SUNDAY, "2027-05-17"]
    clock = [None, "00:00", "12:00", "19:00", "22:30"]
    lengths = ["PT0S", "PT1H", "PT3H", "PT23H", "PT25H", "PT49H"]
    for _ in range(40):
        options: list[Any] = []
        facts: list[Any] = []
        for number in range(rng.randint(1, 3)):
            name = f"dinner{number}"
            day = rng.choice([14, 15, 16])
            kind = rng.random()
            if kind < 0.4:
                facts.append(on(name, day, rng.randrange(24), rng.choice([0, 30])))
            elif kind < 0.8:
                first, last = rng.randrange(24), rng.randint(0, 30)
                last += first
                closes = at(last % 24, day=day + last // 24)
                facts.append(within(name, window(at(first, day=day), closes)))
            else:
                facts.append(any_time(name))
            if rng.random() < 0.85:
                facts.append(lasts(name, rng.choice(lengths)))
            facts += [cutoff(name, "PT0S"), satisfies(name, "dinner")]
            options.append(stays(name, "town"))
        wants: list[Any] = [NOBODY_MUST, over_by(rng.choice(clock), last=rng.choice(days))]
        if rng.random() < 0.3:
            wants.append(over_by(rng.choice(clock[1:]), id="over-too"))
        if rng.random() < 0.3:
            wants.append(late(rng.choice(clock[1:]), first=rng.choice([None, *days])))
        if rng.random() < 0.3:
            wants.append(ONE_A_DAY)
        names = [option["id"] for option in options]
        file = trip(
            ["sam"],
            ["town"],
            options,
            [*facts, every("dinner")],
            [lock(name, "sam") for name in names],
            wants=wants,
        )
        found = answers.check(file)
        assert compiler.check(file) == found


def test_both_checkers_agree_at_random() -> None:
    """Dinners of every length, with fixed starts, windows or any time, each to be over by a
    time, and some with a time to start or a limit for each day too."""
    rng = Random(2027)
    clock = ["00:00", "02:00", "06:30", "12:00", "19:00", "21:00", "22:30", "23:59"]
    lengths = ["PT0S", "PT30M", "PT1H", "PT3H", "PT23H", "PT25H"]
    for _ in range(40):
        options: list[Any] = []
        facts: list[Any] = []
        for number in range(rng.randint(1, 3)):
            name = f"dinner{number}"
            day = rng.choice([15, 16])
            kind = rng.random()
            if kind < 0.4:
                facts.append(on(name, day, rng.randrange(24), rng.choice([0, 30])))
            elif kind < 0.8:
                first, last = rng.randrange(24), rng.randint(0, 6)
                last += first
                closes = at(last % 24, day=day + last // 24)
                facts.append(within(name, window(at(first, day=day), closes)))
            else:
                facts.append(any_time(name))
            if rng.random() < 0.85:
                facts.append(lasts(name, rng.choice(lengths)))
            facts += [cutoff(name, "PT0S"), satisfies(name, "dinner")]
            options.append(stays(name, "town"))
        wants: list[Any] = [*by(rng.choice(clock))]
        if rng.random() < 0.3:
            wants.append(late(rng.choice(clock), rng.choice([*clock, None])))
        if rng.random() < 0.3:
            wants.append(ONE_A_DAY)
        names = [option["id"] for option in options]
        file = trip(
            ["sam"],
            ["town"],
            options,
            [*facts, every("dinner")],
            [lock(name, "sam") for name in names],
            wants=wants,
        )
        found = answers.check(file)
        assert compiler.check(file) == found
