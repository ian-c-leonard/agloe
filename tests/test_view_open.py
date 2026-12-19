"""What the page lists as still open about a TRIP, above its drawings.

The list is for a person who watches an agent plan a trip. It holds what has to be done or
decided: what the COMPILER's report says rules out every plan, what it says the FILE does not
say, what it warns of, and the steps of a plan that no LOCK decides.
``src/agloe/view/static/open.js`` makes it from the TRIP as the view sends it and from the
report. It has no page in it, so Node runs it here, through ``view_part.mjs``.

Nothing in it judges a TRIP. Each item is the report's own line, or says what the FILE holds.
"""

import json
from pathlib import Path
from typing import Any, cast

from agloe import compiler
from agloe import report as reports
from agloe.answers import Answer, Report
from agloe.file import Booking, File, load, read
from agloe.reference import Step
from agloe.view.trip import shown
from tests.stories import (
    EXAMPLES,
    FOUND,
    before_ways_left,
    flight_home,
    lock,
    made,
    moves,
    seconds,
    starts_at,
    stays,
    trip,
)
from tests.test_view_calendar import in_words, parts, sent_for

# What a report says after cases that ask only about what the FILE lists, where it lists only
# some of the WAYs.
ONLY_LISTED_WAYS = reports.only_listed(("other ways",))

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)

type Trip = dict[str, Any]
type Open = dict[str, Any]


def all_open(
    trips: list[Trip | None],
    reports: list[dict[str, Any] | None] | None = None,
    texts: list[str | None] | None = None,
) -> list[Open]:
    """What the page lists as open about each TRIP, by the page's own code."""
    return parts("open", trips, reports, texts)


def open_of(name: str) -> Open:
    """What the page lists as open about an example, with the report on it."""
    sent, found, text = in_words(EXAMPLES / f"{name}.json")
    return all_open([sent], [found], [text])[0]


def open_in(file: File, found: Report) -> Open:
    """What the page lists as open about a FILE, with a report that a test gives for it."""
    sent = sent_for(file, found)
    (listed,) = all_open([sent], [reports.as_json(file, found)], [reports.as_text(file, found)])
    return listed


def said(listed: Open) -> list[tuple[str, list[tuple[str, str]]]]:
    """Each group of the list with its heading, and each of its items by name and words."""
    return [
        (group["says"], [(item["name"], item["says"]) for item in group["items"]])
        for group in listed["groups"]
    ]


def further(lines: list[dict[str, Any]]) -> list[tuple[str, list[str]]]:
    """Lines that the list takes from the report as they are: the words, and what each is of."""
    return [(line["says"], line["of"]) for line in lines]


NOT_SURE = (
    "WARNING: no plan is sure to hold if the uncertain parts take their longest. Each line"
    ' marked "!" says what would go wrong at the step above it.'
)
NOT_BOOKED = (
    'WARNING: not everything is booked yet. A line marked "!" that names an OFFER says who'
    " still has to buy a right. Only a BOOKING secures one."
)


CHOICES = "No LOCK names these PERSONs for these OPTIONs of the plan:"
NOTHING = "No outstanding warnings or choices for the steps shown."
BUDGETS = (
    "A place with a price above nothing is paid from a BUDGET that lists the PERSON who takes"
    " it and holds the currency of the price. The BUDGETs of this FILE:"
)


def test_a_plan_lists_the_steps_that_no_lock_decides() -> None:
    """Alex and Sam visit the museum, take the Blue Line and fly home. LOCKs name them for
    the visit and for the flight. The train is the COMPILER's choice: nobody has decided it."""
    listed = open_of("flight-home/works")
    assert listed["says"] == "1 thing is open. Times are on the clocks of America/Chicago."
    assert said(listed) == [(CHOICES, [("Blue Line to O'Hare", "Alex and Sam")])]
    (group,) = listed["groups"]
    (train,) = group["items"]
    assert train["when"] == "Saturday 15 May 2027, 3:00 pm to 4:00 pm"
    # The item is a drawing of its step: pointing at it lights up the step in the calendar.
    assert (group["kind"], train["of"], train["records"], train["mark"]) == (
        "choices",
        ["1"],
        [],
        "",
    )
    assert further(train["more"]) == [("Choose a start.", ["1"])]
    assert group["also"] == []
    assert (listed["count"], listed["clash"], listed["asked"]) == (1, False, False)
    # The LOCK that would decide it: this OPTION, with the PERSONs whom no LOCK names.
    assert train["decide"] == {"lock": "blue-line", "persons": ["alex", "sam"]}


def test_only_a_step_that_no_lock_decides_can_be_decided_with_a_lock() -> None:
    """A warning, a case and a record that rules out every plan are no DECISION of a person."""
    for name in (
        "a-ticket/not-bought-yet",
        "flight-home/depends-on-the-cab",
        "the-room/cannot-work",
    ):
        listed = open_of(name)
        items = [item for group in listed["groups"] for item in group["items"]]
        assert items, name
        assert [item["decide"] for item in items] == [None] * len(items), name
    # A LOCK names Alex for the lunch, and Sam is in it too: the LOCK to add names Sam alone.
    file = trip(
        ["alex", "sam"],
        ["hall"],
        [stays("lunch", "hall")],
        [starts_at("lunch", 12)],
        [lock("lunch", "alex")],
    )
    plan = (Step("lunch", "hall", "hall", ("alex", "sam"), seconds(12), seconds(13)),)
    listed = open_in(file, Report(Answer.FEASIBLE, itinerary=plan, robust=True))
    (lunch,) = listed["groups"][0]["items"]
    assert (lunch["says"], lunch["decide"]) == ("sam", {"lock": "lunch", "persons": ["sam"]})


def test_the_room_is_booked_but_alex_still_has_to_pay_at_the_hotel() -> None:
    listed = open_of("the-room/paid-at-the-hotel")
    assert listed["count"] == 1 and listed["says"].startswith("1 thing is open.")
    payments, deadlines = listed["groups"]
    assert payments["kind"] == "payments" and deadlines["kind"] == "deadlines"
    assert payments["says"] == "Amounts still due according to the BOOKINGs"
    (item,) = payments["items"]
    assert item["name"] == "Night at the hotel (room)"
    assert item["says"] == (
        "189.00 USD, still to pay at 11:30 pm (UTC-5) on Friday 14 May 2027"
        " (when Night at the hotel starts), by Alex"
    )
    assert item["of"] == ["booking:room"] and item["records"] == ["room"]
    assert item["decide"] is None
    assert item["mark"] == "due" and "cancelling room" in deadlines["items"][0]["says"]
    assert open_of("the-room/on-monday")["count"] == 0


def test_one_booking_can_cover_two_visits_and_leave_two_payments_open() -> None:
    doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
    doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "skydeck-ticket"]
    room = next(fact["booking"] for fact in doc["facts"] if fact["id"] == "room")
    room["options"].append("skydeck")
    doc["budgets"] = [
        {"id": "pot", "name": "Trip fund", "currencies": ["USD"], "persons": ["alex"]}
    ]
    # One balance fell due before the time now. A date passing is no evidence of payment.
    past = "2027-05-09T08:00:00-05:00[America/Chicago]"
    room["paid"].extend(
        [
            {"amount": "10.00", "currency": "USD"},
            {"amount": "22.00", "currency": "USD", "budget": "pot", "due": past},
            {"amount": "0.00", "currency": "USD", "due": past},
        ]
    )
    file = load(doc)
    listed = open_in(file, compiler.check(file))
    assert listed["count"] == 2
    night, pass_balance = listed["groups"][0]["items"]
    assert night["name"] == pass_balance["name"] == "Night at the hotel and Skydeck visit (room)"
    assert night["says"].startswith("189.00 USD, still to pay")
    assert pass_balance["says"] == (
        "22.00 USD, still to pay at 8:00 am (UTC-5) on Sunday 9 May 2027, from Trip fund"
    )


def test_an_unknown_balance_can_be_due_outside_the_budgets() -> None:
    doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
    room = next(fact["booking"] for fact in doc["facts"] if fact["id"] == "room")
    (balance,) = room["paid"]
    room["paid"] = [{"outside_budgets": True, "due": balance["due"]}]
    file = load(doc)
    listed = open_in(file, compiler.check(file))
    (item,) = listed["groups"][0]["items"]
    assert item["says"].startswith("an amount that the FILE does not state, still to pay")
    assert item["says"].endswith("from none of the FILE's BUDGETs")


def test_the_booking_survives_a_conflict_or_an_unknown_start() -> None:
    for answer in (Answer.INFEASIBLE, Answer.UNDETERMINED):
        doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
        if answer is Answer.INFEASIBLE:
            night = next(f for f in doc["facts"] if f["id"] == "night-length")
            night["duration"] = "PT20H"
        else:
            doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "night-time"]
        file = load(doc)
        found = compiler.check(file)
        assert found.answer is answer
        listed = open_in(file, found)
        groups = listed["groups"]
        assert groups[0]["kind"] in ("cases", "conflict")
        assert listed["count"] == len(groups[0]["items"]) + 1
        (payment,) = [g for g in groups if g["kind"] == "payments"]
        (room,) = payment["items"]
        assert room["of"] == ["booking:room"]
        assert room["says"].startswith("189.00 USD, still to pay")
        assert ("not known yet" in room["says"]) == (answer is Answer.UNDETERMINED)


def test_a_plan_with_every_step_decided_has_nothing_open() -> None:
    """A LOCK names Alex for the visit, and the plan holds nothing else."""
    file = trip(
        ["alex"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 10)],
        [lock("visit", "alex")],
    )
    plan = (Step("visit", "hall", "hall", ("alex",), seconds(10), seconds(11)),)
    nothing: Open = {"says": NOTHING, "count": 0, "clash": False, "asked": False, "groups": []}
    assert open_in(file, Report(Answer.FEASIBLE, itinerary=plan, robust=True)) == nothing
    # A service takes the bags with nobody of the TRIP in it. No LOCK can name anybody for
    # it, and the list does not say that one does.
    assert open_of("the-bags/the-service-takes-them") == nothing


def test_a_plan_lists_what_the_report_warns_of() -> None:
    """Sam still has to buy a ticket for the Skydeck. LOCKs decide every OPTION of the plan."""
    listed = open_of("a-ticket/not-bought-yet")
    assert listed["says"] == "1 thing is open. Times are on the clocks of America/Chicago."
    (warnings,) = listed["groups"]
    # Over the warnings is what the report says of them: only a BOOKING secures a right.
    assert (warnings["kind"], warnings["says"]) == ("warnings", NOT_BOOKED)
    (ticket,) = warnings["items"]
    # The item is of everything that the line of the report is about: the step and the OFFER.
    assert (ticket["name"], ticket["of"], ticket["mark"], ticket["records"]) == (
        "Skydeck visit",
        ["0", "offer:skydeck-tickets"],
        "warned",
        [],
    )
    # The line keeps the mark that the report gives it: the report speaks of that mark.
    assert ticket["says"] == (
        "! Sam still has to buy a right to this, from skydeck-tickets, for 32.00 USD from the"
        " trip money."
    )
    assert ticket["when"] == "Saturday 15 May 2027, 10:00 am to 11:30 am"
    assert (listed["count"], listed["clash"], listed["asked"]) == (1, False, True)
    # A step that could start too late is warned of too, also where it is a WAY.
    # The report says under which condition that comes true. The list says it with it.
    listed = open_of("several-days/works-but-risky")
    assert listed["groups"][0]["says"] == NOT_SURE
    (walk,) = listed["groups"][0]["items"]
    assert (walk["name"], walk["says"], walk["of"]) == (
        "the walk between the hotel and Willis Tower",
        "! Alex would still be busy for 1 h 15 min when this starts.",
        ["4"],
    )
    assert walk["when"] == "Saturday 15 May 2027, 8:45 am to 9:00 am"


def test_each_purchase_is_an_item_of_its_own(tmp_path: Path) -> None:
    """Nobody has a ticket for the Skydeck yet, and Alex and Sam each pay from their own
    BUDGET. The report has a line for each of the two, and so has the list."""
    document = json.loads((EXAMPLES / "a-ticket" / "not-bought-yet.json").read_text())
    document["budgets"] = [
        {"id": "alex-money", "name": "Alex's money", "persons": ["alex"], "currencies": ["USD"]},
        {"id": "sam-money", "name": "Sam's money", "persons": ["sam"], "currencies": ["USD"]},
    ]
    document["facts"] = [fact for fact in document["facts"] if fact["id"] != "alex-skydeck-ticket"]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(document))
    sent, found, text = in_words(path)
    (listed,) = all_open([sent], [found], [text])
    (group,) = listed["groups"]
    assert [(item["name"], item["says"], item["of"]) for item in group["items"]] == [
        (
            "Skydeck visit",
            "! Alex still has to buy a right to this, from skydeck-tickets, for 32.00 USD from"
            " Alex's money.",
            ["0", "offer:skydeck-tickets"],
        ),
        (
            "Skydeck visit",
            "! Sam still has to buy a right to this, from skydeck-tickets, for 32.00 USD from"
            " Sam's money.",
            ["0", "offer:skydeck-tickets"],
        ),
    ]
    # Each item is its line of the report and nothing else. A warning is no DECISION to make.
    assert all(set(item) == set(group["items"][0]) for item in group["items"])
    parts_of_an_item = {"name", "says", "when", "of", "records", "mark", "more", "decide"}
    assert set(group["items"][0]) == parts_of_an_item
    assert [item["decide"] for item in group["items"]] == [None, None]
    assert listed["says"] == "2 things are open. Times are on the clocks of America/Chicago."


def asked_of(tmp_path: Path, example: str, change: Any) -> tuple[Trip, dict[str, Any], str]:
    """An example that a test changes: what is sent of it, and the report as JSON and in words."""
    document = json.loads((EXAMPLES / f"{example}.json").read_text())
    change(document)
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(document))
    return in_words(path)


def changed(tmp_path: Path, example: str, change: Any) -> tuple[Open, str]:
    """What the page lists as open about an example that a test changes, and the report."""
    sent, found, text = asked_of(tmp_path, example, change)
    (listed,) = all_open([sent], [found], [text])
    return listed, text


def no_tickets(document: dict[str, Any]) -> None:
    """Nobody has a ticket for the flight yet: an OFFER has two places, at a price."""
    money = {"id": "trip-money", "name": "the trip money", "persons": ["alex", "sam"]}
    document["budgets"] = [{**money, "currencies": ["USD"]}]
    seats = {
        "options": ["flight"],
        "places": 2,
        "prices": [{"amount": "120.00", "currency": "USD"}],
    }
    document["facts"] = [
        {"id": "flight-seats", "offer": seats, "at": FOUND}
        if fact["id"] == "flight-tickets"
        else fact
        for fact in document["facts"]
    ]


def test_a_plan_with_both_kinds_of_warning_says_what_each_means(tmp_path: Path) -> None:
    """The train to the flight can take 20 min longer, and nobody has a ticket for the flight
    yet. The report says of its lines marked "!" which are of which kind."""
    listed, text = changed(tmp_path, "flight-home/works-but-risky", no_tickets)
    warnings, choices = listed["groups"]
    # Both lines of the report are over the warnings, in the report's order.
    assert warnings["says"].split("\n") == [
        "WARNING: no plan is sure to hold if the uncertain parts take their longest. Each line"
        ' marked "!" that names no OFFER says what would go wrong at the step above it.',
        NOT_BOOKED,
    ]
    # Each warning is under the name of its step, with its mark, so that a reader can tell
    # which line names an OFFER.
    assert [(item["name"], item["says"], item["of"]) for item in warnings["items"]] == [
        (
            "Flight home",
            "! Alex and Sam still have to buy a right to this, from flight-seats, for 120.00"
            " USD each from the trip money.",
            ["2", "offer:flight-seats"],
        ),
        ("Flight home", "! Alex and Sam would be 5 min too late for this.", ["2"]),
    ]
    assert [line.strip() for line in text.split("\n") if line.startswith("    ! ")] == [
        item["says"] for item in warnings["items"]
    ]
    assert choices["kind"] == "choices"
    assert listed["says"] == "3 things are open. Times are on the clocks of America/Chicago."


def test_a_plan_that_holds_however_long_things_take_warns_of_nothing(tmp_path: Path) -> None:
    """The train can take 20 min longer, and the bags can be dropped 30 min before the
    flight. The report says that the plan holds, and warns of nothing."""

    def later_bag_drop(document: dict[str, Any]) -> None:
        for fact in document["facts"]:
            if fact["id"] == "bag-drop":
                fact["arrive_before_start"] = "PT30M"

    listed, text = changed(tmp_path, "flight-home/works-but-risky", later_bag_drop)
    assert "This plan holds however long the uncertain parts take" in text
    # Only the train is open: no LOCK names anybody for it.
    assert said(listed) == [(CHOICES, [("Blue Line to O'Hare", "Alex and Sam")])]
    assert (listed["count"], listed["asked"]) == (1, False)

    def decided(document: dict[str, Any]) -> None:
        later_bag_drop(document)
        document["decisions"].append(lock("blue-line", "alex", "sam"))

    listed, _ = changed(tmp_path, "flight-home/works-but-risky", decided)
    assert listed["groups"][0]["items"][0]["says"] == "Choose a start."


def test_a_trip_that_depends_on_something_lists_each_case() -> None:
    """Sam has no ticket for the Skydeck, and the OFFER states no price."""
    listed = open_of("a-ticket/depends-on-the-price")
    assert listed["says"] == "The FILE does not say enough to tell whether this trip works."
    assert said(listed) == [
        (
            "The trip works in any of these cases:",
            [
                (
                    "",
                    "1. A right to Skydeck visit is found for Sam, in addition to the 2 places"
                    " on OFFER.",
                ),
                ("", "2. A place from skydeck-tickets has a price that Sam can pay."),
            ],
        )
    ]
    (group,) = listed["groups"]
    # Each case is tied like its line of the report, under a name that no record can have.
    assert group["kind"] == "cases"
    assert [(item["records"], item["of"], item["mark"]) for item in group["items"]] == [
        (["case:0"], [], "asked"),
        (["case:1"], [], "asked"),
    ]
    assert (listed["count"], listed["clash"], listed["asked"]) == (2, False, True)
    # What the report says after its cases is under the list, in its own lines. The line of
    # a BUDGET is of that BUDGET.
    assert [further(lines) for lines in group["also"]] == [
        [
            (f"Who buys which place is from one plan that works in that case. {BUDGETS}", []),
            ("the trip money: for Alex and Sam; it holds USD", ["budget:trip-money"]),
        ],
        [(ONLY_LISTED_WAYS, [])],
    ]
    # A line is set in where the report sets it in.
    assert [line["inset"] for line in group["also"][0]] == [False, True]
    # One case has no heading over it in the report, and none here.
    listed = open_of("flight-home/depends-on-the-cab")
    assert said(listed) == [("", [("", "The trip works if Cab to O'Hare takes 45 min or less.")])]
    assert [further(lines) for lines in listed["groups"][0]["also"]] == [[(ONLY_LISTED_WAYS, [])]]


def test_a_case_keeps_what_the_report_says_under_it_and_after_it() -> None:
    """A BOOKING for Alex states no payment, and a cap holds the trip to 50.00 USD. The trip
    works only if what the BOOKING paid leaves room for Sam's place: the report says how much
    that is, under the case."""
    listed = open_of("a-ticket/depends-on-the-receipt")
    (group,) = listed["groups"]
    (case,) = group["items"]
    assert (case["says"], listed["count"]) == (
        "The trip works if the FILE states what alex-skydeck-ticket paid and from which BUDGET.",
        1,
    )
    assert further(case["more"]) == [
        (
            "One plan that works then: Sam buys a place from skydeck-tickets for 32.00 USD from"
            " the trip money.",
            ["offer:skydeck-tickets"],
        ),
        (
            "trip-cap, on the trip money: 32.00 still to buy, of at most 50.00 USD. That leaves"
            " 18.00 USD for whatever else is charged to it.",
            ["cap:trip-cap"],
        ),
    ]
    assert [further(lines) for lines in group["also"]] == [
        [
            (
                "Whatever the FILE comes to state counts against a cap like everything else:"
                " what a BOOKING paid from its BUDGET in its currency, and each place that its"
                " BUDGET pays for. All of it has to fit in what the cap has left.",
                [],
            )
        ],
        [
            (f"Who buys which place is from one plan that works in that case. {BUDGETS}", []),
            ("the trip money: for Alex and Sam; it holds USD", ["budget:trip-money"]),
        ],
        [(ONLY_LISTED_WAYS, [])],
    ]
    # Another way to make the trip work, which the report states after the case.
    listed = open_of("a-ticket/depends-on-the-talk")
    (group,) = listed["groups"]
    assert said(listed) == [
        ("", [("", "The trip works if nobody needs a right to take part in Gallery talk.")])
    ]
    assert [further(lines) for lines in group["also"]] == [
        [
            (
                "If Gallery talk does need a right, a BOOKING for each PERSON who takes part in"
                " it is enough instead.",
                [],
            )
        ],
        [(ONLY_LISTED_WAYS, [])],
    ]


def test_a_bet_is_under_its_case_and_each_of_its_lines_is_of_what_it_names() -> None:
    """Sam has to buy a place for the Skydeck before anybody can know how long the visit
    takes. The report warns of that BET under the case with the limit of the length."""
    listed = open_of("a-ticket/the-length-comes-out-on-friday")
    cases, deadlines = listed["groups"]
    (case,) = cases["items"]
    assert case["says"] == "The trip works if Skydeck visit takes 1 h 55 min or less."
    # The BET is three lines of the report under the case. The first is of the OFFER and of
    # the visit, the second of the visit, of lunch and of the OFFER, the third of the OFFER.
    assert [line["says"].split(":")[0] for line in case["more"]][::2] == [
        "Skydeck visit is a BET for Sam",
        "At STAKE",
    ]
    assert [line["of"] for line in case["more"]] == [
        ["offer:skydeck-tickets", "0"],
        ["0", "2", "offer:skydeck-tickets"],
        ["offer:skydeck-tickets"],
    ]
    # So a BET lights up with the DEADLINE of its OFFER, which is in the list too.
    assert [item["of"] for item in deadlines["items"]] == [["offer:skydeck-tickets"]]
    # The case is one thing to decide. What the report says of the BETs that it looks for
    # is after the cases.
    assert listed["count"] == 1
    after, only = cases["also"]
    assert after[0]["says"].startswith("The report looks for one kind of BET: ")
    assert further(only) == [(ONLY_LISTED_WAYS, [])]


def test_a_trip_that_cannot_work_lists_what_rules_out_every_plan() -> None:
    """The visit ends too late for the train to the flight."""
    listed = open_of("flight-home/cannot-work")
    assert listed["says"] == "No plan works."
    (group,) = listed["groups"]
    # The heading is the report's own line: it says which kinds of record these are, and
    # what taking one away means.
    assert (group["kind"], group["says"], group["also"]) == (
        "conflict",
        "These FACTs and DECISIONs rule out every plan by themselves. Take any one away and they"
        " no longer do. A FACT that is taken away leaves what it said unknown. Times are in"
        " America/Chicago.",
        [],
    )
    assert [(item["name"], item["says"]) for item in group["items"]][:2] == [
        ("visit-time", "Museum visit starts at 2:30 pm on Saturday 15 May 2027"),
        ("visit-length", "Museum visit takes 1 h"),
    ]
    assert [item["records"] for item in group["items"]] == [
        ["visit-time"],
        ["visit-length"],
        ["train-length"],
        ["flight-time"],
        ["bag-drop"],
        ["ways-to-ohare"],
        ["lock-visit"],
        ["lock-flight"],
    ]
    assert all((item["mark"], item["of"]) == ("clash", []) for item in group["items"])
    assert (listed["count"], listed["clash"], listed["asked"]) == (8, True, False)
    # Where the BUDGETs of the FILE are part of why no plan works, the report says so and
    # states them. The list keeps both.
    listed = open_of("a-ticket/over-the-cap")
    (group,) = listed["groups"]
    assert group["says"] == (
        "These FACTs and DECISIONs rule out every plan, given the BUDGETs of this FILE. Take any"
        " one away and they no longer do. A FACT that is taken away leaves what it said unknown."
        " Times are in America/Chicago."
    )
    assert [further(lines) for lines in group["also"]] == [
        [(BUDGETS, []), ("the trip money: for Alex and Sam; it holds USD", ["budget:trip-money"])]
    ]
    assert listed["count"] == 6


NOW = (
    "This report uses 9:00 am on Monday 10 May 2027 as the time now (times in America/Chicago)."
    " The FACT today states it."
)
AFTER_NOW = "DEADLINEs after that time, earliest first:"
ROOM_TERM = (
    "6:00 pm on Wednesday 12 May 2027: a term for cancelling room, the BOOKING for Night at the"
    " hotel, starts. Cancelling costs 189.00 USD in it, and nothing in the term before it. At"
    " STAKE: 189.00 USD."
)


def test_the_list_holds_the_deadlines_that_the_report_lists() -> None:
    """Sam still has to buy a ticket, and the OFFER for it ends on Thursday at five. The
    report lists that as a DEADLINE: something is to be done or decided by then."""
    listed = open_of("a-ticket/the-offer-ends-on-thursday")
    warnings, deadlines = listed["groups"]
    assert warnings["kind"] == "warnings"
    # Over the DEADLINEs is what the report says of them, in its own lines: which time it
    # takes as the time now, and that these come after it.
    assert (deadlines["kind"], deadlines["says"].split("\n")) == ("deadlines", [NOW, AFTER_NOW])
    (expiry,) = deadlines["items"]
    assert expiry["says"] == (
        "5:00 pm on Thursday 13 May 2027: skydeck-tickets, the OFFER for Skydeck visit, expires."
        " The chance to buy up to 2 places at 32.00 USD each ends."
    )
    # The item is a drawing of the OFFER, like its line of the report. So it lights up with
    # the purchase that is still to make from that OFFER.
    assert (expiry["name"], expiry["of"], expiry["records"], expiry["mark"]) == (
        "",
        ["offer:skydeck-tickets"],
        [],
        "due",
    )
    assert "offer:skydeck-tickets" in warnings["items"][0]["of"]
    assert (expiry["when"], expiry["more"], deadlines["also"]) == (None, [], [])
    # A DEADLINE is a time to keep in view, and no thing that is open: the purchase is.
    assert listed["says"] == "1 thing is open. Times are on the clocks of America/Chicago."
    assert (listed["count"], listed["clash"], listed["asked"]) == (1, False, True)


def test_a_plan_with_nothing_open_still_lists_its_deadlines() -> None:
    """The room can be cancelled at no cost until Wednesday at six. Everything is decided."""
    listed = open_of("the-room/on-monday")
    assert (listed["says"], listed["count"]) == (NOTHING, 0)
    (deadlines,) = listed["groups"]
    assert deadlines["kind"] == "deadlines"
    assert [(item["says"], item["of"]) for item in deadlines["items"]] == [
        (ROOM_TERM, ["booking:room"])
    ]


def test_a_file_that_does_not_state_the_time_now_lists_every_deadline() -> None:
    """Nobody has said what time it is, so nobody knows which DEADLINEs have passed. The
    report lists all of them and says so, and the list says it with them."""
    listed = open_of("the-room/nobody-said-what-time-it-is")
    deadlines = listed["groups"][-1]
    assert (deadlines["kind"], deadlines["says"]) == (
        "deadlines",
        "This FILE does not state the time now. So nobody knows which of its DEADLINEs have"
        " passed. All of them, earliest first (times in America/Chicago):",
    )
    assert [(item["says"], item["of"]) for item in deadlines["items"]] == [
        (ROOM_TERM, ["booking:room"])
    ]


def test_a_report_with_no_deadline_to_come_lists_none() -> None:
    """It is Wednesday at six, and the last term of the room has started."""
    sent, found, text = in_words(EXAMPLES / "the-room" / "at-six-on-wednesday.json")
    assert "No DEADLINE comes after that time." in text
    (listed,) = all_open([sent], [found], [text])
    assert "deadlines" not in {group["kind"] for group in listed["groups"]}
    # What cancelling costs now is no thing to do, and is not in the list.
    assert "What cancelling costs now" not in json.dumps(listed)


def test_the_deadlines_of_a_report_are_no_part_of_what_rules_out_every_plan() -> None:
    """The night ends after breakfast starts. What cancelling the room costs is not why."""
    listed = open_of("the-room/cannot-work")
    group, deadlines = listed["groups"]
    assert group["kind"] == "conflict"
    assert group["also"] == []
    # The DEADLINE is in a group of its own, after what rules out every plan.
    assert (deadlines["kind"], [item["says"] for item in deadlines["items"]]) == (
        "deadlines",
        [ROOM_TERM],
    )
    assert (listed["count"], listed["clash"]) == (5, True)
    assert [item["name"] for item in group["items"]] == [
        "night-time",
        "night-length",
        "breakfast-time",
        "lock-night",
        "lock-breakfast",
    ]


def test_the_deadlines_of_a_report_are_no_part_of_a_case(tmp_path: Path) -> None:
    """Nobody has said how long the night lasts, and the room can still be cancelled."""

    def with_terms(document: dict[str, Any]) -> None:
        room = next(fact for fact in document["facts"] if fact["id"] == "room")
        room["booking"]["cancelling"] = [
            {"costs": [{"amount": "0.00", "currency": "USD"}]},
            {
                "from": "2027-05-12T18:00:00-05:00[America/Chicago]",
                "costs": [{"amount": "189.00", "currency": "USD"}],
            },
        ]

    listed, text = changed(tmp_path, "several-days/depends-on-the-night", with_terms)
    assert "At STAKE: 189.00 USD." in text
    group, deadlines = listed["groups"]
    assert group["kind"] == "cases"
    assert [further(lines) for lines in group["also"]] == [[(ONLY_LISTED_WAYS, [])]]
    assert listed["count"] == 1
    # The DEADLINE is in a group of its own, after the case.
    assert deadlines["kind"] == "deadlines"
    assert [item["of"] for item in deadlines["items"]] == [["booking:room"]]


def undo_a_start(document: dict[str, Any]) -> None:
    """The FILE gets a time for the start of the TRIP that is undone, with the reason."""
    early = {"id": "early-start", "trip_starts_at": "2027-05-10T08:00:00-05:00[America/Chicago]"}
    later = {"id": "start-later", "undoes": "early-start", "why": "Nobody is up that early."}
    first = document["persons"][0]["id"]
    document["decisions"] += [made(early, first), made(later, first)]


UNDONE = (
    "\n\nDECISIONs that are undone. This report reads the FILE without them (times in"
    " America/Chicago, each with its offset from UTC):\n  early-start: the TRIP starts at"
    " 8:00 am (UTC-5) on Monday 10 May 2027. start-later undoes it."
    ' Why: "Nobody is up that early."\n'
)


def test_a_decision_that_is_undone_is_no_part_of_what_rules_out_every_plan(
    tmp_path: Path,
) -> None:
    """The night ends after breakfast starts. An earlier start of the TRIP is undone."""
    before = open_of("the-room/cannot-work")
    listed, text = changed(tmp_path, "the-room/cannot-work", undo_a_start)
    assert text.endswith(UNDONE)
    # The list is as it is for the FILE that never had the two DECISIONs.
    assert listed == before
    assert [group["kind"] for group in listed["groups"]] == ["conflict", "deadlines"]


def test_a_decision_that_is_undone_is_no_part_of_a_case(tmp_path: Path) -> None:
    """Nobody has said how long the night lasts. An earlier start of the TRIP is undone."""
    before = open_of("several-days/depends-on-the-night")
    listed, text = changed(tmp_path, "several-days/depends-on-the-night", undo_a_start)
    assert text.endswith(UNDONE)
    assert listed == before
    assert listed["groups"][0]["kind"] == "cases"


def test_a_decision_that_is_undone_is_nothing_to_do(tmp_path: Path) -> None:
    """Sam skips the visit, and every step of the plan is decided: nothing is open."""
    listed = open_of("a-ticket/sam-skips-the-visit")
    assert listed["says"] == NOTHING
    assert (listed["count"], listed["groups"]) == (0, [])
    # A plan with something open has the same open with a DECISION that is undone.
    before = open_of("a-ticket/not-bought-yet")
    listed, text = changed(tmp_path, "a-ticket/not-bought-yet", undo_a_start)
    assert "start-later undoes it." in text
    assert listed == before and listed["count"] > 0


def test_a_deadline_is_no_step_of_the_plan(tmp_path: Path) -> None:
    """A DEADLINE has a line that starts with a time and names the ferry "to Muskegon"."""

    def with_terms(document: dict[str, Any]) -> None:
        tickets = next(fact for fact in document["facts"] if fact["id"] == "ferry-tickets")
        tickets["booking"]["cancelling"] = [
            {"costs": [{"amount": "0.00", "currency": "USD"}]},
            {
                "from": "2027-07-14T18:00:00-05:00[America/Chicago]",
                "costs": [{"amount": "38.00", "currency": "USD"}],
            },
        ]

    before = open_of("a-car-ferry/a-place-on-the-car-deck")
    listed, text = changed(tmp_path, "a-car-ferry/a-place-on-the-car-deck", with_terms)
    assert "cancelling ferry-tickets, the BOOKING for Car ferry to Muskegon, starts." in text
    # What is open is as before: the DEADLINE is no step, and nothing is warned of at it.
    warnings, deadlines = listed["groups"]
    assert [warnings] == before["groups"]
    assert (listed["says"], listed["count"]) == (before["says"], before["count"])
    assert listed["says"].startswith("1 thing is open.")
    assert [item["says"] for item in warnings["items"]] == [
        "! A right to this still has to be bought for the car, from car-deck, for 90.00 USD from"
        " the trip money."
    ]
    # The DEADLINE is in a group of its own, and is of the BOOKING and of no step.
    assert [(item["of"], item["when"]) for item in deadlines["items"]] == [
        (["booking:ferry-tickets"], None)
    ]


def test_a_case_that_holds_before_a_time_says_on_which_clocks() -> None:
    """The case names its clocks itself: a card says it again with no other line beside it."""
    listed = open_of("a-ticket/nobody-said-whether-the-offer-has-expired")
    cases, deadlines = listed["groups"]
    assert [item["says"] for item in cases["items"]] == [
        "1. A right to Skydeck visit is found for Sam, in addition to the places on OFFER.",
        "2. It is before 5:00 pm on Thursday 13 May 2027 (America/Chicago).",
    ]
    # The time that the second case turns on is a DEADLINE of the report: the OFFER expires.
    assert [item["of"] for item in deadlines["items"]] == [["offer:skydeck-tickets"]]


def test_a_trip_with_no_report_lists_nothing() -> None:
    """Before the COMPILER has reported, nothing says what is open."""
    sent = shown(read(EXAMPLES / "flight-home" / "works.json"))
    assert sent is not None
    nothing: Open = {"says": "", "count": 0, "clash": False, "asked": False, "groups": []}
    assert all_open([cast("Trip", sent), None]) == [nothing, nothing]
    # A report that the page cannot read lists nothing either.
    assert all_open([cast("Trip", sent)], [{"answer": "MAYBE"}]) == [nothing]


def test_a_report_whose_words_and_json_disagree_lists_nothing(tmp_path: Path) -> None:
    """The list says what the report in words says of what the report as JSON names. Where
    the two do not fit together, it says nothing: half a list would read as the whole."""
    nothing: Open = {"says": "", "count": 0, "clash": False, "asked": False, "groups": []}
    # Of two lines that the report marks with "!", one is under no step. The other one
    # alone would be half a list.
    sent, found, text = asked_of(tmp_path, "flight-home/works-but-risky", no_tickets)
    late = "    ! Alex and Sam would be 5 min too late for this."
    assert late in text
    assert all_open([sent], [found], [text.replace(late, f"\n{late}")]) == [nothing]
    assert all_open([sent], [found], [text])[0]["count"] == 3
    for name, old, new in [
        # The words name one record fewer than the JSON.
        ("flight-home/cannot-work", "  lock-flight: ", "  another: "),
        # The words have no line over the records.
        ("flight-home/cannot-work", "These FACTs and DECISIONs rule out", "These rule out"),
        # The words state one case fewer than the JSON.
        ("a-ticket/depends-on-the-price", "  2. A place from", "  A place from"),
        # A line that the report marks with "!" is under no step.
        ("a-ticket/not-bought-yet", "    ! Sam still", "\n    ! Sam still"),
        # The words have no line for a DEADLINE that the JSON names.
        ("a-ticket/the-offer-ends-on-thursday", "  5:00 pm on Thursday 13 May 2027: sky", "  sky"),
        # The words have no line over the DEADLINEs.
        ("a-ticket/the-offer-ends-on-thursday", "DEADLINEs after that time", "After that time"),
        # The line of a DEADLINE names another OFFER than the JSON.
        ("the-room/cannot-work", "cancelling room, the BOOKING", "cancelling bed, the BOOKING"),
        # The words have no line for the right that the JSON says somebody has to buy.
        ("a-ticket/not-bought-yet", "    ! Sam still", "    Sam still"),
        # The words do not say what the lines marked "!" mean.
        ("a-ticket/not-bought-yet", "WARNING: not everything", "Not everything"),
        ("flight-home/works-but-risky", "WARNING: no plan is sure", "No plan is sure"),
    ]:
        sent, found, text = in_words(EXAMPLES / f"{name}.json")
        assert old in text, name
        assert all_open([sent], [found], [text.replace(old, new)]) == [nothing], (name, old)
        assert all_open([sent], [found], [text]) != [nothing], name


def test_a_step_with_nobody_in_it_is_no_decision_of_a_person() -> None:
    """A van runs with nobody of the TRIP in it. A LOCK names PERSONs, so none can decide it."""
    file = trip(
        ["nobody", "alex"],
        ["hall", "port"],
        [stays("visit", "hall"), stays("lunch", "hall"), moves("van", "hall", "port")],
        [starts_at("visit", 10)],
        [lock("visit", "nobody")],
    )
    plan = (
        Step("visit", "hall", "hall", ("nobody",), seconds(10), seconds(11)),
        Step("lunch", "hall", "hall", ("nobody", "alex"), seconds(12), seconds(13)),
        Step("van", "hall", "port", (), seconds(14), seconds(15, 30)),
    )
    listed = open_in(file, Report(Answer.FEASIBLE, itinerary=plan, robust=True))
    # Lunch is not decided for either of the two. A PERSON called nobody is told from nobody.
    assert said(listed) == [(CHOICES, [("lunch", '"nobody" and alex')])]


def parts_of(found: dict[str, Any]) -> int:
    """How many cases a report as JSON holds, or parts of them where it writes them in lists."""
    if "missing_in_lists" not in found:
        return len(found.get("missing", []))
    listed = found["missing_in_lists"]
    return len(listed["all_of"]) + sum(len(entries) for entries in listed["one_from_each"])


def test_every_example_lists_what_its_report_says() -> None:
    """For every example: the list holds each record that rules out every plan, each case in
    which the trip works, and each line that the report marks with "!", and no other. Of a
    report that shows no plan, it holds every line after the answer, once and in order."""
    asked = [in_words(path) for path in FILES]
    listed = all_open(
        [sent for sent, _, _ in asked],
        [found for _, found, _ in asked],
        [text for _, _, text in asked],
    )
    kinds: set[str] = set()
    for path, (sent, found, text), listed_of in zip(FILES, asked, listed, strict=True):
        name = f"{path.parent.name}/{path.stem}"
        # The cases can be in several groups: a report can write them in lists.
        groups: dict[str, list[dict[str, Any]]] = {}
        for group in listed_of["groups"]:
            groups.setdefault(group["kind"], []).extend(group["items"])
        kinds |= set(groups)
        # Each unpaid installment belongs to a single BOOKING, even without a plan.
        owed = sorted(
            fact.id
            for fact in read(path).facts
            if isinstance(fact, Booking)
            for part in fact.paid or ()
            if part.still_to_pay and (part.money is None or part.money.amount != 0)
        )
        assert sorted(item["of"] for item in groups.get("payments", [])) == [
            [f"booking:{record}"] for record in owed
        ], name
        # A DEADLINE is a time to keep in view, and is not counted among what is open.
        due = groups.pop("deadlines", [])
        assert listed_of["count"] == sum(len(items) for items in groups.values()), name
        # The list holds each DEADLINE that the report lists, in its own line, and each is of
        # the BOOKING or the OFFER that the report as JSON names for it.
        lines = text.split("\n")
        # The line over them is one of two that a report has, and no name can stand in for it.
        # Those whose time moves with the plan come after them, and then those whose time
        # nobody knows yet, each under a line of their own.
        over_them = (
            "DEADLINEs after that time, earliest first:",
            "This FILE does not state the time now. So nobody knows which of its DEADLINEs have",
        )
        moving = "DEADLINEs whose time moves with the plan: each plan gives it."
        unknown = "DEADLINEs whose time nobody knows yet, so nobody knows whether they have passed:"
        heads = [at for at, line in enumerate(lines) if line.startswith(over_them)][:1] + [
            at for at, line in enumerate(lines) if line in (moving, unknown)
        ]
        listed_lines: list[str] = []
        for at in heads:
            for line in lines[at + 1 :]:
                if not line.startswith("  "):
                    break
                listed_lines.append(line.strip())
        assert [item["says"] for item in due] == listed_lines, name
        assert [item["of"] for item in due] == [
            [f"offer:{each['offer']}" if "offer" in each else f"booking:{each['booking']}"]
            for each in found.get("deadlines", [])
        ], name
        timed = [each for each in found.get("deadlines", []) if each["at"] is not None]
        moves = [each for each in found.get("deadlines", []) if each.get("moves")]
        rest = len(found.get("deadlines", [])) - len(timed) - len(moves)
        # Where the FILE states no time now and no DEADLINE has a time, its line heads nothing.
        over = [at for at in heads if lines[at + 1 : at + 2] and lines[at + 1].startswith("  ")]
        assert len(over) == bool(timed) + bool(moves) + bool(rest), name
        assert [item["records"] for item in groups.get("conflict", [])] == [
            [record] for record in found.get("conflict", [])
        ], name
        assert [item["records"] for item in groups.get("cases", [])] == [
            [f"case:{n}"] for n in range(parts_of(found))
        ], name
        warned = [line.strip() for line in text.split("\n") if line.startswith("    ! ")]
        assert [item["says"] for item in groups.get("warnings", [])] == warned, name
        # Over them is each line with which the report says what they mean.
        explained = "\n".join(line for line in text.split("\n") if line.startswith("WARNING: "))
        over = [group["says"] for group in listed_of["groups"] if group["kind"] == "warnings"]
        assert over == ([explained] if warned else []), name
        assert bool(explained) == bool(warned), name
        # A report that the page can read has a list, also where nothing is open.
        assert listed_of["says"], name
        # A step is listed as not decided where somebody is in it whom no LOCK names for it.
        steps: list[dict[str, Any]] = sent["steps"] if found["answer"] == "FEASIBLE" else []
        open_steps = [
            n
            for n, step in enumerate(steps)
            if step["option"] is not None and set[str](step["persons"]) - set[str](step["locked"])
        ]
        assert [item["of"] for item in groups.get("choices", [])] == [
            [str(n)] for n in open_steps
        ], name
        # A warning is of the step that its line of the report is under.
        # The plan comes first in a report, one step to a line, set in by two spaces.
        under: list[str] = []
        step = -1
        for line in text.split("\n"):
            if line.startswith("  ") and line[2] != " ":
                step += 1
            elif line.startswith("    ! "):
                under.append(str(step))
        assert [item["of"][0] for item in groups.get("warnings", [])] == under, name
        # A step that is not decided names the PERSONs whom no LOCK names for it.
        names = {person["id"]: person["name"] for person in sent["persons"]}
        for item in groups.get("choices", []):
            step_of = steps[int(item["of"][0])]
            free = [names[id] for id in step_of["persons"] if id not in step_of["locked"]]
            assert all(name_of in item["says"] for name_of in free), name
        if found["answer"] == "FEASIBLE":
            continue
        # Each line about the answer appears once. Payments come straight from the FILE.
        # DEADLINEs have their own part of the report.
        held = [
            line
            for group in listed_of["groups"]
            if group["kind"] not in {"deadlines", "payments"}
            for line in [
                *(line["says"] for lines in group["first"] for line in lines),
                *group["says"].split("\n"),
                *(
                    words
                    for item in group["items"]
                    for words in [
                        f"{item['name']}: {item['says']}" if item["name"] else item["says"],
                        *(more["says"] for more in item["more"]),
                    ]
                ),
                *(line["says"] for lines in group["also"] for line in lines),
            ]
            if line
        ]
        # The last part of a report is about no plan: the time now and what cancelling costs.
        said_of_plans = before_ways_left(text).split("\n")[1:]
        last_part = [
            at
            for at, line in enumerate(said_of_plans)
            if line.startswith(("This report uses ", "This FILE does not state the time now."))
        ]
        if last_part:
            said_of_plans = said_of_plans[: last_part[0]]
        assert held == [line.strip() for line in said_of_plans if line.strip()], name
    assert kinds == {
        "conflict",
        "cases",
        "warnings",
        "choices",
        "payments",
        "deadlines",
        "timing",
        "review",
    }


def test_a_lock_settles_attendance_but_not_the_train_time_or_access() -> None:
    from agloe import answers
    from agloe.file import load
    from tests.stories import flight_home
    from tests.test_in_words import in_words as wanted_in_words

    doc = flight_home()
    doc["decisions"].append(made(lock("blue-line", "alex", "sam"), "alex"))
    doc["wants"] = [wanted_in_words(("sam", 10), words="Step-free access")]
    file = load(doc)
    listed = open_in(file, answers.check(file))
    assert listed["count"] == 2 and listed["asked"]
    items = [entry for group in listed["groups"] for entry in group["items"]]
    assert all(entry["decide"] is None for entry in items)
    assert any("Choose a start" in row["says"] for row in items)
    (access,) = [row for row in items if "Step-free access" in row["says"]]
    # Even when the author gives the request the wrong name, show both for review.
    assert access["name"] == "not feeling rushed"
    assert access["says"] == "A must for Sam. Unchecked request — Step-free access"


def test_who_stated_each_travelers_answer_to_a_request() -> None:
    from tests.stories import holding
    from tests.test_in_words import in_words as wanted_in_words
    from tests.test_view_wants import all_wants

    doc = flight_home()
    request = wanted_in_words(("alex", "like"), words="Time for a story together")
    later = "2027-05-14T10:00:00-05:00[America/Chicago]"
    request["holders"] += [holding("sam", 10, later, by="alex"), holding("sam", "like")]
    doc["wants"] = [request]
    file = load(doc)
    found = compiler.check(file)
    review = next(g for g in open_in(file, found)["groups"] if g["kind"] == "review")
    assert review["items"][0]["says"] == (
        "A must for Sam. A like for Alex. Alex stated this for Sam. "
        "Unchecked request — Time for a story together"
    )
    # At the same instant the last statement holds, even when the degree stays the same.
    request["holders"].append(holding("sam", 10, later))
    revised = load(doc)
    before, checked, after = all_wants([shown(file), shown(file, found), shown(revised)])
    for card in (before, checked):
        assert card["wants"][0]["holds"].endswith("Alex stated this for Sam.")
    assert "stated this" not in after["wants"][0]["holds"]
    assert "stated this" not in str(open_in(revised, compiler.check(revised)))


def test_a_shared_request_keeps_each_holders_stance_even_in_a_conflict() -> None:
    from tests.test_in_words import in_words as wanted_in_words
    from tests.test_view_wants import all_wants

    doc = flight_home()
    doc["facts"].append(
        {
            "id": "cancelled",
            "option": "flight",
            "unavailable": True,
            "at": "2027-05-09T11:00:00-05:00[America/Chicago]",
        }
    )
    # Only Alex's dislike of a tight change is active. Sam's indifference stays on the card.
    tight = wanted_in_words(("sam", 0), ("alex", "dislike"), words="A tight change")
    tight["holders"][0]["by"] = "alex"
    neutral = wanted_in_words(("alex", 0))
    neutral["holders"][0]["by"] = "sam"
    doc["wants"] = [
        wanted_in_words(("sam", -10), ("alex", "like"), words="An early start")
        | {"id": "early", "name": "an early start"},
        tight | {"id": "change", "name": "a tight change"},
        neutral | {"id": "neutral", "name": "no preference"},
    ]
    file = load(doc)
    found = compiler.check(file)
    assert found.answer is Answer.INFEASIBLE
    listed = open_in(file, found)
    (review,) = [group for group in listed["groups"] if group["kind"] == "review"]
    start, change = [item for item in review["items"] if "Unchecked request" in item["says"]]
    assert start["records"] == ["early"]
    assert start["says"] == (
        "A must-not for Sam. A like for Alex. Unchecked request — An early start"
    )
    assert change["records"] == ["change"]
    assert change["says"] == "A dislike for Alex. Unchecked request — A tight change"
    (cards,) = all_wants([shown(file, found)])
    assert cards["wants"][1]["holds"].endswith("Sam does not mind. Alex stated this for Sam.")
    assert cards["wants"][2]["holds"].endswith("Alex does not mind. Sam stated this for Alex.")


def test_an_empty_plan_is_identified_and_an_estimate_calls_for_verification() -> None:
    assert "no steps" in open_of("a-bed-each-night/three-nights")["says"]
    listed = open_of("flight-home/works-on-an-estimate")
    assert any("Usual time" in row["says"] for group in listed["groups"] for row in group["items"])


def test_the_estimate_to_verify_is_separate_from_the_records_that_conflict() -> None:
    from tests.test_evidence import at_the_rink

    file = at_the_rink()
    found = compiler.check(file)
    listed = open_in(file, found)
    conflict, review = listed["groups"]
    assert [item["name"] for item in conflict["items"]] == list(found.conflict)
    assert review["kind"] == "review"
    (estimate,) = review["items"]
    assert estimate["records"] == ["match-time"]
    assert estimate["says"] == "Verify this estimated FACT — Usual start"
    assert estimate["decide"] is None
    assert (listed["count"], listed["clash"], listed["asked"]) == (4, True, True)


def test_a_request_in_words_survives_both_forms_of_an_open_question() -> None:
    from tests.test_in_words import in_words as wanted_in_words

    for example in ("depends-on-the-price", "the-visit-has-no-time-yet"):
        document = json.loads((EXAMPLES / f"a-ticket/{example}.json").read_text())
        document["wants"].append(wanted_in_words(("sam", 10), words="Step-free access"))
        file = load(document)
        found = compiler.check(file)
        assert found.answer is Answer.UNDETERMINED
        listed = open_in(file, found)
        cases = [g for g in listed["groups"] if g["kind"] == "cases"]
        assert cases
        assert listed["count"] == 1 + sum(len(g["items"]) for g in cases)
        (review,) = [g for g in listed["groups"] if g["kind"] == "review"]
        (request,) = review["items"]
        assert request["name"] == "not feeling rushed"
        assert request["says"] == "A must for Sam. Unchecked request — Step-free access"
        assert request["mark"] == "asked" and request["decide"] is None


def test_a_cancellation_names_the_conflict_and_leaves_tickets_to_check_after_release() -> None:
    doc = flight_home()
    doc["facts"].append(
        {
            "id": "cancelled",
            "option": "flight",
            "unavailable": True,
            "at": "2027-05-09T11:00:00-05:00[America/Chicago]",
        }
    )
    file = load(doc)
    blocked = said(open_in(file, compiler.check(file)))
    assert ("cancelled", "Flight home is UNAVAILABLE") in blocked[0][1]
    assert blocked[1][1] == [
        (
            "flight-tickets",
            "Check this commitment. Confirm any refund or new arrangement separately.",
        )
    ]
    doc["decisions"].append(
        {
            "id": "release",
            "undoes": "lock-flight",
            "by": "alex",
            "why": "Flight cancelled",
            "at": "2027-05-09T11:05:00-05:00[America/Chicago]",
        }
    )
    file = load(doc)
    left = said(open_in(file, compiler.check(file)))
    assert (
        "flight-tickets",
        "Check this commitment. Confirm any refund or new arrangement separately.",
    ) in left[0][1]
