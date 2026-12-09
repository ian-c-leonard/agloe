"""Small FILEs for the tests, built as the JSON documents an agent would write."""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from agloe.file import File, instant, load

EXAMPLES = Path(__file__).parent.parent / "examples"

type Document = dict[str, Any]


def before_ways_left(text: str) -> str:
    """A report in words up to the ways left, which come after everything else about it."""
    parts = re.split(r"\n\n(?=Ways left to |Rights left to )", text, maxsplit=1)
    return parts[0] if len(parts) == 1 else parts[0] + "\n"


def at(hour: int, minute: int = 0, day: int = 15) -> str:
    """A time on the day of the stories, in Chicago."""
    return f"2027-05-{day:02d}T{hour:02d}:{minute:02d}:00-05:00[America/Chicago]"


# When the DECISIONs of the stories are made, unless a story says: two weeks before the day of
# the stories. Made at one instant, they come in the order in which a FILE lists them.
DECIDED = "2027-05-01T09:00:00-05:00[America/Chicago]"

# When the FACTs of the stories are found out, unless a story says: a day before the DECISIONs
# are made. Found out at one instant, they come in the order in which a FILE lists them.
FOUND = "2027-04-30T09:00:00-05:00[America/Chicago]"
# A time at which a FACT is found out after those of a story, and of the examples it uses: the
# day before the day of the stories.
FOUND_LATER = "2027-05-14T09:00:00-05:00[America/Chicago]"

# When the stories' WANTs, and each entry of their holders, were stated: before any FACT was
# found out or any DECISION made.
STATED = "2027-01-01T09:00:00-06:00[America/Chicago]"


def outranked(document: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Each FACT of a FILE that a FACT found out later outranks, with the FACT that holds."""
    return [(each.fact.id, each.by) for each in load(document).outranked]


def seconds(hour: int, minute: int = 0) -> int:
    return instant(at(hour, minute))


def named(*ids: str) -> list[Document]:
    return [{"id": id, "name": id} for id in ids]


def stays(id: str, place: str) -> Document:
    return {"id": id, "name": id, "place": place}


def moves(id: str, origin: str, destination: str) -> Document:
    return {"id": id, "name": id, "from": origin, "to": destination}


def starts_at(option: str, hour: int, minute: int = 0) -> Document:
    return {"id": f"{option}-time", "option": option, "starts_at": at(hour, minute), "at": FOUND}


def any_time(option: str) -> Document:
    return {"id": f"{option}-time", "option": option, "starts_any_time": True, "at": FOUND}


def window(
    earliest: str | None = None, latest: str | None = None, ends_by: str | None = None
) -> Document:
    """A window: an earliest start, a latest start or a latest end, or several of them."""
    times = {"earliest_start": earliest, "latest_start": latest, "latest_end": ends_by}
    return {key: moment for key, moment in times.items() if moment is not None}


def within(option: str, *windows: Document) -> Document:
    """A FACT: the planners choose when the OPTION starts, inside one of these windows."""
    return {"id": f"{option}-time", "option": option, "starts_within": list(windows), "at": FOUND}


def ends(option: str, hour: int, minute: int = 0) -> Document:
    """A FACT: the OPTION ends at exactly this time."""
    return {"id": f"{option}-end", "option": option, "ends_at": at(hour, minute), "at": FOUND}


def lasts(option: str, duration: str) -> Document:
    return {"id": f"{option}-length", "option": option, "duration": duration, "at": FOUND}


def lasts_between(option: str, shortest: str, longest: str) -> Document:
    span = {"shortest": shortest, "longest": longest}
    return {"id": f"{option}-length", "option": option, "contingent_duration": span, "at": FOUND}


def lasts_as_chosen(
    option: str, shortest: str | None = None, longest: str | None = None
) -> Document:
    """A CONTROLLABLE duration: the planners choose how long the OPTION takes."""
    ends = {"shortest": shortest, "longest": longest}
    span = {end: value for end, value in ends.items() if value is not None}
    return {"id": f"{option}-length", "option": option, "controllable_duration": span, "at": FOUND}


def cutoff(option: str, margin: str) -> Document:
    return {"id": f"{option}-cutoff", "option": option, "arrive_before_start": margin, "at": FOUND}


def complete(origin: str | None, destination: str | None) -> Document:
    """Every way straight from one PLACE to another is listed, all day. None is every PLACE."""
    ways: Document = {"leaving": {"earliest": at(0), "latest": at(23, 59)}}
    name = "ways"
    if origin is not None:
        ways["from"] = origin
        name += f"-{origin}" if destination is not None else f"-from-{origin}"
    if destination is not None:
        ways["to"] = destination
        name += f"-{destination}" if origin is not None else f"-to-{destination}"
    return {"id": name, "complete": ways, "at": FOUND}


def lock(option: str, *persons: str) -> Document:
    """A LOCK, made by its first PERSON."""
    return {
        "id": f"lock-{option}",
        "lock": option,
        "persons": list(persons),
        "by": persons[0],
        "at": DECIDED,
    }


def must(
    id: str,
    *persons: str,
    never: Sequence[str] = (),
    indifferent: Sequence[str] = (),
    likes: Sequence[str] = (),
    dislikes: Sequence[str] = (),
) -> Document:
    """A WANT that is a must for these PERSONs, and a must-not for those in ``never``.

    Those in ``indifferent`` are holders at 0: they said that they do not mind. It is a like
    for those in ``likes``, and a dislike for those in ``dislikes``.
    """
    holders = [holding(person, 10) for person in persons]
    holders += [holding(person, -10) for person in never]
    holders += [holding(person, "like") for person in likes]
    holders += [holding(person, "dislike") for person in dislikes]
    holders += [holding(person, 0) for person in indifferent]
    return wanted({"id": id, "name": id, "holders": holders})


def holding(person: str, degree: int | str, at: str = STATED, by: str | None = None) -> Document:
    """An entry of a WANT's holders: the PERSON's DEGREE OF WANT, stated by themselves unless
    ``by`` says who, at the time of the stories' WANTs unless ``at`` says when."""
    return {"person": person, "degree": degree, "by": by or person, "at": at}


def wanted(want: Document) -> Document:
    """A WANT that says who stated it and when: where it does not say so, its first holder
    stated it at the time of the stories' WANTs."""
    first = want["holders"][0]["person"] if want["holders"] else "nobody"
    return {**want, "by": want.get("by", first), "at": want.get("at", STATED)}


def ranks(person: str, *places: str | Sequence[str], id: str | None = None) -> Document:
    """A DECISION: how a PERSON ranks the WANTs they hold, most important first.

    Each place is one WANT, or several that tie there.
    """
    order = [[place] if isinstance(place, str) else list(place) for place in places]
    return {
        "id": id or f"{person}-ranks",
        "person": person,
        "ranking": order,
        "by": person,
        "at": DECIDED,
    }


type Seen = tuple[Sequence[str], Mapping[str, int]]


def chooses(person: str, chose: Seen, over: Seen, id: str | None = None) -> Document:
    """A DECISION: which of two plans a PERSON chose, for themselves alone.

    Each plan is the OPTIONs it has them in, and the DEGREE OF SATISFACTION that it delivered
    to them of each WANT, as they saw it.
    """

    def seen(plan: Seen) -> Document:
        options, delivers = plan
        return {
            "options": list(options),
            "delivers": [{"want": want, "degree": degree} for want, degree in delivers.items()],
        }

    return {
        "id": id or f"{person}-chose",
        "person": person,
        "chose": seen(chose),
        "over": seen(over),
        "by": person,
        "at": DECIDED,
    }


def must_not(id: str, *persons: str) -> Document:
    """A WANT that is a must-not for these PERSONs."""
    return must(id, never=persons)


def does_not_mind(id: str, *persons: str) -> Document:
    """A WANT that these PERSONs do not mind: each is a holder at 0."""
    return must(id, indifferent=persons)


def starts_from(person: str, place: str) -> Document:
    """A FACT about where a PERSON starts from."""
    return {"id": f"{person}-start", "person": person, "starts_from": place, "at": FOUND}


def ends_at(place: str, *persons: str, id: str = "ending") -> Document:
    """The WANT to end the TRIP at a PLACE, as a must for these PERSONs."""
    holders = [holding(person, 10) for person in persons]
    return wanted({"id": id, "name": id, "itinerary": {"ends_at": place}, "holders": holders})


def at_most(
    times: int | str,
    of: str,
    *persons: str,
    id: str | None = None,
    each_day: bool = False,
    likes: Sequence[str] = (),
) -> Document:
    """A WANT with a limit, as a must for these PERSONs and a like for those in ``likes``: at
    most so many OPTIONs that SATISFY another WANT, or with a length of time such as "PT2H",
    at most so long in them. With ``each_day``, so many that start on any one day in
    Chicago, from midnight until midnight."""
    holders = [holding(person, 10) for person in persons]
    holders += [holding(person, "like") for person in likes]
    how = "duration" if isinstance(times, str) else "times"
    limit: Document = {"at_most": {how: times, "of": of}}
    if each_day:
        limit["at_most"]["each_day"] = {
            "from": "00:00",
            "until": "00:00",
            "time_zone": "America/Chicago",
        }
    name = id or f"few-{of}"
    return wanted({"id": name, "name": name, "itinerary": limit, "holders": holders})


def trip_starts(hour: int, minute: int = 0) -> Document:
    """A DECISION about when the TRIP starts."""
    return {"id": "trip-start", "trip_starts_at": at(hour, minute)}


def trip_ends(hour: int, minute: int = 0) -> Document:
    """A DECISION about when the TRIP ends."""
    return {"id": "trip-end", "trip_ends_at": at(hour, minute)}


def undoes(decision: str, why: str | None = None, id: str | None = None) -> Document:
    """A DECISION that undoes another DECISION, with the reason where it states one."""
    undoing: Document = {"id": id or f"no-{decision}", "undoes": decision}
    if why is not None:
        undoing["why"] = why
    return undoing


def every(want: str) -> Document:
    """A FACT that the FILE states every OPTION that SATISFIES this WANT."""
    return {"id": f"every-{want}", "complete": {"satisfies": want}, "at": FOUND}


def satisfies(option: str, want: str, degree: int = 10) -> Document:
    """A FACT about how fully an OPTION delivers a WANT. A degree of zero says it does not."""
    about = {"want": want, "degree": degree}
    return {"id": f"{option}-gives-{want}", "option": option, "satisfies": about, "at": FOUND}


def way(id: str, origin: str, destination: str) -> Document:
    """A WAY in one direction."""
    return {"id": id, "name": id, "from": origin, "to": destination}


def way_between(id: str, first: str, second: str) -> Document:
    """A WAY in both directions."""
    return {"id": id, "name": id, "between": [first, second]}


def takes(way: str, duration: str) -> Document:
    return {"id": f"{way}-length", "way": way, "duration": duration, "at": FOUND}


def takes_between(way: str, shortest: str, longest: str) -> Document:
    span = {"shortest": shortest, "longest": longest}
    return {"id": f"{way}-length", "way": way, "contingent_duration": span, "at": FOUND}


def needs_no_right(option: str) -> Document:
    """A FACT that nobody needs a right to take part in an OPTION."""
    return {"id": f"{option}-open", "option": option, "needs_right": False, "at": FOUND}


def needs_right(option: str) -> Document:
    """A FACT that a PERSON can take part in an OPTION only with a right to it."""
    return {"id": f"{option}-needs-right", "option": option, "needs_right": True, "at": FOUND}


OUTSIDE = "<none of the FILE's BUDGETs>"
"""Where a payment of ``booking`` came from, where it says that it came from none of the
FILE's BUDGETs."""


def booking(
    option: str,
    *persons: str,
    id: str | None = None,
    paid: str | None = None,
    budget: str | None = None,
    by: str | None = None,
    payments: Sequence[tuple[str | None, str | None]] = (),
    also: Sequence[str] = (),
) -> Document:
    """A BOOKING for an OPTION that covers these PERSONs, and for the OPTIONs in ``also`` too.

    ``paid`` is what it paid, such as "32.00 USD", ``budget`` the BUDGET the money came from
    and ``by`` the PERSON who paid. ``payments`` are its parts where it paid in parts instead:
    each an amount and the BUDGET it came from, or None. A ``budget`` of ``OUTSIDE`` says
    that the money came from none of the FILE's BUDGETs: then the amount can be None, and
    with ``budget`` it is a payment even where ``paid`` is None.
    """

    def payment(written: str | None, source: str | None) -> Document:
        part: Document = {}
        if written is not None:
            amount, currency = written.split()
            part = {"amount": amount, "currency": currency}
        if source == OUTSIDE:
            part["outside_budgets"] = True
        elif source is not None:
            part["budget"] = source
        return part

    covers: Document = {"options": [option, *also], "covers": list(persons)}
    if paid is not None or budget == OUTSIDE:
        stated = payment(paid, budget)
        if by is not None:
            stated["by"] = by
        covers["paid"] = [stated]
    if payments:
        covers["paid"] = [payment(written, source) for written, source in payments]
    return {"id": id or f"{option}-booking", "booking": covers, "at": FOUND}


def offer(
    option: str,
    places: int,
    id: str | None = None,
    price: str | None = "10.00 USD",
    objects: Sequence[str] = (),
    expires: str | Document | None = None,
    also: Sequence[str] = (),
    holds: int = 1,
    opens: str | Document | None = None,
) -> Document:
    """An OFFER: this many PERSONs can still buy a right to an OPTION, at this price each.

    With no price, nobody knows what a place costs. With ``objects``, the places are for
    those OBJECTs and not for PERSONs. ``expires`` is the time at which it expires, and
    ``opens`` the time at which it goes on sale: each a time, or a time counted from another
    moment. ``also`` are more OPTIONs that each place
    gives a right to. ``holds`` is how many PERSONs share one place.
    """
    offered: Document = {"options": [option, *also], "places": places}
    if holds != 1:
        offered["holds"] = holds
    if objects:
        offered["for_objects"] = list(objects)
    if price is not None:
        amount, currency = price.split()
        offered["prices"] = [{"amount": amount, "currency": currency}]
    if expires is not None:
        offered["expires"] = expires
    if opens is not None:
        offered["opens"] = opens
    return {"id": id or f"{option}-offer", "offer": offered, "at": FOUND}


def rate(source: str, into: str, worth: str, id: str | None = None, at: str = FOUND) -> Document:
    """A FACT: one of the currency ``source`` is worth ``worth`` of ``into``."""
    return {
        "id": id or f"{source.lower()}-in-{into.lower()}",
        "rate": {"from": source, "to": into, "worth": worth},
        "at": at,
    }


def now(hour: int, minute: int = 0, day: int = 15) -> Document:
    """A FACT that states the time now, on a day of the stories in Chicago."""
    return {"id": "today", "now": at(hour, minute, day), "at": FOUND}


def known_from(option: str, what: str, when: str) -> Document:
    """A FACT about the first time at which something about an OPTION can be known.

    ``what`` is "start", "duration" or "cutoff".
    """
    return {
        "id": f"{option}-{what}-known",
        "option": option,
        f"{what}_known_from": when,
        "at": FOUND,
    }


def budget(
    id: str, *persons: str, holds: Sequence[str] = ("USD",), objects: Sequence[str] = ()
) -> Document:
    """A BUDGET that these PERSONs may draw on, and the currencies it holds.

    ``objects`` are the OBJECTs whose places it may pay for.
    """
    source: Document = {"id": id, "name": id, "persons": list(persons), "currencies": list(holds)}
    if objects:
        source["objects"] = list(objects)
    return source


def cap(pot: str, most: str, id: str | None = None) -> Document:
    """A DECISION: the TRIP spends at most this much from a BUDGET, such as "50.00 USD"."""
    amount, currency = most.split()
    limit = {"amount": amount, "currency": currency}
    return {"id": id or f"{pot}-cap", "budget": pot, "spend_at_most": limit}


def every_right(option: str, *offers: str) -> Document:
    """A FACT that the rights to an OPTION are COMPLETE. It names the OFFERs that are still open."""
    whole: Document = {"rights_to": option}
    if offers:
        whole["offers"] = list(offers)
    return {"id": f"every-right-to-{option}", "complete": whole, "at": FOUND}


def can(person: str, capability: str, has: bool = True) -> Document:
    """A FACT that a PERSON has a CAPABILITY, or with ``has`` False that they do not."""
    return {
        "id": f"{person}-{capability}",
        "person": person,
        "capability": capability,
        "has": has,
        "at": FOUND,
    }


def cannot(person: str, capability: str) -> Document:
    """A FACT that a PERSON does not have a CAPABILITY."""
    return can(person, capability, False)


def requires(option: str, capability: str, of: str = "one") -> Document:
    """A FACT about what an OPTION requires of a CAPABILITY: "one", "each" or "none"."""
    asked = {"capability": capability, "of": of}
    return {
        "id": f"{option}-requires-{capability}",
        "option": option,
        "requires": asked,
        "at": FOUND,
    }


def every_requirement(capability: str) -> Document:
    """A FACT that the FILE states every OPTION that requires this CAPABILITY."""
    return {"id": f"every-{capability}", "complete": {"requires": capability}, "at": FOUND}


def has_object(person: str, thing: str) -> Document:
    """A FACT that a PERSON has an OBJECT when the TRIP starts."""
    return {"id": f"{thing}-start", "object": thing, "starts_with": person, "at": FOUND}


def lies_at(thing: str, place: str) -> Document:
    """A FACT that an OBJECT lies at a PLACE when the TRIP starts."""
    return {"id": f"{thing}-start", "object": thing, "starts_at": place, "at": FOUND}


def requires_object(option: str, thing: str, needed: bool = True) -> Document:
    """A FACT that an OPTION requires an OBJECT, or with ``needed`` False that it does not."""
    asked = {"object": thing, "needed": needed}
    return {"id": f"{option}-requires-{thing}", "option": option, "requires": asked, "at": FOUND}


def refuses_object(option: str, thing: str, refused: bool = True) -> Document:
    """A FACT that an OPTION refuses an OBJECT, or with ``refused`` False that it does not."""
    asked = {"object": thing, "refused": refused}
    return {"id": f"{option}-refuses-{thing}", "option": option, "refuses": asked, "at": FOUND}


def lets_in(thing: str, *options: str) -> list[Document]:
    """A FACT for each of these OPTIONs that it does not refuse an OBJECT."""
    return [refuses_object(option, thing, False) for option in options]


def does_with(option: str, thing: str, does: str) -> Document:
    """What an OPTION does with an OBJECT: "hands_over", "keeps", "carries" or "nothing"."""
    done = {"object": thing, "does": does}
    return {"id": f"{option}-with-{thing}", "option": option, "with_object": done, "at": FOUND}


def hands_over(option: str, thing: str) -> Document:
    return does_with(option, thing, "hands_over")


def keeps(option: str, thing: str) -> Document:
    return does_with(option, thing, "keeps")


def carries(option: str, thing: str) -> Document:
    return does_with(option, thing, "carries")


def every_use(thing: str) -> Document:
    """A FACT that the FILE states every OPTION that requires this OBJECT or refuses it."""
    return {"id": f"every-use-of-{thing}", "complete": {"requires_object": thing}, "at": FOUND}


def needs_right_for(option: str, thing: str, needed: bool = True) -> Document:
    """A FACT that an OPTION needs a right for an OBJECT, or with ``needed`` False that it
    needs none."""
    asked = {"object": thing, "needed": needed}
    return {
        "id": f"{option}-right-for-{thing}",
        "option": option,
        "needs_right_for": asked,
        "at": FOUND,
    }


def every_right_for(thing: str) -> Document:
    """A FACT that the FILE states every OPTION that needs a right for this OBJECT."""
    return {"id": f"every-right-for-{thing}", "complete": {"needs_right_for": thing}, "at": FOUND}


def no_other_right_for(option: str, thing: str, *offers: str) -> Document:
    """A FACT that the FILE lists every right to this OPTION that covers this OBJECT.

    It names the OFFERs for the OPTION that name the OBJECT.
    """
    whole: Document = {"rights_to": option, "for_object": thing}
    if offers:
        whole["offers"] = list(offers)
    return {"id": f"every-right-to-{option}-for-{thing}", "complete": whole, "at": FOUND}


def every_transfer(thing: str) -> Document:
    """A FACT that the FILE states every OPTION that hands this OBJECT over, keeps or carries it."""
    return {"id": f"every-transfer-of-{thing}", "complete": {"transfers": thing}, "at": FOUND}


def trip(
    persons: list[str],
    places: list[str],
    options: list[Document],
    facts: list[Document],
    decisions: list[Document],
    ways: Sequence[Document] = (),
    wants: Sequence[Document] = (),
    rights: bool = False,
    budgets: Sequence[Document] | None = None,
    capabilities: Sequence[str] = (),
    objects: Sequence[str] = (),
    object_rights: bool = False,
) -> File:
    """The FILE that ``trip_document`` writes."""
    return load(
        trip_document(
            persons,
            places,
            options,
            facts,
            decisions,
            ways,
            wants,
            rights,
            budgets,
            capabilities,
            objects,
            object_rights,
        )
    )


def trip_document(
    persons: list[str],
    places: list[str],
    options: list[Document],
    facts: list[Document],
    decisions: list[Document],
    ways: Sequence[Document] = (),
    wants: Sequence[Document] = (),
    rights: bool = False,
    budgets: Sequence[Document] | None = None,
    capabilities: Sequence[str] = (),
    objects: Sequence[str] = (),
    object_rights: bool = False,
) -> Document:
    """A FILE, as JSON. None of its OPTIONs needs a right, unless the story is about rights.

    After the FACTs given, one more for each OPTION says that nobody needs a right to it. With
    ``rights``, the FILE says about rights only what ``facts`` says.

    Unless the story is about money, one BUDGET called money pays for everybody, in USD.
    ``budgets`` are the BUDGETs of a story that is. ``capabilities`` are the CAPABILITIES of a
    story about what the PERSONs can do, and ``objects`` the OBJECTs of a story about things.

    No OPTION needs a right for an OBJECT, unless the story is about that: after the FACTs
    given, one more for each OBJECT says that the FILE states every OPTION that needs a
    right for it. With ``object_rights``, the FILE says about those rights only what
    ``facts`` says.
    """
    if budgets is None:
        budgets = [budget("money", *persons)]
    stated = facts if rights else [*facts, *(needs_no_right(option["id"]) for option in options)]
    if not object_rights:
        stated = [*stated, *(every_right_for(thing) for thing in objects)]
    return {
        "persons": named(*persons),
        "places": named(*places),
        "budgets": list(budgets),
        "capabilities": named(*capabilities),
        "objects": named(*objects),
        "options": options,
        "ways": list(ways),
        "wants": list(wants),
        "facts": stated,
        "decisions": [made(decision, persons[0]) for decision in decisions],
    }


def made(decision: Document, by: str) -> Document:
    """A DECISION that says who made it and when: where it does not say so, ``by`` made it at
    the time of the stories' DECISIONs."""
    return {**decision, "by": decision.get("by", by), "at": decision.get("at", DECIDED)}


def flight_home() -> Document:
    """The story in which Alex and Sam leave the Art Institute at 3:00 pm and make their flight."""
    document: Document = json.loads((EXAMPLES / "flight-home" / "works.json").read_text())
    return document


def without(document: Document, *records: str) -> Document:
    """The same FILE without these FACTs and DECISIONs."""
    kept = dict(document)
    for part in ("facts", "decisions"):
        kept[part] = [record for record in document[part] if record["id"] not in records]
    return kept
