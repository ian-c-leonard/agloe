"""A preference that an OPTION is over later: "a late day at the beach, 6:30 pm is fine and
5:00 pm too early".

Kai spends the day at the beach from 3:00 pm, LOCKed, and chooses how long it takes, from two
hours to six. Where the planners choose how long such an OPTION takes, the plans are set at
times at which it is over: the least length that works, the time nearest to what is fine with
which the plan works, and the midpoint of the two.
"""

import json
from fractions import Fraction
from typing import Any

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import File, FileError, StartPreferred, instant, length_written, load, read
from tests.stories import (
    EXAMPLES,
    Document,
    at,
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
    trip_document,
    wanted,
    window,
    within,
)
from tests.test_limits_each_day import on
from tests.test_more_time import more_time, stops_for_tea

HOUR = 3600
MINUTE = 60
BEACH = EXAMPLES / "a-late-day-at-the-beach"


def moment(hour: int, minute: int = 0, day: int = 15) -> int:
    """A moment in May 2027 on the clocks of Chicago, in seconds."""
    return instant(at(hour, minute, day))


def later_end(
    id: str,
    of: str,
    *holders: tuple[str, int | str],
    fine: str | None = "18:30",
    too_little: str = "17:00",
) -> Document:
    """A preference that the OPTIONs that SATISFY ``of`` are over later, where ``fine`` is fine
    and ``too_little`` too early, or with neither."""
    times: dict[str, str] = {"time_zone": "America/Chicago"}
    if fine is not None:
        times |= {"fine": fine, "too_little": too_little}
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"more": {"of": of, "ends": times}},
            "holders": [holding(person, degree) for person, degree in holders],
        }
    )


LATE = later_end("late-beach", "beach", ("kai", "like"))


def at_the_beach(
    *wants: Document,
    persons: tuple[str, ...] = ("kai",),
    start: Document | None = None,
    length: Document | None = None,
    more: tuple[tuple[str, int, int, int, Document, bool], ...] = (),
) -> File:
    """The day at the beach from 3:00 pm on 15 May, unless ``start`` says otherwise, LOCKed for
    these PERSONs, from two hours to six as they choose unless ``length`` says otherwise, with
    these WANTs. ``more`` adds OPTIONs at the lakeshore, each a name, the day of May, the hour
    and minute it starts, how long it takes and whether it SATISFIES the beach, LOCKed for
    them too."""
    facts: list[Any] = [
        start or on("day", 15, 15),
        cutoff("day", "PT0S"),
        satisfies("day", "beach"),
        every("beach"),
        length or lasts_as_chosen("day", "PT2H", "PT6H"),
    ]
    options = [stays("day", "lakeshore")]
    locks = [lock("day", *persons)]
    for name, day, hour, minute, took, beach in more:
        facts += [on(name, day, hour, minute), cutoff(name, "PT0S"), took]
        facts += [satisfies(name, "beach", 10 if beach else 0)]
        options.append(stays(name, "lakeshore"))
        locks.append(lock(name, *persons))
    document = trip_document(
        list(persons),
        ["lakeshore"],
        options,
        facts,
        locks,
        wants=[does_not_mind("beach", *persons), *wants],
    )
    return load(document)


def ranked(file: File) -> optimizer.Ranked:
    """The OPTIMIZER's ranking, which the solver gives alike: it learns the plans of each
    choice of who takes part where a preference sets how long an OPTION takes."""
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    return found


def lengths_of(file: File) -> list[optimizer.Lengths]:
    """The lengths that the plans that work take, in plan order."""
    return [plan[4] for plan in optimizer.plans_that_work(file)]


def document(name: str) -> Document:
    found: Document = json.loads((BEACH / f"{name}.json").read_text())
    return found


# The format.


def test_more_takes_an_end() -> None:
    file = read(BEACH / "six-thirty-is-fine.json")
    assert file.wants[1].starts_preferred == StartPreferred(
        "beach", True, "America/Chicago", 18 * HOUR + 30 * MINUTE, 17 * HOUR, ends=True
    )
    assert file.wants[1].weighs


def test_over_later_is_better_names_no_times() -> None:
    file = read(BEACH / "later-is-better.json")
    preferred = file.wants[1].starts_preferred
    assert preferred == StartPreferred("beach", True, "America/Chicago", ends=True)
    assert not file.wants[1].weighs


def test_what_is_fine_is_later_than_what_is_too_early() -> None:
    with pytest.raises(FileError) as refused:
        at_the_beach(later_end("late-beach", "beach", ("kai", "like"), too_little="19:00"))
    assert refused.value.problems == (
        "/wants/1: the time that is fine is not later than what is too early",
    )


@pytest.mark.parametrize(
    "change",
    [
        {"too_little": None},
        {"time_zone": None},
        {"too_much": "19:00", "too_little": None},
        {"time_zone": "Mars/Base"},
    ],
)
def test_it_names_both_times_or_neither_on_the_clocks_of_a_zone(
    change: dict[str, str | None],
) -> None:
    said = document("six-thirty-is-fine")
    ends = said["wants"][1]["itinerary"]["more"]["ends"]
    for key, value in change.items():
        if value is None:
            del ends[key]
        else:
            ends[key] = value
    with pytest.raises(FileError):
        load(said)


def test_it_is_a_like_or_nothing() -> None:
    with pytest.raises(FileError):
        at_the_beach(later_end("late-beach", "beach", ("kai", 10)))


# What it delivers.


def test_it_delivers_the_share_of_the_way_from_too_early_to_fine() -> None:
    """From 3:00 pm: over at 5:00 pm delivers nothing, at 5:45 pm half, and at 6:30 pm or
    later all of it."""
    over = StartPreferred(
        "beach", True, "America/Chicago", 18 * HOUR + 30 * MINUTE, 17 * HOUR, ends=True
    )
    start = moment(15)
    lengths = (HOUR, 2 * HOUR, 2 * HOUR + 45 * MINUTE, 3 * HOUR + 30 * MINUTE, 5 * HOUR)
    assert [over.delivers(start, each) for each in lengths] == [0, 0, 5, 10, 10]
    # From 4:15 pm, over at 6:00 pm.
    assert over.delivers(moment(16, 15), HOUR + 45 * MINUTE) == Fraction(20, 3)
    # Read as a WANT about when an OPTION is over reads its time: an OPTION that starts after
    # 5:00 pm is over long before 5:00 pm comes again.
    assert over.delivers(moment(17, 15), 45 * MINUTE) == 0
    assert over.delivers(moment(17, 30), 2 * HOUR) == 0
    # Nobody knows the length, or it takes a day or more, or nobody knows the start: nothing.
    assert [over.delivers(start, None), over.delivers(start, 24 * HOUR)] == [0, 0]
    assert over.delivers(None, 4 * HOUR) == 0


def test_it_counts_the_shortest_value_of_a_contingent_range() -> None:
    """The world chooses how long the day takes, from two hours to six: the plan is sure that
    it is over at 5:00 pm, and so it delivers nothing. Nothing is set."""
    file = at_the_beach(LATE, length=lasts_between("day", "PT2H", "PT6H"))
    found = ranked(file)
    assert found.lengths == ()
    assert optimizer.delivered(file, *found.plan)["kai"]["late-beach"] == 0


def test_an_option_that_might_satisfy_it_is_set() -> None:
    """Nobody has said whether the day SATISFIES the beach: it might, so the preference counts
    it, as every preference about the time of day does, and the plans set when it is over."""
    said = document("six-thirty-is-fine")
    said["facts"] = [
        each for each in said["facts"] if each["id"] not in ("day-is-the-beach", "every-beach-time")
    ]
    file = load(said)
    assert optimizer.lengthening(file, (("kai",),))
    assert lengths_of(file)[-1] == (("day", 3 * HOUR + 30 * MINUTE),)


# The times a plan is set at.


def test_the_plans_are_set_at_the_least_the_fine_and_the_midpoint() -> None:
    """Over at 5:00 pm, the least that works; at 6:30 pm, which is fine; and at 5:45 pm, half
    way. 6:30 pm gives Kai more and nobody less, so the others are no plan to choose."""
    file = at_the_beach(LATE)
    assert lengths_of(file) == [
        (("day", 2 * HOUR),),
        (("day", 2 * HOUR + 45 * MINUTE),),
        (("day", 3 * HOUR + 30 * MINUTE),),
    ]
    found = ranked(file)
    assert found.lengths == (("day", 3 * HOUR + 30 * MINUTE),)
    assert found.alone
    assert found.report.itinerary[0].end == moment(18, 30)


def test_where_fine_does_not_work_the_nearest_that_works() -> None:
    """Dinner at 6:00 pm ends the day at the beach by then, and the midpoint of 5:00 pm and
    6:00 pm is 5:30 pm."""
    dinner = ("dinner", 15, 18, 0, lasts("dinner", "PT1H"), False)
    file = at_the_beach(LATE, more=(dinner,))
    assert lengths_of(file) == [
        (("day", 2 * HOUR),),
        (("day", 2 * HOUR + 30 * MINUTE),),
        (("day", 3 * HOUR),),
    ]
    found = ranked(file)
    assert found.lengths == (("day", 3 * HOUR),)
    assert optimizer.delivered(file, *found.plan)["kai"]["late-beach"] == Fraction(20, 3)


def test_the_midpoint_is_to_the_minute_below() -> None:
    """Dinner at 6:01 pm: the midpoint of 5:00 pm and 6:01 pm is 5:30 pm, not half a minute
    later."""
    dinner = ("dinner", 15, 18, 1, lasts("dinner", "PT1H"), False)
    file = at_the_beach(LATE, more=(dinner,))
    assert [plan[0][1] for plan in lengths_of(file)] == [
        2 * HOUR,
        2 * HOUR + 30 * MINUTE,
        3 * HOUR + MINUTE,
    ]


def test_without_times_named_the_latest_that_works() -> None:
    """Over later is better, with no times: the plans take two hours, six, the most, and four.
    The preference weighs nothing and breaks the tie: six hours come first."""
    file = read(BEACH / "later-is-better.json")
    assert [plan[0][1] for plan in lengths_of(file)] == [6 * HOUR, 4 * HOUR, 2 * HOUR]
    assert ranked(file).lengths == (("day", 6 * HOUR),)


def test_where_nothing_bounds_the_length_no_latest() -> None:
    """With no longest length and no end to the TRIP, no time is the latest that works: the
    plan takes the least length."""
    said = document("later-is-better")
    for fact in said["facts"]:
        if fact["id"] == "beach-length":
            del fact["controllable_duration"]["longest"]
    file = load(said)
    assert (file.trip_opens(), file.trip_closes()) == (None, None)
    assert lengths_of(file) == [(("day", 2 * HOUR),)]


def test_a_preference_against_it_leaves_three_plans_to_choose() -> None:
    """Jo goes too, and would rather be done early: over by 5:00 pm is fine, by 7:00 pm too
    late. Each of the three times is better for one of them, so each is ranked, and the plan
    that raises the lowest SCORE is the one in between."""
    file = read(BEACH / "jo-would-rather-be-home-early.json")
    found = ranked(file)
    assert found.lengths == (("day", 3 * HOUR + 30 * MINUTE),)
    assert [plan.lengths for plan in found.next] == [
        (("day", 2 * HOUR + 45 * MINUTE),),
        (("day", 2 * HOUR),),
    ]
    assert [plan.lengths for plan in found.raising_the_lowest] == [
        (("day", 2 * HOUR + 45 * MINUTE),)
    ]


def test_each_option_is_set_by_itself_in_the_files_order() -> None:
    """A day at the beach on Saturday and one on Sunday, with dinner at 6:00 pm on Sunday.
    Each is set at its own times, Saturday first: three times each, nine plans. Sunday's
    dinner does not hold Saturday back, and the plan that delivers most is over at 6:30 pm on
    Saturday and at 6:00 pm on Sunday."""
    sunday = ("sunday", 16, 15, 0, lasts_as_chosen("sunday", "PT2H", "PT6H"), True)
    dinner = ("dinner", 16, 18, 0, lasts("dinner", "PT1H"), False)
    file = at_the_beach(LATE, more=(sunday, dinner))
    saturday = (2 * HOUR, 2 * HOUR + 45 * MINUTE, 3 * HOUR + 30 * MINUTE)
    sundays = (2 * HOUR, 2 * HOUR + 30 * MINUTE, 3 * HOUR)
    assert sorted(lengths_of(file)) == sorted(
        (("day", one), ("sunday", other)) for one in saturday for other in sundays
    )
    found = ranked(file)
    assert found.lengths == (("day", 3 * HOUR + 30 * MINUTE), ("sunday", 3 * HOUR))
    assert optimizer.delivered(file, *found.plan)["kai"]["late-beach"] == Fraction(20, 3)


def test_a_start_that_the_planners_choose_is_set_first() -> None:
    """The planners choose when the day starts, from 1:00 pm to 4:00 pm. The plans start it
    as near as they can to the time from which, at its shortest, it is over at 6:30 pm, which
    is 4:00 pm, and then set when it is over from there."""
    start = within("day", window(at(13), at(16)))
    file = at_the_beach(LATE, start=start)
    plans = optimizer.plans_that_work(file)
    assert {plan[3] for plan in plans} == {(("day", moment(16)),)}
    assert [plan[4] for plan in plans] == [
        (("day", 2 * HOUR),),
        (("day", 2 * HOUR + 15 * MINUTE),),
        (("day", 2 * HOUR + 30 * MINUTE),),
    ]
    found = ranked(file)
    assert (found.starts, found.lengths) == (
        (("day", moment(16)),),
        (("day", 2 * HOUR + 30 * MINUTE),),
    )


def test_a_want_for_more_time_and_one_for_a_later_end_set_one_after_another() -> None:
    """Kai would also like four hours at the beach, three fine: the WANT for more time comes
    first in the FILE, and sets the plans at three hours and at two and a half, and then the
    preference for a later end sets when the day is over from there."""
    file = at_the_beach(
        more_time("long-day", "beach", ("kai", "like"), fine="PT3H", too_little="PT2H"), LATE
    )
    found = ranked(file)
    assert found.lengths == (("day", 3 * HOUR + 30 * MINUTE),)
    gives = optimizer.delivered(file, *found.plan)["kai"]
    assert (gives["long-day"], gives["late-beach"]) == (10, 10)
    text = optimizer_report.as_text(file, found)
    assert (
        "The planners choose this length, and the plan sets it for a WANT for more time and one"
        " that it is over later:"
    ) in text


# The report.


@pytest.mark.parametrize("name", ["six-thirty-is-fine", "dinner-at-six"])
def test_the_report_says_that_the_plan_sets_the_length(name: str) -> None:
    file = read(BEACH / f"{name}.json")
    found = ranked(file)
    text = optimizer_report.as_text(file, found)
    assert "The planners choose this length, and the plan sets it for a WANT that it is over" in (
        text
    )
    assert "The plan shows the shortest with which it works" not in text
    shown = optimizer_report.as_json(file, found)
    assert shown["first"]["lengths"] == [  # type: ignore[index]
        {"option": "day", "takes": length_written(found.lengths[0][1])}
    ]


def test_a_plan_ranked_next_says_how_long_it_takes() -> None:
    file = read(BEACH / "jo-would-rather-be-home-early.json")
    text = optimizer_report.as_text(file, ranked(file))
    assert "  The day at the beach: Kai and Jo, taking 2 h 45 min\n" in text


def test_the_report_says_what_it_prefers() -> None:
    file = read(BEACH / "six-thirty-is-fine.json")
    assert report.record_in_words(file, "late-beach") == (
        "a late day at the beach is a like for Kai: to take part in OPTIONs that SATISFY time at"
        " the beach over later, where 5:00 pm is too early and 6:30 pm is fine, by the clocks of"
        " America/Chicago"
    )


def test_where_it_names_no_times_the_report_says_what_breaks_ties() -> None:
    file = read(BEACH / "later-is-better.json")
    text = optimizer_report.as_text(file, ranked(file))
    assert (
        "OPEN: Kai has not said, for a late day at the beach, what time is fine and what is too"
        " early. Until Kai does, it weighs nothing against Kai's other WANTs, and only breaks"
        " ties: of two plans that come out the same, the one in which time at the beach is over"
        " later comes first."
    ) in text


def test_the_solver_ranks_a_trip_with_too_many_plans_to_try_one_by_one() -> None:
    """Kai can also stop at any of nine tea houses before the soak, more OPTIONs for one PERSON
    than the OPTIMIZER that tries every plan tries. The solver learns the plans of each choice
    of who takes part that it meets: the soak is over at 9:00 pm, the latest it can be, and
    nothing is over later."""
    over = wanted(
        {
            "id": "late-soak",
            "name": "a late soak",
            "itinerary": {"more": {"of": "onsen", "ends": {"time_zone": "America/Chicago"}}},
            "holders": [holding("kai", "like")],
        }
    )
    file = stops_for_tea(over)
    with pytest.raises(optimizer.TooLarge):
        optimizer.rank(file)
    found = compiler.rank(file)
    assert found is not None
    assert found.lengths == (("soak", 4 * HOUR),)
    assert found.who[:2] == (("kai",), ("kai",))
