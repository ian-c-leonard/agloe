"""A PERSON's choice between two plans: a DECISION that the OPTIMIZER weighs their WANTs by.

Where a ranking alone does not settle two plans for a PERSON, the OPTIMIZER asks them which
of the two they would rather have. Their answer goes into the FILE as a choice, with what each
plan delivered to them as they saw it. The weights that agree with them are then only those
under which the plan they chose is at least as good.
"""

from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from random import Random
from typing import Any, cast

import pytest

from agloe import compiler, optimizer_report, report
from agloe.file import Choice, Degree, File, FileError, PlanSeen, Undoing, Undone, load
from agloe.optimizer import (
    Rival,
    TooLarge,
    delivered,
    holders,
    plans_that_work,
    rank,
    set_aside,
)
from agloe.reference import Who
from agloe.weights import Holder, corners, corners_of, middle_of, score
from tests.stories import Seen, chooses, must, ranks, satisfies, undoes
from tests.test_cross_check import random_trip
from tests.test_limits import checked
from tests.test_optimizer import EVENING, P, Q, evening, evening_document, ranked, with_trade_offs
from tests.test_preferences import with_preferences
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds

# Decision 0009's evening. Plan P has Sam at the pizzeria and on the rooftop: pizza at 9,
# blues at 7 and the view at 6. Plan Q has Sam at the club: blues at 9.
P_SEEN: Seen = (("pizzeria", "rooftop"), {"pizza": 9, "blues": 7, "view": 6})
Q_SEEN: Seen = (("club",), {"blues": 9})
BLUES_FIRST = ranks("sam", "blues", "pizza", "view")


def refused(
    *decisions: Any, wants: tuple[Any, ...] | None = None, persons: tuple[str, ...] = ("sam",)
) -> tuple[str, ...]:
    try:
        load(evening_document(*decisions, wants=wants, persons=persons))
    except FileError as said:
        return said.problems
    raise AssertionError("the FILE is accepted")


def seen(plan: Seen) -> PlanSeen:
    options, delivers = plan
    return PlanSeen(tuple(options), tuple(delivers.items()))


# The format.


def test_a_choice_says_which_of_two_plans_a_person_chose() -> None:
    file = evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN))
    assert file.choices == (Choice("sam-chose", "sam", seen(Q_SEEN), seen(P_SEEN)),)
    # A choice is a DECISION that the COMPILER never reads: it is kept apart.
    assert file.decisions == ()
    (choice,) = file.choices
    assert [choice.over.degree(want) for want in ("blues", "pizza", "view")] == [7, 9, 6]
    # A plan delivered nothing of a WANT it does not list.
    assert choice.chose.degree("pizza") == 0
    # A plan can have the PERSON in no OPTION, and list nothing that it delivered.
    stays_in = evening(chooses("sam", P_SEEN, ((), {})))
    assert stays_in.choices[0].over == PlanSeen((), ())


def test_a_choice_names_a_person_and_options_and_wants_of_the_file() -> None:
    assert refused({**chooses("jo", Q_SEEN, P_SEEN), "by": "sam"}) == (
        "/decisions/0: jo is not a PERSON in this FILE",
    )
    assert refused({**chooses("sam", Q_SEEN, P_SEEN), "by": "jo"}) == (
        "/decisions/0/by: jo is not a PERSON in this FILE",
    )
    assert refused(chooses("sam", (("bar",), {"blues": 9}), P_SEEN)) == (
        "/decisions/0/chose: bar is not an OPTION in this FILE",
    )
    assert refused(chooses("sam", Q_SEEN, (("club",), {"blues": 9, "pizza": 0}))) == (
        "/decisions/0: the two plans of a choice name the same OPTIONs and deliver the same",
    )
    assert refused(chooses("sam", Q_SEEN, (("pizzeria",), {"jazz": 9}))) == (
        "/decisions/0/over: jazz is not a WANT in this FILE",
    )
    # Each OPTION once in a plan.
    (said,) = refused(chooses("sam", (("club", "club"), {}), P_SEEN))
    assert said.endswith("['club', 'club'] has non-unique elements")
    # A DEGREE OF SATISFACTION from 0 to 10.
    (said,) = refused(chooses("sam", (("club",), {"blues": 11}), P_SEEN))
    assert said.endswith("11 is greater than the maximum of 10")


def test_a_choice_lists_each_want_once_and_only_wants_the_person_holds_and_minds() -> None:
    twice = chooses("sam", Q_SEEN, P_SEEN)
    twice["chose"]["delivers"].append({"want": "blues", "degree": 3})
    assert refused(twice) == ("/decisions/0/chose: blues is listed more than once",)
    # Sam holds the view at 0, and only Jo holds the pizza.
    wants = (
        must("blues", likes=("sam",)),
        must("view", indifferent=("sam",)),
        must("pizza", likes=("jo",)),
    )
    assert refused(chooses("sam", Q_SEEN, P_SEEN), wants=wants, persons=("sam", "jo")) == (
        "/decisions/0/over: sam is no holder of pizza",
        "/decisions/0/over: sam holds view at 0",
    )


def test_a_file_holds_one_choice_of_a_person_between_the_same_two_plans() -> None:
    again = chooses("sam", P_SEEN, Q_SEEN, id="again")
    assert refused(chooses("sam", Q_SEEN, P_SEEN), again) == (
        "/decisions/1: another DECISION already says which of these two plans sam chose",
    )
    # The OPTIONs of a plan are a set: their order says nothing.
    other_way = chooses("sam", Q_SEEN, (("rooftop", "pizzeria"), {"blues": 7}), id="again")
    assert refused(chooses("sam", Q_SEEN, P_SEEN), other_way) == (
        "/decisions/1: another DECISION already says which of these two plans sam chose",
    )
    # A new choice beside one that is undone.
    file = evening(chooses("sam", Q_SEEN, P_SEEN), undoes("sam-chose", "Sam thought again."), again)
    assert file.choices == (Choice("again", "sam", seen(P_SEEN), seen(Q_SEEN)),)
    first = Choice("sam-chose", "sam", seen(Q_SEEN), seen(P_SEEN))
    assert file.undone == (
        Undone(first, Undoing("no-sam-chose", "sam-chose", "Sam thought again.")),
    )
    # Choices between other plans.
    rooftop: Seen = (("rooftop",), {"blues": 7, "view": 6})
    file = evening(chooses("sam", Q_SEEN, P_SEEN), chooses("sam", rooftop, Q_SEEN, id="more"))
    assert [each.id for each in file.choices] == ["sam-chose", "more"]


def test_two_plans_with_the_same_options_are_told_apart_by_what_they_delivered() -> None:
    # Two plans with Sam at the club can deliver differently, where they keep different likes
    # about the whole ITINERARY or spend differently.
    more: Seen = (("club",), {"blues": 9, "view": 6})
    file = evening(chooses("sam", more, Q_SEEN))
    assert file.choices == (Choice("sam-chose", "sam", seen(more), seen(Q_SEEN)),)
    # One choice between the same two, whichever Sam chose.
    again = chooses("sam", Q_SEEN, more, id="again")
    assert refused(chooses("sam", more, Q_SEEN), again) == (
        "/decisions/1: another DECISION already says which of these two plans sam chose",
    )
    # A third plan at the club makes another choice.
    less: Seen = (("club",), {"blues": 9, "view": 3})
    both = evening(chooses("sam", more, Q_SEEN), chooses("sam", more, less, id="other"))
    assert [each.id for each in both.choices] == ["sam-chose", "other"]


def test_a_choice_that_is_undone_is_still_a_record_of_the_file() -> None:
    gone = undoes("sam-chose")
    assert refused(chooses("sam", (("bar",), {}), P_SEEN), gone) == (
        "/decisions/0/chose: bar is not an OPTION in this FILE",
    )
    # It weighs nothing, so it can name a WANT that the PERSON does not hold.
    wants = (must("blues", likes=("sam",)), must("pizza", "jo"), must("view", likes=("sam",)))
    file = load(
        evening_document(chooses("sam", Q_SEEN, P_SEEN), gone, wants=wants, persons=("sam", "jo"))
    )
    assert file.choices == ()


def test_a_choice_asks_nothing_of_the_compiler() -> None:
    plain = checked(evening(BLUES_FIRST))
    found = checked(evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN)))
    assert found == plain
    assert "sam-chose" not in found.relies_on


# The weights that agree with a PERSON.


def test_a_choice_keeps_only_the_weights_under_which_the_plan_chosen_is_as_good() -> None:
    """Sam chose the club, Q, over P: blues has to weigh at least 4.5 times the pizza and the
    view together. That cuts the corner where all three weigh the same."""
    sam = holders(evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN)))[0]
    assert corners_of(sam) == [
        {"blues": 100, "pizza": 0, "view": 0},
        {"blues": Fraction(900, 11), "pizza": Fraction(200, 11), "view": 0},
        {"blues": Fraction(1500, 19), "pizza": Fraction(200, 19), "view": Fraction(200, 19)},
    ]
    # At each new corner, the two plans have the same SCORE for Sam.
    for sizes in corners_of(sam)[1:]:
        assert sizes["blues"] * 9 == sizes["blues"] * 7 + sizes["pizza"] * 9 + sizes["view"] * 6
    # The middle weights are the mean of the corners.
    assert middle_of(sam) == {
        "blues": Fraction(54500, 627),
        "pizza": Fraction(2000, 209),
        "view": Fraction(200, 57),
    }
    # Choosing P over Q keeps the other side, which holds the corners where blues weighs least.
    sam = holders(evening(BLUES_FIRST, chooses("sam", P_SEEN, Q_SEEN)))[0]
    assert corners_of(sam) == [
        {"blues": Fraction(900, 11), "pizza": Fraction(200, 11), "view": 0},
        {"blues": Fraction(1500, 19), "pizza": Fraction(200, 19), "view": Fraction(200, 19)},
        {"blues": 50, "pizza": 50, "view": 0},
        {"blues": Fraction(100, 3), "pizza": Fraction(100, 3), "view": Fraction(100, 3)},
    ]


def test_a_choice_that_every_set_of_weights_agrees_with_changes_nothing() -> None:
    """P gives Sam all that the rooftop alone gives, and the pizza too."""
    rooftop: Seen = (("rooftop",), {"blues": 7, "view": 6})
    sam = holders(evening(BLUES_FIRST, chooses("sam", P_SEEN, rooftop)))[0]
    assert len(sam.choices) == 1
    assert corners_of(sam) == corners(sam.ranking)
    assert middle_of(sam) == middle_of(replace(sam, choices=()))


def test_a_choice_weighs_what_the_plans_delivered_as_the_person_saw_them() -> None:
    """The FILE says later that the rooftop's band is a 3 for blues. Sam chose with the 7."""
    lower = (
        satisfies("pizzeria", "pizza", 9),
        satisfies("rooftop", "blues", 3),
        satisfies("rooftop", "view", 6),
        satisfies("club", "blues", 9),
    )
    file = evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN), degrees=lower)
    assert delivered(file, P)["sam"]["blues"] == 3
    (sam,) = holders(file)
    assert sam.choices == ((Q_SEEN[1], P_SEEN[1]),)
    assert corners_of(sam) == corners_of(
        holders(evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN)))[0]
    )


def test_choices_that_contradict_the_ranking_agree_with_no_weights() -> None:
    """Blues first, and yet Sam chose the pizzeria, a 5 for pizza, over the club's 9 for blues."""
    chose: Seen = (("pizzeria",), {"pizza": 5})
    sam = Holder(
        "sam",
        (("blues",), ("pizza",), ("view",)),
        {"blues": 1, "pizza": 1, "view": 1},
        ((chose[1], Q_SEEN[1]),),
    )
    assert corners_of(sam) == []
    assert middle_of(sam) == {}
    # Or each other. The club, a 1 for blues, over the pizzeria's 9 for pizza: blues weighs at
    # least 9 times the pizza. Then the rooftop over the club's 9 for blues: the view weighs at
    # least a third of blues. The view is ranked below the pizza, so both cannot hold.
    file = evening(
        BLUES_FIRST,
        chooses("sam", (("club",), {"blues": 1}), (("pizzeria",), {"pizza": 9})),
        chooses("sam", (("rooftop",), {"blues": 7, "view": 6}), Q_SEEN, id="again"),
    )
    assert len(file.choices) == 2
    # The two choices are later than the ranking, and they fit together: they stand, and the
    # ranking is set aside.
    (weighed,) = holders(file)
    assert (weighed.ranking, len(weighed.choices)) == ((), 2)
    assert weighed.free == ("blues", "pizza", "view")
    assert set_aside(file) == (("sam", ("sam-ranks",)),)


def test_a_later_statement_outranks_an_earlier_one() -> None:
    """Sam chose the pizzeria, a 5 for pizza, over the club's 9 for blues, and ranked blues
    first after that. The ranking is later, so it stands, and the choice is set aside. Both
    stay in the FILE."""
    chose: Seen = (("pizzeria",), {"pizza": 5})
    file = evening(chooses("sam", chose, Q_SEEN), BLUES_FIRST)
    (weighed,) = holders(file)
    assert (weighed.ranking, weighed.choices) == ((("blues",), ("pizza",), ("view",)), ())
    assert set_aside(file) == (("sam", ("sam-chose",)),)
    assert len(file.choices) == 1
    # The other way round, the choice is later: it stands, and the ranking is set aside.
    file = evening(BLUES_FIRST, chooses("sam", chose, Q_SEEN))
    (weighed,) = holders(file)
    assert (weighed.ranking, len(weighed.choices)) == ((), 1)
    assert set_aside(file) == (("sam", ("sam-ranks",)),)
    # The last choice has pizza weigh at least 1.8 times blues, and the one before has the
    # view weigh at least as much as blues: the two fit together. The first has blues weigh
    # at least as much as the pizza and the view together, which fits with neither, and so
    # does the ranking, with blues first.
    file = evening(
        BLUES_FIRST,
        chooses("sam", Q_SEEN, (("pizzeria", "rooftop"), {"pizza": 9, "view": 9}), id="first"),
        chooses("sam", (("rooftop",), {"view": 9}), Q_SEEN, id="second"),
        chooses("sam", (("pizzeria",), {"pizza": 5}), Q_SEEN, id="third"),
    )
    assert set_aside(file) == (("sam", ("sam-ranks", "first")),)
    assert len(holders(file)[0].choices) == 2
    # A choice that no set of weights agrees with, even alone, is set aside however late.
    worse = chooses(
        "sam",
        (("club",), {"blues": 1}),
        (("pizzeria", "rooftop"), {"blues": 9, "pizza": 9, "view": 9}),
        id="worse",
    )
    alone = evening(BLUES_FIRST, worse)
    assert set_aside(alone) == (("sam", ("worse",)),)
    assert holders(alone)[0].ranking == (("blues",), ("pizza",), ("view",))


def share(sign: int, degree: Degree) -> Degree:
    """What a WANT counts for, out of 10: what is delivered of a must or a like, and what is
    kept clear of a must-not or a dislike."""
    return degree if sign > 0 else 10 - degree


def solved(grid: list[list[Fraction]]) -> tuple[Fraction, ...] | None:
    """The one answer to linear equations, each row with its end last, or None."""
    count = len(grid)
    for column in range(count):
        pivot = next((at for at in range(column, count) if grid[at][column]), None)
        if pivot is None:
            return None
        grid[column], grid[pivot] = grid[pivot], grid[column]
        for at in range(count):
            if at != column and grid[at][column]:
                times = grid[at][column] / grid[column][column]
                grid[at] = [a - times * b for a, b in zip(grid[at], grid[column], strict=True)]
    return tuple(grid[at][count] / grid[at][at] for at in range(count))


def every_corner(holder: Holder) -> list[dict[str, Fraction]]:
    """The corners of the weights that agree with a PERSON, found the slow way: by trying
    each group of limits that could hold exactly at a corner, as many as there are places in
    the ranking and free WANTs, less one, with the sizes adding up to 100."""
    places = [*holder.ranking, *((want,) for want in holder.free)]
    count = len(places)
    limits: list[list[Fraction]] = []
    for at in range(count):
        row = [Fraction(0)] * count
        row[at] = Fraction(1)
        if at + 1 < len(holder.ranking):
            row[at + 1] = Fraction(-1)
        limits.append(row)
    for better, worse in holder.choices:
        limits.append(
            [
                sum(
                    (
                        Fraction(share(holder.signs[want], better.get(want, 0)))
                        - share(holder.signs[want], worse.get(want, 0))
                        for want in tied
                    ),
                    Fraction(0),
                )
                for tied in places
            ]
        )
    whole = [Fraction(len(tied)) for tied in places]
    found: set[tuple[Fraction, ...]] = set()
    for exact in combinations(limits, count - 1):
        sizes = solved([[*row, Fraction(0)] for row in exact] + [[*whole, Fraction(100)]])
        if sizes is not None and all(
            sum((a * b for a, b in zip(row, sizes, strict=True)), Fraction(0)) >= 0
            for row in limits
        ):
            found.add(sizes)
    return [
        {want: size for tied, size in zip(places, sizes, strict=True) for want in tied}
        for sizes in sorted(found, reverse=True)
    ]


def test_the_corners_are_those_found_the_slow_way() -> None:
    """Random rankings with ties, free WANTs, likes and dislikes, and random choices, some of
    which agree with every set of weights, some with none, and some that leave a single set."""
    rng = Random(20261209)
    narrowed = empty = with_free = 0
    for _ in range(600):
        wants = [f"w{number}" for number in range(rng.randint(1, 5))]
        rng.shuffle(wants)
        ranking: list[tuple[str, ...]] = []
        free: list[str] = []
        for want in wants:
            if rng.random() < 0.25:
                free.append(want)
            elif ranking and rng.random() < 0.3:
                ranking[-1] = (*ranking[-1], want)
            else:
                ranking.append((want,))
        signs = {want: rng.choice((1, 1, -1)) for want in wants}
        choices = tuple(
            (
                {want: rng.choice((0, 3, 5, 9, 10)) for want in wants if rng.random() < 0.7},
                {want: rng.choice((0, 3, 5, 9, 10)) for want in wants if rng.random() < 0.7},
            )
            for _ in range(rng.randint(1, 4))
        )
        holder = Holder("sam", tuple(ranking), signs, choices, tuple(free))
        found = corners_of(holder)
        assert found == every_corner(holder)
        narrowed += bool(found) and found != corners(holder.ranking, holder.free)
        empty += not found
        with_free += bool(free) and bool(found) and found != corners(holder.ranking, holder.free)
    assert narrowed > 50
    assert empty > 50
    assert with_free > 30


# What the OPTIMIZER makes of them.


def test_a_choice_settles_the_evening_for_sam() -> None:
    """Blues first alone leaves P first, not for sure. Sam's answer settles it either way."""
    found = ranked(evening(BLUES_FIRST, chooses("sam", P_SEEN, Q_SEEN)))
    assert (found.who, found.sure, found.shortfall, found.rival) == (P, True, 0, None)
    assert found.scores == (("sam", Fraction(46715, 627)),)
    found = ranked(evening(BLUES_FIRST, chooses("sam", Q_SEEN, P_SEEN)))
    assert (found.who, found.sure, found.shortfall, found.rival) == (Q, True, 0, None)
    # Under the middle weights, the club gives 9 tenths of blues's weight.
    assert found.scores == (("sam", Fraction(54500, 627) * 9 / 10),)
    assert [(plan.who, plan.shortfall) for plan in found.next] == [
        (P, 20),
        (((), ("sam",), ()), 20),
    ]
    assert found.set_aside == ()


def test_a_choice_counts_where_the_person_has_ranked_nothing() -> None:
    """Sam has not ranked blues, the pizza and the view, so nothing is assumed of how much
    each weighs: any of the three could weigh all of Sam's 100. P comes first, not for sure:
    where blues weighs everything, the club beats it by 20.

    Sam chooses the club over P. Under the weights that agree with that, the club gives Sam
    at least as much as every other plan: it comes first for sure. Had the three tied, as
    equal weights, the choice would have contradicted them and counted for nothing.
    """
    found = ranked(evening())
    assert (found.who, found.sure, found.shortfall) == (P, False, 20)
    assert found.rival == Rival(Q, ("sam",))
    assert found.unranked == (("sam", ("blues", "pizza", "view")),)
    found = ranked(evening(chooses("sam", Q_SEEN, P_SEEN)))
    assert (found.who, found.sure, found.shortfall, found.rival) == (Q, True, 0, None)
    assert found.set_aside == ()
    # Sam has still not ranked them: a choice narrows the weights, and ranks nothing. That is
    # left to do, and the report says so.
    file = evening(chooses("sam", Q_SEEN, P_SEEN))
    assert found.unranked == (("sam", ("blues", "pizza", "view")),)
    assert (
        "\n\nOPEN: sam has not ranked blues, pizza and view. Until sam does, the OPTIMIZER"
        " assumes nothing about how much they weigh for sam beyond what sam's choices between"
        " two plans say.\n\n"
    ) in optimizer_report.as_text(file, found)
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["unranked"] == [{"person": "sam", "wants": ["blues", "pizza", "view"]}]
    # A ranking of one WANT leaves the others to do.
    view = evening(ranks("sam", "view"))
    said = optimizer_report.as_text(view, ranked(view))
    assert "OPEN: sam has not ranked blues and pizza. Until sam does, the OPTIMIZER" in said
    assert "OPEN" not in optimizer_report.as_text(
        evening(BLUES_FIRST), ranked(evening(BLUES_FIRST))
    )
    # Each corner left has blues weigh at least four and a half times the pizza and three
    # times the view, and the middle of them gives the club 9 tenths of blues's weight.
    (holder,) = holders(file)
    for sizes in corners_of(holder):
        assert 2 * sizes["blues"] >= 9 * sizes["pizza"] + 6 * sizes["view"]
    assert found.scores == (("sam", middle_of(holder)["blues"] * 9 / 10),)


def test_the_report_says_what_it_sets_aside_as_open() -> None:
    """Blues first, and then Sam chose the pizzeria, a 5 for pizza, over the club's 9 for
    blues. The choice is later: the OPTIMIZER weighs Sam's WANTs by it, as if the ranking were
    not there, and the report says that the ranking is set aside, as something open."""
    chose: Seen = (("pizzeria",), {"pizza": 5})
    file = evening(BLUES_FIRST, chooses("sam", chose, Q_SEEN))
    found = ranked(file)
    without = ranked(evening(chooses("sam", chose, Q_SEEN)))
    # Sam has ranked every WANT, so none is left to rank: the ranking is there, set aside.
    assert found == replace(without, unranked=(), set_aside=(("sam", ("sam-ranks",)),))
    said = optimizer_report.as_text(file, found)
    assert (
        "\n\nOPEN: no set of weights agrees with all that sam has said of how much sam wants"
        " things. A later statement outranks an earlier one, so the OPTIMIZER weighs sam's"
        " WANTs by the latest that fit together, and sets aside sam's ranking sam-ranks. Ask"
        " sam whether it still holds.\n\n"
    ) in said
    assert "OPEN" not in optimizer_report.as_text(
        evening(BLUES_FIRST), ranked(evening(BLUES_FIRST))
    )
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["set_aside"] == [{"person": "sam", "decisions": ["sam-ranks"]}]
    # Two choices set aside, and the ranking with them: each has blues weigh at least as much
    # as the pizza or the view, and the last choice has the pizza weigh more than both.
    file = evening(
        chooses("sam", (("club",), {"blues": 9}), (("pizzeria",), {"pizza": 9}), id="first"),
        chooses("sam", (("rooftop",), {"view": 9}), (("pizzeria",), {"pizza": 9}), id="second"),
        BLUES_FIRST,
        chooses(
            "sam",
            (("pizzeria",), {"pizza": 5}),
            (("club", "rooftop"), {"blues": 9, "view": 9}),
            id="third",
        ),
    )
    assert set_aside(file) == (("sam", ("first", "second", "sam-ranks")),)
    assert (
        "sets aside sam's ranking sam-ranks and sam's choices first and second between two"
        " plans. Ask sam whether they still hold."
    ) in optimizer_report.as_text(file, ranked(file))


def test_the_report_names_each_person_whose_statements_do_not_fit() -> None:
    wants = tuple(must(want, likes=("sam", "jo")) for want in ("blues", "pizza", "view"))
    chose: Seen = (("pizzeria",), {"pizza": 5})
    file = load(
        evening_document(
            BLUES_FIRST,
            ranks("jo", "blues", "pizza", "view"),
            chooses("sam", chose, Q_SEEN),
            chooses("jo", chose, Q_SEEN, id="jo-chose"),
            persons=("sam", "jo"),
            wants=wants,
        )
    )
    found = ranked(file)
    assert found.set_aside == (("sam", ("sam-ranks",)), ("jo", ("jo-ranks",)))
    said = optimizer_report.as_text(file, found)
    assert "and sets aside sam's ranking sam-ranks. Ask sam whether it still holds." in said
    assert "and sets aside jo's ranking jo-ranks. Ask jo whether it still holds." in said


def some_weights(rng: Random, holder: Holder) -> dict[str, Fraction]:
    """Some set of weights that agrees with a PERSON's ranking and free WANTs: a mix of their
    corners."""
    found = corners(holder.ranking, holder.free)
    mix = [Fraction(rng.randint(0, 4)) for _ in found]
    mix[0] += 1
    return {
        want: sum((share * at[want] for share, at in zip(mix, found, strict=True)), Fraction(0))
        / sum(mix)
        for want in holder.signs
    }


def as_chosen(
    file: File,
    holder: Holder,
    sizes: dict[str, Fraction],
    two: list[Who],
    id: str,
    against: bool = False,
) -> Choice | None:
    """The PERSON's choice between two plans, as these weights say: the plan with the higher
    SCORE for them, or the first of the two where both have the same. ``against`` chooses the
    other one. None where the two have them in the same OPTIONs."""
    gives = [delivered(file, who)[holder.person] for who in two]
    if (score(holder, sizes, gives[1]) > score(holder, sizes, gives[0])) != against:
        two, gives = two[::-1], gives[::-1]
    sides = [
        PlanSeen(
            tuple(
                option.id
                for option, persons in zip(file.options, who, strict=True)
                if holder.person in persons
            ),
            tuple(sorted(got.items())),
        )
        for who, got in zip(two, gives, strict=True)
    ]
    if set(sides[0].options) == set(sides[1].options):
        return None
    return Choice(id, holder.person, *sides)


def with_choices(rng: Random, file: File) -> File:
    """The same FILE with some choices between plans that work, each PERSON's as the plans
    deliver to them.

    Each PERSON chooses as some set of weights that agrees with their ranking and their free
    WANTs says, so their choices agree with each other. One choice in eight goes the other
    way, and can contradict.
    """
    try:
        plans = [who for who, *_ in plans_that_work(file)]
    except TooLarge:
        return file
    if len(plans) < 2:
        return file
    made: list[Choice] = []
    for holder in holders(file):
        if not holder.holds:
            continue
        sizes = some_weights(rng, holder)
        pairs: set[frozenset[frozenset[str]]] = set()
        wanted = rng.choice((0, 1, 2, 3))
        for number in range(4 * wanted):
            if len(pairs) == wanted:
                break
            id = f"{holder.person}-chose-{number}"
            found = as_chosen(file, holder, sizes, rng.sample(plans, 2), id, rng.random() < 1 / 8)
            if found is None:
                continue
            pair = frozenset((frozenset(found.chose.options), frozenset(found.over.options)))
            if pair not in pairs:
                pairs.add(pair)
                made.append(found)
    return replace(file, said=(*file.rankings, *made))


def test_the_solver_weighs_choices_as_the_reference_does() -> None:
    """On random small TRIPs with likes, dislikes, rankings and choices, the OPTIMIZER with
    the solver ranks the plans as the OPTIMIZER does by trying every plan.

    A choice that agrees with the ranking only narrows the weights that agree with the
    PERSON, so no plan's worst shortfall grows. It moves the middle weights, and so the SCOREs.
    Where the plan shown first is not first for sure, each PERSON who is asked answers the
    question, and their answer can settle it.
    """
    rng = Random(20261207)
    chosen = moved = settled = contradicted = 0
    for number in range(240):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam", "jo"] if number % 4 == 0 else ["alex", "sam"],
            count=2 if number % 4 == 0 else 3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.3 if number % 2 else 0,
            with_rights=0.6 if number % 3 == 0 else 0,
        )
        file = with_trade_offs(rng, with_preferences(rng, plain))
        before = rank(file, 3)
        if before is not None and before.rival is not None:
            # Each PERSON who is asked answers, as some set of weights says.
            answers = [
                as_chosen(
                    file,
                    holder,
                    some_weights(rng, holder),
                    [before.who, before.rival.who],
                    f"{holder.person}-answers",
                )
                for holder in holders(file)
                if holder.person in before.rival.closer
            ]
            file = replace(
                file, said=(*file.rankings, *(each for each in answers if each is not None))
            )
        else:
            file = with_choices(rng, file)
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None or before is None or not file.choices:
            continue
        chosen += 1
        if expected.set_aside:
            contradicted += 1
            continue
        assert expected.shortfall <= before.shortfall
        moved += expected.scores != before.scores
        settled += expected.shortfall < before.shortfall
    assert chosen > 40
    assert moved > 3
    assert settled > 2
    assert contradicted > 0


def test_the_solver_weighs_choices_on_evenings_as_the_reference_does() -> None:
    """Sam's evening, with random DEGREEs OF SATISFACTION, a random ranking and random
    choices: here most choices narrow the weights."""
    rng = Random(20261208)
    moved = contradicted = 0
    for _ in range(60):
        degrees = tuple(
            satisfies(option, want, rng.randint(1, 10))
            for option in EVENING
            for want in ("blues", "pizza", "view")
            if rng.random() < 0.7
        )
        order: list[str | tuple[str, ...]] = []
        for want in rng.sample(("blues", "pizza", "view"), 3):
            if order and rng.random() < 0.25:
                last = order.pop()
                order.append((*((last,) if isinstance(last, str) else last), want))
            else:
                order.append(want)
        file = evening(ranks("sam", *order), degrees=degrees)
        (sam,) = holders(file)
        sizes = some_weights(rng, sam)
        made = (
            as_chosen(file, sam, sizes, [one, other], f"sam-chose-{number}", rng.random() < 0.05)
            for number, (one, other) in enumerate(
                combinations([who for who, *_ in plans_that_work(file)], 2)
            )
            if rng.random() < 0.6
        )
        file = replace(file, said=(*file.rankings, *(each for each in made if each is not None)))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        assert expected is not None
        if expected.set_aside:
            contradicted += 1
        elif expected.scores != ranked(replace(file, said=file.rankings)).scores:
            moved += 1
    assert moved > 15
    assert contradicted > 3


def test_the_solver_weighs_many_choices_as_the_reference_does() -> None:
    """Sam's evening with eight WANTs and up to seven choices, each as some weights say.

    The corners of the weights that agree with so many choices have fractions whose least
    common denominator is far too large for the solver's whole numbers. So the solver rounds
    each weight, and checks in fractions each plan whose millionth its whole numbers leave in
    doubt: decision 0014. It ranks the plans as the OPTIMIZER does by trying every plan.
    """
    wants = [f"want-{number}" for number in range(1, 9)]
    rng = Random(20261209)
    rounded = unsure = 0
    for _ in range(80):
        degrees = tuple(
            satisfies(option, want, rng.randint(1, 10))
            for option in EVENING
            for want in wants
            if rng.random() < 0.6
        )
        liked = tuple(must(want, likes=("sam",)) for want in wants)
        file = evening(ranks("sam", *wants), wants=liked, degrees=degrees)
        (sam,) = holders(file)
        pairs = list(combinations([who for who, *_ in plans_that_work(file)], 2))
        rng.shuffle(pairs)
        made = (
            as_chosen(file, sam, some_weights(rng, sam), list(two), f"sam-chose-{number}")
            for number, two in enumerate(pairs[: rng.randint(3, 7)])
        )
        file = replace(file, said=(*file.rankings, *(each for each in made if each is not None)))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        ranking = compiler._Ranking(file)  # pyright: ignore[reportPrivateUsage]
        rounded += any(ranking.error)
        unsure += expected is not None and not expected.sure
    # In 18 of the 80 evenings the solver rounds, and in 3 the plan shown first is not first
    # for sure.
    assert rounded > 10
    assert unsure > 1


def test_the_solver_ranks_as_the_reference_does_where_it_rounds_coarsely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the solver's whole numbers cut down to almost nothing, it rounds the weights of
    most TRIPs to a few units a point, so most of its amounts leave the millionth in doubt.
    Checked in fractions, it still ranks the plans as the OPTIMIZER does by trying every plan.
    """
    monkeypatch.setattr(compiler, "_LARGEST_SCORE", 2**8)
    rng = Random(20261210)
    rounded = shown = 0
    for number in range(120):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam", "jo"] if number % 4 == 0 else ["alex", "sam"],
            count=2 if number % 4 == 0 else 3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.3 if number % 2 else 0,
            with_rights=0.6 if number % 3 == 0 else 0,
        )
        file = with_choices(rng, with_trade_offs(rng, with_preferences(rng, plain)))
        expected = rank(file, 4)
        assert compiler.rank(file, 4) == expected
        if expected is None:
            continue
        shown += 1
        ranking = compiler._Ranking(file)  # pyright: ignore[reportPrivateUsage]
        rounded += any(ranking.error)
    # 30 of the 120 TRIPs have a plan that works, and the solver rounds the weights of 22.
    assert shown > 25
    assert rounded > 15


# The report and the page.


def test_the_report_lists_a_choice_that_is_undone() -> None:
    file = evening(chooses("sam", Q_SEEN, P_SEEN), undoes("sam-chose", "Sam thought again."))
    said = report.as_text(file, checked(file))
    assert (
        "  sam-chose: sam chose club, with blues at 9, over pizzeria and rooftop, with pizza at"
        ' 9, blues at 7 and view at 6. no-sam-chose undoes it. Why: "Sam thought again."'
    ) in said
    file = evening(chooses("sam", P_SEEN, ((), {})), undoes("sam-chose"))
    assert "  sam-chose: sam chose pizzeria and rooftop, with pizza at 9, blues at 7 and view" in (
        report.as_text(file, checked(file))
    )
    assert "at 6, over no OPTION. no-sam-chose undoes it." in report.as_text(file, checked(file))
    # A choice that holds is no record of the COMPILER's report.
    file = evening(chooses("sam", Q_SEEN, P_SEEN))
    assert "sam-chose" not in report.as_text(file, checked(file))


def test_the_page_is_sent_each_choice_that_is_undone() -> None:
    file = evening(chooses("sam", Q_SEEN, P_SEEN), undoes("sam-chose", "Sam thought again."))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    (gone,) = cast("list[dict[str, Any]]", sent["undone"])
    club = {"options": ["club"], "delivers": [{"want": "blues", "degree": 9}]}
    both = {
        "options": ["pizzeria", "rooftop"],
        "delivers": [
            {"want": "pizza", "degree": 9},
            {"want": "blues", "degree": 7},
            {"want": "view", "degree": 6},
        ],
    }
    assert gone == {
        "decision": "sam-chose",
        "by": "no-sam-chose",
        "replaces": False,
        "why": "Sam thought again.",
        "lock": None,
        "cap": None,
        "starts": None,
        "ends": None,
        "ranking": None,
        "choice": {"person": "sam", "chose": club, "over": both},
        "going_ahead": None,
    }

    def changed(side: str = "chose", **plan: object) -> bool:
        again = sent_for(file, checked(file))
        choice = cast("list[dict[str, Any]]", again["undone"])[0]["choice"]
        choice[side] = {**choice[side], **plan}
        return holds(again)

    assert changed(options=[])
    assert changed("over", delivers=[])
    assert not changed(options=["bar"])
    assert not changed(options=["club", "club"])
    assert not changed(options="club")
    assert not changed(delivers=[{"want": "jazz", "degree": 9}])
    assert not changed(delivers=[{"want": "blues", "degree": 11}])
    assert not changed(delivers=[{"want": "blues", "degree": 9}, {"want": "blues", "degree": 3}])
    assert not changed(delivers=[{"want": "blues"}])
    assert not changed(extra=1)
    # It said one thing: a choice, and nothing else.
    again = sent_for(file, checked(file))
    cast("list[dict[str, Any]]", again["undone"])[0]["ranking"] = {"person": "sam", "order": []}
    assert not holds(again)
    again = sent_for(file, checked(file))
    cast("list[dict[str, Any]]", again["undone"])[0]["choice"]["person"] = "jo"
    assert not holds(again)
