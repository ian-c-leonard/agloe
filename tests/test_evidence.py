"""What to check before acting on a report."""

import json
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import File, FileError, load
from tests.stories import (
    EXAMPLES,
    Document,
    cutoff,
    ends,
    flight_home,
    lasts,
    lock,
    needs_right,
    now,
    offer,
    starts_at,
    stays,
    trip,
    trip_starts,
    within,
)
from tests.test_limits import is_one_conflict
from tests.test_tied_starts import tied


def train(evidence: str) -> dict[str, Any]:
    return {
        "id": "estimate",
        "option": "blue-line",
        "duration": "PT60M",
        "at": "2027-05-09T09:00:00-05:00[America/Chicago]",
        "source": {"text": "Usual journey", "evidence": evidence},
    }


def test_the_operator_confirmation_holds_against_a_later_estimate() -> None:
    doc = flight_home()
    length = next(f for f in doc["facts"] if f["id"] == "train-length")
    length.update(duration="PT90M", source={"text": "Operator timetable", "evidence": "confirmed"})
    doc["facts"].append(train("estimated"))
    file = load(doc)
    found = answers.check(file)
    assert compiler.check(file) == found
    assert found.answer.value == "UNDETERMINED"
    shape = report.as_json(file, found)
    assert shape["outranked"] == [{"fact": "estimate", "by": "train-length", "replaced_by": []}]
    assert shape["sources"] == [
        {"fact": f["id"], "at": f["at"], **f["source"]} for f in [length, doc["facts"][-1]]
    ]
    text = report.as_text(file, found)
    assert "Operator timetable" in text and "Usual journey" in text
    assert "FACTs that a FACT found out later outranks" not in text
    doc["facts"][-1]["source"]["evidence"] = "confirmed"
    assert compiler.check(load(doc)).answer.value == "FEASIBLE"


@pytest.mark.parametrize("level", ["assumed", "estimated"])
def test_even_a_robust_plan_can_need_verification(level: str) -> None:
    doc = flight_home()
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "train-length"] + [train(level)]
    file = load(doc)
    found = answers.check(file)
    shape = report.as_json(file, found)
    assert shape["robust"] is True
    assert shape["verify"] == ["estimate"]
    assert "Verify" in report.as_text(file, found).splitlines()[0]
    doc["facts"][-1]["source"] = {"evidence": level}
    with pytest.raises(FileError):
        load(doc)


def at_the_rink(*more: Document) -> File:
    """Sam goes for an autograph half an hour before the match, then leaves."""
    return trip(
        ["sam"],
        ["rink"],
        [stays("autographs", "rink"), stays("match", "rink")],
        [
            tied("autographs", "PT30M", "before", "start", "match"),
            lasts("autographs", "PT15M"),
            cutoff("autographs", "PT0S"),
            {**starts_at("match", 10), "source": {"text": "Usual start", "evidence": "estimated"}},
            {**lasts("match", "PT2H"), "source": {"text": "Usual length", "evidence": "assumed"}},
            *more,
        ],
        [lock("autographs", "sam"), trip_starts(10)],
    )


def test_verify_the_start_that_gives_the_time_in_the_conflict() -> None:
    file = at_the_rink()
    found = answers.check(file)
    assert found == compiler.check(file)
    assert found.conflict == ("autographs-time", "lock-autographs", "trip-start")
    assert is_one_conflict(file, found.conflict)
    assert report.as_json(file, found)["verify"] == ["match-time"]
    words = report.as_text(file, found)
    assert "Verify match-time (estimated" in words
    assert "Verify match-length" not in words


def test_a_confirmed_start_settles_the_time_and_the_estimate_drops_out() -> None:
    file = at_the_rink(
        {
            **starts_at("match", 11),
            "id": "posted",
            "source": {"text": "At the rink", "evidence": "confirmed"},
        }
    )
    found = answers.check(file)
    assert found == compiler.check(file)
    assert found.answer.value == "FEASIBLE"
    assert "verify" not in report.as_json(file, found)
    assert "Verify" not in report.as_text(file, found)


def test_verify_every_estimate_that_fixes_a_window_once_in_file_order() -> None:
    """The sale follows the parade, which starts when the band starts playing. Sam only
    goes to the sale. Its two limits count from the same end."""
    after = {"after": "end", "of": "parade"}
    file = trip(
        ["sam"],
        ["square"],
        [stays(name, "square") for name in ("sale", "parade", "band")],
        [
            within(
                "sale",
                {
                    "earliest_start": {**after, "length": "PT0S"},
                    "latest_start": {**after, "length": "PT1H"},
                },
            ),
            lasts("sale", "PT30M"),
            cutoff("sale", "PT0S"),
            {**lasts("parade", "PT1H"), "source": {"text": "Pace", "evidence": "assumed"}},
            tied("parade", "PT0S", "after", "start", "band"),
            {**ends("band", 11), "source": {"text": "Set list", "evidence": "estimated"}},
            {**lasts("band", "PT30M"), "source": {"text": "Last year", "evidence": "assumed"}},
        ],
        [lock("sale", "sam")],
    )
    found = answers.check(file)
    assert found == compiler.check(file)
    assert [step.option for step in found.itinerary] == ["sale"]
    assert report.as_json(file, found)["verify"] == ["parade-length", "band-end", "band-length"]
    assert "Verify" in report.as_text(file, found).splitlines()[0]


def test_verify_the_times_that_fix_the_trip_and_the_offer_it_uses() -> None:
    """Ticket sales close before the first race. Sam goes to the second race and has to
    leave before the final. The estimate for an unused OFFER makes no difference."""
    before = {"length": "PT1H", "before": "start"}
    source = {"text": "Draft programme", "evidence": "estimated"}
    file = trip(
        ["sam"],
        ["track"],
        [stays(name, "track") for name in ("first", "second", "third", "final")],
        [
            starts_at("second", 12),
            lasts("second", "PT30M"),
            cutoff("second", "PT0S"),
            needs_right("second"),
            now(8),
            offer("second", 1, expires={**before, "of": "first"}),
            offer("third", 1, expires={**before, "of": "third"}),
            {**starts_at("first", 10), "source": source},
            {**starts_at("third", 14), "source": source},
            {**starts_at("final", 16), "source": source},
        ],
        [lock("second", "sam"), {"id": "leave", "trip_ends_at": {**before, "of": "final"}}],
        rights=True,
    )
    found = answers.check(file)
    assert found == compiler.check(file)
    assert [step.option for step in found.itinerary] == ["second"]
    assert report.as_json(file, found)["verify"] == ["first-time", "final-time"]
    text = report.as_text(file, found)
    assert text.count('"Draft programme"') == 1
    assert "    Verify first-time\n    third-time\n    Verify final-time\n" in text


def test_a_shared_citation_stops_where_the_evidence_changes() -> None:
    doc = flight_home()
    first, second, third, fourth, fifth, sixth = doc["facts"][:6]
    for fact in doc["facts"][:6]:
        fact["at"] = first["at"]
        fact["source"] = {"text": "Friday", "evidence": "confirmed"}
    third["source"]["evidence"] = "estimated"
    fourth["source"]["person"] = "alex"
    fifth["source"]["person"] = "sam"
    sixth["source"]["person"] = "sam"
    sixth["at"] = "2027-05-07T09:02:00-05:00[America/Chicago]"
    file = load(doc)
    found = compiler.check(file)
    assert found == answers.check(file)
    rows = [{"fact": f["id"], "at": f["at"], **f["source"]} for f in doc["facts"][:6]]
    assert report.as_json(file, found)["sources"] == rows
    text = report.as_text(file, found)
    assert text.count('"Friday"') == 5
    assert f'  2 FACTs (confirmed, found {first["at"]}) — "Friday"\n' in text
    assert f"    {first['id']}, {second['id']}\n" in text
    assert f"{third['id']} (estimated, found {third['at']})" in text
    assert '"Friday", "alex"' in text and '"Friday", "sam"' in text
    assert f"{sixth['id']} (confirmed, found {sixth['at']})" in text


@pytest.mark.parametrize(
    ("start", "count", "partial", "answer"),
    [("15:00", 2, [], "INFEASIBLE"), ("15:01", 1, ["2027-05-14"], "FEASIBLE")],
)
def test_the_first_night_starts_at_three(
    start: str, count: int, partial: list[str], answer: str
) -> None:
    doc = json.loads((EXAMPLES / "eight-hours-each-night/the-early-hike.json").read_text())
    decision = doc["decisions"][0]
    decision["trip_starts_at"] = decision["trip_starts_at"].replace("12:00", start)
    file = load(doc)
    found = answers.check(file)
    assert found.answer.value == answer
    assert report.as_json(file, found)["day_coverage"] == [
        {
            "want": "eight-hours",
            "zone": "America/Chicago",
            "count": count,
            "first": "2027-05-15" if partial else "2027-05-14",
            "last": "2027-05-15",
            "partial": partial,
        }
    ]
    if partial:
        assert "Excluded partial stretches on 2027-05-14" in report.as_text(file, found)
