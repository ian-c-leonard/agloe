"""Adding a second timing question leaves the first appointment to verify."""

import json
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import File, asking, load
from tests.stories import (
    Document,
    cutoff,
    lasts,
    lock,
    made,
    starts_at,
    stays,
    takes,
    trip_document,
    trip_ends,
    way_between,
)
from tests.test_variants import variant


def morning() -> Document:
    hotel = {"text": "The hotel suggests 10:10", "evidence": "assumed"}
    estimate = {"text": "The visit usually lasts half an hour", "evidence": "estimated"}
    return trip_document(
        ["alex"],
        ["hall", "shop", "loft"],
        [
            stays("reading", "hall"),
            stays("workshop", "shop"),
            stays("visit", "loft"),
            stays("concert", "hall"),
        ],
        [
            starts_at("reading", 9, 30),
            lasts("reading", "PT30M"),
            cutoff("reading", "PT0S"),
            {**starts_at("workshop", 10, 10), "source": hotel},
            lasts("workshop", "PT30M"),
            starts_at("visit", 10, 50),
            takes("cross", "PT5M"),
            takes("climb", "PT5M"),
            {**lasts("visit", "PT30M"), "source": estimate},
            {**starts_at("concert", 12), "source": {"text": "A guess", "evidence": "assumed"}},
        ],
        [lock("reading", "alex"), lock("workshop", "alex")],
        ways=[way_between("cross", "hall", "shop"), way_between("climb", "shop", "loft")],
    )


def checked(file: File) -> dict[str, Any]:
    direct = answers.check(file)
    solver = compiler.check(file)
    assert direct == solver
    assert report.as_json(file, direct) == report.as_json(file, solver)
    assert report.as_text(file, direct) == report.as_text(file, solver)
    return report.as_json(file, direct)


def test_the_estimate_in_a_separate_question_stays_out_of_the_main_report() -> None:
    visit = variant("longer", ("add-visit", "visit", ("alex",)))
    file = asking(load(morning()), [json.dumps(visit)])
    doc = checked(file)
    assert doc["missing"] == [[{"option": "workshop", "what": "cutoff", "at_most": "PT5M"}]]
    assert doc["verify"] == ["workshop-time"]
    extra = doc["variants"][0]["report"]
    assert extra["answer"] == doc["answer"] == "UNDETERMINED"
    assert extra["missing"] == [
        [
            {"option": "workshop", "what": "cutoff", "at_most": None},
            {"option": "visit", "what": "cutoff", "at_most": None},
        ]
    ]
    assert extra.get("verify") == ["workshop-time", "visit-length"]


@pytest.mark.parametrize("missing", ["start", "duration", "cutoff"])
def test_check_the_other_times_of_the_same_appointment(missing: str) -> None:
    doc = morning()
    doc["decisions"].extend([lock("visit", "alex"), made(trip_ends(11, 35), "alex")])
    doc["facts"] = [f for f in doc["facts"] if f.get("option") != "visit" or "needs_right" in f]
    for field, fact in [
        ("start", starts_at("visit", 10, 50)),
        ("duration", lasts("visit", "PT30M")),
        ("cutoff", cutoff("visit", "PT0S")),
    ]:
        if field != missing:
            doc["facts"].append(
                {**fact, "id": field, "source": {"text": field, "evidence": "estimated"}}
            )
    result = checked(load(doc))
    assert result["answer"] == "UNDETERMINED"
    assert [(q["option"], q["what"]) for q in result["missing"][0]] == [
        ("workshop", "cutoff"),
        ("visit", missing),
    ]
    assert result.get("verify") == [
        "workshop-time",
        *(key for key in ("start", "duration", "cutoff") if key != missing),
    ]


def test_follow_a_counted_time_but_drop_the_assumption_after_confirmation() -> None:
    doc = morning()
    doc["decisions"].append(lock("visit", "alex"))
    workshop = next(row for row in doc["facts"] if row["id"] == "workshop-time")
    workshop["starts_at"] = {"length": "PT1H50M", "before": "start", "of": "concert"}
    workshop["source"]["evidence"] = "confirmed"
    linked = checked(load(doc))
    assert linked.get("verify") == ["visit-length", "concert-time"]

    doc["facts"].append(
        {
            **starts_at("concert", 12),
            "id": "confirmed",
            "source": {"text": "Doors confirmed", "evidence": "confirmed"},
            "replaces": ["concert-time"],
        }
    )
    confirmed = checked(load(doc))
    assert confirmed["missing"] == linked["missing"]
    assert confirmed["verify"] == ["visit-length"]
