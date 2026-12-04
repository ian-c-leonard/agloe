"""The terms that come with a place of an OFFER once it is bought, as "What a place of an OFFER
costs to take back" and the STAKE of a BET in the rules say."""

import json
from decimal import Decimal
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import FileError, Money, Offer, Term, instant, load
from tests.stories import EXAMPLES, Document

REFUNDABLE = EXAMPLES / "a-ticket" / "refundable-until-friday-noon.json"
SECOND_SELLER = EXAMPLES / "a-ticket" / "a-second-seller-stays-open.json"

# The length of the Skydeck visit can first be known at 9:00 am on Friday: the time of the BET.
FRIDAY_EIGHT = "2027-05-14T08:00:00-05:00[America/Chicago]"
FRIDAY_NINE = "2027-05-14T09:00:00-05:00[America/Chicago]"
FRIDAY_TEN = "2027-05-14T10:00:00-05:00[America/Chicago]"
FRIDAY_NOON = "2027-05-14T12:00:00-05:00[America/Chicago]"
IN_NOVEMBER = "2027-11-08T12:00:00-06:00[America/Chicago]"


def usd(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "USD"}


def refundable(**terms: list[Document]) -> Document:
    """The example, with these lists of terms in place of the OFFER's own. A list left out is
    the example's; an empty one takes the list away."""
    document: Document = json.loads(REFUNDABLE.read_text())
    offer = next(fact for fact in document["facts"] if "offer" in fact)["offer"]
    for kind, stated in terms.items():
        if stated:
            offer[kind] = stated
        else:
            offer.pop(kind, None)
    return document


def problems(document: Document) -> str:
    with pytest.raises(FileError) as refused:
        load(document)
    return str(refused.value)


def words(document: Document) -> str:
    file = load(document)
    return report.as_text(file, compiler.check(file))


def as_json(document: Document) -> dict[str, Any]:
    file = load(document)
    return report.as_json(file, compiler.check(file))


def stake_line(document: Document) -> str:
    """The line of the BET that gives its STAKE."""
    lines = words(document).splitlines()
    return next(line.strip() for line in lines if "STAKE" in line)


def bet_as_json(document: Document) -> dict[str, Any]:
    """The BET of the report as JSON."""
    found = as_json(document)
    bets = [bet for every in found["missing"] for each in every for bet in each.get("bets", ())]
    assert len(bets) == 1
    return bets[0]


def offer_line(document: Document) -> str:
    """The line that says what a place of the OFFER costs to take back."""
    lines = words(document).splitlines()
    heading = next(
        at for at, line in enumerate(lines) if line.startswith("What a place of each OFFER")
    )
    return lines[heading + 1]


# The format.


def test_an_offer_states_terms_as_a_booking_does() -> None:
    file = load(refundable())
    offer = next(fact for fact in file.facts if isinstance(fact, Offer))
    assert offer.cancelling == (
        Term(None, ()),
        Term(instant(FRIDAY_NOON), (Money(Decimal("16.00"), "USD"),)),
    )
    assert offer.changing == (Term(None, None, True),)
    assert offer.terms("cancelling") == offer.cancelling


def test_an_offer_states_no_terms_unless_it_says() -> None:
    offer = next(
        fact
        for fact in load(refundable(cancelling=[], changing=[])).facts
        if isinstance(fact, Offer)
    )
    assert offer.cancelling == offer.changing == ()


def test_the_terms_of_an_offer_follow_the_rules_of_a_booking() -> None:
    later_first = refundable(
        cancelling=[{"from": FRIDAY_NOON, "costs": [usd("16.00")]}, {"from": FRIDAY_NINE}]
    )
    assert problems(later_first) == (
        "/facts/4/offer/cancelling/1: it does not start after the term before it"
    )
    no_time = refundable(changing=[{"costs": [usd("5.00")]}, {"accepted": False}])
    assert problems(no_time) == (
        "/facts/4/offer/changing/1: only the first term can leave out when it starts"
    )
    twice = refundable(cancelling=[{"costs": [usd("5.00"), usd("6.00")]}])
    assert problems(twice) == "/facts/4/offer/cancelling/0: it states USD more than once"


# The terms change no answer.


def test_the_terms_of_an_offer_change_no_answer() -> None:
    bare = load(refundable(cancelling=[], changing=[]))
    stated = load(refundable())
    for check in (compiler.check, answers.check):
        assert check(stated) == check(bare)


# The STAKE of a BET.


@pytest.mark.parametrize(
    ("cancelling", "line", "stake"),
    [
        (
            [],
            "At STAKE: unknown. The FILE states no terms for cancelling a place of"
            " skydeck-tickets.",
            {"stake": None},
        ),
        (
            [{"costs": [usd("0.00")]}, {"from": FRIDAY_NOON, "costs": [usd("16.00")]}],
            "Nothing is at STAKE: by the terms of skydeck-tickets, cancelling costs nothing then.",
            {"stake": []},
        ),
        (
            [{"costs": [usd("5.00")]}],
            "At STAKE: 5.00 USD, what cancelling a place of skydeck-tickets costs then, by its"
            " terms.",
            {"stake": [usd("5.00")]},
        ),
        (
            [
                {"from": FRIDAY_EIGHT, "costs": [usd("10.00")]},
                {"from": FRIDAY_NOON, "costs": [usd("16.00")]},
            ],
            "At STAKE: 10.00 USD, what cancelling a place of skydeck-tickets costs then, by its"
            " terms.",
            {"stake": [usd("10.00")]},
        ),
        (
            [{"costs": [usd("0.00")]}, {"from": FRIDAY_NINE, "costs": [usd("16.00")]}],
            "At STAKE: 16.00 USD, what cancelling a place of skydeck-tickets costs then, by its"
            " terms.",
            {"stake": [usd("16.00")]},
        ),
        (
            [{"from": FRIDAY_TEN, "costs": [usd("10.00")]}],
            "At STAKE: unknown. The terms of skydeck-tickets say nothing of cancelling then.",
            {"stake": None},
        ),
        (
            [{"costs": [usd("0.00")]}, {"from": FRIDAY_EIGHT}],
            "At STAKE: unknown. The terms of skydeck-tickets do not say what cancelling costs"
            " then.",
            {"stake": None},
        ),
        (
            [{"accepted": False}],
            "At STAKE: what the place cost. The terms of skydeck-tickets say that the seller"
            " accepts no cancellation then.",
            {"stake": None, "accepted": False},
        ),
    ],
    ids=[
        "no terms",
        "free then",
        "a cost from the purchase",
        "a term that started before",
        "a term that starts then",
        "no term holds yet",
        "a cost left out",
        "no cancellation",
    ],
)
def test_the_stake_of_a_bet_is_what_cancelling_costs_then(
    cancelling: list[Document], line: str, stake: dict[str, Any]
) -> None:
    document = refundable(cancelling=cancelling)
    assert stake_line(document) == line
    bet = bet_as_json(document)
    assert {key: bet[key] for key in ("stake", "accepted") if key in bet} == stake


def test_the_terms_for_changing_leave_the_stake_alone() -> None:
    document = refundable(cancelling=[], changing=[{"costs": [usd("0.00")]}])
    assert stake_line(document) == (
        "At STAKE: unknown. The FILE states no terms for cancelling a place of skydeck-tickets."
    )


# What a place of each OFFER costs to take back.


def test_the_report_says_what_a_place_of_each_offer_costs_to_take_back() -> None:
    text = words(refundable())
    assert text.endswith(
        "\nWhat a place of each OFFER costs to take back once it is bought"
        " (times in America/Chicago):\n"
        "  skydeck-tickets, the OFFER for Skydeck visit: Cancelling costs nothing from when it"
        " is bought, then costs 16.00 USD from 12:00 pm on Friday 14 May 2027. A change is not"
        " accepted from when it is bought.\n"
    )
    assert as_json(refundable())["offer_terms"] == [
        {
            "offer": "skydeck-tickets",
            "options": ["skydeck"],
            "cancelling": [
                {"from": None, "costs": []},
                {"from": FRIDAY_NOON, "costs": [usd("16.00")]},
            ],
            "changing": [{"from": None, "costs": None, "accepted": False}],
        }
    ]


def test_a_cost_left_out_is_said_to_be_unknown() -> None:
    document = refundable(cancelling=[{"costs": [usd("0.00")]}, {"from": FRIDAY_NOON}], changing=[])
    assert offer_line(document) == (
        "  skydeck-tickets, the OFFER for Skydeck visit: Cancelling costs nothing from when it"
        " is bought, then costs what nobody has said from 12:00 pm on Friday 14 May 2027."
        " Nobody has said what a change costs."
    )
    assert as_json(document)["offer_terms"][0]["cancelling"][1] == {
        "from": FRIDAY_NOON,
        "costs": None,
    }


def test_terms_with_no_time_give_no_time_zone() -> None:
    document = refundable(cancelling=[{"costs": [usd("5.00")]}], changing=[])
    text = words(document)
    assert "\nWhat a place of each OFFER costs to take back once it is bought:\n" in text
    assert offer_line(document) == (
        "  skydeck-tickets, the OFFER for Skydeck visit: Cancelling costs 5.00 USD from when it"
        " is bought. Nobody has said what a change costs."
    )


def test_every_offer_is_listed_where_one_states_terms() -> None:
    document: Document = json.loads(SECOND_SELLER.read_text())
    offers = [fact for fact in document["facts"] if "offer" in fact]
    assert [each["id"] for each in offers] == ["skydeck-tickets", "skydeck-at-the-door"]
    offers[1]["offer"]["cancelling"] = [{"accepted": False}]
    lines = words(document).splitlines()
    heading = lines.index("What a place of each OFFER costs to take back once it is bought:")
    assert lines[heading + 1 :] == [
        "  skydeck-tickets, the OFFER for Skydeck visit: Nobody has said what cancelling costs."
        " Nobody has said what a change costs.",
        "  skydeck-at-the-door, the OFFER for Skydeck visit: Cancelling is not accepted from when"
        " it is bought. Nobody has said what a change costs.",
    ]
    listed = as_json(document)["offer_terms"]
    assert [each["offer"] for each in listed] == ["skydeck-tickets", "skydeck-at-the-door"]
    assert listed[0]["cancelling"] == listed[0]["changing"] == []


def test_a_report_says_nothing_of_offers_that_state_no_terms() -> None:
    document = refundable(cancelling=[], changing=[])
    assert "What a place of each OFFER" not in words(document)
    assert "offer_terms" not in as_json(document)


def test_the_time_of_a_term_counts_for_the_offsets_of_a_report() -> None:
    """A term in November holds after the clocks go back, so each time gives its offset."""
    document = refundable(
        cancelling=[{"costs": [usd("0.00")]}, {"from": IN_NOVEMBER, "costs": [usd("16.00")]}]
    )
    assert "from 12:00 pm (UTC-6) on Monday 8 November 2027" in offer_line(document)
