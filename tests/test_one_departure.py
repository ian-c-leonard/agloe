"""An OPTION happens once, even when different PERSONs need it to get between stops."""

import pytest

from agloe import answers, compiler, reference
from agloe.file import File
from tests.stories import (
    Document,
    any_time,
    at,
    complete,
    lasts,
    lock,
    moves,
    starts_at,
    stays,
    takes,
    trip,
    way,
    window,
    within,
)
from tests.test_conflict import solves_counted


def launches(
    *,
    by: Document | None = None,
    second: bool = False,
    footpath: bool = False,
    closed: bool = True,
) -> File:
    options = [
        stays("meet", "bank"),
        stays("paint", "yard"),
        stays("fetch", "bank"),
        stays("sing", "yard"),
        moves("launch", "bank", "yard"),
    ]
    facts = [
        starts_at("meet", 8),
        by or starts_at("paint", 9),
        starts_at("fetch", 12),
        starts_at("sing", 13),
        any_time("launch"),
        lasts("launch", "PT10M"),
    ]
    if closed:
        facts.append(complete("bank", "yard"))
    if second:
        options.append(moves("skiff", "bank", "yard"))
        facts.extend([any_time("skiff"), lasts("skiff", "PT15M")])
    if footpath:
        facts.append(takes("walk", "PT25M"))
    return trip(
        ["ada", "ren"],
        ["bank", "yard"],
        options,
        facts,
        [lock("meet", "ada"), lock("paint", "ada"), lock("fetch", "ren"), lock("sing", "ren")],
        ways=[way("walk", "bank", "yard")] if footpath else [],
    )


def test_a_launch_that_each_person_could_take_but_at_different_times(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file = launches()
    world = reference.best_case(file)
    assert not reference.any_works(file, world)
    assert not reference.NoTimeBetween(file, world).apart(0, 1)
    assert not reference.NoTimeBetween(file, world).apart(2, 3)
    solves = solves_counted(monkeypatch)
    assert not compiler.can_work(reference.Remaining(file))
    assert not solves
    assert compiler.check(file) == answers.check(file)


def test_a_shared_departure_or_another_route_can_work() -> None:
    for file in [
        launches(by=within("paint", window(at(9), at(12, 10)))),
        launches(by=any_time("paint")),
        launches(second=True),
        launches(footpath=True),
        launches(closed=False),
    ]:
        world = reference.best_case(file)
        assert reference.any_works(file, world)
        assert reference.needed_rides(file, world, {"ada": {0, 1}, "ren": {2, 3}}) is not None
        assert compiler.can_work(reference.Remaining(file))


def test_a_minute_less_leaves_no_joint_departure() -> None:
    file = launches(by=within("paint", window(at(9), at(12, 9))))
    world = reference.best_case(file)
    assert not reference.any_works(file, world)
    assert reference.needed_rides(file, world, {"ada": {0, 1}, "ren": {2, 3}}) is None


def test_the_only_possible_departure_carries_both_people_at_noon() -> None:
    file = launches(by=within("paint", window(at(9), at(12, 10))))
    world = reference.best_case(file)
    noon = world.terms["fetch"].fixed_start
    assert noon is not None
    # The order of the requests need not be the order of the PERSONs in the FILE.
    rides = reference.needed_rides(file, world, {"ren": {2, 3}, "ada": {0, 1}})
    assert rides == (reference.NeededRide(4, (0, 1), noon, noon),)
    assert compiler.check(file) == answers.check(file)


def test_no_particular_ride_is_required_with_a_choice_of_crossings() -> None:
    for file in [launches(second=True), launches(closed=False), launches(footpath=True)]:
        assert (
            reference.needed_rides(file, reference.best_case(file), {"ada": {0, 1}, "ren": {2, 3}})
            == ()
        )
