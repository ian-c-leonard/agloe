"""A limit on the time spent: at most so long in all in the OPTIONs that SATISFY another WANT."""

from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import AtMost, EachDay, File, FileError, instant, load
from agloe.optimizer import keeping, rank, whole_preferences
from agloe.reference import broken, worst_case
from tests.stories import (
    FOUND,
    any_time,
    at,
    at_most,
    cutoff,
    does_not_mind,
    every,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lock,
    must,
    ranks,
    satisfies,
    starts_at,
    stays,
    takes,
    trip,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_limits_each_day import on
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

MUSEUMS = ("art", "science", "history")
EVERY = [*(satisfies(name, "museum") for name in MUSEUMS), every("museum")]
NOBODY_MUST = does_not_mind("museum", "sam", "alex")
SAM_DOES_NOT_MIND = does_not_mind("museum", "sam")


def a_day(
    *facts: Any,
    lengths: tuple[str | None, ...] = ("PT1H", "PT2H", "PT1H30M"),
    locks: tuple[str, ...] = MUSEUMS,
    wants: tuple[Any, ...] = (),
    decisions: tuple[Any, ...] = (),
) -> File:
    """Three museums in one town for Sam, at 9:00 am, 11:00 am and 2:00 pm, as long as
    ``lengths`` say, where None is a length that nobody has stated. LOCKs name Sam in each of
    ``locks``, and the other ``decisions`` follow them."""
    timed: list[Any] = []
    for hour, name, length in zip((9, 11, 14), MUSEUMS, lengths, strict=True):
        timed += [starts_at(name, hour), cutoff(name, "PT0S")]
        if length is not None:
            timed.append(lasts(name, length))
    return trip(
        ["sam", "alex"],
        ["town"],
        [stays(name, "town") for name in MUSEUMS],
        [*timed, *facts],
        [*(lock(name, "sam") for name in locks), *decisions],
        wants=list(wants) or [NOBODY_MUST, at_most("PT4H", "museum", "sam")],
    )


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


# The format.


def test_a_limit_can_state_a_duration() -> None:
    file = a_day(*EVERY)
    assert file.wants[1].at_most == AtMost(None, "museum", None, 4 * 3600)
    each_day = a_day(*EVERY, wants=(NOBODY_MUST, at_most("PT2H", "museum", "sam", each_day=True)))
    midnights = EachDay(0, 0, "America/Chicago")
    assert each_day.wants[1].at_most == AtMost(None, "museum", midnights, 2 * 3600)


def refused(limit: dict[str, Any]) -> tuple[str, ...]:
    holders = [{"person": "sam", "degree": 10, "by": "sam", "at": FOUND}]
    wanted: dict[str, Any] = {"id": "few", "name": "few", "itinerary": {"at_most": limit}}
    wanted.update(holders=holders, by="sam", at=FOUND)
    document = trip_document(["sam"], ["town"], [stays("art", "town")], [], [], wants=[])
    document["wants"] = [does_not_mind("museum", "sam"), wanted]
    with pytest.raises(FileError) as said:
        load(document)
    return said.value.problems


def test_a_limit_states_a_number_of_times_or_a_duration_and_not_both() -> None:
    both = refused({"times": 2, "duration": "PT2H", "of": "museum"})
    neither = refused({"of": "museum"})
    assert len(both) == len(neither) == 1
    assert both[0].startswith("/wants/1/itinerary: fits no known shape")
    assert neither[0].startswith("/wants/1/itinerary: fits no known shape")


def test_a_limit_of_no_time_at_all_is_a_must_not() -> None:
    assert refused({"duration": "PT0S", "of": "museum"}) == (
        "/wants/1: a limit of no time at all is a must-not, so its duration is above nothing",
    )


# What it counts.


def test_the_time_spent_adds_up_how_long_each_option_takes() -> None:
    # One hour, two hours and an hour and a half: four and a half hours in all.
    found = checked(a_day(*EVERY))
    assert found.answer is Answer.INFEASIBLE
    assert "few-museum" in found.conflict
    # Each length is one of the records that conflict: without it, it might be no time.
    assert {"art-length", "science-length", "history-length"} <= set(found.conflict)
    # Without the visit to the history museum, it is three hours.
    found = checked(a_day(*EVERY, locks=("art", "science")))
    assert found.answer is Answer.FEASIBLE
    # So is a limit of four and a half hours.
    wants = (NOBODY_MUST, at_most("PT4H30M", "museum", "sam"))
    assert checked(a_day(*EVERY, wants=wants)).answer is Answer.FEASIBLE


def test_an_option_counts_where_nobody_knows_whether_it_satisfies_the_want() -> None:
    facts = [satisfies("art", "museum"), satisfies("science", "museum")]
    found = checked(a_day(*facts))
    assert found.answer is Answer.UNDETERMINED
    (case,) = found.missing
    assert [(each.unknown.what, each.unknown.option) for each in case] == [
        ("does not satisfy", "history")
    ]
    # Where a FACT says that it does not, it counts nothing.
    found = checked(a_day(*facts, satisfies("history", "museum", 0)))
    assert found.answer is Answer.FEASIBLE


def test_a_length_that_nobody_knows_puts_the_person_over_the_limit() -> None:
    found = checked(a_day(*EVERY, lengths=("PT1H", "PT2H", None)))
    assert found.answer is Answer.UNDETERMINED
    (case,) = found.missing
    (each,) = case
    assert (each.unknown.what, each.unknown.option, each.at_most) == ("duration", "history", 3600)
    said = report.as_text(a_day(*EVERY, lengths=("PT1H", "PT2H", None)), found)
    assert "The trip works if history takes 1 h or less." in said


def test_a_length_that_the_planners_choose_counts_its_shortest_value() -> None:
    file = a_day(
        *EVERY, lasts_as_chosen("history", "PT30M", "PT3H"), lengths=("PT1H", "PT2H", None)
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    (visit,) = [step for step in found.itinerary if step.option == "history"]
    assert visit.end is not None and visit.end - visit.start == 1800


def test_a_contingent_length_can_put_the_person_over_the_limit_when_it_runs_long() -> None:
    """The three answers count the shortest value. A plan that keeps to the limit only with
    a shorter value is not ROBUST, and the WARNING names the limit at the visit at which Sam
    would go over it."""
    file = a_day(*EVERY, lasts_between("history", "PT1H", "PT2H"), lengths=("PT1H", "PT2H", None))
    found = checked(file)
    assert (found.answer, found.robust) == (Answer.FEASIBLE, False)
    said = report.as_json(file, found)
    assert said["at_worst"] == [
        {
            "constraint": "Every must is met",
            "option": "history",
            "persons": ["sam"],
            "late": None,
            "want": "few-museum",
        }
    ]
    words = report.as_text(file, found)
    assert '! This would break the rule "Every must is met" for sam: few-museum.' in words


def test_a_limit_for_each_day_counts_all_of_an_option_on_the_day_it_starts() -> None:
    """A visit from 11:00 pm until 1:00 am counts two hours on the day on which it starts."""
    facts = [
        on("art", 15, 23),
        lasts("art", "PT2H"),
        on("science", 16, 10),
        lasts("science", "PT1H"),
        *(cutoff(name, "PT0S") for name in ("art", "science")),
        *(satisfies(name, "museum") for name in ("art", "science")),
        every("museum"),
    ]
    options = [stays(name, "town") for name in ("art", "science")]
    locks = [lock(name, "sam") for name in ("art", "science")]

    def limited(length: str) -> File:
        limit = at_most(length, "museum", "sam", each_day=True)
        return trip(["sam"], ["town"], options, facts, locks, wants=[SAM_DOES_NOT_MIND, limit])

    assert checked(limited("PT2H")).answer is Answer.FEASIBLE
    assert checked(limited("PT1H59M")).answer is Answer.INFEASIBLE


def test_the_planners_choose_a_day_that_has_room() -> None:
    facts = [
        starts_at("art", 10),
        lasts("art", "PT2H"),
        within("science", window(at(13), at(15)), window(at(10, day=16), at(15, day=16))),
        lasts("science", "PT2H"),
        *(cutoff(name, "PT0S") for name in ("art", "science")),
        *(satisfies(name, "museum") for name in ("art", "science")),
    ]
    options = [stays(name, "town") for name in ("art", "science")]
    locks = [lock(name, "sam") for name in ("art", "science")]
    limit = at_most("PT3H", "museum", "sam", each_day=True)
    found = checked(
        trip(["sam"], ["town"], options, facts, locks, wants=[SAM_DOES_NOT_MIND, limit])
    )
    assert found.answer is Answer.FEASIBLE
    # Saturday already has two hours at the Art Institute, so the visit is on Sunday.
    (visit,) = [step for step in found.itinerary if step.option == "science"]
    assert visit.start == instant(at(10, day=16))


# The report and the view.


def test_the_report_and_the_page_say_how_long_in_all() -> None:
    file = a_day(*EVERY, locks=("art", "science"))
    found = checked(file)
    said = report.as_text(file, found)
    assert (
        "few-museum: few-museum is a must for sam: to take part in at most 4 h of OPTIONs that"
        " SATISFY museum"
    ) in said
    sent = sent_for(file, found)
    assert holds(sent)
    limit = sent["wants"][1]["at_most"]
    assert limit == {"times": None, "duration": 4 * 3600, "of": "museum", "each_day": None}
    (shown,) = all_wants([sent])
    assert shown["wants"][1]["holds"] == (
        "sam must take part in at most 4 h of OPTIONs that SATISFY museum."
    )


# The OPTIMIZER.


def test_a_plan_keeps_a_liked_limit_on_the_time_spent_where_it_can() -> None:
    """Sam likes the three museums, and would rather spend no more than three hours in them.
    Sam ranks the limit first, so the plan shown first leaves out the history museum."""
    wants = (must("museum", likes=("sam",)), at_most("PT3H", "museum", likes=("sam",)))
    ranking = ranks("sam", "few-museum", "museum")
    file = a_day(*EVERY, locks=(), wants=wants, decisions=(ranking,))
    found = rank(file)
    assert found is not None
    assert found.keeps == (("few-museum", "sam"),)
    assert compiler.rank(file) == found
    assert broken(keeping(file, found.keeps), worst_case(file), found.report.itinerary) == []
    assert whole_preferences(file) == (("few-museum", "sam"),)


# Both checkers, on random trips.


def visits(rng: Random, each_day: bool) -> File:
    """Two to four museum visits for Sam and Alex, in a town and on a shore an hour's ride
    apart, on two days. Each starts at a fixed time, at any time, in a window or two, or at a
    time that nobody stated. Each takes an exact length, a length in a range that the world
    or the planners choose, or one that nobody stated. LOCKs name Sam or Alex in most of them.
    Sam spends at most a few hours in museums, on the whole TRIP or on each day, and Alex
    has a limit of his own on some days."""
    names = [f"visit-{number}" for number in range(rng.choice([2, 3, 3, 4]))]
    facts: list[Any] = []
    locks: list[Any] = []
    for name in names:
        kind = rng.random()
        if kind < 0.1:
            pass
        elif kind < 0.45:
            facts.append(on(name, rng.choice([15, 15, 16]), rng.choice([0, 9, 12, 20, 23])))
        elif kind < 0.7:
            facts.append(any_time(name))
        else:
            windows: list[Any] = []
            for _ in range(rng.choice([1, 1, 2])):
                day, hour = rng.choice([15, 16]), rng.choice([9, 12, 22])
                windows.append(window(at(hour, 0, day), at((hour + 4) % 24, 0, day + (hour > 19))))
            facts.append(within(name, *windows))
        length = rng.random()
        if length < 0.1:
            pass
        elif length < 0.25:
            facts.append(lasts_between(name, "PT1H", "PT3H"))
        elif length < 0.4:
            facts.append(
                lasts_as_chosen(name, rng.choice(["PT30M", "PT1H"]), rng.choice([None, "PT4H"]))
            )
        else:
            facts.append(lasts(name, rng.choice(["PT30M", "PT1H", "PT1H30M", "PT2H", "PT3H"])))
        facts.append(cutoff(name, "PT0S"))
        degree = rng.choice([10, 10, 10, 0, None])
        if degree is not None:
            facts.append(satisfies(name, "museum", degree))
        if rng.random() < 0.8:
            locks.append(lock(name, *rng.choice([["sam"], ["sam"], ["alex"], ["sam", "alex"]])))
    if rng.random() < 0.6:
        facts.append(every("museum"))
    decisions = list(locks)
    if rng.random() < 0.3:
        decisions.append({"id": "trip-start", "trip_starts_at": at(rng.choice([0, 12]), 0, 15)})
    if rng.random() < 0.3:
        decisions.append({"id": "trip-end", "trip_ends_at": at(rng.choice([6, 23]), 59, 16)})
    most = rng.choice(["PT1H", "PT2H", "PT2H30M", "PT3H", "PT4H"])
    wants = [NOBODY_MUST, at_most(most, "museum", "sam", each_day=each_day)]
    if rng.random() < 0.4:
        theirs = rng.choice([1, 2, "PT2H"])
        wants.append(at_most(theirs, "museum", "alex", id="alex-few", each_day=rng.random() < 0.5))
    options = [stays(name, rng.choice(["town", "town", "shore"])) for name in names]
    facts.append(takes("ride", "PT1H"))
    ride = [way_between("ride", "town", "shore")]
    return trip(["sam", "alex"], ["town", "shore"], options, facts, decisions, ride, wants)


def test_both_checkers_agree_on_trips_with_a_limit_on_the_time_spent() -> None:
    rng = Random(2026120701)
    answered: set[tuple[Answer, bool]] = set()
    conflicts = lengths = 0
    for _ in range(120):
        each_day = rng.random() < 0.5
        file = visits(rng, each_day)
        found = checked(file)
        answered.add((found.answer, each_day))
        if found.answer is Answer.FEASIBLE and found.robust:
            assert broken(file, worst_case(file), found.itinerary) == []
        conflicts += found.answer is Answer.INFEASIBLE and "few-museum" in found.conflict
        lengths += any(each.unknown.what == "duration" for case in found.missing for each in case)
    assert answered == {(answer, each_day) for answer in Answer for each_day in (False, True)}
    assert conflicts > 12
    assert lengths > 10
