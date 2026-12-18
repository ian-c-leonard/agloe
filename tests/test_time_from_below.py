"""A limit from below can be on the time spent: "at least four hours at the beach". Each OPTION
that SATISFIES the WANT it names adds the time from its start to its end. Where the planners
choose how long such OPTIONs take, the plan takes the least lengths that add up to enough, one
OPTION after another in the FILE's order, found exactly."""

from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import File, FileError, load
from tests.stories import (
    any_time,
    at,
    at_most,
    can,
    cannot,
    cutoff,
    does_not_mind,
    every,
    holding,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lock,
    made,
    must,
    requires,
    satisfies,
    starts_at,
    stays,
    trip_document,
    trip_ends,
    trip_starts,
    wanted,
    window,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_limits_each_day import on
from tests.test_not_over_before import not_before, taken
from tests.test_times_of_day import checked, moment

HOUR = 3600
BEACH = does_not_mind("beach", "sam")


def at_least_time(seconds: str, *persons: str, degree: int = 10) -> Any:
    """A limit from below on the time spent at the beach, held by these PERSONs, Sam by
    default."""
    holders = [holding(person, degree) for person in persons or ("sam",)]
    limit = {"at_least": {"duration": seconds, "of": "beach"}}
    return wanted(
        {"id": "long-beach", "name": "long-beach", "itinerary": limit, "holders": holders}
    )


def beach_document(
    *visits: tuple[str, int, Any],
    need: str = "PT4H",
    complete: bool = True,
    more: tuple[Any, ...] = (),
) -> dict[str, Any]:
    """Sam's visits to the beach, each a name, the hour it starts and the FACT about how long
    it takes, or None for none, all LOCKed, with a limit from below on the time spent there."""
    facts: list[Any] = []
    for name, hour, length in visits:
        facts += [on(name, 15, hour), cutoff(name, "PT0S"), satisfies(name, "beach")]
        facts += [length] if length is not None else []
    document = trip_document(
        ["sam"],
        ["shore"],
        [stays(name, "shore") for name, _, _ in visits],
        [*facts, *([every("beach")] if complete else [])],
        [lock(name, "sam") for name, _, _ in visits],
        wants=[BEACH, at_least_time(need), *more],
    )
    document["persons"][0]["name"] = "Sam"
    return document


def at_the_beach(*visits: tuple[str, int, Any], **more: Any) -> File:
    """The FILE that ``beach_document`` writes."""
    return load(beach_document(*visits, **more))


def chosen(name: str, shortest: str = "PT1H", longest: str = "PT3H") -> Any:
    return lasts_as_chosen(name, shortest, longest)


MORNING_AND_AFTERNOON = (("morning", 9, chosen("morning")), ("afternoon", 15, chosen("afternoon")))


# The format.


def test_a_limit_from_below_can_be_on_the_time_spent() -> None:
    file = at_the_beach(*MORNING_AND_AFTERNOON)
    limit = file.wants[1].at_least
    assert limit is not None
    assert (limit.times, limit.seconds, limit.of) == (None, 4 * HOUR, "beach")


def test_it_states_times_or_a_duration_and_not_both() -> None:
    document = beach_document(*MORNING_AND_AFTERNOON)
    document["wants"][1]["itinerary"]["at_least"]["times"] = 2
    with pytest.raises(FileError):
        load(document)


def test_no_time_at_all_asks_nothing() -> None:
    with pytest.raises(FileError) as refused:
        at_the_beach(*MORNING_AND_AFTERNOON, need="PT0S")
    assert any("at least no time at all asks nothing" in each for each in refused.value.problems)


def test_it_is_a_must_or_nothing() -> None:
    document = beach_document(*MORNING_AND_AFTERNOON)
    document["wants"][1]["holders"][0]["degree"] = "like"
    with pytest.raises(FileError):
        load(document)


# What it asks.


def test_the_lengths_add_up_to_enough() -> None:
    """One hour in the morning and three in the afternoon: the morning comes first in the FILE,
    and the afternoon is the shortest that still makes four hours."""
    found = checked(at_the_beach(*MORNING_AND_AFTERNOON))
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(9), HOUR), (moment(15), 3 * HOUR)]


def test_the_first_in_the_file_is_the_shortest() -> None:
    afternoon, morning = MORNING_AND_AFTERNOON[1], MORNING_AND_AFTERNOON[0]
    found = checked(at_the_beach(afternoon, morning))
    assert taken(found) == [(moment(9), 3 * HOUR), (moment(15), HOUR)]


def test_the_report_says_each_is_the_shortest_given_those_before_it() -> None:
    file = at_the_beach(*MORNING_AND_AFTERNOON)
    words = report.as_text(file, checked(file))
    assert (
        "The planners choose these lengths. The plan shows the shortest with which it works for"
        " each, given the lengths of the OPTIONs before it in the FILE:\n  1 h for morning\n"
        "  3 h for afternoon"
    ) in words


def test_what_else_is_planned_holds_a_length_back() -> None:
    """Dinner at 5 pm leaves the afternoon two hours at most, so the morning takes two."""
    document = beach_document(*MORNING_AND_AFTERNOON, ("dinner", 17, lasts("dinner", "PT1H")))
    document["facts"] = [
        satisfies("dinner", "beach", 0) if fact["id"] == "dinner-gives-beach" else fact
        for fact in document["facts"]
    ]
    found = checked(load(document))
    assert found.answer is Answer.FEASIBLE
    assert taken(found)[:2] == [(moment(9), 2 * HOUR), (moment(15), 2 * HOUR)]


def test_a_fixed_length_counts_as_it_is() -> None:
    found = checked(
        at_the_beach(("morning", 9, lasts("morning", "PT2H30M")), MORNING_AND_AFTERNOON[1])
    )
    assert taken(found) == [(moment(9), 2 * HOUR + 1800), (moment(15), HOUR + 1800)]


def test_too_little_time_rules_out_every_plan() -> None:
    file = at_the_beach(*MORNING_AND_AFTERNOON, need="PT7H")
    assert checked(file).answer is Answer.INFEASIBLE
    records = ("morning-length", "afternoon-length", "every-beach", "long-beach")
    assert is_one_conflict(file, records)


def test_an_option_that_nobody_knows_the_end_of_adds_nothing_at_worst() -> None:
    """Nobody has said how long the morning takes: in the worst case it adds nothing, and in
    the best case it takes as long as Sam needs."""
    file = at_the_beach(("morning", 9, None), MORNING_AND_AFTERNOON[1])
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "says how long morning takes, and the plan works with it" in report.as_text(file, found)


def test_the_world_may_choose_a_length_that_a_plan_relies_on() -> None:
    """The morning takes from one hour to three, as the world chooses: a plan may rely on
    three, and it is not ROBUST, since one hour leaves Sam short."""
    file = at_the_beach(
        ("morning", 9, lasts_between("morning", "PT1H", "PT3H")),
        ("afternoon", 15, lasts("afternoon", "PT1H")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert not found.robust


def test_a_robust_plan_has_enough_at_the_shortest() -> None:
    file = at_the_beach(
        ("morning", 9, lasts_between("morning", "PT3H", "PT4H")),
        ("afternoon", 15, lasts("afternoon", "PT1H")),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.robust


def test_another_option_might_make_up_the_rest() -> None:
    """The FILE does not say that these are the only times at the beach: another might be
    found, and nobody knows yet."""
    file = at_the_beach(*MORNING_AND_AFTERNOON, need="PT7H", complete=False)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "another OPTION that SATISFIES beach is found for Sam" in report.as_text(file, found)


def test_another_option_cannot_pass_a_limit_on_the_time_spent() -> None:
    limit = at_most("PT6H", "beach", "sam", id="not-too-long")
    file = at_the_beach(*MORNING_AND_AFTERNOON, need="PT7H", complete=False, more=(limit,))
    assert checked(file).answer is Answer.INFEASIBLE


@pytest.mark.parametrize(("most", "answer"), [(2, Answer.INFEASIBLE), (3, Answer.UNDETERMINED)])
def test_another_option_is_one_more_for_a_limit_on_the_times(most: int, answer: Answer) -> None:
    limit = at_most(most, "beach", "sam", id="not-too-often")
    file = at_the_beach(*MORNING_AND_AFTERNOON, need="PT7H", complete=False, more=(limit,))
    assert checked(file).answer is answer


def class_and_beach(
    *facts: Any,
    who: str = "sam",
    degree: int | None = 0,
    end: int = 14,
    start: int = 9,
    more: tuple[Any, ...] = (),
) -> File:
    """Five hours for a class and four hours at the beach. The class might be at the beach."""
    counts = [] if degree is None else [satisfies("class", "beach", degree)]
    return load(
        trip_document(
            ["sam", "jo"],
            ["town"],
            [stays("class", "town")],
            [starts_at("class", start), cutoff("class", "PT0S"), *facts, *counts],
            [made(trip_starts(9), "sam"), made(trip_ends(end), "sam"), lock("class", who)],
            wants=[BEACH, at_least_time("PT4H"), *more],
        )
    )


def test_an_unlisted_visit_cannot_use_time_already_spoken_for() -> None:
    file = class_and_beach(lasts("class", "PT2H"))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert set(found.conflict) == {
        "trip-start",
        "trip-end",
        "long-beach",
        "lock-class",
        "class-length",
        "class-gives-beach",
    }
    assert is_one_conflict(file, found.conflict)


@pytest.mark.parametrize("duration", [lasts_between, lasts_as_chosen])
def test_even_the_shortest_class_has_to_leave_enough_time(duration: Any) -> None:
    tight = class_and_beach(duration("class", "PT1H1S", "PT2H"))
    fits = class_and_beach(duration("class", "PT1H", "PT2H"))
    assert checked(tight).answer is Answer.INFEASIBLE
    assert checked(fits).answer is Answer.UNDETERMINED


def test_the_time_is_each_persons_own_and_a_class_can_count_too() -> None:
    length = lasts("class", "PT2H")
    assert checked(class_and_beach(length, who="jo")).answer is Answer.UNDETERMINED
    assert checked(class_and_beach(length, end=15)).answer is Answer.UNDETERMINED
    assert checked(class_and_beach(length, degree=1)).answer is Answer.UNDETERMINED
    assert checked(class_and_beach(lasts("class", "PT4H"), degree=1)).answer is Answer.FEASIBLE


def test_sam_needs_the_class_to_count_as_well_as_another_visit() -> None:
    file = class_and_beach(lasts("class", "PT2H"), degree=None)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert report.as_json(file, found)["missing"] == [
        [
            {"what": "satisfies", "option": "class", "want": "beach", "at_most": None},
            {"what": "another option", "person": "sam", "want": "beach", "at_most": None},
        ]
    ]


@pytest.mark.parametrize("duration", [lasts_as_chosen, lasts_between])
def test_the_class_can_supply_all_four_hours_if_it_counts(duration: Any) -> None:
    only_one = at_most(1, "beach", "sam", id="once")
    file = class_and_beach(duration("class", "PT2H", "PT5H"), degree=None, more=(only_one,))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert report.as_json(file, found)["missing"] == [
        [{"what": "satisfies", "option": "class", "want": "beach", "at_most": None}]
    ]


def test_neither_upper_bound_discards_a_longer_class_that_would_be_enough() -> None:
    file = class_and_beach(chosen("class", "PT2H", "PT5H"), degree=None)
    yes = reference.Unknown("satisfies", "class", want="beach")
    no = reference.Unknown("does not satisfy", "class", want="beach")
    for world in (
        reference.with_these_at_best(file, [yes]),
        reference.no_better_than(file, ()),
        reference.as_well_as(file, [yes, no]),
    ):
        assert reference.any_works(file, world)
        assert compiler.works(file, world)


def test_one_visit_cannot_span_a_class_in_the_middle_of_the_day() -> None:
    once = at_most(1, "beach", "sam", id="once")
    length = lasts("class", "PT2H")
    split = class_and_beach(length, start=11, end=15, more=(once,))
    found = checked(split)
    assert found.answer is Answer.INFEASIBLE
    assert is_one_conflict(split, found.conflict)
    assert {"once", "class-time", "lock-class"} <= set(found.conflict)
    # With no single-visit limit, two separate visits could work.
    assert checked(class_and_beach(length, start=11, end=15)).answer is Answer.UNDETERMINED
    after = class_and_beach(length, start=13, end=15, more=(once,))
    assert checked(after).answer is Answer.UNDETERMINED
    others = class_and_beach(length, start=11, end=15, who="jo", more=(once,))
    assert checked(others).answer is Answer.UNDETERMINED


@pytest.mark.parametrize(
    "length,answer", [("PT1H", Answer.UNDETERMINED), ("PT1H1S", Answer.INFEASIBLE)]
)
def test_the_only_long_enough_gap_is_between_two_commitments(length: str, answer: Answer) -> None:
    facts: list[Any] = []
    for name, start, duration in (("tea", 15, "PT1H"), ("lesson", 10, length)):
        facts.extend(
            [
                starts_at(name, start),
                lasts(name, duration),
                cutoff(name, "PT0S"),
                satisfies(name, "beach", 0),
            ]
        )
    document = trip_document(
        ["sam"],
        ["town"],
        [stays("tea", "town"), stays("lesson", "town")],
        facts,
        [
            made(trip_starts(9), "sam"),
            made(trip_ends(18), "sam"),
            lock("lesson", "sam"),
            lock("tea", "sam"),
        ],
        wants=[BEACH, at_least_time("PT4H"), at_most(1, "beach", "sam", id="once")],
    )
    found = checked(load(document))
    assert found.answer is answer
    if answer is Answer.INFEASIBLE:
        assert {"lock-lesson", "lock-tea", "once"} <= set(found.conflict)


def test_the_one_visit_can_be_the_class_itself() -> None:
    once = at_most(1, "beach", "sam", id="once")
    file = class_and_beach(
        chosen("class", "PT2H", "PT4H"), start=11, end=15, degree=None, more=(once,)
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert report.as_json(file, found)["missing"] == [
        [{"what": "satisfies", "option": "class", "want": "beach", "at_most": None}]
    ]


def test_the_class_cannot_count_for_the_minimum_and_escape_the_maximum() -> None:
    only_one = at_most(1, "beach", "sam", id="once")
    length = lasts("class", "PT2H")
    tight = class_and_beach(length, degree=None, more=(only_one,))
    assert checked(tight).answer is Answer.INFEASIBLE
    loose = class_and_beach(length, degree=None, more=(only_one,), end=15)
    assert checked(loose).answer is Answer.UNDETERMINED


def test_only_the_shorter_lesson_leaves_four_hours_to_find() -> None:
    facts: list[Any] = []
    for name, length in (("course", "PT2H"), ("lesson", "PT1H")):
        facts.extend(
            [
                starts_at(name, 9),
                lasts(name, length),
                cutoff(name, "PT0S"),
                satisfies(name, "beach", 0),
            ]
        )
    first = {**lock("class", "sam"), "lock": ["course", "lesson"]}
    document = trip_document(
        ["sam"],
        ["town"],
        [stays("course", "town"), stays("lesson", "town")],
        facts,
        [made(trip_starts(9), "sam"), made(trip_ends(14), "sam"), first],
        wants=[BEACH, at_least_time("PT4H")],
    )
    file = load(document)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert found.firsts == (("lock-class", "lesson"),)
    text = report.as_text(file, found)
    assert "is found for sam and fits around their other plans" in text
    assert "Check for a long enough gap, including travel." in text


def test_an_unrelated_search_does_not_suggest_beach_time_is_missing() -> None:
    document = beach_document(("swim", 9, lasts("swim", "PT4H")))
    document["wants"].append(must("lunch", "sam"))
    document["facts"].append(satisfies("swim", "lunch", 0))
    file = load(document)
    text = report.as_text(file, checked(file))
    assert "another OPTION that SATISFIES lunch is found" in text
    assert "Check for a long enough gap" not in text


def test_it_asks_nothing_of_a_holder_at_zero() -> None:
    document = beach_document(*MORNING_AND_AFTERNOON, need="PT7H")
    document["wants"][1]["holders"][0]["degree"] = 0
    found = checked(load(document))
    assert found.answer is Answer.FEASIBLE
    assert taken(found) == [(moment(9), HOUR), (moment(15), HOUR)]


def test_it_counts_only_who_takes_part() -> None:
    """Jo holds it too, and cannot swim, which each visit asks of each who takes part."""
    document = beach_document(*MORNING_AND_AFTERNOON)
    document["persons"].append({"id": "jo", "name": "Jo"})
    document["capabilities"].append({"id": "swim", "name": "swim"})
    document["facts"] += [can("sam", "swim"), cannot("jo", "swim")]
    document["facts"] += [requires(name, "swim", "each") for name, _, _ in MORNING_AND_AFTERNOON]
    document["wants"][1]["holders"].append(holding("jo", 10))
    assert checked(load(document)).answer is Answer.INFEASIBLE


# Both checkers, and the least lengths.


def random_file(rng: Random) -> File:
    """One to three visits to the beach, each with a start and a length of each kind, a limit
    from below on the time spent there, and some with a limit on the time or the times, or a
    WANT that a visit is not over before a time."""
    visits: list[Any] = []
    facts: list[Any] = []
    for number in range(rng.randint(1, 3)):
        name = f"visit{number}"
        kind = rng.random()
        if kind < 0.5:
            facts.append(on(name, 15, rng.randrange(6, 22)))
        elif kind < 0.85:
            first = rng.randrange(6, 20)
            facts.append(within(name, window(at(first), at(min(first + rng.randint(0, 4), 23)))))
        else:
            facts.append(any_time(name))
        length = rng.random()
        shortest = rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])
        longest = rng.choice(["PT2H", "PT3H", "PT5H", "PT9H"])
        if length < 0.25:
            facts.append(lasts(name, rng.choice(["PT30M", "PT1H", "PT3H"])))
        elif length < 0.7:
            facts.append(lasts_as_chosen(name, shortest, longest))
        elif length < 0.9:
            facts.append(lasts_between(name, shortest, longest))
        facts += [cutoff(name, "PT0S"), satisfies(name, "beach", rng.choice([10, 10, 10, 0]))]
        visits.append(stays(name, "shore"))
    wants: list[Any] = [BEACH, at_least_time(rng.choice(["PT1H", "PT3H", "PT4H30M", "PT8H"]))]
    if rng.random() < 0.3:
        wants.append(at_most(rng.choice(["PT4H", "PT6H"]), "beach", "sam", id="not-too-long"))
    if rng.random() < 0.2:
        wants.append(at_most(rng.choice([1, 2]), "beach", "sam", id="not-too-often"))
    if rng.random() < 0.2:
        wants.append(not_before(rng.choice(["12:00", "19:00"]), of="beach"))
    names = [visit["id"] for visit in visits]
    return load(
        trip_document(
            ["sam"],
            ["shore"],
            visits,
            [*facts, *([every("beach")] if rng.random() < 0.7 else [])],
            [lock(name, "sam") for name in names if rng.random() < 0.8],
            wants=wants,
        )
    )


@pytest.mark.parametrize("seed", range(40))
def test_both_checkers_agree_at_random(seed: int) -> None:
    file = random_file(Random(seed))
    assert compiler.check(file) == answers.check(file)


def fixed_visits(rng: Random, lengths: dict[str, tuple[bool, int]] | None = None) -> File:
    """Two or three visits at fixed times, each as long as the planners choose, with a limit
    from below on the time spent and maybe a limit on it too. ``lengths`` holds, for some of
    them, whether it takes exactly so many seconds, or else the most it can take instead of a
    random one."""
    lengths = lengths or {}
    visits: list[tuple[str, int, Any]] = []
    for number in range(rng.randint(2, 3)):
        name = f"visit{number}"
        hour = rng.randrange(6, 20)
        shortest = rng.choice(["PT0S", "PT30M", "PT1H"])
        longest = rng.choice(["PT2H", "PT3H", "PT9H"])
        length = chosen(name, shortest, longest)
        if name in lengths:
            exactly, seconds = lengths[name]
            length = (
                lasts(name, f"PT{seconds}S") if exactly else chosen(name, shortest, f"PT{seconds}S")
            )
        visits.append((name, hour, length))
    more: list[Any] = []
    if rng.random() < 0.3:
        more.append(at_most(rng.choice(["PT4H", "PT6H"]), "beach", "sam", id="not-too-long"))
    return at_the_beach(*visits, need=rng.choice(["PT2H", "PT4H", "PT6H"]), more=tuple(more))


@pytest.mark.parametrize("seed", range(60))
def test_no_length_is_shorter_without_one_before_it_longer(seed: int) -> None:
    """Each length the planners choose is the least with which the plan works, given those
    before it in the FILE: with those fixed at their lengths, and this one a second shorter at
    most, no plan works."""
    file = fixed_visits(Random(seed))
    found = checked(file)
    if found.answer is not Answer.FEASIBLE:
        return
    shown = {
        step.option: step.end - step.start
        for step in found.itinerary
        if step.option is not None and step.end is not None
    }
    fixed: dict[str, tuple[bool, int]] = {}
    for option in file.options:
        length = shown[option.id]
        duration = file.duration_given(option.id)
        assert duration is not None
        if length > duration.shortest:
            shorter = fixed_visits(Random(seed), {**fixed, option.id: (False, length - 1)})
            assert answers.check(shorter).answer is not Answer.FEASIBLE
        fixed[option.id] = (True, length)


@pytest.mark.parametrize("end,answer", [(10, Answer.INFEASIBLE), (13, Answer.UNDETERMINED)])
def test_an_unlisted_visit_cannot_take_more_time_than_the_entire_trip(
    end: int, answer: Answer
) -> None:
    document = beach_document(complete=False)
    document["decisions"] = [made(trip_starts(9), "sam"), made(trip_ends(end), "sam")]
    found = checked(load(document))
    assert found.answer is answer
    if answer is Answer.INFEASIBLE:
        assert {"long-beach", "trip-start", "trip-end"} <= set(found.conflict)
