"""A fixed end: a FACT states when an OPTION ends, and the end gives its start or its duration."""

import json
from dataclasses import replace
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import Duration, End, File, FileError, Start, instant
from agloe.reference import (
    Constraint,
    Itinerary,
    Remaining,
    Unknown,
    best_cases,
    broken,
    broken_as_listed,
    itineraries,
    worst_case,
)
from agloe.view import trip as trip_py
from tests.stories import (
    FOUND,
    any_time,
    at,
    cutoff,
    ends,
    every,
    lasts,
    lasts_as_chosen,
    lasts_between,
    must,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_ends,
    trip_starts,
    window,
    within,
)
from tests.test_cross_check import random_trip
from tests.test_objects import a_trip_with_objects
from tests.test_view_calendar import sent_for, shown
from tests.test_view_options import all_options
from tests.test_view_trip import holds
from tests.test_windows import LUNCH, WITH_LUNCH, a_day, checked, hour, times

ENTRY = cutoff("visit", "PT0S")
NOON = ends("visit", 12)
THE_END = End("visit-end", "visit", hour(12))


# The format.


def test_a_fact_states_the_fixed_end_of_an_option() -> None:
    file = a_day(starts_at("visit", 10), NOON, ENTRY)
    assert file.end("visit") == THE_END
    assert file.end("lunch") is None


def test_a_later_fixed_end_outranks_the_earlier() -> None:
    file = a_day(starts_at("visit", 10), NOON, {**ends("visit", 13), "id": "again"})
    assert [(each.fact.id, each.by) for each in file.outranked] == [(NOON["id"], "again")]
    assert file.end("visit") == End("again", "visit", instant(at(13)))


def test_a_fixed_end_is_a_real_time() -> None:
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_day(
            starts_at("visit", 10),
            {"id": "visit-end", "option": "visit", "ends_at": wrong, "at": FOUND},
        )
    # That is the only problem: a time that is no real time is not compared with another.
    assert refused.value.problems == (f"/facts/1: {wrong} is not a real date and time",)
    with pytest.raises(FileError) as refused:
        a_day({"id": "visit-time", "option": "visit", "starts_at": wrong, "at": FOUND}, NOON)
    assert refused.value.problems == (f"/facts/0: {wrong} is not a real date and time",)


def test_a_mistake_in_another_fact_is_no_problem_of_the_fixed_end() -> None:
    """The reader holds a fixed end against the first FACT about the start of its OPTION
    and the first about its duration, as the FILE states them for an OPTION."""
    # A FACT about a WAY that names the visit says nothing of how long the visit takes.
    of_a_way = {"id": "walk-length", "way": "visit", "duration": "PT5M", "at": FOUND}
    with pytest.raises(FileError) as refused:
        a_day(starts_at("visit", 10), NOON, of_a_way)
    assert len(refused.value.problems) == 1
    assert "fixed end" not in refused.value.problems[0]
    # It does not stand in for the FACT that the end needs either.
    with pytest.raises(FileError) as refused:
        a_day(NOON, of_a_way)
    assert any("/facts/0: visit has a fixed end" in each for each in refused.value.problems)
    # The end is compared with the start that holds: the one found out later.
    again = {"id": "again", "option": "visit", "starts_at": at(13), "at": FOUND}
    with pytest.raises(FileError) as refused:
        a_day(starts_at("visit", 9), again, NOON)
    assert refused.value.problems == ("/facts/2: the fixed end is before the fixed start",)
    a_day(starts_at("visit", 13), {**again, "starts_at": at(9)}, NOON)
    # Whether the start is a fixed one is read off the FACT that holds too.
    a_day(any_time("visit"), {**starts_at("visit", 10), "id": "again"}, NOON)
    with pytest.raises(FileError) as refused:
        a_day({**starts_at("visit", 10), "id": "again"}, any_time("visit"), NOON)
    assert refused.value.problems == (
        "/facts/2: visit has a fixed end, so it has a fixed start and no FACT about its duration,"
        " or an exact duration and no FACT about its start",
    )
    # An end before the start is a problem of its own, whatever else is wrong.
    with pytest.raises(FileError) as refused:
        a_day(starts_at("visit", 13), lasts("visit", "PT1H"), NOON)
    assert len(refused.value.problems) == 2
    assert refused.value.problems[1] == "/facts/2: the fixed end is before the fixed start"
    # A fixed end of no OPTION of the FILE has that one problem.
    with pytest.raises(FileError) as refused:
        a_day({"id": "show-end", "option": "show", "ends_at": at(12), "at": FOUND})
    assert refused.value.problems == ("/facts/0: show is not an OPTION in this FILE",)


def test_a_fixed_end_comes_with_a_fixed_start_or_an_exact_duration() -> None:
    """An OPTION ends at its start plus its duration. A fixed end stands in for one of the
    two, so the FILE states the other, and only that."""
    refused_as = (
        "visit has a fixed end, so it has a fixed start and no FACT about its duration, or an"
        " exact duration and no FACT about its start"
    )
    fixed, exact = starts_at("visit", 10), lasts("visit", "PT2H")
    a_day(fixed, NOON)
    a_day(exact, NOON)
    for others in (
        (),
        (fixed, exact),
        (any_time("visit"),),
        (within("visit", window(at(9))),),
        (lasts_as_chosen("visit", "PT1H", "PT3H"),),
        (lasts_between("visit", "PT1H", "PT2H"),),
        (any_time("visit"), exact),
        (fixed, lasts_as_chosen("visit", "PT1H")),
        (fixed, lasts_between("visit", "PT1H", "PT2H")),
    ):
        with pytest.raises(FileError) as refused:
            a_day(*others, NOON)
        assert f"/facts/{len(others)}: {refused_as}" in str(refused.value)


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


def test_a_fixed_end_gives_nothing_where_its_other_fact_is_taken_away() -> None:
    """A report takes records away to see which of them rule out every plan. A fixed end
    that is left alone states no start and no duration."""
    for other in (starts_at("visit", 10), lasts("visit", "PT2H")):
        whole = a_day(other, NOON, ENTRY)
        alone = replace(whole, facts=tuple(fact for fact in whole.facts if fact.id != other["id"]))
        assert alone.end("visit") == THE_END
        assert (alone.start_given("visit"), alone.duration_given("visit")) == (None, None)
        unknown = {each.what for each in reference.unknowns(alone) if each.option == "visit"}
        assert {"start", "duration"} <= unknown
    # With no fixed end, the FILE gives what its FACTs state.
    plain = a_day(starts_at("visit", 10), lasts("visit", "PT1H"))
    assert plain.start_given("visit") == plain.start("visit")
    assert plain.duration_given("visit") == plain.duration("visit")
    assert (a_day().start_given("visit"), a_day().duration_given("visit")) == (None, None)


# What it means.


def test_with_a_fixed_start_the_option_takes_the_time_to_its_end() -> None:
    assert times(a_day(starts_at("visit", 10), NOON, ENTRY)) == [("visit", hour(10), hour(12))]


def test_with_an_exact_duration_the_option_starts_that_long_before_its_end() -> None:
    assert times(a_day(lasts("visit", "PT90M"), NOON, ENTRY)) == [("visit", hour(10, 30), hour(12))]


def test_the_start_and_the_duration_are_unknown_only_where_nothing_gives_them() -> None:
    def unknown(*facts: Any) -> set[str]:
        return {
            each.what
            for each in reference.unknowns(a_day(*facts, ENTRY))
            if each.option == "visit" and each.what in ("start", "duration")
        }

    assert unknown() == {"start", "duration"}
    assert unknown(starts_at("visit", 10)) == {"duration"}
    assert unknown(lasts("visit", "PT1H")) == {"start"}
    for stated in (starts_at("visit", 10), lasts("visit", "PT1H")):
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


def test_an_itinerary_has_the_only_times_that_two_fixed_facts_leave() -> None:
    """The start that a FACT states or that the end gives is the start of the second
    CONSTRAINT, and the duration likewise is the duration of the third."""
    for facts in ((starts_at("visit", 10), NOON), (lasts("visit", "PT2H"), NOON)):
        file = a_day(*facts, ENTRY)
        plan = checked(file).itinerary
        assert breaks(file, plan) == []
        assert breaks(file, moved(plan, hour(9), hour(12))) == [
            Constraint.START,
            Constraint.DURATION,
        ]
        assert breaks(file, moved(plan, hour(10), hour(11))) == [Constraint.DURATION]
        assert breaks(file, moved(plan, hour(11), hour(13))) == [Constraint.START]


def test_a_conflict_says_what_taking_away_the_other_fact_of_a_fixed_end_does() -> None:
    """Sam is LOCKed into a visit from 10:00 am to noon, and the TRIP ends at 11:30 am.
    No start saves a visit that ends at noon. The start is in the conflict all the same:
    with the start taken away, the end has nothing to say. The report says so."""
    file = a_day(starts_at("visit", 10), NOON, ENTRY, decisions=(trip_ends(11, 30),))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == ("visit-time", "visit-end", "lock-visit", "trip-end")
    said = report.as_text(file, found).splitlines()
    assert said[-1] == (
        "A fixed end counts only together with the fixed start or the exact duration that"
        " the FILE states with it. So taking visit-time away leaves visit-end with nothing"
        " to say."
    )
    assert said[-2] == ""
    # With an exact duration in place of the start, the report names that FACT.
    file = a_day(lasts("visit", "PT2H"), NOON, ENTRY, decisions=(trip_ends(11, 30),))
    found = checked(file)
    assert found.conflict == ("visit-length", "visit-end", "lock-visit", "trip-end")
    assert (
        report.as_text(file, found)
        .splitlines()[-1]
        .endswith("So taking visit-length away leaves visit-end with nothing to say.")
    )
    # A conflict that holds the end and not its other FACT says nothing more.
    plain = a_day(starts_at("visit", 10), lasts("visit", "PT2H"), ENTRY, decisions=(trip_ends(11),))
    assert "A fixed end counts" not in report.as_text(plain, checked(plain))


def test_the_check_of_a_conflict_notices_a_record_that_is_missing_or_to_spare() -> None:
    """The check that the tests below rely on, held against a conflict that is known."""
    file = a_day(starts_at("visit", 10), NOON, ENTRY, decisions=(trip_ends(11, 30),))
    conflict = ("visit-time", "visit-end", "lock-visit", "trip-end")
    assert is_one_conflict(file, conflict)
    assert not is_one_conflict(file, conflict[:-1])
    assert not is_one_conflict(file, (*conflict, "visit-cutoff"))
    # A WANT is a record of a conflict too. Seeing the tower is a must for Sam, only the
    # visit delivers it, and the visit ends after the TRIP.
    facts = [starts_at("visit", 10), NOON, ENTRY, satisfies("visit", "see"), every("see")]
    needed = trip(
        ["sam"],
        ["tower"],
        [stays("visit", "tower")],
        facts,
        [trip_ends(11, 30)],
        wants=[must("see", "sam")],
    )
    found = checked(needed)
    assert found.answer is Answer.INFEASIBLE
    assert "see" in found.conflict
    assert is_one_conflict(needed, found.conflict)
    assert not is_one_conflict(needed, tuple(each for each in found.conflict if each != "see"))


def cannot_work(left: Remaining) -> bool:
    """Whether nothing works in any best case of what is left of a FILE, by trying everything."""
    return not any(itineraries(left.file, world) for world in best_cases(left))


def is_one_conflict(file: File, conflict: tuple[str, ...]) -> bool:
    """Whether these records rule out every plan, and no fewer of them do.

    Each record that is taken away leaves what it said unknown, as a report takes it away.
    """
    alone = Remaining(file)
    for record in (*file.facts, *file.wants, *file.decisions):
        if record.id not in conflict:
            alone = alone.without(record.id)
    return cannot_work(alone) and not any(cannot_work(alone.without(each)) for each in conflict)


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
    with_an_end = conflicts = 0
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
        # leaves something else unknown here. So only the answer is the same there, and
        # the conflict is checked by itself.
        has_an_end = any(isinstance(fact, End) for fact in file.facts)
        if found.answer is Answer.INFEASIBLE:
            assert before.answer is Answer.INFEASIBLE
            if has_an_end and not file.objects:
                assert is_one_conflict(file, found.conflict)
                assert is_one_conflict(plain, before.conflict)
                conflicts += 1
        else:
            assert found == before
        answered.add(found.answer)
        with_an_end += has_an_end
    assert answered == set(Answer)
    assert with_an_end > 150
    assert conflicts > 5


def test_every_conflict_with_a_fixed_end_is_enough_and_has_no_record_to_spare() -> None:
    """Checked by trying everything, in every best case of the FILE with records taken out.
    A record that is taken away leaves a fixed end with nothing to say where it was the
    other FACT of the two."""
    rng = Random(20261137)
    conflicts = 0
    for _ in range(300):
        plain = random_trip(rng, 0, with_ways=0.5, with_wants=0.4, with_times=0.8, with_windows=0.3)
        file = with_fixed_ends(rng, plain, how_often=1)
        found = answers.check(file)
        if found.answer is not Answer.INFEASIBLE:
            continue
        assert compiler.check(file) == found
        assert is_one_conflict(file, found.conflict)
        ends_in_it = [
            fact for fact in file.facts if isinstance(fact, End) and fact.id in found.conflict
        ]
        conflicts += bool(ends_in_it)
        # The other FACT of each such end is in the conflict too: alone, the end has nothing
        # to say, so it is never one of the records that rule a plan out.
        for end in ends_in_it:
            other = file.start(end.option) or file.duration(end.option)
            assert other is not None and other.id in found.conflict
        assert ("A fixed end counts only together" in report.as_text(file, found)) is bool(
            ends_in_it
        )
    # Here 34 conflicts hold a fixed end.
    assert conflicts > 25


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
    "at": FOUND,
}


def test_the_time_of_a_fixed_end_is_on_the_clock_of_the_report() -> None:
    """The visit starts in May and ends in November, when the clocks have gone back."""
    file = a_day(starts_at("visit", 10), WINTER, ENTRY)
    assert record(file) == "visit ends at 9:00 am (UTC-6) on Monday 15 November 2027"
    assert record(file, "visit-time") == "visit starts at 10:00 am (UTC-5) on Saturday 15 May 2027"


def test_a_conflict_names_a_fixed_end_on_the_clock_of_the_report() -> None:
    """The visit starts in May and ends in November, and the TRIP ends in June. No plan has
    a time, so the records of the conflict are all that tell the report which offsets to
    name."""
    june = {"id": "trip-end", "trip_ends_at": "2027-06-15T09:00:00-05:00[America/Chicago]"}
    file = a_day(starts_at("visit", 10), WINTER, ENTRY, decisions=(june,))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    said = report.as_text(file, found)
    assert "  visit-end: visit ends at 9:00 am (UTC-6) on Monday 15 November 2027" in said
    assert "  visit-time: visit starts at 10:00 am (UTC-5) on Saturday 15 May 2027" in said


def test_a_start_that_a_fixed_end_gives_is_a_fixed_time_for_a_limit() -> None:
    """Lunch ends at noon and takes four hours, so it starts at 8:00 am. That start is the
    earliest fixed time of the FILE, and a length of time can be limited by it."""
    file = a_day(ENTRY, ends("lunch", 12), lasts("lunch", "PT4H"), decisions=(trip_ends(13),))
    beyond = answers._beyond(file)  # pyright: ignore[reportPrivateUsage]
    assert beyond == 5 * 3600 + 1
    # The end itself is a fixed time too: here it is the latest, after a start at 8:00 am
    # and a TRIP that starts at 7:00 am.
    file = a_day(ENTRY, starts_at("lunch", 8), ends("lunch", 12), decisions=(trip_starts(7),))
    assert answers._beyond(file) == 5 * 3600 + 1  # pyright: ignore[reportPrivateUsage]


def test_no_report_asks_for_a_start_that_a_fixed_end_gives() -> None:
    """Sam is LOCKed into lunch at 9:00 am, and nobody said how long it takes. The visit is
    LOCKed too. It ends at noon and takes an hour, so its start is known, and the report
    asks only about lunch."""
    lunch = (starts_at("lunch", 9), cutoff("lunch", "PT0S"))
    file = a_day(lasts("visit", "PT1H"), NOON, ENTRY, *lunch, decisions=WITH_LUNCH)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("duration", "lunch")]
    ]
    assert "The trip works if lunch takes 2 h or less." in report.as_text(file, found)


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
    lunch = (starts_at("lunch", 12), {**WINTER, "id": "lunch-end", "option": "lunch"})
    file = a_day(starts_at("visit", 10), lasts("visit", "PT1H"), ENTRY, *lunch)
    sent = sent_for(file, checked(file))
    visit, eaten = sent["options"]
    assert [step["option"] for step in sent["steps"]] == ["visit"]
    assert eaten["end"] == {"at": "2027-11-15T09:00:00", "offset": "UTC-6"}
    assert visit["start"] == {"at": "2027-05-15T10:00:00", "offset": "UTC-5"}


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
    # The end is the only time that the cards show, so they name the time zone for it.
    lunch = {**NOON, "id": "lunch-end", "option": "lunch"}
    eaten = a_day(ENTRY, lunch, lasts("lunch", "PT0S"))
    only = cast("dict[str, Any]", shown(eaten))
    only["options"][1]["start"] = None
    (said,) = all_options([only])
    assert said["says"].endswith(" Times are on the clocks of America/Chicago.")
    (said,) = all_options([cast("dict[str, Any]", shown(a_day(ENTRY)))])
    assert "Times are on the clocks" not in said["says"]


def test_the_page_takes_a_fixed_end_only_with_the_start_and_the_length_that_go_with_it() -> None:
    """A fixed end comes with a fixed start and the exact length from one to the other."""
    file = a_day(starts_at("visit", 10), NOON, ENTRY)

    def changed(**parts: object) -> bool:
        sent = sent_for(file, checked(file))
        sent["options"][0].update(parts)
        return holds(sent)

    assert changed()
    two_hours = {"shortest": 7200, "longest": 7200, "contingent": False, "controllable": False}
    assert changed(length=two_hours)
    assert not changed(end={"at": "2027-05-15T09:00:00", "offset": None})
    assert not changed(end={"at": "2027-05-15T12:00:01", "offset": None})
    assert not changed(length={**two_hours, "shortest": 3600, "longest": 3600})
    assert not changed(length={**two_hours, "contingent": True})
    assert not changed(length={**two_hours, "longest": None, "controllable": True})
    assert not changed(length=None)
    assert not changed(start=None)
    assert not changed(start=None, any_time=True)
    # A time with its offset and one without never come in one TRIP.
    assert not changed(end={"at": "2027-05-15T12:00:00", "offset": "UTC-5"})
    assert not changed(end={"at": "2027-05-15T12:00:00", "offset": "UTC+0"})


def test_the_page_counts_the_seconds_to_a_fixed_end_across_a_change_of_the_clocks() -> None:
    """The night the clocks go back in Chicago. The visit starts at 1:45 am, before the
    change, and ends at 1:15 am, after it: half an hour later."""
    first = {
        "id": "visit-time",
        "option": "visit",
        "starts_at": "2027-11-07T01:45:00-05:00[America/Chicago]",
        "at": FOUND,
    }
    again = {
        "id": "visit-end",
        "option": "visit",
        "ends_at": "2027-11-07T01:15:00-06:00[America/Chicago]",
        "at": FOUND,
    }
    file = a_day(first, again, ENTRY)
    sent = sent_for(file, checked(file))
    visit = sent["options"][0]
    assert visit["start"] == {"at": "2027-11-07T01:45:00", "offset": "UTC-5"}
    assert visit["end"] == {"at": "2027-11-07T01:15:00", "offset": "UTC-6"}
    assert visit["length"]["shortest"] == 1800
    assert holds(sent)
    visit["end"] = {"at": "2027-11-07T01:15:00", "offset": "UTC-5"}
    assert not holds(sent)
    # The clocks show 1:15 am twice that night. With no offset, nobody can say which one
    # the end is, also where the first of the two would fit a start at 12:45 am.
    half_an_hour = {"shortest": 1800, "longest": 1800, "contingent": False, "controllable": False}
    visit.update(
        start={"at": "2027-11-07T00:45:00", "offset": "UTC-5"},
        end={"at": "2027-11-07T01:15:00", "offset": "UTC-5"},
        length=half_an_hour,
    )
    sent["steps"] = []
    sent["itinerary"] = False
    assert holds(sent)
    twice = cast("dict[str, Any]", json.loads(json.dumps(sent)))
    for time in (twice["options"][0]["start"], twice["options"][0]["end"]):
        time["offset"] = None
    assert not holds(twice)


def test_the_page_counts_the_seconds_by_the_clocks_of_the_zone_where_no_offset_is_sent() -> None:
    """The night the clocks go forward in Chicago: 2:00 am becomes 3:00 am. A visit from
    1:30 am to 3:30 am takes one hour."""
    first = {
        "id": "visit-time",
        "option": "visit",
        "starts_at": "2027-03-14T01:30:00-06:00[America/Chicago]",
        "at": FOUND,
    }
    again = {
        "id": "visit-end",
        "option": "visit",
        "ends_at": "2027-03-14T03:30:00-05:00[America/Chicago]",
        "at": FOUND,
    }
    file = a_day(first, again, ENTRY)

    def changed(**parts: object) -> bool:
        sent = sent_for(file, checked(file))
        sent["options"][0].update(parts)
        return holds(sent)

    sent = sent_for(file, checked(file))
    assert sent["options"][0]["length"]["shortest"] == 3600
    assert sent["options"][0]["start"] == {"at": "2027-03-14T01:30:00", "offset": "UTC-6"}
    assert changed()
    # With both offsets left out, the clocks of the zone still tell the hour.
    bare = {
        "start": {"at": "2027-03-14T01:30:00", "offset": None},
        "end": {"at": "2027-03-14T03:30:00", "offset": None},
    }
    two_hours = {"shortest": 7200, "longest": 7200, "contingent": False, "controllable": False}
    assert not changed(**bare, length=two_hours)
    # An offset has to be one that the clocks have at that time.
    assert not changed(end={"at": "2027-03-14T03:30:00", "offset": "UTC+99"})
    assert not changed(end={"at": "2027-03-14T03:30:00", "offset": "UTC-6"})
    # The clocks never show 2:30 am on that night. With the later offset it would be the
    # moment of the start, and so a visit of no time.
    no_time = {"shortest": 0, "longest": 0, "contingent": False, "controllable": False}
    assert not changed(end={"at": "2027-03-14T02:30:00", "offset": "UTC-5"})
    assert not changed(end={"at": "2027-03-14T02:30:00", "offset": "UTC-5"}, length=no_time)


def test_the_page_counts_the_seconds_at_either_end_of_the_years_that_can_be_written() -> None:
    """A visit from 10:00 am to 11:00 am in UTC, on the first day of the year 0001 and on
    the last day of the year 9999. A day earlier or a day later is no time at all."""
    for day in ("0001-01-01", "9999-12-31"):
        facts = [
            {
                "id": "visit-time",
                "option": "visit",
                "starts_at": f"{day}T10:00:00+00:00[UTC]",
                "at": FOUND,
            },
            {
                "id": "visit-end",
                "option": "visit",
                "ends_at": f"{day}T11:00:00+00:00[UTC]",
                "at": FOUND,
            },
            ENTRY,
        ]
        file = a_day(*facts)
        start = {"at": f"{day}T10:00:00", "offset": None}
        end = {"at": f"{day}T11:00:00", "offset": None}
        assert trip_py._seconds_between(start, end, "UTC") == 3600  # pyright: ignore[reportPrivateUsage]
        sent = shown(file, checked(file))
        assert sent is not None
        assert holds(cast("dict[str, Any]", sent))


def test_the_page_reads_no_time_in_a_time_zone_that_agloe_does_not_have() -> None:
    noon = {"at": "2027-05-15T12:00:00", "offset": None}
    one = {"at": "2027-05-15T13:00:00", "offset": None}
    assert trip_py._seconds_between(noon, one, "America/Chicago") == 3600  # pyright: ignore[reportPrivateUsage]
    for zone in ("No/Such_Zone", "utc", "", "America"):
        assert trip_py._seconds_between(noon, one, zone) is None  # pyright: ignore[reportPrivateUsage]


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
