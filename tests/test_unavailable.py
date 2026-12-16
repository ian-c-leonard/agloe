"""An operator can cancel a service without changing what the travelers decided or paid."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import FileError, load
from agloe.measures import ways_left
from tests.stories import flight_home
from tests.test_first_still_possible import document
from tests.test_weekend import WEEKEND


def test_a_cancelled_train_keeps_the_payment_and_conflicts_with_the_lock(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((WEEKEND / "trip.json").read_bytes())
    for step in ("arrival", "later"):
        change = WEEKEND / f"{step}.json"
        shown = json.loads(review(path, change, None, True))
        review(path, change, shown["expect"], True)
    before = path.read_bytes()
    change = WEEKEND / "cancelled.json"
    preview = json.loads(review(path, change, None, True))
    assert path.read_bytes() == before
    assert preview["before"]["answer"] == "FEASIBLE"
    assert preview["after"]["answer"] == "INFEASIBLE"
    assert preview["after"]["unavailable"] == ["out"]
    assert preview["after"]["reconcile"] == ["tickets"]
    assert preview["after"]["commitments"][0]["paid"] == "160.00"
    assert set(preview["after"]["conflict"]) == {"train-cancelled", "lock-out"}
    assert preview["impact"]["after"]["known_money"][0]["paid"] == "160.00"
    review(path, change, preview["expect"], True)
    doc = json.loads(path.read_bytes())
    assert doc["decisions"] == json.loads(before)["decisions"]
    assert doc["facts"][:-1] == json.loads(before)["facts"]
    file = load(doc)
    words = report.as_text(file, compiler.check(file))
    assert "UNAVAILABLE" in words and "tickets" in words and "160.00" in words


def test_the_report_names_the_notice_and_a_reinstatement_obeys_the_evidence() -> None:
    doc = flight_home()
    notice = dict(json.loads((WEEKEND / "cancelled.json").read_bytes())["facts"][0])
    notice.update(
        id="cancelled", option="flight", source={"text": "Airline", "evidence": "confirmed"}
    )
    doc["facts"].append(notice)
    file = load(doc)
    found = answers.check(file)
    assert found == compiler.check(file)
    assert found.answer.value == "INFEASIBLE"
    assert set(found.conflict) == {"cancelled", "lock-flight"}
    ways = ways_left(file)
    route = next(row for row in ways.travel if row.destination == "home")
    assert not route.options
    tickets = next(row for row in ways.rights if row.option == "flight")
    assert tickets.booked == ("alex", "sam")
    restored = {
        **notice,
        "id": "restored",
        "unavailable": False,
        "source": {"text": "Agent", "evidence": "estimated"},
    }
    doc["facts"].append(restored)
    assert compiler.check(load(doc)).answer.value == "INFEASIBLE"
    restored["source"] = {"text": "Airline", "evidence": "confirmed"}
    file = load(doc)
    assert not file.unavailable
    assert answers.check(file) == compiler.check(file)
    assert compiler.check(file).answer.value == "FEASIBLE"
    assert "UNAVAILABLE" in report.as_text(file, compiler.check(file))
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "flight-tickets"]
    assert compiler.check(load(doc)).answer.value == "UNDETERMINED"


def test_a_cancelled_first_choice_leaves_the_next_choice_and_the_notice_visible() -> None:
    doc = document("all-three-free")
    doc["facts"].append(
        {
            "id": "closed",
            "option": "steak-early",
            "unavailable": True,
            "at": "2027-05-09T11:00:00-05:00[America/Chicago]",
        }
    )
    file = load(doc)
    found = answers.check(file)
    assert found == compiler.check(file)
    assert found.firsts == (("lock-dinner", "steak-late"),)
    assert report.as_json(file, found)["unavailable"] == ["steak-early"]
    rights = ways_left(file).rights
    assert next(row for row in rights if row.option == "steak-early").places == 0
    assert "UNAVAILABLE" in report.as_text(file, found)
    assert file.supposing_unavailable(["steak-late"]).unavailable == {"steak-early", "steak-late"}
    assert not file.without("closed").unavailable


@pytest.mark.parametrize(("option", "gone"), [("unknown", True), ("flight", "true")])
def test_a_notice_needs_an_option_and_a_boolean(option: str, gone: object) -> None:
    doc = flight_home()
    doc["facts"].append(
        {
            "id": "closed",
            "option": option,
            "unavailable": gone,
            "at": "2027-05-09T11:00:00-05:00[America/Chicago]",
        }
    )
    with pytest.raises(FileError):
        load(doc)


def test_an_estimated_cancellation_that_changes_the_table_needs_verification() -> None:
    doc = document("all-three-free")
    doc["facts"].append(
        {
            "id": "closed",
            "option": "steak-early",
            "unavailable": True,
            "at": "2027-05-09T11:00:00-05:00[America/Chicago]",
            "source": {"evidence": "assumed", "text": "The kitchen usually closes early."},
        }
    )
    file = load(doc)
    found = compiler.check(file)
    assert found.answer.value == "FEASIBLE"
    assert report.as_json(file, found)["verify"] == ["closed"]
