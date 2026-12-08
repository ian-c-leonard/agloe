"""A WANT that counts the OPTIONs that SATISFY another WANT, and prefers a number of them near a
best count, give or take as many either side, as "A WANT that counts" says.

Sam and Alex spend a day in town, with three museums and lunch. Sam would rather see two
museums, give or take one: one is too few, and three are too many.
"""

from typing import Any, cast

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import Counts, FileError
from tests.stories import holding, lock, must, ranks, satisfies, wanted
from tests.test_limits import EVERY, a_day, checked

SAM_LIKES = must("museum", likes=["sam"])


def near(id: str, of: str, best: int, spread: int | None = None) -> dict[str, Any]:
    """A WANT that Sam likes: about ``best`` OPTIONs that SATISFY ``of``, give or take
    ``spread`` where it is not None."""
    times: dict[str, int] = {"best": best}
    if spread is not None:
        times["give_or_take"] = spread
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"about": {"of": of, "times": times}},
            "holders": [holding("sam", "like")],
        }
    )


TWO = near("two-museums", "museum", 2, 1)


def refused(*wants: Any) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        a_day(*EVERY, wants=wants)
    return said.value.problems


# The format.


def test_a_want_counts_near_a_best_count() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, TWO))
    _, two = file.wants
    assert two.counts == Counts("museum", None, 2, spread=1)
    assert (two.delivered, two.weighs, two.likes) == (False, True, ("sam",))
    # It delivers the worse of a WANT for more, where two are fine and one too few, and one
    # for fewer, where two are fine and three too many.
    assert two.counts is not None
    assert two.counts.sides == (Counts("museum", True, 2, 1), Counts("museum", False, 2, 3))
    with pytest.raises(ValueError, match="near a count"):
        two.counts.delivers(2)
    # A best count and as many either side: both above nothing. It is a like or at 0.
    for wrong in (near("none", "museum", 0, 1), near("exact", "museum", 2, 0)):
        problems = refused(SAM_LIKES, wrong)
        assert problems and all(problem.startswith("/wants/1") for problem in problems)
    problems = refused(SAM_LIKES, {**TWO, "holders": [holding("sam", 10)]})
    assert problems and all(problem.startswith("/wants/1") for problem in problems)
    assert refused(SAM_LIKES, near("two", "dinner", 2, 1)) == (
        "/wants/1: dinner is not a WANT in this FILE",
    )


def test_a_plan_delivers_by_how_near_the_count_is() -> None:
    wide = near("two-or-so", "museum", 2, 2)
    file = a_day(*EVERY, wants=(SAM_LIKES, TWO, {**wide, "id": "wide"}))
    for museums, two, so in ((0, 0, 0), (1, 0, 5), (2, 10, 10), (3, 0, 5)):
        who = tuple(("sam",) if index < museums else () for index in range(3))
        gives = optimizer.delivered(file, (*who, ("sam",)))
        assert (gives["sam"]["two-museums"], gives["sam"]["wide"]) == (two, so)


def test_a_plan_counts_the_worse_of_what_it_is_sure_of() -> None:
    # Nobody has said whether the science museum or lunch is a museum, and the FILE does not
    # state every OPTION that is. Sam sees the art museum and the science museum: one museum
    # for sure, and two perhaps. One is too few.
    file = a_day(satisfies("art", "museum"), satisfies("history", "museum"), wants=(SAM_LIKES, TWO))
    gives = optimizer.delivered(file, (("sam",), ("sam",), (), ()))
    assert gives["sam"]["two-museums"] == 0
    # With the history museum too, two are sure, and three perhaps: three are too many.
    gives = optimizer.delivered(file, (("sam",), ("sam",), ("sam",), ()))
    assert gives["sam"]["two-museums"] == 0
    # The art and history museums are two for sure, and nothing else might be one.
    gives = optimizer.delivered(file, (("sam",), (), ("sam",), ()))
    assert gives["sam"]["two-museums"] == 10
    # A FACT that nobody has stated could raise it either way.
    assert optimizer.supposable(file) == [
        ("science", "museum", 10),
        ("science", "museum", 0),
        ("lunch", "museum", 10),
        ("lunch", "museum", 0),
    ]


# The OPTIMIZER and the solver.


def test_two_museums_come_first() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, TWO), locks=(ranks("sam", "museum", "two-museums"),))
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    # Two museums deliver all of it, and the first listed come first. A third would be too
    # many, so the plans ranked next have one museum or three.
    assert found.who == (("sam",), ("sam",), (), ())
    assert dict(found.scores) == {"sam": 100}
    assert [dict(each.scores)["sam"] for each in found.next] == [100, 100]
    assert checked(file).answer.value == "FEASIBLE"
    assert report.record_in_words(file, "two-museums") == (
        "two-museums is a like for sam: to take part in about 2 OPTIONs that SATISFY museum,"
        " give or take 1"
    )


def test_the_plan_could_gain_where_exactly_so_many_turn_out_to_count() -> None:
    # Sam is LOCKed into the art museum, the science museum and lunch. Nobody has said whether
    # the science museum or lunch is a museum: exactly one of them would make two.
    file = a_day(
        satisfies("art", "museum"),
        satisfies("history", "museum"),
        wants=(SAM_LIKES, TWO),
        locks=(
            lock("art", "sam"),
            {**lock("science", "sam"), "id": "lock-science"},
            {**lock("lunch", "sam"), "id": "lock-lunch"},
        ),
    )
    found = optimizer.rank(file, 1)
    assert found is not None
    assert compiler.rank(file, 1) == found
    (gain,) = [each for each in found.gains if each.want == "two-museums"]
    assert (gain.options, gain.satisfies, gain.exactly) == (("science", "lunch"), True, 1)
    words = optimizer_report.as_text(file, found)
    assert ", if exactly 1 of science and lunch SATISFIES museum\n" in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    (said,) = [each for each in first["could_gain"] if each["want"] == "two-museums"]
    assert (said["satisfies"], said["exactly"]) == (True, 1)
    # Locked into the art museum alone, both would have to be: each of them.
    alone = a_day(
        satisfies("art", "museum"),
        wants=(SAM_LIKES, near("three", "museum", 3, 2)),
        locks=(
            lock("art", "sam"),
            {**lock("science", "sam"), "id": "lock-science"},
            {**lock("lunch", "sam"), "id": "lock-lunch"},
        ),
    )
    found = optimizer.rank(alone, 1)
    assert found is not None
    assert compiler.rank(alone, 1) == found
    (gain,) = [each for each in found.gains if each.want == "three"]
    assert (gain.satisfies, gain.exactly) == (True, None)


def test_a_best_count_alone_breaks_ties_and_is_not_needless() -> None:
    about = near("two-museums", "museum", 2)
    file = a_day(*EVERY, wants=(SAM_LIKES, about), locks=(ranks("sam", "museum"),))
    _, two = file.wants
    assert (two.weighs, optimizer.no_amounts(file)) == (False, (("two-museums", ("sam",)),))
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    # Every plan with a museum gives Sam 100. Of those, one with two museums comes first: the
    # second museum is not needless, as one museum is further from two.
    assert found.who == (("sam",), ("sam",), (), ())
    assert [each.who for each in found.next] == [
        (("sam",), (), ("sam",), ()),
        ((), ("sam",), ("sam",), ()),
    ]
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: sam has not said, for two-museums, how far from 2 is too few and too many."
        " Until sam does, it weighs nothing against sam's other WANTs, and only breaks ties:"
        " of two plans that come out the same, the one with a number of them nearer 2 comes"
        " first."
    ) in words
    assert report.record_in_words(file, "two-museums") == (
        "two-museums is a like for sam: to take part in about 2 OPTIONs that SATISFY museum"
    )
