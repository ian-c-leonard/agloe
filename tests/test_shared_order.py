"""A single ITINERARY gives the order of all the visits shared by two people."""

from collections.abc import Iterator
from itertools import permutations, product

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from tests.stories import (
    any_time,
    at,
    lasts,
    lock,
    starts_at,
    stays,
    takes,
    trip,
    way,
    window,
    within,
)


def together(size: int) -> File:
    names = [f"stop-{i}" for i in range(size)]
    return trip(
        ["jo", "lee", "pat"],
        ["park"],
        [stays(name, "park") for name in names],
        [fact for name in names for fact in (any_time(name), lasts(name, "PT0S"))],
        [lock(name, "jo", "lee", "pat") for name in names],
    )


def test_try_the_first_order_before_listing_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    file = together(11)
    world = reference.worst_case(file)
    original = reference._orders  # pyright: ignore[reportPrivateUsage]
    count = 0

    def counted(*args: object) -> Iterator[tuple[int, ...]]:
        nonlocal count
        for order in original(*args):  # pyright: ignore[reportArgumentType]
            count += 1
            assert count <= len(file.persons), "The first order already works"
            yield order

    monkeypatch.setattr(reference, "_orders", counted)
    assert reference.any_works(file, world)
    assert count > 0


def test_one_order_for_the_visits_each_pair_shares() -> None:
    file = together(4)
    world = reference.worst_case(file)
    known = reference.Routes(file, world)
    cases: list[list[list[int]]] = [
        [[0, 1, 2], [1, 2, 3], [0, 1, 2]],
        [[0, 1], [2, 3], [0, 1, 2, 3]],
        [[0, 1, 2, 3], [], [0, 1, 2, 3]],
        [[], [], []],
        [],
    ]
    for mine in cases:
        expected = [
            orders
            for orders in product(*(permutations(row) for row in mine))
            if all(
                [i for i in first if i in second] == [i for i in second if i in first]
                for first in orders
                for second in orders
            )
        ]
        actual = reference._party_orders(file, world, mine, known)  # pyright: ignore[reportPrivateUsage]
        assert list(actual) == expected


def test_people_can_share_a_whole_day_even_when_every_visit_takes_no_time() -> None:
    file = together(3)
    world = reference.worst_case(file)
    plans = reference.itineraries(file, world)
    assert [[step.option for step in plan] for plan in plans] == [
        list(order) for order in permutations(["stop-0", "stop-1", "stop-2"])
    ]
    assert answers.check(file) == compiler.check(file)


def test_a_visit_of_unknown_length_can_only_come_last_in_the_worst_case() -> None:
    file = trip(
        ["jo"],
        ["park"],
        [stays("fair", "park"), stays("break", "park")],
        [any_time("fair"), any_time("break"), lasts("break", "PT30M")],
        [lock("fair", "jo"), lock("break", "jo")],
    )
    worst = reference.worst_case(file)
    best = next(reference.best_cases(reference.Remaining(file)))
    assert orders_in(file, worst) == [(1, 0)]
    assert orders_in(file, best) == [(0, 1), (1, 0)]
    assert answers.check(file) == compiler.check(file)


def orders_in(file: File, world: reference.World) -> list[tuple[int, ...]]:
    known = reference.Routes(file, world)
    indexes = list(range(len(file.options)))
    return list(reference._orders(file, world, indexes, known))  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("minute", [0, 1])
def test_windows_settle_an_order_only_when_they_cannot_touch(minute: int) -> None:
    file = trip(
        ["jo"],
        ["park"],
        [stays("late", "park"), stays("early", "park")],
        [
            within("late", window(earliest=at(11, minute)), window(earliest=at(17))),
            within("early", window(ends_by=at(11))),
            lasts("late", "PT0S"),
            lasts("early", "PT0S"),
        ],
        [lock("early", "jo"), lock("late", "jo")],
    )
    expected = [(1, 0)] if minute else [(0, 1), (1, 0)]
    assert orders_in(file, reference.worst_case(file)) == expected
    assert answers.check(file) == compiler.check(file)


@pytest.mark.parametrize("may_run_over", [False, True])
def test_a_last_visit_can_run_over_only_if_an_opening_allows_it(
    monkeypatch: pytest.MonkeyPatch, may_run_over: bool
) -> None:
    windows = [window(ends_by=at(11))]
    if may_run_over:
        windows.append(window(latest=at(13)))
    file = trip(
        ["jo"],
        ["park"],
        [stays("fair", "park")],
        [within("fair", *windows)],
        [lock("fair", "jo")],
    )
    world = reference.worst_case(file)
    assert answers.check(file) == compiler.check(file)
    if not may_run_over:

        def never(*args: object) -> None:
            raise AssertionError("No window can hold the visit in this world")

        monkeypatch.setattr(reference, "_who_takes_part", never)
    assert reference.any_works(file, world) is may_run_over


@pytest.mark.parametrize(
    ("second_place", "hour", "works"),
    [("park", 10, False), ("park", 11, True), ("pier", 11, False)],
)
def test_a_party_cannot_add_a_clashing_visit(
    monkeypatch: pytest.MonkeyPatch, second_place: str, hour: int, works: bool
) -> None:
    file = trip(
        ["jo", "lee"],
        ["park", "pier"],
        [stays("market", "park"), stays("show", second_place)],
        [
            starts_at("market", 10),
            lasts("market", "PT1H"),
            starts_at("show", hour),
            lasts("show", "PT30M"),
            takes("walk", "PT0S"),
        ],
        [lock("market", "jo", "lee")],
        ways=[way("walk", "park", "pier")],
    )
    # Both attend the market. Lee wants to add a show that states no arrival cutoff.
    who = (("jo", "lee"), ("lee",))
    worst = reference.worst_case(file)
    best = next(reference.best_cases(reference.Remaining(file)))
    assert reference.works_with(file, best, who) == (hour == 11)
    assert reference.works_with(file, worst, who) == works

    def never(*args: object) -> None:
        raise AssertionError("Lee's two visits alone prevent this party")

    if not works:
        monkeypatch.setattr(reference, "_orders", never)
        assert not reference.works_with(file, worst, who)
