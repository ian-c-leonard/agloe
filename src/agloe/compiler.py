"""The COMPILER: the answers of spec/rules.md, found with a solver.

The reference checker tries every choice of PERSONs and orders. This module asks CP-SAT for the
choice instead. It then hands that choice to the reference checker's own functions, which time it
and check it against the CONSTRAINTs. So whenever this module says that something works, the
rules as the reference checker applies them have agreed.

Only the search is different. The three answers, ROBUST and the evidence are worked out by
``answers.check``, with this module's search in place of the reference checker's.

For INFEASIBLE, the search for the conflict asks whether anything can still work once records
are taken out. Each such question takes one model at most. Where taking FACTs out leaves it
open whether an OPTION SATISFIES a WANT, the solver chooses that too. Where LOCKs put a PERSON
into two OPTIONs at once, no model is needed.

The solver counts in 64-bit numbers. A TRIP with very long durations and very many routes can
need more than that, and so can very many purchases at very high prices beside a cap. The
reference checker's own search then answers for the whole TRIP. That search tries everything,
so it is meant for small TRIPs.

``rank`` finds the plan that the OPTIMIZER shows first with the same model of a TRIP: the
OPTIMIZER of ``optimizer`` tries every plan instead.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from heapq import heappop, heappush
from itertools import combinations, pairwise, permutations, product
from math import ceil, floor, gcd, inf, lcm
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast

from ortools.sat.python import cp_model

from agloe import answers, measures, optimizer, reference, weights
from agloe.answers import Answer, Report
from agloe.file import (
    AtMost,
    Booking,
    Complete,
    Counts,
    EachDay,
    File,
    Offer,
    Spends,
    StartPreferred,
    StartsFrom,
    TripStart,
    Want,
    Way,
    day_of,
    moment_on,
    on_its_date,
)
from agloe.reference import Itinerary, Remaining, Where, World
from agloe.weights import to_the_millionth

if TYPE_CHECKING:
    # A choice of the model or its negation. Only the type checker imports it: the web page's
    # checker runs without the solver, and stands in only for the modules imported above.
    from ortools.sat.python.cp_model_helper import Literal

# The most yes-or-no choices ranked in one solve. Their weights must fit in 64 bits, and the
# solver's linear relaxation copes badly with weights far apart: on a fortnight's trip with 59
# OPTIONs, ranking which have somebody in them took 19 s for each plan in one solve of all 59,
# and under a second in solves of 16.
_MOST_AT_ONCE = 16
# The longest run of records that the search for a conflict takes out at once (see
# ``answers._conflict``). With two flights out locked for one PERSON of a fortnight's trip,
# runs of up to 16 found the conflict in 29 s, where one record at a time took 133 s and runs
# with no limit took far longer: a TRIP that still works without hundreds of records is slow
# to prove so.
_LONGEST_RUN = 16
# The most choices that worked which one check keeps, to try again before it asks the solver.
# On a fortnight's trip with many unknowns, four answered two thirds of the questions to which
# the answer was yes.
_MOST_KEPT = 4
# The conflicts that the solver meets with its linear relaxation, and then without it, before
# it tries each way again with four times as many: see ``_Search._either_way``.
_FIRST_TRY = 1000
_FURTHEST = 2**62  # a time further than this from the first fixed time does not fit in 64 bits
# The most that the OPTIMIZER's SCOREs for a plan, in the model's whole numbers, can differ by,
# added up over its PERSONs: below this, each is exact as a floating-point number too.
_LARGEST_SCORE = 2**50
# No date on any clock lasts longer: a day of 24 hours that the clocks show twice, where they
# go back by a day, and an hour or two more where they move again.
_LONGEST_DAY = 50 * 3600
# The most stretches of one date each that the model cuts the times of a TRIP into.
_MOST_DAYS = 1500
# How CP-SAT starts when it refuses a model because its variables can take too many values.
_TOO_MANY_VALUES = "The sum of all variable domains do not fit on an int64_t"

type _Who = tuple[tuple[str, ...], ...]  # the PERSONs in each OPTION
type _Orders = tuple[tuple[int, ...], ...]  # the OPTIONs each PERSON does, in order
type _By = dict[tuple[int, int], reference.Route]  # the WAYs a PERSON takes after an OPTION
# When a PERSON starts an unlisted WAY of those routes that a COMPLETE FACT could rule out, by
# the place of the WAY in its route.
type _Falls = dict[tuple[int, int, int], int]
# The OPTIONs that happen, in the order the solver has them happen: by start, then by turn.
type _InOrder = tuple[int, ...]
type _Empty = frozenset[int]  # the OPTIONs that happen with nobody in them
type _Choice = tuple[_Who, _Orders, _By | None, _Falls | None, _InOrder | None, _Empty]
# What the rules said of a choice of the solver: the OPTIONs each PERSON does, in order, the
# OPTIONs that happen with nobody in them, and the open pairs that the solver chose to hold.
# Then None where the rules refuse the choice, or what rules 4 and 5 count for the first
# ITINERARY that the rules make of it, where that is more than the model thought.
# What the rules said of one choice: its orders, the OPTIONs that happen with nobody in them,
# the open pairs that held, what rules 4 and 5 count for it or None where they refuse it, and
# the likes and dislikes of WANTs about the whole ITINERARY that it kept, the most it spent
# in the scope of each WANT to spend less, where that limited it, and the starts that its
# plan set.
# The pairs of PERSONs that WANTs ask to share a place in an OPTION, or not to, each with the
# condition under which it is asked: none, or one choice of the solver.
type _Pairs = dict[frozenset[str], list[cp_model.IntVar]]
type _Learned = tuple[
    _Orders,
    _Empty,
    frozenset[tuple[str, str]],
    int | None,
    frozenset[tuple[str, str]],
    reference.Spent,
    optimizer.Starts,
    optimizer.Lengths,
]
type _Amount = cp_model.LinearExpr | int  # seconds: a plain number, or one the solver works out
type _Taken = list[tuple[cp_model.IntVar, reference.Route]]  # routes, each with its choice
# The same with the time each route arrives. None: nobody knows, and nothing follows it.
type _Reached = list[tuple[cp_model.IntVar, reference.Route, _Amount | None]]


class DoesNotFit(Exception):
    """The numbers of a TRIP's model do not fit in the 64 bits the solver counts with."""


def check(file: File, jobs: int = 1) -> Report:
    """The answer for this TRIP, with its evidence. The same Report as the reference checker's.

    ``jobs`` is how many processes the check may work in, as ``answers.reports`` says.
    """
    *_, report = reports(file, ahead=False, jobs=jobs)
    if not isinstance(report, Report):
        raise AssertionError("a check ended with no Report")
    return report


def reports(file: File, ahead: bool = True, jobs: int = 1) -> Iterator[Answer | Report]:
    """The answer as soon as it is proved, and then the Report that ``check`` gives.

    The series is the reference checker's: ``answers.reports`` says when each answer is
    proved, what ``ahead`` is for, and how the check works in ``jobs`` processes.

    Where the numbers of a FILE do not fit the solver, the reference checker starts over. Both
    are exact, so its answer is the one the solver proved. What was given before is not given
    again.
    """
    given: list[Answer | Report] = []
    try:
        asking = _Asking()
        for report in answers.reports(
            file,
            shown,
            asking.works,
            asking.can_work,
            ahead,
            longest_run=_LONGEST_RUN,
            again=asking.again,
            jobs=jobs,
        ):
            given.append(report)
            yield report
    except DoesNotFit:
        rest = answers.reports(file, ahead=ahead, jobs=jobs)
        for said in given:
            if next(rest) != said:
                raise AssertionError("the solver proved an answer that the rules refuse") from None
        yield from rest


def shown(
    file: File, world: World, only: reference.Who | None = None, works_already: bool = False
) -> Itinerary | None:
    """The ITINERARY that "Which ITINERARY is shown" puts first in this world, or None.

    With ``only``, it is the first of the ITINERARIES with these PERSONs in these OPTIONs
    and nobody else in them, as ``reference.first_shown_with`` gives it.

    Where an OPTION has windows, the plain question is asked first: does anything work?
    A window makes that a matter of fitting OPTIONs into stretches of time, and the model
    of the plain question says outright that no two OPTIONs of a PERSON overlap. So it
    proves much sooner that nothing fits: ten sights of two hours, each open on three days
    from 10:00 am to 5:00 pm, took a tenth of a second there and four minutes here. With
    no window the question is not asked: it would be one more model for nothing. Nor is it
    with ``works_already``, where the plain question was asked and something works.
    """
    world = _with_the_ways_that_can_start(file, world)
    if _passed_before_buying(file, world):
        return None
    if _locked_twice_at_once(file, world) or _has_to_take_two_apart(file, world):
        return None
    windows = any(terms.windows for terms in world.terms.values())
    if windows and not works_already and not works(file, world, only=only):
        return None
    learned: list[_Learned] = []
    while True:
        search = _Search(file, world, learned=learned, only=only)
        choice = search.first_in_file_order()
        if choice is None:
            return None
        itinerary = _checked(file, world, choice, search.known, counts_less=search.counts_less)
        counted = None if itinerary is None else _counted(file, itinerary)
        if itinerary is not None and counted == search.fewest:
            return itinerary
        if counted is not None and (search.fewest is None or counted < search.fewest):
            raise AssertionError("the rules made a plan that the model says takes more")
        # The rules refuse the choice, or their plan for it takes part more often than the
        # model thought. The next model knows that, and the choice comes where it belongs.
        learned.append((choice[1], choice[5], search.turned_out, counted, frozenset(), (), (), ()))


def _asks_nothing(file: File, counts: Counts) -> bool:
    """Whether a WANT that counts is one for each day, none of whose days lies within the
    TRIP: it asks nothing, and a plan delivers 10 of it."""
    return counts.stretch is not None and not file.days_of_stretch(counts.stretch).count


def _counted_options(file: File, counts: Counts) -> list[int]:
    """The OPTIONs that a WANT that counts counts where a PERSON takes part in them, by
    position, as ``optimizer.counts_option`` says."""
    return [
        index
        for index, option in enumerate(file.options)
        if optimizer.counts_option(file, counts, option.id)
    ]


def _hoped_options(file: File, counts: Counts) -> list[int]:
    """The OPTIONs that a WANT that counts would count where a PERSON takes part in them, with
    the FACTs that nobody has stated turned out as well as they can, by position, as
    ``optimizer.counts_option`` says with ``hoped``."""
    return [
        index
        for index, option in enumerate(file.options)
        if optimizer.counts_option(file, counts, option.id, hoped=True)
    ]


def _weight(file: File, counts: Counts, index: int, step: int = 1) -> int | None:
    """What one OPTION, by position, adds to what a WANT that counts counts: one, or of a WANT
    for more time or for less, how long it takes, in steps of ``step`` seconds. None: nobody
    knows how long it takes, for less time. For more time, such an OPTION adds nothing."""
    if not counts.time:
        return 1
    length = optimizer.how_long(file, file.options[index].id, more=bool(counts.more))
    if length is None:
        return 0 if counts.more else None
    return length // step


def _start_steps(file: File, preferred: StartPreferred) -> int:
    """How many steps a preference about the time of day that names its times has, from what
    is too early or too late to what is fine: what each start delivers of it is a whole number
    of them, as ``_start_degree`` counts it.

    What a start delivers is a share of the time from too early or too late to fine, on the
    date on which it starts, by the clocks of the preference, or, for one about when an OPTION
    is over, on that date or the next. That time is the same on most dates, and is one step a
    second. Where the clocks move between those times on a date on which an OPTION that it
    counts can start, or the next for one about when it is over, the number of steps is the
    least number that each such time divides.
    """
    if preferred.fine is None:
        raise AssertionError("a preference that names no times has no steps")
    fine, zone = preferred.fine, preferred.zone
    if preferred.later is None:
        if preferred.spread is None:
            raise AssertionError("a preference near a time that names no spread has no steps")
        sides = [fine - preferred.spread, fine + preferred.spread]
    else:
        if preferred.too is None:
            raise AssertionError("a preference that names its times names what is too far")
        sides = [preferred.too]
    days: set[int] = set()
    for option in file.options:
        if not optimizer.counts_start(file, preferred, option.id):
            continue
        given = file.start_given(option.id)
        if given is not None and given.at is not None:
            days.add(day_of(given.at, zone))
        for earliest, latest in optimizer.start_bounds(file, option.id) or ():
            days.update(range(day_of(earliest, zone), day_of(latest, zone) + 1))
    if preferred.ends:
        days |= {day + 1 for day in days}
    lengths = {
        abs(on_its_date(zone, moment, fine) - on_its_date(zone, moment, too))
        for day in days
        for moment in (moment_on(day, 0, zone),)
        for too in sides
    }
    return lcm(*lengths) if lengths else max(abs(fine - too) for too in sides)


def _start_degree(
    preferred: StartPreferred, steps: int, moment: int, length: int | None = None
) -> int:
    """What an OPTION that starts at this moment delivers of a preference about the time of
    day that names its times, in its steps, as ``_start_steps`` counts them. For one about
    when it is over, the OPTION takes ``length`` seconds, where somebody knows that."""
    counted = Fraction(preferred.delivers(moment, length)) * steps / 10
    if counted.denominator != 1:
        raise AssertionError("a start delivers part of a step")
    return int(counted)


def _tie_start(preferred: StartPreferred, moment: int, length: int | None = None) -> int | None:
    """How a start comes by a preference about the time of day that names no times, as
    ``optimizer.tie_starts`` counts it for one OPTION, lower first: how far from the best time
    where it names that only, and otherwise the time of day that it reads, as
    ``StartPreferred.clock`` gives it, the later the lower where it prefers later, and the
    earlier where it prefers earlier. For one about when an OPTION is over, the OPTION takes
    ``length`` seconds, and None where nobody knows that."""
    if preferred.later is None:
        return preferred.off(moment)
    clock = preferred.clock(moment, length)
    if clock is None:
        return None
    return -clock if preferred.later else clock


def _counted(file: File, itinerary: Itinerary) -> int:
    """What rules 4 and 5 of "Which ITINERARY is shown" count for a plan, as one number.

    How often PERSONs take part comes first: once for each PERSON in each OPTION, and once
    for each time a PERSON takes a WAY. Then come the OPTIONs that happen. ``_Search`` makes
    the same number least.
    """
    taking_part = sum(len(step.persons) for step in itinerary)
    happening = sum(step.option is not None for step in itinerary)
    return taking_part * (len(file.options) + 1) + happening


def works(
    file: File, world: World, asked: _Asked | None = None, only: reference.Who | None = None
) -> bool:
    """Whether any ITINERARY works in this world. ``asked`` is as ``_Asked`` says.

    With ``only``, whether one with these PERSONs in these OPTIONs, and nobody else, works.
    """
    world = _with_the_ways_that_can_start(file, world)
    if _ruled_out(file, world):
        return False
    if asked is not None and only is None and asked.works_again(file, world):
        return True
    refused: list[_Learned] = []
    while True:
        search = _Search(file, world, plain=True, learned=refused, only=only)
        choice = _plan(search, asked)
        if choice is None:
            return False
        loose = search.counts_less
        if _checked(file, world, choice, any_will_do=True, counts_less=loose) is not None:
            if asked is not None and only is None:
                asked.keep(file, world, choice)
            return True
        refused.append((choice[1], choice[5], search.turned_out, None, frozenset(), (), (), ()))


def _works_again(file: File, world: World, asked: _Asked) -> bool:
    """Whether a choice that ``asked`` kept works in this world, by the rules.

    The solver is not asked. False says only that no choice kept works.
    """
    world = _with_the_ways_that_can_start(file, world)
    return not _ruled_out(file, world) and asked.works_again(file, world)


def _ruled_out(file: File, world: World) -> bool:
    """Whether something rules out every ITINERARY of this world before any search."""
    if _passed_before_buying(file, world):
        return True
    return _locked_twice_at_once(file, world) or _has_to_take_two_apart(file, world)


def can_work(remaining: Remaining, asked: _Asked | None = None) -> bool:
    """Whether any ITINERARY works in some best case of what is left of a FILE.

    The best cases differ only in the pairs that are left open: whether an OPTION SATISFIES a
    WANT that is a must for one PERSON and a must-not for another, or that a limit counts.
    The solver chooses that for each pair, with the plan. So one question takes one model
    at most, however many
    pairs are open. The reference checker then checks the plan in the best case the solver
    chose.

    ``asked`` is as ``_Asked`` says.
    """
    file = remaining.file
    world, open_pairs = reference.best_case_left(remaining)
    world = _with_the_ways_that_can_start(file, world)
    if _passed_before_buying(file, world):
        return False
    if _locked_twice_at_once(file, world) or _has_to_take_two_apart(file, world, open_pairs):
        return False
    refused: list[_Learned] = []
    while True:
        search = _Search(file, world, open_pairs, plain=True, learned=refused)
        choice = _plan(search, asked)
        if choice is None:
            return False
        does = search.turned_out
        chosen = replace(
            world, satisfies=world.satisfies | does, might_satisfy=world.might_satisfy | does
        )
        loose = search.counts_less
        if _checked(file, chosen, choice, any_will_do=True, counts_less=loose) is not None:
            return True
        refused.append((choice[1], choice[5], search.turned_out, None, frozenset(), (), (), ()))


def rank(file: File, plans: int = 3) -> optimizer.Ranked | None:
    """The OPTIMIZER's ranking, or None where no plan works in the worst case.

    It is the ranking that ``optimizer.rank`` finds by trying every plan, found with the
    solver instead: ``_Ranking`` says how. It gives ``plans`` plans in all. The report on the
    plan shown first is the COMPILER's, for the ITINERARY with those PERSONs in those OPTIONs
    and nobody else that "Which ITINERARY is shown" puts first, with the likes that the plan
    keeps as musts, the dislikes it keeps as must-nots and what it spends as the most it
    spends, with the starts that it sets.

    Where the numbers of a FILE do not fit the solver, ``optimizer.rank`` tries every plan.
    It raises ``optimizer.TooLarge`` where there are too many.
    """
    try:
        file = apart_least(file)
        taken = taking_firsts(file)
        if taken is None:
            return None
        return optimizer.with_firsts(_ranked(taken, plans), file, taken)
    except DoesNotFit as unfit:
        try:
            return optimizer.rank(file, plans)
        except optimizer.TooLarge as problem:
            why = f"{unfit}, so the solver cannot rank it, and {problem}"
            raise optimizer.TooLarge(why) from problem


def taking_firsts(file: File) -> File | None:
    """The FILE with each LOCK that lists OPTIONs on the first of them that is still possible,
    as ``answers.firsts_taken`` takes it, with the solver: or None where none is."""
    return answers.taking_firsts(file, can_work)


def _cheapest(
    file: File, world: World, who: reference.Who, mosts: optimizer.Mosts
) -> reference.Spent | None:
    """The least amounts that these PERSONs in these OPTIONs spend within these mosts, one
    scope after another, as ``optimizer._cheapest_within`` finds them. None where nothing
    works within them.

    The model makes them least in turn, and the rules check the choice with what it spends as
    the most. Where they refuse it, it is learned, and the model is asked again.
    """
    file = optimizer.spending(file, mosts)
    world = _with_the_ways_that_can_start(file, world)
    if _passed_before_buying(file, world):
        return None
    refused: list[_Learned] = []
    while True:
        search = _Search(file, world, plain=True, learned=refused, only=who)
        if not search.spend_least():
            return None
        choice = search.any()
        if choice is None:
            raise AssertionError("a model that had an answer has none now")
        limited = optimizer.spending(file, search.spent)
        loose = search.counts_less
        found = _checked(limited, world, choice, any_will_do=True, counts_less=loose)
        if found is not None:
            return search.spent
        refused.append(
            (choice[1], choice[5], search.turned_out, None, frozenset(), search.spent, (), ())
        )


def side_by_side(file: File) -> tuple[optimizer.Supposed, ...]:
    """Each VARIANT with the plan that comes first for it, as ``optimizer.side_by_side``
    finds it by trying every plan, found with the solver instead."""
    return optimizer.side_by_side(file, rank, check, apart_least)


def left_out(file: File, ranked: optimizer.Ranked, jobs: int = 1) -> tuple[optimizer.LeftOut, ...]:
    """What the plan shown first leaves out, with why, as ``optimizer.left_out`` finds it by
    the rules, with each answer found with the solver instead.

    With ``jobs`` above 1, the checks of what it leaves out work in that many processes at
    once, each check in one process, as ``answers.in_processes`` shares them out. What each
    says is the same."""
    return optimizer.left_out(file, ranked, lambda files: answers.in_processes(check, files, jobs))


def repair(file: File, fixes: int = 3) -> optimizer.Repair:
    """The fixes of an INFEASIBLE TRIP that come first, as ``optimizer.repair`` finds them by
    trying every plan, found with the solver instead: it checks each set of PERSONs taken out
    of LOCKs, and ranks the plans of each fix."""
    return optimizer.repair(file, fixes, _works_for_sure, rank, _answer, apart_least)


def weigh(file: File, options: Sequence[str] | None = None) -> measures.Weighed:
    """What each PIN rules out, and what hangs on the ways, as ``optimizer.weigh`` finds them
    by trying every plan, found with the solver instead.

    Each best SCORE starts from the plans that worked for the TRIP, and for each PIN and
    each set of ways weighed before, that the rules accept here too: see ``_Ranking.take``.
    Often the best plan of the TRIP is among them, and the solver only has to show that no
    plan does better. On a fortnight's trip, weighing three OPTIONs took 9.5 s this way and
    16.5 s with each best SCORE asked from nothing.
    """
    worked: dict[optimizer.Plan, _Accepted] = {}
    # A PIN has the TRIP's fewest times apart, as ``apart_least`` says.
    return measures.weigh(
        apart_least(file),
        lambda each: _best_of(each, worked),
        taking_part,
        _taking_firsts_somehow,
        options,
    )


def _taking_firsts_somehow(file: File) -> File | None:
    """``taking_firsts``, or by the rules where the numbers of the FILE do not fit the solver."""
    try:
        return taking_firsts(file)
    except DoesNotFit:
        return answers.taking_firsts(file)


def best_of(file: File) -> Fraction | None:
    """The best SCORE of the TRIP, as ``optimizer.best_of`` finds it by trying every plan,
    found with the solver instead. Where the numbers of a FILE do not fit the solver, it
    tries every plan."""
    return _best_of(file, {})


def _best_of(file: File, worked: dict[optimizer.Plan, _Accepted]) -> Fraction | None:
    """The best SCORE of the TRIP, as ``best_of`` finds it. ``worked`` holds plans that
    worked for another FILE with the same OPTIONs and PERSONs, each with the choice of the
    solver that the rules accepted. Those that the rules accept for this FILE too count as
    found to work before the solver is asked. The plans found to work here are added."""
    try:
        ranking = _Ranking(file)
        if _passed_before_buying(file, ranking.world):
            return None
        if _locked_twice_at_once(file, ranking.world):
            return None
        if _has_to_take_two_apart(file, ranking.world):
            return None
        ranking.take(worked)
        best = ranking.best()
        worked.update(ranking.accepted)
        return best
    except DoesNotFit:
        return optimizer.best_of(file)


def taking_part(file: File) -> frozenset[tuple[str, str]]:
    """Each OPTION and PERSON where some plan that works in the worst case has the PERSON in
    the OPTION, as ``optimizer.taking_part`` finds them by trying every plan.

    The model of the TRIP in its worst case keeps every stay, so that it holds every plan that
    works. It is asked for a plan with a PERSON in an OPTION that no plan found so far has
    them in, and the reference checker checks that plan. Where the rules refuse it, the next
    model leaves it out, as for ``works``. Once there is none, no plan that works has another
    PERSON in another OPTION. Where the numbers of a FILE do not fit the solver, it tries
    every plan.

    The solver decides first whether each such PERSON is in each such OPTION, and tries yes
    first, so a plan it gives has many of them. It is not asked for the plan with the most,
    which it would have to prove. On a fortnight's trip, weighing three OPTIONs asked that
    37 times, at about a second each. The plain questions came to 38, about 50 ms each.
    Without that order, each plain answer had about one more PERSON in an OPTION, and it took
    240 questions.
    """
    world = _with_the_ways_that_can_start(file, reference.worst_case(file))
    if _passed_before_buying(file, world):
        return frozenset()
    if _locked_twice_at_once(file, world) or _has_to_take_two_apart(file, world):
        return frozenset()
    every = frozenset(product(range(len(file.persons)), range(len(file.options))))
    found: set[tuple[int, int]] = set()
    refused: list[_Learned] = []
    try:
        search = _Search(file, world, plain=True, learned=refused, gaining=every)
        while True:
            left = [pair for pair in sorted(every - found) if pair not in search.left_out]
            if not left:
                break
            choice = search.with_one_of(left)
            if choice is None:
                break
            if _checked(file, world, choice, any_will_do=True, counts_less=search.counts_less):
                people = [person.id for person in file.persons]
                found |= {
                    (people.index(person), index)
                    for index, persons in enumerate(choice[0])
                    for person in persons
                }
            else:
                refused.append(
                    (choice[1], choice[5], search.turned_out, None, frozenset(), (), (), ())
                )
                search = _Search(file, world, plain=True, learned=refused, gaining=every)
    except DoesNotFit:
        return optimizer.taking_part(file)
    return frozenset((file.options[index].id, file.persons[number].id) for number, index in found)


def apart_least(file: File) -> File:
    """The FILE with each WANT to be together that somebody likes saying how few times a plan
    of the TRIP that works can have each PERSON who likes it apart, as
    ``optimizer.apart_least`` works it out by trying every plan, found with the solver
    instead. Where the FILE says it already, it is the same FILE.

    For each such PERSON, the model of the TRIP in its worst case is asked for the plan that
    has them apart least. It keeps each stay of theirs, and of each PERSON the WANT names, in
    an OPTION that it counts: coming along can keep them together. The reference checker
    checks that plan. Where the rules refuse it, the next model leaves it out, as for
    ``works``. Where the numbers of a FILE do not fit the solver, it tries every plan.
    """
    if not optimizer.to_work_out(file):
        return file
    try:
        taken = taking_firsts(file.without_variants())
        if taken is None:
            return optimizer.with_fewest(file, optimizer.fewest_of(file, []))
        world = _with_the_ways_that_can_start(taken, reference.worst_case(taken))
        if _ruled_out(taken, world):
            return optimizer.with_fewest(file, optimizer.fewest_of(taken, []))
        found = {
            want.id: tuple(
                (person.id, _apart_least(taken, world, want, number))
                for number, person in enumerate(taken.persons)
                if person.id in want.likes
            )
            for want in taken.wants
            if want.together is not None and want.likes
        }
    except DoesNotFit:
        return optimizer.apart_least(file)
    return optimizer.with_fewest(file, found)


def _apart_least(file: File, world: World, want: Want, number: int) -> int:
    """How few times a plan that works in this world can have the PERSON at this position,
    who likes this WANT to be together, apart from the PERSONs it names, as ``apart_least``
    finds it: 0 where no plan works."""
    together = want.together
    if together is None:
        raise AssertionError("a WANT to be together without what it asks")
    person = file.persons[number].id
    positions = {each.id: place for place, each in enumerate(file.persons)}
    gaining = frozenset(
        (positions[each], index)
        for index, option in enumerate(file.options)
        if optimizer.together_counts(file, together, option.id)
        for each in (person, *together.others(person))
    )
    refused: list[_Learned] = []
    while True:
        search = _Search(file, world, plain=True, learned=refused, gaining=gaining)
        choice = search.least_apart(want, number)
        if choice is None:
            return 0
        loose = search.counts_less
        if _checked(file, world, choice, any_will_do=True, counts_less=loose) is not None:
            return optimizer.apart_in(file, together, choice[0], person)
        refused.append((choice[1], choice[5], search.turned_out, None, frozenset(), (), (), ()))


def _works_for_sure(file: File) -> bool:
    """Whether some ITINERARY of the TRIP works in the worst case, with each LOCK that lists
    OPTIONs on the first that is still possible."""
    try:
        taken = taking_firsts(file)
        if taken is None:
            return False
        return works(taken, reference.worst_case(taken))
    except DoesNotFit:
        taken = answers.taking_firsts(file)
        return taken is not None and reference.any_works(taken, reference.worst_case(taken))


def _answer(file: File) -> Answer:
    """The COMPILER's answer for the TRIP, as soon as it is proved."""
    first = next(reports(file))
    if not isinstance(first, Answer):
        raise AssertionError("a check gave no answer ahead of its Report")
    return first


def _ranked(file: File, plans: int) -> optimizer.Ranked | None:
    """The OPTIMIZER's ranking with the solver, as ``rank`` gives it."""
    ranking = _Ranking(file)
    first = ranking.next_plan([])
    if first is None:
        return None
    listed = [first]
    while len(listed) < plans:
        found = ranking.next_plan([plan for plan, _ in listed])
        if found is None:
            break
        listed.append(found)
    places = [optimizer.placed(file, *plan, behind=behind) for plan, behind in listed]
    raised = tuple(
        optimizer.placed(file, *plan, behind=behind)
        for plan, behind in ranking.raising_the_lowest(first[0])
    )
    (who, keeps, spends, starts, lengths), behind = first
    rival = ranking.first_rival(first[0], behind) if behind > 0 else None
    # The plan is one of the TRIP's, so its report is on the TRIP alone. Where it sets a
    # start, the TRIP still states the window: the plan's ITINERARY starts then. Where it
    # sets a length, the TRIP still states the range: the ITINERARY takes that length.
    kept = optimizer.spending(optimizer.keeping(file, keeps), spends).without_variants()

    def at_its_starts(file: File, world: World) -> tuple[File, World]:
        return optimizer.setting(file, world, starts, lengths)

    try:
        report = answers.check(
            kept,
            shown=lambda file, world: shown(*at_its_starts(file, world), only=who),
            works=lambda file, world: works(*at_its_starts(file, world), only=who),
            can_work=_Asking().can_work,
        )
    except DoesNotFit:
        report = answers.check(
            kept,
            shown=lambda file, world: reference.first_shown_with(who)(*at_its_starts(file, world)),
            works=lambda file, world: reference.works_with(*at_its_starts(file, world), who),
        )
    best = ranking.best()
    if best is None:
        raise AssertionError("the plan shown first is gone")
    found = ranking.unknowns(best)
    # The only plan that works and holds nothing needless, where no other one is found.
    alone = len(listed) == 1 and (plans > 1 or ranking.next_plan([first[0]]) is None)
    return optimizer.shown_first(
        file, report, places[0], rival, tuple(places[1:]), raised, best, found, alone
    )


class _Solving(optimizer.Trying):
    """How the plans of one choice of who takes part are tried with the solver, as
    ``optimizer.Trying`` tries them by the rules: whether such a plan works, what it spends at
    least and which ITINERARY is shown for it. Where the numbers of a FILE do not fit the
    solver, the rules say. ``_Ranking`` learns the plans of such a choice so, as
    ``optimizer.plans_of`` finds them.

    The plans of one choice ask the same question of one FILE more than once, so it remembers
    what it found of the last FILEs that it was asked about, with the world and the choice.
    Some ITINERARY works just where one is shown, so each question answers the other where
    it can."""

    def __init__(self, file: File, world: World) -> None:
        super().__init__(file)
        self.world = world
        self.found_works: list[tuple[File, World, reference.Who, bool]] = []
        self.found_shown: list[tuple[File, World, reference.Who, Itinerary | None]] = []

    def works(self, file: File, world: World, who: reference.Who) -> bool:
        found = _found(self.found_works, file, world, who)
        if found is not None:
            return found[0]
        itinerary = _found(self.found_shown, file, world, who)
        if itinerary is not None:
            return itinerary[0] is not None
        answer = self._works(file, world, who)
        _remember(self.found_works, file, world, who, answer)
        return answer

    def _works(self, file: File, world: World, who: reference.Who) -> bool:
        try:
            return works(file, world, only=who)
        except DoesNotFit:
            return super().works(file, world, who)

    def cheapest(
        self, file: File, world: World, who: reference.Who, mosts: optimizer.Mosts
    ) -> reference.Spent | None:
        try:
            return _cheapest(file, world, who, mosts)
        except DoesNotFit:
            return super().cheapest(file, world, who, mosts)

    def shown(self, file: File, world: World, who: reference.Who) -> Itinerary | None:
        found = _found(self.found_shown, file, world, who)
        if found is not None:
            return found[0]
        works_already = _found(self.found_works, file, world, who)
        if works_already is not None and not works_already[0]:
            return None
        try:
            answer = shown(file, world, only=who, works_already=works_already is not None)
        except DoesNotFit:
            answer = super().shown(file, world, who)
        _remember(self.found_shown, file, world, who, answer)
        return answer


# How many of the last FILEs asked about ``_Solving`` remembers for each kind of question.
_REMEMBERED = 16


def _found[T](
    found: list[tuple[File, World, reference.Who, T]], file: File, world: World, who: reference.Who
) -> tuple[T] | None:
    """What was found of a FILE and a world the same as these, with the same choice, where
    it is remembered."""
    for asked, there, chosen, answer in found:
        if (
            chosen == who
            and (there is world or there == world)
            and (asked is file or asked == file)
        ):
            return (answer,)
    return None


def _remember[T](
    found: list[tuple[File, World, reference.Who, T]],
    file: File,
    world: World,
    who: reference.Who,
    answer: T,
) -> None:
    """Remember what was found of this FILE, world and choice first, in place of the one asked
    about least lately."""
    found[:] = [(file, world, who, answer), *found[: _REMEMBERED - 1]]


type _Scores = list[list[int]]  # each PERSON's SCORE at each corner of their weights, in the model
type _Exact = list[list[Fraction]]  # each PERSON's SCORE at each corner of their weights
# The model of the plans that ``_Ranking.highest_first`` looks through, without these plans,
# with the total under the middle weights that it counts for each.
type _Build = Callable[[Sequence[optimizer.Plan]], tuple[_Search, cp_model.LinearExprT]]
# More seconds than a TRIP can count up in all: a bound for an amount of time in the model.
_LONGEST = 2**40
# Half a millionth of a point. A worst shortfall or a total comes to the millionth that is
# less than this from it, or at this from it, to the even millionth.
_HALF = Fraction(1, 2_000_000)


class _Ranking:
    """The search for the plans that the OPTIMIZER ranks, with the solver.

    The plan shown first is the one whose worst shortfall is smallest, to the millionth: the
    most that another plan that works can beat it by, over every set of weights that agrees
    with everybody. Of two with the same, the one with the higher total under the middle
    weights, to the millionth, comes first, and of two with the same total too, the one that
    "plan order" puts first. Two questions find it, put in turn to the COMPILER's model of the
    TRIP in its worst case:

    - The rival of a plan: the plan that beats it by the most. That most is the plan's worst
      shortfall, and it is no less than the smallest worst shortfall.
    - The candidate: the plan whose worst shortfall against the rivals found so far is
      smallest. That shortfall is no more than its worst shortfall against every plan.

    Each rival found is kept, and the candidate is asked for again, from the plans not asked
    about yet. Once no such plan can come to a smaller worst shortfall than one already found,
    that is the smallest there is. Then the plan with the highest total, and of those the first
    in plan order, whose worst shortfall comes to that is asked for. It is the constraint
    generation of Boutilier, Patrascu, Poupart and Schuurmans (2006), for choosing by the least
    worst-case regret when the weights are only partly known.

    The plans ranked next are found the same way, with the plans already ranked left out of
    the model. Each worst shortfall is still against every plan that works, so the rivals
    are asked about every plan. Each plan that raises the lowest SCORE is the one with the
    highest total, and of those the first in plan order, of the plans whose SCOREs under the
    middle weights are all above the lowest SCORE so far, as for the rival.

    The rules rank the plans that work and hold nothing needless. Where no starts are set,
    a plan with a needless stay has a smaller plan that works and gives no PERSON a lower
    SCORE under any set of weights. That smaller plan beats every plan by at least as much,
    and is beaten by no plan by more. Its total
    under the middle weights is no lower, and it comes first in plan order: fewer PERSONs
    take part in it. So the rival and the candidate are asked about every plan that works,
    and only a plan found to rank is checked for something needless. Where it holds
    something, it is left out, and the next is asked for.

    A plan also says which likes and dislikes of WANTs about the whole ITINERARY it keeps,
    and the model chooses that too: where it keeps a like, the WANT is a must for that
    PERSON, and where it keeps a dislike, a must-not. A plan that could keep one more is not
    ranked. The plan with the same PERSONs that keeps it
    too is beaten by no plan by more, beats every plan by at least as much, has no lower
    total, and comes first in plan order. So a plan that keeps fewer than it could is left out
    in the same way.

    A plan also says what it spends in the scope of each WANT to spend less, and the model
    adds that up from the purchases it chooses. A plan with the same PERSONs that keeps no
    less and spends no more anywhere is beaten by no plan by more, and so on, as for a like:
    so a plan that spends more than it has to is left out in the same way. What a plan
    delivers of such a WANT is counted in steps of money: each amount that a plan can
    spend there, and the amounts that are fine and too much, are whole numbers of one
    step. A plan delivers as many steps as what it spends is below too much, up to the
    steps from too much down to fine, and none where nobody knows what it spends.

    The model leaves out each stay that gains a PERSON nothing, as ``_choose_who_takes_part``
    says. Here a stay can also deliver a WANT or change the lengths of other visits. Where
    plans set starts too, taking a stay out can keep a start that the smaller plans never
    try. Check such plans before counting them even as rivals, as
    ``_take_nothing_for_nothing`` says.

    Each SCORE is a whole number in the model. A SCORE at a corner of the weights gives each
    WANT its size there, times its DEGREE OF SATISFACTION out of 10, or for a must-not or a
    dislike, 10 less that. In the model, each size counts ``scale`` / 100 times over, and each
    DEGREE OF SATISFACTION out of 1 instead of 10, so a SCORE is ``per_point`` = ``scale`` / 10
    times as large. A must-not or a dislike counts as its whole weight, which ``clear`` holds,
    less its weight times what is delivered. The model counts what a WANT for each day
    delivers on each of its days, so there each size is shared among those days. Under the
    middle weights, each size is the mean of the sizes at the corners.

    ``scale`` is the least number that makes each of those shares a whole number, where every
    SCORE then fits within the numbers that the solver counts with. Otherwise it is the
    largest number that fits, and each share is rounded to a whole number. Then a PERSON's
    SCORE in the model can be off by ``error``: half a unit for each DEGREE OF SATISFACTION
    that each of their WANTs can deliver on each of its days. So the model finds the plans
    that might be the one asked for, and each plan it finds is checked in fractions: its
    SCOREs, its worst shortfall, its total, and whether it leaves anybody far behind. An
    amount of the model comes to a millionth for sure where every amount within its error
    comes to that millionth. Where one does not, the plan is checked in fractions, and the
    model is asked whether another plan comes beyond that millionth.

    Each choice that the solver makes is checked by the rules, as for ``works``. Where a plan
    sets when OPTIONs start, the model learns the starts of each choice of who takes part as
    it meets them: see ``_set_starts``. Where a plan counts how long an OPTION takes as it
    takes it, the model learns the plans of each such choice in the same way: see
    ``_set_lengths``.
    """

    def __init__(self, file: File) -> None:
        # Each WANT to be together that somebody likes says how few times a plan can have
        # them apart: see ``apart_least``.
        file = apart_least(file)
        self.file = file
        self.world = _with_the_ways_that_can_start(file, reference.worst_case(file))
        # For each OPTION, by position, whose length a plan can count as it takes it, as
        # ``optimizer.measured`` says: the PERSONs, by position, who like a preference that
        # reads how long it takes, those who like one that sets it, and whether a WANT that
        # is a must might have a plan take it longer than its shortest value. See
        # ``_set_lengths``.
        self.reading: dict[int, tuple[list[int], list[int], bool]] = {}
        for index, option in enumerate(file.options):
            terms = self.world.terms[option.id]
            if terms.chosen is None:
                continue
            readers = [
                number
                for number, person in enumerate(file.persons)
                if optimizer.reads_length(file, option.id, (person.id,))
            ]
            setters = [
                number
                for number, person in enumerate(file.persons)
                if optimizer.sets_length(file, option.id, (person.id,))
            ]
            if readers and (terms.stretch is not None or setters):
                self.reading[index] = (readers, setters, terms.stretch is not None)
        # The WANTs that read how long such an OPTION takes: a WANT for more time or for less
        # that counts it, or a preference about when it is over. A WANT reads it too where it
        # would count it with a FACT that nobody has stated, as ``optimizer.supposable`` gives
        # them: see ``_facts_that_could_raise``.
        self.length_read = {
            want.id
            for want in file.wants
            for index in self.reading
            if optimizer.reads_how_long(file, want, file.options[index].id)
        }
        reading = {file.options[index].id for index in self.reading}
        for option, of, degree in optimizer.supposable(file) if reading else ():
            if option in reading:
                supposed = optimizer.supposing(file, option, of, degree)
                self.length_read |= {
                    want.id
                    for want in supposed.wants
                    if optimizer.reads_how_long(supposed, want, option)
                }
        # For each choice of who takes part whose plans count the lengths that they take, once
        # a choice of the solver has it: its plans, as ``optimizer.plans_that_work`` gives
        # them, none where it does not work. And for such a choice with some starts set, the
        # plans at those starts. See ``_set_lengths``.
        self.length_sets: dict[reference.Who, list[optimizer.Plan]] = {}
        # The world of the model. Where a preference sets how long an OPTION takes, the plan
        # that sets it takes it so long, and the solver times the plan's steps with that
        # length. So the model has a length that the solver chooses for such an OPTION, as
        # for one that a must might have a plan take longer, which a plan pins: see
        # ``_set_lengths``.
        self.model_world = self.world
        set_here = [
            file.options[index].id
            for index, (_, setters, stretched) in self.reading.items()
            if setters and not stretched
        ]
        if set_here:
            reached, terms = optimizer.reaching(file).terms, dict(self.world.terms)
            for option in set_here:
                terms[option] = replace(terms[option], stretch=reached[option].stretch)
            self.model_world = replace(self.world, terms=terms)
        self.plans_at: dict[tuple[reference.Who, optimizer.Starts], list[optimizer.Plan]] = {}
        self.solving: _Solving | None = None
        # What each such plan delivers of each WANT that reads how long an OPTION takes, in
        # the model's counts, with each FACT supposed, and how it comes by each WANT that
        # names no counts or times, as plan order counts them.
        self.planned_steps: dict[
            tuple[optimizer.Plan, tuple[str, str, int] | None], dict[tuple[int, str], int]
        ] = {}
        self.planned_ties: dict[
            optimizer.Plan,
            tuple[list[tuple[bool | None, int | None]], list[tuple[int, int]]],
        ] = {}
        self.holders = optimizer.holders(file)
        # The likes and dislikes of WANTs about the whole ITINERARY, which a plan may keep.
        self.liked = optimizer.whole_preferences(file)
        # For each PERSON, the sizes of the weights at each corner of the sets that agree with
        # them, and of the middle weights: the mean of the corners.
        self.sizes = [weights.corners_of(holder) for holder in self.holders]
        middles = [
            {
                want: sum((each[want] for each in corners), Fraction(0)) / len(corners)
                for want in corners[0]
            }
            if corners
            else {}
            for corners in self.sizes
        ]
        # For each WANT for each day, how many days it has, where it has any. What a plan
        # delivers of it is the sum of what it delivers on each day, over that many.
        self.days = {
            want.id: file.days(want.id).count
            for want in file.wants
            if want.each_day is not None and file.days(want.id).count
        }
        # For each WANT to spend less, how many steps there are from what is too much down to
        # what is fine, and how much money one step is: the most that divides both, what each
        # BOOKING paid and the price of each OFFER, each as it counts in the WANT's scope.
        self.steps: dict[str, tuple[int, int]] = {}
        for want in file.spending:
            spends = want.spends
            if spends is None or spends.fine is None or spends.too_much is None:
                continue
            amounts = [spends.fine, spends.too_much]
            amounts += [
                reference.payments(spends, fact) or 0
                for fact in file.facts
                if isinstance(fact, Booking)
            ]
            amounts += [
                reference.price_of(spends, fact) or 0
                for fact in file.facts
                if isinstance(fact, Offer)
            ]
            if max(amounts) >= 2**62:
                raise DoesNotFit("the amounts of this TRIP are too large to add up")
            step = gcd(*amounts)
            self.steps[want.id] = ((spends.too_much - spends.fine) // step, step)
        # For each WANT that counts and names its counts, how many steps there are from what
        # is too few or too many to what is fine: one for each OPTION more or fewer. Of a WANT
        # for more time or for less, a step is the most time that divides both and how long
        # each OPTION that it counts takes, and ``count_step`` holds it, in seconds. Where a
        # plan can count an OPTION as it takes it, that can be any number of seconds, and a
        # step is a second.
        self.count_steps: dict[str, int] = {}
        self.count_step: dict[str, int] = {}
        # For each WANT that counts for each day and has days, how many: what a plan delivers of
        # it is the sum over them of what it delivers on each, over that many.
        self.count_days = {
            want.id: count
            for want in file.wants
            if want.counts is not None
            and want.counts.stretch is not None
            and (count := file.days_of_stretch(want.counts.stretch).count)
        }
        # Near a count, each of its two sides has as many steps as it is from the best count
        # to too few or too many.
        for want in file.wants:
            counts = want.counts
            if counts is None or not counts.named or _asks_nothing(file, counts):
                continue
            step = 1
            side = counts.sides[0]
            if side.fine is None or side.too is None:
                raise AssertionError("a WANT that names its counts names them on each side")
            if counts.time:
                # Of the OPTIONs that it counts, and those that it would count with a FACT that
                # nobody has stated, as ``unknowns`` supposes them.
                lengths = [
                    length
                    for index in {*_counted_options(file, counts), *_hoped_options(file, counts)}
                    if (length := _weight(file, counts, index)) is not None
                ]
                step = 1 if want.id in self.length_read else gcd(side.fine, side.too, *lengths)
            self.count_steps[want.id] = abs(side.fine - side.too) // step
            self.count_step[want.id] = step
        # For each preference about the time of day that names its times, how many steps there
        # are from what is too early or too late to what is fine: a step is a second, or less
        # where the clocks move between those times on some date, as ``_start_steps`` says.
        self.start_steps = {
            want.id: _start_steps(file, want.starts_preferred)
            for want in file.wants
            if want.starts_preferred is not None and want.starts_preferred.named
        }
        # For each PERSON, by position, who likes a WANT to be together that names somebody
        # besides them, how many PERSONs it names besides them: each time apart more than the
        # fewest takes that share of what it delivers, as ``optimizer.by_apart`` says. And for
        # each such WANT, how many steps there are from nothing to 10: the least number that
        # each of those shares is a whole number of.
        self.named_besides: dict[tuple[int, str], int] = {}
        for want in file.wants:
            if want.together is None:
                continue
            for number, holder in enumerate(self.holders):
                liked = holder.signs.get(want.id, 0) > 0 and holder.person in want.likes
                if liked and (named := len(want.together.others(holder.person))):
                    self.named_besides[number, want.id] = named
        self.together_steps = {
            want: lcm(*(named for (_, each), named in self.named_besides.items() if each == want))
            for want in {each for _, each in self.named_besides}
        }
        shares = [
            size / 100 / self._per(want)
            for corners, middle in zip(self.sizes, middles, strict=True)
            for sizes in (*corners, middle)
            for want, size in sizes.items()
        ]
        persons = max(len(self.holders), 1)
        least = lcm(*(share.denominator for share in shares))
        # Twenty times ``scale`` is the most that one PERSON's SCORE can differ by in the
        # model, and a twentieth more leaves room for what rounding adds.
        self.scale = (
            least if 21 * least * persons < _LARGEST_SCORE else _LARGEST_SCORE // (21 * persons)
        )
        self.per_point = Fraction(self.scale, 10)
        exact = all((share * self.scale).denominator == 1 for share in shares)
        # For each PERSON, at each corner of their weights, what each DEGREE OF SATISFACTION
        # of each WANT counts for, and what their must-nots and dislikes count for where
        # nothing of them is delivered. Then the same under the middle weights.
        self.corners: list[list[dict[str, int]]] = []
        self.clear: list[list[int]] = []
        self.middle: list[dict[str, int]] = []
        self.middle_clear: list[int] = []
        # For each PERSON, the most that their SCORE in the model can be off by.
        self.error: list[int] = []
        for holder, corners, middle in zip(self.holders, self.sizes, middles, strict=True):
            counted = [self._shares(holder, sizes) for sizes in corners]
            self.corners.append([each for each, _ in counted])
            self.clear.append([each for _, each in counted])
            each, clear = self._shares(holder, middle)
            self.middle.append(each)
            self.middle_clear.append(clear)
            off = ceil(5 * sum((self._per(want) for want in holder.signs), Fraction(0)))
            self.error.append(0 if exact or not corners else off)
        # The most that one plan can beat another by in the model, and that its total under
        # the middle weights can be off by.
        self.ahead_error = 2 * sum(self.error)
        self.total_error = sum(self.error)
        self.most = 20 * self.scale + 2 * max(self.error, default=0)
        # For each PERSON and each WANT they hold, what a plan delivers to them, as
        # ``optimizer.delivered`` counts it: the same amount whatever the plan, or the
        # DEGREE OF SATISFACTION that each OPTION delivers, by position, where it is not 0.
        self.delivers: dict[tuple[int, str], int | list[tuple[int, int]]] = {}
        # For each PERSON, each WANT that counts that they like and each of its sides, whether
        # it prefers more, the OPTIONs that it counts for them, by position, as
        # ``optimizer.counted`` counts them, where they take part.
        self.counting: dict[tuple[int, str, bool], list[int]] = {}
        # Each PERSON and OPTION that a WANT that prefers more counts for them: taking part
        # raises what it delivers, though the OPTION delivers nothing more of another WANT.
        self.counted_more: set[tuple[int, int]] = set()
        gaining: set[tuple[int, int]] = set()
        for number, holder in enumerate(self.holders):
            for want in file.wants:
                sign = holder.signs.get(want.id, 0)
                if not sign:
                    continue
                if want.spends is not None:
                    # A WANT to spend less delivers what the plan spends: the model says so.
                    self.delivers[number, want.id] = 0
                    continue
                if want.counts is not None and _asks_nothing(file, want.counts):
                    # A WANT that counts for each day, none of whose days lies within the TRIP,
                    # asks nothing.
                    self.delivers[number, want.id] = 10
                    continue
                if want.counts is not None:
                    # A WANT that counts delivers by how many OPTIONs it counts: the model says
                    # so. Taking part in what its side that prefers more counts raises it.
                    self.delivers[number, want.id] = 0
                    for side in want.counts.sides:
                        more = bool(side.more)
                        counted = _counted_options(file, side)
                        self.counting[number, want.id, more] = counted
                        if more:
                            self.counted_more |= {(number, index) for index in counted}
                            gaining |= {(number, index) for index in counted}
                    continue
                if want.starts_preferred is not None:
                    # A preference about the time of day delivers by when the OPTIONs it
                    # counts start: the model says so.
                    self.delivers[number, want.id] = 0
                    continue
                if want.together is not None:
                    # A like of a WANT to be together delivers by how many times the plan has
                    # them apart: the model says so. Where it names nobody besides them, it
                    # delivers 10, all of its steps, and so does a must in every plan that
                    # works. A must-not delivers nothing.
                    named = (number, want.id) in self.named_besides
                    whole = int(10 * self._per(want.id)) if sign > 0 else 0
                    self.delivers[number, want.id] = 0 if named else whole
                    continue
                if not want.delivered:
                    # A like or a dislike of a WANT about the whole ITINERARY delivers what
                    # the plan keeps of it: the model says so.
                    self.delivers[number, want.id] = 10 if sign > 0 else 0
                    continue
                if want.each_day is not None and want.id not in self.days:
                    # A WANT for each day with none of its days in the TRIP asks nothing.
                    self.delivers[number, want.id] = 10 if sign > 0 else 0
                    continue
                unknown = 0 if sign > 0 or file.complete_for(want.id) is not None else 10
                options: list[tuple[int, int]] = []
                on = file.days(want.id).on if want.each_day is not None else None
                for index, option in enumerate(file.options):
                    if on is not None and option.id not in on:
                        continue  # it counts on none of the WANT's days
                    stated = file.satisfies(option.id, want.id)
                    degree = unknown if stated is None else stated.degree
                    if degree:
                        options.append((index, degree))
                        if sign > 0:
                            gaining.add((number, index))
                self.delivers[number, want.id] = options
        # A WANT that counts, prefers more or a count near its best, and names no counts weighs
        # nothing, but a stay that it counts for a PERSON who likes it raises how many it
        # counts, and that breaks ties.
        for want in file.wants:
            counts = want.counts
            if counts is None or counts.named or counts.more is False:
                continue
            counted = _counted_options(file, counts.sides[0])
            for number, person in enumerate(file.persons):
                if person.id in want.likes:
                    self.counted_more |= {(number, index) for index in counted}
                    gaining |= {(number, index) for index in counted}
        # A like of a WANT to be together weighs nothing too, but where the PERSON who likes it,
        # or one of the PERSONs it names, takes part in an OPTION that it counts, another
        # coming along has them apart fewer times, and that breaks ties.
        positions = {person.id: number for number, person in enumerate(file.persons)}
        # Each PERSON and OPTION where taking part can split fewer, as above.
        self.joining_up: set[tuple[int, int]] = set()
        for want in file.wants:
            together = want.together
            if together is None or not want.likes:
                continue
            counted = [
                index
                for index, option in enumerate(file.options)
                if optimizer.together_counts(file, together, option.id)
            ]
            for person in want.likes:
                for each in (person, *together.others(person)):
                    self.joining_up |= {(positions[each], index) for index in counted}
        gaining |= self.joining_up
        # A stay can change which lengths the plans try even for another PERSON.
        self.limiting = self._could_limit_lengths()
        gaining.update(product(range(len(file.persons)), self.limiting))
        self.gaining = frozenset(gaining)
        self.needless_at_starts: dict[optimizer.Plan, bool] = {}
        # For each WANT for each day, the day on which each OPTION counts, by position.
        self.on_day = {
            want: {
                index: day
                for index, option in enumerate(file.options)
                if (day := file.days(want).on.get(option.id)) is not None
            }
            for want in self.days
        }
        self.learned: list[_Learned] = []
        # The rivals found so far: each PERSON's SCOREs in the model for each plan that beat
        # some plan.
        self.rivals: list[_Scores] = []
        # For each choice of who takes part that works, with the starts that a plan with it
        # sets, what it can keep at most, as ``optimizer.most_kept`` gives it, once that is
        # worked out.
        self.maximal: dict[tuple[reference.Who, optimizer.Starts], list[optimizer.Keeps]] = {}
        # For each choice of who takes part that works, with the starts that a plan with it
        # sets, what its plans that hold nothing needless keep and spend, as
        # ``optimizer.kept_and_spent`` gives them, once that is worked out.
        self.frontiers: dict[
            tuple[reference.Who, optimizer.Starts], list[tuple[optimizer.Keeps, reference.Spent]]
        ] = {}
        # Where what a plan spends delivers nothing of any WANT: each choice of who takes part,
        # with the likes and dislikes kept and the starts set, whose plans hold something
        # needless by what they deliver, whatever they spend, once a plan of it is found to.
        # See ``_needless`` and ``_leave_out``.
        self.needless_whatever_spent: set[
            tuple[reference.Who, frozenset[tuple[str, str]], optimizer.Starts]
        ] = set()
        # For each choice of who takes part whose plans set starts, once a choice of the
        # solver has it: the starts that its plans set, as ``optimizer.start_plans`` gives
        # them, none where it does not work. See ``_set_starts``.
        self.start_sets: dict[reference.Who, list[optimizer.Starts]] = {}
        # For each plan asked about, its SCOREs in the model and in fractions, and for each
        # plan that works, its worst shortfall to the millionth and a plan that beats it by
        # that much.
        self.scores: dict[optimizer.Plan, tuple[_Scores, _Exact]] = {}
        self.shortfalls: dict[optimizer.Plan, tuple[Fraction, optimizer.Plan]] = {}
        # Each plan that the rules accepted, in the order found, and for each the choice of
        # the solver and the WAYs of the FILE and the world it was accepted in: see ``take``.
        self.working: dict[optimizer.Plan, None] = {}
        self.accepted: dict[optimizer.Plan, _Accepted] = {}

    def _per(self, want: str) -> Fraction:
        """How many of the model's counts of a WANT one DEGREE OF SATISFACTION of what a plan
        delivers of it makes: one for each of its days, for a WANT for each day, and a tenth
        of its steps for a WANT to spend less, that counts, that prefers a time of day or to
        be together."""
        if want in self.together_steps:
            return Fraction(self.together_steps[want], 10)
        if want in self.steps:
            return Fraction(self.steps[want][0], 10)
        if want in self.count_steps:
            return Fraction(self.count_steps[want] * self.count_days.get(want, 1), 10)
        if want in self.start_steps:
            return Fraction(self.start_steps[want], 10)
        return Fraction(self.days.get(want, 1))

    def _shares(
        self, holder: weights.Holder, sizes: Mapping[str, Fraction]
    ) -> tuple[dict[str, int], int]:
        """Under these sizes of weights, what each DEGREE OF SATISFACTION that a plan delivers
        of each WANT counts for in the model, and what the PERSON's must-nots and dislikes
        count for where nothing of them is delivered."""
        shares: dict[str, int] = {}
        clear = 0
        for want, size in sizes.items():
            if not size:
                continue
            days = self.days.get(want, 1)
            share = round(holder.signs[want] * size * self.scale / 100 / self._per(want))
            shares[want] = share
            if holder.signs[want] < 0:
                clear -= share * 10 * days
        return shares, clear

    def next_plan(self, shown: Sequence[optimizer.Plan]) -> tuple[optimizer.Plan, Fraction] | None:
        """The first plan in the ranking that is not one of ``shown``, with its worst
        shortfall to the millionth, or None where there is none.

        It holds nothing needless. Each plan's worst shortfall is against every plan that
        works.
        """
        file, world = self.file, self.world
        if _passed_before_buying(file, world):
            return None
        if _locked_twice_at_once(file, world) or _has_to_take_two_apart(file, world):
            return None
        # The plans that cannot be the one asked for: those shown, and those that hold
        # something needless.
        left_out = list(shown)
        while True:
            least = self._least_shortfall(left_out)
            if least is None:
                return None
            needless: list[optimizer.Plan] = []
            plan = self._first_within(least, left_out, needless)
            if plan is not None:
                return plan, least
            if not needless:
                raise AssertionError("no plan comes to the least worst shortfall")
            left_out += needless

    def raising_the_lowest(self, first: optimizer.Plan) -> list[tuple[optimizer.Plan, Fraction]]:
        """The plans that raise the lowest SCORE, from the plan shown first, ``first``, as
        ``optimizer.raising_the_lowest`` lists them, each with its worst shortfall.

        For each, the model holds the SCORE under the middle weights of each PERSON who holds a
        WANT above the lowest SCORE so far, give or take its error, and is asked for the plan
        with the highest total, and of those the first in plan order, whose lowest SCORE is
        above it in fractions, to the millionth, and which holds nothing needless.
        """
        # Only the PERSONs who hold a WANT, not at 0, count, and only where two or more do.
        if sum(1 for corners in self.corners if corners) < 2:
            return []

        def lowest(plan: optimizer.Plan) -> Fraction:
            return to_the_millionth(min(self._middle(plan).values()))

        def above(low: Fraction) -> optimizer.Plan | None:
            def build(without: Sequence[optimizer.Plan]) -> tuple[_Search, cp_model.LinearExprT]:
                search, _, middle = self._model(without)
                # A SCORE that comes to more than ``low``, to the millionth, is at least this
                # much in the model.
                for number, score in middle.items():
                    least = ceil(self.per_point * (low + _HALF) - self.error[number])
                    search.model.add(score >= least)
                return search, sum(middle.values())

            def raises(plan: optimizer.Plan) -> bool:
                return lowest(plan) > low and not self._needless(plan)

            return self._highest_first(build, raises)

        found: list[optimizer.Plan] = []
        candidate = above(lowest(first))
        while candidate is not None:
            after = above(lowest(candidate))
            if after is None or to_the_millionth(self._total(after)) != to_the_millionth(
                self._total(candidate)
            ):
                found.append(candidate)
            candidate = after
        return [(plan, self._shortfall(plan)[0]) for plan in found]

    def first_rival(self, plan: optimizer.Plan, behind: Fraction) -> optimizer.Plan:
        """Of the plans that beat this plan by ``behind``, its worst shortfall, to the
        millionth, the one with the highest total under the middle weights, to the
        millionth, and of those the first in plan order."""
        theirs = self._scored(plan)[0]
        # A plan that beats it by that much, to the millionth, beats it in the model by this
        # much at least.
        low = ceil(self.per_point * (behind - _HALF) - self.ahead_error)

        def build(without: Sequence[optimizer.Plan]) -> tuple[_Search, cp_model.LinearExprT]:
            search, sums, middle = self._model(without)
            search.model.add(sum(self._ahead(search, sums, theirs)) >= low)
            return search, sum(middle.values())

        def beats(other: optimizer.Plan) -> bool:
            return to_the_millionth(self._beats(plan, other)) == behind

        found = self._highest_first(build, beats)
        if found is None:
            raise AssertionError("the plan that beats the plan shown first is gone")
        return found

    def _plan(self, search: _Search, choice: _Choice) -> optimizer.Plan:
        """The plan of a choice of the solver that the rules accepted: who takes part, the
        WANTs it keeps, what it spends in the scope of each WANT to spend less, and the starts
        it sets. It is kept among the plans that work."""
        kept = tuple(pair for pair in self.liked if pair in search.kept)
        plan: optimizer.Plan = choice[0], kept, search.spent, search.started, ()
        if search.plan is not None:
            # A plan that counts how long an OPTION takes: one of those learned.
            plan = search.plan
        self.working[plan] = None
        self.accepted.setdefault(plan, (choice, self.file.ways, _ways(self.world)))
        return plan

    def take(self, worked: Mapping[optimizer.Plan, _Accepted]) -> None:
        """Count among the plans that work each of these that the rules accept for this
        FILE: with the same PERSONs in the same OPTIONs, in the same orders, with the WANTs
        it keeps as musts, and spending no more than it spends in the scope of each WANT to
        spend less. Where the FILE and the world have the same WAYs as where it was
        accepted, the WAYs the solver chose are tried first. Then any WAYs are."""
        ways, theirs = self.file.ways, _ways(self.world)
        for plan, (choice, listed, taken) in worked.items():
            if plan in self.working:
                continue
            starts = plan[3]
            # A plan of another FILE sets starts of its own: it is one of this FILE's plans
            # only where it sets the starts that a plan with its PERSONs sets here. A plan
            # that counts how long an OPTION takes is not tried: the lengths of such plans are
            # learned only as the model meets them.
            if plan[4] or self._measuring(plan[0]):
                continue
            if starts and starts not in self._start_plans(plan[0]):
                continue
            file = optimizer.spending(optimizer.keeping(self.file, plan[1]), plan[2])
            file, world = optimizer.setting(file, self.world, starts)
            who, orders, by, falls, in_order, empty = choice
            found = None
            if by is not None and (listed, taken) == (ways, theirs):
                found = reference.scheduled(
                    file, world, who, orders, by, None, falls, True, in_order, empty
                )
            if found is None:
                found = reference.scheduled(
                    file, world, who, orders, None, None, None, True, None, empty
                )
            if found is not None:
                self.working[plan] = None
                self.accepted[plan] = (choice, ways, theirs)

    def _comes_to(self, amount: int) -> Fraction:
        """The millionth of a point that this amount of the model comes to."""
        return to_the_millionth(Fraction(amount) / self.per_point)

    def _least_shortfall(self, left_out: list[optimizer.Plan]) -> Fraction | None:
        """The smallest worst shortfall, to the millionth, of a plan that is not left out,
        or None where there is no such plan.

        It can be the worst shortfall of a plan that holds something needless.
        """
        least: Fraction | None = None
        # The candidates whose worst shortfall is known.
        asked: list[optimizer.Plan] = []
        while True:
            found = self._candidate(left_out, asked)
            if found is None:
                return least
            plan, bound = found
            behind, rival = self._shortfall(plan)
            least = behind if least is None else min(least, behind)
            # Each plan not asked about yet comes to this much at least.
            if max(self._comes_to(bound - self.ahead_error), Fraction(0)) >= least:
                return least
            self._keep_rival(rival)
            asked.append(plan)

    def _keep_rival(self, rival: optimizer.Plan) -> None:
        """Keep a plan as a rival, for every candidate asked for from now on."""
        scores = self._scored(rival)[0]
        if scores not in self.rivals:
            self.rivals.append(scores)

    def _shortfall(self, plan: optimizer.Plan) -> tuple[Fraction, optimizer.Plan]:
        """The worst shortfall of a plan that works, to the millionth, and a plan that beats
        it by that much: the plan itself where no plan beats it.

        The plans found to work so far are checked first, in fractions. The model is asked
        for the plan that beats it by more than the most of those, to the millionth, without
        them, and each plan found is checked in fractions. Where the model's most is too close
        to the edge of a millionth to say which millionth the worst shortfall comes to, it is
        asked again for a plan beyond the edge, without the plans already checked.

        Asked from nothing, the solver finds better and better plans one after another, and
        the best comes last: on a Japan drive call, two such questions took 5 s each, through
        nine and twelve plans. Where a plan found to work so far beats the plan by as much as
        any, the model only has to show that none beats it by more.
        """
        if plan in self.shortfalls:
            return self.shortfalls[plan]
        theirs = self._scored(plan)[0]
        most, rival = Fraction(0), plan
        asked = [plan]
        # The plans found to work so far beat it by this much, and are not asked for again.
        for other in self.working:
            if other != plan:
                beats = self._beats(plan, other)
                if beats > most:
                    most, rival = beats, other
                asked.append(other)
        # A plan that beats it by more than that, to the millionth, beats it in the model by
        # this much at least.
        low = ceil(self.per_point * (to_the_millionth(most) + _HALF) - self.ahead_error)
        while True:
            search, sums, _ = self._model(asked)
            ahead = sum(self._ahead(search, sums, theirs))
            search.model.add(ahead >= low)
            found = search.best(-ahead)
            if found is None:
                break
            choice, value = found
            if not self._works(search, choice):
                continue
            other = self._plan(search, choice)
            beats = self._beats(plan, other)
            if beats > most:
                most, rival = beats, other
            reached = to_the_millionth(most)
            # No plan left in the model beats it by more than the model's most, give or take
            # its error.
            if self._comes_to(-value + self.ahead_error) <= reached:
                break
            asked.append(other)
            low = ceil(self.per_point * (reached + _HALF) - self.ahead_error)
        self.shortfalls[plan] = (to_the_millionth(most), rival)
        return self.shortfalls[plan]

    def _needless(self, plan: optimizer.Plan, near: Sequence[optimizer.Plan] = ()) -> bool:
        """Whether a plan that works holds something needless, as ``optimizer.needless`` says,
        or could keep one more like or dislike of a WANT about the whole ITINERARY, or spend
        less in the scope of a WANT to spend less.

        ``near`` are plans that work. Where one of them has one PERSON or one OPTION fewer
        than this plan, that smaller plan is tried first, before what the plans with this
        plan's PERSONs in its OPTIONs keep and spend at best is worked out: a plan found next
        to one set aside is most often that plan with one more bed or seat, and what that
        plan keeps and spends is known. On a test drive's ranking that set aside 314 such
        plans, the call took 56 s this way, and 73 s where what each of them keeps and
        spends at best was worked out first. The answer is the same in any order."""
        who, keeps, spends, starts, _ = plan
        mine = self._scored(plan)[1]

        def never_lower(other: optimizer.Plan) -> bool:
            theirs = self._scored(other)[1]
            return all(
                then >= now
                for corners, others in zip(mine, theirs, strict=True)
                for now, then in zip(corners, others, strict=True)
            )

        def never_lower_at_most(other: optimizer.Plan) -> bool:
            highest = self._at_most(other)
            return all(
                then >= now
                for corners, others in zip(mine, highest, strict=True)
                for now, then in zip(corners, others, strict=True)
            )

        nothing = tuple(0 for _ in self.file.spending)

        def gives_no_less(less: reference.Who) -> bool:
            """Whether a plan with one PERSON or one OPTION fewer works and gives nobody less.

            It keeps the starts that it still sets, as ``optimizer._AtTheirStarts`` says. A
            plan delivers no less where it keeps more and spends nothing: that is tried first.
            """
            if optimizer.ties_worse(self.file, less, who):
                return False
            options = set(optimizer.to_set(self.file, less))
            kept_starts = tuple((option, moment) for option, moment in starts if option in options)
            if self._measuring(less):
                # Its plans are worked out only where one of them might give nobody less.
                if not never_lower_at_most((less, self.liked, nothing, kept_starts, ())):
                    return False
                return any(never_lower(other) for other in self._plans_at(less, kept_starts))
            return never_lower((less, self.liked, nothing, kept_starts, ())) and any(
                never_lower((less, kept, spent, kept_starts, ()))
                for kept, spent in self._frontier(less, kept_starts)
            )

        smaller = optimizer.smaller(who)
        ahead = {each[0] for each in near} & set(smaller)
        if any(gives_no_less(less) for less in smaller if less in ahead):
            return self._needless_by_what_it_delivers(plan)
        # A plan that counts how long an OPTION takes is one of those learned, which keep and
        # spend as the plans that hold nothing needless do.
        if not self._measuring(who) and not any(
            set(keeps) == set(kept) and spends == spent
            for kept, spent in self._frontier(who, starts)
        ):
            return True
        if any(gives_no_less(less) for less in smaller if less not in ahead):
            return self._needless_by_what_it_delivers(plan)
        # A plan that sets starts or lengths holds something needless where a plan with the
        # same PERSONs in the same OPTIONs gives nobody less under any weights, and somebody
        # more under some, as ``optimizer.set_needlessly`` says.
        if starts or optimizer.lengthening(self.file, who):
            for other in self._same_who(who):
                if never_lower(other) and not self._never_lower(other, plan):
                    return self._needless_by_what_it_delivers(plan)
        return False

    def _needless_by_what_it_delivers(self, plan: optimizer.Plan) -> bool:
        """True, for a plan that holds something needless by what it delivers.

        Where what a plan spends delivers nothing of any WANT, every plan with its PERSONs in
        its OPTIONs, keeping the likes and dislikes that it keeps and setting the starts that
        it sets, delivers the same, whatever it spends. Each holds something needless too, and
        ``_leave_out`` leaves it out with this plan.
        """
        who, keeps, _, starts, _ = plan
        if not self.steps:
            self.needless_whatever_spent.add((who, frozenset(keeps), starts))
        return True

    def _same_who(self, who: reference.Who) -> list[optimizer.Plan]:
        """The plans with these PERSONs in these OPTIONs that hold nothing needless, but for
        a plan that some of them would give somebody more than: each with the starts that
        ``_start_plans`` gives, as ``_frontier`` keeps and spends, or where they count how
        long an OPTION takes, as ``_length_plans`` gives them."""
        if self._measuring(who):
            return self._length_plans(who)
        return [
            (who, kept, spent, starts, ())
            for starts in self._start_plans(who)
            for kept, spent in self._frontier(who, starts)
        ]

    def _never_lower(self, plan: optimizer.Plan, other: optimizer.Plan) -> bool:
        """Whether another plan gives no PERSON a lower SCORE than a plan, at any corner of
        their weights."""
        mine, theirs = self._scored(plan)[1], self._scored(other)[1]
        return all(
            then >= now
            for corners, others in zip(mine, theirs, strict=True)
            for now, then in zip(corners, others, strict=True)
        )

    def _frontier(
        self, who: reference.Who, starts: optimizer.Starts = ()
    ) -> list[tuple[optimizer.Keeps, reference.Spent]]:
        """What the plans with these PERSONs in these OPTIONs, with these starts set, that
        hold nothing needless keep and spend, as ``optimizer.kept_and_spent`` gives them."""
        if (who, starts) not in self.frontiers:
            if self.file.spending:
                self.frontiers[who, starts] = optimizer.kept_and_spent(
                    self.file,
                    lambda keeps: self._keeps(who, keeps, starts),
                    lambda keeps, mosts: self._cheapest(who, keeps, mosts, starts),
                )
            else:
                kept = self._most_kept(who, starts)
                self.frontiers[who, starts] = [(each, ()) for each in kept]
        return self.frontiers[who, starts]

    def _cheapest(
        self,
        who: reference.Who,
        keeps: optimizer.Keeps,
        mosts: optimizer.Mosts,
        starts: optimizer.Starts = (),
    ) -> reference.Spent | None:
        """The least amounts that these PERSONs in these OPTIONs spend within these mosts,
        with these WANTs as musts and these starts set, one scope after another, as
        ``optimizer._cheapest_within`` finds them. None where nothing works within them.

        The model makes them least in turn, and the rules check the choice with what it
        spends as the most. Where they refuse it, it is learned, and the model is asked again.
        """
        file, world = optimizer.setting(optimizer.keeping(self.file, keeps), self.world, starts)
        return _cheapest(file, world, who, mosts)

    def _most_kept(
        self, who: reference.Who, starts: optimizer.Starts = ()
    ) -> list[optimizer.Keeps]:
        """The likes and dislikes that these PERSONs in these OPTIONs, with these starts set,
        can keep, as ``optimizer.most_kept`` gives them."""
        if (who, starts) not in self.maximal:
            kept = optimizer.most_kept(self.file, lambda keeps: self._keeps(who, keeps, starts))
            self.maximal[who, starts] = kept
        return self.maximal[who, starts]

    def _keeps(
        self, who: reference.Who, keeps: optimizer.Keeps, starts: optimizer.Starts = ()
    ) -> bool:
        """Whether these PERSONs in these OPTIONs work, with these WANTs as musts and these
        starts set."""
        file, world = optimizer.setting(optimizer.keeping(self.file, keeps), self.world, starts)
        return works(file, world, only=who)

    def _model(
        self, left_out: Sequence[optimizer.Plan] = ()
    ) -> tuple[_Search, list[list[cp_model.LinearExprT]], dict[int, cp_model.LinearExprT]]:
        """The model of the plans that might work, with each PERSON's SCORE at each corner,
        and under the middle weights for each PERSON who holds a WANT, by position.

        It leaves out the plans in ``left_out``.
        """
        search = _Search(
            self.file,
            self.model_world,
            plain=True,
            learned=self.learned,
            gaining=self.gaining,
            keeping=self.liked,
        )
        self._set_starts(search)
        got = self._got(search)
        sums = [
            [
                sum(each * got[number, want] for want, each in shares.items()) + clear
                for shares, clear in zip(corners, self.clear[number], strict=True)
            ]
            for number, corners in enumerate(self.corners)
        ]
        middle = {
            number: sum(each * got[number, want] for want, each in self.middle[number].items())
            + self.middle_clear[number]
            for number, corners in enumerate(self.corners)
            if corners
        }
        self._take_nothing_for_nothing(search)
        self._keep_the_most(search)
        self._leave_out(search, left_out)
        return search, sums, middle

    def _got(
        self,
        search: _Search,
        supposed: Sequence[tuple[str, str, int]] = (),
        chosen: Sequence[cp_model.IntVar] = (),
    ) -> dict[tuple[int, str], cp_model.LinearExprT]:
        """What a plan of the model delivers of each WANT to each PERSON who holds it, by
        position, as ``optimizer.delivered`` counts it, and of a WANT to spend less in steps.

        ``supposed`` holds FACTs that nobody has stated, as ``optimizer.supposable`` gives
        them, and ``chosen`` says for each whether the plan counts what it delivers with it.
        Where one at 10 is chosen, its OPTION delivers its WANT at 10 to a PERSON who holds it
        as a must or a like. Where one at 0 is chosen, its OPTION delivers nothing of its WANT
        to a PERSON who dislikes it, or holds it as a must-not.
        """
        model, takes = search.model, search.takes
        at_ten: dict[str, list[tuple[int, cp_model.IntVar]]] = {}
        at_nothing: dict[tuple[int, str], cp_model.IntVar] = {}
        positions = {option.id: index for index, option in enumerate(self.file.options)}
        for (option, want, degree), choice in zip(supposed, chosen, strict=True):
            if degree:
                at_ten.setdefault(want, []).append((positions[option], choice))
            else:
                at_nothing[positions[option], want] = choice
        # What a plan delivers of each WANT to spend less: as many steps as what it spends is
        # below too much, up to all of them, and none where nobody knows what it spends, or
        # what a BOOKING there paid.
        saved: dict[str, cp_model.IntVar] = {}
        for want, (amount, unknown), unstated in zip(
            self.file.spending, search.spends, search.unstated, strict=True
        ):
            if want.spends is None or want.spends.too_much is None:
                continue
            steps, step = self.steps[want.id]
            too_much = want.spends.too_much
            below = model.new_int_var(0, too_much, f"spent below too much for {want.id}")
            model.add_max_equality(below, [0, too_much - amount])
            each = model.new_int_var(0, 0 if unstated else steps, f"steps saved for {want.id}")
            model.add(step * each <= below)
            model.add(each <= steps - steps * unknown)
            saved[want.id] = each
        got: dict[tuple[int, str], cp_model.LinearExprT] = {}
        # The most that a plan whose lengths are not known yet could deliver of each WANT for
        # more time, as ``_got_as_planned`` bounds it.
        reach: dict[tuple[int, str], cp_model.LinearExprT] = {}
        counting = {
            want.id: want.counts
            for want in self.file.wants
            if want.counts is not None and not _asks_nothing(self.file, want.counts)
        }
        preferring = {
            want.id: want.starts_preferred
            for want in self.file.wants
            if want.starts_preferred is not None and want.id in self.start_steps
        }
        for (number, want), delivers in self.delivers.items():
            if want in saved:
                got[number, want] = saved[want]
                continue
            preferred = preferring.get(want)
            if preferred is not None:
                got[number, want] = self._started(search, number, want, preferred, at_nothing)
                continue
            counts = counting.get(want)
            if counts is not None:
                supposing = at_ten.get(counts.of, ())
                got[number, want] = self._counted(
                    search, number, want, counts, supposing, at_nothing
                )
                if (
                    search.measuring is not None
                    and want in self.length_read
                    and counts.more
                    and counts.time
                    and len(counts.sides) == 1
                ):
                    reach[number, want] = self._counted(
                        search, number, want, counts, supposing, at_nothing, free=True
                    )
                continue
            named = self.named_besides.get((number, want))
            if named is not None:
                got[number, want] = self._kept_together(search, number, want, named)
                continue
            keep = search.keep.get((want, self.holders[number].person))
            if keep is not None:
                # A like kept delivers 10, and a dislike kept delivers nothing.
                liked = self.holders[number].signs[want] > 0
                got[number, want] = 10 * keep if liked else 10 - 10 * keep
                continue
            if isinstance(delivers, int):
                got[number, want] = delivers
                continue
            # Each OPTION that can deliver the WANT to the PERSON, what it delivers, and the
            # supposed FACT that it delivers it only with (True), or only without (False),
            # where one does.
            open_to: list[tuple[int, int, tuple[cp_model.IntVar, bool] | None]] = [
                (index, degree, None if cleared is None else (cleared, False))
                for index, degree in delivers
                if (number, index) not in search.left_out
                for cleared in (at_nothing.get((index, want)),)
            ]
            if self.holders[number].signs[want] > 0:
                open_to += [
                    (index, 10, (choice, True))
                    for index, choice in at_ten.get(want, ())
                    if (number, index) not in search.left_out
                ]
            if not open_to:
                got[number, want] = 0
                continue
            # A WANT for each day delivers on each day what the best OPTION of that day does,
            # and the model counts the sum over its days. Any other has one such day.
            on = self.on_day.get(want)
            by_day: dict[int, list[cp_model.LinearExprT]] = {}
            for index, each, supposing in open_to:
                there = takes[number][index]
                if supposing is not None:
                    choice, with_it = supposing
                    holds, fails = (choice, choice.negated())
                    if not with_it:
                        holds, fails = fails, holds
                    both = model.new_bool_var(f"{number} takes {index} as supposed")
                    _when(model.add_bool_and([there, holds]), both)
                    _when(model.add_bool_or([there.negated(), fails]), both.negated())
                    there = both
                by_day.setdefault(0 if on is None else on[index], []).append(there * each)
            summed: list[cp_model.IntVar] = []
            for day, there in by_day.items():
                degree = model.new_int_var(
                    0, 10, f"{self.holders[number].person} gets {want} on {day}"
                )
                model.add_max_equality(degree, [0, *there])
                summed.append(degree)
            got[number, want] = sum(summed)
        if search.measuring is not None:
            self._got_as_planned(search, got, supposed, chosen, reach)
        return got

    def _kept_together(
        self, search: _Search, number: int, want: str, named: int
    ) -> cp_model.LinearExprT:
        """What a plan of the model delivers of a WANT to be together to the PERSON at this
        position, who likes it and for whom it names ``named`` PERSONs besides them, in its
        steps, as ``optimizer.by_apart`` gives it: each time apart more than the fewest takes
        a share of the steps, down to none. It is no more than that, and the questions that
        count it make it as much as can be."""
        model = search.model
        liked = next(each for each in self.file.wants if each.id == want)
        together = liked.together
        if together is None:
            raise AssertionError("a WANT to be together without what it asks")
        fewest = together.fewest_for(self.holders[number].person)
        if fewest is None:
            raise AssertionError("a WANT to be together whose fewest times apart are not known")
        steps = self.together_steps[want]
        apart = search.apart_of(liked, number)
        # How many more times than the fewest the plan could have them apart and still keep
        # some of it: none where it has them apart that many more times or more.
        room = model.new_int_var(0, named + fewest, f"{number} could be apart for {want}")
        model.add_max_equality(room, [0, named + fewest - apart])
        kept = model.new_int_var(0, steps, f"{number} kept together for {want}")
        model.add(named * kept <= steps * room)
        return kept

    def _got_as_planned(
        self,
        search: _Search,
        got: dict[tuple[int, str], cp_model.LinearExprT],
        supposed: Sequence[tuple[str, str, int]],
        chosen: Sequence[cp_model.IntVar],
        reach: Mapping[tuple[int, str], cp_model.LinearExprT],
    ) -> None:
        """What a plan of the model delivers of each WANT that reads how long an OPTION takes,
        where the plan counts such a length, as ``_set_lengths`` says: what a plan whose
        lengths are known delivers, as ``_steps_of`` gives it, with the FACT that it supposes,
        and for a choice whose plans are not known yet, as much as the model makes it. A WANT
        for less time, or that an OPTION is over earlier, then delivers no more than at the
        shortest values, as the model counts it where the plan counts no such length. A WANT
        for more time delivers no more than at the lengths that the model gives such a choice,
        as ``reach`` has it: each plan of the choice takes lengths with which some ITINERARY
        works, and the model can give it those."""
        model, measuring, unmeasured = search.model, search.measuring, search.unmeasured
        if measuring is None or unmeasured is None:
            raise AssertionError("the model says nothing of lengths")
        preferring = {want.id: want for want in self.file.wants}
        for (number, want), base in list(got.items()):
            if want not in self.length_read:
                continue
            steps = self.count_steps.get(want, self.start_steps.get(want))
            if steps is None:
                continue
            steps *= self.count_days.get(want, 1)  # of one for each day, on all of its days
            each = model.new_int_var(0, steps, f"{number} gets steps of {want} as planned")
            _when(model.add(each == base), measuring.negated())
            counts, preferred = preferring[want].counts, preferring[want].starts_preferred
            if (counts is not None and counts.more is False) or (
                preferred is not None and preferred.later is False
            ):
                _when(model.add(each <= base), unmeasured)
            if counts is not None and counts.more and counts.stretch is not None:
                # On a day on which the PERSON takes part in no OPTION that it might count,
                # a plan delivers nothing of it, and on another one day's steps at most.
                days = self._days_counted(search, number, want, counts)
                _when(model.add(each <= self.count_steps[want] * sum(days)), unmeasured)
            if (number, want) in reach:
                _when(model.add(each <= reach[number, want]), unmeasured)
            for plan, choice in search.planned:
                if not supposed:
                    _when(model.add(each == self._steps_of(plan)[number, want]), choice)
                    continue
                for fact, holds in zip(supposed, chosen, strict=True):
                    _when(
                        model.add(each == self._steps_of(plan, fact)[number, want]), choice, holds
                    )
            got[number, want] = each

    def _days_counted(
        self, search: _Search, number: int, want: str, counts: Counts
    ) -> list[cp_model.IntVar]:
        """For each day of a WANT for more time for each day, whether the PERSON at ``number``
        takes part in an OPTION that it might count on that day, where nobody has said
        whether it SATISFIES what the WANT names and it turns out as well as it can."""
        model, takes, file = search.model, search.takes, self.file
        might = [
            option.id
            for index, option in enumerate(file.options)
            if (number, index) not in search.left_out
            and optimizer.counts_option(file, counts, option.id, hoped=True)
        ]
        positions = {option.id: index for index, option in enumerate(file.options)}
        found: list[cp_model.IntVar] = []
        for day, options in optimizer.by_its_days(file, counts, might).items():
            if not options:
                continue
            there = model.new_bool_var(f"{number} might count {want} on day {day}")
            model.add_max_equality(there, [takes[number][positions[each]] for each in options])
            found.append(there)
        return found

    def _started(
        self,
        search: _Search,
        number: int,
        want: str,
        preferred: StartPreferred,
        at_nothing: Mapping[tuple[int, str], cp_model.IntVar],
    ) -> cp_model.IntVar:
        """What a plan of the model delivers of a preference about the time of day that names
        its times to the PERSON at ``number``, in its steps, as ``optimizer.by_start`` gives it:
        the least that an OPTION that it counts and in which they take part delivers by when it
        starts, as ``_start_value`` has it, and all of them where there is none.

        ``at_nothing`` holds supposed FACTs at 0, as in ``_got``. Such a FACT about the WANT
        that the preference names takes its OPTION out of what it counts.
        """
        model, takes = search.model, search.takes
        steps = self.start_steps[want]
        terms: list[cp_model.LinearExprT] = [steps]
        for index, option in enumerate(self.file.options):
            if (number, index) in search.left_out:
                continue
            if not optimizer.counts_start(self.file, preferred, option.id):
                continue
            there = takes[number][index]
            cleared = at_nothing.get((index, preferred.of))
            if cleared is not None:
                counted = model.new_bool_var(f"{number} counts {index} for {want} as supposed")
                _when(model.add_bool_and([there, cleared.negated()]), counted)
                _when(model.add_bool_or([there.negated(), cleared]), counted.negated())
                there = counted
            term = model.new_int_var(0, steps, f"{number} gets {want} from {index}")
            _when(model.add(term == self._start_value(search, want, preferred, index)), there)
            _when(model.add(term == steps), there.negated())
            terms.append(term)
        delivered = model.new_int_var(0, steps, f"{number} gets steps of {want}")
        model.add_min_equality(delivered, terms)
        return delivered

    def _start_value(
        self, search: _Search, want: str, preferred: StartPreferred, index: int
    ) -> cp_model.LinearExprT:
        """What an OPTION, by position, delivers of a preference about the time of day that
        names its times, in its steps, where a PERSON who likes it takes part.

        An OPTION whose start is fixed delivers what that start does. One whose start the
        planners choose within times that bound it starts when the plan sets it to: a choice
        of who takes part whose starts are known sets one of them, as ``_set_starts`` says,
        and delivers what it does. Where they are not known yet, the start can be any, and it
        delivers as much as the model makes it. Any other OPTION starts at a time that nobody
        knows, and delivers nothing.
        """
        key = (want, index)
        if key not in search.start_values:
            steps = self.start_steps[want]
            option = self.file.options[index].id
            given = self.file.start_given(option)
            value: cp_model.LinearExprT = 0
            length = optimizer.length_read(self.file, preferred, option)
            if optimizer.start_bounds(self.file, option) is not None:
                model = search.model
                value = model.new_int_var(0, steps, f"{option} delivers {want}")
                for chosen, moment in search.pins.get(index, ()):
                    degree = _start_degree(preferred, steps, moment, length)
                    _when(model.add(value == degree), chosen)
            elif given is not None and given.at is not None:
                value = _start_degree(preferred, steps, given.at, length)
            search.start_values[key] = value
        return search.start_values[key]

    def _counted(
        self,
        search: _Search,
        number: int,
        want: str,
        counts: Counts,
        at_ten: Sequence[tuple[int, cp_model.IntVar]],
        at_nothing: Mapping[tuple[int, str], cp_model.IntVar],
        free: bool = False,
    ) -> cp_model.LinearExprT:
        """What a plan of the model delivers of a WANT that counts to the PERSON at ``number``,
        in steps, as ``_counted_side`` gives it: of one near a count, the fewer of its two
        sides. Of one for each day, the sum over its days of what it delivers on each, of the
        OPTIONs that count on that day."""
        if counts.stretch is not None:
            days = self.file.days_of_stretch(counts.stretch)
            on_days: dict[int, list[int]] = {
                day: [] for day in range(days.first, days.first + days.count)
            }
            for index in self.counting[number, want, bool(counts.more)]:
                on_days[days.on[self.file.options[index].id]].append(index)
            mine = [
                (index, choice)
                for index, choice in at_ten
                if self.file.options[index].id in days.on
            ]
            summed: list[cp_model.LinearExprT] = []
            for day, counting in on_days.items():
                today = [
                    (index, choice)
                    for index, choice in mine
                    if days.on[self.file.options[index].id] == day
                ]
                summed.append(
                    self._counted_side(
                        search, number, want, counts, today, at_nothing, counting, free
                    )
                )
            return sum(summed)
        parts = [
            self._counted_side(search, number, want, side, at_ten, at_nothing, free=free)
            for side in counts.sides
        ]
        if len(parts) == 1:
            return parts[0]
        worse = search.model.new_int_var(0, self.count_steps[want], f"{number} gets {want}")
        search.model.add_min_equality(worse, parts)
        return worse

    def _counted_side(
        self,
        search: _Search,
        number: int,
        want: str,
        counts: Counts,
        at_ten: Sequence[tuple[int, cp_model.IntVar]],
        at_nothing: Mapping[tuple[int, str], cp_model.IntVar],
        counting: Sequence[int] | None = None,
        free: bool = False,
    ) -> cp_model.IntVar:
        """What a plan of the model delivers of a WANT that counts in one direction, or of one
        side of a WANT that counts near a count, to the PERSON at ``number``, in steps: one for
        each OPTION it counts beyond what is too few or too many, up to what is fine. With
        ``counting``, of the OPTIONs it counts on one day only, by position.

        With ``free``, a WANT for more time counts each OPTION whose length the solver chooses
        at the length that the model gives it, in steps of a second, and not at its shortest
        value: the most that a plan whose lengths are not known yet could deliver, as
        ``_got_as_planned`` bounds it.

        ``at_ten`` holds the supposed FACTs at 10 about the WANT that it names, each with
        whether the plan counts what it delivers with it, and ``at_nothing`` those at 0, as in
        ``_got``. An OPTION that the WANT counts only might SATISFY that WANT where it prefers
        fewer, and a FACT at 0 takes it out of the count. Where it prefers more, a FACT at 10
        puts an OPTION into it.
        """
        model, takes = search.model, search.takes
        steps, step, too = self.count_steps[want], self.count_step[want], counts.too
        if too is None:
            raise AssertionError("a WANT that counts and names no counts weighs nothing")
        too //= step
        if counting is None:
            counting = self.counting[number, want, bool(counts.more)]
        # Each OPTION that it counts where the PERSON takes part, by what it adds to the count:
        # one, or how many steps of time it takes, or None where nobody knows how long.
        terms: list[tuple[int, int | None, cp_model.IntVar]] = []
        supposing: list[tuple[int, cp_model.IntVar, bool]] = [
            (index, choice, False)
            for index in counting
            if (choice := at_nothing.get((index, counts.of))) is not None
        ]
        if counts.more:
            supposing += [(index, choice, True) for index, choice in at_ten]
        supposed = {index for index, _, _ in supposing}
        for index in counting:
            if (number, index) not in search.left_out and index not in supposed:
                terms.append((index, _weight(self.file, counts, index, step), takes[number][index]))
        for index, choice, with_it in supposing:
            if (number, index) in search.left_out:
                continue
            there = takes[number][index]
            holds, fails = (choice, choice.negated())
            if not with_it:
                holds, fails = fails, holds
            both = model.new_bool_var(f"{number} counts {index} for {want} as supposed")
            _when(model.add_bool_and([there, holds]), both)
            _when(model.add_bool_or([there.negated(), fails]), both.negated())
            terms.append((index, _weight(self.file, counts, index, step), both))
        if free and not (counts.more and counts.time and step == 1):
            raise AssertionError("only a WANT for more time counts lengths the model gives")
        count: cp_model.LinearExprT = 0
        most = too
        for index, weight, there in terms:
            length = search.length[index]
            if free and not isinstance(length, int):
                count += search.time_in(index, there)
                most += search.most_length[index]
            elif weight is not None:
                count += weight * there
                most += weight
        gone = count - too if counts.more else too - count
        under = model.new_int_var(-most, steps, f"{number} counts toward {want}")
        model.add_min_equality(under, [gone, steps])
        delivered = model.new_int_var(0, steps, f"{number} gets steps of {want}")
        unknown = [there for _, weight, there in terms if weight is None]
        if not unknown:
            model.add_max_equality(delivered, [0, under])
            return delivered
        # Where nobody knows how long an OPTION that it counts takes, it delivers nothing.
        known = model.new_int_var(0, steps, f"{number} would get steps of {want}")
        model.add_max_equality(known, [0, under])
        nobody_knows = model.new_bool_var(f"{number} has a time nobody knows for {want}")
        model.add_max_equality(nobody_knows, unknown)
        _when(model.add(delivered == known), nobody_knows.negated())
        _when(model.add(delivered == 0), nobody_knows)
        return delivered

    def best(self) -> Fraction | None:
        """The best SCORE: the highest total under the middle weights of a plan that works,
        to the millionth, or None where no plan works.

        It starts from the highest total of the plans found to work so far. Then the model is
        asked only whether a plan comes to a higher one. On a Japan drive call, asked from
        nothing, the solver took 5 s to climb to the same total through ten plans.
        """

        return self.best_where(lambda plan: True, list(self.working))

    def best_where(
        self, taken: Callable[[optimizer.Plan], bool], known: Sequence[optimizer.Plan] = ()
    ) -> Fraction | None:
        """The highest total under the middle weights of a plan that works and that ``taken``
        takes, to the millionth, or None where there is none. ``known`` are as ``_highest``
        has them."""

        def build(without: Sequence[optimizer.Plan]) -> tuple[_Search, cp_model.LinearExprT]:
            search, _, middle = self._model(without)
            return search, sum(middle.values())

        return self._highest(build, taken, known)[0]

    def unknowns(self, best: Fraction) -> tuple[optimizer.Unknown | optimizer.UnknownPrice, ...]:
        """Each FACT that nobody has stated and each price that nobody knows that could raise
        the best SCORE, ``best``, as ``optimizer.unknowns`` finds them by trying every plan:
        the FACTs as ``_facts_that_could_raise`` finds them, and then the prices as
        ``_prices_that_could_raise`` does."""
        found = [*self._facts_that_could_raise(best), *self._prices_that_could_raise(best)]
        # The sort is stable, so ties keep the order of the FACTs and then of the prices.
        return tuple(sorted(found, key=lambda each: -each.rise))

    def _prices_that_could_raise(self, best: Fraction) -> list[optimizer.UnknownPrice]:
        """Each price that nobody knows and that could raise the best SCORE, ``best``, in the
        order of ``optimizer.supposable_prices``.

        For each, the FILE where it turns out as well as it can has a model of its own, and
        that model is asked for the highest total of a plan that works there and has the same
        PERSONs in the same OPTIONs as a plan that works in this FILE.
        """
        found: list[optimizer.UnknownPrice] = []
        for record in optimizer.supposable_prices(self.file):
            priced = _Ranking(optimizer.supposing_price(self.file, record))
            reach = priced.best_where(lambda plan: self._has_plans(plan[0]))
            if reach is not None and reach > best:
                found.append(optimizer.UnknownPrice(record, reach - best))
        return found

    def _has_plans(self, who: reference.Who) -> bool:
        """Whether some plan with these PERSONs in these OPTIONs works in this FILE."""
        if self._measuring(who):
            return bool(self._length_plans(who))
        if optimizer.to_set(self.file, who):
            return bool(self._start_plans(who))
        return bool(self._frontier(who))

    def _facts_that_could_raise(self, best: Fraction) -> list[optimizer.Unknown]:
        """Each FACT that nobody has stated and that could raise the best SCORE, ``best``, in
        the order of ``optimizer.supposable``.

        One model holds every plan that might work, and which FACT of
        ``optimizer.supposable`` it supposes. For each FACT, the highest total found so far
        with it is kept, to the millionth, and it starts at ``best``. The model is asked for
        the plan with the highest total with the FACT it supposes, of those whose total the
        model leaves room to come to a higher millionth than the one kept for that FACT. Each
        plan found works by the rules,
        and its total with each FACT is worked out in fractions, which can raise what is kept
        for each. It is left out of the model, and the model is asked again, until it has no
        such plan. This is constraint generation again: each FACT's highest total is the most
        over every plan that works, and the model finds the plans that could raise it.

        The model leaves out no stay for holding something needless: with a FACT, a stay can
        deliver what it did not. A plan that holds something needless with the FACT delivers
        no more than one that holds nothing needless, and so need not count, but for a plan
        that sets starts: the plan it is set against can be one with somebody taken out at
        its starts, which is no plan of the TRIP. So such a plan counts for a FACT only where
        it holds nothing needless with it, as ``_needless_with`` says.
        """
        supposed = optimizer.supposable(self.file)
        if not supposed:
            return []
        files = [optimizer.supposing(self.file, *each) for each in supposed]
        reached = [best for _ in supposed]
        gaining = self.could_gain(supposed)
        found: list[optimizer.Plan] = []
        while True:
            search = _Search(
                self.file,
                self.model_world,
                plain=True,
                learned=self.learned,
                gaining=frozenset(gaining),
                keeping=self.liked,
            )
            self._set_starts(search)
            model = search.model
            chosen = [model.new_bool_var(f"supposes {each}") for each in supposed]
            model.add_exactly_one(chosen)
            got = self._got(search, supposed, chosen)
            total = sum(
                sum(each * got[number, want] for want, each in self.middle[number].items())
                + self.middle_clear[number]
                for number, corners in enumerate(self.corners)
                if corners
            )
            # A plan whose total with a FACT comes to a higher millionth than the highest kept
            # for it is at least half a millionth above that, and the model can be off by
            # ``total_error``.
            above = sum(
                choice * ceil(self.per_point * (reach + _HALF) - self.total_error)
                for choice, reach in zip(chosen, reached, strict=True)
            )
            model.add(total >= above)
            self._leave_out(search, found)
            answer = search.best(-total)
            if answer is None:
                break
            choice = answer[0]
            if not self._works(search, choice):
                continue
            plan = self._plan(search, choice)
            found.append(plan)
            for number, file in enumerate(files):
                gives = optimizer.delivered(file, *plan)
                if plan[3] and self._needless_with(file, plan, gives):
                    continue
                reached[number] = max(
                    reached[number], to_the_millionth(weights.total(self.holders, gives))
                )
        return [
            optimizer.Unknown(option, want, degree, reach - best)
            for (option, want, degree), reach in zip(supposed, reached, strict=True)
            if reach > best
        ]

    def _needless_with(
        self, scoring: File, plan: optimizer.Plan, gives: optimizer.Delivered
    ) -> bool:
        """Whether a plan that sets starts holds something needless where ``scoring`` says
        what each plan delivers, as ``optimizer.ranked_plans`` says: ``gives`` is what the
        plan delivers then. A plan with somebody taken out keeps the starts that it still
        sets, as ``optimizer._AtTheirStarts`` says, and a plan with the same PERSONs in the
        same OPTIONs sets the starts of the rules, as ``optimizer.set_needlessly`` says. What
        each keeps and spends comes from the FILE, as in ``_needless``."""
        who, _, _, starts, _ = plan
        asked = optimizer.holders(scoring)
        nothing = tuple(0 for _ in self.file.spending)
        smaller: dict[reference.Who, list[optimizer.Delivered]] = {}
        for less in optimizer.smaller(who):
            options = set(optimizer.to_set(self.file, less))
            kept_starts = tuple((option, moment) for option, moment in starts if option in options)
            if self._measuring(less):
                smaller[less] = [
                    optimizer.delivered(scoring, *other)
                    for other in self._plans_at(less, kept_starts)
                ]
                continue
            # A plan delivers no less where it keeps more and spends nothing: try that first.
            most = optimizer.delivered(scoring, less, self.liked, nothing, kept_starts)
            if not optimizer.needless(asked, who, {less: [most]}, gives):
                continue
            smaller[less] = [
                optimizer.delivered(scoring, less, kept, spent, kept_starts)
                for kept, spent in self._frontier(less, kept_starts)
            ]
        if optimizer.needless(
            asked, who, smaller, gives, lambda less: optimizer.ties_worse(scoring, less, who)
        ):
            return True
        others = [optimizer.delivered(scoring, *other) for other in self._same_who(who)]
        return optimizer.set_needlessly(asked, gives, others)

    def could_gain(self, supposed: Sequence[tuple[str, str, int]]) -> frozenset[tuple[int, int]]:
        """Each PERSON and OPTION, by position, where the PERSON gains by taking part for what
        the OPTION delivers to them, or would with one of these FACTs supposed, as
        ``optimizer.supposable`` gives them."""
        positions = {option.id: index for index, option in enumerate(self.file.options)}
        gaining = set(self.gaining)
        # The WANTs that count more of each WANT.
        more_of: dict[str, list[str]] = {}
        for each in self.file.wants:
            if each.counts is not None and each.counts.more is not False:
                more_of.setdefault(each.counts.of, []).append(each.id)
        for option, want, degree in supposed:
            if degree:
                gaining |= {
                    (number, positions[option])
                    for number, holder in enumerate(self.holders)
                    if holder.signs.get(want, 0) > 0
                    or any(holder.signs.get(each, 0) > 0 for each in more_of.get(want, ()))
                }
        return frozenset(gaining)

    def _same(self, search: _Search, who: reference.Who) -> list[Literal]:
        """The choices of the model that put these PERSONs in these OPTIONs, and nobody else:
        each holds where the model's plan has them."""
        takes = search.takes
        persons = [person.id for person in self.file.persons]
        return [
            takes[number][index] if person in there else takes[number][index].negated()
            for index, there in enumerate(who)
            for number, person in enumerate(persons)
        ]

    def _set_starts(self, search: _Search) -> None:
        """The starts that the plans of the model set.

        A plan sets the start of an OPTION where a PERSON who likes a preference about the time
        of day that counts it takes part, and the planners choose when it starts within times
        that bound it, as "The times a plan is set at" says. Each such start is the start
        nearest to a time that somebody named, or to a time in between, with which the whole
        choice of who takes part works. So the model can say which starts a choice sets only
        where they are known. There are three ways for a choice to set them:

        - Where its starts are known, it sets one of them, as ``_start_plans`` gave them, or
          it is out where there are none.
        - Otherwise it can set each such start at a time that somebody named who takes part,
          as ``_named_times`` gives them. Where the choice works at those times, each is the
          start nearest to itself, so that is one of its plans: no more need be known.
        - Or the start is not known yet, and can be any. Then what it delivers of each
          preference that names its times is as much as the model makes it: see
          ``_start_value``. Such a choice is no plan yet: ``_works`` learns its starts and
          refuses it.

        A preference about the time of day is a like or at 0, so what it delivers only ever
        adds to a PERSON's SCORE. So a choice whose starts are not known yet comes to as much
        as any of its plans. Each question to the model asks for the plan that comes to the
        most, or for one that comes to more than something, and in plan order the least in
        the order of a preference that names no times, which such a choice comes to at least
        as low as any of its plans, and the earliest start. So where the answer is a plan
        whose starts are known, or that sets them at named times, no plan of the rules does
        better. This is constraint generation again, on the plans that set starts.
        ``best`` asks first for a plan without unknown starts, and then only whether a choice
        with them does better: most plans set their starts at the named times, and the solver
        meets few choices whose starts it has to learn.

        It also says how a plan comes by each preference about the time of day that names no
        times, as ``optimizer.tie_starts`` orders plans, and which OPTIONs a plan can set the
        start of, for ``first_in_plan_order``.
        """
        model, takes, file = search.model, search.takes, self.file
        positions = {option.id: index for index, option in enumerate(file.options)}
        # A choice whose plans count how long an OPTION takes, and whose plans are known, sets
        # the starts of those plans: see ``_set_lengths``.
        heres = self._set_lengths(search)
        for who, plans in self.start_sets.items():
            if who in self.length_sets:
                continue
            same = self._same(search, who)
            if not plans:
                model.add_bool_or([each.negated() for each in same])
                continue
            here = model.new_bool_var("has these PERSONs in these OPTIONs")
            _when(model.add_bool_and(same), here)
            _when(model.add_bool_or([each.negated() for each in same]), here.negated())
            heres.append(here)
            chosen = [model.new_bool_var(f"sets starts {place}") for place in range(len(plans))]
            model.add(sum(chosen) == here)
            for choice, starts in zip(chosen, plans, strict=True):
                for option, moment in starts:
                    index = positions[option]
                    _when(model.add(search.start[index] == moment - search.zero), choice)
                    search.pins.setdefault(index, []).append((choice, moment))
                search.starting.append((starts, choice))
                search.setting_of[who, starts] = choice
        known = model.new_bool_var("the starts of this choice are known")
        model.add_max_equality(known, [0, *heres])
        for index, option in enumerate(file.options):
            if optimizer.start_bounds(file, option.id) is None:
                continue
            likers = [
                takes[number][index]
                for number, person in enumerate(file.persons)
                if (number, index) not in search.left_out
                and any(
                    want.starts_preferred is not None
                    and person.id in want.likes
                    and optimizer.counts_start(file, want.starts_preferred, option.id)
                    for want in file.wants
                )
            ]
            if not likers:
                continue
            search.settable.append((index, likers))
            sets = model.new_bool_var(f"sets the start of {option.id}")
            model.add_max_equality(sets, likers)
            unknown = model.new_bool_var(f"sets the start of {option.id} not known yet")
            _when(model.add_bool_and([sets, known.negated()]), unknown)
            _when(model.add_bool_or([sets.negated(), known]), unknown.negated())
            named: list[cp_model.IntVar] = []
            for moment, naming in self._named_times(search, index):
                at = model.new_bool_var(f"{option.id} starts at {moment}, as named")
                model.add_implication(at, unknown)
                model.add_bool_or([at.negated(), *naming])
                _when(model.add(search.start[index] == moment - search.zero), at)
                search.pins.setdefault(index, []).append((at, moment))
                search.named.append((index, moment, at))
                named.append(at)
            loose = model.new_bool_var(f"{option.id} starts at a time not known yet")
            model.add(sum(named) + loose == unknown)
            search.unsettled.append(loose)
        ties: dict[tuple[int, int], cp_model.LinearExprT] = {}
        at = 0
        for place, want in enumerate(file.wants):
            preferred = want.starts_preferred
            if preferred is None or preferred.named:
                continue
            for number, person in enumerate(file.persons):
                if person.id not in want.likes:
                    continue
                tie = self._tie(search, preferred, place, number, ties)
                if want.id in self.length_read and search.measuring is not None:
                    # Of a plan that counts how long an OPTION takes, with its lengths.
                    low = -10 * 86_400

                    def planned(plan: optimizer.Plan, at: int = at) -> tuple[int, int]:
                        return self._ties_of(plan)[1][at]

                    kind, value = self._as_planned(
                        search, tie, [(0, 2), (low, -low)], planned, f"{number} ties at {place}"
                    )
                    tie = (kind, value)
                search.tie_starts.append(tie)
                at += 1

    def _named_times(self, search: _Search, index: int) -> list[tuple[int, list[cp_model.IntVar]]]:
        """The times that somebody named for the start of an OPTION, by position, that a plan
        can set it at, each with the choices that a PERSON who named it takes part, as
        ``optimizer.starts_for`` names them: the times that each preference about the time of
        day that counts it names, as ``optimizer.named_times`` gives them. Each lies within the
        times that bound the start."""
        file, takes = self.file, search.takes
        option = file.options[index].id
        bounds = optimizer.start_bounds(file, option)
        if bounds is None:
            return []
        found: dict[int, list[cp_model.IntVar]] = {}
        for want in file.wants:
            preferred = want.starts_preferred
            if preferred is None or not optimizer.counts_start(file, preferred, option):
                continue
            naming = [
                takes[number][index]
                for number, person in enumerate(file.persons)
                if person.id in want.likes and (number, index) not in search.left_out
            ]
            if not naming:
                continue
            for time, _ in optimizer.named_times(file, preferred, option, bounds):
                if any(earliest <= time <= latest for earliest, latest in bounds):
                    found.setdefault(time, []).extend(naming)
        return sorted(found.items())

    def _tie(
        self,
        search: _Search,
        preferred: StartPreferred,
        place: int,
        number: int,
        ties: dict[tuple[int, int], cp_model.LinearExprT],
    ) -> tuple[cp_model.LinearExprT, cp_model.LinearExprT]:
        """How a plan of the model comes by a preference about the time of day that names no
        times, for the PERSON at ``number``, as ``optimizer.tie_starts`` has it, lower first:
        0 where they take part in no OPTION that it counts, 2 where one of them starts at a
        time that nobody knows, and otherwise 1 and the most that ``_tie_start`` gives for
        the start of one of them. A start that the plan sets is one that ``_set_starts``
        sets, or any where the starts of the choice of who takes part are not known yet.
        ``ties`` holds what each OPTION gives for the preference at ``place``, by position."""
        model, takes, file = search.model, search.takes, self.file
        low = -10 * 86_400  # lower than any start gives
        known: list[cp_model.IntVar] = []
        unknown: list[cp_model.IntVar] = []
        terms: list[cp_model.IntVar] = []
        for index, option in enumerate(file.options):
            if (number, index) in search.left_out:
                continue
            if not optimizer.counts_start(file, preferred, option.id):
                continue
            there = takes[number][index]
            given = file.start_given(option.id)
            length = optimizer.length_read(file, preferred, option.id)
            if (place, index) not in ties and (length is not None or not preferred.ends):
                value: cp_model.LinearExprT | None = None
                if optimizer.start_bounds(file, option.id) is not None:
                    value = model.new_int_var(low, -low, f"{option.id} ties {place}")
                    for chosen, moment in search.pins.get(index, ()):
                        tie = _tie_start(preferred, moment, length)
                        if tie is None:
                            raise AssertionError("a known length gives a known end")
                        _when(model.add(value == tie), chosen)
                elif given is not None and given.at is not None:
                    value = _tie_start(preferred, given.at, length)
                if value is not None:
                    ties[place, index] = value
            value = ties.get((place, index))
            if value is None:
                unknown.append(there)
                continue
            known.append(there)
            term = model.new_int_var(low, -low, f"{number} ties {place} at {index}")
            _when(model.add(term == value), there)
            _when(model.add(term == low), there.negated())
            terms.append(term)
        some = model.new_bool_var(f"{number} takes part in what {place} counts")
        model.add_max_equality(some, [0, *known, *unknown])
        nobody_knows = model.new_bool_var(f"{number} starts at a time nobody knows for {place}")
        model.add_max_equality(nobody_knows, [0, *unknown])
        most = model.new_int_var(low, -low, f"{number} comes by {place}")
        model.add_max_equality(most, [low, *terms])
        value = model.new_int_var(low, -low, f"{number} ties at {place}")
        _when(model.add(value == most), some, nobody_knows.negated())
        _when(model.add(value == 0), some.negated())
        _when(model.add(value == 0), nobody_knows)
        return some + nobody_knows, value

    def _setting(
        self, search: _Search, who: reference.Who, starts: optimizer.Starts
    ) -> list[Literal] | None:
        """The choices of the model that set these starts for these PERSONs in these OPTIONs,
        as ``_set_starts`` made them: the one for those starts where the starts of those
        PERSONs in those OPTIONs are known, and otherwise the one for each time that somebody
        named. None where the model's plans with them cannot set those starts."""
        if (who, starts) in search.setting_of:
            return [search.setting_of[who, starts]]
        if who in self.start_sets:
            return None
        positions = {option.id: index for index, option in enumerate(self.file.options)}
        named = {(index, moment): at for index, moment, at in search.named}
        found: list[Literal] = []
        for option, moment in starts:
            at = named.get((positions[option], moment))
            if at is None:
                return None
            found.append(at)
        return found

    def _leave_out(self, search: _Search, left_out: Sequence[optimizer.Plan]) -> None:
        """Leave these plans out of the model: who takes part in which OPTION, with the likes
        and dislikes of WANTs about the whole ITINERARY that each keeps, and with what each
        spends in the scope of each WANT to spend less or more. A plan that spends more than
        one of these, and no less anywhere, is beaten by no plan by less, beats no plan by
        more, has no higher total and does not come first in plan order. It holds something
        needless, and is left out too. Where one of these holds something needless whatever it
        spends, as ``_needless_by_what_it_delivers`` says, each plan with its PERSONs in its
        OPTIONs that keeps what it keeps and sets its starts is left out, whatever it spends:
        it delivers the same, and holds something needless too."""
        model = search.model
        planned = dict(search.planned)
        for plan in left_out:
            who, keeps, spent, starts, _ = plan
            if self._measuring(who):
                # A plan that counts how long an OPTION takes is one of those learned, or the
                # model has none of the plans of its choice of who takes part yet.
                if plan in planned:
                    model.add(planned[plan] == 0)
                continue
            same = self._same(search, who)
            same += [
                keep if pair in keeps else keep.negated() for pair, keep in search.keep.items()
            ]
            if starts:
                setting = self._setting(search, who, starts)
                if setting is None:
                    continue
                same += setting
            # Where the model's plan spends less than this one somewhere, it is not left out,
            # unless this one holds something needless whatever it spends.
            less: list[cp_model.IntVar] = []
            if (who, frozenset(keeps), starts) not in self.needless_whatever_spent:
                for (amount, unknown), most in zip(search.spends, spent, strict=True):
                    cheaper = model.new_bool_var(f"spends less than {most}")
                    model.add_implication(cheaper, unknown.negated())
                    if most is not None:
                        _when(model.add(amount <= most - 1), cheaper)
                    less.append(cheaper)
            model.add_bool_or([*(each.negated() for each in same), *less])

    def _keep_the_most(self, search: _Search) -> None:
        """Each choice of who takes part whose plans that hold nothing needless are known is
        one of those plans: it keeps what one of them keeps, and spends no more.

        A plan that could keep one more like or dislike, or spend less, is not ranked.
        Without this, the model could offer each smaller set of one choice of who takes
        part, or each dearer way to buy its places, one at a time.
        """
        model = search.model
        for (who, starts), frontier in self.frontiers.items():
            if not frontier or not (search.keep or search.spends) or who in self.length_sets:
                continue
            same = self._same(search, who)
            if starts:
                setting = self._setting(search, who, starts)
                if setting is None:
                    continue
                same += setting
            ways = [model.new_bool_var(f"is plan {place}") for place in range(len(frontier))]
            # Where these PERSONs are in these OPTIONs, the plan is one of those.
            model.add_bool_or([*(each.negated() for each in same), *ways])
            for way, (kept, spent) in zip(ways, frontier, strict=True):
                for pair, keep in search.keep.items():
                    model.add_implication(way, keep if pair in kept else keep.negated())
                for (amount, unknown), most in zip(search.spends, spent, strict=True):
                    if most is not None:
                        _when(model.add(amount <= most), way)
                        model.add_implication(way, unknown.negated())

    def _could_limit_lengths(self) -> set[int]:
        """The OPTIONs that could change which lengths a plan tries.

        With fixed starts at one PLACE, no handovers or purchases to time and no limits
        on totals across visits, a stay can shorten a visit only if its arrival falls
        before the visit could finish and no earlier than the visit starts. A stay
        that adds to a preferred total is kept separately in ``counted_more``.
        Otherwise allow for indirect effects, even through other PERSONs' schedules.
        """
        if not self.reading:
            return set()
        file = self.file
        terms = [self.world.terms[option.id] for option in file.options]
        if (
            len(file.places) != 1
            or file.objects
            or file.purchase_times
            or any(w.at_least or w.at_most for w in file.wants)
            or any(t.fixed_start is None for t in terms)
        ):
            return set(range(len(terms)))
        spans: list[tuple[int, float]] = []
        for t in terms:
            limits = t.chosen or t.stretch
            if limits and t.fixed_start is not None:
                end = inf if limits[1] is None else t.fixed_start + limits[1]
                spans.append((t.fixed_start, end))
        return {
            i
            for i, t in enumerate(terms)
            if t.margin != 0
            or t.fixed_start is None
            or any(start <= t.fixed_start < end for start, end in spans)
        }

    def _take_nothing_for_nothing(self, search: _Search) -> None:
        """No PERSON stays somewhere only for what it delivers, where it delivers nothing more.

        Without such a stay, the plan still works. Unless it can change which lengths the
        plan tries, it must deliver something. Where another OPTION delivers as much of
        each WANT that they hold as a must or a like, the plan without the stay gives them as
        much of each of those, and no more of any WANT they dislike. So the plan holds
        something needless, and the model leaves it out.
        """
        model, takes = search.model, search.takes
        # A smaller plan keeps the starts it still sets. It can give nobody less at
        # those starts without itself being a candidate. So a needless stay must not
        # set the best SCORE or the worst shortfall even while looking for a rival.
        # A supposed FACT has its own comparison in ``_needless_with``.
        for plan, chosen in search.planned:
            if plan[3]:
                if plan not in self.needless_at_starts:
                    self.needless_at_starts[plan] = self._needless(plan)
                if self.needless_at_starts[plan]:
                    model.add(chosen == 0)
        for number, index in search.for_what_it_delivers:
            if (number, index) in self.counted_more or (number, index) in self.joining_up:
                # It raises how many OPTIONs a WANT that prefers more counts for them, or it
                # can keep them together with others.
                continue
            signs = self.holders[number].signs
            reasons: list[cp_model.LiteralT] = [takes[number][index].negated()]
            if index in self.limiting and search.measuring is not None:
                reasons.append(search.measuring)
            for want, sign in signs.items():
                delivers = self.delivers[number, want]
                if sign < 0 or isinstance(delivers, int):
                    continue
                here = dict(delivers).get(index, 0)
                if not here:
                    continue
                # For a WANT for each day, only an OPTION on the same day delivers as much.
                on = self.on_day.get(want)
                most = model.new_bool_var(f"{number} gets the most {want} at {index}")
                for other, degree in delivers:
                    if on is not None and on[other] != on[index]:
                        continue
                    if other != index and degree >= here:
                        model.add_implication(most, takes[number][other].negated())
                reasons.append(most)
            model.add_bool_or(reasons)

    def _scored(self, plan: optimizer.Plan) -> tuple[_Scores, _Exact]:
        """Each PERSON's SCORE for this plan at each corner of their weights: in the model,
        and in fractions."""
        if plan not in self.scores:
            gives = optimizer.delivered(self.file, *plan)
            model: _Scores = []
            exact: _Exact = []
            for number, holder in enumerate(self.holders):
                theirs = gives[holder.person]
                counts: dict[str, int] = {}
                for want in holder.signs:
                    # What a plan delivers of a WANT for each day is a mean over its days,
                    # and the model counts the sum. Of a WANT to spend less it counts steps.
                    summed = Fraction(theirs.get(want, 0)) * self._per(want)
                    if summed.denominator != 1:
                        raise AssertionError("a plan delivers part of what the model counts")
                    counts[want] = int(summed)
                model.append(
                    [
                        sum(each * counts[want] for want, each in shares.items()) + clear
                        for shares, clear in zip(
                            self.corners[number], self.clear[number], strict=True
                        )
                    ]
                )
                exact.append([weights.score(holder, sizes, theirs) for sizes in self.sizes[number]])
            self.scores[plan] = (model, exact)
        return self.scores[plan]

    def _at_most(self, plan: optimizer.Plan) -> _Exact:
        """Each PERSON's SCORE at each corner of their weights, in fractions, for a plan with
        these PERSONs in these OPTIONs, these starts and what this plan keeps and spends,
        whatever lengths it takes: no more than where it delivers each WANT that reads how long
        an OPTION takes as well as it can, all of a like and none of a dislike."""
        gives = optimizer.delivered(self.file, *plan)
        exact: _Exact = []
        for number, holder in enumerate(self.holders):
            theirs = {
                **gives[holder.person],
                **{
                    want: 10 if sign > 0 else 0
                    for want, sign in holder.signs.items()
                    if want in self.length_read
                },
            }
            exact.append([weights.score(holder, sizes, theirs) for sizes in self.sizes[number]])
        return exact

    def _middle(self, plan: optimizer.Plan) -> dict[int, Fraction]:
        """Each PERSON's SCORE for this plan under the middle weights, by position: the mean of
        their SCOREs at the corners. Only the PERSONs who hold a WANT, not at 0, are in it."""
        return {
            number: sum(corners, Fraction(0)) / len(corners)
            for number, corners in enumerate(self._scored(plan)[1])
            if corners
        }

    def _total(self, plan: optimizer.Plan) -> Fraction:
        """A plan's total under the middle weights."""
        return sum(self._middle(plan).values(), Fraction(0))

    def _beats(self, plan: optimizer.Plan, other: optimizer.Plan) -> Fraction:
        """The most that another plan can beat this plan by, over every set of weights that
        agrees with everybody."""
        mine, theirs = self._scored(plan)[1], self._scored(other)[1]
        return sum(
            (
                max(then - now for now, then in zip(corners, others, strict=True))
                for corners, others in zip(mine, theirs, strict=True)
                if corners
            ),
            Fraction(0),
        )

    def _works(self, search: _Search, choice: _Choice) -> bool:
        """Whether the rules accept the solver's choice, with the WANTs it keeps as musts,
        what it spends as the most it spends, the starts it sets and the lengths it takes.
        Where they refuse it, it is learned.

        Where the choice sets starts that are not known yet, it is no plan of the rules yet:
        the starts of its PERSONs in its OPTIONs are learned, as ``_set_starts`` says, and it
        is refused. So is a choice whose plans count how long an OPTION takes, where those
        plans are not known yet: they are learned, as ``_set_lengths`` says.
        """
        if search.unknown_lengths:
            if not self._measuring(choice[0]):
                raise AssertionError("the model counts lengths that the plan does not")
            self._length_plans(choice[0])
            return False
        if search.unknown_starts:
            self._start_plans(choice[0])
            return False
        loose = search.counts_less
        lengths = () if search.plan is None else search.plan[4]
        file = optimizer.spending(optimizer.keeping(self.file, search.kept), search.spent)
        file, world = optimizer.setting(file, self.world, search.started, lengths)
        if _checked(file, world, choice, any_will_do=True, counts_less=loose) is not None:
            return True
        self.learned.append(
            (
                choice[1],
                choice[5],
                search.turned_out,
                None,
                search.kept,
                search.spent,
                search.started,
                lengths,
            )
        )
        return False

    def _start_plans(self, who: reference.Who) -> list[optimizer.Starts]:
        """The starts that the plans with these PERSONs in these OPTIONs set, as
        ``optimizer.start_plans`` gives them, each checked by the solver: none where they do
        not work. They are kept, and each model from then on has them: see ``_set_starts``."""
        if who not in self.start_sets:
            options = optimizer.to_set(self.file, who)

            def works_there(file: File) -> bool:
                return works(file, optimizer.windows_of(file, self.world, options), only=who)

            self.start_sets[who] = optimizer.start_plans(self.file, who, works_there)
        return self.start_sets[who]

    def _measuring(self, who: reference.Who) -> bool:
        """Whether the plans with these PERSONs in these OPTIONs count how long an OPTION takes
        as they take it: a preference sets its length, as ``optimizer.lengthening`` says, or
        reads it where a WANT that is a must might have a plan take it longer, as
        ``optimizer.measured`` says."""
        return bool(
            optimizer.lengthening(self.file, who) or optimizer.measured(self.file, self.world, who)
        )

    def _trying(self) -> _Solving:
        """How the plans of one choice of who takes part are tried with the solver."""
        if self.solving is None:
            self.solving = _Solving(self.file, self.world)
        return self.solving

    def _length_plans(self, who: reference.Who) -> list[optimizer.Plan]:
        """The plans with these PERSONs in these OPTIONs, whose plans count how long an OPTION
        takes, as ``optimizer.plans_that_work`` gives them: with each set of starts that
        ``_start_plans`` gives, the plans that ``_plans_at`` gives. They are kept, and each
        model from then on has them: see ``_set_lengths``."""
        if who not in self.length_sets:
            options = optimizer.to_set(self.file, who)
            every = self._start_plans(who) if options else [()]
            found = [plan for starts in every for plan in self._plans_at(who, starts)]
            self.length_sets[who] = list(dict.fromkeys(found))
        return self.length_sets[who]

    def _plans_at(self, who: reference.Who, starts: optimizer.Starts) -> list[optimizer.Plan]:
        """The plans with these PERSONs in these OPTIONs, whose plans count how long an OPTION
        takes, that set these starts, as ``optimizer.plans_of`` gives them: what each keeps and
        spends, and the lengths that each takes. None where they do not work."""
        if (who, starts) not in self.plans_at:
            file, world = optimizer.setting(self.file, self.world, starts)
            self.plans_at[who, starts] = [
                (who, keeps, spends, starts, lengths)
                for keeps, spends, lengths in optimizer.plans_of(file, world, who, self._trying())
            ]
        return self.plans_at[who, starts]

    def _set_lengths(self, search: _Search) -> list[cp_model.IntVar]:
        """The plans of the model that count how long an OPTION takes as they take it, as
        ``_measuring`` says of each choice of who takes part.

        How long such a plan takes each such OPTION depends on the ITINERARY of the plan, and
        a preference can set it, as "The lengths a plan is set at" says. So the model can say
        what such a plan delivers only where the plans of its choice of who takes part are
        known. There are two ways for such a choice:

        - Where its plans are known, as ``_length_plans`` gave them, it is one of them, or it
          is out where there are none. The plan sets its starts and its lengths, keeps what it
          keeps and spends what it spends, and delivers what it does, as ``_got`` says.
        - Otherwise its plans are not known yet. Then what it delivers of each WANT that
          reads how long such an OPTION takes is as much as the model makes it, and it comes
          by each WANT that names no counts or times as the model makes it. Such a choice is
          no plan yet: ``_works`` learns its plans and refuses it.

        Such a WANT is a like or at 0, so what it delivers only ever adds to a PERSON's SCORE,
        and a choice whose plans are not known yet comes to as much as any of its plans. This
        is constraint generation again, as for starts: see ``_set_starts``. A WANT for less
        time, or that an OPTION is over earlier, delivers no more where an OPTION takes longer
        than its shortest value, so for such a choice it delivers no more than at the
        shortest values.

        It gives the choice for each choice of who takes part whose plans are known, that the
        model's plan has it.
        """
        model, takes = search.model, search.takes
        if not self.reading:
            return []
        measured: list[cp_model.IntVar] = []
        for index, (readers, setters, stretched) in self.reading.items():
            reads = [takes[n][index] for n in readers if (n, index) not in search.left_out]
            sets = [takes[n][index] for n in setters if (n, index) not in search.left_out]
            if not reads or not (stretched or sets):
                continue
            read = model.new_bool_var(f"reads how long {index} takes")
            model.add_max_equality(read, reads)
            if stretched:
                measured.append(read)
                continue
            set_by = model.new_bool_var(f"sets how long {index} takes")
            model.add_max_equality(set_by, sets)
            both = model.new_bool_var(f"counts how long {index} takes")
            model.add_min_equality(both, [read, set_by])
            measured.append(both)
        measuring = model.new_bool_var("counts how long an OPTION takes")
        model.add_max_equality(measuring, [0, *measured])
        search.measuring = measuring
        positions = {option.id: index for index, option in enumerate(self.file.options)}
        heres: list[cp_model.IntVar] = []
        order: list[cp_model.LinearExprT] = []
        # The plans that pin how long each OPTION takes, by position. Where only a preference
        # gives the model a length for an OPTION that the solver chooses, it takes its
        # shortest value unless such a plan pins it, as the rules time it then.
        pinning: dict[int, list[cp_model.IntVar]] = {}
        for who, plans in self.length_sets.items():
            same = self._same(search, who)
            if not plans:
                model.add_bool_or([each.negated() for each in same])
                continue
            here = model.new_bool_var("has these PERSONs in these OPTIONs")
            _when(model.add_bool_and(same), here)
            _when(model.add_bool_or([each.negated() for each in same]), here.negated())
            heres.append(here)
            # Each plan's place in plan order by the lengths it takes, the shorter first.
            ranks = sorted({tuple(length for _, length in plan[4]) for plan in plans})
            chosen = [model.new_bool_var(f"is plan {place}") for place in range(len(plans))]
            model.add(sum(chosen) == here)
            for choice, plan in zip(chosen, plans, strict=True):
                _, keeps, spent, starts, lengths = plan
                for option, moment in starts:
                    index = positions[option]
                    _when(model.add(search.start[index] == moment - search.zero), choice)
                    search.pins.setdefault(index, []).append((choice, moment))
                search.starting.append((starts, choice))
                for option, length in lengths:
                    index = positions[option]
                    amount = search.length[index]
                    if isinstance(amount, int):
                        if amount != length:
                            raise AssertionError("a plan takes a length that the model does not")
                        continue
                    _when(model.add(amount == length), choice)
                    pinning.setdefault(index, []).append(choice)
                search.lengthening.append((lengths, choice))
                search.planned.append((plan, choice))
                for pair, keep in search.keep.items():
                    model.add_implication(choice, keep if pair in keeps else keep.negated())
                for (amount, unknown), most in zip(search.spends, spent, strict=True):
                    if most is None:
                        model.add_implication(choice, unknown)
                        continue
                    _when(model.add(amount == most), choice)
                    model.add_implication(choice, unknown.negated())
                order.append(ranks.index(tuple(length for _, length in lengths)) * choice)
        search.length_order = sum(order)
        known = model.new_bool_var("the plans of this choice are known")
        model.add_max_equality(known, [0, *heres])
        unmeasured = model.new_bool_var("the plans of this choice are not known yet")
        _when(model.add_bool_and([measuring, known.negated()]), unmeasured)
        _when(model.add_bool_or([measuring.negated(), known]), unmeasured.negated())
        search.unmeasured = unmeasured
        # A choice whose plans are not known yet can take any such length, as some plan of it
        # might: see ``_got_as_planned``.
        for index, (_, setters, stretched) in self.reading.items():
            amount = search.length[index]
            stretch = self.model_world.terms[self.file.options[index].id].stretch
            if stretched or not setters or isinstance(amount, int) or stretch is None:
                continue
            pins = [each.negated() for each in pinning.get(index, [])]
            _when(model.add(amount == stretch[0]), unmeasured.negated(), *pins)
        search.learn_lengths()
        self._tie_counts(search)
        return heres

    def _as_planned(
        self,
        search: _Search,
        base: Sequence[cp_model.LinearExprT],
        bounds: Sequence[tuple[int, int]],
        planned: Callable[[optimizer.Plan], Sequence[int]],
        name: str,
    ) -> list[cp_model.IntVar]:
        """Amounts of a plan of the model that count how long an OPTION takes, as
        ``_set_lengths`` says: ``base`` where the plan counts no such length, what ``planned``
        gives for each plan whose lengths are known, and any within ``bounds`` for a choice
        whose plans are not known yet."""
        model, measuring = search.model, search.measuring
        if measuring is None:
            raise AssertionError("the model says nothing of lengths")
        found: list[cp_model.IntVar] = []
        for place, (amount, (low, high)) in enumerate(zip(base, bounds, strict=True)):
            each = model.new_int_var(low, high, f"{name} {place}")
            _when(model.add(each == amount), measuring.negated())
            found.append(each)
        for plan, choice in search.planned:
            for each, value in zip(found, planned(plan), strict=True):
                _when(model.add(each == value), choice)
        return found

    def _tie_counts(self, search: _Search) -> None:
        """How a plan of the model comes by each WANT that counts in one direction, names no
        counts and reads how long an OPTION takes, for each PERSON who likes it, as
        ``_Search.count_tie`` has it, with the lengths that each plan takes, as
        ``_as_planned`` says. ``_Search.count_as_preferred`` reads them."""
        place = 0
        for want in self.file.wants:
            counts = want.counts
            if counts is None or counts.named:
                continue
            for number, person in enumerate(self.file.persons):
                if person.id not in want.likes:
                    continue
                at = place
                place += 1
                if want.id not in self.length_read or counts.more is None:
                    continue
                tie = search.count_tie(counts, number)
                if tie is None:
                    continue
                nobody, preferred = tie

                def planned(plan: optimizer.Plan, at: int = at) -> tuple[int, int]:
                    more, count = self._ties_of(plan)[0][at]
                    if count is None:
                        return 1, 0
                    return 0, -count if more else count

                unknown, value = self._as_planned(
                    search,
                    [0 if nobody is None else nobody, preferred],
                    [(0, 1), (-_LONGEST, _LONGEST)],
                    planned,
                    f"{number} counts {want.id}",
                )
                search.count_ties[want.id, number] = (unknown, value)

    def _steps_of(
        self, plan: optimizer.Plan, supposed: tuple[str, str, int] | None = None
    ) -> dict[tuple[int, str], int]:
        """What a plan delivers of each WANT that reads how long an OPTION takes, to each
        PERSON who holds it, by position, in the model's counts, as ``_scored`` counts it,
        with a FACT supposed where there is one."""
        key = (plan, supposed)
        if key not in self.planned_steps:
            file = self.file if supposed is None else optimizer.supposing(self.file, *supposed)
            gives = optimizer.delivered(file, *plan)
            found: dict[tuple[int, str], int] = {}
            for number, want in self.delivers:
                if want not in self.length_read:
                    continue
                theirs = gives[self.holders[number].person]
                summed = Fraction(theirs.get(want, 0)) * self._per(want)
                if summed.denominator != 1:
                    raise AssertionError("a plan delivers part of what the model counts")
                found[number, want] = int(summed)
            self.planned_steps[key] = found
        return self.planned_steps[key]

    def _ties_of(
        self, plan: optimizer.Plan
    ) -> tuple[list[tuple[bool | None, int | None]], list[tuple[int, int]]]:
        """How a plan comes by each WANT that counts and names no counts, and each preference
        about the time of day that names no times, as ``optimizer.plan_order`` counts them."""
        if plan not in self.planned_ties:
            who, _, _, starts, lengths = plan
            self.planned_ties[plan] = (
                optimizer.tie_counts(self.file, who, lengths),
                optimizer.tie_starts(self.file, who, starts, lengths),
            )
        return self.planned_ties[plan]

    def _behind(
        self, search: _Search, sums: Sequence[Sequence[cp_model.LinearExprT]], rivals: list[_Scores]
    ) -> cp_model.IntVar:
        """The plan's worst shortfall against these rivals in the model, and against itself:
        at least 0."""
        model = search.model
        behind = model.new_int_var(0, self.most * max(len(self.holders), 1), "behind")
        for number, rival in enumerate(rivals):
            ahead: list[cp_model.IntVar] = []
            for person, theirs in enumerate(sums):
                if not theirs:
                    continue
                most = model.new_int_var(-self.most, self.most, f"rival {number} {person}")
                for corner, each in enumerate(theirs):
                    model.add(most >= rival[person][corner] - each)
                ahead.append(most)
            model.add(behind >= sum(ahead))
        return behind

    def _candidate(
        self, left_out: list[optimizer.Plan], asked: Sequence[optimizer.Plan]
    ) -> tuple[optimizer.Plan, int] | None:
        """The plan whose worst shortfall against the rivals in the model is smallest, with
        that shortfall.

        It is neither left out nor asked about. None where no such plan works.

        Of the plans with that shortfall, one in which PERSONs take part in the fewest OPTIONs
        is asked for. A plan with one more bed or seat that adds nothing holds something
        needless. Where the candidate holds nothing needless, the search for the first plan
        within the least shortfall starts from it, and is short. On a test drive's weekend for
        three, the candidate held one bed too many, and that search went through 52 such plans
        before it found one, for 22 s, instead of 6 s.
        """
        while True:
            search, sums, _ = self._model([*left_out, *asked])
            found = search.best(self._behind(search, sums, self.rivals), floor=0, fewest=True)
            if found is None:
                return None
            choice, behind = found
            if not self._works(search, choice):
                continue
            return self._plan(search, choice), behind

    def _ahead(
        self, search: _Search, sums: Sequence[Sequence[cp_model.LinearExprT]], theirs: _Scores
    ) -> list[cp_model.IntVar]:
        """For each PERSON who holds a WANT, the most that the model's plan can beat a plan by,
        given their SCOREs for that plan in the model."""
        model = search.model
        ahead: list[cp_model.IntVar] = []
        for person, corners in enumerate(sums):
            if not corners:
                continue
            most = model.new_int_var(-self.most, self.most, f"ahead {person}")
            model.add_max_equality(
                most, [each - theirs[person][corner] for corner, each in enumerate(corners)]
            )
            ahead.append(most)
        return ahead

    def _first_within(
        self, least: Fraction, left_out: list[optimizer.Plan], needless: list[optimizer.Plan]
    ) -> optimizer.Plan | None:
        """Of the plans whose worst shortfall comes to ``least`` and that hold nothing
        needless, the one with the highest total under the middle weights, to the millionth,
        and of those the first in plan order. None where there is none.

        It is not left out. Each plan found on the way that holds something needless goes
        into ``needless``, and the model is asked again without it. A plan that holds
        something needless never comes into the ranking, so this is the same plan as the
        first of all those plans that is not needless. It is found sooner: the plan order of
        such a plan is never settled. Where many plans with the same total each hold the plan
        shown first and one more bed or seat that adds nothing, each is set aside with one
        question to the model, and not with the questions that put plans in plan order.

        The plans whose worst shortfall is known to come to ``least`` count as checked before
        the model is asked anything, as ``_highest`` has them. One of them is the plan that
        showed the least shortfall. Asked from nothing, the solver climbs to the highest total
        through plan after plan. On the slowest ranking of a Japan drive call, that took it
        1 s, three times over, and 11 s each time where other rivals were kept, as a plan
        found earlier among equals can decide. Starting from these plans, that call took 34 s
        instead of 40 s, and the rankings of that drive 247 s instead of 259 s.
        """
        # A plan whose worst shortfall comes to ``least`` is behind its rivals in the model by
        # this much at most.
        high = floor(self.per_point * (least + _HALF) + self.ahead_error)

        def build(without: Sequence[optimizer.Plan]) -> tuple[_Search, cp_model.LinearExprT]:
            search, sums, middle = self._model([*left_out, *without])
            search.model.add(self._behind(search, sums, self.rivals) <= high)
            return search, sum(middle.values())

        def comes_to_least(plan: optimizer.Plan) -> bool:
            # Whether it holds something needless is asked first: next to a plan set aside,
            # that is the cheaper question, and such a plan is set aside whatever its worst
            # shortfall.
            if self._needless(plan, [*left_out, *needless]):
                needless.append(plan)
                return False
            behind, rival = self._shortfall(plan)
            if behind > least:
                self._keep_rival(rival)
            return behind == least

        known: list[optimizer.Plan] = []
        for plan, (behind, _) in self.shortfalls.items():
            if behind == least and plan not in left_out and self._in_the_model(plan):
                if self._needless(plan, [*left_out, *needless]):
                    needless.append(plan)
                else:
                    known.append(plan)
        return self._highest_first(build, comes_to_least, known)

    def _in_the_model(self, plan: optimizer.Plan) -> bool:
        """Whether the model of the plans that might work still holds a plan that it gave.

        It no longer holds one that keeps less, or spends more, than the plans with its PERSONs
        in its OPTIONs that hold nothing needless, once those are known: see ``_keep_the_most``.
        """
        who, keeps, spent, starts, _ = plan
        if (who, starts) not in self.frontiers or self._measuring(who):
            return True
        return any(
            set(keeps) == set(kept)
            and all(
                most is None or (amount is not None and amount <= most)
                for amount, most in zip(spent, mosts, strict=True)
            )
            for kept, mosts in self.frontiers[who, starts]
        )

    def _highest(
        self,
        build: _Build,
        taken: Callable[[optimizer.Plan], bool],
        known: Sequence[optimizer.Plan] = (),
    ) -> tuple[Fraction | None, list[optimizer.Plan]]:
        """The highest total under the middle weights, to the millionth, of the plans that
        ``taken`` takes, or None where there is none, with the plans that it refused.

        ``build`` is as ``_highest_first`` has it. The highest total in the model is asked for,
        and the plan found is checked. Where the model's total leaves room for a plan with a
        higher total, to the millionth, the model is asked again for such a plan, without the
        plans already checked. ``known`` are plans that work and that ``taken`` takes: they
        count as checked before the model is asked anything.

        The same model is asked again with each plan checked or refused left out of it, for as
        long as nothing that it is built from has changed: see ``_built_from``. Then each
        question leaves out more plans, so no answer has a higher total than the one before,
        and the model is first asked for a plan with as high a total, as a plain question. On a
        test drive's ranking that refused 314 plans of the same total one after another, each
        with the plan shown first and one more bed or seat, the call took 37 s this way, and
        56 s with a new model for each question that asked for the highest total.
        """
        refused: list[optimizer.Plan] = []
        checked: list[optimizer.Plan] = []
        highest: Fraction | None = None
        low: int | None = None
        # The model, its total and what it was built from, and the least that the amount asked
        # of it can be: its answer before.
        made: tuple[_Search, cp_model.LinearExprT, tuple[int, ...]] | None = None
        floor: int | None = None
        for plan in known:
            reached = to_the_millionth(self._total(plan))
            highest = reached if highest is None else max(highest, reached)
            checked.append(plan)
        if highest is not None:
            low = ceil(self.per_point * (highest + _HALF) - self.total_error)
        while True:
            if made is None or made[2] != self._built_from():
                made, floor = (*build([*refused, *checked]), self._built_from()), None
                if low is not None:
                    made[0].model.add(made[1] >= low)
            search, total, _ = made
            found = search.best(-total, floor=floor)
            if found is None:
                return highest, refused
            choice, floor = found
            if not self._works(search, choice):
                made = None
                continue
            plan = self._plan(search, choice)
            # It is left out once it is checked: what makes it refused can leave out more.
            took = taken(plan)
            self._leave_out(search, [plan])
            if not took:
                refused.append(plan)
                continue
            reached = to_the_millionth(self._total(plan))
            highest = reached if highest is None else max(highest, reached)
            if self._comes_to(-floor + self.total_error) <= highest:
                return highest, refused
            checked.append(plan)
            low = ceil(self.per_point * (highest + _HALF) - self.total_error)
            search.model.add(total >= low)

    def _built_from(self) -> tuple[int, ...]:
        """How much is known of what a model of the plans is built from: what was learned,
        the rivals, what each choice of who takes part keeps at most and what its plans keep
        and spend, the starts that its plans set and its plans that count how long an OPTION
        takes. Each only grows, so the same numbers say that nothing has changed."""
        return (
            len(self.learned),
            len(self.rivals),
            len(self.maximal),
            len(self.frontiers),
            len(self.start_sets),
            len(self.length_sets),
        )

    def _highest_first(
        self,
        build: _Build,
        taken: Callable[[optimizer.Plan], bool],
        known: Sequence[optimizer.Plan] = (),
    ) -> optimizer.Plan | None:
        """Of the plans that ``taken`` takes, the one with the highest total under the middle
        weights, to the millionth, and of those the first in plan order. None where there is
        none.

        ``build`` makes a model with every plan that ``taken`` takes, without the plans it is
        given, and gives the total of a plan in the model. The highest total in the model is
        asked for, and the plan found is checked. Where the model's total leaves room for a
        plan with a higher total, to the millionth, the model is asked again for such a plan,
        without the plans already checked. Then the first plan in plan order whose total in
        the model could come to the highest is asked for, and checked, until one is taken and
        comes to it. ``known`` are as ``_highest`` has them.
        """
        highest, refused = self._highest(build, taken, known)
        if highest is None:
            return None
        low = ceil(self.per_point * (highest - _HALF) - self.total_error)
        while True:
            search, total = build(refused)
            search.model.add(total >= low)
            choice = search.first_in_plan_order()
            if choice is None:
                raise AssertionError("the plan with the highest total is gone")
            if not self._works(search, choice):
                continue
            plan = self._plan(search, choice)
            if taken(plan) and to_the_millionth(self._total(plan)) == highest:
                return plan
            refused.append(plan)


def _with_the_ways_that_can_start(file: File, world: World) -> World:
    """This world with no unlisted WAY, where none of them can ever be taken.

    Every WAY starts within the TRIP: no earlier than the TRIP starts, and no later than it
    ends. Where one FACT says that the ways between all PLACEs are COMPLETE, for a span that
    holds the whole TRIP, no unlisted WAY can start at any time a WAY can start. So the same
    ITINERARIES work with no unlisted WAY in the world, and they are the only ones. The model
    is much smaller without the routes that nobody can take.

    This needs both times of the TRIP and the FACT in the FILE as it is asked about. A FILE
    with one of them taken out is left as it is.
    """
    if world.unlisted is not None and not world.unlisted:
        return world
    opens, closes = file.trip_opens(), file.trip_closes()
    if opens is None or closes is None:
        return world
    whole = any(
        isinstance(fact, Complete)
        and fact.origin is None
        and fact.destination is None
        and (span := fact.fixed()) is not None
        and span[0] <= opens
        and closes <= span[1]
        for fact in file.facts
    )
    return replace(world, unlisted=frozenset()) if whole else world


def _locked_twice_at_once(file: File, world: World) -> bool:
    """Whether LOCKs put some PERSON into two OPTIONs whose times rule each other out.

    A PERSON does one OPTION after another, so the later one starts no earlier than the
    first one ends. Two OPTIONs that both start at fixed times in this world can be done in
    an order only where that holds for it, and nothing follows an OPTION with no known end.
    Where neither order holds, no ITINERARY that works in this world has the PERSON in both,
    and the LOCKs ask for both. So nothing works, and no model is needed to see it.

    Several LOCKs can name one OPTION for a PERSON. That is one OPTION, taken once.
    """
    locked: dict[str, dict[str, reference.Terms]] = {}
    for lock in file.locks:
        terms = world.terms[lock.option]
        if terms.fixed_start is not None:
            for person in lock.persons:
                locked.setdefault(person, {})[lock.option] = terms

    def follows(first: reference.Terms, then: reference.Terms) -> bool:
        if first.fixed_start is None or then.fixed_start is None or first.longest is None:
            return False
        return then.fixed_start >= first.fixed_start + first.shortest

    return any(
        not follows(one, other) and not follows(other, one)
        for theirs in locked.values()
        for one, other in combinations(theirs.values(), 2)
    )


def _has_to_take_two_apart(
    file: File, world: World, open_pairs: Sequence[tuple[str, str]] = ()
) -> bool:
    """Whether some PERSON has to take part in two OPTIONs that nobody can take part in both.

    ``reference.NoTimeBetween`` says which two OPTIONs those are in this world: neither
    leaves the time to do the other after it, by their fixed starts or their windows.
    ``_have_to_take`` says which OPTIONs a PERSON has to take part in.

    Where a PERSON has to take part in two such OPTIONs, nothing works in this world, and no
    model is needed to see it.
    """
    have_to = _have_to_take(file, world, open_pairs)
    if all(len(theirs) < 2 for theirs in have_to.values()):
        return False
    no_time = reference.NoTimeBetween(file, world)
    return any(
        no_time.apart(one, other)
        for theirs in have_to.values()
        for one, other in combinations(sorted(theirs), 2)
    )


def _have_to_take(
    file: File, world: World, open_pairs: Iterable[tuple[str, str]] = ()
) -> dict[str, set[int]]:
    """The OPTIONs each PERSON has to take part in, in every ITINERARY that works in this world.

    They are given by position in the FILE. A PERSON has to take part in an OPTION that a
    LOCK names them in. They also have to take part in the one OPTION that can meet a must of
    theirs, where only one can: one that SATISFIES the WANT in this world, or one of the
    ``open_pairs``, which may. That holds unless this world has another OPTION for the WANT
    and the PERSON. A WANT to end the TRIP at a PLACE asks for no OPTION.

    An OPTION that somebody has to take part in happens. Where it requires a CAPABILITY of one
    PERSON, and one PERSON alone has it in this world, that PERSON has to take part in it too.

    A PERSON can have to take part in more than these. Nothing here says that they do not.
    """
    position = {option.id: index for index, option in enumerate(file.options)}
    have_to: dict[str, set[int]] = {}
    for lock in file.locks:
        for person in lock.persons:
            have_to.setdefault(person, set()).add(position[lock.option])
    might = world.satisfies | frozenset(open_pairs)
    for want in file.wants:
        if not want.delivered or not want.musts:
            continue
        able = [index for option, index in position.items() if (option, want.id) in might]
        if len(able) == 1:
            for person in want.musts:
                if (want.id, person) not in world.another_option:
                    have_to.setdefault(person, set()).add(able[0])
    happening = {index for theirs in have_to.values() for index in theirs}
    for (option, capability), of in world.requires.items():
        if of == "one" and position[option] in happening:
            has = [person.id for person in file.persons if (person.id, capability) in world.has]
            if len(has) == 1:
                have_to.setdefault(has[0], set()).add(position[option])
    return have_to


class _Asking:
    """The solver's search, as ``answers.reports`` asks it, with what the check learns as it
    goes: ``_Asked``.

    It can be sent to another process, where a check works in several. It takes along the
    choices kept so far. What the solver answers there stays in that process: each search sent
    there learns from those sent before it, for as long as the process lasts, which is as long
    as the check. That saves work, and no answer turns on it.
    """

    def __init__(self) -> None:
        self.asked = _Asked()

    def __getstate__(self) -> dict[str, object]:
        return {"among": self.asked.among, "kept": self.asked.kept}

    def __setstate__(self, state: dict[str, object]) -> None:
        self.asked = _ASKED_HERE
        among = cast("tuple[tuple[str, ...], tuple[str, ...]]", state["among"])
        self.asked.take(among, cast("list[tuple[_Choice, _Ways]]", state["kept"]))

    def works(self, file: File, world: World) -> bool:
        """``works``, with what this check has learned."""
        return works(file, world, self.asked)

    def can_work(self, remaining: Remaining) -> bool:
        """``can_work``, with what this check has learned."""
        return can_work(remaining, self.asked)

    def again(self, file: File, world: World) -> bool:
        """``_works_again``, with what this check has learned."""
        return _works_again(file, world, self.asked)


class _Asked:
    """What one check has learned, so as to ask the solver less.

    ``answers`` holds what the solver answered for each model it was given before in the same
    check, by the digest of the model. A FACT that is taken out often changes nothing in the
    model: it said what the best case takes anyway. The same model has the same answer, so
    the solver is asked once. The plan is read from that answer for what is left this time,
    and checked against it.

    ``kept`` holds the choices of the solver that worked in some world of the check, by the
    rules, the latest first, each with the WAYs of that world. Many questions of a check are
    about worlds a little apart, such as one length of time and another, or one unlisted WAY
    more. Before ``works`` asks the solver about a world, the reference checker tries each
    choice kept in a world whose WAYs take as long, where this world has every unlisted WAY
    that the choice takes: the same PERSONs in each OPTION, in the same orders, by the same
    WAYs, at the times of this world. That is one ITINERARY to check, as for a choice the
    solver has just made. Where it works, an ITINERARY works, and nothing is asked. The
    search for what would be enough asks about many worlds that differ in their unlisted
    WAYs alone. On a test drive's slowest check, with lists of travel left open, a choice
    kept in another such world answered 197 of the 898 questions that went to the solver,
    and the check took 77 s instead of 105 s. The search for
    the longest a length can be tries them at lengths it has not asked about: see
    ``answers._first_failing``. Only so many are kept: ``_MOST_KEPT``. ``among`` names the
    OPTIONs and PERSONs of the FILE they are choices of, and a FILE with others starts the
    list over.
    """

    def __init__(self) -> None:
        self.answers: dict[bytes, tuple[cp_model.CpSolver, object]] = {}
        self.kept: list[tuple[_Choice, _Ways]] = []
        self.among: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())

    def works_again(self, file: File, world: World) -> bool:
        """Whether a choice kept works in this world, by the rules."""
        if _among(file) != self.among:
            return False
        ways = _ways(world)
        for kept in self.kept:
            (who, orders, by, falls, in_order, empty), theirs = kept
            if by is None or not _has_the_ways(ways, theirs, by):
                continue
            found = reference.scheduled(
                file, world, who, orders, by, None, falls, True, in_order, empty
            )
            if found is not None:
                self.kept.remove(kept)
                self.kept.insert(0, kept)
                return True
        return False

    def take(
        self, among: tuple[tuple[str, ...], tuple[str, ...]], kept: list[tuple[_Choice, _Ways]]
    ) -> None:
        """Take choices that another search kept, ahead of those kept here."""
        if not kept:
            return
        if among != self.among:
            self.among, self.kept = among, []
        self.kept = [*kept, *(each for each in self.kept if each not in kept)][:_MOST_KEPT]

    def keep(self, file: File, world: World, choice: _Choice) -> None:
        """Keep a choice that works by the rules in this world, ahead of those kept before."""
        among = _among(file)
        if among != self.among:
            self.among, self.kept = among, []
        kept = (choice, _ways(world))
        if kept in self.kept:
            self.kept.remove(kept)
        self.kept.insert(0, kept)
        del self.kept[_MOST_KEPT:]


# The WAYs of a world: the unlisted ones, how long those take, and how long each listed one
# takes.
type _Ways = tuple[frozenset[tuple[str, str]] | None, int, Mapping[str, tuple[int, int | None]]]
# A choice of the solver that the rules accepted, with the WAYs of the FILE and of the world
# it was accepted in.
type _Accepted = tuple[_Choice, tuple[Way, ...], _Ways]


_ASKED_HERE = _Asked()
"""What searches sent to this process learn, where a check works in several: ``_Asking``."""


def _ways(world: World) -> _Ways:
    """The WAYs of a world, which a route of it takes."""
    return world.unlisted, world.unlisted_takes, world.takes


def _has_the_ways(
    ways: _Ways, theirs: _Ways, by: Mapping[tuple[int, int], reference.Route]
) -> bool:
    """Whether a world with these WAYs has those that a choice kept takes, each taking as
    long as in the world it was kept in. ``by`` gives the routes of the choice."""
    if ways == theirs:
        return True
    unlisted, unlisted_takes, takes = ways
    if (unlisted_takes, takes) != theirs[1:]:
        return False
    return unlisted is None or all(
        way is not None or (origin, destination) in unlisted
        for route in by.values()
        for way, origin, destination in route
    )


def _among(file: File) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The OPTIONs and the PERSONs of a FILE, in its order."""
    return tuple(option.id for option in file.options), tuple(p.id for p in file.persons)


def _plan(search: _Search, asked: _Asked | None) -> _Choice | None:
    """A choice that works in the model of this search, or None where none does.

    Where ``asked`` already holds the solver's answer for a model with the same text, the
    choice is read from that answer. It is read through this search: two FILEs can give
    models with the same text and still take different WAYs between the same PLACEs.
    """
    if asked is None:
        return search.any()
    key = _digest(search.model)
    if key not in asked.answers:
        asked.answers[key] = search.ask()
    return search.read(*asked.answers[key])


def _digest(model: cp_model.CpModel) -> bytes:
    """A digest of what the model says: the same for two models only where they say the same.

    It is the digest of the model as the solver's library writes it out in its own binary
    form, which takes a tenth of the time of writing it as text. The library writes that
    form only into a file.
    """
    with TemporaryDirectory() as folder:
        written = Path(folder) / "model.pb"
        if not model.export_to_file(str(written)):
            raise AssertionError("the solver's library could not write out a model")
        return sha256(written.read_bytes()).digest()


def _checked(
    file: File,
    world: World,
    choice: _Choice,
    known: reference.Routes | None = None,
    any_will_do: bool = False,
    counts_less: bool = False,
) -> Itinerary | None:
    """The solver's choice, timed and checked by the reference checker.

    For the ITINERARY shown, the reference checker picks the WAYs itself, in the order of the
    rules page, from the routes already worked out. Otherwise it checks the WAYs the solver
    picked. Where a COMPLETE FACT rules an unlisted WAY out for a span, it takes that WAY
    before or after the span as the solver did, and tries no other side. The times are its
    own, by the usual rule. With ``any_will_do`` the question is only whether the choice
    works, and the first ITINERARY that the reference checker finds for it answers that.
    It then tries the OPTIONs that matter to each OBJECT in the order the solver has them
    first, and works out the hand-overs for that order itself. The solver's times keep that
    order, so the reference checker need not look for another.

    The rules refuse no choice of the solver, with one exception. ``counts_less`` says that
    the model can count less against a cap than the rules do: ``_Search`` says when. Then
    the result is None where no ITINERARY works for these PERSONs and orders. Where an
    OBJECT is can turn on the WAYs, so every choice of WAYs is tried before that is said.
    """
    who, orders, by, falls, in_order, empty = choice
    itinerary = reference.scheduled(
        file, world, who, orders, by, known, falls, any_will_do, in_order, empty
    )
    if itinerary is None and counts_less and by is not None:
        itinerary = reference.scheduled(
            file, world, who, orders, None, known, None, any_will_do, None, empty
        )
    if itinerary is None and not counts_less:
        raise AssertionError("the solver chose PERSONs and orders that the rules refuse")
    return itinerary


def _solver(
    relax: bool = True,
    least: bool = False,
    cuts: bool = True,
    probing: bool = True,
    listed_first: bool = False,
) -> cp_model.CpSolver:
    """A solver set up to give the same result every time.

    ``relax`` keeps its linear relaxation, which it needs to prove a best value in good
    time. The plain questions, with nothing to make smaller, are asked without it. On the
    trips measured that is as quick or quicker, with a model that says outright that no two
    OPTIONs of a PERSON overlap. A FILE with a cap is different: neither way is quick for
    every such question, so ``_Search._either_way`` asks it both ways in turn.

    ``least`` is for a question with something to make least. Its relaxation is the fullest
    the solver has, with the cuts it can add. A best value then needs the relaxation's bound
    to meet the best answer found, and the cuts raise that bound. On a fortnight's trip for
    one PERSON, with a hotel for each night in each of three cities and some OPTIONs that can
    start on any of twelve days, asking for the fewest OPTIONs of the plan with the highest
    total ran for more than a minute without proving it. With the cuts it took a fifth of a
    second. On small trips the cuts can cost up to twice the time.

    ``cuts`` False keeps that relaxation without the cuts. It is for the questions that fix
    many yes-or-no choices at once, with a weight for each: see ``_Search._settle``. On a
    fortnight's trip each such question took 2 to 11 s with the cuts and under a second
    without them.

    ``probing`` False makes the solver's first pass over the model, which tries out values
    of its yes-or-no choices before the search, lighter. It is for the questions that
    ``taking_part`` asks, many of them about one large model, each with little to search: see
    ``_Search.with_one_of``. Elsewhere the full pass can pay for itself: the lighter one for
    every question made some calls twice as slow.

    ``listed_first`` has the solver decide first the choices that the model lists for it, in
    the order and with the value that the list says, before it searches as it otherwise
    would: see ``_Search.with_one_of``.

    Its simplification step is switched off. In OR-Tools 9.15 that step reported that nothing
    works for a model that had an answer. A wrong "nothing works" is the one mistake nothing
    else here would catch, since a choice the solver finds is always checked by the rules.

    It calls a value the best only once it has proved that. By default it also stops when
    its bounds, held as floating-point numbers, come within a ten-thousandth of each other.
    Two whole numbers above two to the power 53 can be one floating-point number, and the
    tie break weighs up to sixty choices in one whole number. So both gap limits are zero.
    """
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.cp_model_presolve = False
    solver.parameters.absolute_gap_limit = 0.0
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.linearization_level = 2 if least else 1 if relax else 0
    if not cuts:
        solver.parameters.cut_level = 0
    if not probing:
        solver.parameters.cp_model_probing_level = 1
    if listed_first:
        solver.parameters.search_branching = cp_model.PARTIAL_FIXED_SEARCH
    return solver


def _spending_key(want: Want) -> tuple[str, str]:
    """The key of a WANT to spend less among the caps of a model: its id, and no currency."""
    return (want.id, "")


def _passed_before_buying(file: File, world: World) -> bool:
    """Whether the BOOKINGs pass a cap by themselves in this world, or might, or pass the most
    that a plan spends in the scope of a WANT to spend less, or might."""
    return bool(reference.passed_by_the_bookings(file, world)) or (
        reference.room_to_spend(file, world) is None
    )


def _when(constraint: cp_model.Constraint, *conditions: cp_model.LiteralT) -> None:
    """Make a constraint apply only when every condition holds."""
    constraint.only_enforce_if(list(conditions))  # pyright: ignore[reportUnknownMemberType]


class _Search:
    """One world as a CP-SAT model: who takes part in which OPTION, and in what order.

    With open pairs, the model stands for each world that differs only in them, and the
    solver chooses among those worlds too.

    Each PERSON's OPTIONs form a path. The path is a circuit through a starting point that stands
    for "before the first OPTION and after the last". Where the next OPTION starts somewhere
    else, WAYs take the PERSON there, by one of the routes the world has. Start times
    exist in the model only to prove that some timing fits; the times shown come from the
    reference checker.
    """

    def __init__(
        self,
        file: File,
        world: World,
        open_pairs: Sequence[tuple[str, str]] = (),
        plain: bool = False,
        learned: Sequence[_Learned] = (),
        only: reference.Who | None = None,
        gaining: Set[tuple[int, int]] = frozenset(),
        keeping: Sequence[tuple[str, str]] = (),
    ) -> None:
        """Build the model of this world.

        With ``only``, the model has these PERSONs in these OPTIONs and nobody else in them,
        in the FILE's order of OPTIONs. ``gaining`` holds each PERSON and OPTION, by position
        in the FILE, where the PERSON gains by taking part for what the OPTION delivers to
        them. The model never leaves such a stay out.

        ``open_pairs`` are left to the solver: each an OPTION and a WANT, and whether the
        OPTION SATISFIES the WANT. The world must say that they do not. ``plain`` says that
        the model is for the plain question whether anything works, with nothing to make
        smaller. ``keeping`` holds likes and dislikes of WANTs about the whole ITINERARY,
        each a WANT and the PERSON: the solver chooses whether to keep each, and where it
        does, the WANT is a must for them, or a must-not for a dislike.

        The model says what the rules say, with two exceptions: ``_place_the_objects`` can
        count less against a cap than the rules do, and the model counts nothing against a
        cap on a PERSON. Then ``counts_less`` says so. A
        choice of the solver that the rules refuse is then no mistake. It goes into
        ``learned``, and the next model leaves out each choice in there. So where the
        solver finds no choice, none works.

        A choice that the rules accept can be one that the model ranks too well. The model
        thought that it works with fewer WAYs than the rules need for it: its own plan for
        the choice passes a cap by the rules' count. Then ``learned`` holds what rules 4
        and 5 count for the plan that the rules make of the choice, and the next model
        gives the choice no less. So the first choice whose plan counts what the model
        thought is the first by the rules.

        Where the FILE has WANTs to spend less, ``spends`` holds what a plan of the model
        spends in the scope of each, with the choice that nobody knows it, and ``spent``
        what the last answer spends there, as ``reference.Spent`` has it.
        """
        self.file, self.world, self.plain, self.only = file, world, plain, only
        self.gaining = gaining
        # For each WANT to be together, by its id, and each PERSON who likes it, by position,
        # once it is asked for: how many times a plan of the model has them apart, as
        # ``apart_of`` gives it.
        self.split: dict[tuple[str, int], cp_model.LinearExprT] = {}
        # Whose cost a place is turns on who shares it: the rules count that for each choice.
        # The reference scheduler checks the sale time against the actual first
        # use of each purchased place, including a package used only in part.
        self.counts_less = bool(file.person_caps or file.purchase_times)
        # The model chooses each purchase where a cap counts some, or a WANT to spend less
        # counts what is bought.
        self.priced = bool(file.caps or file.spending)
        self._offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}
        # Each OFFER whose expiry moves with the plan, with the OPTION it counts from and the
        # earliest start of that OPTION at which it is open, and the choice that it is open.
        self.kept_open = {
            offer: (option, earliest)
            for offer, option, earliest in reference.kept_open(file, world)
        }
        self.open: dict[str, cp_model.IntVar] = {}
        # For each WANT to spend less, by its key: each purchase of a place whose price
        # nobody knows, in its scope.
        self.unpriced: dict[tuple[str, str], list[cp_model.IntVar]] = {}
        self.spent: reference.Spent = ()
        # The least that rules 4 and 5 count in this model, once ``first_in_file_order``
        # has worked it out.
        self.fewest: int | None = None
        self.model = cp_model.CpModel()
        # The values of the last answer to a question with something to make least, and the
        # solver that gave it: see ``_least``.
        self.guess: list[int] = []
        self.answered: cp_model.CpSolver | None = None
        # The choice for each open pair, and the pairs that held in the last answer.
        self.does = {
            pair: self.model.new_bool_var(f"{pair[0]} satisfies {pair[1]}") for pair in open_pairs
        }
        self.turned_out: frozenset[tuple[str, str]] = frozenset()
        # The choice for each like and dislike of a WANT about the whole ITINERARY, whether
        # it is kept, and those kept in the last answer.
        self.keep = {
            pair: self.model.new_bool_var(f"keeps {pair[0]} for {pair[1]}") for pair in keeping
        }
        self.kept: frozenset[tuple[str, str]] = frozenset()
        # The starts that a plan of the model can set, each with the choice that it sets them,
        # and those set in the last answer: see ``_Ranking._set_starts``. For each OPTION, by
        # position, each choice that sets its start, with the time it sets.
        self.starting: list[tuple[optimizer.Starts, cp_model.IntVar]] = []
        self.setting_of: dict[tuple[_Who, optimizer.Starts], cp_model.IntVar] = {}
        # For each OPTION whose start a plan can set at a time that somebody named, by
        # position, each such time with the choice that sets it there. Each choice that the
        # start is not known yet, and whether the last answer has one.
        self.named: list[tuple[int, int, cp_model.IntVar]] = []
        self.unsettled: list[cp_model.IntVar] = []
        self.unknown_starts = False
        self.started: optimizer.Starts = ()
        self.pins: dict[int, list[tuple[cp_model.IntVar, int]]] = {}
        # The plans whose lengths are known that a choice of the model can be, each with the
        # choice that it is that plan, and the lengths that each takes, with the same choice:
        # see ``_Ranking._set_lengths``. Whether the choice counts how long an OPTION takes as
        # it takes it, and whether its plans are not known yet. The plan of the last answer,
        # where it is one of those, and whether its plans were not known yet.
        self.planned: list[tuple[optimizer.Plan, cp_model.IntVar]] = []
        self.lengthening: list[tuple[optimizer.Lengths, cp_model.IntVar]] = []
        self.measuring: cp_model.IntVar | None = None
        self.unmeasured: cp_model.IntVar | None = None
        self.plan: optimizer.Plan | None = None
        self.unknown_lengths = False
        # How a plan of the model comes by each WANT that counts, names no counts and reads
        # how long an OPTION takes, for a PERSON who likes it, by its id and their position,
        # as ``count_tie`` has it. And each such plan's place in plan order by its lengths.
        self.count_ties: dict[tuple[str, int], tuple[cp_model.IntVar, cp_model.IntVar]] = {}
        self.length_order: cp_model.LinearExprT = 0
        # What each OPTION, by position, delivers of each preference about the time of day that
        # names its times, by its id: see ``_Ranking._start_value``.
        self.start_values: dict[tuple[str, int], cp_model.LinearExprT] = {}
        # How a plan comes by each preference about the time of day that names no times, as
        # ``optimizer.tie_starts`` orders it: for each, which kind of start it counts and how
        # it comes by it, lower first. And for each OPTION whose start a plan can set, by
        # position, the choices that a PERSON who likes a preference that counts it takes part.
        self.tie_starts: list[tuple[cp_model.LinearExprT, cp_model.LinearExprT]] = []
        self.settable: list[tuple[int, list[cp_model.IntVar]]] = []
        # For each OPTION, by position, the pairs that the WANTs ask to share a place there or
        # not to, once ``_asked_to_share`` has worked them out.
        self._pairs: dict[int, tuple[_Pairs, _Pairs]] = {}
        # For each OPTION that a limit for each day counts, the choice of its day.
        self._days: dict[int, list[tuple[int, cp_model.IntVar]]] = {}
        self._read_the_world()
        self._count_time()
        self._choose_who_takes_part()
        self.bounds = [self._start_bounds(index) for index in range(len(file.options))]
        self._rule_out_what_overlaps()
        for index in range(len(file.options)):
            lasts = None if self.endless[index] else self.lasts[index]
            length = None if self.endless[index] else self.length[index]
            self._keep_within_the_trip(self.start[index], length, self.used[index])
            self._keep_within_a_window(index, lasts)
        self._keep_the_ties()
        self.follows: list[dict[tuple[int, int], cp_model.IntVar]] = []
        self.nothing: list[cp_model.IntVar] = []
        # For each PERSON, the routes between two OPTIONs in different PLACEs, each with the
        # choice that takes it.
        self.routes: list[dict[tuple[int, int], _Taken]] = []
        self.legs: list[tuple[cp_model.IntVar, int]] = []  # a route taken, and how many WAYs it has
        # When an unlisted WAY of a route starts, where a COMPLETE FACT could rule it out: for
        # the choice that takes the route, the route and the place of the WAY in it.
        self.moments: dict[tuple[int, reference.Route, int], cp_model.LinearExprT] = {}
        self.known = reference.Routes(file, world)
        # For each OBJECT and each OPTION that can hand it over, the choice for each PERSON
        # that they take it there.
        self.given_to: dict[tuple[str, int], list[cp_model.IntVar]] = {}
        # The earliest anything is at each PLACE, setting out from a PLACE at a time or at
        # any time.
        self._crossing: dict[tuple[str, int | None], dict[str, int]] = {}
        self._legs: dict[str, list[tuple[str, int, int | None]]] | None = None
        self._closed: dict[tuple[str, str], list[tuple[int, int]]] = {}
        self._worth_trying: dict[tuple[str, str, bool], list[reference.Route]] = {}
        for number in range(len(file.persons)):
            self._lay_out_path(number)
        for thing, matter in self.matters.items():
            self._follow(thing, matter)
        if world.offered:
            self._place_the_objects()
            self._hold_to_the_caps()
        self._count_spending()
        # What the rules said of choices whose plans take lengths: see ``learn_lengths``.
        self.waiting: list[_Learned] = []
        for each in learned:
            if each[7]:
                self.waiting.append(each)
            else:
                self._learn(*each)

    def _counted(self) -> cp_model.LinearExprT:
        """What rules 4 and 5 make least, as one number: ``_counted`` says what it is."""
        ways_taken = sum(route * length for route, length in self.legs)
        taking_part = sum(each for row in self.takes for each in row) + ways_taken
        return taking_part * (len(self.file.options) + 1) + sum(self.used)

    def _learn(
        self,
        orders: _Orders,
        empty: _Empty,
        held: Set[tuple[str, str]],
        counted: int | None,
        kept: Set[tuple[str, str]],
        spent: reference.Spent = (),
        starts: optimizer.Starts = (),
        lengths: optimizer.Lengths = (),
    ) -> None:
        """What the rules said of one choice: each PERSON does these OPTIONs in this order,
        and these OPTIONs happen with nobody in them.

        With no number, the rules refuse the choice, and no answer has it. With a number,
        rules 4 and 5 count that much for the choice, and no answer has it with less.
        Every other choice stays as it was. A PERSON's order is the arcs of their path,
        and an OPTION that nobody does happens or not. The rules spoke of the world where
        the open pairs in ``held`` hold and the others do not, so this is about the choice
        with those pairs only. They spoke of the choice with the WANTs in ``kept`` as musts.
        Each more WANT kept asks more, so this is about the choice wherever it keeps those.
        Where ``spent`` holds an amount for a WANT to spend less, they spoke of the choice
        spending no more than that in its scope. Spending less asks more, so this is about
        the choice wherever it spends no more. Where ``starts`` sets when OPTIONs start, they
        spoke of the choice with those starts only, and where ``lengths`` sets how long
        OPTIONs take, of the choice with those lengths only: of the plans in ``lengthening``
        that take them.
        """
        count = len(self.file.options)
        same: list[cp_model.LiteralT] = []
        differs: list[cp_model.LiteralT] = []

        def holds(choice: cp_model.IntVar, yes: bool = True) -> None:
            same.append(choice if yes else choice.negated())
            differs.append(choice.negated() if yes else choice)

        for number, order in enumerate(orders):
            follows = self.follows[number]
            if not order:
                holds(self.nothing[number])
                continue
            for here, there in pairwise((count, *order, count)):
                holds(follows[here, there])
        attended = {index for order in orders for index in order}
        for index in range(count):
            if index not in attended:
                holds(self.used[index], index in empty)
        for pair, does in self.does.items():
            holds(does, pair in held)
        for pair in kept:
            holds(self.keep[pair])
        for (amount, unknown), most in zip(self.spends, spent, strict=False):
            if most is None:
                continue
            # The choice spends more than that here, or an amount that nobody knows.
            more = self.model.new_bool_var(f"spends more than {most}")
            _when(self.model.add(amount >= most + 1), more, unknown.negated())
            differs.append(more)
        positions = {option.id: index for index, option in enumerate(self.file.options)}
        for option, moment in starts:
            start = self.start[positions[option]]
            then = self.model.new_bool_var(f"{option} starts at {moment}")
            _when(self.model.add(start == moment - self.zero), then)
            _when(self.model.add(start != moment - self.zero), then.negated())
            holds(then)
        if lengths:
            taking = [chosen for each, chosen in self.lengthening if each == lengths]
            then = self.model.new_bool_var(f"takes {lengths}")
            self.model.add_max_equality(then, [0, *taking])
            holds(then)
        if counted is None:
            self.model.add_bool_or(differs)
        else:
            _when(self.model.add(self._counted() >= counted), *same)

    def learn_lengths(self) -> None:
        """What the rules said of choices whose plans take lengths, once ``lengthening`` holds
        the plans that take them."""
        for each in self.waiting:
            self._learn(*each)
        self.waiting = []

    def _read_the_world(self) -> None:
        """What the world says about each OPTION and WAY."""
        file, world = self.file, self.world
        self.terms = [world.terms[option.id] for option in file.options]
        self.no_time = reference.NoTimeBetween(file, world)
        self.have_to = _have_to_take(file, world, self.does)
        self.usable = [
            each.fixed_start is not None or each.free_start or each.tied is not None
            for each in self.terms
        ]
        # Where another transfer brings an OBJECT, the model does not follow it. An OPTION
        # that takes it along with no choice, or might, cannot happen where it needs a right
        # for the OBJECT and nothing covers it: the transfer puts the OBJECT at hand, and
        # no transfer covers it. That holds with PERSONs in the OPTION and with nobody.
        self.cannot_happen = {
            index
            for index, option in enumerate(file.options)
            if any(
                reference.taken_with_no_right(world, option.id, thing.id) for thing in file.objects
            )
        }
        self.endless = [each.longest is None for each in self.terms]
        self.moves = [option.origin != option.destination for option in file.options]
        self.lasts = [each.shortest for each in self.terms]
        self.margins = [each.margin for each in self.terms]
        # How long each WAY takes. None: there is no limit, and nobody knows when it ends.
        self.way_lasts: dict[str | None, int | None] = {None: world.unlisted_takes}
        for way in file.ways:
            shortest, longest = world.takes[way.id]
            self.way_lasts[way.id] = None if longest is None else shortest
        unlisted = world.unlisted is None or bool(world.unlisted)
        self.facts = [fact for fact in file.facts if isinstance(fact, Complete)] if unlisted else []
        # Each OBJECT that some OPTION requires or refuses in this world, unless another
        # transfer brings it, with the OPTIONs that matter to it: those that require it,
        # refuse it or do something with it, by position in the FILE. Where an OBJECT is
        # turns on nothing else.
        self.matters: dict[str, list[int]] = {}
        # Where an OPTION needs a right for an OBJECT and nothing covers the OBJECT, nobody
        # who takes part has it and it is not handed over there, as where the OPTION
        # refuses it. It is not carried there either.
        self.barred = world.refuses | world.uncovered
        # Where only a place of an OFFER covers the OBJECT, it takes one in those cases,
        # and the place is paid for. So where the OBJECT is matters there too.
        checked = world.needs | self.barred | world.offered
        # The choice that an OBJECT takes a place of an OFFER in an OPTION, by the OBJECT
        # and the position of the OPTION in the FILE.
        self.places: dict[tuple[str, int], cp_model.IntVar] = {}
        # The choice that the OBJECT is sure to take that place: it is there whatever turns
        # out to be so.
        self.sure: dict[tuple[str, int], cp_model.IntVar] = {}
        # Each OBJECT that nothing moves and of which nobody knows where it starts, with
        # the PERSONs who might have it, by position in the FILE. One of them has it all
        # through a plan, or none of them does.
        self.still: dict[str, list[int]] = {}
        for thing in file.objects:
            touched = [
                index
                for index, option in enumerate(file.options)
                if (option.id, thing.id) in checked or (option.id, thing.id) in world.does
            ]
            asked = any((option.id, thing.id) in checked for option in file.options)
            if asked and thing.id not in world.brought:
                self.matters[thing.id] = touched

    def _count_time(self) -> None:
        """When each OPTION starts, and its turn among OPTIONs that share an instant.

        The model counts time from the earliest fixed time, to keep its numbers small. Every
        start that matters lies within ``room`` of a fixed start or of the end of a span. A start
        is a plain number where a FACT fixes it for good, and the solver's otherwise.
        """
        model, options, terms, world = self.model, self.file.options, self.terms, self.world
        fixed = [each.fixed_start for each in terms if each.fixed_start is not None]
        spans = [
            moment
            for fact in self.facts
            for moment in (
                None if fact.earliest is None else fact.earliest - 1,
                None if fact.latest is None else fact.latest + 1,
            )
            if moment is not None
        ]
        spans += [
            bound
            for bound in (self.file.trip_opens(), self.file.trip_closes())
            if bound is not None
        ]
        # A time of a window counts like a fixed time: a start can be held to it. So does the
        # earliest start at which an OFFER whose expiry moves with the plan is open.
        spans += [
            moment
            for each in terms
            for window in each.windows
            for moment in (window.earliest, window.latest, window.ends_by)
            if moment is not None
        ]
        spans += [earliest for _, earliest in reference.sale_limits(self.file, self.world)]
        # The dates of a WANT about when an OPTION starts or is over hold it like a window.
        spans += [
            moment
            for want in self.file.wants
            if want.time_of_day is not None and want.musts
            for moment in want.time_of_day.dated()
        ]
        # So do the days of a limit from below for each day.
        spans += [
            moment
            for want in self.file.wants
            if want.at_least is not None and want.at_least.stretch is not None and self._asks(want)
            for moment in reference.days_from_below_hold(self.file, want.at_least.stretch)
        ]
        self.zero = min([*fixed, *spans], default=0)
        room = sum(each.shortest for each in terms) + sum(each.margin or 0 for each in terms) + 1
        # OPTIONs that a PERSON is to spend at least so long in take no more than that much
        # longer than their shortest in the plan with the shortest lengths that works.
        room += sum(
            want.at_least.seconds
            * (
                1
                if want.at_least.stretch is None
                else len(self.file.days_from_below(want.at_least.stretch))
            )
            for want in self.file.wants
            if want.musts and want.at_least is not None and want.at_least.seconds is not None
        )
        # A start tied to another's is so far from it, and so is one that a window holds to
        # another's.
        room += sum(abs(each.tied[1]) for each in terms if each.tied is not None)
        room += sum(
            abs(moves[1]) + each.shortest
            for each in terms
            for window in each.windows
            for moves in window.moves
            if moves is not None
        )
        # So is a step from a time of the TRIP that moves with the plan, and a WAY from the
        # OPTION that an end of a span which moves with the plan counts from.
        room += sum(abs(each.moves[1]) for each in self.file.trip_moves() if each.moves)
        room += sum(
            abs(moves[1]) + 1 for fact in self.facts for moves in fact.moves if moves is not None
        )
        slowest = max([world.unlisted_takes, *(shortest for shortest, _ in world.takes.values())])
        # Travel after each OPTION, and at each end of a path that the FILE gives an end. A
        # WANT gives a path an end only for a PERSON for whom it is a must, or for whom the
        # model may keep it.
        ends = any(isinstance(fact, StartsFrom) for fact in self.file.facts)
        ends += any(want.ends_at is not None and self._asks(want) for want in self.file.wants)
        room += (len(options) + ends) * max(len(self.file.places), 1) * slowest
        # A limit for each day can move an OPTION on to another day, and a WANT about the
        # time of day to another time: by no more days than the rule for start times tries.
        each_day = len(self._counted_each_day())
        timed, over = len(self._counted_by_the_clock()), len(self._counted_by_the_clock(True))
        longer = sum(each.stretch is not None for each in terms)
        if each_day or timed or over:
            room += reference.most_days_on(each_day, timed, over, longer) * _LONGEST_DAY
        self.room = room
        self.earliest, self.latest = -room, max([*fixed, *spans], default=0) - self.zero + room
        if self.latest + room >= _FURTHEST:
            raise DoesNotFit("the times this TRIP can reach are too far apart")

        self.start = [
            model.new_int_var(self.earliest, self.latest, f"start {option.id}")
            if each.fixed_start is None
            else model.new_constant(each.fixed_start - self.zero)
            for option, each in zip(options, terms, strict=True)
        ]
        # How long each OPTION takes: its shortest value, or where a plan can rely on a longer
        # one, as ``reference.Terms.stretch`` says, a length the solver chooses in that range.
        # Everything that counts from the end of an OPTION counts with this length. What only
        # says outright what the rest already holds counts with the shortest, ``lasts``.
        self.length: list[_Amount] = []
        self.most_length: dict[int, int] = {}  # the most each such length can be
        # The time each OPTION whose length the solver chooses spends where a literal holds,
        # one variable for each pair, so that every limit on the time counts the same one.
        self.time_spent: dict[tuple[int, int], cp_model.IntVar] = {}
        for index, (option, each) in enumerate(zip(options, terms, strict=True)):
            if each.stretch is None:
                self.length.append(each.shortest)
                continue
            least, most = each.stretch
            most = max(least, self.latest - self.earliest if most is None else most)
            self.most_length[index] = most
            self.length.append(model.new_int_var(least, most, f"length {option.id}"))
        last = max(len(options) - 1, 0)
        self.turn = [model.new_int_var(0, last, f"turn {option.id}") for option in options]

    def _choose_who_takes_part(self) -> None:
        """Who takes part in each OPTION. LOCKs are honored, and an unusable OPTION is left out."""
        model, file = self.model, self.file
        self.takes = [
            [model.new_bool_var(f"takes {person.id} {option.id}") for option in file.options]
            for person in file.persons
        ]
        self.used = [model.new_bool_var(f"used {option.id}") for option in file.options]
        self.left_out: set[tuple[int, int]] = set()  # each PERSON and OPTION that is ruled out
        # Each PERSON and OPTION that the model keeps only for what the OPTION delivers to the
        # PERSON. Without such a stay, a plan that works still works.
        self.for_what_it_delivers: set[tuple[int, int]] = set()
        meets = self._hold_to_the_wants()
        carries = self._could_carry()
        supplies = self._could_supply(meets, carries)
        # An OPTION can happen with nobody in it. The model leaves that open only where it
        # can serve a purpose, as ``could_run_alone`` says: any other OPTION happens just
        # where a PERSON takes part.
        alone = set(reference.could_run_alone(file, self.world))
        anchors = file.anchors
        for index, option in enumerate(file.options):
            if index in alone:
                for row in self.takes:
                    model.add_implication(row[index], self.used[index])
            else:
                model.add_max_equality(self.used[index], [0, *(row[index] for row in self.takes)])
            if index in self.cannot_happen:
                model.add(self.used[index] == 0)
            for number, person in enumerate(file.persons):
                takes = self.takes[number][index]
                asked = any(
                    lock.option == option.id and person.id in lock.persons for lock in file.locks
                )
                if asked:
                    model.add(takes == 1)
                # A PERSON gains nothing by staying somewhere unless a LOCK asks them to, the
                # stay could meet a must of theirs, they have a CAPABILITY that the stay
                # requires of one PERSON, they can have an OBJECT that the stay requires,
                # hands over, keeps or carries: they can bring it, take it or leave it there,
                # or they can pay for a place there that others share, or the start of another
                # OPTION or a time of its window counts from the stay's: the stay gives it, or
                # a WANT to be together that is a must can ask them to be there. Without the
                # stay they are in the same PLACE at the same times, and every CONSTRAINT is
                # as easy to meet or easier. So the model leaves such stays out.
                if self.only is not None:
                    # The plan is given. An OPTION that cannot happen leaves it no answer.
                    if person.id not in self.only[index]:
                        self._rule_out(number, index)
                        continue
                    model.add(takes == 1)
                    if not self.usable[index]:
                        model.add(takes == 0)
                    continue
                wanted = index in meets[number] or (number, index) in supplies
                wanted = wanted or (number, index) in carries or self._could_pay(number, index)
                wanted = wanted or option.id in anchors or (number, index) in self.joining
                left = not self.moves[index] and not asked and not wanted
                if self.usable[index] and left and (number, index) in self.gaining:
                    self.for_what_it_delivers.add((number, index))
                elif not self.usable[index] or left:
                    self._rule_out(number, index)
        self._hold_to_the_requirements()
        self._hold_to_the_rights()

    def _could_pay(self, number: int, index: int) -> bool:
        """Whether this PERSON can pay for a place of this OPTION that others could share.

        The place might cost something, and a BUDGET that lists the PERSON can pay for it. It
        might list nobody else who takes part, so the PERSON can gain by coming to share it.
        """
        world, person = self.world, self.file.persons[number].id
        return any(
            offer.holds > 1
            and (offer.price is None or offer.price.amount > 0)
            and (offer.id, person) in world.payable
            for offer in self.file.offers(self.file.options[index].id)
        )

    def _could_carry(self) -> set[tuple[int, int]]:
        """Each PERSON and OPTION where the PERSON can gain by taking part because of an OBJECT.

        The OPTION requires the OBJECT, hands it over, keeps it or carries it, and the PERSON
        can have the OBJECT at some time: so they can bring it, take it or leave it there. A
        PERSON can have it who has it when the TRIP starts, or might, or who can take part
        in an OPTION that hands it over. Nobody comes to have it by a carry. Nobody else
        ever has it, so whether they take part in a stay changes nothing about where the
        OBJECT is: a stay that carries an OBJECT that lies there leaves it where it lay.
        An OPTION that moves is different, and the model leaves nobody out of one.

        An OPTION that only might keep the OBJECT gives nobody a reason. Where whoever has
        the OBJECT stays out of it, the OBJECT might be in fewer places afterwards. It is
        at hand wherever it was at hand with more, and no PERSON has it who did not have it
        with more. An OPTION that refuses the OBJECT gives nobody a reason either. Nobody
        who has the OBJECT takes part in it, and nobody takes the OBJECT there, so whoever
        comes changes nothing about where the OBJECT is. Whoever has to leave the OBJECT
        somewhere first has their reason for the stay that keeps it.

        ``self.holders`` keeps, for each OBJECT that matters, the PERSONs who can have it.
        """
        file, world = self.file, self.world
        everybody = range(len(file.persons))
        self.holders: dict[str, set[int]] = {}
        carries: set[tuple[int, int]] = set()
        for thing, matter in self.matters.items():
            holders = set(self._might_start_with(thing))
            gain: list[int] = []
            for index in matter:
                option = file.options[index].id
                does = world.does.get((option, thing), "nothing")
                if (option, thing) in self.barred:
                    continue
                if does in ("hands_over", "any"):
                    holders |= {n for n in everybody if not self._shut_out(n, index)}
                acts = does in ("hands_over", "keeps", "carries", "any")
                if (option, thing) in world.needs or acts:
                    gain.append(index)
            self.holders[thing] = holders
            carries.update((number, index) for number in holders for index in gain)
        return carries

    def _might_start_with(self, thing: str) -> list[int]:
        """The PERSONs who might have an OBJECT when the TRIP starts, by position in the FILE.

        The PERSON that the world says has it. Everybody, where the world leaves the start
        to pick, and where nobody knows where the OBJECT starts.
        """
        start = self.world.starts.get(thing)
        return [
            number
            for number, person in enumerate(self.file.persons)
            if start is None or start.person == person.id
        ]

    def _shut_out(self, number: int, index: int) -> bool:
        """Whether this PERSON takes no part in this OPTION, whoever else does.

        The OPTION cannot happen, a must-not keeps the PERSON out of it, they lack a
        CAPABILITY that it requires of each PERSON, or it needs a right that they do not have
        and can pay for no place of. More than this can keep a PERSON out. This only says who
        is sure to be out, so that the model can leave out what turns on them.
        """
        file, world = self.file, self.world
        option, person = file.options[index].id, file.persons[number].id
        if not self.usable[index] or (number, index) in self.left_out:
            return True
        for (asking, capability), of in world.requires.items():
            if asking == option and of == "each" and (person, capability) not in world.has:
                return True
        if option not in world.needs_right or (option, person) in world.rights:
            return False
        offers = [offer for offer in file.offers(option) if offer.id not in world.closed]
        if any(offer.holds > 1 for offer in offers):
            # A PERSON who can pay for no place can still share one that another pays for.
            return False
        return not any((offer.id, person) in world.payable for offer in offers)

    def _could_supply(
        self, meets: Sequence[set[int]], carries: Set[tuple[int, int]]
    ) -> set[tuple[int, int]]:
        """Each PERSON and stay where the PERSON may have to come to meet a requirement.

        The stay requires a CAPABILITY of one PERSON, and the PERSON has it. Two cases are
        left out. Nobody comes where nobody else has a reason to be there: a LOCK, a must
        that the stay could meet, as ``meets`` says for each PERSON, what the stay delivers
        to a PERSON who gains by it, as ``gaining`` says, or an OBJECT that they can bring,
        take or leave there, as ``carries`` says. Without them the stay need not happen at
        all. And nobody comes for a CAPABILITY that a PERSON whom a LOCK names in
        the stay has: that requirement is met whenever the stay happens.

        An OPTION that moves is in the result too, and nothing reads it there: the model
        leaves nobody out of one.
        """
        file, world = self.file, self.world
        position = {option.id: index for index, option in enumerate(file.options)}
        locked: dict[str, set[str]] = {}
        for lock in file.locks:
            locked.setdefault(lock.option, set()).update(lock.persons)
        happens = {index for theirs in meets for index in theirs}
        happens |= {index for _, index in carries}
        # A PERSON who gains by a stay can be there for that alone, and the stay then needs
        # whoever has the CAPABILITY as much.
        happens |= {index for _, index in self.gaining}
        supplies: set[tuple[int, int]] = set()
        for (option, capability), of in world.requires.items():
            index = position[option]
            named = locked.get(option, set())
            if of != "one" or not (named or index in happens):
                continue
            if any((person, capability) in world.has for person in named):
                continue
            supplies.update(
                (number, index)
                for number, person in enumerate(file.persons)
                if (person.id, capability) in world.has
            )
        return supplies

    def _hold_to_the_requirements(self) -> None:
        """Each requirement of an OPTION is met by the PERSONs who take part in it.

        Where an OPTION requires a CAPABILITY of each PERSON, nobody without it takes part.
        Where it requires it of one PERSON, it happens only with a PERSON who has it.
        """
        model, file, world = self.model, self.file, self.world
        position = {option.id: index for index, option in enumerate(file.options)}
        for (option, capability), of in world.requires.items():
            index = position[option]
            able = [
                n for n, person in enumerate(file.persons) if (person.id, capability) in world.has
            ]
            if of == "one":
                model.add_bool_or(
                    [self.used[index].negated(), *(self.takes[n][index] for n in able)]
                )
                continue
            for number in range(len(file.persons)):
                if number not in able and (number, index) not in self.left_out:
                    self._rule_out(number, index)

    def _follow(self, thing: str, matter: Sequence[int]) -> None:
        """One OBJECT is at hand where it is required or handed over, and nobody has it where
        an OPTION refuses it.

        The OPTIONs that matter to it and happen form a path, in the order they happen: a
        circuit through a point that stands for the start of the TRIP. An OPTION that comes
        later on the path has a later turn and starts no earlier. Each PERSON's own order
        gives turns too, so the path keeps to every one of them.

        Along the path the model carries where the OBJECT might be: with each PERSON, at each
        PLACE where one of these OPTIONs starts, in each OPTION that carries it, or somewhere
        else. That is one place in a possible world, and several where an OPTION might keep
        the OBJECT. An OPTION that requires the OBJECT needs each of those places at hand:
        a PERSON who takes part, or the PLACE where it starts. So does a hand-over, and
        after it the PERSON who took the OBJECT has it. So does a carry, and after it the
        OBJECT is in the OPTION. An OPTION that refuses the OBJECT needs none of those
        places to be a PERSON who takes part. An OPTION that keeps it moves it from whoever
        takes part to the PLACE where the OPTION starts. Where the world leaves the start
        to pick, the solver picks it, and where an OPTION might do anything, the solver
        picks what it does. Where nobody knows where the OBJECT starts, it might be in
        every place at once.

        An OBJECT that is in an OPTION lies at the PLACE where that OPTION ends once it is
        over. So an OPTION on the path can find it there, where it starts no earlier than
        that end. The solver picks which OPTION does. The rules ask that only of the first
        OPTION that uses the OBJECT. An OPTION before it does nothing with the OBJECT
        either way, so the model lets any OPTION find it there, and the same plans work.

        The reference checker works out the order, the hand-overs and the carries again for
        the choice the solver makes, and checks them. So this only has to say when some
        order, some hand-overs and some carries work.
        """
        model, file, world = self.model, self.file, self.world
        options = file.options
        moves = any((option.id, thing) in world.does for option in options)
        carriers = [
            index
            for index in matter
            if world.does.get((options[index].id, thing))
            in ("carries", "any", "might_take", "might_carry")
        ]
        picked = thing in world.starts_anywhere and thing not in world.starts
        if not picked and not carriers and not (moves and self.holders[thing]):
            # Nothing does anything with it, or nobody can ever have it and nothing carries
            # it. So it stays where it starts. An OPTION that requires it happens only
            # there, or with the PERSON who has it. Nobody who has it, or might, takes part
            # in an OPTION that refuses it. Where nobody knows where it starts, it is at
            # hand for nothing, and everybody might have it.
            start = world.starts.get(thing, Where())
            might_have = [self.takes[number] for number in self._might_start_with(thing)]
            holder = might_have if start.person is not None else []
            if thing not in world.starts:
                self.still[thing] = self._might_start_with(thing)
            for index in matter:
                required = (options[index].id, thing) in world.needs
                if required and start.place != options[index].origin:
                    model.add_bool_or([self.used[index].negated(), *(row[index] for row in holder)])
                if (options[index].id, thing) in self.barred:
                    for row in might_have:
                        model.add(row[index] == 0)
                if (options[index].id, thing) in world.offered:
                    # It takes a place where a PERSON who has it, or might, takes part. That
                    # is sure where the world says who has it.
                    for row in might_have:
                        model.add_implication(row[index], self._takes_a_place(thing, index))
                    for row in holder:
                        model.add_implication(row[index], self._surely_takes_a_place(thing, index))
            return
        origins = {options[index].origin for index in matter}
        spots = [
            *(Where(person=person.id) for person in file.persons),
            *(Where(place=place.id) for place in file.places if place.id in origins),
            Where(),
            *(Where(option=options[index].id) for index in carriers),
        ]
        somewhere_else = spots.index(Where())

        def some(what: str) -> list[cp_model.IntVar]:
            return [model.new_bool_var(f"{thing} {what} {n}") for n in range(len(spots))]

        # Where it starts. A PLACE where none of these OPTIONs starts is as good as anywhere
        # else: the OBJECT is at hand for nothing there, and nothing moves it. It starts in
        # no OPTION, so those spots are no choice.
        starts = [model.new_bool_var(f"{thing} starts {n}") for n in range(somewhere_else + 1)]
        at_first: list[cp_model.IntVar | int] = [*starts, *(0 for _ in carriers)]
        if picked:
            model.add_exactly_one(starts)
        elif thing in world.starts:
            stated = world.starts[thing]
            begins = spots.index(stated) if stated in spots else somewhere_else
            for n, spot in enumerate(starts):
                model.add(spot == (n == begins))
        else:
            model.add_bool_and(starts)  # nobody knows where it starts: it might be anywhere

        before = {index: some(f"before {options[index].id}") for index in matter}
        after = {index: some(f"after {options[index].id}") for index in matter}
        found = {
            index: self._arrive(thing, index, carriers, spots, before[index]) for index in matter
        }
        node = {index: n for n, index in enumerate(matter)}
        start_of_trip = len(matter)
        untouched = model.new_bool_var(f"nothing touches {thing}")
        arcs: list[tuple[int, int, cp_model.LiteralT]] = [(start_of_trip, start_of_trip, untouched)]
        handed: dict[int, cp_model.IntVar] = {}  # the choice that it is handed over in an OPTION
        loaded: dict[int, cp_model.IntVar] = {}  # the choice that it is carried in an OPTION
        for index in matter:
            arcs.append((node[index], node[index], self.used[index].negated()))
            first = model.new_bool_var(f"{thing} first {options[index].id}")
            last = model.new_bool_var(f"{thing} last {options[index].id}")
            arcs += [(start_of_trip, node[index], first), (node[index], start_of_trip, last)]
            for n in range(len(spots)):
                _when(model.add(before[index][n] == at_first[n]), first)
            for other in matter:
                early, late = self.terms[index].fixed_start, self.terms[other].fixed_start
                if other == index or (early is not None and late is not None and early > late):
                    continue  # an OPTION with a later fixed start never comes first
                then = model.new_bool_var(f"{thing}: {options[other].id} after {options[index].id}")
                arcs.append((node[index], node[other], then))
                _when(model.add(self.turn[other] >= self.turn[index] + 1), then)
                _when(model.add(self.start[other] >= self.start[index]), then)
                for n in range(len(spots)):
                    _when(model.add(before[other][n] == after[index][n]), then)
            given, loads = self._pass_through(thing, index, spots, found[index], after[index])
            if given is not None:
                handed[index] = given
            if loads is not None:
                loaded[index] = loads
        model.add_circuit(arcs)
        self._leave_time_to_cross(thing, matter, handed, loaded)
        self._clear_before_a_refusal(thing, matter, handed, loaded, picked)

    def _arrive(
        self,
        thing: str,
        index: int,
        carriers: Sequence[int],
        spots: Sequence[Where],
        before: Sequence[cp_model.IntVar],
    ) -> list[cp_model.IntVar]:
        """Where an OBJECT might be when an OPTION starts, once what was carried has arrived.

        ``before`` says, for each of ``spots``, whether the OBJECT might be there as the
        OPTION before this one on its path left it. The result says the same for when
        this OPTION starts. An OBJECT that is in an OPTION can be found at the PLACE where
        that OPTION ends instead, where this OPTION starts no earlier than that end. The
        solver picks whether it is. An OPTION with no limit to how long it takes never
        ends for sure, so nothing is found after it.

        A PLACE where none of the OPTIONs that matter starts is as good as anywhere else.
        """
        model, options = self.model, self.file.options
        somewhere_else = spots.index(Where())
        arrived: dict[int, list[cp_model.IntVar]] = {}  # at each spot, from each carry
        there = list(before)
        for carrier in carriers:
            if carrier == index or self.endless[carrier]:
                continue
            aboard = spots.index(Where(option=options[carrier].id))
            ends_at = Where(place=options[carrier].destination)
            lands = spots.index(ends_at) if ends_at in spots else somewhere_else
            name = f"{thing} has arrived from {options[carrier].id} for {options[index].id}"
            came = model.new_bool_var(name)
            over = self.start[carrier] + self.length[carrier]
            _when(model.add(self.start[index] >= over), came)
            still = model.new_bool_var(f"{thing} is still in {options[carrier].id}: {name}")
            model.add(still + came == before[aboard])
            there[aboard] = still
            arrived.setdefault(lands, []).append(came)
        for lands, came in arrived.items():
            lies = model.new_bool_var(f"{thing} lies at {lands} for {options[index].id}")
            model.add_max_equality(lies, [before[lands], *came])
            there[lands] = lies
        return there

    def _clear_before_a_refusal(
        self,
        thing: str,
        matter: Sequence[int],
        handed: Mapping[int, cp_model.IntVar],
        loaded: Mapping[int, cp_model.IntVar],
        picked: bool,
    ) -> None:
        """Whoever has an OBJECT is rid of it before they take part in an OPTION that refuses it.

        The path of the OBJECT already says this. Said outright, the solver need not find it
        out by trying every order.

        A PERSON has the OBJECT, or might, from the start of the TRIP where they have it
        then or might, and from an OPTION in which they take it. They still might have it
        until they take part in an OPTION that takes it from them: one that keeps it, or one
        in which it is handed over or carried. A hand-over needs every place the OBJECT
        might be in at hand, and so does a carry, so whoever might have it takes part
        there. An OPTION that only might keep the OBJECT takes it from nobody for sure, and
        one that refuses it takes it from no PERSON. So such a PERSON takes part in an
        OPTION that refuses the OBJECT only where they take part in one of those others
        before it. A PERSON's own OPTIONs have turns in the order they do them. A carry in
        an OPTION that refuses the OBJECT is among the others here, and it helps nobody: the
        path lets no PERSON who has the OBJECT take part there.

        This says less than the path does. An OPTION that takes the OBJECT from a PERSON
        before they take it does not help them, and neither does a hand-over to themselves:
        then they take it again, and the same holds from there on.

        ``handed`` holds, for each OPTION that can hand the OBJECT over, the choice that it
        does, and ``loaded`` the same for each OPTION that can carry it. ``picked`` says
        that the world leaves the start to pick: then nobody is known to have the OBJECT
        when the TRIP starts.

        Two OPTIONs that a PERSON takes part in start in the order of their turns. So where
        both start at fixed times, the one with the later start never comes first, and
        nothing is said about that order.
        """
        model, world, options = self.model, self.world, self.file.options
        fixed = [each.fixed_start for each in self.terms]

        def can_come_before(first: int, then: int) -> bool:
            early, late = fixed[first], fixed[then]
            return early is None or late is None or early <= late

        refusing = [index for index in matter if (options[index].id, thing) in self.barred]
        keeping = [
            index
            for index in matter
            if index not in refusing
            and world.does.get((options[index].id, thing)) in ("keeps", "any")
        ]
        after = {
            (first, then): model.new_bool_var(f"{options[then].id} after {options[first].id}")
            for first in handed
            for then in refusing
            if can_come_before(first, then)
        }
        for (first, then), later in after.items():
            _when(model.add(self.turn[first] >= self.turn[then] + 1), later.negated())

        def rid_of_it(number: int, since: int | None, until: int) -> list[cp_model.IntVar]:
            """Each way this PERSON can be rid of the OBJECT before one OPTION.

            ``since`` is the OPTION in which they take it, where they do. That one is no way.
            """
            row = self.takes[number]
            ways: list[cp_model.IntVar] = []
            for other in dict.fromkeys((*keeping, *handed, *loaded)):
                if other in (since, until) or not can_come_before(other, until):
                    continue
                if since is not None and not can_come_before(since, other):
                    continue
                name = f"{number} is rid of {thing} in {options[other].id}"
                way = model.new_bool_var(f"{name} before {options[until].id}")
                model.add_implication(way, row[other])
                _when(model.add(self.turn[until] >= self.turn[other] + 1), way)
                if other not in keeping:
                    # It is handed over there, or carried.
                    done = [choice[other] for choice in (handed, loaded) if other in choice]
                    model.add_bool_or([way.negated(), *done])
                ways.append(way)
            return ways

        for then in refusing:
            for number in [] if picked else self._might_start_with(thing):
                ways = rid_of_it(number, None, then)
                model.add_bool_or([self.takes[number][then].negated(), *ways])
            for first in handed:
                if (first, then) not in after:
                    continue  # the hand-over comes after the OPTION that refuses the OBJECT
                for number, takes_it in enumerate(self.given_to[thing, first]):
                    ways = rid_of_it(number, first, then)
                    unless = [takes_it.negated(), self.takes[number][then].negated()]
                    model.add_bool_or([*unless, after[first, then].negated(), *ways])

    def _leave_time_to_cross(
        self,
        thing: str,
        matter: Sequence[int],
        handed: Mapping[int, cp_model.IntVar],
        loaded: Mapping[int, cp_model.IntVar],
    ) -> None:
        """An OBJECT is at hand in two PLACEs only with the time to get from one to the other.

        ``handed`` holds, for each OPTION that can hand the OBJECT over, the choice that it
        does, and ``loaded`` the same for each OPTION that can carry it. The path of the
        OBJECT already says all of this. Said outright, the solver need not find it out by
        trying.

        The OBJECT is at the PLACE where an OPTION starts, at the time it starts, where the
        OPTION requires it and where it is handed over or carried in it: it lies there, or
        a PERSON who takes part has it. It gets from PLACE to PLACE only with a PERSON or
        in an OPTION that carries it, and that is an OPTION that moves. So between two
        such OPTIONs at different PLACEs lies at least the least time anything needs from
        the one to the other, as ``_across`` gives it.

        An OBJECT that lies at a PLACE leaves it only by a hand-over or a carry in an OPTION
        that starts there. Whoever takes it stays in that OPTION until it is over, and an
        OBJECT that is carried is in the OPTION until then. So where the OBJECT is at hand
        at another PLACE, some such OPTION hands it over or carries it, early enough to be
        over and across by then. The same holds for an OBJECT that is nowhere the FILE
        knows of: nothing hands it over or carries it, and it is at hand nowhere.
        """
        model, world, options = self.model, self.world, self.file.options
        fixed = [each.fixed_start for each in self.terms]
        opens = self.file.trip_opens()

        def there_by(
            before: int, after: int, origin: str, takes_first: int, when: list[cp_model.LiteralT]
        ) -> bool:
            """The second OPTION starts late enough for the OBJECT to get there from the first.

            ``origin`` is where the OBJECT sets out, once the first OPTION has started and
            ``takes_first`` more seconds have gone by. ``when`` says when that holds. The
            result is False where nothing gets there at all.

            The least time on the way counts from when the first OPTION starts. Where it
            starts at no fixed time, the TRIP's start says more: the OBJECT cannot set out
            before then, and a ride that has left by then is no help however long the first
            OPTION waits.
            """
            destination = options[after].origin
            starts = fixed[before]
            set_out = None if starts is None else starts + takes_first
            takes = self._across(origin, destination, set_out)
            if takes is None:
                return False
            _when(model.add(self.start[after] >= self.start[before] + takes_first + takes), *when)
            if starts is None and opens is not None:
                least = self._across(origin, destination, opens + takes_first)
                if least is None:
                    return False
                arrives = opens + takes_first + least - self.zero
                _when(model.add(self.start[after] >= arrives), *when)
            return True

        at_hand = [
            (index, self.used[index])
            for index in matter
            if (options[index].id, thing) in world.needs
        ]
        at_hand += [*handed.items(), *loaded.items()]
        for (one, here), (other, there) in combinations(at_hand, 2):
            if options[one].origin == options[other].origin:
                continue
            first = model.new_bool_var(f"{thing} in {options[one].id} before {options[other].id}")
            if not there_by(one, other, options[one].origin, 0, [here, there, first]):
                model.add_bool_or([here.negated(), there.negated(), first.negated()])
            if not there_by(other, one, options[other].origin, 0, [here, there, first.negated()]):
                model.add_bool_or([here.negated(), there.negated(), first])
        start = world.starts.get(thing, Where())
        if (thing in world.starts_anywhere and thing not in world.starts) or start.person:
            return  # the solver picks where it starts, or a PERSON has it
        for index, here in at_hand:
            if options[index].origin == start.place:
                continue
            early_enough: list[cp_model.IntVar] = []
            for source, given in (*handed.items(), *loaded.items()):
                if options[source].origin != start.place or source == index:
                    continue
                # The OBJECT comes from this hand-over or carry: it is over and across by then.
                name = f"{thing} comes to {options[index].id} from {options[source].id}"
                from_there = model.new_bool_var(name)
                model.add_implication(from_there, given)
                over = self.lasts[source]
                if there_by(source, index, options[source].destination, over, [from_there]):
                    early_enough.append(from_there)
                else:
                    model.add(from_there == 0)
            model.add_bool_or([here.negated(), *early_enough])

    def _across(self, origin: str, destination: str, since: int | None = None) -> int | None:
        """The least time anything needs from one PLACE to another, or None where none gets there.

        A PERSON changes PLACE by a WAY or by an OPTION that moves. An OBJECT changes PLACE
        with a PERSON, or in an OPTION that moves and carries it, with a PERSON in it or
        with nobody. Each takes at least its shortest time. A WAY or an OPTION with no limit
        to how long it takes is left out: nothing follows it, so nothing it carries is at
        hand anywhere afterwards.

        ``since`` is when the crossing sets out, where that is known. Then an unlisted WAY
        leaves only outside the spans in which COMPLETE FACTs rule it out, and an OPTION
        that moves at a fixed time is taken only where it starts no earlier than the
        crossing got to it. With no time to set out, none of that is looked at. Either way
        the real time can be longer and is never shorter.

        The times from one PLACE are worked out once, and only from the PLACEs asked about.
        """
        if (origin, since) not in self._crossing:
            self._crossing[origin, since] = self._from(origin, since)
        reached = self._crossing[origin, since].get(destination)
        return None if reached is None else reached - (since or 0)

    def _from(self, origin: str, since: int | None) -> dict[str, int]:
        """For ``_across``: the earliest anything is at each PLACE, setting out from one.

        With ``since`` that is a time, for setting out then. Without it, it is the least
        time on the way, counted from zero.
        """
        file, world = self.file, self.world
        if self._legs is None:
            # From each PLACE: where a listed WAY or an OPTION that moves leads, how long it
            # takes at least, and for an OPTION that moves its position in the FILE.
            legs: dict[str, list[tuple[str, int, int | None]]] = {}
            for way in file.ways:
                shortest, longest = world.takes[way.id]
                if longest is None:
                    continue
                legs.setdefault(way.origin, []).append((way.destination, shortest, None))
                if way.both_ways:
                    legs.setdefault(way.destination, []).append((way.origin, shortest, None))
            for index, option in enumerate(file.options):
                if self.moves[index] and self.usable[index] and not self.endless[index]:
                    ride = (option.destination, self.lasts[index], index)
                    legs.setdefault(option.origin, []).append(ride)
            self._legs = legs
        places = [place.id for place in file.places]
        unlisted = world.unlisted is None or bool(world.unlisted)

        def leaves(here: str, there: str, at: int) -> int | None:
            """When an unlisted WAY of this world can first leave, from this time on."""
            if world.unlisted is not None and (here, there) not in world.unlisted:
                return None
            if since is None:
                return at
            if (here, there) not in self._closed:
                self._closed[here, there] = reference.spans_closed(file, here, there)
            for earliest, latest in self._closed[here, there]:
                if earliest <= at <= latest:
                    return latest + 1
            return at

        def sets_out(ride: int | None, at: int) -> int | None:
            """When a listed WAY or an OPTION that moves can first be taken, from this time on."""
            start = None if ride is None else self.terms[ride].fixed_start
            if start is None or since is None:
                return at
            return start if start >= at else None

        earliest = {origin: since or 0}
        ahead = [(since or 0, origin)]
        while ahead:
            at, here = heappop(ahead)
            if at > earliest[here]:
                continue
            onward = [
                (there, leaving + takes)
                for there, takes, ride in self._legs.get(here, ())
                for leaving in [sets_out(ride, at)]
                if leaving is not None
            ]
            if unlisted:
                onward += [
                    (there, leaving + world.unlisted_takes)
                    for there in places
                    if there != here
                    for leaving in [leaves(here, there, at)]
                    if leaving is not None
                ]
            for there, arrives in onward:
                if arrives < earliest.get(there, inf):
                    earliest[there] = arrives
                    heappush(ahead, (arrives, there))
        return earliest

    def _pass_through(
        self,
        thing: str,
        index: int,
        spots: Sequence[Where],
        before: Sequence[cp_model.IntVar],
        after: Sequence[cp_model.IntVar],
    ) -> tuple[cp_model.IntVar | None, cp_model.IntVar | None]:
        """What one OPTION that happens asks of an OBJECT, and where the OBJECT is after it.

        ``before`` and ``after`` say, for each of ``spots``, whether the OBJECT might be
        there just before the OPTION starts, and from its start on. The first spots are the
        PERSONs, in the FILE's order. The result is the choice that the OBJECT is handed over
        in the OPTION, or None where the OPTION hands nothing over, and the choice that it
        is carried in the OPTION, or None where the OPTION carries nothing.

        The OPTION first checks what it requires and what it refuses, then keeps what it
        keeps, and then the OBJECT is handed over or carried in it. One that might keep the
        OBJECT leaves it in both places: with whoever has it, and at the PLACE where the
        OPTION starts. One that refuses the OBJECT takes it from no PERSON: it can only
        carry it from the PLACE where it starts.
        """
        model, world = self.model, self.world
        option = self.file.options[index]
        used = self.used[index]
        takes = [row[index] for row in self.takes]
        persons = range(len(takes))
        here = next(n for n, spot in enumerate(spots) if spot.place == option.origin)
        refused = (option.id, thing) in self.barred
        uncovered = (option.id, thing) in world.uncovered
        if (option.id, thing) in world.offered:
            # Only a place of an OFFER covers the OBJECT here. It takes one where it is in
            # the OPTION afterwards, or might be: it is carried there, by choice or with
            # none. The other cases are a PERSON who has it and a hand-over, below.
            buys = self._takes_a_place(thing, index)
            if Where(option=option.id) in spots:
                aboard = spots.index(Where(option=option.id))
                inside = after[aboard]
                model.add_bool_or([inside.negated(), used.negated(), buys])
                # That is sure where the OBJECT is in the OPTION afterwards and nowhere else.
                elsewhere = sum(after[n] for n in range(len(spots)) if n != aboard)
                sure = self._surely_takes_a_place(thing, index)
                _when(model.add(sure + elsewhere >= inside), used)

        def at_hand(*when: cp_model.LiteralT) -> None:
            """Under these conditions, each place where the OBJECT might be is at hand."""
            for n, spot in enumerate(spots):
                if spot.person is not None:
                    _when(model.add_bool_or([before[n].negated(), takes[n]]), *when)
                elif n != here:
                    _when(model.add(before[n] == 0), *when)

        if (option.id, thing) in world.needs:
            at_hand(used)
        action = world.does.get((option.id, thing), "nothing")
        loads: cp_model.IntVar | None = None
        if action in ("carries", "any"):
            # The choice that the OBJECT is carried: the OPTION happens, the OBJECT is at
            # hand, and then it is in the OPTION and nowhere else.
            loads = model.new_bool_var(f"{thing} carried in {option.id}")
            model.add_implication(loads, used)
            if uncovered:
                model.add(loads == 0)  # nothing covers the OBJECT here, so it is not carried
            at_hand(loads)
            aboard = spots.index(Where(option=option.id))
            for n in range(len(spots)):
                _when(model.add(after[n] == (n == aboard)), loads)
        # An OPTION that requires the OBJECT and carries it takes it along whenever it
        # happens: that is no choice. Where nobody is sure that it requires the OBJECT, it
        # might, unless the plan chooses the carry.
        along = reference.goes_along(world, option.id, thing)
        if along == "sure" and loads is not None:
            model.add_implication(used, loads)
        # So might an OPTION that requires the OBJECT, and of which nobody knows what it
        # does with it. Then the OBJECT might be in the OPTION afterwards.
        might_take = action in ("might_take", "might_carry") or along == "might"
        in_it = spots.index(Where(option=option.id)) if might_take else -1
        if refused:
            # Nobody who takes part has the OBJECT just before, or might. So the OPTION
            # takes it from no PERSON: it keeps the OBJECT from nobody, and nobody takes
            # it there. It can carry the OBJECT from the PLACE where it starts, and it
            # might take along what lies there.
            for n in persons:
                model.add_bool_or([before[n].negated(), takes[n].negated()])
            if uncovered and might_take:
                # It might take along what lies where it starts, with nothing to cover it.
                _when(model.add(before[here] == 0), used)
            left: list[cp_model.LiteralT] = [used] if loads is None else [used, loads.negated()]
            for n in range(len(spots)):
                _when(model.add(after[n] == before[here if n == in_it else n]), *left)
            return None, loads
        # What is left to choose: which PERSON has the OBJECT handed over, where the OPTION
        # hands it over, whether it is carried, where the OPTION carries it, and whether
        # the OPTION keeps it, where it might do anything.
        gives: list[cp_model.IntVar] = []
        given: cp_model.IntVar | None = None
        # The OPTION happens, with no hand-over and no carry in it.
        quiet: list[cp_model.LiteralT] = [used] if loads is None else [used, loads.negated()]
        if action in ("hands_over", "any"):
            gives = [model.new_bool_var(f"{thing} to {n} in {option.id}") for n in persons]
            self.given_to[thing, index] = gives
            given = model.new_bool_var(f"{thing} handed over in {option.id}")
            model.add_max_equality(given, [0, *gives])
            for n in persons:
                model.add_implication(gives[n], takes[n])
                at_hand(gives[n])
            for n, spot in enumerate(spots):
                # After a hand-over the PERSON who took it has it, and it is nowhere else.
                taken = gives[n] if spot.person is not None else 0
                _when(model.add(after[n] == taken), used, given)
            quiet = [*quiet, given.negated()]
        keeping, leaving = quiet, quiet
        if action == "any":
            keeps = model.new_bool_var(f"{option.id} keeps {thing}")
            model.add_at_most_one([*gives, keeps, *([] if loads is None else [loads])])
            keeping, leaving = [*quiet, keeps], [*quiet, keeps.negated()]
        elif gives:
            model.add_at_most_one(gives)
        # A PERSON who takes part and has the OBJECT, or might.
        held = [model.new_bool_var(f"{n} has {thing} in {option.id}") for n in persons]
        for n in persons:
            model.add_min_equality(held[n], [before[n], takes[n]])
        any_held = model.new_bool_var(f"somebody has {thing} in {option.id}")
        model.add_max_equality(any_held, [0, *held])
        if (option.id, thing) in world.offered:
            # It takes a place where a PERSON who takes part has it, or might, and where
            # it is handed over.
            model.add_implication(any_held, self._takes_a_place(thing, index))
            if given is not None:
                model.add_implication(given, self._takes_a_place(thing, index))
            # That is sure where it is handed over, and where a PERSON who takes part has
            # it and it can be nowhere else.
            sure = self._surely_takes_a_place(thing, index)
            if given is not None:
                model.add_implication(given, sure)
            away = sum(
                before[n] - held[n] if spot.person is not None else before[n]
                for n, spot in enumerate(spots)
            )
            model.add(sure + away >= any_held)

        def same(n: int, *when: cp_model.LiteralT) -> None:
            _when(model.add(after[n] == before[n]), *when)

        def joined(n: int, *when: cp_model.LiteralT) -> None:
            """It is in this spot afterwards where it was at hand, and nowhere else: it lay
            where the OPTION starts, or somebody who takes part had it."""
            _when(model.add_bool_or([after[n], before[here].negated()]), *when)
            _when(model.add_bool_or([after[n], any_held.negated()]), *when)
            _when(model.add(after[n] <= before[here] + any_held), *when)

        for n, spot in enumerate(spots):
            if action in ("keeps", "any"):
                if spot.person is not None:
                    _when(model.add(after[n] + held[n] == before[n]), *keeping)
                elif n == here:
                    joined(n, *keeping)
                else:
                    same(n, *keeping)
                if action == "any":
                    same(n, *leaving)
            elif action in ("might_keep", "might_take") and n == here:
                joined(n, *quiet)
            elif n == in_it:
                # It might be in the OPTION where it was at hand.
                joined(n, *quiet)
            else:
                same(n, *quiet)
        return given, loads

    def _rule_out(self, number: int, index: int) -> None:
        """This PERSON takes no part in this OPTION, whatever else is chosen.

        So no travel is built for them to it or from it.
        """
        self.model.add(self.takes[number][index] == 0)
        self.left_out.add((number, index))

    def _takes_a_place(self, thing: str, index: int) -> cp_model.IntVar:
        """The choice that an OBJECT takes a place of an OFFER in an OPTION."""
        if (thing, index) not in self.places:
            name = f"{thing} takes a place in {self.file.options[index].id}"
            self.places[thing, index] = self.model.new_bool_var(name)
        return self.places[thing, index]

    def _surely_takes_a_place(self, thing: str, index: int) -> cp_model.IntVar:
        """The choice that an OBJECT is sure to take a place of an OFFER in an OPTION.

        The model only says when it has to be so. That is enough: it makes a cap count
        more, and never less.
        """
        if (thing, index) not in self.sure:
            name = f"{thing} is sure to take a place in {self.file.options[index].id}"
            self.sure[thing, index] = self.model.new_bool_var(name)
        return self.sure[thing, index]

    def _is_in_one_place(self, thing: str) -> bool:
        """Whether the world says where an OBJECT is all through a plan.

        It does not where nobody knows where the OBJECT starts, or what an OPTION does with
        it. A start that the world leaves to pick is one place, and so is what an OPTION
        does where it does whichever thing suits the plan: the solver picks.
        """
        world = self.world
        if thing not in world.starts and thing not in world.starts_anywhere:
            return False
        return not any(
            world.does.get((option.id, thing), "").startswith("might")
            or world.does.get((option.id, thing)) == "carries_unless_refused"
            or reference.goes_along(world, option.id, thing) == "might"
            for option in self.file.options
        )

    def _place_the_objects(self) -> None:
        """Each OBJECT that takes a place of an OFFER has one that can be paid for.

        An OBJECT that another transfer brings is not followed. It takes a place where
        the OPTION happens and takes it along with no choice, or might, as
        ``reference.taken_along`` says. Every other OBJECT takes one where ``_follow`` says.

        Each takes one of the pairs of an OFFER and a BUDGET that
        ``reference.pairs_to_pay`` gives: an OFFER that names it, and a BUDGET that lists
        it. No place is taken twice, and a cap counts what it costs with what the PERSONs
        buy. An OBJECT with no pair takes no place.

        An OBJECT that might be in one place or another is different. It takes a place in
        each OPTION where it might need one, and it pays only for the places it takes
        together, as ``reference.taken_together`` says.

        Where nothing moves the OBJECT and nobody knows where it starts, one PERSON has it
        all through the plan, or nobody does. With a PERSON it takes a place in each
        OPTION that the PERSON takes part in. So a cap counts the most that those places
        cost for one PERSON, and that is what the rules count.

        For any other such OBJECT the model does not follow which places are taken
        together. A cap counts each place it is sure to take, and of the others the one
        that costs the most. That is never more than the rules count, and it is the same
        where the OBJECT might take one place besides the sure ones. Where it might take
        more, ``counts_less`` says that the rules can count more.

        What the places of an OBJECT add in the scope of a WANT to spend less is counted as a
        cap counts it.
        """
        model, file, world = self.model, self.file, self.world
        position = {option.id: index for index, option in enumerate(file.options)}
        for option, thing in sorted(world.offered):
            if reference.taken_along(world, option, thing):
                index = position[option]
                model.add_implication(self.used[index], self._takes_a_place(thing, index))
        filled: dict[str, list[cp_model.IntVar]] = {}
        # For an OBJECT that might be in one place or another, and each cap: each price
        # that the cap would count, with the choice that pays it and the OPTION.
        unsure: dict[tuple[str, tuple[str, str]], list[tuple[int, cp_model.IntVar, int]]] = {}
        # The same for an OBJECT that nothing moves, of which nobody knows who has it.
        with_one: dict[tuple[str, tuple[str, str]], list[tuple[int, cp_model.IntVar, int]]] = {}
        for (thing, index), buys in self.places.items():
            option = file.options[index].id
            counted_in_full = thing in world.brought or self._is_in_one_place(thing)
            picks: list[cp_model.IntVar] = []
            for offer, budget, key, units in reference.pairs_to_pay(file, world, option, thing):
                pick = model.new_bool_var(f"{thing} takes a place of {offer} paid from {budget}")
                self._while_open(offer, pick)
                picks.append(pick)
                filled.setdefault(offer, []).append(pick)
                # What the place draws on its cap, and adds in the scope of each WANT to spend
                # less: those are counted as a cap counts them.
                draws = [] if key is None else [(key, units, pick)]
                for spent, price, when in self._prices(offer):
                    counted = self._both(pick, [] if when is None else [when])
                    if price is None:
                        self.unpriced.setdefault(spent, []).append(counted)
                    else:
                        draws.append((spent, price, counted))
                for each, amount, drawn in draws:
                    if counted_in_full:
                        self.drawn[each].append((amount, drawn))
                    elif thing in self.still:
                        with_one.setdefault((thing, each), []).append((amount, drawn, index))
                    else:
                        unsure.setdefault((thing, each), []).append((amount, drawn, index))
            model.add(sum(picks) >= buys)
        for option in file.options:
            for offer in file.offers_for_objects(option.id):
                if len(filled.get(offer.id, ())) > offer.places:
                    model.add(sum(filled[offer.id]) <= offer.places)
        # The most that each such OBJECT pays from each cap for a place it only might take.
        self.at_most: dict[tuple[str, str], list[tuple[cp_model.IntVar, int]]] = {}
        for (thing, key), prices in unsure.items():
            highest = max(units for units, _, _ in prices)
            most = model.new_int_var(0, highest, f"the most {thing} might pay from {key}")
            self.at_most.setdefault(key, []).append((most, highest))
            for units, pick, index in prices:
                paid = model.new_bool_var(f"{pick.name}, for sure")
                model.add(paid >= pick + self._surely_takes_a_place(thing, index) - 1)
                model.add(most >= units * pick - units * paid)
                self.drawn[key].append((units, paid))
            if len({index for _, _, index in prices}) > 1:
                self.counts_less = True
        # The most that an OBJECT that nothing moves pays from each cap: what its places
        # cost in the OPTIONs of one PERSON who might have it, for the PERSON with the most.
        for (thing, key), prices in with_one.items():
            highest = sum(units for units, _, _ in prices)
            most = model.new_int_var(0, highest, f"the most {thing} pays from {key}")
            self.at_most.setdefault(key, []).append((most, highest))
            for number in self.still[thing]:
                theirs: list[cp_model.LinearExprT] = []
                for units, pick, index in prices:
                    both = model.new_bool_var(f"{pick.name}, with {file.persons[number].id}")
                    model.add(both >= pick + self.takes[number][index] - 1)
                    theirs.append(units * both)
                model.add(most >= sum(theirs))

    def _hold_to_the_rights(self) -> None:
        """Nobody takes part without a right in an OPTION that needs one, and no cap is passed.

        Where an OBJECT can take a place of an OFFER, the caps are held to once those
        places are in the model too.
        """
        file, world = self.file, self.world
        people = list(enumerate(file.persons))
        # What the purchases draw on each cap: the price, and the choice that draws it.
        # So do the purchases in the scope of each WANT to spend less, by its key.
        self.drawn: dict[tuple[str, str], list[tuple[int, cp_model.IntVar]]] = {
            key: [] for key in (*file.caps, *map(_spending_key, file.spending))
        }
        if self.does:
            self._book_in_open_scopes()
        # What the BUDGETs that share a price pay of it, from each cap: the most, and the part.
        self.parts: dict[tuple[str, str], list[tuple[int, cp_model.IntVar]]] = {
            key: [] for key in file.caps
        }
        needing = {
            index: [n for n, person in people if (option.id, person.id) not in world.rights]
            for index, option in enumerate(file.options)
            if option.id in world.needs_right
        }
        # A right holder may join a shared purchase. Attendance is fixed separately
        # from taking a new place. Count the purchase in every cap and spending goal.
        self.new_places = [row.copy() for row in self.takes]
        if world.rights:
            ids = [person.id for person in file.persons]
            for index, without in needing.items():
                option = file.options[index].id
                if not reference.may_join(file, world, option, ids):
                    continue
                for number, person in people:
                    if (option, person.id) not in world.rights:
                        continue
                    pick = self.model.new_bool_var(f"{person.id} joins a purchase for {option}")
                    self.model.add(pick <= self.takes[number][index])
                    self.new_places[number][index] = pick
                    without.append(number)
                self.counts_less = True
        self._hold_places(needing)
        for index, without in needing.items():
            self._share_out(index, without)
        if not world.offered:
            self._hold_to_the_caps()

    def _hold_places(self, needing: Mapping[int, Sequence[int]]) -> None:
        """Who holds a place of each OFFER for several OPTIONs, and where it gives their right.

        ``needing`` gives, for each OPTION that needs a right, the PERSONs with no right of
        their own to it. A PERSON who is among those for one of the OPTIONs of such an
        OFFER can hold a place of it: one choice for all of its OPTIONs. An OFFER has no
        more places taken than it has.

        Where a place holds one PERSON, its holder can pay for it, and where a cap counts it,
        the choice is one of the ways to pay for it, so it is paid once. Where a place holds
        several, the model chooses which places are bought and who holds each, as many as it
        holds at most, and who pays, as ``_share_places`` does: a pair of somebody who holds
        it. A PERSON can hold two of its places, and takes each in one of its OPTIONs at
        least: ``self.uses`` holds the choice that they take it in each.

        A holder who takes part in one of its OPTIONs takes a place there that they hold:
        ``self.held_here`` holds that choice for each PERSON and OPTION where it can be made.
        A PERSON can hold two places that give them a right to one OPTION, and takes one of
        them there.
        """
        model, file, world = self.model, self.file, self.world
        people = file.persons
        position = {option.id: index for index, option in enumerate(file.options)}
        self.holding: dict[tuple[str, int], cp_model.IntVar] = {}
        self.held_here: dict[tuple[int, int], cp_model.IntVar] = {}
        # For each PERSON and OPTION: the places that hold several PERSONs that they can take
        # there, by their OFFER and number, each with the choice that they take it there.
        self.uses: dict[tuple[int, int], dict[tuple[str, int], cp_model.IntVar]] = {}
        # For each PERSON and OPTION: the choice that they hold each such place.
        members: dict[tuple[int, int], list[cp_model.IntVar]] = {}
        linked = {
            offer.id: offer
            for index in needing
            for offer in file.offers(file.options[index].id)
            if len(offer.options) > 1 and offer.id not in world.closed
        }
        for offer in linked.values():
            wanting = [
                number
                for number in range(len(people))
                if any(number in needing.get(position[option], ()) for option in offer.options)
            ]
            if offer.holds > 1:
                self._hold_shared(offer, wanting, needing, members)
                continue
            holders: list[cp_model.IntVar] = []
            for number in wanting:
                person = people[number]
                if (offer.id, person.id) not in world.payable:
                    continue
                who = f"{person.id} holds a place of {offer.id}"
                hold = model.new_bool_var(who)
                self._while_open(offer.id, hold)
                if self.priced:
                    first = file.first_option(offer)
                    pairs = reference.pairs_to_pay(file, world, first, person.id)
                    ways = self._pay_for_a_place(
                        who, [pair for pair in pairs if pair[0] == offer.id]
                    )
                    model.add(sum(ways) == hold)
                self.holding[offer.id, number] = hold
                holders.append(hold)
            if len(holders) > offer.places:
                model.add(sum(holders) <= offer.places)
        for index, without in needing.items():
            option = file.options[index].id
            for number in without:
                held = [
                    self.holding[offer.id, number]
                    for offer in linked.values()
                    if option in offer.options and (offer.id, number) in self.holding
                ]
                shared = members.get((number, index), [])
                if not held and not shared:
                    continue
                takes = self.new_places[number][index]
                here = model.new_bool_var(f"{people[number].id} has a held place in {option}")
                model.add(here <= takes)
                model.add(here <= sum(held) + sum(shared))
                for hold in (*held, *shared):
                    model.add(here >= hold + takes - 1)
                self.held_here[number, index] = here
                if shared:
                    # They take one place here that they hold: one that holds several
                    # PERSONs, or one for them alone.
                    uses = self.uses[number, index].values()
                    model.add(sum(uses) <= here)
                    model.add(here - sum(uses) <= sum(held))

    def _hold_shared(
        self,
        offer: Offer,
        wanting: Sequence[int],
        needing: Mapping[int, Sequence[int]],
        members: dict[tuple[int, int], list[cp_model.IntVar]],
    ) -> None:
        """``_hold_places`` for an OFFER for several OPTIONs whose places hold several PERSONs.

        ``wanting`` holds the PERSONs who take a place in one of its OPTIONs, and ``members``
        gathers the choices that each holds a place of it, for each of its OPTIONs.
        """
        model, file, world = self.model, self.file, self.world
        people = file.persons
        position = {option.id: index for index, option in enumerate(file.options)}
        first = file.first_option(offer)
        own = {
            number: {
                pair
                for pair in reference.pairs_to_pay(file, world, first, people[number].id)
                if pair[0] == offer.id
            }
            for number in wanting
        }
        able = sorted(
            {pair for number in wanting for pair in own[number]},
            key=lambda pair: (pair[1] or "", pair[2] or ("", "")),
        )
        if not able:
            return
        before: cp_model.IntVar | None = None
        # A PERSON can hold two of its places, and share each with others: so there can be
        # more places than PERSONs who hold them. Each takes each place they hold in one of
        # its OPTIONs at least, so nobody holds more of them than it has OPTIONs.
        for slot in range(min(offer.places, len(wanting) * len(offer.options))):
            place = f"place {slot + 1} of {offer.id}"
            bought = model.new_bool_var(f"{place} is bought")
            self._while_open(offer.id, bought)
            if before is not None:
                model.add(before >= bought)
            before = bought
            inside: dict[int, cp_model.IntVar] = {}
            for number in wanting:
                who = people[number].id
                holds = model.new_bool_var(f"{who} holds {place}")
                model.add(holds <= bought)
                inside[number] = holds
                takes: list[cp_model.IntVar] = []
                for option in offer.options:
                    index = position[option]
                    if number not in needing.get(index, ()):
                        continue
                    use = model.new_bool_var(f"{who} takes {place} in {option}")
                    model.add(use <= holds)
                    model.add(use <= self.new_places[number][index])
                    takes.append(use)
                    self.uses.setdefault((number, index), {})[offer.id, slot] = use
                    members.setdefault((number, index), []).append(holds)
                model.add(holds <= sum(takes))
            model.add(sum(inside.values()) <= offer.holds * bought)
            payers = {
                pair: [inside[number] for number in wanting if pair in own[number]] for pair in able
            }
            model.add(sum(self._pay_for_a_place(place, able, payers)) == bought)

    def _hold_to_the_caps(self) -> None:
        """No cap is passed: what the BOOKINGs charged, plus what is bought, is within it.

        ``World.spent`` says the most that the BOOKINGs might have charged to each cap in
        this world. The rest of the cap is room for the purchases that draw on it. A place
        that costs more than the room is never paid from that BUDGET.

        A WANT to spend less with a most is held to as a cap is. What the BOOKINGs in its
        scope paid, plus what is bought there, is within the most, and no place whose price
        nobody knows is bought there. ``shown``, ``works`` and ``can_work`` build no model
        where the BOOKINGs pass a cap or a most by themselves.

        The amounts are whole ten-thousandths, and the largest a FILE can state takes 54 bits.
        A WANT to spend less counts in a finer unit where a rate needs one. So a sum of many can
        pass what the solver counts with, and then the TRIP does not fit.
        """
        file, world = self.file, self.world
        for key, cap in file.caps.items():
            charged = world.spent.get(key, 0)
            if charged is None or charged > cap.limit.units:
                raise AssertionError("a model was built where the BOOKINGs pass a cap")
            self._keep_within(key, cap.limit.units - charged)
        for want in file.spending_limited:
            spends = want.spends
            if spends is None or spends.most is None:
                continue
            paid = reference.booked(file, world, spends)
            if paid > spends.most:
                raise AssertionError("a model was built where the BOOKINGs pass a most")
            key = _spending_key(want)
            for bought in self.unpriced.get(key, []):
                self.model.add(bought == 0)
            self._keep_within(key, spends.most - paid)

    def _keep_within(self, key: tuple[str, str], room: int) -> None:
        """What the purchases that draw on a cap, or on the most of a WANT to spend less, add up
        to is within this room, by its key."""
        model = self.model
        fitting: list[tuple[int, cp_model.IntVar]] = []
        for units, pick in self.drawn[key]:
            if units > room:
                model.add(pick == 0)
            else:
                fitting.append((units, pick))
        # A BUDGET that shares a price pays no more of it than the cap allows.
        parts: list[tuple[int, cp_model.IntVar]] = []
        for most, part in self.parts.get(key, []):
            if most > room:
                model.add(part <= room)
            parts.append((min(most, room), part))
        # What an OBJECT pays at most for the places it only might take.
        besides = self.at_most.get(key, []) if self.world.offered else []
        highest = sum(units for units, _ in fitting) + sum(most for _, most in besides)
        highest += sum(most for most, _ in parts)
        if highest >= 2**62:
            raise DoesNotFit("the amounts of this TRIP are too large to add up")
        if highest > room:
            bought = sum(units * pick for units, pick in fitting)
            bought += sum(part for _, part in parts)
            model.add(bought + sum(most for most, _ in besides) <= room)

    def _share_out(self, index: int, without: Sequence[int]) -> None:
        """Each of these PERSONs who takes part in an OPTION takes a place they can pay for.

        They are the PERSONs with no right of their own to it. No place is taken twice.

        A PERSON who is ruled out of the OPTION needs no place. A PERSON who can pay for no
        place stays out, and an OFFER that none of them can pay for is left out. Where each of
        the others can pay for a place of every other OFFER, the places are alike, and it is
        enough to count them. Otherwise the model chooses an OFFER for each PERSON. Where a
        cap counts a purchase that one of them could make, or a WANT to spend less counts
        what is bought, it chooses the BUDGET too: each takes one of the pairs that
        ``reference.pairs_to_pay`` gives.
        """
        model, world, option = self.model, self.world, self.file.options[index]
        people = self.file.persons
        without = [number for number in without if (number, index) not in self.left_out]
        # A PERSON who holds a place of an OFFER for several OPTIONs, this one among them, has
        # their place here. The others take places of the OPTION's other OFFERs.
        held = {
            number: self.held_here[number, index]
            for number in without
            if (number, index) in self.held_here
        }
        singles = [offer for offer in self.file.offers(option.id) if len(offer.options) == 1]
        if any(offer.holds > 1 for offer in self.file.offers(option.id)):
            self._share_places(index, without)
            return
        # No place of the OPTION's other OFFERs can hold two of them, so two whom a WANT asks
        # to share a place take one of an OFFER for several OPTIONs where both take part.
        self._share_held(index, without)
        together, _ = self._asked_to_share(index)
        for first, second in combinations(without, 2):
            when = together.get(frozenset((people[first].id, people[second].id)))
            if when is not None:
                shared = self.uses.get((first, index), {}).values()
                both = self.new_places[first][index] + self.new_places[second][index]
                _when(model.add(both - 1 <= sum(shared)), *when)
        alone = {offer.id for offer in singles}
        pairs = {
            number: [
                pair
                for pair in reference.pairs_to_pay(self.file, world, option.id, people[number].id)
                if pair[0] in alone
            ]
            for number in (without if self.priced else ())
        }
        if self.file.spending or any(
            key is not None for able in pairs.values() for _, _, key, _ in able
        ):
            # A cap counts some of these purchases, or a WANT to spend less counts what
            # they cost, so the model chooses each purchase, and its BUDGET.
            filled: dict[str, list[cp_model.IntVar]] = {}
            for number in without:
                picks: list[cp_model.IntVar] = []
                for offer in dict.fromkeys(pair[0] for pair in pairs[number]):
                    theirs = [pair for pair in pairs[number] if pair[0] == offer]
                    who = f"{people[number].id} takes a place of {offer}"
                    for pick in self._pay_for_a_place(who, theirs):
                        self._while_open(offer, pick)
                        picks.append(pick)
                        filled.setdefault(offer, []).append(pick)
                if not picks and number not in held:
                    self._rule_out(number, index)
                    continue
                model.add(sum(picks) + held.get(number, 0) >= self.new_places[number][index])
            for offer in singles:
                if len(filled.get(offer.id, ())) > offer.places:
                    model.add(sum(filled[offer.id]) <= offer.places)
            return
        able = {
            number: [offer for offer in singles if (offer.id, people[number].id) in world.payable]
            for number in without
        }
        for number in without:
            if not able[number] and number not in held:
                self._rule_out(number, index)
            elif not able[number]:
                model.add(held[number] >= self.new_places[number][index])
        buyers = [number for number in without if able[number]]
        wanted = {offer.id for number in buyers for offer in able[number]}
        offers = [offer for offer in singles if offer.id in wanted]
        places = sum(offer.places for offer in offers)
        moving = any(offer.id in self.kept_open for offer in offers)
        if not moving and all(len(able[number]) == len(offers) for number in buyers):
            if places < len(buyers):
                model.add(
                    sum(self.new_places[number][index] - held.get(number, 0) for number in buyers)
                    <= places
                )
            return
        taken: dict[str, list[cp_model.IntVar]] = {offer.id: [] for offer in offers}
        for number in buyers:
            takes = self.new_places[number][index]
            picks = [
                model.new_bool_var(f"{people[number].id} takes a place of {offer.id}")
                for offer in able[number]
            ]
            for offer, pick in zip(able[number], picks, strict=True):
                self._while_open(offer.id, pick)
                taken[offer.id].append(pick)
            model.add(sum(picks) + held.get(number, 0) >= takes)
        for offer in offers:
            if len(taken[offer.id]) > offer.places:
                model.add(sum(taken[offer.id]) <= offer.places)

    def _asked_to_share(self, index: int) -> tuple[_Pairs, _Pairs]:
        """The pairs of PERSONs that the WANTs ask to share a place in this OPTION, and those
        they ask not to, as ``File.sharing`` gives them, each with when it is asked: always,
        which is no condition, or where the solver keeps a like or a dislike that asks it.

        A like kept asks as a must does, and a dislike kept as a must-not does. Where several
        ask one pair, it is asked where any of them is.
        """
        if index in self._pairs:
            return self._pairs[index]
        option = self.file.options[index].id
        several = any(each.holds > 1 for each in self.file.offers_stated(option))
        found: tuple[dict[frozenset[str], list[list[cp_model.IntVar]]], ...] = ({}, {})
        for want in self.file.wants:
            for side, holders in enumerate(
                ((*want.musts, *want.likes), (*want.must_nots, *want.dislikes))
            ):
                for holder in holders if want.shares_with else ():
                    when = self._kept_when(want, holder)
                    if when is None or (side == 0 and not several):
                        continue
                    for other in want.shares_with:
                        if other != holder:
                            found[side].setdefault(frozenset((holder, other)), []).append(when)
        together, apart = (
            {
                pair: self._any_of(f"{sorted(pair)} {side} in {option}", whens)
                for pair, whens in asked.items()
            }
            for side, asked in zip(("together", "apart"), found, strict=True)
        )
        self._pairs[index] = together, apart
        return together, apart

    def _any_of(
        self, name: str, whens: Sequence[Sequence[cp_model.IntVar]]
    ) -> list[cp_model.IntVar]:
        """The condition that holds where any of these does: none where one is no condition."""
        if any(not when for when in whens):
            return []
        if len(whens) == 1:
            return list(whens[0])
        either = self.model.new_bool_var(name)
        self.model.add_max_equality(either, [keep for when in whens for keep in when])
        return [either]

    def _share_held(self, index: int, without: Sequence[int]) -> None:
        """What the WANTs to share ask of the PERSONs who take a place here that they hold.

        Those are places of OFFERs for several OPTIONs. A PERSON who takes one for one PERSON
        shares it with nobody, so nobody they are asked to share with takes part. Two whom a
        WANT asks to share a place, and who both take part, take the same place: where one of
        them takes a place that holds several, the other takes it too. Two whom a WANT asks
        not to share never both take one.
        """
        model, people = self.model, self.file.persons
        together, apart = self._asked_to_share(index)
        for first, second in permutations(without, 2):
            pair = frozenset((people[first].id, people[second].id))
            mine = self.uses.get((first, index), {})
            theirs = self.uses.get((second, index), {})
            takes = self.new_places[second][index]
            if (when := together.get(pair)) is not None:
                if (first, index) in self.held_here:
                    alone = self.held_here[first, index] - sum(mine.values())
                    _when(model.add(alone + takes <= 1), *when)
                for place, use in mine.items():
                    _when(model.add(use + takes - 1 <= theirs.get(place, 0)), *when)
            if (when := apart.get(pair)) is not None and first < second:
                for place, use in mine.items():
                    if place in theirs:
                        _when(model.add(use + theirs[place] <= 1), *when)

    def _share_places(self, index: int, without: Sequence[int]) -> None:
        """``_share_out`` for an OPTION with an OFFER whose places hold several PERSONs.

        The model chooses which places of each OFFER are bought, which PERSONs share each, and
        which of the pairs that ``reference.pairs_to_pay`` gives pays for it: a pair of one of
        the PERSONs who share it. A place holds no more PERSONs than its OFFER says, and is
        paid for once. The places of an OFFER are alike, so they are bought in their order.
        """
        model, world, option = self.model, self.world, self.file.options[index]
        people = self.file.persons
        offers = [
            offer
            for offer in self.file.offers(option.id)
            if offer.id not in world.closed and len(offer.options) == 1
        ]
        held = {
            number: self.held_here[number, index]
            for number in without
            if (number, index) in self.held_here
        }
        together, apart = self._asked_to_share(index)
        self._share_held(index, without)
        own = {
            number: set(reference.pairs_to_pay(self.file, world, option.id, people[number].id))
            for number in without
        }
        chosen: dict[int, list[cp_model.IntVar]] = {number: [] for number in without}
        for offer in offers:
            before: cp_model.IntVar | None = None
            for slot in range(min(offer.places, len(without))):
                name = f"place {slot + 1} of {offer.id} is bought"
                bought = model.new_bool_var(name)
                self._while_open(offer.id, bought)
                if before is not None:
                    model.add(before >= bought)
                before = bought
                inside: dict[int, cp_model.IntVar] = {}
                for number in without:
                    who = people[number].id
                    pick = model.new_bool_var(f"{who} shares place {slot + 1} of {offer.id}")
                    model.add(pick <= bought)
                    inside[number] = pick
                    chosen[number].append(pick)
                model.add(sum(inside.values()) <= offer.holds * bought)
                # Two whom a WANT asks to share a place are in this one together where both
                # take a place, and two whom it asks not to are never both in it.
                for first, second in combinations(without, 2):
                    pair = frozenset((people[first].id, people[second].id))
                    if (when := together.get(pair)) is not None:
                        joins = self.new_places[second][index] - 1
                        _when(model.add(inside[first] + joins <= inside[second]), *when)
                        joins = self.new_places[first][index] - 1
                        _when(model.add(inside[second] + joins <= inside[first]), *when)
                    if (when := apart.get(pair)) is not None:
                        _when(model.add(inside[first] + inside[second] <= 1), *when)
                able = sorted(
                    {pair for number in without for pair in own[number] if pair[0] == offer.id},
                    key=lambda pair: (pair[1] or "", pair[2] or ("", "")),
                )
                payers = {
                    pair: [inside[number] for number in without if pair in own[number]]
                    for pair in able
                }
                place = f"place {slot + 1} of {offer.id}"
                pays = self._pay_for_a_place(place, able, payers)
                model.add(sum(pays) == bought)
        for number in without:
            if not chosen[number] and number not in held:
                if (option.id, people[number].id) in world.rights:
                    model.add(self.new_places[number][index] == 0)
                else:
                    self._rule_out(number, index)
                continue
            model.add(sum(chosen[number]) + held.get(number, 0) == self.new_places[number][index])

    def _while_open(self, offer: str, taken: cp_model.IntVar) -> None:
        """A place of an OFFER whose expiry moves with the plan is taken only while it is open.

        In a plan with the OPTION that its expiry counts from, it is open where that OPTION
        starts late enough that the time now comes before the OFFER expires. In a plan without
        it, it is open only where the world has it open there. One choice says that it is
        open, for every place of it.
        """
        held = self.kept_open.get(offer)
        if held is None:
            return
        if offer not in self.open:
            option, earliest = held
            index = next(n for n, each in enumerate(self.file.options) if each.id == option)
            is_open = self.model.new_bool_var(f"{offer} is open")
            begins = self.start[index] >= earliest - self.zero
            _when(self.model.add(begins), is_open, self.used[index])
            if offer not in self.world.loose_offers:
                self.model.add_implication(is_open, self.used[index])
            self.open[offer] = is_open
        self.model.add_implication(taken, self.open[offer])

    def _pay_for_a_place(
        self,
        place: str,
        pairs: Sequence[reference.Pair],
        payers: Mapping[reference.Pair, Sequence[cp_model.IntVar]] | None = None,
    ) -> list[cp_model.IntVar]:
        """The ways to pay for one place of an OFFER, from these pairs of the OFFER and a BUDGET.

        Each pair with no cap is a way of its own, and so is each pair with a cap where only
        one has one. Where several pairs have a cap, their BUDGETs can share the price: one
        more way says that they do, and each pays a part, and the parts add up to the price.
        A part can be all of it. The place is paid where exactly one way holds.

        ``payers`` says, for a place that several PERSONs can share, who in it lists each
        pair's BUDGET: a way, or a part, can only be one where somebody in the place does.
        """
        model = self.model
        capped = [(pair, key) for pair in pairs if (key := pair[2]) is not None]
        whole = [pair for pair in pairs if pair[2] is None] if len(capped) > 1 else list(pairs)
        ways: list[cp_model.IntVar] = []
        for pair in whole:
            _, budget, key, units = pair
            way = model.new_bool_var(f"{place} is paid from {budget}")
            ways.append(way)
            if payers is not None:
                model.add(way <= sum(payers[pair]))
            if key is not None:
                self.drawn[key].append((units, way))
        if len(capped) > 1:
            units = capped[0][0][3]
            shared = model.new_bool_var(f"{place} is paid from BUDGETs that share its price")
            ways.append(shared)
            parts: list[cp_model.IntVar] = []
            for pair, key in capped:
                part = model.new_int_var(0, units, f"what {pair[1]} pays of {place}")
                parts.append(part)
                if payers is not None:
                    model.add(part <= units * sum(payers[pair]))
                self.parts[key].append((units, part))
            model.add(sum(parts) == units * shared)
        if pairs:
            self._spend_on(pairs[0][0], ways)
        return ways

    def _prices(
        self, offer: str
    ) -> list[tuple[tuple[str, str], int | None, cp_model.IntVar | None]]:
        """What a place of this OFFER adds in the scope of each WANT to spend less, where it
        adds anything, by the WANT's key: the amount, or None where nobody knows its price,
        and the choice that puts it in the scope, or None where it is there in this world.
        """
        found: list[tuple[tuple[str, str], int | None, cp_model.IntVar | None]] = []
        bought = self._offers[offer]
        for want in self.file.spending:
            spends = want.spends
            if spends is None:
                continue
            units = reference.price_of(spends, bought)
            if units == 0:
                continue
            if reference.in_scope(self.world, spends, bought.options):
                found.append((_spending_key(want), units, None))
            elif (when := self._open_scope(spends, bought.options)) is not None:
                found.append((_spending_key(want), units, when))
        return found

    def _open_scope(self, spends: Spends, options: Sequence[str]) -> cp_model.IntVar | None:
        """The choice that puts what is bought for these OPTIONs in the scope of a WANT to
        spend less: that one of them SATISFIES the WANT it names, where that is an open pair.
        None where no such pair is open."""
        if spends.on is None:
            return None
        open_here = [
            self.does[pair] for option in options if (pair := (option, spends.on)) in self.does
        ]
        if len(open_here) < 2:
            return open_here[0] if open_here else None
        some = self.model.new_bool_var(f"one of {', '.join(options)} satisfies {spends.on}")
        self.model.add_max_equality(some, open_here)
        return some

    def _spend_on(self, offer: str, ways: Sequence[cp_model.IntVar]) -> None:
        """Count these ways to pay for one place of this OFFER in the scope of each WANT to
        spend less: at most one of them holds, where the place is bought."""
        for key, units, when in self._prices(offer):
            counted = [self._both(way, [] if when is None else [when]) for way in ways]
            if units is None:
                self.unpriced.setdefault(key, []).extend(counted)
            else:
                self.drawn[key].extend((units, way) for way in counted)

    def _book_in_open_scopes(self) -> None:
        """Count each BOOKING that is in the scope of a WANT to spend less only where an open
        pair turns out to SATISFY the WANT it names: what it paid, where anybody knows it."""
        for want in self.file.spending:
            spends = want.spends
            if spends is None:
                continue
            key = _spending_key(want)
            for fact in self.file.facts:
                if not isinstance(fact, Booking):
                    continue
                if reference.in_scope(self.world, spends, fact.options):
                    continue
                when = self._open_scope(spends, fact.options)
                if when is None:
                    continue
                # What a plan spends is besides what a BOOKING paid of which nobody knows it.
                paid = reference.payments(spends, fact)
                if paid:
                    self.drawn[key].append((paid, when))

    def _count_spending(self) -> None:
        """What a plan of the model spends in the scope of each WANT to spend less, in the
        FILE's order of WANTs, as ``reference.spent`` counts it: what the BOOKINGs there
        paid, plus the price of each place bought there, with the most that an OBJECT that
        might take places in one set of OPTIONs or another pays for them. Each comes with
        the choice that nobody knows it: a place bought there has no price. A BOOKING there of
        which nobody knows what it paid is in every plan of the model, so what a plan spends
        is besides it, as ``reference.Besides`` says, and ``unstated`` holds those BOOKINGs.
        """
        model, file = self.model, self.file
        self.spends: list[tuple[cp_model.LinearExprT, cp_model.IntVar]] = []
        self.unstated: list[tuple[str, ...]] = []
        for want in file.spending:
            if want.spends is None:
                continue
            key = _spending_key(want)
            paid = reference.booked(file, self.world, want.spends)
            drawn = self.drawn.get(key, [])
            besides = self.at_most.get(key, []) if self.world.offered else []
            highest = paid + sum(units for units, _ in drawn)
            if highest + sum(most for _, most in besides) >= 2**62:
                raise DoesNotFit("the amounts of this TRIP are too large to add up")
            amount = paid + sum(units * pick for units, pick in drawn)
            amount += sum(most for most, _ in besides)
            unknown = model.new_bool_var(f"nobody knows what is spent for {want.id}")
            model.add_max_equality(unknown, [0, *self.unpriced.get(key, [])])
            self.spends.append((amount, unknown))
            self.unstated.append(reference.unstated(file, self.world, want.spends))

    def _hold_to_the_wants(self) -> list[set[int]]:
        """Every must is met and every must-not is kept. Returns what could meet a must.

        That is, for each PERSON, the OPTIONs that could meet a must of theirs. An OPTION of
        an open pair meets a must only where the solver chooses that it SATISFIES the WANT,
        and then no PERSON for whom the WANT is a must-not takes part in it.
        """
        model, file, world = self.model, self.file, self.world
        meets: list[set[int]] = [set() for _ in file.persons]
        for want in self._delivered():
            for index, option in enumerate(file.options):
                if (option.id, want.id) in world.might_satisfy:
                    for number, person in enumerate(file.persons):
                        if person.id in want.must_nots:
                            self._rule_out(number, index)
            would = [
                index
                for index, option in enumerate(file.options)
                if (option.id, want.id) in world.satisfies
            ]
            open_here = [
                (index, self.does[option.id, want.id])
                for index, option in enumerate(file.options)
                if (option.id, want.id) in self.does
            ]
            for number, person in enumerate(file.persons):
                takes = self.takes[number]
                if person.id in want.must_nots:
                    for index, does in open_here:
                        model.add_bool_or([takes[index].negated(), does.negated()])
                elsewhere = (want.id, person.id) in world.another_option
                if person.id in want.musts and not elsewhere:
                    meets[number].update([*would, *(index for index, _ in open_here)])
                    met: list[cp_model.IntVar] = [takes[index] for index in would]
                    for index, does in open_here:
                        here = model.new_bool_var(f"{person.id} gets {want.id} by {index}")
                        model.add_implication(here, takes[index])
                        model.add_implication(here, does)
                        met.append(here)
                    model.add_bool_or(met)
        self._keep_to_the_limits_from_below(meets)
        self._keep_to_the_limits()
        self._keep_to_the_times_of_day()
        self._keep_together()
        return meets

    def _keep_together(self) -> None:
        """Every WANT to be together is kept, as ``reference._together`` says. In each OPTION
        that might SATISFY the WANT it names, or in every OPTION where it names none, each
        PERSON for whom it is a must takes part where each PERSON whom it names does, and none
        of them takes part where the PERSON does not. Each PERSON for whom it is a must-not
        takes part with none of them. An OPTION of an open pair counts only where the solver
        chooses that it SATISFIES the WANT.

        ``self.joining`` keeps each PERSON and OPTION, by position, where a must of these can
        ask the PERSON to take part: leaving them out of the OPTION can break it.
        """
        model, file, world = self.model, self.file, self.world
        position = {person.id: number for number, person in enumerate(file.persons)}
        self.joining: set[tuple[int, int]] = set()
        for want in file.wants:
            asks = want.together
            if asks is None or not (want.musts or want.must_nots):
                continue
            for index, option in enumerate(file.options):
                when: list[cp_model.IntVar] = []
                if asks.of is not None and (option.id, asks.of) not in world.might_satisfy:
                    if (option.id, asks.of) not in self.does:
                        continue
                    when = [self.does[option.id, asks.of]]
                for holder in want.musts:
                    mine = self.takes[position[holder]][index]
                    for other in asks.others(holder):
                        theirs = self.takes[position[other]][index]
                        _when(model.add(mine == theirs), *when)
                        self.joining |= {(position[holder], index), (position[other], index)}
                for holder in want.must_nots:
                    mine = self.takes[position[holder]][index]
                    for other in asks.others(holder):
                        theirs = self.takes[position[other]][index]
                        model.add_bool_or(
                            [mine.negated(), theirs.negated(), *(each.negated() for each in when)]
                        )

    def _keep_to_the_limits_from_below(self, meets: list[set[int]]) -> None:
        """Every limit from below is kept: each PERSON for whom it is a must takes part in at
        least so many OPTIONs that SATISFY the named WANT, and so does anybody for whom the
        solver chooses to keep it. Adds to ``meets`` the OPTIONs that count toward it.

        An OPTION counts where it SATISFIES that WANT in this world. An OPTION of an open pair
        counts where the solver chooses that it SATISFIES the WANT. Where OPTIONs outside the
        FILE make up what the PERSON lacks, as ``reference.found_elsewhere`` says, the limit
        asks nothing of the plan. A limit for each day asks it on each day: see
        ``_keep_to_a_limit_from_below_each_day``.
        """
        model, file, world = self.model, self.file, self.world
        for want in file.wants:
            at_least = want.at_least
            if at_least is None or not self._asks(want):
                continue
            would = [
                index
                for index, option in enumerate(file.options)
                if (option.id, at_least.of) in world.satisfies
            ]
            open_here = [
                (index, self.does[option.id, at_least.of])
                for index, option in enumerate(file.options)
                if (option.id, at_least.of) in self.does
            ]
            for number, person in enumerate(file.persons):
                kept = self._kept_when(want, person.id)
                if kept is None:
                    continue
                if not reference.fits_in_trip(file, at_least):
                    _when(model.add_bool_or([]), *kept)
                    continue
                if at_least.stretch is not None:
                    self._keep_to_a_limit_from_below_each_day(want, number, would, open_here, kept)
                    meets[number].update([*would, *(index for index, _ in open_here)])
                    continue
                if at_least.seconds is not None:
                    self._keep_to_a_time_from_below(want, number, would, open_here, kept)
                    meets[number].update([*would, *(index for index, _ in open_here)])
                    continue
                if reference.found_elsewhere(file, world, at_least, person.id):
                    continue
                meets[number].update([*would, *(index for index, _ in open_here)])
                takes = self.takes[number]
                met: list[cp_model.IntVar] = [takes[index] for index in would]
                for index, does in open_here:
                    here = model.new_bool_var(f"{person.id} counts {index} for {want.id}")
                    model.add_implication(here, takes[index])
                    model.add_implication(here, does)
                    met.append(here)
                _when(model.add(sum(met) >= (at_least.times or 0)), *kept)

    def _keep_to_a_limit_from_below_each_day(
        self,
        want: Want,
        number: int,
        would: list[int],
        open_here: list[tuple[int, cp_model.IntVar]],
        kept: list[cp_model.IntVar],
    ) -> None:
        """A limit from below for each day is kept for one PERSON: on each of its days, they
        take part in so many OPTIONs that SATISFY the named WANT and start within that day's
        stretch, or spend so long in them.

        Each counts the length the solver chooses where it chooses one, the soonest it can end
        where the world chooses, and nothing where nobody knows its end. Where the world has
        another OPTION for the WANT and the PERSON, OPTIONs outside the FILE make up what they
        lack on each day, so far as ``reference.found_each_day`` allows: the solver chooses
        how much is found on each day, and those found, with the OPTIONs of the plan, keep to
        each limit on that WANT for the whole TRIP that is a must for the PERSON.
        """
        model, file, world = self.model, self.file, self.world
        at_least = want.at_least
        assert at_least is not None and at_least.stretch is not None
        days = file.days_from_below(at_least.stretch)
        if not days:
            return
        person = file.persons[number].id
        takes = self.takes[number]
        counted = [(index, takes[index]) for index in would]
        for index, does in open_here:
            both = model.new_bool_var(f"{person} counts {index} for {want.id}")
            model.add_bool_or([takes[index].negated(), does.negated(), both])
            model.add_implication(both, takes[index])
            model.add_implication(both, does)
            counted.append((index, both))

        def amount(index: int, counts: cp_model.IntVar) -> cp_model.LinearExprT | None:
            """What an OPTION adds where ``counts`` holds: one, or the time it spends."""
            if at_least.seconds is None:
                return counts
            terms, length = self.terms[index], self.length[index]
            if terms.ends_soonest is not None:
                return counts * terms.ends_soonest
            if self.endless[index]:
                return None
            if isinstance(length, int):
                return counts * length
            return self._spends(index, counts)

        each = at_least.seconds if at_least.seconds is not None else (at_least.times or 0)
        on_days: dict[int, list[cp_model.LinearExprT]] = {day: [] for day in days}
        for index, counts in counted:
            for day, on in self._on_each_day(index, at_least.stretch).items():
                if day not in on_days:
                    continue
                here = model.new_bool_var(f"{person} counts {index} on day {day} for {want.id}")
                model.add_implication(here, counts)
                model.add(here <= on)
                added = amount(index, here)
                if added is not None:
                    on_days[day].append(added)
        limits = [
            limit.at_most
            for limit in file.limits_on(at_least.of)
            if limit.at_most is not None and person in limit.musts and not limit.at_most.each_day
        ]
        if (at_least.of, person) not in world.another_option:
            for day in days:
                _when(model.add(sum(on_days[day]) >= each), *kept)
            return
        if not limits:
            return  # what is found makes up every day
        # What is found on each day, and whether anything is: as many as the PERSON lacks
        # there, or one that takes as long as they lack there.
        lacks: list[cp_model.IntVar] = []
        found: list[cp_model.IntVar] = []
        for day in days:
            lack = model.new_int_var(0, each, f"{person} lacks {want.id} on day {day}")
            some = model.new_bool_var(f"{person} finds {want.id} on day {day}")
            _when(model.add(sum([*on_days[day], lack]) >= each), *kept)
            _when(model.add(lack == 0), some.negated())
            lacks.append(lack)
            found.append(some)
        # The OPTIONs of the plan that such a limit counts, as it always counts them.
        listed: list[tuple[int, cp_model.IntVar]] = []
        for index, option in enumerate(file.options):
            pair = (option.id, at_least.of)
            if pair in world.might_satisfy:
                listed.append((index, takes[index]))
            elif pair in self.does:
                both = model.new_bool_var(f"{person} lists {index} for {want.id}")
                model.add_bool_or([takes[index].negated(), self.does[pair].negated(), both])
                model.add_implication(both, takes[index])
                model.add_implication(both, self.does[pair])
                listed.append((index, both))
        for limit in limits:
            if limit.seconds is None:
                more = sum(lacks) if at_least.seconds is None else sum(found)
                mine = sum(counts for _, counts in listed)
                _when(model.add(mine + more <= limit.most), *kept)
            elif at_least.seconds is not None:
                spent = [self._counts_toward(limit, index, counts) for index, counts in listed]
                _when(model.add(sum([*spent, *lacks]) <= limit.most), *kept)

    def _keep_to_a_time_from_below(
        self,
        want: Want,
        number: int,
        would: list[int],
        open_here: list[tuple[int, cp_model.IntVar]],
        kept: list[cp_model.IntVar],
    ) -> None:
        """A limit from below on the time spent is kept for one PERSON: the time from the start
        to the end of each OPTION that counts toward it adds up to at least the limit.

        Each counts the length the solver chooses where it chooses one, the soonest it can end
        where the world chooses, and nothing where nobody knows its end. Where OPTIONs outside
        the FILE make up what the PERSON lacks, as ``reference.found_elsewhere`` says, the
        limit asks nothing of the plan: that depends on how many OPTIONs that a limit on the
        times of the WANT counts the PERSON takes part in.
        """
        model, file, world = self.model, self.file, self.world
        at_least = want.at_least
        assert at_least is not None and at_least.seconds is not None
        person = file.persons[number].id
        takes = self.takes[number]
        spent: list[cp_model.LinearExprT] = []
        counted = [(index, takes[index]) for index in would]
        for index, does in open_here:
            both = model.new_bool_var(f"{person} spends {index} for {want.id}")
            model.add_bool_or([takes[index].negated(), does.negated(), both])
            model.add_implication(both, takes[index])
            model.add_implication(both, does)
            counted.append((index, both))
        for index, counts in counted:
            terms, length = self.terms[index], self.length[index]
            if terms.ends_soonest is not None:
                spent.append(counts * terms.ends_soonest)
            elif self.endless[index]:
                continue
            elif isinstance(length, int):
                spent.append(counts * length)
            else:
                spent.append(self._spends(index, counts))
        enough = model.add(sum(spent) >= at_least.seconds)
        if not reference.found_elsewhere(file, world, at_least, person):
            _when(enough, *kept)  # nothing outside the FILE helps, whatever the plan
            return
        # Outside the FILE, one more OPTION makes up what they lack, where they do not already
        # take part in as many as a limit on the times of the WANT allows.
        room: list[cp_model.IntVar] = []
        for limit in file.limits_on(at_least.of):
            most = limit.at_most
            if most is None or person not in limit.musts or most.each_day or most.seconds:
                continue
            listed: list[cp_model.LinearExprT] = []
            for index, option in enumerate(file.options):
                pair = (option.id, at_least.of)
                if pair in world.might_satisfy:
                    listed.append(takes[index])
                elif pair in self.does:
                    both = model.new_bool_var(f"{person} lists {index} for {limit.id}")
                    model.add_bool_or([takes[index].negated(), self.does[pair].negated(), both])
                    model.add_implication(both, takes[index])
                    model.add_implication(both, self.does[pair])
                    listed.append(both)
            fits = model.new_bool_var(f"{person} has room for one more {limit.id}")
            _when(model.add(sum(listed) + 1 <= most.most), fits)
            _when(model.add(sum(listed) + 1 > most.most), fits.negated())
            room.append(fits)
        elsewhere = model.new_bool_var(f"{person} finds time for {want.id} elsewhere")
        model.add_bool_and(room).only_enforce_if(elsewhere)  # pyright: ignore[reportUnknownMemberType]
        _when(enough, *kept, elsewhere.negated())

    def _keep_to_the_limits(self) -> None:
        """Every limit is kept: nobody for whom it is a must takes part in more OPTIONs that
        SATISFY the named WANT, or spends more time in them. Nor does anybody for whom the
        solver chooses to keep it.

        An OPTION counts where it SATISFIES that WANT or nobody knows. An OPTION of an open
        pair counts where the solver chooses that it SATISFIES the WANT. Another OPTION for
        the WANT, outside the FILE, is not counted: it is at most that PERSON's one, and it
        takes no time. A limit on the time spent counts each OPTION by how long it takes in
        this world, and one with no end by more than the limit.
        """
        model, file, world = self.model, self.file, self.world
        for want in file.wants:
            # A limit that is a must for nobody, and that the model may keep for nobody,
            # limits nobody.
            if want.at_most is None or not self._asks(want):
                continue
            counted = want.at_most.of
            options = list(enumerate(file.options))
            might = [
                index for index, option in options if (option.id, counted) in world.might_satisfy
            ]
            open_here = [
                (index, self.does[option.id, counted])
                for index, option in options
                if (option.id, counted) in self.does
            ]
            if want.at_most.each_day:
                self._keep_to_a_limit_each_day(want, might, open_here)
                continue
            at_most = want.at_most
            lengths = {
                index: reference.lasts_in(world, file.options[index].id)
                for index in [*might, *(index for index, _ in open_here)]
            }
            for number, person in enumerate(file.persons):
                kept = self._kept_when(want, person.id)
                if kept is None:
                    continue
                takes = self.takes[number]
                times: list[cp_model.LinearExprT] = [
                    self._counts_toward(at_most, index, takes[index]) for index in might
                ]
                for index, does in open_here:
                    both = model.new_bool_var(f"{person.id} counts {index} toward {want.id}")
                    model.add_bool_or([takes[index].negated(), does.negated(), both])
                    times.append(self._counts_toward(at_most, index, both))
                if at_most.over(self.most_length.get(index, lengths[index]) for index in lengths):
                    _when(model.add(sum(times) <= at_most.most), *kept)

    def _counts_toward(
        self, at_most: AtMost, index: int, counts: cp_model.IntVar
    ) -> cp_model.LinearExprT:
        """What an OPTION counts toward a limit where ``counts`` holds, and 0 where it does
        not: one, or the time it takes. Where the solver chooses how long it takes, that is
        the length it chooses."""
        length = self.length[index]
        if at_most.seconds is None or isinstance(length, int):
            option = self.file.options[index].id
            return counts * at_most.counts(reference.lasts_in(self.world, option))
        return self._spends(index, counts)

    def time_in(self, index: int, counts: cp_model.IntVar) -> cp_model.IntVar:
        """The time an OPTION, by position, whose length the solver chooses spends where
        ``counts`` holds, as ``_spends`` gives it."""
        return self._spends(index, counts)

    def _spends(self, index: int, counts: cp_model.IntVar) -> cp_model.IntVar:
        """The time an OPTION whose length the solver chooses spends: that length where
        ``counts`` holds, and 0 where it does not. Each pair has one variable, which every
        limit on the time shares."""
        key = (index, counts.Index())
        if key not in self.time_spent:
            spent = self.model.new_int_var(0, self.most_length[index], f"{counts} spends")
            _when(self.model.add(spent == self.length[index]), counts)
            _when(self.model.add(spent == 0), counts.negated())
            self.time_spent[key] = spent
        return self.time_spent[key]

    def _asks(self, want: Want) -> bool:
        """Whether this WANT about the whole ITINERARY is a must for somebody, or the model
        may keep it for somebody."""
        return bool(want.musts) or any(each == want.id for each, _ in self.keep)

    def _kept_when(self, want: Want, person: str) -> list[cp_model.IntVar] | None:
        """When the model keeps this WANT about the whole ITINERARY for this PERSON: always,
        where it is a must for them, which is no condition, where the solver chooses to keep
        it for them, or never, which is None. A WANT to share can be a must-not, and the model
        keeps a dislike of it as one."""
        if person in want.musts or person in want.must_nots:
            return []
        keep = self.keep.get((want.id, person))
        return None if keep is None else [keep]

    def _counted_each_day(self) -> list[int]:
        """The OPTIONs that a limit for each day, or one from below for each day, counts or
        might count, by position.

        Such a limit is a must for somebody, or the model may keep it for somebody, and the
        OPTION SATISFIES the WANT that it names, or nobody knows, or the solver chooses.
        """
        named = {
            limit.of
            for want in self.file.wants
            for limit in (want.at_most, want.at_least)
            if limit is not None and limit.stretch is not None and self._asks(want)
        }
        return [
            index
            for index, option in enumerate(self.file.options)
            if any(
                (option.id, want) in self.world.might_satisfy or (option.id, want) in self.does
                for want in named
            )
        ]

    def _counted_by_the_clock(self, ends: bool = False) -> list[int]:
        """The OPTIONs that a WANT about when an OPTION starts, or with ``ends`` about when it
        is over, that is a must for somebody counts or might count, by position: they SATISFY
        the WANT that it names, or nobody knows, or the solver chooses."""
        named = {
            want.time_of_day.of
            for want in self.file.wants
            if want.time_of_day and want.time_of_day.ends == ends and want.musts
        }
        return [
            index
            for index, option in enumerate(self.file.options)
            if any(
                (option.id, want) in self.world.might_satisfy or (option.id, want) in self.does
                for want in named
            )
        ]

    def _day_zones(self) -> list[str]:
        """The time zones of the limits for each day, and from below for each day, that are a
        must for somebody, or that the model may keep for somebody, and of the WANTs about when
        an OPTION starts that are a must for somebody."""
        return sorted(
            {
                *(
                    limit.stretch.zone
                    for want in self.file.wants
                    for limit in (want.at_most, want.at_least)
                    if limit is not None and limit.stretch is not None and self._asks(want)
                ),
                *(
                    want.time_of_day.zone
                    for want in self.file.wants
                    if want.time_of_day and not want.time_of_day.ends and want.musts
                ),
            }
        )

    def _clocks(self) -> tuple[tuple[str, int, int], ...]:
        """The times of day at which the stretches of time are cut: each earliest time that
        a WANT about the time of day that is a must for somebody states, the second after
        each latest time, and where each stretch of a limit for each day, or from below for
        each day, starts and ends, of one that is a must for somebody or that the model may
        keep for somebody. Each comes with its time zone."""
        return tuple(
            sorted(
                {
                    *(
                        (want.time_of_day.zone, seconds, after)
                        for want in self.file.wants
                        if want.time_of_day is not None and want.musts
                        for seconds, after in (
                            (want.time_of_day.earliest, 1 if want.time_of_day.ends else 0),
                            (want.time_of_day.latest, 1),
                        )
                        if seconds is not None
                    ),
                    *(
                        (limit.stretch.zone, seconds, 0)
                        for want in self.file.wants
                        for limit in (want.at_most, want.at_least)
                        if limit is not None and limit.stretch is not None and self._asks(want)
                        for seconds in (limit.stretch.starts, limit.stretch.ends)
                    ),
                }
            )
        )

    def _stretches(self, index: int) -> list[tuple[int, cp_model.IntVar]]:
        """The stretches of time in which an OPTION can start, each with the choice that it
        starts in that one, and a time in it.

        Each stretch lies on one day by the clocks of every limit for each day and every WANT
        about the time of day, on one side of each time of day that such a WANT states, and
        within one stretch of each day of such a limit, or between two. An OPTION with a fixed
        start has one stretch, its start. For another, the times of the model are cut wherever
        the date changes by one of those clocks, at each of those times of day, and where each
        stretch of such a limit starts and ends, and the solver chooses the stretch that holds
        the start, as it chooses a window. The times of the model are cut no earlier than the
        TRIP starts and no later than it ends, where a DECISION says when, and only between
        the earliest and the latest start of the OPTION's windows, where it has some, as
        ``_window_bounds`` gives them: no OPTION starts outside them.
        """
        if index in self._days:
            return self._days[index]
        model, file, option = self.model, self.file, self.file.options[index]
        at = self.terms[index].fixed_start
        if at is not None:
            self._days[index] = [(at, self.used[index])]
            return self._days[index]
        first, last = self.zero + self.earliest, self.zero + self.latest
        starts, ends = file.trip_opens(), file.trip_closes()
        if starts is not None:
            first = max(first, starts)
        if ends is not None:
            last = min(last, ends)
        # Where the OPTION happens, one of its windows holds its start.
        earliest, latest = self._window_bounds(index)
        if earliest is not None:
            first = max(first, earliest)
        if latest is not None:
            last = min(last, latest)
        # No day lasts longer than ``_LONGEST_DAY``, so this stretch is cut too often.
        if (last - first) // _LONGEST_DAY > _MOST_DAYS + 1:
            raise DoesNotFit("the times this TRIP can reach are on too many days")
        marks = sorted(
            {
                *(
                    mark
                    for zone in self._day_zones()
                    for mark in reference.day_changes(zone, first + 1, last)
                ),
                *reference.clock_cuts(self._clocks(), first, last),
            }
        )
        if len(marks) >= _MOST_DAYS:
            raise DoesNotFit("the times this TRIP can reach are on too many days")
        stretches: list[tuple[int, cp_model.IntVar]] = []
        opens = [first, *marks]
        closes = [*(mark - 1 for mark in marks), last]
        for number, (since, until) in enumerate(zip(opens, closes, strict=True)):
            chosen = model.new_bool_var(f"{option.id} starts in stretch {number}")
            _when(model.add(self.start[index] >= since - self.zero), chosen)
            _when(model.add(self.start[index] <= until - self.zero), chosen)
            stretches.append((since, chosen))
        model.add(sum(chosen for _, chosen in stretches) == self.used[index])
        self._days[index] = stretches
        return stretches

    def _on_each_day(self, index: int, each: EachDay) -> dict[int, cp_model.LinearExprT]:
        """For each day of a limit for each day on which an OPTION can start, whether it
        starts within that day's stretch. Several stretches of time can lie within one."""
        days: dict[int, list[cp_model.IntVar]] = {}
        for since, chosen in self._stretches(index):
            day = reference.day_of_stretch(each, since)
            if day is not None:
                days.setdefault(day, []).append(chosen)
        return {day: sum(found) for day, found in days.items()}

    def _keep_to_a_limit_each_day(
        self, want: Want, might: Sequence[int], open_here: Sequence[tuple[int, cp_model.IntVar]]
    ) -> None:
        """Nobody for whom a limit for each day is a must, or for whom the solver chooses to
        keep it, takes part in more OPTIONs that SATISFY the named WANT and start within one
        day's stretch.

        ``might`` holds the OPTIONs that count wherever the PERSON takes part, and
        ``open_here`` those that count where the solver chooses that they SATISFY the WANT.
        """
        model, file = self.model, self.file
        at_most = want.at_most
        if at_most is None:
            return
        counted = [(index, None) for index in might] + [(index, does) for index, does in open_here]
        lengths = {
            index: reference.lasts_in(self.world, file.options[index].id) for index, _ in counted
        }
        if at_most.stretch is None:
            return
        on_days = {index: self._on_each_day(index, at_most.stretch) for index, _ in counted}
        days = sorted({day for found in on_days.values() for day in found})
        for number, person in enumerate(file.persons):
            kept = self._kept_when(want, person.id)
            if kept is None:
                continue
            takes = self.takes[number]
            for day in days:
                times: list[cp_model.LinearExprT] = []
                for index, does in counted:
                    on = on_days[index].get(day)
                    if on is None:
                        continue
                    name = f"{person.id} counts {index} on day {day} toward {want.id}"
                    both = model.new_bool_var(name)
                    # It counts where the PERSON takes part, it starts on the day, and it
                    # SATISFIES the WANT where the solver chooses that.
                    parts = [takes[index], does] if does is not None else [takes[index]]
                    counted_here: list[cp_model.LinearExprT] = [*parts, on]
                    model.add(both >= sum(counted_here) - len(parts))
                    times.append(self._counts_toward(at_most, index, both))
                if at_most.over(
                    self.most_length.get(index, lengths[index]) for index, _ in counted
                ):
                    _when(model.add(sum(times) <= at_most.most), *kept)

    def _keep_to_the_times_of_day(self) -> None:
        """Every WANT about the time of day is kept: nobody for whom it is a must takes part
        in an OPTION that SATISFIES the WANT it names and starts outside its times, or is over
        outside its times.

        An OPTION counts where it SATISFIES that WANT or nobody knows, and an OPTION of an
        open pair where the solver chooses that it SATISFIES the WANT. Each stretch in which
        such an OPTION can start lies on one side of each time of day of such a WANT, on one
        date: the start of the stretch says whether a WANT about when it starts allows it. For
        a WANT about when it is over, it says the time by which the OPTION is over, and the
        time before which it is not, the same for each start in it: the OPTION starts in time
        to be over by the first, and is not over before the second. An OPTION that has no end
        can start in no stretch, and nor can one that takes a day or more, where a WANT that
        says by when it is over names no date. Where a plan relies on a length of the OPTION,
        it counts with that length, and with ``Terms.ends_soonest`` for being over too early.
        """
        model, file, world = self.model, self.file, self.world
        for want in file.wants:
            timing = want.time_of_day
            if timing is None or not want.musts:
                continue
            for index, option in enumerate(file.options):
                pair = (option.id, timing.of)
                if pair not in world.might_satisfy and pair not in self.does:
                    continue
                does = [self.does[pair]] if pair in self.does else []
                lasts = None if self.endless[index] else self.lasts[index]
                terms, length = self.terms[index], self.length[index]
                # How long the OPTION takes where it is not over before a time.
                reach = length if terms.ends_soonest is None else terms.ends_soonest
                outside: list[cp_model.IntVar] = []
                latest: list[tuple[cp_model.IntVar, int]] = []
                earliest: list[tuple[cp_model.IntVar, int]] = []
                for since, chosen in self._stretches(index):
                    if not timing.ends:
                        if not timing.keeps(since):
                            outside.append(chosen)
                        continue
                    if lasts is None or (lasts >= 86_400 and not timing.all_day()):
                        outside.append(chosen)
                        continue
                    if timing.has_an_end_by():
                        latest.append((chosen, timing.by(since) - self.zero))
                    if timing.has_an_end_from():
                        earliest.append((chosen, timing.from_(since) - self.zero))
                for number, person in enumerate(file.persons):
                    if person.id not in want.musts:
                        continue
                    takes = self.takes[number][index]
                    for chosen in outside:
                        model.add_bool_or(
                            [chosen.negated(), takes.negated(), *(each.negated() for each in does)]
                        )
                    for chosen, at in latest:
                        _when(model.add(self.start[index] + length <= at), chosen, takes, *does)
                    for chosen, at in earliest:
                        _when(model.add(self.start[index] + reach >= at), chosen, takes, *does)
                    if latest and not timing.all_day() and not isinstance(length, int):
                        # Where it names no date, the OPTION is over in less than a day.
                        _when(model.add(length < 86_400), takes, *does)

    def _delivered(self) -> list[Want]:
        """The WANTs about something an OPTION can deliver.

        The path settles a WANT about where the TRIP ends, and a limit has its own rule.
        """
        return [want for want in self.file.wants if want.delivered]

    def _lay_out_path(self, number: int) -> None:
        """One PERSON's path: a circuit through the OPTIONs they do.

        The two ends of the path are one point of the circuit. A PERSON travels from where
        their path begins to the OPTION they do first, and from the one they do last to where
        their path has to end. ``moved`` says whether the PERSON has moved by the end of an
        OPTION, and ``arrived`` when they last arrived. These are only ever pushed one way:
        towards "has moved" and "arrived later". That way is the one that forbids more, so the
        solver gains nothing by going further than the truth.
        """
        model, options = self.model, self.file.options
        person, takes = self.file.persons[number], self.takes[number]
        ends = len(options)  # the two ends of the path, as one point of the circuit
        nothing = model.new_bool_var(f"{person.id} takes part in nothing")
        arcs: list[tuple[int, int, cp_model.LiteralT]] = [(ends, ends, nothing)]
        follows: dict[tuple[int, int], cp_model.IntVar] = {}
        between: dict[tuple[int, int], _Taken] = {}
        start, asked = self._begins_at(person.id), self._has_to_end_at(person.id)
        moved = [model.new_bool_var(f"{person.id} moved by {o.id}") for o in options]
        arrived = [
            model.new_int_var(self.earliest, self.latest + self.room, f"{person.id} at {o.id}")
            for o in options
        ]
        for index, option in enumerate(options):
            model.add_implication(takes[index], nothing.negated())
            arcs.append((index, index, takes[index].negated()))
            first = model.new_bool_var(f"{person.id} starts with {option.id}")
            last = model.new_bool_var(f"{person.id} ends with {option.id}")
            follows[ends, index], follows[index, ends] = first, last
            arcs += [(ends, index, first), (index, ends, last)]
            done = None if self.endless[index] else self.start[index] + self.length[index]
            if self.moves[index]:
                _when(model.add(moved[index] == 1), takes[index])
                if done is not None:
                    _when(model.add(arrived[index] >= done), takes[index])
            if (number, index) in self.left_out:
                continue  # the PERSON does not take part in it, so they travel neither to it nor on
            between[ends, index] = self._sets_out(start, first, index, moved, arrived)
            between[index, ends] = []
            for there, when in asked:
                if option.destination == there:
                    continue
                if done is not None:
                    going = self._both(last, when)
                    between[index, ends] += self._ends_there(going, there, option.destination, done)
                else:
                    # Nobody knows when the OPTION ends, so the PERSON never leaves it.
                    _when(model.add(last == 0), *when)
        if start is not None:
            # A PERSON who takes part in nothing stays where they start from, or travels on.
            between[ends, ends] = [
                taken
                for there, when in asked
                if there != start
                for taken in self._ends_there(self._both(nothing, when), there, start)
            ]

        passes = self._passes_over(number)
        for before, earlier in enumerate(options):
            for after, later in enumerate(options):
                if before == after or self.endless[before]:
                    continue
                if (number, before) in self.left_out or (number, after) in self.left_out:
                    continue
                if self._too_late(before, after):
                    continue  # the later OPTION starts before the earlier one can end
                if passes[before] >> after & 1:
                    continue  # an OPTION the PERSON has to take part in lies between them
                name = f"{person.id}: {later.id} after {earlier.id}"
                if earlier.destination == later.origin:
                    next_ = self._goes_straight_on(name, before, after, moved, arrived)
                else:
                    taken = self._goes_by_ways(name, before, after, moved, arrived)
                    if taken is None:
                        continue
                    next_, between[before, after] = taken
                follows[before, after] = next_
                arcs.append((before, after, next_))
                _when(model.add(self.turn[after] >= self.turn[before] + 1), next_)
        model.add_circuit(arcs)
        self._hold_to_the_last(number, follows)
        if self.plain:
            self._keep_apart(number)
        self.nothing.append(nothing)
        self.follows.append(follows)
        self.routes.append(between)

    def _hold_to_the_last(
        self, number: int, follows: Mapping[tuple[int, int], cp_model.IntVar]
    ) -> None:
        """Every OPTION on this PERSON's path but the last ends no later than the last one
        starts.

        Each OPTION on the path ends before the one after it starts, so the circuit holds this
        one step at a time, and this rules out nothing more. Said at once, the solver sees
        without searching the order of the rest that an OPTION which cannot end before the
        last one starts is not on the path. Where the last OPTION is a flight home that nothing
        can follow, a night in a hotel after it is one. Without this, one question about such
        a night took the solver eight minutes.

        The same holds at the other end: every OPTION but the first starts no earlier than the
        first one ends. Said as well, that made the search for a plan that works go through
        twice as many conflicts on one TRIP, and no question has needed it.
        """
        model, options = self.model, self.file.options
        person, takes = self.file.persons[number], self.takes[number]
        ends = len(options)
        last_starts = model.new_int_var(self.earliest, self.latest, f"{person.id} last starts")
        for index in range(len(options)):
            last = follows[index, ends]
            _when(model.add(last_starts == self.start[index]), last)
            if not self.endless[index]:
                done = self.start[index] + self.length[index]
                _when(model.add(done <= last_starts), takes[index], last.negated())

    def _start_bounds(self, index: int) -> tuple[int | None, int | None]:
        """The earliest and the latest that an OPTION can start where it happens, in the
        model's time. None: no limit.

        A fixed start is both. Otherwise its windows limit it, and the TRIP's start and end.
        """
        terms, lasts = self.terms[index], None if self.endless[index] else self.lasts[index]
        earliest: int | None = None
        latest: int | None = None
        if terms.fixed_start is not None:
            earliest = latest = terms.fixed_start
        else:
            earliest, latest = self._window_bounds(index)
        opens, closes = self.file.trip_opens(), self.file.trip_closes()
        if opens is not None:
            earliest = opens if earliest is None else max(earliest, opens)
        if closes is not None and lasts is not None:
            ends = closes - lasts
            latest = ends if latest is None else min(latest, ends)
        return (
            None if earliest is None else earliest - self.zero,
            None if latest is None else latest - self.zero,
        )

    def _window_bounds(self, index: int) -> tuple[int | None, int | None]:
        """The earliest and the latest that an OPTION can start where it happens, by its
        windows alone: one of them holds its start. None: no limit."""
        terms, lasts = self.terms[index], None if self.endless[index] else self.lasts[index]
        limits = [reference.start_limits(window, lasts) for window in terms.windows]
        held = [each for each in limits if each is not None]
        earliest: int | None = None
        latest: int | None = None
        if held and all(low is not None for low, _ in held):
            earliest = min(low for low, _ in held if low is not None)
        if held and all(high is not None for _, high in held):
            latest = max(high for _, high in held if high is not None)
        return earliest, latest

    def _rule_out_what_overlaps(self) -> None:
        """Each PERSON takes no part in an OPTION that overlaps one they have to take part in.

        Where neither of two OPTIONs can end before the other can start at the latest, by the
        bounds of ``_start_bounds``, the two overlap however they are timed. An OPTION with no
        end comes before nothing. A PERSON who has to take part in one of them, as
        ``_have_to_take`` says, is in no plan with the other, so no travel is built for them
        to it or from it.
        """
        count = len(self.file.options)
        for number, person in enumerate(self.file.persons):
            for must in sorted(self.have_to.get(person.id, ())):
                for index in range(count):
                    if index == must or (number, index) in self.left_out:
                        continue
                    if self._cannot_come_before(index, must) and self._cannot_come_before(
                        must, index
                    ):
                        self._rule_out(number, index)
            if self.plain:
                self._take_one_of_two_apart(number)

    def _cannot_come_before(self, before: int, after: int) -> bool:
        """Whether one OPTION can never end before another starts: it has no end, or it
        cannot end before the other starts at the latest."""
        return self.endless[before] or self._too_late(before, after)

    def _passes_over(self, number: int) -> list[int]:
        """For each OPTION, the OPTIONs that cannot come right after it on this PERSON's path,
        as the bits of a whole number.

        An OPTION that the PERSON has to take part in is on their path, as ``_have_to_take``
        says. Where it cannot end before one OPTION starts at the latest, it comes after that
        one. Where another OPTION cannot end before it starts at the latest, it comes before
        that other one. So it lies between the two, and the second never comes right after
        the first. An OPTION with no end comes before nothing.
        """
        count = len(self.file.options)
        passes = [0] * count
        for must in self.have_to.get(self.file.persons[number].id, ()):
            later = 0  # the OPTIONs that come after this one
            for index in range(count):
                if index != must and self._cannot_come_before(index, must):
                    later |= 1 << index
            if not later:
                continue
            for index in range(count):
                if index != must and self._cannot_come_before(must, index):
                    passes[index] |= later
        return passes

    def _too_late(self, before: int, after: int) -> bool:
        """Whether one OPTION starts too early to come after another on a PERSON's path: at
        the latest it can, before the other can end at the earliest.

        The path holds the later OPTION to start no earlier than the end of the one before
        it, so a path with them in this order never works. It is left out of the model.
        """
        earliest, latest = self.bounds[before][0], self.bounds[after][1]
        return (
            earliest is not None and latest is not None and latest < earliest + self.lasts[before]
        )

    def _take_one_of_two_apart(self, number: int) -> None:
        """This PERSON takes part in no OPTION that is apart from one they have to take part in.

        ``reference.NoTimeBetween`` says which two OPTIONs are apart in this world: neither
        leaves the time to do the other after it, with the travel between them, by their fixed
        starts or their windows. ``_have_to_take`` says which OPTIONs the PERSON has to take
        part in. The path would rule the other OPTION out too, but only route by route. Ruled
        out before the path is laid out, the solver sees at once that the PERSON is in no plan
        with it, however many OPTIONs with no fixed time could lie between the two on a path,
        and no travel is built for the PERSON to it or from it.

        The other OPTION can be any that starts at a fixed time or inside its windows. Where a
        PERSON has to take a flight that lands after every dinner on that day could start, and
        no WAY leads to its airport in time, a must of theirs to eat that night has no dinner
        left to meet it, and the solver sees that before it lays out any path. Without the
        windows, one question about such a dinner took the solver more than forty seconds.

        Only the pairs with an OPTION that the PERSON has to take part in are looked at.
        Stating every pair made a day of many rides slower to check, and gained nothing there.

        Like ``_keep_apart``, this is only in the model of a plain question.
        """
        theirs = self.have_to.get(self.file.persons[number].id, ())
        timed = [
            index
            for index, terms in enumerate(self.terms)
            if None not in reference.start_range(terms) and (number, index) not in self.left_out
        ]
        for one in sorted(theirs):
            for other in timed:
                if (number, other) not in self.left_out and self.no_time.apart(one, other):
                    self._rule_out(number, other)

    def _keep_apart(self, number: int) -> None:
        """No two OPTIONs that this PERSON takes part in overlap.

        The path says so already: each OPTION on it starts no earlier than the one before it
        ends. Said outright, the solver sees at once that two talks that take time cannot both
        be taken at the same hour, however many others lie between them on a path. An OPTION
        that takes no time can be at the start or at the end of another one and never inside
        it, by the path and by the solver's own rule for intervals. An OPTION with no limit to
        how long it takes is left to the path.

        This is only in the model of a plain question. It helps the solver prove that nothing
        works. Where the solver looks for a best value, it made the search longer on trips
        with many OPTIONs that overlap.
        """
        model, takes = self.model, self.takes[number]
        person = self.file.persons[number]
        spans: list[cp_model.IntervalVar] = []
        for index, option in enumerate(self.file.options):
            if (number, index) in self.left_out or self.endless[index]:
                continue
            name = f"{person.id} in {option.id}"
            start, length = self.start[index], self.length[index]
            if isinstance(length, int):
                span = model.new_optional_fixed_size_interval_var(start, length, takes[index], name)
            else:
                longest = self.latest + self.most_length[index]
                end = model.new_int_var(self.earliest, longest, f"end {name}")
                model.add(end == start + length)
                span = model.new_optional_interval_var(start, length, end, takes[index], name)
            spans.append(span)
        if len(spans) > 1:
            model.add_no_overlap(spans)

    def _goes_straight_on(
        self,
        name: str,
        before: int,
        after: int,
        moved: Sequence[cp_model.IntVar],
        arrived: Sequence[cp_model.IntVar],
    ) -> cp_model.IntVar:
        """The choice that a PERSON does one OPTION right after another in the same PLACE."""
        model, margin = self.model, self.margins[after]
        next_ = model.new_bool_var(name)
        _when(model.add(self.start[after] >= self.start[before] + self.length[before]), next_)
        if not self.moves[after]:
            _when(model.add(moved[after] >= moved[before]), next_)
            _when(model.add(arrived[after] >= arrived[before]), next_)
        if margin is None:
            model.add_implication(next_, moved[before].negated())
        elif margin:
            _when(model.add(self.start[after] >= arrived[before] + margin), next_, moved[before])
        return next_

    def _goes_by_ways(
        self,
        name: str,
        before: int,
        after: int,
        moved: Sequence[cp_model.IntVar],
        arrived: Sequence[cp_model.IntVar],
    ) -> tuple[cp_model.IntVar, _Taken] | None:
        """The choice that a PERSON goes from one OPTION to the next by WAYs, and by which route.

        None when no route leads there, or when nobody knows how early a PERSON has to be
        there.
        """
        options = self.file.options
        here, there = options[before].destination, options[after].origin
        if not self._routes(here, there) or self.margins[after] is None:
            return None
        next_ = self.model.new_bool_var(name)
        free = self.start[before] + self.length[before]
        reached = self._travels(next_, here, there, free)
        return next_, self._arrives_for(after, reached, moved, arrived)

    def _sets_out(
        self,
        start: str | None,
        first: cp_model.IntVar,
        index: int,
        moved: Sequence[cp_model.IntVar],
        arrived: Sequence[cp_model.IntVar],
    ) -> _Taken:
        """The routes from where a PERSON's path begins to the OPTION they do first."""
        origin = self.file.options[index].origin
        if start is None or start == origin:
            return []
        if self.margins[index] is None:
            self.model.add(first == 0)  # no PERSON who travels there is known to be in time
            return []
        reached = self._travels(first, start, origin, None)
        return self._arrives_for(index, reached, moved, arrived)

    def _ends_there(
        self,
        taken: cp_model.IntVar,
        there: str,
        here: str,
        free: _Amount | None = None,
    ) -> _Taken:
        """The routes from where a PERSON is to where their path has to end.

        They take one while ``taken`` holds. The PERSON can leave after ``free``, or at any
        time where it is None.
        """
        if here == there:
            return []
        reached = self._travels(taken, here, there, free, last=True)
        return [(chosen, route) for chosen, route, _ in reached]

    def _arrives_for(
        self,
        after: int,
        reached: _Reached,
        moved: Sequence[cp_model.IntVar],
        arrived: Sequence[cp_model.IntVar],
    ) -> _Taken:
        """A PERSON who travels to an OPTION gets there its access cutoff before it starts."""
        model, margin = self.model, self.margins[after]
        for chosen, _, arrival in reached:
            if margin is None or arrival is None:
                raise AssertionError("no PERSON who travels there is known to be in time")
            _when(model.add(self.start[after] >= arrival + margin), chosen)
            if not self.moves[after]:
                _when(model.add(moved[after] == 1), chosen)
                _when(model.add(arrived[after] >= arrival), chosen)
        return [(chosen, route) for chosen, route, _ in reached]

    def _takes_the_ways(
        self, route: reference.Route, chosen: cp_model.IntVar, free: _Amount | None
    ) -> _Amount | None:
        """The WAYs of one route, taken one after another while ``chosen`` holds.

        ``free`` is when the PERSON can leave, or None where nothing holds them back. Returns
        when the last WAY ends, or None where it has no limit: then nobody knows.

        A WAY taken starts no earlier than the TRIP starts and ends no later than it ends.
        Nothing asks when a WAY that is not taken would start, so those are the bounds of the
        time it starts, with no condition: the solver works with bounds sooner than with
        conditions. On a Japan drive, the two slowest checks took 14 s and 15 s this way, and
        17 s each with a condition for each WAY, and all 56 calls 267 s instead of 294 s.
        """
        model, file = self.model, self.file
        opens, closes = file.trip_opens(), file.trip_closes()
        for place, (way, origin, destination) in enumerate(route):
            lasts = self.way_lasts[way]
            earliest, latest = self.earliest, self.latest
            if opens is not None:
                earliest = max(earliest, opens - self.zero)
            if closes is not None and lasts is not None:
                latest = min(latest, closes - self.zero - lasts)
            if self.world.outside or (closes is not None and lasts is None) or earliest > latest:
                # It is never over in time, or no time in the TRIP fits it.
                model.add_bool_or([chosen.negated()])
                earliest, latest = self.earliest, self.latest
            moment = model.new_int_var(earliest, latest, f"{chosen.name} leg {place}")
            self._keep_within_a_moving_trip(moment, lasts, chosen)
            if free is not None:
                _when(model.add(moment >= free), chosen)
            if way is None:
                self._outside_every_span(moment, origin, destination, chosen)
                if self.plain and self.facts:
                    # The check of the plan asks which side of each span this WAY is on.
                    self.moments[chosen.index, route, place] = moment
            free = None if lasts is None else moment + lasts
        self.legs.append((chosen, len(route)))
        return free

    def _travels(
        self,
        taken: cp_model.IntVar,
        here: str,
        there: str,
        free: _Amount | None,
        last: bool = False,
    ) -> _Reached:
        """Travel by WAYs from one PLACE to another.

        While ``taken`` holds, the PERSON takes exactly one route from ``here`` to ``there``,
        after ``free``. Otherwise they take none. Where no route leads there, ``taken`` cannot
        hold. ``last`` says that the PERSON does nothing after it. Returns each route with the
        choice that takes it and the time it arrives.

        Where only the quickest route is worth taking, as ``_quickest_alone`` says, the PERSON
        takes that one, and all its WAYs as one stretch of travel.
        """
        model = self.model
        possible = self._routes(here, there, last)
        quickest = self._quickest_alone(possible)
        if quickest is not None:
            return [(taken, quickest, self._takes_in_one_stretch(quickest, taken, free))]
        via = [taken]
        if len(possible) != 1:
            names = [f"{taken.name} by route {place}" for place in range(len(possible))]
            via = [model.new_bool_var(name) for name in names]
            model.add(sum(via) == taken)
        return [
            (chosen, route, self._takes_the_ways(route, chosen, free))
            for route, chosen in zip(possible, via, strict=True)
        ]

    def _quickest_alone(self, possible: Sequence[reference.Route]) -> reference.Route | None:
        """The one route worth taking among these, where only when a PERSON gets there can
        matter: the quickest, and of those the one with fewest WAYs. None where the choice of
        route can matter.

        A WAY can be taken at any time and as often as needed, costs nothing and SATISFIES no
        WANT, so in the plain question whether anything works, only when a route arrives
        matters, and the quickest arrives first whenever it sets out. Two things make the
        choice matter. One is an order that counts the WAYs taken, which only the questions
        that are not plain have. The other is a COMPLETE FACT about travel straight between two
        PLACEs where some route takes an unlisted WAY: it rules that WAY out for a span of
        time, and waiting for the span to pass, or another route, can be worth it. A route with
        a WAY that has no limit to how long it takes is never the quickest, and where every
        route has one, they are all kept.

        On a check that a test drive asked, this took the CPU time from 42.4 s to 33.9 s, and
        on a ranking from 396 s to 365 s, with the same answers.
        """
        if not self.plain or not possible:
            return None
        for route in possible:
            for way, origin, destination in route:
                if way is None and any(fact.covers(origin, destination) for fact in self.facts):
                    return None
        timed: list[tuple[int, int, reference.Route]] = []
        for route in possible:
            lasts = [self.way_lasts[way] for way, _, _ in route]
            if all(each is not None for each in lasts):
                timed.append((sum(each or 0 for each in lasts), len(route), route))
        if not timed:
            return None
        return min(timed, key=lambda each: each[:2])[2]

    def _takes_in_one_stretch(
        self, route: reference.Route, taken: cp_model.IntVar, free: _Amount | None
    ) -> _Amount:
        """The WAYs of one route, taken one straight after another from one moment while
        ``taken`` holds, as ``_takes_the_ways`` takes them each from a moment of its own. Every
        WAY of the route has a limit to how long it takes. Returns when the last WAY ends.

        The stretch starts no earlier than the TRIP starts and ends no later than it ends, so
        each of its WAYs does too.
        """
        model, file = self.model, self.file
        lasts = [self.way_lasts[way] or 0 for way, _, _ in route]
        total = sum(lasts)
        opens, closes = file.trip_opens(), file.trip_closes()
        earliest, latest = self.earliest, self.latest
        if opens is not None:
            earliest = max(earliest, opens - self.zero)
        if closes is not None:
            latest = min(latest, closes - self.zero - total)
        if self.world.outside or earliest > latest:
            # It is never over in time, or no time in the TRIP fits it.
            model.add_bool_or([taken.negated()])
            earliest, latest = self.earliest, self.latest
        moment = model.new_int_var(earliest, latest, f"{taken.name} sets out")
        self._keep_within_a_moving_trip(moment, total, taken)
        if free is not None:
            _when(model.add(moment >= free), taken)
        if self.facts:
            # The check of the plan asks which side of each span an unlisted WAY is on.
            at = 0
            for place, ((way, _, _), each) in enumerate(zip(route, lasts, strict=True)):
                if way is None:
                    self.moments[taken.index, route, place] = moment + at
                at += each
        self.legs.append((taken, len(route)))
        return moment + total

    def _begins_at(self, person: str) -> str | None:
        """Where a PERSON's path begins, where a FACT says so. None: wherever it suits."""
        stated = self.file.starts_from(person)
        return None if stated is None else stated.place

    def _has_to_end_at(self, person: str) -> list[tuple[str, list[cp_model.IntVar]]]:
        """Each PLACE where a PERSON's path has to end, and when: always, which is no
        condition, or where the solver chooses to keep a WANT that the PERSON likes.

        A WANT can ask those for whom it is a must to end the TRIP at a PLACE, and the model
        may keep one for a PERSON who likes it. No path ends at two PLACEs, so nothing works
        where two WANTs that hold name different ones for a PERSON. A PERSON who does nothing,
        with no FACT about where they start from, is where they have to end.
        """
        model = self.model
        kept: dict[str, list[list[cp_model.IntVar]]] = {}
        for want in self.file.wants:
            when = None if want.ends_at is None else self._kept_when(want, person)
            if want.ends_at is not None and when is not None:
                kept.setdefault(want.ends_at, []).append(when)
        # The path ends there where the solver keeps any of those WANTs.
        asked = [
            (there, self._any_of(f"{person} ends at {there}", whens))
            for there, whens in kept.items()
        ]
        for (_, one), (_, other) in combinations(asked, 2):
            model.add_bool_or([each.negated() for each in (*one, *other)])
        return asked

    def _both(self, taken: cp_model.IntVar, when: Sequence[cp_model.IntVar]) -> cp_model.IntVar:
        """The choice that ``taken`` holds and each of ``when`` holds too."""
        if not when:
            return taken
        model = self.model
        both = model.new_bool_var(f"{taken.name} where kept")
        _when(model.add_bool_and([taken, *when]), both)
        model.add_bool_or([taken.negated(), *(each.negated() for each in when), both])
        return both

    def _keep_within_a_window(self, index: int, lasts: int | None) -> None:
        """An OPTION that happens and has windows starts and ends inside one of them.

        The solver chooses the window. ``lasts`` is None for an OPTION with no limit to how
        long it takes: a window with a latest end cannot hold it.

        A time of a window that moves with the plan counts from the start of another OPTION,
        where that one happens. Where it does not, nobody knows the time: in a world in which
        that turns out well it sets no limit, and in any other the window holds nothing.
        """
        model, option, terms = self.model, self.file.options[index], self.terms[index]
        windows = terms.windows
        if not windows:
            return
        place_of = {each.id: number for number, each in enumerate(self.file.options)}
        inside = [
            model.new_bool_var(f"window {number} of {option.id}") for number in range(len(windows))
        ]
        model.add(sum(inside) == self.used[index])
        for window, chosen in zip(windows, inside, strict=True):
            limits = reference.start_limits(window, lasts)
            if limits is None or (window.moves[2] is not None and lasts is None):
                model.add(chosen == 0)
                continue
            earliest, latest = limits
            if earliest is not None:
                _when(model.add(self.start[index] >= earliest - self.zero), chosen)
            if latest is not None:
                _when(model.add(self.start[index] <= latest - self.zero), chosen)
            # An OPTION whose length the solver chooses is over by the window's latest end.
            length = self.length[index]
            if window.ends_by is not None and terms.stretch is not None:
                over = self.start[index] + length <= window.ends_by - self.zero
                _when(model.add(over), chosen)
            for place, moves in enumerate(window.moves):
                if moves is None:
                    continue
                other = place_of[moves[0]]
                if not terms.loose:
                    model.add_implication(chosen, self.used[other])
                if place == 0:
                    kept = model.add(self.start[index] >= self.start[other] + moves[1])
                elif place == 1 or lasts is None:
                    kept = model.add(self.start[index] <= self.start[other] + moves[1])
                else:
                    # A latest end holds the start that long earlier as the OPTION takes.
                    kept = model.add(self.start[index] + length <= self.start[other] + moves[1])
                _when(kept, chosen, self.used[other])

    def _keep_the_ties(self) -> None:
        """An OPTION whose start is tied to another's starts so long after that one, where both
        happen. Where the other does not happen, nobody knows when it starts: it happens only
        in a world in which such a start is free."""
        model = self.model
        place_of = {option.id: index for index, option in enumerate(self.file.options)}
        for index, terms in enumerate(self.terms):
            if terms.tied is None or not self.usable[index]:
                continue
            other = place_of[terms.tied[0]]
            tie = model.add(self.start[index] == self.start[other] + terms.tied[1])
            _when(tie, self.used[index], self.used[other])
            if not terms.free_start:
                model.add_implication(self.used[index], self.used[other])

    def _keep_within_the_trip(
        self, begins: _Amount, lasts: _Amount | None, happens: cp_model.IntVar
    ) -> None:
        """What happens starts no earlier than the TRIP starts and ends no later than it ends.

        ``lasts`` is None for something with no limit to how long it takes. That is never over
        in time, so it cannot happen where the TRIP has an end.
        """
        model, file = self.model, self.file
        opens, closes = file.trip_opens(), file.trip_closes()
        if self.world.outside:
            # Nothing is within the TRIP: nobody knows when it starts or ends.
            model.add_bool_or([happens.negated()])
            return
        if opens is not None:
            _when(model.add(begins >= opens - self.zero), happens)
        if closes is not None:
            if lasts is None:
                model.add_bool_or([happens.negated()])
            else:
                _when(model.add(begins + lasts <= closes - self.zero), happens)
        self._keep_within_a_moving_trip(begins, lasts, happens)

    def _keep_within_a_moving_trip(
        self, begins: _Amount, lasts: _Amount | None, happens: cp_model.IntVar
    ) -> None:
        """What happens keeps to each time of the TRIP that moves with the plan, where the
        OPTION it counts from happens: it starts no earlier than so long after that OPTION
        starts, or it is over by then. Where that OPTION does not happen, nobody knows the
        time: in a world in which that turns out well it sets no limit, and in any other
        nothing is within the TRIP.
        """
        model, moving = self.model, self.file.trip_moves()
        if not moving:
            return
        place_of = {option.id: index for index, option in enumerate(self.file.options)}
        for said in moving:
            if said.moves is None:
                continue
            other, seconds = place_of[said.moves[0]], said.moves[1]
            used, starts = self.used[other], isinstance(said, TripStart)
            if not self.world.trip_loose[0 if starts else 1]:
                model.add_implication(happens, used)
            if starts:
                _when(model.add(begins >= self.start[other] + seconds), happens, used)
            elif lasts is None:
                model.add_bool_or([happens.negated(), used.negated()])
            else:
                _when(model.add(begins + lasts <= self.start[other] + seconds), happens, used)

    def _routes(self, here: str, there: str, last: bool = False) -> list[reference.Route]:
        """The routes from one PLACE to another worth choosing between, worked out once.

        ``last`` says that the PERSON does nothing after the route. Where no COMPLETE FACT can
        rule a WAY out, only the time and the number of WAYs of a route matter, so the quickest
        of each length is enough.
        """
        if (here, there, last) not in self._worth_trying:
            possible = self.known.between(here, there, last, quickest=not self.facts)
            self._worth_trying[here, there, last] = possible
        return self._worth_trying[here, there, last]

    def any(self) -> _Choice | None:
        """Some choice of PERSONs and orders that works, or None when none does."""
        return self.read(*self.ask())

    def ask(self) -> tuple[cp_model.CpSolver, object]:
        """The solver's answer to the plain question: does anything work?

        In a FILE with a cap, the solver asks it with its linear relaxation and without it in
        turn: see ``_either_way``.
        """
        if self.file.caps or self.file.spending_limited:
            return self._either_way()
        return self._solve(relax=False)

    def _either_way(self) -> tuple[cp_model.CpSolver, object]:
        """The plain question in a FILE with a cap, asked with the solver's linear relaxation
        and without it in turn, until one of them answers.

        Each asks the same question, so the answer is the same whichever gives it. Neither
        is quick on every such model. The relaxation lets the solver see that what is paid
        cannot fit the caps: without it, a question about a model of a few hundred choices
        with two caps took up to a minute, and a hundred thousand conflicts. Yet it can lead
        the search astray. On a FILE from a test drive for three PERSONs with fifty OPTIONs,
        one cap and nearly every FACT taken out, the question took 83 s and 113,664 conflicts
        with the relaxation, and 0.8 s and 2,739 conflicts without it.

        So the solver meets at most ``_FIRST_TRY`` conflicts with the relaxation, then as
        many without it, then four times as many each way, and so on. A question that the
        relaxation answers within the first try is asked as it would be with the relaxation
        alone. Where the solver has a limit of its own, as in a test, it keeps to it.
        """
        limit = _FIRST_TRY
        while True:
            for relax in (True, False):
                solver, status = self._solve(relax=relax, conflicts=limit)
                if status != cp_model.UNKNOWN or solver.num_conflicts < limit:
                    return solver, status
            limit *= 4

    def read(self, solver: cp_model.CpSolver, status: object) -> _Choice | None:
        """The choice in an answer to the plain question, or None where nothing works.

        The answer can be one that the solver gave for another model with the same text.
        """
        if status == cp_model.INFEASIBLE:
            return None
        self.turned_out = frozenset(
            pair for pair, does in self.does.items() if solver.boolean_value(does)
        )
        return self._found(solver, status)

    def _solve_holding(
        self,
        held: Sequence[cp_model.LiteralT],
        relax: bool = True,
        probing: bool = True,
        listed_first: bool = False,
    ) -> tuple[cp_model.CpSolver, object]:
        """The solver's answer for the model as it stands, as ``_solve`` gives it with
        ``relax``, ``probing`` and ``listed_first``, where these choices hold.

        Each choice is held by fixing its value while the question is asked, and then let go.
        The solver is not told them as assumptions: in OR-Tools 9.15, one question with an
        assumption about a model that had no answer ended the whole process with "Infeasible
        solution!", where the same question with the value fixed answered that nothing works.
        """
        domains = self.model.proto.variables  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        fixed: dict[int, int] = {}
        for literal in held:
            index = cast(int, literal.index)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
            number, value = (index, 1) if index >= 0 else (-index - 1, 0)
            if fixed.setdefault(number, value) != value:
                # A choice held both ways: nothing works.
                solver = cp_model.CpSolver()
                return solver, cp_model.INFEASIBLE
        before: dict[int, list[int]] = {
            number: list(domains[number].domain)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            for number in fixed
        }
        for number, value in fixed.items():
            bounds = before[number]
            if not any(
                low <= value <= high for low, high in zip(bounds[::2], bounds[1::2], strict=True)
            ):
                # A choice held at a value that the model rules out: nothing works.
                return cp_model.CpSolver(), cp_model.INFEASIBLE
        try:
            for number, value in fixed.items():
                domain = domains[number].domain  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
                domain.clear()  # pyright: ignore[reportUnknownMemberType]
                domain.extend([value, value])  # pyright: ignore[reportUnknownMemberType]
            return self._solve(relax=relax, probing=probing, listed_first=listed_first)
        finally:
            for number, domain in before.items():
                domains[number].domain.clear()  # pyright: ignore[reportUnknownMemberType]
                domains[number].domain.extend(domain)  # pyright: ignore[reportUnknownMemberType]

    def _solve(
        self,
        relax: bool = True,
        cuts: bool = True,
        probing: bool = True,
        least: bool = False,
        listed_first: bool = False,
        conflicts: int | None = None,
    ) -> tuple[cp_model.CpSolver, object]:
        """The solver's answer for the model as it stands. ``cuts``, ``probing`` and
        ``listed_first`` are as ``_solver`` has them. ``least`` sets the solver up as for a
        question with something to make least, which a question with an objective always is.
        With ``conflicts``, the solver stops after it has met that many, unless it has a lower
        limit of its own, and then it answers that it does not know."""
        least = least or self.model.has_objective()
        solver = _solver(relax, least=least, cuts=cuts, probing=probing, listed_first=listed_first)
        if conflicts is not None and conflicts < solver.parameters.max_number_of_conflicts:
            solver.parameters.max_number_of_conflicts = conflicts
        status = solver.solve(self.model)
        if status == cp_model.MODEL_INVALID:
            why = self.model.validate()
            if not why.startswith(_TOO_MANY_VALUES):
                raise AssertionError(f"the solver refused the model: {why}")
            raise DoesNotFit("the numbers of this TRIP's model are too large to add up")
        return solver, status

    def _found(self, solver: cp_model.CpSolver, status: object) -> _Choice:
        """The choice of PERSONs and orders in the answer the solver gave.

        The likes and dislikes of WANTs about the whole ITINERARY that it keeps go into
        ``kept``, and what it spends in the scope of each WANT to spend less into ``spent``.
        """
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise AssertionError("the solver stopped early")
        self.kept = frozenset(pair for pair, yes in self.keep.items() if solver.boolean_value(yes))
        self.spent = tuple(
            None
            if solver.boolean_value(unknown)
            else reference.besides(int(solver.value(amount)), bookings)
            for (amount, unknown), bookings in zip(self.spends, self.unstated, strict=True)
        )
        self.started = next(
            (starts for starts, chosen in self.starting if solver.boolean_value(chosen)), ()
        )
        self.unknown_starts = any(solver.boolean_value(each) for each in self.unsettled)
        self.plan = next(
            (plan for plan, chosen in self.planned if solver.boolean_value(chosen)), None
        )
        self.unknown_lengths = self.unmeasured is not None and solver.boolean_value(self.unmeasured)
        if not self.started:
            self.started = tuple(
                (self.file.options[index].id, moment)
                for index, moment, at in self.named
                if solver.boolean_value(at)
            )
        count = len(self.file.options)
        orders: list[tuple[int, ...]] = []
        by: _By = {}
        falls: _Falls = {}

        def takes(number: int, position: int, routes: _Taken) -> None:
            """Note the route this PERSON takes after an OPTION, and when its WAYs start."""
            for chosen, route in routes:
                if solver.boolean_value(chosen):
                    by[number, position] = route
                    for place in range(len(route)):
                        moment = self.moments.get((chosen.index, route, place))
                        if moment is not None:
                            falls[number, position, place] = solver.value(moment) + self.zero

        for number, follows in enumerate(self.follows):
            order: list[int] = []
            here = count
            while True:
                ahead = [
                    index
                    for index in range(count)
                    if (here, index) in follows and solver.boolean_value(follows[here, index])
                ]
                if not ahead:
                    break
                takes(number, len(order) - 1, self.routes[number].get((here, ahead[0]), []))
                order.append(ahead[0])
                here = ahead[0]
            # The route after the last OPTION.
            takes(number, len(order) - 1, self.routes[number].get((here, count), []))
            orders.append(tuple(order))
        attended = {index for order in orders for index in order}
        empty = frozenset(
            index
            for index in range(count)
            if index not in attended and solver.boolean_value(self.used[index])
        )

        def comes(index: int) -> tuple[int, int]:
            return (solver.value(self.start[index]), solver.value(self.turn[index]))

        in_order = tuple(sorted(attended | empty, key=comes))
        return self._who(orders), tuple(orders), by, falls, in_order, empty

    def first_in_file_order(self) -> _Choice | None:
        """The choice of PERSONs and orders that "Which ITINERARY is shown" puts first."""
        model, file = self.model, self.file
        count = len(file.options)
        fewest = self._least(self._counted(), plain_first=True)
        if fewest is None:
            return None
        self.fewest = fewest
        model.add(self._counted() == fewest)
        # An OPTION that somebody has to take part in happens: that is not left to choose.
        happens = {index for theirs in self.have_to.values() for index in theirs}
        open_to_choice = [index for index in range(count) if index not in happens]
        settled = self._settle([self.used[index] for index in open_to_choice], plain_first=True)
        chosen = happens | {
            index for index, yes in zip(open_to_choice, settled, strict=True) if yes
        }

        # Each PERSON in turn: the OPTION listed first that can come next, or nothing more.
        orders: list[tuple[int, ...]] = []
        for number in range(len(file.persons)):
            only = self._only_order(number)
            if only is not None:
                orders.append(only)
                continue
            orders.append(self._first_order(number))
        attended = {index for order in orders for index in order}
        return self._who(orders), tuple(orders), None, None, None, frozenset(chosen - attended)

    def _first_order(self, number: int) -> tuple[int, ...]:
        """The OPTIONs this PERSON does, in order, as "Which ITINERARY is shown" puts them:
        at each step the OPTION listed first that can come next, or nothing more, which comes
        before any OPTION. The order is fixed in the model.

        The answer before gives an order. The solver is asked once whether some order comes
        before it: one that goes the same way for some steps and then takes an earlier OPTION
        or stops. Where none does, that order is the first. Otherwise the answer is such an
        order, and the question is asked again of it. Most often the answer before has the
        first order already. On a test drive draft that shows a plan for each of 324 sets of
        FACTs, the orders took 22 s this way, and 56 s with a question for each step.
        """
        model = self.model
        follows = self.follows[number]
        ends = len(self.file.options)

        def stop_at(here: int) -> cp_model.IntVar:
            return self.nothing[number] if here == ends else follows[here, ends]

        while True:
            answered = self.answered
            if answered is None:
                raise AssertionError("an order was asked for with no answer before it")
            order: list[int] = []
            here = ends
            while not answered.boolean_value(stop_at(here)):
                found = next(
                    (
                        after
                        for (before, after), arc in follows.items()
                        if before == here and after != ends and answered.boolean_value(arc)
                    ),
                    None,
                )
                if found is None:
                    raise AssertionError("a path the solver accepted has no next OPTION")
                order.append(found)
                here = found
            if not self._comes_before(number, order):
                here = ends
                for after in order:
                    model.add(follows[here, after] == 1)
                    here = after
                model.add(stop_at(here) == 1)
                return tuple(order)

    def _comes_before(self, number: int, order: Sequence[int]) -> bool:
        """Whether this PERSON can do OPTIONs in an order that comes before this one: a plain
        question. An order comes before another where it goes the same way for some steps and
        then takes an OPTION listed earlier, or stops. Where it can, that answer is the next
        guess."""
        model = self.model
        follows = self.follows[number]
        ends = len(self.file.options)
        earlier: list[cp_model.IntVar] = []
        so_far: cp_model.IntVar | None = None  # the order goes this way up to here
        here = ends
        for step, after in enumerate(order):
            stop = self.nothing[number] if here == ends else follows[here, ends]
            sooner = [
                arc
                for (before, other), arc in follows.items()
                if before == here and other != ends and other < after and other not in order[:step]
            ]
            turns = model.new_bool_var(f"{number} turns off before step {step}")
            _when(model.add_bool_or([stop, *sooner]), turns)
            if so_far is not None:
                model.add_implication(turns, so_far)
            earlier.append(turns)
            goes = model.new_bool_var(f"{number} goes the same way to step {step}")
            model.add_implication(goes, follows[here, after])
            if so_far is not None:
                model.add_implication(goes, so_far)
            so_far, here = goes, after
        if not earlier:
            return False
        asked = model.add(sum(earlier) >= 1)
        solver, status = self._solve(least=True)
        domain = asked.proto.linear.domain  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        domain.clear()  # pyright: ignore[reportUnknownMemberType]
        domain.extend([cp_model.INT_MIN, cp_model.INT_MAX])  # pyright: ignore[reportUnknownMemberType]
        if status == cp_model.INFEASIBLE:
            return False
        answer = solver.response_proto.solution  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        self.guess, self.answered = list(cast(Iterable[int], answer)), solver
        return True

    def best(
        self,
        amount: cp_model.LinearExprT,
        floor: int | None = None,
        probing: bool = True,
        fewest: bool = False,
    ) -> tuple[_Choice, int] | None:
        """A choice that makes this amount least, with the amount, or None where none works.

        Where the amount can be no less than ``floor``, a choice where it is just that much
        is asked for first, as a plain question with that as one more condition. Such a
        choice makes it least, and the solver finds one faster than it finds a least value.
        On a fortnight's trip, a plan that no rival beats took a second to find this way and
        up to nine seconds as a least value. Only where there is no such choice is the least
        asked for. ``probing`` is as ``_solver`` has it.

        Where a plan of the model can set a start that is not known yet, as
        ``_Ranking._set_starts`` says, or is of a choice whose plans count how long an OPTION
        takes and are not known yet, as ``_Ranking._set_lengths`` says, the choices without
        either are asked about first. Then the model is asked only for a choice with one that
        makes the amount less than that. Such a choice is learned and refused, so of choices
        that make the amount as little, one that is known comes first: on a Japan drive with
        a WANT for sleep each night, a dozen choices that each made it as little were learned
        one after another, a few seconds each, before a known one came.

        Of the choices whose plans are not known yet that make it as little, the one in which
        PERSONs take part in the fewest OPTIONs is asked for: a choice with one more OPTION
        that adds nothing holds something needless, and is set aside once it is learned.
        With ``fewest``, where the choice found is known, the same is asked of the known
        choices.
        """
        found = self._known_first(amount, floor, probing)
        if found is None or not (self.unknown_lengths or (fewest and not self.unknown_starts)):
            return found
        unknown: list[cp_model.IntVar] = []
        if not self.unknown_lengths:
            unknown = [*self.unsettled, *([] if self.unmeasured is None else [self.unmeasured])]
        there = self.model.new_bool_var("as little as found")
        _when(self.model.add(amount == found[1]), there)
        self.model.minimize(sum(each for row in self.takes for each in row))
        held = [there, *(each.negated() for each in unknown)]
        solver, status = self._solve_holding(held, probing=probing)
        self.model.clear_objective()
        return self._found(solver, status), found[1]

    def _known_first(
        self, amount: cp_model.LinearExprT, floor: int | None, probing: bool
    ) -> tuple[_Choice, int] | None:
        """A choice that makes this amount least, as ``best`` asks for it, of the choices whose
        starts and plans are known first."""
        unknown = [*self.unsettled, *([] if self.unmeasured is None else [self.unmeasured])]
        if not unknown:
            return self._best(amount, floor, probing, [])
        known = self._best(amount, floor, probing, [each.negated() for each in unknown])
        if known is None:
            return self._best(amount, floor, probing, [])
        if floor is not None and known[1] == floor:
            return known
        less = self.model.new_bool_var("less than with known starts and lengths")
        _when(self.model.add(amount <= known[1] - 1), less)
        found_known = (self.kept, self.spent, self.started, self.plan)
        found = self._best(amount, floor, probing, [less])
        if found is not None:
            return found
        self.kept, self.spent, self.started, self.plan = found_known
        self.unknown_starts = self.unknown_lengths = False
        return known

    def _best(
        self,
        amount: cp_model.LinearExprT,
        floor: int | None,
        probing: bool,
        assumed: Sequence[cp_model.LiteralT],
    ) -> tuple[_Choice, int] | None:
        """A choice that makes this amount least, as ``best`` asks for it, where these
        choices of the model hold."""
        if floor is not None:
            there = self.model.new_bool_var("at the floor")
            _when(self.model.add(amount == floor), there)
            solver, status = self._solve_holding([*assumed, there], probing=probing)
            if status != cp_model.INFEASIBLE:
                return self._found(solver, status), floor
        self.model.minimize(amount)
        solver, status = self._solve_holding(assumed, probing=probing)
        self.model.clear_objective()
        if status == cp_model.INFEASIBLE:
            return None
        if status != cp_model.OPTIMAL:
            raise AssertionError(f"the solver stopped early: {solver.status_name(status)}")
        return self._found(solver, status), int(solver.value(amount))

    def with_one_of(self, pairs: Sequence[tuple[int, int]]) -> _Choice | None:
        """A choice with at least one of these PERSONs in their OPTION, or None where no
        choice has one. Each pair is a PERSON and an OPTION, by position in the FILE.

        The solver decides first whether each PERSON is in their OPTION, in this order, and
        tries yes first. So the choice it finds has many of them, though not always the most.
        The question is otherwise plain, with the lighter first pass of ``_solver``. The full
        pass settles many of these choices before the search, so the order says less: on a
        fortnight's trip, weighing three OPTIONs took 156 questions and 95 s that way, and 38
        questions and 2 s with the lighter pass.
        """
        model = self.model
        taking = [self.takes[number][index] for number, index in pairs]
        some = model.new_bool_var("at least one of them takes part")
        _when(model.add(sum(taking) >= 1), some)
        model.add_decision_strategy(taking, cp_model.CHOOSE_FIRST, cp_model.SELECT_MAX_VALUE)
        solver, status = self._solve_holding(
            [some], relax=bool(self.file.caps), probing=False, listed_first=True
        )
        model.proto.search_strategy.clear()  # pyright: ignore[reportUnknownMemberType]
        if status == cp_model.INFEASIBLE:
            return None
        return self._found(solver, status)

    def first_in_plan_order(self) -> _Choice | None:
        """A choice whose plan "plan order" puts first, or None where the model has no answer.

        What is spent in the scope of each WANT to spend less is made least first, in turn,
        an amount before what nobody knows. Then each WANT that counts and names no counts
        counts as many as it can where it prefers more, and as few where it prefers fewer, in
        turn, as ``count_as_preferred`` fixes it. Then each preference about the time of day
        that names no times comes by what it prefers, in turn, as ``tie_starts`` says. Then
        each PERSON who likes a WANT to be together is apart from the PERSONs it names as few
        times as can be, in turn, as ``optimizer.tie_together`` counts them. Then
        PERSONs take part fewer times first, then fewer OPTIONs have somebody in them, then the
        OPTIONs listed first in the FILE, and then, going through those OPTIONs in the FILE's
        order, the PERSONs listed first in it. Each is made least in turn, and fixed. That
        fixes who takes part in which OPTION. Then each like and dislike of a WANT about the
        whole ITINERARY is kept where it can be, in the order of ``keeping``, and then each
        start that the plan sets is as early as it can be, in turn. The orders and WAYs of the
        choice are any that the model allows.

        Some of these values are found with no question to the solver, where the answer before
        already gives the least that the value can be. Each OPTION holds every PERSON at most,
        so the OPTIONs with somebody in them are at least the times PERSONs take part divided
        by the number of PERSONs. And of the groups of PERSONs that can be in an OPTION, the
        first PERSON who can take part, alone, comes first: each group before it holds a
        PERSON who cannot. On the slowest ranking of a test drive, a trip for one PERSON, 57
        of the 78 questions of plan order were not asked, and the call took 39 s instead of
        50 s.
        """
        model, file = self.model, self.file
        if not self.spend_least() or not self.count_as_preferred():
            return None
        for kind, value in self.tie_starts:
            for amount in (kind, value):
                least = self._least(amount)
                if least is None:
                    return None
                model.add(amount == least)
        for apart in self._apart():
            least = self._least(apart)
            if least is None:
                return None
            model.add(apart == least)
        columns = [[row[index] for row in self.takes] for index in range(len(file.options))]
        someone: list[cp_model.IntVar] = []
        for option, column in zip(file.options, columns, strict=True):
            somebody = model.new_bool_var(f"somebody in {option.id}")
            model.add_max_equality(somebody, [0, *column])
            someone.append(somebody)
        taking_part = sum(each for row in self.takes for each in row)
        least = self._least(taking_part)
        if least is None:
            return None
        model.add(taking_part == least)
        # Each OPTION holds every PERSON at most, so at least this many have somebody in them.
        least = self._least(sum(someone), floor=-(-least // max(len(file.persons), 1)))
        if least is None:
            raise AssertionError("a model that had an answer has none now")
        model.add(sum(someone) == least)
        for index, (column, yes) in enumerate(zip(columns, self._settle(someone), strict=True)):
            if yes:
                # Each group of PERSONs that comes before the first PERSON who can take part,
                # alone, holds a PERSON who cannot.
                first = next(n for n in range(len(column)) if (n, index) not in self.left_out)
                if self._alone_before(column, first):
                    for number, each in enumerate(column):
                        model.add(each == int(number == first))
                    continue
                place = self._place_of(column)
                least = self._least(place)
                if least is None:
                    raise AssertionError("a model that had an answer has none now")
                model.add(place == least)
        self._settle(list(self.keep.values()))
        self._start_early()
        if self.planned:
            # Last, the plan whose lengths are known that takes shorter lengths.
            least = self._least(self.length_order)
            if least is None:
                raise AssertionError("a model that had an answer has none now")
            model.add(self.length_order == least)
        return self.any()

    def _apart(self) -> list[cp_model.LinearExprT]:
        """For each WANT to be together that somebody likes, in the FILE's order, and each
        PERSON who likes it, in the FILE's order of PERSONs: how many times a plan of the model
        has them apart from one of the PERSONs it names, as ``apart_of`` gives it."""
        return [
            apart
            for want in self.file.wants
            if want.together is not None
            for number, person in enumerate(self.file.persons)
            if person.id in want.likes
            for apart in (self.apart_of(want, number),)
            if not isinstance(apart, int)  # it counts no OPTION
        ]

    def apart_of(self, want: Want, number: int) -> cp_model.LinearExprT:
        """How many times a plan of the model has the PERSON at this position, who likes this
        WANT to be together, apart from one of the PERSONs it names, as
        ``optimizer.apart_in`` counts them. Each OPTION that it counts counts once for each
        of them where the model says so, and at least where one of the two takes part and the
        other does not: made least, or bounded from above, it is just that."""
        if (want.id, number) in self.split:
            return self.split[want.id, number]
        model, file, takes = self.model, self.file, self.takes
        together = want.together
        if together is None:
            raise AssertionError("a WANT to be together without what it asks")
        positions = {person.id: number for number, person in enumerate(file.persons)}
        others = [positions[other] for other in together.others(file.persons[number].id)]
        split: list[cp_model.IntVar] = []
        for index, option in enumerate(file.options):
            if not optimizer.together_counts(file, together, option.id):
                continue
            mine = takes[number][index]
            for other in others:
                apart = model.new_bool_var(f"{number} apart from {other} in {index}")
                theirs = takes[other][index]
                model.add(apart >= mine - theirs)
                model.add(apart >= theirs - mine)
                split.append(apart)
        found: cp_model.LinearExprT = sum(split)
        self.split[want.id, number] = found
        return found

    def least_apart(self, want: Want, number: int) -> _Choice | None:
        """A choice of the model that has the PERSON at this position, who likes this WANT to
        be together, apart from the PERSONs it names as few times as can be, as ``apart_of``
        counts them, or None where the model has no answer."""
        if self._least(self.apart_of(want, number)) is None:
            return None
        if self.answered is None:
            raise AssertionError("a question with an answer left none")
        return self.read(self.answered, cp_model.OPTIMAL)

    def _start_early(self) -> None:
        """Fix when each OPTION whose start the plan sets starts, in the FILE's order: as
        early as it can be. A plan sets the start of an OPTION in which a PERSON who likes a
        preference about the time of day that counts it takes part. Who takes part is fixed
        by now, so the answer before says which OPTIONs those are."""
        model = self.model
        for index, likers in self.settable:
            if self.answered is None or not any(
                self.answered.boolean_value(each) for each in likers
            ):
                continue
            least = self._least(self.start[index])
            if least is None:
                raise AssertionError("a model that had an answer has none now")
            model.add(self.start[index] == least)

    def spend_least(self) -> bool:
        """Fix what is spent in the scope of each WANT to spend less, least in turn: an
        amount where it can be, and then the least amount. False where the model has no
        answer."""
        for amount, unknown in self.spends:
            unknown_least = self._least(unknown)
            if unknown_least is None:
                return False
            self.model.add(unknown == unknown_least)
            if unknown_least:
                continue
            least = self._least(amount)
            if least is None:
                return False
            self.model.add(amount == least)
        return True

    def count_as_preferred(self) -> bool:
        """Fix how many OPTIONs each WANT that counts and names no counts counts for each
        PERSON who likes it, in the order of ``optimizer.tie_counts``: the most where it
        prefers more, the fewest where it prefers fewer, and the nearest to the best count,
        on its further side, where it names one. False where the model has no answer."""
        file = self.file
        for want in file.wants:
            counts = want.counts
            if counts is None or counts.named:
                continue
            if counts.more is None:
                if not self._count_near(want, counts):
                    return False
                continue
            for number, person in enumerate(file.persons):
                if person.id not in want.likes:
                    continue
                tie = self.count_ties.get((want.id, number)) or self.count_tie(counts, number)
                if tie is None:
                    continue
                nobody_knows, preferred = tie
                # A time that nobody knows comes after every time, as in plan order.
                if nobody_knows is not None:
                    least = self._least(nobody_knows)
                    if least is None:
                        return False
                    self.model.add(nobody_knows == least)
                    if least:
                        continue
                least = self._least(preferred)
                if least is None:
                    return False
                self.model.add(preferred == least)
        return True

    def count_tie(
        self, counts: Counts, number: int
    ) -> tuple[cp_model.IntVar | None, cp_model.LinearExprT] | None:
        """How a plan of the model comes by a WANT that counts in one direction and names no
        counts, for the PERSON at ``number``, lower first, as ``optimizer.tie_counts`` orders
        it: whether it counts an OPTION that nobody knows the length of, where it can, and
        how many OPTIONs it counts, or how long they take, the fewer the lower where it
        prefers fewer, and the more where it prefers more. None where it counts no OPTION."""
        counted = _counted_options(self.file, counts)
        if not counted:
            return None
        weights = {index: _weight(self.file, counts, index) for index in counted}
        unknown = [self.takes[number][index] for index in counted if weights[index] is None]
        nobody_knows = None
        if unknown:
            nobody_knows = self.model.new_bool_var(f"{number} has a time nobody knows")
            self.model.add_max_equality(nobody_knows, unknown)
        count = sum(
            weight * self.takes[number][index]
            for index, weight in weights.items()
            if weight is not None
        )
        return nobody_knows, -count if counts.more else count

    def _count_near(self, want: Want, counts: Counts) -> bool:
        """Fix, for each PERSON who likes a WANT that counts near a count and names only the
        best count, how far from it the count of each of its sides lies, the further, at the
        least. False where the model has no answer."""
        file, best = self.file, counts.fine
        if best is None:
            raise AssertionError("a WANT that counts near a count names its best count")
        sides = [_counted_options(file, side) for side in counts.sides]
        most = max(best, len(file.options))
        for number, person in enumerate(file.persons):
            if person.id not in want.likes:
                continue
            off = self.model.new_int_var(0, most, f"{number} is off the best count of {want.id}")
            for counted in sides:
                count = sum(self.takes[number][index] for index in counted)
                self.model.add(off >= count - best)
                self.model.add(off >= best - count)
            least = self._least(off)
            if least is None:
                return False
            self.model.add(off == least)
        return True

    def _place_of(self, column: Sequence[cp_model.IntVar]) -> cp_model.LinearExprT:
        """Where the PERSONs in one OPTION come among all the groups of PERSONs that can be.

        The groups come in the order of their lists of PERSONs, each in the FILE's order: a
        list that starts another comes before it, so (Alex) comes before (Alex, Sam), which
        comes before (Sam). With PERSONs 0, 1 and 2 the order is {0}, {0, 1}, {0, 1, 2},
        {0, 2}, {1}, {1, 2}, {2}. A group's place is the number of groups before it: one for
        each PERSON in it after the first, and as many as there are lists that start with a
        PERSON it skips, before its last PERSON. With n PERSONs, 2 to the power n - 1 - k
        lists start with PERSON k after the PERSONs before k are settled.

        Where nobody is in the OPTION, the place is -1: the model asks about OPTIONs with
        somebody in them.
        """
        model, count = self.model, len(column)
        parts: list[cp_model.LinearExpr] = list(column)
        for number in range(count - 1):
            skips = model.new_bool_var(f"skips {number}")
            for later in column[number + 1 :]:
                model.add(skips >= later - column[number])
            parts.append(skips * 2 ** (count - 1 - number))
        return sum(parts) - 1

    def _only_order(self, number: int) -> tuple[int, ...] | None:
        """The OPTIONs this PERSON does, where they have nothing to choose, or None.

        A PERSON can take part in one OPTION at most, and has to take part in it:
        ``_have_to_take`` says so. Or they can take part in none. Something works in this
        model, so they do just that, and no question about their order is put to the solver.
        """
        can = [
            index for index in range(len(self.file.options)) if (number, index) not in self.left_out
        ]
        theirs = self.have_to.get(self.file.persons[number].id, set())
        return tuple(can) if len(can) < 2 and theirs.issuperset(can) else None

    def _who(self, orders: Sequence[tuple[int, ...]]) -> tuple[tuple[str, ...], ...]:
        """The PERSONs in each OPTION, given the OPTIONs each PERSON does."""
        return tuple(
            tuple(
                person.id
                for number, person in enumerate(self.file.persons)
                if index in orders[number]
            )
            for index in range(len(self.file.options))
        )

    def _outside_every_span(
        self, moment: cp_model.IntVar, origin: str, destination: str, when: cp_model.IntVar
    ) -> None:
        """An unlisted WAY taken under ``when`` starts outside the span of each COMPLETE FACT.

        Only the FACTs about travel straight between these two PLACEs count. An end of a span
        that moves with the plan is so long after the start of an OPTION, and the span rules
        the WAY out only where that OPTION happens.
        """
        model = self.model
        place_of = {option.id: index for index, option in enumerate(self.file.options)}
        for fact in self.facts:
            if not fact.covers(origin, destination):
                continue
            ends: list[_Amount] = []
            held = [when]
            for at, moves in zip((fact.earliest, fact.latest), fact.moves, strict=True):
                if at is not None:
                    ends.append(at - self.zero)
                elif moves is not None:
                    index = place_of[moves[0]]
                    ends.append(self.start[index] + moves[1])
                    held.append(self.used[index])
            sooner = model.new_bool_var(f"{moment.name} starts before the span of {fact.id}")
            _when(model.add(moment <= ends[0] - 1), *held, sooner)
            _when(model.add(moment >= ends[1] + 1), *held, sooner.negated())

    def _settle(self, choices: Sequence[cp_model.IntVar], plain_first: bool = False) -> list[bool]:
        """Fix these yes-or-no choices: "yes" wherever it can be, the earlier choices first.

        The result says how each was fixed, in the order given. ``plain_first`` is as
        ``_least`` has it.
        """
        fixed: list[bool] = []
        for begin in range(0, len(choices), _MOST_AT_ONCE):
            some = choices[begin : begin + _MOST_AT_ONCE]
            weighed = sum(each * 2 ** (len(some) - 1 - place) for place, each in enumerate(some))
            most = self._least(-weighed, cuts=False, plain_first=plain_first)
            if most is None:
                raise AssertionError("a model that had an answer has none now")
            for place, each in enumerate(some):
                yes = (-most >> (len(some) - 1 - place)) & 1
                self.model.add(each == yes)
                fixed.append(bool(yes))
        return fixed

    def _least(
        self,
        amount: cp_model.LinearExprT,
        cuts: bool = True,
        plain_first: bool = False,
        floor: int | None = None,
    ) -> int | None:
        """The least value this amount can take, or None when the model has no answer.

        Such questions come one after another about one model, and each fixes what the one
        before it found. So the answer to the one before still works. Where no choice has been
        added to the model since, that answer gives the amount a value, and that is most often
        the least. With ``plain_first``, the solver is first asked the plain question whether
        the amount can be less. Where it cannot, that value is the least, with no search for a
        least value. ``first_in_file_order`` asks so: on a test drive draft that shows a plan
        for each of 324 sets of FACTs, each of the 324 questions that had an answer before had
        its least value there, and its questions took 10.2 s where proving the least values
        took 11.9 s. ``first_in_plan_order`` does not: its model holds a least total,
        and there the plain questions took longer. On one call of a test drive they took
        36 s, and proving the least values 13 s.

        Otherwise the solver is given that answer as its first guess, which is near the least
        value. It still proves the least value, which is the same with or without a guess. On
        a test drive draft that lists 1,056 sets of FACTs, each with the plan that would be
        shown, the guess took those plans from 341 s to 249 s. The first question has no
        answer before it, and it is given no guess at all: with an empty one, the solver took
        three times as long on it. ``cuts`` is as ``_solver`` has it.

        ``floor`` is a value that the amount cannot go below. Where the answer before gives
        the amount just that value, it is the least, and nothing is asked.
        """
        made = len(self.model.proto.variables)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        if self.answered is not None and len(self.guess) == made:
            before = self.answered.value(amount)
            if before == floor:
                return before
            if plain_first and not self._can_be_less(amount, before, cuts):
                return before
        self.model.minimize(amount)
        if self.guess:
            hint = self.model.proto.solution_hint
            hint.vars.extend(range(len(self.guess)))
            hint.values.extend(self.guess)
        solver, status = self._solve(cuts=cuts)
        self.model.clear_objective()
        self.model.clear_hints()
        if status == cp_model.INFEASIBLE:
            return None
        if status != cp_model.OPTIMAL:
            raise AssertionError(f"the solver stopped early: {solver.status_name(status)}")
        answer = solver.response_proto.solution  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        self.guess, self.answered = list(cast(Iterable[int], answer)), solver
        return solver.value(amount)

    def _alone_before(self, column: Sequence[cp_model.IntVar], number: int) -> bool:
        """Whether the answer before has just this PERSON in the OPTION of this column, and
        still holds."""
        made = len(self.model.proto.variables)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        if self.answered is None or len(self.guess) != made:
            return False
        answered = self.answered
        return all(answered.value(each) == int(n == number) for n, each in enumerate(column))

    def _can_be_less(self, amount: cp_model.LinearExprT, value: int, cuts: bool) -> bool:
        """Whether the amount can be less than this value: a plain question.

        The solver is set up as for a question with something to make least, with ``cuts`` as
        ``_solver`` has it: it reasons as fully about the sums of the model as such a question
        does.

        The model holds the question as one more condition while it is asked, and once it is
        answered, that condition asks nothing. The solver is not told it as an assumption:
        where the answer is no, it then works out which assumptions it rules out. Nor is it
        made to hold under a choice of the model's own: the solver then leaves it out of the
        sums it reasons with. On a test drive draft, the questions took 9.4 s as they are
        asked here, 14.0 s under a choice, and 24.2 s as an assumption. Where the amount can
        be less, that answer is the next guess.
        """
        asked = self.model.add(amount <= value - 1)
        solver, status = self._solve(cuts=cuts, least=True)
        domain = asked.proto.linear.domain  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        domain.clear()  # pyright: ignore[reportUnknownMemberType]
        domain.extend([cp_model.INT_MIN, cp_model.INT_MAX])  # pyright: ignore[reportUnknownMemberType]
        if status == cp_model.INFEASIBLE:
            return False
        answer = solver.response_proto.solution  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        self.guess, self.answered = list(cast(Iterable[int], answer)), solver
        return True
