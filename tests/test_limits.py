"""A WANT with a limit: at most so many OPTIONs that SATISFY another WANT, for each holder."""

from dataclasses import replace
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer, Report
from agloe.file import AtMost, File, FileError, Want
from agloe.reference import (
    Constraint,
    Remaining,
    Unknown,
    best_cases,
    broken,
    itineraries,
    worst_case,
)
from tests.stories import (
    at_most,
    cutoff,
    ends_at,
    every,
    lasts,
    lock,
    must,
    must_not,
    satisfies,
    starts_at,
    stays,
    trip,
)
from tests.test_cross_check import random_trip
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

MUSEUMS = ("art", "science", "history")
SATISFY = [satisfies(name, "museum") for name in MUSEUMS]
EVERY = [*SATISFY, every("museum")]


def a_day(*facts: Any, locks: tuple[Any, ...] = (), wants: tuple[Any, ...] = ()) -> File:
    """Three museums and lunch in one town, an hour each, for Sam and Alex."""
    options = [stays(name, "town") for name in (*MUSEUMS, "lunch")]
    timed: list[Any] = []
    for hour, name in zip((9, 11, 14, 12), (*MUSEUMS, "lunch"), strict=True):
        timed += [starts_at(name, hour), lasts(name, "PT1H"), cutoff(name, "PT0S")]
    return trip(
        ["sam", "alex"], ["town"], options, [*timed, *facts], list(locks), wants=list(wants)
    )


def in_each(person: str, *options: str) -> tuple[Any, ...]:
    """LOCKs that put a PERSON in each of these OPTIONs."""
    return tuple({**lock(option, person), "id": f"{person}-in-{option}"} for option in options)


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def taken_by(found: Report, person: str) -> list[str | None]:
    return [step.option for step in found.itinerary if person in step.persons]


ALEX_WANTS_ONE = must("museum", "alex")
SAM_AT_MOST_TWO = at_most(2, "museum", "sam")


# The format.


def test_a_want_states_a_limit() -> None:
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, SAM_AT_MOST_TWO))
    museum, few = file.wants
    assert few == Want("few-museum", "few-museum", ("sam",), (), None, AtMost(2, "museum"))
    assert (museum.delivered, few.delivered) == (True, False)
    assert file.limits_on("museum") == (few,)
    assert file.limits_on("few-museum") == ()
    # A WANT can come after the limit that names it.
    assert a_day(*EVERY, wants=(SAM_AT_MOST_TWO, ALEX_WANTS_ONE)).limits_on("museum")


def refused(*wants: Any, facts: tuple[Any, ...] = ()) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        a_day(*facts, wants=wants)
    return said.value.problems


def test_a_limit_names_a_want_of_the_file_that_an_option_can_deliver() -> None:
    assert refused(ALEX_WANTS_ONE, at_most(2, "nothing", "sam")) == (
        "/wants/1: nothing is not a WANT in this FILE",
    )
    # A WANT about the whole ITINERARY is none that an OPTION delivers: where the TRIP ends,
    # another limit, the limit itself.
    home = ends_at("town", "sam")
    assert refused(ALEX_WANTS_ONE, home, at_most(2, "ending", "sam")) == (
        "/wants/2: no OPTION delivers ending",
    )
    other = at_most(1, "few-museum", "sam", id="fewer")
    assert refused(ALEX_WANTS_ONE, SAM_AT_MOST_TWO, other) == (
        "/wants/2: no OPTION delivers few-museum",
    )
    assert refused(ALEX_WANTS_ONE, at_most(2, "itself", "sam", id="itself")) == (
        "/wants/1: no OPTION delivers itself",
    )


def test_a_limit_is_of_one_time_or_more() -> None:
    """At most no times is a must-not, and the format has one way to say each thing."""
    assert refused(ALEX_WANTS_ONE, at_most(0, "museum", "sam")) == (
        "/wants/1/itinerary: fits no known shape; the closest miss: at"
        " /wants/1/itinerary/at_most/times, 0 is less than the minimum of 1",
    )
    a_day(*EVERY, wants=(ALEX_WANTS_ONE, at_most(1, "museum", "sam")))


def test_a_limit_is_a_must_not_for_nobody() -> None:
    never = at_most(2, "museum", "sam")
    never["holders"][0]["degree"] = -10
    assert refused(ALEX_WANTS_ONE, never) == (
        "/wants/1/holders/0/degree: -10 is not one of [10, 'like', 0]",
    )


def test_a_want_is_about_the_end_of_the_trip_or_sets_a_limit_and_not_both() -> None:
    both = at_most(2, "museum", "sam")
    both["itinerary"]["ends_at"] = "town"
    (problem,) = refused(ALEX_WANTS_ONE, both)
    assert problem.startswith("/wants/1/itinerary: fits no known shape")


def test_no_option_delivers_a_limit() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    assert refused(*wants, facts=(satisfies("art", "few-museum"),)) == (
        "/facts/12: no OPTION delivers few-museum",
    )
    assert refused(*wants, facts=(every("few-museum"),)) == (
        "/facts/12: no OPTION delivers few-museum",
    )


# What it means.


def test_locks_alone_can_put_one_person_over_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    both = lock("art", "sam", "alex")
    twice = (both, *in_each("sam", "art", "science"))
    over = (*twice, *in_each("sam", "history"))
    assert checked(a_day(*EVERY, locks=twice, wants=wants)).answer is Answer.FEASIBLE
    full = a_day(*EVERY, locks=over, wants=wants)
    assert checked(full).answer is Answer.INFEASIBLE

    def never(*args: object) -> None:
        raise AssertionError("No extra PERSON or visit can put Sam back under the limit")

    monkeypatch.setattr(reference, "_who_takes_part", never)
    assert not reference.any_works(full, worst_case(full))
    assert not reference.can_work(Remaining(full))


def test_a_holder_takes_part_in_no_more_options_than_the_limit() -> None:
    """Sam is LOCKed into all three museums and takes part in at most two."""
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    found = checked(a_day(*EVERY, locks=in_each("sam", *MUSEUMS), wants=wants))
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == (
        "art-gives-museum",
        "science-gives-museum",
        "history-gives-museum",
        "few-museum",
        "sam-in-art",
        "sam-in-science",
        "sam-in-history",
    )
    two = checked(a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants))
    assert two.answer is Answer.FEASIBLE
    assert taken_by(two, "sam") == ["art", "science"]
    assert "few-museum" in two.relies_on


def test_a_limit_stops_nobody_but_its_holders() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    found = checked(a_day(*EVERY, locks=in_each("alex", *MUSEUMS), wants=wants))
    assert found.answer is Answer.FEASIBLE
    assert taken_by(found, "alex") == ["art", "science", "history"]
    both = at_most(2, "museum", "sam", "alex")
    found = checked(a_day(*EVERY, locks=in_each("alex", *MUSEUMS), wants=(ALEX_WANTS_ONE, both)))
    assert found.answer is Answer.INFEASIBLE


def test_an_option_counts_once_whatever_its_degree_above_zero() -> None:
    low = [
        satisfies("art", "museum", 1),
        satisfies("science", "museum", 5),
        satisfies("history", "museum"),
    ]
    wants = (ALEX_WANTS_ONE, at_most(2, "museum", "sam"))
    found = checked(a_day(*low, every("museum"), locks=in_each("sam", *MUSEUMS), wants=wants))
    assert found.answer is Answer.INFEASIBLE
    # A FACT that an OPTION does not SATISFY the WANT keeps it out of the count.
    not_one = [satisfies("art", "museum", 0), *SATISFY[1:]]
    found = checked(a_day(*not_one, every("museum"), locks=in_each("sam", *MUSEUMS), wants=wants))
    assert found.answer is Answer.FEASIBLE


def test_an_option_that_might_satisfy_the_want_counts_until_a_fact_says_otherwise() -> None:
    """Nobody said whether lunch is a museum, and Sam is in two museums and in lunch."""
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    locks = in_each("sam", "art", "science", "lunch")
    open_file = a_day(*SATISFY, locks=locks, wants=wants)
    found = checked(open_file)
    assert found.answer is Answer.UNDETERMINED
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("does not satisfy", "lunch", want="museum")]
    ]
    assert "The trip works if lunch does not SATISFY museum." in report.as_text(open_file, found)
    # A FACT settles it, and so does a FACT that the FILE states every museum.
    stated = a_day(*SATISFY, satisfies("lunch", "museum", 0), locks=locks, wants=wants)
    assert checked(stated).answer is Answer.FEASIBLE
    whole = checked(a_day(*EVERY, locks=locks, wants=wants))
    assert whole.answer is Answer.FEASIBLE
    assert "every-museum" in whole.relies_on


def test_a_plan_relies_on_the_complete_set_only_where_it_keeps_a_holder_to_the_limit() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants))
    assert "every-museum" not in found.relies_on
    # Alex has no limit, so lunch with no FACT about museums is nothing the plan relies on.
    found = checked(a_day(*EVERY, locks=in_each("alex", "art", "lunch"), wants=wants))
    assert "every-museum" not in found.relies_on
    # Sam is in one museum and in lunch. If lunch were a museum, that would be two: no more
    # than the limit, so the plan holds without the FACT that the FILE states every museum.
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "lunch"), wants=wants))
    assert "every-museum" not in found.relies_on
    without = checked(a_day(*SATISFY, locks=in_each("sam", "art", "lunch"), wants=wants))
    assert without.answer is Answer.FEASIBLE
    # With two museums and lunch it would be three, and only that FACT says it is not.
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "science", "lunch"), wants=wants))
    assert "every-museum" in found.relies_on
    # A second limit has its own holder: Alex, at most one, in a museum and in lunch.
    more = (*wants, at_most(1, "museum", "alex", id="fewer"))
    found = checked(a_day(*EVERY, locks=in_each("alex", "art", "lunch"), wants=more))
    assert "every-museum" in found.relies_on


def test_what_is_unknown_about_a_want_that_a_limit_names() -> None:
    def about_lunch(*wants: Any) -> set[str]:
        file = a_day(*SATISFY, wants=wants)
        return {
            each.what
            for each in reference.unknowns(file)
            if each.option == "lunch" and each.want == "museum"
        }

    assert about_lunch(ALEX_WANTS_ONE) == {"satisfies"}
    assert about_lunch(ALEX_WANTS_ONE, SAM_AT_MOST_TWO) == {"satisfies", "does not satisfy"}
    assert about_lunch(must_not("museum", "sam")) == {"does not satisfy"}
    # Nothing is unknown about the limit itself: no OPTION delivers it.
    file = a_day(*SATISFY, wants=(ALEX_WANTS_ONE, SAM_AT_MOST_TWO))
    assert not [each for each in reference.unknowns(file) if each.want == "few-museum"]


def test_a_must_and_a_limit_on_one_want_can_both_hold() -> None:
    wants = (ALEX_WANTS_ONE, at_most(1, "museum", "alex"))
    found = checked(a_day(*EVERY, wants=wants))
    assert found.answer is Answer.FEASIBLE
    assert taken_by(found, "alex") == ["art"]
    found = checked(a_day(*EVERY, locks=in_each("alex", "art", "science"), wants=wants))
    assert found.answer is Answer.INFEASIBLE


def test_the_smaller_of_two_limits_holds() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO, at_most(1, "museum", "sam", id="fewer"))
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants))
    assert found.answer is Answer.INFEASIBLE
    assert "fewer" in found.conflict
    assert "few-museum" not in found.conflict


def test_another_option_for_the_named_want_puts_nobody_over_a_limit() -> None:
    """A museum is a must for Alex, and at most one. Alex is LOCKed into the art museum, and
    nobody said whether it SATISFIES the WANT. If it does, it is the one. If it does not,
    another museum that is found is the one. Either way Alex visits one."""
    wants = (ALEX_WANTS_ONE, at_most(1, "museum", "alex"))
    file = a_day(locks=in_each("alex", "art"), wants=wants)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    # A report lists the cases that ask for nothing new first.
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("satisfies", "art", want="museum")]
    ]
    # With every listed OPTION known not to be a museum, another museum is the one.
    none = [satisfies(name, "museum", 0) for name in (*MUSEUMS, "lunch")]
    file = a_day(*none, locks=in_each("alex", "art"), wants=wants)
    found = checked(file)
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("another option", want="museum", person="alex")]
    ]
    said = report.as_text(file, found)
    assert "It counts toward each limit of theirs on what it SATISFIES." in said


def test_an_option_that_might_count_and_another_option_are_one_visit_and_not_two() -> None:
    """Alex is LOCKed into the art museum, and nobody said whether it SATISFIES the WANT.
    Another museum is there for Alex if the art museum is none. Whichever way it turns out,
    Alex visits one museum: the plan holds with a limit of one."""
    wants = (ALEX_WANTS_ONE, at_most(1, "museum", "alex"))
    file = a_day(locks=in_each("alex", "art"), wants=wants)
    other = Unknown("another option", want="museum", person="alex")
    world = reference.with_these_at_best(file, [other])
    assert ("museum", "alex") in world.another_option
    assert ("art", "museum") in world.might_satisfy
    assert ("art", "museum") not in world.satisfies
    (plan,) = itineraries(file, world)
    assert [step.option for step in plan] == ["art"]
    assert broken(file, world, plan) == []
    assert compiler.shown(file, world) == plan


def test_a_whole_number_of_times_can_come_as_a_number_with_a_point() -> None:
    """A document that is no text can hold 2.0 for 2. Both checkers take it as 2."""
    wants = (ALEX_WANTS_ONE, at_most(cast("int", 2.0), "museum", "sam"))
    file = a_day(*EVERY, locks=in_each("sam", *MUSEUMS), wants=wants)
    limit = file.wants[1].at_most
    assert limit == AtMost(2, "museum")
    assert limit is not None and type(limit.times) is int
    assert checked(file).answer is Answer.INFEASIBLE


def test_a_limit_that_nobody_holds_limits_nobody() -> None:
    """A report takes a WANT away by leaving it with no holder. Then it is no limit on the
    WANT that it names, and a FACT taken away about that WANT can only help."""
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, SAM_AT_MOST_TWO))
    assert [want.id for want in file.limits_on("museum")] == ["few-museum"]
    assert file.without("few-museum").limits_on("museum") == ()
    reopened = Remaining(file).without("art-gives-museum")
    assert reference.best_case_left(reopened)[1] == [("art", "museum")]
    assert reference.best_case_left(reopened.without("few-museum"))[1] == []
    # A limit that allows every OPTION that could SATISFY the WANT is in nobody's way: three
    # museums and a limit of three. Then the FACT that is taken away can only help.
    roomy = a_day(*EVERY, wants=(ALEX_WANTS_ONE, at_most(3, "museum", "sam")))
    assert reference.best_case_left(Remaining(roomy).without("art-gives-museum"))[1] == []
    # Two limits on one WANT, each with its own holder.
    both = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO, at_most(1, "museum", "alex", id="fewer"))
    file = a_day(*EVERY, wants=both)
    assert [want.id for want in file.limits_on("museum")] == ["few-museum", "fewer"]


def test_the_check_of_an_itinerary_names_the_limit_and_who_is_over_it() -> None:
    both = at_most(2, "museum", "alex", "sam")
    file = a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=(ALEX_WANTS_ONE, both))
    plan = checked(file).itinerary
    assert broken(file, worst_case(file), plan) == []
    everybody = tuple(replace(step, persons=("sam", "alex")) for step in plan)
    history = replace(
        everybody[0],
        option="history",
        start=everybody[0].start + 5 * 3600,
        end=everybody[0].end + 5 * 3600 if everybody[0].end is not None else None,
    )
    (over,) = broken(file, worst_case(file), (*everybody, history))
    assert (over.constraint, over.want, over.option) == (Constraint.MUST, "few-museum", None)
    assert over.persons == ("sam", "alex")


# Against a check that tries everything.


def cannot_work(left: Remaining) -> bool:
    """Whether nothing works in any best case of what is left of a FILE, by trying everything."""
    return not any(itineraries(left.file, world) for world in best_cases(left))


def is_one_conflict(file: File, conflict: tuple[str, ...]) -> bool:
    """Whether these records rule out every plan, and no fewer of them do."""
    alone = Remaining(file)
    for record in (*file.facts_read, *file.wants, *file.decisions):
        if record.id not in conflict:
            alone = alone.without(record.id)
    return cannot_work(alone) and not any(cannot_work(alone.without(each)) for each in conflict)


def with_limits(rng: Random, file: File, how_often: float = 0.8) -> File:
    """The same FILE with a limit on some of the WANTs that an OPTION can deliver.

    Each limit is of one or two times, for one or more PERSONs of the FILE.
    """
    people = [person.id for person in file.persons]
    limits: list[Want] = []
    for want in file.wants:
        if want.delivered and rng.random() < how_often:
            holders = tuple(rng.sample(people, rng.randrange(1, len(people) + 1)))
            limits.append(
                Want(
                    f"few-{want.id}",
                    f"few-{want.id}",
                    holders,
                    (),
                    None,
                    AtMost(rng.choice([1, 1, 2]), want.id),
                )
            )
    return replace(file, wants=(*file.wants, *limits))


def test_both_checkers_agree_on_trips_with_limits() -> None:
    rng = Random(20261140)
    answered: set[Answer] = set()
    with_a_limit = bound = conflicts = 0
    for number in range(400):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam"],
            count=3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.4 if number % 2 else 0,
        )
        file = with_limits(rng, plain)
        found = answers.check(file)
        assert compiler.check(file) == found
        answered.add(found.answer)
        with_a_limit += any(want.at_most is not None for want in file.wants)
        # The limit matters where the FILE answers otherwise without it.
        bound += answers.check(plain).answer is not found.answer
        if found.answer is Answer.FEASIBLE:
            assert broken(file, worst_case(file), found.itinerary) == []
        if found.answer is Answer.INFEASIBLE and any(
            want.at_most is not None and want.id in found.conflict for want in file.wants
        ):
            assert is_one_conflict(file, found.conflict)
            conflicts += 1
    assert answered == set(Answer)
    # Of the 400 trips, 327 have a limit. In 26 the answer is another one with the limit,
    # and 23 conflicts hold a limit.
    assert with_a_limit > 280
    assert bound > 15
    assert conflicts > 12


# The words.


def test_a_limit_in_words() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    file = a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants)
    said = report.as_text(file, checked(file))
    assert (
        "  few-museum: few-museum is a must for sam: to take part in at most 2 OPTIONs that"
        " SATISFY museum"
    ) in said
    one = a_day(*EVERY, wants=(ALEX_WANTS_ONE, at_most(1, "museum", "alex", "sam")))
    said = report.as_text(one, checked(one))
    assert (
        "  few-museum: few-museum is a must for sam and alex: each to take part in at most 1"
        " OPTION that SATISFIES museum"
    ) in said


def test_the_report_says_that_other_ways_can_count_toward_a_limit() -> None:
    """Sam is LOCKed into a museum in town and a boat on the river, and the FILE lists no
    way between the two. A way that is found can be a museum of its own."""
    options = [stays("art", "town"), stays("boat", "river")]
    timed = [starts_at("art", 9), lasts("art", "PT1H"), cutoff("art", "PT0S")]
    timed += [starts_at("boat", 14), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts = [*timed, satisfies("art", "museum"), satisfies("boat", "museum", 0)]
    locks = [lock("art", "sam"), lock("boat", "sam")]

    def said(*wants: Any) -> str:
        file = trip(["sam", "alex"], ["town", "river"], options, facts, locks, wants=list(wants))
        found = checked(file)
        assert found.answer is Answer.UNDETERMINED
        return report.as_text(file, found)

    helps = (
        "Other WAYs help only if they can be taken when the plan needs them, with a right"
        " where they need one"
    )
    assert f"{helps}." in said(ALEX_WANTS_ONE)
    over = f"{helps}, and only if they put no PERSON who takes them over a limit."
    assert over in said(ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    both = said(must("museum", "sam", never=("alex",)), SAM_AT_MOST_TWO)
    assert (
        f"{helps}, and only if they SATISFY nothing that is a must-not for a PERSON who takes"
        " them, and put them over no limit."
    ) in both


# The page.


def test_the_page_is_sent_the_limit_and_says_it_as_the_report_does() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    file = a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants)
    sent = sent_for(file, checked(file))
    assert holds(sent)
    museum, few = sent["wants"]
    assert museum["at_most"] is None
    assert few["at_most"] == {"times": 2, "duration": None, "of": "museum", "each_day": None}
    assert (few["musts"], few["must_nots"], few["options"], few["ends_at"]) == (
        ["sam"],
        [],
        [],
        None,
    )
    (shown,) = all_wants([sent])
    card = shown["wants"][1]
    assert card["holds"] == "sam must take part in at most 2 OPTIONs that SATISFY museum."
    # Several holders have the limit each, and one OPTION is worded as one.
    few["musts"] = ["sam", "alex"]
    few["at_most"]["times"] = 1
    assert holds(sent)
    (again,) = all_wants([sent])
    assert again["wants"][1]["holds"] == (
        "sam and alex must each take part in at most 1 OPTION that SATISFIES museum."
    )
    assert card["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert card["whole"] is None
    assert shown["wants"][0]["ends"] is None


def test_the_page_refuses_a_limit_that_counts_nothing_it_can_count() -> None:
    wants = (ALEX_WANTS_ONE, SAM_AT_MOST_TWO)
    file = a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants)

    def changed(**parts: object) -> bool:
        sent = sent_for(file, checked(file))
        cast("dict[str, Any]", sent["wants"][1]).update(parts)
        return holds(sent)

    assert changed()
    whole = {"duration": None, "each_day": None}
    assert changed(at_most={"times": 1, "of": "museum", **whole})
    tokyo = {"from": "00:00", "until": "00:00", "time_zone": "Asia/Tokyo"}
    days = {"first_day": None, "last_day": None}
    assert changed(at_most={"times": 1, "duration": None, "of": "museum", "each_day": tokyo | days})
    # A limit on the time spent states a length in seconds, above nothing, and no number.
    spent = {"times": None, "of": "museum", "each_day": None}
    assert changed(at_most={**spent, "duration": 3600})
    assert not changed(at_most={**spent, "duration": 0})
    assert not changed(at_most={**spent, "duration": None})
    assert not changed(at_most={**spent, "times": 1, "duration": 3600})
    assert not changed(at_most={**spent, "duration": "PT1H"})
    assert not changed(at_most={"times": 0, "of": "museum", **whole})
    assert changed(at_most={"times": 999_999_999, "of": "museum", **whole})
    assert not changed(at_most={"times": 1_000_000_000, "of": "museum", **whole})
    assert not changed(at_most={"times": 1, "of": "museum"})
    mars = {**tokyo, **days, "time_zone": "Mars/Olympus"}
    assert not changed(at_most={"times": 1, "duration": None, "of": "museum", "each_day": mars})
    # A stretch names both of its days, each a date or None.
    assert not changed(at_most={"times": 1, "duration": None, "of": "museum", "each_day": tokyo})
    assert not changed(complete="every-museum")
    assert not changed(at_most={"times": 2, "of": "nothing", **whole})
    assert not changed(at_most={"times": 2, "of": "few-museum", **whole})
    assert not changed(at_most={"times": 2, **whole})
    assert not changed(at_most={"times": "2", "of": "museum", **whole})
    assert not changed(at_most="museum")
    assert not changed(ends_at="town")
    assert not changed(must_nots=["alex"])
    delivery = {"option": "art", "name": "art", "degree": 10, "record": "art-gives-museum"}
    assert not changed(options=[delivery])
    sent = sent_for(file, checked(file))
    del sent["wants"][1]["at_most"]
    assert not holds(sent)
    # A WANT whose id is no text is refused, and the check does not stop on it.
    sent = sent_for(file, checked(file))
    sent["wants"][0]["id"] = []
    assert not holds(sent)
