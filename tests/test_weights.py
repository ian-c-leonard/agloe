"""The weights that agree with a PERSON's ranking, and what they say of plans: decision 0009."""

from fractions import Fraction
from random import Random

from agloe.weights import (
    Delivered,
    Holder,
    corners,
    first,
    middle,
    most_ahead,
    score,
    shortfall,
    to_the_millionth,
)


def test_three_wants_ranked_one_after_another_have_three_corners() -> None:
    """Blues, then the pizza, then the view."""
    ranking = (("blues",), ("pizza",), ("view",))
    third = Fraction(100, 3)
    assert corners(ranking) == [
        {"blues": 100, "pizza": 0, "view": 0},
        {"blues": 50, "pizza": 50, "view": 0},
        {"blues": third, "pizza": third, "view": third},
    ]
    # The middle is the rank-order centroid: 61, 28 and 11 out of 100, near enough.
    found = middle(ranking)
    assert found == {"blues": Fraction(550, 9), "pizza": Fraction(250, 9), "view": Fraction(100, 9)}
    assert [round(size) for size in found.values()] == [61, 28, 11]
    assert middle((("view",), ("pizza",))) == {"view": 75, "pizza": 25}


def test_wants_tied_in_a_ranking_weigh_the_same_at_every_corner() -> None:
    ranking = (("blues", "pizza"), ("view",))
    assert corners(ranking) == [
        {"blues": 50, "pizza": 50, "view": 0},
        {"blues": Fraction(100, 3), "pizza": Fraction(100, 3), "view": Fraction(100, 3)},
    ]
    assert middle((("blues", "heights"),)) == {"blues": 50, "heights": 50}


def test_a_want_that_is_not_ranked_could_weigh_anything() -> None:
    """Nothing is assumed of a WANT that the PERSON has not ranked: each free WANT has a corner
    where it weighs all 100, against the ranking as much as against the other free WANTs."""
    assert corners((("blues",), ("pizza",)), ("view",)) == [
        {"blues": 100, "pizza": 0, "view": 0},
        {"blues": 50, "pizza": 50, "view": 0},
        {"blues": 0, "pizza": 0, "view": 100},
    ]
    assert middle((("blues",), ("pizza",)), ("view",)) == {
        "blues": 50,
        "pizza": Fraction(50, 3),
        "view": Fraction(100, 3),
    }
    # A PERSON who has ranked nothing: any weights at all. The middle weighs each the same,
    # as a tie would, but a tie would allow those weights alone.
    assert corners((), ("blues", "heights")) == [
        {"blues": 100, "heights": 0},
        {"blues": 0, "heights": 100},
    ]
    assert middle((), ("blues", "heights")) == {"blues": 50, "heights": 50}
    blues_high = {"blues": 10, "heights": 10}
    nothing = {"blues": 0, "heights": 0}
    free = Holder("jo", (), {"blues": 1, "heights": -1}, free=("blues", "heights"))
    tied = Holder("jo", (("blues", "heights"),), {"blues": 1, "heights": -1})
    # Blues at the top of a tower, or neither: tied, the two plans are the same to Jo; free,
    # either could be better by up to 100.
    assert most_ahead(tied, blues_high, nothing) == 0
    assert most_ahead(free, blues_high, nothing) == 100
    assert most_ahead(free, nothing, blues_high) == 100


# Decision 0009: Sam ranks blues, then the pizza, then the view. Plan P gives Sam the pizza, the
# rooftop band and the view. Plan Q gives Sam the club and nothing else.
SAM = Holder("sam", (("blues",), ("pizza",), ("view",)), {"blues": 1, "pizza": 1, "view": 1})
P: Delivered = {"sam": {"pizza": 9, "blues": 7, "view": 6}}
Q: Delivered = {"sam": {"blues": 9}}


def test_a_ranking_alone_does_not_settle_two_plans_for_sam() -> None:
    """If blues matters a little more than the rest, P wins. If it matters far more, Q does."""
    equal = {"blues": Fraction(100, 3), "pizza": Fraction(100, 3), "view": Fraction(100, 3)}
    assert score(SAM, equal, P["sam"]) > score(SAM, equal, Q["sam"])
    blues = {"blues": Fraction(100), "pizza": Fraction(0), "view": Fraction(0)}
    assert score(SAM, blues, Q["sam"]) > score(SAM, blues, P["sam"])
    # Q can be ahead of P by 20, with only blues weighing: 90 against 70. P can be ahead of Q
    # by 43⅓, with all three weighing the same: 73⅓ against 30.
    assert most_ahead(SAM, Q["sam"], P["sam"]) == 20
    assert most_ahead(SAM, P["sam"], Q["sam"]) == Fraction(130, 3)
    # Neither plan is first for sure. P's worst shortfall is the smaller, so P comes first.
    assert shortfall([SAM], P, [P, Q]) == 20
    assert shortfall([SAM], Q, [P, Q]) == Fraction(130, 3)
    assert first([SAM], [Q, P]) == (1, False)


# Decision 0009's three travelers: Alex ranks the view above the pizza, Sam the blues above the
# pizza, and Jo the blues above staying low. Plan T is the one with the tavern for Jo, and
# Plan C the one with the club.
HOLDERS = [
    Holder("alex", (("view",), ("pizza",)), {"view": 1, "pizza": 1}),
    Holder("sam", (("blues",), ("pizza",)), {"blues": 1, "pizza": 1}),
    Holder("jo", (("blues",), ("heights",)), {"blues": 1, "heights": -1}),
]
T: Delivered = {
    "alex": {"view": 6, "pizza": 9},
    "sam": {"blues": 7, "pizza": 9},
    "jo": {"blues": 3},
}
C: Delivered = {
    "alex": {"view": 10, "pizza": 9},
    "sam": {"blues": 9, "pizza": 9},
    "jo": {"blues": 9},
}


def test_the_plan_with_the_club_is_first_for_sure() -> None:
    """With the middle weights, 75 and 25, the totals are 190 and 280, as the decision says.

    Both plans keep Jo away from heights, which counts as all of its 25 for Jo.
    """
    totals = [
        sum(
            (score(holder, middle(holder.ranking), plan[holder.person]) for holder in HOLDERS),
            Fraction(0),
        )
        for plan in (T, C)
    ]
    assert totals == [Fraction(190), Fraction(280)]
    assert [score(holder, middle(holder.ranking), C[holder.person]) for holder in HOLDERS] == [
        Fraction(195, 2),
        Fraction(90),
        Fraction(185, 2),
    ]
    # Under every set of weights that agrees with the three rankings, the club does better.
    assert first(HOLDERS, [T, C]) == (1, True)
    assert shortfall(HOLDERS, C, [T, C]) == 0
    assert shortfall(HOLDERS, T, [T, C]) > 0


def test_a_dislike_counts_against_the_plan_that_delivers_it() -> None:
    """Jo must not go high up. A plan that takes Jo up a tower is never ahead of one that does
    not. Where only blues weighs, the two tie, and where staying low weighs too, it is behind."""
    jo = HOLDERS[2]
    up: Delivered = {"jo": {"blues": 9, "heights": 10}}
    low: Delivered = {"jo": {"blues": 9}}
    assert most_ahead(jo, up["jo"], low["jo"]) == 0
    assert most_ahead(jo, low["jo"], up["jo"]) == 50
    assert first([jo], [up, low]) == (1, True)
    # Kept clear of, a must-not counts all its weight: 25 of the middle weights. Delivered at
    # 10, it counts nothing. A SCORE lies between 0 and 100.
    sizes = middle(jo.ranking)
    assert (score(jo, sizes, low["jo"]), score(jo, sizes, up["jo"])) == (
        Fraction(185, 2),
        135 / Fraction(2),
    )
    assert score(jo, sizes, {"heights": 10}) == 0


def test_two_plans_alike_for_everybody_leave_the_first_one_first() -> None:
    assert first(HOLDERS, [C, dict(C)]) == (0, True)


def test_worst_shortfalls_and_totals_are_compared_to_the_millionth() -> None:
    """Decision 0014: each is rounded to the nearest millionth of a point, a half going to
    the even millionth."""
    assert to_the_millionth(Fraction(65, 3)) == Fraction(21666667, 1000000)
    assert to_the_millionth(Fraction(1, 2_000_000)) == 0
    assert to_the_millionth(Fraction(3, 2_000_000)) == Fraction(2, 1_000_000)
    assert to_the_millionth(Fraction(-1, 3_000_000)) == 0
    # Sam likes blues. A mean over many days can deliver a little less than 9 of it: here a
    # hundred-millionth less. That is a tenth of a millionth of a point, so the two plans tie,
    # and the first of them comes first, for sure.
    blues = Holder("sam", (("blues",),), {"blues": 1})
    nine: Delivered = {"sam": {"blues": 9}}
    nearly: Delivered = {"sam": {"blues": 9 - Fraction(1, 10**8)}}
    assert shortfall([blues], nearly, [nine, nearly]) == Fraction(1, 10**7)
    assert first([blues], [nearly, nine]) == (0, True)
    assert first([blues], [nine, nearly]) == (0, True)


def test_the_corners_find_the_most_that_any_agreeing_weights_give() -> None:
    """Against weights picked at random that agree with a ranking.

    A random ranking of up to four places, with ties, and two random plans. No set of sizes
    that follows the ranking and adds up to 100 puts one plan further ahead than the corners
    say. Each corner is such a set, so the corners find the most.
    """
    rng = Random(9)
    for _ in range(300):
        wants = [f"w{number}" for number in range(rng.randint(1, 4))]
        rng.shuffle(wants)
        ranking: list[tuple[str, ...]] = []
        for want in wants:
            if ranking and rng.random() < 0.3:
                ranking[-1] += (want,)
            else:
                ranking.append((want,))
        holder = Holder("p", tuple(ranking), {want: rng.choice([1, -1]) for want in wants})
        one = {want: rng.randint(0, 10) for want in wants}
        two = {want: rng.randint(0, 10) for want in wants}
        most = most_ahead(holder, one, two)
        for _ in range(30):
            # Each place weighs what the place below it weighs, and a random amount more.
            more = [Fraction(rng.randint(0, 20)) for _ in ranking]
            more[0] += 1
            places = [sum(more[at:], Fraction(0)) for at in range(len(ranking))]
            total = sum(
                (size * len(tied) for size, tied in zip(places, ranking, strict=True)), Fraction(0)
            )
            weights = {
                want: size * 100 / total
                for size, tied in zip(places, ranking, strict=True)
                for want in tied
            }
            assert score(holder, weights, one) - score(holder, weights, two) <= most
        # Each corner agrees with the ranking: largest first, adding up to 100.
        for sizes in corners(holder.ranking):
            assert sum(sizes.values()) == 100
            places = [sizes[tied[0]] for tied in ranking]
            assert places == sorted(places, reverse=True)
            assert all(sizes[want] == sizes[tied[0]] for tied in ranking for want in tied)
