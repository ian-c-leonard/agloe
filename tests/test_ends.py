"""A fixed end: a FACT states when an OPTION ends, and the end gives its start or its duration."""

from collections.abc import Iterator
from dataclasses import replace
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import Duration, End, File, FileError, Start
from agloe.reference import (
    Constraint,
    Itinerary,
    Unknown,
    broken,
    broken_as_listed,
    in_world,
    longest_case,
    worst_case,
)
from tests.stories import (
    any_time,
    at,
    cutoff,
    ends,
    lasts,
    lasts_as_chosen,
    lasts_between,
    starts_at,
    trip_ends,
    trip_starts,
    window,
    within,
)
from tests.test_controllable import RANK, buys
from tests.test_cross_check import QUARTER, random_trip
from tests.test_objects import a_trip_with_objects
from tests.test_view_calendar import sent_for, shown
from tests.test_view_options import all_options
from tests.test_view_trip import holds
from tests.test_windows import LUNCH, START, WITH_LUNCH, a_day, checked, hour, times

ENTRY = cutoff("visit", "PT0S")
NOON = ends("visit", 12)
THE_END = End("visit-end", "visit", hour(12))


# The format.


def test_a_fact_states_the_fixed_end_of_an_option() -> None:
    file = a_day(NOON, ENTRY)
    assert file.end("visit") == THE_END
    assert file.end("lunch") is None


def test_an_option_has_one_fixed_end() -> None:
    with pytest.raises(FileError) as refused:
        a_day(NOON, {**ends("visit", 13), "id": "again"})
    assert "/facts/1: another FACT already states this about visit" in str(refused.value)


def test_a_fixed_end_is_a_real_time() -> None:
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_day({"id": "visit-end", "option": "visit", "ends_at": wrong})
    assert f"/facts/0: {wrong} is not a real date and time" in str(refused.value)


def test_with_a_fixed_end_a_file_states_the_start_or_the_duration_and_not_both() -> None:
    """An OPTION ends at its start plus its duration, so the third follows from two."""
    starts = (starts_at("visit", 10), any_time("visit"), within("visit", window(at(9))))
    lengths = (lasts("visit", "PT2H"), lasts_as_chosen("visit", "PT1H", "PT3H"))
    for start in starts:
        for length in lengths:
            with pytest.raises(FileError) as refused:
                a_day(start, length, NOON)
            assert (
                "/facts/2: visit has a fixed end, so the FILE states its start or its duration"
                " and not both"
            ) in str(refused.value)
        a_day(start, NOON)
    for length in lengths:
        a_day(length, NOON)


def test_a_fixed_end_has_no_contingent_duration() -> None:
    """The world would decide when the OPTION starts, and an ITINERARY states each start."""
    with pytest.raises(FileError) as refused:
        a_day(NOON, lasts_between("visit", "PT1H", "PT2H"))
    assert (
        "/facts/0: visit has a fixed end and a CONTINGENT duration, so nobody could say when"
        " it starts"
    ) in str(refused.value)


def test_a_fixed_end_is_no_earlier_than_a_fixed_start() -> None:
    with pytest.raises(FileError) as refused:
        a_day(starts_at("visit", 12, 1), NOON)
    assert "/facts/1: the fixed end is before the fixed start" in str(refused.value)
    # An OPTION can end as it starts: it takes no time.
    assert times(a_day(starts_at("visit", 12), NOON, ENTRY)) == [("visit", hour(12), hour(12))]


# What the FILE gives.


def test_a_fixed_start_and_a_fixed_end_give_the_duration() -> None:
    file = a_day(starts_at("visit", 10), NOON)
    assert file.duration("visit") is None
    assert file.duration_given("visit") == Duration("visit-end", "visit", 7200, 7200, False)
    assert file.start_given("visit") == file.start("visit")


def test_a_fixed_end_and_an_exact_duration_give_the_start() -> None:
    file = a_day(lasts("visit", "PT90M"), NOON)
    assert file.start("visit") is None
    assert file.start_given("visit") == Start("visit-end", "visit", hour(10, 30))
    assert file.duration_given("visit") == file.duration("visit")


def test_a_fixed_end_and_a_start_that_the_planners_choose_leave_them_the_duration() -> None:
    theirs = Duration("visit-end", "visit", 0, None, contingent=False, controllable=True)
    for start in (any_time("visit"), within("visit", window(at(9)))):
        file = a_day(start, NOON)
        assert file.duration_given("visit") == theirs
        assert file.start_given("visit") == file.start("visit")


def test_a_fixed_end_gives_nothing_more_where_nothing_follows() -> None:
    # With a range that the planners choose, the start is theirs to choose too.
    chosen = a_day(lasts_as_chosen("visit", "PT1H", "PT3H"), NOON)
    assert chosen.start_given("visit") is None
    assert chosen.duration_given("visit") == chosen.duration("visit")
    alone = a_day(NOON)
    assert (alone.start_given("visit"), alone.duration_given("visit")) == (None, None)
    # With no fixed end, the FILE gives what its FACTs state.
    plain = a_day(starts_at("visit", 10), lasts("visit", "PT1H"))
    assert plain.start_given("visit") == plain.start("visit")
    assert plain.duration_given("visit") == plain.duration("visit")
    assert a_day().start_given("visit") is None
    assert a_day().duration_given("visit") is None


# What it means.


def test_with_a_fixed_start_the_option_takes_the_time_to_its_end() -> None:
    assert times(a_day(starts_at("visit", 10), NOON, ENTRY)) == [("visit", hour(10), hour(12))]


def test_with_an_exact_duration_the_option_starts_that_long_before_its_end() -> None:
    assert times(a_day(lasts("visit", "PT90M"), NOON, ENTRY)) == [("visit", hour(10, 30), hour(12))]


def test_with_a_range_the_plan_takes_the_shortest_and_so_the_latest_start() -> None:
    file = a_day(lasts_as_chosen("visit", "PT1H", "PT3H"), NOON, ENTRY)
    assert times(file) == [("visit", hour(11), hour(12))]
    # With no shortest value the OPTION takes no time, at its end.
    file = a_day(lasts_as_chosen("visit", longest="PT3H"), NOON, ENTRY)
    assert times(file) == [("visit", hour(12), hour(12))]


def test_with_a_start_at_any_time_the_plan_starts_the_option_at_its_end() -> None:
    assert times(a_day(any_time("visit"), NOON, ENTRY)) == [("visit", hour(12), hour(12))]


def test_with_a_window_the_plan_starts_the_option_as_late_as_the_window_lets_it() -> None:
    for stated, start in (
        (window(at(9), at(10, 30)), hour(10, 30)),
        (window(at(9)), hour(12)),
        (window(latest=at(13)), hour(12)),
        (window(at(12), at(13)), hour(12)),
        (window(at(9), at(10, 30), at(12)), hour(10, 30)),
    ):
        file = a_day(within("visit", stated), NOON, ENTRY)
        assert times(file) == [("visit", start, hour(12))]


def test_a_window_that_cannot_hold_the_fixed_end_leaves_no_plan() -> None:
    for stated in (window(at(9), ends_by=at(11, 59)), window(at(12, 1)), window(at(13), at(14))):
        found = checked(a_day(within("visit", stated), NOON, ENTRY))
        assert found.answer is Answer.INFEASIBLE
        assert set(found.conflict) == {"visit-time", "visit-end", "lock-visit"}


def test_of_several_windows_the_plan_takes_the_one_with_the_latest_start() -> None:
    early, late = window(at(9), at(9, 30)), window(at(10), at(10, 30))
    too_late = window(at(12, 30), at(13))
    for stated in ((early, late), (late, early), (early, too_late, late)):
        file = a_day(within("visit", *stated), NOON, ENTRY)
        assert times(file) == [("visit", hour(10, 30), hour(12))]


def test_a_later_start_is_never_harder_so_the_latest_is_enough() -> None:
    """Lunch is LOCKed too, from 10:00 am to 11:00 am. The visit ends at noon and takes an
    hour or more: it fits after lunch. Where it takes an hour and a quarter or more, no
    start works: an earlier one runs into lunch."""
    lunch = [starts_at("lunch", 10), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S")]
    fits = a_day(lasts_as_chosen("visit", "PT1H"), NOON, ENTRY, *lunch, decisions=WITH_LUNCH)
    assert times(fits) == [("lunch", hour(10), hour(11)), ("visit", hour(11), hour(12))]
    too_long = a_day(lasts_as_chosen("visit", "PT75M"), NOON, ENTRY, *lunch, decisions=WITH_LUNCH)
    assert checked(too_long).answer is Answer.INFEASIBLE


def test_a_fixed_end_alone_leaves_the_start_and_the_duration_unknown() -> None:
    """The TRIP runs from 8:00 am to 2:00 pm. Either FACT gives the other, so one is
    enough. Where the start turns out well, the visit still ends at noon: with no limit to
    how long it takes, it would not be over when the TRIP ends."""
    file = a_day(NOON, ENTRY, decisions=(trip_starts(8), trip_ends(14)))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("start", "visit")],
        [Unknown("duration", "visit")],
    ]
    said = report.as_text(file, found)
    assert "  1. visit can start at any time." in said
    assert "  2. visit takes 4 h or less." in said


def test_a_search_sees_one_start_for_an_option_with_a_fixed_end() -> None:
    """Whatever the planners can choose, a search plans with the latest start. It has a
    fixed start and an exact duration to work with, and no window."""
    for facts, start in (
        ((lasts_as_chosen("visit", "PT1H", "PT3H"),), hour(11)),
        ((any_time("visit"),), hour(12)),
        ((within("visit", window(at(9), at(10, 30)), window(at(8), at(9))),), hour(10, 30)),
    ):
        terms = worst_case(a_day(*facts, NOON, ENTRY)).terms["visit"]
        assert (terms.fixed_start, terms.free_start, terms.windows) == (start, False, ())
        assert (terms.shortest, terms.longest) == (hour(12) - start, hour(12) - start)
        assert terms.fixed_end == hour(12)
    # With the end alone, the start that turns out well is one that the planners choose.
    alone = a_day(NOON, ENTRY)
    well = reference.with_these_at_best(alone, [Unknown("start", "visit")]).terms["visit"]
    assert (well.fixed_start, well.fixed_end, well.chosen) == (hour(12), hour(12), (0, None))
    assert worst_case(alone).terms["visit"].fixed_start is None
    # Two fixed FACTs leave nothing to choose, and the check needs no end of its own.
    for facts in ((starts_at("visit", 10),), (lasts("visit", "PT2H"),)):
        terms = worst_case(a_day(*facts, NOON, ENTRY)).terms["visit"]
        assert (terms.fixed_start, terms.shortest, terms.longest) == (hour(10), 7200, 7200)
        assert (terms.fixed_end, terms.chosen) == (None, None)


def test_the_start_and_the_duration_are_unknown_only_where_nothing_gives_them() -> None:
    def unknown(*facts: Any) -> set[str]:
        return {
            each.what
            for each in reference.unknowns(a_day(*facts, ENTRY))
            if each.option == "visit" and each.what in ("start", "duration")
        }

    assert unknown(NOON) == {"start", "duration"}
    assert unknown() == {"start", "duration"}
    assert unknown(starts_at("visit", 10)) == {"duration"}
    assert unknown(lasts("visit", "PT1H")) == {"start"}
    for stated in (
        starts_at("visit", 10),
        any_time("visit"),
        within("visit", window(at(9))),
        lasts("visit", "PT1H"),
        lasts_as_chosen("visit", "PT1H"),
    ):
        assert unknown(stated, NOON) == set()


def test_the_plan_relies_on_the_fixed_end() -> None:
    found = checked(a_day(starts_at("visit", 10), NOON, ENTRY))
    assert {"visit-time", "visit-end"} <= set(found.relies_on)


def test_no_world_makes_an_option_with_a_fixed_end_run_late() -> None:
    """Lunch can take up to two hours, and the visit ends at 3:00 pm after an hour."""
    lunch = [starts_at("lunch", 12), lasts_between("lunch", "PT1H", "PT2H")]
    late = ends("visit", 15)
    file = a_day(lasts("visit", "PT1H"), late, ENTRY, *lunch, decisions=WITH_LUNCH)
    found = checked(file)
    assert (found.answer, found.robust) == (Answer.FEASIBLE, True)
    assert times(file) == [("lunch", hour(12), hour(14)), ("visit", hour(14), hour(15))]


# The check of an ITINERARY.


def moved(itinerary: Itinerary, start: int, end: int | None) -> Itinerary:
    """The same ITINERARY, where the visit starts and ends at these times."""
    return tuple(
        replace(step, start=start, end=end) if step.option == "visit" else step
        for step in itinerary
    )


def breaks(file: File, itinerary: Itinerary) -> list[Constraint]:
    """The CONSTRAINTs that an ITINERARY breaks in the worst case, however it is asked."""
    found = broken(file, worst_case(file), itinerary)
    assert broken_as_listed(file, worst_case(file), itinerary) == found
    return [each.constraint for each in found]


def test_an_itinerary_can_start_an_option_with_a_fixed_end_earlier_in_its_range() -> None:
    file = a_day(lasts_as_chosen("visit", "PT1H", "PT3H"), NOON, ENTRY)
    plan = checked(file).itinerary
    for start, wrong in (
        (hour(11), []),
        (hour(10), []),
        (hour(9), []),
        (hour(9) - 1, [Constraint.DURATION]),
        (hour(11) + 1, [Constraint.DURATION]),
    ):
        assert breaks(file, moved(plan, start, hour(12))) == wrong
    # The OPTION ends at its fixed end, whatever its length.
    assert breaks(file, moved(plan, hour(10), hour(11))) == [Constraint.START]
    assert breaks(file, moved(plan, hour(11), hour(12) + 1)) == [Constraint.START]
    assert breaks(file, moved(plan, hour(10), None)) == [Constraint.START, Constraint.DURATION]


def test_an_itinerary_can_start_at_any_time_before_a_fixed_end() -> None:
    file = a_day(any_time("visit"), NOON, ENTRY)
    plan = checked(file).itinerary
    for start in (hour(12), hour(9), hour(1)):
        assert breaks(file, moved(plan, start, hour(12))) == []
    assert breaks(file, moved(plan, hour(9), hour(11))) == [Constraint.START]
    # No step ends before it starts: that is no ITINERARY at all.
    with pytest.raises(ValueError, match="a step ends before it starts"):
        breaks(file, moved(plan, hour(12) + 1, hour(12)))


def test_an_itinerary_keeps_to_the_windows_of_an_option_with_a_fixed_end() -> None:
    file = a_day(within("visit", window(at(9), at(10, 30)), window(at(11), at(11))), NOON, ENTRY)
    plan = checked(file).itinerary
    assert [step.start for step in plan] == [hour(11)]
    for start, wrong in (
        (hour(11), []),
        (hour(10, 30), []),
        (hour(9), []),
        (hour(9) - 1, [Constraint.START]),
        (hour(10, 45), [Constraint.START]),
        (hour(11, 30), [Constraint.START]),
    ):
        assert breaks(file, moved(plan, start, hour(12))) == wrong
    assert breaks(file, moved(plan, hour(10), hour(11))) == [Constraint.START]


def test_a_window_with_a_latest_end_before_the_fixed_end_holds_no_itinerary() -> None:
    file = a_day(within("visit", window(at(9), ends_by=at(11)), window(at(10))), NOON, ENTRY)
    plan = checked(file).itinerary
    assert [step.start for step in plan] == [hour(12)]
    assert breaks(file, moved(plan, hour(10), hour(12))) == []
    # Only the first window lets it start at 9:30 am, and that one is over at 11:00 am.
    assert breaks(file, moved(plan, hour(9, 30), hour(12))) == [Constraint.START]


def test_an_itinerary_has_the_only_times_that_two_fixed_facts_leave() -> None:
    for facts in ((starts_at("visit", 10), NOON), (lasts("visit", "PT2H"), NOON)):
        file = a_day(*facts, ENTRY)
        plan = checked(file).itinerary
        assert breaks(file, plan) == []
        assert breaks(file, moved(plan, hour(9), hour(12))) != []
        assert breaks(file, moved(plan, hour(10), hour(11))) != []
        assert breaks(file, moved(plan, hour(11), hour(13))) != []


def test_no_world_changes_the_times_of_an_option_with_a_fixed_end() -> None:
    file = a_day(lasts_as_chosen("visit", "PT1H", "PT3H"), NOON, ENTRY)
    earlier = moved(checked(file).itinerary, hour(10), hour(12))
    for world in (worst_case(file), longest_case(file)):
        assert in_world(world, earlier) == earlier
        assert broken(file, world, earlier) == []


# Against the same FILE with a fixed start and an exact duration.


def with_fixed_ends(rng: Random, file: File, how_often: float = 0.7) -> File:
    """The same FILE, where a fixed end states what a start or a duration stated.

    An OPTION with a fixed start and an exact duration ends at one time. A fixed end at
    that time takes the place of the FACT about its duration, or of the FACT about its
    start, and has the id of the FACT it replaces. So a report names the same records.
    """
    facts: list[Any] = list(file.facts)
    for option in file.options:
        start, length = file.start(option.id), file.duration(option.id)
        if start is None or start.at is None or length is None or rng.random() >= how_often:
            continue
        if length.contingent or length.controllable:
            continue
        gone = rng.choice([start, length])
        facts[facts.index(gone)] = End(gone.id, option.id, start.at + length.shortest)
    return replace(file, facts=tuple(facts))


def test_a_fixed_end_in_place_of_a_start_or_a_duration_changes_no_plan() -> None:
    rng = Random(20261134)
    answered: set[Answer] = set()
    with_an_end = 0
    for number in range(300):
        if number % 4:
            plain = random_trip(
                rng, 0.1, contingent=0.3, with_ways=0.6, with_times=0.5, with_windows=0.4
            )
        else:
            plain = a_trip_with_objects(rng, leave_out=0.1)
        file = with_fixed_ends(rng, plain)
        found = answers.check(file)
        assert compiler.check(file) == found
        before = answers.check(plain)
        # A conflict names the records that rule out every plan, and a record taken away
        # leaves something else unknown here. So only the answer is the same there.
        if found.answer is Answer.INFEASIBLE:
            assert before.answer is Answer.INFEASIBLE
        else:
            assert found == before
        answered.add(found.answer)
        with_an_end += any(isinstance(fact, End) for fact in file.facts)
    assert answered == set(Answer)
    assert with_an_end > 150


# Against the same FILE with each start that the planners could choose.


def with_chosen_starts(rng: Random, file: File, how_often: float = 0.7) -> File:
    """The same FILE, where some OPTIONs have a fixed end and a start that the planners choose.

    An OPTION with a fixed start and an exact duration keeps its end as a fixed end. In
    place of the two FACTs it gets a range of durations that the planners choose, a start at
    any time, or a start in one or two windows on the grid.
    """
    facts: list[Any] = list(file.facts)
    for option in file.options:
        start, length = file.start(option.id), file.duration(option.id)
        if start is None or start.at is None or length is None or rng.random() >= how_often:
            continue
        if length.contingent or length.controllable:
            continue
        end = start.at + length.shortest
        kind = rng.choice(["range", "range", "any time", "windows"])
        if kind == "range":
            shortest = rng.choice([0, length.shortest])
            longest = rng.choice([None, shortest, shortest + QUARTER, shortest + 2 * QUARTER])
            facts[facts.index(length)] = Duration(
                length.id, option.id, shortest, longest, contingent=False, controllable=True
            )
            facts[facts.index(start)] = End(start.id, option.id, end)
            continue
        facts[facts.index(length)] = End(length.id, option.id, end)
        windows = ()
        if kind == "windows":
            windows = tuple(
                reference.Window(
                    rng.choice([None, end - QUARTER * rng.randrange(4)]),
                    rng.choice([None, end - QUARTER * rng.randrange(3)]),
                    rng.choice([None, None, end, end - QUARTER]),
                )
                for _ in range(rng.choice([1, 1, 2]))
            )
            windows = tuple(
                each
                for each in windows
                if each.earliest is None or each.latest is None or each.earliest <= each.latest
            ) or (reference.Window(None, end, None),)
        facts[facts.index(start)] = Start(start.id, option.id, None, windows)
    return replace(file, facts=tuple(facts))


def the_planners_choose(file: File, option: str) -> bool:
    """Whether this OPTION has a fixed end and a start that the planners choose."""
    start, length = file.start(option), file.duration(option)
    theirs = (start is not None and start.at is None) or (
        length is not None and length.controllable
    )
    return file.end(option) is not None and theirs


def at_every_start(file: File) -> Iterator[File]:
    """The FILE with a fixed start in place of each start that the planners choose.

    Each OPTION with a fixed end and a start that they choose gets every start on the grid
    from an hour before its end to its end, in every combination. The latest come first.
    """
    theirs = [option.id for option in file.options if the_planners_choose(file, option.id)]

    def each(left: list[str], so_far: dict[str, int]) -> Iterator[dict[str, int]]:
        if not left:
            yield so_far
            return
        end = cast("End", file.end(left[0]))
        for back in range(5):
            yield from each(left[1:], {**so_far, left[0]: end.at - QUARTER * back})

    for starts in each(theirs, {}):
        facts: list[Any] = []
        for fact in file.facts:
            if isinstance(fact, (Start, Duration)) and fact.option in starts:
                facts.append(Start(fact.id, fact.option, starts[fact.option]))
            else:
                facts.append(fact)
        yield replace(file, facts=tuple(facts))


def allowed(file: File, exact: File) -> bool:
    """Whether the fixed starts of ``exact`` are ones that the planners can choose in ``file``."""
    for option in file.options:
        end, chosen = file.end(option.id), exact.start(option.id)
        start, length = file.start(option.id), file.duration(option.id)
        if end is None or chosen is None or chosen.at is None:
            continue
        took = end.at - chosen.at
        ranged = length is not None and length.controllable
        if ranged and length is not None and took < length.shortest:
            return False
        if ranged and length is not None and length.longest is not None and took > length.longest:
            return False
        held = (
            start is None
            or not start.windows
            or any(
                reference.starts_inside(each, chosen.at) and reference.over_by(each, end.at) == 0
                for each in start.windows
            )
        )
        if not held:
            return False
    return True


def no_earlier_start_helps(file: File, some: Random | None = None) -> tuple[Answer, int, int]:
    """Checks one FILE against itself with every start fixed, and says what it found: the
    answer, how many choices of starts it checked, and how many of them answer worse.

    A choice that the FILE allows never answers better, never has a ROBUST plan where the
    FILE has none, and never saves a place of an OFFER. With ``some``, at most six of
    the choices are checked, which it picks.
    """
    found = answers.check(file)
    assert compiler.check(file) == found
    compared = worse = 0
    choices = [exact for exact in at_every_start(file) if allowed(file, exact)]
    if some is not None and len(choices) > 6:
        choices = some.sample(choices, 6)
    for exact in choices:
        at_that = answers.check(exact)
        assert RANK[at_that.answer] <= RANK[found.answer]
        if at_that.answer is Answer.FEASIBLE:
            if at_that.robust:
                assert found.robust
            if not buys(exact, at_that):
                assert not buys(file, found) or (found.robust and not at_that.robust)
        compared += 1
        worse += at_that.answer is not found.answer or at_that.robust != found.robust
    return found.answer, compared, worse


def test_no_earlier_start_makes_a_trip_work() -> None:
    rng = Random(20261135)
    answered: set[Answer] = set()
    compared = worse = 0
    for number in range(260):
        plain = random_trip(
            rng,
            0.1,
            contingent=0.3,
            with_ways=0.6,
            with_times=0.5,
            with_rights=0.6 if number % 3 == 0 else 0,
        )
        answer, others, harder = no_earlier_start_helps(with_chosen_starts(rng, plain))
        answered.add(answer)
        compared, worse = compared + others, worse + harder
    assert answered == set(Answer)
    # The starts matter in these trips: 62 of the 606 choices of starts answer worse.
    assert compared > 500
    assert worse > 40


def test_no_earlier_start_makes_a_trip_with_objects_work() -> None:
    rng = Random(20261136)
    some = Random(7)
    answered: set[Answer] = set()
    compared = worse = 0
    for _ in range(50):
        file = with_chosen_starts(rng, a_trip_with_objects(rng, leave_out=0.1))
        answer, others, harder = no_earlier_start_helps(file, some)
        answered.add(answer)
        compared, worse = compared + others, worse + harder
    assert answered == set(Answer)
    # Here 10 of the 163 choices of starts answer worse.
    assert compared > 130
    assert worse > 5


# The words.


def record(file: File, id: str = "visit-end") -> str:
    found = checked(file)
    clock = report.clock_for(file, found)
    return report._record(file, clock, id)  # pyright: ignore[reportPrivateUsage]


def test_a_fixed_end_in_words() -> None:
    file = a_day(starts_at("visit", 10), NOON, ENTRY)
    assert record(file) == "visit ends at 12:00 pm on Saturday 15 May 2027"


WINTER = {
    "id": "visit-end",
    "option": "visit",
    "ends_at": "2027-11-15T09:00:00-06:00[America/Chicago]",
}


def test_the_time_of_a_fixed_end_is_on_the_clock_of_the_report() -> None:
    """The visit starts in May and ends in November, when the clocks have gone back."""
    file = a_day(starts_at("visit", 10), WINTER, ENTRY)
    assert record(file) == "visit ends at 9:00 am (UTC-6) on Monday 15 November 2027"
    assert record(file, "visit-time") == "visit starts at 10:00 am (UTC-5) on Saturday 15 May 2027"


def test_a_conflict_names_a_fixed_end_on_the_clock_of_the_report() -> None:
    """The window is in May and the fixed end in November. No plan has a time, so the
    records of the conflict are all that tell the report which offsets to name."""
    file = a_day(within("visit", window(at(9), ends_by=at(11))), WINTER, ENTRY)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    said = report.as_text(file, found)
    assert "  visit-end: visit ends at 9:00 am (UTC-6) on Monday 15 November 2027" in said
    assert "no earlier than 9:00 am (UTC-5) on Saturday 15 May 2027" in said


def test_the_report_lists_a_length_that_follows_a_start_that_the_planners_choose() -> None:
    file = a_day(within("visit", window(at(9), at(10, 30))), NOON, ENTRY)
    found = checked(file)
    said = report.as_text(file, found).splitlines()
    head = "The planners choose this length. The plan shows the shortest that the FILE allows:"
    assert said[said.index(head) + 1] == "  1 h 30 min for visit"
    assert report.as_json(file, found)["controllable"] == ["visit"]
    # Two fixed FACTs leave nothing to choose.
    fixed = a_day(starts_at("visit", 10), NOON, ENTRY)
    assert head not in report.as_text(fixed, checked(fixed))
    assert "controllable" not in report.as_json(fixed, checked(fixed))


# The page.


def card(file: File) -> dict[str, Any]:
    """What the page is sent of the visit, and what its card says of when it happens."""
    sent = sent_for(file, checked(file))
    assert holds(sent)
    visit = next(option for option in sent["options"] if option["id"] == "visit")
    (said,) = all_options([sent])
    words = next(option for option in said["options"] if option["id"] == "visit")
    return {**visit, "when": words["when"], "takes": words["takes"]}


def on_the_day(hours: int, minutes: int = 0) -> dict[str, object]:
    return {"at": f"2027-05-15T{hours:02d}:{minutes:02d}:00", "offset": None}


DAY = "on Saturday 15 May 2027"


def test_the_page_is_sent_the_fixed_end_and_what_follows_from_it() -> None:
    exact = {"contingent": False, "controllable": False}
    both = card(a_day(starts_at("visit", 10), NOON, ENTRY))
    assert (both["start"], both["end"]) == (on_the_day(10), on_the_day(12))
    assert both["length"] == {"shortest": 7200, "longest": 7200, **exact}
    assert both["when"] == f"Starts at 10:00 am {DAY}. Ends at 12:00 pm {DAY}."
    assert both["takes"] == "Takes 2 h."
    assert "visit-end" in both["records"]
    back = card(a_day(lasts("visit", "PT90M"), NOON, ENTRY))
    assert (back["start"], back["end"]) == (on_the_day(10, 30), on_the_day(12))
    assert back["when"] == f"Starts at 10:30 am {DAY}. Ends at 12:00 pm {DAY}."
    assert back["takes"] == "Takes 1 h 30 min."


def test_the_page_is_sent_the_offset_of_a_fixed_end_where_the_clocks_change() -> None:
    both = card(a_day(starts_at("visit", 10), WINTER, ENTRY))
    assert both["start"] == {"at": "2027-05-15T10:00:00", "offset": "UTC-5"}
    assert both["end"] == {"at": "2027-11-15T09:00:00", "offset": "UTC-6"}
    assert both["when"] == (
        "Starts at 10:00 am (UTC-5) on Saturday 15 May 2027."
        " Ends at 9:00 am (UTC-6) on Monday 15 November 2027."
    )


def test_the_page_is_sent_the_offset_of_a_fixed_end_of_an_option_that_is_no_step() -> None:
    """Nobody has to go to lunch, so it is no step. Its fixed end is the only time in
    November that the page is sent."""
    lunch = {**WINTER, "id": "lunch-end", "option": "lunch"}
    file = a_day(starts_at("visit", 10), lasts("visit", "PT1H"), ENTRY, lunch)
    sent = sent_for(file, checked(file))
    visit, eaten = sent["options"]
    assert [step["option"] for step in sent["steps"]] == ["visit"]
    assert eaten["end"] == {"at": "2027-11-15T09:00:00", "offset": "UTC-6"}
    assert visit["start"] == {"at": "2027-05-15T10:00:00", "offset": "UTC-5"}


def test_the_card_says_who_chooses_the_start_of_an_option_with_a_fixed_end() -> None:
    theirs = {"shortest": 0, "longest": None, "contingent": False, "controllable": True}
    whenever = card(a_day(any_time("visit"), NOON, ENTRY))
    assert (whenever["start"], whenever["any_time"], whenever["length"]) == (None, True, theirs)
    assert whenever["when"] == f"Can start at any time. Ends at 12:00 pm {DAY}."
    assert whenever["takes"] == "Takes as long as the planners choose."
    ranged = card(a_day(lasts_as_chosen("visit", "PT1H", "PT3H"), NOON, ENTRY))
    assert (ranged["start"], ranged["any_time"]) == (None, False)
    assert ranged["when"] == f"Starts when the planners choose. Ends at 12:00 pm {DAY}."
    assert ranged["takes"] == "Takes between 1 h and 3 h, as the planners choose."


def test_the_card_of_a_fixed_end_alone_says_what_the_file_does_not_say() -> None:
    file = a_day(NOON, ENTRY, decisions=START)
    sent = cast("dict[str, Any]", shown(file, checked(file)))
    assert holds(sent)
    visit = next(option for option in sent["options"] if option["id"] == "visit")
    assert (visit["start"], visit["length"], visit["end"]) == (None, None, on_the_day(12))
    (said,) = all_options([sent])
    words = next(option for option in said["options"] if option["id"] == "visit")
    assert words["when"] == f"The FILE does not say when it starts. Ends at 12:00 pm {DAY}."
    assert words["takes"] == "The FILE does not say how long it takes."
    # The end is the only time that the cards show, so they name the time zone for it.
    alone = cast("dict[str, Any]", shown(a_day(NOON, ENTRY)))
    (said,) = all_options([alone])
    assert said["says"].endswith(" Times are on the clocks of America/Chicago.")
    (said,) = all_options([cast("dict[str, Any]", shown(a_day(ENTRY)))])
    assert "Times are on the clocks" not in said["says"]


def test_before_a_report_a_locked_option_is_drawn_at_the_times_that_follow() -> None:
    for facts in ((starts_at("visit", 10), NOON), (lasts("visit", "PT2H"), NOON)):
        sent = cast("dict[str, Any]", shown(a_day(*facts, ENTRY)))
        assert holds(sent)
        (step,) = sent["steps"]
        assert (step["start"], step["end"], step["latest"]) == (
            on_the_day(10),
            on_the_day(12),
            None,
        )
    # Where the planners choose the start, the FILE gives the step no time.
    sent = cast("dict[str, Any]", shown(a_day(any_time("visit"), NOON, ENTRY)))
    assert [(step["start"], step["end"]) for step in sent["steps"]] == [(None, None)]


def test_the_page_refuses_a_fixed_end_that_is_no_time() -> None:
    sent = sent_for(
        a_day(starts_at("visit", 10), NOON, ENTRY),
        checked(a_day(starts_at("visit", 10), NOON, ENTRY)),
    )
    assert holds(sent)
    for wrong in ("12:00 pm", {"at": "12:00 pm", "offset": None}, {"at": "2027-05-15T12:00"}):
        sent["options"][0]["end"] = wrong
        assert not holds(sent)
    sent["options"][0]["end"] = None
    assert holds(sent)
    del sent["options"][0]["end"]
    assert not holds(sent)


def test_a_trip_that_ends_before_a_fixed_end_cannot_work() -> None:
    file = a_day(lasts("visit", "PT1H"), NOON, ENTRY, decisions=(trip_starts(8), trip_ends(11, 30)))
    assert checked(file).answer is Answer.INFEASIBLE
    assert LUNCH
