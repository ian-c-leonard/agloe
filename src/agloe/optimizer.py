"""The OPTIMIZER, as the rules say it: which of the plans that work is best.

The COMPILER answers whether any plan works. This tries every plan, keeps those that work and
hold nothing needless, and finds the one to show first, as "How the OPTIMIZER ranks the plans
that work" in spec/rules.md says. A plan is who takes part in which OPTION. Like the reference
checker, it tries everything, so it is for small TRIPs: it defines the right ranking.

The weights come from ``weights``: every set that agrees with each PERSON's ranking counts,
and everything is worked out in fractions.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import prod

from agloe import answers
from agloe.answers import Report
from agloe.file import File, Satisfies, Want
from agloe.reference import (
    Routes,
    Who,
    first_shown_with,
    groups_for_each_option,
    works_with,
    worst_case,
)
from agloe.weights import Delivered, Holder, first, middle, most_ahead, score, shortfall

MOST_PLANS_TO_TRY = 65_536  # the most choices of who takes part that the OPTIMIZER tries


class TooLarge(ValueError):
    """The TRIP has more choices of who takes part than the OPTIMIZER here tries."""


@dataclass(frozen=True)
class Rival:
    """The plan that can beat the plan shown first by the most: by its worst shortfall.

    ``who`` is the plan, as for ``Ranked``. ``closer`` names the PERSONs whose SCORE for it
    can be above their SCORE for the plan shown first, under some set of weights that agrees
    with them, in the FILE's order. For each of them, one question would settle the two plans.
    """

    who: Who
    closer: tuple[str, ...]


@dataclass(frozen=True)
class Ranked:
    """The plan that the OPTIMIZER shows first, with what it found on the way.

    ``who`` is the plan: the PERSONs in each OPTION, in the FILE's order of OPTIONs. ``sure``
    says whether it is first for sure: no set of weights that agrees with everybody gives
    another plan a higher total. ``shortfall`` is its worst shortfall: the most that another
    plan's total can be above its own. ``rival`` is the plan that can beat it by that much,
    or None where it is first for sure. ``scores`` gives each PERSON's SCORE for it under the
    middle weights, in the FILE's order of PERSONs. ``unranked`` names the PERSONs who hold a
    WANT that they have not ranked, in the FILE's order. ``report`` is the COMPILER's report on
    the plan: it shows the ITINERARY with those PERSONs in those OPTIONs that "Which ITINERARY
    is shown" puts first.
    """

    who: Who
    sure: bool
    shortfall: Fraction
    rival: Rival | None
    scores: tuple[tuple[str, Fraction], ...]
    unranked: tuple[str, ...]
    report: Report

    @property
    def total(self) -> Fraction:
        """The plan's total: the SCOREs of the PERSONs added up."""
        return sum((each for _, each in self.scores), Fraction(0))


def holders(file: File) -> list[Holder]:
    """What each PERSON has said of the WANTs they hold, in the FILE's order of PERSONs.

    Each PERSON's ranking is the one of the FILE that holds, and the WANTs they hold but have
    not ranked tie at the bottom of it, in the FILE's order. A WANT they hold at 0 is in it
    nowhere. A must and a like weigh above zero, and a must-not and a dislike below.
    """
    found: list[Holder] = []
    for person in file.persons:
        signs = {want.id: sign for want in file.wants if (sign := _sign(want, person.id))}
        ranking = next((each.order for each in file.rankings if each.person == person.id), ())
        ranked = {want for rank in ranking for want in rank}
        rest = tuple(want for want in signs if want not in ranked)
        found.append(Holder(person.id, (*ranking, *((rest,) if rest else ())), signs))
    return found


def _sign(want: Want, person: str) -> int:
    """1 for a must or a like, -1 for a must-not or a dislike, and 0 for anything else."""
    if person in want.musts or person in want.likes:
        return 1
    if person in want.must_nots or person in want.dislikes:
        return -1
    return 0


def unranked(file: File) -> tuple[str, ...]:
    """The PERSONs who hold a WANT, not at 0, that their ranking leaves out."""
    ranked = {(each.person, want) for each in file.rankings for rank in each.order for want in rank}
    return tuple(
        person.id
        for person in file.persons
        if any(_sign(want, person.id) and (person.id, want.id) not in ranked for want in file.wants)
    )


def delivered(file: File, who: Who) -> Delivered:
    """What a plan delivers to each PERSON: a DEGREE OF SATISFACTION for each WANT they hold.

    It is the highest that a FACT states for an OPTION they take part in. Where no FACT says
    whether an OPTION SATISFIES the WANT, and the FILE does not state every OPTION that does,
    the plan counts what it is sure of: nothing for a must or a like, and 10 for a dislike or
    a must-not. Every plan that works keeps each WANT about the whole ITINERARY: it delivers
    10 to a holder for whom it is a must, and nothing to one for whom it is a must-not.
    """
    found: dict[str, dict[str, int]] = {}
    for person in file.persons:
        got: dict[str, int] = {}
        for want in file.wants:
            sign = _sign(want, person.id)
            if not sign:
                continue
            if not want.delivered:
                got[want.id] = 10 if sign > 0 else 0
                continue
            unknown = 0 if sign > 0 else 10
            closed = file.complete_for(want.id) is not None
            got[want.id] = max(
                (
                    _degree(file, option.id, want.id, 0 if closed else unknown)
                    for option, persons in zip(file.options, who, strict=True)
                    if person.id in persons
                ),
                default=0,
            )
        found[person.id] = got
    return found


def _degree(file: File, option: str, want: str, unknown: int) -> int:
    """The DEGREE OF SATISFACTION that a FACT states, or ``unknown`` where none does."""
    stated = file.satisfies(option, want)
    return stated.degree if isinstance(stated, Satisfies) else unknown


def plans_that_work(file: File) -> list[Who]:
    """Every plan that works in the worst case, in the order in which "plan order" puts them.

    It tries every choice of PERSONs for every OPTION that honors the LOCKs. It raises
    ``TooLarge`` where there are more than ``MOST_PLANS_TO_TRY`` of them.
    """
    world = worst_case(file)
    groups = groups_for_each_option(file, world)
    if prod(len(each) for each in groups) > MOST_PLANS_TO_TRY:
        raise TooLarge("this TRIP has too many plans for the OPTIMIZER to try one by one")
    known = Routes(file, world)
    found = [who for who in product(*groups) if works_with(file, world, who, known)]
    return sorted(found, key=lambda who: plan_order(file, who))


def plan_order(file: File, who: Who) -> tuple[int, int, list[int], list[list[int]]]:
    """The order of plans with the same worst shortfall.

    PERSONs take part fewer times first, then fewer OPTIONs, then the OPTIONs listed first in
    the FILE, and then, going through those OPTIONs in the FILE's order, the PERSONs in each,
    as lists in the FILE's order of PERSONs. Python compares lists as the rules do: one
    PERSON at a time, and a list that is the start of the other comes first.
    """
    people = [person.id for person in file.persons]
    used = [index for index, persons in enumerate(who) if persons]
    taking_part = sum(len(persons) for persons in who)
    persons = [sorted(people.index(person) for person in who[index]) for index in used]
    return (taking_part, len(used), used, persons)


def smaller(who: Who) -> list[Who]:
    """Each plan with one PERSON taken out of one OPTION, or one OPTION taken out of it."""
    found: list[Who] = []
    for index, persons in enumerate(who):
        if not persons:
            continue
        outs = [tuple(each for each in persons if each != person) for person in persons]
        for left in (*outs, ()) if len(persons) > 1 else outs:
            found.append((*who[:index], left, *who[index + 1 :]))
    return found


def needless(
    holders: Sequence[Holder], who: Who, plans: Mapping[Who, Delivered], delivers: Delivered
) -> bool:
    """Whether a plan holds something needless.

    It does where a plan that works has one PERSON out of one of its OPTIONs, or one OPTION
    out of it, and no PERSON's SCORE is lower in it under any set of weights that agrees with
    everybody. ``plans`` holds every plan that works, with what it delivers.
    """
    for less in smaller(who):
        other = plans.get(less)
        if other is not None and all(
            _never_lower(holder, other.get(holder.person, {}), delivers.get(holder.person, {}))
            for holder in holders
        ):
            return True
    return False


def _never_lower(holder: Holder, then: Mapping[str, int], now: Mapping[str, int]) -> bool:
    """Whether ``then`` gives the PERSON a SCORE no lower than ``now``, whatever the weights."""
    return shortfall([holder], {holder.person: then}, [{holder.person: now}]) <= 0


def ranked_plans(file: File) -> list[Who]:
    """The plans that the OPTIMIZER ranks: those that work and hold nothing needless.

    They come in the order in which "plan order" puts them.
    """
    every = plans_that_work(file)
    asked = holders(file)
    delivers = {who: delivered(file, who) for who in every}
    return [who for who in every if not needless(asked, who, delivers, delivers[who])]


def rank(file: File) -> Ranked | None:
    """The plan to show first, or None where no plan works in the worst case."""
    ranked = ranked_plans(file)
    if not ranked:
        return None
    asked = holders(file)
    found = [delivered(file, who) for who in ranked]
    best, _ = first(asked, found)
    who = ranked[best]
    report = answers.check(
        file,
        shown=first_shown_with(who),
        works=lambda file, world: works_with(file, world, who),
    )
    behind = shortfall(asked, found[best], found)
    # The rival: of the plans that beat it by its worst shortfall, the first in plan order.
    rival = next(
        (
            other
            for other, gives in zip(ranked, found, strict=True)
            if behind > 0 and shortfall(asked, found[best], [gives]) == behind
        ),
        None,
    )
    return shown_first(file, who, behind, report, rival)


def shown_first(
    file: File, who: Who, behind: Fraction, report: Report, rival: Who | None = None
) -> Ranked:
    """What the OPTIMIZER says of the plan it shows first, given its worst shortfall, its
    report and its rival, where it is not first for sure.

    It is first for sure where its worst shortfall is 0. Each PERSON's SCORE is worked out
    under the middle weights of their ranking.
    """
    gives = delivered(file, who)
    asked = holders(file)
    scores = tuple(
        (holder.person, score(holder, middle(holder.ranking), gives[holder.person]))
        for holder in asked
    )
    beaten_by = None
    if rival is not None:
        theirs = delivered(file, rival)
        closer = tuple(
            holder.person
            for holder in asked
            if most_ahead(holder, theirs[holder.person], gives[holder.person]) > 0
        )
        beaten_by = Rival(rival, closer)
    return Ranked(who, behind <= 0, behind, beaten_by, scores, unranked(file), report)
