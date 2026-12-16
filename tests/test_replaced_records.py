"""A PERSON, PLACE, OPTION, WAY, BUDGET, CAPABILITY or OBJECT can name the records of its own kind
that it replaces, as "A PERSON, a PLACE, an OPTION, a WAY, a BUDGET, a CAPABILITY or an OBJECT can
name the records of its own kind that it replaces" says. The FILE is read without each of them,
and without every record that names one, or names a record read without one."""

import json
from typing import Any, cast

import pytest

from agloe import report
from agloe.file import FileError, Lock, ReplacedRecord, load, read
from tests.stories import EXAMPLES
from tests.test_times_of_day import checked
from tests.test_view_lines import asked_about, lines_of

DAY = EXAMPLES / "a-day"
TUESDAY = "2027-05-11T10:00:00-05:00[America/Chicago]"


def refused(document: dict[str, Any]) -> str:
    with pytest.raises(FileError) as found:
        load(document)
    return str(found.value)


def in_its_place() -> dict[str, Any]:
    document: dict[str, Any] = json.loads((DAY / "another-tour-in-its-place.json").read_text())
    return document


def test_an_option_that_another_replaces_is_read_with_nothing_that_names_it() -> None:
    """The tour company runs a river history tour in place of the architecture tour. The plan
    has the new tour, and the report lists the old one with the FACTs and the LOCK that name
    it."""
    file = read(DAY / "another-tour-in-its-place.json")
    assert "boat-tour" not in {each.id for each in file.options}
    assert "boat-tour" in file.ids
    assert Lock("lock-boat-tour", "boat-tour", ("alex",)) not in file.decisions
    named = ("boat-time", "boat-length", "boat-boarding", "tour-needs-a-ticket", "tour-ticket")
    assert file.replaced_records == (
        ReplacedRecord("boat-tour", "option", ("history-tour",), (*named, "lock-boat-tour")),
    )
    found = checked(file)
    assert found.answer.value == "FEASIBLE"
    lines = report.as_text(file, found).split("\n")
    at = lines.index(
        "PERSONs, PLACEs, OPTIONs, WAYs, BUDGETs, CAPABILITIES and OBJECTs that another replaces."
        " This report reads the FILE without them, and without what names them (times in"
        " America/Chicago, each with its offset from UTC):"
    )
    assert lines[at + 1] == (
        "  boat-tour, the OPTION Architecture boat tour: history-tour, River history tour,"
        " replaces it."
    )
    assert lines[at + 2] == (
        "    boat-time, found out at 9:12 am (UTC-5) on Thursday 6 May 2027: Architecture boat"
        " tour starts at 3:00 pm (UTC-5) on Friday 14 May 2027."
    )
    assert lines[at + 7] == (
        "    lock-boat-tour, made by Alex at 8:20 am (UTC-5) on Friday 7 May 2027: Alex takes"
        " part in Architecture boat tour."
    )
    said = cast("dict[str, Any]", report.as_json(file, found))
    assert said["replaced_records"] == [
        {
            "record": "boat-tour",
            "kind": "option",
            "by": ["history-tour"],
            "with": [*named, "lock-boat-tour"],
        }
    ]
    # The view reads the list as one about the FILE, tied to no step of the plan.
    (view,) = lines_of([asked_about(file)])
    texts = [line["text"] for line in view]
    heading = next(number for number, text in enumerate(texts) if text.startswith("PERSONs, "))
    assert all(line["step"] is None for line in view[heading:])


def test_what_names_a_record_read_without_is_read_without_too() -> None:
    """The dock is replaced by another. The OPTIONs at it and the WAYs to it are read without,
    and so is everything that names them. Each comes once, under the first record replaced
    that it comes back to: the FACTs about the old tour come under the dock, as it is a PLACE,
    and the PLACEs of a FILE come before its OPTIONs."""
    document = in_its_place()
    document["places"].append({"id": "navy-pier", "name": "Navy Pier", "replaces": ["dock"]})
    file = load(document)
    dock, tour = file.replaced_records
    assert (dock.record, dock.kind, dock.by) == ("dock", "place", ("navy-pier",))
    assert {"walk-to-dock", "walk-to-dinner", "boat-time", "walk-to-dock-length"} <= set(
        dock.records
    )
    assert file.unavailable == {"history-tour"}
    assert checked(file).answer.value == "INFEASIBLE"
    assert tour == ReplacedRecord("boat-tour", "option", ("history-tour",), ())
    assert {each.id for each in file.options} == {
        "breakfast",
        "museum",
        "lunch",
        "dinner",
        "history-tour",
    }
    assert {each.id for each in file.ways} == {"walk-to-museum", "walk-to-park"}


def test_a_record_that_names_one_read_without_only_as_replaced_still_holds() -> None:
    """A FACT about the new tour names the old ticket among those it replaces. It is read as if
    it named none, and so is a LOCK of the new tour that replaces the old LOCK."""
    document = in_its_place()
    ticket = next(each for each in document["facts"] if each["id"] == "history-ticket")
    ticket["replaces"] = ["tour-ticket"]
    lock = document["decisions"][-1]
    lock |= {"replaces": ["lock-boat-tour"], "why": "The tour company runs another tour."}
    file = load(document)
    assert "history-ticket" in {each.id for each in file.facts}
    assert Lock("lock-history-tour", "history-tour", ("alex",)) in file.decisions
    assert not file.outranked and not file.undone
    assert checked(file).answer.value == "FEASIBLE"


def test_a_record_replaces_only_records_of_its_own_kind() -> None:
    document = in_its_place()
    tour = document["options"][-1]
    tour["replaces"] = ["history-tour"]
    assert "an OPTION does not replace itself" in refused(document)
    tour["replaces"] = ["dock"]
    assert "dock is not an OPTION in this FILE" in refused(document)
    tour["replaces"] = ["boat-tour"]
    boat = next(each for each in document["options"] if each["id"] == "boat-tour")
    boat["replaces"] = ["history-tour"]
    assert "replaces an OPTION that replaces it" in refused(document)


def test_a_record_read_without_is_still_checked() -> None:
    """The FACT about when the old tour starts names a PERSON that the FILE does not list."""
    document = in_its_place()
    old = next(each for each in document["facts"] if each["id"] == "boat-time")
    old["source"] = {"person": "kim"}
    assert "kim is not a PERSON in this FILE" in refused(document)


def test_replacing_a_visit_neither_refunds_the_ticket_nor_releases_the_lock() -> None:
    doc = json.loads((EXAMPLES / "a-ticket" / "already-overspent.json").read_bytes())
    doc["options"].append(
        {"id": "new-visit", "place": "willis-tower", "name": "New visit", "replaces": ["skydeck"]}
    )
    file = load(doc)
    found = checked(file)
    assert found.answer.value == "INFEASIBLE"
    assert "skydeck" in file.unavailable
    assert "lock-skydeck" in [lock.id for lock in file.locks]
    assert report.as_json(file, found)["reconcile"] == ["alex-skydeck-ticket", "lock-skydeck"]
    assert "alex-skydeck-ticket" in report.as_text(file, found)
    doc["decisions"].append(
        {
            "id": "release",
            "undoes": "lock-skydeck",
            "by": "alex",
            "why": "Visit cancelled",
            "at": TUESDAY,
        }
    )
    released = load(doc)
    still_over = checked(released)
    assert set(still_over.conflict) == {"alex-skydeck-ticket", "jo-talk-ticket", "trip-cap"}
    assert report.as_json(released, still_over)["reconcile"] == ["alex-skydeck-ticket"]
    doc["decisions"] = [d for d in doc["decisions"] if d["id"] != "trip-cap"]
    no_cap = load(doc)
    answer = checked(no_cap)
    assert answer.answer.value == "FEASIBLE"
    assert report.money_totals(no_cap, answer)[0]["paid"] == "57.00"
    assert "32.00 USD" in report.as_text(file, found)
