"""One OFFER for several OPTIONs: a hotel that sells the two nights of a weekend together."""

import json
from pathlib import Path
from typing import Any

import pytest

from agloe import report
from agloe.answers import Answer
from agloe.file import FileError, load
from agloe.reference import Unknown, unknowns
from tests.stories import FOUND, holding, lock, wanted
from tests.test_where_a_path_ends import checked, has_no_record_to_spare

STAY = Path(__file__).parent.parent / "examples" / "a-weekend-stay"
NIGHTS = ["friday-night", "saturday-night"]


def document(name: str = "the-weekend-is-offered") -> dict[str, Any]:
    return json.loads((STAY / f"{name}.json").read_text())


def record(document: dict[str, Any], id: str) -> dict[str, Any]:
    """A FACT or a DECISION of the FILE, by its id."""
    return next(each for each in (*document["facts"], *document["decisions"]) if each["id"] == id)


def the_weekend(document: dict[str, Any]) -> dict[str, Any]:
    """The OFFER of the weekend, as the FILE writes it."""
    return record(document, "the-weekend")["offer"]


def refused(document: dict[str, Any]) -> str:
    with pytest.raises(FileError) as found:
        load(document)
    return str(found.value)


def with_sunday(document: dict[str, Any], price: str = "200.00") -> dict[str, Any]:
    """Alex stays on Sunday night too. Only another OFFER sells it: Saturday night and Sunday
    night together. So Saturday night is sold by two OFFERs, and Alex's card may spend 500."""
    document["options"].append(
        {"id": "sunday-night", "name": "Sunday night at the hotel", "place": "hotel"}
    )
    document["facts"] += [
        {
            "id": "sunday-time",
            "option": "sunday-night",
            "starts_at": "2027-05-16T23:00:00-05:00[America/Chicago]",
            "at": FOUND,
        },
        {"id": "sunday-length", "option": "sunday-night", "duration": "PT8H", "at": FOUND},
        {
            "id": "sunday-arrival",
            "option": "sunday-night",
            "arrive_before_start": "PT0S",
            "at": FOUND,
        },
        {"id": "sunday-needs-a-room", "option": "sunday-night", "needs_right": True, "at": FOUND},
        {
            "id": "sunday-rooms",
            "complete": {"rights_to": "sunday-night", "offers": ["the-end"]},
            "at": FOUND,
        },
        {
            "id": "the-end",
            "offer": {
                "options": ["saturday-night", "sunday-night"],
                "places": 1,
                "prices": [{"amount": price, "currency": "USD"}],
            },
            "at": FOUND,
        },
    ]
    record(document, "saturday-rooms")["complete"]["offers"] = ["the-weekend", "the-end"]
    document["decisions"].insert(2, lock("sunday-night", "alex"))
    record(document, "alex-card-cap")["spend_at_most"]["amount"] = "500.00"
    return document


def test_a_place_gives_a_right_in_each_of_its_options_and_is_bought_once() -> None:
    file = load(document())
    assert [each.id for night in NIGHTS for each in file.offers(night)] == ["the-weekend"] * 2
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    uses = [(cover.option, cover.by, cover.later, cover.again) for cover in found.rights]
    assert uses == [
        ("friday-night", "the-weekend", ("saturday-night",), None),
        ("saturday-night", "the-weekend", (), "friday-night"),
    ]
    # The cap counts the 300 dollars once.
    ((cap, bought, left),) = [(row.cap, row.to_buy, row.left) for row in found.caps]
    assert (cap, bought, left) == ("alex-card-cap", 3_000_000, 0)
    stated = json.loads(json.dumps(report.as_json(file, found)))
    assert [(each["option"], each["offer"], each["also_for"]) for each in stated["to_buy"]] == [
        ("friday-night", "the-weekend", ["saturday-night"])
    ]


def test_the_warning_names_the_place_once_and_then_says_that_alex_has_it() -> None:
    file = load(document())
    words = report.as_text(file, checked(file)).splitlines()
    assert [line for line in words if line.startswith("    ! ")] == [
        "    ! Alex still has to buy a right to this and Saturday night at the hotel, from"
        " the-weekend, for 300.00 USD from Alex's card.",
        "    ! Alex has a right to this with the place from the-weekend bought for Friday night"
        " at the hotel.",
    ]
    assert (
        "  the-weekend: an OFFER has 1 place for Friday night at the hotel and Saturday night at"
        " the hotel that can still be bought, for 300.00 USD"
    ) in words
    # In the FILE's order of OPTIONs, whatever order the OFFER names them in.
    turned = document()
    the_weekend(turned)["options"] = list(reversed(NIGHTS))
    file = load(turned)
    assert report.as_text(file, checked(file)).splitlines() == words


def test_one_night_still_takes_a_place_of_the_whole_weekend() -> None:
    """Saturday night is not in the plan, and the card may spend 200 dollars."""
    file = load(document("only-friday-is-planned"))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == (
        "friday-needs-a-room",
        "friday-rooms",
        "the-weekend",
        "lock-friday",
        "alex-card-cap",
    )
    assert has_no_record_to_spare(file, found.conflict)
    # With 300 dollars, Alex buys the weekend for Friday night alone.
    stated = document("only-friday-is-planned")
    record(stated, "alex-card-cap")["spend_at_most"]["amount"] = "300.00"
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [(cover.option, cover.by, cover.later) for cover in found.rights] == [
        ("friday-night", "the-weekend", ())
    ]
    words = report.as_text(file, found)
    assert "a right to this and Saturday night at the hotel, from the-weekend" in words


def test_the_price_of_a_place_is_asked_about_once_with_its_first_option() -> None:
    """The OFFER states no price, and it names Saturday first."""
    stated = document("nobody-said-the-price")
    the_weekend(stated)["options"] = list(reversed(NIGHTS))
    file = load(stated)
    prices = [each for each in unknowns(file) if each.what == "price"]
    assert prices == [Unknown("price", "friday-night", about="the-weekend")]
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[need.unknown for need in enough] for enough in found.missing] == [
        [Unknown("price", "friday-night", about="the-weekend")]
    ]


def test_two_places_can_both_give_a_right_to_one_option() -> None:
    """Friday night comes only with the weekend, and Sunday night only with Saturday and
    Sunday. So Alex buys both, and holds two places for Saturday night: the one bought first
    gives the right there."""
    file = load(with_sunday(document()))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    uses = [(cover.option, cover.by, cover.again) for cover in found.rights]
    assert uses == [
        ("friday-night", "the-weekend", None),
        ("saturday-night", "the-weekend", "friday-night"),
        ("sunday-night", "the-end", None),
    ]
    ((bought, left),) = [(row.to_buy, row.left) for row in found.caps]
    assert (bought, left) == (5_000_000, 0)
    # A dollar less, and the two places cost too much.
    short = with_sunday(document())
    record(short, "alex-card-cap")["spend_at_most"]["amount"] = "499.00"
    file = load(short)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "the-end" in found.conflict and "the-weekend" in found.conflict
    assert has_no_record_to_spare(file, found.conflict)


def test_a_single_night_is_not_bought_where_the_weekend_gives_the_right() -> None:
    """The hotel also sells Friday night by itself, and the FILE lists that OFFER first. But
    Saturday night comes only with the weekend, and the weekend's place is Alex's on Friday
    night too. So Alex buys the weekend alone, even where the card could pay for both."""
    stay = document()
    stay["facts"].insert(
        0,
        {
            "id": "friday-only",
            "offer": {
                "options": ["friday-night"],
                "places": 1,
                "prices": [{"amount": "200.00", "currency": "USD"}],
            },
            "at": FOUND,
        },
    )
    record(stay, "friday-rooms")["complete"]["offers"] = ["friday-only", "the-weekend"]
    record(stay, "alex-card-cap")["spend_at_most"]["amount"] = "600.00"
    found = checked(load(stay))
    assert found.answer is Answer.FEASIBLE
    uses = [(cover.option, cover.by, cover.again) for cover in found.rights]
    assert uses == [
        ("friday-night", "the-weekend", None),
        ("saturday-night", "the-weekend", "friday-night"),
    ]
    ((bought,),) = [(row.to_buy,) for row in found.caps]
    assert bought == 3_000_000


def test_a_place_of_the_weekend_is_shared_with_nobody() -> None:
    """Jo stays on Saturday night, in a room for two that the hotel sells for that night
    alone. Alex has the weekend, and is alone in it on Saturday night too. So a WANT that Alex
    and Jo share a room cannot be met."""
    stated = document()
    stated["persons"].append({"id": "jo", "name": "Jo"})
    stated["budgets"].append(
        {"id": "jo-card", "name": "Jo's card", "persons": ["jo"], "currencies": ["USD"]}
    )
    stated["facts"].append(
        {
            "id": "the-twin",
            "offer": {
                "options": ["saturday-night"],
                "places": 1,
                "holds": 2,
                "prices": [{"amount": "120.00", "currency": "USD"}],
            },
            "at": FOUND,
        }
    )
    record(stated, "saturday-rooms")["complete"]["offers"] = ["the-weekend", "the-twin"]
    record(stated, "lock-saturday")["persons"] = ["alex", "jo"]
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [(cover.option, cover.person, cover.by) for cover in found.rights] == [
        ("friday-night", "alex", "the-weekend"),
        ("saturday-night", "alex", "the-weekend"),
        ("saturday-night", "jo", "the-twin"),
    ]
    stated["wants"].append(
        wanted(
            {
                "id": "alex-and-jo-share",
                "name": "sharing a room",
                "itinerary": {"shares_with": ["alex", "jo"]},
                "holders": [holding("alex", 10), holding("jo", 10)],
            }
        )
    )
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "alex-and-jo-share" in found.conflict and "the-weekend" in found.conflict
    assert has_no_record_to_spare(file, found.conflict)


def test_two_people_need_two_places_of_the_weekend() -> None:
    """Alex and Sam both stay the whole weekend, and one place is left."""
    stated = document()
    stated["persons"].append({"id": "sam", "name": "Sam"})
    record(stated, "alex-card-cap")["spend_at_most"]["amount"] = "600.00"
    stated["budgets"][0]["persons"] = ["alex", "sam"]
    for night in ("lock-friday", "lock-saturday"):
        record(stated, night)["persons"] = ["alex", "sam"]
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "the-weekend" in found.conflict
    assert has_no_record_to_spare(file, found.conflict)
    # Two places, and both stay.
    the_weekend(stated)["places"] = 2
    found = checked(load(stated))
    assert found.answer is Answer.FEASIBLE
    assert [(cover.option, cover.person, cover.again) for cover in found.rights] == [
        ("friday-night", "alex", None),
        ("friday-night", "sam", None),
        ("saturday-night", "alex", "friday-night"),
        ("saturday-night", "sam", "friday-night"),
    ]
    assert [row.to_buy for row in found.caps] == [6_000_000]


def test_an_offer_names_one_option_at_least_each_once_and_each_of_the_file() -> None:
    none = document()
    the_weekend(none)["options"] = []
    assert "fits no known shape" in refused(none)
    twice = document()
    the_weekend(twice)["options"] = ["friday-night", "friday-night"]
    assert "fits no known shape" in refused(twice)
    unknown = document()
    the_weekend(unknown)["options"] = ["friday-night", "sunday-night"]
    assert "sunday-night is not an OPTION in this FILE" in refused(unknown)
    alone = document()
    the_weekend(alone)["option"] = "friday-night"
    del the_weekend(alone)["options"]
    assert "fits no known shape" in refused(alone)


def test_an_offer_for_several_options_is_for_persons() -> None:
    stated = document()
    stated["objects"] = [{"id": "car", "name": "the car"}]
    the_weekend(stated)["for_objects"] = ["car"]
    assert "an OFFER for several OPTIONs is for PERSONs" in refused(stated)


def test_a_place_that_one_of_its_options_might_need_is_bought_if_one_of_them_does() -> None:
    """Nobody says whether Saturday night needs a right."""
    stated = document()
    stated["facts"] = [each for each in stated["facts"] if each["id"] != "saturday-needs-a-room"]
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    words = report.as_text(file, found).splitlines()
    assert (
        "    ! Alex still has to buy a right to this and Saturday night at the hotel, from"
        " the-weekend, for 300.00 USD from Alex's card."
    ) in words
    # Nor whether Friday night does: the place is to be bought only if one of them does.
    stated["facts"] = [each for each in stated["facts"] if each["id"] != "friday-needs-a-room"]
    file = load(stated)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    words = report.as_text(file, found).splitlines()
    assert (
        "    ! Alex still has to buy a right to this and Saturday night at the hotel if one of"
        " them needs one, from the-weekend, for 300.00 USD from Alex's card."
    ) in words
