"""A FACT can say when an OPTION starts or ends, or the span of a COMPLETE set of travel, as a
length of time from another OPTION: "the museum visit starts 3 hours before the flight". Where
the FILE fixes that moment, the time is read as if the FILE stated it. Where it does not, a
fixed start that counts by hours, minutes and seconds moves with the plan: see
test_tied_starts.py. Otherwise nobody knows the time yet: the FILE is read without the FACT,
and the report names it."""

from typing import Any, cast

import pytest

from agloe import report
from agloe.file import (
    Complete,
    Counted,
    End,
    FileError,
    Start,
    Tied,
    Untimed,
    Window,
    counted,
    instant,
    load,
)
from agloe.view import trip
from tests.stories import Document, at, flight_home
from tests.test_bets import checked

THREE_HOURS_BEFORE = {"length": "PT3H", "before": "start", "of": "flight"}


def the_story(**changed: object) -> Document:
    """The first story, with these FACTs of it changed: each id with what it states now, or
    None to leave it out."""
    document = flight_home()
    facts: list[Document] = []
    for fact in cast("list[Document]", document["facts"]):
        if fact["id"] not in changed:
            facts.append(fact)
        elif changed[fact["id"]] is not None:
            kept = {key: value for key, value in fact.items() if key in ("id", "option", "at")}
            facts.append({**kept, **cast("Document", changed[fact["id"]])})
    document["facts"] = facts
    return document


def fact(document: Document, id: str) -> object:
    return next(each for each in load(document).facts if each.id == id)


def said(document: Document) -> list[str]:
    """The report in words, which both checkers give alike."""
    file = load(document)
    return report.as_text(file, checked(file)).splitlines()


def counts(length: str, side: str, moment: str, option: str) -> Counted:
    days, seconds = counted(length)
    return Counted(length, days, seconds, side == "after", moment, option)


# The format.


def test_a_fixed_start_counts_from_the_start_of_another_option() -> None:
    """The flight starts at 5:00 pm, so the visit starts at 2:00 pm."""
    document = the_story(**{"visit-time": {"starts_at": THREE_HOURS_BEFORE}})
    assert fact(document, "visit-time") == Start(
        "visit-time",
        "museum-visit",
        instant(at(14)),
        counted=counts("PT3H", "before", "start", "flight"),
    )


def test_a_day_counts_on_the_clock_of_the_moment() -> None:
    """A day before 5:00 pm on Saturday is 5:00 pm on Friday."""
    document = the_story(
        **{"visit-time": {"starts_at": {"length": "P1D", "before": "start", "of": "flight"}}}
    )
    found = cast("Start", fact(document, "visit-time"))
    assert found.at == instant(at(17, day=14))


def test_a_time_counts_from_one_that_counts_from_another() -> None:
    """The flight ends 2 h 30 min after it starts. The train starts in a window that opens 4 h
    before the flight lands, which counts from when the visit ends, an hour after it starts."""
    document = the_story(
        **{
            "visit-time": {"starts_at": THREE_HOURS_BEFORE},
            "train-time": {
                "starts_within": [
                    {
                        "earliest_start": {"length": "PT0S", "after": "end", "of": "museum-visit"},
                        "latest_end": {"length": "PT45M", "before": "start", "of": "flight"},
                    }
                ]
            },
        }
    )
    found = cast("Start", fact(document, "train-time"))
    assert found.windows == (
        Window(
            instant(at(15)),
            None,
            instant(at(16, 15)),
            (
                counts("PT0S", "after", "end", "museum-visit"),
                None,
                counts("PT45M", "before", "start", "flight"),
            ),
        ),
    )
    assert said(document)[0].startswith("FEASIBLE")


def test_a_fixed_end_counts_from_another_option() -> None:
    """The visit ends 2 h before the flight starts, and takes an hour: it starts at 2:00 pm."""
    document = the_story(
        **{"visit-time": {"ends_at": {"length": "PT2H", "before": "start", "of": "flight"}}}
    )
    file = load(document)
    assert file.end("museum-visit") == End(
        "visit-time", "museum-visit", instant(at(15)), counts("PT2H", "before", "start", "flight")
    )
    given = file.start_given("museum-visit")
    assert given is not None and given.at == instant(at(14))


def test_a_span_counts_from_an_option() -> None:
    document = the_story()
    cast("list[Document]", document["facts"]).append(
        {
            "id": "every-train",
            "complete": {
                "from": "art-institute",
                "to": "ohare",
                "leaving": {
                    "earliest": {"length": "PT3H", "before": "start", "of": "flight"},
                    "latest": {"length": "PT0S", "after": "start", "of": "flight"},
                },
            },
            "at": "2027-05-07T09:12:00-05:00[America/Chicago]",
        }
    )
    assert fact(document, "every-train") == Complete(
        "every-train",
        "art-institute",
        "ohare",
        instant(at(14)),
        instant(at(17)),
        (counts("PT3H", "before", "start", "flight"), counts("PT0S", "after", "start", "flight")),
    )


@pytest.mark.parametrize(
    ("stated", "problem"),
    [
        (
            {"starts_at": {"length": "PT1H", "before": "end", "of": "museum-visit"}},
            "/facts/0/starts_at: a time of museum-visit counts from another OPTION",
        ),
        (
            {"starts_at": {"length": "PT1H", "after": "purchase"}},
            "/facts/0/starts_at: only a term counts from the purchase",
        ),
        (
            {
                "starts_within": [
                    {
                        "earliest_start": {"length": "PT1H", "before": "start", "of": "flight"},
                        "latest_start": {"length": "PT2H", "before": "start", "of": "flight"},
                    }
                ]
            },
            "/facts/0/starts_within/0: the latest start is before the earliest start",
        ),
    ],
)
def test_a_counted_time_is_refused_where_it_is_wrong(stated: Document, problem: str) -> None:
    with pytest.raises(FileError) as refused:
        load(the_story(**{"visit-time": stated}))
    assert problem in str(refused.value)


def test_a_fixed_end_comes_after_a_counted_start() -> None:
    """The visit starts an hour after the flight lands, at 8:30 pm, and ends at 7:00 pm."""
    document = the_story(
        **{
            "visit-time": {"starts_at": {"length": "PT1H", "after": "end", "of": "flight"}},
            "visit-length": {"ends_at": at(19)},
        }
    )
    with pytest.raises(FileError) as refused:
        load(document)
    assert "/facts/1: the fixed end is before the fixed start" in str(refused.value)


# A moment that nobody knows.

A_DAY_BEFORE = {"length": "P1D", "before": "start", "of": "flight"}


def test_a_fact_whose_moment_nobody_knows_is_set_aside() -> None:
    """No FACT says when the flight starts, and a day counts on the clock of the flight's
    start: nobody knows when the visit starts."""
    document = the_story(**{"visit-time": {"starts_at": A_DAY_BEFORE}, "flight-time": None})
    file = load(document)
    waits = counts("P1D", "before", "start", "flight")
    assert file.untimed == (
        Untimed(Start("visit-time", "museum-visit", None, counted=waits), (waits,)),
    )
    assert file.start("museum-visit") is None
    assert file.tied == ()


def test_a_start_that_counts_from_one_that_nobody_knows_moves_with_it() -> None:
    """No FACT says when the flight starts: the visit starts three hours before whatever
    start it has."""
    document = the_story(**{"visit-time": {"starts_at": THREE_HOURS_BEFORE}, "flight-time": None})
    file = load(document)
    waits = counts("PT3H", "before", "start", "flight")
    stated = Start("visit-time", "museum-visit", None, counted=waits)
    assert file.tied == (Tied(stated, "museum-visit", "flight", -3 * 3600),)
    assert (file.untimed, file.start("museum-visit")) == ((), None)


def test_a_window_keeps_the_times_that_are_known() -> None:
    document = the_story(
        **{
            "flight-time": None,
            "train-time": {
                "starts_within": [
                    {
                        "earliest_start": {"length": "PT0S", "after": "end", "of": "museum-visit"},
                        "latest_end": {"length": "PT45M", "before": "start", "of": "flight"},
                    }
                ]
            },
        }
    )
    (untimed,) = load(document).untimed
    assert cast("Start", untimed.fact).windows[0].earliest == instant(at(15))
    assert untimed.waits == (counts("PT45M", "before", "start", "flight"),)
    lines = said(document)
    heading = lines.index(
        "FACTs that count a time from a moment that nobody knows yet. This report reads the FILE"
        " without them:"
    )
    assert lines[heading + 1] == (
        "  train-time: Blue Line to O'Hare starts no earlier than 3:00 pm on Saturday 15 May 2027"
        " (when Museum visit ends) and is over by 45 min before Flight home starts (not known"
        " yet, since no FACT fixes when Flight home starts)."
    )


# The report.


def test_the_fact_says_how_the_file_states_the_time() -> None:
    document = the_story(**{"visit-time": {"starts_at": THREE_HOURS_BEFORE}})
    assert (
        "  visit-time: Museum visit starts at 2:00 pm on Saturday 15 May 2027 (3 h before Flight"
        " home starts)"
    ) in said(document)


def test_the_report_as_json_names_what_a_fact_set_aside_waits_for() -> None:
    document = the_story(**{"visit-time": {"starts_at": A_DAY_BEFORE}, "flight-time": None})
    file = load(document)
    found = report.as_json(file, checked(file))
    assert found["untimed"] == [{"fact": "visit-time", "waits": [A_DAY_BEFORE]}]


# The page.


def test_a_page_is_sent_how_the_file_counts_each_time() -> None:
    document = the_story(
        **{
            "visit-time": {"starts_at": THREE_HOURS_BEFORE},
            "train-time": {
                "starts_within": [
                    {"earliest_start": {"length": "PT0S", "after": "end", "of": "museum-visit"}}
                ]
            },
        }
    )
    file = load(document)
    sent = trip.shown(file, checked(file))
    assert sent is not None
    options = {each["id"]: each for each in cast("list[dict[str, Any]]", sent["options"])}
    assert options["museum-visit"]["start_counted"] == "3 h before Flight home starts"
    assert options["blue-line"]["windows_counted"] == [
        {"earliest": "when Museum visit ends", "latest": None, "ends_by": None}
    ]
    assert options["flight"]["start_counted"] is None


def test_a_page_is_sent_each_fact_set_aside() -> None:
    document = the_story(**{"visit-time": {"starts_at": A_DAY_BEFORE}, "flight-time": None})
    file = load(document)
    sent = trip.shown(file, checked(file))
    assert sent is not None
    options = {each["id"]: each for each in cast("list[dict[str, Any]]", sent["options"])}
    assert options["museum-visit"]["untimed"] == [
        {
            "record": "visit-time",
            "says": "Museum visit starts 1 day before Flight home starts (not known yet, since"
            " no FACT fixes when Flight home starts)",
        }
    ]
    assert options["museum-visit"]["tied"] is None
