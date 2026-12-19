"""The time to get out of one PLACE can rule out a stop at another."""

from itertools import product

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from agloe.reference import Remaining
from tests.stories import (
    at,
    complete,
    cutoff,
    lasts,
    lock,
    moves,
    starts_at,
    stays,
    takes,
    trip,
    way,
    way_between,
)
from tests.test_fixed_arrival import direct


def evening(
    length: str = "PT101M",
    closes: int = 46,
    other: str = "",
    reverse: bool = False,
) -> File:
    listed = complete("cinema", "desk")
    listed["complete"]["leaving"] = {"earliest": at(17, 40), "latest": at(17, closes)}
    locks = [lock("film", "jo"), lock("dinner", "jo")]
    places = ["cinema", "desk"]
    options = [stays("film", "cinema"), stays("dinner", "desk")]
    ways = [way("passage", "cinema", "desk")]
    facts = [
        starts_at("film", 16),
        lasts("film", length),
        starts_at("dinner", 18),
        lasts("dinner", "PT1H"),
        cutoff("dinner", "PT15M"),
        takes("passage", "PT5M"),
        listed,
    ]
    if other == "return":
        ways.append(way_between("stairs", "desk", "cinema"))
        facts.append(takes("stairs", "PT4M"))
    if other == "lift":
        options.append(moves("ride", "cinema", "desk"))
        facts.extend([starts_at("ride", 17, 41), lasts("ride", "PT4M")])
    if other == "through":
        places.append("lobby")
    return trip(["jo"], places, options, facts, locks[::-1] if reverse else locks, ways)


def test_no_time_even_to_leave_the_cinema(monkeypatch: pytest.MonkeyPatch) -> None:
    left = Remaining(evening())
    assert not direct(left)
    report = answers.check(left.file, can_work=direct)
    assert report == answers.check(left.file) == compiler.check(left.file)
    assert len(report.conflict) == 8
    for record in report.conflict:
        smaller = left.without(record)
        assert direct(smaller) and reference.can_work(smaller)

    def unexpected(*args: object) -> bool:
        pytest.fail("Even the first movement would take too long")

    monkeypatch.setattr(reference, "any_works", unexpected)
    assert not reference.can_work(left)


def test_a_shorter_film_or_another_exit_can_save_the_table() -> None:
    for length, closes, other, reverse in product(
        ["PT100M", "PT101M"], [44, 45], ["", "return", "lift", "through"], [False, True]
    ):
        left = Remaining(evening(length, closes, other, reverse))
        possible = length == "PT100M" or closes < 45 or bool(other)
        assert direct(left) == reference.can_work(left) == compiler.can_work(left) == possible
