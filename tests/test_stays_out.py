"""A PERSON of whom the TRIP asks nothing takes part in nothing: the search leaves them out."""

from collections.abc import Sequence
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from agloe.reference import best_case, stays_out, worst_case
from tests.stories import (
    can,
    cutoff,
    ends_at,
    has_object,
    lasts,
    lock,
    must,
    must_not,
    requires,
    satisfies,
    starts_at,
    stays,
    trip,
)
from tests.test_cross_check import possible_world, random_trip


def a_morning(*more: Any, wants: Sequence[Any] = (), decisions: Sequence[Any] = ()) -> File:
    """A visit for Alex and Sam, and lunch for Alex. No LOCK names Jo."""
    facts = [starts_at("visit", 10), lasts("visit", "PT1H"), cutoff("visit", "PT0S")]
    facts += [starts_at("lunch", 12), lasts("lunch", "PT1H"), cutoff("lunch", "PT0S"), *more]
    return trip(
        ["alex", "sam", "jo"],
        ["tower"],
        [stays("visit", "tower"), stays("lunch", "tower")],
        list(facts),
        [lock("visit", "alex", "sam"), lock("lunch", "alex"), *decisions],
        wants=list(wants),
    )


def test_a_person_stays_out_where_no_lock_names_them_and_no_want_is_a_must_for_them() -> None:
    assert stays_out(a_morning()) == {"jo"}
    # A must-not asks them to stay away from something, and they do by staying out.
    never = a_morning(satisfies("lunch", "a-meal"), wants=(must_not("a-meal", "jo"),))
    assert stays_out(never) == {"jo"}
    # A must is something the TRIP asks of them, and so is the PLACE where they end.
    meal = a_morning(satisfies("lunch", "a-meal"), wants=(must("a-meal", "jo"),))
    assert stays_out(meal) == set()
    assert stays_out(a_morning(wants=(ends_at("tower", "jo"),))) == set()
    another = {"id": "jo-too", "lock": "lunch", "persons": ["jo"]}
    assert stays_out(a_morning(decisions=(another,))) == set()


def test_nobody_stays_out_of_a_file_with_a_capability_or_an_object() -> None:
    """Jo might drive for the others, or bring them something."""
    facts = [starts_at("visit", 10), lasts("visit", "PT1H"), cutoff("visit", "PT0S")]
    people, places, options = ["alex", "jo"], ["tower"], [stays("visit", "tower")]
    locks = [lock("visit", "alex")]
    driving = [*facts, requires("visit", "driving"), can("jo", "driving")]
    with_a_driver = trip(people, places, options, driving, locks, capabilities=["driving"])
    assert stays_out(with_a_driver) == set()
    found = answers.check(with_a_driver)
    assert [step.persons for step in found.itinerary] == [("alex", "jo")]
    with_a_bag = trip(
        people, places, options, [*facts, has_object("jo", "bag")], locks, objects=["bag"]
    )
    assert stays_out(with_a_bag) == set()


ASKED: list[File] = []


def nobody(file: File) -> frozenset[str]:
    """The search as it is with nobody left out. It notes that it was asked."""
    ASKED.append(file)
    return frozenset()


def test_leaving_them_out_changes_no_plan_and_no_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Many small TRIPs with three PERSONs, each in three worlds, searched both ways.

    The slow way puts every PERSON in every choice of who takes part.
    """
    rng = Random(20261128)
    trips = [
        random_trip(
            rng,
            0.2,
            persons=["alex", "sam", "jo"],
            with_ways=0.5,
            with_wants=0.6,
            must_nots=0.3,
            whole_sets=0.5,
            with_times=0.3,
            with_ends=0.3,
            with_rights=0.4 if number % 2 else 0,
        )
        for number in range(120)
    ]
    cases = [
        (file, world)
        for file in trips
        for world in (worst_case(file), best_case(file), possible_world(rng, file))
    ]
    quick = [
        (
            reference.itineraries(file, world),
            reference.first_shown(file, world),
            reference.any_works(file, world),
        )
        for file, world in cases
    ]
    with monkeypatch.context() as slow:
        slow.setattr(reference, "stays_out", nobody)
        slowly = [
            (
                reference.itineraries(file, world),
                reference.first_shown(file, world),
                reference.any_works(file, world),
            )
            for file, world in cases
        ]
    assert quick == slowly
    assert ASKED  # the slow way did run
    # The TRIPs do have PERSONs who stay out, plans that work and plans that do not.
    assert sum(bool(stays_out(file)) for file in trips) > 20
    with_one = [
        works for (file, _), (_, _, works) in zip(cases, quick, strict=True) if stays_out(file)
    ]
    assert sum(with_one) > 10 and with_one.count(False) > 10


def test_the_reports_are_the_same_as_the_compilers_with_a_person_who_stays_out() -> None:
    rng = Random(7)
    for _ in range(40):
        file = random_trip(rng, 0.15, persons=["alex", "sam", "jo"], with_wants=0.5, with_ways=0.4)
        assert compiler.check(file) == answers.check(file)


def test_no_choice_of_who_takes_part_holds_a_person_who_stays_out() -> None:
    file = a_morning()
    choices = list(reference._who_takes_part(file, worst_case(file)))  # pyright: ignore[reportPrivateUsage]
    # Sam can be at lunch or not: two choices. Jo is in neither OPTION in both.
    assert choices == [
        (("alex", "sam"), ("alex",)),
        (("alex", "sam"), ("alex", "sam")),
    ]
