"""What the page is sent of a TRIP, so that it can draw it.

The page reads no FILE. The view sends what a drawing needs: the PERSONs and the PLACEs by
name, the days, and the steps with who takes part in each. All of it is read from the FILE by
the reader that the COMPILER uses, or taken from the COMPILER's report. The view sends it as
soon as the FILE is read, from the FILE alone, and once more with the report.

For a FEASIBLE TRIP the steps are the ITINERARY of the report, and each says which of its
PERSONs a LOCK names. A report on any other TRIP shows no ITINERARY. Its steps are the OPTIONs
that a LOCK names, at the times the FILE states. So they are before there is a report, and
the TRIP then says that it has none.

Each step names the FACTs and DECISIONs of the FILE that are about its OPTION or its WAY. A
report names FACTs and DECISIONs too. So the page can mark the steps that a report is about,
and judges nothing by itself.

The page is also sent the WANTs of the FILE: for whom each is a must or a must-not, who does
not mind it, the PLACE where a WANT has those for whom it is a must end the TRIP, and each
OPTION that a FACT says SATISFIES the WANT or does not, with its DEGREE OF SATISFACTION.
Whether an ITINERARY SATISFIES a WANT is for the COMPILER to say, and the page is not told.

The page draws every day on the clocks of the FILE's time zone. A time is written as those
clocks show it, such as 2027-05-15T14:00:00. Each time comes with its offset from UTC where the
report gives its times with theirs, where the times sent are not all at one offset, and where
the clocks show one of them twice. The offset is written as the report writes it. Where the
report shows times on the clocks of more than one zone, it names the zone of each, and the
page is told so. Each step of the plan is then also sent on its own clocks, as the report
shows it, and each time that the FILE states of an OPTION is on the clocks of the record that
states it, with its zone.

The page is sent every OPTION of the FILE too, whether or not a LOCK names it or a plan uses
it: where it is, when the FILE says it starts, how long it takes, how early people must be
there, and whom a LOCK names for it. What the FILE does not say is sent as nothing. For
each of the three it is sent the first time at which anybody can know it, where a FACT
states that time.

The page is sent each FACT about where a PERSON starts from. A PERSON with no such FACT has
none here: nobody has said where they are before the TRIP.

The page is sent every WAY of the FILE: the PLACEs it goes between, whether a PERSON can
take it in both directions, and how long it takes. It is sent each FACT that the FILE lists
every way of some travel: from which PLACE, to which, and within which span of time.

The page is sent what the FILE says of the rights to each OPTION: whether a PERSON needs a
right to take part, each BOOKING with its OPTIONs, the PERSONs it covers, what it paid and
its terms for cancelling and for changing, each OFFER with its places and the price of
one, and the FACT that the FILE lists every right to the OPTION. It is sent the time now,
where a FACT states it: which term of a BOOKING holds, and whether an OFFER has expired,
turns on it. Which DEADLINEs are still to come, and what cancelling costs now, is for the
COMPILER to say. Who uses which right in a plan is for the COMPILER to say, and the page
reads it from the report. The page is sent the BUDGETs of the FILE: the PERSONs who may
draw on each, the currencies it holds, and each cap on what the TRIP spends from it.

The page is sent the CAPABILITIES of the FILE as well: each PERSON of whom a FACT says that
they have the CAPABILITY or do not, each OPTION of which a FACT says what it requires of the
CAPABILITY, and the FACT that the FILE states every one of its OPTIONs that requires it.
Whether the PERSONs in an OPTION meet what it requires is for the COMPILER to say.

The page is sent the OBJECTs of the FILE: where each is when the TRIP starts, each OPTION of
which a FACT says whether it requires the OBJECT, each OPTION of which a FACT says whether it
refuses the OBJECT, each OPTION of which a FACT says that it hands the OBJECT over, keeps
it, carries it or leaves it alone, and the FACTs that the FILE states every OPTION of each
kind. Where an OBJECT is in a plan is for the COMPILER to say.

Each name is sent as the report shows it. A PERSON, a PLACE, an OPTION, a WAY, a WANT, a
CAPABILITY, a BUDGET or an OBJECT whose name another of its kind has comes with its id, and a
name that could be taken for something else comes in quotes. So the page tells two apart
where the report does, in the same words.
A page shows two names alike that a report in words does not: those that differ only in how
an accent is put on a letter, in how many spaces they hold, or in characters that a page
shows nothing for. Those come with their ids too.

A day is sent as the stretch of it in which the clocks run on without a change. So most days
are one stretch, from midnight to midnight. A day on which the clocks change is two, and each
says its offset from UTC. Each step says which part of it lies in which stretch, from when to
when by the clock. So the page works out no time for itself, and two moments that the clocks
show as one time of day are never drawn as one.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import cast

from agloe import report as reports
from agloe.answers import KINDS_OF_TERMS, Answer, Report
from agloe.file import (
    Booking,
    Cap,
    Choice,
    Complete,
    Counted,
    Counts,
    Duration,
    EachDay,
    End,
    File,
    FirstOf,
    GoingAhead,
    KnownFrom,
    Lock,
    Money,
    NeedsRight,
    Offer,
    PersonCap,
    Ranking,
    Spends,
    Split,
    Start,
    StartPreferred,
    TimeOfDay,
    TripEnd,
    TripStart,
    Unwritable,
    comes_twice,
    is_a_time_zone,
    local,
)
from agloe.names import seen_as
from agloe.names import to_show as _names

type Trip = dict[str, object]
type _Shape = Mapping[str, type | tuple[type, ...]]

MOST_DAYS = 62  # the most stretches of days that the page is sent: it is told where the TRIP ends
_A_DAY = 24 * 60 * 60  # seconds on the clock of a day
_AN_HOUR = 60 * 60
_AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_OFFSET = re.compile(r"UTC[+-][0-9]{1,2}(:[0-9]{2}(:[0-9]{2})?)?")
_NONE = type(None)
_NAMED: _Shape = {"id": str, "name": str}
# A DECISION about when the TRIP starts or ends whose time nobody knows yet, or whose time
# moves with the plan, in words.
_NOT_KNOWN: _Shape = {"record": str, "ends": bool, "says": str}
_TRIP: _Shape = {
    "zone": str,
    "zones_named": bool,
    "persons": list,
    "places": list,
    "starts_from": list,
    "itinerary": (bool, _NONE),
    "days": list,
    "until": (str, _NONE),
    "starts": (dict, _NONE),
    "ends": (dict, _NONE),
    "trip_not_known": list,
    "trip_moves": list,
    "steps": list,
    "wants": list,
    "replaced_wants": list,
    "options": list,
    "ways": list,
    "complete_travel": list,
    "rights": list,
    "budgets": list,
    "capabilities": list,
    "objects": list,
    "now": (dict, _NONE),
    "locks": list,
    "undone": list,
}
# A LOCK that holds, by its id: the OPTIONs it lists, its OPTION and the PERSONs that it
# names. A LOCK that lists several OPTIONs has the one that the report says it takes, or None.
_LOCK: _Shape = {"id": str, "option": (str, _NONE), "persons": list, "listed": list}
_NOW: _Shape = {"record": str, "at": str}
# A DECISION that is undone, with the one that undoes or replaces it and the reason, where one
# is stated.
# What it said is one of seven: a LOCK, a cap, a time at which the TRIP starts or ends, a
# ranking, a choice between two plans, or going ahead without a PERSON's input.
_UNDONE: _Shape = {
    "decision": str,
    "by": str,
    "replaces": bool,
    "why": (str, _NONE),
    "lock": (dict, _NONE),
    "cap": (dict, _NONE),
    "starts": (str, _NONE),
    "ends": (str, _NONE),
    "ranking": (dict, _NONE),
    "choice": (dict, _NONE),
    "going_ahead": (dict, _NONE),
}
_UNDONE_LOCK: _Shape = {"option": (str, _NONE), "persons": list, "listed": list}
_UNDONE_CAP: _Shape = {"budget": str, "limit": dict}
_UNDONE_RANKING: _Shape = {"person": str, "order": list}
_UNDONE_CHOICE: _Shape = {"person": str, "chose": dict, "over": dict}
_UNDONE_GOING_AHEAD: _Shape = {"person": str, "by": str, "at": str, "unranked": list}
# One plan of a choice, as the PERSON saw it, and what it delivered of one WANT.
_PLAN_SEEN: _Shape = {"options": list, "delivers": list}
_DELIVERED: _Shape = {"want": str, "degree": int}
_WAY: _Shape = {
    "id": str,
    "name": str,
    "from": str,
    "to": str,
    "both_ways": bool,
    "length": (dict, _NONE),
    "records": list,
}
_STARTS_FROM: _Shape = {"person": str, "place": str, "record": str}
_TRAVEL: _Shape = {
    "record": str,
    "from": (str, _NONE),
    "to": (str, _NONE),
    "earliest": (dict, _NONE),
    "latest": (dict, _NONE),
    "counted": dict,
}
# How the FACT counts each end of its span from another moment, in words, or None.
_SPAN_COUNTED: _Shape = {"earliest": (str, _NONE), "latest": (str, _NONE)}
_OPTION: _Shape = {
    "id": str,
    "name": str,
    "from": str,
    "to": str,
    "start": (dict, _NONE),
    "any_time": bool,
    "windows": list,
    "length": (dict, _NONE),
    "end": (dict, _NONE),
    "margin": (int, _NONE),
    "known_from": dict,
    "known_counted": dict,
    "start_counted": (str, _NONE),
    "windows_counted": list,
    "windows_again": list,
    "end_counted": (str, _NONE),
    "untimed": list,
    "tied": (dict, _NONE),
    "locked": list,
    "records": list,
}
# A window in which an OPTION can happen: its earliest start, its latest start and its latest
# end. Each is a time, or None where the window sets no such limit.
_WINDOW: _Shape = {"earliest": (dict, _NONE), "latest": (dict, _NONE), "ends_by": (dict, _NONE)}
# Which copy a window is of one that the FILE writes once and that repeats, from 0, how many
# copies there are, and how often it comes, in words.
_AGAIN: _Shape = {"copy": int, "copies": int, "every": str}
# How a FACT counts each time of a window from another moment, in words, or None.
_WINDOW_COUNTED: _Shape = {
    "earliest": (str, _NONE),
    "latest": (str, _NONE),
    "ends_by": (str, _NONE),
}
# A FACT about when an OPTION starts or ends that counts a time from a moment that nobody
# knows yet, with what it says in the words of a report.
_UNTIMED: _Shape = {"record": str, "says": str}
# A FACT whose time moves with the plan: whether it states when the OPTION ends, rather than
# when it starts, how it counts that time from the start or the end of another OPTION, and
# that OPTION.
_TIED: _Shape = {"record": str, "ends": bool, "counted": str, "of": str}
# What a FACT can say is first known at a time: when an OPTION starts, how long it takes, and
# how early people must be there.
_KNOWN_FROM: _Shape = {"start": (dict, _NONE), "duration": (dict, _NONE), "cutoff": (dict, _NONE)}
# How a FACT counts each of those times from another moment, in words, or None.
_KNOWN_COUNTED: _Shape = {"start": (str, _NONE), "duration": (str, _NONE), "cutoff": (str, _NONE)}
_LENGTH: _Shape = {
    "shortest": int,
    "longest": (int, _NONE),
    "contingent": bool,
    "controllable": bool,
}
_WANT: _Shape = {
    "id": str,
    "name": str,
    "musts": list,
    "must_nots": list,
    "likes": list,
    "dislikes": list,
    "indifferent": list,
    "ends_at": (str, _NONE),
    "at_most": (dict, _NONE),
    "at_least": (dict, _NONE),
    "starts": (dict, _NONE),
    "ends": (dict, _NONE),
    "shares_with": list,
    "together": (dict, _NONE),
    "spends": (dict, _NONE),
    "more": (dict, _NONE),
    "fewer": (dict, _NONE),
    "less_time": (dict, _NONE),
    "more_time": (dict, _NONE),
    "later": (dict, _NONE),
    "earlier": (dict, _NONE),
    "over_earlier": (dict, _NONE),
    "over_later": (dict, _NONE),
    "near": (dict, _NONE),
    "near_count": (dict, _NONE),
    "words": (str, _NONE),
    "each_day": (dict, _NONE),
    "complete": (str, _NONE),
    "options": list,
}
# What a WANT to spend less asks: a currency, the id of the WANT whose OPTIONs it counts the
# purchases of where it names one, and what is fine to spend and what is too much, or neither.
_SPENDS: _Shape = {
    "currency": str,
    "on": (str, _NONE),
    "fine": (dict, _NONE),
    "too_much": (dict, _NONE),
}
# What a WANT that counts asks, as the FILE writes it: more OPTIONs that SATISFY another WANT,
# by its id, with how many are fine and how many too few, or fewer of them, with how many are
# fine and how many too many. It names both counts or neither.
_MORE: _Shape = {
    "of": str,
    "fine": (int, _NONE),
    "too_few": (int, _NONE),
    "each_day": (dict, _NONE),
}
_FEWER: _Shape = {
    "of": str,
    "fine": (int, _NONE),
    "too_many": (int, _NONE),
    "each_day": (dict, _NONE),
}
# Or a number of them near a count: the best count, and how far either side of it is too far,
# where it names that.
_NEAR_COUNT: _Shape = {"of": str, "best": int, "give_or_take": (int, _NONE)}
# What a WANT for less time asks: the WANT whose OPTIONs it counts the time in, and how much
# time is fine and how much is too much, in seconds, or neither.
_LESS_TIME: _Shape = {
    "of": str,
    "fine": (int, _NONE),
    "too_much": (int, _NONE),
    "each_day": (dict, _NONE),
}
_MORE_TIME: _Shape = {
    "of": str,
    "fine": (int, _NONE),
    "too_little": (int, _NONE),
    "each_day": (dict, _NONE),
}
# What a preference about the time of day asks, as the FILE writes it: that the OPTIONs that
# SATISFY another WANT, by its id, start later, or are over later, with the time that is fine
# and the one that is too early, or start earlier, or are over earlier, with the time that is
# fine and the one that is too late, each a time of day on the clocks of a time zone. It names
# both times or neither.
_LATER: _Shape = {
    "of": str,
    "time_zone": str,
    "fine": (str, _NONE),
    "too_little": (str, _NONE),
}
_EARLIER: _Shape = {
    "of": str,
    "time_zone": str,
    "fine": (str, _NONE),
    "too_much": (str, _NONE),
}
# A preference for a time of day, give or take a length of time: the best time of day, as the
# FILE writes it, and how far either side of it is too far, in seconds, where it names that.
_NEAR: _Shape = {
    "of": str,
    "time_zone": str,
    "best": str,
    "give_or_take": (int, _NONE),
}

# What a limit from below asks: how many times at least, or how long in all, in seconds, with
# None for the other, and the id of the WANT that it counts, on the whole TRIP or on each day
# of the TRIP's stretch.
# What a WANT to be together asks: the ids of the PERSONs whom it names, and the id of the
# WANT whose OPTIONs it is about, or None for every OPTION.
_TOGETHER: _Shape = {"with": list, "of": (str, _NONE)}
_LIMIT_FROM_BELOW: _Shape = {
    "times": (int, _NONE),
    "duration": (int, _NONE),
    "of": str,
    "each_day": (dict, _NONE),
}
# The times of day that a WANT about the time of day states, as the FILE writes them, for the
# OPTIONs that SATISFY another WANT, by its id, and the first and the last date on which they
# can start. It states one of them or more. A WANT about when an OPTION is over states the same
# of when such OPTIONs are over: not before a time and by a time, from a date and by a date.
_STARTS: _Shape = {
    "of": str,
    "time_zone": str,
    "not_before": (str, _NONE),
    "not_after": (str, _NONE),
    "first_day": (str, _NONE),
    "last_day": (str, _NONE),
}
# The stretch of each day of a WANT for each day: from a time on the clock until another, by
# the clocks of a time zone.
_EACH_DAY: _Shape = {
    "from": str,
    "until": str,
    "time_zone": str,
    "first_day": (str, _NONE),
    "last_day": (str, _NONE),
}
# The limit that a WANT sets: at most so many OPTIONs that SATISFY another WANT, by its id, or
# at most so long in them, on the whole TRIP or within each day's stretch.
_LIMIT: _Shape = {
    "times": (int, _NONE),
    "duration": (int, _NONE),
    "of": str,
    "each_day": (dict, _NONE),
}
_CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
_LAST_MINUTE = 23 * 3600 + 59 * 60  # the last minute of a day on a clock, 23:59, in seconds
# The kinds of preference about an amount that a WANT can be, each with its own key: more or
# fewer OPTIONs that SATISFY another WANT, less time in them or more, their start later,
# earlier or near a time of day, their end earlier or later, or a number of them near a count.
_AMOUNTS = (
    "more",
    "fewer",
    "less_time",
    "more_time",
    "later",
    "earlier",
    "over_earlier",
    "over_later",
    "near",
    "near_count",
)
_MOST_TIMES = 999_999_999  # the most times that the format takes for a limit
_DELIVERY: _Shape = {"option": str, "name": str, "degree": int, "record": str}
_RIGHTS: _Shape = {
    "option": str,
    "name": str,
    "needs": (dict, _NONE),
    "bookings": list,
    "offers": list,
    "complete": (dict, _NONE),
}
_NEEDS: _Shape = {"needed": bool, "record": str}
_BOOKING: _Shape = {
    "id": str,
    "options": list,
    "covers": list,
    "objects": list,
    "names": dict,
    "paid": (list, _NONE),
    "terms": dict,
}
_BOOKED: _Shape = {"option": str, "name": str}
_TERMS: _Shape = {"cancelling": list, "changing": list}
_TERM: _Shape = {"since": (str, _NONE), "costs": (list, _NONE), "refused": bool}
_PAID: _Shape = {
    "amount": (str, _NONE),
    "currency": (str, _NONE),
    "budget": (str, _NONE),
    "by": (str, _NONE),
    "outside_budgets": bool,
    "due": (str, _NONE),
}
_BUDGET: _Shape = {
    "id": str,
    "name": str,
    "persons": list,
    "objects": list,
    "names": dict,
    "currencies": list,
    "caps": list,
}
_CAP: _Shape = {"id": str, "limit": dict}
_OFFER: _Shape = {
    "id": str,
    "options": list,
    "places": int,
    "holds": int,
    "price": (dict, _NONE),
    "objects": list,
    "names": dict,
    "until": (str, _NONE),
    "expired": (bool, _NONE),
    "opens": (str, _NONE),
}
_MONEY: _Shape = {"amount": str, "currency": str}
_ALL_RIGHTS: _Shape = {"record": str, "offers": list}
_AMOUNT = re.compile(r"[0-9]+(\.[0-9]+)?")  # an amount of money, as a FILE writes one
_OBJECT: _Shape = {
    "id": str,
    "name": str,
    "starts": (dict, _NONE),
    "requires": list,
    "refuses": list,
    "requires_complete": (str, _NONE),
    "transfers": list,
    "transfers_complete": (str, _NONE),
    "rights": list,
    "rights_complete": (str, _NONE),
    "rights_closed": list,
}
_OBJECT_CLOSED: _Shape = {
    "option": str,
    "name": str,
    "record": str,
    "called": str,
    "offers": list,
}
_OBJECT_STARTS: _Shape = {"person": (str, _NONE), "place": (str, _NONE), "record": str}
_OBJECT_NEED: _Shape = {"option": str, "name": str, "needed": bool, "record": str}
_OBJECT_REFUSAL: _Shape = {"option": str, "name": str, "refused": bool, "record": str}
_TRANSFER: _Shape = {"option": str, "name": str, "does": str, "record": str}
# What an OPTION does with an OBJECT.
_DOES = frozenset({"hands_over", "keeps", "carries", "nothing"})
_CAPABILITY: _Shape = {
    "id": str,
    "name": str,
    "has": list,
    "complete": (str, _NONE),
    "options": list,
}
_ABILITY: _Shape = {"person": str, "has": bool, "record": str}
_REQUIREMENT: _Shape = {"option": str, "name": str, "of": str, "record": str}
_OF = frozenset({"none", "one", "each"})  # of whom an OPTION requires a CAPABILITY
_DAY: _Shape = {"date": str, "offset": (str, _NONE), "opens": int, "closes": int}
_TIME: _Shape = {"at": str, "offset": (str, _NONE)}
# A time on the clocks of the zone that it names, where the report names the zone of each time.
_ZONED: _Shape = {**_TIME, "zone": str}
# When a step happens on its own clocks: its start, and its end where it has one.
_OWN: _Shape = {"start": dict, "end": (dict, _NONE)}
_BOUND: _Shape = {**_TIME, "day": (int, _NONE), "second": (int, _NONE), "record": str}
_STEP: _Shape = {
    "option": (str, _NONE),
    "way": (str, _NONE),
    "name": (str, _NONE),
    "from": str,
    "to": str,
    "persons": list,
    "locked": list,
    "start": (dict, _NONE),
    "end": (dict, _NONE),
    "latest": (dict, _NONE),
    "arrive_by": (dict, _NONE),
    "at_arrival": (str, _NONE),
    "own": (dict, _NONE),
    "parts": list,
    "windows": list,
    "records": list,
}
# A window in which a step with no fixed start can happen, as the calendar draws it: from its
# earliest start to its latest end, or to its latest start where it states no end.
_DRAWN_WINDOW: _Shape = {"from": dict, "to": dict, "ends": bool, "parts": list}
_PART: _Shape = {"day": int, "from": int, "to": int, "begins": bool, "ends": bool}


@dataclass(frozen=True)
class _Step:
    """One step to draw: an OPTION, or a WAY that PERSONs take. A WAY may have no id.

    ``start`` is None for an OPTION that the FILE gives no fixed start. ``end`` is None where nobody
    knows how long the step takes. ``latest`` is when the step ends if it takes the longest
    that the FILE says it can, where that is later than ``end``.
    """

    option: str | None
    way: str | None
    origin: str
    destination: str
    persons: tuple[str, ...]
    start: int | None
    end: int | None
    latest: int | None
    zones: tuple[str, str] | None = None


@dataclass(frozen=True)
class _Day:
    """A stretch of one day in which the clocks of the FILE's time zone run on without a change.

    It runs from ``start`` up to ``end``, which is the first moment of the next stretch. At
    ``start`` the clocks show ``opens`` seconds into the day. ``offset`` is how far they are
    ahead of UTC. ``changes`` says that the clocks change as the stretch starts or as it ends.
    """

    date: date
    offset: timedelta
    start: int
    end: int
    opens: int
    changes: bool


def shown(file: File, report: Report | None = None) -> Trip | None:
    """The TRIP as a page draws it, from the FILE and from the COMPILER's report on it.

    With no report, it is the TRIP as the FILE alone gives it: the COMPILER has not reported
    yet. Its steps are then the OPTIONs that a LOCK names, and it says that it has no report.

    None where the TRIP holds a time outside the years 0001 to 9999: such a time cannot be
    written, so there is nothing true to draw.
    """
    planned = report is not None and report.answer is Answer.FEASIBLE
    steps = (
        _in_the_itinerary(file, report)
        if report is not None and planned
        else _named_by_a_lock(file)
    )
    names = _names((*file.options, *file.ways))
    people, sites = _names(file.persons, "and"), _names(file.places)
    # Each LOCK that lists OPTIONs locks the one that the report says it takes.
    taken = file.taking(dict(report.firsts)) if report is not None else file
    locked: dict[str, set[str]] = {}
    for lock in taken.locks:
        locked.setdefault(lock.option, set()).update(lock.persons)
    taken_by = {lock.id: lock.option for lock in taken.locks}
    # When the TRIP starts and ends, where the FILE says so and the time is known.
    starts, ends = file.trip_opens(), file.trip_closes()
    starts_by, ends_by = file.trip_start(), file.trip_end()
    # The FACTs and DECISIONs that name each OPTION or WAY, in the FILE's order.
    about: dict[str, list[str]] = {}
    for record in (*file.facts_read, *file.decisions):
        named: object = getattr(record, "option", None)
        if isinstance(named, str):
            about.setdefault(named, []).append(record.id)
        if isinstance(record, Booking | Offer | FirstOf):
            # A BOOKING, an OFFER or a LOCK that lists OPTIONs names each of its OPTIONs.
            for option in record.options:
                about.setdefault(option, []).append(record.id)
    # Every time that the page is sent, and every moment that its days have to hold.
    times = [
        moment
        for step in steps
        for moment in (step.start, step.end, step.latest)
        if moment is not None
    ]
    times += [bound for bound in (starts, ends) if bound is not None]
    # The time that the FILE gives for an OPTION is sent too, whether or not it is a step:
    # the start that it states or that follows from a fixed end, and that end.
    stated = {option.id: file.start_given(option.id) for option in file.options}
    times += [moment for start in stated.values() if start is not None for moment in start.times()]
    times += [end.at for option in file.options if (end := file.end(option.id)) is not None]
    # So are the two ends of each span in which the FILE lists every way of some travel.
    listed = [fact for fact in file.facts if isinstance(fact, Complete)]
    times += [
        moment for fact in listed for moment in (fact.earliest, fact.latest) if moment is not None
    ]
    # And each time at which something about an OPTION can first be known.
    times += [fact.at for fact in file.facts if isinstance(fact, KnownFrom) and fact.at is not None]
    held = [
        moment
        for step in steps
        if step.start is not None
        for moment in _first_and_last(step.start, step.end)
    ]
    # The calendar draws the windows of each step that has no fixed start, before a plan.
    spans = {step.option: _windows(file, step) for step in steps}
    held += [
        moment
        for drawn in spans.values()
        for start, end, _ in drawn
        for moment in _first_and_last(start, end)
    ]
    held += [] if starts is None else [starts]
    # A TRIP that takes any time ends as its last moment does. One that ends as a day starts
    # does not reach that day. Where the FILE says when the TRIP starts, that says whether it
    # takes any time. Where it does not, anything before its end does.
    closes = ends is not None and (
        any(moment < ends for moment in held) if starts is None else ends > starts
    )
    held += [] if ends is None else [ends - 1 if closes else ends]
    try:
        days, until = _days(file, held)
        # Each time gives its offset where the report's do, where these are not at one, and
        # where the clocks show one of them twice: only its offset says which of the two it is.
        clock = None if report is None else reports.clock_for(file, report)
        offsets = (
            (clock is not None and clock.offsets)
            or len({local(moment, file.zone).utcoffset() for moment in times}) > 1
            or any(_comes_twice(file, moment) for moment in times)
        )

        def time(moment: int | None) -> Trip | None:
            return None if moment is None else _time(file, moment, offsets)

        # Where the report shows times on the clocks of more than one zone, each time names
        # its zone, and a time that a record states is on the clocks it writes it on, as in
        # the report. The calendar still lays every step out on the clocks of the TRIP.
        named = clock is not None and clock.labels

        def time_of(record: str | None) -> Callable[[int | None], Trip | None]:
            """How the times that a record states are sent."""
            if clock is None or not named:
                return time
            own = clock.of(record) if record is not None else clock
            return lambda moment: None if moment is None else _on_clocks(own, moment)

        active = {} if report is None else reports.at_arrival(taken, report.itinerary)

        def at_arrival(step: _Step) -> str | None:
            if clock is None or step.zones is None or step.start is None:
                return None
            if step.option is None or step.option not in active:
                return None
            return reports.during_arrival(
                taken, clock.on(step.zones[0]), step.start, active[step.option]
            )

        def arrive_by(step: _Step) -> Trip | None:
            """The time to be at the starting PLACE for this start in the ITINERARY."""
            if clock is None or step.zones is None or step.start is None:
                return None
            moment = reports.arrive_by(taken, step.option, step.persons, step.start)
            if moment is None:
                return None
            zone = step.zones[0]
            try:
                if named or zone != file.zone:
                    return _on_clocks(clock.on(zone), moment)
                return _time(file, moment, offsets or _comes_twice(file, moment))
            except Unwritable:
                # The cutoff can precede year 1 even when the start is drawable.
                return None

        def own(step: _Step) -> Trip | None:
            """When a step happens on the clocks on which it starts and ends, where the report
            names the zone of each time."""
            if clock is None or not named or step.zones is None or step.start is None:
                return None
            starts, ends = step.zones
            return {
                "start": _on_clocks(clock.on(starts), step.start),
                "end": None if step.end is None else _on_clocks(clock.on(ends), step.end),
            }

        return {
            "zone": file.zone,
            "zones_named": named,
            "persons": [{"id": each.id, "name": people[each.id]} for each in file.persons],
            "places": [{"id": each.id, "name": sites[each.id]} for each in file.places],
            # Each FACT about where a PERSON starts from, in the FILE's order of PERSONs.
            "starts_from": [
                {"person": fact.person, "place": fact.place, "record": fact.id}
                for fact in (file.starts_from(each.id) for each in file.persons)
                if fact is not None
            ],
            # Yes where the steps are the ITINERARY of the report, no where the report shows
            # none, and nothing where there is no report yet.
            "itinerary": None if report is None else planned,
            "days": [
                {
                    "date": day.date.isoformat(),
                    # A stretch with a change of the clocks at one end says its offset.
                    "offset": reports.offset_from_utc(day.offset) if day.changes else None,
                    "opens": day.opens,
                    "closes": day.opens + (day.end - day.start),
                }
                for day in days
            ],
            "until": None if until is None else until.isoformat(),
            "starts": None
            if starts is None or starts_by is None
            else {**_bound(file, starts, days, False, offsets), "record": starts_by.id},
            "ends": None
            if ends is None or ends_by is None
            else {**_bound(file, ends, days, closes, offsets), "record": ends_by.id},
            # Each DECISION about when the TRIP starts or ends that counts it from a moment
            # that nobody knows yet, with what it says, as the report says it.
            "trip_not_known": [
                {
                    "record": each.id,
                    "ends": isinstance(each, TripEnd),
                    "says": reports.record_in_words(file, each.id),
                }
                for each in file.trip_not_known()
            ],
            # Each one whose time moves with the plan, as the report says it.
            "trip_moves": [
                {
                    "record": each.id,
                    "ends": isinstance(each, TripEnd),
                    "says": reports.record_in_words(file, each.id),
                }
                for each in file.trip_moves()
            ],
            "steps": [
                {
                    "option": step.option,
                    "way": step.way,
                    "name": names.get(step.option or step.way or ""),
                    "from": step.origin,
                    "to": step.destination,
                    # The PERSONs come in the order of the FILE, as they do in the report.
                    "persons": [each.id for each in file.persons if each.id in step.persons],
                    "locked": [
                        each.id
                        for each in file.persons
                        if each.id in step.persons and each.id in locked.get(step.option or "", ())
                    ],
                    "start": time(step.start),
                    "end": time(step.end),
                    "latest": time(step.latest),
                    "arrive_by": arrive_by(step),
                    "at_arrival": at_arrival(step),
                    "own": own(step),
                    "parts": _parts(step, days),
                    "windows": [
                        {
                            "from": time(start),
                            "to": time(end),
                            "ends": ends,
                            "parts": _parts(_Step(None, None, "", "", (), start, end, None), days),
                        }
                        for start, end, ends in spans[step.option]
                    ],
                    "records": about.get(step.option or step.way or "", []),
                }
                for step in steps
            ],
            "wants": _wants(file, names),
            # The WANTs that another replaces, in the FILE's order: the page reads the FILE
            # without them, and an undone DECISION can still name them.
            "replaced_wants": [each.want.id for each in file.replaced],
            "options": [
                {
                    "id": option.id,
                    "name": names[option.id],
                    "from": option.origin,
                    "to": option.destination,
                    **_said_of(file, option.id, stated[option.id], time_of),
                    "locked": [
                        each.id for each in file.persons if each.id in locked.get(option.id, ())
                    ],
                    "records": about.get(option.id, []),
                }
                for option in file.options
            ],
            "ways": [
                {
                    "id": way.id,
                    "name": names[way.id],
                    "from": way.origin,
                    "to": way.destination,
                    "both_ways": way.both_ways,
                    "length": _length(file.duration(way.id)),
                    "records": about.get(way.id, []),
                }
                for way in file.ways
            ],
            # Each FACT that the FILE lists every OPTION and WAY that goes straight from one
            # PLACE to another and leaves within a span of time. A PLACE that the FACT leaves
            # out stands for every PLACE.
            "complete_travel": [
                {
                    "record": fact.id,
                    "from": fact.origin,
                    "to": fact.destination,
                    # Each end, or None where it moves with the plan.
                    "earliest": time(fact.earliest),
                    "latest": time(fact.latest),
                    # How the FACT counts each end from another moment, in words, or None.
                    "counted": {
                        end: _counted(file, counts, fact.id)
                        for end, counts in zip(("earliest", "latest"), fact.counted, strict=True)
                    },
                }
                for fact in listed
            ],
            "rights": _rights(file, names),
            "budgets": _budgets(file),
            "capabilities": _capabilities(file, names),
            "objects": _objects(file, names),
            # The time now, where a FACT states it, in the words of a report and with its
            # offset from UTC. It says which OFFERs have expired and which terms hold.
            "now": _now(file),
            # Each LOCK that holds, in the FILE's order of DECISIONs, by its id: a person
            # can take back one LOCK, and not a PERSON's part in an OPTION.
            "locks": [
                {
                    "id": lock.id,
                    "option": taken_by.get(lock.id),
                    "persons": [each.id for each in file.persons if each.id in lock.persons],
                    "listed": [lock.option] if isinstance(lock, Lock) else list(lock.options),
                }
                for lock in file.decisions
                if isinstance(lock, Lock | FirstOf)
            ],
            # Each DECISION that is undone, in the FILE's order of the DECISIONs that undo.
            # The report reads the FILE without them, and so does everything above.
            "undone": _undone(file),
        }
    except Unwritable:
        return None


def _said_of(
    file: File,
    option: str,
    stated: Start | None,
    time_of: Callable[[str | None], Callable[[int | None], Trip | None]],
) -> Trip:
    """What the FILE says of when an OPTION starts, how long it takes, and how early to be there.

    ``start`` is the time that the FILE states. ``any_time`` says that the FILE lets it start
    at any time, which is not a time. ``windows`` holds the windows that the FILE states for
    it, each with its earliest start, its latest start and its latest end, or None for one
    that it leaves out. With none of the three, the FILE does not say when it starts.
    ``length`` is how long it takes. ``end`` is the fixed end that the FILE states. With a
    fixed end, the start or the length can follow from it and the other: then ``stated``
    and ``length`` are as the reader of the format works them out, and the FACT about the
    end states them. ``margin`` is how many seconds before its start people
    must be there. Each is None where the FILE is silent. ``known_from`` holds, for each of
    the three, the first time at which anybody can know it, where a FACT states that time.
    """
    margin = file.cutoff(option)
    end = file.end(option)
    known = {what: file.known_from(option, what) for what in ("start", "duration", "cutoff")}
    # Each time is on the clocks of the FACT that states it, where the report says so.
    time = time_of(None if stated is None else stated.id)
    return {
        "start": time(None if stated is None else stated.at),
        "any_time": stated is not None and stated.at is None and not stated.windows,
        "windows": [
            {
                "earliest": time(each.earliest),
                "latest": time(each.latest),
                "ends_by": time(each.ends_by),
            }
            for each in (() if stated is None else stated.windows)
        ],
        "length": _length(file.duration_given(option)),
        "end": time_of(None if end is None else end.id)(None if end is None else end.at),
        "margin": None if margin is None else margin.margin,
        "known_from": {
            what: time_of(None if fact is None else fact.id)(None if fact is None else fact.at)
            for what, fact in known.items()
        },
        # How a FACT counts that time from another moment, in words: "1 day before Skydeck
        # visit starts". Where nobody knows the moment yet, the time above is None.
        "known_counted": {
            what: None if fact is None else _counted(file, fact.counted, fact.id)
            for what, fact in known.items()
        },
        # How the FILE counts the fixed start, each time of each window and the fixed end
        # from another moment, in words, or None where it states the time itself.
        "start_counted": None if stated is None else _counted(file, stated.counted, stated.id),
        "windows_counted": [
            {
                limit: _counted(file, counts, option)
                for limit, counts in zip(
                    ("earliest", "latest", "ends_by"), each.counted, strict=True
                )
            }
            for each in (() if stated is None else stated.windows)
        ],
        # Where the FILE writes a window once and it repeats, each copy says which it is,
        # and how often the window comes again, in the report's words. None for the others.
        "windows_again": [
            None
            if each.run is None
            else {
                "copy": each.run.copy,
                "copies": each.run.copies,
                "every": reports.every_in_words(each.run.every),
            }
            for each in (() if stated is None else stated.windows)
        ],
        "end_counted": None if end is None else _counted(file, end.counted, end.id),
        # Each FACT about when the OPTION starts or ends that counts a time from a moment that
        # nobody knows yet, in the FILE's order, with what it says. The page reads the FILE
        # without it, as the report does.
        "untimed": [
            {"record": each.fact.id, "says": reports.untimed_in_words(file, each)}
            for each in file.untimed
            if isinstance(each.fact, (Start, End)) and each.fact.option == option
        ],
        # The FACT that ties when the OPTION starts to when another starts, where one does:
        # each plan gives that time.
        "tied": next(
            (
                {
                    "record": each.fact.id,
                    "ends": isinstance(each.fact, End),
                    "counted": _counted(file, each.fact.counted, each.fact.id),
                    "of": each.to,
                }
                for each in file.tied
                if each.option == option
            ),
            None,
        ),
    }


def _counted(file: File, counts: Counted | None, record: str) -> str | None:
    """How the FILE counts a time from another moment, in words: "2 h before Flight home
    starts". None where it states the time itself."""
    return None if counts is None else reports.counted_in_words(file, counts, record)[0]


def _length(stated: Duration | None) -> Trip | None:
    """How long an OPTION or a WAY takes, as the FILE states it, or None where it does not.

    In seconds, from the shortest to the longest. It is ``contingent`` where the FILE states it
    as a range in which the world decides, and ``controllable`` where the planners choose in
    the range. Such a range can leave an end out: then the shortest is 0, or the longest is
    None.
    """
    if stated is None:
        return None
    return {
        "shortest": stated.shortest,
        "longest": stated.longest,
        "contingent": stated.contingent,
        "controllable": stated.controllable,
    }


def _wants(file: File, names: Mapping[str, str]) -> list[Trip]:
    """The WANTs of the FILE, in its order, each with what the FILE says of it.

    ``options`` holds each OPTION that a FACT says SATISFIES the WANT or does not, in the FILE's
    order of OPTIONs, with the FACT. A DEGREE OF SATISFACTION of zero says that the OPTION does not.
    ``complete`` is the FACT that the FILE states every OPTION that SATISFIES the WANT, where it
    holds one. ``at_most`` is the limit that the WANT sets, where it sets one: how many times at
    most, or how long in all, in seconds, with None for the other, the id of the WANT that it
    counts, and for a limit for each day its stretch of each day, as ``each_day`` is.
    ``at_least`` is the limit from below that the WANT sets, where it sets one: how many times at
    least, or how long in all, in seconds, with None for the other, the id of the WANT that it
    counts, and for a limit for each day its stretch of each day, as ``each_day`` is. ``starts``
    is what a WANT about when an OPTION
    starts asks, where it is one: the id of the WANT whose OPTIONs it counts, its time zone, and its
    earliest and latest times of day as the FILE writes them, where it states them. ``ends`` is what
    a WANT about when an OPTION is over asks: the same, with the one time of day that it states.
    ``shares_with`` holds the PERSONs whom a WANT to share names, in the FILE's order.
    ``together`` is what a WANT to be together asks, where it is one: the PERSONs whom it names,
    in the FILE's order, and the id of the WANT whose OPTIONs it is about, or None for every
    OPTION. ``spends`` is
    what a WANT to spend less asks, where it is one: its currency, the WANT whose OPTIONs it counts
    the purchases of, where it names one, and what is fine to spend and what is too much, each as
    the report writes an amount. ``more`` and ``fewer`` are what a WANT that counts asks, as the
    FILE writes it: the WANT whose OPTIONs it counts, how many are fine, and how many are too few,
    or too many. ``words`` are the words of a WANT in words only, where it is one. ``likes`` and
    ``dislikes`` hold the PERSONs for whom the WANT is a like or a dislike, and ``indifferent``
    those who said that they do not mind it: its holders at 0. ``each_day`` is the stretch of each
    day of a WANT for each day, as the FILE writes it.
    """
    wants: list[Trip] = []
    called = _names(file.wants)
    for want in file.wants:
        complete = file.complete_for(want.id)
        stated = [(option, file.satisfies(option.id, want.id)) for option in file.options]
        timing = want.time_of_day
        preferred = want.starts_preferred
        wants.append(
            {
                "id": want.id,
                "name": called[want.id],
                # The PERSONs come in the order of the FILE.
                "musts": [each.id for each in file.persons if each.id in want.musts],
                "must_nots": [each.id for each in file.persons if each.id in want.must_nots],
                "likes": [each.id for each in file.persons if each.id in want.likes],
                "dislikes": [each.id for each in file.persons if each.id in want.dislikes],
                # The holders at 0: those who said that they do not mind.
                "indifferent": [each.id for each in file.persons if each.id in want.indifferent],
                "ends_at": want.ends_at,
                "at_most": None
                if want.at_most is None
                else {
                    "times": want.at_most.times,
                    "duration": want.at_most.seconds,
                    "of": want.at_most.of,
                    "each_day": None
                    if want.at_most.stretch is None
                    else _each_day(want.at_most.stretch),
                },
                "at_least": None
                if want.at_least is None
                else {
                    "times": want.at_least.times,
                    "duration": want.at_least.seconds,
                    "of": want.at_least.of,
                    "each_day": None
                    if want.at_least.stretch is None
                    else _each_day(want.at_least.stretch),
                },
                "starts": None if timing is None or timing.ends else _starts(timing),
                "ends": None if timing is None or not timing.ends else _starts(timing),
                "shares_with": [each.id for each in file.persons if each.id in want.shares_with],
                "together": None
                if want.together is None
                else {
                    "with": [each.id for each in file.persons if each.id in want.together.persons],
                    "of": want.together.of,
                },
                "spends": None
                if want.spends is None
                else {
                    "currency": want.spends.currency,
                    "on": want.spends.on,
                    "fine": None
                    if want.spends.fine is None
                    else _spent(want.spends.fine, want.spends),
                    "too_much": None
                    if want.spends.too_much is None
                    else _spent(want.spends.too_much, want.spends),
                },
                "more": None
                if want.counts is None or want.counts.more is not True or want.counts.time
                else {
                    "of": want.counts.of,
                    "fine": want.counts.fine,
                    "too_few": want.counts.too,
                    "each_day": _each_day_of(want.counts),
                },
                "fewer": None
                if want.counts is None or want.counts.more is not False or want.counts.time
                else {
                    "of": want.counts.of,
                    "fine": want.counts.fine,
                    "too_many": want.counts.too,
                    "each_day": _each_day_of(want.counts),
                },
                "less_time": None
                if want.counts is None or not want.counts.time or want.counts.more
                else {
                    "of": want.counts.of,
                    "fine": want.counts.fine,
                    "too_much": want.counts.too,
                    "each_day": _each_day_of(want.counts),
                },
                "more_time": None
                if want.counts is None or not want.counts.time or not want.counts.more
                else {
                    "of": want.counts.of,
                    "fine": want.counts.fine,
                    "too_little": want.counts.too,
                    "each_day": _each_day_of(want.counts),
                },
                "later": None
                if preferred is None or preferred.later is not True or preferred.ends
                else _prefers(preferred),
                "earlier": None
                if preferred is None or preferred.later is not False or preferred.ends
                else _prefers(preferred),
                "over_earlier": None
                if preferred is None or not preferred.ends or preferred.later
                else _prefers(preferred),
                "over_later": None
                if preferred is None or not preferred.ends or not preferred.later
                else _prefers(preferred),
                "near": None
                if preferred is None or preferred.later is not None
                else _near(preferred),
                "near_count": None
                if want.counts is None or want.counts.more is not None
                else {
                    "of": want.counts.of,
                    "best": want.counts.fine,
                    "give_or_take": want.counts.spread,
                },
                "words": want.words,
                "each_day": None if want.each_day is None else _each_day(want.each_day),
                "complete": None if complete is None else complete.id,
                "options": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "degree": fact.degree,
                        "record": fact.id,
                    }
                    for option, fact in stated
                    if fact is not None
                ],
            }
        )
    return wants


def _clock(seconds: int) -> str:
    """A time of day as the FILE writes it: 15:00."""
    return f"{seconds // 3600:02}:{seconds % 3600 // 60:02}"


def _each_day_of(counts: Counts) -> Trip | None:
    """The stretch of a WANT that counts for each day, as ``_each_day`` sends it, or None for
    one for the whole TRIP."""
    return None if counts.stretch is None else _each_day(counts.stretch)


def _each_day(each: EachDay) -> Trip:
    """The stretch of each day of a WANT for each day or of a limit for each day, as the FILE
    writes it, with the first and the last of its days as dates where it names them."""
    return {
        "from": _clock(each.starts),
        "until": _clock(each.ends),
        "time_zone": each.zone,
        **{
            end: None if day is None else date.fromordinal(day).isoformat()
            for end, day in (("first_day", each.first), ("last_day", each.last))
        },
    }


def _prefers(preferred: StartPreferred) -> Trip:
    """A preference about the time of day, as the FILE writes it: the WANT whose OPTIONs it
    counts, the time zone, and the time that is fine and the one that is too early or too
    late, where it names them."""
    fine, too = (None if each is None else _clock(each) for each in (preferred.fine, preferred.too))
    return {
        "of": preferred.of,
        "time_zone": preferred.zone,
        "fine": fine,
        "too_little" if preferred.later else "too_much": too,
    }


def _near(preferred: StartPreferred) -> Trip:
    """A preference for a time of day, give or take a length of time, as the page is sent it:
    the WANT whose OPTIONs it counts, the time zone, the best time as the FILE writes it, and
    how far either side of it is too far, in seconds, where it names that."""
    if preferred.fine is None:
        raise ValueError("a preference for a time of day names its best time")
    return {
        "of": preferred.of,
        "time_zone": preferred.zone,
        "best": _clock(preferred.fine),
        "give_or_take": preferred.spread,
    }


def _starts(timing: TimeOfDay) -> Trip:
    """What a WANT about when an OPTION starts asks, as the page is sent it, or about when it
    is over."""
    earliest, latest = timing.earliest, timing.latest
    return {
        "of": timing.of,
        "time_zone": timing.zone,
        "not_before": None if earliest is None else _clock(earliest),
        "not_after": None if latest is None else _clock(latest),
        # The first and the last date on which such an OPTION can start, where it names them.
        **{
            end: None if day is None else date.fromordinal(day).isoformat()
            for end, day in (("first_day", timing.first), ("last_day", timing.last))
        },
    }


def _rights(file: File, names: Mapping[str, str]) -> list[Trip]:
    """What the FILE says of the rights to its OPTIONs, in its order of OPTIONs.

    One for each OPTION of which the FILE says anything about rights, or that a FACT says
    needs a right for an OBJECT. ``needs`` is the FACT
    about whether a PERSON needs a right to take part. ``bookings`` holds each BOOKING for the
    OPTION with the PERSONs it covers, and ``offers`` each OFFER with its places and the price
    of one place, each in the FILE's order. A BOOKING or an OFFER for several OPTIONs is under
    each of them, the same each time, and names them all. ``complete`` is the FACT that the
    FILE lists every right to the OPTION, with the OFFERs that it names. Each is None, or
    empty, where the FILE is silent.

    A BOOKING covers PERSONs and OBJECTs, and the report names them in one list. So each
    BOOKING comes with the name to show for each of them (``names``): no PERSON and no
    OBJECT of the FILE shows the same name as another there.

    An OFFER has places for PERSONs, or for the OBJECTs it names (``objects``, in the
    FILE's order). The report says that a place covers one or another of them, so each
    comes with the name to show in such a list (``names``). A place for PERSONs can hold
    several of them (``holds``), who share it.
    """
    needs = {fact.option: fact for fact in file.facts if isinstance(fact, NeedsRight)}
    holders = _names([*file.persons, *file.objects], "and")
    # The names of OPTIONs in a list that "and" joins: those of a BOOKING.
    listed = _names((*file.options, *file.ways), "and")
    either = _names([*file.persons, *file.objects], "or")
    # Times in the words of a report, with their offsets from UTC.
    clock = reports.Clock(file.zone, True)
    rights: list[Trip] = []
    for option in file.options:
        need, complete = needs.get(option.id), file.rights_complete(option.id)
        bookings = file.bookings(option.id)
        # Every OFFER that the FILE states: one that has expired is drawn too, and says so.
        offers = file.offers_stated(option.id)
        # An OPTION that needs a right for an OBJECT has rights to show too.
        ticketed = any(
            file.needs_right_for(option.id, thing.id) is True
            or file.rights_complete_for(option.id, thing.id) is not None
            for thing in file.objects
        )
        if need is None and complete is None and not bookings and not offers and not ticketed:
            continue
        rights.append(
            {
                "option": option.id,
                "name": names[option.id],
                "needs": None if need is None else {"needed": need.needed, "record": need.id},
                "bookings": [
                    {
                        "id": booking.id,
                        # Its OPTIONs in the order of the FILE, as the report names them, each
                        # with its name in such a list: this one, or several bought together.
                        "options": [
                            {"option": each.id, "name": listed[each.id]}
                            for each in file.options
                            if each.id in booking.options
                        ],
                        # The PERSONs come in the order of the FILE, as they do in the report.
                        "covers": [each.id for each in file.persons if each.id in booking.covers],
                        # The OBJECTs it covers, in the order of the FILE.
                        "objects": [each.id for each in file.objects if each.id in booking.objects],
                        "names": {
                            each: holders[each] for each in (*booking.covers, *booking.objects)
                        },
                        # Each of its payments, in the order of the FILE, with the BUDGET that
                        # the money came from and the PERSON who paid, where it names them,
                        # and whether the money came from none of the FILE's BUDGETs. The
                        # amount and its currency are None where the FILE does not state
                        # them. ``due`` is when a payment that is still to pay is due, in the
                        # words of a report, and None where it is paid already. None: the
                        # BOOKING states no payment.
                        "paid": None
                        if booking.paid is None
                        else [
                            {
                                **(
                                    {"amount": None, "currency": None}
                                    if part.money is None
                                    else _money(part.money)
                                ),
                                "budget": part.budget,
                                "by": part.by,
                                "outside_budgets": part.outside,
                                "due": reports.payment_due(file, clock, booking, part),
                            }
                            for part in booking.paid
                        ],
                        # Its terms for cancelling and for changing, each kind in the order
                        # of time. A term holds from ``since``, in the words of a report and
                        # with its offset from UTC, and with how the FILE states it where it
                        # counts from another moment, or that nobody knows it yet. None: from
                        # when the BOOKING was made.
                        # ``costs`` is what cancelling costs while it holds, or the fee for a
                        # change: one amount for each currency. Empty: nothing. None: the
                        # FILE does not say. ``refused``: the seller accepts none.
                        "terms": {
                            kind: [
                                {
                                    "since": None
                                    if term.from_purchase
                                    else reports.term_starts(file, clock, term, booking),
                                    "costs": None
                                    if term.costs is None
                                    else [_money(each) for each in term.costs],
                                    "refused": term.refused,
                                }
                                for term in booking.terms(kind)
                            ]
                            for kind in KINDS_OF_TERMS
                        },
                    }
                    for booking in bookings
                ],
                "offers": [
                    {
                        "id": offer.id,
                        # Its OPTIONs in the order of the FILE, as the report names them, each
                        # with its name in such a list: this one, or several sold together.
                        "options": [
                            {"option": each.id, "name": listed[each.id]}
                            for each in file.options
                            if each.id in offer.options
                        ],
                        "places": offer.places,
                        # How many PERSONs one place holds: several can share a place.
                        "holds": offer.holds,
                        "price": None if offer.price is None else _money(offer.price),
                        "objects": [each.id for each in file.objects if each.id in offer.objects],
                        "names": {each: either[each] for each in offer.objects},
                        # Until when its places can be bought, in the words of a report and
                        # with its offset from UTC: the card names no time zone. Where the
                        # FILE counts it from another moment, the words say so, or that
                        # nobody knows it yet. Then whether that time has passed by the time
                        # now that the FILE states. None: nobody knows, because the FILE
                        # states no time now.
                        "until": None
                        if offer.expires is None and offer.expires_counted is None
                        else reports.as_stated(
                            file, clock, offer.expires, offer.expires_counted, offer
                        ),
                        "expired": None
                        if (offer.expires is not None or offer.expires_counted is not None)
                        and file.now() is None
                        and offer.id not in file.expired
                        else offer.id in file.expired,
                        # From when its places can be bought, in the same words, where that
                        # is after the time now, nobody knows the time now, or nobody knows
                        # yet when it is. None: they can be bought already.
                        "opens": None
                        if (offer.opens is None and offer.opens_counted is None)
                        or offer.id in file.expired
                        or (
                            offer.opens is not None
                            and (now := file.now()) is not None
                            and offer.opens <= now.at
                        )
                        else reports.as_stated(
                            file, clock, offer.opens, offer.opens_counted, offer
                        ),
                    }
                    for offer in offers
                ],
                "complete": None
                if complete is None
                else {"record": complete.id, "offers": list(complete.offers)},
            }
        )
    return rights


def _objects(file: File, names: Mapping[str, str]) -> list[Trip]:
    """The OBJECTs of the FILE, in its order, each with what the FILE says of it.

    ``starts`` is the FACT about where the OBJECT is when the TRIP starts: a PERSON has it, or
    it lies at a PLACE. ``requires`` holds each OPTION of which a FACT says whether it requires
    the OBJECT, and ``refuses`` each one of which a FACT says whether it refuses it.
    ``transfers`` holds each OPTION of which a FACT says what it does with the OBJECT: it
    hands it over, keeps it, carries it, or leaves it alone. All three are in the FILE's
    order of OPTIONs, each with its FACT. ``requires_complete`` is the FACT that the FILE
    states every one of its OPTIONs that requires the OBJECT or refuses it, and
    ``transfers_complete`` the FACT that it states every OPTION that hands the OBJECT over,
    keeps it or carries it. ``rights`` holds each OPTION of which a FACT says whether it
    needs a right for the OBJECT, and ``rights_complete`` is the FACT that the FILE states
    every one of its OPTIONs that does. ``rights_closed`` holds each OPTION of which a FACT
    says that the FILE lists every right to it that covers the OBJECT, with that FACT and
    the OFFERs that it names. The
    report names the OBJECT there as a BOOKING names it, so that no PERSON shows the same
    name, and ``called`` is that name.
    """
    objects: list[Trip] = []
    called = _names(file.objects)
    among_all = _names([*file.persons, *file.objects], "and")
    for thing in file.objects:
        starts = file.object_starts(thing.id)
        needs = [(option, file.object_requirement(option.id, thing.id)) for option in file.options]
        bars = [(option, file.object_refusal(option.id, thing.id)) for option in file.options]
        does = [(option, file.action(option.id, thing.id)) for option in file.options]
        tickets = [(option, file.object_right(option.id, thing.id)) for option in file.options]
        ticketed = file.object_rights_complete(thing.id)
        closed = [
            (option, file.rights_complete_for(option.id, thing.id)) for option in file.options
        ]
        required, moved = (
            file.object_requirements_complete(thing.id),
            file.transfers_complete(thing.id),
        )
        objects.append(
            {
                "id": thing.id,
                "name": called[thing.id],
                "starts": None
                if starts is None
                else {"person": starts.person, "place": starts.place, "record": starts.id},
                "requires": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "needed": fact.needed,
                        "record": fact.id,
                    }
                    for option, fact in needs
                    if fact is not None
                ],
                "refuses": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "refused": fact.refused,
                        "record": fact.id,
                    }
                    for option, fact in bars
                    if fact is not None
                ],
                "requires_complete": None if required is None else required.id,
                "transfers": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "does": fact.does,
                        "record": fact.id,
                    }
                    for option, fact in does
                    if fact is not None
                ],
                "transfers_complete": None if moved is None else moved.id,
                "rights": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "needed": fact.needed,
                        "record": fact.id,
                    }
                    for option, fact in tickets
                    if fact is not None
                ],
                "rights_complete": None if ticketed is None else ticketed.id,
                "rights_closed": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "record": fact.id,
                        "called": among_all[thing.id],
                        "offers": list(fact.offers),
                    }
                    for option, fact in closed
                    if fact is not None
                ],
            }
        )
    return objects


def _spent(units: int, spends: Spends) -> Trip:
    """An amount of a WANT to spend less, in its own unit, as the report writes it, with its
    currency."""
    return {
        "amount": reports.amount(units, spends.places, spends.shift),
        "currency": spends.currency,
    }


def _money(money: Money) -> Trip:
    """An amount of money as the FILE writes it, with its currency."""
    return {"amount": str(money.amount), "currency": money.currency}


def _budgets(file: File) -> list[Trip]:
    """The BUDGETs of the FILE, in its order, each with what the FILE says of it.

    ``persons`` are those who may draw on the BUDGET for what the TRIP still has to buy, in the
    FILE's order of PERSONs. ``objects`` are the OBJECTs whose places it may pay for, in the
    FILE's order of OBJECTs. The report names both in one list, so each comes with the name
    to show there (``names``): no PERSON and no OBJECT of the FILE shows the same name as
    another. ``currencies`` are those it holds. ``caps`` holds each DECISION
    that the TRIP spends at most an amount from the BUDGET, in the FILE's order.
    """
    called = _names(file.budgets)
    listed = _names([*file.persons, *file.objects], "and")
    return [
        {
            "id": budget.id,
            "name": called[budget.id],
            "persons": [each.id for each in file.persons if each.id in budget.persons],
            "objects": [each.id for each in file.objects if each.id in budget.objects],
            "names": {each: listed[each] for each in (*budget.persons, *budget.objects)},
            "currencies": list(budget.currencies),
            "caps": [
                {"id": cap.id, "limit": _money(cap.limit)}
                for cap in file.caps.values()
                if cap.budget == budget.id
            ],
        }
        for budget in file.budgets
    ]


def _capabilities(file: File, names: Mapping[str, str]) -> list[Trip]:
    """The CAPABILITIES of the FILE, in its order, each with what the FILE says of it.

    ``has`` holds each PERSON of whom a FACT says that they have the CAPABILITY or do not, in
    the FILE's order of PERSONs, with the FACT. ``options`` holds each OPTION of which a FACT
    says what it requires of the CAPABILITY, in the FILE's order of OPTIONs, with the FACT:
    ``of`` is "one" PERSON who takes part, "each" of them, or "none". ``complete`` is the FACT
    that the FILE states every one of its OPTIONs that requires the CAPABILITY, where it holds
    one.
    """
    capabilities: list[Trip] = []
    called = _names(file.capabilities)
    for capability in file.capabilities:
        complete = file.requires_complete(capability.id)
        able = [(person, file.ability(person.id, capability.id)) for person in file.persons]
        asked = [(option, file.requirement(option.id, capability.id)) for option in file.options]
        capabilities.append(
            {
                "id": capability.id,
                "name": called[capability.id],
                "has": [
                    {"person": person.id, "has": fact.has, "record": fact.id}
                    for person, fact in able
                    if fact is not None
                ],
                "complete": None if complete is None else complete.id,
                "options": [
                    {
                        "option": option.id,
                        "name": names[option.id],
                        "of": fact.of,
                        "record": fact.id,
                    }
                    for option, fact in asked
                    if fact is not None
                ],
            }
        )
    return capabilities


def _in_the_itinerary(file: File, report: Report) -> list[_Step]:
    """The steps of the report's ITINERARY, as the report in words shows them, in its order.

    PERSONs who take a WAY together are one step. Where the FILE gives a duration as a range
    in which the world decides, a plan ends the step after the least time or after the most.
    The step says how late it can end, where that is later than the plan has it end. A length
    that the planners choose gives no later end: the plan has it at its shortest.
    """
    steps: list[_Step] = []
    for found, zones in reports.zoned(file, report.itinerary):
        way = None if found.option is not None else found.way
        length = file.duration(found.option or way or "")
        latest = None
        if length is not None and found.end is not None:
            most = found.start + length.in_a_plan()[1]
            latest = most if most > found.end else None
        steps.append(
            _Step(
                found.option,
                way,
                found.origin,
                found.destination,
                found.persons,
                found.start,
                found.end,
                latest,
                zones,
            )
        )
    return steps


def _named_by_a_lock(file: File) -> list[_Step]:
    """The OPTIONs that a LOCK names, each with the PERSONs that its LOCKs name.

    Each is at the time the FILE states, and ends after the least time it can take, as a step
    of an ITINERARY does. It says how late it can end where the FILE states a longer value
    too: the longest of a range in which the world decides, or in which the planners choose.
    Those with a time come first, in the order of their starts. Those with none follow.
    OPTIONs that are level keep the FILE's order.
    """
    persons: dict[str, set[str]] = {}
    for lock in file.locks:
        persons.setdefault(lock.option, set()).update(lock.persons)
    steps: list[_Step] = []
    for option in file.options:
        if option.id not in persons:
            continue
        stated, length = file.start_given(option.id), file.duration_given(option.id)
        start = None if stated is None else stated.at
        end = latest = None
        if start is not None and length is not None:
            least = length.shortest
            most = least if length.longest is None else length.longest
            end = start + least
            latest = start + most if most > least else None
        takers = tuple(persons[option.id])
        steps.append(
            _Step(option.id, None, option.origin, option.destination, takers, start, end, latest)
        )
    return sorted(steps, key=lambda step: (step.start is None, step.start or 0))


def _runs_fit(again: list[object]) -> bool:
    """Whether the copies of the windows that repeat come in runs: each run in its order from
    copy 0, with the number of copies that each says, and the same length of time."""
    at = 0
    while at < len(again):
        first = again[at]
        if first is None:
            at += 1
            continue
        if not _fits(first, _AGAIN):
            return False
        run = cast("dict[str, object]", first)
        copies = cast("int", run["copies"])
        if copies < 1 or at + copies > len(again):
            return False
        for copy in range(copies):
            each = again[at + copy]
            if each != {**run, "copy": copy}:
                return False
        at += copies
    return True


def _windows(file: File, step: _Step) -> list[tuple[int, int, bool]]:
    """The windows of a step to draw: each from its earliest start to where it closes.

    Only an OPTION with no fixed start has them, and only where its steps are not an
    ITINERARY's: a plan gives every step a time. A window closes at its latest end, and is
    then marked as one that ends the OPTION. With no latest end it closes at its latest start.
    A window with no earliest start, or with neither a latest start nor a latest end, has no
    span to draw. The FILE's order is kept.
    """
    if step.option is None or step.start is not None:
        return []
    stated = file.start_given(step.option)
    if stated is None:
        return []
    drawn: list[tuple[int, int, bool]] = []
    for each in stated.windows:
        closes = each.ends_by if each.ends_by is not None else each.latest
        if each.earliest is not None and closes is not None and closes >= each.earliest:
            drawn.append((each.earliest, closes, each.ends_by is not None))
    return drawn


def _first_and_last(start: int, end: int | None) -> list[int]:
    """The first moment of a step and its last. A step that ends as a day starts is not on it."""
    return [start] if end is None or end <= start else [start, end - 1]


def _clocks(file: File, moment: int) -> tuple[date, timedelta]:
    """What the clocks of the FILE's time zone show at a moment: the date, and their offset."""
    there = local(moment, file.zone)
    return there.date(), there.utcoffset() or timedelta()


def _seconds_into_the_day(file: File, moment: int) -> int:
    """How far into its day a moment is, by the clock."""
    there = local(moment, file.zone)
    return there.hour * 3600 + there.minute * 60 + there.second


def _comes_twice(file: File, moment: int) -> bool:
    """Whether the clocks of the FILE's time zone show this time twice, as when they go back."""
    return comes_twice(moment, file.zone)


def _time(file: File, moment: int, with_its_offset: bool) -> Trip:
    """A time as the clocks of the FILE's time zone show it. Raises Unwritable where none can."""
    there = local(moment, file.zone)
    return {
        "at": there.replace(tzinfo=None).isoformat(timespec="seconds"),
        "offset": reports.offset_from_utc(there.utcoffset() or timedelta())
        if with_its_offset
        else None,
    }


def _on_clocks(clock: reports.Clock, moment: int) -> Trip:
    """A time as the clocks of a report's zone show it, with the zone, and with its offset from
    UTC where the report gives it."""
    there = local(moment, clock.zone)
    return {
        "at": there.replace(tzinfo=None).isoformat(timespec="seconds"),
        "offset": reports.offset_from_utc(there.utcoffset() or timedelta())
        if clock.gives_offset(moment)
        else None,
        "zone": clock.zone,
    }


def _days(file: File, held: list[int]) -> tuple[list[_Day], date | None]:
    """The stretches of days that hold these moments, in order, from the first to the last.

    At most ``MOST_DAYS`` of them. Where the last moment is after those, the date it is on
    comes with them.
    """
    if not held:
        return [], None
    last = max(held)
    days: list[_Day] = []
    start = _where_the_stretch_starts(file, min(held))
    while True:
        today, offset = _clocks(file, start)
        end = _where_the_stretch_ends(file, start)
        opens = _seconds_into_the_day(file, start)
        changes = _the_clocks_change(file, start) or _the_clocks_change(file, end)
        # The first and the last day that can be written are whole days too: no clock
        # changes where the times that can be written start or end.
        first = start if _can_be_written(file, start - 1) else start - opens
        after = end if _can_be_written(file, end) else first + _A_DAY
        days.append(_Day(today, offset, first, after, 0 if first < start else opens, changes))
        if end > last:
            return days, None
        if len(days) == MOST_DAYS:
            return days, local(last, file.zone).date()
        start = end


def _can_be_written(file: File, moment: int) -> bool:
    """Whether a moment is in the years 0001 to 9999 on the clocks of the FILE's time zone."""
    try:
        local(moment, file.zone)
    except Unwritable:
        return False
    return True


def _the_clocks_change(file: File, moment: int) -> bool:
    """Whether the clocks are at another offset from UTC at this moment than just before it."""
    try:
        return _clocks(file, moment - 1)[1] != _clocks(file, moment)[1]
    except Unwritable:
        return False


def _where_the_stretch_ends(file: File, moment: int) -> int:
    """The first moment after this one at which the clocks show another date, or change.

    The clocks say when that is. A day can be shorter or longer than 24 hours, a zone can leave
    a date out, and its clocks can go back over midnight to the day before.
    """
    now = _clocks(file, moment)

    def other(at: int) -> bool:
        try:
            return _clocks(file, at) != now
        except Unwritable:  # after the last day that can be written
            return True

    # No stretch comes back within the hour in which it ends. So there is one change between
    # the last moment that is like this one and the first that is not.
    same, later = moment, moment + _AN_HOUR
    while not other(later):
        same, later = later, later + _AN_HOUR
    while later - same > 1:
        middle = (same + later) // 2
        if other(middle):
            later = middle
        else:
            same = middle
    return later


def _where_the_stretch_starts(file: File, moment: int) -> int:
    """The first moment of the stretch that this moment is in."""
    now = _clocks(file, moment)

    def other(at: int) -> bool:
        try:
            return _clocks(file, at) != now
        except Unwritable:  # before the first day that can be written
            return True

    same, earlier = moment, moment - _AN_HOUR
    while not other(earlier):
        same, earlier = earlier, earlier - _AN_HOUR
    while same - earlier > 1:
        middle = (same + earlier) // 2
        if other(middle):
            earlier = middle
        else:
            same = middle
    return same


def _parts(step: _Step, days: list[_Day]) -> list[Trip]:
    """The part of a step that lies in each stretch: from when to when by its clock.

    ``begins`` says that the part starts where the step starts, and ``ends`` that it ends where
    the step is known to end. A step with no known end has one part with no length, at its
    start. So has a step that takes no time.
    """
    if step.start is None:
        return []
    reach = step.start if step.end is None else max(step.start, step.end)
    parts: list[Trip] = []
    for index, day in enumerate(days):
        first, last = max(step.start, day.start), min(reach, day.end)
        # A step with no length is in the stretch that holds its moment, and in no other.
        on_this_day = first < last if reach > step.start else day.start <= step.start < day.end
        if on_this_day:
            parts.append(
                {
                    "day": index,
                    "from": day.opens + (first - day.start),
                    "to": day.opens + (last - day.start),
                    "begins": first == step.start,
                    "ends": step.end is not None and last == reach,
                }
            )
    return parts


def _bound(file: File, at: int, days: list[_Day], closes: bool, offsets: bool) -> Trip:
    """When the TRIP starts or ends: the time, its stretch of a day, and how far into the day.

    ``closes`` says that this is the end of a TRIP that takes any time. Such an end, at the
    moment a stretch starts, is at the end of the stretch before. The day is None where it is
    none of those that the page is sent.
    """
    for as_an_end in (True, False) if closes else (False,):
        for index, day in enumerate(days):
            inside = day.start < at <= day.end if as_an_end else day.start <= at < day.end
            if inside:
                second = day.opens + (at - day.start)
                return {**_time(file, at, offsets), "day": index, "second": second}
    return {**_time(file, at, offsets), "day": None, "second": None}


def _now(file: File) -> Trip | None:
    """The time now that a FACT of the FILE states, with that FACT, or None where none does."""
    now = file.now()
    if now is None:
        return None
    return {"record": now.id, "at": reports.Clock(file.zone, True).moment(now.at)}


def _undone(file: File) -> list[Trip]:
    """Each DECISION of the FILE that is undone: what it said, the one that undoes it, and why.

    In the FILE's order of the DECISIONs that undo, as a report lists them. ``replaces`` says
    that the one that undoes it is a DECISION of the same kind that replaces it. ``why`` is the
    reason, or None where none is stated. One of six says what the DECISION said. ``lock``:
    the OPTION and the PERSONs that a LOCK named, in the FILE's order of PERSONs. ``cap``: the
    BUDGET and the most that the TRIP was to spend from it. ``starts`` or ``ends``: the time at
    which the TRIP was to start or end, in the words of a report. That time is no time of the
    TRIP, so it is always written with its offset from UTC, as the report writes it.
    ``ranking``: the PERSON and the WANTs that a ranking ranked, place by place. ``choice``:
    the PERSON, and the plan they chose and the one they chose it over, each with its OPTIONs
    and what it delivered of each WANT, as the choice says. ``going_ahead``: the PERSON whose
    input the TRIP was to go ahead without, the PERSON who decided it, the time in the words
    of a report, with its offset from UTC, and the WANTs whose ranking it went ahead without.
    """
    clock = reports.Clock(file.zone, True)
    undone: list[Trip] = []
    for each in file.undone:
        made = each.decision
        said: Trip = {
            "lock": None,
            "cap": None,
            "starts": None,
            "ends": None,
            "ranking": None,
            "choice": None,
            "going_ahead": None,
        }
        if isinstance(made, Lock | FirstOf):
            named = [person.id for person in file.persons if person.id in made.persons]
            listed = [made.option] if isinstance(made, Lock) else list(made.options)
            option = made.option if isinstance(made, Lock) else None
            said["lock"] = {"option": option, "persons": named, "listed": listed}
        elif isinstance(made, Cap):
            said["cap"] = {"budget": made.budget, "limit": _money(made.limit)}
        elif isinstance(made, PersonCap | Split):
            # The page draws no cap on a PERSON and no split.
            continue
        elif isinstance(made, Ranking):
            order = [list(rank) for rank in made.order]
            said["ranking"] = {"person": made.person, "order": order}
        elif isinstance(made, Choice):
            chose, over = (
                {
                    "options": list(plan.options),
                    "delivers": [{"want": want, "degree": got} for want, got in plan.delivers],
                }
                for plan in (made.chose, made.over)
            )
            said["choice"] = {"person": made.person, "chose": chose, "over": over}
        elif isinstance(made, GoingAhead):
            said["going_ahead"] = {
                "person": made.person,
                "by": made.by,
                "at": clock.moment(made.at),
                "unranked": list(made.unranked),
            }
        else:
            # A time that nobody knows yet is no time of the TRIP either.
            moment = None if made.at is None else clock.moment(made.at)
            said["starts" if isinstance(made, TripStart) else "ends"] = moment
        undone.append(
            {
                "decision": made.id,
                "by": each.by.id,
                "replaces": each.by.replaces,
                "why": each.by.why,
                **said,
            }
        )
    return undone


def _a_choice(
    choice: object, options: frozenset[str], persons: frozenset[str], wants: frozenset[str]
) -> bool:
    """Whether this is a choice that is undone, of a PERSON of the TRIP between two plans.

    Each plan names OPTIONs of the TRIP, each once, and WANTs of the TRIP, each once, with a
    DEGREE OF SATISFACTION from 0 to 10.
    """
    if not _fits(choice, _UNDONE_CHOICE):
        return False
    chosen = cast("dict[str, object]", choice)
    if chosen["person"] not in persons:
        return False
    for plan in (chosen["chose"], chosen["over"]):
        if not _fits(plan, _PLAN_SEEN):
            return False
        seen = cast("dict[str, list[object]]", plan)
        named = _all_different(seen["options"])
        if named is None or not named <= options:
            return False
        if not all(_fits(each, _DELIVERED) for each in seen["delivers"]):
            return False
        delivers = cast("list[dict[str, object]]", seen["delivers"])
        listed = _all_different([each["want"] for each in delivers])
        if listed is None or not listed <= wants:
            return False
        if not all(0 <= cast("int", each["degree"]) <= 10 for each in delivers):
            return False
    return True


def holds(trip: object) -> bool:
    """Whether this is a TRIP as ``shown`` gives it: all that the page reads, and no more."""
    if not _fits(trip, _TRIP):
        return False
    sent = cast("dict[str, object]", trip)
    persons, places = _ids(sent["persons"]), _ids(sent["places"])
    days = _the_days(sent["days"])
    until = sent["until"]
    if (
        persons is None
        or places is None
        or days is None
        or not (until is None or _is_a_date(until))
    ):
        return False
    planned = sent["itinerary"] is True
    options = _the_options(sent["options"], persons, places, cast("str", sent["zone"]))
    ways = _the_ways(sent["ways"], places)
    budgets = _the_budgets(sent["budgets"], persons, _object_ids(sent["objects"]))
    steps = cast("list[object]", sent["steps"])
    chosen = frozenset[object]() if options is None else _chosen_lengths(sent["options"])
    replaced = _all_different(sent["replaced_wants"])
    return (
        options is not None
        and ways is not None
        # An OPTION and a WAY never have one id: ids are unique across the FILE.
        and not options & ways
        and _are_where_persons_start_from(sent["starts_from"], persons, places)
        and _is_travel_listed_in_full(sent["complete_travel"], places)
        and all(_is_a_bound(sent[which], days) for which in ("starts", "ends"))
        and all(
            _fits(each, _NOT_KNOWN)
            for key in ("trip_not_known", "trip_moves")
            for each in cast("list[object]", sent[key])
        )
        and all(
            _is_a_step(step, persons, places, days, planned, until is not None) for step in steps
        )
        # Each step that is an OPTION is one of the OPTIONs of the FILE, and each that is a
        # WAY which the FILE lists is one of its WAYs. A step of an ITINERARY can end later
        # than it is drawn only where the world decides its length: where the planners
        # choose it, the ITINERARY has chosen.
        and all(
            (step["option"] is None or step["option"] in options)
            and (step["way"] is None or step["way"] in ways)
            and (step["latest"] is None or step["option"] not in chosen or not planned)
            for step in cast("list[dict[str, object]]", steps)
        )
        and _are_wants(sent["wants"], persons, places, options)
        and budgets is not None
        and _are_rights(sent["rights"], persons, options, budgets, _object_ids(sent["objects"]))
        and _are_capabilities(sent["capabilities"], persons, options)
        and _are_objects(sent["objects"], persons, places, options)
        and _is_the_time_now(sent["now"])
        and _are_locks(sent["locks"], persons, options)
        and replaced is not None
        and not replaced & _want_ids(sent["wants"])
        and _are_undone(
            sent["undone"], persons, options, budgets, _want_ids(sent["wants"]) | replaced
        )
    )


def _is_the_time_now(now: object) -> bool:
    """Whether this is the time now of such a TRIP: its FACT and the time in words, or None."""
    if now is None:
        return True
    if not _fits(now, _NOW):
        return False
    said = cast("dict[str, str]", now)
    return bool(said["record"].strip()) and bool(said["at"].strip())


def _lists_options(lock: Mapping[str, object], options: frozenset[str]) -> bool:
    """Whether a LOCK lists OPTIONs of the TRIP, one or more, each once, with its OPTION the
    one it lists where it lists one, and one of them or None where it lists several."""
    listed = cast("list[object]", lock["listed"])
    found = _all_different(listed)
    if not found or not found <= options:
        return False
    if len(listed) == 1:
        return lock["option"] == listed[0]
    return lock["option"] is None or lock["option"] in found


def _are_locks(locks: object, persons: frozenset[str], options: frozenset[str]) -> bool:
    """Whether these are the LOCKs of such a TRIP that hold, each by an id of its own.

    Each lists OPTIONs of the TRIP, one or more, each once, and names one PERSON of the TRIP at
    least, each once. Its OPTION is the one that it lists where it lists one, and one of
    those that it lists or None where it lists several.
    """
    ids: list[object] = []
    for lock in cast("list[object]", locks):
        if not _fits(lock, _LOCK):
            return False
        said = cast("dict[str, object]", lock)
        if not _lists_options(said, options):
            return False
        named = _all_different(said["persons"])
        if not cast("str", said["id"]).strip() or not named or not named <= persons:
            return False
        ids.append(said["id"])
    return _all_different(ids) is not None


def _want_ids(wants: object) -> frozenset[str]:
    """The ids of the WANTs of such a TRIP, once ``_are_wants`` has found that they are."""
    return frozenset(cast("str", cast("Trip", each)["id"]) for each in cast("list[object]", wants))


def _are_undone(
    undone: object,
    persons: frozenset[str],
    options: frozenset[str],
    budgets: frozenset[str],
    wants: frozenset[str],
) -> bool:
    """Whether these are the DECISIONs of such a TRIP that are undone.

    Each has an id, and so has the DECISION that undoes it: no two of all those ids are the
    same. A reason is words that show something, and a LOCK that is undone has one. What a
    DECISION said is one thing: a LOCK for an OPTION and PERSONs of the TRIP, a cap on a
    BUDGET of the TRIP, a time in words, a ranking of WANTs of the TRIP for a PERSON of
    the TRIP, with at least one WANT in each place and each WANT once, or a choice of a PERSON
    of the TRIP between two plans, each with OPTIONs of the TRIP, each once, and WANTs of the
    TRIP, each once, with a DEGREE OF SATISFACTION from 0 to 10, or going ahead without the
    input of a PERSON of the TRIP, decided by another, at a time in words, without their
    ranking of WANTs of the TRIP, each once.
    """
    ids: list[object] = []
    for each in cast("list[object]", undone):
        if not _fits(each, _UNDONE):
            return False
        said = cast("dict[str, object]", each)
        why, lock, cap, ranking = said["why"], said["lock"], said["cap"], said["ranking"]
        choice, going_ahead = said["choice"], said["going_ahead"]
        times = [said[which] for which in ("starts", "ends") if said[which] is not None]
        if (
            not cast("str", said["decision"]).strip()
            or not cast("str", said["by"]).strip()
            # A reason is for a person to read, and a LOCK is undone only with one.
            or not (seen_as(cast("str", why)) if why is not None else lock is None)
            or sum(what is not None for what in (lock, cap, ranking, choice, going_ahead, *times))
            != 1
            or not all(cast("str", time).strip() for time in times)
        ):
            return False
        if lock is not None:
            if not _fits(lock, _UNDONE_LOCK):
                return False
            locked = cast("dict[str, object]", lock)
            named = _all_different(locked["persons"])
            if not _lists_options(locked, options) or not named or not named <= persons:
                return False
        if cap is not None:
            if not _fits(cap, _UNDONE_CAP):
                return False
            capped = cast("dict[str, object]", cap)
            if capped["budget"] not in budgets or not _is_money(capped["limit"]):
                return False
        if ranking is not None:
            if not _fits(ranking, _UNDONE_RANKING):
                return False
            ranked = cast("dict[str, object]", ranking)
            order = cast("list[object]", ranked["order"])
            if not all(
                isinstance(rank, list) and len(cast("list[object]", rank)) for rank in order
            ):
                return False
            named = _all_different([want for rank in order for want in cast("list[object]", rank)])
            if ranked["person"] not in persons or not order or named is None or not named <= wants:
                return False
        if choice is not None and not _a_choice(choice, options, persons, wants):
            return False
        if going_ahead is not None:
            if not _fits(going_ahead, _UNDONE_GOING_AHEAD):
                return False
            gone = cast("dict[str, object]", going_ahead)
            named = _all_different(gone["unranked"])
            if (
                gone["person"] not in persons
                or gone["by"] not in persons
                or gone["person"] == gone["by"]
                or not cast("str", gone["at"]).strip()
                or named is None
                or not named <= wants
            ):
                return False
        ids += [said["decision"], said["by"]]
    return _all_different(ids) is not None


def _the_options(
    options: object, persons: frozenset[str], places: frozenset[str], zone: str
) -> frozenset[str] | None:
    """The ids of the OPTIONs of such a TRIP, or None where these are not its OPTIONs.

    ``zone`` is the time zone of the TRIP: its clocks tell how long an OPTION with a fixed
    start and a fixed end takes.

    Each has an id of its own. It has a time or can start at any time, and never both.
    """
    ids: list[object] = []
    for option in cast("list[object]", options):
        if not _fits(option, _OPTION):
            return None
        said = cast("dict[str, object]", option)
        locked, records = _all_different(said["locked"]), _all_different(said["records"])
        start, length, margin = said["start"], said["length"], said["margin"]
        if (
            not cast("str", said["name"]).strip()
            or said["from"] not in places
            or said["to"] not in places
            or locked is None
            or not locked <= persons
            or records is None
            or not (start is None or (_is_a_time(start) and said["any_time"] is False))
            or not (margin is None or cast("int", margin) >= 0)
        ):
            return None
        windows = cast("list[object]", said["windows"])
        if windows and (start is not None or said["any_time"] is not False):
            return None  # an OPTION has one kind of start
        counted = cast("list[object]", said["windows_counted"])
        if len(counted) != len(windows) or not all(
            _fits(each, _WINDOW_COUNTED) for each in counted
        ):
            return None
        again = cast("list[object]", said["windows_again"])
        if len(again) != len(windows) or not _runs_fit(again):
            return None
        # A window states at least one time. A time that moves with the plan has no time
        # here, and the words say how the FILE counts it.
        for window, words in zip(windows, counted, strict=True):
            if not _fits(window, _WINDOW):
                return None
            times = cast("dict[str, object]", window)
            said_as = cast("dict[str, object]", words)
            if not all(at is None or _is_a_time(at) for at in times.values()):
                return None
            if all(times[limit] is None and said_as[limit] is None for limit in times):
                return None
        if not _is_a_length(length):
            return None
        # A fixed end comes with a fixed start and the exact length from one to the other.
        end = said["end"]
        if end is not None:
            exact = cast("dict[str, object] | None", length)
            if not _is_a_time(end) or start is None or exact is None:
                return None
            if exact["contingent"] or exact["controllable"]:
                return None
            if exact["shortest"] != _seconds_between(start, end, zone):
                return None
        known = said["known_from"]
        if not _fits(known, _KNOWN_FROM) or not all(
            at is None or _is_a_time(at) for at in cast("dict[str, object]", known).values()
        ):
            return None
        if not _fits(said["known_counted"], _KNOWN_COUNTED):
            return None
        if said["start_counted"] is not None and start is None:
            return None
        if said["end_counted"] is not None and end is None:
            return None
        untimed = cast("list[object]", said["untimed"])
        if not all(_fits(each, _UNTIMED) for each in untimed):
            return None
        # A start that is tied to another's is the only start that the FILE gives.
        tied = said["tied"]
        if tied is not None and (
            not _fits(tied, _TIED) or start is not None or end is not None or windows
        ):
            return None
        if tied is not None and said["any_time"] is not False:
            return None
        ids.append(said["id"])
    return _all_different(ids)


def _seconds_between(first: object, then: object, zone: str) -> int | None:
    """The seconds from one time of a TRIP to another, by the clocks of its time zone.

    The times of a TRIP all give their offsets from UTC or none does. None where only one
    of the two gives its offset, and where either is no time that those clocks show so.
    """
    start, end = cast("dict[str, str | None]", first), cast("dict[str, str | None]", then)
    # Times on their own clocks each give their offset where those clocks need it.
    zoned = "zone" in start or "zone" in end
    if not zoned and (start["offset"] is None) is not (end["offset"] is None):
        return None
    moments = [_moment_of(start, zone), _moment_of(end, zone)]
    if moments[0] is None or moments[1] is None:
        return None
    return moments[1] - moments[0]


def _moment_of(time: dict[str, str | None], zone: str) -> int | None:
    """The moment at which the clocks of a time zone show a time, as ``shown`` writes one.

    None where they never show it, as in the hour that they skip when they go forward.
    None where they show it twice and the time does not give its offset from UTC, and
    where the offset that it gives is not one that the clocks have at that time. None for
    a time zone that the time-zone database pinned with Agloe does not have.
    """
    zone = time.get("zone") or zone
    if not is_a_time_zone(zone):
        return None
    there = datetime.strptime(cast("str", time["at"]), "%Y-%m-%dT%H:%M:%S")
    as_utc = round((there - datetime(1970, 1, 1)).total_seconds())
    moments: dict[str, int] = {}
    # The offset of the clocks changes by less than a day, so one of these has it. Each is
    # tried by itself: at either end of the years that can be written, one of them is no
    # time at all.
    for near in (as_utc - 86400, as_utc, as_utc + 86400):
        try:
            ahead = local(near, zone).utcoffset() or timedelta()
            moment = as_utc - round(ahead.total_seconds())
            if local(moment, zone).replace(tzinfo=None) == there:
                moments[reports.offset_from_utc(ahead)] = moment
        except Unwritable:
            continue
    if time["offset"] is not None:
        return moments.get(time["offset"])
    return next(iter(moments.values())) if len(moments) == 1 else None


def _is_a_length(length: object) -> bool:
    """Whether this is how long an OPTION or a WAY takes, or None where the FILE does not say.

    It takes no less than no time, and no longer at its shortest than at its longest. A range
    is one in which the world decides or one in which the planners choose, never both. Only a
    range has two ends that differ, and only one in which the planners choose can leave its
    longest end out.
    """
    if length is None:
        return True
    if not _fits(length, _LENGTH):
        return False
    span = cast("dict[str, int | None]", length)
    shortest, longest = cast("int", span["shortest"]), span["longest"]
    contingent, controllable = bool(span["contingent"]), bool(span["controllable"])
    if shortest < 0 or (contingent and controllable):
        return False
    if longest is None:
        return controllable
    return shortest <= longest and (shortest == longest or contingent or controllable)


def _chosen_lengths(options: object) -> frozenset[object]:
    """The ids of the OPTIONs, which have the shape of OPTIONs, whose length the planners choose."""
    return frozenset(
        option["id"]
        for option in cast("list[dict[str, object]]", options)
        if _the_planners_choose(option["length"])
    )


def _the_planners_choose(length: object) -> bool:
    """Whether this length, which has the shape of one, is a range in which the planners choose.

    Only an OPTION can have one. How long a WAY takes is an exact value, or the world decides.
    """
    return length is not None and bool(cast("dict[str, object]", length)["controllable"])


def _the_ways(ways: object, places: frozenset[str]) -> frozenset[str] | None:
    """The ids of the WAYs of such a TRIP, or None where these are not its WAYs."""
    ids: list[object] = []
    for way in cast("list[object]", ways):
        if not _fits(way, _WAY):
            return None
        said = cast("dict[str, object]", way)
        if (
            not cast("str", said["name"]).strip()
            or said["from"] not in places
            or said["to"] not in places
            or _all_different(said["records"]) is None
            or not _is_a_length(said["length"])
            or _the_planners_choose(said["length"])
        ):
            return None
        ids.append(said["id"])
    return _all_different(ids)


def _are_where_persons_start_from(
    starts: object, persons: frozenset[str], places: frozenset[str]
) -> bool:
    """Whether these are the FACTs of such a TRIP about where a PERSON starts from.

    Each is a FACT of its own, about a PERSON and a PLACE of the TRIP. A PERSON has one at most.
    """
    who: list[object] = []
    records: list[object] = []
    for fact in cast("list[object]", starts):
        if not _fits(fact, _STARTS_FROM):
            return False
        said = cast("dict[str, object]", fact)
        if not said["record"] or said["place"] not in places:
            return False
        who.append(said["person"])
        records.append(said["record"])
    named = _all_different(who)
    return named is not None and named <= persons and _all_different(records) is not None


def _is_travel_listed_in_full(travel: object, places: frozenset[str]) -> bool:
    """Whether these are the FACTs of such a TRIP that the FILE lists every way of some travel.

    Each is a FACT of its own. It names a PLACE of the TRIP, or none for every PLACE, at each
    end, and a span between two times. An end that moves with the plan has no time, and says
    how the FILE counts it.
    """
    records: list[object] = []
    for fact in cast("list[object]", travel):
        if not _fits(fact, _TRAVEL) or not _fits(
            cast("dict[str, object]", fact)["counted"], _SPAN_COUNTED
        ):
            return False
        said = cast("dict[str, object]", fact)
        counted = cast("dict[str, object]", said["counted"])
        if (
            not said["record"]
            or not all(said[end] is None or said[end] in places for end in ("from", "to"))
            or not all(
                _is_a_time(said[end]) or (said[end] is None and counted[end] is not None)
                for end in ("earliest", "latest")
            )
        ):
            return False
        records.append(said["record"])
    return _all_different(records) is not None


def _the_budgets(
    budgets: object, persons: frozenset[str], objects: frozenset[str]
) -> frozenset[str] | None:
    """The ids of the BUDGETs of such a TRIP, or None where these are not its BUDGETs.

    Each has an id of its own and a name. It lists PERSONs and OBJECTs of the TRIP, each
    once, with a name to show for each, and holds
    one currency at least, each once. It has one cap at most in a currency, and each cap is a
    DECISION of its own with an amount of money.
    """
    ids: list[object] = []
    caps: list[object] = []
    for budget in cast("list[object]", budgets):
        if not _fits(budget, _BUDGET):
            return None
        said = cast("dict[str, object]", budget)
        who, held = _all_different(said["persons"]), _all_different(said["currencies"])
        things = _all_different(said["objects"])
        if (
            not cast("str", said["name"]).strip()
            or who is None
            or not who <= persons
            or things is None
            or not things <= objects
            or not held
            or not all(currency.strip() for currency in held)
        ):
            return None
        named = cast("dict[str, object]", said["names"])
        if frozenset(named) != who | things:
            return None
        if not all(isinstance(name, str) and name.strip() for name in named.values()):
            return None
        capped: list[object] = []
        for cap in cast("list[object]", said["caps"]):
            if not _fits(cap, _CAP):
                return None
            stated = cast("dict[str, object]", cap)
            if not stated["id"] or stated["limit"] is None or not _is_money(stated["limit"]):
                return None
            caps.append(stated["id"])
            capped.append(cast("dict[str, str]", stated["limit"])["currency"])
        if _all_different(capped) is None:
            return None
        ids.append(said["id"])
    return None if _all_different(caps) is None else _all_different(ids)


def _are_payments(paid: object, persons: frozenset[str], budgets: frozenset[str]) -> bool:
    """Whether this is what a BOOKING paid, or None where it states no payment.

    One payment at least. Each is an amount of money, with a BUDGET of the TRIP or none, and a
    PERSON of the TRIP or none. A payment from none of the FILE's BUDGETs names no BUDGET, and
    can have no amount and no currency.
    """
    if paid is None:
        return True
    parts = cast("list[object]", paid)
    if not parts:
        return False
    for part in parts:
        if not _fits(part, _PAID):
            return False
        said = cast("dict[str, object]", part)
        outside = said["outside_budgets"] is True
        money = {"amount": said["amount"], "currency": said["currency"]}
        unstated = said["amount"] is None and said["currency"] is None
        if not (
            (_is_money(money) or (outside and unstated))
            and (said["budget"] is None or (said["budget"] in budgets and not outside))
            and (said["by"] is None or said["by"] in persons)
        ):
            return False
    return True


def _are_rights(
    rights: object,
    persons: frozenset[str],
    options: frozenset[str],
    budgets: frozenset[str],
    objects: frozenset[str],
) -> bool:
    """Whether this is what such a TRIP says of the rights to its OPTIONs.

    Each OPTION of the TRIP is there once at most. A BOOKING names one OPTION of the TRIP or
    several, the one it is under among them, and it is the same under each OPTION where it
    is. It covers PERSONs and OBJECTs of the TRIP, each once and one at least, with a name to
    show for each, and each of its payments names a BUDGET and a PERSON of the TRIP, or none.
    An OFFER names its OPTIONs in the same way, and is the same under each of them. It has
    one place at least, and a price that is an amount in a currency. It names OBJECTs of the
    TRIP, each once, with a name to show for each, or none. An OFFER for several OPTIONs
    names none, and its places hold one PERSON each. A FACT that the FILE lists every right
    to an OPTION names OFFERs for that OPTION that name no OBJECT.
    """
    which: list[object] = []
    ids: list[object] = []
    booked: dict[object, dict[str, object]] = {}
    offered: dict[object, dict[str, object]] = {}
    for each in cast("list[object]", rights):
        if not _fits(each, _RIGHTS):
            return False
        said = cast("dict[str, object]", each)
        needs, complete = said["needs"], said["complete"]
        if not cast("str", said["name"]).strip():
            return False
        if needs is not None and (
            not _fits(needs, _NEEDS) or not cast("dict[str, object]", needs)["record"]
        ):
            return False
        on_offer: list[object] = []
        here: list[object] = []
        for booking in cast("list[object]", said["bookings"]):
            if not _fits(booking, _BOOKING):
                return False
            stated = cast("dict[str, object]", booking)
            here.append(stated["id"])
            if not _are_booked(stated["options"], said["option"], options):
                return False
            # A BOOKING for several OPTIONs is under each of them, the same each time.
            if stated["id"] in booked:
                if booked[stated["id"]] != stated:
                    return False
                continue
            booked[stated["id"]] = stated
            covered, things = _all_different(stated["covers"]), _all_different(stated["objects"])
            if not stated["id"] or covered is None or things is None:
                return False
            if not (covered or things) or not covered <= persons or not things <= objects:
                return False
            named = cast("dict[str, object]", stated["names"])
            if frozenset(named) != covered | things:
                return False
            if not all(isinstance(name, str) and name.strip() for name in named.values()):
                return False
            if not _are_payments(stated["paid"], persons, budgets):
                return False
            if not _are_terms(stated["terms"]):
                return False
            ids.append(stated["id"])
        if _all_different(here) is None:
            return False
        sold: list[object] = []
        for offer in cast("list[object]", said["offers"]):
            if not _fits(offer, _OFFER):
                return False
            stated = cast("dict[str, object]", offer)
            sold.append(stated["id"])
            if not _are_booked(stated["options"], said["option"], options):
                return False
            # An OFFER for several OPTIONs is under each of them, the same each time.
            if stated["id"] in offered:
                if offered[stated["id"]] != stated:
                    return False
                on_offer.append(stated["id"])
                continue
            offered[stated["id"]] = stated
            several = len(cast("list[object]", stated["options"])) > 1
            if several and stated["objects"]:
                return False
            if not stated["id"] or cast("int", stated["places"]) < 1:
                return False
            if cast("int", stated["holds"]) < 1:
                return False
            if not _is_money(stated["price"]):
                return False
            for_things = _all_different(stated["objects"])
            named = cast("dict[str, object]", stated["names"])
            if for_things is None or not for_things <= objects or frozenset(named) != for_things:
                return False
            if not all(isinstance(name, str) and name.strip() for name in named.values()):
                return False
            # A place for an OBJECT holds that OBJECT alone.
            if for_things and stated["holds"] != 1:
                return False
            ids.append(stated["id"])
            if not for_things:
                on_offer.append(stated["id"])
        if _all_different(sold) is None:
            return False
        if complete is not None:
            if not _fits(complete, _ALL_RIGHTS):
                return False
            closed = cast("dict[str, object]", complete)
            named = _all_different(closed["offers"])
            if not closed["record"] or named is None or not named <= set(on_offer):
                return False
        which.append(said["option"])
    found = _all_different(which)
    return found is not None and found <= options and _all_different(ids) is not None


def _are_booked(booked: object, option: object, options: frozenset[str]) -> bool:
    """Whether these are the OPTIONs of a BOOKING or an OFFER under this OPTION, as such a TRIP
    holds them.

    Each is an OPTION of the TRIP, once, with a name to show, and this OPTION is one of them.
    """
    stated = cast("list[object]", booked)
    if not all(_fits(each, _BOOKED) for each in stated):
        return False
    named = [cast("dict[str, object]", each) for each in stated]
    ids = _all_different([each["option"] for each in named])
    if ids is None or option not in ids or not ids <= options:
        return False
    return all(cast("str", each["name"]).strip() for each in named)


def _are_terms(terms: object) -> bool:
    """Whether these are the terms of a BOOKING, of each kind, as such a TRIP holds them.

    Only the first term of a kind can hold from when the BOOKING was made. A term states
    what it costs as amounts of money, one for each currency and none of nothing, or states
    no cost. A term that says that the seller accepts none states no cost.
    """
    if not _fits(terms, _TERMS):
        return False
    for of_a_kind in cast("dict[str, list[object]]", terms).values():
        for place, term in enumerate(of_a_kind):
            if not _fits(term, _TERM):
                return False
            said = cast("dict[str, object]", term)
            since, costs = said["since"], cast("list[object] | None", said["costs"])
            if (since is None and place > 0) or (
                since is not None and not cast("str", since).strip()
            ):
                return False
            if said["refused"] and costs is not None:
                return False
            if costs is not None:
                if not all(each is not None and _is_money(each) for each in costs):
                    return False
                amounts = cast("list[dict[str, str]]", costs)
                currencies = [each["currency"] for each in amounts]
                if len(set(currencies)) != len(currencies):
                    return False
                # A cost of nothing is an empty list: no amount of nothing is among them.
                if any(float(each["amount"]) == 0 for each in amounts):
                    return False
    return True


def _counts(counting: object, said: Mapping[str, object], delivered: set[object]) -> bool:
    """Whether a WANT that counts asks what such a WANT can: more OPTIONs that SATISFY a WANT
    that an OPTION can deliver, where too few is fewer than fine, or fewer of them, where too
    many is more than fine, each a whole number, none of them less than 0, or neither count.
    Of less time in them, what is fine is less than what is too much, and of more time, what
    is too little is less than what is fine, each in whole seconds, neither less than 0. Near
    a count, the best count and how far either side of it is too far, each a whole number
    above 0, or only the best count. It is a like or at 0 for each holder, and about nothing
    else."""
    longer = counting is said["more_time"]
    more = counting is said["more"] or longer
    time = counting is said["less_time"] or longer
    if counting is said["near_count"]:
        if not _fits(counting, _NEAR_COUNT):
            return False
        asked = cast("dict[str, object]", counting)
        best, spread = cast("int", asked["best"]), cast("int | None", asked["give_or_take"])
        if not 0 < best <= _MOST_TIMES or not (spread is None or 0 < spread <= _MOST_TIMES):
            return False
    else:
        shape = _MORE_TIME if longer else _LESS_TIME if time else _MORE if more else _FEWER
        if not _fits(counting, shape):
            return False
        asked = cast("dict[str, object]", counting)
        fine = cast("int | None", asked["fine"])
        too_key = (
            "too_little" if longer else "too_much" if time else "too_few" if more else "too_many"
        )
        too = cast("int | None", asked[too_key])
        if (fine is None) != (too is None):
            return False
        if not (asked["each_day"] is None or _is_a_stretch(asked["each_day"])):
            return False
        if fine is not None and too is not None:
            least, most = (too, fine) if more else (fine, too)
            if not 0 <= least < most or (not time and most > _MOST_TIMES):
                return False
    return (
        asked["of"] in delivered
        and asked["of"] in delivered
        and not said["musts"]
        and not said["must_nots"]
        and not said["dislikes"]
        and said["ends_at"] is None
        and said["at_most"] is None
        and said["at_least"] is None
        and said["starts"] is None
        and said["ends"] is None
        and said["spends"] is None
        and said["words"] is None
        and sum(said[kind] is not None for kind in _AMOUNTS) == 1
        and not said["shares_with"]
        and said["together"] is None
        and said["complete"] is None
        and not said["options"]
    )


def _spends_less(spends: object, said: Mapping[str, object], delivered: set[object]) -> bool:
    """Whether a WANT to spend less asks what such a WANT can: amounts in its currency, the
    one that is fine less than the one that is too much, or neither, and a WANT that an OPTION
    can deliver where it names one. It is a like or at 0 for each holder, and about nothing
    else."""
    if not _fits(spends, _SPENDS):
        return False
    asked = cast("dict[str, object]", spends)
    fine, too_much = asked["fine"], asked["too_much"]
    if (fine is None) != (too_much is None):
        return False
    if fine is not None and (not _is_money(fine) or not _is_money(too_much)):
        return False
    amounts = [cast("dict[str, str]", each) for each in (fine, too_much) if each is not None]
    return (
        all(each["currency"] == asked["currency"] for each in amounts)
        and (not amounts or Decimal(amounts[0]["amount"]) < Decimal(amounts[1]["amount"]))
        and (asked["on"] is None or asked["on"] in delivered)
        and not said["musts"]
        and not said["must_nots"]
        and not said["dislikes"]
        and said["ends_at"] is None
        and said["at_most"] is None
        and said["at_least"] is None
        and said["starts"] is None
        and said["ends"] is None
        and not said["shares_with"]
        and said["together"] is None
        and said["complete"] is None
        and not said["options"]
    )


def _prefers_a_time(timing: object, said: Mapping[str, object], delivered: set[object]) -> bool:
    """Whether a preference about the time of day asks what such a WANT can: that the
    OPTIONs that SATISFY a WANT that an OPTION can deliver start later, or are over later,
    where what is too early comes before what is fine, or start earlier, or are over earlier,
    where what is fine comes before what is too late, each a time of day as the FILE writes
    it on the clocks of a time zone, or neither time. Near a time of day, it names the best
    time, and how far either side of it is too far, in whole seconds above nothing, with both
    edges on one day, or only the best time. It is a like or at 0 for each holder, and about
    nothing else."""
    if timing is said["near"]:
        if not _fits(timing, _NEAR):
            return False
        asked = cast("dict[str, object]", timing)
        best, spread = cast("str", asked["best"]), cast("int | None", asked["give_or_take"])
        if not _CLOCK.fullmatch(best):
            return False
        hours, minutes = (int(part) for part in best.split(":"))
        seconds = hours * 3600 + minutes * 60
        if spread is not None and not 0 < spread <= seconds <= _LAST_MINUTE - spread:
            return False
    else:
        later = timing is said["later"] or timing is said["over_later"]
        if not _fits(timing, _LATER if later else _EARLIER):
            return False
        asked = cast("dict[str, object]", timing)
        fine = cast("str | None", asked["fine"])
        too = cast("str | None", asked["too_little" if later else "too_much"])
        if (fine is None) != (too is None):
            return False
        if fine is not None and too is not None:
            if not _CLOCK.fullmatch(fine) or not _CLOCK.fullmatch(too):
                return False
            if (fine <= too) if later else (fine >= too):
                return False
    return (
        is_a_time_zone(cast("str", asked["time_zone"]))
        and asked["of"] in delivered
        and not said["musts"]
        and not said["must_nots"]
        and not said["dislikes"]
        and said["ends_at"] is None
        and said["at_most"] is None
        and said["at_least"] is None
        and said["starts"] is None
        and said["ends"] is None
        and said["spends"] is None
        and said["words"] is None
        and sum(said[kind] is not None for kind in _AMOUNTS) == 1
        and not said["shares_with"]
        and said["together"] is None
        and said["complete"] is None
        and not said["options"]
    )


def _times_of_day(
    timing: object, said: Mapping[str, object], delivered: set[object], ends: bool = False
) -> bool:
    """Whether a WANT about the time of day is as the FILE states one: about when an OPTION
    starts, or with ``ends`` by when it is over.

    It names a WANT that an OPTION can deliver and a time zone, and one time of day or two as
    the FILE writes them, or a date or two. It is a must or at 0 for each holder, and nothing
    else of the WANT says what it is about.
    """
    if not _fits(timing, _STARTS):
        return False
    asked = cast("dict[str, object]", timing)
    times = [asked.get(end) for end in ("not_before", "not_after")]
    days = [asked.get(end) for end in ("first_day", "last_day")]
    return (
        any(each is not None for each in [*times, *days])
        and all(each is None or _CLOCK.fullmatch(cast("str", each)) for each in times)
        and all(each is None or _is_a_date(each) for each in days)
        and is_a_time_zone(cast("str", asked["time_zone"]))
        and asked["of"] in delivered
        and not said["must_nots"]
        and not said["likes"]
        and not said["dislikes"]
        and said["ends_at"] is None
        and said["at_most"] is None
        and said["at_least"] is None
        and said["spends"] is None
        and (said["starts"] is None if ends else said["ends"] is None)
        and not said["shares_with"]
        and said["together"] is None
        and said["complete"] is None
        and not said["options"]
    )


def _is_money(money: object) -> bool:
    """Whether this is an amount of money in a currency, or None where the FILE states none."""
    if money is None:
        return True
    if not _fits(money, _MONEY):
        return False
    said = cast("dict[str, str]", money)
    return bool(_AMOUNT.fullmatch(said["amount"])) and bool(said["currency"].strip())


def _are_objects(
    objects: object, persons: frozenset[str], places: frozenset[str], options: frozenset[str]
) -> bool:
    """Whether these are the OBJECTs of such a TRIP, each with an id of its own.

    An OBJECT starts with a PERSON of the TRIP or at a PLACE of the TRIP, and never both. It
    names each OPTION once among those that require it or do not, once among those that
    refuse it or do not, and once among those that do something with it: an OPTION of the
    TRIP, which hands it over, keeps it, carries it, or leaves it alone.
    """
    seen: set[str] = set()
    for thing in cast("list[object]", objects):
        if not _fits(thing, _OBJECT):
            return False
        said = cast("dict[str, object]", thing)
        if said["id"] in seen or not cast("str", said["name"]).strip():
            return False
        seen.add(cast("str", said["id"]))
        starts = said["starts"]
        if starts is not None:
            if not _fits(starts, _OBJECT_STARTS):
                return False
            where = cast("dict[str, object]", starts)
            person, place = where["person"], where["place"]
            if not where["record"] or (person is None) is (place is None):
                return False
            if not (person is None or person in persons) or not (place is None or place in places):
                return False
        kinds = (
            ("requires", _OBJECT_NEED),
            ("refuses", _OBJECT_REFUSAL),
            ("transfers", _TRANSFER),
            ("rights", _OBJECT_NEED),
            ("rights_closed", _OBJECT_CLOSED),
        )
        for kind, shape in kinds:
            named: list[object] = []
            for each in cast("list[object]", said[kind]):
                if not _fits(each, shape):
                    return False
                stated = cast("dict[str, object]", each)
                if not cast("str", stated["name"]).strip() or not stated["record"]:
                    return False
                if kind == "rights_closed" and not cast("str", stated["called"]).strip():
                    return False
                if kind == "rights_closed":
                    open_offers = _all_different(stated["offers"])
                    if open_offers is None or not all(open_offers):
                        return False
                if kind == "transfers" and stated["does"] not in _DOES:
                    return False
                named.append(stated["option"])
            which = _all_different(named)
            if which is None or not which <= options:
                return False
    return True


def _are_capabilities(
    capabilities: object, persons: frozenset[str], options: frozenset[str]
) -> bool:
    """Whether these are the CAPABILITIES of such a TRIP, each with an id of its own.

    A CAPABILITY names each PERSON once, and each OPTION once: an OPTION of the TRIP, with
    whether it requires the CAPABILITY of one PERSON, of each, or of none.
    """
    seen: set[str] = set()
    for capability in cast("list[object]", capabilities):
        if not _fits(capability, _CAPABILITY):
            return False
        said = cast("dict[str, object]", capability)
        if said["id"] in seen or not cast("str", said["name"]).strip():
            return False
        seen.add(cast("str", said["id"]))
        able: list[object] = []
        for ability in cast("list[object]", said["has"]):
            if not _fits(ability, _ABILITY):
                return False
            able.append(cast("dict[str, object]", ability)["person"])
        asked: list[object] = []
        for requirement in cast("list[object]", said["options"]):
            if not _fits(requirement, _REQUIREMENT):
                return False
            stated = cast("dict[str, object]", requirement)
            if not cast("str", stated["name"]).strip() or stated["of"] not in _OF:
                return False
            asked.append(stated["option"])
        who, which = _all_different(able), _all_different(asked)
        if who is None or which is None or not who <= persons or not which <= options:
            return False
    return True


def _are_wants(
    wants: object, persons: frozenset[str], places: frozenset[str], options: frozenset[str]
) -> bool:
    """Whether these are the WANTs of such a TRIP, each with an id of its own.

    A WANT is a must for some of the PERSONs and a must-not for others, a like or a dislike for
    others, and some hold it at 0: they do not mind. It names nobody twice, and somebody holds it.
    No OPTION delivers a WANT about the whole ITINERARY: one about where the TRIP ends, one that
    sets a limit, one to share a place, one to be together and one to spend less. So no FACT states
    every OPTION that SATISFIES such a WANT. The first two can be a like for somebody, and are a
    must-not or a dislike for nobody. A limit, from above or from below, is of one time or more, and
    it counts another WANT of the TRIP, one that an OPTION can deliver. A WANT to share names
    PERSONs of the TRIP. A WANT to be together names PERSONs of the TRIP too, and where it names a
    WANT, one that an OPTION can deliver. It is a must, a like, a must-not or at 0 for each holder.
    A WANT to spend less is a like or at 0 for each holder. It names a currency, what is fine to
    spend in it and a larger amount that is too much, and where it names a WANT, one that an OPTION
    can deliver. A WANT that counts is a like or at 0 for each holder too. It names a WANT that an
    OPTION can deliver, how many OPTIONs that SATISFY it are fine, and how many are too few, fewer,
    or too many, more. A WANT for each day is one that an OPTION can deliver, with a stretch from
    one time on the clock until another in a time zone, and it is a must and a must-not for nobody.
    It names each OPTION once, an OPTION of the TRIP, with a DEGREE OF SATISFACTION from 0 to 10.
    """
    seen: set[str] = set()
    # The ids of the WANTs that an OPTION can deliver, as far as their own parts say.
    delivered_wants: set[object] = set()
    for each in cast("list[object]", wants):
        if isinstance(each, dict):
            parts = cast("dict[str, object]", each)
            delivers = (
                parts.get("ends_at") is None
                and parts.get("at_most") is None
                and parts.get("at_least") is None
                and parts.get("starts") is None
                and parts.get("ends") is None
                and not parts.get("shares_with")
                and parts.get("together") is None
                and parts.get("spends") is None
                and all(parts.get(kind) is None for kind in _AMOUNTS)
                and parts.get("words") is None
            )
            if delivers and isinstance(parts.get("id"), str):
                delivered_wants.add(parts.get("id"))
    for want in cast("list[object]", wants):
        if not _fits(want, _WANT):
            return False
        said = cast("dict[str, object]", want)
        limit = said["at_most"]
        if limit is not None:
            counts = cast("dict[str, object]", limit)
            if (
                not _fits(limit, _LIMIT)
                or (counts["times"] is None) == (counts["duration"] is None)
                or not (counts["times"] is None or 1 <= cast("int", counts["times"]) <= _MOST_TIMES)
                or not (counts["duration"] is None or cast("int", counts["duration"]) > 0)
                or not (counts["each_day"] is None or _is_a_stretch(counts["each_day"]))
                or counts["of"] not in delivered_wants
                or said["ends_at"] is not None
                or said["complete"] is not None
                or said["options"]
                or said["must_nots"]
            ):
                return False
        least = said["at_least"]
        if least is not None:
            counts = cast("dict[str, object]", least)
            if (
                not _fits(least, _LIMIT_FROM_BELOW)
                or (counts["times"] is None) == (counts["duration"] is None)
                or not (counts["times"] is None or 1 <= cast("int", counts["times"]) <= _MOST_TIMES)
                or not (counts["duration"] is None or cast("int", counts["duration"]) > 0)
                or not (counts["each_day"] is None or _is_a_stretch(counts["each_day"]))
                or counts["of"] not in delivered_wants
                or limit is not None
                or said["ends_at"] is not None
                or said["complete"] is not None
                or said["options"]
                or said["must_nots"]
            ):
                return False
        holders = _all_different(
            [
                *cast("list[object]", said["musts"]),
                *_listed(said["must_nots"]),
                *_listed(said["likes"]),
                *_listed(said["dislikes"]),
                *_listed(said["indifferent"]),
            ]
        )
        ends_at = said["ends_at"]
        spends = said["spends"]
        if spends is not None and not _spends_less(spends, said, delivered_wants):
            return False
        counting = next(
            (
                said[kind]
                for kind in ("more", "fewer", "less_time", "more_time", "near_count")
                if said[kind] is not None
            ),
            None,
        )
        if counting is not None and not _counts(counting, said, delivered_wants):
            return False
        preferring = next(
            (
                said[kind]
                for kind in ("later", "earlier", "over_earlier", "over_later", "near")
                if said[kind] is not None
            ),
            None,
        )
        if preferring is not None and not _prefers_a_time(preferring, said, delivered_wants):
            return False
        timing = said["starts"]
        if timing is not None and not _times_of_day(timing, said, delivered_wants):
            return False
        over = said["ends"]
        if over is not None and not _times_of_day(over, said, delivered_wants, ends=True):
            return False
        whole = ends_at is not None or limit is not None or least is not None
        whole = whole or bool(said["shares_with"]) or said["together"] is not None
        whole = whole or spends is not None or timing is not None or over is not None
        whole = whole or counting is not None or preferring is not None
        if whole and said["dislikes"] and not said["shares_with"]:
            return False
        # A WANT for each day is one that an OPTION can deliver, and a like, a dislike or at
        # 0 for each holder.
        stretch = said["each_day"]
        if stretch is not None and (
            not _is_a_stretch(stretch) or whole or said["musts"] or said["must_nots"]
        ):
            return False
        # A WANT to share names PERSONs of the TRIP, each once. It is about the whole
        # ITINERARY, so no OPTION delivers it.
        sharing = _all_different(said["shares_with"])
        if sharing is None or not sharing <= persons:
            return False
        if sharing and (
            ends_at is not None
            or limit is not None
            or said["complete"] is not None
            or said["options"]
        ):
            return False
        # A WANT to be together names PERSONs of the TRIP, each once, and where it names a
        # WANT, one that an OPTION can deliver. It is a must, a like, a must-not or at 0 for
        # each holder, and about the whole ITINERARY.
        together = said["together"]
        if together is not None:
            asks = cast("dict[str, object]", together)
            named = _all_different(asks["with"]) if _fits(together, _TOGETHER) else None
            if (
                named is None
                or not named
                or not named <= persons
                or not (asks["of"] is None or asks["of"] in delivered_wants)
                or said["dislikes"]
                or sharing
                or ends_at is not None
                or limit is not None
                or least is not None
                or said["complete"] is not None
                or said["options"]
            ):
                return False
        if (
            said["id"] in seen
            or not cast("str", said["name"]).strip()
            or not holders
            or not holders <= persons
            or not (
                ends_at is None
                or (
                    ends_at in places
                    and not said["options"]
                    and not said["must_nots"]
                    and said["complete"] is None
                )
            )
        ):
            return False
        seen.add(cast("str", said["id"]))
        delivered: list[object] = []
        for delivery in cast("list[object]", said["options"]):
            if not _fits(delivery, _DELIVERY):
                return False
            stated = cast("dict[str, object]", delivery)
            if (
                not cast("str", stated["name"]).strip()
                or not 0 <= cast("int", stated["degree"]) <= 10
            ):
                return False
            delivered.append(stated["option"])
        which = _all_different(delivered)
        if which is None or not which <= options:
            return False
    return True


def _listed(value: object) -> list[object]:
    """A list as it is, read as a list of anything."""
    return cast("list[object]", value)


def _is_a_stretch(value: object) -> bool:
    """Whether a value is the stretch of each day of a WANT for each day or of a limit for
    each day, as the FILE writes it."""
    if not _fits(value, _EACH_DAY):
        return False
    parts = cast("dict[str, object]", value)
    return (
        _CLOCK.fullmatch(cast("str", parts["from"])) is not None
        and _CLOCK.fullmatch(cast("str", parts["until"])) is not None
        and is_a_time_zone(cast("str", parts["time_zone"]))
        and all(parts[end] is None or _is_a_date(parts[end]) for end in ("first_day", "last_day"))
    )


def _fits(value: object, shape: _Shape) -> bool:
    """Whether a value is a record with exactly these parts, each of its kind."""
    if not isinstance(value, dict):
        return False
    record = cast("dict[object, object]", value)
    if set(record) != set(shape):
        return False
    for name, kinds in shape.items():
        held = record[name]
        # In Python a yes or no is a number too. Here it is one only where a yes or no is asked.
        asked = kinds if isinstance(kinds, tuple) else (kinds,)
        if isinstance(held, bool) and bool not in asked:
            return False
        if not isinstance(held, kinds):
            return False
    return True


def _object_ids(objects: object) -> frozenset[str]:
    """The ids that the OBJECTs of a TRIP give themselves. ``_are_objects`` checks the rest."""
    ids: list[str] = []
    for each in cast("list[object]", objects):
        named = cast("dict[str, object]", each).get("id") if isinstance(each, dict) else None
        if isinstance(named, str):
            ids.append(named)
    return frozenset(ids)


def _ids(records: object) -> frozenset[str] | None:
    """The ids of the PERSONs or of the PLACEs, or None where the records are not such a list.

    Each has a name that is more than blank, as the format asks.
    """
    ids: list[str] = []
    for record in cast("list[object]", records):
        if not _fits(record, _NAMED):
            return None
        named = cast("dict[str, str]", record)
        if not named["name"].strip():
            return None
        ids.append(named["id"])
    return frozenset(ids) if len(set(ids)) == len(ids) else None


def _the_days(days: object) -> list[dict[str, object]] | None:
    """The stretches of days as a page is sent them, or None where they are not that.

    Each has the date of a real day, and opens and closes within the 24 hours of its clock.
    """
    found: list[dict[str, object]] = []
    for day in cast("list[object]", days):
        if not _fits(day, _DAY):
            return None
        said = cast("dict[str, object]", day)
        opens, closes = cast("int", said["opens"]), cast("int", said["closes"])
        offset = said["offset"]
        if not _is_a_date(said["date"]) or not 0 <= opens <= closes <= _A_DAY:
            return None
        if not (offset is None or _OFFSET.fullmatch(cast("str", offset))):
            return None
        found.append(said)
    return found if len(found) <= MOST_DAYS else None


def _is_a_date(written: object) -> bool:
    """Whether this is the date of a real day, written as 2027-05-15."""
    if not isinstance(written, str) or not _DATE.fullmatch(written):
        return False
    try:
        date.fromisoformat(written)
    except ValueError:
        return False
    return True


def _is_a_time(time: object) -> bool:
    """Whether this is a time of a real day, as ``shown`` writes one, with or without its offset,
    and with the zone on whose clocks it is where it names one."""
    if not _fits(time, _TIME) and not (
        _fits(time, _ZONED) and is_a_time_zone(cast("dict[str, str]", time)["zone"])
    ):
        return False
    said = cast("dict[str, object]", time)
    written, offset = cast("str", said["at"]), said["offset"]
    if not _AT.fullmatch(written) or not (offset is None or _OFFSET.fullmatch(cast("str", offset))):
        return False
    try:
        datetime.strptime(written, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return False
    return True


def _is_a_bound(bound: object, days: list[dict[str, object]]) -> bool:
    """Whether this is when a TRIP starts or ends, or None for a TRIP that does not say."""
    if bound is None:
        return True
    if not _fits(bound, _BOUND):
        return False
    said = cast("dict[str, object]", bound)
    day, second = said["day"], said["second"]
    if not _is_a_time({"at": said["at"], "offset": said["offset"]}):
        return False
    if not cast("str", said["record"]):
        return False
    if isinstance(day, int) and isinstance(second, int):
        if not 0 <= day < len(days):
            return False
        return cast("int", days[day]["opens"]) <= second <= cast("int", days[day]["closes"])
    return day is None and second is None


def _is_a_step(
    step: object,
    persons: frozenset[str],
    places: frozenset[str],
    days: list[dict[str, object]],
    planned: bool,
    cut: bool,
) -> bool:
    """Whether this is a step of such a TRIP.

    A step of an ITINERARY has a time. Where there is no ITINERARY, every step is an OPTION,
    and a LOCK names each PERSON who takes part. An OPTION and a WAY that the FILE lists have
    a name, and a WAY that it does not list has none. An OPTION of an ITINERARY can have
    nobody in it: a luggage service carries the bags while everybody is somewhere else.
    """
    if not _fits(step, _STEP):
        return False
    said = cast("dict[str, object]", step)
    takers = _all_different(said["persons"])
    locked = _all_different(said["locked"])
    alone = planned and said["option"] is not None
    if takers is None or locked is None or not takers <= persons or not (takers or alone):
        return False
    if _all_different(said["records"]) is None:
        return False
    option, way, name = said["option"], said["way"], said["name"]
    start, end, latest = said["start"], said["end"], said["latest"]
    # Only an OPTION with no fixed start, before a plan, has windows drawn.
    windows = cast("list[object]", said["windows"])
    if windows and (planned or option is None or start is not None):
        return False
    for window in windows:
        if not _fits(window, _DRAWN_WINDOW):
            return False
        drawn = cast("dict[str, object]", window)
        if not (_is_a_time(drawn["from"]) and _is_a_time(drawn["to"])):
            return False
        if not _are_parts(cast("list[object]", drawn["parts"]), days, drawn["from"], True, cut):
            return False
    return (
        (option is None or way is None)
        and (name is None) is (option is None and way is None)
        and (name is None or bool(cast("str", name).strip()))
        and said["from"] in places
        and said["to"] in places
        and locked <= takers
        and (start is not None if planned else option is not None and locked == takers)
        and (start is None or _is_a_time(start))
        and (end is None or (start is not None and _is_a_time(end)))
        and (latest is None or (end is not None and _is_a_time(latest)))
        and (
            said["arrive_by"] is None
            or (planned and option is not None and bool(takers) and _is_a_time(said["arrive_by"]))
        )
        and (
            said["at_arrival"] is None
            or (said["arrive_by"] is not None and bool(cast("str", said["at_arrival"]).strip()))
        )
        and _is_own(said["own"], start, end)
        and _are_parts(cast("list[object]", said["parts"]), days, start, end is not None, cut)
    )


def _is_own(own: object, start: object, end: object) -> bool:
    """Whether this is when a step happens on its own clocks, or None: a start that names its
    zone where the step has a start, and an end that does where it has an end."""
    if own is None:
        return True
    if not _fits(own, _OWN) or start is None:
        return False
    said = cast("dict[str, object]", own)
    times = [said["start"], *([] if said["end"] is None else [said["end"]])]
    return (said["end"] is None) is (end is None) and all(
        _fits(each, _ZONED) and _is_a_time(each) for each in times
    )


def _all_different(ids: object) -> frozenset[str] | None:
    """These ids as a set, or None where they are not a list of ids that are all different."""
    listed = cast("list[object]", ids)
    if not all(isinstance(each, str) for each in listed):
        return None
    found = frozenset(cast("list[str]", listed))
    return found if len(found) == len(listed) else None


def _are_parts(
    parts: list[object],
    days: list[dict[str, object]],
    start: object,
    has_an_end: bool,
    cut: bool,
) -> bool:
    """Whether these are the parts of one step, each in a later stretch than the one before.

    A step with a time has a part, unless days are left out. Its first part begins the step,
    on the date and at the time of day of its start. Only its last part can end it. A step
    with no known end has one part, with no length. A step with no time has no part.
    """
    if start is None:
        return not parts
    if not parts:
        return cut
    before = -1
    for position, part in enumerate(parts):
        if not _fits(part, _PART):
            return False
        said = cast("dict[str, int]", part)
        if not before < said["day"] < len(days):
            return False
        day = days[said["day"]]
        opens, closes = cast("int", day["opens"]), cast("int", day["closes"])
        if not opens <= said["from"] <= said["to"] <= closes:
            return False
        if said["begins"] is not (position == 0) or (said["ends"] and position < len(parts) - 1):
            return False
        before = said["day"]
    first = cast("dict[str, int]", parts[0])
    at = datetime.strptime(cast("dict[str, str]", start)["at"], "%Y-%m-%dT%H:%M:%S")
    on_its_day = days[first["day"]]["date"] == at.date().isoformat()
    at_its_time = first["from"] == at.hour * 3600 + at.minute * 60 + at.second
    with_no_end = has_an_end or (
        len(parts) == 1 and first["from"] == first["to"] and not first["ends"]
    )
    return on_its_day and at_its_time and with_no_end
