"""A report in words shows each time on the clocks of the place where it happens, as "A report
in words shows each time on the clocks of the place where it happens" says. Where it shows
times on the clocks of more than one zone, each time names its zone."""

import json
from typing import Any, cast

from agloe import compiler, report
from agloe.file import load, read
from tests.stories import EXAMPLES, FOUND_LATER
from tests.test_times_of_day import checked
from tests.test_view_calendar import calendar, parts, sent_for
from tests.test_view_lines import asked_about, lines_of

DENVER = EXAMPLES / "ending-in-denver"


def test_a_flight_that_lands_on_other_clocks_names_them() -> None:
    """The flight leaves Chicago at 5 pm and lands in Denver at 6:30 pm, Denver time. The plan
    shows both on their own clocks, and every time that the report lists names its zone."""
    lands = read(DENVER / "lands-on-denver-time.json")
    found = checked(lands)
    lines = report.as_text(lands, found).split("\n")
    at = lines.index("Saturday 15 May 2027 (times in America/Chicago)")
    assert lines[at + 1 : at + 5] == [
        "  1:45 pm to 2:00 pm: the walk between the hotel and the Art Institute, from the hotel"
        " to the Art Institute, Alex and Sam",
        "  2:00 pm to 3:00 pm: Museum visit, Alex and Sam",
        "  3:00 pm to 4:00 pm: Blue Line to O'Hare, Alex and Sam",
        "  5:00 pm to 6:30 pm (America/Denver): Flight home, Alex and Sam."
        " Be at O'Hare by 4:15 pm (America/Chicago).",
    ]
    assert (
        "  flight-time: Flight home starts at 5:00 pm (America/Chicago) on Saturday 15 May 2027"
    ) in lines
    assert (
        "  flight-lands: Flight home ends at 6:30 pm (America/Denver) on Saturday 15 May 2027"
    ) in lines
    assert "  trip-end: the TRIP ends at 6:30 pm (America/Denver) on Saturday 15 May 2027" in lines
    # The JSON writes each time on the clocks of the TRIP, with its offset and its zone.
    (flight,) = [
        step
        for step in cast("list[dict[str, Any]]", report.as_json(lands, found)["itinerary"])
        if step.get("option") == "flight"
    ]
    assert flight["end"] == "2027-05-15T19:30:00-05:00[America/Chicago]"
    # A record on other clocks names them wherever it is shown alone.
    assert report.record_in_words(lands, "flight-lands") == (
        "Flight home ends at 6:30 pm (America/Denver, UTC-6) on Saturday 15 May 2027"
    )


def test_a_report_on_the_clocks_of_one_zone_names_it_once() -> None:
    """Where the flight's length is known in place of when it lands, every time is on the
    clocks of Chicago: the report names the zone in the heading of the day, and nowhere else."""
    works = read(DENVER / "works.json")
    text = report.as_text(works, checked(works))
    assert "  5:00 pm to 7:30 pm: Flight home, Alex and Sam. Be at O'Hare by 4:15 pm." in text
    assert "(America/" not in text


def test_each_step_without_clocks_of_its_own_goes_where_its_persons_are() -> None:
    """With the visit's start on the clocks of Denver, the walk before it is on them too, since
    nothing before it has clocks. The Blue Line has no time of its own and follows the visit.
    The flight starts on the clocks of Chicago, so the day gets a heading for them."""
    document = json.loads((DENVER / "lands-on-denver-time.json").read_text())
    (visit,) = [fact for fact in document["facts"] if fact["id"] == "visit-time"]
    visit["starts_at"] = "2027-05-15T13:00:00-06:00[America/Denver]"
    moved = load(document)
    lines = report.as_text(moved, checked(moved)).split("\n")
    at = lines.index("Saturday 15 May 2027 (times in America/Denver)")
    assert lines[at + 1 : at + 7] == [
        "  12:45 pm to 1:00 pm: the walk between the hotel and the Art Institute, from the hotel"
        " to the Art Institute, Alex and Sam",
        "  1:00 pm to 2:00 pm: Museum visit, Alex and Sam",
        "  2:00 pm to 3:00 pm: Blue Line to O'Hare, Alex and Sam",
        "",
        "Saturday 15 May 2027 (times in America/Chicago)",
        "  5:00 pm to 6:30 pm (America/Denver): Flight home, Alex and Sam."
        " Be at O'Hare by 4:15 pm (America/Chicago).",
    ]
    assert (
        "  visit-time: Museum visit starts at 1:00 pm (America/Denver) on Saturday 15 May 2027"
    ) in lines


def test_the_view_reads_the_headings_of_a_report_on_the_clocks_of_several_zones() -> None:
    """Where each time names its zone, the lists after the plan name no zone in their headings,
    and the view still reads each of them by itself: the time now, and the FACTs that another
    outranks."""
    document = json.loads((DENVER / "lands-on-denver-time.json").read_text())
    document["facts"] += [
        {
            "id": "flight-lands-later",
            "option": "flight",
            "ends_at": "2027-05-15T18:45:00-06:00[America/Denver]",
            "at": FOUND_LATER,
        },
        {"id": "now", "now": "2027-05-10T09:00:00-05:00[America/Chicago]", "at": FOUND_LATER},
    ]
    document["decisions"] = [
        decision for decision in document["decisions"] if decision["id"] != "trip-end"
    ]
    (found,) = lines_of([asked_about(load(document))])
    texts = [line["text"] for line in found]
    now = texts.index(
        "This report uses 9:00 am (America/Chicago) on Monday 10 May 2027 as the time now. The"
        " FACT now states it."
    )
    assert all(line["step"] is None for line in found[now:])
    heading = texts.index(
        "FACTs that a FACT found out later outranks. This report reads the FILE without them (each"
        " time with its time zone and its offset from UTC):"
    )
    (line,) = found[heading + 1 : -1]
    assert line["text"].startswith("  flight-lands, found out at 9:12 am (America/Chicago, UTC-5)")
    assert (line["about"], line["step"], line["record"]) == ([], None, None)
    # The ways left come before the list, and are still read under their headings.
    rights = texts.index("Rights left to each OPTION that needs one:")
    assert found[rights + 1]["about"]


def test_the_view_shows_each_step_on_its_own_clocks() -> None:
    """The calendar is drawn on the clocks of the TRIP, and its words are the report's: the
    flight lands at 6:30 pm by the clocks of Denver, and says so. So do the list of what is
    open, and the card of the flight, where every time names its zone, as the report's records
    do."""
    lands = read(DENVER / "lands-on-denver-time.json")
    found = compiler.check(lands)
    sent = sent_for(lands, found)
    laid = calendar(sent)
    assert laid["says"] == (
        "The ITINERARY of the report. Times that name no zone are on the clocks of America/Chicago."
    )
    assert [mark["when"] for mark in laid["days"][0]["marks"]] == [
        "1:45 pm to 2:00 pm",
        "2:00 pm to 3:00 pm",
        "3:00 pm to 4:00 pm",
        "5:00 pm to 6:30 pm (America/Denver)",
    ]
    (listed,) = parts(
        "open", [sent], [report.as_json(lands, found)], [report.as_text(lands, found)]
    )
    (choices,) = listed["groups"]
    assert [item["when"] for item in choices["items"]] == [
        "Saturday 15 May 2027, 3:00 pm to 4:00 pm",
        "Saturday 15 May 2027, 5:00 pm to 6:30 pm (America/Denver)",
    ]
    (cards,) = parts("options", [sent])
    (flight,) = [card for card in cards["options"] if card["id"] == "flight"]
    assert flight["when"] == (
        "Starts at 5:00 pm (America/Chicago) on Saturday 15 May 2027. Ends at 6:30 pm"
        " (America/Denver) on Saturday 15 May 2027."
    )
    # Every time on a card names its zone, so the cards name no clocks of their own.
    assert cards["says"] == "Every OPTION of the FILE, with what the FILE says of it."


def test_a_step_that_starts_on_other_clocks_than_the_calendar_names_them() -> None:
    """With the visit's start on the clocks of Denver, the TRIP is on them too, and so is the
    calendar. The flight starts on the clocks of Chicago, and its mark names them, and those
    on which it ends."""
    document = json.loads((DENVER / "lands-on-denver-time.json").read_text())
    (visit,) = [fact for fact in document["facts"] if fact["id"] == "visit-time"]
    visit["starts_at"] = "2027-05-15T13:00:00-06:00[America/Denver]"
    moved = load(document)
    laid = calendar(sent_for(moved, compiler.check(moved)))
    assert laid["zone"] == "America/Denver"
    assert [mark["when"] for mark in laid["days"][0]["marks"]] == [
        "12:45 pm to 1:00 pm",
        "1:00 pm to 2:00 pm",
        "2:00 pm to 3:00 pm",
        "5:00 pm (America/Chicago) to 6:30 pm (America/Denver)",
    ]
