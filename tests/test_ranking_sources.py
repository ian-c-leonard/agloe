"""A dance is on. Does anyone teach the steps?"""

from typing import Any

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import File, read
from tests.stories import (
    EXAMPLES,
    cutoff,
    every,
    lasts,
    lock,
    must,
    satisfies,
    starts_at,
    stays,
    trip,
)
from tests.test_limits import a_day
from tests.test_variants import asked, variant

DANCE = "dance-gives-instruction"


def evening(degree: int, evidence: str, *updates: dict[str, Any], booked: bool = False) -> File:
    dance = satisfies("dance", "instruction", degree)
    dance["source"] = {"evidence": evidence, "text": "About instruction at the dance"}
    start = starts_at("dance", 19)
    start["source"] = {"evidence": "confirmed", "text": "The dance starts at seven"}
    return trip(
        ["sam"],
        ["hall"],
        [stays("dance", "hall"), stays("class", "hall")],
        [
            start,
            starts_at("class", 19),
            lasts("dance", "PT1H"),
            lasts("class", "PT1H"),
            cutoff("dance", "PT0S"),
            cutoff("class", "PT0S"),
            satisfies("class", "instruction", 7),
            dance,
            every("instruction"),
            *updates,
        ],
        [lock("dance", "sam"), lock("class", "sam")] if booked else [],
        wants=[must("instruction", likes=["sam"])],
    )


@pytest.mark.parametrize(("degree", "winner"), [(9, "dance"), (0, "class")])
@pytest.mark.parametrize("evidence", ["assumed", "estimated"])
def test_the_guess_can_put_either_visit_first(degree: int, winner: str, evidence: str) -> None:
    file = asked(evening(degree, evidence), variant("lesson", ("pin", "class", ("sam",))))
    ranked = compiler.rank(file)
    assert ranked is not None and ranked.sure and optimizer.rank(file) == ranked
    assert [step.option for step in ranked.report.itinerary] == [winner]
    beside = compiler.side_by_side(file)
    assert optimizer.side_by_side(file) == beside
    words = optimizer_report.as_text(file, ranked, variants=beside)
    trip_text, lesson = words.split("VARIANT lesson:", 1)
    for section in (trip_text.split("\n\n", 1)[0], lesson):
        assert "first for sure" not in section
        assert evidence in section and DANCE in section
        assert report.record_in_words(file, DANCE) in section
    data: dict[str, Any] = optimizer_report.as_json(file, ranked, variants=beside)
    assert data["first"]["sure"] is True
    assert data["verify_ratings"] == [DANCE]
    assert data["report"].get("verify", []) == ([DANCE] if degree else [])


@pytest.mark.parametrize("replace", [True, False])
def test_a_correction_retires_the_guess(replace: bool) -> None:
    confirmed = {
        **satisfies("dance", "instruction", 0),
        "id": "answer",
        **({"replaces": [DANCE]} if replace else {}),
        "source": {"text": "Dancing only", "evidence": "confirmed"},
    }
    file = evening(9, "assumed", confirmed)
    ranked = compiler.rank(file)
    assert ranked is not None and ranked.sure and optimizer.rank(file) == ranked
    assert [step.option for step in ranked.report.itinerary] == ["class"]
    assert "verify_ratings" not in optimizer_report.as_json(file, ranked)
    assert "first for sure" in optimizer_report.as_text(file, ranked).splitlines()[0]


def test_keep_all_ratings_in_order_even_when_the_summary_is_short() -> None:
    museums = ("science", "art", "history")
    facts = [
        {
            **satisfies(name, "museum", degree),
            "source": {"text": "A first impression", "evidence": "estimated"},
        }
        for degree, name in enumerate(museums)
    ]
    file = a_day(*facts, every("museum"), wants=(must("museum", likes=["sam"]),))
    ranked = compiler.rank(file)
    assert ranked is not None and ranked == optimizer.rank(file)
    ids = [f"{name}-gives-museum" for name in museums]
    assert optimizer_report.as_json(file, ranked)["verify_ratings"] == ids
    heading = optimizer_report.as_text(file, ranked).split("\n\n", 1)[0]
    assert heading.index(ids[0]) < heading.index(ids[1])
    assert "Other ratings to check: 1" in heading


@pytest.mark.parametrize(
    "example", ["a-gallery-hop/two-nobody-knows", "a-cheap-flight/no-rate-yet"]
)
def test_an_open_question_can_raise_the_best_score(example: str) -> None:
    file = read(EXAMPLES / (example + ".json"))
    ranked = compiler.rank(file)
    assert ranked and ranked.sure and ranked.unknowns and ranked == optimizer.rank(file)
    first = optimizer_report.as_text(file, ranked).splitlines()[0]
    assert "first for sure" not in first
    assert "An open question could raise the best SCORE." in first
    assert "verify_ratings" not in optimizer_report.as_json(file, ranked)


def test_review_the_same_guess_when_unlocking_either_visit() -> None:
    file = evening(9, "estimated", booked=True)
    result = compiler.check(file)
    assert "verify_ratings" not in optimizer_report.as_json(file, result)
    fixes = compiler.repair(file)
    assert len(fixes.fixes) == 2 and optimizer.repair(file) == fixes
    words = optimizer_report.as_text(file, result, fixes).split("The COMPILER's report", 1)[0]
    for number in (1, 2):
        section = words.split(f"Fix {number}:", 1)[1].split("Fix ", 1)[0]
        assert DANCE in section and "first for sure" not in section
    assert optimizer_report.as_json(file, result, fixes)["verify_ratings"] == [DANCE]
