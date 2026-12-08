"""The exact method for whole numbers that meet linear inequalities: it agrees with trying every
whole number in a box, on random statements, and gives values that meet them."""

import random
from itertools import product

import pytest

from agloe.whole_numbers import Linear, least, solve


def meets(values: dict[str, int], at_least: list[Linear[str]], equal: list[Linear[str]]) -> bool:
    def value(statement: Linear[str]) -> int:
        coefficients, constant = statement
        return constant + sum(each * values[name] for name, each in coefficients.items())

    return all(value(each) >= 0 for each in at_least) and all(value(each) == 0 for each in equal)


def test_real_numbers_meet_what_whole_numbers_cannot() -> None:
    """Two equal lengths cannot add up to 7 seconds, and they can add up to 8."""
    assert solve([], [({"x": 2, "y": 2}, -7)]) is None
    same: list[Linear[str]] = [({"x": 1, "y": -1}, 0), ({"x": -1, "y": 1}, 0)]
    assert solve([({"x": 1, "y": 1}, -7), ({"x": -1, "y": -1}, 7), *same]) is None
    assert solve([({"x": 1, "y": 1}, -8), ({"x": -1, "y": -1}, 8), *same]) == {"x": 4, "y": 4}


def test_pughs_example_has_a_real_answer_and_no_whole_one() -> None:
    """27 <= 11x + 13y <= 45 and -10 <= 7x - 9y <= 4, from Pugh's paper: the dark shadow holds
    no whole number and nor does any splinter."""
    statements: list[Linear[str]] = [
        ({"x": 11, "y": 13}, -27),
        ({"x": -11, "y": -13}, 45),
        ({"x": 7, "y": -9}, 10),
        ({"x": -7, "y": 9}, 4),
    ]
    assert solve(statements) is None


def test_an_equality_with_no_coefficient_of_one() -> None:
    """6x + 10y = 14 has whole answers, such as x = 4, y = -1; 6x + 10y = 7 has none."""
    found = solve([], [({"x": 6, "y": 10}, -14)])
    assert found is not None
    assert 6 * found["x"] + 10 * found["y"] == 14
    assert solve([], [({"x": 6, "y": 10}, -7)]) is None


def test_the_least_value() -> None:
    # x + y >= 7, y <= 3, x and y at least 0: x is at least 4.
    statements: list[Linear[str]] = [
        ({"x": 1, "y": 1}, -7),
        ({"y": -1}, 3),
        ({"x": 1}, 0),
        ({"y": 1}, 0),
    ]
    assert least("x", statements) == 4
    assert least("x", [*statements, ({"x": -1}, 3)]) is None


def random_statements(seed: int) -> tuple[list[str], list[Linear[str]], list[Linear[str]], int]:
    chance = random.Random(seed)
    names = [f"x{number}" for number in range(chance.choice([1, 2, 3]))]
    box = 4
    at_least: list[Linear[str]] = []
    for name in names:
        at_least += [({name: 1}, box), ({name: -1}, box)]
    for _ in range(chance.randint(1, 5)):
        coefficients = {name: chance.randint(-7, 7) for name in names if chance.random() < 0.7}
        at_least.append((coefficients, chance.randint(-20, 20)))
    equal: list[Linear[str]] = []
    if chance.random() < 0.3:
        coefficients = {name: chance.randint(-9, 9) for name in names if chance.random() < 0.8}
        equal.append((coefficients, chance.randint(-9, 9)))
    return names, at_least, equal, box


@pytest.mark.parametrize("seed", range(300))
def test_it_agrees_with_trying_every_whole_number(seed: int) -> None:
    names, at_least, equal, box = random_statements(seed)
    every = [
        dict(zip(names, values, strict=True))
        for values in product(range(-box, box + 1), repeat=len(names))
        if meets(dict(zip(names, values, strict=True)), at_least, equal)
    ]
    found = solve(at_least, equal)
    assert (found is None) == (not every)
    if found is not None:
        assert meets({name: found.get(name, 0) for name in names}, at_least, equal)
        assert least(names[0], at_least, equal, floor=-box) == min(each[names[0]] for each in every)
