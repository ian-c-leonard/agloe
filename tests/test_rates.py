"""Rates between currencies: a WANT to spend less counts a price in another currency at the
rate that a FACT states, and nothing else converts."""

from decimal import Decimal
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer_report
from agloe.answers import Answer
from agloe.file import File, Rate
from agloe.optimizer import Ranked, UnknownPrice, rank
from tests.stories import (
    FOUND_LATER,
    Document,
    budget,
    cap,
    lasts,
    must,
    needs_right,
    offer,
    rate,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_document,
)
from tests.test_spending import DOLLAR, refused, spends_less

YEN = rate("JPY", "USD", "0.006658")
# What the WANT counts in once a rate has six decimal places: a ten-thousandth of a dollar,
# over a million.
FINER = 10**6


def an_inn(
    *facts: Document,
    rooms: tuple[str, str] = ("20000 JPY", "30000 JPY"),
    wants: tuple[Document, ...] = (),
    decisions: tuple[Document, ...] = (),
) -> File:
    """Sam stays at an inn in Kyoto that charges in yen: a room, or a dearer one. Sam must stay
    there and would rather spend little on the whole TRIP: 100 dollars is fine and 300 too
    much. The trip money holds dollars and yen."""
    stated = [
        starts_at("inn", 15),
        lasts("inn", "PT12H"),
        needs_right("inn"),
        offer("inn", 1, id="room", price=rooms[0]),
        offer("inn", 1, id="big-room", price=rooms[1]),
        satisfies("inn", "stay"),
        *facts,
    ]
    asked = wants or (must("stay", "sam"), spends_less("cheap", "100.00", "300.00", "sam"))
    return trip(
        ["sam"],
        ["kyoto"],
        [stays("inn", "kyoto")],
        stated,
        list(decisions),
        wants=asked,
        rights=True,
        budgets=[budget("money", "sam", holds=["USD", "JPY"])],
    )


def ranked(file: File) -> Ranked:
    """The OPTIMIZER's ranking, which both OPTIMIZERs find alike."""
    found = rank(file)
    assert found is not None
    assert compiler.rank(file) == found
    return found


# ------------------------------------- What a FILE holds --------------------------------------


def test_a_rate_says_what_one_of_a_currency_is_worth_in_another() -> None:
    file = an_inn(YEN, rate("JPY", "EUR", "0.0061"))
    rates = [fact for fact in file.facts if isinstance(fact, Rate)]
    assert rates[0] == Rate("jpy-in-usd", "JPY", "USD", Decimal("0.006658"))
    # A WANT to spend less in dollars counts yen at the rate into dollars, in a unit fine enough
    # for it. The rate into euros is for a WANT in euros.
    spends = file.wants[1].spends
    assert spends is not None
    assert (spends.rates, spends.shift) == ((("JPY", 6658),), 6)
    assert (spends.fine, spends.too_much) == (100 * DOLLAR * FINER, 300 * DOLLAR * FINER)

    def stated(*facts: Document) -> Document:
        others = [starts_at("inn", 15), lasts("inn", "PT12H"), *facts]
        return trip_document(["sam"], ["kyoto"], [stays("inn", "kyoto")], others, [])

    assert refused(stated(rate("USD", "USD", "1"))) == (
        "/facts/2: a rate is from one currency into another"
    )
    assert refused(stated(rate("JPY", "USD", "0.000"))) == (
        "/facts/2: one JPY is worth more than nothing"
    )
    # Twelve decimal places at most, and no sign.
    for worth in ("0.0000000000001", "-0.0066"):
        assert f"at /facts/2/rate/worth, '{worth}' does not match" in refused(
            stated(rate("JPY", "USD", worth))
        )


# ------------------------------------ What a plan spends ------------------------------------


def test_a_price_in_another_currency_counts_at_the_rate_exactly() -> None:
    # A room for 20,000 yen counts for 133.16 dollars, and the dearer one for 199.74. The plan
    # shown first buys the room.
    found = ranked(an_inn(YEN))
    assert found.spent == (13_316 * DOLLAR * FINER // 100,)
    words = optimizer_report.as_text(an_inn(YEN), found)
    assert "What this plan spends, for each WANT to spend less:\n  cheap: 133.16 USD\n" in words
    assert "from room, for 20000 JPY from money" in words
    # An amount of nothing is nothing in every currency, with no rate.
    free = ranked(an_inn(rooms=("0 JPY", "30000 JPY")))
    assert (free.spent, free.unknowns) == ((0,), ())


def test_a_rate_counts_one_way_only() -> None:
    # What a dollar is worth in yen says nothing of what a yen is worth in dollars.
    backwards = ranked(an_inn(rate("USD", "JPY", "150.20")))
    assert backwards.spent == (None,)
    # Nor is a rate worked out through a third currency.
    through = ranked(an_inn(rate("JPY", "EUR", "0.0061"), rate("EUR", "USD", "1.0842")))
    assert through.spent == (None,)
    (unknown,) = through.unknowns
    assert isinstance(unknown, UnknownPrice)
    assert unknown.price_of == ("JPY", "USD")


def test_a_rate_found_out_later_outranks_an_earlier_one() -> None:
    # The yen rises: one is worth 0.0070 dollars. The earlier rate stays in the FILE.
    file = an_inn(YEN, rate("JPY", "USD", "0.0070", id="yen-rises", at=FOUND_LATER))
    assert [(each.fact.id, each.by) for each in file.outranked] == [("jpy-in-usd", "yen-rises")]
    spends = file.wants[1].spends
    assert spends is not None
    assert (spends.rates, spends.shift) == ((("JPY", 70),), 4)
    assert ranked(file).spent == (140 * DOLLAR * 10**4,)


# ---------------------------------- Where no FACT states one ----------------------------------


def test_where_no_fact_states_a_rate_finding_it_out_could_raise_the_best_score() -> None:
    file = an_inn()
    found = ranked(file)
    # Nobody knows what the room counts for in dollars, so the plan delivers nothing of
    # spending less. Where a yen is worth nothing, it delivers 10.
    assert found.spent == (None,)
    (unknown,) = found.unknowns
    assert isinstance(unknown, UnknownPrice)
    assert (unknown.price_of, found.best + unknown.rise) == (("JPY", "USD"), 100)
    words = optimizer_report.as_text(file, found)
    assert ", if one JPY is worth nothing in USD\n" in words
    assert "The question that could change a SCORE the most: what one JPY is worth in USD." in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    rise = str(unknown.rise)
    assert first["unknowns"] == [{"kind": "rate", "from": "JPY", "to": "USD", "rise": rise}]
    assert first["questions"][0] == {"kind": "rate", "change": rise, "from": "JPY", "to": "USD"}


# ------------------------------------- Nothing else converts -------------------------------------


@pytest.mark.parametrize("facts", [(), (YEN,)])
def test_no_answer_of_the_compiler_turns_on_a_rate(facts: tuple[Document, ...]) -> None:
    # The trip money spends at most 50 dollars. The room costs 20,000 yen, which counts for
    # 133.16 dollars in a WANT to spend less, but a cap counts only its own currency.
    file = an_inn(*facts, decisions=(cap("money", "50.00 USD"),))
    report = answers.check(file)
    assert report.answer is Answer.FEASIBLE
    assert report == answers.check(an_inn(decisions=(cap("money", "50.00 USD"),)))
    assert "jpy-in-usd" not in report.relies_on


def test_the_plan_shown_relies_on_the_rate_that_settles_what_it_spends() -> None:
    # The plan shown first buys the room in yen, so what it spends turns on the rate. It does
    # not turn on the rate from euros: nothing it buys costs euros.
    file = an_inn(YEN, rate("EUR", "USD", "1.0842"))
    relies_on = ranked(file).report.relies_on
    assert "jpy-in-usd" in relies_on
    assert "eur-in-usd" not in relies_on


def test_amounts_too_large_for_the_solver_are_ranked_by_trying_every_plan() -> None:
    # A rate with twelve decimal places makes the unit fine, and a WANT with large amounts then
    # counts more than the solver can add up. Both OPTIMIZERs still rank alike.
    wants = (must("stay", "sam"), spends_less("cheap", "1000000.00", "9000000.00", "sam"))
    file = an_inn(rate("JPY", "USD", "0.006658000001"), wants=wants)
    with pytest.raises(compiler.DoesNotFit):
        compiler._Ranking(file)  # pyright: ignore[reportPrivateUsage]
    assert ranked(file).spent == (20000 * 10**4 * 6_658_000_001,)
