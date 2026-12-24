"""One BOOKING for several OPTIONs: a stay of two nights is one purchase."""

import json
from pathlib import Path
from typing import Any

import pytest

from agloe import answers, report
from agloe.answers import Answer
from agloe.file import File, FileError, load
from agloe.reference import Unknown, unknowns
from tests.stories import FOUND
from tests.test_where_a_path_ends import checked

STAY = Path(__file__).parent.parent / "examples" / "a-weekend-stay"
NIGHTS = ["friday-night", "saturday-night"]


def document(name: str = "the-stay-is-booked") -> dict[str, Any]:
    return json.loads((STAY / f"{name}.json").read_text())


def the_stay(document: dict[str, Any]) -> dict[str, Any]:
    """The BOOKING of the stay, as the FILE writes it."""
    return next(fact for fact in document["facts"] if fact["id"] == "the-stay")["booking"]


def refused(document: dict[str, Any]) -> str:
    with pytest.raises(FileError) as found:
        load(document)
    return str(found.value)


def test_a_booking_gives_a_right_in_each_of_its_options_and_no_other() -> None:
    file = load(document())
    stay = file.booking("friday-night", "alex")
    assert stay is not None and stay.options == tuple(NIGHTS)
    assert file.booking("saturday-night", "alex") is stay
    assert [each.id for night in NIGHTS for each in file.bookings(night)] == ["the-stay"] * 2
    friday = load(document("booked-for-friday-only"))
    assert friday.booking("saturday-night", "alex") is None
    assert checked(friday).answer is Answer.INFEASIBLE


def test_a_cap_counts_what_a_booking_for_several_options_paid_once() -> None:
    """Alex's card may spend 300 dollars, and the stay of two nights paid 300."""
    file = load(document())
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    ((cap, paid, left),) = [(row.cap, row.paid, row.left) for row in found.caps]
    assert (cap, paid, left) == ("alex-card-cap", 3_000_000, 0)
    # The plan uses it for Alex on each night, and relies on it once.
    uses = [(cover.option, cover.by) for cover in found.rights]
    assert uses == [("friday-night", "the-stay"), ("saturday-night", "the-stay")]
    assert found.relies_on.count("the-stay") == 1


def test_a_report_names_every_option_of_a_booking() -> None:
    file = load(document())
    words = report.as_text(file, checked(file)).splitlines()
    assert (
        "  the-stay: a BOOKING for Friday night at the hotel and Saturday night at the hotel"
        " covers Alex; its payment: 300.00 USD, from Alex's card"
    ) in words
    # In the FILE's order of OPTIONs, whatever order the BOOKING names them in.
    turned = document()
    the_stay(turned)["options"] = list(reversed(NIGHTS))
    file = load(turned)
    assert report.as_text(file, checked(file)).splitlines() == words


def test_the_receipt_names_the_booked_night_missing_from_the_plan() -> None:
    file = load(document("arriving-on-saturday"))
    receipt = "  the-stay: 300.00 USD, from Alex's card"
    for trip in (file, file.without("alex-card-cap")):
        found = checked(trip)
        assert [step.option for step in found.itinerary] == ["saturday-night"]
        assert [right.by for right in found.rights] == ["the-stay"]
        words = report.as_text(trip, found).splitlines()
        assert words.count(f"{receipt}; the plan shown leaves out Friday night at the hotel") == 1
        assert words.count("  USD: 300.00 paid") == 1
    both = load(document())
    assert receipt in report.as_text(both, checked(both)).splitlines()


def two_guests() -> dict[str, Any]:
    """Jo uses both nights. Alex joins on Saturday. Both nights went on Alex's card."""
    doc = document()
    doc["persons"].append({"id": "jo", "name": "Jo"})
    the_stay(doc)["covers"] = ["jo", "alex"]
    doc["decisions"][0]["persons"] = ["jo"]
    doc["decisions"][1]["persons"] = ["alex", "jo"]
    return doc


def test_the_receipt_says_which_night_the_other_guest_misses() -> None:
    doc = two_guests()
    receipt = "  the-stay: 300.00 USD, from Alex's card"
    for who in (["alex", "jo"], ["alex"]):
        doc["decisions"][1]["persons"] = who
        file = load(doc)
        found = checked(file)
        assert [step.option for step in found.itinerary] == NIGHTS
        line = f"{receipt}. The plan shows Friday night at the hotel without Alex"
        if who == ["alex"]:
            line += ". The plan shows Saturday night at the hotel without Jo"
        words = report.as_text(file, found).splitlines()
        assert words.count(line + ".") == 1
        assert words.count("  USD: 300.00 paid") == 1


def test_a_stay_can_be_missing_altogether_even_when_the_card_was_charged() -> None:
    stated = document("arriving-on-saturday")
    the_stay(stated)["options"] = list(reversed(NIGHTS))
    file = load(stated).without("lock-saturday")
    found = checked(file)
    assert found.answer is Answer.FEASIBLE and not found.itinerary
    assert (
        "  the-stay: 300.00 USD, from Alex's card; the plan shown leaves out Friday night"
        " at the hotel and Saturday night at the hotel"
    ) in report.as_text(file, found).splitlines()


def test_what_a_booking_charged_is_asked_about_with_its_first_option() -> None:
    """The stay states no payment, and it names Saturday first."""
    stated = document()
    del the_stay(stated)["paid"]
    the_stay(stated)["options"] = list(reversed(NIGHTS))
    file = load(stated)
    assert Unknown("charged", "friday-night", about="the-stay") in unknowns(file)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[need.unknown for need in enough] for enough in found.missing] == [
        [Unknown("charged", "friday-night", about="the-stay")]
    ]


def test_a_booking_names_one_option_at_least_each_once_and_each_of_the_file() -> None:
    none = document()
    the_stay(none)["options"] = []
    assert "fits no known shape" in refused(none)
    twice = document()
    the_stay(twice)["options"] = ["friday-night", "friday-night"]
    assert "fits no known shape" in refused(twice)
    unknown = document()
    the_stay(unknown)["options"] = ["friday-night", "sunday-night"]
    assert "sunday-night is not an OPTION in this FILE" in refused(unknown)
    # One OPTION is still written in a list.
    alone = document()
    the_stay(alone)["option"] = "friday-night"
    del the_stay(alone)["options"]
    assert "fits no known shape" in refused(alone)


def test_the_terms_of_a_booking_for_several_options_name_each_of_them() -> None:
    """Cancelling the stay costs 100 dollars from Wednesday, and the time now is Monday."""
    stated = document()
    free = {"costs": [{"amount": "0.00", "currency": "USD"}]}
    wednesday = "2027-05-12T00:00:00-05:00[America/Chicago]"
    costly = {"from": wednesday, "costs": [{"amount": "100.00", "currency": "USD"}]}
    the_stay(stated)["cancelling"] = [free, costly]
    stated["facts"].append(
        {"id": "monday", "now": "2027-05-10T09:00:00-05:00[America/Chicago]", "at": FOUND}
    )
    file: File = load(stated)
    found = answers.check(file)
    deadlines = json.loads(json.dumps(report.as_json(file, found)))["deadlines"]
    assert [each["options"] for each in deadlines] == [NIGHTS]
    words = report.as_text(file, found)
    both = "Friday night at the hotel and Saturday night at the hotel"
    assert f"the-stay, the BOOKING for {both}" in words
