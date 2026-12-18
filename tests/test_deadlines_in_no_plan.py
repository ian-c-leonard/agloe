"""A DEADLINE that no plan needs: where no plan that might work has anybody in an OPTION of
its BOOKING or its OFFER, its line says so. It is listed all the same."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer, reference, report
from agloe.answers import Answer, Report
from agloe.file import File, asking, load, read
from tests.stories import EXAMPLES

LATE_SHOW = EXAMPLES / "the-room" / "a-late-show-instead.json"
ON_SALE = EXAMPLES / "a-ticket" / "on-sale-from-tuesday.json"
NOBODY_IN_THE_BOAT = " No plan that might work has anybody in River boat."


def checked(file: File) -> Report:
    """The Report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def document(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def with_a_boat(locked: bool = True, unsaid: tuple[str, ...] = ()) -> File:
    """The Skydeck tickets go on sale on Tuesday, and a river boat at 10:00 am on Saturday has
    seats that go on sale on Wednesday. Alex and Sam are in the Skydeck visit then, and Jo,
    where ``locked``, in the gallery talk: nobody can be on the boat. The FACTs in ``unsaid``
    are left out."""
    file = document(ON_SALE)
    file["options"].append({"id": "boat", "name": "River boat", "place": "park"})
    found = "2027-05-02T10:00:00-05:00[America/Chicago]"
    file["facts"] += [
        {
            "id": "boat-time",
            "option": "boat",
            "starts_at": "2027-05-15T10:00:00-05:00[America/Chicago]",
            "at": found,
        },
        {"id": "boat-length", "option": "boat", "duration": "PT1H", "at": found},
        {"id": "boat-needs-a-seat", "option": "boat", "needs_right": True, "at": found},
        {
            "id": "boat-seats",
            "offer": {
                "options": ["boat"],
                "places": 4,
                "prices": [{"amount": "20.00", "currency": "USD"}],
                "opens": "2027-05-12T09:00:00-05:00[America/Chicago]",
            },
            "at": found,
        },
    ]
    file["facts"] = [fact for fact in file["facts"] if fact["id"] not in unsaid]
    if not locked:
        file["decisions"] = [
            each for each in file["decisions"] if each["id"] != "lock-gallery-talk"
        ]
    return load(file)


def deadlines(file: File, found: Report) -> list[dict[str, object]]:
    """The DEADLINEs of the report as JSON."""
    return cast("list[dict[str, object]]", report.as_json(file, found)["deadlines"])


def deadline_lines(file: File, found: Report) -> list[str]:
    return [
        line
        for line in report.as_text(file, found).splitlines()
        if line.startswith("  ")
        and (" goes on sale." in line or " expires." in line or "a term for" in line)
    ]


def test_a_room_unused_with_the_show_can_still_be_the_fallback() -> None:
    written = document(LATE_SHOW)
    written["decisions"][-1]["lock"] = ["late-show", "night"]
    pin = {"id": "sleep", "lock": "night", "persons": ["alex"]}
    stay = {"id": "stay", "name": "Use the room", "pins": [pin]}
    file = asking(load(written), [json.dumps(stay)])
    found = checked(file)
    assert found.firsts == (("lock-late-show", "late-show"),)
    assert found.in_no_plan == ("room",)
    assert deadlines(file, found)[0]["in_no_plan"] is True
    (fallback,) = found.variants
    assert fallback.report.answer is Answer.FEASIBLE
    assert fallback.report.firsts == (("lock-late-show", "night"),)
    assert deadline_lines(file, found)[0].endswith(
        " With the LOCK choices above fixed, no plan that might work has anybody in"
        " Night at the hotel."
    )
    ranked = optimizer.rank(file, 1)
    assert ranked is not None and compiler.rank(file, 1) == ranked
    assert ranked.report.in_no_plan == ("room",)
    assert ranked.report.firsts == found.firsts


def test_a_booking_that_no_plan_uses_is_named() -> None:
    """Alex chose the late show over the night at the hotel: no plan has anybody in the night,
    and the room is still free to cancel until Wednesday."""
    file = read(LATE_SHOW)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.in_no_plan == ("room",)
    (line,) = deadline_lines(file, found)
    assert line.endswith(" No plan that might work has anybody in Night at the hotel.")
    (deadline,) = deadlines(file, found)
    assert deadline["in_no_plan"] is True


def test_a_booking_that_a_plan_uses_is_not_named() -> None:
    file = read(EXAMPLES / "the-room" / "on-monday.json")
    found = checked(file)
    assert found.in_no_plan == ()
    assert not any("No plan that might work" in line for line in deadline_lines(file, found))
    assert all("in_no_plan" not in each for each in deadlines(file, found))


def test_an_offer_that_no_plan_buys_from_is_named() -> None:
    file = with_a_boat()
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.in_no_plan == ("boat-seats",)
    lines = deadline_lines(file, found)
    assert [line.endswith(NOBODY_IN_THE_BOAT) for line in lines] == [False, True, False]


def test_an_offer_that_a_plan_might_buy_from_is_not_named() -> None:
    """Without the LOCK of the gallery talk, Jo can take the boat."""
    found = checked(with_a_boat(locked=False))
    assert found.answer is Answer.FEASIBLE
    assert found.in_no_plan == ()


def test_a_trip_that_might_work_names_them_too() -> None:
    """Nobody knows whether Jo needs a ticket for the gallery talk: the TRIP might work, and
    nobody can be on the boat in any plan."""
    found = checked(with_a_boat(unsaid=("talk-is-walk-up",)))
    assert found.answer is Answer.UNDETERMINED
    assert found.in_no_plan == ("boat-seats",)


def test_an_infeasible_trip_names_none() -> None:
    file = read(EXAMPLES / "the-room" / "cannot-work.json")
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert found.in_no_plan == ()


def test_a_variant_names_none() -> None:
    """The report on a VARIANT lists no DEADLINEs of its own."""
    pin = {
        "id": "jo-boat",
        "name": "Jo on the boat",
        "pins": [{"id": "jo-on-it", "lock": "boat", "persons": ["jo"]}],
    }
    file = asking(with_a_boat(locked=False), [json.dumps(pin)])
    found = checked(file)
    assert found.in_no_plan == ()
    (supposed,) = found.variants
    assert supposed.report.in_no_plan == ()


def test_the_ranking_names_them_with_the_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    """The report on the plan that the OPTIMIZER shows first names them as a check does. The
    solver works out which: the rules do not try every plan of the TRIP for each."""
    file = with_a_boat()
    by_the_rules = optimizer.rank(file, 1)

    def every_plan(*_: object) -> bool:
        raise AssertionError("every plan was tried by the rules")

    monkeypatch.setattr(reference, "any_works", every_plan)
    ranked = compiler.rank(file, 1)
    assert by_the_rules is not None and ranked is not None
    assert ranked.report.in_no_plan == by_the_rules.report.in_no_plan == ("boat-seats",)
