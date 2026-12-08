"""A CONTROLLABLE duration: the planners choose how long an OPTION takes, within a range."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from itertools import product
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import Duration, File, FileError, read
from agloe.reference import (
    Constraint,
    Itinerary,
    Step,
    World,
    broken,
    broken_as_listed,
    in_world,
    longest_case,
    worst_case,
)
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    carries,
    cutoff,
    every_transfer,
    every_use,
    hands_over,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lies_at,
    lock,
    moves,
    seconds,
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
from tests.test_view_trip import holds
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
        a_day({"id": "visit-length", "option": "visit", "controllable_duration": {}, "at": FOUND})
    assert "/facts/0: fits no known shape" in str(refused.value)


def test_the_shortest_value_of_a_controllable_range_is_no_longer_than_the_longest() -> None:
    with pytest.raises(FileError) as refused:
        a_day(chosen("PT3H", "PT1H"))
    assert "/facts/0: the shortest duration is longer than the longest" in str(refused.value)


def test_a_later_duration_of_whatever_kind_outranks_the_earlier() -> None:
    first = chosen("PT1H")
    for other in (lasts("visit", "PT1H"), lasts_between("visit", "PT1H", "PT2H"), chosen("PT1H")):
        file = a_day(first, {**other, "id": "again"})
        assert [(each.fact.id, each.by) for each in file.outranked] == [(first["id"], "again")]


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


def buys(file: File, found: answers.Report) -> bool:
    """Whether the plan of a FEASIBLE report takes a place of an OFFER."""
    return bool(report._to_buy(file, found))  # pyright: ignore[reportPrivateUsage]


def no_longer_value_helps(file: File, some: Random | None = None) -> tuple[Answer, int, int, int]:
    """Checks one FILE against itself with every exact length, and says what it found:
    the answer, how many longer choices it checked, how many of them answer worse, and how
    many have a plan that takes a place of an OFFER.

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
    worse = bought = 0
    for other in longer:
        at_that = answers.check(other)
        assert RANK[at_that.answer] <= RANK[found.answer]
        if at_that.answer is Answer.FEASIBLE:
            # The first three rules for the plan shown: a ROBUST plan that takes no place
            # of an OFFER, then a ROBUST one, then one that takes no place.
            if at_that.robust:
                assert found.robust
            if not buys(other, at_that):
                assert not buys(file, found) or (found.robust and not at_that.robust)
            bought += buys(other, at_that)
        worse += at_that.answer is not found.answer or at_that.robust != found.robust
    if found.answer is Answer.FEASIBLE:
        for step in found.itinerary:
            length = None if step.option is None else file.duration(step.option)
            if length is not None and length.controllable:
                assert step.end == step.start + length.shortest
    return found.answer, len(longer), worse, bought


def test_no_longer_value_makes_a_trip_work() -> None:
    rng = Random(20261130)
    answered: set[Answer] = set()
    compared = worse = bought = 0
    for number in range(260):
        plain = random_trip(
            rng,
            0.1,
            contingent=0.3,
            with_ways=0.6,
            with_wants=0.4 if number % 2 else 0,
            with_times=0.5,
            with_rights=0.6 if number % 3 == 0 else 0,
            with_windows=0.5,
        )
        found = no_longer_value_helps(with_chosen_lengths(rng, plain))
        answered.add(found[0])
        compared, worse, bought = compared + found[1], worse + found[2], bought + found[3]
    assert answered == set(Answer)
    # The lengths matter in these trips: 111 of the 869 longer choices answer worse.
    assert compared > 700
    assert worse > 80


def test_no_longer_value_saves_a_place_of_an_offer() -> None:
    """The first three rules for the plan shown, in trips where OPTIONs need rights."""
    rng = Random(20261133)
    compared = worse = bought = 0
    for _ in range(300):
        plain = random_trip(rng, 0, contingent=0.3, with_ways=0.4, with_rights=1)
        found = no_longer_value_helps(with_chosen_lengths(rng, plain))
        compared, worse, bought = compared + found[1], worse + found[2], bought + found[3]
    # Of 1,238 longer choices, 85 answer worse and 50 have a plan that takes a place.
    assert compared > 1000
    assert worse > 50
    assert bought > 40


def test_no_longer_value_makes_a_trip_with_objects_work() -> None:
    """A longer OPTION brings what it carries later, and ends a hand-over no sooner."""
    rng = Random(20261131)
    some = Random(7)
    answered: set[Answer] = set()
    compared = worse = 0
    for _ in range(100):
        file = with_chosen_lengths(rng, a_trip_with_objects(rng, leave_out=0.1))
        answer, others, harder, _ = no_longer_value_helps(file, some)
        answered.add(answer)
        compared += others
        worse += harder
    assert answered == set(Answer)
    # Here 24 of the 346 longer choices answer worse.
    assert compared > 300
    assert worse > 15


# The check of an ITINERARY that chooses a length.


def with_length(itinerary: Itinerary, option: str, length: int | None) -> Itinerary:
    """The same ITINERARY, where one OPTION takes this long, or has no end."""
    return tuple(
        replace(step, end=None if length is None else step.start + length)
        if step.option == option
        else step
        for step in itinerary
    )


def breaks(file: File, itinerary: Itinerary) -> list[Constraint]:
    """The CONSTRAINTs that an ITINERARY breaks in the worst case, however it is asked."""
    found = broken(file, worst_case(file), itinerary)
    assert broken_as_listed(file, worst_case(file), itinerary) == found
    return [each.constraint for each in found]


def test_an_itinerary_can_choose_any_length_in_the_range() -> None:
    """The visit takes between one and three hours, as the planners choose."""
    file = a_day(chosen("PT1H", "PT3H"), starts_at("visit", 10), ENTRY)
    plan = checked(file).itinerary
    for length, fits in ((3599, False), (3600, True), (7200, True), (10800, True), (10801, False)):
        assert breaks(file, with_length(plan, "visit", length)) == (
            [] if fits else [Constraint.DURATION]
        )
    # The ITINERARY has to say how long: the planners choose a length, and no end is none.
    assert breaks(file, with_length(plan, "visit", None)) == [Constraint.DURATION]


def test_a_range_with_one_end_limits_the_length_on_that_side_only() -> None:
    at_least = a_day(chosen("PT1H"), starts_at("visit", 10), ENTRY)
    plan = checked(at_least).itinerary
    assert breaks(at_least, with_length(plan, "visit", 3599)) == [Constraint.DURATION]
    assert breaks(at_least, with_length(plan, "visit", 100 * 3600)) == []
    at_most = a_day(chosen(longest="PT3H"), starts_at("visit", 10), ENTRY)
    plan = checked(at_most).itinerary
    assert breaks(at_most, plan) == []
    assert breaks(at_most, with_length(plan, "visit", 10800)) == []
    assert breaks(at_most, with_length(plan, "visit", 10801)) == [Constraint.DURATION]


def test_the_published_lunch_can_take_half_an_hour() -> None:
    """Lunch takes an hour at most, and the plan shown gives it no time. A plan that gives
    it half an hour or the whole hour works too."""
    file = read(EXAMPLES / "opening-hours" / "lunch-takes-an-hour-at-most.json")
    plan = checked(file).itinerary
    for length in (0, 1800, 3600):
        assert breaks(file, with_length(plan, "lunch", length)) == []
    assert breaks(file, with_length(plan, "lunch", 3601)) == [Constraint.DURATION]


def test_no_world_changes_a_length_that_the_itinerary_chooses() -> None:
    """The visit takes two hours in this plan, and lunch between one and two as the world
    decides. With everything at its longest, lunch runs to 2:00 pm and the visit is as it
    was."""
    lunch = [starts_at("lunch", 12), lasts_between("lunch", "PT1H", "PT2H")]
    file = a_day(
        chosen("PT1H", "PT3H"), starts_at("visit", 10), ENTRY, *lunch, decisions=WITH_LUNCH
    )
    plan = with_length(checked(file).itinerary, "visit", 7200)
    for world, lunch_ends in ((worst_case(file), 13), (longest_case(file), 14)):
        there = in_world(world, plan)
        assert [(step.option, step.end) for step in there] == [
            ("visit", hour(12)),
            ("lunch", hour(lunch_ends)),
        ]
        assert broken(file, world, there) == []


def test_a_step_with_no_end_has_none_in_any_world() -> None:
    """The planners choose a length, so a step that states no end breaks the third
    CONSTRAINT. No world gives it one."""
    file = a_day(chosen("PT1H", "PT3H"), starts_at("visit", 10), ENTRY)
    no_end = with_length(checked(file).itinerary, "visit", None)
    for world in (worst_case(file), longest_case(file)):
        assert in_world(world, no_end) == no_end
        found = broken(file, world, in_world(world, no_end))
        assert [each.constraint for each in found] == [Constraint.DURATION]


def test_a_chosen_length_that_ends_at_the_first_second_of_1970_is_kept() -> None:
    """The visit starts at 4:00 pm in Chicago on the last day of 1969. Two hours later it
    is midnight in UTC, which is second zero."""
    eve = {
        "id": "visit-time",
        "option": "visit",
        "starts_at": "1969-12-31T16:00:00-06:00[America/Chicago]",
        "at": FOUND,
    }
    file = a_day(chosen("PT1H", "PT3H"), eve, ENTRY)
    plan = with_length(checked(file).itinerary, "visit", 7200)
    assert [step.end for step in plan] == [0]
    for world in (worst_case(file), longest_case(file)):
        assert in_world(world, plan) == plan
        assert broken(file, world, plan) == []


def test_a_longer_length_counts_for_what_comes_after() -> None:
    """The visit starts at 10:00 am and lunch at noon. A visit of two hours is over as
    lunch starts. With one second more, Sam is still in the visit then."""
    file = a_day(
        chosen("PT1H", "PT3H"), starts_at("visit", 10), ENTRY, *LUNCH, decisions=WITH_LUNCH
    )
    plan = checked(file).itinerary
    assert breaks(file, with_length(plan, "visit", 7200)) == []
    late = breaks(file, with_length(plan, "visit", 7201))
    assert late and Constraint.DURATION not in late


def test_what_an_option_carries_arrives_when_the_itinerary_has_it_end() -> None:
    """A van carries the bag from A to B and takes between half an hour and two hours, as
    the planners choose. A pickup at B hands the bag to Jo at 10:00 am. A van that leaves
    at 9:00 am and takes an hour brings the bag in time. One second more is too late."""
    options = [moves("van", "a", "b"), stays("pickup", "b")]
    facts = [starts_at("van", 9), lasts_as_chosen("van", "PT30M", "PT2H"), cutoff("van", "PT0S")]
    facts += [starts_at("pickup", 10), lasts("pickup", "PT30M"), cutoff("pickup", "PT0S")]
    facts += [lies_at("bag", "a"), carries("van", "bag"), hands_over("pickup", "bag")]
    facts += [every_use("bag"), every_transfer("bag")]
    file = trip(["jo"], ["a", "b"], options, facts, [lock("pickup", "jo")], objects=["bag"])
    world = worst_case(file)
    van = Step("van", "a", "b", (), seconds(9), seconds(9, 30), carried=("bag",))
    pickup = Step("pickup", "b", "b", ("jo",), seconds(10), seconds(10, 30))
    handed = replace(pickup, handed=(("bag", "jo"),))
    for length, in_time in ((1800, True), (3600, True), (3601, False), (7200, False)):
        found = broken_as_listed(file, world, (replace(van, end=van.start + length), handed))
        assert [(each.constraint, each.option) for each in found] == (
            [] if in_time else [(Constraint.AT_HAND, "pickup")]
        )


def stated_exactly(file: File, lengths: Mapping[str, int]) -> File:
    """The FILE with the lengths of these OPTIONs stated as exact values."""
    return replace(
        file,
        facts=tuple(
            replace(
                fact,
                shortest=lengths[fact.option],
                longest=lengths[fact.option],
                controllable=False,
            )
            if isinstance(fact, Duration) and fact.controllable and fact.option in lengths
            else fact
            for fact in file.facts
        ),
    )


def checks_as_the_exact_lengths_do(rng: Random, file: File) -> tuple[bool, bool] | None:
    """Gives the plan of a FILE other lengths, and checks it against the FILE that states them.

    Each OPTION of the plan whose length the planners choose takes up to half an hour more
    than its shortest value. That can leave the range, or run into what comes after. Both
    FILEs break the same CONSTRAINTs, in the worst case and with every CONTINGENT duration at
    its longest. A length above the range breaks the third CONSTRAINT as well, and only in
    the FILE with the range. The result says whether any length left its range and whether
    the plan broke anything. None: the FILE has no plan, or no such OPTION in it.
    """
    found = answers.check(file)
    ranges = {
        fact.option: fact for fact in file.facts if isinstance(fact, Duration) and fact.controllable
    }
    lengths = {
        step.option: ranges[step.option].shortest + QUARTER * rng.randrange(3)
        for step in found.itinerary
        if step.option in ranges
    }
    if found.answer is not Answer.FEASIBLE or not lengths:
        return None
    plan = tuple(
        replace(step, end=step.start + lengths[step.option]) if step.option in lengths else step
        for step in found.itinerary
    )
    over = {
        option
        for option, length in lengths.items()
        if (longest := ranges[option].longest) is not None and length > longest
    }
    exact = stated_exactly(file, lengths)
    broke = False
    worlds: tuple[Callable[[File], World], ...] = (worst_case, longest_case)
    for world_of in worlds:
        mine = broken(file, world_of(file), in_world(world_of(file), plan))
        theirs = broken(exact, world_of(exact), in_world(world_of(exact), plan))
        too_long = [each for each in mine if each.constraint is Constraint.DURATION]
        assert {each.option for each in too_long} == over
        assert [each for each in mine if each not in too_long] == theirs
        broke = broke or bool(theirs)
    return bool(over), broke


def test_the_check_of_a_chosen_length_is_the_check_of_that_length_stated_exactly() -> None:
    rng = Random(20261132)
    seen: list[tuple[bool, bool]] = []
    for number in range(400):
        if number % 4:
            plain = random_trip(rng, 0, contingent=0.3, with_ways=0.6, with_times=0.5)
        else:
            plain = a_trip_with_objects(rng, leave_out=0)
        found = checks_as_the_exact_lengths_do(rng, with_chosen_lengths(rng, plain))
        if found is not None:
            seen.append(found)
    # Of 175 plans, 93 stay in their ranges and break nothing, 31 stay in them and run into
    # something, 28 leave a range and break nothing else, and 23 do both.
    assert len(seen) > 150
    for kind in ((False, False), (False, True), (True, False), (True, True)):
        assert seen.count(kind) > 15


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
        (chosen("PT0S", "PT0S"), "visit takes no time, as the planners choose"),
        (chosen(longest="PT0S"), "visit takes no time, as the planners choose"),
        (chosen("PT1H", "PT1H"), "visit takes between 1 h and 1 h, as the planners choose"),
    ):
        assert record(a_day(stated, *WHENEVER, decisions=START)) == words
    # The other kinds are worded as they were.
    assert record(a_day(lasts("visit", "PT1H"), *WHENEVER, decisions=START)) == "visit takes 1 h"
    ranged = lasts_between("visit", "PT1H", "PT2H")
    assert record(a_day(ranged, *WHENEVER, decisions=START)) == "visit takes between 1 h and 2 h"


def said_of_the_plan(file: File) -> tuple[list[str], object]:
    """The part of the report about lengths that the planners choose, and the JSON's list.
    The part about the starts that they choose comes before it, and is left out."""
    found = checked(file)
    lines = report.as_text(file, found).splitlines()
    heads = [n for n, line in enumerate(lines) if line.startswith("The planners choose th")]
    said: list[str] = []
    for head in heads:
        said.append(lines[head])
        for line in lines[head + 1 :]:
            if not line.startswith("  "):
                break
            said.append(line)
    return said, report.as_json(file, found).get("controllable")


def test_the_report_says_which_length_the_plan_shows() -> None:
    file = a_day(chosen("PT1H", "PT3H"), *WHENEVER, decisions=START)
    assert said_of_the_plan(file) == (
        [
            "The planners choose this length. The plan shows the shortest that the FILE allows:",
            "  1 h for visit",
        ],
        ["visit"],
    )


def test_the_report_lists_each_option_whose_length_the_planners_choose() -> None:
    """Lunch comes first in the plan, and the visit first in the FILE. The visit has no
    shortest length, so the plan gives it no time."""
    lunch = [starts_at("lunch", 12), lasts_as_chosen("lunch", "PT1H", "PT2H")]
    after_two = (within("visit", window(at(14))), ENTRY)
    file = a_day(
        chosen(longest="PT3H"), *after_two, *lunch, cutoff("lunch", "PT0S"), decisions=WITH_LUNCH
    )
    assert said_of_the_plan(file) == (
        [
            "The planners choose these lengths. The plan shows the shortest that the FILE"
            " allows for each:",
            "  no time for visit",
            "  1 h for lunch",
        ],
        ["visit", "lunch"],
    )
    assert [option for option, _, _ in times(file)] == ["lunch", "visit"]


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

    def ends(*length: Any, reported: bool = True) -> dict[str, tuple[object, object]]:
        file = a_day(*length, starts_at("visit", 10), ENTRY, *LUNCH, decisions=WITH_LUNCH)
        sent = cast("dict[str, Any]", shown(file, checked(file) if reported else None))
        return {step["option"]: (step["end"], step["latest"]) for step in sent["steps"]}

    def on_the_day(hours: int) -> dict[str, object]:
        return {"at": f"2027-05-15T{hours}:00:00", "offset": None}

    lunch = (on_the_day(13), None)
    for stated in (chosen("PT1H", "PT3H"), chosen("PT1H")):
        assert ends(stated) == {"visit": (on_the_day(11), None), "lunch": lunch}
    for reported in (True, False):
        left_to_the_world = ends(lasts_between("visit", "PT1H", "PT3H"), reported=reported)
        assert left_to_the_world == {"visit": (on_the_day(11), on_the_day(13)), "lunch": lunch}


def test_before_a_report_a_step_is_drawn_from_the_range_that_the_file_states() -> None:
    """The page draws the OPTIONs that a LOCK names before any report, at the times the FILE
    states. The visit starts at 10:00 am. It ends after the least time it can take, and the
    step says how late it can end where the FILE states a longest value."""

    def ends(stated: Any) -> tuple[object, object]:
        file = a_day(stated, starts_at("visit", 10), ENTRY)
        sent = cast("dict[str, Any]", shown(file))
        assert holds(sent)
        (step,) = sent["steps"]
        assert step["option"] == "visit"
        return step["end"], step["latest"]

    def on_the_day(hours: int) -> dict[str, object]:
        return {"at": f"2027-05-15T{hours}:00:00", "offset": None}

    assert ends(chosen("PT1H", "PT3H")) == (on_the_day(11), on_the_day(13))
    assert ends(chosen("PT1H")) == (on_the_day(11), None)
    assert ends(chosen(longest="PT3H")) == (on_the_day(10), on_the_day(13))
    assert ends(chosen("PT1H", "PT1H")) == (on_the_day(11), None)
    # A range in which the world decides is drawn the same way.
    assert ends(lasts_between("visit", "PT1H", "PT3H")) == (on_the_day(11), on_the_day(13))
    assert ends(lasts("visit", "PT1H")) == (on_the_day(11), None)


def test_a_step_of_a_plan_has_no_later_end_where_the_planners_choose_its_length() -> None:
    """The plan has chosen the length. So the page refuses a later end on that step, and
    takes one where there is no plan."""
    file = a_day(chosen("PT1H", "PT3H"), starts_at("visit", 10), ENTRY)
    one_o_clock = {"at": "2027-05-15T13:00:00", "offset": None}
    planned = sent_for(file, checked(file))
    assert holds(planned)
    assert planned["steps"][0]["latest"] is None
    planned["steps"][0]["latest"] = one_o_clock
    assert not holds(planned)
    before = cast("dict[str, Any]", shown(file))
    assert before["steps"][0]["latest"] == one_o_clock
    assert holds(before)
