"""The next planner can check the times and tell whose clearance is still missing."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.cli import main
from agloe.file import asking, load

DANCE = Path(__file__).parents[1] / "docs" / "walkthrough" / "dance"
WALKS = ("green", "orchard")
BOTH = ["mac", "lou"]


def test_planners_can_get_from_the_guide_to_the_two_walks() -> None:
    guide = DANCE.parents[2] / "skills" / "check-a-change" / "SKILL.md"
    assert "(../../docs/walkthrough/dance/README.md)" in guide.read_text()
    page = (DANCE / "README.md").read_text()
    for name in ("trip", *WALKS):
        assert f"({name}.json)" in page
    assert "3:34" in page and "3:42" in page


def check(walk: str, minute: int, cleared: list[str]) -> dict[str, Any]:
    data = json.loads((DANCE / "trip.json").read_text())
    for fact in data["facts"]:
        if fact["id"] == f"{walk}-time":
            fact["starts_at"] = f"2035-09-08T15:{minute}:00+00:00[UTC]"
    if cleared:
        data["facts"].append(
            {
                "id": "cleared",
                "at": "2035-09-08T15:20:00+00:00[UTC]",
                "booking": {"options": ["orchard"], "covers": cleared},
                "source": {"evidence": "assumed", "text": "Try this clearance on a copy."},
            }
        )
    file = asking(load(data), [(DANCE / f"{walk}.json").read_text()])
    found = compiler.check(file)
    assert answers.check(file) == found
    shown = cast(dict[str, Any], report.as_json(file, found))
    return shown["variants"][0]["report"]


def test_the_reply_keeps_the_song_and_the_people_still_waiting(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["check", str(DANCE / "trip.json"), "--json"]
    for walk in WALKS:
        args.extend(["--variant", (DANCE / f"{walk}.json").read_text()])
    assert main(args) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["answer"] == "FEASIBLE"
    (want,) = shown["in_words"]
    assert "3:32" in want["words"] and [p["person"] for p in want["holders"]] == BOTH
    green, orchard = (v["report"] for v in shown["variants"])
    assert green == check("green", 33, [])
    assert orchard == check("orchard", 36, [])
    assert orchard["answer"] == "UNDETERMINED"
    (needed,) = orchard["missing"]
    assert [(m["what"], m["option"], m["person"]) for m in needed] == [
        ("another right", "orchard", name) for name in BOTH
    ]
    one = check("orchard", 36, ["lou"])
    assert one["answer"] == "UNDETERMINED"
    assert [[m["person"] for m in group] for group in one["missing"]] == [["mac"]]


@pytest.mark.parametrize(("walk", "leave", "limit"), [("green", 33, 34), ("orchard", 36, 42)])
def test_the_last_minute_is_when_both_can_still_finish(walk: str, leave: int, limit: int) -> None:
    cleared = BOTH if walk == "orchard" else []
    for minute in (leave, limit):
        result = check(walk, minute, cleared)
        assert result["answer"] == "FEASIBLE"
        journey, sound = result["itinerary"]
        assert journey["persons"] == sound["persons"] == BOTH
        assert journey["option"] == walk and sound["option"] == "sound"
        assert journey["end"] == sound["start"]
        assert sound["end"][11:16] == f"15:{58 - (limit - minute)}"
    for minute in (limit + 1, 50):
        assert check(walk, minute, cleared)["answer"] == "INFEASIBLE"
