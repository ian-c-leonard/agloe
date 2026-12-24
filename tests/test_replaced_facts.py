"""A FACT can name the FACTs that it replaces, whatever they are about, as "A FACT can also name
the FACTs that it replaces" says. It outranks each of them, and the FILE is read as if each had
never been stated."""

import json
from typing import Any, cast

import pytest

from agloe import report
from agloe.file import FileError, load, read
from tests.stories import EXAMPLES
from tests.test_times_of_day import checked

TICKET = EXAMPLES / "a-ticket"
EMAIL = "2027-05-06T14:00:00-05:00[America/Chicago]"


def refused(document: dict[str, Any]) -> str:
    with pytest.raises(FileError) as found:
        load(document)
    return str(found.value)


def price_goes_up() -> dict[str, Any]:
    document: dict[str, Any] = json.loads((TICKET / "the-price-goes-up.json").read_text())
    return document


def fact(document: dict[str, Any], id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(each for each in document["facts"] if each["id"] == id)
    return found


def test_an_offer_that_the_seller_restates_is_read_as_never_stated() -> None:
    """The seller's email restates the OFFER at 40.00 USD a place. Sam buys from the OFFER of
    the email, and the report lists the first OFFER as one that the email replaces."""
    up = read(TICKET / "the-price-goes-up.json")
    assert [each.id for each in up.facts if each.id.startswith("skydeck-tickets")] == [
        "skydeck-tickets-by-email"
    ]
    found = checked(up)
    text = report.as_text(up, found)
    assert (
        "    ! Sam still has to buy a right to this, from skydeck-tickets-by-email, for 40.00 USD"
        " from the trip money."
    ) in text
    assert text.endswith(
        "  skydeck-tickets, found out at 9:04 am (UTC-5) on Sunday 2 May 2027: an OFFER has 2"
        " places for Skydeck visit that can still be bought, for 32.00 USD each."
        " skydeck-tickets-by-email, found out at 2:00 pm (UTC-5) on Thursday 6 May 2027,"
        " replaces it.\n"
    )
    said = cast("dict[str, Any]", report.as_json(up, found))
    assert said["outranked"] == [
        {
            "fact": "skydeck-tickets",
            "by": "skydeck-tickets-by-email",
            "replaced_by": ["skydeck-tickets-by-email"],
        }
    ]


def test_a_fact_that_the_replaced_one_outranked_holds_again() -> None:
    """A FACT found out on Monday says that the Skydeck visit takes 2 h, and outranks the one of
    Sunday. It was about the gallery talk: a FACT about the talk replaces it. The visit takes
    1 h 30 min again, and the talk takes 2 h."""
    document = price_goes_up()
    monday = "2027-05-03T09:00:00-05:00[America/Chicago]"
    document["facts"] += [
        {"id": "skydeck-guess", "option": "skydeck", "duration": "PT2H", "at": monday},
        {
            "id": "talk-length-2",
            "option": "gallery-talk",
            "duration": "PT2H",
            "replaces": ["skydeck-guess"],
            "at": monday,
        },
    ]
    file = load(document)
    outranked = {each.fact.id: (each.by, each.replaced_by) for each in file.outranked}
    assert outranked["skydeck-guess"] == ("talk-length-2", ("talk-length-2",))
    assert outranked["talk-length"] == ("talk-length-2", ())
    assert "skydeck-length" not in outranked
    assert {each.id for each in file.facts} >= {"skydeck-length", "talk-length-2"}


def test_a_fact_replaces_only_facts_of_the_file_found_out_no_later_than_it() -> None:
    document = price_goes_up()
    email = fact(document, "skydeck-tickets-by-email")
    email["replaces"] = ["skydeck-tickets-by-email"]
    assert "a FACT does not replace itself" in refused(document)
    email["replaces"] = ["skydeck-ticket"]
    assert "skydeck-ticket is not a FACT in this FILE" in refused(document)
    email["replaces"] = ["skydeck-tickets"]
    fact(document, "skydeck-tickets")["at"] = "2027-05-07T09:00:00-05:00[America/Chicago]"
    message = refused(document)
    assert "skydeck-tickets was found out after this FACT" in message
    assert "skydeck-tickets at 2027-05-07T09:00:00-05:00[America/Chicago]" in message
    assert f"skydeck-tickets-by-email at {EMAIL}" in message


@pytest.mark.parametrize(
    ("original", "correction"),
    [
        (
            "2027-05-07T09:00:00-05:00[America/Chicago]",
            "2027-02-30T09:00:00-06:00[America/Chicago]",
        ),
        ("1969-02-30T10:00:00+00:00[UTC]", "1969-05-07T09:00:00+00:00[UTC]"),
    ],
)
def test_an_invalid_time_cannot_tell_which_fact_came_first(original: str, correction: str) -> None:
    document = price_goes_up()
    fact(document, "skydeck-tickets")["at"] = original
    fact(document, "skydeck-tickets-by-email")["at"] = correction
    message = refused(document)
    assert "not a real date and time" in message
    assert "was found out after" not in message


def test_replacement_compares_instants_even_on_different_clocks() -> None:
    document = price_goes_up()
    fact(document, "skydeck-tickets")["at"] = "2027-05-06T19:00:00+00:00[UTC]"
    assert fact(document, "skydeck-tickets-by-email")["at"] == EMAIL
    load(document)
    fact(document, "skydeck-tickets")["at"] = "2027-05-06T19:00:01+00:00[UTC]"
    assert "skydeck-tickets was found out after this FACT" in refused(document)


def test_two_facts_that_replace_each_other_are_refused() -> None:
    """Found out at one instant, each says it replaces the other: none of them would stand."""
    document = price_goes_up()
    first = fact(document, "skydeck-tickets")
    first["at"] = EMAIL
    first["replaces"] = ["skydeck-tickets-by-email"]
    assert "replaces a FACT that replaces it" in refused(document)


def test_a_complete_set_of_rights_names_no_offer_that_another_replaces() -> None:
    """A set that lists the OFFERs still open names the one of the email, and outranks a set
    that named the first."""
    document = price_goes_up()
    sunday = fact(document, "skydeck-tickets")["at"]
    document["facts"].append(
        {"id": "no-other", "complete": {"rights_to": "skydeck", "offers": ["skydeck-tickets"]}}
        | {"at": sunday}
    )
    assert "skydeck-tickets-by-email replaces skydeck-tickets" in refused(document)
    document["facts"].append(
        {
            "id": "no-other-by-email",
            "complete": {"rights_to": "skydeck", "offers": ["skydeck-tickets-by-email"]},
            "at": EMAIL,
        }
    )
    file = load(document)
    outranked = {each.fact.id: (each.by, each.replaced_by) for each in file.outranked}
    assert outranked["no-other"] == ("no-other-by-email", ())
    assert checked(file).answer.value == "FEASIBLE"


def test_each_fact_that_replaces_one_is_named() -> None:
    """The seller's second email restates the offer too. The report names both emails."""
    document = price_goes_up()
    document["facts"].append(
        fact(document, "skydeck-tickets-by-email")
        | {"id": "skydeck-tickets-again", "at": "2027-05-07T10:00:00-05:00[America/Chicago]"}
    )
    up = load(document)
    found = checked(up)
    text = report.as_text(up, found)
    assert text.endswith(
        " skydeck-tickets-by-email, found out at 2:00 pm (UTC-5) on Thursday 6 May 2027, and"
        " skydeck-tickets-again, found out at 10:00 am (UTC-5) on Friday 7 May 2027, replace"
        " it.\n"
    )
    said = cast("dict[str, Any]", report.as_json(up, found))
    assert said["outranked"][0]["replaced_by"] == [
        "skydeck-tickets-by-email",
        "skydeck-tickets-again",
    ]
