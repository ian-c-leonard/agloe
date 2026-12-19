"""The same answer for two people can depend on a guess or on the studio's reply."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.cli import main
from agloe.file import load

STUDIO = Path(__file__).parents[1] / "docs" / "walkthrough" / "studio"


@pytest.mark.parametrize(
    "name,access,evidence",
    [("suppose", "try-both", "assumed"), ("reply", "walk-in", "confirmed")],
)
def test_check_who_the_studio_confirmed(
    name: str, access: str, evidence: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = STUDIO / "trip.json"
    proposal = STUDIO / f"{name}.json"
    original = path.read_bytes()
    assert main(["preview", str(path), str(proposal), "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert path.read_bytes() == original and not shown["written"]
    assert shown["before"]["answer"] == "UNDETERMINED"

    document = json.loads(original)
    document["facts"].extend(json.loads(proposal.read_bytes())["facts"])
    file = load(document)
    found = answers.check(file)
    assert compiler.check(file) == found
    after = report.as_json(file, found)
    assert shown["after"] == after
    assert after["answer"] == "FEASIBLE"
    assert found.itinerary[0].persons == ("sam", "jo")
    assert access in found.relies_on
    assert after.get("verify", []) == ([access] if evidence == "assumed" else [])
    source = next(row for row in shown["after"]["sources"] if row["fact"] == access)
    assert source["evidence"] == evidence


@pytest.mark.parametrize(
    "time,answer", [(None, "FEASIBLE"), ("11:59", "FEASIBLE"), ("12:00", "UNDETERMINED")]
)
def test_a_free_place_can_still_need_registering(
    time: str | None, answer: str, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = STUDIO / "trip.json"
    original = path.read_bytes()
    recorded = json.loads(original)
    extra = json.loads((STUDIO / "register.json").read_bytes())
    reading = extra["facts"][0]
    if time is not None:
        at = f"2027-05-14T{time}:00-05:00[America/Chicago]"
        clock = {"text": "Sam checks the time on Friday.", "evidence": "confirmed"}
        reading = {"id": "friday", "at": at, "now": at, "source": clock}
        extra["facts"].append(reading)
    proposal = tmp_path / "friday.json"
    proposal.write_text(json.dumps(extra))
    assert main(["preview", str(path), str(proposal), "--json"]) == 0
    seen = json.loads(capsys.readouterr().out)
    assert path.read_bytes() == original and not seen["written"]
    recorded["facts"].extend(extra["facts"])
    file = load(recorded)
    found = answers.check(file)
    assert compiler.check(file) == found
    after = seen["after"]
    assert report.as_json(file, found) == after
    assert seen["before"]["answer"] == "UNDETERMINED"
    assert after["now"] == {"fact": reading["id"], "at": reading["now"]}
    assert after["answer"] == answer
    assert [f["booking"]["covers"] for f in recorded["facts"] if "booking" in f] == [["sam"]]
    if answer == "FEASIBLE":
        assert after["itinerary"][0]["rights"] == {"sam": "sam-registered", "jo": "last-place"}
        assert after["deadlines"][0]["offer"] == "last-place"
        assert after["deadlines"][0]["price"] == {"amount": "0", "currency": "USD"}
        assert after["deadlines"][0]["at"].startswith("2027-05-14T12:00:00")


def test_a_free_registration_and_a_non_refundable_one(capsys: pytest.CaptureFixture[str]) -> None:
    path = STUDIO / "trip.json"
    proposal = STUDIO / "receipts.json"
    assert main(["preview", str(path), str(proposal), "--json"]) == 0
    after = json.loads(capsys.readouterr().out)["after"]
    trip = json.loads(path.read_bytes())
    receipts = json.loads(proposal.read_bytes())["facts"]
    trip["facts"].extend(receipts)
    file = load(trip)
    found = answers.check(file)
    assert compiler.check(file) == found
    assert after == report.as_json(file, found)
    assert after["itinerary"][0]["rights"] == {"sam": "sam-place", "jo": "jo-place"}
    assert after["money"]["not_stated"] == []
    assert [(row["booking"], row["amount"]) for row in after["money"]["paid"]] == [
        ("sam-place", "0"),
        ("jo-place", "12.00"),
    ]
    assert "non-refundable" in receipts[2]["source"]["text"]
    assert after["no_terms_for_cancelling"] == ["sam-place", "jo-place"]
    assert "cancelling_now" not in after

    del receipts[1]["booking"]["paid"]
    file = load(trip)
    found = answers.check(file)
    assert compiler.check(file) == found
    money = report.as_json(file, found)["money"]
    assert isinstance(money, dict) and money["not_stated"] == ["sam-place"]
