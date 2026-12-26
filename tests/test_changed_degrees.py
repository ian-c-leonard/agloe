"""A trip can still work after the reason for choosing a visit falls away."""

import json
from pathlib import Path

from agloe.changes import review
from tests.test_preview_variants import BAR, EVENING, NOTICE, ROOF, STORY

SET = STORY / "jazz.json"
HEADING = "What the same visits offer"


def test_rooftop_stays_open_but_the_blues_are_gone(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(EVENING.read_bytes())
    questions = [BAR, ROOF]
    words = review(path, SET, None, False, questions).split("Records to append")[0]
    assert words.count("FEASIBLE → FEASIBLE") == 3
    assert words.count(HEADING) == 1
    assert (
        "  Name on file — Rooftop band\n"
        "    WANT    live blues\n"
        "    Before  7/10 (FACT rooftop-band-plays-blues)\n"
        "    After   0/10 (FACT only-jazz, confirmed)\n"
        '    Source note — "The rooftop band confirms the same hours and an all-jazz set'
        ' without any blues."\n'
    ) in words
    preview = json.loads(review(path, SET, None, True, questions))
    assert preview["impact"]["changed_degrees"] == [
        {
            "option": "rooftop-band",
            "want": "blues",
            "before": {"fact": "rooftop-band-plays-blues", "degree": 7},
            "after": {"fact": "only-jazz", "degree": 0},
        }
    ]
    assert path.read_bytes() == EVENING.read_bytes()
    written = json.loads(review(path, SET, preview["expect"], True, questions))
    assert written["impact"] == preview["impact"]
    assert (
        json.loads(path.read_bytes())["decisions"] == json.loads(EVENING.read_bytes())["decisions"]
    )
    assert HEADING not in review(path, NOTICE, None, False)


def test_compare_only_degrees_in_force_even_when_a_proposal_contains_two(tmp_path: Path) -> None:
    proposal = tmp_path / "change.json"
    (earlier,) = json.loads(SET.read_bytes())["facts"]
    later = {
        **earlier,
        "id": "last-set",
        "at": "2027-05-14T18:00:00-05:00[America/Chicago]",
        "satisfies": {"want": "blues", "degree": 7},
        "source": {"evidence": "confirmed", "text": "The band will play its usual set."},
    }
    proposal.write_text(json.dumps({"facts": [earlier, later]}))
    assert HEADING not in review(EVENING, proposal, None, False)
    assert "changed_degrees" not in json.loads(review(EVENING, proposal, None, True))["impact"]
    later["satisfies"] = {"want": "blues", "degree": 9}
    proposal.write_text(json.dumps({"facts": [earlier, later]}))
    (row,) = json.loads(review(EVENING, proposal, None, True))["impact"]["changed_degrees"]
    assert row["after"] == {"fact": "last-set", "degree": 9}


def test_silence_does_not_amount_to_a_stated_degree(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    evening = json.loads(EVENING.read_bytes())
    evening["facts"] = [f for f in evening["facts"] if f["id"] != "rooftop-band-plays-blues"]
    path.write_text(json.dumps(evening))
    assert "changed_degrees" not in json.loads(review(path, SET, None, True))["impact"]
    assert HEADING not in review(path, SET, None, False)


def test_sam_changes_the_reason_to_choose_the_rooftop(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(EVENING.read_bytes())
    change = STORY / "together.json"
    questions = [BAR, ROOF]
    seen = json.loads(review(path, change, None, True, questions))
    assert seen["impact"]["set_aside"]["wants"] == ["blues"]
    (request,) = seen["after"]["in_words"]
    assert request["want"] == "hear-lin"
    assert request["words"] in (STORY / "jazz.md").read_text()
    for expect, end in ((None, "Records to append"), (seen["expect"], "Records added")):
        top = review(path, change, expect, False, questions).split(end)[0]
        assert top.count("FEASIBLE → FEASIBLE") == 3
        assert "WANT blues" in top
        assert top.count("WANT hear-lin") == 1
        assert top.count(request["words"]) == 1
    # A later change that leaves the request alone need not announce it again.
    assert "WANT hear-lin" not in review(path, NOTICE, None, False).split("Records to append")[0]


def test_only_the_current_requests_appear_once_even_when_one_is_a_must(tmp_path: Path) -> None:
    proposal = json.loads((STORY / "together.json").read_bytes())
    (first,) = proposal["wants"]
    for name, degree, words in (
        ("heard", "like", "I want to hear Lin play."),
        ("inside", 10, "I need a seat indoors."),
    ):
        added = {**first, "id": name, "name": name, "replaces": [first["id"]]}
        added["holders"] = [{**first["holders"][0], "degree": degree}]
        added["itinerary"] = {"words": words}
        proposal["wants"].append(added)
    change = tmp_path / "change.json"
    change.write_text(json.dumps(proposal))
    top = review(EVENING, change, None, False).split("Records to append")[0]
    assert first["itinerary"]["words"] not in top
    assert top.count("I want to hear Lin play.") == 1
    assert top.count("I need a seat indoors.") == 1
