"""A WANT for more time in the OPTIONs that SATISFY another WANT: "more time at the onsen is
better, three hours is fine, one is too little".

Kai soaks in the onsen of a ryokan from 5:00 pm, LOCKed, and chooses how long the soak takes,
from one hour to four. Where the planners choose how long such an OPTION takes, the plans are
set at amounts of the time that the WANT counts: the least lengths that work, the total nearest
to what is fine with which the plan works, and the midpoint of the two.
"""

import json
from dataclasses import replace
from typing import Any

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import Counts, File, FileError, length_written, load, read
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
    must,
    satisfies,
    stays,
    trip_document,
    wanted,
    window,
    within,
)
from tests.test_less_time import less_time
from tests.test_limits_each_day import on
from tests.test_variants import asked, variant

HOUR = 3600
SOAK = EXAMPLES / "a-long-soak"


def more_time(
    id: str,
    of: str,
    *holders: tuple[str, int | str],
    fine: str | None = "PT3H",
    too_little: str = "PT1H",
) -> Document:
    """A WANT for more time in the OPTIONs that SATISFY ``of``, where ``fine`` is fine and
    ``too_little`` too little, or with neither."""
    lengths = {} if fine is None else {"fine": fine, "too_little": too_little}
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"more": {"of": of, "duration": lengths}},
            "holders": [holding(person, degree) for person, degree in holders],
        }
    )


LONG_SOAK = more_time("long-soak", "onsen", ("kai", "like"))


def at_the_onsen(
    *wants: Document,
    persons: tuple[str, ...] = ("kai",),
    length: Document | None = None,
    more: tuple[tuple[str, int, int, Document, bool], ...] = (),
) -> File:
    """The soak from 5:00 pm, LOCKed for these PERSONs, from one hour to four as they choose
    unless ``length`` says otherwise, with these WANTs. ``more`` adds OPTIONs at the ryokan,
    each a name, the hour and minute it starts, how long it takes and whether it SATISFIES the
    onsen, LOCKed for them too."""
    facts: list[Any] = [
        on("soak", 15, 17),
        cutoff("soak", "PT0S"),
        satisfies("soak", "onsen"),
        every("onsen"),
        length or lasts_as_chosen("soak", "PT1H", "PT4H"),
    ]
    options = [stays("soak", "ryokan")]
    locks = [lock("soak", *persons)]
    for name, hour, minute, took, soaks in more:
        facts += [on(name, 15, hour, minute), cutoff(name, "PT0S"), took]
        facts += [satisfies(name, "onsen", 10 if soaks else 0)]
        options.append(stays(name, "ryokan"))
        locks.append(lock(name, *persons))
    document = trip_document(
        list(persons),
        ["ryokan"],
        options,
        facts,
        locks,
        wants=[does_not_mind("onsen", *persons), *wants],
    )
    return load(document)


def ranked(file: File) -> optimizer.Ranked:
    """The OPTIMIZER's ranking, which the solver gives alike: it learns the plans of each
    choice of who takes part where a WANT for more time sets how long an OPTION takes."""
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    return found


def lengths_of(file: File) -> list[optimizer.Lengths]:
    """The lengths that the plans that work take, in plan order."""
    return [plan[4] for plan in optimizer.plans_that_work(file)]


# The format.


def test_more_takes_a_duration() -> None:
    file = at_the_onsen(LONG_SOAK)
    assert file.wants[1].counts == Counts("onsen", True, 3 * HOUR, HOUR, time=True)


def test_more_time_is_better_names_no_lengths() -> None:
    file = at_the_onsen(more_time("long-soak", "onsen", ("kai", "like"), fine=None))
    counts = file.wants[1].counts
    assert counts == Counts("onsen", True, time=True)
    assert counts is not None and not counts.named


def test_what_is_fine_is_more_than_what_is_too_little() -> None:
    with pytest.raises(FileError) as refused:
        at_the_onsen(more_time("long-soak", "onsen", ("kai", "like"), too_little="PT3H"))
    assert any(
        "the time that is fine is not more than what is too little" in each
        for each in refused.value.problems
    )


def test_it_names_both_lengths_or_neither() -> None:
    document = json.loads((SOAK / "three-hours-is-fine.json").read_text())
    del document["wants"][1]["itinerary"]["more"]["duration"]["too_little"]
    with pytest.raises(FileError):
        load(document)


def test_it_is_a_like_or_nothing() -> None:
    with pytest.raises(FileError):
        at_the_onsen(more_time("long-soak", "onsen", ("kai", 10)))


# What it counts and delivers.


def test_it_delivers_the_share_of_the_way_from_too_little_to_fine() -> None:
    """Two hours, half way from one hour to three, deliver 5."""
    counts = Counts("onsen", True, 3 * HOUR, HOUR, time=True)
    assert [counts.delivers(each * HOUR) for each in (0, 1, 2, 3, 4)] == [0, 0, 5, 10, 10]


def test_it_counts_the_shortest_value_of_a_contingent_range() -> None:
    """The world chooses how long the soak takes, from one hour to four: the plan is sure of
    one hour. Nothing is set."""
    file = at_the_onsen(LONG_SOAK, length=lasts_between("soak", "PT1H", "PT4H"))
    found = ranked(file)
    assert found.lengths == ()
    assert optimizer.delivered(file, *found.plan)["kai"]["long-soak"] == 0


def test_a_length_that_nobody_knows_counts_nothing() -> None:
    """The plan is sure of no time in a soak that nobody knows the length of: where a WANT for
    less time knows nothing, a WANT for more time knows at least nothing."""
    known = at_the_onsen(LONG_SOAK, length=lasts("soak", "PT2H"))
    counts = known.wants[1].counts
    assert counts is not None
    assert optimizer.counted(known, counts, ["soak"]) == 2 * HOUR
    document = json.loads((SOAK / "three-hours-is-fine.json").read_text())
    document["facts"] = [each for each in document["facts"] if each["id"] != "soak-length"]
    unknown = load(document)
    counts = unknown.wants[1].counts
    assert counts is not None
    assert optimizer.counted(unknown, counts, ["soak"]) == 0


def test_it_counts_only_an_option_that_a_fact_says_satisfies_it() -> None:
    document = json.loads((SOAK / "three-hours-is-fine.json").read_text())
    document["facts"] = [
        each
        for each in document["facts"]
        if each["id"] not in ("soak-is-the-onsen", "every-onsen-time")
    ]
    file = load(document)
    counts = file.wants[1].counts
    assert counts is not None
    assert optimizer.counted(file, counts, ["soak"]) == 0
    assert not optimizer.lengthening(file, (("kai",),))


def test_an_option_that_nobody_has_said_about_counts_all_of_its_length() -> None:
    """Nobody has said whether the steam room after the soak is the onsen. The soak takes an
    hour, which is too little, and the steam room half an hour. With the steam room the plan
    delivers 2.5 of 10 rather than 0, and the solver weighs its whole length in finding what
    knowing it could gain, as the OPTIMIZER does."""
    file = at_the_onsen(
        LONG_SOAK,
        length=lasts("soak", "PT1H"),
        more=(("steam", 19, 0, lasts("steam", "PT30M"), True),),
    )
    unstated = ("steam-gives-onsen", "every-onsen")
    file = replace(file, facts=tuple(each for each in file.facts if each.id not in unstated))
    found = ranked(file)
    assert [
        (each.option, each.want, each.degree) if isinstance(each, optimizer.Unknown) else each
        for each in found.unknowns
    ] == [("steam", "onsen", 10)]
    supposed = optimizer.supposing(file, "steam", "onsen", 10)
    assert optimizer.delivered(supposed, *found.plan)["kai"]["long-soak"] == 2.5


# The amounts a plan is set at.


def test_the_plans_are_set_at_the_least_the_fine_and_the_midpoint() -> None:
    """One hour, the least that works; three hours, which are fine; and two, half way. Three
    hours give Kai more and nobody less, so the others are no plan to choose."""
    file = at_the_onsen(LONG_SOAK)
    assert lengths_of(file) == [(("soak", HOUR),), (("soak", 2 * HOUR),), (("soak", 3 * HOUR),)]
    found = ranked(file)
    assert found.lengths == (("soak", 3 * HOUR),)
    assert found.alone
    assert found.report.itinerary[0].end == found.report.itinerary[0].start + 3 * HOUR


def test_where_fine_does_not_work_the_nearest_that_works() -> None:
    """Dinner at 7:30 pm ends the soak by then: two and a half hours, and the midpoint of
    those and one hour is one hour and three quarters."""
    dinner = ("dinner", 19, 30, lasts("dinner", "PT1H"), False)
    file = at_the_onsen(LONG_SOAK, more=(dinner,))
    assert lengths_of(file) == [
        (("soak", HOUR),),
        (("soak", HOUR + 45 * 60),),
        (("soak", 2 * HOUR + 30 * 60),),
    ]
    found = ranked(file)
    assert found.lengths == (("soak", 2 * HOUR + 30 * 60),)
    assert optimizer.delivered(file, *found.plan)["kai"]["long-soak"] == 15 / 2


def test_the_midpoint_is_to_the_minute_below() -> None:
    """Dinner at 7:31 pm: two hours and 31 minutes, and the midpoint with one hour is one hour
    and 45 minutes, not 45 and a half."""
    dinner = ("dinner", 19, 31, lasts("dinner", "PT1H"), False)
    file = at_the_onsen(LONG_SOAK, more=(dinner,))
    assert [plan[0][1] for plan in lengths_of(file)] == [HOUR, HOUR + 45 * 60, 2 * HOUR + 31 * 60]


def test_without_lengths_named_the_most_that_works() -> None:
    """More time is better, with no lengths: the plans take one hour, four, the most, and two
    and a half. The WANT weighs nothing and breaks the tie: four hours come first."""
    file = at_the_onsen(more_time("long-soak", "onsen", ("kai", "like"), fine=None))
    assert [plan[0][1] for plan in lengths_of(file)] == [4 * HOUR, 2 * HOUR + 30 * 60, HOUR]
    assert ranked(file).lengths == (("soak", 4 * HOUR),)


def test_where_nothing_bounds_the_length_no_most() -> None:
    """With no longest length and no end to the TRIP, there is no most that works: the plan
    takes the least length."""
    document = json.loads((SOAK / "more-is-better.json").read_text())
    for fact in document["facts"]:
        if fact["id"] == "soak-length":
            del fact["controllable_duration"]["longest"]
    file = load(document)
    assert (file.trip_opens(), file.trip_closes()) == (None, None)
    assert lengths_of(file) == [(("soak", HOUR),)]


def test_a_preference_against_it_leaves_three_plans_to_choose() -> None:
    """Jo goes too, and would rather soak less: one hour fine, three too much. Each of the
    three lengths is better for one of them, so each is ranked, and the plan that raises the
    lowest SCORE is the one in between."""
    short = less_time("short-soak", "onsen", ("jo", "like"), fine="PT1H", too_much="PT3H")
    file = at_the_onsen(LONG_SOAK, short, persons=("kai", "jo"))
    found = ranked(file)
    assert found.lengths == (("soak", HOUR),)
    assert [plan.lengths for plan in found.next] == [(("soak", 2 * HOUR),), (("soak", 3 * HOUR),)]
    assert [plan.lengths for plan in found.raising_the_lowest] == [(("soak", 2 * HOUR),)]


def test_several_options_take_the_least_lengths_in_the_files_order() -> None:
    """A soak before dinner and one after it, of one to three hours each: four hours in all
    take one hour before dinner and three after it, as a must for at least four hours has
    them."""
    file = at_the_onsen(
        more_time("long-soak", "onsen", ("kai", "like"), fine="PT4H", too_little="PT2H"),
        length=lasts_as_chosen("soak", "PT1H", "PT3H"),
        more=(
            ("dinner", 20, 0, lasts("dinner", "PT1H"), False),
            ("late-soak", 21, 0, lasts_as_chosen("late-soak", "PT1H", "PT3H"), True),
        ),
    )
    assert lengths_of(file) == [
        (("soak", HOUR), ("late-soak", HOUR)),
        (("soak", HOUR), ("late-soak", 2 * HOUR)),
        (("soak", HOUR), ("late-soak", 3 * HOUR)),
    ]
    assert ranked(file).lengths == (("soak", HOUR), ("late-soak", 3 * HOUR))


def test_a_contingent_length_counts_its_shortest_toward_the_amount() -> None:
    """The world chooses how long the early soak takes, one hour or two, and Kai chooses the
    late one, from one hour to three: four hours, which are fine, take the late soak three
    hours, since the plan is sure of one hour in the early one."""
    file = at_the_onsen(
        more_time("long-soak", "onsen", ("kai", "like"), fine="PT4H", too_little="PT2H"),
        length=lasts_between("soak", "PT1H", "PT2H"),
        more=(("late-soak", 20, 0, lasts_as_chosen("late-soak", "PT1H", "PT3H"), True),),
    )
    assert lengths_of(file) == [
        (("late-soak", HOUR),),
        (("late-soak", 2 * HOUR),),
        (("late-soak", 3 * HOUR),),
    ]
    found = ranked(file)
    assert found.lengths == (("late-soak", 3 * HOUR),)
    assert optimizer.delivered(file, *found.plan)["kai"]["long-soak"] == 10


# The report.


@pytest.mark.parametrize("name", ["three-hours-is-fine", "dinner-at-half-past-seven"])
def test_the_report_says_that_the_plan_sets_the_length(name: str) -> None:
    file = read(SOAK / f"{name}.json")
    found = ranked(file)
    text = optimizer_report.as_text(file, found)
    assert "The planners choose this length, and the plan sets it for a WANT for more time:" in (
        text
    )
    assert "The plan shows the shortest with which it works" not in text
    shown = optimizer_report.as_json(file, found)
    assert shown["first"]["lengths"] == [  # type: ignore[index]
        {"option": "soak", "takes": length_written(found.lengths[0][1])}
    ]
    assert "controllable" not in shown["report"]  # type: ignore[operator]


def test_a_shorter_visit_can_beat_every_length_considered() -> None:
    """Kai would happily stay for three hours. Jo is content with 90 minutes. Leaving
    after 90 minutes gives Kai 25 more points than leaving after an hour, at no cost to Jo."""
    short = less_time("short-soak", "onsen", ("jo", "like"), fine="PT1H30M", too_much="PT2H")
    both = ("kai", "jo")
    file = at_the_onsen(LONG_SOAK, short, persons=both)
    found = ranked(file)
    assert found.sure and found.total == 100
    assert found.lengths == (("soak", HOUR),)
    assert (("soak", 90 * 60),) not in lengths_of(file)
    fixed = at_the_onsen(LONG_SOAK, short, persons=both, length=lasts("soak", "PT1H30M"))
    better = ranked(fixed)
    assert dict(better.scores) == {"kai": 25, "jo": 100}
    assert better.total > found.total
    assert "schedule_search" not in optimizer_report.as_json(fixed, better)
    assert "schedules considered" not in optimizer_report.as_text(fixed, better)
    heading = optimizer_report.as_text(file, found).splitlines()[0]
    assert "schedules considered" in heading and "Other durations may score higher." in heading
    assert optimizer_report.as_json(file, found)["schedule_search"] == "sampled"

    weighed = compiler.weigh(file, ["soak"])
    assert weighed == optimizer.weigh(file, ["soak"])
    assert weighed.best == found.best
    assert optimizer_report.weighed_as_json(file, weighed)["schedule_search"] == "sampled"
    text = optimizer_report.weighed_as_text(file, weighed)
    assert "schedules considered" in text.splitlines()[0]
    assert "Other durations may score higher." in text
    exact = compiler.weigh(fixed, ["soak"])
    assert exact.best == better.best
    assert "schedule_search" not in optimizer_report.weighed_as_json(fixed, exact)
    assert "schedules considered" not in optimizer_report.weighed_as_text(fixed, exact)


def test_a_range_the_travelers_cannot_choose_is_not_a_sample() -> None:
    file = at_the_onsen(LONG_SOAK, length=lasts_between("soak", "PT1H", "PT4H"))
    found = ranked(file)
    assert "schedule_search" not in optimizer_report.as_json(file, found)
    assert "schedules considered" not in optimizer_report.as_text(file, found)


def test_the_warning_applies_to_plans_compared_and_repairs_too() -> None:
    file = asked(at_the_onsen(LONG_SOAK), variant("visit", ("pin", "soak", ("kai",))))
    beside = compiler.side_by_side(file)
    assert beside == optimizer.side_by_side(file)
    text = optimizer_report.as_text(file, ranked(file), variants=beside)
    assert "Of the schedules considered, it comes first" in text

    # Both visits start at five. A fix can release the LOCK on tea and let Kai soak.
    clash = at_the_onsen(LONG_SOAK, more=(("tea", 17, 0, lasts("tea", "PT1H"), False),))
    checked = compiler.check(clash)
    repair = compiler.repair(clash, 3)
    assert repair.fixes and repair == optimizer.repair(clash, 3)
    assert "schedule_search" not in optimizer_report.as_json(clash, checked)
    assert optimizer_report.as_json(clash, checked, repair)["schedule_search"] == "sampled"
    text = optimizer_report.as_text(clash, checked, repair)
    assert "Other durations may score higher." in text
    assert "Of the schedules considered with this fix, this plan comes first" in text


def _lunch(*, clash: bool = False) -> File:
    """Alex must take the tour. A short tour leaves time for lunch with a friend."""
    options = [stays("tour", "dock"), stays("lunch", "dock")]
    facts = [
        on("tour", 15, 10),
        lasts_between("tour", "PT30M", "PT90M"),
        on("lunch", 15, 11),
        lasts("lunch", "PT30M"),
        satisfies("lunch", "pie"),
        every("pie"),
    ]
    locks = [lock("tour", "alex")]
    if clash:
        options.append(stays("reading", "dock"))
        facts.extend([on("reading", 15, 10), lasts("reading", "PT30M")])
        locks.append(lock("reading", "alex"))
    facts.extend(cutoff(option["id"], "PT0S") for option in options)
    return load(
        trip_document(
            ["alex"], ["dock"], options, facts, locks, wants=[must("pie", likes=["alex"])]
        )
    )


def test_a_sure_ranking_can_favor_a_plan_that_misses_lunch() -> None:
    file = asked(_lunch(), variant("meal", ("pin-meal", "lunch", ("alex",))))
    assert compiler.check(file).robust is True
    first = ranked(file)
    assert first.sure and first.report.robust is False
    beside = compiler.side_by_side(file)
    assert beside == optimizer.side_by_side(file)
    words = optimizer_report.as_text(file, first, variants=beside)
    lead, rest = words.split("SCOREs under", 1)
    assert "Timing at risk" in lead and "weights" in lead
    assert "first for sure" not in words and "no plan is sure" not in words
    meal, detail = rest.split("The plan shown first:")
    assert "Timing at risk" in meal.split("VARIANT meal:")[1]
    assert "this plan may fail" in detail and "30 min" in detail
    raw: dict[str, Any] = optimizer_report.as_json(file, first, variants=beside)
    assert raw["first"]["sure"] and not raw["report"]["robust"]
    assert not raw["variants"][0]["report"]["robust"]


def test_each_fix_says_whether_its_own_first_plan_is_at_risk() -> None:
    file = _lunch(clash=True)
    fixes = compiler.repair(file)
    assert fixes == optimizer.repair(file)
    assert {fix.first.report.robust for fix in fixes.fixes} == {True, False}
    text = optimizer_report.as_text(file, compiler.check(file), fixes)
    assert text.count("Timing at risk") == sum(not fix.first.report.robust for fix in fixes.fixes)


def test_a_check_without_a_robust_plan_still_says_so() -> None:
    file = read(EXAMPLES / "flight-home" / "works-but-risky.json")
    assert "no plan is sure to hold" in report.as_text(file, compiler.check(file))
    first = ranked(file)
    assert first.alone
    text = optimizer_report.as_text(file, first)
    assert "Timing at risk" in text.split("SCOREs under")[0]
    assert "first for sure" not in text and "no plan is sure" not in text


def test_a_plan_ranked_next_says_how_long_it_takes() -> None:
    file = read(SOAK / "jo-would-rather-keep-it-short.json")
    text = optimizer_report.as_text(file, ranked(file))
    assert "  The soak in the onsen: Kai and Jo, taking 2 h\n" in text


def test_the_report_says_what_it_prefers() -> None:
    """Where a WANT replaces the onsen, the report names each WANT that names it, in words."""
    hot_spring = wanted(
        {
            "id": "hot-spring",
            "name": "hot-spring",
            "replaces": ["onsen"],
            "holders": [holding("kai", "like")],
        }
    )
    file = at_the_onsen(LONG_SOAK, hot_spring)
    assert (
        "long-soak is a like for kai: to spend more time in OPTIONs that SATISFY onsen, where 1 h"
        " is too little and 3 h is fine."
    ) in report.as_text(file, compiler.check(file))


def stops_for_tea(*wants: Document) -> File:
    """The soak from 5:00 pm, LOCKed for Kai, from one hour to four as they choose, and nine
    tea houses before it, each for half an hour, at 8:00 am, 9:00 am and so on, none LOCKed.
    Kai would like tea, and these WANTs."""
    teas = [f"tea-{number}" for number in range(9)]
    facts: list[Any] = [
        on("soak", 15, 17),
        cutoff("soak", "PT0S"),
        satisfies("soak", "onsen"),
        every("onsen"),
        lasts_as_chosen("soak", "PT1H", "PT4H"),
    ]
    for number, tea in enumerate(teas):
        facts += [on(tea, 15, 8 + number), cutoff(tea, "PT0S"), lasts(tea, "PT30M")]
        facts += [satisfies(tea, "tea"), satisfies(tea, "onsen", 0)]
    tea = wanted({"id": "tea", "name": "tea", "holders": [holding("kai", "like")]})
    document = trip_document(
        ["kai"],
        ["ryokan"],
        [stays(name, "ryokan") for name in ("soak", *teas)],
        facts,
        [lock("soak", "kai")],
        wants=[does_not_mind("onsen", "kai"), tea, *wants],
    )
    return load(document)


def test_the_solver_ranks_a_trip_with_too_many_plans_to_try_one_by_one() -> None:
    """Kai can stop at ten OPTIONs, more than the OPTIMIZER that tries every plan tries for one
    PERSON. The solver learns the plans of each choice of who takes part that it meets, and
    the plan shown first sets the soak at three hours, which is fine, with tea at 8:00 am."""
    file = stops_for_tea(LONG_SOAK)
    with pytest.raises(optimizer.TooLarge):
        optimizer.rank(file)
    found = compiler.rank(file)
    assert found is not None
    assert found.lengths == (("soak", 3 * HOUR),)
    assert found.who[:2] == (("kai",), ("kai",))
    assert not any(found.who[2:])
    assert optimizer.delivered(file, *found.plan)["kai"]["long-soak"] == 10


def test_the_solver_times_a_plan_with_the_lengths_that_it_sets() -> None:
    """Kai and Jo can start the soak at any time from 3:00 pm to 6:00 pm, for half an hour to
    three hours, and have dinner at 3:30 pm for an hour, both LOCKed. Only half an hour fits
    before dinner, so a plan that sets the soak longer has dinner first. The solver times the
    steps of each plan with the lengths that it sets."""
    persons = ("kai", "jo")
    document = trip_document(
        list(persons),
        ["ryokan"],
        [stays("soak", "ryokan"), stays("dinner", "ryokan")],
        [
            within("soak", window(at(15), at(18))),
            cutoff("soak", "PT0S"),
            satisfies("soak", "onsen"),
            every("onsen"),
            lasts_as_chosen("soak", "PT30M", "PT3H"),
            on("dinner", 15, 15, 30),
            cutoff("dinner", "PT0S"),
            lasts("dinner", "PT1H"),
            satisfies("dinner", "onsen", 0),
        ],
        [lock("soak", *persons), lock("dinner", *persons)],
        wants=[does_not_mind("onsen", *persons), LONG_SOAK],
    )
    found = ranked(load(document))
    assert found.lengths == (("soak", 3 * HOUR),)
    assert [step.option for step in found.report.itinerary] == ["dinner", "soak"]
