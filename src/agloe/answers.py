"""The three answers, ROBUST and the evidence, for any search.

``check`` follows the sections "The three answers", "ROBUST" and "Evidence" of spec/rules.md.
It asks a search three things: which ITINERARY is shown in a world, whether anything works in a
world, and whether anything can work once records are taken out of the FILE. By default the
search is the reference checker's, which tries everything. The COMPILER passes its solver
search instead, and the answers and the evidence are worked out here in either case.
"""

from collections.abc import (
    Callable,
    Collection,
    Container,
    Generator,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
    Set,
)
from concurrent.futures import Executor, ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from itertools import combinations, islice
from typing import cast

from agloe.file import (
    FIRST_TIME,
    Booking,
    Cap,
    Complete,
    CompleteFor,
    CompleteNeedsRightFor,
    CompleteRequires,
    CompleteRequiresObject,
    CompleteRights,
    CompleteRightsFor,
    CompleteTransfers,
    Counted,
    Decision,
    End,
    Fact,
    File,
    Has,
    KnownFrom,
    Lock,
    Money,
    NeedsRightFor,
    Now,
    ObjectStarts,
    Offer,
    Payment,
    PersonCap,
    Rate,
    RefusesObject,
    Requires,
    RequiresObject,
    Split,
    Start,
    StartsFrom,
    Term,
    Variant,
    WithObject,
)
from agloe.reference import (
    Broken,
    Itinerary,
    Remaining,
    Shares,
    Unknown,
    Where,
    World,
    any_works,
    arrived,
    as_well_as,
    asks_long_enough,
    at_each_length,
    borne_by_places,
    broken_as_listed,
    brought_in,
    can_work,
    day_of_stretch,
    first_shown,
    goes_along,
    has_to_end_at,
    in_scope,
    in_world,
    just_before,
    longest_case,
    might_bear,
    no_better_than,
    not_together,
    payments,
    places_taken,
    price_of,
    said_about,
    shared_way_to_pay,
    shares_of,
    taking_a_place,
    timed_world,
    unknowns,
    whereabouts,
    with_no_offer,
    with_one_required,
    with_these_at_best,
    with_this_long,
    within_reach,
    worst_case,
)

# How many records in a row the search for a conflict takes out one at a time before it takes
# them out in runs. Where most records stay, runs would ask more questions than they save.
_BEFORE_RUNS = 8
# A minute, in seconds. The times and lengths of a FILE are mostly whole minutes, and so is
# the length at which a TRIP stops working: see ``_first_failing``.
_MINUTE = 60


class Answer(Enum):
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNDETERMINED = "UNDETERMINED"


@dataclass(frozen=True)
class Cover:
    """What gives a PERSON their right to an OPTION in the plan shown.

    ``by`` is the id of a BOOKING, or of an OFFER from which the PERSON takes a place. A place
    is ``to_buy``: nothing secures it until a BOOKING does. It has a ``price``, and the
    ``budget`` that pays it. A price of nothing has no BUDGET.

    A place that covers an OBJECT names the ``object``, and no PERSON. ``might`` says that
    the OBJECT only might be in the OPTION: nobody knows where it is, or whether the OPTION
    takes it along. The place has to be bought only if the OBJECT is there.

    ``together`` comes with a place for an OBJECT that takes places in one set of OPTIONs
    or in another, and never in two of the sets: nobody knows where it is, and it is in one
    place at a time. It holds each set, with the OPTIONs in the order of the plan. A cap
    counts the set that costs the most.

    ``place`` comes with a place of an OFFER whose places hold several PERSONs: its number
    among the places of that OFFER that the plan buys, from 1. The PERSONs of an OPTION whose
    places have the same number share that place there, and it is bought once.

    ``shared_by`` comes with a place for PERSONs whose price several BUDGETs share: each of
    them, in the FILE's order, with what it pays. Then ``budget`` is None.

    A place of an OFFER for several OPTIONs is bought once, at the first step of the plan
    where it gives a PERSON a right. ``later`` holds the OPTIONs of the later such steps, in
    the order of the plan, on each Cover of that first step. At each of those the right of
    each PERSON who takes the place there comes from it: their Cover is there ``again``,
    which names the OPTION where the place is bought, and it buys nothing more.
    """

    option: str
    person: str | None
    by: str
    to_buy: bool
    price: Money | None = None
    budget: str | None = None
    object: str | None = None
    might: bool = False
    together: tuple[tuple[str, ...], ...] = ()
    place: int | None = None
    shared_by: tuple[tuple[str, Money], ...] = ()
    later: tuple[str, ...] = ()
    again: str | None = None

    def charged_to(self, budget: str) -> int:
        """What this place charges to a BUDGET, in ten-thousandths of the currency of its price."""
        if self.price is None:
            return 0
        if self.budget == budget:
            return self.price.units
        return sum(part.units for each, part in self.shared_by if each == budget)


@dataclass(frozen=True)
class Bet:
    """A place that a PERSON has to buy before anybody can know a length of time, and that
    clashes once the length is too long.

    The ``person`` takes a place of the ``offer`` for the ``option`` in the plan of the case,
    and the OFFER ``expires`` at that time. ``known`` is the FACT that says when the length
    can first be known. None: no FACT says so, and the place only might be a BET.

    ``at`` is the time that the TRIP is looked at. With such a FACT it is the time the FACT
    states. Without one it is the earliest time at which the place is a BET if the length
    can first be known then: if the length can be known before it, the place is none.

    The clash is there once the length is longer than ``over`` seconds. ``record`` is the
    LOCK or the WANT that the place clashes with, for the PERSON ``whose``: that PERSON
    can do what it asks, and not once the buyer also takes part in the OPTION of the
    place. None: the buyer cannot take part in that OPTION at all.

    ``before`` is the time before which the PERSON has to buy a place for the OPTION, if
    the length can first be known at ``at``: the last time at which an OFFER for the OPTION
    expires that has expired by then.

    ``bought`` holds the places that the plan has bought by that time: those whose OFFER
    has expired by then, each as the plan takes and pays it. The clash is worked out with
    those places bought and no other place of such an OFFER.

    ``since`` comes with a FILE that states no time now. The BET is worked out in one
    stretch of time, and it holds from this time on: the start of that stretch, or of the
    earliest stretch before it that has the same case with the same BETs, with no other
    between them. None: it holds at any time before the case ends.

    ``starts`` gives the start that the plan of the case gives each OPTION from which a term
    for cancelling a place of the OFFER counts, where the term moves with the plan.
    """

    person: str
    option: str
    offer: str
    expires: int
    known: str | None
    at: int
    over: int
    before: int
    record: str | None = None
    whose: str | None = None
    bought: tuple[Cover, ...] = ()
    since: int | None = None
    starts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Missing:
    """An unknown FACT the answer depends on.

    ``at_most`` is the most seconds a length of time can be for a FEASIBLE TRIP. ``buys``
    comes with a FACT about money, and says who buys which place in one plan that works when
    the FACT's set turns out well. For a price, they are the places of its OFFER. For a
    BUDGET that can pay for a PERSON, they are the places that PERSON has to pay for.

    ``of`` comes with what an OPTION requires of a CAPABILITY, where that is the only FACT of
    its set. It is the most the OPTION can require for a FEASIBLE TRIP: "one" where it can
    require it of one PERSON, and "none" where it can require nothing.

    ``at_hand_for`` comes with another transfer of an OBJECT. It holds each check of the
    OBJECT in one plan that works when the set turns out well: an OPTION, and "requires"
    where the OBJECT has to be at hand for it, or "refuses" where no PERSON may have the
    OBJECT in it. With each comes whether a FACT says that the OPTION requires or refuses
    the OBJECT: without one, the OPTION might. Then comes whether the check already holds
    with what the FILE lists, in that plan. Nobody has worked out whether another transfer
    can make all of them hold: the set is not settled.

    ``bets`` comes with a length of time of an OPTION that has a limit: each place of the
    plan at that limit that is a BET on the length, or might be.
    """

    unknown: Unknown
    at_most: int | None
    buys: tuple[Cover, ...] = ()
    of: str | None = None
    at_hand_for: tuple[tuple[str, str, bool, bool], ...] = ()
    bets: tuple[Bet, ...] = ()
    # Evidence for the limit, including a plan that lets the buyer wait. Two stretches
    # with the same case can have different witnesses. Keep the later one, which works
    # in both stretches, without splitting the case just because its evidence differs.
    at_limit: tuple[str, ...] = field(default=(), compare=False, repr=False)


@dataclass(frozen=True)
class CapRow:
    """What a report says about one cap, so that anybody can check it.

    ``paid`` is what the BOOKINGs charged to it for sure. ``might`` holds each BOOKING that
    might have charged it besides, with the amount where the FILE states one, and None where
    the BOOKING states no payment. ``asked`` holds those among them whose charge a set of
    unknown FACTs asks about. ``to_buy`` is what the plan buys from it, and ``if_needed`` the
    most it buys besides, if OPTIONs turn out to need a right or an OBJECT turns out to be
    there: ``bought_if_needed`` says which purchases that counts. ``left`` is what the cap still
    allows after all of that, with each BOOKING in ``might`` counted in full unless the set
    asks about it. Whatever else comes to be charged to the cap has to fit in it. The
    amounts are whole ten-thousandths of the cap's currency.

    ``left_for`` is for an OFFER with no price yet whose places cover OBJECTs: the OFFER,
    and what the cap allows for each place that the plan takes of it, where that is more
    than an equal share of ``left``. The cap counts the set of an OBJECT's places that
    costs the most, and a place is bought only with the others of its own sets.
    """

    cap: str
    paid: int
    might: tuple[tuple[str, int | None], ...]
    asked: tuple[str, ...]
    to_buy: int
    if_needed: int
    left: int
    left_for: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class PersonCapRow:
    """What a report says about one cap on a PERSON, so that anybody can check it.

    ``paid`` is the most of what the BOOKINGs paid that might be the PERSON's cost.
    ``unsplit`` holds the BOOKINGs among them that it counts in full, as nobody has said how
    they split. ``unsourced`` holds those with a payment in the cap's currency that names no
    BUDGET: it counts that payment, which might have come from none of the FILE's BUDGETs and
    then counts for nothing. ``to_buy`` is the PERSON's cost of what the plan buys for sure, and
    ``if_needed`` the most of what it buys only if OPTIONs turn out to need a right or an
    OBJECT turns out to be there. ``left`` is what the cap still allows after all of that.
    The amounts are ten-thousandths of the cap's currency, as exact fractions: a third of a
    room is a third of its price.
    """

    cap: str
    paid: Fraction
    unsplit: tuple[str, ...]
    unsourced: tuple[str, ...]
    to_buy: Fraction
    if_needed: Fraction
    left: Fraction


@dataclass(frozen=True)
class Supply:
    """Who meets one requirement of an OPTION in the plan shown.

    ``of`` is "one" or "each", as the FILE states it, and None where the FILE does not say
    what the OPTION requires of the CAPABILITY. ``persons`` have the CAPABILITY by a FACT:
    the first of those who take part, in the FILE's order, where one PERSON is enough, and
    everybody who takes part otherwise.
    """

    option: str
    capability: str
    of: str | None
    persons: tuple[str, ...]


@dataclass(frozen=True)
class Stay:
    """Where an OBJECT is from one point of the plan shown.

    ``where`` holds each place it might be: one, or several where the FILE leaves open what an
    OPTION does with it or where it starts. ``since`` is the OPTION from whose start it is
    there, and None from the start of the TRIP. ``how`` says what the OPTION did: "handed
    over", "kept" or "carried". It is "kept if held" where the OPTION keeps the OBJECT and
    nobody knows whether a PERSON in it has it: then the OPTION keeps it if one does. It is
    "unknown action" where the FILE does not say what the OPTION does with the OBJECT: it
    might keep it, or take it along where it requires it. It is "unknown requirement"
    where the FILE says that the OPTION carries the OBJECT and not whether it requires it:
    the OBJECT goes along if it does. It is "arrived" where the OBJECT was in the OPTION, or
    might have been, and lies at the PLACE where the OPTION ends: then it is there from the
    end of the OPTION.
    """

    where: tuple[Where, ...]
    since: str | None = None
    how: str | None = None


@dataclass(frozen=True)
class Use:
    """An OPTION of the plan shown that requires an OBJECT or refuses it, or might.

    ``check`` is "requires" or "refuses". ``stated`` says whether a FACT says that it does.
    ``where`` holds each place the OBJECT might be just before the OPTION starts. Each is at
    hand where the OPTION requires the OBJECT. None is a PERSON who takes part where the
    OPTION refuses it.

    ``check`` is "needs a right for" where the OPTION needs a right for the OBJECT, or
    might, and a PERSON who takes part has the OBJECT, or it is handed over or carried
    there. ``by`` is then the BOOKING that covers the OBJECT. Where none does, ``offer`` is
    the OFFER that the OBJECT takes a place of there.
    """

    option: str
    stated: bool
    where: tuple[Where, ...]
    check: str = "requires"
    by: str | None = None
    offer: str | None = None


@dataclass(frozen=True)
class Carried:
    """One OBJECT in the plan shown: where it is, and which OPTIONs require or refuse it."""

    object: str
    stays: tuple[Stay, ...]
    uses: tuple[Use, ...]


@dataclass(frozen=True)
class Plan:
    """One plan that works where a set of unknown FACTs turns out well, in a FILE with a cap.

    ``buys`` says who buys which place, at what price and from which BUDGET. ``caps`` gives
    the sum that has to hold for each cap.
    """

    buys: tuple[Cover, ...]
    caps: tuple[CapRow, ...]


@dataclass(frozen=True)
class Report:
    """The answer and its evidence.

    FEASIBLE: the ITINERARY shown, the FACTs, WANTs and DECISIONs it relies on, whether it is
    ROBUST, what it breaks when every CONTINGENT duration runs longest, and what gives each
    PERSON their right to each OPTION that needs one or might. INFEASIBLE: FACTs, WANTs and
    DECISIONs that conflict, and whether they conflict only ``given_budgets``: with the BUDGETs
    as the FILE lists them. UNDETERMINED: each smallest set of unknown FACTs that would be
    enough.

    In a FILE with a cap, a FEASIBLE Report has a row for each cap in ``caps``, and an
    UNDETERMINED one has a plan for each set of ``missing`` in ``plans``, in the same order.

    An UNDETERMINED Report of a FILE that states no time now, and has an OFFER that states
    when it expires, says in ``before`` until when each set of ``missing`` is enough, in the
    same order. None: at any time. A set can be empty there: the TRIP works before that
    time with nothing else found out. Any other Report leaves ``before`` empty.

    A FEASIBLE Report says in ``supplies`` who meets each requirement of an OPTION in the
    ITINERARY shown. It says in ``objects`` where each OBJECT is that an OPTION of the
    ITINERARY requires or refuses, or might.

    The Report on a FILE with VARIANTs asked about has a Report on each in ``variants``, in the
    order asked. The rest of it is about the TRIP, as if no VARIANT were asked about.

    Where some plan might work, ``in_no_plan`` names each OFFER and each BOOKING with a
    DEADLINE that a report lists where no plan that might work has a PERSON in any of its
    OPTIONs, in the FILE's order, as ``_in_no_plan`` finds them. A Report on a VARIANT names
    none: the DEADLINEs are listed once, for the TRIP.

    Where some plan might work, ``firsts`` gives each LOCK that lists OPTIONs, by its id, with
    the OPTION it takes, in the FILE's order: the first of its list that is still possible, as
    ``firsts_taken`` finds it. The rest of the Report is about the TRIP with a LOCK on that
    OPTION instead.
    """

    answer: Answer
    itinerary: Itinerary = ()
    relies_on: tuple[str, ...] = ()
    robust: bool | None = None
    at_worst: tuple[Broken, ...] = ()
    rights: tuple[Cover, ...] = ()
    conflict: tuple[str, ...] = ()
    given_budgets: bool = False
    missing: tuple[tuple[Missing, ...], ...] = ()
    caps: tuple[CapRow, ...] = ()
    plans: tuple[Plan, ...] = ()
    before: tuple[int | None, ...] = ()
    supplies: tuple[Supply, ...] = ()
    objects: tuple[Carried, ...] = ()
    variants: tuple[Supposed, ...] = ()
    in_no_plan: tuple[str, ...] = ()
    firsts: tuple[tuple[str, str], ...] = ()
    person_caps: tuple[PersonCapRow, ...] = ()


@dataclass(frozen=True)
class Supposed:
    """The Report on one VARIANT, by its id: on the TRIP as the VARIANT supposes it."""

    variant: str
    report: Report


type Shown = Callable[[File, World], Itinerary | None]
type Works = Callable[[File, World], bool]
type CanWork = Callable[[Remaining], bool]


@dataclass(frozen=True)
class Deadline:
    """A DEADLINE: the time at which a term of a BOOKING starts, for cancelling or for changing.

    ``after`` is what cancelling costs in that term, and ``before`` what it costs in the
    term before it: one amount for each currency, and none where it costs nothing. None: the
    FILE states no cost there. ``first`` says that the term is the first of its list, so
    that the FILE states nothing of the time before it. The two costs are never the same
    stated cost.

    ``kind`` is "cancelling" or "changing". For a term for changing, the two costs are what
    the seller charges for a change: the fee alone.

    ``refused_after`` says that the term that starts states that the seller accepts no
    cancellation, or no change, and ``refused_before`` that the term before it states so.
    Such a term states no cost. The two terms never both state it.

    ``counted`` is how the FILE states the time of the term where it counts it from another
    moment. ``at`` is None where the FILE does not fix that moment: nobody knows the time yet,
    or it moves with the plan, as ``moves`` says.
    """

    at: int | None
    booking: str
    before: tuple[Money, ...] | None
    after: tuple[Money, ...] | None
    first: bool = False
    kind: str = "cancelling"
    refused_before: bool = False
    refused_after: bool = False
    counted: Counted | None = None
    moves: bool = False

    @property
    def change(self) -> str:
        """How the cost changes: it "rises", "falls" or "differs", or a side is not stated.

        It differs where it is more in one currency and less in another: amounts in different
        currencies are never added or compared.

        Where the seller accepts none in the term that starts, the chance "ends" after a
        term that states a cost, and nothing is stated before otherwise. Where the seller
        accepted none in the term before, the chance "starts" with a stated cost.
        """
        if self.refused_after:
            return "ends" if self.before is not None else "not stated before"
        if self.refused_before:
            return "starts" if self.after is not None else "not stated from then"
        if self.before is None or self.after is None:
            sides = [(self.before, "before"), (self.after, "from then")]
            return "not stated " + " or ".join(side for cost, side in sides if cost is None)
        more, less = _more_and_less(self.before, self.after)
        if more and less:
            return "differs"
        return "rises" if more else "falls"

    @property
    def stake(self) -> tuple[Money, ...] | None:
        """The STAKE: what cancelling costs more once the DEADLINE has passed, or the fee.

        Empty: nothing. That is so where the cost falls, and wherever it is nothing
        in the new term, whatever it was before. None: unknown, because the FILE states no
        cost on one side or on both, or not one sum, because the cost is more in one currency
        and less in another.

        Where the seller accepts none in the term that starts, it is None: after a term with
        a stated cost a chance is lost, and the FILE gives that no amount. Where the seller
        accepted none in the term before, nothing is at STAKE: there was nothing to do
        before the DEADLINE.
        """
        if self.refused_after:
            return None
        if self.refused_before or self.after == ():
            return ()
        if self.before is None or self.after is None:
            return None
        more, less = _more_and_less(self.before, self.after)
        if less:
            return None if more else ()
        return more


def _more_and_less(
    before: Sequence[Money], after: Sequence[Money]
) -> tuple[tuple[Money, ...], bool]:
    """What the later cost has more of, by currency, and whether it has less of any.

    An amount in a currency that the earlier cost does not have is more by all of it, as the
    FILE states it.
    """
    was = {each.currency: each for each in before}
    now = {each.currency: each for each in after}
    more = tuple(
        each.less(was[each.currency]) if each.currency in was else each
        for each in after
        if each.currency not in was or each.units > was[each.currency].units
    )
    less = any(each.currency not in now or each.units > now[each.currency].units for each in before)
    return more, less


# The two lists of terms that a BOOKING can state, in the order a report names them.
KINDS_OF_TERMS = ("cancelling", "changing")


def deadlines(file: File) -> tuple[Deadline, ...]:
    """The DEADLINEs that a report of this FILE lists, earliest first.

    The time of a term for cancelling is a DEADLINE, unless the FILE states the same cost for
    that term and for the one before it. A term with no stated cost is one, also after a term
    with none: the terms change there, and nobody has said how. Before a first term that
    states its time, the FILE states nothing. The terms for changing give DEADLINEs in the
    same way, apart from those for cancelling.

    Where the FILE states the time now, these are the DEADLINEs after it. One at that very
    time has passed: its term holds already. Where it states none, they are all of them.
    DEADLINEs at one instant come in the FILE's order of BOOKINGs, and those of one BOOKING
    with cancelling first.

    A term whose time nobody knows yet gives a DEADLINE with no time, after all the others.
    It has passed where a later term of its list has: the terms come in the order of time.
    """
    now = file.now()
    found: list[Deadline] = []
    for fact in file.facts:
        if not isinstance(fact, Booking):
            continue
        for kind in KINDS_OF_TERMS:
            held: Term | None = None
            terms = fact.terms(kind)
            for index, term in enumerate(terms):
                before = None if held is None else held.costs
                changes = not _say_the_same(held, term)
                if now is None:
                    to_come = term.since is not None or term.unknown
                elif term.since is not None:
                    to_come = term.since > now.at
                else:
                    to_come = term.unknown and not any(
                        later.since is not None and later.since <= now.at
                        for later in terms[index + 1 :]
                    )
                if changes and to_come:
                    was_refused = held is not None and held.refused
                    found.append(
                        Deadline(
                            term.since,
                            fact.id,
                            before,
                            term.costs,
                            held is None,
                            kind,
                            was_refused,
                            term.refused,
                            term.counted,
                            term.moves is not None,
                        )
                    )
                held = term
    return tuple(sorted(found, key=lambda each: (each.at is None, each.at or 0)))


@dataclass(frozen=True)
class Expiry:
    """A DEADLINE: the time at which an OFFER expires. Its places can be bought before it.

    ``counted`` is how the FILE states the time where it counts from another moment. ``at`` is
    None where the FILE does not fix that moment: nobody knows the time yet.
    """

    at: int | None
    offer: str
    counted: Counted | None = None


def expiries(file: File) -> tuple[Expiry, ...]:
    """The expiries that a report of this FILE lists, earliest first.

    Each OFFER that states when it expires has one. Where the FILE states the time now,
    these are the ones after it: an OFFER has expired at the time it states. Where it
    states none, they are all of them. Expiries at one instant come in the FILE's order.
    Those whose time nobody knows yet come last, in the FILE's order: nobody knows whether
    they have passed.
    """
    found = [
        Expiry(fact.expires, fact.id, fact.expires_counted)
        for fact in file.facts
        if isinstance(fact, Offer)
        and (fact.expires is not None or fact.expires_counted is not None)
        and fact.id not in file.expired
    ]
    return tuple(sorted(found, key=lambda each: (each.at is None, each.at or 0)))


@dataclass(frozen=True)
class Opening:
    """A DEADLINE: the time at which an OFFER goes on sale. Its places can be bought from it.

    ``counted`` and a time of None mean what they mean for an expiry.
    """

    at: int | None
    offer: str
    counted: Counted | None = None


def openings(file: File) -> tuple[Opening, ...]:
    """The times at which OFFERs go on sale that a report of this FILE lists, earliest first.

    Each OFFER that states when it goes on sale has one. Where the FILE states the time now,
    these are the ones after it: at that very time, the OFFER is on sale. Where it states
    none, they are all of them. Those at one instant come in the FILE's order. Those whose
    time nobody knows yet come last, in the FILE's order, unless the OFFER has expired: it
    went on sale before that.
    """
    now = file.now()
    found = [
        Opening(fact.opens, fact.id, fact.opens_counted)
        for fact in file.facts
        if isinstance(fact, Offer)
        and (
            (fact.opens is not None and (now is None or fact.opens > now.at))
            or (
                fact.opens is None
                and fact.opens_counted is not None
                and fact.id not in file.expired
            )
        )
    ]
    return tuple(sorted(found, key=lambda each: (each.at is None, each.at or 0)))


def every_deadline(file: File) -> tuple[Deadline | Expiry | Opening, ...]:
    """Every DEADLINE that a report of this FILE lists, earliest first.

    Those at one instant come in the FILE's order of FACTs, a BOOKING and an OFFER alike.
    An OFFER goes on sale before it expires, so its two never come at one instant. Those
    whose time moves with the plan come next, and those whose time nobody knows yet last,
    each in the FILE's order, and where an OFFER has two, the time it goes on sale comes
    first.
    """
    order = {fact.id: at for at, fact in enumerate(file.facts)}
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}

    def moves(found: Deadline | Expiry | Opening) -> bool:
        if isinstance(found, Deadline):
            return found.moves
        offer = offers[found.offer]
        return (offer.expires_moves if isinstance(found, Expiry) else offer.opens_moves) is not None

    def place(found: Deadline | Expiry | Opening) -> tuple[int, int, int, bool]:
        named = order[found.booking if isinstance(found, Deadline) else found.offer]
        later = 0 if found.at is not None else 1 if moves(found) else 2
        return later, found.at or 0, named, isinstance(found, Expiry)

    return tuple(sorted([*deadlines(file), *expiries(file), *openings(file)], key=place))


def with_no_expiry(file: File) -> tuple[str, ...]:
    """The OFFERs that do not state when they expire, in the FILE's order."""
    return tuple(
        fact.id
        for fact in file.facts
        if isinstance(fact, Offer) and fact.expires is None and fact.expires_counted is None
    )


def _the_same(one: Sequence[Money] | None, other: Sequence[Money] | None) -> bool:
    """Whether two costs are stated and are the same amount in every currency."""
    if one is None or other is None:
        return False
    return {each.currency: each.units for each in one} == {
        each.currency: each.units for each in other
    }


def _say_the_same(one: Term | None, other: Term) -> bool:
    """Whether a term and the one before it state the same thing.

    Both say that the seller accepts none, or both state the same cost. A term with no
    stated cost is the same as no other: nobody has said what it holds.
    """
    if one is None:
        return False
    if one.refused or other.refused:
        return one.refused == other.refused
    return _the_same(one.costs, other.costs)


@dataclass(frozen=True)
class Holding:
    """The term of a list that holds at a time: the last one that has started by then.

    ``term`` is None where none has. ``known`` is False where nobody can tell yet which term
    holds: a term whose time nobody knows might have started by then, or might not. ``moves``
    says that each such term has a time that moves with the plan.
    """

    known: bool
    term: Term | None = None
    moves: bool = False


def term_at(terms: Sequence[Term], at: int) -> Holding:
    """The term of a list that holds at a time, for a BOOKING made, or a place bought, before
    it. A first term that leaves out its time holds from then.

    The terms come in the order of time. So a term whose time nobody knows has started where
    a later one has, and has not where an earlier one has not.
    """
    started = [
        index
        for index, term in enumerate(terms)
        if (index == 0 and term.from_purchase) or (term.since is not None and term.since <= at)
    ]
    last = started[-1] if started else -1
    later = [(index, term.since) for index, term in enumerate(terms) if index > last]
    waiting = next(
        (index for index, since in later if since is not None and since > at), len(terms)
    )
    unsure = [term for term in terms[last + 1 : waiting] if term.unknown]
    if unsure:
        return Holding(False, moves=all(term.moves is not None for term in unsure))
    return Holding(True, terms[last] if last >= 0 else None)


def _holding_now(file: File, kind: str) -> list[tuple[str, Holding]]:
    """The term of each BOOKING with terms that holds at the time now, in the FILE's order.

    It is the last one that has started. Empty where the FILE does not state the time now.
    """
    now = file.now()
    if now is None:
        return []
    return [
        (fact.id, term_at(fact.terms(kind), now.at))
        for fact in file.facts
        if isinstance(fact, Booking) and fact.terms(kind)
    ]


def unknown_now(file: File, kind: str) -> tuple[str, ...]:
    """The BOOKINGs for which nobody can tell yet what cancelling costs at the time now, or
    what a change costs: a term whose time nobody knows might have started by then. In the
    FILE's order, and among those of ``costs_now``, with no cost. ``kind`` is "cancelling"
    or "changing"."""
    return tuple(id for id, held in _holding_now(file, kind) if not held.known)


def moving_now(file: File, kind: str) -> tuple[str, ...]:
    """The BOOKINGs among those of ``unknown_now`` for which only terms whose time moves with
    the plan might have started by the time now. In the FILE's order."""
    return tuple(id for id, held in _holding_now(file, kind) if not held.known and held.moves)


def costs_now(file: File, kind: str) -> tuple[tuple[str, tuple[Money, ...] | None], ...]:
    """What cancelling each BOOKING with terms costs at the time now, in the FILE's order.

    It is the cost of the term that holds at that time: the last one that has started. None:
    the FILE states no cost for that time. Empty where the FILE does not state the time now.
    ``kind`` is "cancelling", or "changing" for what the seller charges for a change.
    """
    return tuple(
        (id, None if held.term is None else held.term.costs)
        for id, held in _holding_now(file, kind)
    )


def not_accepted_now(file: File, kind: str) -> tuple[str, ...]:
    """The BOOKINGs whose seller accepts no cancellation at the time now, or no change.

    The term that holds at that time says so. They are among those of ``costs_now``, with
    no cost. ``kind`` is "cancelling" or "changing".
    """
    return tuple(
        id for id, held in _holding_now(file, kind) if held.term is not None and held.term.refused
    )


def costs_at_any_time(file: File, kind: str) -> tuple[tuple[str, tuple[Money, ...]], ...]:
    """What cancelling costs for each BOOKING whose terms state one cost for all time.

    Its first term holds from when the BOOKING was made, and every term states that same
    cost. So a report can say what cancelling it costs though the FILE does not state the
    time now. They come in the FILE's order. ``kind`` is "cancelling", or "changing" for
    what the seller charges for a change.
    """
    costs: list[tuple[str, tuple[Money, ...]]] = []
    for fact in file.facts:
        if isinstance(fact, Booking) and fact.terms(kind):
            first = fact.terms(kind)[0]
            same = all(_the_same(first.costs, term.costs) for term in fact.terms(kind))
            if first.from_purchase and first.costs is not None and same:
                costs.append((fact.id, first.costs))
    return tuple(costs)


def not_accepted_at_any_time(file: File, kind: str) -> tuple[str, ...]:
    """The BOOKINGs whose seller accepts no cancellation at any time, or no change.

    The first term holds from when the BOOKING was made, and every term says that the
    seller accepts none. They come in the FILE's order. ``kind`` is "cancelling" or
    "changing".
    """
    return tuple(
        fact.id
        for fact in file.facts
        if isinstance(fact, Booking)
        and fact.terms(kind)
        and fact.terms(kind)[0].from_purchase
        and all(term.refused for term in fact.terms(kind))
    )


def with_no_terms(file: File, kind: str) -> tuple[str, ...]:
    """The BOOKINGs that state no terms of one kind, in the FILE's order.

    ``kind`` is "cancelling" or "changing".
    """
    return tuple(
        fact.id for fact in file.facts if isinstance(fact, Booking) and not fact.terms(kind)
    )


def check(
    file: File,
    shown: Shown = first_shown,
    works: Works = any_works,
    can_work: CanWork = can_work,
    longest_run: int = 1,
    again: Works | None = None,
    jobs: int = 1,
    deadlines: bool = True,
) -> Report:
    """The answer for this TRIP, with its evidence.

    ``shown``, ``works`` and ``can_work`` are how ITINERARIES are found. By default the
    reference checker tries every choice. A solver can stand in for that search. The answers
    and the evidence are worked out here in either case, from what the search says: the
    ITINERARY that the rule puts first in a world, whether any ITINERARY works in a world,
    and whether any works in some best case of what is left of a FILE. ``longest_run`` is
    for the search for a conflict, as ``_conflict`` says. ``again`` says, with no search,
    whether a plan that the search found before works in a world: True only where one does.
    The search for the longest a length can be uses it, as ``_first_failing`` says.
    ``jobs`` is how many processes the check may work in, as ``reports`` says. Without
    ``deadlines``, the Report names no OFFER or BOOKING in ``in_no_plan``.
    """
    *_, report = reports(
        file,
        shown,
        works,
        can_work,
        ahead=False,
        longest_run=longest_run,
        again=again,
        jobs=jobs,
        deadlines=deadlines,
    )
    if not isinstance(report, Report):
        raise AssertionError("a check ended with no Report")
    return report


def reports(
    file: File,
    shown: Shown = first_shown,
    works: Works = any_works,
    can_work: CanWork = can_work,
    ahead: bool = True,
    longest_run: int = 1,
    again: Works | None = None,
    jobs: int = 1,
    deadlines: bool = True,
) -> Iterator[Answer | Report]:
    """The answer as soon as it is proved, and then the Report that ``check`` gives.

    Both are about the TRIP, as ``_on_the_trip`` gives them. The Report then has the Report on
    each VARIANT asked about, from the same search: the TRIP with each PIN of the VARIANT as
    one more LOCK. One VARIANT plays no part in another's check, or in the TRIP's.

    With ``jobs`` above 1, the check works on the sets of an UNDETERMINED TRIP in that many
    processes at once, as ``_each`` says. The Report is the same: only how soon it comes
    changes. ``shown``, ``works``, ``can_work`` and ``again`` then go to the other processes,
    so they have to be functions of a module, or methods of something that can be sent.
    """
    with _processes(jobs):
        taken = firsts_taken(file, _Might(can_work))
        on_the_trip = (
            _none_still_possible(file, can_work, ahead, longest_run)
            if taken is None
            else _on_the_trip(taken, shown, works, can_work, ahead, longest_run, again)
        )
        for found in on_the_trip:
            if isinstance(found, Report) and taken is not None:
                found = replace(found, firsts=firsts_of(file, taken))
            if isinstance(found, Report) and taken is not None and deadlines:
                found = replace(found, in_no_plan=_in_no_plan(taken, can_work, found.itinerary))
            if isinstance(found, Report) and file.variants:
                supposed = [
                    Supposed(
                        variant.id,
                        check(
                            file.supposing(variant),
                            shown,
                            works,
                            can_work,
                            longest_run,
                            again,
                            deadlines=False,
                        ),
                    )
                    for variant in file.variants
                ]
                found = replace(found, variants=tuple(supposed))
            yield found


def firsts_taken(file: File, might: Callable[[File], bool]) -> File | None:
    """The FILE with each LOCK that lists OPTIONs as a LOCK on the first of them that is
    still possible, or None where none is.

    ``might`` says whether some ITINERARY might work in a FILE whose LOCKs each name one
    OPTION. The LOCKs take theirs in the FILE's order: the first takes the first OPTION of
    its list with which each LOCK after it can still take one of its own, the next takes the
    first that is still possible with that, and so on. So of every choice of one OPTION for
    each such LOCK with which some ITINERARY might work, it is the first in that order, as
    the choices are tried here. A FILE with no such LOCK comes back as it is.
    """
    firsts = file.firsts
    if not firsts:
        return file

    def first_from(taken: dict[str, str]) -> File | None:
        if len(taken) == len(firsts):
            chosen = file.taking(taken)
            return chosen if might(chosen) else None
        lock = firsts[len(taken)]
        for option in lock.options:
            found = first_from({**taken, lock.id: option})
            if found is not None:
                return found
        return None

    return first_from({})


def taking_firsts(file: File, can_work: CanWork = can_work) -> File | None:
    """The FILE with each LOCK that lists OPTIONs as a LOCK on the first of them that is still
    possible, as ``firsts_taken`` takes it where ``can_work`` says what might work, or None
    where none is."""
    return firsts_taken(file, _Might(can_work))


def firsts_of(file: File, taken: File) -> tuple[tuple[str, str], ...]:
    """Each LOCK of ``file`` that lists OPTIONs, by its id, with the OPTION that it takes in
    ``taken``, in the FILE's order."""
    locks = {lock.id: lock.option for lock in taken.locks}
    return tuple((each.id, locks[each.id]) for each in file.firsts)


@dataclass(frozen=True)
class _Might:
    """Whether some ITINERARY might work in a FILE, in some best case of the whole of it."""

    can_work: CanWork

    def __call__(self, file: File) -> bool:
        return self.can_work(Remaining(file))


@dataclass(frozen=True)
class _MightAny:
    """Whether some ITINERARY might work in some best case of what is left of a FILE, with
    any choice of one OPTION for each LOCK that lists OPTIONs."""

    can_work: CanWork

    def __call__(self, left: Remaining) -> bool:
        return (
            firsts_taken(left.file, lambda file: self.can_work(replace(left, file=file)))
            is not None
        )


def _none_still_possible(
    file: File, can_work: CanWork, ahead: bool, longest_run: int
) -> Iterator[Answer | Report]:
    """INFEASIBLE, for a TRIP with a LOCK that lists OPTIONs of which none is still possible.

    The conflict is found as for any TRIP, with each such LOCK read as asking for one of its
    OPTIONs, whichever might work.
    """
    if ahead:
        yield Answer.INFEASIBLE
    conflict, given_budgets = _conflict(Remaining(file), _MightAny(can_work), longest_run)
    yield Report(Answer.INFEASIBLE, conflict=conflict, given_budgets=given_budgets)


def _in_no_plan(file: File, can_work: CanWork, shown: Itinerary = ()) -> tuple[str, ...]:
    """Each OFFER and each BOOKING with a DEADLINE that a report lists where no plan that
    might work has a PERSON in any of its OPTIONs, in the FILE's order.

    A plan might work where it works in some best case of the FILE, as ``can_work`` asks of
    what is left of it. Some plan does: this is asked of no INFEASIBLE TRIP. So a plan that
    might work has a PERSON in an OPTION that ``shown`` has a PERSON in, and in one that a
    LOCK names: those need no question. Of each other OPTION, it is asked one PIN at a time,
    one PERSON in the OPTION, in the FILE's order of PERSONs, until one might work.
    """
    named = {
        each.booking if isinstance(each, Deadline) else each.offer for each in every_deadline(file)
    }
    if not named:
        return ()
    trip = file.without_variants()
    someone = {step.option for step in shown if step.option is not None and step.persons}
    someone |= {lock.option for lock in trip.locks if lock.persons}
    asked: dict[str, bool] = {}

    def has_someone(option: str) -> bool:
        if option in someone:
            return True
        if option not in asked:
            asked[option] = any(
                can_work(Remaining(trip.supposing(_pinned(option, person.id))))
                for person in trip.persons
            )
        return asked[option]

    return tuple(
        fact.id
        for fact in file.facts_read
        if isinstance(fact, Offer | Booking)
        and fact.id in named
        and not any(has_someone(option) for option in fact.options)
    )


def _pinned(option: str, person: str) -> Variant:
    """A VARIANT with one PIN: this PERSON in this OPTION."""
    pin = Lock(f"in-no-plan:{option}:{person}", option, (person,))
    return Variant(pin.id, f"{person} in {option}", (pin,))


@dataclass
class _Processes:
    """The processes that the check in this process works in: how many, and the others, once
    they have started. None: they have not."""

    jobs: int = 1
    others: Executor | None = None


_HERE = _Processes()


@contextmanager
def _processes(jobs: int) -> Generator[None]:
    """Lets the check work in this many processes, until it is done.

    The processes start when they are first needed, and stop when the check is done. A check
    inside a check, such as that of a VARIANT, works in the same processes. A process that
    does work for a check works in itself alone.
    """
    if jobs < 2 or _HERE.jobs > 1:
        yield
        return
    _HERE.jobs = jobs
    try:
        yield
    finally:
        others, _HERE.others, _HERE.jobs = _HERE.others, None, 1
        if others is not None:
            others.shutdown(cancel_futures=True)


def _each[T, R](work: Callable[..., R], items: Sequence[T], *context: object) -> list[R]:
    """``work(*context, item)`` for each item, in the order of the items.

    Where the check works in several processes, the items are shared out among them in runs
    of items that follow one another, a few runs for each process, and what each run gives
    comes back in order. Each run asks its own questions: what a search learns in one run
    only saves work there, and no answer turns on it. So whatever the number of processes,
    the answers are the same. ``work`` and the context go to the other processes, so they
    have to be things that can be sent.
    """
    if _HERE.jobs < 2 or len(items) < 2:
        return [work(*context, item) for item in items]
    if _HERE.others is None:
        _HERE.others = ProcessPoolExecutor(_HERE.jobs)
    count = min(len(items), _HERE.jobs * _RUNS_EACH)
    runs = [items[len(items) * at // count : len(items) * (at + 1) // count] for at in range(count)]
    done = _HERE.others.map(_run, [(work, context, run) for run in runs])
    return [cast("R", found) for answers in done for found in answers]


_RUNS_EACH = 4
"""How many runs of items each process takes, at most, so that none waits long for another."""


def in_processes[T, R](work: Callable[[T], R], items: Sequence[T], jobs: int) -> list[R]:
    """``work(item)`` for each item, in the order of the items, in this many processes at once.

    The items are shared out as ``_each`` shares them, and the processes stop when all are
    done. A process works on each item that comes to it alone: a check that ``work`` makes
    there works in that process. ``work`` and the items go to the other processes, so they
    have to be things that can be sent.
    """
    with _processes(jobs):
        return _each(work, items)


def _run(task: tuple[Callable[..., object], tuple[object, ...], Sequence[object]]) -> list[object]:
    """What ``work`` gives for each item of a run, in another process: ``_each`` sends it."""
    work, context, run = task
    return [work(*context, item) for item in run]


def _on_the_trip(
    file: File,
    shown: Shown,
    works: Works,
    can_work: CanWork,
    ahead: bool,
    longest_run: int,
    again: Works | None,
) -> Iterator[Answer | Report]:
    """The answer about the TRIP as soon as it is proved, and then its Report.

    The answer comes ahead by itself, as an Answer. No evidence comes with it: a Report with
    an empty ITINERARY says that nobody has to do anything, and that is not known yet. Each
    answer is proved at one point, and nothing is given from less.

    - FEASIBLE, once some ITINERARY works in the worst case. That takes one question more:
      ``works`` stops at the first ITINERARY that does, where ``shown`` looks for the one
      the rule puts first. The ITINERARY it found is not given. It can differ from one
      machine to the next, and it need not be the one the rule puts first.
    - INFEASIBLE, once nothing works in any best case of the whole FILE.
    - UNDETERMINED, once nothing works in the worst case and something does in a best case.

    The searches are exact, so the answer ahead is the answer of the Report, and the same on
    every machine. Without ``ahead`` only the Report is given, and the extra question is not
    asked: this is how ``check`` runs.
    """
    worst = worst_case(file)
    sure = works(file, worst) if ahead else None
    if sure:
        yield Answer.FEASIBLE
    plain = None if sure is False else shown(file, worst)
    if plain is not None:
        longest = longest_case(file)
        # A ROBUST plan comes first, and then a plan that takes no place of an OFFER. The
        # OFFERs stay in the FILE for that: the plan only may not spend their places.
        better = [(longest, True)]
        if any(isinstance(fact, Offer) for fact in file.facts):
            better = [(with_no_offer(longest), True), *better, (with_no_offer(worst), False)]
        chosen, robust = plain, False
        for world, holds in better:
            # With no CONTINGENT duration the longest case is the worst case, and the plan
            # found there is the plan for it: the same world has the same plan.
            found = plain if world == worst else shown(file, world)
            if found is not None:
                chosen, robust = found, holds
                break
        rights = _covers(file, worst, chosen)
        supplies, brought = _supplied(file, chosen)
        objects, held = _carried(file, worst, chosen, rights)
        relies_on = _plan_records(file, worst, chosen, rights, brought, held)
        at_worst: tuple[Broken, ...] = ()
        if not robust:
            # The steps keep the order the ITINERARY lists them in: that is the plan shown.
            at_worst = tuple(broken_as_listed(file, longest, in_world(longest, chosen)))
        caps = _cap_rows(file, rights, ())
        yield Report(
            Answer.FEASIBLE,
            chosen,
            tuple(relies_on),
            robust,
            at_worst,
            rights,
            caps=caps,
            supplies=supplies,
            objects=objects,
            person_caps=_person_cap_rows(file, worst, rights),
        )
        return
    if sure:
        raise AssertionError("an ITINERARY works in the worst case, and the rule shows none")
    whole = Remaining(file)
    if not can_work(whole):
        if ahead:
            yield Answer.INFEASIBLE
        conflict, given_budgets = _conflict(whole, can_work, longest_run)
        yield Report(Answer.INFEASIBLE, conflict=conflict, given_budgets=given_budgets)
        return
    if ahead:
        yield Answer.UNDETERMINED
    if file.now() is None and file.dated_offers():
        cases = _by_stretch(file, works, shown, can_work, again)
        missing = tuple(some for some, _, _ in cases)
        before = tuple(until for _, _, until in cases)
        plans = tuple(plan for _, plan, _ in cases if plan is not None)
        yield Report(Answer.UNDETERMINED, missing=missing, plans=plans, before=before)
        return
    missing = _missing(file, works, shown, again)
    plans = tuple(_each(_plan_of, missing, file, shown)) if file.caps else ()
    yield Report(Answer.UNDETERMINED, missing=missing, plans=plans)


def as_seen(file: File, before: int | None) -> File:
    """A FILE that states no time now, as it is in the stretch of time that ends at a moment.

    The times at which its OFFERs expire cut time into stretches, and in each stretch the
    OFFERs that are open are known. This is the FILE with a time now in the stretch just
    before ``before``. None: in the last stretch, after every OFFER that states when it
    expires has expired.
    """
    if before is not None:
        return file.as_of(before - 1)
    return file.as_of(max(offer.expires or 0 for offer in file.dated_offers()))


def _by_stretch(
    file: File, works: Works, shown: Shown, can_work: CanWork, again: Works | None = None
) -> list[tuple[tuple[Missing, ...], Plan | None, int | None]]:
    """The cases of a TRIP whose FILE states no time now, each with the time it holds until.

    Nobody knows which OFFERs have expired. So the cases are worked out once for each
    stretch of time between two expiries, on the FILE as it is in that stretch, from the
    last stretch to the first. Every purchase that is possible later is possible earlier,
    so a case of one stretch holds in every stretch before it. Each case comes with the
    time at which its stretch ends. None: it holds at any time. In a FILE with a cap it
    comes with its plan, as the FILE is in that stretch.

    A case says more than which FACTs it asks for: how long a length of time can be, what
    an OPTION can require, who buys which place, what another transfer has to do, what
    each cap has left. An earlier stretch can differ in any of those, with the same FACTs.
    So a case is left out only where a later stretch has the very same case, in all of
    that: then the later one holds for longer. Nothing is worked out about one case
    covering another, so a report can list a case that asks more than another one does.

    A BET is different: it says that a PERSON cannot wait, and an OFFER that is open
    earlier can let them. So a BET holds in the stretch it is worked out in, and no
    earlier. A case with a BET is left out only where the stretch just after has the very
    same case, and then its BETs hold from the start of this stretch. Each BET comes with
    the time it holds from.

    Where the TRIP works in a stretch with nothing else found out, that is a case with no
    unknown FACT, and no earlier stretch adds one: each would end sooner.
    """
    ends = sorted({offer.expires for offer in file.dated_offers() if offer.expires is not None})
    cases: list[tuple[tuple[Missing, ...], Plan | None, int | None]] = []
    listed: dict[tuple[tuple[Missing, ...], Plan | None], int] = {}  # where each case is listed
    reach: list[int | None] = []  # for each case listed, the time its BETs hold from
    for until in (None, *reversed(ends)):
        if until is not None and until <= FIRST_TIME:
            # No time now is before the first time a FILE can state: this stretch is empty.
            continue
        # The stretch starts at the expiry before it. None: no time now is before its start.
        start = max((end for end in ends if until is None or end < until), default=None)
        if start is not None and start <= FIRST_TIME:
            start = None
        seen = as_seen(file, until)
        if works(seen, worst_case(seen)):
            if until is None:
                # The worst case of the FILE has every such OFFER closed, as this stretch has.
                raise AssertionError("the TRIP works after every expiry, and not at worst")
            cases.append(((), _plan(seen, (), shown) if file.caps else None, until))
            reach.append(start)
            break
        if not can_work(Remaining(seen)):
            continue
        found = _missing(seen, works, shown, again)
        plans = _each(_plan_of, found, seen, shown) if file.caps else [None] * len(found)
        for some, plan in zip(found, plans, strict=True):
            place = listed.get((some, plan))
            turns_on_the_time = any(needed.bets for needed in some)
            if place is not None and (not turns_on_the_time or reach[place] == until):
                reach[place] = start
                continue
            listed[some, plan] = len(cases)
            cases.append((some, plan, until))
            reach.append(start)
    return [
        (tuple(_since(needed, start) for needed in some), plan, until)
        for (some, plan, until), start in zip(cases, reach, strict=True)
    ]


def _since(needed: Missing, start: int | None) -> Missing:
    """An unknown FACT of a case, with the time that its BETs hold from."""
    if not needed.bets:
        return needed
    return replace(needed, bets=tuple(replace(bet, since=start) for bet in needed.bets))


def _plan_records(
    file: File,
    world: World,
    plan: Itinerary,
    rights: Sequence[Cover],
    brought: set[str],
    held: set[str],
) -> list[str]:
    """The FACTs, WANTs and DECISIONs behind this plan, including the rights it uses."""
    used = {cover.by for cover in rights} | brought | held
    spent = _settling_what_is_spent(file, world, rights)
    relies_on = [
        fact.id
        for fact in file.facts_read
        if fact.id in spent or _relied_on(file, plan, fact, used)
    ]
    # A WANT in words only asks nothing that a check reads.
    relies_on += [
        want.id for want in file.wants if (want.musts or want.must_nots) and want.words is None
    ]
    # Every LOCK and every cap, and the times of the TRIP where the plan has anything.
    relies_on += [
        each.id
        for each in file.decisions
        if isinstance(each, Lock | Cap | PersonCap | Split) or plan
    ]
    return relies_on


def _relied_on(file: File, itinerary: Itinerary, fact: Fact, used: Set[str]) -> bool:
    """Whether a plan relies on this FACT.

    It relies on every FACT about an OPTION or a WAY it has in it, also where nobody is in
    the OPTION: a FACT about the PERSONs who take part can be why nobody does. It relies on
    no COMPLETE set of travel: it takes no unlisted WAY. It relies on where a PERSON starts
    from where the PERSON is in it, or has to end the TRIP at a PLACE: their path begins
    there, or they stay there. It relies on the BOOKINGs and the OFFERs that give its
    PERSONs their rights:
    ``used`` holds those. In a FILE with a cap it relies on every BOOKING: each says what it
    charged, and that is how each cap is known to hold. It relies on no FACT that the rights
    to an OPTION are COMPLETE. ``used`` also holds the FACTs about CAPABILITIES and about
    OBJECTs that it relies on. A purchase has to be possible by first use.
    Where a place must still be bought, the plan relies on the stated time now.
    """
    if isinstance(fact, Now):
        return any(offer.id in used for offer in file.purchase_times)
    if isinstance(fact, KnownFrom):
        # It asks nothing of a plan: it says when something else can be known.
        return False
    if isinstance(fact, Rate):
        # No answer turns on a rate: only a WANT to spend less counts by it.
        return False
    if isinstance(fact, Has | Requires | CompleteRequires):
        return fact.id in used
    if isinstance(fact, ObjectStarts | RequiresObject | RefusesObject | WithObject):
        return fact.id in used
    if isinstance(fact, CompleteRequiresObject | CompleteTransfers):
        return fact.id in used
    if isinstance(fact, NeedsRightFor | CompleteNeedsRightFor):
        return fact.id in used
    if isinstance(fact, CompleteFor):
        return _settles(file, itinerary, fact)
    if isinstance(fact, Booking) and (file.caps or file.person_caps or fact.id in used):
        return True
    if isinstance(fact, Booking | Offer):
        return fact.id in used
    if isinstance(fact, CompleteRights | CompleteRightsFor):
        return False
    if isinstance(fact, StartsFrom):
        in_it = any(fact.person in step.persons for step in itinerary)
        return in_it or bool(has_to_end_at(file, fact.person))
    if isinstance(fact, Complete):
        return False
    return fact.option in {step.option or step.way for step in itinerary}


def _covers(file: File, world: World, itinerary: Itinerary) -> tuple[Cover, ...]:
    """What gives each PERSON in a plan their right to each of its OPTIONs, in this world.

    It leaves out an OPTION that needs no right in this world. A PERSON whom a BOOKING covers
    has the first such BOOKING in the FILE. A PERSON with another right in this world is left
    out: no record gives it. The other PERSONs who take part take places of the OPTIONs'
    OFFERs, each paid from a BUDGET, as ``way_to_pay`` gives them for the whole TRIP. The plan
    works in this world, so there is a way to pay.

    After the PERSONs of an OPTION come the OBJECTs that take a place of an OFFER there, as
    ``taking_a_place`` gives them, each with its OFFER and the BUDGET that pays. Where an
    OBJECT takes places in one set of OPTIONs or in another, as ``taken_together`` says,
    each of its places comes with those sets.

    An OFFER whose expiry moves with the plan is open or not as the plan times it.
    """
    world = timed_world(file, world, itinerary)
    order = {person.id: number for number, person in enumerate(file.persons)}
    taking_part = {step.option: step.persons for step in itinerary if step.option is not None}
    taking, together = places_taken(file, world, itinerary)
    paying = shared_way_to_pay(file, world, taking_part, taking, together)
    if paying is None:
        raise AssertionError("a plan that works has no way to pay")
    turn = {step.option: number for number, step in enumerate(itinerary)}

    def sets_of(thing: str) -> tuple[tuple[str, ...], ...]:
        """The sets of OPTIONs where this OBJECT takes places together, where it has several."""
        sets = together.get(thing, ())
        if len(sets) < 2:
            return ()
        in_order = [sorted(turn[option] for option in some) for some in sets]
        return tuple(
            tuple(itinerary[number].option or "" for number in some) for some in sorted(in_order)
        )

    covers: list[Cover] = []
    # Where each place of an OFFER for several OPTIONs is bought: the indexes of its Covers
    # there. A place that holds one PERSON goes by its PERSON, and one that holds several by
    # its number.
    bought_at: dict[tuple[str, str | int], list[int]] = {}
    for step in itinerary:
        if step.option is None:
            continue
        offers = {offer.id: offer for offer in file.offers(step.option)}
        needed = step.option in world.needs_right
        for person in sorted(step.persons, key=order.__getitem__) if needed else ():
            booked = file.booking(step.option, person)
            if booked is not None and (step.option, person) not in paying:
                covers.append(Cover(step.option, person, booked.id, False))
            elif (step.option, person) in paying:
                offer, paid, place = paying[step.option, person]
                price = offers[offer].price
                budget = paid if not isinstance(paid, tuple) else None
                shared = _shared_by(paid, price) if isinstance(paid, tuple) else ()
                several = len(offers[offer].options) > 1
                key = (offer, person if place is None else place)
                first = bought_at.get(key, []) if several else []
                if first and covers[first[0]].option != step.option:
                    # Bought for an earlier step: it gives the right here too.
                    for index in first:
                        later = covers[index].later
                        if step.option not in later:
                            covers[index] = replace(covers[index], later=(*later, step.option))
                    covers.append(
                        Cover(
                            step.option,
                            person,
                            offer,
                            True,
                            price,
                            budget,
                            place=place,
                            shared_by=shared,
                            again=covers[first[0]].option,
                        )
                    )
                    continue
                if several:
                    bought_at.setdefault(key, []).append(len(covers))
                covers.append(
                    Cover(
                        step.option,
                        person,
                        offer,
                        True,
                        price,
                        budget,
                        place=place,
                        shared_by=shared,
                    )
                )
        for_objects = {offer.id: offer for offer in file.offers_for_objects(step.option)}
        for thing, sure in taking.get(step.option, {}).items():
            offer, budget, _ = paying[step.option, thing]
            if isinstance(budget, tuple):
                raise AssertionError("BUDGETs share the price of a place for an OBJECT")
            price = for_objects[offer].price
            covers.append(
                Cover(
                    step.option, None, offer, True, price, budget, thing, not sure, sets_of(thing)
                )
            )
    return tuple(covers)


def _shared_by(shares: Shares, price: Money | None) -> tuple[tuple[str, Money], ...]:
    """What each BUDGET pays of a price that they share, as amounts in its currency.

    Each amount has at least as many decimal places as the price, and more where it needs
    them, so nothing is rounded.
    """
    if price is None:
        raise AssertionError("BUDGETs share a price that the FILE does not state")
    places = -int(price.amount.as_tuple().exponent)
    out: list[tuple[str, Money]] = []
    for budget, units in shares:
        whole, rest = divmod(units, 10**4)
        digits = f"{rest:04d}".rstrip("0")
        digits = digits.ljust(places, "0")
        text = f"{whole}.{digits}" if digits else str(whole)
        out.append((budget, Money(Decimal(text), price.currency)))
    return tuple(out)


def _supplied(file: File, itinerary: Itinerary) -> tuple[tuple[Supply, ...], set[str]]:
    """Who meets each requirement in a plan, and the FACTs about CAPABILITIES it relies on.

    For each OPTION in the plan and each CAPABILITY, the plan relies on the FACT about what
    the OPTION requires, where the FILE states one. Where the FILE states none and the
    CAPABILITY's set is COMPLETE, it relies on that FACT: only it says that the OPTION
    requires nothing. Where the OPTION requires the CAPABILITY of one PERSON, the plan relies
    on the FACT that the first PERSON in it who has the CAPABILITY has it, in the FILE's
    order. Where it requires it of each PERSON, or the FILE does not say what it requires,
    the plan relies on that FACT for everybody in the OPTION.

    The plan works in the worst case, so those FACTs are there.
    """
    order = {person.id: number for number, person in enumerate(file.persons)}
    taking_part = {step.option: step.persons for step in itinerary if step.option is not None}
    supplies: list[Supply] = []
    relied: set[str] = set()
    for option, persons in taking_part.items():
        for capability in file.capabilities:
            stated = file.requirement(option, capability.id)
            of = file.requires(option, capability.id)
            if stated is not None:
                relied.add(stated.id)
            if of == "none":
                whole = file.requires_complete(capability.id)
                if stated is None and whole is not None:
                    relied.add(whole.id)
                continue
            able = [person for person in persons if file.has(person, capability.id)]
            able.sort(key=order.__getitem__)
            chosen = able[:1] if of == "one" else able
            for person in chosen:
                known = file.ability(person, capability.id)
                if known is not None:
                    relied.add(known.id)
            supplies.append(Supply(option, capability.id, of, tuple(chosen)))
    return tuple(supplies), relied


def _carried(
    file: File, world: World, itinerary: Itinerary, rights: Sequence[Cover] = ()
) -> tuple[tuple[Carried, ...], set[str]]:
    """Where each OBJECT of a plan is, and the FACTs about OBJECTs that the plan relies on.

    For each OPTION in the plan and each OBJECT, the plan relies on the FACT about whether the
    OPTION requires the OBJECT, where the FILE states one, and on the FACT about whether it
    refuses the OBJECT. Where the FILE states none of a kind and the set of the OBJECT's
    requirements is COMPLETE, it relies on that FACT: only it says that the OPTION does not
    require the OBJECT, or does not refuse it.

    The rest is about each OBJECT that an OPTION of the plan requires or refuses, or might.
    The report says where it is throughout the plan, and the plan relies on each record that
    says so.
    That is the FACT about where it starts. It is the FACT about what an OPTION does with it,
    for each OPTION of the plan in which it is handed over or carried, and for each one in
    which a PERSON has it or might. Where the FILE states no such FACT and the set of the OBJECT's
    transfers is COMPLETE, the plan relies on that FACT: only it says that the OPTION leaves
    the OBJECT alone. Where the FILE has neither, the report says each place where the
    OBJECT might be from then on.

    For each OPTION in the plan and each OBJECT, the plan also relies on the FACT about
    whether the OPTION needs a right for the OBJECT, where the FILE states one. Where it
    states none and a FACT says that the FILE states every OPTION that needs a right for
    the OBJECT, it relies on that FACT. Where the OPTION needs the right, or might, and a
    PERSON who takes part has the OBJECT, or it is handed over or carried there, the plan
    relies on the BOOKING that covers the OBJECT, and the report names it. Where no BOOKING
    does and the OBJECT takes a place of an OFFER there, the report names the OFFER:
    ``rights`` holds those places.

    An OBJECT that is carried is in the OPTION from its start, and lies at the PLACE where
    the OPTION ends from its end, as the plan shows that end. That is said whether or not a
    later step uses the OBJECT, and whether the travelers chose the carry or the OBJECT
    goes along with no choice. Where an OPTION only might take the OBJECT along, the
    OBJECT might be in it, and then might lie where it ends. An OPTION with no known end
    is said last: nobody knows when the OBJECT lies there.

    ``world`` is the worst case, and the plan works in it. So the FACTs are there, and the
    OBJECT is where this says wherever the steps end as the plan shows them. An OBJECT that
    is carried arrives when its OPTION ends, and that can be sooner in a possible world:
    the plan works then too, as the rules page says of a shorter duration.
    """
    people = {person.id: number for number, person in enumerate(file.persons)}
    places = {place.id: number for number, place in enumerate(file.places)}
    carriers = {option.id: number for number, option in enumerate(file.options)}

    def in_order(where: Set[Where]) -> tuple[Where, ...]:
        """PERSONs in the FILE's order, then PLACEs, then OPTIONs, each in the FILE's order."""

        def rank(each: Where) -> tuple[int, int]:
            if each.person is not None:
                return (0, people[each.person])
            if each.place is not None:
                return (1, places[each.place])
            return (2, carriers[each.option]) if each.option is not None else (3, 0)  # no name

        return tuple(sorted(where, key=rank))

    steps = [step for step in itinerary if step.option is not None]
    ends = {step.option or "": step.end for step in steps}
    ends_at = {option.id: option.destination for option in file.options}
    trails = whereabouts(file, world, itinerary)
    found_at = just_before(file, world, itinerary)

    def arrivals(left: frozenset[Where], found: frozenset[Where] | None) -> list[Stay]:
        """Where an OBJECT lies once the OPTION that it was in, or might be in, is over.

        ``left`` is where the last OPTION left it, and ``found`` where the next one finds
        it, or None after the last OPTION of the plan. A plan that works has the OBJECT in
        one OPTION at most. It is carried only where it is at hand, by choice or with
        none, and an OBJECT that might be in another OPTION is at hand for nothing.
        """
        there, said = left, list[Stay]()
        over = [each.option for each in left if each.option is not None]
        if found is not None:
            over = [name for name in over if Where(option=name) not in found]
        for name in over:
            there = arrived(there, {name}, ends_at)
            said.append(Stay(in_order(there), name, "arrived"))
        return said

    relied: set[str] = set()
    carried: list[Carried] = []
    on_offer = {(cover.option, cover.object): cover.by for cover in rights if cover.object}
    for thing in file.objects:
        every = file.object_requirements_complete(thing.id)
        for step in steps:
            required = file.object_requirement(step.option or "", thing.id)
            refused = file.object_refusal(step.option or "", thing.id)
            for stated in (required, refused):
                if stated is not None:
                    relied.add(stated.id)
                elif every is not None:
                    relied.add(every.id)
            ticket = file.object_right(step.option or "", thing.id)
            listed = file.object_rights_complete(thing.id)
            if ticket is not None:
                relied.add(ticket.id)
            elif listed is not None:
                relied.add(listed.id)
        checked = world.needs | world.refuses | world.ticketed
        if thing.id not in trails or not any((step.option, thing.id) in checked for step in steps):
            continue
        trail, seen = trails[thing.id], found_at[thing.id]
        start = file.object_starts(thing.id)
        if start is not None:
            relied.add(start.id)
        stays = [Stay(in_order(trail[0]))]
        uses: list[Use] = []

        for number, step in enumerate(steps):
            option = step.option or ""
            stays += arrivals(trail[number], seen[number])
            before, after = seen[number], trail[number + 1]
            taker = dict(step.handed).get(thing.id)
            aboard = Where(option=option)
            held = any(each.person in step.persons for each in before)
            # The FACT about what the OPTION does says whether the OBJECT goes along where
            # the OPTION requires it. So the plan relies on it there too.
            required = (option, thing.id) in world.needs
            if taker is not None or held or required or aboard in after:
                done = file.action(option, thing.id)
                whole = file.transfers_complete(thing.id)
                if done is not None:
                    relied.add(done.id)
                elif whole is not None:
                    relied.add(whole.id)
            if (option, thing.id) in world.needs:
                stated = file.requires_object(option, thing.id) is True
                uses.append(Use(option, stated, in_order(before)))
            if (option, thing.id) in world.refuses:
                # Nobody knows when an OPTION with no known end is over. So the OBJECT
                # might still be in it, and it might lie where it ends. An OPTION that
                # requires the OBJECT never finds it so: the plan would not be sure to hold.
                landed = {
                    Where(place=ends_at[each.option])
                    for each in before
                    if each.option is not None and ends[each.option] is None
                }
                stated = file.refuses_object(option, thing.id) is True
                uses.append(Use(option, stated, in_order(before | landed), "refuses"))
            covering = file.booking_for(option, thing.id)
            in_it = taker is not None or held or aboard in after
            if (option, thing.id) in world.ticketed and in_it and covering is not None:
                relied.add(covering.id)
                stated = file.needs_right_for(option, thing.id) is True
                uses.append(Use(option, stated, in_order(before), "needs a right for", covering.id))
            elif (option, thing.id) in on_offer:
                stated = file.needs_right_for(option, thing.id) is True
                offer = on_offer[option, thing.id]
                uses.append(Use(option, stated, in_order(before), "needs a right for", offer=offer))
            if after != before:
                # It is kept for sure where whoever might have it takes part.
                sure = all(each.person in step.persons for each in before)
                how = "unknown action"
                if after == frozenset({aboard}):
                    how = "carried"
                elif taker is not None:
                    how = "handed over"
                elif world.does.get((option, thing.id)) == "keeps":
                    how = "kept" if sure else "kept if held"
                elif goes_along(world, option, thing.id) == "might":
                    how = "unknown requirement"
                stays.append(Stay(in_order(after), option, how))
        stays += arrivals(trail[-1], None)
        carried.append(Carried(thing.id, tuple(stays), tuple(uses)))
    return tuple(carried), relied


def _settling_what_is_spent(file: File, worst: World, rights: Sequence[Cover]) -> set[str]:
    """The FACTs that settle what a plan spends in the scope of each WANT to spend less that
    has a most, as the OPTIMIZER asks about a plan: the ids.

    The plan relies on them as on what settles a cap. They are every BOOKING in the scope, in
    the worst case, and what keeps out of the scope a BOOKING, or a place that the plan buys,
    that counts for something in the WANT's scope, or that nobody knows the price of. That is
    the FACT about each of its OPTIONs that it does not SATISFY the WANT that the scope names,
    and the FACT that that WANT's set is COMPLETE, where one of its OPTIONs has no FACT about
    the WANT. They are also the rate from each other currency in which something in the scope
    costs more than nothing. ``rights`` gives the places that the plan buys, as ``_covers``
    gives them.
    """
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}
    bookings = [fact for fact in file.facts if isinstance(fact, Booking)]
    bought = [offers[cover.by] for cover in rights if cover.to_buy and cover.by in offers]
    rates = [fact for fact in file.facts if isinstance(fact, Rate)]
    found: set[str] = set()
    for want in file.spending_limited:
        spends = want.spends
        if spends is None:
            continue
        booked = [each for each in bookings if in_scope(worst, spends, each.options)]
        found.update(each.id for each in booked)
        amounts = [
            part.money
            for each in booked
            for part in each.paid or ()
            if part.money is not None and not part.outside
        ]
        amounts += [
            offer.price
            for offer in bought
            if offer.price is not None and in_scope(worst, spends, offer.options)
        ]
        currencies = {money.currency for money in amounts if money.amount}
        found.update(
            fact.id
            for fact in rates
            if fact.into == spends.currency and fact.currency in currencies
        )
        if spends.on is None:
            continue
        costs = [(each.options, payments(spends, each)) for each in bookings]
        costs += [(offer.options, price_of(spends, offer)) for offer in bought]
        for options, cost in costs:
            if cost == 0 or in_scope(worst, spends, options):
                continue
            for option in options:
                stated = file.satisfies(option, spends.on) or file.complete_for(spends.on)
                if stated is not None:
                    found.add(stated.id)
    return found


def _settles(file: File, itinerary: Itinerary, whole: CompleteFor) -> bool:
    """Whether this ITINERARY relies on the FACT that a WANT's set is COMPLETE.

    It does where a PERSON for whom the WANT is a must-not takes part in an OPTION with no FACT
    about the WANT. Only the COMPLETE set says that such an OPTION does not SATISFY it. It
    does too where a PERSON with a limit on the WANT takes part in such OPTIONs, and they
    would put the PERSON over the limit if they SATISFIED the WANT, by their number or by
    the time they take: on the whole TRIP, or on one day where the limit is for each day. And
    it does where a PERSON for whom a WANT about the time of day that names it is a must takes
    part in such an OPTION, outside its times or past its time, and where a WANT to be
    together that names it is not kept in such an OPTION.
    """
    held_back = next(set(want.must_nots) for want in file.wants if want.id == whole.want)
    taken = [step for step in itinerary if step.option is not None]
    stated = {step.option: file.satisfies(step.option or "", whole.want) for step in taken}
    if any(stated[step.option] is None and held_back.intersection(step.persons) for step in taken):
        return True
    for timed in file.times_of(whole.want):
        timing = timed.time_of_day
        if timing is not None and any(
            stated[step.option] is None
            and not set(timed.musts).isdisjoint(step.persons)
            and not timing.keeps(step.start, step.end)
            for step in taken
        ):
            return True
    for asking in file.together_on(whole.want):
        if any(
            stated[step.option] is None and any(not_together(asking, step.persons))
            for step in taken
        ):
            return True
    for limit in file.limits_on(whole.want):
        at_most = limit.at_most
        if at_most is None:
            continue
        for person in limit.musts:
            theirs = [step for step in taken if person in step.persons]
            # A limit for each day counts the OPTIONs that start within one day's stretch.
            each = at_most.stretch
            on = [None if each is None else day_of_stretch(each, step.start) for step in theirs]
            days = {day for day in on if day is not None}
            for day in days if each is not None else [None]:
                counted = [
                    (stated[step.option], None if step.end is None else step.end - step.start)
                    for step, its in zip(theirs, on, strict=True)
                    if day is None or its == day
                ]
                unsaid = any(fact is None for fact, _ in counted)
                if unsaid and at_most.over(
                    length for fact, length in counted if fact is None or fact.degree > 0
                ):
                    return True
    return False


def _conflict(
    whole: Remaining, can_work: CanWork, longest_run: int = 1
) -> tuple[tuple[str, ...], bool]:
    """FACTs, WANTs and DECISIONs that make the TRIP INFEASIBLE by themselves.

    ``whole`` is the whole FILE, and nothing works in any best case of it. No record can be
    removed from the set returned.

    The search asks one question again and again: with this record taken out as well, can
    anything work in some best case of what is left? A FACT that is taken out is unknown,
    and a best case gives every unknown its most helpful value. So where something can work,
    something still can once one more record is out. It need not be the same ITINERARY, nor
    the same best case.

    The records are tried one at a time, in the FILE's order. A record goes where the TRIP
    stays INFEASIBLE without it, and it stays out for the questions that follow.

    With a ``longest_run`` above one, most records are taken out in runs instead, once
    ``_BEFORE_RUNS`` have gone in a row. Where the TRIP stays INFEASIBLE without a whole run,
    it stays so without each record of the run in turn, so each goes, as it would one at a
    time, and the next run is twice as long, up to ``longest_run``. Where something works
    without a run, the record that stays is found by halving: the first one that the TRIP
    stays INFEASIBLE without, with all those before it, and not without it as well. The
    records before it go. So the set is the one that one record at a time gives, after fewer
    questions where few records stay. The reference checker asks one record at a time: a
    run leaves many things unknown at once, and it tries each case of them.

    The BUDGETs stay as the FILE lists them throughout. The last test takes them all out at
    once: then nobody knows who pays for anybody, and the best case has a BUDGET for each
    PERSON. The second value returned says whether the records rule out every ITINERARY only
    with the BUDGETs there. Only a place with a price above nothing needs a BUDGET, so the
    test is made only where a record left is an OFFER with one. A conflict that holds a cap
    needs no test: the cap is about its BUDGET.
    """
    file, kept = whole.file, whole
    records = _records(file)
    start, length, gone = 0, 1, 0
    while start < len(records):
        run = records[start : start + length]
        smaller = _without(kept, run)
        if not can_work(smaller):
            kept, start, gone = smaller, start + len(run), gone + len(run)
            if gone >= _BEFORE_RUNS:
                length = min(length * 2, longest_run)
            continue
        # Something works without the run: a record of it stays. INFEASIBLE without the
        # first ``under`` records of the run, and something works without the first ``over``.
        under, over = 0, len(run)
        while over - under > 1:
            middle = (under + over) // 2
            smaller = _without(kept, run[under:middle])
            if not can_work(smaller):
                under, kept = middle, smaller
            else:
                over = middle
        start, length, gone = start + under + 1, 1, 0
    priced = any(
        isinstance(fact, Offer) and fact.price is not None and fact.price.amount
        for fact in kept.file.facts
    )
    if kept.file.caps:
        # A cap names its BUDGET, so the conflict is about the BUDGETs as they are.
        return tuple(_records(kept.file)), True
    with_no_budget = replace(kept, file=replace(kept.file, budgets=()))
    given_budgets = bool(priced and file.budgets) and can_work(with_no_budget)
    return tuple(_records(kept.file)), given_budgets


def _without(left: Remaining, records: Sequence[str]) -> Remaining:
    """What is left with these records taken out as well."""
    for record in records:
        left = left.without(record)
    return left


def _records(file: File) -> list[str]:
    """The FACTs, then the WANTs that ask something of a PERSON that a check reads, then the
    DECISIONs, each id once. A FACT that the rules settle is no record."""
    wants = [
        want.id for want in file.wants if (want.musts or want.must_nots) and want.words is None
    ]
    facts = [fact.id for fact in file.facts_read if fact.id not in file.settled]
    return list(dict.fromkeys([*facts, *wants, *(each.id for each in file.decisions)]))


def _missing(
    file: File, works: Works, shown: Shown, again: Works | None = None
) -> tuple[tuple[Missing, ...], ...]:
    """The sets of unknown FACTs that would be enough if they turned out well.

    Each set makes the TRIP FEASIBLE with every other unknown FACT at its worst. A set of one
    length of time comes with its limit. A FACT about money comes with who buys which place
    in the ITINERARY that would be shown if its set turned out well.

    Which sets a report names is a choice, and the rules page states it. A report says first
    what to find out about what the FILE lists: the OPTIONs that a FACT says SATISFY each
    WANT, and the WAYs it lists. So where some set is enough that supposes nothing else, the
    sets returned are those, with the fewest FACTs. Only where none is enough do the sets go
    beyond what the FILE lists: that an OPTION SATISFIES a WANT that no FACT links it to,
    that there are other WAYs, or that something new is found. Then "Another OPTION is found
    for this WANT and this PERSON" asks for something new, and stands in for a listed OPTION
    and every FACT about it. So the sets returned ask for the fewest of those, and among them
    they have the fewest FACTs. The count is of WANTs and PERSONs, whichever OPTIONs are
    found.

    Every set holds the FACTs that a LOCK cannot be honored without, and enough rights for
    the PERSONs it names. So only sets that do are tried. A FILE that says little about its
    LOCKed OPTIONs needs many FACTs at once, and those are most of them.

    "Another transfer of this OBJECT" asks for something new as well, and it is counted with
    the other OPTIONs. It differs in one way: a set that holds it is not settled. The TRIP
    works with the OBJECT at hand wherever the plan needs it, and nobody has worked out
    whether another transfer can bring it there. So such a set is listed only where no
    settled set asks for as few new things, however many FACTs that one holds. It names the
    OPTIONs for which the OBJECT has to be at hand, and those that it has to stay out of.
    And "this OPTION hands the OBJECT over"
    is listed only where "this OPTION does not keep the OBJECT" is not enough in its place:
    the second is true of more FILEs. "This OPTION carries the OBJECT" is the same.

    The sets are not tried one by one in order of size: ``_EnoughSets`` learns from each
    set that is not enough which FACTs every set that is enough holds one of, and tries the
    smallest set that has one of each.
    """
    every = unknowns(file)
    new = ("another option", "another transfer")
    facts = [unknown for unknown in every if unknown.what not in new]
    to_find = [unknown for unknown in every if unknown.what in new]
    place = {unknown: number for number, unknown in enumerate(facts)}
    by_a_lock, at_least_by_a_lock = _asked_by_a_lock(file)

    def enough_of(
        those: Sequence[tuple[Unknown, ...]], within: Sequence[Unknown]
    ) -> list[tuple[Unknown, ...]]:
        """The smallest sets, drawn from ``within``, that are enough with one of these
        choices of new things, each with where a report lists it: in the order of its FACTs,
        and then in the order of the new things."""
        # What every set has to hold, for each choice of new things: what the LOCKs ask,
        # and what the OBJECTs ask of the sets that come with those new things.
        asked: list[tuple[frozenset[Unknown], list[tuple[frozenset[Unknown], int]]]] = []
        for some in those:
            groups = _asked_of_objects(file, works, some)
            alone_in_one = (unknown for group in groups if len(group) == 1 for unknown in group)
            several = [(group, 1) for group in groups if len(group) > 1]
            asked.append((by_a_lock.union(alone_in_one), [*at_least_by_a_lock, *several]))
        searches = [
            _EnoughSets(file, works, some, held, groups, within)
            for some, (held, groups) in zip(those, asked, strict=True)
        ]
        sizes = [search.fewest() for search in searches]
        size = min((each for each in sizes if each is not None), default=None)
        if size is None:
            return []
        found: list[tuple[list[int], int, tuple[Unknown, ...]]] = []
        for number, (some, search) in enumerate(zip(those, searches, strict=True)):
            if sizes[number] != size:
                continue
            for stated in search.every_set(size):
                listed = sorted(place[fact] for fact in stated)
                named = (*sorted(stated, key=place.__getitem__), *some)
                found.append((listed, number, named))
        return [named for _, _, named in sorted(found, key=lambda each: each[:2])]

    def listing(enough: Sequence[tuple[Unknown, ...]]) -> tuple[tuple[Missing, ...], ...]:
        alone = len(enough[0]) == 1
        found = _worth_listing(enough)
        return tuple(_each(_each_missing, found, file, works, shown, again, alone))

    # First the sets that suppose only what the FILE lists. Where the FILE lists nothing
    # else to suppose, the search below finds the same sets.
    listed = [unknown for unknown in facts if unknown.what not in BEYOND_THE_FILE]
    if len(listed) < len(facts) and (enough := enough_of([()], listed)):
        return listing(enough)
    for count in range(len(to_find) + 1):
        # Asking for these can be enough only if it is in the upper bound, where every FACT
        # helps whoever needs it. The bound only saves work: nothing is reported from it.
        hopeful = [
            some for some in combinations(to_find, count) if works(file, no_better_than(file, some))
        ]
        # The sets that are settled come first, whatever their size: those with no other
        # transfer. A set that is not settled is listed only where none of them is enough.
        settled = [some for some in hopeful if all(u.what != "another transfer" for u in some)]
        for those in (settled, [some for some in hopeful if some not in settled]):
            if enough := enough_of(those, facts):
                return listing(enough)
    raise AssertionError("the best case works, so some unknown FACTs make it work")


# What an unknown FACT can suppose beyond what the FILE lists: that an OPTION SATISFIES a WANT
# that no FACT links it to, that there are other WAYs, or that something new is found. A
# report asks about these only where nothing that the FILE lists can be enough.
BEYOND_THE_FILE = ("satisfies", "other ways", "another option", "another transfer")


def beyond_the_file(file: File, report: Report) -> tuple[str, ...]:
    """What the FILE leaves open beyond what it lists, where each set of an UNDETERMINED
    report asks only about what it lists: each kind of unknown FACT of ``BEYOND_THE_FILE``
    that the FILE leaves open, in that order. Such a thing may make the TRIP work too. None
    where some set asks beyond what the FILE lists, or where the FILE leaves nothing of it
    open."""
    asked = {needed.unknown.what for enough in report.missing for needed in enough}
    if not report.missing or asked.intersection(BEYOND_THE_FILE):
        return ()
    left_open = {unknown.what for unknown in unknowns(file)}
    return tuple(what for what in BEYOND_THE_FILE if what in left_open)


def _each_missing(
    file: File,
    works: Works,
    shown: Shown,
    again: Works | None,
    alone: bool,
    some: tuple[Unknown, ...],
) -> tuple[Missing, ...]:
    """Each unknown FACT of a set that is enough, with what a report says of it.

    ``alone`` says that the set holds this FACT and nothing else.
    """
    return tuple(
        Missing(
            u,
            limit := _limit(file, u, works, again) if alone else None,
            bought,
            _most_required(file, u, works) if alone else None,
            _to_bring(file, some, u, shown),
            *_at_limit(file, u, limit, works, shown, again),
        )
        for u, bought in zip(some, _bought(file, some, shown), strict=True)
    )


class _EnoughSets:
    """The smallest sets of unknown FACTs that are enough with some new things.

    ``held`` is what every such set holds, and each of ``groups`` gives FACTs of which it
    holds at least so many. No two of ``groups`` share a FACT. The others come from
    ``facts``. A set says one thing at most about each unknown: see ``one_way_each``.

    Each set that is tried and is not enough teaches something. Whatever works for a set
    works for every set that holds it: each FACT that turns out well makes the world no
    worse. Whatever works for a set works for a set that says more than it about what an
    OPTION does with an OBJECT, too: see ``_SAYS_MORE_THAN``. So every set that is enough
    holds a FACT that is neither in the set that was not enough nor says less than one of
    its FACTs. Those FACTs are a group that every set that is enough holds one FACT of. The
    next set tried is a smallest one with a FACT from each such group and enough from each
    of ``groups``. Where that set is enough, no smaller one can be. This is the method of
    implicit hitting sets. A group with no FACT in it shows that no set is enough.

    While there are few sets of a size, each is tried, and a set comes after each set that
    says more than it in one place. A FILE that says little has hundreds of unknown FACTs,
    and its sets of ten of them are too many to try. There, a set that is not enough is
    first grown, one FACT after another, while nothing works in the upper bound where all of
    them turn out well, and as far as it will go: ``as_well_as``. No set within it is
    enough. The FACTs it could not take are a smaller group, which rules out many more sets.
    A set grown takes first the FACTs of the sets left to try. It takes as many of them as
    it can, so few are in the group it leaves, and that rules out as many of those sets as
    it can. On a test drive's slowest check, with lists of travel left open, sets were
    grown 6 times instead of 12, with 474 questions instead of 1,274, and the check took
    38 s instead of 78 s. The FACTs that sets grown before could not take are most often
    the ones that the next set cannot take either, those of the last groups most of all. So
    the FACTs are then taken in an order: first those that no set grown before left out,
    then the others, those left out longest ago first. Among those left out at the same
    time, or never, FACTs that are alike come side by side: those about one OBJECT, of those
    the ones about one WANT, and of those the ones that say the same thing of different
    OPTIONs. A group is often a few such FACTs, such as that one of many OPTIONs SATISFIES a
    WANT, or that one OPTION deals with an OBJECT in one of the ways that help. Those that
    the set cannot take then lie close together, and the FACTs between them are taken in
    few questions.
    Trying each set asks one question for each, and growing one asks as many as it takes:
    ``_few`` weighs the two, and before any set is grown, ``_worth_growing`` too. Of the sets
    that might be tried, one that says most comes first, so that each that says less than it is
    ruled out with it. And a set is enough, with no question asked, where the same set with a
    FACT that says less in one place was. A FILE that leaves open what OPTIONs do with many
    OBJECTs has many such sets: on one test drive draft, four of every five sets that were
    enough.
    """

    def __init__(
        self,
        file: File,
        works: Works,
        some: Sequence[Unknown],
        held: Collection[Unknown],
        groups: Sequence[tuple[frozenset[Unknown], int]],
        facts: Sequence[Unknown],
    ) -> None:
        self.file, self.works, self.some, self.held = file, works, tuple(some), tuple(held)
        # The FACTs a set can take beside those it holds: none that says something other
        # than a FACT it holds about the same unknown.
        taken = {said_about(each) for each in held} - {None}
        self.facts = [
            fact
            for fact in facts
            if fact not in self.held and (said_about(fact) is None or said_about(fact) not in taken)
        ]
        index = {fact: number for number, fact in enumerate(self.facts)}
        self.groups = [
            (tuple(sorted(index[fact] for fact in group if fact in index)), number)
            for group, number in groups
        ]
        # For each FACT, the others that say something else about the same unknown, and
        # those of them that say less.
        alike: dict[object, list[int]] = {}
        for number, fact in enumerate(self.facts):
            if (about := said_about(fact)) is not None:
                alike.setdefault(about, []).append(number)
        self.rivals = {
            number: frozenset(each for each in same if each != number)
            for same in alike.values()
            for number in same
        }
        self.weaker = {
            number: frozenset(
                other
                for other in self.rivals.get(number, ())
                if self.facts[other].what in _SAYS_MORE_THAN.get(fact.what, ())
            )
            for number, fact in enumerate(self.facts)
        }
        # The same, as bits of whole numbers: bit n stands for FACT n. The search for sets
        # with a FACT of each group works on these.
        self.group_bits = [(_bits(group), number) for group, number in self.groups]
        self.rival_bits = {number: _bits(rivals) for number, rivals in self.rivals.items()}
        # How often a set was grown, and how many questions about the upper bound that took.
        self.grown = self.asked = 0
        # For each FACT that a set grown could not take, how many sets were grown by the
        # last time. And what each FACT is about and says, whichever OPTION or WAY it is.
        self.left_out: dict[int, int] = {}
        self.says = [_says(fact) for fact in self.facts]
        # Each group of FACTs that every set that is enough holds one of, also as bits.
        self.cores: list[frozenset[int]] = []
        self.core_bits: list[int] = []
        self.tried: dict[frozenset[int], bool] = {}
        self.least: int | None = None
        self.none = False

    def _enough(self, chosen: frozenset[int]) -> bool:
        """Whether a set is enough. Where the same set with a FACT that says less in the
        place of one of its FACTs was, it is, and nothing is asked."""
        if chosen not in self.tried:
            self.tried[chosen] = any(
                self.tried.get(chosen - {number} | {less}, False)
                for number in chosen
                for less in self.weaker[number]
            ) or self._asked_whether_enough(chosen)
        return self.tried[chosen]

    def _asked_whether_enough(self, chosen: frozenset[int]) -> bool:
        stated = (*self.held, *(self.facts[number] for number in sorted(chosen)), *self.some)
        return self.works(self.file, with_these_at_best(self.file, stated))

    def _bound_works(self, chosen: Iterable[int]) -> bool:
        stated = (*self.held, *(self.facts[number] for number in sorted(chosen)), *self.some)
        return self.works(self.file, as_well_as(self.file, stated))

    def _learn(
        self, chosen: frozenset[int], grow: bool, first: Collection[int] = frozenset()
    ) -> None:
        """Keep the FACTs that a set that is not enough leaves for a set that is enough.

        Where ``grow`` is true, the set is grown first, and it tries the FACTs of ``first``
        before the others.
        """
        grown = set(chosen)
        # Halves at a time: a half that keeps nothing working is taken whole, and a half
        # that makes something work is split, down to the single FACTs that do. The FACTs
        # of ``first`` come first. Then, and among those, the FACTs that sets grown before
        # left out come last, those left out last the latest, and those that are alike side
        # by side.
        others = (number for number in range(len(self.facts)) if number not in grown)
        to_try = [
            sorted(
                others,
                key=lambda number: (
                    number not in first,
                    self.left_out.get(number, 0),
                    self.says[number],
                ),
            )
        ]
        self.grown += grow
        while grow and to_try:
            part = to_try.pop()
            self.asked += 1
            if not self._bound_works((*grown, *part)):
                grown.update(part)
            elif len(part) > 1:
                half = len(part) // 2
                to_try += [part[half:], part[:half]]
        weaker = frozenset[int]().union(*(self.weaker[number] for number in grown))
        self._add_core(frozenset(range(len(self.facts))) - grown - weaker)
        if grow:
            self.left_out.update((number, self.grown) for number in self.cores[-1])

    def _add_core(self, core: frozenset[int]) -> None:
        """Keep a group of FACTs that every set that is enough holds one of."""
        self.cores.append(core)
        self.core_bits.append(_bits(core))
        self.none = not core

    def _few(self) -> int:
        """How many sets of a size are few: no more than the questions that growing a set
        takes, on average so far. Before any set is grown, it is the most that it can take."""
        return self.asked // self.grown if self.grown else 2 * len(self.facts)

    def _worth_growing(self, enough: int, not_enough: int, left: int) -> bool:
        """Whether to grow a set that is not enough, where each set of its size is tried and
        no set was grown yet. ``enough`` and ``not_enough`` count the sets of that size tried
        so far, and ``left`` those left to try.

        Growing a set takes two questions for each time the FACTs are halved, down to each
        FACT that the set cannot take, and one more for each of those. The sets tried so far
        give a guess of how many of those there are: as many of the sets left as the share
        of the sets tried that were enough, with one more of each, and one at least. Where
        growing would take fewer questions than trying each set left, the set is grown, and
        what that took counts from then on. So a FILE with hundreds of unknown FACTs, few of
        which are enough by themselves, does not try each of them alone.
        """
        if self.grown:
            return False
        tried = enough + not_enough
        cannot_take = max(1, -(-(enough + 1) * left // (tried + 1)))
        halvings = max(1, (len(self.facts) // cannot_take).bit_length())
        return cannot_take * (2 * halvings + 1) < left

    def _says_more(self, chosen: frozenset[int]) -> int:
        return sum(len(_SAYS_MORE_THAN.get(self.facts[number].what, ())) for number in chosen)

    def _enough_sets(self, size: int) -> Iterator[frozenset[int]]:
        """Each set of so many FACTs that is enough, where none with fewer FACTs is."""
        found: set[frozenset[int]] = set()
        # The sets of this size that are left to try: all of them, or more than are few.
        sets: list[frozenset[int]] = []
        every, known = False, 0
        # The search for the sets of this size, which gives those that come after ``sets``.
        # It goes on from where it stopped while no group was learned since it began, at
        # ``begun`` groups: it gives what a new search would give after ``sets``. A group
        # learned since rules out sets that it could still give, so a new search begins.
        rest: Iterator[frozenset[int]] = iter(())
        begun = -1
        # How many sets of this size were not enough.
        not_enough = 0
        while True:
            sets = [
                chosen
                for chosen in sets
                if chosen not in found and all(core & chosen for core in self.cores[known:])
            ]
            known = len(self.cores)
            if not every and len(sets) <= self._few():
                if begun != known:
                    rest, begun, sets = self._hitting(size, found), known, []
                sets += islice(rest, self._few() + 1 - len(sets))
                every = len(sets) <= self._few()
            if not sets:
                return
            # A set that says most comes first.
            chosen = max(sets, key=self._says_more)
            if self._enough(chosen):
                found.add(chosen)
                yield chosen
            else:
                not_enough += 1
                left = len(sets) - 1
                grow = not every or self._worth_growing(len(found), not_enough, left)
                self._learn(chosen, grow=grow, first=frozenset[int]().union(*sets))
                # After a set is grown, whether the sets left are few is weighed again.
                every = every and not grow
                if self.none:
                    return

    def fewest(self) -> int | None:
        """How many FACTs the smallest sets that are enough hold, or None where none is."""
        size = owed = sum(number for _, number in self.groups)
        # A smallest set with a FACT of each group, and enough of each of ``groups``, has
        # each of its FACTs for a group of its own, or for one of ``groups``. So where no
        # set as large as that is left, none larger is.
        while self.least is None and not self.none and size <= len(self.cores) + owed:
            if next(self._enough_sets(size), None) is not None:
                self.least = len(self.held) + size
            size += 1
        return self.least

    def every_set(self, size: int) -> Iterator[tuple[Unknown, ...]]:
        """Every set of so many FACTs that is enough. None is smaller."""
        for chosen in self._enough_sets(size - len(self.held)):
            yield (*self.held, *(self.facts[number] for number in sorted(chosen)))

    def _hitting(self, size: int, found: Collection[frozenset[int]]) -> Iterator[frozenset[int]]:
        """Sets of so many FACTs with one of each group and enough of each of ``groups``.

        Where no set with fewer FACTs has all that, these are every such set. None in
        ``found`` is given, and none that says two things about one unknown. Each set
        comes once: where a choice is made among the FACTs of a group, the FACTs passed over
        are left out of what follows it. The choices are kept in a list and not in calls
        within calls, so a thousand of them go no deeper. The sets of FACTs are bits of whole
        numbers here, and each choice keeps the groups that the FACTs chosen so far have none
        of, so that the choices after it look at those alone.
        """
        # Each entry: the FACTs chosen, those left out, the groups that the FACTs chosen have
        # none of, the FACTs to choose among next, which of them comes next, and those of them
        # passed over before it. The FACTs to choose among are worked out when it is met.
        stack: list[tuple[int, int, list[int], tuple[int, ...] | None, int, int]] = [
            (0, 0, list(self.core_bits), None, 0, 0)
        ]
        while stack:
            chosen, out, open_cores, pick, at, passed = stack.pop()
            if pick is None:
                pick = self._choices(chosen, out, open_cores, size)
                if pick is None:
                    continue
                if not pick:
                    if (whole := frozenset(_numbers(chosen))) not in found:
                        yield whole
                    continue
            if at < len(pick):
                bit = 1 << pick[at]
                stack.append((chosen, out, open_cores, pick, at + 1, passed | bit))
                left_out = out | passed | self.rival_bits.get(pick[at], 0)
                still_open = [core for core in open_cores if not core & bit]
                stack.append((chosen | bit, left_out, still_open, None, 0, 0))

    def _choices(
        self, chosen: int, out: int, open_cores: Sequence[int], size: int
    ) -> tuple[int, ...] | None:
        """The FACTs to choose one of next: those of the group that has the fewest left.

        ``open_cores`` are the groups that ``chosen`` has none of. () where the set is
        whole, and None where no set of that size can follow from here.
        """
        left = size - chosen.bit_count()
        kept = ~out
        cores = [core & kept for core in open_cores]
        short = [
            (group & kept & ~chosen, owed)
            for group, number in self.group_bits
            if (owed := number - (chosen & group).bit_count()) > 0
        ]
        if not cores and not short:
            return () if left == 0 else None
        if not all(cores) or any(group.bit_count() < owed for group, owed in short):
            return None
        # Each FACT chosen from here on is of a group that is open: so many can follow at
        # most. And so many at least.
        if left > len(cores) + sum(owed for _, owed in short):
            return None
        if max(_apart(cores), _apart(cores, short)) > left:
            return None
        return _numbers(min([*cores, *(group for group, _ in short)], key=int.bit_count))


def _says(fact: Unknown) -> tuple[str, str, str, str, str]:
    """What a FACT is about and what it says, whichever OPTION or WAY it is: the OBJECT, the
    WANT, the kind of FACT, the PERSON and the PLACE, in that order.

    The FACTs that say different things about one unknown are of one kind here: that an
    OPTION SATISFIES a WANT or does not, and each way that it can deal with an OBJECT.
    """
    about = said_about(fact)
    kind = fact.what if about is None else about[0]
    return (fact.about or "", fact.want or "", kind, fact.person or "", fact.place or "")


def _bits(numbers: Iterable[int]) -> int:
    """A set of numbers as the bits of a whole number: bit n is set where n is in it."""
    bits = 0
    for number in numbers:
        bits |= 1 << number
    return bits


def _numbers(bits: int) -> tuple[int, ...]:
    """The numbers whose bits are set, the smallest first."""
    numbers: list[int] = []
    while bits:
        lowest = bits & -bits
        numbers.append(lowest.bit_length() - 1)
        bits ^= lowest
    return tuple(numbers)


def _apart(cores: Sequence[int], groups: Sequence[tuple[int, int]] = ()) -> int:
    """How many FACTs a set holds at least, with one FACT of each of ``cores`` and so many of
    each of ``groups``.

    No two of ``groups`` share a FACT, so their numbers add up. So does each core that
    shares nothing with them or with the cores counted before it: the cores are taken
    greedily, the smallest first.
    """
    taken = count = 0
    for group, owed in groups:
        taken |= group
        count += owed
    for core in sorted(cores, key=int.bit_count):
        if not core & taken:
            taken |= core
            count += 1
    return count


def _worth_listing(enough: Sequence[tuple[Unknown, ...]]) -> list[tuple[Unknown, ...]]:
    """The sets a report lists, of the sets of one size that are enough. The order stays.

    A set is left out where the same set is enough with a FACT that says less in the place
    of one of its FACTs about what an OPTION does with an OBJECT. ``_SAYS_MORE_THAN`` says
    which FACT says more than which: whatever turns out, the one that says more leaves the
    other true.
    """

    def with_less(some: tuple[Unknown, ...], asked: Unknown, what: str) -> tuple[Unknown, ...]:
        return tuple(replace(u, what=what) if u == asked else u for u in some)

    found = set(enough)
    return [
        some
        for some in enough
        if not any(
            with_less(some, u, what) in found
            for u in some
            for what in _SAYS_MORE_THAN.get(u.what, ())
        )
    ]


# About what an OPTION does with an OBJECT: each unknown FACT, with those that say less. An
# OPTION that hands the OBJECT over neither keeps it nor carries it. One that keeps it does
# not carry it, and one that carries it does not keep it.
_SAYS_MORE_THAN = {
    "hands over": ("does not keep or carry", "does not keep", "does not carry"),
    "does not keep or carry": ("does not keep", "does not carry"),
    "keeps": ("does not carry",),
    "carries": ("does not keep",),
}


def _to_bring(
    file: File, enough: Sequence[Unknown], unknown: Unknown, shown: Shown
) -> tuple[tuple[str, str, bool, bool], ...]:
    """For another transfer of an OBJECT, each check of the OBJECT that the plan has to pass.

    They are read off the ITINERARY shown in the world where the set turns out well and every
    other unknown FACT badly, in the order of its steps. Each OPTION that requires the
    OBJECT there is a check, "requires": the OBJECT has to be at hand. Each OPTION that
    refuses it there is a check, "refuses": no PERSON may have the OBJECT in it. So is each
    OPTION that needs a right for the OBJECT where nothing covers it, "needs a right for".
    An OPTION where only a place of an OFFER could cover it is the same where the plan
    takes no place there: the plan counts on the OBJECT being out of the OPTION.
    With each comes whether a FACT says that the OPTION requires or refuses the OBJECT, or
    needs the right, and whether
    the check holds in the same plan without another transfer: with what the FILE lists,
    and everything else as in that world. Any other FACT has none.

    Where the OBJECT is in that plan is worked out from what the FILE lists. The plan has no
    hand-over and no chosen carry of the OBJECT: another transfer brings it. An OPTION
    that requires the OBJECT and carries it still takes it along, from each place where it
    is at hand, and it lies where that OPTION ends once it is over. An OPTION that a FACT
    says refuses the OBJECT takes it from no PERSON. One that only might refuse it is
    different: if it does not, it keeps the OBJECT from a PERSON who brings it in, where it
    keeps the OBJECT, and it takes the OBJECT along from that PERSON, where it takes it
    along. So the OBJECT might be in either place afterwards, and a check holds only where
    it holds in both.
    """
    if unknown.what != "another transfer":
        return ()
    thing = unknown.about or ""
    world = with_these_at_best(file, enough)
    plan = shown(file, world)
    if plan is None:
        raise AssertionError("a set of unknown FACTs that is enough shows no ITINERARY")
    might_refuse = {
        pair
        for pair in world.refuses
        if pair[1] == thing and file.refuses_object(*pair) is not True
    }
    does = dict(world.does)
    for pair in might_refuse:
        if does.get(pair) == "keeps":
            does[pair] = "might_keep"
        elif goes_along(world, *pair) == "sure":
            does[pair] = "carries_unless_refused"
    listed_only = replace(
        world, brought=world.brought - {thing}, refuses=world.refuses - might_refuse, does=does
    )
    steps = [step for step in plan if step.option is not None]
    placed = taking_a_place(file, world, plan)
    checks: list[tuple[str, str, bool, bool]] = []
    # Where the OBJECT might be just before each OPTION of the plan starts.
    for before, step in zip(just_before(file, listed_only, plan)[thing], steps, strict=True):
        option = step.option or ""
        if (option, thing) in world.needs:
            stated = file.requires_object(option, thing) is True
            holds = within_reach(before, step.persons, step.origin)
            checks.append((option, "requires", stated, holds))
        if (option, thing) in world.refuses:
            stated = file.refuses_object(option, thing) is True
            holds = not brought_in(before, step.persons)
            checks.append((option, "refuses", stated, holds))
        no_place = (option, thing) in world.offered and thing not in placed.get(option, {})
        if (option, thing) in world.uncovered or no_place:
            # Nothing covers the OBJECT there, so no PERSON who takes part may have it:
            # another transfer has to leave it where it needs no right.
            stated = file.needs_right_for(option, thing) is True
            holds = not brought_in(before, step.persons)
            checks.append((option, "needs a right for", stated, holds))
    return tuple(checks)


def _bought(file: File, enough: Sequence[Unknown], shown: Shown) -> list[tuple[Cover, ...]]:
    """For each FACT of a set that is enough, who buys which place because of it.

    The places are those of the ITINERARY shown in the world where the set turns out well and
    every other unknown FACT badly. A price is about the places of its OFFER. That a BUDGET
    can pay for a PERSON is about the places that PERSON takes and has to pay for there: at
    a price above nothing, or at a price that nobody knows and that the set does not ask
    for. A price the set asks for turns out well, and that place goes with the price. That
    a BUDGET can pay for an OBJECT is about the places that cover that OBJECT, in the same
    way. Any other FACT has none, and a set that asks nothing about money is not searched.
    """
    if not any(unknown.what in ("price", "funding") for unknown in enough):
        return [() for _ in enough]
    places = _purchases(file, enough, shown)
    quoted = {unknown.about for unknown in enough if unknown.what == "price"}
    bought: list[tuple[Cover, ...]] = []
    for unknown in enough:
        if unknown.what == "price":
            bought.append(tuple(cover for cover in places if cover.by == unknown.about))
        elif unknown.what == "funding":
            to_pay = (
                cover
                for cover in places
                if cover.by not in quoted and (cover.price is None or cover.price.amount)
            )
            # The FACT names a PERSON or an OBJECT, and a place is for one of the two.
            asked = (unknown.person, unknown.about)
            bought.append(tuple(cover for cover in to_pay if (cover.person, cover.object) == asked))
        else:
            bought.append(())
    return bought


def _purchases(
    file: File, enough: Sequence[Unknown], shown: Shown, world: World | None = None
) -> list[Cover]:
    """Who buys which place in the ITINERARY shown where a set of unknown FACTs turns out well.

    Every other unknown FACT turns out badly there. ``world`` is that world, where it is not
    the one in which each FACT of the set turns out as well as it can. A place of an OFFER
    for several OPTIONs is there once.
    """
    world = world or with_these_at_best(file, enough)
    plan = shown(file, world)
    if plan is None:
        raise AssertionError("a set of unknown FACTs that is enough shows no ITINERARY")
    return [cover for cover in _covers(file, world, plan) if cover.to_buy and cover.again is None]


def _plan_of(file: File, shown: Shown, enough: Sequence[Missing]) -> Plan:
    """``_plan`` with the set last, for ``_each``."""
    return _plan(file, enough, shown)


def _plan(file: File, enough: Sequence[Missing], shown: Shown) -> Plan:
    """One plan that works where this set turns out well, with the sum for each cap.

    A set of one length of time says the most that length can be, or that any length would
    do. The plan is one that works at that length: a plan for no time at all could buy a
    place that the PERSON then misses.
    """
    unknowns = [needed.unknown for needed in enough]
    world = None
    if len(enough) == 1 and unknowns[0].what in ("duration", "cutoff", "other ways"):
        longest = enough[0].at_most
        world = with_this_long(file, unknowns[0], _beyond(file) if longest is None else longest)
    if len(enough) == 1 and enough[0].of == "one":
        # The plan is one that works at the most the OPTION can require.
        world = with_one_required(file, unknowns[0])
    buys = _purchases(file, unknowns, shown, world)
    asked = [unknown.about or "" for unknown in unknowns if unknown.what == "charged"]
    return Plan(tuple(buys), _cap_rows(file, buys, asked))


def _cap_rows(file: File, covers: Sequence[Cover], asked: Sequence[str]) -> tuple[CapRow, ...]:
    """A row for each cap of the FILE, in the FILE's order, for a plan with these purchases.

    A BOOKING that names the cap's BUDGET in its currency charged it for sure. One that states
    no payment might have charged any cap, and one that states a payment with no BUDGET might
    have charged any cap in its currency. ``asked`` holds the BOOKINGs whose charge the set
    of the plan asks about: what they charged is not counted, and has to fit in what is left.
    """
    rows: list[CapRow] = []
    bookings = [fact for fact in file.facts if isinstance(fact, Booking)]
    for cap in file.caps.values():
        currency = cap.limit.currency
        paid = sum(fact.charged(cap.budget, currency) for fact in bookings)
        might = tuple(
            (fact.id, None if fact.paid is None else fact.unnamed(currency))
            for fact in bookings
            if file.charge_is_open(fact) and (fact.paid is None or fact.unnamed(currency))
        )
        mine = one_each(
            cover
            for cover in covers
            if cover.to_buy
            and cover.price is not None
            and cover.charged_to(cap.budget)
            and cover.price.currency == currency
        )
        sure = sum(c.charged_to(cap.budget) for c in mine if right_needed(file, c) is True)
        most = sum(c.charged_to(cap.budget) for c in bought_if_needed(file, mine))
        named = tuple(booking for booking, _ in might if booking in asked)
        besides = sum(units or 0 for booking, units in might if booking not in named)
        left = cap.limit.units - paid - besides - sure - most
        unpriced = [
            cover
            for cover in covers
            if cover.to_buy and cover.price is None and cover.object is not None
        ]
        left_for = tuple(
            (offer, each)
            for offer in dict.fromkeys(cover.by for cover in unpriced)
            if (each := _each_can_cost(mine, [c for c in unpriced if c.by == offer], left))
            is not None
        )
        rows.append(CapRow(cap.id, paid, might, named, sure, most, left, left_for))
    return tuple(rows)


def _person_cap_rows(file: File, world: World, covers: Sequence[Cover]) -> tuple[PersonCapRow, ...]:
    """A row for each cap on a PERSON, in the FILE's order of DECISIONs, for a plan with these
    purchases that works in this world.

    The BOOKINGs count as ``World.borne`` counts them. Each place counts for those who share
    it, as ``reference.borne_by_places`` counts it: those who take it in any of its OPTIONs.
    """
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}
    together = {
        cover.object: [frozenset(each) for each in cover.together]
        for cover in covers
        if cover.object is not None and cover.together
    }
    sure: list[tuple[str, Offer, list[str]]] = []
    maybe: list[tuple[str, Offer, list[str]]] = []
    for cover in one_each(covers):
        if not cover.to_buy or cover.by not in offers:
            continue
        place = (cover.option, cover.by, cover.place)
        members = (
            [
                each.person or each.object or ""
                for each in covers
                if (each.again or each.option, each.by, each.place) == place
            ]
            if cover.place is not None
            else [cover.person or cover.object or ""]
        )
        bought = (cover.option, offers[cover.by], list(dict.fromkeys(members)))
        (sure if right_needed(file, cover) is True else maybe).append(bought)
    for_sure = borne_by_places(file, world, sure, together)
    at_most = borne_by_places(file, world, maybe, together)
    bookings = [fact for fact in file.facts if isinstance(fact, Booking)]
    rows: list[PersonCapRow] = []
    for each in file.decisions:
        if not isinstance(each, PersonCap):
            continue
        key = (each.person, each.limit.currency)
        paid, to_buy, if_needed = world.borne.get(key), for_sure[key], at_most[key]
        if paid is None or to_buy is None or if_needed is None:
            raise AssertionError("a plan works where nobody knows what a cap on a PERSON counts")

        def counted(booking: Booking, unsourced: bool, currency: str = each.limit.currency) -> bool:
            """Whether a payment of the BOOKING counts toward the cap, of those that name
            no BUDGET where ``unsourced`` says so."""
            return any(
                part.money is not None
                and part.money.currency == currency
                and part.money.amount
                and not part.outside
                and (part.unknown_source or not unsourced)
                for part in booking.paid or ()
            )

        borne = {
            fact.id: shares_of(file, fact.id, fact.covers, bool(fact.objects)) for fact in bookings
        }
        unsplit = tuple(
            fact.id
            for fact in bookings
            if borne[fact.id] is None
            and each.person in might_bear(file, fact.covers)
            and counted(fact, False)
        )
        unsourced = tuple(
            fact.id
            for fact in bookings
            if (fact.id in unsplit or (borne[fact.id] or {}).get(each.person))
            and counted(fact, True)
        )
        left = each.limit.units - paid - to_buy - if_needed
        rows.append(PersonCapRow(each.id, paid, unsplit, unsourced, to_buy, if_needed, left))
    return tuple(rows)


def _each_can_cost(priced: Sequence[Cover], places: Sequence[Cover], left: int) -> int | None:
    """What each place of one OFFER with no price can cost, where a cap leaves more for it
    than an equal share of what it has left.

    ``priced`` are the purchases that the cap counts, ``places`` the places that the plan
    takes of the OFFER, each for an OBJECT, and ``left`` what the cap has left. One price
    holds for every place of the OFFER. Of an OBJECT that takes places in one set of
    OPTIONs or in another, the cap counts the set that costs the most. So a place adds
    nothing until its own sets cost as much as the dearest one. The result is the highest
    price at which the cap still holds, in whole ten-thousandths. None: that is no more
    than what is left, shared equally among the places.
    """
    if left < 0 or not any(place.together for place in places):
        return None

    def added(price: int) -> int:
        """What the cap counts more once each of the places has this price."""
        more = 0
        for place in places:
            theirs = [cover for cover in priced if cover.object == place.object]
            costs = [
                sum(c.price.units for c in theirs if c.price and c.option in some)
                for some in place.together
            ]
            with_it = [
                cost + price * (place.option in some)
                for cost, some in zip(costs, place.together, strict=True)
            ]
            more += max(with_it) - max(costs) if costs else price
        return more

    # The highest price that still fits: what is added only grows with the price.
    fits, too_much = 0, left + sum(cover.price.units for cover in priced if cover.price) + 1
    while too_much - fits > 1:
        price = (fits + too_much) // 2
        fits, too_much = (price, too_much) if added(price) <= left else (fits, price)
    return fits if fits > left // len(places) else None


def one_each(covers: Iterable[Cover]) -> list[Cover]:
    """These purchases, with a place that several PERSONs share counted once.

    Of the PERSONs who share a place, the first keeps it here: the place is bought once.
    """
    seen: set[tuple[str, str, int]] = set()
    out: list[Cover] = []
    for cover in covers:
        if cover.again is not None:
            # A place of an OFFER for several OPTIONs is bought where it is bought first.
            continue
        if cover.place is not None:
            key = (cover.option, cover.by, cover.place)
            if key in seen:
                continue
            seen.add(key)
        out.append(cover)
    return out


def bought_if_needed(file: File, covers: Sequence[Cover]) -> list[Cover]:
    """The purchases among these that make up the most they can cost, besides the sure ones.

    The purchases are in one currency. One is sure where the FILE says that its right is
    needed. The others are made only if an OPTION turns out to need a right, or if an
    OBJECT turns out to be there. They are separate, so the most they can cost is their
    sum. An OBJECT that takes places in one set of OPTIONs or in another is different. It
    takes the places of one set, so its purchases count for the set that costs the most,
    and for the first such set.
    """
    open_ones = [cover for cover in covers if right_needed(file, cover) is None]
    counted = [cover for cover in open_ones if not cover.together]
    for thing in dict.fromkeys(cover.object for cover in covers if cover.together):
        theirs = [cover for cover in covers if cover.object == thing]
        sets = theirs[0].together
        costs = [
            sum(c.price.units for c in theirs if c.price and c.option in some) for some in sets
        ]
        worst = sets[costs.index(max(costs))]
        counted += [cover for cover in open_ones if cover.object == thing and cover.option in worst]
    return [cover for cover in open_ones if cover in counted]


def right_needed(file: File, cover: Cover) -> bool | None:
    """Whether the right that a place gives is needed, as the FILE says. None: nobody knows.

    For a PERSON that is whether the OPTION needs a right. For an OBJECT it is whether the
    OPTION needs a right for the OBJECT. Nobody knows either where the OBJECT only might be
    in the OPTION. A place of an OFFER for several OPTIONs is needed where one of the
    OPTIONs of the plan that it gives the PERSON a right to needs one.
    """
    if cover.object is not None:
        return None if cover.might else file.needs_right_for(cover.option, cover.object)
    needs = [file.needs_right(option) for option in (cover.option, *cover.later)]
    return True if True in needs else None if None in needs else False


def _borne(file: File, booking: Booking) -> bool:
    """Whether a PERSON with a cap bears a part of this BOOKING for sure."""
    shares = shares_of(file, booking.id, booking.covers, bool(booking.objects))
    return shares is not None and any(shares.get(person) for person, _ in file.person_caps)


def _asked_by_a_lock(file: File) -> tuple[frozenset[Unknown], list[tuple[frozenset[Unknown], int]]]:
    """What the LOCKs ask of every set of unknown FACTs that is enough. It takes no search.

    First, the FACTs that every such set holds. A LOCK puts its PERSONs into its OPTION in
    every ITINERARY. An OPTION with no stated start can be used only if its start turns out
    free, unless its start is tied to another's: that one can give it its start. And where
    nobody knows whether the OPTION needs a right, the PERSONs whom no BOOKING covers can take
    part only if it turns out to need none, once they are more than the places on OFFER: no set
    asks for another right to such an OPTION. Nothing else can stand in for either FACT.

    In a FILE with a cap on a BUDGET, every set also holds what each BOOKING with no stated
    payment charged: at its worst that has no upper bound, and no cap can be shown to hold.
    So does a FILE with a cap on a PERSON who bears a part of such a BOOKING for sure. Where
    nobody knows how it splits, a set can hold that instead.

    A LOCKed OPTION that requires a CAPABILITY of each PERSON asks that each PERSON the LOCK
    names has it. Where the FILE does not say whether one of them has, every set holds that
    they do. And where a FACT says that one of them does not have a CAPABILITY, and the FILE
    does not say what the OPTION requires of it, every set holds what it requires: at its
    worst that is of each PERSON.

    Second, groups of FACTs with a number: every such set holds at least that many of the
    group. Where a FACT says the OPTION needs a right, each of those PERSONs needs one. The
    places on OFFER serve some of them, whoever they are, and each of the rest needs another
    right. So a set asks for another right for at least that many of them.
    """
    asked: set[Unknown] = set()
    at_least: list[tuple[frozenset[Unknown], int]] = []
    locked: dict[str, set[str]] = {}
    for fact in file.facts:
        if isinstance(fact, Booking) and fact.paid is None and (file.caps or _borne(file, fact)):
            asked.add(Unknown("charged", file.first_option(fact), about=fact.id))
    tied = {each.option for each in file.tied}
    for lock in file.locks:
        # A fixed end and an exact duration give the start: then no set has to hold it.
        if file.start_given(lock.option) is None and lock.option not in tied:
            asked.add(Unknown("start", lock.option))
        locked.setdefault(lock.option, set()).update(lock.persons)
    for option, persons in locked.items():
        for capability in file.capabilities:
            of = file.requires(option, capability.id)
            for person in file.persons:
                if person.id not in persons:
                    continue
                has = file.has(person.id, capability.id)
                if of == "each" and has is None:
                    asked.add(Unknown("has", person=person.id, about=capability.id))
                if of is None and has is False:
                    asked.add(Unknown("requirement", option, about=capability.id))
        without = [person for person in persons if file.booking(option, person) is None]
        short = len(without) - file.places_on_offer(option)
        if file.needs_right(option) is None and short > 0:
            asked.add(Unknown("needs no right", option))
        if file.needs_right(option) and file.rights_complete(option) is None and short > 0:
            rights = (Unknown("another right", option, person=person) for person in without)
            at_least.append((frozenset(rights), short))
    return frozenset(asked), at_least


def _asked_of_objects(
    file: File, works: Works, some: Sequence[Unknown]
) -> list[frozenset[Unknown]]:
    """What the OBJECTs ask of every set of unknown FACTs that is enough with these new things.

    ``some`` holds conditions for another OPTION and other transfers. The sets meant are
    those that hold them and no other new thing. The result is groups of unknown FACTs:
    every such set holds one FACT at least of each group, and no two groups share a FACT.

    Three things can be unknown about an OPTION and an OBJECT: whether the OPTION requires
    the OBJECT, whether it refuses it, and what it does with it. Each has its unknown FACTs:
    that the OPTION does not require the OBJECT, that it does not refuse it, and the six
    about what it does. A set that holds none of them leaves the thing at its worst: the
    OPTION requires the OBJECT, or refuses it, or hands nothing over, carries nothing by
    choice and might keep the OBJECT. Where it requires the OBJECT, it might take it along
    as well. Where only what it does is at its worst here, and the bound has it not require
    the OBJECT, it might keep it and no more. That asks less of a plan than any set that
    leaves both unknown, so nothing that such a set allows is lost.

    A fourth thing can be unknown about an OPTION and an OBJECT: whether a right is needed
    there and something covers the OBJECT. Its unknown FACT is that the OPTION needs no
    right for the OBJECT, or that another right covers it, whichever the FILE leaves open.
    A set that holds neither leaves the OBJECT with no right there, or with a place of an
    OFFER for the OPTION that names it and nothing else.

    Some of those things are tested together in the upper bound of ``no_better_than``,
    where every unknown FACT helps whoever needs it: there each of them is put at its
    worst. Where nothing works then, no set without a FACT of theirs is enough. Such a set
    leaves them all at their worst, and everything else in it turns out no better than in
    the bound. So every set that is enough holds one of their FACTs.

    The groups are found one after another. All the things that are left are tested
    together. Where nothing works, the fewest of them that leave nothing working are found
    by halves: where one half of them is enough for that, the other is left out, and where
    neither is, the fewest of each half are found with the other half. What stays is a
    group that nothing can leave, and the search goes on with the things outside it. A
    group of one FACT is a FACT that every set holds. Something works in the bound as it
    is: the search asks only about new things that can be enough. So no group is empty.

    This only saves work. A FILE that says little about its OBJECTs has many unknown FACTs
    about them, and the sets of a size are too many to try one by one. Finding a group by
    halves asks about a few things at a time, and not about each thing in the FILE.
    """
    bound = no_better_than(file, some)
    kinds = {"does not require": "requires", "does not refuse": "refuses"}
    about_doing = ("keeps", "does not keep", "does not carry", "does not keep or carry")
    kinds.update(dict.fromkeys((*about_doing, "hands over", "carries"), "does"))
    kinds.update(dict.fromkeys(("needs no right for", "another right for"), "right"))
    # Each thing that is unknown, with its unknown FACTs: an OPTION, an OBJECT and a kind.
    facts: dict[tuple[str, str, str], list[Unknown]] = {}
    for unknown in unknowns(file):
        if unknown.what in kinds and unknown.option is not None and unknown.about is not None:
            thing = (unknown.option, unknown.about, kinds[unknown.what])
            facts.setdefault(thing, []).append(unknown)

    def nothing_works(group: Sequence[tuple[str, str, str]]) -> bool:
        """Whether nothing works in the bound with each of these things at its worst."""
        needs = {(option, about) for option, about, kind in group if kind == "requires"}
        refuses = {(option, about) for option, about, kind in group if kind == "refuses"}
        open_to_do = {(option, about) for option, about, kind in group if kind == "does"}
        no_right = {(option, about) for option, about, kind in group if kind == "right"}
        required = bound.needs | needs
        # At its worst, an OPTION that requires the OBJECT might keep it or take it along.
        # Whether anything works does not turn on how sure the requirement is: a plan can
        # choose the carry that a sure requirement would make.
        worst = {pair: "might_take" if pair in required else "might_keep" for pair in open_to_do}
        on_offer = {pair for pair in no_right if file.offers_for(*pair)}
        harder = replace(
            bound,
            needs=required,
            refuses=bound.refuses | refuses,
            does={**bound.does, **worst},
            ticketed=bound.ticketed | no_right,
            uncovered=bound.uncovered | (no_right - on_offer),
            offered=bound.offered | on_offer,
        )
        return not works(file, harder)

    def needed(
        kept: list[tuple[str, str, str]], tested: list[tuple[str, str, str]]
    ) -> list[tuple[str, str, str]]:
        """The fewest of ``tested`` that leave nothing working with ``kept``.

        Something works with ``kept`` alone, and nothing with all of ``tested`` as well.
        """
        if len(tested) == 1:
            return tested
        first, second = tested[: len(tested) // 2], tested[len(tested) // 2 :]
        if nothing_works([*kept, *first]):
            return needed(kept, first)
        if nothing_works([*kept, *second]):
            return needed(kept, second)
        from_second = needed([*kept, *first], second)
        return [*needed([*kept, *from_second], first), *from_second]

    groups: list[frozenset[Unknown]] = []
    left = list(facts)
    while left and nothing_works(left):
        group = needed([], left)
        groups.append(frozenset(unknown for thing in group for unknown in facts[thing]))
        left = [each for each in left if each not in group]
    return groups


def _beyond(file: File) -> int:
    """A length of time that no limit can be longer than, in seconds.

    Two fixed times can limit a length of time: it must fit between them. The times the TRIP
    starts and ends are fixed times too, and so are the times of a window and a fixed end. So
    can the least times between starts that a start tied to another's sets, or a time of a
    window, of the TRIP or of a span that moves with the plan, by themselves or with fixed
    times: a length
    that has to fit between two starts is no longer than all of those times together and the
    time between the earliest and the latest fixed time. So a longer length has no limit. A
    WANT about when an OPTION is over limits a length too, to less than a day: an OPTION that
    takes a day or more runs past its time.
    """
    fixed = [moment for fact in file.facts if isinstance(fact, Start) for moment in fact.times()]
    # A fixed end is a fixed time, and so is the start that it gives with an exact duration.
    fixed += [fact.at for fact in file.facts if isinstance(fact, End)]
    given = [file.start_given(option.id) for option in file.options]
    fixed += [start.at for start in given if start is not None and start.at is not None]
    fixed += [bound for bound in (file.trip_opens(), file.trip_closes()) if bound is not None]
    for fact in file.facts:
        if isinstance(fact, Complete):
            fixed += [fact.earliest - 1] if fact.earliest is not None else []
            fixed += [fact.latest + 1] if fact.latest is not None else []
    found = max(fixed) - min(fixed) + 1 if fixed else 1
    found += sum(abs(each.seconds) for each in file.tied)
    found += sum(abs(each.moves[1]) for each in file.trip_moves() if each.moves is not None)
    # A WAY starts before or after a span that moves with the plan: a second further.
    found += sum(
        abs(moves[1]) + 1
        for fact in file.facts
        if isinstance(fact, Complete)
        for moves in fact.moves
        if moves is not None
    )
    for fact in file.facts:
        if not isinstance(fact, Start):
            continue
        duration = file.duration_given(fact.option)
        lasts = 0 if duration is None else duration.longest or duration.shortest
        for window in fact.windows:
            # A latest end holds the start that much earlier as the OPTION takes.
            found += sum(abs(moves[1]) + lasts for moves in window.moves if moves is not None)
    if any(want.time_of_day and want.time_of_day.ends and want.musts for want in file.wants):
        return max(found, 86_400)
    return found


def _most_required(file: File, unknown: Unknown, works: Works) -> str | None:
    """The most that one OPTION can require of a CAPABILITY for the TRIP to work.

    "one" where the TRIP works with the OPTION requiring it of one PERSON and every other
    unknown FACT at its worst, and "none" where it works only if the OPTION requires nothing.
    None for an unknown that is not what an OPTION requires.
    """
    if unknown.what != "requirement":
        return None
    return "one" if works(file, with_one_required(file, unknown)) else "none"


def _limit(file: File, unknown: Unknown, works: Works, again: Works | None = None) -> int | None:
    """The most seconds this one unknown can be for the TRIP to work.

    None for an unknown that is not a length of time, and None when any length would do.
    None too for the length of an OPTION that a WANT asks is not over before a time: a longer
    length can work where a shorter one does not. ``again`` is as ``check`` says.
    """
    if unknown.what not in ("duration", "cutoff", "other ways"):
        return None
    if unknown.what == "duration" and unknown.option and asks_long_enough(file, unknown.option):
        return None  # a longer length can work where a shorter one does not
    at = at_each_length(file, unknown)

    def enough(seconds: int) -> bool:
        return works(file, at(seconds))

    beyond = _beyond(file)
    known = _known_at(file, at, again)
    if known is None:
        if enough(beyond):
            return None
        return _first_failing(enough, 0, beyond) - 1
    # The plans found before say how far the length can go, so whether any length would do
    # is asked last: as a search up to one second past ``beyond``.
    first = _first_failing(enough, 0, beyond + 1, known)
    return None if first > beyond else first - 1


def _known_at(
    file: File, at: Callable[[int], World], again: Works | None
) -> Callable[[int], bool] | None:
    """Whether, with no search, a plan found before works where one unknown length of time is
    so many seconds and every other unknown FACT is at its worst. ``at`` gives that world for
    each length. None without ``again``."""
    if again is None:
        return None
    return lambda seconds: again(file, at(seconds))


def _first_failing(
    holds: Callable[[int], bool],
    under: int,
    over: int,
    known: Callable[[int], bool] | None = None,
) -> int:
    """The fewest seconds above ``under``, and up to ``over``, at which ``holds`` fails.

    Wherever ``holds`` fails, it fails at every longer length. It is not asked at ``under`` or
    at ``over``: where it holds at every length between them, the answer is ``over``.
    ``known`` says, with no search, that ``holds`` holds at a length: where it is True, so is
    ``holds``. Where it is False, nothing is known.

    The search first halves the whole minutes between the two. Then it asks one second past
    the longest length left that holds: where that fails, it is the answer. So it is where
    the TRIP works up to a whole minute and no further. Otherwise the search halves the
    seconds left. The answer is the one that halving the seconds gives, and where the TRIP
    works up to a whole minute, it takes four or five questions fewer.

    With ``known``, before each question, it is asked about one second past the longest
    length that holds so far. Where it is True, the search halves the lengths up to ``over``
    by ``known`` alone, and asks one second past the longest length that ``known`` says
    holds. Where that fails, it is the answer. Where ``known`` is False there before the
    first question, the first question is about that length, so that a plan that works
    there comes to be known. So where ``known`` knows of a plan that works up to the limit,
    or comes to know one from the first question, the search asks one or two questions.
    """
    # Whether a question was asked: with ``known``, the first one is at the shortest length.
    started = known is None
    one_past = False  # whether one second past the longest whole minute that holds was asked
    while over - under > 1:
        if known is not None and known(under + 1):
            low, high = under + 1, over
            while high - low > 1:
                middle = (low + high) // 2
                low, high = (middle, high) if known(middle) else (low, middle)
            if low + 1 == over or not holds(low + 1):
                return low + 1
            under, started = low + 1, True
            continue
        low, high = under // _MINUTE + 1, (over - 1) // _MINUTE
        if not started:
            started, middle = True, under + 1
        elif high >= low:
            middle = (low + high) // 2 * _MINUTE
        elif not one_past:
            one_past = True
            if not holds(under + 1):
                return under + 1
            continue
        else:
            middle = (under + over) // 2
        under, over = (middle, over) if holds(middle) else (under, middle)
    return over


def _at_limit(
    file: File,
    unknown: Unknown,
    limit: int | None,
    works: Works,
    shown: Shown,
    again: Works | None = None,
) -> tuple[tuple[Bet, ...], tuple[str, ...]]:
    """Each BET at the limit of a length, and the FACTs to check for estimates.

    The length is how long an OPTION takes, or how long before its start people must be at
    its PLACE, and the TRIP works only up to ``limit`` seconds of it. The plan is the
    ITINERARY shown at that limit. A place that it takes for a PERSON, from an OFFER that
    states when it expires, is a BET at a time where three things hold.

    1. The time is too late. The OFFER has expired by then: at that time or before it.
    2. The PERSON cannot wait. At the limit, as the FILE is now, no plan works in which the
       PERSON takes no place for that OPTION from an OFFER that has expired by that time.
       Everybody else buys as they like, and the PERSON can take a place of any other OFFER.
    3. A longer length makes the place clash. ``_clash`` looks at the FILE as it is at that
       time, once the places of the plan that could not wait are bought.

    The first follows from the second: while the OFFER of the place is open, the PERSON can
    wait and take that place. It is asked first because it takes no search.

    Where a FACT says when the length can first be known, that is the time. Where none
    does, or where the time it states counts from a moment that nobody knows yet, the times
    are tried in order: the time the OFFER expires, and each later time at
    which an OFFER of the FILE expires. Between two of those times nothing changes. The
    first time at which the three things hold is given, and the place only might be a BET.

    A plan that takes a place for an OBJECT, or a place of an OFFER for several OPTIONs, is
    not looked at: this says nothing about it. Nor is a place of an OFFER whose expiry moves
    with the plan. Where such an OFFER expires in the plan by the time of a BET, its place is
    bought by then, as one that could not wait.
    """
    if limit is None or unknown.option is None or unknown.what not in ("duration", "cutoff"):
        return (), ()
    dated = file.dated_offers()
    verify = any(f.evidence in ("assumed", "estimated") for f in file.found)
    if not verify and all(offer.id in file.expired for offer in dated):
        return (), ()
    evidence: set[str] = set()
    said = file.known_from(unknown.option, unknown.what)
    if verify and said is not None:
        evidence.add(said.id)

    def rights_of(world: World, plan: Itinerary) -> tuple[Cover, ...]:
        rights = _covers(file, world, plan)
        if verify:
            _, brought = _supplied(file, plan)
            _, held = _carried(file, world, plan, rights)
            evidence.update(_plan_records(file, world, plan, rights, brought, held))
        return rights

    world = with_this_long(file, unknown, limit)
    plan = shown(file, world)
    if plan is None:
        raise AssertionError("the TRIP works at the limit of a length, and no ITINERARY is shown")
    bought = [cover for cover in rights_of(world, plan) if cover.to_buy]
    several = {fact.id for fact in file.facts if isinstance(fact, Offer) and len(fact.options) > 1}
    # The report looks for BETs only where each place is for a PERSON and for one OPTION.
    if any(cover.person is None or cover.by in several for cover in bought):
        return (), tuple(sorted(evidence))
    expires = {offer.id: offer.expires for offer in dated}
    times = sorted({offer.expires for offer in dated if offer.expires is not None})
    begins = {step.option: step.start for step in plan if step.option is not None}
    ending = {
        offer.id: begins[moves[0]] + moves[1]
        for offer in file.moving_offers
        if (moves := offer.expires_moves) is not None and moves[0] in begins
    }
    known = None if said is None or said.at is None else (said.id, said.at)
    if said is not None and (moves := said.moves) is not None and moves[0] in begins:
        # The time moves with the plan, and this plan gives it.
        known = (said.id, begins[moves[0]] + moves[1])
    beyond = _beyond(file)
    bets: list[Bet] = []
    for cover in bought:
        closes = expires.get(cover.by)
        if cover.person is None or closes is None:
            continue
        if known is not None:
            moments = [known[1]] if known[1] >= closes else []
        else:
            moments = [each for each in times if each >= closes]
        can_wait: dict[frozenset[tuple[str, str]], bool] = {}
        for moment in moments:
            closed = [
                offer
                for offer in file.offers(cover.option)
                if offer.expires is not None and offer.expires <= moment
            ]
            early = frozenset((offer.id, cover.person) for offer in closed)
            if early not in can_wait:
                later_sale = replace(world, payable=world.payable - early)
                if verify:
                    # The absence of a warning may depend on a second seller. Ask for
                    # one plan that works in place of a yes or no answer.
                    waiting = shown(file, later_sale)
                    can_wait[early] = waiting is not None
                    if waiting is not None:
                        rights_of(later_sale, waiting)
                else:
                    can_wait[early] = works(file, later_sale)
            if can_wait[early]:
                continue
            by_then = [
                each
                for each in bought
                if (ends := expires.get(each.by, ending.get(each.by))) is not None
                and ends <= moment
            ]
            later = _once_bought(file, by_then, moment)
            clash = _clash(later, unknown, limit, beyond, cover.option, cover.person, works, again)
            if clash is not None:
                over, asked = clash
                record, whose = asked or (None, None)
                before = max(ends for offer in closed if (ends := offer.expires) is not None)
                if verify:
                    # Another seller can set the deadline even if this plan buys earlier.
                    evidence.update(offer.id for offer in closed if offer.expires == before)
                bets.append(
                    Bet(
                        cover.person,
                        cover.option,
                        cover.by,
                        closes,
                        None if known is None else known[0],
                        moment,
                        over,
                        before,
                        record,
                        whose,
                        tuple(by_then),
                        starts=_anchored(file, cover.by, begins),
                    )
                )
                break
    return tuple(bets), tuple(sorted(evidence))


def _anchored(file: File, offer: str, begins: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
    """The start that a plan gives each OPTION from which a term for cancelling a place of this
    OFFER counts, where the term moves with the plan, by the id of the OPTION."""
    stated = next(fact for fact in file.facts if isinstance(fact, Offer) and fact.id == offer)
    anchors = {term.moves[0] for term in stated.cancelling if term.moves is not None}
    return tuple((option, begins[option]) for option in sorted(anchors) if option in begins)


def _once_bought(file: File, bought: Sequence[Cover], moment: int) -> File:
    """The FILE as it is at a later moment, once these places of a plan are bought.

    They are the places that could not wait: those whose OFFER has expired by that moment.
    Each is a BOOKING there that covers the PERSONs who share it, with the price of the place
    as what it paid, from the BUDGET that the plan took. A place at no cost charges no
    BUDGET. Where BUDGETs share the price, it paid in parts: what each BUDGET pays. Every
    other place of the plan is still on OFFER then. So the plan works at that moment as it
    works now: it holds the same rights and charges each cap the same. The id of such a
    BOOKING is one that no record of a FILE can have.
    """
    made: list[Fact] = []
    for cover in one_each(bought):
        if cover.person is None:
            continue
        sharers = tuple(
            each.person or ""
            for each in bought
            if (each.option, each.by, each.place) == (cover.option, cover.by, cover.place)
            and (cover.place is not None or each.person == cover.person)
        )
        id = f"(the place of {cover.by} for {', '.join(sharers)})"
        paid = None if cover.price is None else (Payment(cover.price, cover.budget),)
        if cover.shared_by:
            paid = tuple(Payment(part, budget) for budget, part in cover.shared_by)
        made.append(Booking(id, (cover.option,), sharers, paid))
    later = file.as_of(moment)
    return replace(later, facts=(*later.facts, *made))


def asked_of(file: File) -> list[tuple[str, str]]:
    """What the TRIP asks, one PERSON at a time: each LOCK and each must, with the PERSON.

    They are in the FILE's order: the LOCKs with each of their PERSONs, and then the WANTs
    with each PERSON for whom they are a must.
    """
    asked = [
        (each.id, person)
        for each in file.decisions
        if isinstance(each, Lock)
        for person in each.persons
    ]
    return [*asked, *((want.id, person) for want in file.wants for person in want.musts)]


def asking(
    file: File, kept: Container[tuple[str, str]], also: tuple[str, str] | None = None
) -> File:
    """The same FILE, asking only these things of ``asked_of``.

    ``also`` is an OPTION and a PERSON: a LOCK more, that puts the PERSON in the OPTION.
    Everything else stays: the times of the TRIP, the caps, and each WANT that is a
    must-not. The id of the LOCK is one that no record of a FILE can have.
    """
    decisions: list[Decision] = []
    for each in file.decisions:
        if not isinstance(each, Lock):
            decisions.append(each)
            continue
        persons = tuple(person for person in each.persons if (each.id, person) in kept)
        if persons:
            decisions.append(replace(each, persons=persons))
    if also is not None:
        decisions.append(Lock("(the place)", also[0], (also[1],)))
    wants = tuple(
        replace(want, musts=tuple(person for person in want.musts if (want.id, person) in kept))
        for want in file.wants
    )
    return replace(file, decisions=tuple(decisions), wants=wants)


def _clash(
    file: File,
    unknown: Unknown,
    limit: int,
    beyond: int,
    option: str,
    person: str,
    works: Works,
    again: Works | None = None,
) -> tuple[int, tuple[str, str] | None] | None:
    """The longest length at which a place does not clash yet, and what it clashes with then.

    The FILE holds the place as a BOOKING. At ``limit`` seconds the plan works, with the
    PERSON in the OPTION of the place. For a longer length, the place clashes with one
    thing that the TRIP asks where that thing works by itself, and does not work once the
    PERSON also takes part in the OPTION. "By itself" is the FILE asking nothing else of
    ``asked_of``. A LOCK that puts the PERSON in that OPTION never clashes: by itself it
    asks what the place asks. The place clashes with nothing else where the PERSON cannot
    take part in the OPTION, whatever else the TRIP asks.

    Every other unknown FACT is at its worst throughout, and no place is bought that has
    expired: so "does not work" says that what the FILE lists does not do.

    A longer length never makes anything work that did not: it only takes plans away. So
    each thing has one length from which it fails with the place, which ``_first_failing``
    finds, and it is asked by itself at that length alone. Where it fails there too, it
    failed with the place because it fails by itself, at every longer length as well: no
    clash.

    The answer is the clash that starts at the shortest length. Where several start at one
    length, "at all" comes first, and then the first thing in the order of ``asked_of``.
    A thing is asked only up to the length of the clash found so far: a later one counts
    only where it starts sooner. None: nothing clashes, however long the length is.
    ``again`` is as ``check`` says.
    """

    def fails_from(kept: tuple[tuple[str, str], ...], most: int) -> int | None:
        """The fewest seconds, over the limit and up to ``most``, at which this fails.

        One second past the limit is asked first: a clash most often starts there.
        """
        left = asking(file, kept, (option, person))
        at = at_each_length(left, unknown)

        def holds(seconds: int) -> bool:
            return works(left, at(seconds))

        if not holds(limit + 1):
            return limit + 1
        if holds(most):
            return None
        return _first_failing(holds, limit + 1, most, _known_at(left, at, again))

    found: tuple[int, tuple[str, str] | None] | None = None
    at_all = fails_from((), beyond)
    if at_all is not None:
        found = (at_all, None)
    for each in asked_of(file):
        most = beyond if found is None else found[0] - 1
        if most <= limit:
            break
        seconds = fails_from((each,), most)
        if seconds is None:
            continue
        alone = asking(file, (each,), None)
        if works(alone, with_this_long(alone, unknown, seconds)):
            found = (seconds, each)
    return None if found is None else (found[0] - 1, found[1])
