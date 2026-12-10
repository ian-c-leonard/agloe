"""A WANT to be together, as the seventh and the eighth CONSTRAINT say: in each OPTION that
SATISFIES the WANT it names, or in every OPTION, each PERSON for whom it is a must takes part
where each PERSON whom it names does, and none of them where the PERSON does not. Each PERSON
for whom it is a must-not takes part in none of them with any PERSON whom it names."""

import json
from collections.abc import Sequence
from dataclasses import replace
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, Together, Want, load
from agloe.optimizer import rank
from agloe.reference import (
    Broken,
    Constraint,
    Itinerary,
    Step,
    Unknown,
    best_case,
    broken,
    unknowns,
    worst_case,
)
from tests.stories import (
    EXAMPLES,
    Document,
    cutoff,
    does_not_mind,
    holding,
    lasts,
    lock,
    must,
    satisfies,
    seconds,
    starts_at,
    stays,
    trip,
    trip_document,
    wanted,
)
from tests.test_cross_check import random_trip
from tests.test_preferences import with_preferences

BIG_DAYS = EXAMPLES / "big-days-together"
EVERYONE = ["alex", "sam", "jo"]


def story(name: str) -> dict[str, Any]:
    """One FILE of the story about the big days out, as a document."""
    document: dict[str, Any] = json.loads((BIG_DAYS / f"{name}.json").read_text())
    return document


def together(
    id: str, holders: dict[str, int], persons: list[str], of: str | None = None
) -> Document:
    """A WANT to be together with ``persons``, held at the DEGREE OF WANT given for each."""
    asks: dict[str, Any] = {"with": persons}
    if of is not None:
        asks["of"] = of
    held = [holding(person, degree) for person, degree in holders.items()]
    return wanted({"id": id, "name": id, "itinerary": {"together": asks}, "holders": held})


def at_ten(option: str) -> list[Document]:
    """An OPTION that starts at 10:00 am, with nothing left unknown about its time."""
    return [starts_at(option, 10), lasts(option, "PT1H"), cutoff(option, "PT0S")]


def a_morning(*more: Document, wants: Sequence[Document], locks: Sequence[Document] = ()) -> File:
    """Three OPTIONs at the pier at 10:00 am: a boat tour, which a FACT says SATISFIES a day
    out, a café, which a FACT says does not, and a walk, of which the FILE says nothing.
    Where no WANT given is the day out, Sam does not mind one."""
    options = [stays(id, "pier") for id in ("boat", "cafe", "walk")]
    facts = [*at_ten("boat"), *at_ten("cafe"), *at_ten("walk")]
    facts += [satisfies("boat", "day-out", 8), satisfies("cafe", "day-out", 0), *more]
    if not any(want["id"] == "day-out" for want in wants):
        wants = [does_not_mind("day-out", "sam"), *wants]
    return trip(EVERYONE, ["pier"], options, facts, list(locks), wants=wants)


def visit(option: str, *persons: str) -> Step:
    return Step(option, "pier", "pier", persons, seconds(10), seconds(11))


def checked(file: File) -> Report:
    """The reference checker's Report, once the COMPILER has given the same one."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


DAY_OUT = must("day-out", "alex")


def test_a_must_is_broken_where_a_person_it_names_is_left_behind() -> None:
    file = a_morning(wants=[DAY_OUT, together("with-sam", {"alex": 10}, ["sam"], "day-out")])
    alone: Itinerary = (visit("boat", "alex"),)
    split = Broken(Constraint.MUST, "boat", ("alex", "sam"), want="with-sam")
    assert broken(file, worst_case(file), alone) == [split]
    assert broken(file, best_case(file), alone) == [split]
    assert broken(file, worst_case(file), (visit("boat", "alex", "sam"),)) == []


def test_it_is_broken_too_where_a_person_it_names_goes_without_the_holder() -> None:
    file = a_morning(wants=[together("with-sam", {"alex": 10}, ["sam"], "day-out")])
    plan: Itinerary = (visit("boat", "sam"), visit("cafe", "alex"))
    assert broken(file, worst_case(file), plan) == [
        Broken(Constraint.MUST, "boat", ("alex", "sam"), want="with-sam")
    ]


def test_it_asks_nothing_of_an_option_that_does_not_satisfy_the_want_it_names() -> None:
    file = a_morning(wants=[together("with-sam", {"alex": 10}, ["sam"], "day-out")])
    assert broken(file, worst_case(file), (visit("cafe", "alex"),)) == []


def test_an_option_that_might_satisfy_the_want_it_names_counts_in_the_worst_case() -> None:
    file = a_morning(wants=[together("with-sam", {"alex": 10}, ["sam"], "day-out")])
    plan: Itinerary = (visit("walk", "alex"),)
    assert broken(file, worst_case(file), plan) == [
        Broken(Constraint.MUST, "walk", ("alex", "sam"), want="with-sam")
    ]
    assert broken(file, best_case(file), plan) == []


def test_with_no_want_named_it_is_about_every_option() -> None:
    file = a_morning(wants=[together("always", {"alex": 10}, ["sam", "jo"])])
    plan: Itinerary = (visit("cafe", "alex", "sam"),)
    assert broken(file, best_case(file), plan) == [
        Broken(Constraint.MUST, "cafe", ("alex", "jo"), want="always")
    ]
    assert broken(file, best_case(file), (visit("cafe", "alex", "sam", "jo"),)) == []


def test_a_holder_it_names_is_not_asked_to_be_with_themselves() -> None:
    """Alex and Sam are together with each other: a WANT that names both, held by both."""
    file = a_morning(wants=[together("both", {"alex": 10, "sam": 10}, ["alex", "sam"])])
    assert broken(file, best_case(file), (visit("cafe", "alex", "sam"),)) == []
    assert broken(file, best_case(file), (visit("cafe", "sam"),)) == [
        Broken(Constraint.MUST, "cafe", ("alex", "sam"), want="both")
    ]


def test_a_must_not_keeps_the_holder_apart_from_each_person_it_names() -> None:
    file = a_morning(wants=[together("apart", {"jo": -10}, ["alex", "sam"], "day-out")])
    assert broken(file, worst_case(file), (visit("boat", "jo", "sam"),)) == [
        Broken(Constraint.MUST_NOT, "boat", ("sam", "jo"), want="apart")
    ]
    # It stops nobody else: Alex and Sam can be on the boat together without Jo.
    assert broken(file, worst_case(file), (visit("boat", "alex", "sam"),)) == []
    assert broken(file, worst_case(file), (visit("cafe", "alex", "jo"),)) == []


def test_that_an_option_does_not_satisfy_the_want_it_names_can_help() -> None:
    wants = [together("with-sam", {"alex": 10}, ["sam"], "day-out")]
    asked = set(unknowns(a_morning(wants=wants)))
    assert Unknown("does not satisfy", "walk", want="day-out") in asked
    assert Unknown("satisfies", "walk", want="day-out") not in asked
    # Held at 0 by everybody, it asks nothing, and nothing about the day out can help.
    idle = [together("with-sam", {"alex": 0}, ["sam"], "day-out")]
    assert Unknown("does not satisfy", "walk", want="day-out") not in set(
        unknowns(a_morning(wants=idle))
    )


def test_a_person_it_names_comes_along_though_nothing_else_asks_them_to() -> None:
    wants = [DAY_OUT, together("with-sam", {"alex": 10}, ["sam"], "day-out")]
    found = checked(a_morning(wants=wants, locks=[lock("boat", "alex")]))
    assert found.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in found.itinerary] == [("boat", ("alex", "sam"))]


def test_a_lock_elsewhere_rules_out_every_plan() -> None:
    wants = [together("with-sam", {"alex": 10}, ["sam"], "day-out")]
    found = checked(a_morning(wants=wants, locks=[lock("boat", "alex"), lock("cafe", "sam")]))
    assert found.answer is Answer.INFEASIBLE
    assert "with-sam" in found.conflict


def test_the_report_says_what_it_asks() -> None:
    wants = [
        DAY_OUT,
        together("all", {"alex": 10}, ["sam", "jo"], "day-out"),
        together("pair", {"alex": 10, "sam": 10}, ["alex", "sam"]),
        together("apart", {"jo": -10}, ["alex", "sam"], "day-out"),
        together("mixed", {"alex": 10, "jo": -10}, EVERYONE),
    ]
    file = a_morning(wants=wants)
    assert report.record_in_words(file, "all") == (
        "all is a must for alex: to be together with sam and jo in each OPTION that SATISFIES"
        " day-out, all of them in it or none"
    )
    assert report.record_in_words(file, "pair") == (
        "pair is a must for alex and sam: to be together with each other in every OPTION, both"
        " in it or neither"
    )
    assert report.record_in_words(file, "apart") == (
        "apart is a must-not for jo: to take part in no OPTION that SATISFIES day-out with alex"
        " or sam"
    )
    assert report.record_in_words(file, "mixed") == (
        "mixed is a must for alex and a must-not for jo: for alex, to be together with sam and"
        " jo in every OPTION, all of them in it or none; for jo, to take part in no OPTION with"
        " alex or sam"
    )


def test_the_examples_say_what_the_rules_page_says() -> None:
    works = checked(load(story("works")))
    assert works.answer is Answer.FEASIBLE
    assert [step.persons for step in works.itinerary] == [("alex", "sam", "jo")]
    cannot = checked(load(story("cannot-work")))
    assert cannot.answer is Answer.INFEASIBLE
    assert set(cannot.conflict) == {
        "boat-time",
        "boat-length",
        "boat-is-a-big-day-out",
        "lunch-time",
        "together",
        "lock-boat",
        "lock-lunch",
    }
    walk = checked(load(story("depends-on-the-walk")))
    assert walk.answer is Answer.UNDETERMINED
    assert [[needed.unknown for needed in enough] for enough in walk.missing] == [
        [Unknown("does not satisfy", "harbour-walk", want="big-day-out")]
    ]
    apart = checked(load(story("jo-keeps-apart-from-alex")))
    assert apart.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in apart.itinerary] == [
        ("boat-tour", ("alex",)),
        ("afternoon-tour", ("jo",)),
    ]


def test_the_file_refuses_what_it_cannot_mean() -> None:
    def refused(want: Document, *wants: Document) -> str:
        document = trip_document(EVERYONE, ["pier"], [stays("boat", "pier")], [], [])
        document["wants"] = [*wants, want]
        with pytest.raises(FileError) as raised:
            load(document)
        return str(raised.value)

    assert "nobody is not a PERSON in this FILE" in refused(together("t", {"alex": 10}, ["nobody"]))
    assert "no-such-want is not a WANT in this FILE" in refused(
        together("t", {"alex": 10}, ["sam"], "no-such-want")
    )
    assert "no OPTION delivers other" in refused(
        together("t", {"alex": 10}, ["sam"], "other"),
        together("other", {"jo": 10}, ["sam"]),
    )
    # A preference to be together is no part of the format.
    assert refused(together("t", {"alex": "like"}, ["sam"]))  # type: ignore[dict-item]


def a_together_want(rng: Random, file: File, id: str = "together") -> File:
    """The same FILE with a WANT to be together: a must for some PERSONs and a must-not for
    others, naming some PERSONs and a WANT that an OPTION can deliver, or none."""
    persons = [person.id for person in file.persons]
    holders = rng.sample(persons, rng.randrange(1, len(persons) + 1))
    must_nots = tuple(person for person in holders if rng.random() < 0.3)
    musts = tuple(person for person in holders if person not in must_nots)
    named = set(rng.sample(persons, rng.randrange(1, len(persons) + 1)))
    delivered = [want.id for want in file.wants if want.delivered]
    of = rng.choice([None, *delivered, *delivered])
    asks = Together(tuple(person for person in persons if person in named), of)
    want = Want(id, id, musts, must_nots, together=asks)
    return replace(file, wants=(*file.wants, want))


def test_the_solver_finds_what_the_reference_checker_finds() -> None:
    rng = Random(6060)
    seen: set[Answer] = set()
    changed = 0
    for _ in range(150):
        persons = rng.choice([["alex", "sam"], EVERYONE])
        file = random_trip(rng, 0.2, persons, count=rng.choice([2, 3]), with_wants=0.8)
        file = a_together_want(rng, file)
        series = list(answers.reports(file))
        assert list(compiler.reports(file)) == series
        found = series[-1]
        assert isinstance(found, Report)
        seen.add(found.answer)
        without = answers.check(replace(file, wants=file.wants[:-1]))
        changed += (found.answer, found.itinerary) != (without.answer, without.itinerary)
    assert seen == set(Answer)
    # The WANT to be together changes the answer or the plan shown of 48 of the 150 trips.
    assert changed > 30


def test_the_solver_ranks_the_plans_as_trying_every_plan_does() -> None:
    rng = Random(7070)
    ranked = 0
    for _ in range(60):
        file = random_trip(rng, 0, EVERYONE, count=2, with_wants=1)
        file = with_preferences(rng, a_together_want(rng, file))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        ranked += expected is not None
    assert ranked > 20
