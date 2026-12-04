"""How much each PERSON's WANTs weigh, and what follows for the plans that work.

Nobody types a weight. A PERSON ranks the WANTs they hold, most important first, with ties
allowed. A set of weights agrees with the ranking where the sizes of the weights follow it,
the largest first, with equal sizes for WANTs tied in it, and add up to 100. A must or a like
counts its weight by how much of it a plan delivers, and a must-not or a dislike by how much
a plan keeps clear of it. So each PERSON's SCORE lies between 0 and 100. See SCORE in
spec/vocabulary.md, and decision 0009.

The sets of weights that agree with one ranking form a simplex. Its corners are the sets that
share 100 equally among the first so many places of the ranking and give the rest nothing: for
blues, then the pizza, then the view, these are (100, 0, 0), (50, 50, 0) and (33⅓, 33⅓, 33⅓).
A sum that grows with each weight, such as how much better one plan is than another for this
PERSON, is largest at a corner. The middle of the simplex is the mean of its corners: (61 1/9,
27 7/9, 11 1/9), the rank-order centroid weights. Everything here is exact, in fractions, so
the same FILE gives the same answer on any machine.

Each PERSON's weights are their own, so the most that one plan can beat another by, over the
weights that agree with everybody, is the sum over the PERSONs of the most for each.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

# What one plan delivers: for each PERSON, the DEGREE OF SATISFACTION of each WANT they hold,
# from 0 to 10. A WANT it does not SATISFY for them is left out, or 0.
type Delivered = Mapping[str, Mapping[str, int]]


@dataclass(frozen=True)
class Holder:
    """What one PERSON has said of the WANTs they hold.

    ``ranking`` holds the WANTs, most important first, each place a tuple of the WANTs tied
    there. Every WANT the PERSON holds and is not indifferent to is in it once. ``signs``
    gives each WANT of the ranking 1, for a must or a like, or -1, for a must-not or a dislike.
    """

    person: str
    ranking: tuple[tuple[str, ...], ...]
    signs: Mapping[str, int]


def corners(ranking: Sequence[Sequence[str]]) -> list[dict[str, Fraction]]:
    """The sizes of the weights at each corner of the sets that agree with a ranking.

    The first corner shares 100 among the WANTs of the first place, the next among those of
    the first two places, and so on. A WANT that a corner gives nothing is in it at 0.
    """
    wants = [want for tied in ranking for want in tied]
    found: list[dict[str, Fraction]] = []
    counted = 0
    for tied in ranking:
        counted += len(tied)
        size = Fraction(100, counted)
        found.append({want: size if at < counted else Fraction(0) for at, want in enumerate(wants)})
    return found


def middle(ranking: Sequence[Sequence[str]]) -> dict[str, Fraction]:
    """The sizes of the middle weights that agree with a ranking: the mean of its corners.

    For WANTs ranked one after another these are the rank-order centroid weights. For WANTs
    that are all tied, each has the same size.
    """
    found = corners(ranking)
    if not found:
        return {}
    return {
        want: sum((each[want] for each in found), Fraction(0)) / len(found) for want in found[0]
    }


def score(holder: Holder, sizes: Mapping[str, Fraction], delivered: Mapping[str, int]) -> Fraction:
    """A PERSON's SCORE for what a plan delivers to them, under these sizes of weights.

    A must or a like counts its weight times the share of it that the plan delivers: its
    DEGREE OF SATISFACTION out of 10. A must-not or a dislike counts its weight times the
    share that the plan keeps clear of: 10 less its DEGREE OF SATISFACTION, out of 10.
    """
    return sum(
        (
            size * Fraction(_share(holder.signs[want], delivered.get(want, 0)), 10)
            for want, size in sizes.items()
        ),
        Fraction(0),
    )


def _share(sign: int, degree: int) -> int:
    """What a WANT counts for, out of 10: what is delivered of a must or a like, and what is
    kept clear of a must-not or a dislike."""
    return degree if sign > 0 else 10 - degree


def most_ahead(holder: Holder, better: Mapping[str, int], worse: Mapping[str, int]) -> Fraction:
    """The most that one plan's SCORE can be above another's for this PERSON.

    It is over every set of weights that agrees with their ranking. Below zero, the first plan
    is behind under every one of them. A PERSON who holds no WANT counts nothing.
    """
    found = corners(holder.ranking)
    if not found:
        return Fraction(0)
    return max(score(holder, sizes, better) - score(holder, sizes, worse) for sizes in found)


def shortfall(holders: Sequence[Holder], plan: Delivered, plans: Sequence[Delivered]) -> Fraction:
    """The worst shortfall of a plan: the most that another plan can beat it by.

    It is over every set of weights that agrees with every PERSON, and over the other plans.
    At zero or below, no agreeing set of weights puts another plan above it: it is first for
    sure.
    """
    return max(
        (
            sum(
                (
                    most_ahead(holder, other.get(holder.person, {}), plan.get(holder.person, {}))
                    for holder in holders
                ),
                Fraction(0),
            )
            for other in plans
        ),
        default=Fraction(0),
    )


def total(holders: Sequence[Holder], plan: Delivered) -> Fraction:
    """A plan's total under the middle weights: each PERSON's SCORE under theirs, added up."""
    return sum(
        (score(holder, middle(holder.ranking), plan.get(holder.person, {})) for holder in holders),
        Fraction(0),
    )


def first(holders: Sequence[Holder], plans: Sequence[Delivered]) -> tuple[int, bool]:
    """The plan to show first, by its number in ``plans``, and whether it is first for sure.

    It is the plan whose worst shortfall is smallest. Of two with the same, the one with the
    higher total under the middle weights comes first, and of two with the same total too,
    the one that comes first in ``plans``. It is first for sure where no agreeing set of
    weights puts another plan above it.

    A plan that is no worse than another under any agreeing set of weights, and better under
    some, has no larger worst shortfall, and a higher total under the middle weights: they
    lie inside the sets that agree. So it comes before that plan.
    """
    if not plans:
        raise ValueError("there is no plan to rank")
    shortfalls = [shortfall(holders, plan, plans) for plan in plans]
    best = min(
        range(len(plans)), key=lambda number: (shortfalls[number], -total(holders, plans[number]))
    )
    return best, shortfalls[best] <= 0
