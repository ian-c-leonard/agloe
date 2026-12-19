"""The new price can expire while the old room still costs little to cancel."""

import json
from decimal import Decimal

from agloe.changes import review
from tests.test_changes import STORY


def test_a_cheaper_quote_leaves_the_paid_room_and_adds_an_earlier_deadline() -> None:
    room = STORY / "room"
    shown = json.loads(review(room / "trip.json", room / "quote.json", None, True))
    assert not shown["written"] and not shown["impact"]["superseded"]
    before, after = shown["before"], shown["after"]
    for report in (before, after):
        assert report["answer"] == "FEASIBLE"
        (stay,) = report["itinerary"]
        assert stay["rights"] == {"alex": "room", "sam": "room"}
        (note,) = [row for row in report["sources"] if row["fact"] == "today"]
        assert "We have $40 left to spend. Both of us must agree" in note["text"]
        (cap,) = report["caps"]
        assert (cap["budget"], cap["currency"], cap["limit"]) == ("fund", "USD", "160.00")
        assert (cap["paid"], cap["to_pay"], cap["to_buy"]) == ("120.00", "0.00", "0.00")
        assert cap["left"] == "40.00"

    expiry, rise = after["deadlines"]
    assert before["deadlines"] == [rise]
    assert expiry["kind"] == "expiry" and expiry["offer"] == "quote"
    assert expiry["places"] == 1 and expiry["holds"] == 2
    assert expiry["at"] == "2027-05-12T12:00:00-05:00[America/Chicago]"
    assert expiry["price"] == {"amount": "90.00", "currency": "USD"}
    assert rise["booking"] == "room" and rise["kind"] == "cancelling"
    assert rise["at"] == "2027-05-12T18:00:00-05:00[America/Chicago]"
    assert rise["from_then"] == [{"amount": "120.00", "currency": "USD"}]
    (cost,) = after["cancelling_now"][0]["costs"]
    assert cost == {"amount": "20.00", "currency": "USD"}

    # The travelers confirm the amount left under the cap is also the cash on hand.
    price = Decimal(expiry["price"]["amount"])
    assert price - Decimal(after["caps"][0]["left"]) == 50
    # Only if the hotel returns everything except its fee.
    assert price + Decimal(cost["amount"]) == 110

    # Even if the travelers can carry both charges and secure the quoted price,
    # a late cancellation can put the final cost above their original limit.
    raised = json.loads(review(room / "trip.json", room / "limit.json", None, True))
    ceiling = Decimal(raised["after"]["caps"][0]["limit"])
    original = Decimal(raised["before"]["caps"][0]["limit"])
    later = Decimal(rise["from_then"][0]["amount"])
    assert price + later == ceiling == original + 50
    story = (room / "README.md").read_text()
    for when, fee in [("Before 6 pm", Decimal(cost["amount"])), ("At 6 pm", later)]:
        assert f"| {when} | ${price:.0f} | ${fee:.0f} | ${price + fee:.0f} |" in story
