"""Measures that an agent can plan by, worked out from the FILE alone.

A measure is an inference from what the FILE states. It judges nothing: a method of planning,
which lives outside Agloe, decides what to settle next from the measures it cares about. These
are the cheap ones, which every report gives: the ways left to deliver each WANT, to travel
straight from one PLACE to another, and to get a right to an OPTION, and whether the FILE says
that those are all, as "Ways left" in spec/rules.md says.
"""

from dataclasses import dataclass

from agloe.file import Complete, File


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

    A FACT says that it needs a right, the FILE states every right to it, no BOOKING covers
    anybody for it, and no OFFER for it that has not expired has a place.
    """
    return (
        file.needs_right(option) is True
        and file.rights_complete(option) is not None
        and all(file.booking(option, person.id) is None for person in file.persons)
        and file.places_on_offer(option) == 0
    )


def ways_left(file: File) -> WaysLeft:
    """The ways left that the FILE states, as "Ways left" says."""
    return WaysLeft(_wants(file), _travel(file), _rights(file))


def _wants(file: File) -> tuple[WaysToWant, ...]:
    """For each WANT that OPTIONs deliver and that some PERSON holds as a must or a like."""
    found: list[WaysToWant] = []
    for want in file.wants:
        if not want.delivered or not (want.musts or want.likes):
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
                file.places_on_offer(option.id),
                booked,
                None if closed is None else closed.id,
            )
        )
    return tuple(found)
