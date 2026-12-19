"""The two cutoffs apply at different hours, even when neither traveler acts."""

import json
from decimal import Decimal
from typing import Any
from xml.etree import ElementTree

import pytest

from agloe import answers, compiler, report
from agloe.file import load
from tests.stories import EXAMPLES
from tests.test_changes import STORY

ROOM = STORY / "room"


def at(hour: str, evidence: str = "confirmed") -> dict[str, Any]:
    trip = json.loads((ROOM / "trip.json").read_text())
    trip["facts"].extend(json.loads((ROOM / "quote.json").read_text())["facts"])
    if hour != "09:00":
        clock = f"2027-05-12T{hour}:00-05:00[America/Chicago]"
        trip["facts"].append(
            {
                "id": "later",
                "now": clock,
                "at": clock,
                "source": {"evidence": evidence, "text": "Alex checks the time"},
            }
        )
    file = load(trip)
    checked = answers.check(file)
    assert checked == compiler.check(file)
    return report.as_json(file, checked)


def test_an_estimate_does_not_displace_the_confirmed_clock() -> None:
    shown = at("18:00", "estimated")
    assert shown["now"]["fact"] == "today"
    assert shown["outranked"][0]["fact"] == "later"
    assert len(shown["deadlines"]) == 2


@pytest.mark.parametrize(
    ("clock", "panel", "kinds"),
    [
        ("09:00", "9 am", ["expiry", "cancelling"]),
        ("11:59", "9 am", ["expiry", "cancelling"]),
        ("12:00", "Noon", ["cancelling"]),
        ("17:59", "Noon", ["cancelling"]),
        ("18:00", "6 pm", []),
    ],
)
def test_the_room_at_each_hour(clock: str, panel: str, kinds: list[str]) -> None:
    checked = at(clock)
    assert checked["now"]["at"][11:16] == clock
    assert checked["answer"] == "FEASIBLE"
    assert checked["itinerary"][0]["rights"] == {"alex": "room", "sam": "room"}
    (cap,) = checked["caps"]
    assert (cap["paid"], cap["left"], cap["to_pay"]) == ("120.00", "40.00", "0.00")
    deadlines = checked.get("deadlines", [])
    assert [d["kind"] for d in deadlines] == kinds
    price = "Expired"
    if "expiry" in kinds:
        assert deadlines[0]["price"]["currency"] == "USD"
        price = f"${Decimal(deadlines[0]['price']['amount']):.0f}"
    fee = checked["cancelling_now"][0]["costs"][0]
    assert fee["currency"] == "USD"
    cost = f"${Decimal(fee['amount']):.0f}"
    assert f"| {panel} | {price} | {cost} |" in (ROOM / "README.md").read_text()
    page = (EXAMPLES.parent / "pages/file/index.html").read_text()
    slip = page.split('<figure class="receipt"', 1)[1].split("</figure>", 1)[0]
    table = ElementTree.fromstring("<dl>" + slip.split("<dl>", 1)[1].split("</dl>")[0] + "</dl>")
    assert [row.findtext("dt") for row in table] == ["9 am", "Noon", "6 pm"]
    (row,) = [r for r in table if r.findtext("dt") == panel]
    assert [cell.text for cell in row.findall("dd/b")] == [price, cost]
