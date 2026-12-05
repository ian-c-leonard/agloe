"""How much each PERSON's WANTs weigh, and what follows for the plans that work.

Nobody types a weight. A PERSON ranks the WANTs they hold, most important first, with ties
allowed. A set of weights agrees with the ranking where the sizes of the weights follow it,
the largest first, with equal sizes for WANTs tied in it, and add up to 100. A WANT that the
PERSON holds and has not ranked is free: nothing is assumed of how much it weighs, against the
others or against the ranking, so any size agrees with it. A must or a like
counts its weight by how much of it a plan delivers, and a must-not or a dislike by how much
a plan keeps clear of it. So each PERSON's SCORE lies between 0 and 100. See SCORE in
spec/vocabulary.md, and decision 0009.

The sets of weights that agree with one ranking form a simplex. Its corners are the sets that
share 100 equally among the first so many places of the ranking and give the rest nothing: for
blues, then the pizza, then the view, these are (100, 0, 0), (50, 50, 0) and (33⅓, 33⅓, 33⅓).
Each free WANT adds a corner of its own, where it weighs 100 and the rest nothing. A sum that
grows with each weight, such as how much better one plan is than another for this PERSON, is
largest at a corner. The middle of the simplex is the mean of its corners: (61 1/9,
27 7/9, 11 1/9), the rank-order centroid weights. Everything here is exact, in fractions, so
the same FILE gives the same answer on any machine.

A PERSON's choice between two plans keeps only the weights under which the plan they chose
is at least as good. What is left of the simplex has corners of its own, which
``corners_of`` finds, and the middle of it is the mean of those corners.

Each PERSON's weights are their own, so the most that one plan can beat another by, over the
weights that agree with everybody, is the sum over the PERSONs of the most for each.

The OPTIMIZER compares worst shortfalls and totals to the millionth of a point, as
``to_the_millionth`` rounds them: decision 0014.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from agloe.file import Degree

# What one plan delivers: for each PERSON, the DEGREE OF SATISFACTION of each WANT they hold,
# from 0 to 10. A WANT it does not SATISFY for them is left out, or 0.
type Delivered = Mapping[str, Mapping[str, Degree]]


@dataclass(frozen=True)
class Holder:
    """What one PERSON has said of the WANTs they hold.

    ``ranking`` holds the WANTs, most important first, each place a tuple of the WANTs tied
    there. ``free`` holds the WANTs that the PERSON holds and has not ranked. Every WANT the
    PERSON holds and is not indifferent to is in one of the two, once. ``signs`` gives each of
    them 1, for a must or a like, or -1, for a must-not or a dislike. ``choices`` holds each
    choice of theirs between two plans: what the plan they chose delivered to them, and what
    the other plan delivered, as they saw it.
    """

    person: str
    ranking: tuple[tuple[str, ...], ...]
    signs: Mapping[str, int]
    choices: tuple[tuple[Mapping[str, Degree], Mapping[str, Degree]], ...] = ()
    free: tuple[str, ...] = ()

    @property
    def holds(self) -> bool:
        """Whether the PERSON holds a WANT that they are not indifferent to."""
        return bool(self.ranking or self.free)


def to_the_millionth(value: Fraction) -> Fraction:
    """A worst shortfall or a total as the OPTIMIZER compares it: rounded to the nearest
    millionth of a point, a half going to the even millionth."""
    return round(value, 6)


def corners(
    ranking: Sequence[Sequence[str]], free: Sequence[str] = ()
) -> list[dict[str, Fraction]]:
    """The sizes of the weights at each corner of the sets that agree with a ranking and with
    these free WANTs.

    The first corner shares 100 among the WANTs of the first place, the next among those of
    the first two places, and so on. Then each free WANT in turn weighs 100. A WANT that a
    corner gives nothing is in it at 0.
    """
    wants = [*(want for tied in ranking for want in tied), *free]
    found: list[dict[str, Fraction]] = []
    counted = 0
    for tied in ranking:
        counted += len(tied)
        size = Fraction(100, counted)
        found.append({want: size if at < counted else Fraction(0) for at, want in enumerate(wants)})
    for one in free:
        found.append({want: Fraction(100 if want == one else 0) for want in wants})
    return found


def middle(ranking: Sequence[Sequence[str]], free: Sequence[str] = ()) -> dict[str, Fraction]:
    """The sizes of the middle weights that agree with a ranking and with these free WANTs:
    the mean of the corners.

    For WANTs ranked one after another these are the rank-order centroid weights. For WANTs
    that are all tied, or all free, each has the same size.
    """
    found = corners(ranking, free)
    if not found:
        return {}
    return {
        want: sum((each[want] for each in found), Fraction(0)) / len(found) for want in found[0]
    }


def corners_of(holder: Holder) -> list[dict[str, Fraction]]:
    """The sizes of the weights at each corner of the sets that agree with a PERSON: with
    their ranking and with each of their choices. None where no set agrees with all of them.

    With no choice, these are the corners of the ranking and the free WANTs. Each choice keeps
    the sets under
    which the plan chosen has a SCORE at least as high as the other plan's. That cuts what is
    left with one flat limit. The corners on the side kept stay, and each edge between a corner
    on that side and one on the other is cut where the two plans have the same SCORE: there is
    a new corner. This is the double description method (Motzkin, Raiffa, Thompson and Thrall,
    1953), one limit at a time, in fractions. The corners come largest first, by the size of
    each place of the ranking in turn and then of each free WANT.
    """
    found = holder.__dict__.get("_corners")
    if found is None:
        found = _cut(holder)
        # A Holder is frozen, and its corners never change: they are worked out once.
        holder.__dict__["_corners"] = found
    return [dict(each) for each in found]


def _cut(holder: Holder) -> list[dict[str, Fraction]]:
    """The corners of ``corners_of``, worked out."""
    ranked = len(holder.ranking)
    # Each place of the ranking, then each free WANT as a place of its own that no limit ranks.
    places = (*holder.ranking, *((want,) for want in holder.free))
    if not holder.choices or not places:
        return corners(holder.ranking, holder.free)
    count = len(places)
    # Each limit, as how much each place's size counts for: together, at least 0. First a
    # place of the ranking weighs no less than the next, and the last of them no less than
    # nothing. Then each free WANT weighs no less than nothing.
    limits: list[tuple[Fraction, ...]] = []
    for at in range(count):
        row = [Fraction(0)] * count
        row[at] = Fraction(1)
        if at + 1 < ranked:
            row[at + 1] = Fraction(-1)
        limits.append(tuple(row))
    # The sizes of all the WANTs add up to 100.
    whole = tuple(Fraction(len(tied)) for tied in places)
    # Each corner, by the size of each place, with the limits it holds exactly. Where the
    # first so many places of the ranking share 100, each limit holds but the one after the
    # last of them. Where a free WANT weighs 100, each limit holds but its own.
    shared = 0
    corner: dict[tuple[Fraction, ...], set[int]] = {}
    for last in range(ranked):
        shared += len(places[last])
        sizes = tuple(Fraction(100, shared) if at <= last else Fraction(0) for at in range(count))
        corner[sizes] = set(range(count)) - {last}
    for one in range(ranked, count):
        sizes = tuple(Fraction(100 if at == one else 0) for at in range(count))
        corner[sizes] = set(range(count)) - {one}
    for better, worse in holder.choices:
        # A plan's SCORE adds each size times a share, so the plan chosen gains, over the
        # other, each size times the difference in shares.
        row = tuple(
            sum(
                (
                    Fraction(_share(holder.signs[want], better.get(want, 0)))
                    - _share(holder.signs[want], worse.get(want, 0))
                    for want in tied
                ),
                Fraction(0),
            )
            for tied in places
        )
        if not any(row):
            continue
        number = len(limits)
        limits.append(row)
        gains = {sizes: _times(row, sizes) for sizes in corner}
        kept = {sizes: exact for sizes, exact in corner.items() if gains[sizes] >= 0}
        for sizes, exact in kept.items():
            if gains[sizes] == 0:
                exact.add(number)
        ahead = [sizes for sizes in corner if gains[sizes] > 0]
        behind = [sizes for sizes in corner if gains[sizes] < 0]
        for one in ahead:
            for other in behind:
                both = corner[one] & corner[other]
                # The two are the ends of an edge where the limits that both hold exactly
                # leave a line, with the sizes adding up to 100.
                if _rank([*(limits[each] for each in both), whole]) != count - 1:
                    continue
                part = gains[one] / (gains[one] - gains[other])
                cut = tuple(a + part * (b - a) for a, b in zip(one, other, strict=True))
                kept.setdefault(cut, set()).update(both | {number})
        corner = kept
    return [
        {want: size for tied, size in zip(places, sizes, strict=True) for want in tied}
        for sizes in sorted(corner, reverse=True)
    ]


def _times(row: Sequence[Fraction], sizes: Sequence[Fraction]) -> Fraction:
    """A limit's row times the sizes of the places: at least 0 where the limit holds."""
    return sum((each * size for each, size in zip(row, sizes, strict=True)), Fraction(0))


def _rank(rows: list[tuple[Fraction, ...]]) -> int:
    """How many of these rows are independent of each other: Gaussian elimination, in
    fractions."""
    grid = [list(row) for row in rows]
    found = 0
    for column in range(len(grid[0]) if grid else 0):
        pivot = next((at for at in range(found, len(grid)) if grid[at][column]), None)
        if pivot is None:
            continue
        grid[found], grid[pivot] = grid[pivot], grid[found]
        for at in range(found + 1, len(grid)):
            if grid[at][column]:
                times = grid[at][column] / grid[found][column]
                grid[at] = [
                    each - times * other for each, other in zip(grid[at], grid[found], strict=True)
                ]
        found += 1
    return found


def middle_of(holder: Holder) -> dict[str, Fraction]:
    """The sizes of the middle weights that agree with a PERSON: the mean of the corners of
    ``corners_of``. With no choice, these are the middle weights of their ranking and their
    free WANTs."""
    found = corners_of(holder)
    if not found:
        return {}
    return {
        want: sum((each[want] for each in found), Fraction(0)) / len(found) for want in found[0]
    }


def score(
    holder: Holder, sizes: Mapping[str, Fraction], delivered: Mapping[str, Degree]
) -> Fraction:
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


def _share(sign: int, degree: Degree) -> Degree:
    """What a WANT counts for, out of 10: what is delivered of a must or a like, and what is
    kept clear of a must-not or a dislike."""
    return degree if sign > 0 else 10 - degree


def most_ahead(
    holder: Holder, better: Mapping[str, Degree], worse: Mapping[str, Degree]
) -> Fraction:
    """The most that one plan's SCORE can be above another's for this PERSON.

    It is over every set of weights that agrees with them. Below zero, the first plan is behind
    under every one of them. A PERSON who holds no WANT counts nothing.
    """
    found = corners_of(holder)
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
        (score(holder, middle_of(holder), plan.get(holder.person, {})) for holder in holders),
        Fraction(0),
    )


def first(holders: Sequence[Holder], plans: Sequence[Delivered]) -> tuple[int, bool]:
    """The plan to show first, by its number in ``plans``, and whether it is first for sure.

    It is the plan whose worst shortfall is smallest, to the millionth. Of two with the same,
    the one with the higher total under the middle weights, to the millionth, comes first,
    and of two with the same total too, the one that comes first in ``plans``. It is first
    for sure where its worst shortfall comes to 0.

    A plan that is no worse than another under any agreeing set of weights, and better under
    some, has no larger worst shortfall, and a higher total under the middle weights: they
    lie inside the sets that agree. So it comes before that plan, unless both come to the
    same millionth.
    """
    if not plans:
        raise ValueError("there is no plan to rank")
    shortfalls = [to_the_millionth(shortfall(holders, plan, plans)) for plan in plans]
    best = min(
        range(len(plans)),
        key=lambda number: (shortfalls[number], -to_the_millionth(total(holders, plans[number]))),
    )
    return best, shortfalls[best] <= 0
