"""A late arrival can settle a conflict before any unrelated choices need trying."""

from itertools import product

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from agloe.reference import Remaining
from tests.stories import cutoff, lasts, lock, moves, starts_at, stays, trip


def crossing(length: str, rider: str = "jo", coffee: bool = False, reverse: bool = False) -> File:
    first = stays("coffee", "station") if coffee else moves("ferry", "island", "station")
    name = first["id"]
    locks = [lock(name, rider), lock("train", "jo")]
    return trip(
        ["jo", "sam"],
        ["island", "station", "town"],
        [first, moves("train", "station", "town")],
        [
            starts_at(name, 8, 30),
            lasts(name, length),
            starts_at("train", 8, 50),
            cutoff("train", "PT10M"),
            lasts("train", "PT1H"),
        ],
        locks[::-1] if reverse else locks,
    )


def direct(left: Remaining) -> bool:
    return any(reference.any_works(left.file, world) for world in reference.best_cases(left))


def test_a_late_ferry_alone_rules_out_the_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    left = Remaining(crossing("PT11M"))
    assert not direct(left)
    expected = (
        "ferry-time",
        "ferry-length",
        "train-time",
        "train-cutoff",
        "lock-ferry",
        "lock-train",
    )
    assert answers.check(left.file).conflict == expected
    for record in expected:
        smaller = left.without(record)
        assert reference.can_work(smaller) and direct(smaller)

    def unexpected(*args: object) -> bool:
        pytest.fail("No assignment of the other travelers can get Jo there earlier")

    monkeypatch.setattr(reference, "any_works", unexpected)
    assert not reference.can_work(left)


def test_an_instant_stop_can_precede_a_ride_at_the_same_time() -> None:
    file = trip(
        ["jo"],
        ["station", "town"],
        [moves("train", "station", "town"), stays("stamp", "station")],
        [
            starts_at("train", 8, 50),
            lasts("train", "PT1H"),
            starts_at("stamp", 8, 50),
            lasts("stamp", "PT0S"),
            cutoff("stamp", "PT10M"),
        ],
        [lock("train", "jo"), lock("stamp", "jo")],
    )
    left = Remaining(file)
    assert direct(left) and reference.can_work(left) and compiler.can_work(left)


def test_the_ferry_may_be_on_time_or_for_someone_else() -> None:
    for length, rider, coffee, reverse in product(
        ["PT9M", "PT10M", "PT11M"], ["jo", "sam"], [False, True], [False, True]
    ):
        file = crossing(length, rider, coffee, reverse)
        expected = coffee or rider == "sam" or length != "PT11M"
        left = Remaining(file)
        assert direct(left) == reference.can_work(left) == compiler.can_work(left) == expected
        original = answers.check(file, can_work=direct)
        assert original == answers.check(file) == compiler.check(file)
