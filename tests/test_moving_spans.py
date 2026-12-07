"""An end of the span of a COMPLETE set of travel that counts by hours, minutes and seconds from
the start of an OPTION that the FILE does not fix moves with the plan: "the FILE lists every
ride from the museum to the airport that leaves in the three hours before the flight", where
the planners choose which flight to take. In each plan with that OPTION the span is where the
plan puts it, and in a plan without it the span rules nothing out."""

import json
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import Complete, File, FileError, load
from agloe.view import trip as view
from tests.stories import (
    EXAMPLES,
    FOUND,
    any_time,
    at,
    cutoff,
    lasts,
    lock,
    moves,
    starts_at,
    stays,
    takes,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_tied_starts import counts, moment
from tests.test_times_of_day import checked

STORY = EXAMPLES / "the-ride-to-the-airport"
HOUR = 3600
THE_SPAN = "every-ride-before-the-flight"
LATEST = {"length": "PT0S", "after": "start", "of": "flight"}

type Document = dict[str, Any]


def the_ride(**changed: object) -> Document:
    """Alex visits the museum from 10:00 am for three hours, and then takes the flight home at
    2:00 pm or at 7:00 pm, at the airport an hour before it leaves. The FILE lists every ride
    from the museum to the airport that leaves in the three hours before the flight, and none.
    ``changed`` leaves out a record with None, or gives a record other values: a mapping of
    what it states instead, where a value of None leaves that key out."""
    path = STORY / "the-evening-flight.json"
    document = cast("Document", json.loads(path.read_text()))
    for key in ("options", "facts", "decisions"):
        kept: list[Document] = []
        for each in document[key]:
            said = changed.get(each["id"], {})
            if said is None:
                continue
            merged = {**each, **cast("Document", said)}
            kept.append({key: value for key, value in merged.items() if value is not None})
        document[key] = kept
    return document


def span(earliest: object, latest: object = LATEST) -> Document:
    """The FACT about the rides, with its span between these two times."""
    leaving = {"earliest": earliest, "latest": latest}
    return {"complete": {"from": "museum", "to": "airport", "leaving": leaving}}


def the_span(file: File) -> Complete:
    """The FACT about the rides from the museum to the airport, where it holds."""
    return next(f for f in file.facts if isinstance(f, Complete))


AFTERNOON_ONLY = {"starts_within": [{"earliest_start": at(14), "latest_start": at(14)}]}


# Which ends of a span move with the plan.


def test_a_span_counted_by_hours_from_a_start_the_plan_times_moves_with_it() -> None:
    file = load(the_ride())
    found = the_span(file)
    assert (found.earliest, found.latest) == (None, None)
    assert found.moves == (("flight", -3 * HOUR), ("flight", 0))
    assert found.counted == (
        counts("PT3H", "before", "start", "flight"),
        counts("PT0S", "after", "start", "flight"),
    )
    assert file.untimed == ()


@pytest.mark.parametrize(
    ("earliest", "moving"),
    [
        # An end that counts from the end of the flight, which takes exactly two hours.
        ({"length": "PT1H", "before": "end", "of": "flight"}, ("flight", HOUR)),
        # A fixed end and one that moves, which nobody can tell apart before the plan.
        (at(11), None),
    ],
)
def test_which_ends_move(earliest: object, moving: tuple[str, int] | None) -> None:
    found = the_span(load(the_ride(**{THE_SPAN: span(earliest)})))
    assert found.moves == (moving, ("flight", 0))
    assert found.earliest == (moment(11) if moving is None else None)


def test_a_span_that_counts_days_is_still_set_aside() -> None:
    file = load(the_ride(**{THE_SPAN: span({"length": "P1D", "before": "start", "of": "flight"})}))
    assert not any(isinstance(fact, Complete) for fact in file.facts)
    assert [each.fact.id for each in file.untimed] == [THE_SPAN]


def test_a_span_counted_from_a_fixed_start_is_fixed() -> None:
    file = load(the_ride(**{"flight-times": {"starts_within": None, "starts_at": at(19)}}))
    found = the_span(file)
    assert (found.earliest, found.latest, found.moves) == (moment(16), moment(19), (None, None))


def test_leaving_out_the_length_stops_an_end_from_the_end_moving() -> None:
    file = load(the_ride(**{THE_SPAN: span({"length": "PT1H", "before": "end", "of": "flight"})}))
    without = file.without("flight-length")
    assert not any(isinstance(fact, Complete) for fact in without.facts)
    assert [each.fact.id for each in without.untimed] == [THE_SPAN]
    # And a span that counts from the start keeps moving.
    assert the_span(load(the_ride()).without("flight-length")).moves[0] == ("flight", -3 * HOUR)


# The plan gives the span its time.


def test_the_evening_flight_leaves_time_for_a_ride_before_its_span() -> None:
    file = load(the_ride())
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "other WAYs from the museum to the airport that take 5 h or less" in report.as_text(
        file, found
    )


def test_with_only_the_afternoon_flight_no_ride_reaches_it() -> None:
    found = checked(load(the_ride(**{"flight-times": AFTERNOON_ONLY})))
    assert found.answer is Answer.INFEASIBLE
    assert THE_SPAN in found.conflict
    # Nothing that leaves after the flight starts reaches it, whenever Alex has to be there.
    assert "flight-check-in" not in found.conflict


def test_without_the_span_the_afternoon_flight_might_work() -> None:
    found = checked(load(the_ride(**{"flight-times": AFTERNOON_ONLY, THE_SPAN: None})))
    assert found.answer is Answer.UNDETERMINED


def test_a_span_that_counts_from_an_option_outside_the_plan_rules_nothing_out() -> None:
    document = the_ride(**{"flight-times": AFTERNOON_ONLY})
    document["options"].append(stays("dinner", "airport"))
    document["facts"] += [any_time("dinner"), lasts("dinner", "PT1H")]
    document["facts"] = [
        {**each, **span({"length": "PT3H", "before": "start", "of": "dinner"}, at(14))}
        if each["id"] == THE_SPAN
        else each
        for each in document["facts"]
    ]
    file = load(document)
    assert the_span(file).moves == (("dinner", -3 * HOUR), None)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert all(step.option != "dinner" for step in found.itinerary)


def visit_then_flight(flight: int) -> Document:
    """The visit starts between 10:00 am and noon, and the FILE lists every ride from the museum
    to the airport that leaves from the start of the visit until four hours after it. The
    flight leaves at a fixed time."""
    return the_ride(
        **{
            "visit-time": {"starts_at": None, "starts_within": [window(at(10), at(12))]},
            "flight-times": {"starts_within": None, "starts_at": at(flight)},
            THE_SPAN: span(
                {"length": "PT0S", "after": "start", "of": "visit"},
                {"length": "PT4H", "after": "start", "of": "visit"},
            ),
        }
    )


def test_a_ride_can_leave_after_a_span_that_moves() -> None:
    file = load(visit_then_flight(18))
    assert the_span(file).moves == (("visit", 0), ("visit", 4 * HOUR))
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    # The visit starts at 10:00 am, and the ride leaves a second after 2:00 pm: it has until
    # 5:00 pm, an hour before the flight.
    words = report.as_text(file, found)
    assert "other WAYs from the museum to the airport that take 2 h 59 min 59 s or less" in words


def test_a_ride_after_the_span_is_too_late_for_an_earlier_flight() -> None:
    found = checked(load(visit_then_flight(15)))
    assert found.answer is Answer.INFEASIBLE
    assert THE_SPAN in found.conflict


# The report and the page.


def test_the_report_words_an_end_that_moves_as_the_file_counts_it() -> None:
    file = load(the_ride(**{"flight-times": AFTERNOON_ONLY}))
    words = report.as_text(file, checked(file))
    assert (
        f"  {THE_SPAN}: every way straight from the museum to the airport that leaves between"
        " 3 h before Flight home starts and when Flight home starts is listed\n"
    ) in words
    assert "not known yet" not in words


def test_the_page_sends_an_end_that_moves_with_no_time() -> None:
    file = load(the_ride(**{THE_SPAN: span(at(11))}))
    sent = view.shown(file, checked(file))
    assert sent is not None
    (travel,) = cast("list[Document]", sent["complete_travel"])
    assert travel["earliest"] is not None and travel["latest"] is None
    assert travel["counted"] == {"earliest": None, "latest": "when Flight home starts"}


# Both checkers agree.


def an_end(rng: Random, names: list[str]) -> object:
    """A time of a span: fixed, or counted from an OPTION."""
    if rng.random() < 0.3:
        return at(rng.randint(8, 20), rng.choice([0, 30]))
    side = rng.choice(["before", "after"])
    length = rng.choice(["PT0S", "PT30M", "PT1H", "PT2H", "PT3H"])
    return {"length": length, side: rng.choice(["start", "start", "end"]), "of": rng.choice(names)}


def _a_trip(rng: Random) -> Document:
    count = rng.randint(2, 3)
    names = [f"o{number}" for number in range(count)]
    places = ["a", "b", "c"]
    options = [
        stays(name, rng.choice(places))
        if rng.random() < 0.7
        else moves(name, *rng.sample(places, 2))
        for name in names
    ]
    facts: list[Document] = []
    for name in names:
        if rng.random() < 0.85:
            facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])))
        kind = rng.random()
        if kind < 0.25:
            facts.append(starts_at(name, rng.randint(8, 18)))
        elif kind < 0.6:
            first = rng.randint(8, 16)
            facts.append(within(name, window(at(first), at(first + rng.randint(0, 3)))))
        elif kind < 0.9:
            facts.append(any_time(name))
        if rng.random() < 0.5:
            facts.append(cutoff(name, rng.choice(["PT0S", "PT10M", "PT1H"])))
    for number in range(rng.randint(1, 3)):
        ways: Document = {"leaving": {"earliest": an_end(rng, names), "latest": an_end(rng, names)}}
        if rng.random() < 0.8:
            ways["from"] = rng.choice(places)
        if rng.random() < 0.8:
            ways["to"] = rng.choice([place for place in places if place != ways.get("from")])
        facts.append({"id": f"span-{number}", "complete": ways, "at": FOUND})
    listed: list[Document] = []
    if rng.random() < 0.4:
        listed = [way_between("walk", "a", "b")]
        facts.append(takes("walk", rng.choice(["PT20M", "PT1H"])))
    decisions = [
        lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
        for name in names
        if rng.random() < 0.7
    ]
    return trip_document(["alex", "sam"], places, options, facts, decisions, listed)


def test_both_checkers_agree_on_spans_that_move() -> None:
    rng = Random(270)
    moving = 0
    for _ in range(30):
        try:
            file = load(_a_trip(rng))
        except FileError:
            continue
        moving += any(isinstance(f, Complete) and f.moves != (None, None) for f in file.facts)
        assert compiler.check(file) == answers.check(file)
    assert moving > 10
