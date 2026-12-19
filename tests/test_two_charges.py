"""One night with two receipts. Only the travelers know the balance in their account."""

import json
import re
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import load
from tests.stories import EXAMPLES
from tests.test_room_clock import ROOM


@pytest.mark.parametrize("higher", [False, True])
def test_both_payments_count_even_for_one_night(tmp_path: Path, higher: bool) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes((ROOM / "trip.json").read_bytes())
    if higher:
        proposal = ROOM / "limit.json"
        limit = json.loads(review(trip, proposal, None, True))
        review(trip, proposal, limit["expect"], True)
    before = trip.read_bytes()
    preview = json.loads(review(trip, ROOM / "second.json", None, True))
    assert trip.read_bytes() == before
    doc = json.loads(before)
    doc["facts"].extend(json.loads((ROOM / "second.json").read_bytes())["facts"])
    file = load(doc)
    checked = answers.check(file)
    assert checked == compiler.check(file)
    after = preview["after"]
    assert after == report.as_json(file, checked)
    assert after["now"]["fact"] == "clock"
    (deadline,) = after["deadlines"]
    assert deadline["booking"] == "room" and deadline["at"][11:16] == "18:00"
    assert deadline["stake"] == [{"amount": "100.00", "currency": "USD"}]
    (paid,) = preview["impact"]["after"]["known_money"]
    assert paid["currency"] == "USD" and paid["paid"] == "210.00"
    if higher:
        assert after["answer"] == "FEASIBLE"
        assert after["caps"][0]["left"] == "0.00"
        assert [p["booking"] for p in after["money"]["paid"]] == ["room", "second"]
    else:
        assert after["answer"] == "INFEASIBLE"
        assert set(after["conflict"]) == {"room", "second", "limit"}


def test_money_to_spend_and_room_under_the_limit_are_independent() -> None:
    page = (EXAMPLES.parent / "pages/file/index.html").read_text()
    body = re.search(r'<figure class="till".*?</figure>', page, re.S)
    assert body is not None
    figure = ElementTree.fromstring(re.sub(r"<input [^>]+>", "", body[0]))
    trip = EXAMPLES.parent / figure.attrib["data-file"]
    second = EXAMPLES.parent / figure.attrib["data-change"]
    assert (trip, second) == (ROOM / "trip.json", ROOM / "second.json")
    quote = json.loads(review(trip, ROOM / "quote.json", None, True))["after"]
    price = Decimal(quote["deadlines"][0]["price"]["amount"])
    (note,) = [s for s in quote["sources"] if s["fact"] == "today"]
    assert "We have $40 left to spend" in note["text"]
    assert price == Decimal(
        json.loads(second.read_text())["facts"][0]["booking"]["paid"][0]["amount"]
    )
    assert figure.findtext("figcaption") == f"${price:.0f} offer \N{MIDDLE DOT} Pay before noon"
    ceiling = json.loads(review(trip, ROOM / "limit.json", None, True))
    story = (ROOM / "charges.md").read_text()
    for side in ("before", "after"):
        (cap,) = ceiling[side]["caps"]
        limit, left = int(Decimal(cap["limit"])), int(Decimal(cap["left"]))
        assert figure.findtext(f".//b[@data-limit='{limit}']") == f"${left}"
        for cash in (40, 90):
            assert figure.findtext(f".//b[@data-fund='{cash}']") == f"${cash}"
            row = figure.find(f".//p[@data-limit='{limit}'][@data-fund='{cash}']")
            assert row is not None
            stops, advice = {
                (True, True): ("Both the limit and the cash", "They are $50 short."),
                (False, True): ("The cash", "Still $50 short."),
                (True, False): ("The limit", "Over the limit by $50."),
                (False, False): ("Neither amount", "They can cover both charges."),
            }[left < price, cash < price]
            assert row.findtext("strong") == advice
            assert f"| ${limit} | ${left} | ${cash} | {stops} |" in story
