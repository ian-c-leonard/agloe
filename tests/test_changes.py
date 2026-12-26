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


def test_the_time_left_for_the_cab_depends_on_what_else_is_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The walkthrough compares a missing duration with a set of missing facts."""
    trip = json.loads(FLIGHT.with_name("depends-on-the-cab.json").read_bytes())
    # A stale name does not supply a start time. The flight-time FACT still says 5 pm.
    flight = next(option for option in trip["options"] if option["id"] == "flight")
    flight["name"] = "6 pm flight"
    path = tmp_path / "trip.json"
    proposal = tmp_path / "proposal.json"
    unknown = {"cab-time", "cab-is-walk-up"}
    facts = trip["facts"]
    trip["facts"] = [fact for fact in facts if fact["id"] not in unknown]
    path.write_text(json.dumps(trip))
    assert main(["check", str(path), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["answer"] == "UNDETERMINED"
    (group,) = report["missing"]
    assert {fact["what"] for fact in group} == {"start", "duration", "needs no right"}
    assert all(fact["option"] == "cab" and fact["at_most"] is None for fact in group)

    for minutes, answer, closed in (
        (44, "FEASIBLE", True),
        (45, "FEASIBLE", True),
        (46, "INFEASIBLE", True),
        (46, "UNDETERMINED", False),
    ):
        trip["facts"] = [fact for fact in facts if closed or fact["id"] != "ways-to-ohare"]
        original = json.dumps(trip)
        path.write_text(original)
        ride = {
            "id": "ride",
            "option": "cab",
            "duration": f"PT{minutes}M",
            "at": "2027-05-09T12:00:00-05:00[America/Chicago]",
            "source": {"evidence": "assumed", "text": "Practice journey including walks and waits"},
        }
        proposal.write_text(json.dumps({"facts": [ride]}))
        assert main(["preview", str(path), str(proposal), "--json"]) == 0
        preview = json.loads(capsys.readouterr().out)
        assert preview["before"]["answer"] == "UNDETERMINED"
        if closed:
            assert preview["before"]["missing"][0][0]["at_most"] == "PT45M"
        assert preview["after"]["answer"] == answer
        assert not preview["written"] and path.read_text() == original
