"""A DECISION can name the DECISIONs of its own kind that it replaces, as "A DECISION can also
name DECISIONs of its own kind that it replaces" says. Each is undone, and the DECISION that
replaces it holds."""

import json
from typing import Any, cast

import pytest
from jsonschema import ValidationError, validate

from agloe import report
from agloe.file import FileError, Lock, load, the_schema
from tests.stories import EXAMPLES
from tests.test_times_of_day import checked
from tests.test_view_lines import asked_about, lines_of

CAP = EXAMPLES / "a-ticket" / "within-the-cap.json"
LATER = "2027-05-09T10:00:00-05:00[America/Chicago]"
ALONE = "Sam has a cold, and stays at the hotel."


def refused(document: dict[str, Any]) -> str:
    with pytest.raises(FileError) as found:
        load(document)
    return str(found.value)


def with_cap(*decisions: dict[str, Any]) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(CAP.read_text())
    document["decisions"] += decisions
    return document


def alex_alone(**more: object) -> dict[str, Any]:
    """A LOCK of the Skydeck visit for Alex alone, in place of the one for Alex and Sam."""
    return {
        "id": "lock-skydeck-alex",
        "lock": "skydeck",
        "persons": ["alex"],
        "replaces": ["lock-skydeck"],
        "why": ALONE,
        "by": "alex",
        "at": LATER,
    } | more


def test_a_lock_that_another_replaces_is_undone_and_the_new_one_holds() -> None:
    file = load(with_cap(alex_alone()))
    locks = [each for each in file.decisions if isinstance(each, Lock)]
    assert Lock("lock-skydeck-alex", "skydeck", ("alex",)) in locks
    assert "lock-skydeck" not in {each.id for each in locks}
    found = checked(file)
    text = report.as_text(file, found)
    assert text.endswith(
        "  lock-skydeck: Alex and Sam take part in Skydeck visit. lock-skydeck-alex replaces it."
        f' Why: "{ALONE}"\n'
    )
    said = cast("dict[str, Any]", report.as_json(file, found))
    assert said["undone"] == [
        {"decision": "lock-skydeck", "by": "lock-skydeck-alex", "replaces": True, "why": ALONE}
    ]
    # The view ties the line to the OPTION, as for a LOCK that is undone.
    (lines,) = lines_of([asked_about(file)])
    assert lines[-2]["about"] and lines[-2]["text"].startswith("  lock-skydeck: ")


def test_a_cap_that_another_replaces_leaves_one_cap_for_the_budget() -> None:
    lower = {
        "id": "lower-cap",
        "budget": "trip-money",
        "spend_at_most": {"amount": "100.00", "currency": "USD"},
        "replaces": ["trip-cap"],
        "by": "alex",
        "at": LATER,
    }
    file = load(with_cap(lower))
    assert [each.decision.id for each in file.undone] == ["trip-cap"]
    assert checked(file).answer.value == "FEASIBLE"


def test_a_decision_replaces_only_earlier_decisions_of_its_own_kind() -> None:
    assert "a DECISION that replaces a LOCK states why" in refused(
        with_cap({k: v for k, v in alex_alone().items() if k != "why"})
    )
    assert "a DECISION does not replace itself" in refused(
        with_cap(alex_alone(replaces=["lock-skydeck-alex"]))
    )
    assert "trip-cap is not a DECISION of the same kind" in refused(
        with_cap(alex_alone(replaces=["trip-cap"]))
    )
    early = "2027-05-08T10:00:00-05:00[America/Chicago]"
    assert "lock-skydeck was made after this DECISION" in refused(with_cap(alex_alone(at=early)))
    undo = {"id": "no-lock", "undoes": "lock-skydeck", "why": ALONE, "by": "alex", "at": LATER}
    for both in ((alex_alone(), undo), (undo, alex_alone())):
        assert "another DECISION already undoes or replaces lock-skydeck" in refused(
            with_cap(*both)
        )
    document = with_cap()
    document["decisions"][0]["why"] = ALONE
    assert "only a DECISION that undoes or replaces another states why" in refused(document)


def test_the_published_schema_reserves_why_for_changes() -> None:
    schema = json.loads(the_schema())
    trip = with_cap()
    validate(trip, schema)
    trip["decisions"][0]["why"] = "We want to go together."
    with pytest.raises(ValidationError):
        validate(trip, schema)
    assert "only a DECISION that undoes or replaces another states why" in refused(trip)
    validate(with_cap(alex_alone()), schema)
    undo = {"id": "undo", "undoes": "lock-skydeck", "why": ALONE, "by": "alex", "at": LATER}
    validate(with_cap(undo), schema)


def test_two_decisions_that_replace_each_other_are_refused() -> None:
    document = with_cap(alex_alone(at="2027-05-08T10:05:00-05:00[America/Chicago]"))
    document["decisions"][0] |= {"replaces": ["lock-skydeck-alex"], "why": ALONE}
    assert "replaces a DECISION that replaces it" in refused(document)
