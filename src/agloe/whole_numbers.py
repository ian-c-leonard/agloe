"""Whether whole numbers can meet a set of linear inequalities, and which ones.

The lengths that a plan chooses are whole seconds, and the CONSTRAINTs on them are linear: a
step starts no earlier than another ends, an OPTION is not over before a time, the time spent
in some OPTIONs adds up to no more than a limit. Where every such statement is about two
times, a difference, the shortest paths between the times answer it. Where one adds up
several lengths, they do not, and nor does a search over real numbers: the real numbers can
meet "two equal lengths add up to 7" and whole numbers cannot.

This is the Omega test (William Pugh, "The Omega test: a fast and practical integer
programming algorithm for dependence analysis", 1991). It decides whether whole numbers meet a
set of linear equalities and inequalities with whole coefficients, and it is exact: it never
says that they can where they cannot, or the other way round. It takes the variables out one
at a time, as Fourier and Motzkin did for real numbers. Where that is not exact for whole
numbers, it looks at the "dark shadow", in which a whole number is sure to fit, and then at
the few "splinters" that the dark shadow leaves out.

A statement here is a mapping of each variable to its coefficient, and a constant: it says
that the coefficients times the variables, added up with the constant, are at least 0, or,
for an equality, are 0.
"""

from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from itertools import count
from math import gcd
from typing import cast

type Var = Hashable
type Linear[V: Hashable] = tuple[Mapping[V, int], int]
"""A linear expression: each variable's coefficient, and a constant."""

_fresh = count()


@dataclass(frozen=True)
class _Stand:
    """A variable that the method brings in to take an equality apart: see ``_equality``."""

    number: int


def solve[V: Hashable](
    at_least: Iterable[Linear[V]], equal: Iterable[Linear[V]] = ()
) -> dict[V, int] | None:
    """Whole numbers that meet every statement, or None where none do.

    Each statement of ``at_least`` says that its expression is at least 0, and each of
    ``equal`` that its expression is 0. The answer gives a value to each variable that a
    statement names with a coefficient other than 0, and they meet every statement.
    """
    inequalities: list[_Statement] = [
        ({name: each for name, each in coefficients.items()}, constant)
        for coefficients, constant in at_least
    ]
    equalities: list[_Statement] = [
        ({name: each for name, each in coefficients.items()}, constant)
        for coefficients, constant in equal
    ]
    found = _solve(inequalities, equalities)
    if found is None:
        return None
    named = {
        variable
        for coefficients, _ in (*inequalities, *equalities)
        for variable, coefficient in coefficients.items()
        if coefficient
    }
    return {cast("V", variable): found.get(variable, 0) for variable in named}


def least[V: Hashable](
    variable: V, at_least: Iterable[Linear[V]], equal: Iterable[Linear[V]] = (), floor: int = 0
) -> int | None:
    """The least whole value of ``variable`` among the whole numbers that meet every
    statement, or None where none do. ``floor`` is a value that it cannot be below: the
    statements have to hold it there, as a length is no less than 0."""
    inequalities = list(at_least)
    equalities = list(equal)
    found = solve(inequalities, equalities)
    if found is None:
        return None
    low, high = floor, found.get(variable, floor)
    # The least value lies from ``low`` to ``high``: ``high`` is one that works.
    while low < high:
        middle = (low + high) // 2
        bounded: Linear[V] = ({variable: -1}, middle)
        if solve([*inequalities, bounded], equalities) is None:
            low = middle + 1
        else:
            high = middle
    return high


type _Statement = tuple[dict[Var, int], int]


def _normal(coefficients: dict[Var, int], constant: int, equality: bool) -> _Statement | bool:
    """A statement with no coefficient of 0 and no common factor, or True where it always
    holds, False where it never does. An inequality keeps the whole numbers that meet it: its
    constant is rounded down."""
    kept = {variable: each for variable, each in coefficients.items() if each}
    if not kept:
        return constant == 0 if equality else constant >= 0
    factor = 0
    for each in kept.values():
        factor = gcd(factor, each)
    if equality:
        if constant % factor:
            return False
        return {variable: each // factor for variable, each in kept.items()}, constant // factor
    return {variable: each // factor for variable, each in kept.items()}, constant // factor


def _substitute(statement: _Statement, variable: Var, by: _Statement) -> _Statement:
    """The statement with ``variable`` replaced by the expression ``by``."""
    coefficients, constant = statement
    times = coefficients.get(variable, 0)
    if not times:
        return statement
    out = {name: each for name, each in coefficients.items() if name != variable}
    for name, each in by[0].items():
        out[name] = out.get(name, 0) + times * each
    return out, constant + times * by[1]


def _value(expression: _Statement, values: Mapping[Var, int]) -> int:
    coefficients, constant = expression
    return constant + sum(each * values.get(name, 0) for name, each in coefficients.items())


def _solve(inequalities: list[_Statement], equalities: list[_Statement]) -> dict[Var, int] | None:
    normal_equalities: list[_Statement] = []
    for coefficients, constant in equalities:
        found = _normal(coefficients, constant, True)
        if found is False:
            return None
        if found is not True:
            normal_equalities.append(found)
    normal: list[_Statement] = []
    for coefficients, constant in inequalities:
        found = _normal(coefficients, constant, False)
        if found is False:
            return None
        if found is not True:
            normal.append(found)
    if normal_equalities:
        return _equality(normal, normal_equalities)
    return _inequalities(normal)


def _equality(
    inequalities: list[_Statement], equalities: list[_Statement]
) -> dict[Var, int] | None:
    """Take the first equality apart: solve it for a variable with coefficient 1 or -1, or,
    where none has, bring in a variable that makes the coefficients smaller, as Pugh does."""
    (coefficients, constant), rest = equalities[0], equalities[1:]
    unit = next((name for name, each in coefficients.items() if abs(each) == 1), None)
    if unit is not None:
        sign = coefficients[unit]
        # sign * unit + others + constant = 0, so unit = -sign * (others + constant).
        others = {name: -sign * each for name, each in coefficients.items() if name != unit}
        by = (others, -sign * constant)
        found = _solve(
            [_substitute(each, unit, by) for each in inequalities],
            [_substitute(each, unit, by) for each in rest],
        )
        if found is None:
            return None
        found[unit] = _value(by, found)
        return found
    # No coefficient of 1: Pugh's symmetric remainder. Take the variable with the smallest
    # coefficient, k, and m one more than its size. A new whole number, sigma, has
    # m * sigma = sum of each coefficient's remainder by m times its variable, with the
    # constant's. The remainder of k's coefficient is -sign(k), so k follows from sigma and the
    # rest, and putting that into the equality makes its coefficients smaller.
    smallest = min(coefficients, key=lambda name: abs(coefficients[name]))
    sign = 1 if coefficients[smallest] > 0 else -1
    modulus = abs(coefficients[smallest]) + 1

    def remainder(number: int) -> int:
        return number - modulus * ((2 * number + modulus) // (2 * modulus))

    stand = _Stand(next(_fresh))
    # -sign * smallest = modulus * stand - sum of the others' remainders - remainder(constant)
    others = {
        name: sign * remainder(each) for name, each in coefficients.items() if name != smallest
    }
    others[stand] = -sign * modulus
    by = (others, sign * remainder(constant))
    found = _solve(
        [_substitute(each, smallest, by) for each in inequalities],
        [_substitute(each, smallest, by) for each in equalities],
    )
    if found is None:
        return None
    found[smallest] = _value(by, found)
    return found


def _tightest(inequalities: list[_Statement]) -> list[_Statement] | None:
    """The same inequalities with each set of coefficients once, at its tightest constant.
    None where two of them cannot both hold."""
    best: dict[tuple[tuple[Var, int], ...], tuple[dict[Var, int], int]] = {}
    for coefficients, constant in inequalities:
        key = tuple(sorted(coefficients.items(), key=lambda item: repr(item[0])))
        held = best.get(key)
        if held is None or constant < held[1]:
            best[key] = (coefficients, constant)
    for key, (_, constant) in best.items():
        opposite = tuple((name, -each) for name, each in key)
        other = best.get(opposite)
        if other is not None and constant + other[1] < 0:
            return None
    return list(best.values())


def _inequalities(inequalities: list[_Statement]) -> dict[Var, int] | None:
    tight = _tightest(inequalities)
    if tight is None:
        return None
    # A statement and its opposite with constants that add up to 0 make an equality.
    keys = {
        tuple(sorted(coefficients.items(), key=lambda item: repr(item[0]))): constant
        for coefficients, constant in tight
    }
    for coefficients, constant in tight:
        opposite = tuple(
            sorted(
                ((name, -each) for name, each in coefficients.items()),
                key=lambda item: repr(item[0]),
            )
        )
        if keys.get(opposite) == -constant:
            rest = [
                each
                for each in tight
                if each[0] != coefficients
                and each[0] != {name: -value for name, value in coefficients.items()}
            ]
            return _equality(rest, [(coefficients, constant)])
    variables: dict[Var, tuple[int, int, bool, bool]] = {}
    for coefficients, _ in tight:
        for name, each in coefficients.items():
            lower, upper, unit_lower, unit_upper = variables.get(name, (0, 0, True, True))
            if each > 0:
                variables[name] = (lower + 1, upper, unit_lower and each == 1, unit_upper)
            else:
                variables[name] = (lower, upper + 1, unit_lower, unit_upper and each == -1)
    if not variables:
        return {}
    # A variable with no bound on one side can always be put far enough out: its statements
    # say nothing about the others.
    loose = next(
        (name for name, (lower, upper, _, _) in variables.items() if not lower or not upper),
        None,
    )
    if loose is not None:
        mine = [each for each in tight if loose in each[0]]
        found = _inequalities([each for each in tight if loose not in each[0]])
        if found is None:
            return None
        found[loose] = _within(loose, mine, found)
        return found
    exact = [
        name
        for name, (_, _, unit_lower, unit_upper) in variables.items()
        if unit_lower or unit_upper
    ]
    pool = exact or list(variables)
    chosen = min(
        pool,
        key=lambda name: (variables[name][0] * variables[name][1], repr(name)),
    )
    lowers = [each for each in tight if each[0].get(chosen, 0) > 0]
    uppers = [each for each in tight if each[0].get(chosen, 0) < 0]
    others = [each for each in tight if chosen not in each[0]]

    def shadow(dark: bool) -> list[_Statement]:
        out = list(others)
        for low_coefficients, low_constant in lowers:
            a = low_coefficients[chosen]
            for high_coefficients, high_constant in uppers:
                b = -high_coefficients[chosen]
                # a * x >= -(low rest) and b * x <= high rest, so
                # a * (high rest) - b * (-(low rest)) >= 0, and in the dark shadow at
                # least (a - 1) * (b - 1).
                combined: dict[Var, int] = {}
                for name, each in low_coefficients.items():
                    if name != chosen:
                        combined[name] = combined.get(name, 0) + b * each
                for name, each in high_coefficients.items():
                    if name != chosen:
                        combined[name] = combined.get(name, 0) + a * each
                constant = b * low_constant + a * high_constant
                if dark:
                    constant -= (a - 1) * (b - 1)
                out.append((combined, constant))
        return out

    mine = [*lowers, *uppers]
    if chosen in exact:
        found = _solve(shadow(False), [])
        if found is None:
            return None
        found[chosen] = _within(chosen, mine, found)
        return found
    if _solve(shadow(False), []) is None:
        return None
    found = _solve(shadow(True), [])
    if found is not None:
        found[chosen] = _within(chosen, mine, found)
        return found
    # The splinters: where the dark shadow holds no whole number, one lies close to a lower
    # bound, within as many steps as Pugh's bound gives.
    largest = max(-each[0][chosen] for each in uppers)
    for low_coefficients, low_constant in lowers:
        a = low_coefficients[chosen]
        for step in range(((largest * a - largest - a) // largest) + 1):
            found = _solve(tight, [(low_coefficients, low_constant - step)])
            if found is not None:
                return found
    return None


def _within(variable: Var, statements: list[_Statement], values: Mapping[Var, int]) -> int:
    """The least whole value of ``variable`` that meets each statement with the other
    variables at ``values``, or the most where nothing holds it from below, or 0 where
    nothing holds it at all."""
    low: int | None = None
    high: int | None = None
    for coefficients, constant in statements:
        each = coefficients[variable]
        rest = _value(
            ({name: v for name, v in coefficients.items() if name != variable}, constant), values
        )
        if each > 0:
            bound = -(rest // each)  # each * x >= -rest
            low = bound if low is None else max(low, bound)
        else:
            bound = rest // -each  # -each * x <= rest
            high = bound if high is None else min(high, bound)
    if low is not None:
        return low
    if high is not None:
        return high
    return 0
