"""The OPTIMIZER as the rules say it: which of the plans that work is best."""

from dataclasses import replace
from fractions import Fraction
from itertools import product
from pathlib import Path
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer, optimizer_report
from agloe.answers import Answer
from agloe.file import File, Lock, Ranking, Satisfies, Want, load, read
from agloe.optimizer import (
    Gain,
    Placed,
    Ranked,
    Rival,
    TooLarge,
    could_gain,
    delivered,
    far_behind,
    holders,
    lowest,
    plans_that_work,
    raising_the_lowest,
    rank,
    ranked_plans,
    smaller,
)
from agloe.reference import (
    Who,
    broken,
    first_shown_with,
    groups_for_each_option,
    worst_case,
)
from agloe.weights import Holder, middle, shortfall, to_the_millionth
from tests.stories import (
    FOUND,
    any_time,
    can,
    cannot,
    cutoff,
    every,
    every_requirement,
    every_right,
    lasts,
    lock,
    must,
    needs_right,
    offer,
    ranks,
    requires,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_document,
)
from tests.test_cross_check import random_trip
from tests.test_preferences import with_preferences

ROOT = Path(__file__).resolve().parent.parent
THREE_TRAVELERS = ROOT / "pages" / "files" / "three-travelers.json"

# Decision 0009: Sam likes live blues, deep-dish pizza and a view. Dinner at the pizzeria runs
# from 7:00 pm to 8:30 pm, the band on the rooftop from 9:00 pm to 11:00 pm, and the club's
# show from 8:00 pm to 10:00 pm, so the club fits with neither. The rooftop band is a 7 for
# blues and its view a 6, the pizzeria a 9 for pizza, and the club a 9 for blues.
EVENING = ("pizzeria", "rooftop", "club")
TIMES = {"pizzeria": (19, "PT1H30M"), "rooftop": (21, "PT2H"), "club": (20, "PT2H")}
DEGREES = [
    satisfies("pizzeria", "pizza", 9),
    satisfies("rooftop", "blues", 7),
    satisfies("rooftop", "view", 6),
    satisfies("club", "blues", 9),
]
P: Who = (("sam",), ("sam",), ())  # the pizzeria and the rooftop
Q: Who = ((), (), ("sam",))  # the club alone


def evening(
    *decisions: Any,
    persons: tuple[str, ...] = ("sam",),
    wants: tuple[Any, ...] | None = None,
    degrees: tuple[Any, ...] = tuple(DEGREES),
) -> File:
    """Sam's evening in one town, with whatever Sam has ranked."""
    return load(evening_document(*decisions, persons=persons, wants=wants, degrees=degrees))


def evening_document(
    *decisions: Any,
    persons: tuple[str, ...] = ("sam",),
    wants: tuple[Any, ...] | None = None,
    degrees: tuple[Any, ...] = tuple(DEGREES),
) -> dict[str, Any]:
    """The FILE of ``evening``, as JSON."""
    liked = tuple(must(want, likes=("sam",)) for want in ("blues", "pizza", "view"))
    timed: list[Any] = []
    for option, (hour, length) in TIMES.items():
        timed += [starts_at(option, hour), lasts(option, length), cutoff(option, "PT0S")]
    return trip_document(
        list(persons),
        ["town"],
        [stays(option, "town") for option in EVENING],
        [*timed, *degrees],
        list(decisions),
        wants=liked if wants is None else wants,
    )


def lake_document() -> dict[str, Any]:
    """A night out for three, as JSON. Alex and Sam like live blues, and Jo likes a swim.

    From 9:00 pm to 11:00 pm, the club has a band that is a 9 for blues. At the same time, a
    drive to the lake gives a 4 for a swim and a 4 for blues, from a busker. Only Sam can drive.
    """
    timed: list[Any] = []
    for option in ("club", "lake"):
        timed += [starts_at(option, 21), lasts(option, "PT2H"), cutoff(option, "PT0S")]
    return trip_document(
        ["alex", "sam", "jo"],
        ["town"],
        [stays("club", "town"), stays("lake", "town")],
        [
            *timed,
            satisfies("club", "blues", 9),
            satisfies("club", "swim", 0),
            satisfies("lake", "blues", 4),
            satisfies("lake", "swim", 4),
            requires("lake", "drive"),
            every_requirement("drive"),
            can("sam", "drive"),
            cannot("alex", "drive"),
            cannot("jo", "drive"),
        ],
        [ranks("alex", "blues"), ranks("sam", "blues"), ranks("jo", "swim")],
        wants=[must("blues", likes=("alex", "sam")), must("swim", likes=("jo",))],
        capabilities=["drive"],
    )


def ranked(file: File, plans: int = 3) -> Ranked:
    found = rank(file, plans)
    assert found is not None
    return found


# Which plans there are.


def test_a_plan_works_where_an_itinerary_with_just_those_persons_works() -> None:
    plans = plans_that_work(evening())
    # Nothing at all, each OPTION alone, and the pizzeria with the rooftop. The club fits
    # with neither of the others.
    # Nobody likes a limit, so no plan keeps one.
    assert plans == [
        (((), (), ()), (), (), (), ()),
        ((("sam",), (), ()), (), (), (), ()),
        (((), ("sam",), ()), (), (), (), ()),
        (((), (), ("sam",)), (), (), (), ()),
        ((("sam",), ("sam",), ()), (), (), (), ()),
    ]
    # A LOCK puts Sam in the club in every plan.
    assert plans_that_work(evening(lock("club", "sam"))) == [(((), (), ("sam",)), (), (), (), ())]


def test_a_plan_has_one_person_or_one_option_less_in_each_smaller_plan() -> None:
    assert smaller((("sam",), ("sam", "jo"), ())) == [
        ((), ("sam", "jo"), ()),
        (("sam",), ("jo",), ()),
        (("sam",), ("sam",), ()),
        (("sam",), (), ()),
    ]


def test_a_trip_too_large_to_try_plan_by_plan_says_so() -> None:
    people = ("sam", *(f"p{number}" for number in range(5)))
    with pytest.raises(TooLarge):
        plans_that_work(evening(persons=people))


def test_a_trip_where_a_person_can_take_part_in_too_many_options_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sam can go to three places, at any time. With at most two OPTIONs for a PERSON, that
    is too many to try the orders of each plan one by one."""
    visits = [stays(f"visit-{number}", "town") for number in range(3)]
    times = [any_time(each["id"]) for each in visits]
    file = load(trip_document(["sam"], ["town"], visits, times, []))
    assert plans_that_work(file)
    monkeypatch.setattr(optimizer, "MOST_OPTIONS_EACH", 2)
    with pytest.raises(TooLarge, match="can take part in too many OPTIONs"):
        plans_that_work(file)


def test_no_plan_is_ranked_where_none_works() -> None:
    both = evening(lock("club", "sam"), lock("rooftop", "sam"))
    assert answers.check(both).answer is Answer.INFEASIBLE
    assert rank(both) is None


# What a plan delivers, and how much each WANT weighs.


def test_a_plan_delivers_the_best_degree_of_each_want_once() -> None:
    file = evening()
    assert delivered(file, P) == {"sam": {"blues": 7, "pizza": 9, "view": 6}}
    assert delivered(file, Q) == {"sam": {"blues": 9, "pizza": 0, "view": 0}}
    both: Who = (("sam",), ("sam",), ("sam",))
    assert delivered(file, both)["sam"]["blues"] == 9


def test_a_plan_counts_only_what_it_is_sure_of() -> None:
    """With no FACT about the view, the rooftop delivers none of it, and all of a dislike."""
    sure = tuple(each for each in DEGREES if each["satisfies"]["want"] != "view")
    assert delivered(evening(degrees=sure), P)["sam"]["view"] == 0
    dislike = (
        *(must(want, likes=("sam",)) for want in ("blues", "pizza")),
        must("view", dislikes=("sam",)),
    )
    assert delivered(evening(wants=dislike, degrees=sure), P)["sam"]["view"] == 10
    # Where the FILE states every OPTION that SATISFIES the WANT, the others deliver nothing.
    closed = (*sure, {"id": "every-view", "complete": {"satisfies": "view"}, "at": FOUND})
    assert delivered(evening(wants=dislike, degrees=closed), P)["sam"]["view"] == 0


def test_each_person_ranks_what_they_hold_and_the_rest_is_free() -> None:
    signs = {"blues": 1, "pizza": 1, "view": 1}
    free = ("blues", "pizza", "view")
    assert holders(evening()) == [Holder("sam", (), signs, free=free)]
    assert optimizer.unranked(evening()) == (("sam", free),)
    file = evening(ranks("sam", "view"))
    assert holders(file) == [Holder("sam", (("view",),), signs, free=("blues", "pizza"))]
    assert optimizer.unranked(file) == (("sam", ("blues", "pizza")),)
    file = evening(ranks("sam", "blues", ("pizza", "view")))
    assert holders(file) == [Holder("sam", (("blues",), ("pizza", "view")), signs)]
    assert optimizer.unranked(file) == ()
    # A dislike weighs below zero, and a PERSON who holds nothing has nothing to rank.
    dislike = (must("blues", likes=("sam",)), must("view", dislikes=("sam",)))
    no_pizza = tuple(each for each in DEGREES if each["satisfies"]["want"] != "pizza")
    assert holders(evening(persons=("sam", "jo"), wants=dislike, degrees=no_pizza)) == [
        Holder("sam", (), {"blues": 1, "view": -1}, free=("blues", "view")),
        Holder("jo", (), {}),
    ]


# The plan shown first.


def test_a_ranking_alone_does_not_settle_the_evening_for_sam() -> None:
    """Blues first: P is shown first, not for sure. Q beats it by 20 where only blues weighs."""
    found = ranked(evening(ranks("sam", "blues", "pizza", "view")))
    assert (found.who, found.sure, found.shortfall) == (P, False, 20)
    # Q is the rival, and one question would settle the two plans for Sam.
    assert found.rival == Rival(Q, ("sam",))
    # The middle weights are 61 1/9, 27 7/9 and 11 1/9.
    middle = Fraction(550, 9) * 7 / 10 + Fraction(250, 9) * 9 / 10 + Fraction(100, 9) * 6 / 10
    assert found.scores == (("sam", middle),)
    assert found.total == middle
    # Five plans work, and none holds anything needless.
    assert len(ranked_plans(evening())) == 5


def test_the_other_plans_come_by_their_worst_shortfalls() -> None:
    """After P come the club (Q), which P can beat by 43 1/3, and then the rooftop alone."""
    found = ranked(evening(ranks("sam", "blues", "pizza", "view")))
    assert [(plan.who, plan.shortfall) for plan in found.next] == [
        (Q, to_the_millionth(Fraction(130, 3))),
        (((), ("sam",), ()), 45),
    ]
    # Where Sam ranks blues alone, nothing is assumed of the pizza and the view: either could
    # weigh all of Sam's 100, so the ranking says no more than none would. Each other plan can
    # then lose by 90, and they come by their totals under the middle weights: the rooftop
    # alone, then the pizzeria alone and the club, 30 each, in plan order, then staying in.
    for file in (evening(ranks("sam", "blues")), evening()):
        assert [(plan.who, plan.shortfall) for plan in ranked(file, plans=5).next] == [
            (((), ("sam",), ()), 90),
            ((("sam",), (), ()), 90),
            (Q, 90),
            (((), (), ()), 90),
        ]
    assert ranked(evening(), plans=1).next == ()


def test_a_person_who_holds_no_want_has_no_score_and_is_open() -> None:
    """Kim comes on the evening and nobody has said what Kim wants. The plans are ranked by
    what Sam wants, Kim has no SCORE rather than one of 0, and the report says it is open.

    Jo has said that Jo does not mind the view: that is something said, so it is not open,
    but nothing weighs for Jo either, so Jo has no SCORE.
    """
    wants = (
        must("blues", likes=("sam",)),
        must("pizza", likes=("sam",)),
        must("view", likes=("sam",), indifferent=("jo",)),
    )
    blues_first = ranks("sam", "blues", "pizza", "view")
    file = evening(blues_first, persons=("sam", "kim", "jo"), wants=wants)
    alone = ranked(evening(blues_first))
    found = ranked(file)
    assert (found.who, found.sure, found.shortfall) == (alone.who, False, 20)
    assert found.scores == alone.scores
    assert [plan.scores for plan in found.next] == [plan.scores for plan in alone.next]
    assert found.no_wants_yet == ("kim",)
    assert found.unranked == ()
    said = optimizer_report.as_text(file, found)
    assert (
        "\n\nOPEN: kim holds no WANT: nobody has said what kim wants. kim has no SCORE, and the"
        " plans are ranked without them.\n\n"
    ) in said
    assert "  kim:" not in said and "  jo:" not in said
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["no_wants_yet"] == ["kim"]
    assert [each["person"] for each in first["scores"]] == ["sam"]


def test_explicit_indifference_is_an_answer_even_without_a_score() -> None:
    for wants, silent in (
        ((), True),
        ((must("view", indifferent=("sam",)),), False),
    ):
        file = evening(wants=wants, degrees=())
        found = ranked(file)
        assert not found.scores and found.total == 0
        assert found.no_wants_yet == (("sam",) if silent else ())
        text = optimizer_report.as_text(file, found)
        assert ("No WANT is recorded." in text) is silent


def test_a_plan_leaves_far_behind_whom_it_gives_less_than_half_the_others_average() -> None:
    asked = [
        Holder("alex", (("view",),), {"view": 1}),
        Holder("sam", (("blues",),), {"blues": 1}),
        Holder("jo", (("blues",),), {"blues": 1}),
        Holder("kim", (), {}),
    ]
    scores = {"alex": Fraction(95), "sam": Fraction(90), "jo": Fraction(45), "kim": Fraction(0)}
    # Half the average of 95 and 90 is 46 1/4. Kim holds no WANT, and counts for nothing.
    assert far_behind(asked, scores) == ("jo",)
    assert far_behind(asked, {**scores, "sam": Fraction(80)}) == ()
    # Where the others' average is not above 0, nobody is far behind them.
    assert (
        far_behind(asked, {"alex": Fraction(-50), "sam": Fraction(50), "jo": Fraction(-90)}) == ()
    )


def test_the_plans_that_raise_the_lowest_score_trade_the_total_for_it() -> None:
    """Plan X gives Alex 95, Sam 90 and Jo 10: its lowest SCORE is 10, and its total 195.

    Of the plans that give everybody more than 10, Y has the highest total: 65, 65 and 60, 190
    in all. W gives 60, 70 and 60, also 190, and its lowest SCORE is 60 too, so it raises the
    lowest no further, and Y comes first in plan order. Z gives 70 to each, 210 in all: its
    lowest SCORE is higher, and its total too. A plan that gives Alex 20, Sam 15 and Jo 10
    raises nobody, and one that gives Jo 75 but Alex 5 lowers the lowest SCORE.
    """
    asked = [Holder(person, (("view",),), {"view": 1}) for person in ("alex", "sam", "jo")]

    def plan(alex: int, sam: int, jo: int) -> Placed:
        scores = {"alex": Fraction(alex), "sam": Fraction(sam), "jo": Fraction(jo)}
        return Placed(((),), Fraction(0), tuple(scores.items()), far_behind(asked, scores))

    x, y, w, z = plan(95, 90, 10), plan(65, 65, 60), plan(60, 70, 60), plan(70, 70, 70)
    assert x.far_behind == ("jo",)
    others = [plan(20, 15, 10), plan(5, 90, 75)]
    assert raising_the_lowest(asked, x, [x, *others, y, w]) == (y,)
    assert raising_the_lowest(asked, x, [x, *others, w, y]) == (w,)
    assert raising_the_lowest(asked, x, [x, *others, y, w, z]) == (z,)
    # Of two plans with the same total, the one with the higher lowest SCORE takes the place.
    v = plan(64, 64, 62)
    assert raising_the_lowest(asked, x, [x, y, v]) == (v,)
    # Plans that raise it further, at a cost to the total, come after.
    assert raising_the_lowest(asked, x, [x, plan(80, 80, 50), y, plan(61, 61, 61)]) == (
        plan(80, 80, 50),
        y,
        plan(61, 61, 61),
    )
    # A PERSON who holds no WANT counts for nothing, and one PERSON alone has nobody to raise.
    alone = asked[:1] + [Holder(person, (), {}) for person in ("sam", "jo")]
    assert lowest(alone, {"alex": Fraction(95), "sam": Fraction(0), "jo": Fraction(0)}) is None
    assert raising_the_lowest(alone, x, [x, y]) == ()


def test_raising_the_lowest_score_can_cost_the_others_more_than_it_gives() -> None:
    """At the club, Alex and Sam have 90 each and Jo has nothing: Jo is far behind. Where Sam
    drives Jo to the lake instead, Sam and Jo have 40 each, and nobody is far behind. Sam gives
    up 50 for Jo's 40, so that plan comes after the club, and it raises the lowest SCORE."""
    file = load(lake_document())
    club = (("alex", "sam"), ())
    lake = (("alex",), ("sam", "jo"))
    for found in (ranked(file, 1), compiler.rank(file, 1)):
        assert found is not None
        assert (found.who, found.sure, found.far_behind, found.next) == (club, True, ("jo",), ())
        (raised,) = found.raising_the_lowest
        assert (raised.who, raised.shortfall, raised.far_behind) == (lake, 10, ())
        assert raised.scores == (("alex", 90), ("sam", 40), ("jo", 40))
    # With more plans asked for, the lake comes next, and the report names its place.
    for found in (ranked(file), compiler.rank(file)):
        assert found is not None
        assert [plan.who for plan in found.next] == [lake, (("alex",), ("sam",))]
        assert found.raising_the_lowest == (found.next[0],)


def test_the_only_driver_can_come_along_for_what_the_others_like() -> None:
    """Alex and Jo like a swim, and only the lake has one. Sam likes live blues, which only
    the club has, and only Sam can drive to the lake. Where Sam drives, Alex and Jo swim and
    Sam has nothing: in all, more than Sam alone at the club. The solver keeps Sam's stay at
    the lake, which delivers Sam nothing, because the others like what it delivers them."""
    timed: list[Any] = []
    for option in ("club", "lake"):
        timed += [starts_at(option, 21), lasts(option, "PT2H"), cutoff(option, "PT0S")]
    file = load(
        trip_document(
            ["alex", "sam", "jo"],
            ["town"],
            [stays("club", "town"), stays("lake", "town")],
            [
                *timed,
                satisfies("club", "blues", 9),
                satisfies("club", "swim", 0),
                satisfies("lake", "blues", 0),
                satisfies("lake", "swim", 8),
                requires("lake", "drive"),
                every_requirement("drive"),
                can("sam", "drive"),
                cannot("alex", "drive"),
                cannot("jo", "drive"),
            ],
            [ranks("alex", "swim"), ranks("sam", "blues"), ranks("jo", "swim")],
            wants=[must("blues", likes=("sam",)), must("swim", likes=("alex", "jo"))],
            capabilities=["drive"],
        )
    )
    expected = ranked(file, 2)
    assert expected.who == ((), ("alex", "sam", "jo"))
    assert expected.scores == (("alex", 80), ("sam", 0), ("jo", 80))
    assert compiler.rank(file, 2) == expected


def test_the_solver_raises_the_lowest_score_as_trying_every_plan_does() -> None:
    """On random nights out for three, at the same hour: the club, the lake and the garden.

    Only one PERSON can drive, and the lake and the garden each need a driver, so what one
    PERSON does costs another. Each likes live blues, a swim or both, ranked at random, and
    each place delivers each at random. The solver finds the same plans that raise the lowest
    SCORE as trying every plan does.
    """
    rng = Random(20261205)
    persons, places = ["alex", "sam", "jo"], ["club", "lake", "garden"]
    raised = 0
    for _ in range(120):
        timed: list[Any] = []
        for option in places:
            timed += [starts_at(option, 21), lasts(option, "PT2H"), cutoff(option, "PT0S")]
        driver = rng.choice(persons)
        likes = {person: rng.sample(["blues", "swim"], rng.choice([1, 2])) for person in persons}
        for want in ("blues", "swim"):
            if not any(want in each for each in likes.values()):
                likes[rng.choice(persons)].append(want)
        file = load(
            trip_document(
                persons,
                ["town"],
                [stays(option, "town") for option in places],
                [
                    *timed,
                    *(
                        satisfies(option, want, rng.randint(0, 10))
                        for option in places
                        for want in ("blues", "swim")
                    ),
                    requires("lake", "drive"),
                    requires("garden", "drive"),
                    every_requirement("drive"),
                    *(
                        can(person, "drive") if person == driver else cannot(person, "drive")
                        for person in persons
                    ),
                ],
                [ranks(person, *likes[person]) for person in persons],
                wants=[
                    must(want, likes=[each for each in persons if want in likes[each]])
                    for want in ("blues", "swim")
                ],
                capabilities=["drive"],
            )
        )
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        assert expected is not None
        raised += bool(expected.raising_the_lowest)
    # On 14 of the nights, a plan raises the lowest SCORE.
    assert raised > 10


def test_a_plan_could_gain_where_nobody_has_said_what_an_option_delivers() -> None:
    """Sam also likes a good cocktail and dislikes noise, and ranks them last.

    Nobody has said whether the pizzeria or the rooftop serves cocktails: either could serve
    one at 10. The pizzeria is known to be a 3 for noise, and nobody has said about the
    rooftop. The plan counts it as a 10, and it could turn out to be no noisier than the
    pizzeria.
    """
    wants = (
        *(must(want, likes=("sam",)) for want in ("blues", "pizza", "view", "cocktail")),
        must("noise", dislikes=("sam",)),
    )
    order = ("blues", "pizza", "view", "cocktail", "noise")
    sizes = middle([(want,) for want in order])
    file = evening(
        ranks("sam", *order), wants=wants, degrees=(*DEGREES, satisfies("pizzeria", "noise", 3))
    )
    assert could_gain(file, P) == (
        Gain("sam", "blues", ("pizzeria",), True, sizes["blues"] * 3 / 10),
        Gain("sam", "pizza", ("rooftop",), True, sizes["pizza"] / 10),
        Gain("sam", "view", ("pizzeria",), True, sizes["view"] * 4 / 10),
        Gain("sam", "cocktail", ("pizzeria", "rooftop"), True, sizes["cocktail"]),
        Gain("sam", "noise", ("rooftop",), False, sizes["noise"] * 7 / 10),
    )
    # Where the FILE states every OPTION that SATISFIES a WANT, nothing more is to be found.
    known = (*DEGREES, *(every(want) for want in order))
    assert could_gain(evening(ranks("sam", *order), wants=wants, degrees=known), P) == ()
    # Where Sam stays in, no OPTION of the plan is left to find out about.
    assert could_gain(file, ((), (), ())) == ()
    # The OPTIMIZER says so of the plan it shows first, with the solver too.
    for found in (ranked(file), compiler.rank(file)):
        assert found is not None
        assert found.who == P
        assert found.gains == could_gain(file, P)
        rises = sum((gain.rise for gain in found.gains), Fraction(0))
        assert found.could_reach == (("sam", found.scores[0][1] + rises),)


def test_a_ranking_can_settle_it() -> None:
    """Pizza first: P is ahead of Q under every set of weights that agrees."""
    found = ranked(evening(ranks("sam", "pizza", "blues", "view")))
    assert (found.who, found.sure, found.shortfall, found.rival) == (P, True, 0, None)


def test_the_question_goes_to_each_person_for_whom_the_rival_can_be_better() -> None:
    """Jo comes along and likes pizza only. Sam ranks blues first, as before.

    The pizzeria and the rooftop, with Jo at the pizzeria, come first. The club for Sam, with
    Jo at the pizzeria, can beat it by 20: only Sam's evening changes. So only Sam is asked.
    """
    wants = (
        must("blues", likes=("sam",)),
        must("pizza", likes=("sam", "jo")),
        must("view", likes=("sam",)),
    )
    file = evening(ranks("sam", "blues", "pizza", "view"), persons=("sam", "jo"), wants=wants)
    for found in (ranked(file), compiler.rank(file)):
        assert found is not None
        assert (found.who, found.shortfall) == ((("sam", "jo"), ("sam",), ()), 20)
        assert found.rival == Rival((("jo",), (), ("sam",)), ("sam",))


def test_the_plan_shown_first_has_its_itinerary_as_the_compiler_shows_it() -> None:
    found = ranked(evening(ranks("sam", "blues", "pizza", "view")))
    assert found.report.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in found.report.itinerary] == [
        ("pizzeria", ("sam",)),
        ("rooftop", ("sam",)),
    ]
    # The COMPILER shows the plan in which Sam takes part the fewest times: no plan at all.
    assert answers.check(evening()).itinerary == ()


def test_a_person_who_comes_along_for_nothing_is_never_ranked() -> None:
    """Jo holds no WANT. A plan with Jo in an OPTION holds something needless, and Jo has
    no SCORE."""
    alone = ranked(evening(ranks("sam", "blues", "pizza", "view")))
    with_jo = ranked(evening(ranks("sam", "blues", "pizza", "view"), persons=("sam", "jo")))
    assert len(ranked_plans(evening(persons=("sam", "jo")))) == len(ranked_plans(evening())) == 5
    assert with_jo.who == (("sam",), ("sam",), ())
    assert with_jo.scores == alone.scores
    assert with_jo.no_wants_yet == ("jo",)


def test_a_dislike_counts_against_a_plan() -> None:
    """Sam likes blues and pizza and dislikes heights: the club beats the rooftop."""
    wants = (
        *(must(want, likes=("sam",)) for want in ("blues", "pizza")),
        must("view", dislikes=("sam",)),
    )
    low = (*DEGREES, satisfies("pizzeria", "view", 0), satisfies("club", "view", 0))
    found = ranked(evening(ranks("sam", "view", "blues", "pizza"), wants=wants, degrees=low))
    # Where heights weigh most, the rooftop scores -60, and the club 0. Where all three weigh
    # the same, the rooftop with the pizzeria scores 33 1/3 and the club 30. So the club comes
    # first, and the rooftop can beat it by 3 1/3 at most.
    assert (found.who, found.sure, found.shortfall) == (Q, False, to_the_millionth(Fraction(10, 3)))
    # With nothing said of heights at the pizzeria and the club, either might be high up:
    # only a plan with neither is sure to keep Sam low.
    found = ranked(evening(ranks("sam", "view", "blues", "pizza"), wants=wants))
    assert found.who == ((), (), ())


def test_the_three_travelers_go_to_the_club() -> None:
    """The home page: 95, 90 and 95 under weights of 50 each, 280 in all, first for sure.

    Jo hears blues at 9 out of 10, 45 of 50, and keeps away from heights, all of 50.
    """
    found = ranked(read(THREE_TRAVELERS))
    assert found.sure
    assert found.scores == (("alex", 95), ("sam", 90), ("jo", 95))
    assert found.total == 280
    assert found.far_behind == ()
    assert found.unranked == (
        ("alex", ("view", "deep-dish")),
        ("sam", ("deep-dish", "blues")),
        ("jo", ("view", "blues")),
    )
    assert [(step.option, step.persons) for step in found.report.itinerary if step.option] == [
        ("skydeck", ("alex",)),
        ("dinner-pizzeria", ("alex", "sam")),
        ("blues-show", ("sam", "jo")),
    ]


# Against what the COMPILER says of each plan.


def with_trade_offs(rng: Random, file: File) -> File:
    """The same FILE with two WANTs more that each PERSON likes or dislikes, and new rankings.

    Each OPTION SATISFIES each new WANT to some degree, or not at all, or the FILE says
    nothing. Each PERSON ranks the WANTs they hold in some order, with a tie now and then, or
    leaves some out. So one plan can give a PERSON much of one thing, and another a little of
    several: their ranking alone does not always settle which is better.
    """
    wants = list(file.wants)
    facts = list(file.facts)
    people = [person.id for person in file.persons]
    for name in ("extra-one", "extra-two"):
        likes = tuple(person for person in people if rng.random() < 0.7)
        dislikes = tuple(person for person in people if person not in likes and rng.random() < 0.5)
        if not likes and not dislikes:
            continue
        wants.append(Want(name, name, (), likes=likes, dislikes=dislikes))
        for option in file.options:
            degree = rng.choice([None, 0, 3, 6, 9, 10])
            if degree is not None:
                facts.append(Satisfies(f"{option.id}-gives-{name}", option.id, name, degree))
    rankings: list[Ranking] = []
    for person in people:
        held = [
            want.id
            for want in wants
            if person in (*want.musts, *want.must_nots, *want.likes, *want.dislikes)
        ]
        rng.shuffle(held)
        held = held[: rng.randrange(1, len(held) + 1)] if held else []
        places: list[tuple[str, ...]] = []
        for want in held:
            if places and rng.random() < 0.2:
                places[-1] = (*places[-1], want)
            else:
                places.append((want,))
        if places:
            rankings.append(Ranking(f"{person}-ranks", person, tuple(places)))
    return replace(file, wants=tuple(wants), facts=tuple(facts), said=(*rankings, *file.choices))


def test_the_plan_shown_first_is_one_the_compiler_finds_works() -> None:
    """On random small TRIPs with likes, dislikes and rankings.

    The OPTIMIZER ranks exactly where the COMPILER answers FEASIBLE. The plan shown first has
    those PERSONs in those OPTIONs and nobody else, it works in the worst case, and the FILE
    with a LOCK for each of them is FEASIBLE too. No plan that works has a smaller worst
    shortfall, and none that comes before it in the order of plans has the same.
    """
    rng = Random(20261205)
    shown = sure = close = 0
    for number in range(200):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam"],
            count=3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.4 if number % 2 else 0,
        )
        file = with_trade_offs(rng, with_preferences(rng, plain))
        found = rank(file)
        answer = compiler.check(file).answer
        assert (found is not None) == (answer is Answer.FEASIBLE)
        if found is None:
            continue
        shown += 1
        sure += found.sure
        close += not found.sure
        itinerary = found.report.itinerary
        assert broken(file, worst_case(file), itinerary) == []
        taking_part = tuple(
            tuple(
                person.id
                for person in file.persons
                if any(step.option == option.id and person.id in step.persons for step in itinerary)
            )
            for option in file.options
        )
        assert taking_part == found.who
        locks = [
            Lock(f"lock-{option.id}", option.id, persons)
            for option, persons in zip(file.options, found.who, strict=True)
            if persons
        ]
        locked = replace(file, decisions=(*file.decisions, *locks))
        assert compiler.check(locked).answer is Answer.FEASIBLE
        asked = holders(file)
        every = plans_that_work(file)
        gives = {plan: delivered(file, *plan) for plan in every}
        least = min(shortfall(asked, gives[plan], list(gives.values())) for plan in every)
        assert found.shortfall == to_the_millionth(least)
        assert found.sure == (found.shortfall == 0)
    # Of the 200 TRIPs, 70 have a plan that works. In 64 the plan shown first is first for
    # sure, and in 6 another plan could beat it under some weights.
    assert shown > 60
    assert sure > 55
    assert close > 3


def test_the_compiler_shows_one_given_plan_as_the_reference_checker_does() -> None:
    """On random small TRIPs, for every choice of who takes part in which OPTION.

    Given the plan, the COMPILER works out whether an ITINERARY with those PERSONs in those
    OPTIONs, and nobody else, works in the worst case, and which of them is shown first. Both
    must be what the reference checker finds by trying every ITINERARY.
    """
    rng = Random(7)
    tried = working = 0
    for number in range(60):
        file = random_trip(
            rng,
            0.15,
            ["alex", "sam"],
            count=3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.4 if number % 2 else 0,
            with_rights=0.3 if number % 3 == 0 else 0,
        )
        world = worst_case(file)
        for who in product(*groups_for_each_option(file, world)):
            tried += 1
            expected = first_shown_with(who)(file, world)
            assert compiler.shown(file, world, only=who) == expected
            assert compiler.works(file, world, only=who) == (expected is not None)
            working += expected is not None
    assert tried > 500
    assert working > 50


# The OPTIMIZER with the solver.


def test_of_plans_alike_the_persons_listed_first_settle_it() -> None:
    """Alex, Sam and Jo like dinner. Two tables of two are free at 7:00 pm, at 10 dollars each.

    Every plan that seats all three is first for sure, and has three PERSONs at two tables.
    So the PERSONs at the first table decide, as lists in the FILE's order of PERSONs, and a
    list that starts another comes before it: Alex alone, before Alex with Sam.
    """
    people = ["alex", "sam", "jo"]
    tables = ["window-table", "corner-table"]
    facts: list[Any] = [satisfies(table, "dinner", 8) for table in tables]
    for table in tables:
        facts += [starts_at(table, 19), lasts(table, "PT1H30M"), cutoff(table, "PT0S")]
        facts += [needs_right(table), offer(table, 2), every_right(table, f"{table}-offer")]
    wants = [must("dinner", likes=people)]
    file = trip(
        people,
        ["town"],
        [stays(table, "town") for table in tables],
        facts,
        [],
        wants=wants,
        rights=True,
    )
    expected = (("alex",), ("sam", "jo"))
    for found in (ranked(file), compiler.rank(file)):
        assert found is not None
        assert (found.who, found.sure) == (expected, True)


def test_the_solver_ranks_a_trip_too_large_to_try_plan_by_plan() -> None:
    """Sam's evening with five more PERSONs, who hold no WANT: too many plans to try."""
    people = ("sam", *(f"p{number}" for number in range(5)))
    file = evening(ranks("sam", "blues", "pizza", "view"), persons=people)
    with pytest.raises(TooLarge):
        rank(file)
    found = compiler.rank(file)
    alone = ranked(evening(ranks("sam", "blues", "pizza", "view")))
    assert found is not None
    assert (found.who, found.sure, found.shortfall) == ((*P[:2], ()), False, 20)
    assert found.scores == alone.scores


def test_the_solver_finds_the_plan_the_reference_shows_first() -> None:
    """On random small TRIPs with likes, dislikes and rankings, some with three PERSONs and
    some with OFFERs of places.

    The OPTIMIZER with the solver ranks the plans as the OPTIMIZER does by trying every plan:
    the same plan shown first, with the same worst shortfall, SCOREs, rival and report, the
    same three plans next, and the same plans that raise the lowest SCORE. Where several
    plans have the smallest worst shortfall and the same total, plan order decides. Sometimes
    they are alike in how often PERSONs take part and in which OPTIONs, and only the PERSONs
    in each OPTION tell them apart.
    """
    rng = Random(20261206)
    shown = alike = listed = behind = unknown = 0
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
        file = with_trade_offs(rng, with_preferences(rng, plain)) if number % 5 else plain
        expected = rank(file, 4)
        assert compiler.rank(file, 4) == expected
        if expected is None:
            continue
        listed += len(expected.next)
        behind += bool(expected.far_behind)
        unknown += bool(expected.unknowns)
        shown += 1
        asked = holders(file)
        gives = {plan: delivered(file, *plan) for plan in plans_that_work(file)}
        every = list(gives.values())
        same = optimizer.plan_order(file, expected.who, expected.keeps)[:6]
        tied = sum(
            to_the_millionth(shortfall(asked, given, every)) == expected.shortfall
            and optimizer.plan_order(file, *plan)[:6] == same
            for plan, given in gives.items()
        )
        alike += tied > 1
    # 57 of the 240 TRIPs have a plan that works, and in one of them the PERSONs decide. The
    # two tables above are another such TRIP. 62 plans come next in all. In 8 TRIPs the plan
    # shown first leaves somebody far behind. In none does a plan raise the lowest SCORE: what
    # one PERSON does seldom costs another anything. The nights out above are TRIPs where it
    # does.
    assert shown > 50
    assert alike == 1
    assert listed > 50
    assert behind > 6
    # In 17, a FACT that nobody has stated could raise the best SCORE, and both find the same.
    assert unknown > 12
