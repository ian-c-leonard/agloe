"""The couple can buy both pairs, then attend only one event."""

import json
from pathlib import Path

import pytest

from agloe.cli import main
from tests.stories import EXAMPLES

STARS = EXAMPLES.parent / "docs" / "walkthrough" / "stars"


def test_the_price_of_waiting_for_the_forecast(capsys: pytest.CaptureFixture[str]) -> None:
    trip, wait = STARS / "trip.json", STARS / "wait.json"
    original = trip.read_bytes()
    args = ["preview", str(trip), str(wait), "--json"]
    for visit in ("roof", "dome", "both"):
        args += ["--variant", (STARS / f"{visit}.json").read_text()]
    assert main(args) == 0
    shown = json.loads(capsys.readouterr().out)
    assert not shown["written"] and trip.read_bytes() == original
    for fact in json.loads(wait.read_bytes())["facts"]:
        assert fact["source"]["evidence"] == "assumed"

    before, after = shown["before"], shown["after"]
    sale, refund = before["deadlines"]
    assert sale["offer"] == "show" and sale["at"] == "2027-05-12T16:30:00-05:00[America/Chicago]"
    assert refund["booking"] == "pair"
    assert refund["at"] == "2027-05-12T17:00:00-05:00[America/Chicago]"
    assert before["cancelling_now"][0]["costs"] == []
    assert after["now"]["at"] == "2027-05-13T09:00:00-05:00[America/Chicago]"
    assert after["deadlines"] == []
    assert [r["costs"] for r in after["cancelling_now"]] == [
        [{"amount": cost, "currency": "USD"}] for cost in ("44", "16")
    ]
    for report, paid, right in [(before, "44", "show"), (after, "60", "backup")]:
        roof, dome, both = [v["report"] for v in report["variants"]]
        assert both["answer"] == "INFEASIBLE"
        for case, option, ticket in [(roof, "roof", "pair"), (dome, "dome", right)]:
            assert case["answer"] == "FEASIBLE"
            (step,) = case["itinerary"]
            assert step["option"] == option and step["rights"] == {"alex": ticket, "sam": ticket}
            (cap,) = case["caps"]
            assert cap["paid"] == paid
            assert cap["to_buy"] == ("16" if ticket == "show" else "0")
            assert cap["left"] == ("18" if option == "roof" and paid == "44" else "2")


@pytest.mark.parametrize(("limit", "answer"), [("59", "INFEASIBLE"), ("60", "FEASIBLE")])
def test_the_limit_applies_while_both_pairs_are_held(
    limit: str, answer: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trial = json.loads((STARS / "trip.json").read_bytes())
    trial["decisions"][0]["spend_at_most"]["amount"] = limit
    trial["facts"].extend(json.loads((STARS / "wait.json").read_bytes())["facts"])
    path = tmp_path / "practice.json"
    path.write_text(json.dumps(trial))
    assert main(["check", str(path), "--json"]) == (0 if answer == "FEASIBLE" else 1)
    assert json.loads(capsys.readouterr().out)["answer"] == answer
