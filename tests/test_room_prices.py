"""One remaining room for two at successive rates, alongside a booking already paid."""

import json
from pathlib import Path
from typing import Any, cast

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import load
from tests.test_changes import STORY

ROOM = STORY / "room"


def test_each_price_is_for_the_same_two_places(tmp_path: Path) -> None:
    original = (ROOM / "trip.json").read_bytes()
    trip = tmp_path / "trip.json"
    trip.write_bytes(original)
    for hour, name in (("09", "quote"), ("12", "noon")):
        preview = json.loads(review(trip, ROOM / f"{name}.json", None, True))
        assert trip.read_bytes() == original
        assert preview["before"]["ways_left"]["rights"][0]["places"] == 0
        after = preview["after"]
        assert after["caps"][0]["left"] == "40.00"
        assert after["now"]["at"].startswith(f"2027-05-12T{hour}:00")
        (rights,) = after["ways_left"]["rights"]
        assert rights["places"] == 2 and rights["booked"] == ["alex", "sam"]


def test_a_single_quote_cannot_accommodate_a_third_guest() -> None:
    # A separate inquiry with no booking yet and enough money to buy two rooms.
    for name, price in (("quote", "90.00"), ("noon", "110.00")):
        for guests in (["alex", "sam"], ["alex", "sam", "jo"]):
            doc = json.loads((ROOM / "trip.json").read_bytes())
            doc["persons"].append({"id": "jo", "name": "Jo"})
            doc["budgets"][0]["persons"] = guests
            stay, limit = doc["decisions"]
            stay["persons"] = guests
            limit["spend_at_most"]["amount"] = "300.00"
            facts = [row for row in doc["facts"] if "option" in row]
            clock = "2027-05-12T09:00:00-05:00[America/Chicago]"
            facts.append({"id": "today", "now": clock, "at": clock})
            facts.extend(json.loads((ROOM / f"{name}.json").read_bytes())["facts"])
            offer = facts[-1]
            facts.append(
                {
                    "id": "last",
                    "complete": {"rights_to": "night", "offers": [offer["id"]]},
                    "at": offer["at"],
                }
            )
            doc["facts"] = facts
            file = load(doc)
            result = report.as_json(file, compiler.check(file))
            assert result == report.as_json(file, answers.check(file))
            if len(guests) == 2:
                assert result["answer"] == "FEASIBLE"
                (purchase,) = cast(list[dict[str, Any]], result["to_buy"])
                assert purchase["price"]["amount"] == price
            else:
                assert result["answer"] == "INFEASIBLE"


def test_both_wait_or_one_pays_before_the_announcement(tmp_path: Path) -> None:
    original = (ROOM / "singles.json").read_bytes()
    trip = tmp_path / "trip.json"
    trip.write_bytes(original)
    for name in ("wait", "one-paid"):
        proposal = ROOM / f"{name}.json"
        result = json.loads(review(trip, proposal, None, True))
        assert not result["written"] and trip.read_bytes() == original
        assert result["before"]["caps"][0]["to_buy"] == "180.00"
        after = result["after"]
        doc = json.loads(original)
        doc["facts"].extend(json.loads(proposal.read_bytes())["facts"])
        file = load(doc)
        assert after == report.as_json(file, answers.check(file))
        assert after["now"]["fact"] == "announcement"

        if name == "wait":
            assert after["answer"] == "UNDETERMINED"
            assert [case[0]["person"] for case in after["missing"]] == ["jo", "lee"]
            for case, plan in zip(after["missing"], after["plans"], strict=True):
                (needed,) = case
                (place,) = plan["buys"]
                assert needed["what"] == "another right"
                assert {needed["person"], place["person"]} == {"jo", "lee"}
                assert place["offer"] == "desk"
                assert plan["caps"][0]["left"] == "90.00"
        else:
            assert after["answer"] == "FEASIBLE"
            assert "early" in after["verify"]
            (buy,) = after["to_buy"]
            assert buy["persons"] == ["lee"] and buy["offer"] == "desk"
            (cap,) = after["caps"]
            assert (cap["paid"], cap["to_buy"], cap["left"]) == ("90.00", "110.00", "0.00")


def test_two_places_still_have_to_fit_the_budget() -> None:
    doc = json.loads((ROOM / "singles.json").read_bytes())
    doc["facts"].extend(json.loads((ROOM / "wait.json").read_bytes())["facts"])
    desk = next(fact for fact in doc["facts"] if fact["id"] == "desk")
    desk["offer"]["places"] = 2
    for amount, expected in (
        ("200.00", "UNDETERMINED"),
        ("219.99", "UNDETERMINED"),
        ("220.00", "FEASIBLE"),
    ):
        doc["decisions"][1]["spend_at_most"]["amount"] = amount
        file = load(doc)
        result = report.as_json(file, compiler.check(file))
        assert result == report.as_json(file, answers.check(file))
        assert result["answer"] == expected
