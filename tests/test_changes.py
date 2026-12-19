"""An agent checks a proposal against the actual FILE before anyone approves a write."""

import json
from pathlib import Path

import pytest

from agloe.cli import main
from tests.stories import EXAMPLES

STORY = EXAMPLES.parent / "docs" / "walkthrough"
FLIGHT = EXAMPLES / "flight-home" / "works.json"


def test_the_earlier_flight_changes_the_question_before_it_changes_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "trip.json"
    original = FLIGHT.read_bytes().replace(b"\n", b"\r\n")
    path.write_bytes(original)
    change = tmp_path / "proposal.json"
    change.write_bytes((STORY / "earlier.json").read_bytes())
    inputs = [str(path), str(change), "--json"]
    assert main(["preview", *inputs]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert path.read_bytes() == original and not shown["written"]
    assert shown["before"]["answer"] == "FEASIBLE"
    assert shown["after"]["answer"] == "UNDETERMINED"
    assert shown["after"]["missing"][0][0]["at_most"] == "PT45M"
    assert shown["after"]["outranked"][0]["fact"] == "flight-time"
    assert shown["proposal"] == json.loads(change.read_bytes())
    assert main(["preview", *inputs[:-1]]) == 0
    words = capsys.readouterr().out
    assert all(
        each in words
        for each in ("FEASIBLE", "UNDETERMINED", "Airline notice", "flight-time", shown["expect"])
    )
    assert "Be at O'Hare by 4:15 pm." in words
    assert "bag-drop: people must be at O'Hare 45 min before Flight home starts" in words
    apply = ["apply", *inputs, "--expect", shown["expect"]]
    change.write_bytes(change.read_bytes() + b" ")
    assert main(apply) == 2
    assert json.loads(capsys.readouterr().out)["refused"]
    assert path.read_bytes() == original
    change.write_bytes((STORY / "earlier.json").read_bytes())
    path.write_bytes(original + b" ")
    assert main(apply) == 2
    assert path.read_bytes() == original + b" "
    capsys.readouterr()
    path.write_bytes(original)
    assert main(apply) == 0
    assert json.loads(capsys.readouterr().out) == {**shown, "written": True}
    expected = json.loads(original)
    expected["facts"] += shown["proposal"]["facts"]
    assert json.loads(path.read_bytes()) == expected
    assert path.read_bytes().endswith(original[original.index(b'"decisions"') :])
    assert main(apply) == 2
    assert json.loads(path.read_bytes()) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "{}",
        '{"facts":[]}',
        '{"facts":[{}]}',
        '{"fake":[{"id":"fake"}]}',
        '{"facts":[],"facts":[{}]}',
        '{"facts":[{"id":"flight-time","id":"other"}]}',
        '{"facts":true}',
        '{"facts":[NaN]}',
    ],
)
def test_an_invalid_proposal_never_changes_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(FLIGHT.read_bytes())
    change = tmp_path / "proposal.json"
    change.write_text(bad)
    assert main(["preview", str(path), str(change), "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["refused"]
    assert path.read_bytes() == FLIGHT.read_bytes()


def test_one_proposal_can_add_a_place_an_option_and_a_budget(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(FLIGHT.read_bytes())
    change = tmp_path / "proposal.json"
    extra = {
        "places": [{"id": "pier", "name": "The pier [north]"}],
        "options": [{"id": "walk", "name": "Walk", "place": "pier"}],
        "budgets": [{"id": "cash", "name": "Cash", "persons": ["sam"], "currencies": ["USD"]}],
    }
    change.write_text(json.dumps(extra))
    inputs = [str(path), str(change), "--json"]
    assert main(["preview", *inputs]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert main(["apply", *inputs, "--expect", shown["expect"]]) == 0
    expected = json.loads(FLIGHT.read_bytes())
    for key, records in extra.items():
        expected.setdefault(key, []).extend(records)
    assert expected == json.loads(path.read_bytes())
