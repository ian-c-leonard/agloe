"""A Report as JSON and in plain words.

The JSON has the shape of the expected results beside the examples. The words are for a person:
the plan with its times, or the FACTs and DECISIONs that clash, or what the FILE would have to
say for the TRIP to work. Times are shown on the clocks of the first time zone the FILE names,
and the words name that zone. Where those clocks change during the times shown, each time also
gives its offset from UTC.

Timing warnings appear under the step at risk. A minimum time across steps belongs to the plan.
"""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from itertools import groupby
from typing import TypedDict

from agloe.answers import (
    KINDS_OF_TERMS,
    Answer,
    Bet,
    CapRow,
    Carried,
    Cover,
    Deadline,
    Expiry,
    Holding,
    Missing,
    Opening,
    PersonCapRow,
    Plan,
    Report,
    Supposed,
    as_seen,
    beyond_the_file,
    bought_if_needed,
    costs_at_any_time,
    costs_now,
    every_deadline,
    moving_now,
    not_accepted_at_any_time,
    not_accepted_now,
    one_each,
    openings,
    right_needed,
    term_at,
    unknown_now,
    with_no_expiry,
    with_no_terms,
)
from agloe.file import (
    AtLeast,
    AtMost,
    Availability,
    Booking,
    Cap,
    Choice,
    Complete,
    CompleteFor,
    CompleteNeedsRightFor,
    CompleteRequires,
    CompleteRequiresObject,
    CompleteRights,
    CompleteRightsFor,
    CompleteTransfers,
    Counted,
    Counts,
    Cutoff,
    Duration,
    EachDay,
    End,
    File,
    FirstOf,
    GoingAhead,
    Has,
    Held,
    KnownFrom,
    Lock,
    Money,
    NeedsRight,
    NeedsRightFor,
    Now,
    ObjectStarts,
    Offer,
    Payment,
    PersonCap,
    Ranking,
    Rate,
    RefusesObject,
    Requires,
    RequiresObject,
    Satisfies,
    Split,
    Start,
    StartPreferred,
    StartsFrom,
    Term,
    TimeOfDay,
    TripEnd,
    TripStart,
    Untimed,
    Unwritable,
    Want,
    Window,
    WithObject,
    comes_twice,
    counted,
    length_written,
    local,
    written,
)
from agloe.lists import Lists, in_lists
from agloe.measures import ways_left
from agloe.names import to_show as _names
from agloe.reference import (
    Broken,
    Constraint,
    Itinerary,
    Step,
    Unknown,
    Where,
    asks_long_enough,
    starts_inside,
)

_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def date_name(day: date) -> str:
    """A date as the report writes it: Saturday 15 May 2027."""
    return f"{_DAYS[day.weekday()]} {day.day} {_MONTHS[day.month - 1]} {day.year}"


# What an answer says when it comes ahead of its Report. FEASIBLE promises no more than every
# FEASIBLE Report says: the WARNINGs are known only once the plan to show is chosen. INFEASIBLE
# leaves open whether the conflict turns on the BUDGETs, as the Report does until its last test.
_AHEAD = {
    Answer.FEASIBLE: [
        "FEASIBLE: this trip can work.",
        "",
        "The check is still choosing the plan to show. The report will say whether that plan"
        " is sure to hold, and what is still to buy.",
    ],
    Answer.INFEASIBLE: [
        "INFEASIBLE: this trip cannot work.",
        "",
        "The check is still working out which FACTs, WANTs and DECISIONs rule out every plan,"
        " and whether they do so only with the BUDGETs of this FILE.",
    ],
    Answer.UNDETERMINED: [
        "UNDETERMINED: the FILE does not say enough to tell.",
        "",
        "The check is still working out what the FILE would have to say for the trip to work.",
    ],
}


def answer_as_text(answer: Answer) -> str:
    """An answer given ahead of its Report, in plain words, ending with a line break."""
    return "\n".join(_AHEAD[answer]) + "\n"


def answer_as_json(answer: Answer) -> dict[str, object]:
    """An answer given ahead of its Report: the answer, and that the Report is unfinished."""
    return {"answer": answer.value, "unfinished": True}


def _sources(file: File) -> list[dict[str, str]]:
    """The sources, including those of FACTs that another outranks."""
    return [
        {
            "fact": f.fact,
            "at": written(f.at, file.zone),
            **{
                key: value
                for key, value in (
                    ("url", f.url),
                    ("person", f.person),
                    ("text", f.text),
                    ("evidence", f.evidence),
                )
                if value is not None
            },
        }
        for f in file.found
        if f.url or f.person or f.text
    ]


def _verify(file: File, report: Report) -> list[str]:
    used = set(report.relies_on) | set(report.conflict)
    # A conflict can name the start at its fixed time without naming the FACTs that fixed it.
    pending = list(used)
    while pending:
        for source in file.time_sources.get(pending.pop(), ()):
            if source not in used:
                used.add(source)
                pending.append(source)
    # An estimate can rule out a preferred appointment without appearing in the plan.
    used.update(f.id for f in file.facts if isinstance(f, Availability) and f.unavailable)
    return [f.fact for f in file.found if f.fact in used and f.evidence in ("estimated", "assumed")]


class _DayCoverage(TypedDict):
    want: str
    zone: str
    count: int
    first: str | None
    last: str | None
    partial: list[str]


def _day_coverage(file: File) -> list[_DayCoverage]:
    """Even for a very long TRIP, the dates that count make one range."""

    def iso(day: int) -> str:
        return date.fromordinal(day).isoformat()

    coverage: list[_DayCoverage] = []
    for want in file.wants:
        if want.at_least is None or want.at_least.stretch is None:
            continue
        each = want.at_least.stretch
        days = file.days_from_below(each)
        coverage.append(
            {
                "want": want.id,
                "zone": each.zone,
                "count": len(days),
                "first": iso(days[0]) if days else None,
                "last": iso(days[-1]) if days else None,
                "partial": [iso(day) for day in file.partial_days(each)],
            }
        )
    return coverage


def _bookings_to_check(file: File) -> list[Booking]:
    """BOOKINGs to check after a notice, even when only one part is affected."""
    if not file.unavailable:
        return []
    return [
        f
        for f in file.facts
        if isinstance(f, Booking)
        and f.id not in file.reconcile
        and not file.unavailable.isdisjoint(f.options)
    ]


def _scope_in_words(file: File, report: Report, clock: Clock) -> list[str]:
    lines: list[str] = []
    for fact in file.facts:
        if isinstance(fact, Availability) and fact.unavailable:
            lines.append(f"  {fact.id} — {file.option(fact.option).name} is UNAVAILABLE.")
    for booking in _bookings_to_check(file):
        lines.append(f"  Check BOOKING {booking.id}. The notice settles no payment.")
        if booking.paid:
            paid = _payments(file, clock, booking, _names(file.persons), _names(file.budgets))
            lines.append(f"    Payments for {booking.id}: {paid}.")
    verify = set(_verify(file, report))
    for row in _sources(file):
        citation = ", ".join(
            json.dumps(row[k], ensure_ascii=False) for k in ("text", "person", "url") if k in row
        )
        action = "Verify " if row["fact"] in verify else ""
        lines.append(
            f"  {action}{row['fact']} ({row.get('evidence', 'unmarked')}, found {row['at']})"
            f" — {citation}"
        )
    for day in _day_coverage(file):
        dates = "no full stretches"
        if day["count"]:
            dates = (
                str(day["first"]) if day["count"] == 1 else f"{day['first']} through {day['last']}"
            )
        excluded = ""
        if day["partial"]:
            excluded = " Excluded partial stretches on " + ", ".join(day["partial"]) + "."
        lines.append(f"  {day['want']} ({day['zone']}) covers {dates}.{excluded}")
    return ["", "Sources and dates covered", *lines] if lines else []


def as_json(
    file: File,
    report: Report,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> dict[str, object]:
    """The Report in the shape of the expected results beside the examples.

    ``set_starts`` names the OPTIONs whose start the plan shown sets, where the OPTIMIZER
    shows a plan that sets starts, and ``set_lengths`` those whose length it sets.
    """
    out = said_of_the_answer(file, report, set_starts, set_lengths)
    if file.in_words:
        # The WANTs in words only, which nothing checks, with who holds each and how.
        out["in_words"] = [
            {"want": want.id, "words": want.words, "holders": _holders_as_json(file, want)}
            for want in file.in_words
        ]
    if sources := _sources(file):
        out["sources"] = sources
        if verify := _verify(file, report):
            out["verify"] = verify
    if days := _day_coverage(file):
        out["day_coverage"] = days
    out.update(_terms_as_json(file, report.in_no_plan))
    out["ways_left"] = _ways_left_as_json(file)
    if _offers_state_terms(file):
        out["offer_terms"] = _offer_terms_as_json(file)
    if report.variants:
        # The report on each VARIANT, in the order asked, after everything about the TRIP.
        out["variants"] = [_variant_as_json(file, each) for each in report.variants]
    if file.unavailable:
        out["unavailable"] = sorted(file.unavailable)
    if pending := [*file.reconcile, *(booking.id for booking in _bookings_to_check(file))]:
        out["reconcile"] = pending
        out["commitments"] = known_money(file, report)
    if file.replaced_records:
        # The PERSONs, PLACEs, OPTIONs, WAYs, BUDGETs, CAPABILITIES and OBJECTs that another
        # replaces, in the order of the FILE's lists, each with the records read without it.
        out["replaced_records"] = [
            {
                "record": each.record,
                "kind": each.kind,
                "by": list(each.by),
                "with": list(each.records),
            }
            for each in file.replaced_records
        ]
    if file.replaced:
        # The WANTs that the report reads the FILE without, in the FILE's order, each with the
        # WANTs that replace it and the FACTs and WANTs about it alone.
        out["replaced"] = [
            {
                "want": each.want.id,
                "by": list(each.by),
                "with": [*(fact.id for fact in each.facts), *(want.id for want in each.wants)],
            }
            for each in file.replaced
        ]
    if file.restated:
        # The entries of holders that the report reads the FILE without, in the FILE's order:
        # each by its place among the WANT's holders, with the place of the entry that holds.
        out["outranked_holders"] = [
            {
                "want": each.entry.want,
                "person": each.entry.person,
                "entry": each.entry.entry,
                "by": each.by.entry,
            }
            for each in file.restated
        ]
    if file.untimed:
        # The FACTs that count a time from a moment that nobody knows yet, in the FILE's order,
        # each with how it counts each such time. The report reads the FILE without them.
        out["untimed"] = [
            {"fact": each.fact.id, "waits": [_counted_as_json(counted) for counted in each.waits]}
            for each in file.untimed
        ]
    if file.trip_not_known():
        # The DECISIONs about when the TRIP starts and ends that count it from a moment that
        # nobody knows yet, each with how it counts it.
        out["trip_not_known"] = [
            {"decision": each.id, "waits": _counted_as_json(each.counted)}
            for each in file.trip_not_known()
            if each.counted is not None
        ]
    if file.outranked:
        # The FACTs that the report reads the FILE without, in the FILE's order.
        out["outranked"] = [
            {"fact": each.fact.id, "by": each.by, "replaced_by": list(each.replaced_by)}
            for each in file.outranked
        ]
    if file.undone:
        # The DECISIONs that the report reads the FILE without, in the order of those that undo.
        out["undone"] = [
            {
                "decision": each.decision.id,
                "by": each.by.id,
                "replaces": each.by.replaces,
                "why": each.by.why,
            }
            for each in file.undone
        ]
    return out


def said_of_the_answer(
    file: File,
    report: Report,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> dict[str, object]:
    """What a Report says of its answer, as JSON, without what it says of the FILE as a whole
    after that: the WANTs in words only, the terms, the ways left and what the FILE is read
    without. ``set_starts`` names the OPTIONs whose start the plan shown sets, and
    ``set_lengths`` those whose length it sets.

    Where a LOCK lists OPTIONs, the rest is about the TRIP with a LOCK on the one it takes,
    and ``firsts`` says which that is, after it all."""
    taken = file.taking(dict(report.firsts))
    out = _said_of_the_answer(taken, report, set_starts, set_lengths)
    if report.firsts:
        # Each LOCK that lists OPTIONs, with the one it takes: the first that is still
        # possible. Those it lists before it are not.
        out["firsts"] = [
            {"lock": lock, "takes": option, "not_possible": list(_before(file, lock, option))}
            for lock, option in report.firsts
        ]
    return out


def _before(file: File, lock: str, option: str) -> tuple[str, ...]:
    """The OPTIONs that a LOCK lists before this one."""
    listed = next(each.options for each in file.firsts if each.id == lock)
    return listed[: listed.index(option)]


def changed_choice_in_words(
    original: File, proposed: File, lock: str, before: str, after: str, variant: str | None = None
) -> str:
    """A continuing LOCK takes a different OPTION under the proposal."""
    persons = next(each.persons for each in original.firsts if each.id == lock)
    scope = f"VARIANT {variant}" if variant is not None else "TRIP"
    return (
        f"{scope} — {_people(original, persons)} ({lock}) — "
        f"{_name(original, before)} → {_name(proposed, after)}"
    )


def _firsts_in_words(file: File, report: Report) -> list[str]:
    """Each LOCK that lists OPTIONs, with the one it takes: the first that is still possible."""
    if not report.firsts:
        return []
    heading = "Each LOCK that lists OPTIONs takes the first of them that is still possible"
    if report.answer is Answer.UNDETERMINED:
        # A FACT found out later can rule that OPTION out: then the LOCK takes the next one.
        heading += (
            ". What this report says is about the trip with the LOCK on that OPTION. Where a"
            " FACT found out later rules the OPTION out, the LOCK takes the next of its list"
            " that is still possible"
        )
    lines = ["", f"{heading}:"]
    for lock, option in report.firsts:
        before = _before(file, lock, option)
        if not before:
            lines.append(f"  {lock} takes {_name(file, option)}, the first it lists.")
            continue
        persons = next(each.persons for each in file.firsts if each.id == lock)
        named = _listed([_name(file, each) for each in before], "or")
        lines.append(
            f"  {lock} takes {_name(file, option)}. No plan that might work has"
            f" {_people(file, persons)} in {named}."
        )
    return lines


def _said_of_the_answer(
    file: File,
    report: Report,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> dict[str, object]:
    """What ``said_of_the_answer`` says, of a FILE whose LOCKs each name one OPTION."""
    out: dict[str, object] = {"answer": report.answer.value}
    if report.answer is Answer.FEASIBLE:
        # What gives each PERSON their right. A place that covers an OBJECT is under
        # "to_buy", and with the OBJECT under "objects".
        rights: dict[str | None, dict[str, str]] = {}
        for cover in report.rights:
            if cover.person is not None:
                rights.setdefault(cover.option, {})[cover.person] = cover.by
        carried = _carried_in(report)
        out["itinerary"] = [
            {
                ("way" if step.option is None else "option"): step.option or step.way,
                **({} if step.option else {"from": step.origin, "to": step.destination}),
                "persons": list(step.persons),
                "start": written(step.start, file.zone),
                "end": None if step.end is None else written(step.end, file.zone),
                **({"rights": rights[step.option]} if step.option in rights else {}),
                **({"hands_over": dict(step.handed)} if step.handed else {}),
                **({"carries": carried[step.option]} if step.option in carried else {}),
            }
            for step in report.itinerary
        ]
        out["relies_on"] = list(report.relies_on)
        out["robust"] = report.robust
        if to_choose := _to_choose(file, report, set_starts):
            out["starts_to_choose"] = to_choose
        if chosen := _chosen(file, report, set_lengths):
            out["controllable"] = [option for option, _ in chosen]
        if report.supplies:
            out["requirements"] = [
                {
                    "option": supply.option,
                    "capability": supply.capability,
                    "of": supply.of,
                    "persons": list(supply.persons),
                }
                for supply in report.supplies
            ]
        if report.objects:
            out["objects"] = [
                {
                    "object": carried.object,
                    "path": [
                        {
                            "where": [_where_as_json(each) for each in stay.where],
                            "since": stay.since,
                            "how": stay.how,
                        }
                        for stay in carried.stays
                    ],
                    **{
                        key: [
                            {
                                "option": use.option,
                                "stated": use.stated,
                                "where": [_where_as_json(each) for each in use.where],
                            }
                            for use in carried.uses
                            if use.check == check
                        ]
                        for key, check in (("required_by", "requires"), ("refused_by", "refuses"))
                    },
                    "covered_in": [
                        {
                            "option": use.option,
                            "stated": use.stated,
                            "where": [_where_as_json(each) for each in use.where],
                            "booking": use.by,
                            **({"offer": use.offer} if use.offer is not None else {}),
                        }
                        for use in carried.uses
                        if use.by is not None or use.offer is not None
                    ],
                }
                for carried in report.objects
            ]
        if _to_buy(file, report):
            out["to_buy"] = [
                {
                    "option": option,
                    "offer": offer,
                    **_also_for(file, option, offer),
                    "persons": [cover.person for cover in covers if cover.person is not None],
                    **(
                        {"objects": [cover.object for cover in covers]}
                        if covers[0].object is not None
                        else {}
                    ),
                    **(
                        {"places": [list(sharing) for sharing in _shares(report.rights, covers)]}
                        if any(cover.place is not None for cover in covers)
                        else {}
                    ),
                    "only_if_needed": if_needed,
                    "price": _money_as_json(covers[0].price),
                    "budget": budget,
                    **({"shared_by": _shared_by_as_json(shared)} if shared else {}),
                }
                for (option, offer, budget, shared, if_needed), covers in _to_buy(
                    file, report
                ).items()
            ]
        if _together(report.rights):
            out["places_together"] = _together_as_json(report.rights)
        money = _money(file, report)
        if money is not None:
            out["money"] = {
                # One entry for each payment: a BOOKING that paid in parts has one for each.
                "paid": [
                    {
                        "booking": fact.id,
                        **_payment_as_json(file, part),
                    }
                    for fact in file.facts
                    if isinstance(fact, Booking)
                    for part in fact.paid or ()
                ],
                "not_stated": _with_no_payment(file),
                "totals": money_totals(file, report),
            }
    if report.at_worst:
        out["at_worst"] = [_broken_as_json(file, report, found) for found in report.at_worst]
    if report.conflict:
        out["conflict"] = list(report.conflict)
    listed = _in_lists(file, clock_for(file, report), report)
    if report.missing or report.before:
        if listed is not None:
            # Each case is all of some things plus one entry of each of some lists.
            out["missing_in_lists"] = _listed_as_json(file, listed)
        else:
            # A case that holds only before a time has that time as its last condition.
            untils = report.before or [None] * len(report.missing)
            out["missing"] = [
                [_thing_as_json(file, thing) for thing in _things(enough, until)]
                for enough, until in zip(report.missing, untils, strict=True)
            ]
        if _bets_of(report):
            # The report looks for one kind of BET, and a reader of the JSON is told so too.
            out["other_bets_may_exist"] = True
        if beyond := beyond_the_file(file, report):
            # The cases ask only about what the FILE lists, and these may make it work too.
            out["beyond_the_file"] = list(beyond)
    if report.caps:
        out["caps"] = [_cap_as_json(file, row) for row in report.caps]
    if report.person_caps:
        out["person_caps"] = [_person_cap_as_json(file, row) for row in report.person_caps]
    if report.plans and listed is None:
        out["plans"] = [_plan_as_json(file, plan) for plan in report.plans]
    if report.conflict and file.caps:
        held = [each for each in file.caps.values() if each.id in report.conflict]
        out["caps"] = [
            {
                "cap": each.id,
                "budget": each.budget,
                "currency": each.limit.currency,
                "limit": str(each.limit.amount),
            }
            for each in held
        ]
        out["payments"] = [
            {
                "booking": fact.id,
                **_payment_as_json(file, part),
            }
            for fact in file.facts
            if isinstance(fact, Booking) and fact.id in report.conflict
            for part in fact.paid or ()
        ]
        out["not_stated"] = [each for each in _with_no_payment(file) if each in report.conflict]
    if _turns_on_who_pays(report):
        out["budgets"] = [
            {
                "id": each.id,
                "persons": list(each.persons),
                **({"objects": list(each.objects)} if each.objects else {}),
                "currencies": list(each.currencies),
            }
            for each in file.budgets
        ]
    return out


def _ways_left_as_json(file: File) -> dict[str, object]:
    """The ways left as JSON, as "Ways left" says."""
    found = ways_left(file)
    return {
        "wants": [
            {
                "want": each.want,
                "options": list(each.stated),
                "might": list(each.might),
                "complete": each.complete,
            }
            for each in found.wants
        ],
        "travel": [
            {
                "origin": each.origin,
                "destination": each.destination,
                "options": list(each.options),
                "ways": list(each.ways),
                "complete": list(each.complete),
            }
            for each in found.travel
        ],
        "rights": [
            {
                "option": each.option,
                "places": each.places,
                "booked": list(each.booked),
                "complete": each.complete,
            }
            for each in found.rights
        ],
    }


def _variant_as_json(file: File, supposed: Supposed) -> dict[str, object]:
    """One VARIANT: its id, its name, its PINs as they were asked, and its report."""
    variant = next(each for each in file.variants if each.id == supposed.variant)
    return {
        "id": variant.id,
        "name": variant.name,
        "pins": [
            {"id": pin.id, "lock": pin.option, "persons": list(pin.persons)} for pin in variant.pins
        ],
        "report": as_json(file.supposing(variant), supposed.report),
    }


def _together(covers: Sequence[Cover]) -> dict[str, tuple[tuple[str, ...], ...]]:
    """The sets of OPTIONs where an OBJECT takes places together, for each OBJECT with several.

    Such an OBJECT is in one place at a time, and nobody knows where. So it takes the
    places of one set, and never of two.
    """
    return {
        cover.object: cover.together
        for cover in covers
        if cover.object is not None and cover.together
    }


def _together_as_json(covers: Sequence[Cover]) -> list[dict[str, object]]:
    return [
        {"object": thing, "options": [list(some) for some in sets]}
        for thing, sets in _together(covers).items()
    ]


def _together_in_words(file: File, name: str, sets: Sequence[Sequence[str]]) -> str:
    """Which places for one OBJECT have to be bought together at most, in words.

    ``name`` is the name to show for the OBJECT. Where each set is one OPTION, "or" joins
    their names. Otherwise each OPTION has its own "for", and a semicolon parts the sets: a
    name with a comma or a semicolon in it is shown in quotes.
    """
    if all(len(some) == 1 for some in sets):
        options = _listed([_name(file, some[0], "or") for some in sets], "or")
        return f"Of the places for {name}, at most one has to be bought: for {options}."
    groups = [", ".join(f"for {_name(file, option)}" for option in some) for some in sets]
    said = "; or ".join(groups)
    return f"Of the places for {name}, at most these have to be bought together: {said}."


def _cap_as_json(file: File, row: CapRow) -> dict[str, object]:
    """One cap with the amounts of its sum, each as text in the cap's currency."""
    cap = next(each for each in file.caps.values() if each.id == row.cap)
    places = -int(cap.limit.amount.as_tuple().exponent)
    owed = _still_to_pay(file, cap)
    return {
        "cap": cap.id,
        "budget": cap.budget,
        "currency": cap.limit.currency,
        "limit": str(cap.limit.amount),
        "paid": amount(row.paid - owed, places),
        "to_pay": amount(owed, places),
        "might_be_paid": [
            {"booking": booking, "amount": None if units is None else amount(units, places)}
            for booking, units in row.might
        ],
        "asked": list(row.asked),
        "to_buy": amount(row.to_buy, places),
        "to_buy_at_most_if_needed": amount(row.if_needed, places),
        "left": amount(row.left, places),
        **(
            {
                "left_for_places": [
                    {"offer": offer, "each": amount(units, places)} for offer, units in row.left_for
                ]
            }
            if row.left_for
            else {}
        ),
    }


def _still_to_pay(file: File, cap: Cap) -> int:
    """What the BOOKINGs charge to a cap for sure that is still to pay, in ten-thousandths. It is
    charged all the same: a cap's row gives it apart from what is paid."""
    return sum(
        part.money.units
        for fact in file.facts
        if isinstance(fact, Booking)
        for part in fact.paid or ()
        if part.still_to_pay
        and part.budget == cap.budget
        and part.money is not None
        and part.money.currency == cap.limit.currency
    )


def share_amount(units: Fraction, places: int) -> str:
    """An amount of ten-thousandths that can be a fraction, such as a third of a price, as
    text: as ``amount`` writes it where it is whole, and otherwise as a whole number and a
    fraction of one of its currency, with nothing rounded: 66 2/3."""
    if units.denominator == 1:
        return amount(int(units), places)
    worth = units / 10_000
    whole = worth.numerator // worth.denominator
    rest = worth - whole
    return f"{whole} {rest.numerator}/{rest.denominator}" if whole else f"{rest}"


def amount(units: int, places: int, shift: int = 0) -> str:
    """An amount of whole ten-thousandths as text, with at least so many decimal places. With
    ``shift``, the units are ten to the power of it times finer.

    It shows more where the amount needs them, so nothing is rounded.
    """
    whole, rest = divmod(units, 10 ** (4 + shift))
    digits = f"{rest:0{4 + shift}d}".rstrip("0")
    return f"{whole}.{digits.ljust(places, '0')}" if digits or places else str(whole)


def _turns_on_who_pays(report: Report) -> bool:
    """Whether a report needs the BUDGETs of the FILE beside it, to be checked against.

    An UNDETERMINED report does where a set asks for a price or for a BUDGET that can pay, and
    wherever the FILE has a cap. An INFEASIBLE one does where its records conflict only with
    the BUDGETs as the FILE lists them.
    """
    asked = {needed.unknown.what for enough in report.missing for needed in enough}
    return report.given_budgets or bool(report.plans) or bool(asked & {"price", "funding"})


@dataclass
class _Sums:
    """The money of one currency: what BOOKINGs state they paid, what they state is still to
    pay, with the ids of those BOOKINGs, and what the plan shown buys.

    ``if_needed`` holds the prices of the places it buys only if an OPTION turns out to need
    a right, or an OBJECT turns out to be there: those that ``bought_if_needed`` counts, so
    their sum is the most that such places can come to. The places bought come with the ids
    of their OFFERs.
    """

    paid: list[Decimal] = field(default_factory=list[Decimal])
    to_pay: list[Decimal] = field(default_factory=list[Decimal])
    owed: dict[str, None] = field(default_factory=dict[str, None])
    to_buy: list[Decimal] = field(default_factory=list[Decimal])
    if_needed: list[Decimal] = field(default_factory=list[Decimal])
    offers: dict[str, None] = field(default_factory=dict[str, None])
    offers_if_needed: dict[str, None] = field(default_factory=dict[str, None])
    might_be_there: bool = False  # a place for an OBJECT that only might be in its OPTION


def _money(file: File, report: Report) -> dict[str, _Sums] | None:
    """The money of a plan for each currency, or None where the FILE and the plan state none.

    That is where no BOOKING states a payment and the plan buys no place at a price above
    nothing. Every BOOKING of the FILE that states a payment counts, used or not: the money
    is spent. A payment or a price of nothing counts in no currency, so the result can be
    empty.
    """
    money: dict[str, _Sums] = {}
    stated = False
    for fact in file.facts:
        if isinstance(fact, Booking) and fact.paid is not None:
            stated = True
            for part in fact.paid:
                if part.money is None or not part.money.amount:
                    continue
                sums = money.setdefault(part.money.currency, _Sums())
                if part.still_to_pay:
                    sums.to_pay.append(part.money.amount)
                    sums.owed[fact.id] = None
                else:
                    sums.paid.append(part.money.amount)
    bought = one_each(
        cover
        for cover in report.rights
        if cover.to_buy and cover.price is not None and cover.price.amount
    )
    for cover in bought:
        if cover.price is None:
            continue
        sums = money.setdefault(cover.price.currency, _Sums())
        if right_needed(file, cover) is None:
            sums.offers_if_needed[cover.by] = None
            sums.might_be_there = sums.might_be_there or cover.might
        else:
            sums.to_buy.append(cover.price.amount)
            sums.offers[cover.by] = None
    for currency, sums in money.items():
        theirs = [cover for cover in bought if cover.price and cover.price.currency == currency]
        sums.if_needed += [c.price.amount for c in bought_if_needed(file, theirs) if c.price]
    return money if money or stated else None


def _added(amounts: Sequence[Decimal]) -> str:
    """The sum of amounts, as text. It is exact whatever decimal settings the caller has.

    The amounts are added as whole ten-thousandths. The sum shows as many decimal places as
    the amount that states the most.
    """
    places = units = 0
    for amount in amounts:
        _, digits, exponent = amount.as_tuple()
        shift = int(exponent)
        places = max(places, -shift)
        units += int("".join(str(digit) for digit in digits)) * 10 ** (4 + shift)
    whole, rest = divmod(units, 10**4)
    return f"{whole}.{rest:04d}"[: len(str(whole)) + 1 + places] if places else str(whole)


def _with_no_payment(file: File) -> list[str]:
    """Each BOOKING that states no payment, in the FILE's order."""
    return [fact.id for fact in file.facts if isinstance(fact, Booking) and fact.paid is None]


type _Buying = tuple[str, str, str | None, tuple[tuple[str, Money], ...], bool]
"""What a group of purchases has in common: the OPTION, the OFFER, the BUDGET that pays, the
BUDGETs that share the price with what each pays, and whether the right has to be bought only
if it turns out to be needed."""


def _to_buy(file: File, report: Report) -> dict[_Buying, list[Cover]]:
    """Who still has to buy a right, for each OPTION, each OFFER it is from and each way to pay.

    A way to pay is a BUDGET, or BUDGETs that share the price with what each pays. An OFFER
    for OBJECTs has the OBJECTs that still need a right. With each group comes whether the
    right has to be bought only if it turns out to be needed. That is the same for all the
    PERSONs of an OPTION, and it can differ from one OBJECT to the next.
    """
    buyers: dict[_Buying, list[Cover]] = {}
    for cover in report.rights:
        # A place of an OFFER for several OPTIONs is bought where it is bought first.
        if cover.to_buy and cover.again is None:
            if_needed = right_needed(file, cover) is None
            key = (cover.option, cover.by, cover.budget, cover.shared_by, if_needed)
            buyers.setdefault(key, []).append(cover)
    return buyers


def _also_for(file: File, option: str, offer: str) -> dict[str, list[str]]:
    """For the report as JSON: the other OPTIONs that a place of an OFFER for several OPTIONs
    gives a right to, in the FILE's order. Nothing for an OFFER for one OPTION."""
    sold = next(fact for fact in file.facts if isinstance(fact, Offer) and fact.id == offer)
    others = [each for each in _in_file_order(file, sold) if each != option]
    return {"also_for": others} if others else {}


def _shared_by_as_json(shared: Sequence[tuple[str, Money]]) -> list[dict[str, str]]:
    """The BUDGETs that share a price, each with what it pays, for the report as JSON."""
    return [{"budget": budget, **(_money_as_json(part) or {})} for budget, part in shared]


def _shares_in_words(shared: Sequence[tuple[str, Money]], pots: Mapping[str, str]) -> str:
    """What each BUDGET pays of a price they share, in words: Alex's card pays 150.00 USD and
    Sam's card pays 50.00 USD."""
    return _listed([f"{pots[budget]} pays {part}" for budget, part in shared])


def _limit(file: File, limit: AtMost) -> str:
    """What a limit allows, in words: at most 2 OPTIONs that SATISFY a museum visit, or, on
    the time spent, at most 4 h of OPTIONs that SATISFY a museum visit.

    A limit for each day says so, and names its stretch and its clocks: at most 1 OPTION that
    SATISFIES dinner on any one day, from 5:00 pm until 2:00 am the next day by the clocks of
    America/Chicago. With the first or the last of its days, it names them: on any one day
    from Friday 2 April 2027 up to Sunday 4 April 2027, from 5:00 pm until 2:00 am the next
    day by the clocks of America/Chicago.
    """
    if limit.seconds is not None:
        options = f"{_span(limit.seconds)} of OPTIONs that SATISFY"
    elif limit.times == 1:
        options = "1 OPTION that SATISFIES"
    else:
        options = f"{limit.times} OPTIONs that SATISFY"
    each = limit.stretch
    if each is None:
        return f"at most {options} {_want(file, limit.of)}"
    return f"at most {options} {_want(file, limit.of)} on any one day{_days_of_a_limit(each)}"


def _days_of_a_limit(each: EachDay) -> str:
    """The days of a limit for each day, or of one from below, and their stretch, in words,
    after "on any one day" or "on each day of the TRIP": from Friday 2 April 2027 up to
    Sunday 4 April 2027, from 5:00 pm until 2:00 am the next day by the clocks of
    America/Chicago."""
    first, last = (
        None if day is None else date_name(date.fromordinal(day)) for day in (each.first, each.last)
    )
    days = ("" if first is None else f" from {first}") + ("" if last is None else f" up to {last}")
    later = " the next day" if each.ends <= each.starts else ""
    stretch = f"from {of_the_clock(each.starts)} until {of_the_clock(each.ends)}{later}"
    return f"{days}, {stretch} by the clocks of {each.zone}"


def _at_least(file: File, limit: AtLeast) -> str:
    """What a limit from below asks, in words: at least 2 OPTIONs that SATISFY a museum
    visit, or, on the time spent, at least 4 h of OPTIONs that SATISFY a museum visit.

    A limit for each day says so, and names its stretch and its clocks, as a limit for each
    day does: at least 8 h of OPTIONs that SATISFY a bed on each day of the TRIP, from 3:00
    pm until 6:00 am the next day by the clocks of America/Chicago.
    """
    if limit.seconds is not None:
        asked = f"at least {_span(limit.seconds)} of OPTIONs that SATISFY {_want(file, limit.of)}"
    elif limit.times == 1:
        asked = f"at least 1 OPTION that SATISFIES {_want(file, limit.of)}"
    else:
        asked = f"at least {limit.times} OPTIONs that SATISFY {_want(file, limit.of)}"
    if limit.stretch is None:
        return asked
    return f"{asked} on each day of the TRIP{_days_of_a_limit(limit.stretch)}"


def _counting(file: File, counts: Counts) -> str:
    """What a WANT that counts prefers, in words: more OPTIONs that SATISFY a temple, where 1
    is too few and 4 are fine, or with no counts, more OPTIONs that SATISFY a temple. Of time:
    less time in OPTIONs that SATISFY a drive, where 3 h is fine and 6 h is too much, or more
    time in OPTIONs that SATISFY a soak, where 1 h is too little and 3 h is fine. Near a count:
    about 3 OPTIONs that SATISFY a temple, give or take 2. For each day: more time in OPTIONs
    that SATISFY a bed on each day of the TRIP, from 3:00 pm until 6:00 am the next day by the
    clocks of America/Chicago, where 6 h is too little and 8 h is fine."""

    def are(count: int) -> str:
        return f"{count} {'is' if count == 1 else 'are'}"

    of = _want(file, counts.of)
    if counts.stretch is not None:
        of = f"{of} on each day of the TRIP{_days_of_a_limit(counts.stretch)}"

    if counts.more is None and counts.fine is not None:
        named = "OPTION that SATISFIES" if counts.fine == 1 else "OPTIONs that SATISFY"
        what = f"about {counts.fine} {named} {_want(file, counts.of)}"
        return what if counts.spread is None else f"{what}, give or take {counts.spread}"
    if counts.time and counts.more:
        what = f"more time in OPTIONs that SATISFY {of}"
        if counts.fine is None or counts.too is None:
            return what
        return f"{what}, where {_span(counts.too)} is too little and {_span(counts.fine)} is fine"
    if counts.time:
        what = f"less time in OPTIONs that SATISFY {of}"
        if counts.fine is None or counts.too is None:
            return what
        return f"{what}, where {_span(counts.fine)} is fine and {_span(counts.too)} is too much"
    which = "more" if counts.more else "fewer"
    what = f"{which} OPTIONs that SATISFY {of}"
    if counts.fine is None or counts.too is None:
        return what
    too = f"{are(counts.too)} too {'few' if counts.more else 'many'}"
    fine = f"{are(counts.fine)} fine"
    first, then = (too, fine) if counts.more else (fine, too)
    return f"{what}, where {first} and {then}"


def _starting(file: File, preferred: StartPreferred) -> str:
    """What a preference about the time of day prefers, in words: OPTIONs that SATISFY dinner
    starting later, where 6:00 pm is too early and 7:30 pm is fine, by the clocks of
    America/Chicago. With no times: OPTIONs that SATISFY dinner starting later, by the clocks
    of America/Chicago. Near a time: OPTIONs that SATISFY dinner starting near 7:30 pm, give or
    take 1 h, by the clocks of America/Chicago. About when an OPTION is over: OPTIONs that
    SATISFY dinner over earlier, where 8:30 pm is fine and 9:30 pm is too late, by the clocks
    of America/Chicago, or over later, where 5:00 pm is too early and 6:30 pm is fine."""
    clocks = f"by the clocks of {preferred.zone}"
    if preferred.later is None and preferred.fine is not None:
        what = f"OPTIONs that SATISFY {_want(file, preferred.of)} starting near"
        what = f"{what} {of_the_clock(preferred.fine)}"
        if preferred.spread is None:
            return f"{what}, {clocks}"
        return f"{what}, give or take {_span(preferred.spread)}, {clocks}"
    which = "later" if preferred.later else "earlier"
    what = f"OPTIONs that SATISFY {_want(file, preferred.of)} starting {which}"
    if preferred.ends:
        what = f"OPTIONs that SATISFY {_want(file, preferred.of)} over {which}"
    if preferred.fine is None or preferred.too is None:
        return f"{what}, {clocks}"
    fine = f"{of_the_clock(preferred.fine)} is fine"
    if preferred.later:
        first, then = f"{of_the_clock(preferred.too)} is too early", fine
    else:
        first, then = fine, f"{of_the_clock(preferred.too)} is too late"
    return f"{what}, where {first} and {then}, {clocks}"


def _end_times(ends: TimeOfDay) -> tuple[str, str]:
    """The earliest and latest permitted end, in words, empty for an open bound."""
    since = "" if ends.earliest is None else of_the_clock(ends.earliest)
    if ends.first is not None:
        day = date_name(date.fromordinal(ends.first))
        since = f"{day} begins" if ends.earliest is None else f"{since} on {day}"
    by = "" if ends.latest is None else of_the_clock(ends.latest)
    if ends.last is not None:
        day = date_name(date.fromordinal(ends.last))
        by = f"the end of {day}" if ends.latest is None else f"{by} on {day}"
    return since, by


def _times_of_day(file: File, starts: TimeOfDay) -> str:
    """What a WANT about the time of day rules out, in words: no OPTION that SATISFIES dinner
    and starts before 7:00 pm, by the clocks of America/Chicago. With dates, it names them:
    no OPTION that SATISFIES Nara and starts on another date than Monday 5 April 2027. For a
    WANT about when an OPTION is over: no OPTION that SATISFIES a show and runs past 10:30 pm,
    and with its date: past 11:00 pm on Friday 9 April 2027, or past the end of that date. Or
    no OPTION that SATISFIES sleep and is over before 7:00 am, and with its date: before 7:00
    am on Friday 9 April 2027, or before that date begins."""
    want = _want(file, starts.of)
    if starts.ends:
        since, by = _end_times(starts)
        breaks: list[str] = []
        if by:
            breaks.append(f"runs past {by}")
        if since:
            breaks.append(f"is over before {since}")
        ruled_out = " or ".join(breaks)
        return f"no OPTION that SATISFIES {want} and {ruled_out}, by the clocks of {starts.zone}"
    earliest, latest = (
        None if seconds is None else of_the_clock(seconds)
        for seconds in (starts.earliest, starts.latest)
    )
    outside: list[str] = []
    if earliest is None and latest is not None:
        outside.append(f"after {latest}")
    elif latest is None and earliest is not None:
        outside.append(f"before {earliest}")
    elif (
        starts.latest is not None
        and starts.earliest is not None
        and starts.latest < starts.earliest
    ):
        outside.append(f"after {latest} and before {earliest}")
    elif earliest is not None:
        outside.append(f"before {earliest} or after {latest}")
    first, last = (
        None if day is None else date_name(date.fromordinal(day))
        for day in (starts.first, starts.last)
    )
    if first is not None and first == last:
        outside.append(f"on another date than {first}")
    elif first is not None and last is not None:
        outside.append(f"on a date before {first} or after {last}")
    elif first is not None:
        outside.append(f"on a date before {first}")
    elif last is not None:
        outside.append(f"on a date after {last}")
    return (
        f"no OPTION that SATISFIES {want} and starts {', or '.join(outside)}, by the clocks of"
        f" {starts.zone}"
    )


def of_the_clock(seconds: int) -> str:
    """A time of day, as seconds after midnight, as the report writes it: 7:00 pm."""
    hours, minutes = divmod(seconds // 60, 60)
    return f"{hours % 12 or 12}:{minutes:02d} {'am' if hours < 12 else 'pm'}"


def _ends_with_their_other_fact(file: File, records: tuple[str, ...]) -> list[tuple[str, str]]:
    """Each fixed end among the records of a conflict, with the other FACT of the two.

    The other FACT is the fixed start or the exact duration that the FILE states with the
    end. It is in the conflict too: without it the end has nothing to say, so the end alone
    is never a record that rules a plan out. They come in the FILE's order of the ends.
    """
    pairs: list[tuple[str, str]] = []
    for fact in file.facts:
        if not isinstance(fact, End) or fact.id not in records:
            continue
        other = file.start(fact.option) or file.duration(fact.option)
        if other is not None:
            pairs.append((fact.id, other.id))
    return pairs


def _to_choose(file: File, report: Report, set_starts: Collection[str] = ()) -> list[str]:
    """The OPTIONs of the plan shown whose start the planners choose, in the FILE's order,
    but those in ``set_starts``, whose start the plan sets.

    No record says when they start: the plan shows each at the time that the fixed rule for
    timing gives.
    """
    taken = {step.option for step in report.itinerary if step.option is not None}
    return [
        option.id
        for option in file.options
        if option.id in taken
        and option.id not in set_starts
        and (found := file.start(option.id)) is not None
        and found.at is None
    ]


def _chosen(file: File, report: Report, set_lengths: Collection[str] = ()) -> list[tuple[str, int]]:
    """The OPTIONs of the plan shown with a CONTROLLABLE duration, in the FILE's order, but
    those in ``set_lengths``, whose length the plan sets.

    Each comes with how long it takes in the plan: the shortest with which the plan works.
    """
    took = {
        step.option: step.end - step.start
        for step in report.itinerary
        if step.option is not None and step.end is not None
    }
    return [
        (option.id, took[option.id])
        for option in file.options
        if option.id in took
        and option.id not in set_lengths
        and (found := file.duration(option.id)) is not None
        and found.controllable
    ]


def _set_lengths(file: File, report: Report, set_lengths: Collection[str]) -> list[tuple[str, int]]:
    """The OPTIONs of the plan shown whose length the plan sets, in the FILE's order, each with
    how long it takes in the plan."""
    took = {
        step.option: step.end - step.start
        for step in report.itinerary
        if step.option is not None and step.end is not None
    }
    return [
        (option.id, took[option.id])
        for option in file.options
        if option.id in took and option.id in set_lengths
    ]


def _set_for(file: File, options: Collection[str]) -> str:
    """What a plan sets the lengths of these OPTIONs for, in words: a WANT for more time that
    somebody likes, where a FACT says that one of them SATISFIES the WANT that it names, one
    that such an OPTION is over later, where one of them might SATISFY it, or both."""
    time = later = False
    for want in file.wants:
        counts, preferred = want.counts, want.starts_preferred
        if not want.likes:
            continue
        for option in options:
            if counts is not None and counts.time and counts.more:
                time = time or file.says(option, counts.of) is True
            if preferred is not None and preferred.ends and preferred.later:
                later = later or file.says(option, preferred.of) is not False
    if time and later:
        return "a WANT for more time and one that it is over later"
    return "a WANT that it is over later" if later else "a WANT for more time"


def _added_up(file: File, report: Report) -> bool:
    """Whether the lengths of the plan shown might be added up toward the least time that a
    PERSON spends in OPTIONs that SATISFY a WANT: where a limit from below on the time spent
    that is a must might count two or more OPTIONs of the plan.

    Then one length can be shorter where one before it is longer, and each is the shortest
    with which the plan works given those before it in the FILE. Elsewhere each is the
    shortest by itself.
    """
    options = {step.option for step in report.itinerary if step.option is not None}
    return any(
        sum(file.says(option, want.at_least.of) is not False for option in options) > 1
        for want in file.wants
        if want.musts and want.at_least is not None and want.at_least.seconds is not None
    )


def _carried_in(report: Report) -> dict[str | None, list[str]]:
    """The OBJECTs that are carried in each OPTION of the plan shown, in the report's order.

    An OBJECT is carried where the travelers choose that, and where it goes along with no
    choice: the OPTION requires it and carries it. Either way it is in the OPTION from its
    start. An OBJECT that only might go along is not among them.
    """
    carried: dict[str | None, list[str]] = {}
    for thing in report.objects:
        for stay in thing.stays:
            if stay.how == "carried":
                carried.setdefault(stay.since, []).append(thing.object)
    return carried


def _where_as_json(where: Where) -> dict[str, str | None]:
    """Where an OBJECT is: the PERSON who has it, the PLACE where it lies, or the OPTION it is in.

    A PLACE of null is somewhere the FILE does not name.
    """
    if where.option is not None:
        return {"option": where.option}
    return {"person": where.person} if where.person is not None else {"place": where.place}


def _money_as_json(price: Money | None) -> dict[str, str] | None:
    return None if price is None else {"amount": str(price.amount), "currency": price.currency}


def _payment_as_json(file: File, part: Payment) -> dict[str, object]:
    """One payment of a BOOKING: its amount and currency, null where the FILE does not state
    them, the BUDGET and the PERSON who paid, null where it names none, whether the money
    came from none of the FILE's BUDGETs, and when it is due, null where it is paid already:
    the time ``at`` which it is, null where nobody knows it yet, and how the FILE ``stated``
    it where it counts from another moment."""
    due: dict[str, object] | None = None
    if part.still_to_pay:
        due = {
            "at": None if part.due is None else written(part.due, file.zone),
            **({} if part.due_counted is None else {"stated": _counted_as_json(part.due_counted)}),
        }
    return {
        **(_money_as_json(part.money) or {"amount": None, "currency": None}),
        "budget": part.budget,
        "by": part.by,
        "outside_budgets": part.outside,
        "due": due,
    }


def _broken_as_json(file: File, report: Report, found: Broken) -> dict[str, object]:
    """One broken CONSTRAINT. At a WAY, ``step`` is the position of that step in the itinerary."""
    out: dict[str, object] = {"constraint": found.constraint.value}
    if found.step is None:
        out["option"] = found.option
    else:
        step = report.itinerary[found.step]
        out["step"] = found.step
        out["way"], out["from"], out["to"] = step.way, step.origin, step.destination
        out["start"] = written(step.start, file.zone)
    out["persons"] = list(found.persons)
    out["late"] = None if found.late is None else length_written(found.late)
    if found.want is not None:
        out["want"] = found.want
    if found.object is not None:
        out["object"] = found.object
    if found.sooner is not None:
        out["sooner"] = length_written(found.sooner)
    if found.might:
        out["might"] = True
    return out


def _plan_as_json(file: File, plan: Plan) -> dict[str, object]:
    """One plan for a case: who buys which place, and the sum for each cap."""
    return {
        "buys": [
            {
                "person": cover.person,
                **({"object": cover.object} if cover.object is not None else {}),
                "option": cover.option,
                "offer": cover.by,
                **_also_for(file, cover.option, cover.by),
                "price": _money_as_json(cover.price),
                "budget": cover.budget,
                **({"shared_by": _shared_by_as_json(cover.shared_by)} if cover.shared_by else {}),
                "only_if_needed": right_needed(file, cover) is None,
            }
            for cover in plan.buys
        ],
        **({"places_together": _together_as_json(plan.buys)} if _together(plan.buys) else {}),
        "caps": [_cap_as_json(file, row) for row in plan.caps],
    }


def _thing_as_json(file: File, thing: Missing | _Before) -> dict[str, object]:
    """One thing that a case needs: an unknown FACT, or that a time has not come yet."""
    if isinstance(thing, _Before):
        return {"what": "time", "before": written(thing.until, file.zone)}
    return _missing_as_json(file, thing)


def _listed_as_json(file: File, listed: _Listed) -> dict[str, object]:
    """The cases as all of some things plus one entry of each of some lists.

    Each entry holds what it ``needs``. A plan is under each entry of the first list, where
    those decide it, or once for every case.
    """
    found = listed.lists

    def plan_of(then: tuple[_Then, ...]) -> dict[str, object]:
        plan = then[0].plan if then else None
        return {} if plan is None else {"plan": _plan_as_json(file, plan)}

    return {
        "all_of": [_thing_as_json(file, thing) for thing in found.common],
        "one_from_each": [
            [
                {
                    "needs": [_thing_as_json(file, thing) for thing in entry.things],
                    **plan_of(entry.extra),
                }
                for entry in entries
            ]
            for entries in found.lists
        ],
        **plan_of(found.extra),
    }


def _missing_as_json(file: File, needed: Missing) -> dict[str, object]:
    unknown = needed.unknown
    out: dict[str, object] = {"what": unknown.what}
    if unknown.option is not None:
        out["option"] = unknown.option
    elif unknown.way is not None:
        out["way"] = unknown.way
    elif unknown.origin is not None:
        out["from"], out["to"] = unknown.origin, unknown.destination
    if unknown.want is not None:
        out["want"] = unknown.want
    if unknown.person is not None:
        out["person"] = unknown.person
    if unknown.what == "requirement":
        # The most the OPTION can require where the set asks nothing else. In a larger set,
        # what the set is enough with: the OPTION requires nothing.
        out["capability"] = unknown.about
        if needed.of is None:
            out["of"] = "none"
        else:
            out["of_at_most"] = needed.of
        return out
    if unknown.what == "has":
        out["capability"] = unknown.about
        return out
    if unknown.what in _ABOUT_AN_OBJECT:
        out["object"] = unknown.about
        if unknown.place is not None:
            out["place"] = unknown.place
        if unknown.what == "another transfer":
            # Each check of the OBJECT in one plan: an OPTION that requires it, so that it
            # has to be at hand, or one that refuses it, so that no PERSON may have it there.
            # With each comes whether the check already holds with what the FILE lists.
            # Nobody has worked out whether another transfer can make all of them hold.
            out["at_hand_for"] = [
                {"option": option, "check": check, "stated": stated, "covered": covered}
                for option, check, stated, covered in needed.at_hand_for
            ]
            # Where the OBJECT lies when the TRIP starts, and the OPTIONs that a FACT says
            # hand it over or carry it.
            if (place := _lies_at(file, unknown.about or "")) is not None:
                out["lies_at"] = place
            out["moved_by"] = _moved_by(file, unknown.about or "")
            out["settled"] = False
        return out
    if unknown.about is not None:
        # What a BOOKING charged, the price of an OFFER or that it is open, or a BUDGET that
        # pays for an OBJECT.
        kinds = {"charged": "booking", "funding": "object", "split": "of"}
        out[kinds.get(unknown.what, "offer")] = unknown.about
    if unknown.what == "open":
        # Why the FILE cannot tell whether the OFFER has expired.
        found = next(f for f in file.facts if isinstance(f, Offer) and f.id == unknown.about)
        out["why"] = _why_open(file, found)
    if needed.buys:
        out["buys"] = [
            {
                "person": cover.person,
                **({"object": cover.object} if cover.object is not None else {}),
                "option": cover.option,
                "offer": cover.by,
                "price": _money_as_json(cover.price),
            }
            for cover in needed.buys
        ]
    out["at_most"] = None if needed.at_most is None else length_written(needed.at_most)
    if needed.bets:
        out["bets"] = [_bet_as_json(file, needed.unknown, bet) for bet in needed.bets]
    return out


def _bet_as_json(file: File, unknown: Unknown, bet: Bet) -> dict[str, object]:
    """One BET for the report as JSON, under the case with the limit of the length it is about.

    ``known_from`` is the FACT that says when the length can first be known. None: no FACT
    says so, or the time it states counts from a moment that nobody knows yet, and the place
    only might be a BET. Then ``known_from_fact`` names such a FACT. Where the FACT counts
    the time from another moment, ``known_from_stated`` gives it as the FILE states it.
    ``at`` is the time that the report looks at: the time that FACT states, or the earliest
    time at which the place is a BET if the length can first be known then. ``before`` is
    the time before which the PERSON has to buy a place for the OPTION then.
    ``clashes_with`` is None where the PERSON cannot take part in the OPTION at all.
    ``bought_by_then`` holds the places that the clash is worked out with, each as the plan
    pays it: the BUDGET is None for a place at no cost. ``if_a_right_is_needed`` is true
    where nobody knows whether the OPTION needs a right: the place has to be bought only if
    it does. ``since`` is the time that the BET
    holds from, in a FILE that states no time now. None: it holds whenever its case does.
    ``stake`` is None: nobody has said what is lost.
    """
    clash = None
    if bet.record is not None:
        kind = "want" if any(want.id == bet.record for want in file.wants) else "lock"
        clash = {kind: bet.record, "person": bet.whose}
    return {
        "person": bet.person,
        "option": bet.option,
        "offer": bet.offer,
        "expires": written(bet.expires, file.zone),
        "known_from": bet.known,
        "at": written(bet.at, file.zone),
        "before": written(bet.before, file.zone),
        "longer_than": length_written(bet.over),
        "clashes_with": clash,
        "bought_by_then": [
            {
                "person": cover.person,
                "offer": cover.by,
                "price": _money_as_json(cover.price),
                "budget": cover.budget,
                **({"shared_by": _shared_by_as_json(cover.shared_by)} if cover.shared_by else {}),
            }
            for cover in bet.bought
        ],
        "if_a_right_is_needed": file.needs_right(bet.option) is None,
        "since": None if bet.since is None else written(bet.since, file.zone),
        **_stake_as_json(file, bet),
        **_known_from_as_json(file.known_from(unknown.option or "", unknown.what), bet),
    }


def _known_from_as_json(said: KnownFrom | None, bet: Bet) -> dict[str, object]:
    """What a BET says as JSON of a FACT about when its length can first be known, beyond its
    id: the FACT where nobody knows its time yet, and how it counts that time. A time that
    moves with the plan is known where the plan of the BET gives it."""
    if said is None or said.counted is None:
        return {}
    unknown = {"known_from_fact": said.id} if bet.known is None else {}
    return {**unknown, "known_from_stated": _counted_as_json(said.counted)}


_ABOUT_AN_OBJECT = (
    "does not require",
    "does not refuse",
    "keeps",
    "does not keep",
    "does not carry",
    "does not keep or carry",
    "hands over",
    "carries",
    "starts with",
    "starts at",
    "needs no right for",
    "another right for",
    "another transfer",
)


@dataclass(frozen=True)
class Clock:
    """How times are put in words: on the clocks of one time zone.

    With ``offsets``, each time also gives its offset from UTC, because the clocks change during
    the times shown and a time of day alone could mean two moments. A time that the clocks
    show twice, as when they go back, gives its offset in any case. With ``labels``, a report
    shows times on the clocks of more than one time zone, so each time names its zone.
    ``stated_in`` gives the zone in which each record writes its times: ``of`` turns to it.
    """

    zone: str
    offsets: bool
    labels: bool = False
    stated_in: Mapping[str, str] = field(default_factory=dict[str, str])

    def of(self, record: str) -> Clock:
        """The clocks on which a record's times are shown: those it writes them on."""
        return self.on(self.stated_in.get(record))

    def on(self, zone: str | None) -> Clock:
        """The same way of writing times, on the clocks of this zone, where there is one. A
        time on the clocks of another zone than the report's names its zone."""
        return self if zone is None or zone == self.zone else replace(self, zone=zone, labels=True)

    def day(self, moment: int) -> date:
        return local(moment, self.zone).date()

    def day_name(self, moment: int) -> str:
        """A day: Saturday 15 May 2027."""
        return date_name(local(moment, self.zone).date())

    def time(self, moment: int, day: date | None = None, offset: bool = True) -> str:
        """A time of day: 2:00 pm. The date is added when it is not the day given.

        The year is added too when it is not that day's year. Without ``offset``, the time
        leaves out its offset from UTC, as the first of two times that give the same one.
        """
        there = local(moment, self.zone)
        seconds = f":{there.second:02d}" if there.second else ""
        half = "am" if there.hour < 12 else "pm"
        clock = f"{there.hour % 12 or 12}:{there.minute:02d}{seconds} {half}"
        given = offset and self.gives_offset(moment)
        ahead = offset_from_utc(there.utcoffset() or timedelta())
        if self.labels:
            clock += f" ({self.zone}, {ahead})" if given else f" ({self.zone})"
        elif given:
            clock += f" ({ahead})"
        if day is None or there.date() == day:
            return clock
        year = "" if there.year == day.year else f" {there.year}"
        return f"{clock} on {there.day} {_MONTHS[there.month - 1]}{year}"

    def moment(self, moment: int) -> str:
        """A time with its day: 2:00 pm on Saturday 15 May 2027."""
        return f"{self.time(moment)} on {self.day_name(moment)}"

    def gives_offset(self, moment: int) -> bool:
        """Whether a time gives its offset from UTC."""
        return self.offsets or comes_twice(moment, self.zone)

    def steps(self, start: int, end: int | None, day: date | None, ends: str | None = None) -> str:
        """When a step of the plan on this day happens: 2:00 pm to 3:30 pm. The heading of the
        day names the zone, so neither time does. An end on the clocks of another zone,
        ``ends``, names it: 5:00 pm to 6:30 pm (America/Denver).

        Where both times give the same offset from UTC, it follows the second only.
        """
        clock = replace(self, labels=False)
        if end is None:
            return f"{clock.time(start)} to an unknown time"
        there = clock.on(ends)
        if there.zone != clock.zone:
            return f"{clock.time(start)} to {replace(there, labels=True).time(end, day)}"
        same = local(start, self.zone).utcoffset() == local(end, self.zone).utcoffset()
        once = same and clock.gives_offset(start) and clock.gives_offset(end)
        return f"{clock.time(start, offset=not once)} to {clock.time(end, day)}"


def _own_times(clock: Clock) -> str:
    """The end of the heading of lines whose clock gives each time with its offset from UTC:
    it names the zone, where the report shows its times on the clocks of one."""
    if clock.labels:
        return " (each time with its time zone and its offset from UTC)"
    return f" (times in {clock.zone}, each with its offset from UTC)"


def _times_in(clock: Clock) -> str:
    """The sentence that names the clocks of a report's times, where one zone has them all:
    each time names its own zone where they are on the clocks of more than one."""
    return "" if clock.labels else f" Times are in {clock.zone}."


def offset_from_utc(ahead: timedelta) -> str:
    """An offset from UTC, to the second where it has seconds: UTC-5, UTC+5:30, UTC+0:09:21."""
    seconds = round(ahead.total_seconds())
    hours, rest = divmod(abs(seconds), 3600)
    minutes, left = divmod(rest, 60)
    shown = f"UTC{'-' if seconds < 0 else '+'}{hours}"
    if minutes or left:
        shown += f":{minutes:02d}"
    if left:
        shown += f":{left:02d}"
    return shown


def _times_stated(file: File, records: tuple[str, ...]) -> list[int]:
    """The times that these FACTs and DECISIONs state."""
    stated = {each.id: each for each in (*file.facts, *file.decisions)}
    times: list[int] = []
    for record in records:
        found = stated.get(record)
        if isinstance(found, Start):
            times += found.times()
        elif isinstance(found, (End, TripStart, TripEnd)):
            times += [] if found.at is None else [found.at]
        elif isinstance(found, Complete):
            times += [moment for moment in (found.earliest, found.latest) if moment is not None]
        elif isinstance(found, Offer):
            times += [] if found.expires is None else [found.expires]
    return times


def step_zones(file: File, itinerary: Sequence[Step]) -> list[tuple[str, str]]:
    """The time zone on whose clocks each step of the plan starts, and the one on whose clocks
    it ends.

    A step of an OPTION has those of the FACTs about its start and its end, as
    ``File.zones_of`` gives them. Any other step happens where its PERSONs are: on the clocks
    on which the step before it, for one of them, ends. The first such step of a PERSON is on
    those on which the next step for one of them starts. A step with nobody in it goes by the
    steps next to it. Where none of these has clocks, a step is on the clocks of the report.
    """
    own = [
        (None, None) if step.option is None else file.zones_of(step.option) for step in itinerary
    ]

    def near(index: int, other: int) -> bool:
        mine, theirs = itinerary[index].persons, itinerary[other].persons
        return not mine or not theirs or not set(mine).isdisjoint(theirs)

    found: list[tuple[str | None, str | None]] = []
    for index, (starts, ends) in enumerate(own):
        if starts is None:
            before = (found[other][1] for other in range(index - 1, -1, -1) if near(index, other))
            starts = ends = next((zone for zone in before if zone is not None), None)
        found.append((starts, ends))
    zones: list[tuple[str, str]] = []
    for index, (starts, ends) in enumerate(found):
        if starts is None:
            after = (own[other][0] for other in range(index + 1, len(own)) if near(index, other))
            starts = ends = next((zone for zone in after if zone is not None), file.zone)
        zones.append((starts, ends or starts))
    return zones


def clock_for(file: File, report: Report) -> Clock:
    """The clock for one report: with offsets if the times it shows on the clocks of one zone
    have more than one, and naming the zone with each time where it shows times on the clocks
    of more than one."""
    zones = step_zones(file, report.itinerary)
    shown = [
        (step.start, starts) for step, (starts, _) in zip(report.itinerary, zones, strict=True)
    ]
    shown += [
        (step.end, ends)
        for step, (_, ends) in zip(report.itinerary, zones, strict=True)
        if step.end is not None
    ]

    def of(record: str, moments: Sequence[int]) -> list[tuple[int, str]]:
        """These times of a record, each with the zone it writes its times in."""
        zone = file.stated_in.get(record, file.zone)
        return [(moment, zone) for moment in moments]

    for record in (*report.relies_on, *report.conflict):
        shown += of(record, _times_stated(file, (record,)))
    # The time now and the DEADLINEs are shown with every report of a FILE that states them.
    now = file.now()
    shown += [
        (
            each.at,
            file.stated_in.get(
                each.booking if isinstance(each, Deadline) else each.offer, file.zone
            ),
        )
        for each in every_deadline(file)
        if each.at is not None
    ]
    shown += [] if now is None else of(now.id, [now.at])
    # A BET names the time at which its length can first be known. The time at which its
    # OFFER expires is a DEADLINE, and so is the time it holds from.
    shown += [
        (bet.at, file.stated_in.get(bet.known or bet.offer, file.zone)) for bet in _bets_of(report)
    ]
    # Where an OFFER states terms, the report gives the time from which each of them holds.
    shown += [
        (term.since, file.stated_in.get(offer.id, file.zone))
        for offer in file.facts
        if isinstance(offer, Offer)
        for kind in KINDS_OF_TERMS
        for term in offer.terms(kind)
        if term.since is not None
    ]
    offsets: dict[str, set[timedelta | None]] = {}
    for moment, zone in shown:
        offsets.setdefault(zone, set()).add(local(moment, zone).utcoffset())
    changes = any(len(each) > 1 for each in offsets.values())
    # Where every time shown is on the clocks of one zone, the report names that zone once.
    zone = next(iter(offsets)) if len(offsets) == 1 else file.zone
    return Clock(zone, changes, len(offsets) > 1, file.stated_in)


# What a report says, for each kind of thing that nobody has said about, where its cases ask
# only about what the FILE lists.
BEYOND = {
    "satisfies": "an OPTION that no FACT says SATISFIES a WANT",
    "other ways": "a WAY that the FILE does not list",
    "another option": "an OPTION that the FILE does not list yet",
    "another transfer": "a transfer of an OBJECT that the FILE does not list",
}


def only_listed(beyond: Sequence[str], below: bool = True) -> str:
    """What a report says where its cases ask only about what the FILE lists, and the FILE
    leaves these open beyond it. ``below`` says whether the ways left come below it."""
    named = [BEYOND[what] for what in beyond]
    things = named[0] if len(named) == 1 else f"{', '.join(named[:-1])} or {named[-1]}"
    said = (
        "Each case asks only about what the FILE lists. Something that nobody has said about"
        f" may make the trip work too: {things}."
    )
    return f"{said} The ways left below name what is still open." if below else said


def as_text(
    file: File,
    report: Report,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> str:
    """The Report in plain words, ending with a line break.

    ``set_starts`` names the OPTIONs whose start the plan shown sets, where the OPTIMIZER
    shows a plan that sets starts, and ``set_lengths`` those whose length it sets.
    """
    clock = clock_for(file, report)
    lines = _answer_lines(file, clock, report, set_starts=set_starts, set_lengths=set_lengths)
    lines += _in_words_only(file, clock)
    lines += _terms_in_words(file, clock, report.in_no_plan)
    lines += _ways_left_in_words(file)
    lines += _offer_terms_in_words(file, clock)
    lines += _variants_in_words(file, report)
    lines += _scope_in_words(file, report, clock)
    lines += _untimed_in_words(file, clock)
    lines += _trip_not_known_in_words(file, clock)
    lines += _replaced_records_in_words(file, clock)
    lines += _replaced_in_words(file, clock)
    lines += _restated_in_words(file, clock)
    lines += _outranked_in_words(file, clock)
    lines += _undone_in_words(file, clock)
    return "\n".join(lines) + "\n"


def answer_in_words(file: File, report: Report) -> list[str]:
    """What a Report says of its answer in plain words, line by line, without what it says of
    the FILE as a whole after that: the ways left, the terms and what is in words only. So it
    names no ways left below it."""
    return _answer_lines(file, clock_for(file, report), report, below=False)


def _answer_lines(
    file: File,
    clock: Clock,
    report: Report,
    below: bool = True,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> list[str]:
    """What a Report says of its answer in plain words, line by line. ``below`` says whether
    the ways left come below it. ``set_starts`` names the OPTIONs whose start the plan shown
    sets, and ``set_lengths`` those whose length it sets.

    Where a LOCK lists OPTIONs, the lines are about the TRIP with a LOCK on the one it takes,
    and the last lines say which that is."""
    taken = file.taking(dict(report.firsts))
    lines = _lines_of_the_answer(taken, clock, report, below, set_starts, set_lengths)
    return lines + _firsts_in_words(file, report)


def _lines_of_the_answer(
    file: File,
    clock: Clock,
    report: Report,
    below: bool = True,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> list[str]:
    """What ``_answer_lines`` says, of a FILE whose LOCKs each name one OPTION."""
    if report.answer is Answer.FEASIBLE:
        lines = _feasible(file, clock, report, set_starts, set_lengths)
    elif report.answer is Answer.INFEASIBLE:
        how = ", given the BUDGETs of this FILE" if report.given_budgets else " by themselves"
        lines = [
            "INFEASIBLE: this trip cannot work.",
            "",
            f"These {_kinds(file, report.conflict)} rule out every plan{how}. Take"
            " any one away and they no longer do. A FACT that is taken away leaves what it"
            f" said unknown.{_times_in(clock)}",
            *(f"  {record}: {_record(file, clock, record)}" for record in report.conflict),
        ]
        of_one = any(
            isinstance(fact, Requires) and fact.of == "one" and fact.id in report.conflict
            for fact in file.facts
        )
        if of_one:
            everybody = _people(file, tuple(person.id for person in file.persons))
            lines += [
                "",
                "Only a PERSON of this FILE can meet a requirement of one PERSON. The FILE"
                f" lists {everybody}.",
            ]
        pairs = _ends_with_their_other_fact(file, report.conflict)
        if pairs:
            taken = [
                f"taking {other} away leaves {end} with nothing to say" for end, other in pairs
            ]
            said = _listed(taken)
            lines += [
                "",
                "A fixed end counts only together with the fixed start or the exact duration"
                f" that the FILE states with it. So {said}.",
            ]
        # How long a WAY takes can be in a conflict though the quickest route does not take
        # it: without the FACT, a route through that WAY might be quick enough.
        ways = {way.id for way in file.ways}
        if any(
            isinstance(fact, Duration) and fact.option in ways and fact.id in report.conflict
            for fact in file.facts
        ):
            lines += [
                "",
                "A FACT about how long a WAY takes is among these because, taken away, it would"
                " let that WAY take no time. A route that takes that WAY, even as one leg of"
                " several, might then be quick enough.",
            ]
        if report.given_budgets:
            lines += ["", *_budgets(file)]
    else:
        lines = ["UNDETERMINED: the FILE does not say enough to tell.", ""]
        # Where a case asks another transfer to bring an OBJECT that lies at a PLACE, and no
        # OPTION is said to move it, the report says that first: it is the plain reason.
        brought = {
            needed.unknown.about
            for enough in report.missing
            for needed in enough
            if needed.unknown.what == "another transfer"
        }
        for thing in file.objects:
            place = _lies_at(file, thing.id)
            if thing.id in brought and place is not None and not _moved_by(file, thing.id):
                name = _names(file.objects)[thing.id]
                lines += [
                    f"The FILE puts {name} at {_names(file.places)[place]} when the trip starts,"
                    f" and no OPTION of the FILE is said to hand over or carry {name}.",
                    "",
                ]
        # A FILE that states no time now is seen as it is in the stretch of each case: the
        # OFFERs that are open there are the ones its words count.
        untils = report.before or [None] * len(report.missing)
        seen = [file if not report.before else as_seen(file, until) for until in untils]
        cases = [
            _timed(clock, _case(at, enough, not report.before) if enough else "", until)
            for at, enough, until in zip(seen, report.missing, untils, strict=True)
        ]
        # A set with another transfer is not settled. Among the sets of one stretch of time,
        # a report lists such sets only where it lists no other. A FILE that states no time
        # now can have a settled case in one stretch and an unsettled one in another.
        unsettled = [
            number
            for number, enough in enumerate(report.missing, 1)
            if any(needed.unknown.what == "another transfer" for needed in enough)
        ]
        plans = [
            _plan_in_words(at, plan, number not in unsettled)
            for number, (at, plan) in enumerate(zip(seen, report.plans, strict=False), 1)
        ] or [[] for _ in cases]
        asked = [needed.unknown for enough in report.missing for needed in enough]
        kinds = {unknown.what for unknown in asked}
        works = "works"
        if unsettled:
            works = "might work" if len(unsettled) == len(cases) else "works, or might work,"
        bets = [
            [
                line
                for needed in enough
                for bet in needed.bets
                for line in _bet(at, clock, needed.unknown, bet)
            ]
            for at, enough in zip(seen, report.missing, strict=True)
        ]
        listed = _in_lists(file, clock, report)
        if len(cases) == 1:
            lines.append(f"The trip {works} if {cases[0]}.")
            lines += [f"  {line}" for line in (*plans[0], *bets[0])]
        elif listed is not None:
            lines += _listed_in_words(listed, works)
        else:
            lines.append(f"The trip {works} in any of these cases:")
            for number, (case, plan) in enumerate(zip(cases, plans, strict=True), 1):
                lines.append(f"  {number}. {_with_a_capital(case)}.")
                lines += [f"     {line}" for line in (*plan, *bets[number - 1])]
        if any(bets):
            lines += [
                "",
                "The report looks for one kind of BET: a place for a PERSON, from an OFFER that"
                " expires, that a longer length of time keeps the PERSON from using, at all or"
                " together with one LOCK or one must. Other BETs may exist.",
            ]
        if "another transfer" in kinds:
            moved = {unknown.about for unknown in asked if unknown.what == "another transfer"}
            names = [_names(file.objects)[each.id] for each in file.objects if each.id in moved]
            this = "That is" if len(cases) == 1 else "These cases are"
            if len(unsettled) < len(cases) and listed is not None:
                this = "Each case that asks for another transfer is"
            elif len(unsettled) < len(cases):
                one = len(unsettled) == 1
                which = _listed([str(number) for number in unsettled])
                this = f"Case {which} is" if one else f"Cases {which} are"
            lines += [
                "",
                f"{this} not settled. What the FILE lists does not do that for"
                f" {_listed(names)}, and the COMPILER has not worked out whether another"
                " transfer can.",
            ]
        # A BOOKING can stand in for that answer, for an OPTION whose rights are not COMPLETE.
        might_be_booked = {
            unknown.option
            for unknown in asked
            if unknown.what == "needs no right"
            and file.rights_complete(unknown.option or "") is None
        }
        if might_be_booked:
            names = [
                _name(file, each.id, "or") for each in file.options if each.id in might_be_booked
            ]
            lines += [
                "",
                f"If {_listed(names, 'or')} does need a right, a BOOKING for each PERSON who"
                " takes part in it is enough instead.",
            ]
            if file.caps or file.person_caps:
                lines[-1] = lines[-1][:-1] + ", if what those BOOKINGs paid fits the caps."
        # A BOOKING that covers the OBJECT can stand in for the answer that an OPTION needs
        # no right for it, unless a FACT says that no other right for the OBJECT can be had.
        about_a_right = [
            unknown
            for unknown in asked
            if unknown.what == "needs no right for"
            and file.rights_complete_for(unknown.option or "", unknown.about or "") is None
        ]
        might_be_covered = list(dict.fromkeys(about_a_right))  # each OPTION and OBJECT once
        if might_be_covered:
            things = _names(file.objects)
            fits = ", if what it paid fits the caps" if file.caps or file.person_caps else ""
            lines.append("")
            for unknown in might_be_covered:
                name, thing = _name(file, unknown.option), things[unknown.about or ""]
                lines.append(
                    f"If {name} does need a right for {thing}, a BOOKING for it that covers"
                    f" {thing} is enough instead{fits}."
                )
        if "other ways" in kinds:
            helps = (
                "Other WAYs help only if they can be taken when the plan needs them, with a"
                " right where they need one"
            )
            lines += ["", f"{helps}."]
            # A WAY that is found can stand for an OPTION, and that OPTION can SATISFY a WANT:
            # then it counts toward a limit on that WANT like any other.
            limited = _limits_somebody(file)
            if any(want.must_nots for want in file.wants):
                over = ", and put them over no limit" if limited else ""
                lines[-1] = (
                    f"{helps}, and only if they SATISFY nothing that is a must-not for a PERSON"
                    f" who takes them{over}."
                )
            elif limited:
                lines[-1] = f"{helps}, and only if they put no PERSON who takes them over a limit."
            if file.capabilities:
                lines[-1] += " The PERSONs who take them have to meet whatever they require."
        if report.plans:
            lines += [
                "",
                "Whatever the FILE comes to state counts against a cap like everything else: what"
                " a BOOKING paid from its BUDGET in its currency, and each place that its BUDGET"
                " pays for. All of it has to fit in what the cap has left.",
            ]
            if any(row.left_for for plan in report.plans for row in plan.caps):
                lines[-1] += " A place of which a line above says what it can cost has that much."
        if _turns_on_who_pays(report):
            one_way = "Who buys which place is from one plan that works in that case. "
            if report.missing and any(
                needed.unknown.what == "another transfer"
                for enough in report.missing
                for needed in enough
            ):
                one_way = (
                    "Who buys which place is from one plan for that case: it works, or might"
                    " work where the case is not settled. "
                )
            lines += ["", *_budgets(file, one_way)]
        if "another option" in kinds:
            lines += [
                "",
                "Another OPTION helps only if the PERSON it is for can take part in it and still"
                " do everything else the trip asks of them.",
            ]
            if _limits_somebody(file):
                lines[-1] += " It counts toward each limit of theirs on what it SATISFIES."
            from_below = [
                want.at_least for want in file.wants if want.at_least is not None and want.musts
            ]
            if any(at_least.seconds is None for at_least in from_below):
                lines[-1] += (
                    " For a PERSON who has to take part in at least so many OPTIONs that"
                    " SATISFY a WANT, as many are found as they lack."
                )
            if any(at_least.seconds is not None for at_least in from_below):
                lines[-1] += (
                    " For a PERSON who has to spend at least so long in OPTIONs that SATISFY a"
                    " WANT, one is found that takes as long as they lack."
                )
            if any(at_least.stretch is not None for at_least in from_below):
                lines[-1] += (
                    " Where the limit is for each day, they are found on each day on which they"
                    " lack some."
                )
            most = max(
                sum(needed.unknown.what == "another option" for needed in enough)
                for enough in report.missing
            )
            if most > 1:
                lines[-1] += " One OPTION can be found for several PERSONs and several WANTs."
            if file.capabilities:
                lines[-1] += (
                    " Whatever it requires has to be met. Everybody who takes part in it has"
                    " each CAPABILITY that it requires of each PERSON. For each CAPABILITY that"
                    " it requires of one PERSON, somebody who takes part in it from its start"
                    " to its end has it, and can still do everything else the trip asks of"
                    " them. Different PERSONs can meet different requirements."
                )
        if beyond := beyond_the_file(file, report):
            lines += ["", only_listed(beyond, below)]
    return lines


def _in_words_only(file: File, clock: Clock) -> list[str]:
    """The WANTs in words only, right after what a report says of the answer: each with its id,
    who holds it and how, and its words. A FILE with no such WANT gets nothing."""
    if not file.in_words:
        return []
    heading = "WANTs in words only, which nothing checks. Whoever holds one judges a plan by it"
    return [
        "",
        f"{heading}:",
        *(f"  {want.id}: {_record(file, clock, want.id)}" for want in file.in_words),
    ]


def _holders_as_json(file: File, want: Want) -> list[dict[str, object]]:
    """Each holder of a WANT with their DEGREE OF WANT, in the FILE's order of PERSONs."""
    degrees: tuple[tuple[tuple[str, ...], int | str], ...] = (
        (want.musts, 10),
        (want.likes, "like"),
        (want.indifferent, 0),
        (want.dislikes, "dislike"),
        (want.must_nots, -10),
    )
    return [
        {"person": person.id, "degree": degree}
        for person in file.persons
        for holders, degree in degrees
        if person.id in holders
    ]


def _listed_in_words(listed: _Listed, works: str) -> list[str]:
    """The cases in which a trip works, as all of some conditions plus one entry of each list.

    That is the same as the list of every case: the trip works where all of the first hold,
    and one entry of each list holds too. A plan is under each entry of the first list, where
    those decide it, or once at the end for every case.
    """
    found = listed.lists
    count = len(found.lists)
    each = "the list below" if count == 1 else f"each of the {count} lists below"
    cases = f"The trip {works} in any of {len(found.cases()):,} cases. In each,"
    if listed.all_of:
        lines = [f"{cases} all of these hold, and one entry of {each}:"]
        for condition, bets in listed.all_of:
            lines.append(f"  - {_with_a_capital(condition)}.")
            lines += [f"    {line}" for line in bets]
    else:
        lines = [f"{cases} one entry of {each} holds:"]
    for number, (entries, said) in enumerate(zip(found.lists, listed.entries, strict=True), 1):
        planned = number == 1 and any(entry.extra and entry.extra[0].words for entry in entries)
        under = ". Under each is one plan for the cases that take it" if planned else ""
        lines.append(f"List {number}, one entry of these {len(entries)}{under}:")
        for at, (entry, (text, bets)) in enumerate(zip(entries, said, strict=True), 1):
            plan = entry.extra[0].words if entry.extra else ()
            lines.append(f"  {at}. {_with_a_capital(text)}.")
            lines += [f"     {line}" for line in (*plan, *bets)]
    if found.extra and found.extra[0].words:
        lines.append("In each case:")
        lines += [f"  {line}" for line in found.extra[0].words]
    return lines


def _ways_left_in_words(file: File) -> list[str]:
    """The ways left, as "Ways left" says: for each WANT that somebody must have or likes, for
    travel straight from one PLACE to another, and for the rights to each OPTION that needs
    one, with whether the FILE says that those are all."""
    found = ways_left(file)
    options, wants = _names(file.options, "and"), _names(file.wants)
    places, ways = _names(file.places), _names(file.ways, "and")
    persons = _names(file.persons, "and")

    def closed(listed: bool, facts: Sequence[str], spans: bool = False) -> str:
        """Whether a FACT says that what is listed is all, or that nothing is, where nothing
        is listed. A COMPLETE set of travel says so for its span of starting times only."""
        said = "these are all" if listed else "there is none"
        if not facts:
            return f"Nobody has said that {said}."
        if spans:
            cover = "covers" if len(facts) == 1 else "cover"
            return (
                f"The FILE says that {said}, for the starting times that {_listed(facts)} {cover}."
            )
        return f"The FILE says that {said} ({_listed(facts)})."

    lines: list[str] = []
    if found.wants:
        lines += ["", "Ways left to deliver each WANT that somebody must have or likes:"]
        for each in found.wants:
            said: list[str] = []
            if each.stated:
                said.append(_listed([options[option] for option in each.stated]))
            if each.might:
                might = _listed([options[option] for option in each.might], "or")
                said.append(f"perhaps {might}, which nobody has said about")
            known = "; ".join(said) if said else "none listed"
            facts = [] if each.complete is None else [each.complete]
            lines.append(f"  {wants[each.want]}: {known}. {closed(bool(said), facts)}")
    if found.travel:
        lines += ["", "Ways left to travel straight from one PLACE to another:"]
        for each in found.travel:
            listed = [options[option] for option in each.options]
            listed += [f"the WAY {ways[way]}" for way in each.ways]
            known = _listed(listed) if listed else "none listed"
            lines.append(
                f"  From {places[each.origin]} to {places[each.destination]}: {known}."
                f" {closed(bool(listed), each.complete, spans=True)}"
            )
    if found.rights:
        lines += ["", "Rights left to each OPTION that needs one:"]
        for each in found.rights:
            on_offer = f"{each.places} {'place' if each.places == 1 else 'places'} on offer"
            if each.booked:
                held = _listed([persons[person] for person in each.booked])
                on_offer += f", and a BOOKING for {held}"
            other = "there is no other right"
            if each.complete is None:
                lines.append(f"  {options[each.option]}: {on_offer}. Nobody has said that {other}.")
            else:
                lines.append(
                    f"  {options[each.option]}: {on_offer}."
                    f" The FILE says that {other} ({each.complete})."
                )
    return lines


def _offers_state_terms(file: File) -> bool:
    """Whether an OFFER of the FILE states terms for a place of it once it is bought."""
    return any(
        isinstance(each, Offer) and (each.cancelling or each.changing) for each in file.facts
    )


UNKNOWN_NOW = "not known yet, since a term whose time nobody knows yet may have started"
"""What a BOOKING's term now is, where a term whose time nobody knows might have started."""

MOVING_NOW = "not known yet, since a term whose time moves with the plan may have started"
"""What a BOOKING's term now is, where only terms whose time moves with the plan might have
started: each plan gives their times, and the FILE does not choose a plan."""


def _offer_terms_in_words(file: File, clock: Clock) -> list[str]:
    """What a place of each OFFER costs to take back once it is bought, as "What a place of an
    OFFER costs to take back" says: a line for each OFFER, in the FILE's order, where one of
    them states terms. Each term of each list, in order: what it costs, or that the seller
    accepts none, or that the FILE does not say, and from when it holds."""
    if not _offers_state_terms(file):
        return []
    offers = [each for each in file.facts if isinstance(each, Offer)]
    dated = any(
        term.since is not None
        for each in offers
        for kind in KINDS_OF_TERMS
        for term in each.terms(kind)
    )
    zone = f" (times in {clock.zone})" if dated and not clock.labels else ""
    subjects = {"cancelling": ("Cancelling", "cancelling"), "changing": ("A change", "a change")}

    def said(offer: Offer, kind: str, terms: Sequence[Term]) -> str:
        subject, unsaid = subjects[kind]
        if not terms:
            return f"Nobody has said what {unsaid} costs."
        parts: list[str] = []
        for term in terms:
            since = f"from {term_starts(file, clock.of(offer.id), term, offer)}"
            if term.refused:
                parts.append(f"is not accepted {since}")
            elif term.costs is None:
                parts.append(f"costs what nobody has said {since}")
            else:
                parts.append(f"costs {_loss(term.costs)} {since}")
        return f"{subject} {', then '.join(parts)}."

    lines = ["", f"What a place of each OFFER costs to take back once it is bought{zone}:"]
    for offer in offers:
        about = " ".join(said(offer, kind, offer.terms(kind)) for kind in KINDS_OF_TERMS)
        lines.append(f"  {offer.id}, the OFFER for {_booked(file, offer)}: {about}")
    return lines


def _offer_terms_as_json(file: File) -> list[dict[str, object]]:
    """Each OFFER of the FILE with the terms that come with a place of it once it is bought."""

    def term_as_json(term: Term) -> dict[str, object]:
        return {
            "from": None if term.since is None else written(term.since, file.zone),
            "costs": None if term.costs is None else [_money_as_json(each) for each in term.costs],
            **({"accepted": False} if term.refused else {}),
            **({} if term.counted is None else {"stated": _counted_as_json(term.counted)}),
            **({"moves": True} if term.moves is not None else {}),
        }

    return [
        {
            "offer": offer.id,
            "options": _in_file_order(file, offer),
            **{kind: [term_as_json(term) for term in offer.terms(kind)] for kind in KINDS_OF_TERMS},
        }
        for offer in file.facts
        if isinstance(offer, Offer)
    ]


def _variants_in_words(file: File, report: Report) -> list[str]:
    """The report on each VARIANT, after everything about the TRIP, in the order asked.

    Each starts with a heading that names the VARIANT, and a line for each of its PINs. Its
    report follows, as the report on the TRIP with each PIN as one more LOCK.
    """
    lines: list[str] = []
    shown = _names(file.variants)
    for supposed in report.variants:
        variant = next(each for each in file.variants if each.id == supposed.variant)
        supposing = file.supposing(variant)
        clock = clock_for(supposing, supposed.report)
        lines += [
            "",
            f"VARIANT {variant.id}: {shown[variant.id]}",
            "This is the trip with each PIN of the VARIANT as one more LOCK:",
            *(f"  {pin.id}: {_record(supposing, clock, pin.id)}" for pin in variant.pins),
            "",
            *as_text(supposing, supposed.report).removesuffix("\n").split("\n"),
        ]
    return lines


def _replaced_records_in_words(file: File, clock: Clock) -> list[str]:
    """The PERSONs, PLACEs, OPTIONs, WAYs, BUDGETs, CAPABILITIES and OBJECTs that another
    replaces, each with the records read without it, after the DECISIONs about when the TRIP
    starts or ends whose time nobody knows yet and before the WANTs that another replaces.

    Each has a line: its id, its kind and its name, then each record that replaces it, with its
    name. Under it, set in further, comes a line for each record read without it: a record of
    those kinds with its kind and its name, a WANT with who stated it and when, a FACT with when
    it was found out and a DECISION with who made it and when, each with what it said. A FILE
    with no such record gets nothing.

    The times of these records are no times of the report. So these lines have a clock of their
    own, which gives each time with its offset from UTC, and the heading names the time zone.
    """
    whole = file.as_written
    if not file.replaced_records or whole is None:
        return []
    heading = (
        "PERSONs, PLACEs, OPTIONs, WAYs, BUDGETs, CAPABILITIES and OBJECTs that another replaces."
        " This report reads the FILE without them, and without what names them"
    )
    if file.reconcile:
        heading = "Replacements with obligations still in force"
    lines = ["", f"{heading}{_own_times(clock)}:"]
    own = replace(clock, offsets=True)
    kinds = {
        "PERSON": whole.persons,
        "PLACE": whole.places,
        "BUDGET": whole.budgets,
        "CAPABILITY": whole.capabilities,
        "OBJECT": whole.objects,
        "OPTION": whole.options,
        "WAY": whole.ways,
    }
    named = {each.id: (kind, each.name) for kind, records in kinds.items() for each in records}
    stated = {each.want: each for each in whole.stated}
    found = {each.fact: each.at for each in whole.found}
    made = {each.decision: each for each in whole.made}

    def said(record: str) -> str:
        """A record read without, with who said it and when, and what it said."""
        if record in named:
            kind, name = named[record]
            return f"{record}, the {kind} {name}."
        words = _record(whole, own, record)
        if record in stated:
            by = stated[record]
            return (
                f"{record}, stated by {_people(whole, (by.by,))} at {own.moment(by.at)}: {words}."
            )
        if record in found:
            return f"{record}, found out at {own.moment(found[record])}: {words}."
        by = made[record]
        return f"{record}, made by {_people(whole, (by.by,))} at {own.moment(by.at)}: {words}."

    for each in file.replaced_records:
        kind, name = named[each.record]
        replacing = [f"{id}, {named[id][1]}" for id in each.by]
        if len(replacing) == 1:
            replacers = f"{replacing[0]}, replaces it"
        else:
            replacers = f"{', '.join(replacing[:-1])}, and {replacing[-1]}, replace it"
        lines.append(f"  {each.record}, the {kind} {name}: {replacers}.")
        lines += [f"    {said(record)}" for record in each.records]
    if file.reconcile:
        for option in sorted(file.excluded):
            lines.append(f"  {option} is UNAVAILABLE. Nothing transfers to its replacement.")
        lines.append("  Reconcile these records. Payments and DECISIONs still count.")
        bookings = {f.id: f for f in file.facts if isinstance(f, Booking)}
        for record in file.reconcile:
            lines.append(f"    {said(record)}")
            if record in bookings and bookings[record].paid:
                paid = _payments(
                    file, own, bookings[record], _names(file.persons), _names(file.budgets)
                )
                lines.append(f"      Payments for {record}: {paid}.")
    return lines


def _replaced_in_words(file: File, clock: Clock) -> list[str]:
    """The WANTs that another replaces, each with what is about it alone, after everything else
    in a report but the entries of holders and the FACTs that another outranks and the
    DECISIONs that are undone.

    Each WANT has a line: who stated it and when, what it said, and the WANTs that replace it,
    with who stated each and when. Under it, set in further, come the FACTs about it and the
    WANTs with a limit or to spend less that name it, each with when it was found out or stated
    and what it said. A FILE with no such WANT gets nothing.

    The times of these records are no times of the report. So these lines have a clock of their
    own, which gives each time with its offset from UTC, and the heading names the time zone.
    """
    if not file.replaced:
        return []
    heading = (
        "WANTs that another replaces. This report reads the FILE without them, and without what"
        " is about them alone"
    )
    lines = ["", f"{heading}{_own_times(clock)}:"]
    own = replace(clock, offsets=True)
    # The records of these lines are no records of the FILE as the report reads it, so their
    # words come from the FILE with them.
    whole = replace(
        file,
        wants=(*file.wants, *(want for each in file.replaced for want in (each.want, *each.wants))),
        facts=(*file.facts, *(fact for each in file.replaced for fact in each.facts)),
    )
    stated = {each.want: each for each in file.stated}
    found = {each.fact: each.at for each in file.found}

    def by(want: str) -> str:
        """Who stated a WANT, and when."""
        return f"stated by {_people(file, (stated[want].by,))} at {own.moment(stated[want].at)}"

    for each in file.replaced:
        said = _record(whole, own, each.want.id)
        replacing = [f"{id}, {by(id)}" for id in each.by]
        if len(replacing) == 1:
            replacers = f"{replacing[0]}, replaces it"
        else:
            replacers = f"{', '.join(replacing[:-1])}, and {replacing[-1]}, replace it"
        lines.append(f"  {each.want.id}, {by(each.want.id)}: {said}. {replacers}.")
        for fact in each.facts:
            when = own.moment(found[fact.id])
            lines.append(f"    {fact.id}, found out at {when}: {_record(whole, own, fact.id)}.")
        for want in each.wants:
            lines.append(f"    {want.id}, {by(want.id)}: {_record(whole, own, want.id)}.")
    return lines


def _restated_in_words(file: File, clock: Clock) -> list[str]:
    """The entries of holders that an entry stated later outranks, after everything else in a
    report but the FACTs that another outranks and the DECISIONs that are undone.

    Each has a line: the WANT and the PERSON, who stated the entry and when, and what it said,
    then the same of the entry that holds. A FILE with no such entry gets nothing.

    The times of such an entry are no times of the report. So these lines have a clock of their
    own, which gives each time with its offset from UTC, and the heading names the time zone.
    """
    if not file.restated:
        return []
    heading = (
        "DEGREEs OF WANT that one stated later outranks. This report reads the FILE without them"
    )
    lines = ["", f"{heading}{_own_times(clock)}:"]
    own = replace(clock, offsets=True)
    for each in file.restated:
        old, new = each.entry, each.by
        lines.append(
            f"  {_want(file, old.want)}, for {_people(file, (old.person,))}:"
            f" {_people(file, (old.by,))} stated at {own.moment(old.at)} that {_held(file, old)}."
            f" {_people(file, (new.by,))} stated at {own.moment(new.at)} that {_held(file, new)},"
            " which outranks it."
        )
    return lines


def _held(file: File, entry: Held) -> str:
    """What an entry of a WANT's holders says: it is a must, or Sam does not mind it."""
    if entry.degree == 0:
        return f"{_people(file, (entry.person,))} does not mind it"
    kinds: dict[int | str, str] = {10: "a must", -10: "a must-not", "like": "a like"}
    return f"it is {kinds.get(entry.degree, 'a dislike')}"


def record_in_words(file: File, record: str) -> str:
    """What a FACT, WANT or DECISION says, in the words of a report, with each time on the
    clocks of the TRIP."""
    return _record(file, Clock(file.zone, True, stated_in=file.stated_in), record)


def untimed_in_words(file: File, untimed: Untimed) -> str:
    """What a FACT says that counts a time from a moment that nobody knows yet, in words: the
    words of a report, with each time that is known on the clocks of the TRIP."""
    return _record(file, Clock(file.zone, True, stated_in=file.stated_in), untimed.fact.id)


def _untimed_in_words(file: File, clock: Clock) -> list[str]:
    """The FACTs that count a time from a moment that the FILE does not fix, after the
    VARIANTs. Nobody knows such a time yet, so the report reads the FILE without them.

    Each has a line: what it says, with how it counts each time and what that waits for. A
    FILE with no such FACT gets nothing.
    """
    if not file.untimed:
        return []
    heading = "FACTs that count a time from a moment that nobody knows yet"
    lines = ["", f"{heading}. This report reads the FILE without them:"]
    for each in file.untimed:
        lines.append(f"  {each.fact.id}: {_record(file, clock, each.fact.id)}.")
    return lines


def _trip_not_known_in_words(file: File, clock: Clock) -> list[str]:
    """The DECISIONs about when the TRIP starts and ends that count it from a moment that the
    FILE does not fix, after the FACTs that do. Nobody knows that time yet: in the worst case
    nothing is within the TRIP, and in the best case nothing limits it.

    Each has a line: what it says, with how it counts the time and what that waits for. A
    FILE with no such DECISION gets nothing.
    """
    if not file.trip_not_known():
        return []
    heading = "When the TRIP starts or ends, where nobody knows it yet"
    lines = ["", f"{heading}. In the worst case, nothing is within the TRIP:"]
    for each in file.trip_not_known():
        lines.append(f"  {each.id}: {_record(file, clock, each.id)}.")
    return lines


def _outranked_in_words(file: File, clock: Clock) -> list[str]:
    """The FACTs that a FACT found out later outranks, after everything else in a report but
    the DECISIONs that are undone.

    Each has a line: when it was found out and what it said, then the FACT about the same thing
    that holds, and when that was found out. For a FACT that others replace, those are each
    FACT that replaces it. A FILE with no such FACT gets nothing.

    The times of such a FACT are no times of the report: the rest of the report is as it would
    be without it. So these lines have a clock of their own. It gives each time with its offset
    from UTC, and the heading names the time zone.
    """
    if not file.outranked:
        return []
    heading = "FACTs that a FACT found out later outranks. This report reads the FILE without them"
    if any(f.evidence for f in file.found):
        heading = "FACTs another outranks. This report reads the FILE without them"
    lines = ["", f"{heading}{_own_times(clock)}:"]
    own = replace(clock, offsets=True)
    found = {each.fact: own.moment(each.at) for each in file.found}
    for each in file.outranked:
        said = _record(file, own, each.fact.id)
        # A FACT that replaces another outranks it, whatever each is about.
        by = [f"{id}, found out at {found[id]}" for id in each.replaced_by or (each.by,)]
        if not each.replaced_by:
            does = f"{by[0]}, outranks it"
        elif len(by) == 1:
            does = f"{by[0]}, replaces it"
        else:
            does = f"{', '.join(by[:-1])}, and {by[-1]}, replace it"
        lines.append(f"  {each.fact.id}, found out at {found[each.fact.id]}: {said}. {does}.")
    return lines


def _undone_in_words(file: File, clock: Clock) -> list[str]:
    """The DECISIONs that are undone, after everything else in a report.

    Each has a line: what it said, the DECISION that undoes or replaces it, and the reason
    where one is stated. The reason is what a person wrote. It comes last, after "Why:",
    written as JSON writes a string: in quotation marks, so that nothing in it reads as the
    report's own words. A FILE with no such DECISION gets nothing.

    The time of such a DECISION is no time of the report: the rest of the report is as it
    would be without it. So these lines have a clock of their own. It gives each time with
    its offset from UTC, and the heading names the time zone.
    """
    if not file.undone:
        return []
    heading = "DECISIONs that are undone. This report reads the FILE without them"
    if any(isinstance(each.decision, TripStart | TripEnd | GoingAhead) for each in file.undone):
        heading += _own_times(clock)
    lines = ["", f"{heading}:"]
    own = replace(clock, offsets=True)
    for each in file.undone:
        said = _record(file, own, each.decision.id)
        why = "" if each.by.why is None else f" Why: {json.dumps(each.by.why, ensure_ascii=False)}"
        does = "replaces" if each.by.replaces else "undoes"
        lines.append(f"  {each.decision.id}: {said}. {each.by.id} {does} it.{why}")
    return lines


def _what_is_known(file: File, option: str, what: str) -> str:
    """What a FACT can say about an OPTION, as a question: how long it takes."""
    name, place = _name(file, option), _starts_at(file, option)
    return {
        "start": f"when {name} starts",
        "duration": f"how long {name} takes",
        "cutoff": f"how long before {name} starts people must be at {place}",
    }[what]


def _known_from(file: File, clock: Clock, said: KnownFrom) -> str:
    """A FACT about the first time at which something about an OPTION can be known, in words:
    the time, and how the FILE states it where it counts from another moment, or that nobody
    knows it yet."""
    what = _what_is_known(file, said.option, said.what)
    at = "" if said.at is None else "at "
    return f"{what} can first be known {at}{as_stated(file, clock, said.at, said.counted, said)}"


def _bets_of(report: Report) -> list[Bet]:
    """Every BET of a report, in the order of its cases."""
    return [bet for enough in report.missing for needed in enough for bet in needed.bets]


def _bet(file: File, clock: Clock, unknown: Unknown, bet: Bet) -> list[str]:
    """One BET in words, under the case with the limit of the length it is about.

    The first line says who has to buy a place for which OPTION, before which time, and
    when the length can first be known. It names the OFFER that the plan takes the place
    from. The second says what a longer length does, and which places the report counts as
    bought by then. The third gives the STAKE. Where no FACT says when the length can be
    known, the OPTION only might be a BET: the first line gives the first time at which it
    is one, and says that the report finds none if the length can be known sooner.
    """
    who, place = _people(file, (bet.person,)), _name(file, bet.option)
    length = _what_is_known(file, unknown.option or "", unknown.what)
    # Where nobody knows whether the OPTION needs a right, the place is bought only if it does.
    if_needed = " if it needs a right" if file.needs_right(bet.option) is None else ""
    has_to = f"has to buy a place for it before {clock.moment(bet.before)} to keep that limit"
    said = file.known_from(unknown.option or "", unknown.what)
    if bet.known is None:
        # A FACT can say when, from a moment that nobody knows yet.
        nobody = f"nobody has said when anybody can first know {length}"
        if said is not None:
            nobody = f"{said.id} says that {_known_from(file, clock, said)}"
        first = (
            f"{place} might be a BET for {who}: {nobody}. If that is at"
            f" {clock.moment(bet.at)}, it is one{if_needed}: with"
            f" nothing else found out, {who} then {has_to}. If the length can be known sooner,"
            " the report finds no BET."
        )
        lead = "In that case, if"
    else:
        then = " then" if if_needed else ""
        stated = "" if said is None or said.counted is None else f" ({_said_of(file, said)})"
        first = (
            f"{place} is a BET for {who}{if_needed}: with nothing else found out, {who}{then}"
            f" {has_to}, and {length} can first be known at {clock.moment(bet.at)}{stated}:"
            f" {bet.known} states it."
        )
        lead = "If"
    first += f" This plan takes the place from {bet.offer}, which expires at"
    first += f" {clock.moment(bet.expires)}."
    if bet.since is not None:
        first += f" This holds if it is {clock.moment(bet.since)} or later."
    name = _name(file, unknown.option)
    if unknown.what == "duration":
        longer = f"takes longer than {_span(bet.over)}" if bet.over else "takes any time at all"
        longer = f"{name} {longer}"
    else:
        more = f" more than {_span(bet.over)}" if bet.over else ""
        longer = f"people must be at {_starts_at(file, unknown.option)}{more} before {name} starts"
    pots = _names(file.budgets)
    places = [
        f"one for {_people(file, (cover.person or '',))} from {cover.by}"
        + _at_what_cost(cover, pots)
        for cover in bet.bought
    ]
    second = (
        f"{lead} {longer}, {_clash(file, bet)}. This holds with nothing else found out, and"
        " with these places bought by then and no other place of an OFFER that has expired:"
        f" {_listed(places)}."
    )
    return [first, second, _stake_in_words(file, bet)]


def _offer_of(file: File, id: str) -> Offer:
    """The OFFER with this id."""
    return next(each for each in file.facts if isinstance(each, Offer) and each.id == id)


def _bought_at(terms: Sequence[Term], bought: int) -> tuple[Term, ...]:
    """The terms of a place of an OFFER as they are once it is bought at this time: each term
    that counts from the purchase starts that long after it."""
    return tuple(
        replace(term, since=bought + term.counted.seconds)
        if term.counted is not None and term.counted.moment == "purchase"
        else term
        for term in terms
    )


def _holds_at(file: File, bet: Bet) -> Holding:
    """The term for cancelling that holds at the time of a BET for its place, bought before its
    OFFER expires.

    Where terms count from the purchase, it is the term that holds whenever the place is
    bought: at the earliest time it can be, and just before the OFFER expires. The earliest
    is the time now or the time the OFFER goes on sale, the later of the two. Where the FILE
    states neither, it is early enough for every such term to have started. The terms come
    in the order of time, so a place bought later never has a later term holding then. Where
    the two differ, it depends on when the place is bought.
    """
    offer = _offer_of(file, bet.offer)
    # A term whose time moves with the plan starts where the plan of the BET puts it.
    starts = dict(bet.starts)
    terms = [
        replace(term, since=starts[moves[0]] + moves[1])
        if (moves := term.moves) is not None and moves[0] in starts
        else term
        for term in offer.cancelling
    ]
    after = [term.counted.seconds for term in terms if term.counted and _from_purchase(term)]
    if not after:
        return term_at(terms, bet.at)
    now = file.now()
    floor = [each for each in (offer.opens, None if now is None else now.at) if each is not None]
    earliest = max(floor) if floor else min(bet.at - max(after), bet.expires - 1)
    held = [
        _which_holds(_bought_at(terms, bought), bet.at) for bought in (earliest, bet.expires - 1)
    ]
    if held[0] != held[1] or held[0] is None:
        return Holding(False)
    return Holding(True, None if held[0] < 0 else terms[held[0]])


def _which_holds(terms: Sequence[Term], at: int) -> int | None:
    """Which term of a list holds at a time, by its place in the list: -1 where none has
    started, and None where nobody can tell yet."""
    held = term_at(terms, at)
    if not held.known:
        return None
    return -1 if held.term is None else next(i for i, term in enumerate(terms) if term is held.term)


def _from_purchase(term: Term) -> bool:
    """Whether a term counts from the purchase."""
    return term.counted is not None and term.counted.moment == "purchase"


def _stake_in_words(file: File, bet: Bet) -> str:
    """The STAKE of a BET: what cancelling the place costs at the time of the BET, by the
    terms for cancelling that its OFFER states."""
    offer = _offer_of(file, bet.offer)
    if not offer.cancelling:
        return f"At STAKE: unknown. The FILE states no terms for cancelling a place of {offer.id}."
    held = _holds_at(file, bet)
    if not held.known:
        bought = any(_from_purchase(term) for term in offer.cancelling)
        return f"At STAKE: unknown. When a term for cancelling a place of {offer.id} starts" + (
            " depends on when the place is bought." if bought else " is not known yet."
        )
    term = held.term
    if term is None:
        return f"At STAKE: unknown. The terms of {offer.id} say nothing of cancelling then."
    if term.refused:
        return (
            f"At STAKE: what the place cost. The terms of {offer.id} say that the seller"
            " accepts no cancellation then."
        )
    if term.costs is None:
        return f"At STAKE: unknown. The terms of {offer.id} do not say what cancelling costs then."
    if not term.costs:
        return f"Nothing is at STAKE: by the terms of {offer.id}, cancelling costs nothing then."
    return (
        f"At STAKE: {_loss(term.costs)}, what cancelling a place of {offer.id} costs then, by its"
        " terms."
    )


def _stake_as_json(file: File, bet: Bet) -> dict[str, object]:
    """The STAKE of a BET as JSON: ``stake`` holds its amounts, or None where it is unknown.
    Where the terms say that the seller accepts no cancellation then, ``accepted`` is false and
    the STAKE is what the place cost."""
    held = _holds_at(file, bet)
    term = held.term
    if not held.known:
        return {"stake": None, "term_known": False}
    if term is None or term.costs is None:
        return {"stake": None, **({"accepted": False} if term is not None and term.refused else {})}
    return {"stake": [_money_as_json(each) for each in term.costs]}


def _at_what_cost(cover: Cover, pots: dict[str, str]) -> str:
    """What a place of an OFFER costs and the BUDGET that pays it, as words after the place."""
    if cover.price is None:
        cost = " at a price that the FILE has yet to state"
    elif not cover.price.amount:
        cost = " at no cost"
    else:
        cost = f" for {cover.price}"
    if cover.shared_by:
        return f"{cost}, of which {_shares_in_words(cover.shared_by, pots)}"
    return cost if cover.budget is None else f"{cost} from {pots[cover.budget]}"


def _clash(file: File, bet: Bet) -> str:
    """What a BET clashes with, in words: what the buyer cannot do once the length is long."""
    who, place = _people(file, (bet.person,)), _name(file, bet.option)
    if bet.record is None:
        return f"{who} cannot take part in {place}"
    lock = next(
        (each for each in file.decisions if isinstance(each, Lock) and each.id == bet.record), None
    )
    if lock is not None and bet.whose == bet.person:
        return f"{who} cannot take part in both {place} and {_name(file, lock.option)}"
    if lock is not None:
        does = f"take part in {_name(file, lock.option)}"
    else:
        want = next(each for each in file.wants if each.id == bet.record)
        if want.at_most is not None:
            does = f"keep to {_limit(file, want.at_most)}"
        elif want.at_least is not None:
            does = f"take part in {_at_least(file, want.at_least)}"
        elif want.time_of_day is not None:
            does = f"take part in {_times_of_day(file, want.time_of_day)}"
        elif want.shares_with:
            does = f"share a place with {_sharing_with(file, want)}"
        elif want.together is not None:
            does = _being_together(file, want, want.musts)
        elif want.ends_at is None:
            does = f"take part in an OPTION that SATISFIES {_want(file, want.id)}"
        else:
            does = f"end the TRIP at {_names(file.places)[want.ends_at]}"
    if bet.whose == bet.person:
        return f"{who} cannot take part in {place} and also {does}"
    other = _people(file, (bet.whose or "",))
    return f"{who} cannot take part in {place} if {other} is to {does}"


def _terms_in_words(file: File, clock: Clock, in_no_plan: Collection[str] = ()) -> list[str]:
    """The time now, the DEADLINEs and what cancelling costs now, after the rest of a report.

    A FILE that states no time now and no terms for cancelling gets nothing here. Every other
    FILE gets this with each of the three answers. Only one thing turns on the plans: the line
    of a DEADLINE of an OFFER or a BOOKING in ``in_no_plan`` says that no plan that might work
    has anybody in its OPTIONs.
    """
    now = file.now()
    bookings = {fact.id: fact for fact in file.facts if isinstance(fact, Booking)}
    if not _states_terms(file):
        return []
    held = {
        id: f"{id}, the BOOKING for {_booked(file, booking)}" for id, booking in bookings.items()
    }
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}

    def unused(fact: Booking | Offer) -> str:
        if fact.id not in in_no_plan:
            return ""
        names = [_name(file, option, "or") for option in _in_file_order(file, fact)]
        return f" No plan that might work has anybody in {_listed(names, 'or')}."

    def row(each: Deadline | Expiry | Opening) -> str:
        if isinstance(each, Deadline):
            booking = bookings[each.booking]
            return (
                f"  {_deadline_at(file, clock.of(each.booking), each, booking)}:"
                " a term for"
                f" {_TERMS[each.kind].of} {held[each.booking]}, starts. {_change_in_words(each)}"
                f"{unused(booking)}"
            )
        offer = offers[each.offer]
        when = as_stated(file, clock.of(offer.id), each.at, each.counted, offer)
        if isinstance(each, Expiry):
            said = _expiry_in_words(file, offer)
        else:
            said = _opening_in_words(file, offer)
        return f"  {when}: {said}{unused(offer)}"

    def moving(each: Deadline | Expiry | Opening) -> bool:
        if isinstance(each, Deadline):
            return each.at is None and each.moves
        return _sale_moves(each, offers[each.offer])

    found = every_deadline(file)
    rows = [row(each) for each in found if each.at is not None]
    # The time of an OFFER that counts from an OPTION whose start each plan gives moves with
    # the plan, and so does its DEADLINE.
    moves = [row(each) for each in found if each.at is None and moving(each)]
    unknown = [row(each) for each in found if each.at is None and not moving(each)]
    zone = "" if clock.labels else f" (times in {clock.zone})"
    if now is None:
        lines = ["", "This FILE does not state the time now."]
        if rows:
            lines[-1] += (
                " So nobody knows which of its DEADLINEs have passed. All of them, earliest"
                f" first{zone}:"
            )
            lines += rows
        elif unknown or moves:
            lines[-1] += " So nobody knows which of its DEADLINEs have passed."
        else:
            lines[-1] += " Its terms have no DEADLINE."
    else:
        used = f"This report uses {clock.of(now.id).moment(now.at)} as the time now{zone}."
        lines = ["", f"{used} The FACT {now.id} states it."]
        stated = any(costs_now(file, kind) for kind in KINDS_OF_TERMS)
        if rows:
            lines += ["", "DEADLINEs after that time, earliest first:", *rows]
        elif not unknown and not moves and (stated or file.dated_offers() or _going_on_sale(file)):
            lines += ["", "No DEADLINE comes after that time."]
    if moves:
        lines += ["", "DEADLINEs whose time moves with the plan: each plan gives it.", *moves]
    if unknown:
        lines += [
            "",
            "DEADLINEs whose time nobody knows yet, so nobody knows whether they have passed:",
            *unknown,
        ]
    if now is None:
        for kind in KINDS_OF_TERMS:
            always = _at_any_time(file, kind)
            if always:
                lines += ["", _TERMS[kind].at_any_time]
                for id, cost in always:
                    said = _TERMS[kind].none_accepted if cost is None else _loss(cost)
                    lines.append(f"  {held[id]}: {said}")
    else:
        for kind in KINDS_OF_TERMS:
            costs = costs_now(file, kind)
            refused = not_accepted_now(file, kind)
            unsure = unknown_now(file, kind)
            plan_given = moving_now(file, kind)
            if costs:
                lines += ["", _TERMS[kind].now]
                for id, cost in costs:
                    said = "the FILE does not say" if cost is None else _loss(cost)
                    if id in refused:
                        said = _TERMS[kind].none_accepted
                    if id in unsure:
                        said = MOVING_NOW if id in plan_given else UNKNOWN_NOW
                    lines.append(f"  {held[id]}: {said}")
    # A BOOKING that states neither kind of terms is named once, for both.
    no_terms = [with_no_terms(file, kind) for kind in KINDS_OF_TERMS]
    neither = [id for id in no_terms[0] if id in no_terms[1]]
    if neither:
        lines += ["", f"No terms for cancelling or for changing are stated for {_listed(neither)}."]
    for kind, unstated in zip(KINDS_OF_TERMS, no_terms, strict=True):
        only = [id for id in unstated if id not in neither]
        if only:
            lines += ["", f"No terms for {kind} are stated for {_listed(only)}."]
    undated = with_no_expiry(file)
    if undated:
        lines += ["", f"No time of expiry is stated for {_listed(undated)}."]
    return lines


def _at_any_time(file: File, kind: str) -> list[tuple[str, tuple[Money, ...] | None]]:
    """What a report says of each BOOKING for any time, in the FILE's order.

    A cost that its terms state for all time. None: its terms say for all time that the
    seller accepts no cancellation, or no change.
    """
    costs = dict(costs_at_any_time(file, kind))
    never = not_accepted_at_any_time(file, kind)
    bookings = [fact.id for fact in file.facts if isinstance(fact, Booking)]
    return [(id, costs.get(id)) for id in bookings if id in costs or id in never]


def _states_terms(file: File) -> bool:
    """Whether a report of this FILE has a last part: the time now, DEADLINEs, terms.

    It has one where the FILE states the time now, terms for cancelling a BOOKING or for
    changing it, when an OFFER expires, or when an OFFER goes on sale.
    """
    stated = any(
        isinstance(fact, Booking) and (fact.cancelling or fact.changing) for fact in file.facts
    )
    timed = any(isinstance(fact, Offer) and fact.expires_counted is not None for fact in file.facts)
    return (
        file.now() is not None
        or stated
        or timed
        or bool(file.dated_offers())
        or _going_on_sale(file)
    )


def _going_on_sale(file: File) -> bool:
    """Whether an OFFER of the FILE states when it goes on sale."""
    return any(
        isinstance(fact, Offer) and (fact.opens is not None or fact.opens_counted is not None)
        for fact in file.facts
    )


def _with_expired(file: File, offers: Sequence[str]) -> list[str]:
    """The OFFERs that a COMPLETE set of rights names, each marked where it has expired.

    The set names an OFFER as long as the FILE holds it. Whether a place of it can still be
    bought is another matter.
    """
    return [f"{id} (expired)" if id in file.expired else id for id in offers]


def _expiry_in_words(file: File, offer: Offer) -> str:
    """What ends when an OFFER expires: the chance to buy its places, at its price.

    Nothing is added up: nobody loses the price of every place by waiting.
    """
    return _sale_in_words(file, offer, "expires", "ends")


def _opening_in_words(file: File, offer: Offer) -> str:
    """What begins when an OFFER goes on sale: the chance to buy its places, at its price."""
    return _sale_in_words(file, offer, "goes on sale", "begins")


def _sale_in_words(file: File, offer: Offer, does: str, chance: str) -> str:
    """The line of a DEADLINE of an OFFER: what it ``does``, and that the chance to buy its
    places, at its price, ends or begins."""
    one = offer.places == 1
    places = "1 place" if one else f"up to {offer.places} places"
    if offer.price is None:
        price = ""
    elif not offer.price.amount:
        price = " at no cost"
    else:
        price = f" at {offer.price}{'' if one else ' each'}"
    said = f"The chance to buy {places}{price} {chance}."
    if offer.price is None:
        said += f" The FILE does not state {'its' if one else 'their'} price."
    return f"{offer.id}, the OFFER for {_booked(file, offer)}, {does}. {said}"


@dataclass(frozen=True)
class _Terms:
    """The words for one kind of terms of a BOOKING: those for cancelling, or for changing.

    The terms for changing state a fee: what the seller charges for making a change. What
    the changed BOOKING costs more or less is no part of it. So each line about a term for
    changing names the fee, and its STAKE is in the fee.
    """

    of: str  # what a term is for, after "a term for"
    now: str  # the line above what it costs at the time now
    at_any_time: str  # the line above what it costs at any time
    costs: str  # before the cost in the term that starts, which "in it" follows
    unsaid: str  # that the FILE states no cost in the term that starts
    it_cost: str  # before the cost in the term before it
    unsaid_before: str  # that the FILE states no cost, before where it states none
    stake: str  # after "STAKE", where the STAKE is of one part only
    none_accepted: str  # that the seller accepts none
    whether_accepted: str  # that the FILE does not say whether the seller accepts one
    chance: str  # what is lost where the seller accepts none from then on


_TERMS = {
    "cancelling": _Terms(
        of="cancelling",
        now="What cancelling costs now:",
        at_any_time="What cancelling costs at any time:",
        costs="Cancelling costs",
        unsaid="The FILE does not say what cancelling costs in it",
        it_cost="It costs",
        unsaid_before="The FILE does not say what it costs",
        stake="",
        none_accepted="the seller accepts no cancellation",
        whether_accepted="The FILE does not say whether the seller accepts a cancellation",
        chance="the chance to cancel it",
    ),
    "changing": _Terms(
        of="changes to",
        now="The fee for a change now, apart from any difference in price:",
        at_any_time="The fee for a change at any time, apart from any difference in price:",
        costs="The fee for a change is",
        unsaid="The FILE does not state the fee for a change in it",
        it_cost="The fee is",
        unsaid_before="The FILE does not state the fee",
        stake=" in the fee",
        none_accepted="the seller accepts no change",
        whether_accepted="The FILE does not say whether the seller accepts a change",
        chance="the chance to change it",
    ),
}


def _change_in_words(found: Deadline) -> str:
    """What cancelling costs in the term that starts at a DEADLINE and in the one before it.

    The words are about those two terms and nothing else: a cost holds until the next term
    starts, and another line says what that term states. A term for changing has the same
    words about the fee for a change. Either term can say that the seller accepts none.
    """
    words = _TERMS[found.kind]
    before = "before it" if found.first else "in the term before it"
    unknown = f"The STAKE{words.stake} is unknown."
    refuses = f"{words.none_accepted[0].upper()}{words.none_accepted[1:]}"
    if found.refused_after:
        # A chance ends only where the FILE says that there was one: a term with a cost.
        if found.before is None:
            return f"{refuses} in it. {words.whether_accepted} {before}. The STAKE is unknown."
        earlier = f"{words.costs} {_loss(found.before)} in the term before it"
        return f"{refuses} in it. {earlier}. At STAKE: {words.chance}."
    if found.refused_before:
        # There was nothing to do before the DEADLINE, so waiting loses nothing.
        states = (
            words.unsaid if found.after is None else f"{words.costs} {_loss(found.after)} in it"
        )
        return f"{states}. {refuses} in the term before it, so nothing is at STAKE."
    if found.after is None:
        if found.before is None:
            return f"{words.unsaid}, or {before}. {unknown}"
        earlier = f"{words.it_cost} {_loss(found.before)} in the term before it"
        return f"{words.unsaid}. {earlier}. {unknown}"
    later = f"{words.costs} {_loss(found.after)} in it"
    nothing = f"Nothing is at STAKE{words.stake}."
    if found.before is None:
        at_stake = nothing if found.stake == () else unknown
        return f"{later}. {words.unsaid_before} {before}. {at_stake}"
    sides = f"{later}, and {_loss(found.before)} in the term before it."
    if found.stake is None:
        # More in one currency and less in another: the two are stated, and nothing is added up.
        both = f"{_loss(found.after)}, in place of {_loss(found.before)}"
        return f"{sides} At STAKE{words.stake}: {both}."
    if not found.stake:
        return f"{sides} {nothing}"
    return f"{sides} At STAKE{words.stake}: {_loss(found.stake)}."


def _deadline_at(file: File, clock: Clock, found: Deadline, booking: Booking) -> str:
    """When a DEADLINE of a BOOKING is, in words: its time, and how the FILE states it where it
    counts from another moment, or that nobody knows it yet."""
    return as_stated(file, clock, found.at, found.counted, booking)


type _Timed = Booking | Offer | KnownFrom | Start | End | Complete | TripStart | TripEnd
"""A record with a time that the FILE can count from another moment."""


def _at_stated(
    file: File, clock: Clock, at: int | None, counted: Counted | None, record: _Timed
) -> str:
    """A time of a record in words, after a verb: "at 2:30 pm on ...", with how the FILE states
    it where it counts from another moment, or "30 min after Flight home ends (not known yet,
    ...)" where nobody knows it yet."""
    known = counted is None or (at is not None and counted not in _waits(file, record))
    return f"{'at ' if known else ''}{as_stated(file, clock, at, counted, record)}"


def _waits(file: File, record: _Timed) -> tuple[Counted, ...]:
    """How a FACT that the report reads the FILE without counts each time that nobody knows
    yet, or nothing for any other record."""
    return next((each.waits for each in file.untimed if each.fact.id == record.id), ())


def as_stated(
    file: File,
    clock: Clock,
    at: int | None,
    counted: Counted | None,
    record: _Timed,
) -> str:
    """A time of a record in words: the moment, and how the FILE states it where it counts
    from another moment, or that nobody knows it yet."""
    if counted is None:
        return clock.moment(at or 0)
    return _counted_time(file, clock, at, counted, record)


def term_starts(file: File, clock: Clock, term: Term, record: Booking | Offer) -> str:
    """When a term of a BOOKING or an OFFER starts, in words, after "from"."""
    if term.counted is not None:
        return _counted_time(file, clock, term.since, term.counted, record)
    if term.since is None:
        return "when it is bought" if isinstance(record, Offer) else "when it was made"
    return clock.moment(term.since)


def _counted_time(
    file: File, clock: Clock, at: int | None, counted: Counted, record: _Timed
) -> str:
    """A time that the FILE states as a length of time before or after another moment.

    Where that moment is fixed, the time comes first, and then how the FILE states it. Where
    the time moves with the plan, the words say how the FILE states it, and nothing more: each
    plan gives the time. Otherwise the words say that nobody knows the time yet, and why. A
    place of an OFFER is bought at a time of its own: the words say how long after.
    """
    if counted.moment == "purchase" and isinstance(record, Offer):
        if not counted.days and not counted.seconds:
            return "when it is bought"
        return f"{_offset_in_words(counted.days, counted.seconds)} after it is bought"
    said, why = counted_in_words(file, counted, record.id)
    if any(each.fact.id == record.id for each in file.tied):
        return said
    if at is None and isinstance(record, Start) and record.moving():
        return said
    if at is None and isinstance(record, TripStart | TripEnd) and record.moves is not None:
        return said
    if at is None and isinstance(record, Offer) and _moves(record, counted):
        return said
    if at is None and isinstance(record, Complete) and _span_moves(record, counted):
        return said
    if at is None and isinstance(record, KnownFrom) and record.moves is not None:
        return said
    if at is None and isinstance(record, Booking | Offer) and _term_moves(record, counted):
        return said
    if at is None or counted in _waits(file, record):
        return f"{said} (not known yet, since {why})"
    return f"{clock.moment(at)} ({said})"


def _span_moves(span: Complete, counted: Counted) -> bool:
    """Whether this end of the span of a COMPLETE set of travel, as the FILE counts it, moves
    with the plan."""
    ends = zip(span.counted, span.moves, strict=True)
    return any(counts is counted and moves is not None for counts, moves in ends)


def _term_moves(record: Booking | Offer, counted: Counted) -> bool:
    """Whether the time of a term of a BOOKING or an OFFER, as the FILE counts it, moves with
    the plan."""
    terms = (term for kind in KINDS_OF_TERMS for term in record.terms(kind))
    return any(term.counted is counted and term.moves is not None for term in terms)


def _moves(offer: Offer, counted: Counted) -> bool:
    """Whether this time of an OFFER, as the FILE counts it, moves with the plan: when it
    expires, or when it goes on sale."""
    if counted is offer.expires_counted and offer.expires_moves is not None:
        return True
    return counted is offer.opens_counted and offer.opens_moves is not None


def counted_in_words(file: File, counted: Counted, record: str) -> tuple[str, str]:
    """How the FILE states a time that counts from another moment, in words, and what fixes
    that moment: "2 days before Night at the hotel starts", and "no FACT fixes when Night at
    the hotel starts". ``record`` is the BOOKING whose purchase it can count from. A length of
    nothing is the moment itself: "when Night at the hotel starts"."""
    length = _offset_in_words(counted.days, counted.seconds)
    at = "when" if not counted.days and not counted.seconds else None
    if counted.moment == "purchase":
        said = f"{at or f'{length} after'} {record} was made"
        return said, f"{record} does not say when it was made"
    side = "after" if counted.after else "before"
    name = _name(file, counted.option or "")
    does = "starts" if counted.moment == "start" else "ends"
    return f"{at or f'{length} {side}'} {name} {does}", f"no FACT fixes when {name} {does}"


def _said_of(file: File, said: KnownFrom) -> str:
    """How a FACT about when something can first be known counts that time, in words."""
    return counted_in_words(file, said.counted, said.id)[0] if said.counted else ""


def _offset_in_words(days: int, seconds: int) -> str:
    """A length of time that counts days: 2 days, 1 day 12 h, 48 h."""
    counted = [] if not days else [f"{days} day" if days == 1 else f"{days} days"]
    if seconds or not days:
        counted.append(_span(seconds))
    return " ".join(counted)


def _counted_as_json(counted: Counted) -> dict[str, object]:
    """How the FILE states a time that counts from another moment, as the FILE writes it."""
    side = "after" if counted.after else "before"
    return {
        "length": counted.length,
        side: counted.moment,
        **({} if counted.option is None else {"of": counted.option}),
    }


def _loss(costs: Sequence[Money]) -> str:
    """What cancelling costs, in words: each amount with its currency, or nothing."""
    return _listed([str(each) for each in costs]) if costs else "nothing"


def _terms_as_json(file: File, in_no_plan: Collection[str] = ()) -> dict[str, object]:
    """The time now, the DEADLINEs and what cancelling costs now, for the report as JSON.

    A DEADLINE of an OFFER or a BOOKING in ``in_no_plan`` has ``in_no_plan`` set to true:
    no plan that might work has anybody in its OPTIONs.

    Empty for a FILE that states no time now and no terms for cancelling. A list of amounts
    that is empty says nothing. None says that the FILE states no cost, and for a STAKE that
    it is unknown or not one sum. Where the FILE states no time now, the costs that hold at
    any time stand in for the costs now.

    A term can say that the seller accepts none. Its side of a DEADLINE has no amounts, and
    the DEADLINE has ``accepted_before`` or ``accepted_from_then`` beside it, stated as
    false. Its ``change`` is "ends" after a stated cost and "starts" before one, and its
    STAKE is None where a chance ends: the FILE gives that no amount. A row of what holds
    now, or at any time, has ``accepted`` in the same way, with no costs. Without the
    member, a side or a row with no costs says only that the FILE states none.
    """
    now = file.now()
    bookings = {fact.id: fact for fact in file.facts if isinstance(fact, Booking)}
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}
    if not _states_terms(file):
        return {}

    def amounts(costs: Sequence[Money] | None) -> list[dict[str, str] | None] | None:
        return None if costs is None else [_money_as_json(each) for each in costs]

    out: dict[str, object] = {}
    if now is not None:
        out["now"] = {"fact": now.id, "at": written(now.at, file.zone)}
    out["deadlines"] = [
        {
            "at": None if each.at is None else written(each.at, file.zone),
            **({} if each.counted is None else {"stated": _counted_as_json(each.counted)}),
            **({"moves": True} if each.at is None and each.moves else {}),
            "kind": each.kind,
            "booking": each.booking,
            "options": _in_file_order(file, bookings[each.booking]),
            "before": amounts(each.before),
            "from_then": amounts(each.after),
            "change": each.change,
            "stake": amounts(each.stake),
            "first_term": each.first,
            # Only where a term says that the seller accepts none: its side has no amounts.
            **({"accepted_before": False} if each.refused_before else {}),
            **({"accepted_from_then": False} if each.refused_after else {}),
            **({"in_no_plan": True} if each.booking in in_no_plan else {}),
        }
        if isinstance(each, Deadline)
        else {
            **_sale_as_json(file, each, offers[each.offer]),
            **({"in_no_plan": True} if each.offer in in_no_plan else {}),
        }
        for each in every_deadline(file)
    ]
    for kind in KINDS_OF_TERMS:
        costs = costs_now(file, kind)
        refused = not_accepted_now(file, kind)
        unsure = unknown_now(file, kind)
        if costs:
            out[f"{kind}_now"] = [
                {
                    "booking": id,
                    "options": _in_file_order(file, bookings[id]),
                    "costs": amounts(cost),
                    **({"accepted": False} if id in refused else {}),
                    **({"term_known": False} if id in unsure else {}),
                    **({"term_moves": True} if id in moving_now(file, kind) else {}),
                }
                for id, cost in costs
            ]
        always = _at_any_time(file, kind)
        if now is None and always:
            out[f"{kind}_at_any_time"] = [
                {
                    "booking": id,
                    "options": _in_file_order(file, bookings[id]),
                    "costs": amounts(cost),
                    **({"accepted": False} if cost is None else {}),
                }
                for id, cost in always
            ]
    for kind in KINDS_OF_TERMS:
        unstated = with_no_terms(file, kind)
        if unstated:
            out[f"no_terms_for_{kind}"] = list(unstated)
    undated = with_no_expiry(file)
    if undated:
        out["no_expiry_stated"] = list(undated)
    return out


def _sale_moves(found: Expiry | Opening, offer: Offer) -> bool:
    """Whether the time at which an OFFER expires or goes on sale moves with the plan."""
    if isinstance(found, Expiry):
        return found.at is None and offer.expires_moves is not None
    return found.at is None and offer.opens_moves is not None


def _sale_as_json(file: File, found: Expiry | Opening, offer: Offer) -> dict[str, object]:
    """When an OFFER expires or goes on sale, for the report as JSON: the OFFER, its places
    and its price.

    The price is None where the FILE states none. The time is None where nobody knows it
    yet, and ``stated`` gives it as the FILE states it, where it counts from another moment.
    Where it moves with the plan, ``moves`` says so, and the time is None too: each plan
    gives it.
    """
    return {
        "at": None if found.at is None else written(found.at, file.zone),
        **({} if found.counted is None else {"stated": _counted_as_json(found.counted)}),
        **({"moves": True} if _sale_moves(found, offer) else {}),
        "kind": "expiry" if isinstance(found, Expiry) else "opening",
        "offer": offer.id,
        "options": _in_file_order(file, offer),
        "places": offer.places,
        **({"holds": offer.holds} if offer.holds > 1 else {}),
        "price": _money_as_json(offer.price),
    }


def _budgets(file: File, first: str = "") -> list[str]:
    """The BUDGETs of a FILE in words: who may draw on each, and the currencies it holds.

    ``first`` is a sentence to start with.
    """
    for_objects = any(isinstance(fact, Offer) and fact.objects for fact in file.facts)
    shared = any(isinstance(fact, Offer) and fact.holds > 1 for fact in file.facts)
    whom = ["the PERSON who takes it"]
    if shared:
        whom.append("one of the PERSONs who share it")
    if for_objects:
        whom.append("the OBJECT that it covers")
    listed = f"{', '.join(whom[:-1])}, or {whom[-1]}," if len(whom) > 1 else whom[0]
    rule = (
        f"{first}A place with a price above nothing is paid from a BUDGET that lists {listed}"
        " and holds the currency of the price."
    )
    if file.caps and len(file.budgets) > 1:
        # Without a cap, a BUDGET that can pay part of a price can pay all of it.
        rule += " Several such BUDGETs can share the price of a place for PERSONs."
    if not file.budgets:
        return [f"{rule} This FILE names no BUDGET."]
    lines = [f"{rule} The BUDGETs of this FILE:"]
    # One list of PERSONs and OBJECTs: no two of them show the same name.
    shown = _names([*file.persons, *file.objects], "and")
    for budget in file.budgets:
        listed = [shown[person.id] for person in file.persons if person.id in budget.persons]
        listed += [shown[thing.id] for thing in file.objects if thing.id in budget.objects]
        whose = f"for {_listed(listed)}" if listed else "it lists no PERSON"
        holds = _listed(budget.currencies)
        lines.append(f"  {_names(file.budgets)[budget.id]}: {whose}; it holds {holds}")
    return lines


def _feasible(
    file: File,
    clock: Clock,
    report: Report,
    set_starts: Collection[str] = (),
    set_lengths: Collection[str] = (),
) -> list[str]:
    to_buy = _to_buy(file, report)
    # Nothing checks a must or a must-not in words only: the trip works by everything else.
    checked = " by everything that can be checked" if file.unchecked else ""
    if not report.robust:
        lines = [
            f"FEASIBLE, with a WARNING: this trip can work{checked}, but no plan is sure to hold."
        ]
    elif to_buy:
        lines = [
            f"FEASIBLE, with a WARNING: this trip works{checked}, but not everything is booked yet."
        ]
    else:
        lines = [f"FEASIBLE: this trip works{checked}."]
    if verify := _verify(file, report):
        lines[0] += f" Verify the estimates or assumptions behind {_listed(verify)}."
    marks = _marks(file, clock, report)
    lines.extend(f"! {warning}" for warning in marks.total)
    carried = _carried_in(report)
    zones = step_zones(file, report.itinerary)
    day, zone = None, None
    for number, (step, positions) in enumerate(_lines(report.itinerary)):
        starts, ends = zones[positions[0]]
        if (clock.on(starts).day(step.start), starts) != (day, zone):
            day, zone = clock.on(starts).day(step.start), starts
            lines += ["", f"{clock.on(starts).day_name(step.start)} (times in {starts})"]
        what = _step_name(file, step)
        # An OPTION can happen with nobody in it: then the line names nobody.
        who = f", {_people(file, step.persons)}" if step.persons else ""
        lines.append(f"  {clock.on(starts).steps(step.start, step.end, day, ends)}: {what}{who}")
        lines += [f"    ! {mark}" for mark in marks.steps.get(number, [])]
        for thing, person in step.handed:
            taker = _people(file, (person,))
            lines.append(f"    {taker} takes {_names(file.objects)[thing]} here.")
        for thing in carried.get(step.option, []):
            lines.append(f"    This carries {_names(file.objects)[thing]}.")
    if not report.itinerary:
        lines += ["", "The plan has no steps. Check that the FILE covers the trip you want."]
    if to_choose := _to_choose(file, report, set_starts):
        these, shows = ("these start", "each") if len(to_choose) > 1 else ("this starts", "it")
        lines += [
            "",
            f"The planners choose when {these}, and nobody has chosen yet. The plan shows"
            f" {shows} at the time that a fixed rule gives:",
            *(f"  {_name(file, option)}" for option in to_choose),
        ]
    if chosen := _chosen(file, report, set_lengths):
        these, each = ("these lengths", " for each") if len(chosen) > 1 else ("this length", "")
        if _added_up(file, report):
            each = f"{each}, given the lengths of the OPTIONs before it in the FILE"
        lines += [
            "",
            f"The planners choose {these}. The plan shows the shortest with which it works{each}:",
            *(f"  {_span(least)} for {_name(file, option)}" for option, least in chosen),
        ]
    if set_here := _set_lengths(file, report, set_lengths):
        these, them = ("these lengths", "them") if len(set_here) > 1 else ("this length", "it")
        why = _set_for(file, [option for option, _ in set_here])
        lines += [
            "",
            f"The planners choose {these}, and the plan sets {them} for {why}:",
            *(f"  {_span(length)} for {_name(file, option)}" for option, length in set_here),
        ]
    relied_on = [fact for fact in file.facts if fact.id in report.relies_on]
    if not report.robust:
        if marks.total or marks.early:
            warning = "WARNING: no plan is sure to hold throughout the stated duration ranges."
            if marks.total:
                warning += " A minimum time applies to the total across qualifying steps."
            if marks.steps:
                meaning = "a risk or a right still to buy" if to_buy else "a timing risk"
                warning += f' A "!" under a step marks {meaning}.'
        else:
            warning = (
                "WARNING: no plan is sure to hold if the uncertain parts take their longest."
                f' Each line marked "!"{" that names no OFFER" if to_buy else ""} says what would'
                " go wrong at the step above it."
            )
        lines += ["", warning]
    elif any(isinstance(fact, Duration) and fact.contingent for fact in relied_on):
        lines += [
            "",
            "This plan holds however long the uncertain parts take, within the ranges the FILE"
            " states.",
        ]
    if to_buy:
        people = any(cover.person is not None for covers in to_buy.values() for cover in covers)
        things = any(cover.object is not None for covers in to_buy.values() for cover in covers)
        says = "who still has to buy a right" if people else ""
        if things:
            # A place for an OBJECT can be one that only might have to be bought.
            for_sure = any(
                covers[0].object is not None and not if_needed
                for (_, _, _, _, if_needed), covers in to_buy.items()
            )
            maybe = any(
                covers[0].object is not None and if_needed
                for (_, _, _, _, if_needed), covers in to_buy.items()
            )
            needs = "still needs" if for_sure else "might still need"
            a_right = "one" if people else "a right"
            says += f"{' and ' if people else ''}which OBJECT {needs} {a_right}"
            if for_sure and maybe:
                says += ", or might"
        lines += [
            "",
            "WARNING: not everything is booked yet."
            f' A line marked "!" that names an OFFER says {says}.'
            " Only a BOOKING secures one.",
        ]
    if report.relies_on:
        lines += ["", f"The plan relies on these {_kinds(file, report.relies_on)}:"]
        for record in report.relies_on:
            # A BOOKING can cover more PERSONs than the plan credits to it.
            found = next((fact for fact in file.facts if fact.id == record), None)
            credited = tuple(
                cover.person
                for cover in report.rights
                if cover.by == record and cover.person is not None
            )
            # The OBJECTs that the plan uses the BOOKING for.
            things = [
                carried.object
                for carried in report.objects
                if any(use.by == record for use in carried.uses)
            ]
            used_for = ""
            if isinstance(found, Booking) and not credited and not things:
                # In a FILE with a cap, a plan relies on a BOOKING whose right nobody uses.
                used_for = "; this plan counts what it paid, and nobody uses its right"
            elif isinstance(found, Booking) and (
                set(credited) != set(found.covers) or set(things) != set(found.objects)
            ):
                # One list of PERSONs and OBJECTs: no two of them show the same name.
                shown = _names([*file.persons, *file.objects], "and")
                users = [shown[person.id] for person in file.persons if person.id in credited]
                users += [shown[thing.id] for thing in file.objects if thing.id in things]
                used_for = f"; this plan uses it for {_listed(users)}"
            lines.append(f"  {record}: {_record(file, clock, record)}{used_for}")
    if report.supplies:
        lines += ["", "Who meets the requirements:"]
        able = _names(file.capabilities)
        for supply in report.supplies:
            name, what = _name(file, supply.option), able[supply.capability]
            who = _people(file, supply.persons)
            one = len(supply.persons) == 1
            if supply.of is None:
                silent = f"The FILE does not say whether {name} requires {what}"
                have = "has" if one else "have"
                lines.append(
                    f"  {silent}. {who} {have} that CAPABILITY, so the plan holds if it does."
                )
            else:
                whom = "one PERSON" if supply.of == "one" else "each PERSON"
                meet = "meets" if one else "meet"
                lines.append(f"  {name} requires {what} of {whom}. {who} {meet} that requirement.")
    if report.objects:
        lines += ["", "Where each OBJECT is:"]
        together = _together(report.rights)
        for carried in report.objects:
            lines += _carried_in_words(file, clock, report.itinerary, carried)
            if carried.object in together:
                name = _names(file.objects)[carried.object]
                said = _together_in_words(file, name, together[carried.object])
                lines.append(f"    {said}")
    money = _money(file, report)
    if money is not None:
        people, pots = _names(file.persons, "and"), _names(file.budgets)
        receipts = [
            f"  {fact.id}: {_payments(file, clock, fact, people, pots)}"
            for fact in file.facts
            if isinstance(fact, Booking) and fact.paid is not None
        ]
        unstated = _with_no_payment(file)
        if unstated:
            receipts.append(f"  No payment is stated for {_listed(unstated)}.")
        if receipts:
            lines += ["", "Payments recorded on BOOKINGs", *receipts]
        if money:
            lines += ["", "The money of this plan, by currency:", *_money_in_words(money)]
    if report.caps or report.person_caps:
        rows = [f"  {_cap_in_words(file, row, report.rights)}" for row in report.caps]
        rows += [f"  {_person_cap_in_words(file, row)}" for row in report.person_caps]
        lines += ["", "The caps:", *rows]
    return lines


def _person_cap_in_words(file: File, row: PersonCapRow) -> str:
    """One cap on a PERSON of a plan that works: its limit, and what counts toward it."""
    cap = next(each for each in file.person_caps.values() if each.id == row.cap)
    places = -int(cap.limit.amount.as_tuple().exponent)
    paid = f"{share_amount(row.paid, places)} paid" if row.paid else "nothing paid"
    # A share of what is still to pay counts all the same.
    if row.paid and any(
        part.still_to_pay and part.money is not None and part.money.currency == cap.limit.currency
        for fact in file.facts
        if isinstance(fact, Booking)
        for part in fact.paid or ()
    ):
        paid += " or still to pay"
    if row.unsplit:
        paid += f", counting all of {_listed(list(row.unsplit))}, as nobody has said how"
        paid += " it splits" if len(row.unsplit) == 1 else " they split"
    if row.unsourced:
        which = _listed(list(row.unsourced))
        paid += f", counting the payments of {which} that name no BUDGET"
    parts = [paid, f"{share_amount(row.to_buy, places)} still to buy"]
    if row.if_needed:
        more = share_amount(row.if_needed, places)
        parts.append(f"up to {more} more to buy, depending on which OPTIONs need a right")
    least = "at least " if row.if_needed or row.unsourced else ""
    parts.append(f"{least}{share_amount(row.left, places)} left")
    whose = _people(file, (cap.person,))
    return f"{cap.id}: at most {cap.limit} of what is {whose}'s cost: {'; '.join(parts)}"


def _person_cap_as_json(file: File, row: PersonCapRow) -> dict[str, object]:
    """One cap on a PERSON with the amounts of its sum, each as text in the cap's currency."""
    cap = next(each for each in file.person_caps.values() if each.id == row.cap)
    places = -int(cap.limit.amount.as_tuple().exponent)
    return {
        "cap": cap.id,
        "person": cap.person,
        "currency": cap.limit.currency,
        "limit": str(cap.limit.amount),
        "paid": share_amount(row.paid, places),
        "counted_in_full": list(row.unsplit),
        "counted_with_no_budget": list(row.unsourced),
        "to_buy": share_amount(row.to_buy, places),
        "to_buy_at_most_if_needed": share_amount(row.if_needed, places),
        "left": share_amount(row.left, places),
    }


def money_by_currency(file: File, report: Report) -> list[str]:
    """The money of the plan of a FEASIBLE report, one currency to a line, as the report says
    it under "The money of this plan". Nothing where it has no money to say."""
    return _money_in_words(_money(file, report) or {})


def money_totals(file: File, report: Report) -> list[dict[str, str]]:
    """The money of the plan of a FEASIBLE report, one currency to an entry, as the report
    as JSON gives it under ``totals``."""
    return [
        {
            "currency": currency,
            "paid": _added(sums.paid),
            "to_pay": _added(sums.to_pay),
            "to_buy": _added(sums.to_buy),
            "to_buy_at_most_if_needed": _added(sums.if_needed),
        }
        for currency, sums in (_money(file, report) or {}).items()
    ]


def known_money(file: File, report: Report) -> list[dict[str, str]]:
    """Keep existing payments visible without pricing an itinerary that has no plan."""
    totals = money_totals(file, report)
    if report.answer is Answer.FEASIBLE:
        return totals
    return [{k: row[k] for k in ("currency", "paid", "to_pay")} for row in totals]


def _money_in_words(money: dict[str, _Sums]) -> list[str]:
    """What is paid and what is still to buy in each currency, one currency to a line."""
    lines: list[str] = []
    for currency, sums in money.items():
        parts = [f"{_added(sums.paid)} paid"] if sums.paid else []
        if sums.to_pay:
            parts.append(f"{_added(sums.to_pay)} still to pay ({_listed(list(sums.owed))})")
        if sums.to_buy:
            parts.append(f"{_added(sums.to_buy)} still to buy ({_listed(list(sums.offers))})")
        if sums.if_needed:
            where = " and on where each OBJECT is" if sums.might_be_there else ""
            parts.append(
                f"up to {_added(sums.if_needed)} more, depending on which OPTIONs need a"
                f" right{where} ({_listed(list(sums.offers_if_needed))})"
            )
        lines.append(f"  {currency}: {'; '.join(parts)}")
    return lines


def _carried_in_words(
    file: File, clock: Clock, itinerary: Itinerary, carried: Carried
) -> list[str]:
    """One OBJECT of a plan in words: where it is, then each OPTION that requires or refuses it.

    A time has its date where it is not on the day the plan starts.
    """
    thing = _names(file.objects)[carried.object]
    starts = {step.option: step.start for step in itinerary if step.option is not None}
    ends = {step.option: step.end for step in itinerary if step.option is not None}
    first_day = clock.day(itinerary[0].start)
    stays: list[str] = []
    for stay in carried.stays:
        where = _where(file, stay.where)
        if stay.since is None:
            stays.append(f"{where} when the TRIP starts")
            continue
        name = _name(file, stay.since)
        if stay.how == "arrived":
            # It lies there from the end of the OPTION that it was in, or might have been
            # in. Where nobody knows when that OPTION ends, nobody knows from when.
            over = ends[stay.since]
            if over is None:
                stays.append(f"{where} when {name} ends")
            else:
                stays.append(f"{where} from {clock.time(over, first_day)} (where {name} ends)")
            continue
        how = {
            "handed over": f"handed over in {name}",
            "kept": f"kept by {name}",
            "kept if held": f"kept by {name} if anybody there has {thing}",
            "unknown action": f"the FILE does not say what {name} does with {thing}",
            "unknown requirement": f"the FILE does not say whether {name} requires {thing}",
            "carried": "carried",
        }[stay.how or ""]
        stays.append(f"{where} from {clock.time(starts[stay.since], first_day)} ({how})")
    lines = [f"  {thing}: {'; '.join(stays)}"]
    for use in carried.uses:
        name, where = _name(file, use.option), _where(file, use.where)
        if use.offer is not None and use.stated:
            before = f"Just before it starts: {where}. A place from {use.offer} covers {thing}"
            lines.append(f"    {name} {use.check} {thing}. {before}, once it is bought.")
        elif use.offer is not None:
            silent = f"The FILE does not say whether {name} {use.check} {thing}"
            holds = f"A place from {use.offer} covers {thing}, so the plan holds if it does"
            lines.append(f"    {silent}. Just before it starts: {where}. {holds}.")
        elif use.by is not None and use.stated:
            before = f"Just before it starts: {where}. {use.by} covers {thing}"
            lines.append(f"    {name} {use.check} {thing}. {before}.")
        elif use.by is not None:
            silent = f"The FILE does not say whether {name} {use.check} {thing}"
            holds = f"{use.by} covers {thing}, so the plan holds if it does"
            lines.append(f"    {silent}. Just before it starts: {where}. {holds}.")
        elif use.stated:
            lines.append(f"    {name} {use.check} {thing}. Just before it starts: {where}.")
        else:
            silent = f"The FILE does not say whether {name} {use.check} {thing}"
            holds = f"Just before it starts: {where}, so the plan holds if it does"
            lines.append(f"    {silent}. {holds}.")
    return lines


def _where(file: File, where: Sequence[Where]) -> str:
    """Where an OBJECT is, or each place it might be: with Alex or at the Art Institute.

    A place with no name is somewhere the FILE does not name. An OBJECT that might be with
    any PERSON, at any PLACE or somewhere the FILE does not name is nobody knows where. An
    OPTION that it might be in is not one of those: it is named beside the others.
    """
    outside = [each for each in where if each.option is None]
    if len(outside) == len(file.persons) + len(file.places) + 1:
        return "nobody knows where"
    people, places = _names(file.persons, "or"), _names(file.places, "or")

    def one(each: Where) -> str:
        if each.person is not None:
            return f"with {people[each.person]}"
        if each.place is not None:
            return f"at {places[each.place]}"
        if each.option is not None:
            return f"in {_name(file, each.option, 'or')}"
        return "somewhere the FILE does not name"

    return _listed([one(each) for each in where], "or")


def _kinds(file: File, records: Sequence[str]) -> str:
    """The kinds of record in a list, and no kind that is not in it: FACTs, WANTs and DECISIONs."""
    kinds = (("FACTs", file.facts), ("WANTs", file.wants), ("DECISIONs", file.decisions))
    return _listed([kind for kind, held in kinds if any(each.id in records for each in held)])


def together(itinerary: Itinerary) -> list[Step]:
    """The steps as a plan shows them, in the same order.

    Steps next to each other that differ only in the PERSON share a line: those PERSONs take the
    same WAY at the same time. Nothing is moved and nothing is left out. So what each PERSON
    does, and in what order, reads the same as in the ITINERARY.
    """
    return [step for step, _ in _lines(itinerary)]


def zoned(file: File, itinerary: Itinerary) -> list[tuple[Step, tuple[str, str]]]:
    """The steps as a plan shows them, as ``together`` gives them, each with the time zone on
    whose clocks it starts and the one on whose clocks it ends."""
    zones = step_zones(file, itinerary)
    return [(step, zones[positions[0]]) for step, positions in _lines(itinerary)]


def _lines(itinerary: Itinerary) -> list[tuple[Step, list[int]]]:
    """Each line of the plan: the step it shows, and the positions of the steps it stands for."""
    lines: list[tuple[Step, list[int]]] = []
    for position, step in enumerate(itinerary):
        if lines and step.option is None:
            shown, positions = lines[-1]
            alike = replace(shown, persons=step.persons) == step
            if alike and not set(shown.persons) & set(step.persons):
                both = replace(shown, persons=(*shown.persons, *step.persons))
                lines[-1] = (both, [*positions, position])
                continue
        lines.append((step, [position]))
    return lines


def checks_in_preview(file: File, report: Report, which: str = "") -> list[str]:
    """One set of conditions to check together, or the first risk in the schedule."""
    if report.answer is not Answer.UNDETERMINED:
        return first_timing_risk(file, report, which)
    # Never turn alternatives into one checklist or detach a case from its deadline.
    if len(report.missing) != 1 or any(end is not None for end in report.before):
        return []
    (case,) = report.missing
    label = f"{which} — " if which else ""
    bet = " See the BETs in the full report." if any(item.bets for item in case) else ""
    if not report.before and len(case) == 1 and case[0].at_most is not None:
        return [f"  {label}Check whether {_case(file, case)}.{bet}"]

    # Keep each WANT with the OPTION that would have to deliver it or avoid it.
    if not case or any(item.unknown.what not in ("satisfies", "does not satisfy") for item in case):
        return []
    check = "Check together" if len(case) > 1 else "Check"
    options = _names((*file.options, *file.ways), "—")
    wants = _names(file.wants, "—")
    lines = [f"  {label}{check}{bet}"]
    for item in case:
        fact = item.unknown
        how = "with" if fact.what == "satisfies" else "without"
        lines.append(f"    {options[fact.option or '']} — {how} {wants[fact.want or '']}")
    return lines


def _step_name(file: File, step: Step) -> str:
    what = _name(file, step.option or step.way)
    if step.option is None:
        # A WAY can be taken both ways: the line says which.
        places = _names(file.places)
        what += f", from {places[step.origin]} to {places[step.destination]}"
    return what


def _early_arrival(file: File, step: Step) -> int | None:
    if step.option is None or not step.persons:
        return None
    cutoff = file.cutoff(step.option)
    return step.start - cutoff.margin if cutoff and cutoff.margin else None


def _different_times(
    one: int | None,
    two: int | None,
    first: str,
    second: str,
    absent: str = "unknown",
    prefix: str = "",
) -> str:
    """Show both dates when they differ. Keep the offset for a repeated hour."""

    def shown(
        moment: int | None, zone: str, same_day: date | None = None
    ) -> tuple[str, date | None]:
        if moment is None:
            return absent, None
        clock = Clock(zone, False, True)
        try:
            day = clock.day(moment)
        except Unwritable:
            # An early arrival can precede the first year even when both starts fit.
            return "(outside the range of dates)", None
        if same_day == day:
            return Clock(zone, False, clock.gives_offset(moment)).time(moment), day
        return clock.moment(moment), day

    left, day = shown(one, first)
    right, _ = shown(two, second, day if first == second else None)
    if one is None:
        return f"{left.capitalize()} → {prefix}{right}"
    return f"{prefix}{left} → {right}"


def different_recipients_in_words(after: File, old: Report, new: Report, scope: str) -> list[str]:
    """Compare the recipient at the same handover. The proposal only appends records."""
    later = {
        (step.option, thing): person
        for step in new.itinerary
        if step.option is not None
        for thing, person in step.handed
    }
    if not later:
        return []
    people = _names(after.persons, "and")
    objects = _names(after.objects)
    lines: list[str] = []
    for step in old.itinerary:
        if step.option is None:
            continue
        for thing, person in step.handed:
            other = later.get((step.option, thing))
            if other is not None and other != person:
                lines.append(
                    f"  {scope} — {_name(after, step.option)} — {objects[thing]} — "
                    f"{people[person]} → {people[other]}"
                )
    return lines


def different_steps_in_words(
    before: File, old: Report, after: File, new: Report, scope: str
) -> tuple[list[str], list[str]]:
    """Changed times, then changes of party alone. An OPTION happens at most once."""
    if not old.itinerary or not new.itinerary:
        return [], []
    # A new traveler may have the same name as someone in the earlier plan.
    people = {p.id: p for p in (*before.persons, *after.persons)}
    names = _names(list(people.values()), "and")

    def party(persons: tuple[str, ...]) -> str:
        return _listed([names[p] for p in people if p in persons]) or "nobody of the TRIP"

    later = {
        step.option: (step, zones)
        for step, zones in zoned(after, new.itinerary)
        if step.option is not None
    }
    times: list[str] = []
    parties: list[str] = []
    for step, (start, end) in zoned(before, old.itinerary):
        if step.option is None or step.option not in later:
            continue
        other, (starts, ends) = later[step.option]
        changes: list[str] = []
        earlier, now = _early_arrival(before, step), _early_arrival(after, other)
        if earlier != now:
            place = _starts_at(after, step.option)
            changes.append(
                _different_times(
                    earlier, now, start, starts, "no early arrival shown", f"At {place} by "
                )
            )
        instant = step.start == step.end and other.start == other.end
        if step.start != other.start:
            label = "Time" if instant else "Start"
            changes.append(f"{label} — " + _different_times(step.start, other.start, start, starts))
        if step.end != other.end and not instant:
            changes.append("End — " + _different_times(step.end, other.end, end, ends))
        changed_party = set(step.persons) != set(other.persons)
        if not changes and not changed_party:
            continue
        who = party(step.persons)
        if changed_party:
            who += " → " + party(other.persons)
        heading = f"  {scope} — {_name(after, step.option)} ({step.option}) — {who}"
        if changes:
            times.append(heading)
            times.extend(f"    {line}" for line in changes)
        else:
            parties.append(heading)
    return times, parties


def first_timing_risk(file: File, report: Report, which: str = "") -> list[str]:
    """Risks to the total time and the first marked step. Rights are a separate concern."""
    if not report.at_worst:
        return []
    lines = _lines(report.itinerary)
    timing = _timing_marks(file, report, lines)
    marks = timing.steps
    label = f" ({which})" if which else ""
    result = [f"  Time at risk{label} — {warning}" for warning in timing.total]
    if not marks:
        return result
    number = min(marks)
    step, positions = lines[number]
    zone, _ = step_zones(file, report.itinerary)[positions[0]]
    clock = replace(clock_for(file, report).on(zone), labels=True)
    when = clock.moment(step.start)
    context = f"{which}, " if which else ""
    risk = "duration range" if number in timing.early else "longest durations"
    lead = f"  First step at risk ({context}{risk})"
    result.append(f"{lead} — {_step_name(file, step)} at {when}")
    if step.option is not None and any(
        found.constraint is Constraint.ARRIVAL and found.option == step.option
        for found in report.at_worst
    ):
        cutoff = file.cutoff(step.option)
        if cutoff and cutoff.margin:
            by = clock.moment(step.start - cutoff.margin)
            result.append(f"    Arrive at {_starts_at(file, step.option)} by {by}.")
    result.extend(f"    {mark}" for mark in marks[number])
    if more := len(marks) - 1:
        steps = "step" if more == 1 else "steps"
        result.append(f"    See the report for {more} more {steps} at risk.")
    return result


@dataclass(frozen=True)
class _Warnings:
    """Total time, marks by line of the plan and which lines have an earliest end at risk."""

    total: list[str]
    steps: dict[int, list[str]]
    early: set[int]


def _moving_sale(clock: Clock, offer: Offer, starts: Mapping[str, int]) -> str:
    """Only an OPTION actually present in this plan can give a moving sale time."""
    parts: list[str] = []
    for verb, moves in (("start", offer.opens_moves), ("end", offer.expires_moves)):
        if moves is not None and moves[0] in starts:
            try:
                when = clock.moment(starts[moves[0]] + moves[1])
            except Unwritable:
                # The duration can reach beyond the years the clock can print.
                continue
            parts.append(f"{verb} at {when}")
    return ". For this plan sales " + " and ".join(parts) if parts else ""


def _purchase_marks(file: File, clock: Clock, report: Report) -> list[tuple[str, str]]:
    """The purchase marks next to the steps, with the OPTION each belongs to."""
    result: list[tuple[str, str]] = []
    starts = {s.option: s.start for s in report.itinerary if s.option is not None}
    # One list of PERSONs and OBJECTs: no two of them show the same name.
    shown = _names([*file.persons, *file.objects], "and")
    expiries = {each.id: each.expires for each in file.dated_offers()}
    offers = {fact.id: fact for fact in file.facts if isinstance(fact, Offer)}
    # An OFFER that goes on sale after the time now, or where nobody knows the time now.
    later = {each.offer: each.at for each in openings(file) if each.at is not None}
    for (option, offer, budget, shared, only_if_needed), covers in _to_buy(file, report).items():
        # A place of an OFFER for several OPTIONs gives a right to each of them.
        others = [each for each in _in_file_order(file, offers[offer]) if each != option]
        # A place of an OFFER that states when it expires has to be bought before then, and
        # one of an OFFER that goes on sale later can be bought from then.
        expires, opens = expiries.get(offer or ""), later.get(offer or "")
        by_when = "" if opens is None else f", on sale from {clock.moment(opens)}"
        by_when += "" if expires is None else f", before {clock.moment(expires)}"
        sale = _moving_sale(clock, offers[offer], starts)
        buyers = [cover.person for cover in covers if cover.person is not None]
        covered = [cover.object for cover in covers if cover.object is not None]
        one = len(covers) == 1
        price = covers[0].price
        shares = (
            _shares(report.rights, covers)
            if any(cover.place is not None for cover in covers)
            else []
        )
        each = " a place" if shares else "" if one else " each"
        if price is not None and budget is not None:
            offer = f"{offer}, for {price}{each} from {_names(file.budgets)[budget]}"
        elif price is not None and shared:
            parts = _shares_in_words(shared, _names(file.budgets))
            offer = f"{offer}, for {price}{each}, of which {parts}"
        elif price is not None:
            offer = f"{offer}, at no cost"
        if covered:
            # A place that covers an OBJECT: nobody takes it, so the mark names the OBJECT.
            # A name can be of one thing or of several, so no verb follows it.
            named = [shown[thing.id] for thing in file.objects if thing.id in covered]
            things = named[0] if one else f"each of {_listed(named)}"
            # Where nobody knows whether the right is needed, it might have to be bought:
            # the OPTION might need none, or the OBJECT might not be in it.
            might = "might still have" if only_if_needed else "still has"
            mark = f"A right to this {might} to be bought for {things}"
        else:
            if_needed = " if it needs one" if only_if_needed else ""
            if others and only_if_needed:
                if_needed = " if one of them needs one"
            what = _listed(["this", *(_name(file, each, "and") for each in others)])
            who = _people(file, tuple(buyers))
            mark = f"{who} still {'has' if one else 'have'} to buy a right to {what}{if_needed}"
        sharing = f": {_sharing_in_words(file, shares)}" if shares else ""
        result.append((option, f"{mark}, from {offer}{by_when}{sharing}{sale}."))
    return result


def purchases_in_preview(before: File, old: Report, after: File, new: Report) -> list[str]:
    """Keep changed purchases and those in each requested alternative.

    Print identical rows once across questions. Always label the clocks here.
    A planner may read the comparison without either full report.
    """

    def purchases(file: File, found: Report) -> list[str]:
        if not any(cover.to_buy for cover in found.rights):
            return []
        trip = file.taking(dict(found.firsts))
        clock = Clock(trip.zone, offsets=False, labels=True)
        names = _names((*trip.options, *trip.ways))
        zones = step_zones(trip, found.itinerary)
        starts = {
            step.option: clock.on(zone).moment(step.start)
            for step, (zone, _) in zip(found.itinerary, zones, strict=True)
            if step.option is not None
        }
        return [
            f"{names[option]} at {starts[option]} — {line}"
            for option, line in _purchase_marks(trip, clock, found)
        ]

    def expired(file: File, plan: Report) -> list[str]:
        """An old purchase can disappear precisely because its deadline moved."""
        used = {
            cover.by: cover.option
            for cover in plan.rights
            if cover.to_buy and cover.again is None and cover.by in file.expired
        }
        if not used:
            return []
        clock = Clock(file.zone, offsets=False, labels=True)
        names = _names((*file.options, *file.ways))
        lines: list[str] = []
        for offer in file.dated_offers():
            if offer.id not in used or offer.expires is None:
                continue
            option = used[offer.id]
            visit = names[option]
            start = file.start(option)
            if start is not None and start.at is not None:
                when = clock.on(file.zones_of(option)[0]).moment(start.at)
                visit += f" at {when} (FACT {start.id})"
            lines.append(f"{visit} — {offer.id} expired at {clock.moment(offer.expires)}.")
        return lines

    rows: dict[str, list[str]] = {}
    fewer = False

    def compare(scope: str, left: File, a: Report, right: File, b: Report) -> None:
        nonlocal fewer
        was, now = purchases(left, a), purchases(right, b)
        fewer |= len(now) < len(was)
        previous, current = set(was), set(now)
        for line in was:
            if line not in current:
                rows.setdefault(f"Before — {line}", []).append(scope)
        for line in expired(right, a):
            rows.setdefault(f"After — {line}", []).append(scope)
        for line in now:
            if line not in previous:
                rows.setdefault(f"After — {line}", []).append(scope)
            elif scope != "TRIP":
                rows.setdefault(f"Before and after — {line}", []).append(scope)

    compare("TRIP", before, old, after, new)
    for v, a, b in zip(before.variants, old.variants, new.variants, strict=True):
        compare(f"VARIANT {v.id}", before.supposing(v), a.report, after.supposing(v), b.report)
    grouped: dict[tuple[str, ...], list[str]] = {}
    for line, labels in rows.items():
        grouped.setdefault(tuple(labels), []).append(f"  {line}")
    if not grouped and not any(cover.to_buy for cover in old.rights):
        return []

    def reading(file: File) -> str:
        now = file.now()
        if now is None:
            return "unknown"
        when = Clock(file.zone, offsets=False, labels=True).moment(now.at)
        evidence = next((f.evidence for f in file.found if f.fact == now.id), None)
        source = f"{now.id}, {evidence}" if evidence else now.id
        return f"{when} (FACT {source})"

    left, right = reading(before), reading(after)
    if left == right:
        out = [f"Time used for sales on both sides — {left}"]
    else:
        out = [f"Time used for sales before — {left}", f"Time used for sales after — {right}"]
    for questions, lines in grouped.items():
        out += [f"Purchases in the plans shown for {_listed(questions)}", *lines]
    if fewer:
        out.append("A missing line alone gives no evidence of a payment or refund.")
    return out


def _marks(file: File, clock: Clock, report: Report) -> _Warnings:
    """Plan warnings, then marks at each step with rights before timing."""
    lines = _lines(report.itinerary)
    timing = _timing_marks(file, report, lines)
    if not report.rights:
        return timing
    line_of_option: dict[str | None, int] = {
        step.option: number for number, (step, _) in enumerate(lines) if step.option is not None
    }
    marks: dict[int, list[str]] = {}
    for option, mark in _purchase_marks(file, clock, report):
        marks.setdefault(line_of_option[option], []).append(mark)
    # At a later step, PERSONs have the places of an OFFER for several OPTIONs already.
    held: dict[tuple[str, str, str], list[Cover]] = {}
    for cover in report.rights:
        if cover.again is not None and cover.person is not None:
            held.setdefault((cover.option, cover.by, cover.again), []).append(cover)
    for (option, offer, bought), covers in held.items():
        persons = tuple(cover.person for cover in covers if cover.person is not None)
        has = f"{_people(file, persons)} {'has' if len(persons) == 1 else 'have'}"
        apart = {cover.person if cover.place is None else cover.place for cover in covers}
        places = "the place" if len(apart) == 1 else "the places"
        # Where they take several places that each hold several PERSONs, it says who shares.
        sharing = ""
        numbers = sorted({cover.place for cover in covers if cover.place is not None})
        if len(numbers) > 1:
            here = [tuple(c.person or "" for c in covers if c.place == n) for n in numbers]
            sharing = f": {_sharing_in_words(file, here)}"
        marks.setdefault(line_of_option[option], []).append(
            f"{has} a right to this with {places} from {offer} bought for "
            f"{_name(file, bought)}{sharing}."
        )
    for number, warnings in timing.steps.items():
        marks.setdefault(number, []).extend(warnings)
    return replace(timing, steps=marks)


def _timing_marks(file: File, report: Report, lines: list[tuple[Step, list[int]]]) -> _Warnings:
    """Warnings for the whole plan and warnings at each step.

    A line is known by its number, counting from zero. PERSONs who share a line and are in the
    same trouble are named together. A minimum time across OPTIONs has no single step.
    An OBJECT that would not be at hand has one mark at its step, whatever needs
    it there: the OPTION requires it, or it is handed over or carried there. The mark says
    how long after the start of the step the OBJECT would arrive, where a finding knows.
    It says "might" where the OBJECT might also be at hand: nobody knows whether an OPTION
    took it along. Where the OBJECT might be in one of several OPTIONs, it says between
    which two times the OBJECT would arrive, or up to which time it might.
    """
    if not report.at_worst:
        return _Warnings([], {}, set())
    total: list[str] = []
    early: set[int] = set()
    wants = {want.id: want for want in file.wants}
    line_of = {
        position: number for number, (_, positions) in enumerate(lines) for position in positions
    }
    line_of_option: dict[str | None, int] = {
        step.option: number for number, (step, _) in enumerate(lines) if step.option is not None
    }
    together: dict[tuple[int, Constraint, int | None, str | None], list[str]] = {}
    # At each line, each OBJECT that would not be at hand: the finding says how late it
    # would arrive, and whether it might be at hand after all.
    not_at_hand: dict[int, dict[str, Broken]] = {}
    for found in report.at_worst:
        if found.step is None and found.option is None:
            assert found.constraint is Constraint.MUST and found.want is not None
            minimum = wants[found.want].at_least
            assert minimum is not None and minimum.seconds is not None
            need = f"at least {_span(minimum.seconds)}"
            if minimum.stretch is not None:
                need += f" on each day of the TRIP{_days_of_a_limit(minimum.stretch)}"
            total.append(
                f"At the shortest durations, {_people(file, found.persons)} would fall short"
                f" of the minimum for {_want(file, minimum.of)}"
                f" ({_want(file, found.want)} requires {need})."
            )
            continue
        number = line_of[found.step] if found.step is not None else line_of_option[found.option]
        if found.constraint is Constraint.AT_HAND and found.object is not None:
            # Each finding about this OBJECT at this step has the same delay.
            not_at_hand.setdefault(number, {})[found.object] = found
            continue
        key = (number, found.constraint, found.late, found.want)
        together.setdefault(key, []).extend(found.persons)
    marks: dict[int, list[str]] = {}
    for (number, constraint, late, want), persons in together.items():
        who = _people(file, tuple(persons))
        if constraint is Constraint.ARRIVAL and late is not None:
            mark = f"{who} would be {_span(late)} too late for this."
        elif constraint is Constraint.PLACE and late is not None:
            mark = f"{who} would still be busy for {_span(late)} when this starts."
        elif constraint is Constraint.PLACE:
            mark = f"{who} would not be free when this starts."
        elif constraint is Constraint.WITHIN and late is not None:
            mark = f"This would end {_span(late)} after the trip ends."
        elif constraint is Constraint.START and late is not None:
            # The step would run past each window that lets it start at its time. Where
            # that is one window, the mark names it. Where several do, it says so: the
            # time is counted from the last of their latest ends.
            step = lines[number][0]
            stated = file.start(step.option or "")
            holding = () if stated is None else stated.windows
            several = sum(starts_inside(window, step.start) for window in holding) > 1
            which = "every window that lets it start then" if several else "its window"
            mark = f"This would end {_span(late)} after the latest end of {which}."
        elif want is not None and (ends := wants[want].time_of_day) is not None:
            since, by = _end_times(ends)
            if since:
                early.add(number)
            outside = " or ".join(
                bound for bound in (since and f"before {since}", by and f"after {by}") if bound
            )
            mark = f'Ending {outside} ({ends.zone}) would break "{_want(file, want)}" for {who}.'
        elif want is not None:
            mark = f'This would break the rule "{constraint.value}" for {who}: {_want(file, want)}.'
        else:
            mark = f'This would break the rule "{constraint.value}" for {who}.'
        marks.setdefault(number, []).append(mark)
    things = _names(file.objects)
    for number, missing in not_at_hand.items():
        for thing in file.objects:
            if thing.id not in missing:
                continue
            late, sooner = missing[thing.id].late, missing[thing.id].sooner
            would = "might" if missing[thing.id].might else "would"
            if late is None:
                mark = f"{things[thing.id]} {would} not be at hand when this starts."
            elif sooner is None:
                mark = f"{things[thing.id]} {would} arrive {_span(late)} after this starts."
            elif missing[thing.id].might:
                mark = f"{things[thing.id]} might arrive up to {_span(late)} after this starts."
            else:
                between = f"between {_span(sooner)} and {_span(late)}"
                mark = f"{things[thing.id]} would arrive {between} after this starts."
            marks.setdefault(number, []).append(mark)
    return _Warnings(total, marks, early)


class _OwnWords(str):
    """Words that begin with a word of the report's own, and not with a name from the FILE.

    Only such a word can take a capital letter at the start of a sentence. A name stays as
    the FILE writes it: "jo" and "Jo" can be two PERSONs.
    """

    __slots__ = ()


def _with_a_capital(words: str) -> str:
    """The words as the start of a sentence. A name at the start is left as it is."""
    return f"{words[0].upper()}{words[1:]}" if isinstance(words, _OwnWords) else words


@dataclass(frozen=True)
class _Before:
    """The last condition of a case in a FILE that states no time now: a time has not come."""

    until: int


def _things(enough: Sequence[Missing], until: int | None) -> list[Missing | _Before]:
    """What a case needs: its unknown FACTs, and last the time it holds until, if any."""
    return [*enough, *([] if until is None else [_Before(until)])]


@dataclass(frozen=True)
class _Then:
    """The plan that a report gives for a case, in words and as it is. None: it gives none."""

    words: tuple[str, ...]
    plan: Plan | None


@dataclass(frozen=True)
class _Listed:
    """The cases of an UNDETERMINED report as all of some things plus one entry of each list.

    ``all_of`` holds each thing that every case holds, in words, with the lines of its BETs.
    ``entries`` holds, for each list, each entry in words, with the lines of its BETs.
    """

    lists: Lists[Missing | _Before, _Then]
    all_of: tuple[_Said, ...]
    entries: tuple[tuple[_Said, ...], ...]


type _Said = tuple[str, tuple[str, ...]]
"""A part of a case in words, with the lines of its BETs."""


def _in_lists(file: File, clock: Clock, report: Report) -> _Listed | None:
    """The cases of a report as all of some things plus one entry of each of some lists.

    None where that would say less, or no less, than the cases as they are: where ``in_lists``
    finds no such lists, and where the words of a part would not be the same in each case that
    holds it. A plan goes with a case, so it is under the entries that decide it, or once.
    """
    if len(report.missing) < 2 or (report.plans and len(report.plans) != len(report.missing)):
        return None
    untils = report.before or [None] * len(report.missing)
    timed = not report.before
    seen = {until: file if timed else as_seen(file, until) for until in set(untils)}
    cases: list[tuple[list[Missing | _Before], _Then]] = []
    for number, (enough, until) in enumerate(zip(report.missing, untils, strict=True)):
        plan = report.plans[number] if report.plans else None
        settled = not any(needed.unknown.what == "another transfer" for needed in enough)
        said = () if plan is None else tuple(_plan_in_words(seen[until], plan, settled))
        cases.append((_things(enough, until), _Then(said, plan)))
    found = in_lists(cases)
    if found is None:
        return None

    def in_words(things: Sequence[Missing | _Before], at: File, alone: bool) -> _Said:
        """A part of a case in words, with the lines of its BETs."""
        enough = [each for each in things if isinstance(each, Missing)]
        until = next((each.until for each in things if isinstance(each, _Before)), None)
        case = _case(at, enough, timed, alone) if enough else ""
        bets = [
            line
            for needed in enough
            for bet in needed.bets
            for line in _bet(at, clock, needed.unknown, bet)
        ]
        return _timed(clock, case, until), tuple(bets)

    # Each part is said once: each thing that every case holds on a line of its own, and each
    # entry of a list on its line. So its words have to be the same in each case that holds
    # it: in the stretch of time of the case, and whether its FACT is the only one of the case.
    parts = [
        *((thing,) for thing in found.common),
        *(entry.things for entries in found.lists for entry in entries),
    ]
    words: dict[tuple[Missing | _Before, ...], _Said] = {}
    known: dict[tuple[tuple[Missing | _Before, ...], int | None, bool], _Said] = {}
    for enough, until in zip(report.missing, untils, strict=True):
        held = set(_things(enough, until))
        for part in parts:
            if set(part) <= held:
                key = (part, until, len(enough) == 1)
                if key not in known:
                    known[key] = in_words(part, seen[until], len(enough) == 1)
                if words.setdefault(part, known[key]) != known[key]:
                    return None
    return _Listed(
        found,
        tuple(words[(thing,)] for thing in found.common),
        tuple(tuple(words[entry.things] for entry in entries) for entries in found.lists),
    )


def _before_words(clock: Clock, until: int) -> str:
    """The condition that a time has not come yet."""
    # The case is said again where no other line names the clocks, so it names them itself.
    zone = "" if clock.labels else f" ({clock.zone})"
    return _OwnWords(f"it is before {clock.moment(until)}{zone}")


def _timed(clock: Clock, case: str, until: int | None) -> str:
    """A case with the time that it holds until: the last condition of the case.

    A case with no unknown FACT holds before that time and asks nothing else.
    """
    if until is None:
        return case
    cutoff = _before_words(clock, until)
    if not case:
        return _OwnWords(cutoff)
    return (
        _OwnWords(f"{case}, and {cutoff}")
        if isinstance(case, _OwnWords)
        else f"{case}, and {cutoff}"
    )


def _case(
    file: File, enough: Sequence[Missing], timed: bool = True, alone: bool | None = None
) -> str:
    """One set of unknown FACTs that would be enough, in words.

    PERSONs who need another OPTION for the same WANT are named together, as "each of". The
    condition is one for each PERSON: whether one OPTION or several meet it is left open. The
    OPTIONs that have to need no right are named together where they follow one another in the
    set. So are the PERSONs who need a right to one OPTION. The OPTIONs that need a right for
    one OBJECT, or have to need none for it, are named together wherever they come in the
    set, at the place of the first. Nothing else changes the order.

    ``timed`` is False for a FILE that states no time now. Then nobody knows how many places
    are on OFFER for an OPTION with an OFFER that states when it expires, so the words give
    no number of them. Nor do they where an OFFER for it expires at a time that counts from a
    moment that the FILE does not fix.

    ``alone`` says whether the FACTs are the whole of their set, where they are only a part
    of it, written on a line of their own. A FACT that is the only one of its set says less:
    "the FILE says how long the cab takes".
    """
    if alone is None:
        alone = len(enough) == 1
    parts: list[str] = []
    for_whom: dict[str | None, list[str]] = {}
    transfers: list[str] = []  # they come last, as in the fixed order
    for _, run in groupby(_side_by_side(enough), key=_named_with):
        group = list(run)
        unknown = group[0].unknown
        if unknown.what == "another option":
            for_whom.setdefault(unknown.want, []).append(unknown.person or "")
        elif unknown.what == "needs no right":
            names = [_name(file, needed.unknown.option, "or") for needed in group]
            parts.append(_OwnWords(f"nobody needs a right to take part in {_listed(names, 'or')}"))
        elif unknown.what == "another transfer":
            transfers.append(_another_transfer(file, group[0]))
        elif unknown.what == "another right":
            # A right that is found is one more than the places on OFFER, and the words say so.
            places = sum(offer.places for offer in file.offers(unknown.option or ""))
            more = "" if not places else f", in addition to the {_places(places)} on OFFER"
            stated = file.offers_stated(unknown.option or "")
            if any(_open_for_a_while(each, timed) and not each.objects for each in stated):
                # The number of places on OFFER changes with the time or with the plan, and
                # nobody knows it.
                more = ", in addition to the places on OFFER"
            more += ", at a cost that fits the caps" if file.caps else ""
            each = "each of " if len(group) > 1 else ""
            who = _people(file, tuple(needed.unknown.person or "" for needed in group))
            right = f"a right to {_name(file, unknown.option)} is found for {each}{who}{more}"
            parts.append(_OwnWords(right))
        elif unknown.what in ("needs no right for", "another right for"):
            # One OBJECT in several OPTIONs: the OPTIONs are named together.
            names = [_name(file, needed.unknown.option, "and") for needed in group]
            thing = _names(file.objects)[unknown.about or ""]
            if unknown.what == "needs no right for":
                needs = "needs" if len(names) == 1 else "need"
                parts.append(f"{_listed(names)} {needs} no right for {thing}")
            else:
                each = "each of " if len(names) > 1 else ""
                found = f"a right to {each}{_listed(names)} is found that covers {thing}"
                parts.append(_OwnWords(found))
        else:
            parts.append(_wanted(file, group[0], alone))
    for want, persons in for_whom.items():
        who = _people(file, tuple(persons))
        each = "each of " if len(persons) > 1 else ""
        other = f"another OPTION that SATISFIES {_want(file, want)} is found for {each}{who}"
        parts.append(_OwnWords(other))
    parts += transfers
    whole = " and ".join(parts)
    return _OwnWords(whole) if isinstance(parts[0], _OwnWords) else whole


def _another_transfer(file: File, needed: Missing) -> str:
    """Another transfer of an OBJECT, in words.

    It names the OPTIONs for which another transfer has to put the OBJECT at hand in one
    plan, and then those for which what the FILE lists already does: another transfer has
    to leave it at hand there. Then come the OPTIONs that it has to keep the OBJECT out of,
    and those that it has to leave it out of: the ones that refuse it, and then the ones
    that need a right for it where nothing covers it. An OPTION that only might require or
    refuse the OBJECT is named so. An OPTION that a FACT says requires the OBJECT, and that
    a FACT says refuses it or needs a right for it, comes last: the OBJECT has to lie where
    it starts, and with no PERSON who takes part.
    """
    thing = _names(file.objects)[needed.unknown.about or ""]
    said = {(option, check) for option, check, stated, _ in needed.at_hand_for if stated}
    barred = {option for option, check in said if check in ("refuses", "needs a right for")}
    both = {option for option, check in said if check == "requires" and option in barred}

    def those(check: str, covered: bool, link: str) -> str:
        mine = [
            (option, stated)
            for option, kind, stated, holds in needed.at_hand_for
            if kind == check and holds is covered and option not in both
        ]
        stated = [_name(file, option, "and") for option, stated in mine if stated]
        might = [_name(file, option, "and") for option, stated in mine if not stated]
        named = [f"{link} {_listed(stated)}"] if stated else []
        if might:
            several = "need a right for" if check == "needs a right for" else check[:-1]
            they = f"it {check}" if len(might) == 1 else f"they {several}"
            named.append(f"{link} {_listed(might)} if {they} {thing}")
        return ", and ".join(named)

    def lies_there(covered: bool) -> str:
        """The OPTIONs that require and refuse the OBJECT, by whether both checks hold."""
        holds = {
            option: all(held for name, _, _, held in needed.at_hand_for if name == option)
            for option, _, _, _ in needed.at_hand_for
            if option in both
        }
        mine = [_name(file, option, "and") for option, held in holds.items() if held is covered]
        starts = "starts" if len(mine) == 1 else "start"
        return f"where {_listed(mine)} {starts}" if mine else ""

    parts = [
        (f"puts {thing} at hand", those("requires", False, "for")),
        (f"leaves {thing} at hand", those("requires", True, "for")),
        (f"keeps {thing}", those("refuses", False, "out of")),
        (f"leaves {thing}", those("refuses", True, "out of")),
        (f"keeps {thing}", those("needs a right for", False, "away from whoever is in")),
        (f"leaves {thing}", those("needs a right for", True, "away from whoever is in")),
        (f"puts {thing}", lies_there(False)),
        (f"leaves {thing}", lies_there(True)),
    ]
    does = ", and ".join(f"{verb} {named}" for verb, named in parts if named)
    return _OwnWords(f"another transfer {does}")


def _places(count: int) -> str:
    return "1 place" if count == 1 else f"{count} places"


def _side_by_side(enough: Sequence[Missing]) -> list[Missing]:
    """A set of unknown FACTs with those about a right for one OBJECT next to each other.

    The fixed order puts the FACTs of one OPTION together. So with two OBJECTs, the OPTIONs
    that need a right for the first are apart. Each such FACT moves up to the others of its
    kind about its OBJECT, and nothing else moves.
    """
    placed: list[Missing] = []
    for needed in enough:
        at = len(placed)
        if needed.unknown.what in ("needs no right for", "another right for"):
            key = _named_with(needed)
            alike = [n for n, other in enumerate(placed) if _named_with(other) == key]
            at = alike[-1] + 1 if alike else at
        placed.insert(at, needed)
    return placed


def _named_with(needed: Missing) -> object:
    """What an unknown FACT shares with those a report names it with. Otherwise it stands alone."""
    unknown = needed.unknown
    if unknown.what == "needs no right":
        return unknown.what
    if unknown.what == "another right":
        return (unknown.what, unknown.option)
    if unknown.what in ("needs no right for", "another right for"):
        return (unknown.what, unknown.about)
    return needed


def _wanted(file: File, needed: Missing, alone: bool) -> str:
    """What one unknown FACT would have to be, in words. ``alone`` means nothing else is needed.

    Words that begin with a word of the report's own are ``_OwnWords``. The others begin with
    a name from the FILE.
    """
    unknown, limit = needed.unknown, needed.at_most
    if unknown.what in ("trip start", "trip end"):
        starts = unknown.what == "trip start"
        said = file.trip_start() if starts else file.trip_end()
        if said is not None and said.moves is not None:
            # Nobody knows a time of the TRIP that counts from an OPTION that does not happen.
            side = "start" if starts else "end"
            return _OwnWords(
                f"the {side} of the TRIP, which counts from an OPTION outside the plan, sets no"
                " limit"
            )
        return _OwnWords("the TRIP starts early enough" if starts else "the TRIP ends late enough")
    if unknown.what == "start":
        stated = file.start_given(unknown.option or "")
        if stated is not None and stated.moving():
            # Nobody knows a time of a window that counts from an OPTION that does not happen.
            name = _name(file, unknown.option)
            return _OwnWords(
                f"the times of the windows of {name} that count from an OPTION outside the plan"
                " set no limit"
            )
        return f"{_name(file, unknown.option)} can start at any time"
    if unknown.what == "satisfies":
        return f"{_name(file, unknown.option)} SATISFIES {_want(file, unknown.want)}"
    if unknown.what == "does not satisfy":
        return f"{_name(file, unknown.option)} does not SATISFY {_want(file, unknown.want)}"
    if unknown.what == "requirement":
        name, what = _name(file, unknown.option), _names(file.capabilities)[unknown.about or ""]
        if needed.of == "one":
            return f"{name} requires {what} of one PERSON who takes part, or does not require it"
        return f"{name} does not require {what}"
    if unknown.what == "has":
        what = _names(file.capabilities)[unknown.about or ""]
        return f"{_people(file, (unknown.person or '',))} has the CAPABILITY {what}"
    if unknown.what in _ABOUT_AN_OBJECT:
        thing = _names(file.objects)[unknown.about or ""]
        if unknown.what == "starts with":
            return f"{_people(file, (unknown.person or '',))} has {thing} when the TRIP starts"
        if unknown.what == "starts at":
            place = _names(file.places)[unknown.place or ""]
            return _OwnWords(f"the TRIP starts with {thing} at {place}")
        name = _name(file, unknown.option)
        return {
            "does not require": f"{name} does not require {thing}",
            "does not refuse": f"{name} does not refuse {thing}",
            "keeps": f"{name} keeps {thing}",
            "does not keep": f"{name} does not keep {thing}",
            "does not carry": f"{name} does not carry {thing}",
            "does not keep or carry": f"{name} neither keeps nor carries {thing}",
            "hands over": f"{thing} can be handed over in {name}",
            "carries": f"{name} can carry {thing}",
            "needs no right for": f"{name} needs no right for {thing}",
            "another right for": _OwnWords(f"a right to {name} is found that covers {thing}"),
        }[unknown.what]
    if unknown.what == "open":
        return _still_open(file, unknown.about or "")
    if unknown.what == "price":
        covered = [cover.object for cover in needed.buys if cover.object is not None]
        if covered:
            # The places of an OFFER for OBJECTs: nobody takes them, so the OBJECTs are named.
            shown = _names([*file.persons, *file.objects], "and")
            things = _listed([shown[thing.id] for thing in file.objects if thing.id in covered])
            each = "each of " if len(covered) > 1 else ""
            can_be_paid = f"has a price that can be paid for {each}{things}"
            return _OwnWords(f"a place from {unknown.about} {can_be_paid}")
        buyers = tuple(cover.person for cover in needed.buys if cover.person is not None)
        each = " each" if len(buyers) > 1 else ""
        who = _people(file, buyers)
        return _OwnWords(f"a place from {unknown.about} has a price that {who} can{each} pay")
    if unknown.what == "charged":
        booking = next(
            fact for fact in file.facts if isinstance(fact, Booking) and fact.id == unknown.about
        )
        if booking.paid is None:
            return _OwnWords(f"the FILE states what {booking.id} paid and from which BUDGET")
        # The payments that name no BUDGET, in a currency that a cap is in.
        capped = {currency for _, currency in (*file.caps, *file.person_caps)}
        unnamed = [
            f"the {part.money}"
            for part in booking.paid
            if part.unknown_source
            and part.money is not None
            and part.money.amount
            and part.money.currency in capped
        ]
        which = "which BUDGET" if len(unnamed) == 1 else "which BUDGETs"
        return _OwnWords(f"the FILE states {which} {_listed(unnamed)} of {booking.id} came from")
    if unknown.what == "split":
        return _OwnWords(f"a DECISION says how the price of {unknown.about} is shared")
    if unknown.what == "funding":
        places = [
            f"one from {cover.by} at a price that the FILE has yet to state"
            if cover.price is None
            else f"one from {cover.by} for {cover.price}"
            for cover in needed.buys
        ]
        within = ", within its caps" if file.caps else ""
        if unknown.person is None:
            # A BUDGET that can pay for an OBJECT: the places are those that cover it.
            what = _names([*file.persons, *file.objects], "and")[unknown.about or ""]
            can_be_paid = f"can be paid from a BUDGET that lists {what}{within}"
            return _OwnWords(f"each place that covers {what} {can_be_paid} ({', '.join(places)})")
        who = _people(file, (unknown.person,))
        can_be_paid = f"can be paid from a BUDGET that lists {who}{within}"
        return _OwnWords(f"each place that {who} has to buy {can_be_paid} ({', '.join(places)})")
    if unknown.what == "other ways":
        places = _names(file.places)
        there = f"there are other WAYs from {places[unknown.origin or '']} to "
        there += places[unknown.destination or ""]
        if limit is not None:
            return _OwnWords(f"{there} that take {_at_most(limit)}")
        return _OwnWords(there if alone else f"{there} that are quick enough")
    name = _name(file, unknown.option or unknown.way)
    if unknown.what == "duration":
        if limit is not None:
            return f"{name} takes {_at_most(limit)}"
        if unknown.option is not None and asks_long_enough(file, unknown.option):
            # A longer length can work where a shorter one does not, so no most is said.
            if alone:
                return _OwnWords(f"the FILE says how long {name} takes, and the plan works with it")
            return f"{name} takes a length the plan works with"
        if alone:
            return _OwnWords(f"the FILE says how long {name} takes")
        return f"{name} is quick enough"
    place = _starts_at(file, unknown.option)
    if limit == 0:
        return _OwnWords(f"nobody has to be at {place} before {name} starts")
    if limit is not None:
        return _OwnWords(f"people must be at {place} {_span(limit)} or less before {name} starts")
    if alone:
        return _OwnWords(f"the FILE says how long before {name} starts people must be at {place}")
    return _OwnWords(f"people need not be at {place} long before {name} starts")


def _open_for_a_while(offer: Offer, timed: bool) -> bool:
    """Whether the places of an OFFER might be on offer in one plan and not in another: it
    states when it expires and the FILE states no time now, or its expiry counts from a
    moment that the FILE does not fix."""
    if offer.expires is not None:
        return not timed
    return offer.expires_counted is not None


def _still_open(file: File, offer: str) -> str:
    """That an OFFER has not expired, in words, with why the FILE cannot tell."""
    found = next(fact for fact in file.facts if isinstance(fact, Offer) and fact.id == offer)
    counted = found.expires_counted
    if counted is None:
        raise AssertionError("the FILE can tell whether an OFFER that it dates has expired")
    said, why = counted_in_words(file, counted, offer)
    match _why_open(file, found):
        case "not known yet":
            return f"{offer} has not expired (it expires {said}, not known yet, since {why})"
        case "no time now":
            return f"{offer} has not expired (it expires {said}, and the FILE states no time now)"
        case _:
            return f"{offer}, whose expiry counts from an OPTION outside the plan, has not expired"


def _why_open(file: File, offer: Offer) -> str:
    """Why the FILE cannot tell whether an OFFER has expired: nobody knows yet when it
    expires, or its expiry moves with the plan and the FILE states no time now, or it does
    and the plan does not have the OPTION that the expiry counts from."""
    if offer.expires_moves is None:
        return "not known yet"
    return "no time now" if file.stated_now() is None else "outside the plan"


def _record(file: File, clock: Clock, record: str) -> str:
    """One FACT, WANT or DECISION in words. A FACT that another outranks and a DECISION that is
    undone have their words too."""
    records = (
        *file.facts,
        *(each.fact for each in file.outranked),
        *(each.fact for each in file.untimed),
        *(each.fact for each in file.tied),
        *file.wants,
        *file.decisions,
        *(each.decision for each in file.undone),
    )
    for undone in file.undone:
        if undone.by.id == record and not undone.by.replaces:
            why = f" because {undone.by.why}" if undone.by.why else ""
            return f"undoes {undone.decision.id}{why}"
    found = next(each for each in records if each.id == record)
    clock = clock.of(record)
    if isinstance(found, Want):
        kinds = (("must", found.musts), ("must-not", found.must_nots))
        preferred = not found.musts and not found.must_nots
        if preferred:
            # A WANT that asks nothing of the COMPILER is named where the plan of the
            # OPTIMIZER keeps a like or a dislike of it: then what it asks is that.
            kinds = (("like", found.likes), ("dislike", found.dislikes))
        said = [f"a {kind} for {_people(file, persons)}" for kind, persons in kinds if persons]
        asked = f"{_want(file, found.id)} is {' and '.join(said)}"
        if found.at_most is not None:
            each = "each " if len(kinds[0][1]) > 1 else ""
            asked = f"{asked}: {each}to take part in {_limit(file, found.at_most)}"
        elif found.at_least is not None:
            each = "each " if len(kinds[0][1]) > 1 else ""
            asked = f"{asked}: {each}to take part in {_at_least(file, found.at_least)}"
        elif found.time_of_day is not None:
            each = "each " if len(kinds[0][1]) > 1 else ""
            asked = f"{asked}: {each}to take part in {_times_of_day(file, found.time_of_day)}"
        elif found.counts is not None:
            each = "each " if len(kinds[0][1]) > 1 else ""
            verb = "spend" if found.counts.time else "take part in"
            asked = f"{asked}: {each}to {verb} {_counting(file, found.counts)}"
        elif found.starts_preferred is not None:
            each = "each " if len(kinds[0][1]) > 1 else ""
            asked = f"{asked}: {each}to take part in {_starting(file, found.starts_preferred)}"
        elif found.ends_at is not None:
            asked = f"{asked}: to end the TRIP at {_names(file.places)[found.ends_at]}"
        elif found.shares_with:
            asked = f"{asked}: to share a place with {_sharing_with(file, found)}"
        elif found.together is not None:
            asked = f"{asked}: {_together_asked(file, found, kinds)}"
        elif found.words is not None:
            asked = f"{asked}, in words only: {json.dumps(found.words, ensure_ascii=False)}"
        for persons, verb in ((found.likes, "like"), (found.dislikes, "dislike")):
            # A like and a dislike ask nothing of the COMPILER: they come after what it asks.
            if persons and not preferred:
                asked += f"; {_people(file, persons)} {verb if len(persons) > 1 else f'{verb}s'} it"
        if found.indifferent:
            # The holders at 0. A report names a WANT that somebody must have or must not
            # have, so these come last, after what the WANT asks of those.
            do = "does" if len(found.indifferent) == 1 else "do"
            asked += f"; {_people(file, found.indifferent)} {do} not mind"
        return asked
    if isinstance(found, Complete):
        places = _names(file.places)
        if (fixed := found.fixed()) is not None and found.counted == (None, None):
            first = clock.day(fixed[0])
            span = f"{clock.moment(fixed[0])} and {clock.time(fixed[1], first)}"
        else:
            ends = zip((found.earliest, found.latest), found.counted, strict=True)
            span = " and ".join(as_stated(file, clock, at, counts, found) for at, counts in ends)
        if found.origin is None and found.destination is None:
            ways = "every way from one PLACE straight to another"
        elif found.origin is None:
            ways = f"every way straight to {places[found.destination or '']}"
        elif found.destination is None:
            ways = f"every way straight from {places[found.origin]}"
        else:
            ways = f"every way straight from {places[found.origin]} to {places[found.destination]}"
        return f"{ways} that leaves between {span} is listed"
    if isinstance(found, Cap):
        return f"the TRIP spends at most {found.limit} from {_names(file.budgets)[found.budget]}"
    if isinstance(found, PersonCap):
        whose = _people(file, (found.person,))
        return f"at most {found.limit} of what the TRIP buys is {whose}'s cost"
    if isinstance(found, Split):
        about = (
            f"the price of {found.of}"
            if found.of is not None
            else "the price of every purchase that no split of its own names"
        )
        if found.evenly:
            return f"{about} is shared evenly among the PERSONs it is for"
        if len(found.parts) == 1:
            return f"{about} is {_people(file, (found.parts[0][0],))}'s cost alone"
        shares = [
            f"{_people(file, (person,))} {parts} {'part' if parts == 1 else 'parts'}"
            for person, parts in found.parts
        ]
        return f"{about} is shared as their cost: {_listed(shares)}"
    if isinstance(found, Ranking):
        # Each place of the ranking in turn: one WANT, or several that tie there.
        places = [_listed([_want(file, want) for want in rank]) for rank in found.order]
        tied = [len(rank) > 1 for rank in found.order]
        first = f"{places[0]} tied for first" if tied[0] else f"{places[0]} first"
        later = "".join(
            f", then {place} tied" if tie else f", then {place}"
            for place, tie in zip(places[1:], tied[1:], strict=True)
        )
        return f"{_people(file, (found.person,))} ranks {first}{later}"
    if isinstance(found, Choice):
        # Each plan as the PERSON saw it: its OPTIONs, and what it delivered of each WANT.
        seen: list[str] = []
        for plan in (found.chose, found.over):
            where = _listed([_name(file, option, "and") for option in plan.options]) or "no OPTION"
            gives = _listed([f"{_want(file, want)} at {degree}" for want, degree in plan.delivers])
            seen.append(f"{where}, with {gives}" if gives else where)
        return f"{_people(file, (found.person,))} chose {seen[0]}, over {seen[1]}"
    if isinstance(found, GoingAhead):
        # Whose input the TRIP was to go ahead without, and what of it.
        who = _people(file, (found.person,))
        about = (
            f"{who}'s ranking of {_listed([_want(file, want) for want in found.unranked])}"
            if found.unranked
            else f"{who}'s saying what they want"
        )
        by = _people(file, (found.by,))
        return f"{by} decides at {clock.moment(found.at)} to go ahead without {about}"
    if isinstance(found, TripStart | TripEnd):
        does = "starts" if isinstance(found, TripStart) else "ends"
        return f"the TRIP {does} {_at_stated(file, clock, found.at, found.counted, found)}"
    if isinstance(found, CompleteFor):
        which = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, Satisfies) and fact.want == found.want and fact.degree > 0
        ]
        said = _listed(which) if which else "there is none"
        return f"the FILE states every OPTION that SATISFIES {_want(file, found.want)}: {said}"
    if isinstance(found, StartsFrom):
        place = _names(file.places)[found.place]
        return f"{_people(file, (found.person,))} starts from {place}"
    if isinstance(found, Has):
        what = _names(file.capabilities)[found.capability]
        has = "has" if found.has else "does not have"
        return f"{_people(file, (found.person,))} {has} the CAPABILITY {what}"
    if isinstance(found, CompleteRequires):
        which = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, Requires) and fact.capability == found.capability
            if fact.of != "none"
        ]
        what = _names(file.capabilities)[found.capability]
        if not which:
            return f"no OPTION in this FILE requires {what}"
        verb = "requires" if len(which) == 1 else "require"
        return f"of the OPTIONs in this FILE, only {_listed(which)} {verb} {what}"
    if isinstance(found, Requires):
        what = _names(file.capabilities)[found.capability]
        if found.of == "none":
            return f"{_name(file, found.option)} does not require {what}"
        whom = "one PERSON" if found.of == "one" else "each PERSON"
        return f"{_name(file, found.option)} requires {what} of {whom} who takes part"
    if isinstance(found, ObjectStarts):
        thing = _names(file.objects)[found.object]
        if found.person is not None:
            return f"{_people(file, (found.person,))} has {thing} when the TRIP starts"
        return f"the TRIP starts with {thing} at {_names(file.places)[found.place or '']}"
    if isinstance(found, RequiresObject):
        does = "requires" if found.needed else "does not require"
        return f"{_name(file, found.option)} {does} {_names(file.objects)[found.object]}"
    if isinstance(found, RefusesObject):
        does = "refuses" if found.refused else "does not refuse"
        return f"{_name(file, found.option)} {does} {_names(file.objects)[found.object]}"
    if isinstance(found, WithObject):
        thing = _names(file.objects)[found.object]
        return {
            "hands_over": f"{thing} can be handed over in {_name(file, found.option)}",
            "keeps": f"{_name(file, found.option)} keeps {thing}",
            "carries": f"{_name(file, found.option)} can carry {thing}",
            "nothing": f"{_name(file, found.option)} leaves {thing} alone",
        }[found.does]
    if isinstance(found, CompleteRequiresObject):
        requiring = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, RequiresObject) and fact.object == found.object and fact.needed
        ]
        refusing = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, RefusesObject) and fact.object == found.object and fact.refused
        ]
        thing = _names(file.objects)[found.object]
        if not requiring and not refusing:
            return f"no OPTION in this FILE requires or refuses {thing}"

        def only(which: list[str], one: str, several: str) -> str:
            if not which:
                return f"none {one} {thing}"
            return f"only {_listed(which)} {one if len(which) == 1 else several} {thing}"

        asks = only(requiring, "requires", "require")
        return f"of the OPTIONs in this FILE, {asks}, and {only(refusing, 'refuses', 'refuse')}"
    if isinstance(found, CompleteTransfers):
        which = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, WithObject) and fact.object == found.object
            if fact.does != "nothing"
        ]
        thing = _names(file.objects)[found.object]
        said = _listed(which) if which else "there is none"
        return f"the FILE states every OPTION that hands over, keeps or carries {thing}: {said}"
    if isinstance(found, CompleteNeedsRightFor):
        which = [
            _name(file, fact.option, "and")
            for fact in file.facts
            if isinstance(fact, NeedsRightFor) and fact.object == found.object and fact.needed
        ]
        thing = _names(file.objects)[found.object]
        if not which:
            return f"no OPTION in this FILE needs a right for {thing}"
        needs = "needs" if len(which) == 1 else "need"
        return f"of the OPTIONs in this FILE, only {_listed(which)} {needs} a right for {thing}"
    if isinstance(found, Now):
        return f"the time now is {clock.moment(found.at)}"
    if isinstance(found, Rate):
        return f"one {found.currency} is worth {found.worth} {found.into}"
    if isinstance(found, KnownFrom):
        return _known_from(file, clock, found)
    if isinstance(found, Booking):
        # One list of PERSONs and OBJECTs: no two of them show the same name.
        shown = _names([*file.persons, *file.objects], "and")
        covered = [shown[person.id] for person in file.persons if person.id in found.covers]
        covered += [shown[thing.id] for thing in file.objects if thing.id in found.objects]
        covers = f"a BOOKING for {_booked(file, found)} covers {_listed(covered)}"
        if not file.caps and not file.person_caps:
            return covers
        if found.paid is None:
            return f"{covers}; it states no payment"
        people, pots = _names(file.persons, "and"), _names(file.budgets)
        payment = "its payment" if len(found.paid) == 1 else "its payments"
        return f"{covers}; {payment}: {_payments(file, clock, found, people, pots)}"
    if isinstance(found, Offer):
        each = " each" if found.places > 1 else ""
        price = "; nobody knows the price" if found.price is None else f", for {found.price}{each}"
        # An OFFER that has expired by the time now had its places until then. Where the
        # FILE states no time now, nobody knows whether one that states its expiry can
        # still be bought.
        gone = found.id in file.expired
        bought = "that can still be bought"
        ends = found.expires is not None or found.expires_counted is not None
        until = (
            f" until {as_stated(file, clock, found.expires, found.expires_counted, found)}"
            if ends
            else ""
        )
        if ends:
            can = "could be bought" if gone else "can still be bought"
            if file.now() is None and not gone:
                can = "can be bought"
            bought = f"that {can}{until}"
        # An OFFER that goes on sale after the time now, where nobody knows the time now, or
        # where nobody knows yet when it goes on sale, says from when its places can be bought.
        now = file.now()
        later = found.opens is not None and (now is None or now.at < found.opens)
        unknown = found.opens is None and found.opens_counted is not None
        if (later or unknown) and not gone:
            since = as_stated(file, clock, found.opens, found.opens_counted, found)
            bought = f"that can be bought from {since}{until}"
        if found.objects:
            # Each place covers one of the OBJECTs it names. They are named as a BOOKING
            # names them: no PERSON shows the same name.
            shown = _names([*file.persons, *file.objects], "or")
            named = [shown[thing.id] for thing in file.objects if thing.id in found.objects]
            bought += f" to cover {_listed(named, 'or')}"
        has = "had" if gone else "has"
        # A place that several PERSONs can share says how many it holds.
        holds = ""
        if found.holds > 1:
            hold = "each hold" if found.places > 1 else "holds"
            holds = f" that {hold} up to {found.holds} PERSONs,"
        sold = f"{_places(found.places)}{holds} for {_booked(file, found)}"
        return f"an OFFER {has} {sold} {bought}{price}"
    if isinstance(found, FirstOf):
        verb = "takes" if len(found.persons) == 1 else "take"
        listed = _listed([_name(file, option) for option in found.options])
        first = f"the first of {listed} that is still possible"
        return f"{_people(file, found.persons)} {verb} part in {first}"
    name = _name(file, found.option)
    if isinstance(found, NeedsRightFor):
        needs = "needs a right" if found.needed else "needs no right"
        return f"{name} {needs} for {_names(file.objects)[found.object]}"
    if isinstance(found, Lock):
        verb = "takes" if len(found.persons) == 1 else "take"
        return f"{_people(file, found.persons)} {verb} part in {name}"
    if isinstance(found, Start):
        if found.windows:
            return _windows(file, clock, name, found)
        if found.at is None and found.counted is None:
            return f"{name} can start at any time"
        return f"{name} starts {_at_stated(file, clock, found.at, found.counted, found)}"
    if isinstance(found, Duration):
        return f"{name} {_takes(found)}"
    if isinstance(found, End):
        return f"{name} ends {_at_stated(file, clock, found.at, found.counted, found)}"
    if isinstance(found, Satisfies):
        if not found.degree:
            return f"{name} does not SATISFY {_want(file, found.want)}"
        return f"{name} SATISFIES {_want(file, found.want)}, {found.degree} out of 10"
    if isinstance(found, Availability):
        return f"{name} is UNAVAILABLE" if found.unavailable else f"{name} is no longer UNAVAILABLE"
    if isinstance(found, NeedsRight):
        who = "people need" if found.needed else "nobody needs"
        return f"{who} a right to take part in {name}"
    if isinstance(found, CompleteRights):
        # Each such FACT says what it is about: the PERSONs who take part, or one OBJECT.
        closed = "nobody on the trip holds another or can get one"
        if found.offers:
            closed += f", except from {_listed(_with_expired(file, found.offers))}"
        return f"the FILE lists every right for a PERSON to take part in {name}: {closed}"
    if isinstance(found, CompleteRightsFor):
        # The OBJECT is named as a BOOKING names it: no PERSON shows the same name, and a
        # name with "and" in it is in quotes, so that it is not read as two things.
        thing = _names([*file.persons, *file.objects], "and")[found.object]
        closed = "nobody on the trip holds another or can get one"
        if found.offers:
            closed += f", except from {_listed(_with_expired(file, found.offers))}"
        return f"the FILE lists every right to {name} that covers {thing}: {closed}"
    return _cutoff(file, name, found)


def _windows(file: File, clock: Clock, name: str, found: Start) -> str:
    """A start in a window, in words. Each window gives its day once, with its first time. A
    time that counts from another moment gives its day, and how the FILE states it. A window
    whose earliest and latest start are one time starts at it. A window that the FILE writes
    once and that repeats is said once, with how often it comes again and its last copy."""

    def window(stated: Window) -> str:
        exact = stated.counted[:2] == (None, None) and stated.earliest == stated.latest
        if exact and stated.earliest is not None:
            when = clock.moment(stated.earliest)
            if stated.counted[2] is not None:
                over = _counted_time(file, clock, stated.ends_by, stated.counted[2], found)
                return f"starts at {when} and is over by {over}"
            if stated.ends_by is not None:
                over = clock.time(stated.ends_by, clock.day(stated.earliest))
                return f"starts at {when} and is over by {over}"
            return f"starts at {when}"
        times = [
            ("no earlier than", stated.earliest, stated.counted[0]),
            ("no later than", stated.latest, stated.counted[1]),
            ("over by", stated.ends_by, stated.counted[2]),
        ]
        plain = [moment for _, moment, counts in times if moment is not None and counts is None]
        day = clock.day(plain[0]) if plain else None
        said: list[str] = []
        dated = False  # whether a time that the FILE states itself has given its day
        for words, moment, counts in times:
            if counts is not None:
                said.append(f"{words} {_counted_time(file, clock, moment, counts, found)}")
            elif moment is not None:
                when = (
                    clock.time(moment, day) if dated and day is not None else clock.moment(moment)
                )
                said.append(f"{words} {when}")
                dated = True
        starts = [each for each in said if not each.startswith("over by")]
        parts = [f"starts {' and '.join(starts)}"] if starts else []
        parts += [f"is {each}" for each in said if each.startswith("over by")]
        return " and ".join(parts)

    said: list[str] = []
    at = 0
    while at < len(found.windows):
        stated = found.windows[at]
        words = window(stated)
        run = stated.run
        at += 1 if run is None else run.copies
        if run is not None and run.copies > 1 and stated.earliest is not None:
            last = found.windows[at - 1]
            if last.earliest is not None:
                exact = "at" if last.earliest == last.latest else "no earlier than"
                when = clock.moment(last.earliest)
                words += (
                    f", and again every {every_in_words(run.every)}, the last time {exact} {when}"
                )
        said.append(words)
    if len(found.windows) == 1:
        return f"{name} {said[0]}"
    each = "; or it ".join(said)
    return f"{name} happens inside one of {len(found.windows)} windows: it {each}"


def every_in_words(length: str) -> str:
    """How often a window that repeats comes again, after "every": day, 2 days, 30 min."""
    days, seconds = counted(length)
    return "day" if (days, seconds) == (1, 0) else _offset_in_words(days, seconds)


def _cap_in_words(file: File, row: CapRow, rights: Sequence[Cover] = ()) -> str:
    """One cap of a plan that works: its limit, and what is charged to it.

    ``rights`` holds what the plan buys: a place for an OBJECT that only might be in its
    OPTION is bought only if the OBJECT is there.
    """
    cap = next(each for each in file.caps.values() if each.id == row.cap)
    places = -int(cap.limit.amount.as_tuple().exponent)
    owed = _still_to_pay(file, cap)
    parts = [f"{amount(row.paid - owed, places)} paid"]
    if owed:
        parts.append(f"{amount(owed, places)} still to pay")
    known = [(booking, units) for booking, units in row.might if units is not None]
    if known:
        most = amount(sum(units for _, units in known), places)
        names = _listed([booking for booking, _ in known])
        parts.append(f"up to {most} more that {names} might have paid from it")
    parts.append(f"{amount(row.to_buy, places)} still to buy")
    # A place for an OBJECT that only might be in its OPTION, charged to this cap.
    there = any(_charged_to(cap, cover) and cover.might for cover in rights)
    if row.if_needed:
        more = amount(row.if_needed, places)
        where = " and on where each OBJECT is" if there else ""
        parts.append(f"up to {more} more to buy, depending on which OPTIONs need a right{where}")
    # A BOOKING that might have charged the cap is counted in full, so more may be left.
    # So is a place that is bought only if a right turns out to be needed, or an OBJECT
    # turns out to be there.
    least = known or row.if_needed
    parts.append(f"{'at least ' if least else ''}{amount(row.left, places)} left")
    pot = _names(file.budgets)[cap.budget]
    return f"{cap.id}: at most {cap.limit} from {pot}: {'; '.join(parts)}"


def _charged_to(cap: Cap, cover: Cover) -> bool:
    """Whether what a place costs is charged to this cap: to its BUDGET, in its currency."""
    price = cover.price
    return (
        bool(cover.charged_to(cap.budget))
        and price is not None
        and price.currency == cap.limit.currency
    )


def _plan_in_words(file: File, plan: Plan, settled: bool = True) -> list[str]:
    """One plan for a set of unknown FACTs: who buys what, and the sum for each cap.

    Where the set is not settled, nobody has worked out whether the plan works.
    """
    pots = _names(file.budgets)
    buys: list[str] = []
    for cover in one_each(plan.buys):
        if cover.place is not None:
            sharers = [
                each.person
                for each in plan.buys
                if (each.option, each.by, each.place) == (cover.option, cover.by, cover.place)
                and each.person is not None
            ]
            if len(sharers) > 1:
                place = f"{_people(file, tuple(sharers))} share a place from {cover.by}"
            else:
                place = f"{_people(file, tuple(sharers))} buys a place from {cover.by}"
        elif cover.person is None:
            # A place that covers an OBJECT: nobody takes it, so the OBJECT is named. A
            # name can be of one thing or of several, so no verb follows it.
            thing = _names([*file.persons, *file.objects], "and")[cover.object or ""]
            place = f"a place from {cover.by} covers {thing},"
        else:
            place = f"{_people(file, (cover.person,))} buys a place from {cover.by}"
        place += _at_what_cost(cover, pots)
        if right_needed(file, cover) is None and cover.person is None:
            place += ", if a right is needed there"
        elif right_needed(file, cover) is None and cover.later:
            place += ", if one of its OPTIONs needs a right"
        elif right_needed(file, cover) is None:
            place += ", if the OPTION needs a right"
        buys.append(place)
    nothing = "nobody buys a place from an OFFER of this FILE"
    works = "works" if settled else "might work"
    lines = [f"One plan that {works} then: {'; '.join(buys) or nothing}."]
    shown = _names([*file.persons, *file.objects], "and")
    lines += [
        _together_in_words(file, shown[thing], sets) for thing, sets in _together(plan.buys).items()
    ]
    for row in plan.caps:
        cap = next(each for each in file.caps.values() if each.id == row.cap)
        places = -int(cap.limit.amount.as_tuple().exponent)
        terms = [f"{amount(row.paid, places)} paid"] if row.paid else []
        terms += [
            f"up to {amount(units, places)} that {booking} might have charged it"
            for booking, units in row.might
            if units is not None and booking not in row.asked
        ]
        if row.to_buy:
            terms.append(f"{amount(row.to_buy, places)} still to buy")
        if row.if_needed:
            # A place for an OBJECT that only might be in its OPTION is bought if it is there.
            there = any(_charged_to(cap, cover) and cover.might for cover in plan.buys)
            or_there = " or an OBJECT is there" if there else ""
            more = amount(row.if_needed, places)
            terms.append(f"up to {more} more if OPTIONs need a right{or_there}")
        counted = "; ".join(terms) or "nothing so far"
        # What is bought only if it is needed is counted, so more is left if it is not.
        least = "at least " if row.if_needed else ""
        left = f"{least}{amount(row.left, places)} {cap.limit.currency}"
        open_ended = [booking for booking, units in row.might if units and booking not in row.asked]
        names = _listed(open_ended, "or")
        more = f", and more once the FILE says that {names} charged it less"
        lines.append(
            f"{cap.id}, on {pots[cap.budget]}: {counted}, of at most {cap.limit}."
            f" That leaves {left} for whatever else is charged to it{more if open_ended else ''}."
        )
        # A place of an OFFER with no price yet can cost more than its share of that, where
        # it covers an OBJECT whose places are not all bought together.
        for offer, units in row.left_for:
            lines[-1] += (
                f" A place from {offer} can cost up to {amount(units, places)}"
                f" {cap.limit.currency}: not every place counted here is bought with it."
            )
    return lines


def _payments(
    file: File, clock: Clock, booking: Booking, people: dict[str, str], pots: dict[str, str]
) -> str:
    """What a BOOKING paid, in words: each of its payments, as ``_paid`` gives it.

    A semicolon keeps the payments apart, since commas keep the parts of each apart.
    """
    return "; ".join(
        _paid(part, people, pots, payment_due(file, clock, booking, part))
        for part in booking.paid or ()
    )


def payment_due(file: File, clock: Clock, booking: Booking, paid: Payment) -> str | None:
    """When a payment of a BOOKING that is still to pay is due, in words, or None where it is
    paid already: at its time, with how the FILE counts it where it does, or that nobody
    knows the time yet."""
    if not paid.still_to_pay:
        return None
    when = as_stated(file, clock.of(booking.id), paid.due, paid.due_counted, booking)
    return when if paid.due is None else f"at {when}"


def _paid(
    paid: Payment, people: dict[str, str], pots: dict[str, str], due: str | None = None
) -> str:
    """What a BOOKING paid, in words: the amount, then who paid and the BUDGET, where stated.

    ``people`` and ``pots`` are the names to show for the PERSONs and the BUDGETs. Commas
    keep the parts apart, and a name that holds a comma is shown in quotes. ``due`` is when a
    payment that is still to pay is due, in words: it is still to pay, by whom it names.
    """
    if paid.money is None:
        parts = ["an amount that the FILE does not state"]
    else:
        parts = [str(paid.money) if paid.money.amount else "nothing"]
    if due is not None:
        parts.append(f"still to pay {due}")
    if paid.by is not None:
        parts.append(f"{'paid ' if due is None else ''}by {people[paid.by]}")
    if paid.budget is not None:
        parts.append(f"from {pots[paid.budget]}")
    if paid.outside:
        parts.append("from none of the FILE's BUDGETs")
    return ", ".join(parts)


def _cutoff(file: File, name: str, found: Cutoff) -> str:
    place = _starts_at(file, found.option)
    if not found.margin:
        return f"nobody has to be at {place} before {name} starts"
    return f"people must be at {place} {_span(found.margin)} before {name} starts"


def _starts_at(file: File, option: str | None) -> str:
    """The name of the PLACE where an OPTION starts."""
    origin = next(each.origin for each in file.options if each.id == option)
    return _names(file.places)[origin]


def _lies_at(file: File, thing: str) -> str | None:
    """The PLACE where a FACT says that this OBJECT lies when the TRIP starts, if one does."""
    start = file.object_starts(thing)
    return None if start is None else start.place


def _moved_by(file: File, thing: str) -> list[str]:
    """The OPTIONs that a FACT says hand this OBJECT over or carry it, in the FILE's order."""
    moving = {
        fact.option
        for fact in file.facts
        if isinstance(fact, WithObject)
        and fact.object == thing
        and fact.does in ("hands_over", "carries")
    }
    return [option.id for option in file.options if option.id in moving]


def _name(file: File, id: str | None, joins: str | None = None) -> str:
    """The name of an OPTION or a WAY. ``joins`` is the word of the list it is for, if any."""
    return _names((*file.options, *file.ways), joins).get(id or "", "another WAY")


def _in_file_order(file: File, fact: Booking | Offer) -> list[str]:
    """A BOOKING's or an OFFER's OPTIONs in the FILE's order of OPTIONs."""
    return [option.id for option in file.options if option.id in fact.options]


def _booked(file: File, fact: Booking | Offer) -> str:
    """The names of a BOOKING's or an OFFER's OPTIONs, in the FILE's order: Friday night and
    Saturday night."""
    return _listed([_name(file, option, "and") for option in _in_file_order(file, fact)])


def _want(file: File, id: str | None) -> str:
    """The name of a WANT."""
    return _names(file.wants)[id or ""]


def _limits_somebody(file: File) -> bool:
    """Whether a WANT of the FILE sets a limit that is a must for somebody.

    A limit whose holders are all at 0 limits nobody, and a report says nothing of it.
    """
    return any(want.at_most is not None and want.musts for want in file.wants)


def _people(file: File, persons: tuple[str, ...]) -> str:
    """Names joined as a sentence would: Alex, Sam and Jo."""
    shown = _names(file.persons, "and")
    return _listed([shown[person.id] for person in file.persons if person.id in persons])


def _shares(rights: Sequence[Cover], covers: Sequence[Cover]) -> list[tuple[str, ...]]:
    """The PERSONs who share each place among these purchases, by the number of the place.

    ``rights`` are all the rights of the plan. A place of an OFFER for several OPTIONs is
    shared by the PERSONs who take it in any of them, so they come from all of those.
    """
    places: dict[int, dict[str, None]] = {}
    for cover in covers:
        if cover.person is not None:
            places.setdefault(cover.place or 0, {})[cover.person] = None
    for cover in rights:
        if cover.by == covers[0].by and cover.place in places and cover.person is not None:
            places[cover.place][cover.person] = None
    return [tuple(places[number]) for number in sorted(places)]


def _sharing_with(file: File, want: Want) -> str:
    """Whom a WANT to share names, as words: Sam, or each other, or each other and with Sam.

    It can name its own holders, and nobody shares with themselves. So two or more holders
    whom it names share with each other. A holder whom it names alone is left out. Where the
    WANT is a must or a must-not for nobody, its holders are those who like or dislike it.
    """
    holders = {*want.musts, *want.must_nots} or {*want.likes, *want.dislikes}
    mutual = tuple(person for person in want.shares_with if person in holders)
    others = tuple(person for person in want.shares_with if person not in holders)
    if len(mutual) < 2:
        return _people(file, others or want.shares_with)
    return "each other" + (f" and with {_people(file, others)}" if others else "")


def _together_asked(file: File, want: Want, kinds: Sequence[tuple[str, tuple[str, ...]]]) -> str:
    """What a WANT to be together asks of its holders, in words, after the kinds of holders
    that a record names: of a must or a like, to be together, and of a must-not or a dislike,
    to keep apart. Where it names both, each comes with the PERSONs it is for."""
    asked = [
        (persons, _being_together(file, want, persons, kind in ("must-not", "dislike")))
        for kind, persons in kinds
        if persons
    ]
    if len(asked) == 1:
        return asked[0][1]
    return "; ".join(f"for {_people(file, persons)}, {words}" for persons, words in asked)


def _being_together(file: File, want: Want, holders: Sequence[str], apart: bool = False) -> str:
    """What a WANT to be together asks of these holders, in words: to be together with Sam in
    each OPTION that SATISFIES a day out, both in it or neither, or, with ``apart``, to take
    part in no OPTION that SATISFIES a day out with Sam or Jo. Where it names several of the
    holders, they are together with each other."""
    asks = want.together
    if asks is None:
        raise ValueError(f"{want.id} is no WANT to be together")
    mutual = tuple(person for person in asks.persons if person in holders)
    others = tuple(person for person in asks.persons if person not in holders)
    satisfying = "" if asks.of is None else f" that SATISFIES {_want(file, asks.of)}"
    if apart:
        names = _names(file.persons, "or")
        named = others or asks.persons
        whom = _listed([names[each.id] for each in file.persons if each.id in named], "or")
        if len(mutual) > 1:
            whom = "each other" + (f" or with {whom}" if others else "")
        return f"to take part in no OPTION{satisfying} with {whom}"
    if len(mutual) < 2:
        whom = _people(file, others or asks.persons)
        many = 1 + len(others or asks.persons)
    else:
        whom = "each other" + (f" and with {_people(file, others)}" if others else "")
        many = len(asks.persons)
    scope = "every OPTION" if asks.of is None else f"each OPTION{satisfying}"
    either = "both in it or neither" if many == 2 else "all of them in it or none"
    return f"to be together with {whom} in {scope}, {either}"


def _sharing_in_words(file: File, shares: Sequence[Sequence[str]]) -> str:
    """Who shares which place, as words: Alex and Sam share one place, and Kim has one."""
    parts = [
        f"{_people(file, tuple(sharers))} share one place"
        if len(sharers) > 1
        else f"{_people(file, tuple(sharers))} has one"
        for sharers in shares
    ]
    return _listed(parts)


def _listed(names: Sequence[str], last: str = "and") -> str:
    """Names joined as a sentence would: one, two and three."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} {last} {names[-1]}"


def _at_most(seconds: int) -> str:
    """The most a length of time can be: 45 min or less. Nothing is less than no time."""
    return f"{_span(seconds)} or less" if seconds else "no time"


def _takes(found: Duration) -> str:
    """How long an OPTION or a WAY takes, as the FACT states it.

    A CONTROLLABLE range says that the planners choose, and names only the ends that set a
    limit: a shortest value of no time sets none, and nor does a longest value left out.
    Nothing is less than no time, so a longest value of no time is the only length.
    """
    if found.longest is None:
        if found.shortest == 0:
            return "takes as long as the planners choose"
        return f"takes {_span(found.shortest)} or longer, as the planners choose"
    if not found.controllable:
        if found.contingent:
            return f"takes between {_span(found.shortest)} and {_span(found.longest)}"
        return f"takes {_span(found.shortest)}"
    if found.shortest == 0:
        return f"takes {_at_most(found.longest)}, as the planners choose"
    both = f"between {_span(found.shortest)} and {_span(found.longest)}"
    return f"takes {both}, as the planners choose"


def length_in_words(seconds: int) -> str:
    """A length of time as the report writes it: 45 min, 1 h, 2 h 30 min."""
    return _span(seconds)


def _span(seconds: int) -> str:
    """A length of time: 45 min, 1 h, 2 h 30 min."""
    hours, rest = divmod(seconds, 3600)
    minutes, left = divmod(rest, 60)
    parts = [
        f"{amount} {unit}"
        for amount, unit in ((hours, "h"), (minutes, "min"), (left, "s"))
        if amount
    ]
    return " ".join(parts) or "no time"
