"""The starter WANTs, fitted to one TRIP: what ``agloe starters`` prints.

spec/starters.md gives the set and how it is fitted. Nothing here changes a FILE: the records
are for an agent to add, where they fit.
"""

import json
from dataclasses import dataclass

from agloe.file import EachDay as Stretch
from agloe.file import File


@dataclass(frozen=True)
class Daily:
    """A starter WANT for each day: its id, its name and the stretch of each day it counts,
    from ``starts`` until ``until`` on a clock."""

    id: str
    name: str
    starts: str
    until: str


# The starter WANTs for each day, in the order they are printed, with sleep each night after a
# bed each night. A bed each night ranks highest.
DAILY = (
    Daily("bed-each-night", "a bed each night", "15:00", "06:00"),
    Daily("breakfast-each-day", "breakfast each day", "06:00", "11:00"),
    Daily("lunch-each-day", "lunch each day", "11:00", "15:00"),
    Daily("dinner-each-day", "dinner each day", "17:00", "22:00"),
)

# The starter WANT for sleep: more time each night in what SATISFIES a bed each night is
# better, over the same stretch of each day, where six hours are too little and eight fine. It
# is printed after a bed each night.
SLEEP = Daily("sleep-each-night", "sleep each night", "15:00", "06:00")
SLEEP_TOO_LITTLE, SLEEP_FINE = "PT6H", "PT8H"


@dataclass(frozen=True)
class EachDay:
    """A starter WANT for each day, fitted: its id in the FILE, which of ``DAILY`` it is, the
    time zone of its clocks, and the PERSONs who like it."""

    id: str
    daily: Daily
    zone: str
    holders: tuple[str, ...]


@dataclass(frozen=True)
class Sleep:
    """The starter WANT for sleep each night, fitted: its id in the FILE, the WANT for a bed
    whose OPTIONs it counts the time in, the time zone of its clocks, and the PERSONs who like
    it."""

    id: str
    bed: str
    zone: str
    holders: tuple[str, ...]


# The starter WANT for staying together: each PERSON would rather be apart from the others as
# seldom as can be, in every OPTION. Each PERSON ranks it above what they only mildly like. It is
# printed after the WANTs for each day.
STAYING_TOGETHER = ("staying-together", "staying together")


@dataclass(frozen=True)
class Together:
    """The starter WANT for staying together, fitted: its id in the FILE, and the PERSONs who
    like it, each together with all the others."""

    id: str
    holders: tuple[str, ...]


@dataclass(frozen=True)
class BackTo:
    """A starter WANT for getting back to a PLACE: its id, its name, the PLACE where the TRIP
    ends, and the PERSONs for whom it is a must."""

    id: str
    name: str
    place: str
    holders: tuple[str, ...]


@dataclass(frozen=True)
class Ranked:
    """A PERSON's ranking with a bed each night first: its id, the PERSON and the order."""

    id: str
    person: str
    order: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Fitted:
    """The starter WANTs fitted to a TRIP, in the order they are printed, with the rankings
    that put a bed each night first. ``not_yet`` says, in words, what is left out and why."""

    wants: tuple[EachDay | Sleep | Together | BackTo, ...]
    rankings: tuple[Ranked, ...]
    not_yet: tuple[str, ...]


def fit(file: File, zone: str) -> Fitted:
    """The starter WANTs for this TRIP, as spec/starters.md says, with each stretch on the
    clocks of ``zone``."""
    taken = set(file.ids)

    def free(wanted: str) -> str:
        """The id, or the first one free of it with -2, -3 and so on after it."""
        count, given = 1, wanted
        while given in taken:
            count += 1
            given = f"{wanted}-{count}"
        taken.add(given)
        return given

    had = {want.id for want in file.wants}
    persons = tuple(person.id for person in file.persons)

    def match(daily: Daily) -> str | None:
        """Recognize the same suggested daily record under a different id."""

        def seconds(clock: str) -> int:
            hours, minutes = map(int, clock.split(":"))
            return 3600 * hours + 60 * minutes

        stretch = Stretch(seconds(daily.starts), seconds(daily.until), zone)
        found = [
            want.id
            for want in file.wants
            if want.name == daily.name
            and want.each_day == stretch
            and set(want.likes) == set(persons)
        ]
        return found[0] if len(found) == 1 else None

    wants: list[EachDay | Sleep | Together | BackTo] = []
    not_yet: list[str] = []
    daily_names = _listed([DAILY[0].name, SLEEP.name, *(each.name for each in DAILY[1:])])
    if file.trip_start() is None or file.trip_end() is None:
        not_yet.append(
            f"{daily_names} count the days of the TRIP: they need a DECISION about when the TRIP"
            " starts and one about when it ends"
        )
    elif file.trip_not_known() or file.trip_moves():
        not_yet.append(
            f"{daily_names} count the days of the TRIP: they need to know when it starts and"
            " when it ends, and nobody knows that yet"
        )
    elif persons:
        for daily in DAILY:
            if daily.id in had:
                not_yet.append(f"{daily.name}: the FILE already has a WANT {daily.id}")
                given = daily.id
            elif (existing := match(daily)) is not None:
                given = existing
                not_yet.append(f"{daily.name} matches WANT {existing}. Check with the travelers.")
            else:
                given = free(daily.id)
                wants.append(EachDay(given, daily, zone, persons))
            if daily is not DAILY[0]:
                continue
            # Sleep counts the time in what SATISFIES the WANT for a bed: the one printed, or
            # the one that the FILE has.
            if SLEEP.id in had:
                not_yet.append(f"{SLEEP.name}: the FILE already has a WANT {SLEEP.id}")
            else:
                wants.append(Sleep(free(SLEEP.id), given, zone, persons))

    # Staying together asks something only of two PERSONs or more.
    together, named = STAYING_TOGETHER
    if together in had:
        not_yet.append(f"{named}: the FILE already has a WANT {together}")
    elif len(persons) > 1:
        wants.append(Together(free(together), persons))

    # A PERSON who holds a WANT about where the TRIP ends already says where they end it.
    ending = {
        person: want
        for want in file.wants
        if want.ends_at is not None
        for person in (*want.musts, *want.likes)
    }
    starts = {
        person.id: file.starts_from(person.id) for person in file.persons if person.id not in ending
    }
    for place in file.places:
        here = tuple(person for person, fact in starts.items() if fact and fact.place == place.id)
        wanted = f"back-to-{place.id}"
        if not here:
            continue
        if wanted in had:
            not_yet.append(f"getting back to {place.name}: the FILE already has a WANT {wanted}")
        else:
            wants.append(BackTo(free(wanted), f"getting back to {place.name}", place.id, here))
    for person in file.persons:
        if person.id in ending:
            not_yet.append(
                f"getting back: {person.name} already holds a WANT about where the TRIP ends,"
                f" {ending[person.id].name}"
            )
        elif starts[person.id] is None:
            not_yet.append(f"getting back: no FACT says where {person.name} starts from")

    rankings: list[Ranked] = []
    bed = next(
        (want for want in wants if isinstance(want, EachDay) and want.daily is DAILY[0]), None
    )
    if bed is not None:
        for person in persons:
            ranking = next((each for each in file.rankings if each.person == person), None)
            order = ((bed.id,), *(ranking.order if ranking else ()))
            rankings.append(
                Ranked(ranking.id if ranking else free(f"{person}-ranks"), person, order)
            )
    return Fitted(tuple(wants), tuple(rankings), tuple(not_yet))


def record(starter: EachDay | Sleep | Together | BackTo | Ranked) -> dict[str, object]:
    """A starter WANT or a ranking, as the FILE would hold it."""
    if isinstance(starter, Ranked):
        order = [list(rank) for rank in starter.order]
        return {"id": starter.id, "person": starter.person, "ranking": order}
    if isinstance(starter, Sleep):
        stretch = {"from": SLEEP.starts, "until": SLEEP.until, "time_zone": starter.zone}
        lengths = {"fine": SLEEP_FINE, "too_little": SLEEP_TOO_LITTLE}
        more = {"of": starter.bed, "duration": lengths, "each_day": stretch}
        holders = [{"person": person, "degree": "like"} for person in starter.holders]
        return {
            "id": starter.id,
            "name": SLEEP.name,
            "itinerary": {"more": more},
            "holders": holders,
        }
    if isinstance(starter, Together):
        holders = [{"person": person, "degree": "like"} for person in starter.holders]
        return {
            "id": starter.id,
            "name": STAYING_TOGETHER[1],
            "itinerary": {"together": {"with": list(starter.holders)}},
            "holders": holders,
        }
    if isinstance(starter, EachDay):
        daily = starter.daily
        stretch = {"from": daily.starts, "until": daily.until, "time_zone": starter.zone}
        holders = [{"person": person, "degree": "like"} for person in starter.holders]
        return {"id": starter.id, "name": daily.name, "each_day": stretch, "holders": holders}
    holders = [{"person": person, "degree": 10} for person in starter.holders]
    return {
        "id": starter.id,
        "name": starter.name,
        "itinerary": {"ends_at": starter.place},
        "holders": holders,
    }


def as_text(file: File, fitted: Fitted) -> str:
    """The starter WANTs in words, each with its record on the line after it, as JSON."""
    names = {person.id: person.name for person in file.persons}
    places = {place.id: place.name for place in file.places}
    lines = [
        "Starter WANTs for this TRIP. Each is an ordinary WANT: add those that fit to the FILE,"
        " and change or drop any of them. Like every WANT, each says who stated it and when, and"
        " so does each entry of its holders, once someone does."
    ]
    for want in fitted.wants:
        who = _listed([names[person] for person in want.holders])
        if isinstance(want, EachDay):
            daily = want.daily
            asks = (
                f"{daily.name}: each day from {_clock(daily.starts)} until {_clock(daily.until)}"
                f" on the clocks of {want.zone}, a like for {who}"
            )
        elif isinstance(want, Sleep):
            asks = (
                f"{SLEEP.name}: to spend more time in OPTIONs that SATISFY {want.bed}, each day"
                f" from {_clock(SLEEP.starts)} until {_clock(SLEEP.until)} on the clocks of"
                f" {want.zone}, where {_hours(SLEEP_TOO_LITTLE)} is too little and"
                f" {_hours(SLEEP_FINE)} is fine, a like for {who}"
            )
        elif isinstance(want, Together):
            asks = (
                f"{STAYING_TOGETHER[1]}: to be apart from each other as few times as can be, in"
                f" every OPTION, a like for {who}. Each ranks it above what they only mildly like"
                " and below what they care about a lot"
            )
        else:
            asks = f"{want.name}: the TRIP ends at {places[want.place]}, a must for {who}"
        lines += ["", asks, f"  {_line(record(want))}"]
    if fitted.rankings:
        lines += [
            "",
            "A bed each night ranks highest. Each PERSON's ranking with it first, which takes the"
            " place of their ranking in the FILE, with its id. Like every DECISION, it says who"
            " made it and when, once someone does:",
            *(f"  {_line(record(each))}" for each in fitted.rankings),
        ]
    if fitted.not_yet:
        lines += ["", "Not yet:", *(f"  {each}" for each in fitted.not_yet)]
    return "\n".join(lines) + "\n"


def as_json(fitted: Fitted) -> dict[str, object]:
    """The starter WANTs as JSON: the WANTs, the rankings and what is left out, in words."""
    return {
        "wants": [record(want) for want in fitted.wants],
        "rankings": [record(each) for each in fitted.rankings],
        "not_yet": list(fitted.not_yet),
    }


def _line(shape: dict[str, object]) -> str:
    return json.dumps(shape, ensure_ascii=False)


def _clock(text: str) -> str:
    """A time of day, 15:00, as the report writes it: 3:00 pm."""
    hours, minutes = (int(part) for part in text.split(":"))
    return f"{hours % 12 or 12}:{minutes:02d} {'am' if hours < 12 else 'pm'}"


def _hours(text: str) -> str:
    """A length of whole hours, PT8H, as the report writes it: 8 h."""
    return f"{int(text.removeprefix('PT').removesuffix('H'))} h"


def _listed(names: list[str]) -> str:
    """Names joined as a sentence would: Alex, Sam and Jo."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"
