"""What the page shows of the BUDGETs of a FILE.

The view sends the BUDGETs with each report: who may draw on each, the currencies it holds,
and each cap on what the TRIP spends from it. It sends what each BOOKING paid.
``src/agloe/view/static/budgets.js`` puts them in words, as the report words them, and marks
what the report names. It has no page in it, so Node runs it here, through ``view_part.mjs``.

Nothing in it judges a TRIP, and nothing in it adds up money. Whether a cap holds is for the
COMPILER to say.
"""

import json
from pathlib import Path
from typing import Any

from agloe.file import Booking, read
from tests.stories import EXAMPLES, made
from tests.test_view_calendar import drawn, in_words, parts, with_its_report

STORY = EXAMPLES / "a-ticket"
RECEIPTS = "What the BOOKINGs state that they paid:"
FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)
SAYS = (
    "The BUDGETs of the FILE, each with who may draw on it, the caps on it, and what the"
    " BOOKINGs state that they paid from it."
)
RED = " A red edge marks what the report names among what rules out every plan."
NO_CAP = "The FILE sets no cap on what the TRIP spends from it."

type Trip = dict[str, Any]
type Budgets = dict[str, Any]


def all_budgets(
    trips: list[Trip | None],
    reports: list[dict[str, Any] | None] | None = None,
    texts: list[str | None] | None = None,
) -> list[Budgets]:
    """What the page shows of the BUDGETs of each TRIP, by the page's own code."""
    return parts("budgets", trips, reports, texts)


def budgets_of(name: str) -> Budgets:
    """What the page shows of the BUDGETs of an example, with the report on it."""
    sent, found, text = in_words(EXAMPLES / f"{name}.json")
    return all_budgets([sent], [found], [text])[0]


def test_a_budget_says_who_may_draw_on_it_its_caps_and_what_was_paid_from_it() -> None:
    """The trip money is for Alex and Sam. The TRIP spends at most 200.00 USD from it."""
    shown = budgets_of("a-ticket/within-the-cap")
    assert shown["says"] == SAYS
    assert (shown["clash"], shown["asked"], shown["unnamed"]) == (False, False, [])
    (money,) = shown["budgets"]
    assert (money["id"], money["name"], money["holds"]) == (
        "trip-money",
        "the trip money",
        "For Alex and Sam. It holds USD.",
    )
    assert money["caps"] == [
        {
            "id": "trip-cap",
            "name": "trip-cap",
            "says": "the TRIP spends at most 200.00 USD from it",
            # What the report says its plan charges to the cap, in the report's own words.
            "plan": "In the plan: 32.00 paid; 32.00 still to buy; 136.00 left.",
            "records": ["trip-cap"],
            "clash": [],
            "finds": None,
            "cases": [],
            "asks": [],
        }
    ]
    # Alex's BOOKING states that it paid 32.00 USD from this BUDGET.
    (paid,) = money["payments"]
    assert (paid["id"], paid["says"], paid["records"]) == (
        "alex-skydeck-ticket",
        "32.00 USD, paid by Alex",
        ["alex-skydeck-ticket"],
    )
    assert money["whole"] is None


def test_a_cap_says_what_a_plan_charges_to_it_only_where_the_report_says_so(
    tmp_path: Path,
) -> None:
    sent, found, words = in_words(STORY / "within-the-cap.json")
    assert "\nThe caps:\n  trip-cap: at most 200.00 USD from the trip money: 32.00 paid;" in words
    # Each of two caps says what the report says of that cap.
    content = json.loads((STORY / "within-the-cap.json").read_text())
    jos = {"id": "jo-money", "name": "Jo's money", "persons": ["jo"], "currencies": ["USD"]}
    content["budgets"].append(jos)
    limit = {"amount": "50.00", "currency": "USD"}
    content["decisions"].append(
        made({"id": "jo-cap", "budget": "jo-money", "spend_at_most": limit}, "jo")
    )
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    sent, found, words = in_words(path)
    (shown,) = all_budgets([sent], [found], [words])
    caps = [cap for budget in shown["budgets"] for cap in budget["caps"]]
    assert [(cap["id"], cap["plan"]) for cap in caps] == [
        ("trip-cap", "In the plan: 32.00 paid; 32.00 still to buy; 136.00 left."),
        ("jo-cap", "In the plan: 0.00 paid; 0.00 still to buy; 50.00 left."),
    ]
    # With no report in words, the page has nothing to say of the plan.
    (shown,) = all_budgets([sent], [found])
    assert shown["budgets"][0]["caps"][0]["plan"] is None
    # A report on a TRIP that cannot work states no plan, and so nothing is charged in one.
    (money,) = budgets_of("a-ticket/already-overspent")["budgets"]
    assert [cap["plan"] for cap in money["caps"]] == [None]
    (money,) = budgets_of("a-ticket/depends-on-the-receipt")["budgets"]
    assert [cap["plan"] for cap in money["caps"]] == [None]


def test_a_budget_with_no_cap_says_so() -> None:
    (money,) = budgets_of("a-ticket/not-bought-yet")["budgets"]
    assert (money["caps"], money["whole"]) == ([], NO_CAP)


def test_a_budget_shows_a_cap_that_is_undone() -> None:
    """A DECISION undoes the cap of 50.00 USD, and a new cap is 100.00 USD."""
    (money,) = budgets_of("a-ticket/the-cap-is-raised")["budgets"]
    assert [(cap["id"], cap["says"]) for cap in money["caps"]] == [
        ("higher-trip-cap", "the TRIP spends at most 100.00 USD from it")
    ]
    assert money["undone"] == [
        {
            "id": "trip-cap",
            "name": "trip-cap",
            # What the cap said, as a cap that holds says it, and under it that it is undone.
            "says": "the TRIP spends at most 50.00 USD from it",
            "undone": "This cap is undone.",
            "records": ["trip-cap"],
            "clash": [],
            "finds": None,
            "cases": [],
            "asks": [],
        }
    ]
    assert money["whole"] is None
    # A LOCK that is undone is no cap: the card has nothing more for it.
    sent, found, words = in_words(STORY / "the-cap-is-raised.json")
    lock = {"option": "skydeck", "persons": ["sam"]}
    sent["undone"].append(
        {**sent["undone"][0], "decision": "x", "by": "y", "cap": None, "lock": lock}
    )
    (shown,) = all_budgets([sent], [found], [words])
    assert [cap["id"] for cap in shown["budgets"][0]["undone"]] == ["trip-cap"]
    # A BUDGET with no cap that is undone has none.
    (money,) = budgets_of("a-ticket/within-the-cap")["budgets"]
    assert money["undone"] == []


def test_a_budget_whose_only_cap_is_undone_says_that_no_cap_holds() -> None:
    """The cap of 50.00 USD is undone, with a reason, and the FILE sets no other."""
    sent = drawn(STORY / "the-cap-is-raised.json")
    (money,) = sent["budgets"]
    money["caps"] = []
    sent["undone"][0]["why"] = 'Sam said "more".'
    (shown,) = all_budgets([sent])
    (money,) = shown["budgets"]
    assert money["caps"] == []
    assert [(cap["id"], cap["undone"]) for cap in money["undone"]] == [
        ("trip-cap", 'This cap is undone. Why: "Sam said \\"more\\"."')
    ]
    assert money["whole"] == "No cap holds on what the TRIP spends from it."
    # A cap of another BUDGET that is undone is not on this card.
    sent["undone"][0]["cap"]["budget"] = "other"
    (shown,) = all_budgets([sent])
    assert (shown["budgets"][0]["undone"], shown["budgets"][0]["whole"]) == ([], NO_CAP)


def test_a_payment_that_names_no_budget_is_under_none() -> None:
    """Alex's BOOKING states what it paid, and not which BUDGET the money came from."""
    sent = drawn(STORY / "within-the-cap.json")
    sent["rights"][0]["bookings"][0]["paid"][0]["budget"] = None
    (shown,) = all_budgets([sent])
    assert [budget["payments"] for budget in shown["budgets"]] == [[]]
    assert [(paid["id"], paid["says"]) for paid in shown["unnamed"]] == [
        ("alex-skydeck-ticket", "32.00 USD, paid by Alex")
    ]
    # A FILE with no BUDGET has no such part: its BOOKINGs say what they paid where they are.
    assert drawn(STORY / "works.json")["budgets"] == []
    assert budgets_of("a-ticket/works")["unnamed"] == []


def test_a_payment_from_none_of_the_budgets_is_under_none_and_not_with_the_unnamed() -> None:
    """Alex paid for the ticket from none of the BUDGETs, and the FILE states no amount. No
    cap counts it, so it is not with the payments whose BUDGET nobody knows either."""
    shown = budgets_of("a-ticket/paid-from-elsewhere")
    assert [budget["payments"] for budget in shown["budgets"]] == [[]]
    assert shown["unnamed"] == []


def test_the_budgets_mark_what_the_report_names_as_ruling_out_every_plan() -> None:
    """Two BOOKINGs paid 57.00 USD from the trip money, and its cap is 50.00 USD."""
    sent, found = with_its_report(STORY / "already-overspent.json")
    (shown,) = all_budgets([sent], [found])
    assert shown["says"] == SAYS + RED
    (money,) = shown["budgets"]
    (cap,) = money["caps"]
    assert (cap["says"], cap["clash"]) == (
        "the TRIP spends at most 50.00 USD from it",
        ["trip-cap"],
    )
    assert cap["finds"] == "The report names trip-cap among what rules out every plan."
    assert [(paid["says"], paid["clash"]) for paid in money["payments"]] == [
        ("32.00 USD, paid by Alex", ["alex-skydeck-ticket"]),
        ("25.00 USD, paid by Jo", ["jo-talk-ticket"]),
    ]
    # Only what a report names is marked.
    odd: list[Any] = [None, {}, {**found, "answer": "FEASIBLE"}, {**found, "conflict": "x"}]
    for other in all_budgets([sent] * len(odd), odd):
        assert other["clash"] is False


def test_each_kind_of_budget_has_its_words() -> None:
    sent = drawn(STORY / "within-the-cap.json")
    (money,) = sent["budgets"]
    money["persons"], money["currencies"] = [], ["USD", "EUR"]
    money["caps"].append({"id": "euro-cap", "limit": {"amount": "0.50", "currency": "EUR"}})
    (shown,) = all_budgets([sent])
    (budget,) = shown["budgets"]
    assert budget["holds"] == "It lists no PERSON. It holds USD and EUR."
    assert [cap["says"] for cap in budget["caps"]] == [
        "the TRIP spends at most 200.00 USD from it",
        "the TRIP spends at most 0.50 EUR from it",
    ]


def test_a_file_with_no_budget_shows_none() -> None:
    sent = drawn(EXAMPLES / "flight-home" / "works.json")
    assert sent["budgets"] == []
    empty: Budgets = {"says": "", "clash": False, "asked": False, "budgets": [], "unnamed": []}
    assert all_budgets([sent, None]) == [empty] * 2


def test_every_example_shows_its_budgets_in_the_words_of_the_report() -> None:
    """Each BUDGET, each cap and each payment is shown, worded as the report words it."""
    asked = [in_words(path) for path in FILES]
    shown = all_budgets(
        [sent for sent, _, _ in asked],
        [found for _, found, _ in asked],
        [words for _, _, words in asked],
    )
    pots = caps = payments = charged = 0
    for path, (_, _, words), each in zip(FILES, asked, shown, strict=True):
        file = read(path)
        name = f"{path.parent.name}/{path.stem}"
        assert [budget["id"] for budget in each["budgets"]] == [pot.id for pot in file.budgets], (
            name
        )
        # What each BOOKING that states a payment says of the BUDGETs that the money came
        # from: one for each of its payments. A BOOKING is shown under each BUDGET it names.
        # A payment from none of the FILE's BUDGETs is under none of them.
        paid = {
            fact.id: [part.budget for part in fact.paid if not part.outside]
            for fact in file.facts
            if isinstance(fact, Booking) and fact.paid is not None
        }
        from_one = [payment["id"] for budget in each["budgets"] for payment in budget["payments"]]
        from_none = [payment["id"] for payment in each["unnamed"]]
        if file.budgets:
            named = [id for id, pots in paid.items() for pot in set(pots) if pot is not None]
            assert sorted(from_one) == sorted(named), name
            assert from_none == [id for id, pots in paid.items() if None in pots], name
        receipts = words.split(f"\n{RECEIPTS}\n")[-1].splitlines()
        for budget in each["budgets"]:
            # Where the report states the BUDGETs of the FILE, the page says the same of each.
            if " The BUDGETs of this FILE:" in words:
                pots += 1
                held = budget["holds"]
                said = f"{held[0].lower()}{held[1:-1]}".replace(". It holds ", "; it holds ")
                assert f"  {budget['name']}: {said}" in words, name
            for cap in budget["caps"]:
                # Where the report says what a plan charges to the cap, the page says the same.
                assert (cap["plan"] is not None) is ("\nThe caps:\n" in words), name
                if cap["plan"] is not None:
                    charged += 1
                    said = cap["plan"][len("In the plan: ") : -1]
                    under = words.split("\nThe caps:\n")[1].splitlines()
                    (row,) = [line for line in under if line.startswith(f"  {cap['id']}: at ")]
                    assert row.endswith(f": {said}"), name
                # Where the report names a cap, the page says the same of it.
                if f"  {cap['id']}: the TRIP spends" in words:
                    caps += 1
                    said = cap["says"].replace(" from it", f" from {budget['name']}")
                    assert f"  {cap['id']}: {said}" in words, name
            for payment in budget["payments"]:
                if RECEIPTS in words:
                    payments += 1
                    # The line of its BOOKING, with each payment kept apart by a semicolon.
                    head = f"  {payment['id']}: "
                    line = next(line for line in receipts if line.startswith(head))
                    parts = line.removeprefix(head).split("; ")
                    for said in payment["says"].split("; "):
                        assert f"{said}, from {budget['name']}" in parts, name
    assert min(pots, caps, payments) > 1
    assert charged > 0


def test_a_booking_for_several_options_paid_once() -> None:
    """Alex's stay of two nights is under each night, and it is one payment from the card."""
    sent, found, text = in_words(EXAMPLES / "a-weekend-stay" / "the-stay-is-booked.json")
    (shown,) = all_budgets([sent], [found], [text])
    (card,) = shown["budgets"]
    assert [(paid["id"], paid["says"]) for paid in card["payments"]] == [("the-stay", "300.00 USD")]
