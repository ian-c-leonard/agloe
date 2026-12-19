"""Two FEASIBLE reports can hide a change of dinner or the loss of a performance."""

import json
from pathlib import Path

from agloe.changes import review
from tests.stories import FOUND_LATER, cutoff, lasts, starts_at, stays, trip_document


def evening(folder: Path) -> tuple[Path, Path]:
    choices = [
        ("live", "Live performance", 16, "PT2H"),
        ("recorded", "Matinee", 13, "PT1H"),
        ("early", "Dinner at six", 18, "PT1H"),
        ("late", "Dinner at eight", 20, "PT1H"),
    ]
    people = ["jo", "ray"]
    doc = trip_document(
        people,
        ["hall"],
        [dict(stays(key, "hall"), name=name) for key, name, _, _ in choices],
        [
            fact
            for key, _, hour, duration in choices
            for fact in (starts_at(key, hour), lasts(key, duration), cutoff(key, "PT0S"))
        ],
        [
            {"id": "music", "lock": ["live", "recorded"], "persons": people},
            {"id": "dinner", "lock": ["early", "late"], "persons": people},
        ],
    )
    for p in doc["persons"]:
        p["name"] = p["id"].title()
    trip, change = folder / "trip.json", folder / "notice.json"
    trip.write_text(json.dumps(doc))
    longer = dict(lasts("live", "PT121M"), id="encore", at=FOUND_LATER)
    change.write_text(json.dumps({"facts": [longer]}))
    return trip, change


def question(name: str, *options: str) -> str:
    pins = [{"id": f"{name}-{o}", "lock": o, "persons": ["jo", "ray"]} for o in options]
    return json.dumps({"id": name, "name": name, "pins": pins})


def test_the_same_answer_can_move_two_different_choices(tmp_path: Path) -> None:
    trip, proposal = evening(tmp_path)
    original = trip.read_bytes()
    questions = [question("table", "early"), question("together", "live", "early")]
    shown = json.loads(review(trip, proposal, None, True, questions))
    assert shown["before"]["answer"] == shown["after"]["answer"] == "FEASIBLE"
    assert shown["impact"]["changed_choices"] == [
        {"lock": "dinner", "before": "early", "after": "late"},
        {"variant": "table", "lock": "music", "before": "live", "after": "recorded"},
    ]
    heading = review(trip, proposal, None, False, questions).split("Records to append")[0]
    assert "TRIP — Jo and Ray (dinner) — Dinner at six → Dinner at eight" in heading
    assert "VARIANT table — Jo and Ray (music) — Live performance → Matinee" in heading
    assert "VARIANT together — together: FEASIBLE → INFEASIBLE" in heading
    assert trip.read_bytes() == original

    applied = json.loads(review(trip, proposal, shown["expect"], True, questions))
    assert applied["impact"] == shown["impact"]
    written = json.loads(trip.read_bytes())
    assert written["decisions"] == json.loads(original)["decisions"]
    assert "variants" not in written


def test_changing_a_fact_without_moving_a_choice(tmp_path: Path) -> None:
    trip, proposal = evening(tmp_path)
    proposal.write_text(proposal.read_text().replace("PT121M", "PT119M"))
    assert "changed_choices" not in json.loads(review(trip, proposal, None, True))["impact"]
