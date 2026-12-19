"""Can a change in who gets in settle the question without another search?"""

from itertools import product

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from agloe.reference import Unknown, with_these_at_best
from tests.stories import (
    Document,
    cutoff,
    lasts,
    must,
    needs_right,
    satisfies,
    starts_at,
    stays,
    trip,
)


def visits(*, tickets: bool = False) -> File:
    """Two sittings of the workshop and two screenings. Everyone wants one of each."""
    people = ["sam", "jo"] if tickets else ["sam"]
    options: list[Document] = []
    facts: list[Document] = []
    for visit, hour in (("film", 18), ("press", 14)):
        for room in ("hall", "club"):
            which = f"{visit}-{room}"
            options.append(stays(which, "square"))
            facts.extend(
                [
                    starts_at(which, hour),
                    lasts(which, "PT1H"),
                    cutoff(which, "PT0S"),
                    satisfies(which, visit),
                ]
            )
            if tickets:
                facts.append(needs_right(which))
    return trip(
        people,
        ["square"],
        options,
        facts,
        [],
        wants=[must("film", *people), must("press", *people)],
        rights=True,
    )


def test_check_each_pair_of_open_doors_without_building_a_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = visits()
    expected = answers.check(file)
    assert compiler.check(file) == expected
    pairs = list(product(("film-hall", "film-club"), ("press-hall", "press-club")))
    assert [tuple(m.unknown.option for m in case) for case in expected.missing] == pairs

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("built a solver model for a pair that already passes the rules")

    asking = compiler._Asking()  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(compiler, "_Search", unexpected)
    for pair in pairs:
        world = with_these_at_best(file, [Unknown("needs no right", door) for door in pair])
        assert asking.works(file, world)


def test_two_people_can_have_different_tickets() -> None:
    file = visits(tickets=True)
    seats = [
        Unknown("another right", f"{visit}-{room}", person=person)
        for visit in ("film", "press")
        for person, room in (("sam", "club"), ("jo", "hall"))
    ]
    either_film = Unknown("another right", "film-hall", person="sam")
    asking = compiler._Asking()  # pyright: ignore[reportPrivateUsage]
    for tickets, expected in [
        (seats, True),
        (seats[:-1], False),  # Jo has no place at the press.
        ([*seats, either_film], True),  # Sam cannot see both screenings. The search picks one.
    ]:
        world = with_these_at_best(file, tickets)
        assert asking.works(file, world) == reference.any_works(file, world) == expected
