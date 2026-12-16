"""Measures that an agent can plan by, worked out from the FILE alone.

A measure is an inference from what the FILE states. It judges nothing: a method of planning,
which lives outside Agloe, decides what to settle next from the measures it cares about. These
are the cheap ones, which every report gives: the ways left to deliver each WANT, to travel
straight from one PLACE to another, and to get a right to an OPTION, and whether the FILE says
that those are all, as "Ways left" in spec/rules.md says.

Two more take a search for each thing that they weigh, so an agent asks for them: what a PIN
rules out, and what hangs on the ways, as "What a PIN rules out, and what hangs on the ways"
says. ``weigh`` works them out from two searches that it is given: the OPTIMIZER's, which
tries every plan, or the solver's.
"""

from collections.abc import Callable, Sequence, Set
from dataclasses import dataclass
from fractions import Fraction

from agloe.file import Complete, File, FirstOf, Lock, Variant


@dataclass(frozen=True)
class WaysToWant:
    """The OPTIONs that could still deliver a WANT, in the FILE's order.

    ``stated`` are those that a FACT says SATISFY it above 0, and ``might`` those that no FACT
    says anything of, where the FILE does not state every OPTION that SATISFIES it.
    ``complete`` is the FACT that says the FILE states every such OPTION, or None.
    """

    want: str
    stated: tuple[str, ...]
    might: tuple[str, ...]
    complete: str | None


@dataclass(frozen=True)
class WaysToTravel:
    """What the FILE lists that goes straight from ``origin`` to ``destination``: the OPTIONs
    that are not out of reach and the WAYs, each in the FILE's order. ``complete`` holds the
    FACTs that say the FILE lists everything that does, for the spans of starting times they
    cover, in the FILE's order."""

    origin: str
    destination: str
    options: tuple[str, ...]
    ways: tuple[str, ...]
    complete: tuple[str, ...]


@dataclass(frozen=True)
class RightsLeft:
    """For an OPTION that needs a right: how many places the OFFERs for it that have not
    expired have, the PERSONs whom a BOOKING covers for it, and the FACT that says the FILE
    states every right to it, or None."""

    option: str
    places: int
    booked: tuple[str, ...]
    complete: str | None


@dataclass(frozen=True)
class WaysLeft:
    """The ways left, as ``ways_left`` finds them."""

    wants: tuple[WaysToWant, ...]
    travel: tuple[WaysToTravel, ...]
    rights: tuple[RightsLeft, ...]


def out_of_reach(file: File, option: str) -> bool:
    """Whether the FILE leaves nobody a way to take part in this OPTION.

    The OPTION is UNAVAILABLE, or it needs a right, the FILE lists all of them, no BOOKING covers
    anybody for it, and no OFFER for it that has not expired has a place.
    """
    return option in file.unavailable or (
        file.needs_right(option) is True
        and file.rights_complete(option) is not None
        and all(file.booking(option, person.id) is None for person in file.persons)
        and file.places_on_offer(option) == 0
    )


def ways_left(file: File) -> WaysLeft:
    """The ways left that the FILE states, as "Ways left" says."""
    return WaysLeft(_wants(file), _travel(file), _rights(file))


def _wants(file: File) -> tuple[WaysToWant, ...]:
    """For each WANT that OPTIONs deliver and that some PERSON holds as a must or a like, or
    that a limit from below which is a must for somebody names."""
    found: list[WaysToWant] = []
    for want in file.wants:
        if not want.delivered or not (file.needed_by(want.id) or want.likes):
            continue
        closed = file.complete_for(want.id)
        on = file.days(want.id).on if want.each_day is not None else None
        stated: list[str] = []
        might: list[str] = []
        for option in file.options:
            if on is not None and option.id not in on:
                continue
            if out_of_reach(file, option.id):
                continue
            fact = file.satisfies(option.id, want.id)
            if fact is not None:
                if fact.degree > 0:
                    stated.append(option.id)
            elif closed is None:
                might.append(option.id)
        found.append(
            WaysToWant(want.id, tuple(stated), tuple(might), None if closed is None else closed.id)
        )
    return tuple(found)


def _travel(file: File) -> tuple[WaysToTravel, ...]:
    """For each two PLACEs that an OPTION or a WAY of the FILE goes straight between, from the
    one to the other, in the FILE's order of PLACEs."""
    pairs: set[tuple[str, str]] = set()
    for option in file.options:
        if option.origin != option.destination:
            pairs.add((option.origin, option.destination))
    for way in file.ways:
        pairs.add((way.origin, way.destination))
        if way.both_ways:
            pairs.add((way.destination, way.origin))
    places = {place.id: number for number, place in enumerate(file.places)}
    found: list[WaysToTravel] = []
    for origin, destination in sorted(pairs, key=lambda pair: (places[pair[0]], places[pair[1]])):
        options = tuple(
            option.id
            for option in file.options
            if (option.origin, option.destination) == (origin, destination)
            and not out_of_reach(file, option.id)
        )
        ways = tuple(
            way.id
            for way in file.ways
            if (way.origin, way.destination) == (origin, destination)
            or (way.both_ways and (way.destination, way.origin) == (origin, destination))
        )
        complete = tuple(
            fact.id
            for fact in file.facts
            if isinstance(fact, Complete) and fact.covers(origin, destination)
        )
        found.append(WaysToTravel(origin, destination, options, ways, complete))
    return tuple(found)


def _rights(file: File) -> tuple[RightsLeft, ...]:
    """For each OPTION that a FACT says needs a right, in the FILE's order."""
    found: list[RightsLeft] = []
    for option in file.options:
        if file.needs_right(option.id) is not True:
            continue
        booked = tuple(
            person.id for person in file.persons if file.booking(option.id, person.id) is not None
        )
        closed = file.rights_complete(option.id)
        found.append(
            RightsLeft(
                option.id,
                0 if option.id in file.unavailable else file.places_on_offer(option.id),
                booked,
                None if closed is None else closed.id,
            )
        )
    return tuple(found)


# Each OPTION and PERSON where some plan that works in the worst case has the PERSON in the
# OPTION: by the ids of both.
type TakingPart = Set[tuple[str, str]]


@dataclass(frozen=True)
class Pinned:
    """What a VARIANT rules out, with its best SCORE.

    ``variant`` is the VARIANT. ``asked`` says that it was asked about; otherwise ``weigh``
    supposed it, with one PIN: one PERSON in one OPTION. ``rules_out`` holds each OPTION, in the
    FILE's order, with the PERSONs, in the FILE's order, who can take part in it in the TRIP
    and cannot in the VARIANT. ``best`` is the best SCORE of the VARIANT, or None where no
    plan of it works.
    """

    variant: Variant
    asked: bool
    rules_out: tuple[tuple[str, tuple[str, ...]], ...]
    best: Fraction | None


@dataclass(frozen=True)
class Unavailable:
    """What hangs on some OPTIONs and WAYs: the best SCORE with them UNAVAILABLE.

    ``about`` says why they are together: ("option", id) for one OPTION alone, ("want", id)
    for the OPTIONs that deliver a WANT, or ("travel", origin, destination) for what goes
    straight from one PLACE to another. ``options`` and ``ways`` are them, in the FILE's
    order. ``best`` is the best SCORE without them, or None where no plan works. ``locks``
    names each LOCK that names one of the OPTIONs, in the FILE's order: then no plan works.
    """

    about: tuple[str, ...]
    options: tuple[str, ...]
    ways: tuple[str, ...]
    best: Fraction | None
    locks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Weighed:
    """What ``weigh`` finds. ``best`` is the best SCORE of the TRIP, or None where no plan of it
    works: then there is nothing to weigh."""

    best: Fraction | None
    pins: tuple[Pinned, ...]
    unavailable: tuple[Unavailable, ...]


def weigh(
    file: File,
    best: Callable[[File], Fraction | None],
    taking_part: Callable[[File], TakingPart],
    taking: Callable[[File], File | None],
    options: Sequence[str] | None = None,
) -> Weighed:
    """What each PIN rules out, and what hangs on the ways, as "What a PIN rules out, and what
    hangs on the ways" says.

    ``best`` gives the best SCORE of a TRIP: the highest total under the middle weights of a
    plan that works in the worst case, to the millionth, or None where no plan works.
    ``taking_part`` gives each OPTION and PERSON where some plan that works has the PERSON in
    the OPTION. Both are asked of a FILE whose LOCKs each name one OPTION: ``taking`` gives
    the FILE with each LOCK that lists OPTIONs on the first that is still possible, or None
    where none is. Each FILE weighed takes its own, so a PIN, or an OPTION that no plan can
    have, can leave a LOCK the next OPTION of its list. With ``options``, only the PINs of
    those OPTIONs, and those OPTIONs alone.
    """

    def best_taken(each: File) -> Fraction | None:
        found = taking(each)
        return None if found is None else best(found)

    def part_taken(each: File) -> TakingPart:
        found = taking(each)
        return frozenset() if found is None else taking_part(found)

    trip = file.without_variants()
    first = taking(trip)
    now = None if first is None else best(first)
    if first is None or now is None:
        return Weighed(None, (), ())
    can = taking_part(first)
    chosen = {option.id for option in trip.options} if options is None else set(options)
    locked = {(lock.option, person) for lock in first.locks for person in lock.persons}
    pins: list[Pinned] = []
    for option in trip.options:
        if option.id not in chosen:
            continue
        for person in trip.persons:
            pair = (option.id, person.id)
            if pair in can and pair not in locked:
                pin = Lock(f"weigh:{option.id}:{person.id}", option.id, (person.id,))
                supposed = Variant(pin.id, f"{person.id} in {option.id}", (pin,))
                pins.append(_pinned(trip, supposed, False, can, best_taken, part_taken))
    for variant in file.variants:
        pins.append(_pinned(trip, variant, True, can, best_taken, part_taken))
    sets: list[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = [
        (("option", option.id), (option.id,), ()) for option in trip.options if option.id in chosen
    ]
    if options is None:
        found = ways_left(trip)
        sets += [(("want", each.want), each.stated, ()) for each in found.wants if each.stated]
        sets += [
            (("travel", each.origin, each.destination), each.options, each.ways)
            for each in found.travel
            if each.options or each.ways
        ]
    unavailable: list[Unavailable] = []
    for about, taken, ways in sets:
        # No plan honors a LOCK of an OPTION that no ITINERARY has, nor one that lists only
        # such OPTIONs: that needs no search.
        locks = tuple(
            each.id
            for each in trip.decisions
            if (isinstance(each, Lock) and each.option in taken)
            or (isinstance(each, FirstOf) and set(each.options) <= set(taken))
        )
        if locks:
            unavailable.append(Unavailable(about, taken, ways, None, locks))
            continue
        between = (about[1], about[2]) if about[0] == "travel" else None
        without = trip.supposing_unavailable((*taken, *ways), between)
        unavailable.append(Unavailable(about, taken, ways, best_taken(without)))
    return Weighed(now, tuple(pins), tuple(unavailable))


def _pinned(
    trip: File,
    variant: Variant,
    asked: bool,
    can: TakingPart,
    best: Callable[[File], Fraction | None],
    taking_part: Callable[[File], TakingPart],
) -> Pinned:
    """What one VARIANT rules out, with its best SCORE. Where no plan of it works, it rules
    out every PERSON in every OPTION that they can take part in."""
    supposing = trip.supposing(variant)
    found = best(supposing)
    left: TakingPart = taking_part(supposing) if found is not None else frozenset()
    out: list[tuple[str, tuple[str, ...]]] = []
    for option in trip.options:
        persons = tuple(
            person.id
            for person in trip.persons
            if (option.id, person.id) in can and (option.id, person.id) not in left
        )
        if persons:
            out.append((option.id, persons))
    return Pinned(variant, asked, tuple(out), found)
