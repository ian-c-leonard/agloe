"""Taking a confirmation back can leave the same plan resting on an estimate."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler
from agloe.changes import review
from agloe.file import asking, load, read
from tests.test_changes import FLIGHT, STORY

HOUR = STORY / "hour"
ESTIMATE = FLIGHT.with_name("works-on-an-estimate.json")


def test_the_office_corrects_which_hour_it_can_confirm(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(ESTIMATE.read_bytes())
    train, visit = HOUR / "train.json", HOUR / "visit.json"
    approval = json.loads(review(path, train, None, True))
    assert "back_in_force" not in approval["impact"]
    review(path, train, approval["expect"], False)
    was = path.read_bytes()
    before = read(path)
    assert answers.check(before) == compiler.check(before)

    preview = json.loads(review(path, visit, None, True))
    assert preview["before"]["itinerary"] == preview["after"]["itinerary"]
    assert "verify" not in preview["before"]
    assert preview["after"]["verify"] == ["train-length"]
    assert preview["impact"]["back_in_force"] == {"facts": ["train-length"]}
    assert "office-hour" in preview["impact"]["superseded"]
    words = review(path, visit, None, False).split("Records to append")[0]
    assert "Back in force\n  FACT train-length — Blue Line to O'Hare takes 1 h (estimated)" in words
    question = json.dumps(
        {
            "id": "train",
            "name": "Both on the train",
            "pins": [{"id": "ride", "lock": "blue-line", "persons": ["alex", "sam"]}],
        }
    )
    asked = review(path, visit, None, False, [question]).split("Records to append")[0]
    assert asked.count("FACT train-length —") == 1
    assert path.read_bytes() == was

    result = json.loads(review(path, visit, preview["expect"], True))
    assert result == {**preview, "written": True}
    after = read(path)
    assert answers.check(after) == compiler.check(after)
    assert json.loads(path.read_bytes())["facts"] == [
        *json.loads(was)["facts"],
        *json.loads(visit.read_bytes())["facts"],
    ]


def test_only_the_facts_that_hold_again_appear_in_file_order(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    trip = json.loads(ESTIMATE.read_bytes())
    confirmation = json.loads((HOUR / "train.json").read_bytes())["facts"][0]
    time = next(row for row in trip["facts"] if row["id"] == "visit-time")
    trip["facts"].extend(
        [confirmation, {**time, "id": "visit-confirmed", "at": confirmation["at"]}]
    )
    path.write_text(json.dumps(trip))
    correction = json.loads((HOUR / "visit.json").read_bytes())
    correction["facts"][0]["replaces"].append("visit-confirmed")
    change = tmp_path / "change.json"
    change.write_text(json.dumps(correction))
    impact = json.loads(review(path, change, None, True))["impact"]
    assert impact["back_in_force"] == {"facts": ["visit-time", "train-length"]}
    lines = review(path, change, None, False).split("Back in force\n")[1].splitlines()
    assert lines[0].startswith("  FACT visit-time — Museum visit starts at 2:00 pm")
    assert "estimated" not in lines[0]
    assert lines[1].startswith("  FACT train-length — ")

    # The office also supplies a fresh journey time. The estimate stays in the history.
    correction["facts"].append({**confirmation, "id": "train-confirmed"})
    change.write_text(json.dumps(correction))
    impact = json.loads(review(path, change, None, True))["impact"]
    assert impact["back_in_force"] == {"facts": ["visit-time"]}


@pytest.mark.parametrize("name", ["works", "the-tour-length-is-not-known"])
def test_a_moving_time_can_hold_again_but_a_time_still_unknown_cannot(
    name: str, tmp_path: Path
) -> None:
    shuttle = FLIGHT.parents[1] / "the-shuttle-after-the-tour"
    trip = json.loads((shuttle / f"{name}.json").read_bytes())
    at = "2027-05-10T12:00:00-05:00[America/Chicago]"
    trip["facts"].append({"id": "noon", "option": "shuttle", "starts_at": at, "at": at})
    path, change = tmp_path / "trip.json", tmp_path / "notice.json"
    path.write_text(json.dumps(trip))
    length = next(row for row in trip["facts"] if row["id"] == "shuttle-length")
    actual = {**length, "id": "length-confirmed", "replaces": ["noon"], "at": at}
    change.write_text(json.dumps({"facts": [actual]}))
    preview = json.loads(review(path, change, None, True))
    words = review(path, change, None, False).split("Records to append")[0]
    if name == "works":
        assert preview["impact"]["back_in_force"] == {"facts": ["shuttle-time"]}
        assert "Hotel shuttle to O'Hare starts 30 min after Architecture boat tour ends" in words
    else:
        assert "back_in_force" not in preview["impact"]
        assert "Back in force" not in words
        assert preview["after"]["untimed"][0]["fact"] == "shuttle-time"


def test_a_proposed_time_can_lose_to_the_estimate_already_in_the_file() -> None:
    before = ESTIMATE.read_bytes()
    train = json.dumps(
        {
            "id": "train",
            "name": "Both on the train",
            "pins": [{"id": "ride", "lock": "blue-line", "persons": ["alex", "sam"]}],
        }
    )
    weaker, rehearsal = HOUR / "slower.json", HOUR / "try-slower.json"
    heading = "Proposed FACTs the checker set aside"
    original = json.loads(review(ESTIMATE, weaker, None, True, [train]))
    assert set(original["impact"]["superseded"]) == {"train-time", "slower-train"}
    assert set(original["after"]["variants"][0]["report"]["verify"]) == {
        "depart-at-three",
        "train-length",
    }
    words = review(ESTIMATE, weaker, None, False, [train]).split("Records to append")[0]
    assert words.count(heading) == 1
    assert "FACT slower-train — Blue Line to O'Hare takes 1 h 16 min (assumed)" in words
    altered = json.loads(review(ESTIMATE, rehearsal, None, True, [train]))
    assert set(altered["impact"]["superseded"]) == {"train-time", "train-length"}
    assert altered["after"]["answer"] == "UNDETERMINED"
    assert altered["after"]["variants"][0]["report"]["answer"] == "INFEASIBLE"
    assert heading not in review(ESTIMATE, rehearsal, None, False, [train])
    for change in (weaker, rehearsal):
        trip = json.loads(before)
        trip["facts"].extend(json.loads(change.read_bytes())["facts"])
        file = asking(load(trip), [train])
        assert answers.check(file) == compiler.check(file)
    assert ESTIMATE.read_bytes() == before
