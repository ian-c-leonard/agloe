"""A traveler brief and receipts give the expected answers, independently of the checker."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from agloe.changes import review
from tests.test_changes import STORY

WEEKEND = STORY / "weekend"


def test_the_note_keeps_the_pier_walk_separate_from_the_route_inside_the_hotel() -> None:
    story = (WEEKEND / "README.md").read_text()
    home = (WEEKEND.parents[2] / "pages/index.html").read_text()
    note = story.split("> Friday 14 May", 1)[1].split("\n", 1)[0]
    assert "Jo and Lee" in note and "25 minutes" in note
    assert "Sam" in note and "step-free" in note
    assert 'name="call" value="reply"' in home
    reply = home.split('data-call="reply">', 1)[1].split("</p>", 1)[0]
    lunch = json.loads((WEEKEND / "later.json").read_text())["facts"][0]
    table = datetime.fromisoformat(lunch["starts_at"].split("[")[0])
    lobby = table.replace(hour=11, minute=55)
    arrival = lobby + timedelta(minutes=8)
    assert table.replace(minute=0) < arrival < table
    for text in (story, reply):
        assert "eight minutes" in text and "step-free" in text
        assert all(t.strftime("%H:%M") in text for t in (lobby, arrival, table))


def test_the_home_page_asks_about_the_same_lunch_at_two_different_moments() -> None:
    """Friday's advice protects the walk. Saturday's message settles where everyone is."""
    root = WEEKEND.parents[2]
    home = (root / "pages/index.html").read_text()
    assert 'id="lunch"' in home
    section = home.split('id="lunch"', 1)[1].split("</section>", 1)[0]
    friday = section.split('data-call="friday">', 1)[1].split("</p>", 1)[0]
    saturday = section.split('data-call="saturday">', 1)[1].split("</p>", 1)[0]
    assert "Keep 12:05" in friday and "Jo and Lee" in friday and "25 minutes" in friday
    assert "11:40" in friday and "noon" in saturday and "all four" in saturday.lower()
    assert "11:55" in section and "at the hotel" in saturday
    assert "Sam" in saturday and "step-free" in saturday
    assert "docs/walkthrough/weekend/README.md#try-it-with-your-agent" in section
    assert "11:55" in (WEEKEND / "README.md").read_text()

    # The party can actually be there by 11:55. At the slow end only 12:05 works.
    facts = {row["id"]: row for row in json.loads((WEEKEND / "trip.json").read_text())["facts"]}
    assert facts["fishing-time"]["starts_at"].startswith("2027-05-15T10:00:")
    assert facts["fishing-length"]["duration"] == "PT1H40M"
    assert facts["to-pier-length"]["contingent_duration"] == {
        "shortest": "PT15M",
        "longest": "PT25M",
    }


def test_the_weekend_stays_within_budget_but_two_people_risk_missing_lunch(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    original = (WEEKEND / "trip.json").read_bytes()
    path.write_bytes(original)
    entry = WEEKEND / "arrival.json"
    initial = json.loads(review(path, entry, None, True))
    assert initial["before"]["answer"] == "UNDETERMINED"
    assert path.read_bytes() == original
    review(path, entry, initial["expect"], True)
    current = path.read_bytes()
    later = WEEKEND / "later.json"
    shown = json.loads(review(path, later, None, True))
    before, after = shown["before"], shown["after"]
    assert path.read_bytes() == current
    assert initial["after"] == before
    assert before["answer"] == after["answer"] == "FEASIBLE"
    assert not before["robust"] and after["robust"]
    lunches = [
        next(step for step in report["itinerary"] if step.get("option") == "lunch")
        for report in (before, after)
    ]
    assert [step["start"][11:16] for step in lunches] == ["12:00", "12:05"]
    assert all(step["persons"] == ["alex", "sam", "jo", "lee"] for step in lunches)
    walk = next(f for f in json.loads(original)["facts"] if f["id"] == "to-pier-length")
    assert walk["contingent_duration"]["longest"] == "PT25M"
    # The same five minutes violate both travel and arrival constraints.
    assert {(row["option"], tuple(row["persons"]), row["late"]) for row in before["at_worst"]} == {
        ("lunch", ("jo", "lee"), "PT5M")
    }
    assert "at_worst" not in after
    assert shown["impact"]["superseded"] == ["lunch-time"]
    assert shown["impact"]["before"]["robust"] is False
    assert shown["impact"]["after"]["robust"] is True
    assert not any(d.get("lock") == "return" for d in json.loads(original)["decisions"])
    for result in (before, after):
        (money,) = result["money"]["totals"]
        assert (money["paid"], money["to_buy"]) == ("160.00", "440.00")
        assert result["caps"][0]["left"] == "0.00"
        (rooms,) = result["to_buy"]
        assert len(rooms["places"]) == 2 and rooms["also_for"] == ["saturday"]
        assert result["in_words"][0]["words"] == "A step-free route throughout"
        (home,) = [step for step in result["itinerary"] if step.get("option") == "return"]
        assert home["persons"] == ["alex", "sam", "jo", "lee"]
    review(path, later, shown["expect"], True)
    quote = json.loads(review(path, WEEKEND / "price.json", None, True))
    assert quote["before"] == after
    assert quote["after"]["answer"] == "UNDETERMINED"
    assert quote["after"]["outranked"][-1]["fact"] == "rooms"
    assert quote["impact"]["superseded"] == ["rooms"]
    assert quote["impact"]["after"]["known_money"] == [
        {"currency": "USD", "paid": "160.00", "to_pay": "0"}
    ]
    overview = review(path, WEEKEND / "price.json", None, False).split("Records to append")[0]
    assert "160.00 paid" in overview and "440.00 still to buy" in overview
    assert "no plan to price" in overview and "rooms" in overview
