"""A FACT can say when something about an OPTION can first be known as a length of time from
another moment: "the length of the visit is posted a day before it". Where the FILE fixes that
moment, a BET turns on that time. Where it does not, nobody knows the time yet, and the place
only might be a BET."""

from typing import Any, cast

import pytest

from agloe import report
from agloe.file import Counted, FileError, KnownFrom, instant
from agloe.view import trip
from tests.stories import FOUND, Document, at
from tests.test_bets import MONDAY, THURSDAY, a_bet, a_visit, bets, checked, on_offer, said

# The visit starts at 10:00 am on Saturday 15 May. Nobody has said how long it takes.
A_DAY_BEFORE = {"length": "P1D", "before": "start", "of": "visit"}
WHEN_IT_ENDS = {"length": "PT0S", "after": "end", "of": "visit"}


def known(what: str, stated: dict[str, str]) -> Document:
    """A FACT that something about the visit can first be known at a time counted from another
    moment."""
    return {
        "id": f"visit-{what}-known",
        "option": "visit",
        f"{what}_known_from": stated,
        "at": FOUND,
    }


def bet_as_json(*more: Any) -> dict[str, Any]:
    file = a_visit(on_offer(), MONDAY, *more)
    found = report.as_json(file, checked(file))
    cases = cast("list[list[dict[str, Any]]]", found["missing"])
    (bet,) = [bet for case in cases for needed in case for bet in needed["bets"]]
    return bet


# The format.


def test_the_time_can_count_from_the_start_of_an_option() -> None:
    file = a_visit(known("duration", A_DAY_BEFORE))
    assert file.known_from("visit", "duration") == KnownFrom(
        "visit-duration-known",
        "visit",
        "duration",
        instant(at(10, day=14)),
        Counted("P1D", 1, 0, False, "start", "visit"),
    )


def test_a_moment_that_nobody_knows_leaves_the_time_unknown() -> None:
    """Nobody has said how long the visit takes, so nobody knows when it ends."""
    said = a_visit(known("duration", WHEN_IT_ENDS)).known_from("visit", "duration")
    assert said is not None and said.at is None and said.counted is not None


def test_the_time_counts_from_no_purchase() -> None:
    with pytest.raises(FileError) as refused:
        a_visit(known("start", {"length": "PT1H", "after": "purchase"}))
    assert "/start_known_from: only a term counts from the purchase" in str(refused.value)


# Which place is a BET.


def test_a_bet_turns_on_a_time_counted_from_a_known_moment() -> None:
    """A day before the visit is Friday at 10:00 am, after the OFFER expires on Thursday."""
    assert bets(a_visit(on_offer(), MONDAY, known("duration", A_DAY_BEFORE))) == [
        a_bet(at=instant(at(10, day=14)))
    ]
    # 48 hours before it is Thursday at 10:00 am: Sam can wait for the length.
    early = {**A_DAY_BEFORE, "length": "PT48H"}
    assert bets(a_visit(on_offer(), MONDAY, known("duration", early))) == []


def test_with_a_time_that_nobody_knows_the_place_might_be_a_bet() -> None:
    assert bets(a_visit(on_offer(), MONDAY, known("duration", WHEN_IT_ENDS))) == [
        a_bet(known=None, at=instant(THURSDAY))
    ]


# The report.


def test_the_bet_says_how_the_file_states_the_time() -> None:
    lines = said(a_visit(on_offer(), MONDAY, known("duration", A_DAY_BEFORE)))
    assert (
        "how long visit takes can first be known at 10:00 am on Friday 14 May 2027 (1 day before"
        " visit starts): visit-duration-known states it."
    ) in lines[3]
    assert bet_as_json(known("duration", A_DAY_BEFORE))["known_from_stated"] == A_DAY_BEFORE


def test_a_bet_on_a_time_that_nobody_knows_names_the_fact() -> None:
    lines = said(a_visit(on_offer(), MONDAY, known("duration", WHEN_IT_ENDS)))
    assert lines[3].startswith(
        "  visit might be a BET for sam: visit-duration-known says that how long visit takes can"
        " first be known when visit ends (not known yet, since no FACT fixes when visit ends). If"
        " that is at 5:00 pm on Thursday 13 May 2027, it is one:"
    )
    found = bet_as_json(known("duration", WHEN_IT_ENDS))
    assert (found["known_from"], found["known_from_fact"]) == (None, "visit-duration-known")
    assert found["known_from_stated"] == WHEN_IT_ENDS


def test_the_fact_in_words_as_a_record() -> None:
    file = a_visit(on_offer(), MONDAY, known("duration", A_DAY_BEFORE))
    clock = report.clock_for(file, checked(file))
    record = report._record(file, clock, "visit-duration-known")  # pyright: ignore[reportPrivateUsage]
    assert record == (
        "how long visit takes can first be known at 10:00 am on Friday 14 May 2027 (1 day before"
        " visit starts)"
    )


# The page.


def test_a_page_is_sent_how_the_file_counts_the_time() -> None:
    for stated, time, words in (
        (
            A_DAY_BEFORE,
            {"at": "2027-05-14T10:00:00", "offset": None},
            "1 day before visit starts",
        ),
        (WHEN_IT_ENDS, None, "when visit ends"),
    ):
        file = a_visit(on_offer(), MONDAY, known("duration", stated))
        sent = trip.shown(file, checked(file))
        assert sent is not None
        options = cast("list[dict[str, Any]]", sent["options"])
        (visit,) = [option for option in options if option["id"] == "visit"]
        assert visit["known_from"]["duration"] == time
        assert visit["known_counted"] == {"start": None, "duration": words, "cutoff": None}
