"""The FILE can list a day's appointments in the order the messages arrived."""

from collections.abc import Sequence
from itertools import pairwise, permutations

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from tests.stories import Document, any_time, lasts, lock, starts_at, stays, takes, trip, way


def visits(hours: Sequence[int | None], *, one_way: bool = False) -> File:
    names = [f"visit-{i}" for i in range(len(hours))]
    places = ["a", "b"] if one_way else ["a"]
    facts: list[Document] = []
    for name, hour in zip(names, hours, strict=True):
        facts.append(starts_at(name, hour) if hour is not None else any_time(name))
        facts.append(lasts(name, "PT0S"))
    if one_way:
        facts.append(takes("cross", "PT10M"))
    return trip(
        ["jo"],
        places,
        [stays(name, places[i % len(places)]) for i, name in enumerate(names)],
        facts,
        [lock(name, "jo") for name in names],
        ways=[way("cross", "a", "b")] if one_way else [],
    )


def orders(file: File, indexes: list[int]) -> list[tuple[int, ...]]:
    world = reference.worst_case(file)
    paths = reference.Routes(file, world)
    return list(reference._orders(file, world, indexes, paths))  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("one_way", [False, True])
def test_keep_the_file_order_among_all_possible_orders(one_way: bool) -> None:
    for hours in (
        [12, None, 9, 12, None],
        [None, None, 9, None, None],
        [11, 11, 11, 11, 11],
        [None, 10, 9, 10, 9],
        [12, 10, 8, 7, 6],
    ):
        file = visits(hours, one_way=one_way)
        for indexes in ([], [2], [2, 0, 3], [0, 1, 2, 3, 4]):
            expected: list[tuple[int, ...]] = []
            for order in permutations(indexes):
                fixed = [hour for i in order if (hour := hours[i]) is not None]
                if fixed != sorted(fixed):
                    continue
                if one_way and any(a % 2 > b % 2 for a, b in pairwise(order)):
                    continue
                expected.append(order)
            assert orders(file, indexes) == expected
        assert answers.check(file) == compiler.check(file)


def test_a_full_day_needs_only_one_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """Eleven visits in reverse order have nearly forty million permutations."""
    file = visits(list(range(18, 7, -1)))

    def limited(*args: object) -> object:
        raise AssertionError("The start times settle the order")

    with monkeypatch.context() as patch:
        patch.setattr(reference, "permutations", limited)
        assert orders(file, list(range(11))) == [tuple(reversed(range(11)))]
    found = answers.check(file)
    assert found == compiler.check(file)
    assert [s.option for s in found.itinerary] == [o.id for o in reversed(file.options)]
