"""A WANT that counts the OPTIONs that SATISFY another WANT, and prefers more of them or fewer.

Sam and Alex spend a day in town, with three museums and lunch. Sam would rather see more
museums: one is too few, and three are fine. A FILE could say before that Sam likes a museum,
and then the best one counted, once.
"""

from typing import Any, cast

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import Counts, FileError
from tests.stories import every, holding, lock, must, ranks, satisfies, wanted
from tests.test_limits import EVERY, a_day, checked

SAM_LIKES = must("museum", likes=["sam"])


def counting(
    id: str,
    of: str,
    *holders: tuple[str, int | str],
    more: bool = True,
    fine: int = 3,
    too: int = 1,
) -> dict[str, Any]:
    """A WANT that counts the OPTIONs that SATISFY ``of``: more of them, where ``fine`` are
    fine and ``too`` too few, or fewer, where ``too`` are too many."""
    asks = {"of": of, "times": {"fine": fine, "too_little" if more else "too_much": too}}
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"more" if more else "less": asks},
            "holders": [holding(person, degree) for person, degree in holders],
        }
    )


MORE = counting("many-museums", "museum", ("sam", "like"))
FEWER = counting("few-museums", "museum", ("alex", "like"), more=False, fine=1, too=3)


def refused(*wants: Any) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        a_day(*EVERY, wants=wants)
    return said.value.problems


# The format.


def test_a_want_counts_the_options_that_satisfy_another() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE, FEWER))
    _, many, few = file.wants
    more, fewer = many.counts, few.counts
    assert (more, fewer) == (Counts("museum", True, 3, 1), Counts("museum", False, 1, 3))
    assert more is not None and fewer is not None
    # It is about the whole ITINERARY, and it weighs against Sam's other WANTs.
    assert (many.delivered, many.weighs, many.likes) == (False, True, ("sam",))
    # Of more, nothing at too few or fewer, and 10 at fine or more. Of fewer, the other way.
    assert [more.delivers(count) for count in range(5)] == [0, 0, 5, 10, 10]
    assert [fewer.delivers(count) for count in range(5)] == [10, 10, 5, 0, 0]
    assert Counts("museum", True, 4, 1).delivers(2) * 3 == 10


def test_a_want_that_counts_says_which_way_and_counts_a_want_an_option_delivers() -> None:
    assert refused(SAM_LIKES, counting("many", "museum", ("sam", "like"), fine=1, too=1)) == (
        "/wants/1: the count that is fine is not more than what is too little",
    )
    fewer = counting("few", "museum", ("sam", "like"), more=False, fine=3, too=2)
    assert refused(SAM_LIKES, fewer) == (
        "/wants/1: the count that is fine is not fewer than what is too much",
    )
    # It counts a WANT of the FILE that an OPTION can deliver.
    assert refused(SAM_LIKES, MORE, counting("more-more", "many-museums", ("sam", "like"))) == (
        "/wants/2: no OPTION delivers many-museums",
    )
    assert refused(SAM_LIKES, counting("many", "dinner", ("sam", "like"))) == (
        "/wants/1: dinner is not a WANT in this FILE",
    )
    # It is a like or at 0 for each holder.
    problems = refused(SAM_LIKES, counting("many", "museum", ("sam", 10)))
    assert problems and all(problem.startswith("/wants/1") for problem in problems)


# What a plan delivers.


def test_a_plan_delivers_by_how_many_options_it_counts() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE, FEWER))
    # Each museum delivers a museum at 10. Lunch delivers none.
    for museums, more, fewer in ((0, 0, 10), (1, 0, 10), (2, 5, 5), (3, 10, 0)):
        who = tuple(("sam", "alex") if index < museums else () for index in range(3))
        gives = optimizer.delivered(file, (*who, ("sam", "alex")))
        assert (gives["sam"]["many-museums"], gives["alex"]["few-museums"]) == (more, fewer)
        assert gives["sam"]["museum"] == (10 if museums else 0)


def test_a_plan_counts_what_it_is_sure_of() -> None:
    # Nobody has said whether the science museum or lunch is a museum, and the FILE does not
    # state every OPTION that is.
    file = a_day(
        satisfies("art", "museum"), satisfies("history", "museum"), wants=(SAM_LIKES, MORE, FEWER)
    )
    everybody = ("sam", "alex")
    gives = optimizer.delivered(file, (everybody, everybody, (), ()))
    # More counts only the art museum: one is too few. Fewer counts both: two of three.
    assert (gives["sam"]["many-museums"], gives["alex"]["few-museums"]) == (0, 5)
    gives = optimizer.delivered(file, ((), (), (), everybody))
    assert (gives["sam"]["many-museums"], gives["alex"]["few-museums"]) == (0, 10)
    # A FACT that nobody has stated could raise either: one at 10 that the science museum or
    # lunch is a museum, for more, and one at 0, for fewer.
    found = optimizer.supposable(file)
    assert found == [
        ("science", "museum", 10),
        ("science", "museum", 0),
        ("lunch", "museum", 10),
        ("lunch", "museum", 0),
    ]
    # Where the FILE states every OPTION that is a museum, an OPTION that no FACT names is not.
    closed = a_day(
        satisfies("art", "museum"),
        satisfies("history", "museum"),
        *EVERY[-1:],
        wants=(SAM_LIKES, MORE, FEWER),
    )
    gives = optimizer.delivered(closed, (everybody, everybody, (), everybody))
    assert (gives["sam"]["many-museums"], gives["alex"]["few-museums"]) == (0, 10)
    assert optimizer.supposable(closed) == []


# The OPTIMIZER.


def test_a_second_museum_counts_for_being_a_second() -> None:
    sam_ranks = ranks("sam", "museum", "many-museums")
    once = a_day(*EVERY, wants=(SAM_LIKES,), locks=(ranks("sam", "museum"),))
    found = optimizer.rank(once, 2)
    assert found is not None
    assert compiler.rank(once, 2) == found
    # A museum counts once, so one is enough, and the first listed comes first.
    assert found.who == (("sam",), (), (), ())
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE), locks=(sam_ranks,))
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    assert found.who == (("sam",), ("sam",), ("sam",), ())
    assert dict(found.scores) == {"sam": 100}
    # The plans ranked next have two museums, and deliver half of it.
    assert [each.who for each in found.next] == [
        (("sam",), ("sam",), (), ()),
        (("sam",), (), ("sam",), ()),
    ]


def test_fewer_can_rule_out_an_option_that_delivers_something_else() -> None:
    # Sam would rather see the science fair at the science museum and old things at the history
    # museum, and would rather see fewer museums: one is fine, two are too many.
    file = a_day(
        *EVERY,
        satisfies("science", "fair"),
        satisfies("history", "old"),
        wants=(
            must("museum", indifferent=["sam"]),
            must("fair", likes=["sam"]),
            must("old", likes=["sam"]),
            counting("few", "museum", ("sam", "like"), more=False, fine=1, too=2),
        ),
        locks=(ranks("sam", "few", "fair", "old"),),
    )
    found = optimizer.rank(file, 4)
    assert found is not None
    assert compiler.rank(file, 4) == found
    assert found.who == ((), ("sam",), (), ())
    # Both museums give Sam the fair and old things, but two museums are too many. Sam ranks
    # fewer museums above old things, so the science museum alone is never worse for Sam: the
    # plan with both holds something needless, and is not ranked.
    assert [each.who for each in found.next] == [((), (), ("sam",), ()), ((), (), (), ())]
    gives = optimizer.delivered(file, ((), ("sam",), ("sam",), ()))
    assert gives["sam"] == {"fair": 10, "old": 10, "few": 0}


def test_the_plan_could_gain_where_nobody_has_said() -> None:
    # Sam is LOCKed into the science museum and lunch. Nobody has said whether either is a
    # museum, and the FILE does not state every OPTION that is.
    file = a_day(
        satisfies("art", "museum"),
        satisfies("history", "museum"),
        wants=(SAM_LIKES, counting("many-museums", "museum", ("sam", "like"), fine=4, too=1)),
        locks=(lock("science", "sam"), {**lock("lunch", "sam"), "id": "lock-lunch"}),
    )
    found = optimizer.rank(file, 1)
    assert found is not None
    assert compiler.rank(file, 1) == found
    assert found.who == (("sam",), ("sam",), ("sam",), ("sam",))
    (gain,) = found.gains
    assert (gain.want, gain.options, gain.satisfies) == (
        "many-museums",
        ("science", "lunch"),
        True,
    )
    words = optimizer_report.as_text(file, found)
    assert "  sam, by up to " in words
    assert ", if each of science and lunch SATISFIES museum\n" in words


# The COMPILER.


def test_the_compiler_reads_none_of_it() -> None:
    plain = a_day(*EVERY, wants=(SAM_LIKES,))
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE, FEWER))
    assert checked(file).answer is checked(plain).answer
    assert checked(file).itinerary == checked(plain).itinerary


def test_a_want_that_counts_a_want_that_another_replaces_is_set_aside() -> None:
    art = wanted(
        {
            "id": "art-museum",
            "name": "art museum",
            "replaces": ["museum"],
            "holders": [holding("sam", "like")],
        }
    )
    file = a_day(*EVERY, satisfies("art", "art-museum"), wants=(SAM_LIKES, MORE, art))
    assert [want.id for want in file.wants] == ["art-museum"]
    words = report.as_text(file, checked(file))
    assert (
        "  many-museums, stated by sam at 9:00 am (UTC-6) on Friday 1 January 2027: many-museums"
        " is a like for sam: to take part in more OPTIONs that SATISFY museum, where 1 is too"
        " few and 3 are fine."
    ) in words


# A WANT that counts and names no counts.


def no_counts(id: str, of: str, *holders: tuple[str, int | str], more: bool = True) -> Any:
    """A WANT that counts the OPTIONs that SATISFY ``of``, where the PERSON has said only that
    more are better, or fewer."""
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"more" if more else "less": {"of": of, "times": {}}},
            "holders": [holding(person, degree) for person, degree in holders],
        }
    )


MORE_UNSAID = no_counts("many-museums", "museum", ("sam", "like"))


def test_a_want_can_count_with_no_counts() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE_UNSAID))
    _, many = file.wants
    assert many.counts == Counts("museum", True)
    assert many.counts is not None
    # It weighs nothing, and delivers nothing.
    assert (many.weighs, many.likes) == (False, ("sam",))
    assert [many.counts.delivers(count) for count in range(3)] == [0, 0, 0]
    assert optimizer.no_amounts(file) == (("many-museums", ("sam",)),)
    # It names both counts or neither.
    one = wanted(
        {
            "id": "many",
            "name": "many",
            "itinerary": {"more": {"of": "museum", "times": {"fine": 3}}},
            "holders": [holding("sam", "like")],
        }
    )
    problems = refused(SAM_LIKES, one)
    assert problems and all(problem.startswith("/wants/1") for problem in problems)


def test_more_breaks_ties_and_a_second_museum_is_not_needless() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES, MORE_UNSAID), locks=(ranks("sam", "museum"),))
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    # Every plan with a museum gives Sam 100. Of those, the one with the most museums comes
    # first, and then those with two.
    assert found.who == (("sam",), ("sam",), ("sam",), ())
    assert dict(found.scores) == {"sam": 100}
    assert [each.who for each in found.next] == [
        (("sam",), ("sam",), (), ()),
        (("sam",), (), ("sam",), ()),
    ]
    assert [dict(each.scores) for each in found.next] == [{"sam": 100}, {"sam": 100}]
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: sam has not said, for many-museums, how many are fine and how many are too few."
        " Until sam does, it weighs nothing against sam's other WANTs, and only breaks ties:"
        " of two plans that come out the same, the one with more of them comes first."
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["no_amounts"] == [{"want": "many-museums", "persons": ["sam"]}]


def test_fewer_breaks_ties() -> None:
    # Lunch and the science museum both feed Sam. Sam would rather see fewer museums, and has
    # not said how many are fine.
    file = a_day(
        *EVERY,
        satisfies("science", "food"),
        satisfies("lunch", "food"),
        every("food"),
        wants=(
            must("museum", indifferent=["sam"]),
            must("food", likes=["sam"]),
            no_counts("few", "museum", ("sam", "like"), more=False),
        ),
        locks=(ranks("sam", "food"),),
    )
    found = optimizer.rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    # Without it, the science museum would come first: it is listed before lunch.
    assert found.who == ((), (), (), ("sam",))
    assert [each.who for each in found.next] == [((), ("sam",), (), ())]


def test_the_report_words_a_want_with_no_counts() -> None:
    art = wanted(
        {
            "id": "art-museum",
            "name": "art museum",
            "replaces": ["museum"],
            "holders": [holding("sam", "like")],
        }
    )
    file = a_day(*EVERY, satisfies("art", "art-museum"), wants=(SAM_LIKES, MORE_UNSAID, art))
    words = report.as_text(file, checked(file))
    assert (
        "many-museums is a like for sam: to take part in more OPTIONs that SATISFY museum.\n"
    ) in words
