"""A risk to one plan should be visible without reading through both full reports."""

import json
from pathlib import Path

from agloe import report
from agloe.changes import review
from tests.stories import EXAMPLES, at, lasts, lasts_between, window, within
from tests.test_from_below_each_day import THREE_NIGHTS, nights
from tests.test_limits_each_day import on
from tests.test_not_over_before import a_dinner, not_before
from tests.test_preview_variants import BAR, EVENING, ROOF, STORY
from tests.test_time_from_below import at_the_beach, beach_document
from tests.test_times_of_day import NOBODY_MUST, checked
from tests.test_view_open import open_in


def test_dinner_could_end_too_early() -> None:
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_between("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, not_before("21:00")),
    )
    result = checked(file)
    top = "\n".join(report.first_timing_risk(file, result, "VARIANT later before"))
    assert "VARIANT later before" in top and "longest durations" not in top
    assert "7:00 pm" in top and "Ending before 9:00 pm" in top and "not-before" in top
    assert top.splitlines()[-1].strip() in report.as_text(file, result)


def test_an_end_with_two_bounds_names_both() -> None:
    file = a_dinner(
        within("dinner-1", window(at(19), at(19))),
        lasts_between("dinner-1", "PT1H", "PT3H"),
        wants=(NOBODY_MUST, not_before("20:30", latest="21:30")),
    )
    top = report.first_timing_risk(file, checked(file))
    assert "Ending before 8:30 pm or after 9:30 pm (America/Chicago)" in top[-1]


def test_sleep_is_a_minimum_each_night_even_where_only_one_night_is_uncertain() -> None:
    file = nights(
        ("friday", on("friday", 14, 22), lasts_between("friday", "PT7H", "PT8H")),
        *THREE_NIGHTS[1:],
    )
    result = checked(file)
    (risk,) = report.first_timing_risk(file, result)
    assert "at least 8 h on each day" in risk and "6:00 am the next day" in risk
    (item,) = open_in(file, result)["groups"][0]["items"]
    assert item["records"] == ["sleep"] and not item["of"]
    assert "at least 8 h on each day" in item["says"]


def test_a_short_visit_can_leave_the_plan_short_without_any_step_running_late(
    tmp_path: Path,
) -> None:
    trip = tmp_path / "shore.json"
    trip.write_text(
        json.dumps(
            beach_document(
                ("morning", 9, lasts_between("morning", "PT1H", "PT3H")),
                ("afternoon", 15, lasts("afternoon", "PT1H")),
            )
        )
    )
    extra = tmp_path / "longer.json"
    extra.write_text(json.dumps({"facts": [dict(lasts("afternoon", "PT3H"), id="longer")]}))
    result = json.loads(review(trip, extra, None, True))
    (short,) = result["before"]["at_worst"]
    assert short["option"] is None and short["want"] == "long-beach"
    assert result["after"]["robust"]
    preview = review(trip, extra, None, False)
    applied = review(trip, extra, result["expect"], False)
    for words in (preview, applied):
        top, detail = words.split("Records ", 1)
        assert "First step at risk" not in top
        assert "Sam" in top and "at least 4 h" in top and "shortest" in top
        assert "After — holds throughout the stated duration ranges" in top
        assert "! " in detail and "    ! " not in detail


def test_a_short_visit_and_a_long_visit_put_different_things_at_risk() -> None:
    # One hour leaves Sam short of four in total. Three makes Sam late for the next visit.
    file = at_the_beach(
        ("morning", 9, lasts_between("morning", "PT1H", "PT3H")),
        ("afternoon", 11, lasts("afternoon", "PT2H")),
    )
    found = checked(file)
    top = "\n".join(report.first_timing_risk(file, found, "VARIANT shore after"))
    assert top.count("VARIANT shore after") == 2
    assert "at least 4 h" in top and "still be busy for 1 h" in top
    assert "afternoon at 11:00 am" in top and "more steps" not in top
    view = open_in(file, found)
    risk, late = view["groups"][0]["items"]
    assert risk["records"] == ["long-beach"] and not risk["of"] and risk["when"] is None
    assert "at least 4 h" in risk["says"] and "Sam" in risk["says"]
    assert late["of"] == ["1"] and "still be busy for 1 h" in late["says"]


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
    timing, sales = top.split("Purchases in the plans shown for VARIANT roof")
    assert purchase not in timing and warning not in sales
    assert sales.count(purchase) == 1 and "Before and after" in sales
    assert detail.count(purchase) == 2
    assert top.count("First step at risk") == 1 and "VARIANT roof after" in top
    assert top.count(warning) == 1 and detail.rindex(purchase) < detail.index(warning)
