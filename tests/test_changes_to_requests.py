"""A proposal can let a TRIP work by setting aside something the travelers asked for."""

import json
from pathlib import Path

from agloe.changes import review
from tests.test_changes import STORY
from tests.test_preview_variants import BAR, EVENING, NOTICE, ROOF
from tests.test_replaced_decisions import CAP, alex_alone

ROOM = STORY / "room"
AT = "2027-05-12T10:00:00-05:00[America/Chicago]"


UNCHECKED = "Requirements to check with the travelers in the proposed plan"


def test_the_connection_can_work_without_settling_access(tmp_path: Path) -> None:
    weekend = STORY / "weekend"
    trip = tmp_path / "trip.json"
    trip.write_bytes((weekend / "trip.json").read_bytes())
    proposal = weekend / "arrival.json"
    shown = json.loads(review(trip, proposal, None, True))
    assert shown["before"]["answer"] == "UNDETERMINED"
    assert shown["after"]["answer"] == "FEASIBLE"
    assert shown["before"]["in_words"] == shown["after"]["in_words"]
    for expect, end in ((None, "Records to append"), (shown["expect"], "Records added")):
        summary = review(trip, proposal, expect, False).split(end)[0]
        assert UNCHECKED in summary
        assert summary.count("A step-free route throughout") == 1
        assert "Step-free access is a must for Sam" in summary


def test_a_new_refusal_applies_to_both_evenings_once(tmp_path: Path) -> None:
    change = json.loads(NOTICE.read_text())
    request = {
        "id": "outside",
        "name": "Outdoor seating",
        "itinerary": {"words": "No outdoor seating for me."},
        "holders": [{"person": "sam", "degree": -10, "by": "sam", "at": AT}],
        "at": AT,
        "by": "sam",
    }
    change["wants"] = [request]
    proposal = tmp_path / "seating.json"
    proposal.write_text(json.dumps(change))
    summary = review(EVENING, proposal, None, False, [BAR, ROOF]).split("Records to append")[0]
    assert "VARIANT bar" in summary and "VARIANT roof" in summary
    assert UNCHECKED in summary
    assert summary.count("No outdoor seating for me.") == 1
    assert "Outdoor seating is a must-not for Sam" in summary


def test_increasing_the_limit_changes_neither_the_booking_nor_the_balance(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((ROOM / "trip.json").read_bytes())
    proposal = ROOM / "limit.json"
    seen = json.loads(review(path, proposal, None, True))
    assert seen["before"]["answer"] == seen["after"]["answer"] == "FEASIBLE"
    assert seen["impact"]["set_aside"] == {"decisions": ["limit"]}
    assert seen["before"]["caps"][0]["left"] == "40.00"
    assert seen["after"]["caps"][0]["left"] == "90.00"
    overview = review(path, proposal, None, False).split("Records to append")[0]
    assert "limit" in overview and "160.00" in overview
    assert "210.00" in overview
    assert path.read_bytes() == (ROOM / "trip.json").read_bytes()
    applied = json.loads(review(path, proposal, seen["expect"], True))
    assert applied == {**seen, "written": True}
    quote = json.loads(review(path, ROOM / "quote.json", None, True))
    assert quote["after"]["undone"] == seen["after"]["undone"]
    assert "set_aside" not in quote["impact"]


def test_a_changed_access_request_and_a_release_are_both_visible(tmp_path: Path) -> None:
    trip = json.loads((ROOM / "trip.json").read_text())
    weekend = json.loads((STORY / "weekend/trip.json").read_text())
    trip["wants"] = weekend["wants"]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(trip))
    proposed = {
        "wants": [
            {
                "id": "lift",
                "name": "Hotel lift",
                "itinerary": {"words": "Ask about the hotel lift"},
                "replaces": ["access"],
                "holders": [{"person": "sam", "degree": "like", "at": AT, "by": "alex"}],
                "by": "alex",
                "at": AT,
            }
        ],
        "decisions": [
            {"id": "release", "undoes": "stay", "why": "Reconsider Friday", "at": AT, "by": "alex"}
        ],
    }
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(proposed))
    seen = json.loads(review(path, proposal, None, True))
    assert seen["impact"]["set_aside"] == {"wants": ["access"], "decisions": ["stay"]}
    assert seen["before"]["answer"] == seen["after"]["answer"] == "FEASIBLE"
    assert seen["after"]["caps"][0]["paid"] == "120.00"
    overview = review(path, proposal, None, False).split("Records to append")[0]
    assert "Step-free access" in overview and "Sam" in overview and "stay" in overview
    # The only request still in force is a like.
    assert UNCHECKED not in overview


def test_a_change_of_party_identifies_the_previous_lock(tmp_path: Path) -> None:
    proposal = tmp_path / "alone.json"
    proposal.write_text(json.dumps({"decisions": [alex_alone()]}))
    shown = json.loads(review(CAP, proposal, None, True))
    assert shown["impact"]["set_aside"] == {"decisions": ["lock-skydeck"]}
    words = review(CAP, proposal, None, False).split("Records to append")[0]
    assert "Alex and Sam" in words and "lock-skydeck" in words


def test_nobody_minds_the_old_request_and_the_replacement_is_optional(tmp_path: Path) -> None:
    trip = json.loads((ROOM / "trip.json").read_text())
    earlier = trip["decisions"][0]["at"]
    trip["wants"] = [
        {
            "id": "floor",
            "name": "A high floor",
            "holders": [{"person": "alex", "degree": 0, "by": "alex", "at": earlier}],
            "at": earlier,
            "by": "alex",
        }
    ]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(trip))
    change = tmp_path / "view.json"
    change.write_text(
        json.dumps(
            {
                "wants": [
                    {
                        "id": "view",
                        "name": "A view of the river",
                        "replaces": ["floor"],
                        "holders": [{"person": "alex", "degree": "like", "at": AT, "by": "alex"}],
                        "at": AT,
                        "by": "alex",
                    }
                ]
            }
        )
    )
    text = review(path, change, None, False).split("Records to append")[0]
    assert "A high floor — Alex does not mind" in text
    assert json.loads(review(path, change, None, True))["impact"]["set_aside"] == {
        "wants": ["floor"]
    }


def test_a_ranking_is_also_a_decision_and_a_pin_is_only_a_question(tmp_path: Path) -> None:
    proposal = tmp_path / "unranked.json"
    undo = {"id": "reconsider", "undoes": "sam-ranks", "at": AT, "by": "sam"}
    proposal.write_text(json.dumps({"decisions": [undo]}))
    shown = json.loads(review(EVENING, proposal, None, True, [BAR]))
    assert shown["impact"]["set_aside"] == {"decisions": ["sam-ranks"]}
    words = review(EVENING, proposal, None, False, [BAR]).split("Records to append")[0]
    assert "sam-ranks — Sam ranks live blues first" in words


def test_replacing_the_person_who_released_a_lock_can_bring_it_back(tmp_path: Path) -> None:
    trip = json.loads((ROOM / "trip.json").read_text())
    trip["persons"].append({"id": "jo", "name": "Jo"})
    trip["decisions"].append(
        {"id": "release", "undoes": "stay", "why": "Reconsider Friday", "at": AT, "by": "jo"}
    )
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(trip))
    change = tmp_path / "change.json"
    change.write_text(json.dumps({"persons": [{"id": "lea", "name": "Lea", "replaces": ["jo"]}]}))
    impact = json.loads(review(path, change, None, True))["impact"]
    assert impact["set_aside"] == {"decisions": ["release"]}
    assert impact["back_in_force"] == {"decisions": ["stay"]}
    words = review(path, change, None, False).split("Records to append")[0]
    assert "release — undoes stay" in words and "Reconsider Friday" in words
    assert "Alex and Sam" in words.split("Back in force")[1]


def test_a_new_traveler_can_leave_a_ranking_only_in_the_history(tmp_path: Path) -> None:
    change = tmp_path / "change.json"
    jo = {"id": "jo", "name": "Jo", "replaces": ["sam"]}
    change.write_text(json.dumps({"persons": [jo]}))
    text = review(EVENING, change, None, False)
    assert "Sam ranks live blues first" in text.split("Records to append")[1]
    impact = json.loads(review(EVENING, change, None, True))["impact"]
    assert impact["set_aside"]["decisions"] == ["sam-ranks"]
    assert "back_in_force" not in impact


def test_a_historical_ranking_keeps_the_name_of_the_previous_want(tmp_path: Path) -> None:
    change = tmp_path / "change.json"
    music = {
        "id": "music",
        "name": "Live music",
        "replaces": ["blues"],
        "holders": [{"person": "sam", "degree": "like", "by": "sam", "at": AT}],
        "by": "sam",
        "at": AT,
    }
    undo = {"id": "reconsider", "undoes": "sam-ranks", "at": AT, "by": "sam"}
    change.write_text(json.dumps({"wants": [music], "decisions": [undo]}))
    after = review(EVENING, change, None, False).split("Records to append")[1]
    assert "sam-ranks: Sam ranks live blues first" in after
    jo = {"id": "jo", "name": "Jo", "replaces": ["sam"]}
    music.update(by="jo", holders=[{"person": "jo", "degree": "like", "by": "jo", "at": AT}])
    change.write_text(json.dumps({"wants": [music], "persons": [jo]}))
    after = review(EVENING, change, None, False).split("Records to append")[1]
    assert "Sam ranks live blues first" in after
