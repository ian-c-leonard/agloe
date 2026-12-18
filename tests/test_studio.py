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
