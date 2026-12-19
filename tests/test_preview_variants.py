"""An unchanged answer can hide the loss of the evening the traveler had in mind."""

import json
from pathlib import Path

import pytest

from agloe.cli import main
from tests.stories import EXAMPLES

EVENING = EXAMPLES / "an-evening-out" / "blues-first.json"
STORY = EXAMPLES.parent / "docs" / "walkthrough" / "alternatives"
NOTICE = STORY / "notice.json"
BAR = (STORY / "bar.json").read_text().strip()
ROOF = (STORY / "roof.json").read_text().strip()
ASK = ["--variant", BAR, "--variant", ROOF]


def test_both_evenings_are_checked_without_committing_to_either(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(EVENING.read_bytes())
    inputs = [str(trip), str(NOTICE)]
    assert main(["preview", *inputs, *ASK]) == 0
    full = capsys.readouterr().out
    words = full.split("Records to append")[0]
    assert "FEASIBLE → FEASIBLE" in words
    assert "VARIANT bar — The stronger set: FEASIBLE → INFEASIBLE" in words
    assert "VARIANT roof — Dinner and the rooftop band: FEASIBLE → FEASIBLE" in words
    assert "same --variant" in full
    assert main(["preview", *inputs, *ASK, "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    for side, bar in [("before", "FEASIBLE"), ("after", "INFEASIBLE")]:
        impact = shown["impact"][side]
        assert impact["answer"] == "FEASIBLE"
        assert [(v["id"], v["answer"]) for v in impact["variants"]] == [
            ("bar", bar),
            ("roof", "FEASIBLE"),
        ]
        for summary, check in zip(impact["variants"], shown[side]["variants"], strict=True):
            assert summary["id"] == check["id"]
            assert summary["robust"] == check["report"].get("robust")
            assert "known_money" in summary
    assert trip.read_bytes() == EVENING.read_bytes()
    assert main(["check", str(trip), *ASK, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == shown["before"]
    apply = ["apply", *inputs, "--json", "--expect", shown["expect"]]
    for changed in ([], ASK[:2], ASK[2:] + ASK[:2], [*ASK[:-1], ROOF + " "]):
        assert main([*apply, *changed]) == 2
        assert json.loads(capsys.readouterr().out)["refused"]
        assert trip.read_bytes() == EVENING.read_bytes()
    assert main([*apply, *ASK]) == 0
    assert json.loads(capsys.readouterr().out) == {**shown, "written": True}
    expected = json.loads(EVENING.read_bytes())
    expected["facts"] += json.loads(NOTICE.read_bytes())["facts"]
    assert json.loads(trip.read_bytes()) == expected
    assert main(["check", str(trip), *ASK, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == shown["after"]


@pytest.mark.parametrize(
    ("variant", "side"),
    [
        (BAR.replace("blues-bar", "other"), "Before"),
        (BAR.replace("hear-set", "bar-closed"), "After"),
        (BAR.replace('"id":', '"id":"twice","id":', 1), "Before"),
    ],
)
def test_the_same_question_must_be_valid_on_both_sides(
    capsys: pytest.CaptureFixture[str], variant: str, side: str
) -> None:
    assert main(["preview", str(EVENING), str(NOTICE), "--variant", variant, "--json"]) == 2
    refused = json.loads(capsys.readouterr().out)["refused"]
    assert side in refused[0] and "/variants/0" in refused[0]


def test_two_questions_about_the_same_set_need_separate_pins(
    capsys: pytest.CaptureFixture[str],
) -> None:
    second = json.loads(BAR)
    second["id"] = "later"
    second["name"] = "Dinner before the stronger set"
    second["pins"].insert(0, json.loads(ROOF)["pins"][0])
    args = ["preview", str(EVENING), str(NOTICE), "--json", "--variant", BAR, "--variant"]
    assert main([*args, json.dumps(second)]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "refused": [
            "Before: /variants/1/pins/1: the id hear-set is already used at /variants/0/pins/0."
            " Give this PIN its own id."
        ]
    }
    second["pins"][1]["id"] = "hear-after-dinner"
    assert main([*args, json.dumps(second)]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert [v["id"] for v in shown["before"]["variants"]] == ["bar", "later"]
    assert [v["id"] for v in shown["after"]["variants"]] == ["bar", "later"]
    assert shown["written"] is False


def test_the_rooftop_still_works_but_dinner_may_run_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    change = tmp_path / "later.json"
    fact = {
        "id": "long-dinner",
        "option": "dinner-pizzeria",
        "contingent_duration": {"shortest": "PT1H30M", "longest": "PT2H15M"},
        "at": "2027-05-14T10:00:00-05:00[America/Chicago]",
    }
    change.write_text(json.dumps({"facts": [fact]}))
    args = ["preview", str(EVENING), str(change), *ASK]
    assert main(args) == 0
    lines = capsys.readouterr().out.split("Records to append")[0].splitlines()
    assert [s for s in lines if "timing at risk" in s] == [
        "VARIANT roof — Dinner and the rooftop band: FEASIBLE → FEASIBLE (timing at risk)"
    ]
    assert main([*args, "--json"]) == 0
    impact = json.loads(capsys.readouterr().out)["impact"]
    assert [s["robust"] for s in impact["before"]["variants"]] == [True, True]
    assert [s["robust"] for s in impact["after"]["variants"]] == [True, False]
