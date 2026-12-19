"""The evidence for waiting can matter as much as the evidence for buying."""

import json
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import load
from tests.stories import (
    EXAMPLES,
    Document,
    at,
    cap,
    cutoff,
    lock,
    needs_no_right,
    offer,
    starts_at,
    stays,
    trip,
)
from tests.test_bets import THURSDAY, a_show_and_a_meal, bets_of


def ticket(story: str) -> Document:
    doc: Document = json.loads((EXAMPLES / "a-ticket" / f"{story}.json").read_text())
    return doc


def checked(doc: Document) -> tuple[dict[str, Any], str]:
    file = load(doc)
    direct = answers.check(file)
    solver = compiler.check(file)
    assert direct == solver
    assert report.as_json(file, direct) == report.as_json(file, solver)
    assert report.as_text(file, direct) == report.as_text(file, solver)
    return report.as_json(file, direct), report.as_text(file, direct)


@pytest.mark.parametrize(
    ("story", "bet"),
    [
        ("the-length-comes-out-on-friday", True),
        ("the-length-comes-out-on-wednesday", False),
        ("a-second-seller-stays-open", False),
    ],
)
def test_check_the_dates_even_if_the_person_can_wait(story: str, bet: bool) -> None:
    doc = ticket(story)
    before, _ = checked(doc)
    to_check = ["skydeck-time", "skydeck-programme", "skydeck-tickets"]
    if story == "a-second-seller-stays-open":
        to_check.append("skydeck-at-the-door")
    to_check += ["lunch-time", "walk-from-tower-length"]
    for fact in doc["facts"]:
        if fact["id"] in to_check:
            fact["source"] = {"evidence": "estimated", "text": fact["id"]}
    after, words = checked(doc)
    assert after["missing"] == before["missing"]
    (case,) = after["missing"]
    assert case[0]["at_most"] == "PT1H55M"
    assert ("bets" in case[0]) is bet
    assert after.get("verify") == to_check
    for name in to_check:
        assert f"Verify {name} " in words


def test_follow_the_sellers_expiry_to_the_estimate_but_skip_an_unrelated_time() -> None:
    doc = ticket("a-second-seller-stays-open")
    seller = next(f for f in doc["facts"] if f["id"] == "skydeck-at-the-door")
    seller["offer"]["expires"] = {"length": "PT1H", "before": "start", "of": "desk"}
    for name in ("desk", "other"):
        doc["options"].append({"id": name, "name": name, "place": doc["options"][0]["place"]})
        doc["facts"].append(
            {
                "id": name + "-opens",
                "option": name,
                "starts_at": "2027-05-14T18:00:00-05:00[America/Chicago]",
                "at": seller["at"],
                "source": {"evidence": "assumed", "text": "Draft hours"},
            }
        )
    data, _ = checked(doc)
    assert "bets" not in data["missing"][0][0]
    assert data.get("verify") == ["desk-opens"]
    doc["facts"][-2]["source"]["evidence"] = "confirmed"
    assert "verify" not in checked(doc)[0]


@pytest.mark.parametrize("ceiling", [64, 70])
def test_the_plan_can_need_the_first_sale_even_when_the_second_sets_the_deadline(
    ceiling: int,
) -> None:
    doc = ticket("a-second-seller-stays-open")
    seller = next(f for f in doc["facts"] if f["id"] == "skydeck-at-the-door")
    seller["offer"]["expires"] = "2027-05-14T08:00:00-05:00[America/Chicago]"
    seller["source"] = {"evidence": "estimated", "text": "Hours at the door"}
    doc["decisions"].append(
        {**cap("trip-money", f"{ceiling}.00 USD"), "by": "alex", "at": doc["decisions"][0]["at"]}
    )
    data, words = checked(doc)
    (bet,) = data["missing"][0][0]["bets"]
    assert bet["offer"] == "skydeck-tickets"
    assert bet["before"] == seller["offer"]["expires"]
    assert "has to buy from skydeck-tickets before 5:00 pm on Thursday" in words
    assert "Another OFFER expires at 8:00 am on Friday" in words
    assert "Check that it works for Sam before letting skydeck-tickets go." in words
    assert data.get("verify") == ["skydeck-at-the-door"]

    clock = next(f for f in doc["facts"] if f["id"] == "today")
    clock["now"] = bet["expires"]
    later, _ = checked(doc)
    # The same later expiry, but only the larger cap still buys the 38 USD ticket.
    assert later["missing"][0][0]["at_most"] == ("PT1H55M" if ceiling == 70 else None)


def test_a_time_outside_the_plan_can_set_the_limit_through_the_end_of_the_trip() -> None:
    source = {"text": "Draft programme", "evidence": "estimated"}
    file = trip(
        ["sam"],
        ["track"],
        [stays("race", "track"), stays("final", "track")],
        [
            starts_at("race", 12),
            cutoff("race", "PT0S"),
            needs_no_right("race"),
            {**starts_at("final", 16), "source": source},
        ],
        [
            lock("race", "sam"),
            {"id": "leave", "trip_ends_at": {"length": "PT1H", "before": "start", "of": "final"}},
        ],
        rights=True,
    )
    result = answers.check(file)
    assert result.missing[0][0].at_most == 3 * 60 * 60
    data = report.as_json(file, result)
    assert data == report.as_json(file, compiler.check(file))
    assert data.get("verify") == ["final-time"]


def test_sam_has_to_buy_the_visit_early_but_can_wait_to_buy_the_meal() -> None:
    later = offer("meal", 1, id="later-meal", expires=at(17, day=14))
    later["source"] = {"evidence": "estimated", "text": "Later meal"}
    file = a_show_and_a_meal(
        offer("meal", 1, expires=THURSDAY), offer("other-show", 1), later, meal=19, show=16
    )
    result = answers.check(file)
    assert [b.offer for b in bets_of(result)] == ["visit-offer"]
    data = report.as_json(file, result)
    assert data == report.as_json(file, compiler.check(file))
    assert data.get("verify") == ["later-meal"]
