"""The OPTIMIZER, as the rules say it: which of the plans that work is best.

The COMPILER answers whether any plan works. This tries every plan, keeps those that work and
hold nothing needless, and finds the one to show first, as "How the OPTIMIZER ranks the plans
that work" in spec/rules.md says. A plan is who takes part in which OPTION, and which likes
and dislikes of WANTs about the whole ITINERARY it keeps. Like the reference checker, it tries
everything, so it is for small TRIPs: it defines the right ranking.

The weights come from ``weights``: every set that agrees with each PERSON's ranking counts,
and everything is worked out in fractions.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, pairwise, product
from math import prod

from agloe import answers, measures
from agloe.answers import Answer, Report
from agloe.file import (
    AtLeast,
    Booking,
    Choice,
    CompleteFor,
    Counts,
    Decision,
    Degree,
    Duration,
    Fact,
    File,
    FirstOf,
    Lock,
    Money,
    Offer,
    Ranking,
    Satisfies,
    Spends,
    StartPreferred,
    TimeOfDay,
    Together,
    Want,
    Window,
    at_or_after,
    date_changes,
    day_of,
    moment_on,
    on_its_date,
)
from agloe.reference import (
    Besides,
    Itinerary,
    Routes,
    Spent,
    Who,
    World,
    any_works,
    first_shown_with,
    groups_for_each_option,
    one_that_works,
    spent,
    works_with,
    worst_case,
)
from agloe.report import date_name
from agloe.weights import (
    Delivered,
    Holder,
    corners_of,
    middle_of,
    most_ahead,
    score,
    shortfall,
    to_the_millionth,
    total,
)

MOST_PLANS_TO_TRY = 65_536  # the most choices of who takes part that the OPTIMIZER tries
# The most OPTIONs that one PERSON can take part in, for the OPTIMIZER to try plan by plan. The
# reference checker tries the orders of each PERSON's OPTIONs, which grow fast with them.
MOST_OPTIONS_EACH = 8
MOST_FIXES_TO_TRY = 4_096  # the most sets of PERSONs to take out of LOCKs that it checks

# The likes and dislikes of WANTs about the whole ITINERARY that a plan keeps: each a WANT and
# the PERSON, in the order in which ``whole_preferences`` lists them.
type Keeps = tuple[tuple[str, str], ...]
# The start that a plan sets for each OPTION whose start it sets: the OPTION, by its id, and
# the time, in the FILE's order of OPTIONs.
type Starts = tuple[tuple[str, int], ...]
# The length that a plan takes for each OPTION whose length it counts as it takes it, as
# ``measured`` says: the OPTION, by its id, and the length, in seconds, in the FILE's order of
# OPTIONs.
type Lengths = tuple[tuple[str, int], ...]
# A plan: who takes part in which OPTION, those likes and dislikes that it keeps, what it
# spends in the scope of each WANT to spend less, the starts that it sets, and the lengths that
# it takes where a WANT counts them.
type Plan = tuple[Who, Keeps, Spent, Starts, Lengths]
# A LOCK, by its id, and a PERSON that it names.
type Pair = tuple[str, str]


class TooLarge(ValueError):
    """The TRIP has more choices of who takes part than the OPTIMIZER here tries."""


@dataclass(frozen=True)
class Rival:
    """The plan that can beat the plan shown first by the most: by its worst shortfall.

    ``who``, ``keeps``, ``spent``, ``starts`` and ``lengths`` are the plan, as for ``Ranked``.
    ``closer``
    names the PERSONs whose SCORE for it can be above their SCORE for the plan shown first,
    under some set of weights that agrees with them, and below it under another, in the FILE's
    order. For each of them, one question would settle the two plans. A PERSON whose SCORE
    for one of the two is no lower under any such set would choose it whatever they were
    asked, so no question to them settles anything.
    """

    who: Who
    closer: tuple[str, ...]
    keeps: Keeps = ()
    spent: Spent = ()
    starts: Starts = ()
    lengths: Lengths = ()

    @property
    def plan(self) -> Plan:
        """The plan itself, as ``Ranked.plan`` gives it."""
        return self.who, self.keeps, self.spent, self.starts, self.lengths


@dataclass(frozen=True)
class Placed:
    """A plan in the OPTIMIZER's ranking.

    ``who``, ``keeps``, ``spent``, ``starts`` and ``lengths`` are the plan, as for ``Ranked``.
    ``shortfall`` is its worst shortfall, against every plan that works, to the millionth.
    ``scores`` gives the SCORE for it under the middle weights of each PERSON who holds a
    WANT, not at 0, in the FILE's order of PERSONs: a PERSON with nothing to weigh has no
    SCORE. ``far_behind`` names the PERSONs
    it leaves far behind, in the same order.
    """

    who: Who
    shortfall: Fraction
    scores: tuple[tuple[str, Fraction], ...]
    far_behind: tuple[str, ...]
    keeps: Keeps = ()
    spent: Spent = ()
    starts: Starts = ()
    lengths: Lengths = ()

    @property
    def total(self) -> Fraction:
        """The plan's total: the SCOREs of the PERSONs added up."""
        return sum((each for _, each in self.scores), Fraction(0))

    @property
    def plan(self) -> Plan:
        """The plan itself, as ``Ranked.plan`` gives it."""
        return self.who, self.keeps, self.spent, self.starts, self.lengths


@dataclass(frozen=True)
class Gain:
    """What the plan shown first could deliver more of to one PERSON, where nobody has said.

    ``options`` are the OPTIONs of the plan that the PERSON takes part in and that no FACT
    says whether they SATISFY ``want``, in the FILE's order. With ``satisfies``, the PERSON
    holds the WANT as a must or a like, and one of these OPTIONs could SATISFY it at 10.
    Without, they dislike it, and none of these OPTIONs might SATISFY it. Of a WANT that
    counts, ``options`` are about the WANT that it names. With ``satisfies``, it prefers more,
    and each of them could SATISFY that WANT. Without, it prefers fewer, and none of them
    might. Of a WANT that counts near a count, with ``exactly``, that many of them could
    SATISFY it and the others not, and otherwise each could, or none might, as brings the count
    nearest to the best. ``rise`` is how much the PERSON's SCORE under the middle weights could
    then rise by.
    """

    person: str
    want: str
    options: tuple[str, ...]
    satisfies: bool
    rise: Fraction
    exactly: int | None = None


@dataclass(frozen=True)
class Unknown:
    """A FACT that nobody has stated, which could raise the best SCORE where it holds.

    The FACT is that ``option`` SATISFIES ``want`` at ``degree``: 10 where a PERSON holds the
    WANT as a must or a like, and 0 where a PERSON dislikes it. ``rise`` is how much the best
    SCORE could rise, as "What any plan that works could gain" says: the millionth it comes to.
    """

    option: str
    want: str
    degree: int
    rise: Fraction


type Priced = str | tuple[str, str]
"""A price that nobody knows: the id of an OFFER that states no price, or of a BOOKING that
states no payment or a payment with no amount, or a rate that no FACT states, from one
currency into another."""


@dataclass(frozen=True)
class UnknownPrice:
    """A price that nobody knows, which could raise the best SCORE where it is found out.

    ``price_of`` is an OFFER that states no price, or a BOOKING that states no payment or a
    payment with no amount, by its id, or a rate from one currency into another that no FACT
    states. ``rise`` is how much the best SCORE could rise where a place of the OFFER costs
    nothing, the BOOKING paid nothing, or one of the first currency is worth nothing in the
    second, as "What any plan that works could gain" says: the millionth it comes to.
    """

    price_of: Priced
    rise: Fraction


@dataclass(frozen=True)
class WentAhead:
    """What the TRIP goes ahead without, of what a PERSON has not said, as it is now.

    ``decision`` is the DECISION that goes ahead without it, made ``by`` a PERSON at the time
    ``at``. ``unranked`` holds the WANTs that ``person`` holds and has not ranked, of those it
    names. Where it is empty, ``person`` holds no WANT, as the DECISION says they held none.
    """

    person: str
    decision: str
    by: str
    at: int
    unranked: tuple[str, ...]


@dataclass(frozen=True)
class Ranked:
    """The plan that the OPTIMIZER shows first, with what it found on the way.

    ``who`` is the plan: the PERSONs in each OPTION, in the FILE's order of OPTIONs. With it,
    ``keeps`` names the likes and dislikes of WANTs about the whole ITINERARY that the plan
    keeps, ``spent`` says what it spends in the scope of each WANT to spend less, and
    ``starts`` gives the start that it sets for each OPTION whose start it sets, as
    ``start_plans`` sets them, and ``lengths`` the length that it takes for each OPTION whose
    length a WANT counts as it takes it, as ``lengths_taken`` gives them. ``sure`` says whether
    it is first for sure: its worst shortfall comes to 0, to the millionth.
    ``shortfall`` is its worst shortfall, to the millionth: the most that another plan's total
    can be above its own. ``rival`` is a plan that can beat it by that much,
    or None where it is first for sure. ``scores`` gives the SCORE for it under the middle
    weights of each PERSON who holds a WANT, not at 0, in the FILE's order of PERSONs, and
    ``far_behind`` names the PERSONs it leaves far behind. ``unranked`` gives each PERSON who
    holds a WANT that they have not ranked, with those WANTs, in the FILE's order, and
    ``no_wants_yet`` names each PERSON who holds no WANT at all. Neither holds what
    ``gone_ahead`` lists: what a DECISION goes ahead without. ``set_aside`` gives each
    PERSON whose rankings and choices do not fit together, with those that the OPTIMIZER sets
    aside, as ``set_aside`` gives them. ``no_amounts`` gives each WANT to spend less that
    names no amounts, with the PERSONs who like it. ``report`` is the COMPILER's report
    on the plan: it shows the ITINERARY with those PERSONs in those OPTIONs that "Which
    ITINERARY is shown" puts first, with those likes as musts, those dislikes as must-nots,
    what it spends as the most it spends and each OPTION whose start it sets starting then.
    ``next`` holds the plans ranked next, as many as were asked for. ``raising_the_lowest``
    holds the plans that raise the lowest SCORE, as ``raising_the_lowest`` lists them.
    ``gains`` says what this plan could deliver more of, where nobody has said, for each
    PERSON and WANT in the FILE's order. ``best`` is the best SCORE:
    the highest total under the middle weights of a plan that works, to the millionth. Each of
    ``unknowns`` is a FACT that nobody has stated or a price that nobody knows, and that
    could raise it, as ``unknowns`` lists them. ``alone`` says whether it is the only plan that
    works and holds nothing needless.
    """

    who: Who
    sure: bool
    shortfall: Fraction
    rival: Rival | None
    scores: tuple[tuple[str, Fraction], ...]
    gains: tuple[Gain, ...]
    far_behind: tuple[str, ...]
    unranked: tuple[tuple[str, tuple[str, ...]], ...]
    no_wants_yet: tuple[str, ...]
    gone_ahead: tuple[WentAhead, ...]
    set_aside: tuple[tuple[str, tuple[str, ...]], ...]
    no_amounts: tuple[tuple[str, tuple[str, ...]], ...]
    report: Report
    next: tuple[Placed, ...]
    raising_the_lowest: tuple[Placed, ...]
    keeps: Keeps
    best: Fraction
    unknowns: tuple[Unknown | UnknownPrice, ...]
    spent: Spent = ()
    starts: Starts = ()
    alone: bool = False
    lengths: Lengths = ()

    @property
    def plan(self) -> Plan:
        """The plan itself: who takes part, what it keeps, what it spends, the starts that it
        sets and the lengths that it takes."""
        return self.who, self.keeps, self.spent, self.starts, self.lengths

    @property
    def total(self) -> Fraction:
        """The plan's total: the SCOREs of the PERSONs added up."""
        return sum((each for _, each in self.scores), Fraction(0))

    @property
    def could_reach(self) -> tuple[tuple[str, Fraction], ...]:
        """The SCORE that each PERSON with something to gain could reach, where each of their
        gains turns out so, in the FILE's order of PERSONs."""
        rises: dict[str, Fraction] = {}
        for gain in self.gains:
            rises[gain.person] = rises.get(gain.person, Fraction(0)) + gain.rise
        return tuple(
            (person, score + rises[person]) for person, score in self.scores if person in rises
        )


def holders(file: File) -> list[Holder]:
    """What each PERSON has said of the WANTs they hold, in the FILE's order of PERSONs.

    Each sign is 1 for a must or a like, and -1 for a must-not or a dislike. A WANT they hold
    at 0 has none. Their ranking and their choices are those that the OPTIMIZER weighs their
    WANTs by: the ones that hold, less those that ``set_aside`` names. The WANTs they hold, not
    at 0, that this ranking does not rank are free, in the FILE's order: nothing is assumed of
    how much they weigh.
    """
    return [_weighed(file, person.id)[0] for person in file.persons]


def set_aside(file: File) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each PERSON whose rankings and choices no set of weights agrees with all at once, with
    the ids of those that the OPTIMIZER sets aside, in the FILE's order of PERSONs and of
    DECISIONs.

    A later one outranks an earlier one of the same PERSON. So they are taken from the last
    in the FILE's order to the first, and each is kept where some set of weights agrees with
    it and with every one kept so far. Each of the others is set aside: it stays in the FILE,
    and the OPTIMIZER weighs the PERSON's WANTs without it. A choice with which no set of
    weights agrees, even alone, is set aside too.
    """
    found: list[tuple[str, tuple[str, ...]]] = []
    for person in file.persons:
        aside = _weighed(file, person.id)[1]
        if aside:
            found.append((person.id, aside))
    return tuple(found)


def _weighed(file: File, person: str) -> tuple[Holder, tuple[str, ...]]:
    """What the OPTIMIZER weighs a PERSON's WANTs by, as ``holders`` gives it, and the ids of
    their rankings and choices that it sets aside, as ``set_aside`` says why, in the FILE's
    order."""
    signs = {want.id: sign for want in file.wants if (sign := _sign(want, person))}
    said = [each for each in file.said if each.person == person]
    whole = _holder(person, signs, said)
    if not whole.holds or corners_of(whole):
        return whole, ()
    kept: list[Ranking | Choice] = []
    aside: list[str] = []
    for each in reversed(said):
        tried = _holder(person, signs, [each, *kept])
        if not tried.holds or corners_of(tried):
            kept.insert(0, each)
        else:
            aside.insert(0, each.id)
    return _holder(person, signs, kept), tuple(aside)


def _holder(person: str, signs: Mapping[str, int], said: Sequence[Ranking | Choice]) -> Holder:
    """A PERSON's WANTs, weighed by these rankings and choices of theirs, in the FILE's order.
    Of rankings, a PERSON has one that holds at most. It weighs only the WANTs that weigh: a
    WANT to spend less that names no amounts is no part of it."""
    named = next((each.order for each in said if isinstance(each, Ranking)), ())
    ranking = tuple(kept for rank in named if (kept := tuple(w for w in rank if w in signs)))
    ranked = {want for rank in ranking for want in rank}
    free = tuple(want for want in signs if want not in ranked)
    choices = tuple(
        (dict(each.chose.delivers), dict(each.over.delivers))
        for each in said
        if isinstance(each, Choice)
    )
    return Holder(person, ranking, signs, choices, free)


def _unranked(file: File, person: str) -> tuple[str, ...]:
    """The WANTs that a PERSON holds, not at 0, that no ranking of theirs that holds ranks, in
    the FILE's order. A ranking that the OPTIMIZER sets aside ranks them all the same: what is
    open about it is what ``set_aside`` says."""
    ranking = next((each.order for each in file.rankings if each.person == person), ())
    ranked = {want for rank in ranking for want in rank}
    return tuple(want.id for want in file.wants if _sign(want, person) and want.id not in ranked)


def _sign(want: Want, person: str) -> int:
    """1 for a must or a like, -1 for a must-not or a dislike, and 0 for anything else, and
    for a WANT that weighs nothing."""
    if not want.weighs:
        return 0
    if person in want.musts:
        return 1
    if person in want.likes:
        return 1
    if person in want.must_nots or person in want.dislikes:
        return -1
    return 0


def unranked(file: File) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each PERSON who holds a WANT, not at 0, that their ranking leaves out, with those WANTs,
    in the FILE's order: what is left for them to rank. A WANT that a DECISION goes ahead
    without their ranking of is left out: that is not open."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for person in file.persons:
        without = _gone_ahead_without(file, person.id)
        free = _unranked(file, person.id)
        left = tuple(want for want in free if without is None or want not in without)
        if left:
            found.append((person.id, left))
    return tuple(found)


def no_amounts(file: File) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each WANT to spend less, that counts or that prefers a time of day that names no
    amounts, with the PERSONs who like it, in the FILE's order of WANTs and of PERSONs: they
    have not said what is fine to spend and what is too much, how many are fine and how many
    too few or too many, or what time is fine and what is too early or too late, so it weighs
    nothing and only breaks ties. A WANT that nobody likes is left out: it asks nothing."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for want in file.wants:
        if want.spends is None and want.counts is None and want.starts_preferred is None:
            continue
        likes = tuple(person.id for person in file.persons if person.id in want.likes)
        if not want.weighs and likes:
            found.append((want.id, likes))
    return tuple(found)


def weighs_nothing(file: File) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each PERSON whose choices between two plans leave a WANT they hold weighing nothing
    under every set of weights that agrees with them, with those WANTs, in the FILE's order of
    PERSONs and of WANTs. A choice weighs WANTs and never moves the amounts of one: where Alex
    chose dinner at 6:45 pm over dinner at 7:30 pm, with nothing else different, the late
    dinner that Alex likes, with 7:30 pm fine, weighs nothing. So the PERSON should be asked
    again what they hold."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for holder in holders(file):
        if not holder.choices or not holder.holds:
            continue
        sizes = corners_of(holder)
        nothing = tuple(want for want in holder.signs if all(not each[want] for each in sizes))
        if sizes and nothing:
            found.append((holder.person, nothing))
    return tuple(found)


def not_counted(file: File) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each WANT in words only, with the PERSONs who hold it not at 0, in the FILE's order of
    WANTs and of PERSONs: the OPTIMIZER counts none of it, and they judge a plan by it. A WANT
    that nobody holds but at 0 is left out: it asks nothing."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for want in file.in_words:
        held = {*want.musts, *want.must_nots, *want.likes, *want.dislikes}
        persons = tuple(person.id for person in file.persons if person.id in held)
        if persons:
            found.append((want.id, persons))
    return tuple(found)


def no_wants_yet(file: File) -> tuple[str, ...]:
    """The PERSONs who hold no WANT at all, not even at 0, in the FILE's order: they have not
    said what they want. A PERSON whom a DECISION goes ahead without, as one who held no WANT,
    is left out: that is not open."""
    return tuple(
        person for person in _holding_nothing(file) if _gone_ahead_without(file, person) != ()
    )


def gone_ahead(file: File) -> tuple[WentAhead, ...]:
    """What the TRIP goes ahead without, of what each PERSON has not said, in the FILE's order
    of PERSONs: each DECISION to go ahead without a PERSON's input, with the gaps that it names
    and that last. A gap that has closed is left out, and so is a DECISION with no gap left.
    One whose PERSON has ranked or chosen since goes ahead without nothing: what they have not
    said is open again."""
    nothing = set(_holding_nothing(file))
    found: list[WentAhead] = []
    for person in (each.id for each in file.persons):
        made = next((each for each in file.going_ahead if each.person == person), None)
        if made is None or made.since:
            continue
        if not made.unranked and person in nothing:
            found.append(WentAhead(person, made.id, made.by, made.at, ()))
        elif kept := tuple(want for want in _unranked(file, person) if want in made.unranked):
            found.append(WentAhead(person, made.id, made.by, made.at, kept))
    return tuple(found)


def _gone_ahead_without(file: File, person: str) -> tuple[str, ...] | None:
    """The WANTs whose ranking by this PERSON a DECISION that holds goes ahead without: none
    where it goes ahead without their saying what they want, and None where no DECISION goes
    ahead without their input, or the PERSON has ranked or chosen since it."""
    return next(
        (each.unranked for each in file.going_ahead if each.person == person and not each.since),
        None,
    )


def _holding_nothing(file: File) -> tuple[str, ...]:
    """The PERSONs who hold no WANT at all, not even at 0, in the FILE's order."""
    held = {
        person
        for want in file.wants
        for person in (*want.musts, *want.likes, *want.must_nots, *want.dislikes, *want.indifferent)
    }
    return tuple(person.id for person in file.persons if person.id not in held)


def delivered(
    file: File,
    who: Who,
    keeps: Keeps = (),
    spends: Spent = (),
    starts: Starts = (),
    lengths: Lengths = (),
) -> Delivered:
    """What a plan delivers to each PERSON: a DEGREE OF SATISFACTION for each WANT they hold.

    It is the highest that a FACT states for an OPTION they take part in. Where no FACT says
    whether an OPTION SATISFIES the WANT, and the FILE does not state every OPTION that does,
    the plan counts what it is sure of: nothing for a must or a like, and 10 for a dislike or
    a must-not. Every plan that works keeps each WANT about the whole ITINERARY for a holder
    for whom it is a must or a must-not: it delivers 10 to a holder for whom it is a must,
    and nothing to one for whom it is a must-not. Of such a WANT that a PERSON likes, it
    delivers 10 where that like is one of ``keeps``, and nothing where it is not. Of one that
    a PERSON dislikes, it delivers nothing where that dislike is one of ``keeps``, and 10
    where it is not. Of a WANT to be together that a PERSON likes, it delivers by how many
    times it has them apart, as ``by_apart`` gives it. Of a WANT to spend less, it delivers by
    what ``spends`` says the plan
    spends in its scope, as ``by_spending`` gives it. Of a WANT that counts, it delivers by
    how many OPTIONs of theirs it counts, as ``counted`` gives them. Of a preference about the
    time of day, it delivers by when the OPTIONs of theirs that it counts start, with the
    starts that ``starts`` sets, as ``by_start`` gives it. An OPTION takes the length that
    ``lengths`` gives it, where it gives one, and otherwise as ``how_long`` says.
    """
    spending = {want.id: amount for want, amount in zip(file.spending, spends, strict=True)}
    found: dict[str, dict[str, Degree]] = {}
    for person in file.persons:
        got: dict[str, Degree] = {}
        for want in file.wants:
            sign = _sign(want, person.id)
            if not sign:
                continue
            if want.spends is not None:
                got[want.id] = by_spending(want.spends, spending[want.id])
                continue
            if want.counts is not None:
                theirs = [
                    option.id
                    for option, persons in zip(file.options, who, strict=True)
                    if person.id in persons
                ]
                got[want.id] = by_count(file, want.counts, theirs, lengths=lengths)
                continue
            if want.starts_preferred is not None:
                theirs = [
                    option.id
                    for option, persons in zip(file.options, who, strict=True)
                    if person.id in persons
                ]
                got[want.id] = by_start(file, want.starts_preferred, theirs, starts, lengths)
                continue
            if want.together is not None and person.id in want.likes:
                got[want.id] = by_apart(file, want, who, person.id)
                continue
            if not want.delivered:
                preferred = person.id in want.likes or person.id in want.dislikes
                kept = not preferred or (want.id, person.id) in keeps
                got[want.id] = 10 if (sign > 0) == kept else 0
                continue
            unknown = 0 if sign > 0 else 10
            closed = file.complete_for(want.id) is not None
            theirs = [
                option.id
                for option, persons in zip(file.options, who, strict=True)
                if person.id in persons
            ]
            degrees = {
                option: _degree(file, option, want.id, 0 if closed else unknown)
                for option in theirs
            }
            if want.each_day is not None:
                got[want.id] = _each_day(file, want.id, degrees, sign)
                continue
            got[want.id] = max(degrees.values(), default=0)
        found[person.id] = got
    return found


def by_count(
    file: File,
    counts: Counts,
    options: Iterable[str],
    hoped: bool = False,
    lengths: Lengths = (),
) -> Degree:
    """What a plan delivers of a WANT that counts to a PERSON who takes part in these OPTIONs:
    of one near a count, the worse of what its two sides deliver, each of what it counts.
    With ``hoped``, each OPTION that nobody has said about turns out as well as it can for
    each side, which is as well as it can for the WANT. ``lengths`` is as for ``how_long``.

    Of one for each day, the mean over its days of what it delivers on each, of the OPTIONs
    that count on that day. Where the TRIP holds none of its days, it asks nothing, and the
    plan delivers 10."""
    taken = list(options)
    if counts.stretch is not None:
        days = file.days_of_stretch(counts.stretch)
        if not days.count:
            return 10
        plain = replace(counts, stretch=None)
        on_days = by_its_days(file, counts, taken)
        summed = sum(
            (Fraction(by_count(file, plain, each, hoped, lengths)) for each in on_days.values()),
            Fraction(0),
        )
        return summed / days.count
    return min(side.delivers(counted(file, side, taken, hoped, lengths)) for side in counts.sides)


def by_its_days(file: File, counts: Counts, options: Iterable[str]) -> dict[int, list[str]]:
    """The OPTIONs of these on each day of a WANT that counts for each day, by its days in
    order, each with those that count on that day, and none on a day with none."""
    if counts.stretch is None:
        raise ValueError("a WANT that counts for the whole TRIP has no days")
    days = file.days_of_stretch(counts.stretch)
    found: dict[int, list[str]] = {day: [] for day in range(days.first, days.first + days.count)}
    for option in options:
        day = days.on.get(option)
        if day is not None and day in found:
            found[day].append(option)
    return found


def counted(
    file: File,
    counts: Counts,
    options: Iterable[str],
    hoped: bool = False,
    lengths: Lengths = (),
) -> int | None:
    """How many of these OPTIONs, those a PERSON takes part in, a WANT that counts counts, or
    of a WANT for more time or for less, how long they take in all, in seconds, as
    ``how_long`` gives it with ``lengths``. None: nobody knows how long one of them takes, for
    less time. For more time, one that nobody knows the length of adds nothing: that is what
    the plan is sure of.

    Each counts once, whatever its DEGREE OF SATISFACTION, where ``counts_option`` says so.
    """
    taken = [option for option in options if counts_option(file, counts, option, hoped)]
    if not counts.time:
        return len(taken)
    each = [how_long(file, option, lengths, bool(counts.more)) for option in taken]
    known = [length for length in each if length is not None]
    if counts.more:
        return sum(known)
    return None if len(known) < len(each) else sum(known)


def counts_option(file: File, counts: Counts, option: str, hoped: bool = False) -> bool:
    """Whether a WANT that counts counts this OPTION, where a PERSON who likes it takes part.

    The plan counts what it is sure of: of a WANT that prefers more, each OPTION that a FACT
    says SATISFIES the WANT it names, and of one that prefers fewer or less time, each that
    might. With ``hoped``, each OPTION that nobody has said about turns out as well as it can
    for the PERSON instead. Of a WANT that counts near a count, each of its sides counts. One
    for each day counts only an OPTION that counts on one of its days.
    """
    if counts.more is None:
        raise ValueError("a WANT that counts near a count counts on each of its sides")
    if counts.stretch is not None and option not in file.days_of_stretch(counts.stretch).on:
        return False  # it counts on none of the WANT's days
    might = file.complete_for(counts.of) is None and counts.more == hoped
    return _degree(file, option, counts.of, 10 * might) > 0


def how_long(file: File, option: str, lengths: Lengths = (), more: bool = False) -> int | None:
    """How long an OPTION takes, in seconds, as a WANT for less time counts it, or with
    ``more`` one for more time: what a plan is sure of. Where ``lengths`` gives the length
    that the plan takes, as ``lengths_taken`` finds it, that. Otherwise a CONTROLLABLE duration
    takes its shortest value, which the plan chooses, and a CONTINGENT one its longest, or for
    more time its shortest, which the world may choose. None: nobody knows."""
    for each, length in lengths:
        if each == option:
            return length
    duration = file.duration_given(option)
    if duration is None:
        return None
    if duration.controllable or duration.longest is None or more:
        return duration.shortest
    return duration.longest


def counts_start(file: File, preferred: StartPreferred, option: str) -> bool:
    """Whether a preference about the time of day counts this OPTION, where a PERSON who likes
    it takes part: the OPTION might SATISFY the WANT that it names, as a WANT for fewer of
    them counts it."""
    return counts_option(file, Counts(preferred.of, more=False), option)


def start_of(file: File, option: str, starts: Starts = ()) -> int | None:
    """When an OPTION starts, as a preference about the time of day counts it: the start that
    ``starts`` sets for it, or its fixed start. None: nobody knows, as where the planners
    choose when it starts and the plan does not set it."""
    for each, moment in starts:
        if each == option:
            return moment
    start = file.start_given(option)
    return None if start is None else start.at


def length_read(
    file: File, preferred: StartPreferred, option: str, lengths: Lengths = ()
) -> int | None:
    """How long an OPTION takes, as a preference about when an OPTION is over reads it, which
    ``how_long`` gives with ``lengths``: what the plan is sure of, as a WANT for less time
    counts it where it prefers earlier, and one for more time where it prefers later. None for
    one about when it starts, which reads no length, and where nobody knows."""
    return how_long(file, option, lengths, bool(preferred.later)) if preferred.ends else None


def by_start(
    file: File,
    preferred: StartPreferred,
    options: Iterable[str],
    starts: Starts = (),
    lengths: Lengths = (),
) -> Degree:
    """What a plan delivers of a preference about the time of day to a PERSON who takes part in
    these OPTIONs: the worst of what each of them that it counts delivers, by when it starts,
    as ``start_of`` gives it, or by when it is over, for a preference about that, with the
    lengths that ``length_read`` reads. 10 where it counts none of them: it asks nothing."""
    counted = [option for option in options if counts_start(file, preferred, option)]
    return min(
        (
            preferred.delivers(
                start_of(file, option, starts), length_read(file, preferred, option, lengths)
            )
            for option in counted
        ),
        default=10,
    )


def start_bounds(file: File, option: str) -> list[tuple[int, int]] | None:
    """The stretches of time in which the planners can start an OPTION, as a plan sets its
    start: from the earliest to the latest start of each of its windows, within the TRIP, or
    the TRIP itself for a start at any time. A latest end bounds the start too. None where the
    planners do not choose when it starts, where a time of a window moves with the plan, or
    where nothing bounds a window on one side."""
    start = file.start(option)
    if start is None or start.at is not None or start.moving():
        return None
    opens, closes = file.trip_opens(), file.trip_closes()
    found: list[tuple[int, int]] = []
    for window in start.windows or (Window(),):
        earliest = max((t for t in (window.earliest, opens) if t is not None), default=None)
        latest = min(
            (t for t in (window.latest, window.ends_by, closes) if t is not None), default=None
        )
        if earliest is None or latest is None:
            return None
        if earliest <= latest:
            found.append((earliest, latest))
    return found or None


def keeping_start(file: File, option: str, earliest: int, latest: int) -> File:
    """The FILE with the start of an OPTION, which the planners choose, kept from ``earliest``
    to ``latest``: each window of its start cut to that stretch, leaving out each window that
    holds no start in it, or one such window where it can start at any time. Its start is
    still one that the planners choose. It raises ``ValueError`` where no window is left."""
    start = file.start(option)
    if start is None or start.at is not None:
        return file
    windows: list[Window] = []
    for window in start.windows or (Window(),):
        lo = earliest if window.earliest is None else max(window.earliest, earliest)
        hi = latest if window.latest is None else min(window.latest, latest)
        if lo <= hi and (window.ends_by is None or lo <= window.ends_by):
            windows.append(Window(lo, hi, window.ends_by, (None, None, window.counted[2])))
    if not windows:
        raise ValueError(f"no window of the start of {option} holds a start in that stretch")
    kept = replace(start, windows=tuple(windows))
    return replace(file, facts=tuple(kept if fact is start else fact for fact in file.facts))


def with_starts(file: File, starts: Starts) -> File:
    """The FILE with each OPTION that ``starts`` sets starting at the time it sets, as
    ``keeping_start`` keeps it."""
    for option, moment in starts:
        file = keeping_start(file, option, moment, moment)
    return file


def windows_of(file: File, world: World, options: Iterable[str]) -> World:
    """The world with the windows of the starts of these OPTIONs as the FILE states them: a
    world holds them as the FILE that it was made from does."""
    terms = dict(world.terms)
    for option in options:
        start = file.start(option)
        if start is not None and option in terms:
            terms[option] = replace(terms[option], windows=start.windows)
    return replace(world, terms=terms)


def setting(file: File, world: World, starts: Starts, lengths: Lengths = ()) -> tuple[File, World]:
    """The FILE and a world of it with each OPTION that ``starts`` sets starting at the time it
    sets, and each that ``lengths`` gives taking the length that it gives, as ``with_lengths``
    has it."""
    file = with_lengths(with_starts(file, starts), lengths)
    world = windows_of(file, world, (option for option, _ in starts))
    if not lengths:
        return file, world
    terms = dict(world.terms)
    for option, length in lengths:
        each = terms[option]
        if each.chosen is None:
            continue
        stretch = None if each.stretch is None else (length, length)
        terms[option] = replace(
            each, shortest=length, longest=length, chosen=(length, length), stretch=stretch
        )
    return file, replace(world, terms=terms)


def with_lengths(file: File, lengths: Lengths) -> File:
    """The FILE with each OPTION that ``lengths`` gives, whose length the planners choose,
    taking the length that it gives: its CONTROLLABLE duration runs from that length to that
    length. The planners still choose it."""
    given = dict(lengths)
    if not given:
        return file
    return replace(
        file,
        facts=tuple(
            replace(fact, shortest=given[fact.option], longest=given[fact.option])
            if isinstance(fact, Duration) and fact.controllable and fact.option in given
            else fact
            for fact in file.facts
        ),
    )


def _preferred_in(file: File, option: str, persons: Iterable[str]) -> list[StartPreferred]:
    """The preferences about the time of day that count this OPTION and that one of these
    PERSONs likes, in the FILE's order of WANTs."""
    taking = set(persons)
    return [
        want.starts_preferred
        for want in file.wants
        if want.starts_preferred is not None
        and taking & set(want.likes)
        and counts_start(file, want.starts_preferred, option)
    ]


def to_set(file: File, who: Who) -> list[str]:
    """The OPTIONs whose start a plan with these PERSONs in these OPTIONs sets, in the FILE's
    order: each in which a PERSON who likes a preference about the time of day that counts it
    takes part, and whose start the planners choose within times that bound it, as
    ``start_bounds`` gives them."""
    return [
        option.id
        for option, persons in zip(file.options, who, strict=True)
        if _preferred_in(file, option.id, persons) and start_bounds(file, option.id) is not None
    ]


def nearest_start(
    works: Callable[[int, int], bool], bounds: Sequence[tuple[int, int]], time: int
) -> int | None:
    """The start nearest to ``time`` with which a plan works, within ``bounds``, the earlier of
    two as near, or None where none works.

    ``works`` says whether the plan works with the start kept from one time to another, as
    ``keeping_start`` keeps it, of a stretch that holds a time of ``bounds``. A wider stretch
    never stops a plan working, so the distance to the nearest is found by halving. Where the
    plan works at the time itself, that is the nearest, and nothing is halved.
    """
    first = min(earliest for earliest, _ in bounds)
    last = max(latest for _, latest in bounds)

    def within(earliest: int, latest: int) -> bool:
        earliest, latest = max(earliest, first), min(latest, last)
        if not any(lo <= latest and earliest <= hi for lo, hi in bounds):
            return False
        return works(earliest, latest)

    if within(time, time):
        return time
    beyond = max(time - first, last - time, 0)
    if not within(time - beyond, time + beyond):
        return None
    near = -1
    while beyond - near > 1:
        middle = (near + beyond) // 2
        if within(time - middle, time + middle):
            beyond = middle
        else:
            near = middle
    # Nothing nearer works, so the start that works is one of the two ends.
    return time - beyond if within(time - beyond, time - beyond) else time + beyond


def on_date(bounds: Sequence[tuple[int, int]], day: int, zone: str) -> list[tuple[int, int]]:
    """The parts of these stretches of time that lie on a date, on the clocks of a zone, in
    their order. Where the clocks show the date twice, both parts are there."""
    found: list[tuple[int, int]] = []
    for earliest, latest in bounds:
        marks = sorted({earliest, *date_changes(zone, earliest, latest)})
        for start, after in pairwise([*marks, latest + 1]):
            if day_of(start, zone) == day:
                found.append((start, after - 1))
    return found


def named_times(
    file: File, preferred: StartPreferred, option: str, bounds: Sequence[tuple[int, int]]
) -> list[tuple[int, Sequence[tuple[int, int]]]]:
    """The times that a preference about the time of day names for the start of an OPTION that
    it counts, whose start can lie within ``bounds``, each with the stretches of the starts
    nearest to which it sets one, earliest first, as "The times a plan is set at" says.

    For a preference about when an OPTION starts, the time that it states as fine, or as best,
    on each date on which the OPTION can start, by its clocks, with the starts on that date.
    For one about when an OPTION is over, the start from which it is over at the time that it
    states as fine, on each date on which it can be over, with the starts from which it is
    over on that date: an OPTION that takes two hours, and is fine over by 8:30 pm, has 6:30
    pm. For one that names no times, the latest start of ``bounds`` where it prefers later,
    and the earliest where it prefers earlier, as also where nobody knows how long the OPTION
    takes, for one about when it is over.
    """
    first = min(earliest for earliest, _ in bounds)
    last = max(latest for _, latest in bounds)
    length = length_read(file, preferred, option) if preferred.ends else 0
    if preferred.fine is None or length is None:
        return [(last if preferred.later else first, bounds)]
    fine, zone = preferred.fine, preferred.zone
    # The stretches of the moments that it reads: the starts, or the ends.
    read = [(earliest + length, latest + length) for earliest, latest in bounds]
    days = {
        day
        for earliest, latest in read
        for day in range(day_of(earliest, zone), day_of(latest, zone) + 1)
    }
    found: list[tuple[int, Sequence[tuple[int, int]]]] = []
    for day in sorted(days):
        there = [
            (earliest - length, latest - length) for earliest, latest in on_date(read, day, zone)
        ]
        if there:
            found.append((moment_on(day, fine, zone) - length, there))
    return found


def starts_for(file: File, who: Who, option: str, works: Callable[[File], bool]) -> list[int]:
    """The starts of one OPTION that the plans with these PERSONs in these OPTIONs set, earliest
    first, as "The times a plan is set at" says.

    First each start that works nearest to a time that somebody named: the times that each
    preference about the time of day that counts the OPTION, and that a PERSON in it likes,
    names, as ``named_times`` gives them, each of the starts that it gives with it. Then each
    start that works nearest to the midpoint of two starts found
    next to each other on one date, by the clocks of the first such preference, to the minute
    below. ``works`` says whether those PERSONs in those OPTIONs work in a FILE.
    """
    persons = dict(zip((each.id for each in file.options), who, strict=True))[option]
    preferred = _preferred_in(file, option, persons)
    bounds = start_bounds(file, option)
    if bounds is None or not preferred:
        return []

    def nearest(time: int, within: Sequence[tuple[int, int]] = bounds) -> list[int]:
        def fits(earliest: int, latest: int) -> bool:
            return works(keeping_start(file, option, earliest, latest))

        start = nearest_start(fits, within, time)
        if start is None:
            return []
        other = 2 * time - start
        if start < time and any(lo <= other <= hi for lo, hi in within) and fits(other, other):
            return [start, other]
        return [start]

    times = [time for each in preferred for time in named_times(file, each, option, bounds)]
    found = sorted({start for time, there in times for start in nearest(time, there)})
    zone = preferred[0].zone
    middles: list[int] = []
    for one, other in pairwise(found):
        if day_of(one, zone) == day_of(other, zone):
            middle = (one + other) // 2
            middles.append(middle - middle % 60)
    more = {start for time in middles for start in nearest(time)}
    return sorted({*found, *more})


def start_plans(file: File, who: Who, works: Callable[[File], bool]) -> list[Starts]:
    """The starts that the plans with these PERSONs in these OPTIONs set, as "The times a plan
    is set at" says.

    They set the start of each OPTION that ``to_set`` gives, in id order and its reverse,
    each at every start that ``starts_for`` gives it, with those before it set. So
    each set of starts is one plan. ``works`` says whether those PERSONs in those OPTIONs work
    in a FILE. Where they do not work in this one, there is none.
    """

    def from_here(file: File, options: Sequence[str], before: Starts) -> list[Starts]:
        if not options:
            return [before]
        found: list[Starts] = []
        for moment in starts_for(file, who, options[0], works):
            here = keeping_start(file, options[0], moment, moment)
            found += from_here(here, options[1:], (*before, (options[0], moment)))
        return found

    # Choosing a time for one OPTION can preclude a better start for another.
    # Search from both ends of a stable order, then report in the FILE's order.
    listed = to_set(file, who)
    if len(listed) < 2:
        return from_here(file, listed, ())
    ordered = sorted(listed)
    schedules: set[Starts] = set()
    for order in (ordered, ordered[::-1]):
        for starts in from_here(file, order, ()):
            by_option = dict(starts)
            schedules.add(tuple((option, by_option[option]) for option in listed))
    return sorted(schedules)


def _each_day(file: File, want: str, degrees: Mapping[str, int], sign: int) -> Degree:
    """What a plan delivers to a holder of a WANT for each day: the mean over its days.

    ``degrees`` gives the DEGREE OF SATISFACTION of each OPTION the holder takes part in, as
    the plan counts it. On each day, the plan delivers the highest of an OPTION that counts
    on that day, and nothing on a day with none. Where the TRIP holds none of the WANT's
    days, the WANT asks nothing: the plan delivers 10 of a like and nothing of a dislike.
    """
    days = file.days(want)
    if not days.count:
        return 10 if sign > 0 else 0
    best: dict[int, int] = {}
    for option, degree in degrees.items():
        day = days.on.get(option)
        if day is not None:
            best[day] = max(best.get(day, 0), degree)
    return Fraction(sum(best.values()), days.count)


def could_gain(file: File, who: Who, spends: Spent = (), lengths: Lengths = ()) -> tuple[Gain, ...]:
    """What a plan could deliver more of, where nobody has said, as "What the plan shown first
    could gain" says: for each PERSON in the FILE's order, and each WANT in the FILE's order.

    It counts what the plan is sure of, as ``delivered`` does, and what it would deliver where
    each OPTION that nobody has said about turns out as well as it can. ``spends`` is what the
    plan spends in the scope of each WANT to spend less, and ``lengths`` the lengths that it
    takes.
    """
    gives = delivered(file, who, (), spends, (), lengths)
    found: list[Gain] = []
    for holder in holders(file):
        sizes = middle_of(holder)
        theirs = [
            option.id
            for option, persons in zip(file.options, who, strict=True)
            if holder.person in persons
        ]
        for want in file.wants:
            sign = holder.signs.get(want.id, 0)
            counts = want.counts
            if sign and counts is not None and file.complete_for(counts.of) is None:
                # Of a WANT that counts, where the OPTIONs that nobody has said about turn
                # out as well as they can: those SATISFY the WANT it names where it prefers
                # more, and do not where it prefers fewer. Near a count, as many of them as
                # bring the count nearest to the best count do.
                unknown = tuple(
                    option for option in theirs if file.satisfies(option, counts.of) is None
                )
                if counts.stretch is not None:
                    # Only an OPTION that counts on one of its days can change it.
                    on = file.days_of_stretch(counts.stretch).on
                    unknown = tuple(option for option in unknown if option in on)
                best = by_count(file, counts, theirs, hoped=True, lengths=lengths)
                rise = sizes[want.id] * abs(best - gives[holder.person][want.id]) / 10
                if unknown and rise:
                    found.append(
                        _gain_of_a_count(file, (holder.person, want.id), theirs, unknown, rise)
                    )
                continue
            if not sign or not want.delivered or file.complete_for(want.id) is not None:
                continue
            unknown = tuple(option for option in theirs if file.satisfies(option, want.id) is None)
            if want.each_day is not None:
                # Only an OPTION that counts on one of the WANT's days can change what the
                # plan delivers of it, each on its own day.
                on = file.days(want.id).on
                unknown = tuple(option for option in unknown if option in on)
            if not unknown:
                continue

            # What each OPTION could deliver, where those nobody has said about turn out as
            # well as they can for this PERSON.
            could = {
                option: (10 if sign > 0 else 0)
                if option in unknown
                else _degree(file, option, want.id, 0)
                for option in theirs
            }
            if want.each_day is not None:
                best: Degree = _each_day(file, want.id, could, sign)
            else:
                best = max(could.values(), default=0)
            rise = sizes[want.id] * abs(best - gives[holder.person][want.id]) / 10
            if rise:
                found.append(Gain(holder.person, want.id, unknown, sign > 0, rise))
    return tuple(found)


@dataclass(frozen=True)
class Without:
    """The days on which a plan delivers nothing of a WANT for each day that a PERSON likes.

    ``days`` are those days, in their order, each as the number that ``day_of`` gives it.
    ``rise`` is how much the PERSON's SCORE under the middle weights could rise, where what
    nobody has said yet delivered the WANT at 10 on each of them: nothing, where a FACT says
    that the set of OPTIONs that SATISFY the WANT is COMPLETE.
    """

    person: str
    want: str
    days: tuple[int, ...]
    rise: Fraction


@dataclass(frozen=True)
class Question:
    """A question of the OPTIMIZER's report, with ``change``: how much its answer could
    change the SCORE of ``person``.

    ``about`` is what it asks. None asks which of the plan shown first and its rival the
    PERSON would rather have. An ``Unknown`` asks whether a FACT that nobody has stated holds,
    and an ``UnknownPrice`` what a price that nobody knows is: ``change`` is how much the best
    SCORE could rise, and it has no ``person``. A ``Without``
    asks what could deliver a WANT for each day on its days, where the SCORE could rise.
    """

    person: str | None
    change: Fraction
    about: Unknown | UnknownPrice | Without | None


def questions(file: File, ranked: Ranked) -> tuple[Question, ...]:
    """The questions of the OPTIMIZER's report on the plan shown first, the one whose answer
    could change a SCORE the most first.

    Where two could change a SCORE by as much, to the millionth, one about the rival comes
    first, then one about a FACT, then one about days. Of two about the rival, the FILE's
    order of PERSONs decides; of two about a FACT, the order of ``Ranked.unknowns``; and of
    two about days, the FILE's order of PERSONs and then of WANTs.
    """
    found: list[tuple[int, tuple[int, ...], Question]] = []
    persons = {person.id: number for number, person in enumerate(file.persons)}
    wants = {want.id: number for number, want in enumerate(file.wants)}
    if ranked.rival is not None:
        gives = delivered(file, *ranked.plan)
        rival = ranked.rival
        theirs = delivered(file, *rival.plan)
        for holder in holders(file):
            if holder.person in ranked.rival.closer:
                ahead = most_ahead(holder, theirs[holder.person], gives[holder.person])
                found.append((0, (persons[holder.person],), Question(holder.person, ahead, None)))
    found += [
        (1, (number,), Question(None, each.rise, each))
        for number, each in enumerate(ranked.unknowns)
    ]
    found += [
        (2, (persons[each.person], wants[each.want]), Question(each.person, each.rise, each))
        for each in days_without(file, ranked.who)
        if each.rise
    ]
    found.sort(key=lambda item: (-to_the_millionth(item[2].change), item[0], item[1]))
    return tuple(question for _, _, question in found)


def _gain_of_a_count(
    file: File,
    gain: tuple[str, str],
    theirs: Sequence[str],
    unknown: tuple[str, ...],
    rise: Fraction,
) -> Gain:
    """What a plan could gain of a WANT that counts, for a PERSON who takes part in ``theirs``,
    where ``unknown`` turn out as well as they can: each of them SATISFIES the WANT that it
    names where it prefers more, and none does where it prefers fewer. Near a count, as many
    as bring the count nearest to the best count do: each, none or exactly so many.
    ``gain`` is the PERSON and the WANT."""
    person, want = gain
    counts = next(each.counts for each in file.wants if each.id == want)
    if counts is None:
        raise ValueError(f"{want} is no WANT that counts")
    if counts.more is not None:
        return Gain(person, want, unknown, counts.more, rise)
    if counts.fine is None:
        raise ValueError(f"{want} names no best count")
    sure = counted(file, Counts(counts.of, True), theirs) or 0
    needed = min(max(counts.fine - sure, 0), len(unknown))
    if needed in (0, len(unknown)):
        return Gain(person, want, unknown, needed > 0, rise)
    return Gain(person, want, unknown, True, rise, needed)


def supposable(file: File) -> list[tuple[str, str, int]]:
    """Each FACT that nobody has stated and that the OPTIMIZER supposes, as "What any plan that
    works could gain" says: an OPTION, a WANT and a DEGREE OF SATISFACTION. They come in the
    FILE's order of OPTIONs, and of WANTs for one OPTION, a FACT at 10 before one at 0.
    """
    # A WANT that counts, names its counts and that somebody likes: a FACT at 10 about the
    # WANT it names can raise what a plan delivers of it where it prefers more, and one at 0
    # where it prefers fewer.
    counting = {
        (want.counts.of, side.more)
        for want in file.wants
        if want.counts and want.weighs and want.likes
        for side in want.counts.sides
    }
    found: list[tuple[str, str, int]] = []
    for option in file.options:
        for want in file.wants:
            if not want.delivered or file.complete_for(want.id) is not None:
                continue
            if file.satisfies(option.id, want.id) is not None:
                continue
            if want.each_day is not None and option.id not in file.days(want.id).on:
                continue
            if want.musts or want.likes or (want.id, True) in counting:
                found.append((option.id, want.id, 10))
            if want.dislikes or (want.id, False) in counting:
                found.append((option.id, want.id, 0))
    return found


def supposing(file: File, option: str, want: str, degree: int) -> File:
    """The FILE with one more FACT, not written in it: this OPTION SATISFIES this WANT at this
    DEGREE OF SATISFACTION."""
    fact = Satisfies(_unused_id(file), option, want, degree)
    return replace(file, facts=(*file.facts, fact))


def _unused_id(file: File) -> str:
    """An id that no record of the FILE has."""
    taken = set(file.ids)
    number = 0
    while f"supposed-{number}" in taken:
        number += 1
    return f"supposed-{number}"


class Trying:
    """How the OPTIMIZER tries the plans of a FILE: each choice of PERSONs for each OPTION that
    honors the LOCKs, each checked by the rules.

    It raises ``TooLarge`` where there are more than ``MOST_PLANS_TO_TRY`` such choices, or
    where a PERSON can take part in more than ``MOST_OPTIONS_EACH`` OPTIONs: the rules try each
    order of a PERSON's OPTIONs. ``compiler`` tries fewer choices, each with the solver.
    """

    def __init__(self, file: File) -> None:
        self.file = file
        self.world = worst_case(file)
        self._known: Routes | None = None
        self._reached: World | None = None

    @property
    def known(self) -> Routes:
        """The routes of the worst case, once a plan asks for them."""
        if self._known is None:
            self._known = Routes(self.file, self.world)
        return self._known

    def groups(self) -> list[list[tuple[str, ...]]]:
        """For each OPTION, in the FILE's order, each group of PERSONs to try in it."""
        groups = groups_for_each_option(self.file, self.world)
        if prod(len(each) for each in groups) > MOST_PLANS_TO_TRY:
            raise TooLarge("this TRIP has too many plans for the OPTIMIZER to try one by one")
        most = max(
            (
                sum(any(person.id in group for group in each) for each in groups)
                for person in self.file.persons
            ),
            default=0,
        )
        if most > MOST_OPTIONS_EACH:
            raise TooLarge(
                "a PERSON of this TRIP can take part in too many OPTIONs for the OPTIMIZER to"
                " try its plans one by one"
            )
        return groups

    def works(self, file: File, world: World, who: Who) -> bool:
        """Whether an ITINERARY with these PERSONs in these OPTIONs, and nobody else, works
        in this world of this FILE."""
        return works_with(file, world, who, self.known)

    def cheapest(self, file: File, world: World, who: Who, mosts: Mosts) -> Spent | None:
        """The least amounts that such an ITINERARY spends within these mosts, as
        ``_cheapest_within`` finds them."""
        return _cheapest_within(file, world, who, self.known, mosts)

    def shown(self, file: File, world: World, who: Who) -> Itinerary | None:
        """The ITINERARY with these PERSONs in these OPTIONs, and nobody else, that "Which
        ITINERARY is shown" puts first in this world of this FILE, or None."""
        return first_shown_with(who)(file, world)

    def reaching(self, world: World) -> World:
        """This world of the FILE, or of the FILE with starts set, with each OPTION that a
        WANT for more time might count able to take longer, as ``reaching`` gives it."""
        if self._reached is None:
            self._reached = reaching(self.file)
        reached = self._reached.terms
        return replace(
            world,
            terms={
                option: replace(
                    terms,
                    stretch=reached[option].stretch,
                    ends_soonest=reached[option].ends_soonest,
                )
                for option, terms in world.terms.items()
            },
        )

    def report(self, file: File, who: Who, starts: Starts, lengths: Lengths = ()) -> Report:
        """The COMPILER's report on the plan with these PERSONs in these OPTIONs, starting
        the OPTIONs it sets at these starts, and taking these lengths."""
        return answers.check(
            file,
            shown=lambda file, world: first_shown_with(who)(*setting(file, world, starts, lengths)),
            works=lambda file, world: works_with(*setting(file, world, starts, lengths), who),
        )


type Tries = Callable[[File], Trying]
"""How the plans of each FILE are tried: by the rules, or with the solver."""


def best_score(file: File, every: Sequence[Plan]) -> Fraction:
    """The best SCORE of these plans: the highest total under the middle weights, to the
    millionth."""
    asked = holders(file)
    return to_the_millionth(max(total(asked, delivered(file, *plan)) for plan in every))


def best_of(file: File, tries: Tries = Trying) -> Fraction | None:
    """The best SCORE of the TRIP: the highest total under the middle weights of a plan that
    works in the worst case and holds nothing needless, to the millionth, or None where no
    plan works. ``tries`` is how plans are tried, as for ``plans_that_work``."""
    every = plans_that_work(file, tries)
    file = _with_fewest_of(file, every, tries)
    return best_score(file, ranked_plans(file, every, tries=tries)) if every else None


def _with_fewest_of(file: File, every: Sequence[Plan], tries: Tries = Trying) -> File:
    """The FILE with the fewest times apart worked out from these plans of it that work,
    where it does not say them yet, as ``apart_least`` works them out from the plans of the
    TRIP: the FILE is the TRIP, with each LOCK that lists OPTIONs on the first that is still
    possible. Otherwise it works them out as ``apart_least`` does, with ``tries``."""
    if not to_work_out(file):
        return file
    if file.firsts:
        return apart_least(file, tries)
    return with_fewest(file, fewest_of(file, [who for who, *_ in every]))


def taking_part(file: File) -> frozenset[tuple[str, str]]:
    """Each OPTION and PERSON where some plan that works in the worst case has the PERSON in
    the OPTION, by their ids. Every plan that works counts, also one that holds something
    needless."""
    return frozenset(
        (option.id, person)
        for who, *_ in plans_that_work(file)
        for option, persons in zip(file.options, who, strict=True)
        for person in persons
    )


def weigh(file: File, options: Sequence[str] | None = None) -> measures.Weighed:
    """What each PIN rules out, and what hangs on the ways, by trying every plan, as
    ``measures.weigh`` says. A PIN has the TRIP's fewest times apart, as ``apart_least``
    says."""
    return measures.weigh(apart_least(file), best_of, taking_part, answers.taking_firsts, options)


def unknowns(
    file: File,
    every: Sequence[Plan],
    ranked: Sequence[Plan] | None = None,
    tries: Tries = Trying,
) -> tuple[Unknown | UnknownPrice, ...]:
    """Each FACT that nobody has stated and each price that nobody knows that could raise the
    best SCORE of ``every``, the plans that work, as "What any plan that works could gain"
    says. ``ranked`` is those of them that hold nothing needless, where they are known.

    The one that could raise it most comes first, and then the order of ``supposable``, and
    then of ``supposable_prices``. Each plan counts what it delivers with the FACT, as
    ``delivered`` does, and the best SCORE is of those that hold nothing needless with it.
    With a price, the plans are those that work with it and have the same PERSONs in the
    same OPTIONs as one of ``every``, with what they keep and spend then. ``tries`` is how
    plans are tried, as for ``plans_that_work``.
    """
    ranked = ranked_plans(file, every, tries=tries) if ranked is None else ranked
    best = best_score(file, ranked)
    found: list[Unknown | UnknownPrice] = []
    for option, want, degree in supposable(file):
        supposed = supposing(file, option, want, degree)
        rise = best_score(supposed, ranked_plans(file, every, supposed, tries)) - best
        if rise > 0:
            found.append(Unknown(option, want, degree, rise))
    whos = {plan[0] for plan in every}
    for record in supposable_prices(file):
        priced = supposing_price(file, record)
        plans = [plan for plan in plans_that_work(priced, tries) if plan[0] in whos]
        if plans:
            rise = best_score(priced, ranked_plans(priced, plans, tries=tries)) - best
        else:
            rise = Fraction(0)
        if rise > 0:
            found.append(UnknownPrice(record, rise))
    # The sort is stable, so ties keep the order of ``supposable`` and ``supposable_prices``.
    return tuple(sorted(found, key=lambda each: -each.rise))


def supposable_prices(file: File) -> list[Priced]:
    """Each OFFER that states no price and each BOOKING that states no payment, as "What any
    plan that works could gain" says, in the FILE's order of FACTs, and then each rate that no
    FACT states: where somebody likes a WANT to spend less that names its amounts, finding it
    out could raise the best SCORE.

    A rate is from the currency of a price or a payment of the FILE into the currency of such a
    WANT, where the price or payment is more than nothing, and the payment came from a BUDGET
    of the FILE or one that nobody knows. The rates come in the FILE's order
    of those WANTs, and for each, of the FACTs that first state an amount in each currency.
    """
    weighing = [want.spends for want in file.spending if want.weighs and want.likes]
    if not weighing:
        return []
    found: list[Priced] = [
        fact.id
        for fact in file.facts
        if (isinstance(fact, Offer) and fact.price is None)
        or (isinstance(fact, Booking) and fact.paid is None)
    ]
    amounts: list[Money] = []
    for fact in file.facts:
        if isinstance(fact, Offer) and fact.price is not None:
            amounts.append(fact.price)
        elif isinstance(fact, Booking):
            amounts += [
                part.money
                for part in fact.paid or ()
                if part.money is not None and not part.outside
            ]
    for spends in weighing:
        if spends is None:
            continue
        for money in amounts:
            rate = (money.currency, spends.currency)
            if spends.worth(money) is None and rate not in found:
                found.append(rate)
    return found


def supposing_price(file: File, record: Priced) -> File:
    """The FILE where a price that nobody knows turns out as well as it can, not written in it:
    a place of the OFFER costs nothing, or the BOOKING paid nothing. For a rate, each WANT to
    spend less in the second currency counts a price in the first for nothing."""
    if isinstance(record, tuple):
        source, into = record
        return replace(
            file,
            wants=tuple(
                replace(want, spends=want.spends.supposing(source))
                if want.spends is not None and want.spends.currency == into
                else want
                for want in file.wants
            ),
        )
    currency = next(want.spends.currency for want in file.spending if want.spends is not None)
    facts: list[Fact] = []
    for fact in file.facts:
        if fact.id == record and isinstance(fact, Offer):
            fact = replace(fact, price=Money(Decimal(0), currency))
        elif fact.id == record and isinstance(fact, Booking):
            fact = replace(fact, paid=())
        facts.append(fact)
    return replace(file, facts=tuple(facts))


def days_without(file: File, who: Who) -> tuple[Without, ...]:
    """The days on which a plan delivers nothing of each WANT for each day that a PERSON
    likes, for each PERSON in the FILE's order, and each WANT in the FILE's order.

    It counts what the plan is sure of, as ``delivered`` does: on such a day, no OPTION that
    the PERSON takes part in counts, or a FACT states that each one that does SATISFIES the
    WANT at 0, or nobody has said. Where a FACT says that the set of OPTIONs that SATISFY the
    WANT is COMPLETE, nothing that nobody has said can deliver it, so the SCORE could rise by
    nothing.
    """
    found: list[Without] = []
    sizes = {holder.person: middle_of(holder) for holder in holders(file)}
    for person in file.persons:
        theirs = [
            option.id
            for option, persons in zip(file.options, who, strict=True)
            if person.id in persons
        ]
        for want in file.wants:
            if want.each_day is None or person.id not in want.likes:
                continue
            days = file.days(want.id)
            delivers = {
                days.on[option]
                for option in theirs
                if option in days.on and _degree(file, option, want.id, 0) > 0
            }
            empty = tuple(
                day for day in range(days.first, days.first + days.count) if day not in delivers
            )
            if empty:
                weight = sizes[person.id].get(want.id, Fraction(0))
                if file.complete_for(want.id) is not None:
                    weight = Fraction(0)
                rise = weight * len(empty) / days.count
                found.append(Without(person.id, want.id, empty, rise))
    return tuple(found)


def by_spending(spends: Spends, amount: int | None) -> Degree:
    """What a plan that spends this much in the scope of a WANT to spend less delivers of it.

    10 where that is what is fine or less, nothing where it is too much or more, or where
    nobody knows it (None, or a ``Besides``: nobody knows what some BOOKINGs paid), and in
    between the share of the way from too much down to fine, times 10. A WANT that names no
    amounts weighs nothing, and delivers nothing.
    """
    fine, too_much = spends.fine, spends.too_much
    if amount is None or isinstance(amount, Besides):
        return 0
    if fine is None or too_much is None or amount >= too_much:
        return 0
    if amount <= fine:
        return 10
    degree = Fraction(10 * (too_much - amount), too_much - fine)
    return degree.numerator if degree.denominator == 1 else degree


def spending(file: File, spends: Spent) -> File:
    """The FILE with what a plan spends as the most it spends in the scope of each WANT to
    spend less: a way to pay keeps to it. Where the plan spends an amount besides what some
    BOOKINGs paid that nobody knows, the most is besides that too. Where nobody knows what the
    plan spends in a scope, nothing limits it there."""
    if not file.spending:
        return file
    most = {
        want.id: None if amount is None else int(amount)
        for want, amount in zip(file.spending, spends, strict=True)
    }
    return replace(
        file,
        wants=tuple(
            want
            if want.spends is None
            else replace(want, spends=replace(want.spends, most=most[want.id]))
            for want in file.wants
        ),
    )


def _degree(file: File, option: str, want: str, unknown: int) -> int:
    """The DEGREE OF SATISFACTION that a FACT states, or ``unknown`` where none does."""
    stated = file.satisfies(option, want)
    return stated.degree if isinstance(stated, Satisfies) else unknown


def whole_preferences(file: File) -> Keeps:
    """Each like and dislike of a WANT about the whole ITINERARY: the WANT and the PERSON, in
    the FILE's order of WANTs, and for one WANT in the FILE's order of PERSONs. A WANT about
    where the TRIP ends and one with a limit can be a like, and one to share a like or a
    dislike. A WANT to spend less, one that counts, a preference about the time of day, one to
    be together and one in words only are none of these: a plan delivers part of the first
    three, the fourth breaks ties by how often it splits its PERSONs, and nothing says whether
    it keeps the last."""
    return tuple(
        (want.id, person.id)
        for want in file.wants
        if not want.delivered
        and want.spends is None
        and want.counts is None
        and want.words is None
        and want.starts_preferred is None
        and want.together is None
        for person in file.persons
        if person.id in want.likes or person.id in want.dislikes
    )


def keeping(file: File, keeps: Iterable[tuple[str, str]]) -> File:
    """The FILE with each of these WANTs a must for the PERSON who likes it, and a must-not
    for the PERSON who dislikes it, in place of that like or dislike."""
    asked = set(keeps)
    if not asked:
        return file
    wants: list[Want] = []
    for want in file.wants:
        liked = tuple(person for person in want.likes if (want.id, person) in asked)
        disliked = tuple(person for person in want.dislikes if (want.id, person) in asked)
        if liked or disliked:
            want = replace(
                want,
                musts=(*want.musts, *liked),
                must_nots=(*want.must_nots, *disliked),
                likes=tuple(person for person in want.likes if person not in liked),
                dislikes=tuple(person for person in want.dislikes if person not in disliked),
            )
        wants.append(want)
    return replace(file, wants=tuple(wants))


def most_kept(file: File, kept: Callable[[Keeps], bool]) -> list[Keeps]:
    """The likes and dislikes of WANTs about the whole ITINERARY that a plan with some PERSONs
    in some OPTIONs can keep, as few sets as there are ways to keep as many as it can.

    ``kept`` says whether an ITINERARY with those PERSONs in those OPTIONs works in the worst
    case, with these likes as musts and these dislikes as must-nots. Each set is kept so, and
    no set holds another. Where those PERSONs in those OPTIONs work, there is one set at
    least, which may be empty. The sets come in the order in which "plan order" puts the
    plans that keep them.
    """
    if not kept(()):
        return []
    each = tuple(pair for pair in whole_preferences(file) if kept((pair,)))
    # Of none or one, that it is kept is known already.
    if len(each) < 2 or kept(each):
        return [each]
    found: list[Keeps] = []
    for size in range(len(each) - 1, 0, -1):
        for chosen in combinations(each, size):
            if not any(set(chosen) <= set(other) for other in found) and kept(chosen):
                found.append(chosen)
    return sorted(found, key=lambda keeps: _keeps_order(file, keeps))


def plans_that_work(file: File, tries: Tries = Trying) -> list[Plan]:
    """Every plan that works in the worst case and keeps each like and dislike of a WANT about
    the whole ITINERARY wherever it can, in the order in which "plan order" puts them.

    It tries each choice of PERSONs for each OPTION that ``tries`` gives: by default every
    choice that honors the LOCKs. Where such a choice works and has OPTIONs whose start a plan
    sets, each set of starts that ``start_plans`` gives is a plan of its own, and what it
    keeps and spends is found with those starts. It raises ``TooLarge`` where there are too
    many choices, as ``Trying`` says.
    """
    trying = tries(file)
    world = trying.world
    found: list[Plan] = []
    for who in product(*trying.groups()):
        options = to_set(file, who)
        if not options:
            found += [
                (who, keeps, spends, (), lengths)
                for keeps, spends, lengths in plans_of(file, world, who, trying)
            ]
            continue
        if not trying.works(file, world, who):
            continue

        def works(each: File, who: Who = who, options: Sequence[str] = options) -> bool:
            return trying.works(each, windows_of(each, world, options), who)

        for starts in start_plans(file, who, works):
            pinned, there = setting(file, world, starts)
            found += [
                (who, keeps, spends, starts, lengths)
                for keeps, spends, lengths in plans_of(pinned, there, who, trying)
            ]
    return sorted(found, key=lambda plan: plan_order(file, *plan))


def plans_of(
    file: File, world: World, who: Who, trying: Trying
) -> list[tuple[Keeps, Spent, Lengths]]:
    """What the plans with these PERSONs in these OPTIONs keep and spend in this world, as
    ``_kept_spent`` gives it, each with the lengths that it takes, as ``lengths_taken`` gives
    them, once each.

    Where preferences set the lengths of such plans, as ``lengthening`` says, each FILE that
    ``set_at_amounts`` gives holds plans of its own, in this world with the OPTIONs that those
    preferences might count able to take longer, and with the FILE and the world marked as
    ``marking`` marks them.
    """
    files = [file]
    if lengthening(file, who):
        marked, world = marking(file, trying.reaching(world), who)
        files = set_at_amounts(marked, world, who, trying)
    found = [
        (keeps, spends, lengths_taken(each, world, who, keeps, spends, trying))
        for each in files
        for keeps, spends in _kept_spent(each, world, who, trying)
    ]
    return list(dict.fromkeys(found))


def measured(file: File, world: World, who: Who) -> list[str]:
    """The OPTIONs whose length a plan with these PERSONs in these OPTIONs counts as it takes
    it, in the FILE's order.

    Each is one whose length the planners choose, and that a preference that reads how long it
    takes counts for a PERSON in it who likes it: a WANT for more time or for less, or one
    about when an OPTION is over. And either a WANT that is a must might have a plan take it
    longer than its shortest value, as ``Terms.stretch`` says of this world, or a preference
    that such a PERSON likes sets its length, as ``sets_length`` says. Every other OPTION
    that the planners choose the length of takes its shortest value in each plan that works.
    """
    return [
        option.id
        for option, persons in zip(file.options, who, strict=True)
        if persons
        and (terms := world.terms[option.id]).chosen is not None
        and reads_length(file, option.id, persons)
        and (terms.stretch is not None or sets_length(file, option.id, persons))
    ]


def sets_length(file: File, option: str, persons: Iterable[str]) -> bool:
    """Whether a preference that one of these PERSONs likes sets the length of this OPTION: a
    WANT for more time, as ``_lengthens`` says, or one that it is over later, as
    ``_ends_later`` says."""
    taking = set(persons)
    return any(
        taking & set(want.likes)
        and (
            (want.counts is not None and _lengthens(file, want.counts, option))
            or (
                want.starts_preferred is not None
                and _ends_later(file, want.starts_preferred, option)
            )
        )
        for want in file.wants
    )


def _can_take_longer(file: File, option: str) -> bool:
    """Whether the planners choose how long this OPTION takes, and can choose more than its
    shortest value, where it is not ruled out."""
    if option in file.unavailable:
        return False
    duration = file.duration_given(option)
    if duration is None or not duration.controllable:
        return False
    return duration.longest is None or duration.longest > duration.shortest


def _lengthens(file: File, counts: Counts, option: str) -> bool:
    """Whether a WANT that counts sets the length of this OPTION in a plan in which a PERSON
    who likes it takes part: it prefers more time, it counts the OPTION, and the planners
    choose how long the OPTION takes, and can choose more than its shortest value."""
    if not counts.time or not counts.more or not _can_take_longer(file, option):
        return False
    return counts_option(file, counts, option)


def _ends_later(file: File, preferred: StartPreferred, option: str) -> bool:
    """Whether a preference about when an OPTION is over sets the length of this OPTION in a
    plan in which a PERSON who likes it takes part: it prefers it over later, it counts the
    OPTION, and the planners choose how long the OPTION takes, and can choose more than its
    shortest value."""
    if not preferred.ends or not preferred.later or not _can_take_longer(file, option):
        return False
    return counts_start(file, preferred, option)


def lengths_set(file: File, who: Who, lengths: Lengths) -> list[str]:
    """The OPTIONs of ``lengths`` whose length a plan with these PERSONs in these OPTIONs sets
    for a preference, as ``sets_length`` says, in the order of ``lengths``."""
    taking = dict(zip((option.id for option in file.options), who, strict=True))
    return [option for option, _ in lengths if sets_length(file, option, taking[option])]


@dataclass(frozen=True)
class Setter:
    """A preference that sets the lengths of a plan, and what it sets: of a WANT for more
    time, ``counts``, the total time that it counts for ``person``; of one that an OPTION is
    over later, ``preferred``, when ``option`` is over, and ``person`` is one who likes it and
    takes part in it."""

    person: str
    counts: Counts | None = None
    preferred: StartPreferred | None = None
    option: str | None = None


def lengthening(file: File, who: Who) -> list[Setter]:
    """The preferences that set the lengths of the plans with these PERSONs in these OPTIONs,
    in the FILE's order of WANTs. A WANT for more time sets the total for each PERSON who likes
    it, in the FILE's order of PERSONs, where it sets the length of an OPTION that they take
    part in, as ``_lengthens`` says. One that an OPTION is over later sets when each OPTION
    is over, in the FILE's order of OPTIONs, where a PERSON who likes it takes part, as
    ``_ends_later`` says, with the first such PERSON in the FILE's order."""
    found: list[Setter] = []
    for want in file.wants:
        counts, preferred = want.counts, want.starts_preferred
        if counts is not None:
            for person in file.persons:
                if person.id in want.likes and any(
                    person.id in persons and _lengthens(file, counts, option.id)
                    for option, persons in zip(file.options, who, strict=True)
                ):
                    found.append(Setter(person.id, counts=counts))
        elif preferred is not None:
            for option, persons in zip(file.options, who, strict=True):
                liking = [p.id for p in file.persons if p.id in persons and p.id in want.likes]
                if liking and _ends_later(file, preferred, option.id):
                    found.append(Setter(liking[0], preferred=preferred, option=option.id))
    return found


def reaching(file: File) -> World:
    """The worst case of the FILE, with each OPTION that a WANT for more time, or one that an
    OPTION is over later, might count able to take longer than its shortest value, as where a
    WANT that is a must asks that a PERSON spends at least so long in all in such OPTIONs, or
    that such an OPTION is not over before a time: see ``Terms.stretch``. A plan set at an
    amount of such a WANT asks just that."""
    asked: dict[str, Want] = {}
    for want in file.wants:
        counts, preferred = want.counts, want.starts_preferred
        if not want.likes:
            continue
        if counts is not None and counts.time and counts.more:
            asked.setdefault(counts.of, _spending(file, want.likes[0], counts.of, 1, len(asked)))
        elif preferred is not None and preferred.ends and preferred.later:
            timing = TimeOfDay(preferred.of, "UTC", 0, None, ends=True)
            placeholder = Want(_free(file, len(asked)), "", (want.likes[0],), time_of_day=timing)
            asked.setdefault(preferred.of, placeholder)
    return worst_case(replace(file, wants=(*file.wants, *asked.values())))


def _free(file: File, after: int = 0) -> str:
    """An id that no record of the FILE has, for a record that is not written in it: the
    one after ``after`` such ids, so that several can be added."""
    taken = {*file.ids, *(want.id for want in file.wants), *(fact.id for fact in file.facts)}
    number = 0
    while f"set-{number}" in taken or number < after:
        number += 1
    return f"set-{number}"


def _spending(file: File, person: str, of: str, seconds: int, after: int = 0) -> Want:
    """A WANT that is not written in the FILE: a must for this PERSON that they spend at least
    so many seconds in all in the OPTIONs that SATISFY the WANT ``of``. Its id is the one that
    ``_free`` gives with ``after``."""
    return Want(
        _free(file, after),
        f"at least {seconds} seconds in all",
        musts=(person,),
        at_least=AtLeast(None, of, seconds),
    )


def spending_at_least(file: File, person: str, of: str, seconds: int) -> File:
    """The FILE with a plan set at an amount of a WANT for more time: a must for this PERSON
    that they spend at least so many seconds in all in the OPTIONs that SATISFY the WANT
    ``of``, as ``_spending`` gives it."""
    return replace(file, wants=(*file.wants, _spending(file, person, of, seconds)))


def spending_each_day(file: File, person: str, counts: Counts, asked: Mapping[int, int]) -> File:
    """The FILE with musts for this PERSON that they spend at least so many seconds in the
    OPTIONs that a WANT for more time for each day counts, on each day that ``asked`` gives,
    as many as it gives for it: of the WANT that ``marking`` gives it, which those OPTIONs
    alone SATISFY. Each of them counts on one of its days whatever its start, so such a must
    counts it on that day. Days one after another that ask the same share one must, which
    names them as its first and last day."""
    each = counts.stretch
    if each is None:
        raise ValueError("a WANT for more time for the whole TRIP has no days")
    name = _counted_on_its_days(counts)
    counted = next((want.id for want in file.wants if want.name == name), None)
    if counted is None:
        raise ValueError("the FILE is not marked for a WANT for more time for each day")
    runs: list[tuple[int, int, int]] = []
    for day, amount in sorted(asked.items()):
        if runs and runs[-1][1] == day - 1 and runs[-1][2] == amount:
            runs[-1] = (runs[-1][0], day, amount)
        else:
            runs.append((day, day, amount))
    for first, last, amount in runs:
        want = Want(
            _free(file),
            f"at least {amount} seconds on each day",
            musts=(person,),
            at_least=AtLeast(None, counted, amount, replace(each, first=first, last=last)),
        )
        file = replace(file, wants=(*file.wants, want))
    return file


def setting_each_day(
    file: File, world: World, who: Who, person: str, counts: Counts, seconds: int, trying: Trying
) -> File:
    """The FILE with a plan with these PERSONs in these OPTIONs set at an amount of a WANT for
    more time for each day, as "The lengths a plan is set at" says: the PERSON spends at least
    that amount on each of its days, or as much as the OPTIONs of the day can take where that
    is less, as ``_most_each_day`` gives it. On a day on which that does not work, with the
    days before it set, they spend the most with which it works, found by halving, one day
    after another, as ``spending_each_day`` asks it. ``world`` is as for ``amounts``."""
    theirs = [
        option.id for option, persons in zip(file.options, who, strict=True) if person in persons
    ]
    wanted = {
        day: seconds if top is None else min(seconds, top)
        for day, top in _most_each_day(file, counts, theirs).items()
    }
    wanted = {day: amount for day, amount in wanted.items() if amount > 0}

    # Each FILE is made once, so that the one returned is the one found to work, and a
    # ``trying`` that remembers what it found of a FILE need not ask again.
    made: dict[tuple[tuple[int, int], ...], File] = {}

    def spent(asked: Mapping[int, int]) -> File:
        key = tuple(sorted(asked.items()))
        if key not in made:
            made[key] = spending_each_day(file, person, counts, asked)
        return made[key]

    def works(asked: Mapping[int, int]) -> bool:
        return trying.works(spent(asked), world, who)

    if works(wanted):
        return spent(wanted)
    asked: dict[int, int] = {}
    for day, amount in wanted.items():
        if works({**asked, day: amount}):
            asked[day] = amount
            continue
        low, high = 0, amount
        while high - low > 1:
            middle = (low + high) // 2
            if works({**asked, day: middle}):
                low = middle
            else:
                high = middle
        if low:
            asked[day] = low
    return spent(asked)


def _most_each_day(file: File, counts: Counts, options: Sequence[str]) -> dict[int, int | None]:
    """The most time that a WANT for more time for each day could count on each of its days,
    in these OPTIONs, as ``_most`` gives it for the OPTIONs of that day."""
    plain = replace(counts, stretch=None)
    return {
        day: _most(file, plain, theirs)
        for day, theirs in by_its_days(file, counts, options).items()
    }


def marking(file: File, world: World, who: Who) -> tuple[File, World]:
    """The FILE and the world, where a preference that an OPTION is over later sets when an
    OPTION is over, as ``lengthening`` says, with a WANT that is not written in the FILE for
    each such OPTION, which that OPTION alone SATISFIES, so that a must can ask something of
    that OPTION alone: see ``over_from``. Where a WANT for more time for each day sets the
    time on its days, it has such a WANT too, which each OPTION that it counts SATISFIES, so
    that a must asks for time in those OPTIONs alone: see ``spending_each_day``. The world
    holds that they SATISFY it."""
    setters = lengthening(file, who)
    options = list(dict.fromkeys(each.option for each in setters if each.option is not None))
    daily = list(
        dict.fromkeys(
            each.counts
            for each in setters
            if each.counts is not None and each.counts.stretch is not None
        )
    )
    if not options and not daily:
        return file, world
    wants: list[Want] = []
    facts: list[Satisfies] = []
    pairs: set[tuple[str, str]] = set()
    marked = file
    marks: list[tuple[str, list[str]]] = [(f"{option} alone", [option]) for option in options]
    marks += [
        (
            _counted_on_its_days(counts),
            [o.id for o in file.options if counts_option(file, counts, o.id)],
        )
        for counts in daily
    ]
    for name, satisfying in marks:
        want = Want(_free(marked), name, ())
        marked = replace(marked, wants=(*marked.wants, want))
        wants.append(want)
        for option in satisfying:
            fact = Satisfies(_free(marked), option, want.id, 10)
            marked = replace(marked, facts=(*marked.facts, fact))
            facts.append(fact)
            pairs.add((option, want.id))
    file = replace(file, wants=(*file.wants, *wants), facts=(*file.facts, *facts))
    world = replace(
        world, satisfies=world.satisfies | pairs, might_satisfy=world.might_satisfy | pairs
    )
    return file, world


def _counted_on_its_days(counts: Counts) -> str:
    """The name of the WANT that ``marking`` gives a WANT for more time for each day."""
    return f"counted on its days: {counts!r}"


def _alone(file: File, option: str) -> str:
    """The WANT that ``marking`` gives this OPTION, which it alone SATISFIES."""
    marks = {want.id for want in file.wants if want.name == f"{option} alone"}
    for fact in file.facts:
        if isinstance(fact, Satisfies) and fact.option == option and fact.want in marks:
            return fact.want
    raise ValueError(f"no WANT marks {option} alone")


def over_from(file: File, person: str, option: str, moment: int) -> File:
    """The FILE with a plan set at a time at which an OPTION is over, for a preference that it
    is over later: a must for this PERSON that the OPTION is not over before that moment, as
    a WANT that names its first date and time asks it, of that OPTION alone, as ``marking``
    marks it. It reads the moment on the clocks of UTC, where each moment has one date and
    time."""
    seconds = moment % 86_400
    timing = TimeOfDay(
        _alone(file, option), "UTC", seconds, None, ends=True, first=day_of(moment, "UTC")
    )
    want = Want(_free(file), f"not over before {moment}", (person,), time_of_day=timing)
    return replace(file, wants=(*file.wants, want))


def amounts(
    file: File, world: World, who: Who, counts: Counts, person: str, trying: Trying
) -> list[int | None]:
    """The amounts of the time that a WANT for more time counts for a PERSON at which the
    plans with these PERSONs in these OPTIONs are set, as "The lengths a plan is set at" says.

    None is no amount: the least lengths with which the plan works. Then the total nearest to
    what is fine with which the plan works, or the most with which it works where the WANT
    names no lengths, and nothing bounds that most where nothing bounds how long such an
    OPTION can take. Then the midpoint of the two, to the minute below. A plan works at an
    amount where it works with the PERSON spending at least that much, as
    ``spending_at_least`` asks, and no amount below another that works fails, so the nearest
    is found by halving. ``world`` is a world of the FILE in which such OPTIONs can take
    longer, as ``Trying.reaching`` gives it. None at all where the plan does not work.

    Of a WANT for more time for each day, the amount is one for each day, as
    ``setting_each_day`` sets it, and a plan works at each. From the least time on a day on
    which the plan could count more, toward what is fine, or the most of any such day.
    """
    shown = trying.shown(file, world, who)
    if shown is None:
        return []
    taken = {
        step.option: step.end - step.start
        for step in shown
        if step.option is not None and step.end is not None
    }
    theirs = [
        option.id for option, persons in zip(file.options, who, strict=True) if person in persons
    ]
    lengths = tuple(
        (option, taken[option])
        for option in theirs
        if world.terms[option].chosen is not None and option in taken
    )
    least: int | None
    target: int | None
    if counts.stretch is None:
        least = counted(file, counts, theirs, lengths=lengths)
        target = counts.fine if counts.named else _most(file, counts, theirs)
    else:
        # Of one for each day, the days on which the plan could count more: from the least
        # that one of them counts, toward what is fine, or the most of any of them.
        plain = replace(counts, stretch=None)
        most = _most_each_day(file, counts, theirs)
        reached = {
            day: counted(file, plain, each, lengths=lengths) or 0
            for day, each in by_its_days(file, counts, theirs).items()
        }
        more = [day for day, top in most.items() if top is None or top > reached[day]]
        if not more:
            return [None]
        least = min(reached[day] for day in more)
        bounded = [top for day in more if (top := most[day]) is not None]
        everywhere = len(bounded) == len(more)
        target = counts.fine if counts.named else max(bounded) if everywhere else None
        # Each day takes as much of the amount as works, so the plan works at any amount.
        return [None] if target is None else _toward(least, target, lambda _: True)
    if least is None or target is None:
        return [None]
    return _toward(
        least,
        target,
        lambda total: trying.works(spending_at_least(file, person, counts.of, total), world, who),
    )


def ends_at(
    file: File,
    world: World,
    who: Who,
    preferred: StartPreferred,
    option: str,
    person: str,
    trying: Trying,
) -> list[int | None]:
    """The times at which an OPTION is over, for a preference that it is over later, at which
    the plans with these PERSONs in these OPTIONs are set, as "The lengths a plan is set at"
    says.

    None is no time: the least length with which the plan works, from the start that the
    ITINERARY shown for it gives the OPTION. Then the time nearest to what is fine, read from
    that start as the preference reads it, with which the plan works, or the latest with which
    it works where the preference names no times: the OPTION at its longest value, or until
    the TRIP ends where it states none, and nothing bounds it where the TRIP states no end.
    Then the midpoint of the two, to the minute below. A plan works at a time where it works
    with the OPTION not over before it, as ``over_from`` asks, and no time before another that
    works fails, so the nearest is found by halving. ``world`` is as for ``amounts``, and the
    FILE and the world are marked as ``marking`` marks them. None at all where the plan does
    not work.
    """
    shown = trying.shown(file, world, who)
    if shown is None:
        return []
    step = next(step for step in shown if step.option == option)
    if step.end is None:
        return [None]
    start = step.start
    target: int | None
    if preferred.fine is not None and preferred.too is not None:
        too = at_or_after(preferred.zone, start, preferred.too)
        target = on_its_date(preferred.zone, too, preferred.fine)
    else:
        duration = file.duration_given(option)
        longest = None if duration is None else duration.longest
        target = file.trip_closes() if longest is None else start + longest
    if target is None:
        return [None]
    return _toward(
        step.end,
        target,
        lambda moment: trying.works(over_from(file, person, option, moment), world, who),
    )


def _toward(least: int, target: int, works: Callable[[int], bool]) -> list[int | None]:
    """The amounts at which a plan is set, from ``least``, where it is set at no amount, toward
    ``target``: None, then the amount nearest to ``target`` with which it works, and then the
    midpoint of the two, to the minute below, each where it is more than ``least``. ``works``
    says whether the plan works at an amount, and no amount below another that works fails, so
    the nearest is found by halving."""
    if target <= least:
        return [None]
    top = target
    if not works(target):
        low, high = least, target
        while high - low > 1:
            middle = (low + high) // 2
            if works(middle):
                low = middle
            else:
                high = middle
        top = low
    if top <= least:
        return [None]
    middle = (least + top) // 2
    middle -= middle % 60
    return [None, top] if middle <= least else [None, middle, top]


def _most(file: File, counts: Counts, options: Sequence[str]) -> int | None:
    """The most time that a WANT for more time could count in these OPTIONs: the longest value
    of each whose length it sets, or where it states none, as long as the TRIP, and what it
    counts of each other. None where nothing bounds one of them."""
    total = 0
    for option in options:
        if not counts_option(file, counts, option):
            continue
        duration = file.duration_given(option)
        if duration is not None and _lengthens(file, counts, option):
            longest = duration.longest
            if longest is None:
                opens, closes = file.trip_opens(), file.trip_closes()
                if opens is None or closes is None:
                    return None
                longest = closes - opens
            total += longest
        else:
            total += how_long(file, option, more=True) or 0
    return total


def set_at_amounts(file: File, world: World, who: Who, trying: Trying) -> list[File]:
    """The FILE as each plan with these PERSONs in these OPTIONs is set by the preferences
    that set its lengths, as ``lengthening`` gives them: one after another, each at every
    amount that ``amounts`` gives it, or every time that ``ends_at`` gives it, with those
    before it set. So each FILE is a set of amounts and times. ``world`` is as for
    ``ends_at``."""
    found = [file]
    for setter in lengthening(file, who):
        person, counts, preferred, option = (
            setter.person,
            setter.counts,
            setter.preferred,
            setter.option,
        )
        if counts is not None and counts.stretch is not None:
            found = [
                each
                if amount is None
                else setting_each_day(each, world, who, person, counts, amount, trying)
                for each in found
                for amount in amounts(each, world, who, counts, person, trying)
            ]
        elif counts is not None:
            found = [
                each if amount is None else spending_at_least(each, person, counts.of, amount)
                for each in found
                for amount in amounts(each, world, who, counts, person, trying)
            ]
        elif preferred is not None and option is not None:
            found = [
                each if moment is None else over_from(each, person, option, moment)
                for each in found
                for moment in ends_at(each, world, who, preferred, option, person, trying)
            ]
    return found


def reads_length(file: File, option: str, persons: Iterable[str]) -> bool:
    """Whether a preference that reads how long this OPTION takes counts it for one of these
    PERSONs who likes it, as ``reads_how_long`` says."""
    taking = set(persons)
    return any(
        taking & set(want.likes) and reads_how_long(file, want, option) for want in file.wants
    )


def reads_how_long(file: File, want: Want, option: str) -> bool:
    """Whether a WANT reads how long this OPTION takes, where a PERSON who likes it takes part
    in it: a WANT for more time or for less that counts it, or a preference about when an
    OPTION is over that counts it."""
    counts, preferred = want.counts, want.starts_preferred
    if counts is not None:
        return any(side.time and counts_option(file, side, option) for side in counts.sides)
    return preferred is not None and preferred.ends and counts_start(file, preferred, option)


def lengths_taken(
    file: File, world: World, who: Who, keeps: Keeps, spends: Spent, trying: Trying
) -> Lengths:
    """The length that the plan takes for each OPTION that ``measured`` gives: as the ITINERARY
    that the OPTIMIZER shows for it takes it, with the likes and dislikes that it keeps as
    musts and must-nots and what it spends as the most it spends. A WANT that is a must can
    have that ITINERARY take an OPTION longer than its shortest value, and a preference counts
    the length that the plan takes."""
    options = measured(file, world, who)
    if not options:
        return ()
    shown = trying.shown(spending(keeping(file, keeps), spends), world, who)
    if shown is None:
        raise AssertionError("a plan that works has no ITINERARY to show")
    taken = {
        step.option: step.end - step.start
        for step in shown
        if step.option is not None and step.end is not None
    }
    return tuple((option, taken[option]) for option in options)


def _kept_spent(file: File, world: World, who: Who, trying: Trying) -> list[tuple[Keeps, Spent]]:
    """What the plans with these PERSONs in these OPTIONs keep and spend in this world, where
    they hold nothing needless, as ``kept_and_spent`` gives it: none where they do not work."""

    def kept(keeps: Keeps) -> bool:
        return trying.works(keeping(file, keeps), world, who)

    if not file.spending:
        return [(keeps, ()) for keeps in most_kept(file, kept)]

    def cheapest(keeps: Keeps, mosts: Mosts) -> Spent | None:
        return trying.cheapest(keeping(file, keeps), world, who, mosts)

    return kept_and_spent(file, kept, cheapest)


# What a plan spends at most in the scope of a WANT to spend less where it spends only a known
# amount there: more than any amount that a FILE can add up to, so it rules out only what
# nobody knows the price of.
_KNOWN = 10**40

type Mosts = tuple[int | None, ...]
"""The most that an ITINERARY may spend in the scope of each WANT to spend less, in the
FILE's order of WANTs, in ten-thousandths of its currency. None: nothing limits it there."""


def _no_more(one: Spent, other: Spent) -> bool:
    """Whether a plan that spends ``one`` spends no more than ``other`` in each scope. An amount
    is less than what nobody knows."""
    return all(
        second is None or (first is not None and first <= second)
        for first, second in zip(one, other, strict=True)
    )


def kept_and_spent(
    file: File,
    kept: Callable[[Keeps], bool],
    cheapest: Callable[[Keeps, Mosts], Spent | None],
) -> list[tuple[Keeps, Spent]]:
    """What the plans with some PERSONs in some OPTIONs keep and spend, where they hold
    nothing needless.

    ``kept`` is as for ``most_kept``. ``cheapest`` gives the least amounts that such a plan
    spends within some mosts while it keeps some likes and dislikes, as ``_cheapest_within``
    finds them. Each set of likes and dislikes of WANTs about the whole ITINERARY that such a
    plan can keep has the least amounts that it can spend, as ``least_spent`` gives them. A
    plan that keeps no more than another, spends no more in any scope, and keeps less or
    spends more in one, holds something needless. Keeping fewer likes never stops a plan
    working, so the sets that can be kept are found from the largest down.
    """
    if not kept(()):
        return []
    each = tuple(pair for pair in whole_preferences(file) if kept((pair,)))
    found: list[tuple[Keeps, Spent]] = []
    for size in range(len(each), -1, -1):
        for keeps in combinations(each, size):
            if size > 1 and not kept(keeps):
                continue
            least = least_spent(file, lambda mosts, keeps=keeps: cheapest(keeps, mosts))
            found += [(keeps, spends) for spends in least]
    return [
        (keeps, spends)
        for keeps, spends in found
        if not any(
            set(keeps) <= set(more)
            and _no_more(less, spends)
            and (set(keeps) != set(more) or less != spends)
            for more, less in found
        )
    ]


def least_spent(file: File, cheapest: Callable[[Mosts], Spent | None]) -> list[Spent]:
    """The least that an ITINERARY with some PERSONs in some OPTIONs can spend in the scopes
    of the WANTs to spend less: each set of amounts of which no other ITINERARY that works
    spends no more in each scope and less in one.

    The search starts with no most in any scope. Each set of mosts gives one set of least
    amounts, as ``cheapest`` finds it, the way ``_cheapest_within`` does. Every other set of
    least amounts within those mosts spends less than that one in some scope, so each scope
    in turn is searched with its most one below what that one spends there.
    """
    found: list[Spent] = []
    asked: list[Mosts] = [tuple(None for _ in file.spending)]
    seen: set[Mosts] = set()
    while asked:
        mosts = asked.pop(0)
        if mosts in seen:
            continue
        seen.add(mosts)
        least = cheapest(mosts)
        if least is None:
            continue
        if least not in found:
            found.append(least)
        for index, amount in enumerate(least):
            below = _KNOWN if amount is None else amount - 1
            if below < 0:
                continue
            most = mosts[index]
            asked.append(
                (*mosts[:index], below if most is None else min(most, below), *mosts[index + 1 :])
            )
    return [
        spends
        for spends in found
        if not any(_no_more(other, spends) and other != spends for other in found)
    ]


def _cheapest_within(
    file: File, world: World, who: Who, known: Routes, mosts: Mosts
) -> Spent | None:
    """The least amounts that an ITINERARY with these PERSONs in these OPTIONs spends within
    these mosts, one scope after another, or None where none works within them.

    It finds the least in the first scope, then the least in the second among those that spend
    that much in the first, and so on. Nothing that works within the mosts spends no more in
    each scope and less in one. Each search keeps to a most one below the last amount found,
    until nothing works.
    """

    def within(limits: Sequence[int | None]) -> Spent | None:
        limited = spending(file, tuple(limits))
        found = one_that_works(limited, world, who, known)
        return None if found is None else spent(limited, world, found)

    limits = list(mosts)
    least = within(limits)
    if least is None:
        return None
    for index in range(len(limits)):
        while True:
            amount = least[index]
            below = _KNOWN if amount is None else amount - 1
            if below < 0:
                break
            tried = within([*limits[:index], below, *limits[index + 1 :]])
            if tried is None:
                break
            least = tried
        if least[index] is not None:
            limits[index] = least[index]
    return least


def plan_order(
    file: File,
    who: Who,
    keeps: Keeps = (),
    spends: Spent = (),
    starts: Starts = (),
    lengths: Lengths = (),
) -> tuple[
    list[tuple[int, int]],
    list[tuple[int, int]],
    list[tuple[int, int]],
    list[int],
    int,
    int,
    list[int],
    list[list[int]],
    list[int],
    list[int],
    list[int],
]:
    """The order of plans with the same worst shortfall and total.

    The plan that spends less in the scope of the first WANT to spend less where they differ
    comes first. An amount comes before what nobody knows. Then the plan with the count that
    each WANT that counts and names no counts prefers, in the order of ``tie_counts``. Then
    the plan with the start that each preference about the time of day that names no times
    prefers, in the order of ``tie_starts``. Then the plan that has each PERSON who likes a
    WANT to be together apart from the PERSONs it names fewer times, in the order of
    ``tie_together``. Then PERSONs take part fewer times first, then
    fewer OPTIONs, then the OPTIONs listed first in the FILE, and then, going through those
    OPTIONs in the FILE's order, the PERSONs in each, as lists in the FILE's order of
    PERSONs. Python compares lists as the rules do: one PERSON
    at a time, and a list that is the start of the other comes first. Last, the plan that
    keeps a like or a dislike of a WANT about the whole ITINERARY that the other does not
    comes first, the first such WANT and PERSON in the order of ``whole_preferences``
    deciding, then the plan that sets an earlier start, the first OPTION whose start differs
    deciding, and then the plan that takes a shorter length, the first OPTION whose length
    differs deciding. Each counts the lengths that the plan takes, as ``how_long`` does with
    ``lengths``.
    """
    people = [person.id for person in file.persons]
    used = [index for index, persons in enumerate(who) if persons]
    taking_part = sum(len(persons) for persons in who)
    persons = [sorted(people.index(person) for person in who[index]) for index in used]
    amounts = [(1, 0) if amount is None else (0, amount) for amount in spends]
    # How many OPTIONs each WANT that counts and names no counts counts for each PERSON who
    # likes it, or how long they take, or how far from its best count, as a number that is
    # lower where the WANT prefers it. A time that nobody knows comes after every time.
    counted = [
        (1, 0) if count is None else (0, -count if more else count)
        for more, count in tie_counts(file, who, lengths)
    ]
    return (
        amounts,
        counted,
        tie_starts(file, who, starts, lengths),
        tie_together(file, who),
        taking_part,
        len(used),
        used,
        persons,
        _keeps_order(file, keeps),
        [moment for _, moment in starts],
        [length for _, length in lengths],
    )


def tie_starts(
    file: File, who: Who, starts: Starts = (), lengths: Lengths = ()
) -> list[tuple[int, int]]:
    """For each preference about the time of day that names no times, in the FILE's order, and
    each PERSON who likes it, in the FILE's order of PERSONs: where a plan with these PERSONs
    in these OPTIONs and these starts comes by it, lower first. Such a preference weighs
    nothing, and these break ties.

    The plan whose worst start that it counts for them is later comes first where it prefers
    later, and the one whose worst is earlier where it prefers earlier, each by the time of day
    on the clocks of the preference. For one about when an OPTION is over, the one whose worst
    end is earlier comes first, by the time of day of its end, counted from midnight on the
    date of its start, as ``StartPreferred.clock`` gives it. Where it prefers a time of day and
    names only that time, the one whose worst start is nearer to that time comes first, on the
    date on which each starts. A plan in which they take part in no OPTION that it counts asks
    nothing of it, and comes before each start. A start or an end that nobody knows comes
    after each. An end counts the length that ``length_read`` reads with ``lengths``.
    """
    found: list[tuple[int, int]] = []
    for want in file.wants:
        preferred = want.starts_preferred
        if preferred is None or preferred.named:
            continue
        for person in file.persons:
            if person.id not in want.likes:
                continue
            counted = [
                option.id
                for option, persons in zip(file.options, who, strict=True)
                if person.id in persons and counts_start(file, preferred, option.id)
            ]
            # What it reads of each: its time of day, or how far from the best time it lies.
            read: list[int | None] = []
            for option in counted:
                moment = start_of(file, option, starts)
                if moment is None:
                    read.append(None)
                elif preferred.later is None:
                    read.append(preferred.off(moment))
                else:
                    length = length_read(file, preferred, option, lengths)
                    read.append(preferred.clock(moment, length))
            known = [each for each in read if each is not None]
            if not read:
                found.append((0, 0))
            elif len(known) < len(read):
                found.append((2, 0))
            elif preferred.later:
                found.append((1, -min(known)))
            else:
                found.append((1, max(known)))
    return found


def tie_counts(file: File, who: Who, lengths: Lengths = ()) -> list[tuple[bool | None, int | None]]:
    """For each WANT that counts and names no counts, in the FILE's order, and each PERSON who
    likes it, in the FILE's order of PERSONs: whether it prefers more, and how many OPTIONs it
    counts for them in a plan with these PERSONs in these OPTIONs, or how long they take, as
    ``counted`` gives it with ``lengths``. Of one near a count that names only the best count,
    None, and how far from it the count of each side lies, the further. Such a WANT weighs
    nothing, and these break ties."""
    found: list[tuple[bool | None, int | None]] = []
    for want in file.wants:
        counts = want.counts
        if counts is None or counts.named:
            continue
        for person in file.persons:
            if person.id in want.likes:
                theirs = [
                    option.id
                    for option, persons in zip(file.options, who, strict=True)
                    if person.id in persons
                ]
                if counts.more is not None:
                    found.append((counts.more, counted(file, counts, theirs, lengths=lengths)))
                    continue
                each = [counted(file, side, theirs, lengths=lengths) or 0 for side in counts.sides]
                found.append((None, max(counts.off(count) for count in each)))
    return found


def by_apart(file: File, want: Want, who: Who, person: str) -> Degree:
    """What a plan with these PERSONs in these OPTIONs delivers of a WANT to be together to a
    PERSON who likes it.

    It counts how many times the plan has them apart from one of the PERSONs it names, as
    ``apart_in`` counts them, more than the fewest that a plan of the TRIP that works can, as
    ``fewest_apart`` gives it. Each such time takes a share of the 10 that it delivers, one
    for each of those PERSONs, down to nothing. Where it names three PERSONs besides the
    holder, a plan that has them apart once more than the fewest delivers 20/3. Where it names
    nobody besides the holder, it delivers 10.
    """
    together = want.together
    if together is None:
        raise AssertionError("a WANT to be together without what it asks")
    named = len(together.others(person))
    if not named:
        return 10
    more = max(0, apart_in(file, together, who, person) - fewest_apart(file, want, person))
    degree = Fraction(10 * max(0, named - more), named)
    return degree.numerator if degree.denominator == 1 else degree


def fewest_apart(file: File, want: Want, person: str) -> int:
    """How few times a plan of the TRIP that works can have a PERSON who likes this WANT to be
    together apart from the PERSONs it names, as ``apart_least`` works it out. The FILE says,
    once that is worked out. Otherwise it is worked out here, by trying every plan."""
    together = want.together
    if together is None:
        raise AssertionError("a WANT to be together without what it asks")
    found = together.fewest_for(person)
    if found is not None:
        return found
    worked = _worked_out(file)
    return next(
        times
        for each in worked.wants
        if each.id == want.id and each.together is not None
        for times in (each.together.fewest_for(person),)
        if times is not None
    )


# The FILEs whose fewest times apart ``fewest_apart`` worked out last, each by the identity
# of the FILE that it was asked about, which it keeps, so that the identity stays its own.
_WORKED_OUT: dict[int, tuple[File, File]] = {}


def _worked_out(file: File) -> File:
    """The FILE with the fewest times apart worked out, by trying every plan, as
    ``apart_least`` does: the same FILE asked about again is not worked out again."""
    kept = _WORKED_OUT.get(id(file))
    if kept is not None and kept[0] is file:
        return kept[1]
    found = apart_least(file)
    if len(_WORKED_OUT) >= 8:
        _WORKED_OUT.clear()
    _WORKED_OUT[id(file)] = (file, found)
    return found


def to_work_out(file: File) -> bool:
    """Whether a WANT to be together that somebody likes does not yet say how few times a plan
    of the TRIP that works can have them apart."""
    return any(
        want.together is not None and want.likes and want.together.fewest is None
        for want in file.wants
    )


def apart_least(file: File, tries: Tries = Trying) -> File:
    """The FILE with each WANT to be together that somebody likes saying, for each PERSON who
    likes it, how few times a plan of the TRIP that works can have them apart from the PERSONs
    it names, as ``apart_in`` counts them: 0 where no plan works.

    The plans are those of the TRIP without its VARIANTs, with each LOCK that lists OPTIONs on
    the first that is still possible, that work in the worst case. A VARIANT, a PIN, a FACT
    supposed and a fix that takes PERSONs out of LOCKs have the TRIP's fewest: being apart
    that one of them makes the plan need costs what it costs. Where the FILE says it already,
    it is the same FILE. It tries every plan, as ``plans_that_work`` does with ``tries``.
    """
    if not to_work_out(file):
        return file
    taken = answers.taking_firsts(file.without_variants())
    every = [] if taken is None else [who for who, *_ in plans_that_work(taken, tries)]
    return with_fewest(file, fewest_of(file if taken is None else taken, every))


def fewest_of(file: File, every: Sequence[Who]) -> dict[str, tuple[tuple[str, int], ...]]:
    """For each WANT to be together that somebody likes, by its id, and each PERSON who likes
    it, in the FILE's order: the fewest times that one of these plans has them apart from the
    PERSONs it names, as ``apart_in`` counts them, or 0 where there is no plan."""
    found: dict[str, tuple[tuple[str, int], ...]] = {}
    for want in file.wants:
        together = want.together
        if together is None or not want.likes:
            continue
        found[want.id] = tuple(
            (person.id, min((apart_in(file, together, who, person.id) for who in every), default=0))
            for person in file.persons
            if person.id in want.likes
        )
    return found


def with_fewest(file: File, fewest: Mapping[str, tuple[tuple[str, int], ...]]) -> File:
    """The FILE with each WANT to be together that ``fewest`` names saying how few times a
    plan of the TRIP that works can have each PERSON who likes it apart, as it gives them."""
    wants = tuple(
        replace(want, together=replace(want.together, fewest=fewest[want.id]))
        if want.together is not None and want.id in fewest
        else want
        for want in file.wants
    )
    return replace(file, wants=wants)


def tie_together(file: File, who: Who) -> list[int]:
    """For each WANT to be together that somebody likes, in the FILE's order, and each PERSON
    who likes it, in the FILE's order of PERSONs: how many times a plan with these PERSONs in
    these OPTIONs has them apart from one of the PERSONs it names, as ``apart_in`` counts
    them. Of two plans with the same SCOREs, these break ties: the fewer, the better. A plan
    that has them apart more often than another can deliver the same of the WANT, once it
    delivers nothing of it."""
    return [
        apart_in(file, want.together, who, person.id)
        for want in file.wants
        if want.together is not None
        for person in file.persons
        if person.id in want.likes
    ]


def apart_in(file: File, together: Together, who: Who, person: str) -> int:
    """How many times a plan with these PERSONs in these OPTIONs has this PERSON apart from
    one of the PERSONs that a WANT to be together names, in the OPTIONs that it counts, as
    ``together_counts`` says which: each such OPTION counts once for each of them where the
    PERSON takes part and they do not, or they take part and the PERSON does not. So where
    Sam has lunch instead of the boat tour, Jo coming along on the tour with Alex has Alex
    apart from one PERSON fewer."""
    others = together.others(person)
    return sum(
        (person in persons) != (other in persons)
        for option, persons in zip(file.options, who, strict=True)
        if together_counts(file, together, option.id)
        for other in others
    )


def together_counts(file: File, together: Together, option: str) -> bool:
    """Whether a like of a WANT to be together counts this OPTION: every OPTION where it names
    no WANT, and otherwise each OPTION that SATISFIES that WANT, or might. The plan counts what
    it is sure of, so one where they might be apart counts: fewer times is better."""
    if together.of is None:
        return True
    unknown = 10 if file.complete_for(together.of) is None else 0
    return _degree(file, option, together.of, unknown) > 0


def ties_worse(file: File, less: Who, who: Who) -> bool:
    """Whether the plan with the PERSONs of ``less`` does worse than the plan with those of
    ``who`` by a WANT that weighs nothing and breaks ties, for a PERSON who likes it: a WANT
    that counts and names no counts counts worse, as ``counts_worse`` says, or a WANT to be
    together has them apart more often. A plan is not needless for a smaller plan that does
    worse so."""
    return counts_worse(file, less, who) or any(
        then > now
        for now, then in zip(tie_together(file, who), tie_together(file, less), strict=True)
    )


def counts_worse(file: File, less: Who, who: Who) -> bool:
    """Whether a WANT that counts and names no counts counts worse for a PERSON who likes it
    in the plan with the PERSONs of ``less`` than in the plan with those of ``who``: fewer
    OPTIONs where it prefers more, or further from the best count where it names one. A plan
    is not needless for a smaller plan that counts worse so. A smaller plan never counts more
    OPTIONs, so it never counts worse for a WANT that prefers fewer."""
    return any(
        then is not None and now is not None and (then < now if more else then > now)
        for (more, now), (_, then) in zip(
            tie_counts(file, who), tie_counts(file, less), strict=True
        )
        if more is not False
    )


def _keeps_order(file: File, keeps: Keeps) -> list[int]:
    """For each like and dislike of a WANT about the whole ITINERARY, in order, 0 where it is
    kept and 1 where it is not."""
    return [0 if pair in keeps else 1 for pair in whole_preferences(file)]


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
    holders: Sequence[Holder],
    who: Who,
    plans: Mapping[Who, Sequence[Delivered]],
    delivers: Delivered,
    worse: Callable[[Who], bool] = lambda less: False,
) -> bool:
    """Whether a plan holds something needless.

    It does where a plan that works has one PERSON out of one of its OPTIONs, or one OPTION
    out of it, no PERSON's SCORE is lower in it under any set of weights that agrees with
    everybody, and no WANT that counts and names no counts counts worse in it for a PERSON who
    likes it, as ``worse`` says of each smaller plan: fewer OPTIONs where it prefers more, or
    further from the best count where it names one. ``plans`` holds, for each choice of who
    takes part that works, what each plan with it delivers. ``delivers`` is what the plan
    delivers.
    """
    for less in smaller(who):
        if worse(less):
            continue
        for other in plans.get(less, ()):
            if all(
                _never_lower(holder, other.get(holder.person, {}), delivers.get(holder.person, {}))
                for holder in holders
            ):
                return True
    return False


def _never_lower(holder: Holder, then: Mapping[str, Degree], now: Mapping[str, Degree]) -> bool:
    """Whether ``then`` gives the PERSON a SCORE no lower than ``now``, whatever the weights."""
    return shortfall([holder], {holder.person: then}, [{holder.person: now}]) <= 0


def ranked_plans(
    file: File,
    every: Sequence[Plan] | None = None,
    scored: File | None = None,
    tries: Tries = Trying,
) -> list[Plan]:
    """The plans that the OPTIMIZER ranks: those that work, hold nothing needless and keep
    each like and dislike of a WANT about the whole ITINERARY wherever they can.

    They come in the order in which "plan order" puts them. ``every`` is the plans that work,
    as ``plans_that_work`` gives them, where they are known already. ``scored`` is the FILE
    that says what each plan delivers, where that is not ``file``: ``file`` with a FACT
    supposed. The plans are then those that work without it, and a smaller plan counts only
    where it is one of them, as "What any plan that works could gain" says. ``tries`` is
    how plans are tried, as for ``plans_that_work``.
    """
    every = plans_that_work(file, tries) if every is None else every
    scoring = file if scored is None else scored
    asked = holders(scoring)
    delivers = {plan: delivered(scoring, *plan) for plan in every}
    by_who: dict[Who, list[Delivered]] = {}
    for (who, *_), gives in delivers.items():
        by_who.setdefault(who, []).append(gives)
    at_starts = _AtTheirStarts(file, scoring, set(by_who), tries)
    return [
        plan
        for plan in every
        if not needless(
            asked,
            plan[0],
            at_starts.smaller(plan) if plan[3] else by_who,
            delivers[plan],
            lambda less, who=plan[0]: ties_worse(scoring, less, who),
        )
        and not (
            (plan[3] or lengthening(file, plan[0]))
            and set_needlessly(asked, delivers[plan], by_who[plan[0]])
        )
    ]


class _AtTheirStarts:
    """What the plans one smaller than a plan that sets starts deliver, at its starts.

    A plan with a PERSON taken out of one of its OPTIONs, or an OPTION taken out of it, keeps
    the starts it sets, as far as it still sets them: the smaller plan sets the start of each
    OPTION in which a PERSON still takes part who likes a preference about the time of day
    that counts it. So a PERSON who comes along to something only so that another OPTION can
    start at a time in between holds something needless, though without them the plans would
    set other times.
    """

    def __init__(self, file: File, scoring: File, among: Set[Who], tries: Tries) -> None:
        # Whether a smaller plan works, and what it keeps and spends, comes from ``file``, and
        # what it delivers from ``scoring``. Only the PERSONs in OPTIONs of ``among`` count.
        self.file, self.scoring, self.among, self.tries = file, scoring, among, tries
        self.found: dict[tuple[Who, Starts], list[Delivered]] = {}
        # How plans of the FILE are tried, once a plan that sets starts asks.
        self.trying: Trying | None = None

    def smaller(self, plan: Plan) -> dict[Who, list[Delivered]]:
        """For each plan one smaller than this one, what each of its plans that work at this
        plan's starts and hold nothing needless deliver."""
        who, _, _, starts, _ = plan
        return {less: self._at(less, starts) for less in smaller(who) if less in self.among}

    def _at(self, who: Who, starts: Starts) -> list[Delivered]:
        options = set(to_set(self.file, who))
        kept = tuple((option, moment) for option, moment in starts if option in options)
        if (who, kept) not in self.found:
            if self.trying is None:
                self.trying = self.tries(self.file)
            pinned, there = setting(self.file, self.trying.world, kept)
            self.found[who, kept] = [
                delivered(self.scoring, who, keeps, spends, kept, lengths)
                for keeps, spends, lengths in plans_of(pinned, there, who, self.trying)
            ]
        return self.found[who, kept]


def set_needlessly(
    asked: Sequence[Holder], delivers: Delivered, others: Sequence[Delivered]
) -> bool:
    """Whether a plan that sets starts holds something needless: another plan with the same
    PERSONs in the same OPTIONs gives no PERSON a lower SCORE under any set of weights that
    agrees with everybody, and can give somebody a higher one. ``others`` is what each plan
    with those PERSONs in those OPTIONs delivers."""
    return any(
        all(
            _never_lower(holder, other.get(holder.person, {}), delivers.get(holder.person, {}))
            for holder in asked
        )
        and not all(
            _never_lower(holder, delivers.get(holder.person, {}), other.get(holder.person, {}))
            for holder in asked
        )
        for other in others
    )


def rank(file: File, plans: int = 3, tries: Tries = Trying) -> Ranked | None:
    """The OPTIMIZER's ranking, or None where no plan works in the worst case.

    It gives the plan shown first and the plans ranked next: ``plans`` in all. ``tries`` is
    how plans are tried, as for ``plans_that_work``. Each LOCK that lists OPTIONs takes the
    first that is still possible, as the COMPILER takes it, and the plans are those of the
    TRIP with a LOCK on that OPTION.
    """
    taken = answers.taking_firsts(file)
    if taken is None:
        return None
    if taken is not file:
        return with_firsts(rank(taken, plans, tries), file, taken)
    every = plans_that_work(file, tries)
    file = _with_fewest_of(file, every, tries)
    ranked = ranked_plans(file, every, tries=tries)
    if not ranked:
        return None
    asked = holders(file)
    found = [delivered(file, *plan) for plan in ranked]
    # Each worst shortfall and each total to the millionth, as the OPTIMIZER compares them.
    shortfalls = [to_the_millionth(shortfall(asked, gives, found)) for gives in found]
    totals = [to_the_millionth(total(asked, gives)) for gives in found]
    # The smallest worst shortfall first, then the highest total under the middle weights.
    # Ties keep plan order: the sort is stable.
    order = sorted(range(len(ranked)), key=lambda index: (shortfalls[index], -totals[index]))
    places = [placed(file, *ranked[index], behind=shortfalls[index]) for index in order]
    best = order[0]
    (who, keeps, spends, starts, lengths), behind = ranked[best], shortfalls[best]
    # The plan is one of the TRIP's, so its report is on the TRIP alone. Where it sets a
    # start, the TRIP still states the window: the plan's ITINERARY starts then. Where it
    # sets a length, the TRIP still states the range: the ITINERARY takes that length.
    report = tries(file).report(
        spending(keeping(file, keeps), spends).without_variants(), who, starts, lengths
    )
    # The rival: of the plans that beat it by its worst shortfall, to the millionth, the one
    # with the highest total under the middle weights, and of those the first in plan order.
    beating = [
        index
        for index, gives in enumerate(found)
        if behind > 0 and to_the_millionth(shortfall(asked, found[best], [gives])) == behind
    ]
    rival = ranked[min(beating, key=lambda index: -totals[index])] if beating else None
    # The plans in plan order, for the plans that raise the lowest SCORE.
    at = {index: place for place, index in enumerate(order)}
    raised = raising_the_lowest(
        asked, places[0], [places[at[index]] for index in range(len(ranked))]
    )
    best = best_score(file, ranked)
    found_out = unknowns(file, every, ranked, tries)
    return shown_first(
        file,
        report,
        places[0],
        rival,
        tuple(places[1:plans]),
        raised,
        best,
        found_out,
        len(ranked) == 1,
    )


def with_firsts(found: Ranked | None, file: File, taken: File) -> Ranked | None:
    """The ranking of ``taken``, with a report that says which OPTION each LOCK of ``file`` that
    lists OPTIONs takes there."""
    if found is None or not file.firsts:
        return found
    return replace(found, report=replace(found.report, firsts=answers.firsts_of(file, taken)))


@dataclass(frozen=True)
class Supposed:
    """The OPTIMIZER on one VARIANT, by its id.

    ``found`` is what it shows first for the TRIP as the VARIANT supposes it, or the
    COMPILER's report on that where no plan of it works in the worst case.
    """

    variant: str
    found: Ranked | Report


def side_by_side(
    file: File,
    ranked: Callable[[File, int], Ranked | None] = lambda file, plans: rank(file, plans),
    check: Callable[[File], Report] = answers.check,
    least: Callable[[File], File] = apart_least,
) -> tuple[Supposed, ...]:
    """Each VARIANT asked about, in the order asked, with the plan that comes first for it.

    ``ranked``, ``check`` and ``least`` are how the OPTIMIZER, the COMPILER and
    ``apart_least`` find it: by trying every plan, or with the solver. A VARIANT has the
    WANTs, rankings and choices of the TRIP, and its fewest times apart, so its SCOREs are
    under the same weights, and they compare with the TRIP's.
    """
    file = least(file)
    found: list[Supposed] = []
    for variant in file.variants:
        supposing = file.supposing(variant)
        first = ranked(supposing, 1)
        found.append(Supposed(variant.id, check(supposing) if first is None else first))
    return tuple(found)


@dataclass(frozen=True)
class LeftOut:
    """A like or a dislike that the plan shown first leaves out, and why.

    ``person`` likes the WANT ``want``, or dislikes it where ``dislike``. ``days`` are the days
    of a WANT for each day that the plan leaves out, as ``day_of`` numbers them, and empty for
    any other WANT. ``asked`` is the TRIP with it as a must for the PERSON, or a must-not, as
    ``asking`` gives it, and ``why`` the COMPILER's report on that.
    """

    person: str
    want: str
    dislike: bool
    days: tuple[int, ...]
    asked: File
    why: Report


def left_out(
    file: File,
    ranked: Ranked,
    check: Callable[[Sequence[File]], Sequence[Report]] = lambda files: [
        answers.check(each) for each in files
    ],
) -> tuple[LeftOut, ...]:
    """What the plan shown first leaves out, of what each PERSON likes and dislikes, with why,
    in the FILE's order of PERSONs and of WANTs.

    A like is left out where the plan delivers nothing of it to the PERSON, and a dislike where
    the plan does not keep them clear of it, as the plan counts what it is sure of: for a WANT
    for each day, on each day in turn, and for a WANT about the whole ITINERARY, where the plan
    does not keep it. A WANT to spend less, that counts, that prefers a time of day or to be
    together, or in words only, is about an amount or checks nothing, and is never left out:
    the report gives what the plan has of each amount. ``check`` is how the
    COMPILER answers for the TRIP with each asked of it, given all of them at once, in that
    order: by the rules, or with the solver, in one process or in several.
    """
    trip = file.without_variants()
    gives = delivered(trip, *ranked.plan)
    found: list[tuple[str, str, bool, tuple[int, ...], File]] = []
    for person in trip.persons:
        for want in trip.wants:
            liked = person.id in want.likes
            if not liked and person.id not in want.dislikes:
                continue
            if any((want.spends, want.counts, want.starts_preferred, want.together, want.words)):
                continue
            days: tuple[int, ...] = ()
            if want.each_day is not None:
                days = _days_left_out(trip, ranked.who, person.id, want.id, liked)
                if not days:
                    continue
            elif (gives[person.id][want.id] > 0) == liked:
                continue
            found.append(
                (person.id, want.id, not liked, days, asking(trip, person.id, want.id, days))
            )
    why = check([asked for *_, asked in found])
    return tuple(LeftOut(*each, said) for each, said in zip(found, why, strict=True))


def _days_left_out(file: File, who: Who, person: str, want: str, liked: bool) -> tuple[int, ...]:
    """The days of a WANT for each day on which a plan delivers nothing of it to a PERSON who
    likes it, or does not keep a PERSON who dislikes it clear of it, as ``delivered`` counts
    what it is sure of, in their order."""
    days = file.days(want)
    unknown = 0 if liked or file.complete_for(want) is not None else 10
    theirs = [
        option.id for option, persons in zip(file.options, who, strict=True) if person in persons
    ]
    delivers = {
        days.on[option]
        for option in theirs
        if option in days.on and _degree(file, option, want, unknown) > 0
    }
    return tuple(
        day for day in range(days.first, days.first + days.count) if (day in delivers) != liked
    )


def asking(file: File, person: str, want: str, days: Sequence[int] = ()) -> File:
    """The TRIP with a like of this PERSON's as a must for them, or a dislike as a must-not,
    and nothing else changed.

    For a WANT for each day, each of ``days`` is asked as a WANT of its own, with the WANT's
    name and that day, and its id with the date after an @. It is a must for the PERSON, or a
    must-not, and an OPTION SATISFIES it as the WANT, where the OPTION counts on that day. Each
    FACT about such an OPTION and the WANT, and a FACT that its set is COMPLETE, says the same
    of it as the same record, so that taking the record out takes out both. An OPTION that
    counts on another day, or on none, does not SATISFY it. A FACT says so, which the rules
    settle: it is no record, and no conflict names it.
    """
    if not days:
        return keeping(file, [(want, person)])
    found = next(each for each in file.wants if each.id == want)
    on = file.days(want).on
    dislike = person in found.dislikes
    complete = file.complete_for(want)
    wants: list[Want] = []
    facts: list[Fact] = []
    settled: set[str] = set()
    for day in days:
        named = date.fromordinal(day)
        asked = f"{want}@{named.isoformat()}"
        wants.append(
            Want(
                asked,
                f"{found.name} on {date_name(named)}",
                musts=() if dislike else (person,),
                must_nots=(person,) if dislike else (),
            )
        )
        for option in file.options:
            stated = file.satisfies(option.id, want)
            if on.get(option.id) == day:
                if stated is not None:
                    facts.append(replace(stated, want=asked))
                continue
            settled.add(f"{option.id}@{asked}")
            facts.append(Satisfies(f"{option.id}@{asked}", option.id, asked, 0))
        if complete is not None:
            facts.append(CompleteFor(complete.id, asked))
    return replace(
        file,
        wants=(*file.wants, *wants),
        facts=(*file.facts, *facts),
        settled=file.settled | settled,
    )


@dataclass(frozen=True)
class Fix:
    """One way out of an INFEASIBLE TRIP: PERSONs taken out of LOCKs.

    ``out`` holds each LOCK that it touches, by id, with the PERSONs it takes out of it, in
    the FILE's order of LOCKs and of PERSONs. ``unused`` names the BOOKINGs that it leaves
    unused for a PERSON taken out of a LOCK, in the plan shown first with the fix. They
    come in the FILE's order. ``affected`` names the PERSONs it takes out, in the FILE's order.
    ``first`` is what the OPTIMIZER shows first for the TRIP with the fix.
    """

    out: tuple[tuple[str, tuple[str, ...]], ...]
    unused: tuple[str, ...]
    affected: tuple[str, ...]
    first: Ranked

    @property
    def changes(self) -> int:
        """Each LOCK that the fix touches, and each BOOKING that it leaves unused."""
        return len(self.out) + len(self.unused)


@dataclass(frozen=True)
class Repair:
    """The fixes for an INFEASIBLE TRIP, in the order of "Repair" in spec/rules.md.

    ``unlocked`` is the answer for the TRIP with every LOCK undone, or None where the TRIP has
    no LOCK. Where it is not FEASIBLE, there is no fix.
    """

    fixes: tuple[Fix, ...]
    unlocked: Answer | None


def _works_for_sure(file: File) -> bool:
    taken = answers.taking_firsts(file)
    return taken is not None and any_works(taken, worst_case(taken))


def _answer(file: File) -> Answer:
    first = next(answers.reports(file))
    if not isinstance(first, Answer):
        raise AssertionError("a check gave no answer ahead of its Report")
    return first


def repair(
    file: File,
    fixes: int = 3,
    works: Callable[[File], bool] = _works_for_sure,
    ranked: Callable[[File, int], Ranked | None] = lambda file, plans: rank(file, plans),
    answer: Callable[[File], Answer] = _answer,
    least: Callable[[File], File] = apart_least,
) -> Repair:
    """The fixes of an INFEASIBLE TRIP that come first, ``fixes`` at most.

    ``works`` says whether some plan of a TRIP works in the worst case, ``ranked`` gives the
    OPTIMIZER's ranking, ``answer`` the COMPILER's answer and ``least`` the TRIP's fewest
    times apart, as ``apart_least`` says: by trying everything, or with the solver. Each fix
    has the TRIP's fewest times apart. A fix works where a plan of the TRIP with it works. The
    smallest sets are tried
    first, and a set that holds a fix is not tried: it holds something needless.
    Nor is a set that counts more than the fixes found so far, once there are enough of them.
    It raises ``TooLarge`` where it checks more than ``MOST_FIXES_TO_TRY`` sets.
    """
    pairs = lock_pairs(file)
    if not pairs:
        return Repair((), None)
    if not works(taken_out(file, pairs)):
        return Repair((), answer(taken_out(file, pairs)))
    file = least(file)
    # A list can change which OPTION is taken. Count its unused BOOKINGs only once
    # we know the plan, and keep that ranking for the report.
    plans: dict[tuple[int, ...], Ranked] = {}
    found: list[tuple[tuple[int, int], tuple[int, ...]]] = []
    alive: list[tuple[int, ...]] = [()]
    tried = 0
    while alive:
        bigger: list[tuple[int, ...]] = []
        for smaller_set in alive:
            for index in range(smaller_set[-1] + 1 if smaller_set else 0, len(pairs)):
                chosen = (*smaller_set, index)
                if any(set(fix) <= set(chosen) for _, fix in found):
                    continue
                removed = [pairs[each] for each in chosen]
                count = _count(file, removed)
                if len(found) >= fixes and count > sorted(each for each, _ in found)[fixes - 1]:
                    continue
                tried += 1
                if tried > MOST_FIXES_TO_TRY:
                    raise TooLarge(
                        "this TRIP has too many sets of PERSONs in LOCKs for the OPTIMIZER to"
                        " try one by one"
                    )
                changed = taken_out(file, removed)
                if works(changed):
                    if file.firsts:
                        plan = ranked(changed, 1)
                        if plan is None:
                            raise AssertionError("no plan ranked for a working fix")
                        plans[chosen] = plan
                        count = _count(file, removed, plan.who)
                    found.append((count, chosen))
                else:
                    bigger.append(chosen)
        alive = bigger
    if len(found) > fixes:
        last = sorted(each for each, _ in found)[fixes - 1]
        found = [(count, chosen) for count, chosen in found if count <= last]
    asked = holders(file)
    shown: list[tuple[tuple[int, int], tuple[int, ...], Ranked]] = []
    for count, chosen in found:
        first = plans.get(chosen) or ranked(taken_out(file, [pairs[each] for each in chosen]), 1)
        if first is None:
            raise AssertionError("a fix works, and the OPTIMIZER ranks no plan for it")
        shown.append((count, chosen, first))
    gives = [delivered(file, *first.plan) for _, _, first in shown]
    totals = [total(asked, each) for each in gives]
    shortfalls = [
        shortfall(
            asked,
            gives[index],
            [gives[other] for other in range(len(shown)) if shown[other][0] == shown[index][0]],
        )
        for index in range(len(shown))
    ]
    order = sorted(
        range(len(shown)),
        key=lambda index: (shown[index][0], shortfalls[index], -totals[index], shown[index][1]),
    )
    return Repair(
        tuple(
            _fix(file, [pairs[each] for each in shown[index][1]], shown[index][2])
            for index in order[:fixes]
        ),
        Answer.FEASIBLE,
    )


def lock_pairs(file: File) -> list[Pair]:
    """Each LOCK with each PERSON that it names, in the FILE's order of LOCKs and of PERSONs.
    A LOCK that lists OPTIONs is one of them."""
    people = [person.id for person in file.persons]
    return [
        (lock.id, person)
        for lock in file.decisions
        if isinstance(lock, Lock | FirstOf)
        for person in sorted(lock.persons, key=people.index)
    ]


def taken_out(file: File, pairs: Iterable[Pair]) -> File:
    """The TRIP with these PERSONs taken out of these LOCKs. A LOCK with nobody left is gone."""
    out: dict[str, set[str]] = {}
    for lock, person in pairs:
        out.setdefault(lock, set()).add(person)
    decisions: list[Decision] = []
    for decision in file.decisions:
        if isinstance(decision, Lock | FirstOf) and decision.id in out:
            left = tuple(each for each in decision.persons if each not in out[decision.id])
            if not left:
                continue
            decision = replace(decision, persons=left)
        decisions.append(decision)
    return replace(file, decisions=tuple(decisions))


def _unused(file: File, pairs: Sequence[Pair], who: Who | None) -> tuple[str, ...]:
    """BOOKINGs left unused for someone released, once each. With ordinary LOCKs
    a minimal fix cannot put a released PERSON back in that OPTION. With lists,
    before ranking, zero is a lower bound safe for pruning supersets."""
    if who is None and file.firsts:
        return ()
    attending = (
        {}
        if who is None
        else {option.id: persons for option, persons in zip(file.options, who, strict=True)}
    )
    options = {lock.id: {lock.option} for lock in file.locks}
    options.update((lock.id, set(lock.options)) for lock in file.firsts)
    return tuple(
        fact.id
        for fact in file.facts
        if isinstance(fact, Booking)
        and any(
            person in fact.covers
            and (covered := options[lock].intersection(fact.options))
            and all(person not in attending.get(option, ()) for option in covered)
            for lock, person in pairs
        )
    )


def _count(file: File, pairs: Sequence[Pair], who: Who | None = None) -> tuple[int, int]:
    """What a fix counts: its changes, and then the PERSONs it affects."""
    changes = len({lock for lock, _ in pairs}) + len(_unused(file, pairs, who))
    return changes, len({person for _, person in pairs})


def _fix(file: File, pairs: Sequence[Pair], first: Ranked) -> Fix:
    """The fix that takes out these PERSONs, given in the FILE's order, with its plan."""
    out: dict[str, list[str]] = {}
    for lock, person in pairs:
        out.setdefault(lock, []).append(person)
    taken = {person for _, person in pairs}
    affected = tuple(person.id for person in file.persons if person.id in taken)
    return Fix(
        tuple((lock, tuple(persons)) for lock, persons in out.items()),
        _unused(file, pairs, first.who),
        affected,
        first,
    )


def placed(
    file: File,
    who: Who,
    keeps: Keeps = (),
    spends: Spent = (),
    starts: Starts = (),
    lengths: Lengths = (),
    *,
    behind: Fraction,
) -> Placed:
    """A plan in the ranking, with this worst shortfall."""
    gives = delivered(file, who, keeps, spends, starts, lengths)
    asked = holders(file)
    scores = tuple(
        (holder.person, score(holder, middle_of(holder), gives[holder.person]))
        for holder in asked
        if holder.holds
    )
    return Placed(
        who, behind, scores, far_behind(asked, dict(scores)), keeps, spends, starts, lengths
    )


def far_behind(asked: Sequence[Holder], scores: Mapping[str, Fraction]) -> tuple[str, ...]:
    """The PERSONs whom a plan with these SCOREs leaves far behind.

    That is, where a PERSON's SCORE is less than half the average of the others' SCOREs, and
    that average is above 0. Only the PERSONs who hold a WANT, not at 0, count.
    """
    counted = [holder.person for holder in asked if holder.holds]
    found: list[str] = []
    for person in counted:
        others = [scores[other] for other in counted if other != person]
        if not others:
            continue
        average = sum(others, Fraction(0)) / len(others)
        if average > 0 and scores[person] < average / 2:
            found.append(person)
    return tuple(found)


def lowest(asked: Sequence[Holder], scores: Mapping[str, Fraction]) -> Fraction | None:
    """The lowest SCORE of a plan with these SCOREs, to the millionth: the lowest SCORE of a
    PERSON who holds a WANT, not at 0. None where fewer than two PERSONs hold one."""
    counted = [scores[holder.person] for holder in asked if holder.holds]
    return to_the_millionth(min(counted)) if len(counted) >= 2 else None


def raising_the_lowest(
    asked: Sequence[Holder], first: Placed, plans: Sequence[Placed]
) -> tuple[Placed, ...]:
    """The plans that raise the lowest SCORE, from the plan shown first, ``first``.

    ``plans`` are the plans that the OPTIMIZER ranks, in plan order. The next plan in the list
    is the one with the highest total under the middle weights, to the millionth, of those
    whose lowest SCORE is higher than that of the plan before it, and of those the first in
    plan order. Where a plan with the same total has a higher lowest SCORE still, it takes that
    plan's place. So no plan beats one in the list on both its total and its lowest SCORE.
    """

    def low(plan: Placed) -> Fraction:
        found = lowest(asked, dict(plan.scores))
        assert found is not None
        return found

    def above(floor: Fraction) -> Placed | None:
        higher = [plan for plan in plans if low(plan) > floor]
        if not higher:
            return None
        top = max(to_the_millionth(plan.total) for plan in higher)
        return next(plan for plan in higher if to_the_millionth(plan.total) == top)

    if lowest(asked, dict(first.scores)) is None:
        return ()
    found: list[Placed] = []
    candidate = above(low(first))
    while candidate is not None:
        after = above(low(candidate))
        if after is None or to_the_millionth(after.total) != to_the_millionth(candidate.total):
            found.append(candidate)
        candidate = after
    return tuple(found)


def shown_first(
    file: File,
    report: Report,
    first: Placed,
    rival: Plan | None,
    ranked_next: tuple[Placed, ...],
    raised: tuple[Placed, ...],
    best: Fraction,
    found: tuple[Unknown | UnknownPrice, ...],
    alone: bool,
) -> Ranked:
    """What the OPTIMIZER says of the plan it shows first, given what the ranking says of it,
    its report, its rival where it is not first for sure, the plans ranked next, the plans
    that raise the lowest SCORE, the best SCORE, the FACTs that could raise it and whether it
    is the only plan that works and holds nothing needless.
    """
    beaten_by = None
    if rival is not None:
        asked = holders(file)
        gives, theirs = delivered(file, *first.plan), delivered(file, *rival)
        closer = tuple(
            holder.person
            for holder in asked
            if most_ahead(holder, theirs[holder.person], gives[holder.person]) > 0
            and most_ahead(holder, gives[holder.person], theirs[holder.person]) > 0
        )
        beaten_by = Rival(rival[0], closer, rival[1], rival[2], rival[3], rival[4])
    return Ranked(
        first.who,
        first.shortfall <= 0,
        first.shortfall,
        beaten_by,
        first.scores,
        could_gain(file, first.who, first.spent, first.lengths),
        first.far_behind,
        unranked(file),
        no_wants_yet(file),
        gone_ahead(file),
        set_aside(file),
        no_amounts(file),
        report,
        ranked_next,
        raised,
        first.keeps,
        best,
        found,
        first.spent,
        first.starts,
        alone,
        first.lengths,
    )
