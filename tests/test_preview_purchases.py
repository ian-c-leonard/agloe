"""When a sale changes, two working plans can call for different action today."""

import json
from pathlib import Path

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import load
from tests.stories import EXAMPLES

STORY = EXAMPLES.parent / "docs" / "walkthrough" / "purchases"
TICKET = EXAMPLES / "a-ticket" / "the-offer-ends-on-thursday.json"
BOAT = EXAMPLES / "booked-a-day-ahead" / "the-afternoon-boat.json"
GROUP = json.dumps(
    {
        "id": "both",
        "name": "Together",
        "pins": [{"id": "see", "lock": "skydeck", "persons": ["alex", "sam"]}],
    }
)


def summary(path: Path, proposal: Path, *questions: str) -> str:
    original = path.read_bytes()
    full = review(path, proposal, None, False, questions)
    assert path.read_bytes() == original
    return full.split("Records to append")[0]


def test_same_trip_same_money_earlier_deadline() -> None:
    change = STORY / "earlier.json"
    shown = json.loads(review(TICKET, change, None, True))
    for side, hour in (("before", "17:00"), ("after", "12:00")):
        checked = shown[side]
        assert checked["answer"] == "FEASIBLE"
        assert checked["to_buy"][0]["persons"] == ["sam"]
        assert checked["deadlines"][0]["at"][11:16] == hour
    assert shown["impact"]["before"] == shown["impact"]["after"]
    words = summary(TICKET, change)
    assert "TRIP" in words
    assert "Before" in words and "before 5:00 pm (America/Chicago)" in words
    assert "After" in words and "before 12:00 pm (America/Chicago)" in words
    assert words.count("Sam still has to buy") == 2
    assert "Alex still has to buy" not in words


def test_only_the_variant_would_need_the_extra_ticket(tmp_path: Path) -> None:
    doc = json.loads(TICKET.read_bytes())
    doc["decisions"][0]["persons"] = ["alex"]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(doc))
    assert "Sam still has to buy" not in summary(path, STORY / "earlier.json")
    words = summary(path, STORY / "earlier.json", GROUP)
    assert "VARIANT both" in words
    assert words.count("Sam still has to buy") == 2
    assert "before 12:00 pm (America/Chicago)" in words
    doc["facts"] = [row for row in doc["facts"] if row["id"] != "skydeck-needs-a-ticket"]
    path.write_text(json.dumps(doc))
    assert "if it needs one" in summary(path, STORY / "earlier.json", GROUP)


def test_same_offer_new_expiry_in_the_plan_shown() -> None:
    words = summary(BOAT, STORY / "later.json")
    assert "River boat tour at 3:00 pm (America/Chicago) on Friday 14 May 2027" in words
    assert "River boat tour at 10:00 am (America/Chicago) on Saturday 15 May 2027" in words
    assert "For this plan sales end at 3:00 pm (America/Chicago) on Thursday 13 May 2027" in words
    assert "For this plan sales end at 10:00 am (America/Chicago) on Friday 14 May 2027" in words
    assert "no evidence of a payment or refund" not in words
    # The sale rule in the general report still applies to any departure.
    data = json.loads(BOAT.read_bytes())
    sale = next(row["offer"] for row in data["facts"] if "offer" in row)
    sale["opens"] = {"length": "PT48H", "before": "start", "of": "boat"}
    file = load(data)
    checked = compiler.check(file)
    assert checked == answers.check(file)
    assert "For this plan sales start at 3:00 pm on Wednesday 12 May 2027" in report.as_text(
        file, checked
    )
    assert "24 h before River boat tour starts" in report.as_text(file, checked)


def test_a_day_of_elapsed_hours_across_a_clock_change(tmp_path: Path) -> None:
    data = json.loads(BOAT.read_bytes())
    windows = next(row for row in data["facts"] if row["id"] == "boat-times")
    sunday = "2027-11-07T09:00:00-06:00[America/Chicago]"
    windows["starts_within"] = [{"earliest_start": sunday, "latest_start": sunday}]
    trip = tmp_path / "sunday.json"
    trip.write_text(json.dumps(data))
    monday = "2027-11-08T09:00:00-06:00[America/Chicago]"
    later = dict(windows, id="monday", replaces=["boat-times"])
    later["starts_within"] = [{"earliest_start": monday, "latest_start": monday}]
    change = tmp_path / "monday.json"
    change.write_text(json.dumps({"facts": [later]}))
    words = summary(trip, change)
    assert "at 9:00 am (America/Chicago) on Sunday 7 November 2027" in words
    assert "sales end at 10:00 am (America/Chicago) on Saturday 6 November 2027" in words
    assert "at 9:00 am (America/Chicago) on Monday 8 November 2027" in words
    assert "sales end at 9:00 am (America/Chicago) on Sunday 7 November 2027" in words


def test_one_price_for_both_nights_and_no_change_to_repeat(tmp_path: Path) -> None:
    trip = EXAMPLES / "a-weekend-stay" / "the-weekend-is-offered.json"
    doc = json.loads(trip.read_bytes())
    offer = next(fact for fact in doc["facts"] if "offer" in fact)
    update = dict(offer, id="quoted", replaces=[offer["id"]])
    update["offer"]["prices"][0]["amount"] = "290.00"
    path = tmp_path / "quote.json"
    changes = [update]
    for fact in doc["facts"]:
        if "complete" in fact:
            fact["complete"]["offers"] = ["quoted"]
            changes.append(dict(fact, id=f"new-{fact['id']}", replaces=[fact["id"]]))
    path.write_text(json.dumps({"facts": changes}))
    words = summary(trip, path)
    assert words.count("Alex still has to buy") == 2
    assert words.count("Saturday night at the hotel") == 2

    # No change to the OFFER. A new reading of the clock alone changes nothing here.
    stamp = "2027-05-11T10:00:00-05:00[America/Chicago]"
    path.write_text(json.dumps({"facts": [{"id": "today", "now": stamp, "at": stamp}]}))
    assert "Alex still has to buy" not in summary(trip, path)


def test_a_repeated_question_keeps_the_unchanged_sale_once(tmp_path: Path) -> None:
    stamp = "2027-05-10T10:30:00-05:00[America/Chicago]"
    update = tmp_path / "now.json"
    update.write_text(json.dumps({"facts": [{"id": "later", "now": stamp, "at": stamp}]}))
    second = GROUP.replace('"both"', '"second"').replace('"see"', '"look"')
    words = summary(TICKET, update, GROUP, second)
    assert "VARIANT both" in words and "VARIANT second" in words
    assert words.count("Sam still has to buy") == 1
    assert "Before and after" in words and "before 5:00 pm (America/Chicago)" in words
    assert "Skydeck visit at 10:00 am (America/Chicago) on Saturday 15 May 2027" in words
    plain = summary(TICKET, update)
    assert "Sam still has to buy" not in plain
    assert "Time used for sales after — 10:30 am" in plain


def test_the_clock_that_actually_governs_the_sale(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    data = json.loads(TICKET.read_bytes())
    now = next(row for row in data["facts"] if "now" in row)
    now["source"] = {"text": "Sam at the desk", "evidence": "confirmed"}
    trip.write_text(json.dumps(data))
    stamp = "2027-05-13T17:00:00-05:00[America/Chicago]"
    later = {
        "id": "waiting",
        "at": stamp,
        "now": stamp,
        "source": {"text": "Suppose we wait", "evidence": "assumed"},
    }
    update = tmp_path / "waiting.json"
    update.write_text(json.dumps({"facts": [later]}))
    words = summary(trip, update, GROUP)
    assert "Time used for sales on both sides — 9:00 am (America/Chicago)" in words
    assert "FACT today, confirmed" in words
    assert "FACT today outranks waiting." in words
    assert "Sam still has to buy" in words

    assert "Time used for sales on both sides — 9:00 am" in summary(trip, update)

    # An explicit replacement in a hypothetical preview can test the later time.
    update.write_text(json.dumps({"facts": [dict(later, replaces=["today"])]}))
    words = summary(trip, update, GROUP)
    assert "Time used for sales before — 9:00 am (America/Chicago)" in words
    assert "Time used for sales after — 5:00 pm (America/Chicago)" in words
    assert "FACT waiting, assumed" in words
    assert "FACT waiting replaces today." in words
    assert "TRIP after — no plan to price" in words

    # Replacing only the newest confirmed reading lets the previous one win again.
    at = "2027-05-13T16:18:00-05:00[America/Chicago]"
    data["facts"].append(dict(now, id="call", now=at, at=at))
    trip.write_text(json.dumps(data))
    update.write_text(json.dumps({"facts": [dict(later, replaces=["call"])]}))
    words = summary(trip, update, GROUP)
    assert "Time used for sales before — 4:18 pm" in words
    assert "Time used for sales after — 9:00 am" in words
    assert "FACT today outranks waiting." in words
    update.write_text(json.dumps({"facts": [dict(later, replaces=["today", "call"])]}))
    words = summary(trip, update, GROUP)
    assert "Time used for sales after — 5:00 pm" in words
    assert "TRIP after — no plan to price" in words
    data["facts"].pop()

    data["facts"].remove(now)
    sale = next(row["offer"] for row in data["facts"] if "offer" in row)
    del sale["expires"]
    trip.write_text(json.dumps(data))
    words = summary(trip, STORY / "earlier.json")
    assert "Time used for sales on both sides — unknown" in words


def test_the_same_offer_expires_at_the_corrected_time(tmp_path: Path) -> None:
    data = json.loads(TICKET.read_bytes())
    sale = next(row["offer"] for row in data["facts"] if "offer" in row)
    sale["expires"] = {"length": "PT24H", "before": "start", "of": "skydeck"}
    path = tmp_path / "ticket.json"
    path.write_text(json.dumps(data))
    at = "2027-05-14T09:00:00-05:00[America/Chicago]"
    correction = {
        "id": "earlier",
        "option": "skydeck",
        "at": at,
        "starts_at": "2027-05-15T09:00:00-05:00[America/Chicago]",
        "replaces": ["skydeck-time"],
    }
    update = tmp_path / "earlier.json"
    update.write_text(json.dumps({"facts": [correction, {"id": "then", "at": at, "now": at}]}))
    words = summary(path, update, GROUP)
    assert "FACT earlier replaces skydeck-time." in words
    assert "before 10:00 am (America/Chicago) on Friday 14 May" in words
    assert "After — Skydeck visit at 9:00 am (America/Chicago) on Saturday 15 May" in words
    assert "(FACT earlier) — skydeck-tickets expired" in words
    assert words.count("skydeck-tickets expired at 9:00 am (America/Chicago) on Friday 14 May") == 1
    assert "Sam still has to buy" in words
    assert "no evidence of a payment or refund" in words


def test_the_unsold_place_cannot_be_taken_for_a_refund(tmp_path: Path) -> None:
    stamp = "2027-05-13T17:00:00-05:00[America/Chicago]"
    update = tmp_path / "expired.json"
    update.write_text(json.dumps({"facts": [{"id": "later", "now": stamp, "at": stamp}]}))
    words = summary(TICKET, update)
    assert "FEASIBLE → UNDETERMINED" in words
    assert "Sam still has to buy" in words
    assert "After — no plan to price" in words
    assert "32.00 paid" in words
    assert "no evidence of a payment or refund" in words
