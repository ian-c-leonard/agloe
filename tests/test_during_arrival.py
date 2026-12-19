"""Reaching the station and being free there can happen at different times."""

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.file import File
from tests.stories import cutoff, lasts, lock, moves, starts_at, stays, trip


def words(file: File, answer: Answer = Answer.FEASIBLE) -> str:
    checked = answers.check(file)
    assert checked.answer is answer
    assert checked == compiler.check(file)
    return report.as_text(file, checked)


def test_arrival_does_not_require_time_for_boarding() -> None:
    options = [stays("call", "station"), moves("train", "station", "home")]
    facts = [
        starts_at("call", 16, 10),
        lasts("call", "PT10M"),
        starts_at("train", 17),
        lasts("train", "PT1H"),
        cutoff("train", "PT45M"),
    ]
    decisions = [lock("call", "sam"), lock("train", "alex", "sam")]

    def plan() -> File:
        return trip(["alex", "sam"], ["station", "home"], options, facts, decisions)

    text = words(plan())
    assert "train, alex and sam. Be at station by 4:15 pm.\n" in text
    assert "WARNING" not in text
    options.append(stays("boarding", "station"))
    facts.extend([starts_at("boarding", 16, 15), lasts("boarding", "PT45M")])
    decisions.append(lock("boarding", "alex", "sam"))
    words(plan(), Answer.INFEASIBLE)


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
