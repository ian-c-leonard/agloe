"""Reaching the station and being free there can happen at different times."""

from typing import Any, cast

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import File
from tests.stories import at, cutoff, lasts, lock, moves, starts_at, stays, trip


def words(file: File, answer: Answer = Answer.FEASIBLE) -> str:
    checked = answers.check(file)
    assert checked.answer is answer
    assert checked == compiler.check(file)
    return report.as_text(file, checked)


def call_at_station(length: str = "PT10M", *, boarding: bool = False) -> File:
    options = [stays("call", "station"), moves("train", "station", "home")]
    facts = [
        starts_at("call", 16, 10),
        lasts("call", length),
        starts_at("train", 17),
        lasts("train", "PT1H"),
        cutoff("train", "PT45M"),
    ]
    decisions = [lock("call", "sam"), lock("train", "alex", "sam")]

    if boarding:
        options.append(stays("boarding", "station"))
        facts.extend([starts_at("boarding", 16, 15), lasts("boarding", "PT45M")])
        decisions.append(lock("boarding", "alex", "sam"))
    return trip(["alex", "sam"], ["station", "home"], options, facts, decisions)


def test_arrival_does_not_require_time_for_boarding() -> None:
    text = words(call_at_station())
    assert "train, alex and sam. Be at station by 4:15 pm. Check who needs to be free then." in text
    assert "sam is due to finish call at 4:20 pm." in text
    assert "WARNING" not in text
    words(call_at_station(boarding=True), Answer.INFEASIBLE)


@pytest.mark.parametrize(
    ("length", "shown"),
    [("PT4M59S", False), ("PT5M", False), ("PT5M1S", True)],
)
def test_the_activity_must_still_be_in_progress_at_the_deadline(length: str, shown: bool) -> None:
    file = call_at_station(length)
    text = words(file)
    assert ("Someone is still busy at an arrival deadline." in text.splitlines()[0]) is shown
    assert ("Check who needs to be free then." in text) is shown
    doc = cast("dict[str, Any]", report.as_json(file, compiler.check(file)))
    call, train = doc["itinerary"]
    assert "at_arrival" not in call
    if shown:
        assert train["at_arrival"] == [
            {"option": "call", "persons": ["sam"], "at": at(16, 15), "end": call["end"]}
        ]
    else:
        assert "at_arrival" not in train


def test_name_only_people_in_both_steps_even_when_their_activities_differ() -> None:
    file = trip(
        ["alex", "sam", "lee"],
        ["station", "home"],
        [stays("tea", "station"), stays("call", "station"), moves("train", "station", "home")],
        [
            starts_at("tea", 16),
            lasts("tea", "PT25M"),
            starts_at("call", 16, 15),
            lasts("call", "PT5M"),
            starts_at("train", 17),
            lasts("train", "PT1H"),
            cutoff("train", "PT45M"),
        ],
        [lock("tea", "lee", "alex"), lock("call", "sam"), lock("train", "alex", "sam")],
    )
    text = words(file)
    assert "alex is due to finish tea at 4:25 pm." in text
    assert "sam is due to finish call at 4:20 pm." in text
    doc = cast("dict[str, Any]", report.as_json(file, compiler.check(file)))
    assert doc["itinerary"][-1]["at_arrival"] == [
        {"option": "tea", "persons": ["alex"], "at": at(16, 15), "end": at(16, 25)},
        {"option": "call", "persons": ["sam"], "at": at(16, 15), "end": at(16, 20)},
    ]


@pytest.mark.parametrize("margin", [None, "PT0S"])
def test_only_a_known_positive_margin_gives_an_arrival_time(margin: str | None) -> None:
    facts = [starts_at("show", 17), lasts("show", "PT1H")]
    if margin is not None:
        facts.append(cutoff("show", margin))
    file = trip(["sam"], ["hall"], [stays("show", "hall")], facts, [lock("show", "sam")])
    assert "Be at " not in words(file)


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        ("2027-01-01T00:15:00+00:00[UTC]", "by 11:30 pm on 31 December 2026"),
        ("2027-11-07T01:15:00-06:00[America/Chicago]", "by 1:30 am (UTC-5)"),
        ("2027-03-14T03:15:00-05:00[America/Chicago]", "by 1:30 am (UTC-6)"),
        ("0001-01-01T00:00:00+00:00[UTC]", "at least 45 min before the start"),
    ],
)
def test_count_back_in_elapsed_time(start: str, expected: str) -> None:
    when = starts_at("train", 17)
    when["starts_at"] = start
    file = trip(
        ["sam"],
        ["station", "home"],
        [moves("train", "station", "home")],
        [when, lasts("train", "PT1H"), cutoff("train", "PT45M")],
        [lock("train", "sam")],
    )
    line = words(file).splitlines()[3]
    assert line.endswith(f"Be at station {expected}.")
    if "UTC-6" in expected:
        assert "3:15 am to 4:15 am (UTC-5)" in line
