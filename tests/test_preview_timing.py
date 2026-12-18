"""A risk to one plan should be visible without reading through both full reports."""

import json
from pathlib import Path

from agloe.changes import review
from tests.stories import EXAMPLES
from tests.test_preview_variants import BAR, EVENING, ROOF, STORY


def test_dinner_only_puts_the_rooftop_at_risk() -> None:
    proposal = STORY / "dinner.json"
    preview = review(EVENING, proposal, None, False, [BAR, ROOF])
    top, detail = preview.split("Records to append")
    assert top.count("First step at risk") == 1
    assert "VARIANT roof after" in top and "longest durations" in top
    assert "Arrive at" not in top
    assert "Rooftop band" in top and "9:00 pm" in top and "America/Chicago" in top
    warning = "Sam would still be busy for 15 min when this starts."
    assert warning in top and warning in detail
    result = json.loads(review(EVENING, proposal, None, True, [BAR, ROOF]))
    assert result["before"]["variants"][1]["report"]["robust"]
    assert result["after"]["variants"][0]["report"]["robust"]
    assert result["after"]["variants"][1]["report"]["at_worst"][0]["late"] == "PT15M"


def test_a_luggage_delay_can_disappear_with_no_change_in_the_answer(tmp_path: Path) -> None:
    trip = EXAMPLES / "the-bags" / "the-service-might-run-late.json"
    proposal = tmp_path / "length.json"
    fixed = {
        "id": "confirmed",
        "option": "luggage-service",
        "duration": "PT2H",
        "at": "2027-05-14T10:00:00-05:00[America/Chicago]",
    }
    proposal.write_text(json.dumps({"facts": [fixed]}))
    top = review(trip, proposal, None, False).split("Records to append")[0]
    assert "FEASIBLE → FEASIBLE" in top
    assert top.count("First step at risk") == 1
    assert "Before" in top and "Flight home" in top
    assert "the bags would arrive 15 min after this starts." in top


def test_shared_walk_has_one_warning_per_side_and_the_direction(tmp_path: Path) -> None:
    trip = EXAMPLES / "a-group" / "works-but-risky.json"
    note = tmp_path / "longer.json"
    talk = {
        "id": "long-talk",
        "option": "gallery-talk",
        "contingent_duration": {"shortest": "PT1H", "longest": "PT2H"},
        "at": "2027-05-14T10:00:00-05:00[America/Chicago]",
    }
    note.write_text(json.dumps({"facts": [talk]}))
    top = review(trip, note, None, False).split("Records to append")[0]
    assert top.count("First step at risk") == 2
    assert top.count("from Willis Tower to Millennium Park") == 2
    assert top.count("Alex and Sam would still be busy for 30 min") == 2
    # Two separate timing findings for the pair, one walk together. Jo risks two more steps.
    assert "more steps" not in top.split("After —")[0]
    assert "See the report for 2 more steps at risk." in top.split("After —")[1]


def test_the_cutoff_is_the_one_in_the_report_even_after_applying(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((EXAMPLES / "flight-home" / "works-but-risky.json").read_bytes())
    proposal = tmp_path / "extra.json"
    proposal.write_text(json.dumps({"places": [{"id": "stop", "name": "Coach stop"}]}))
    seen = json.loads(review(path, proposal, None, True))
    detail = "Alex and Sam would be 5 min too late for this."
    before = review(path, proposal, None, False).split("Records to append")[0]
    after = review(path, proposal, seen["expect"], False).split("Records added")[0]
    assert before.count(detail) == after.count(detail) == 2
    assert before.count("Arrive at O'Hare by 4:15 pm (America/Chicago)") == 2
    assert after == before.replace("Preview only. Nothing written.", "Applied.")
    assert json.loads(path.read_bytes())["places"][-1]["id"] == "stop"


def test_a_midnight_flight_needs_the_previous_days_cutoff(tmp_path: Path) -> None:
    trip = tmp_path / "midnight.json"
    flight = (EXAMPLES / "flight-home" / "works-but-risky.json").read_text()
    trip.write_text(flight.replace("15T14:00", "15T21:00").replace("15T17:00", "16T00:00"))
    tighter = {
        "id": "earlier",
        "option": "flight",
        "arrive_before_start": "PT50M",
        "at": "2027-05-14T09:00:00-05:00[America/Chicago]",
    }
    proposal = tmp_path / "change.json"
    proposal.write_text(json.dumps({"facts": [tighter]}))
    top = review(trip, proposal, None, False).split("Records to append")[0]
    before, after = top.split("After —")
    assert "12:00 am (America/Chicago) on Sunday 16 May" in before
    assert "Arrive at O'Hare by 11:15 pm (America/Chicago) on Saturday 15 May" in before
    assert "Arrive at O'Hare by 11:10 pm (America/Chicago) on Saturday 15 May" in after
    assert "5 min too late" in before and "10 min too late" in after


def test_a_right_to_buy_is_not_itself_a_timing_risk(tmp_path: Path) -> None:
    trip = tmp_path / "tickets.json"
    data = json.loads(EVENING.read_bytes())
    at = "2027-05-14T09:00:00-05:00[America/Chicago]"
    offer = {
        "options": ["rooftop-band"],
        "places": 1,
        "holds": 1,
        "prices": [{"amount": "0.00", "currency": "USD"}],
    }
    data["facts"].extend(
        [
            {"id": "tickets", "option": "rooftop-band", "needs_right": True, "at": at},
            {"id": "door", "offer": offer, "at": at},
        ]
    )
    trip.write_text(json.dumps(data))
    preview = review(trip, STORY / "dinner.json", None, False, [ROOF])
    top, detail = preview.split("Records to append")
    purchase = "Sam still has to buy a right to this, from door"
    warning = "Sam would still be busy for 15 min"
    assert purchase not in top and detail.count(purchase) == 2
    assert top.count("First step at risk") == 1 and "VARIANT roof after" in top
    assert top.count(warning) == 1 and detail.rindex(purchase) < detail.index(warning)
