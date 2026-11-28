"""A BET: a place has to be bought before anybody can know a FACT that can make it clash."""

from decimal import Decimal
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, KnownFrom, Money, instant
from tests.stories import (
    at,
    booking,
    cutoff,
    known_from,
    lasts,
    lock,
    needs_no_right,
    needs_right,
    now,
    offer,
    starts_at,
    stays,
    trip,
)

SUNDAY = at(9, day=9)
MONDAY = now(9, day=10)
WEDNESDAY = at(9, day=12)
THURSDAY = at(17, day=13)  # when the OFFER of these stories expires: 5:00 pm on 13 May
FRIDAY = at(9, day=14)  # when the length of the visit can first be known
TEN = Money(Decimal("10.00"), "USD")


def a_visit(*more: Any, persons: tuple[str, ...] = ("alex", "sam")) -> File:
    """A visit at 10:00 am and lunch at 12:00 pm, at one PLACE. LOCKs put everybody in both.

    The visit needs a ticket, and Alex has one. Nobody has said how long the visit takes.
    """
    facts = [
        starts_at("visit", 10),
        cutoff("visit", "PT0S"),
        needs_right("visit"),
        booking("visit", "alex"),
        starts_at("lunch", 12),
        lasts("lunch", "PT1H"),
        cutoff("lunch", "PT0S"),
        needs_no_right("lunch"),
        *more,
    ]
    decisions = [lock("visit", *persons), lock("lunch", *persons)]
    options = [stays("visit", "tower"), stays("lunch", "tower")]
    return trip(list(persons), ["tower"], options, facts, decisions, rights=True)


def on_offer(expires: str = THURSDAY, places: int = 2, id: str | None = None) -> Any:
    return offer("visit", places, id=id, expires=expires)


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def said(file: File) -> list[str]:
    return report.as_text(file, checked(file)).splitlines()


# The format.


def test_a_fact_says_when_something_about_an_option_can_first_be_known() -> None:
    file = a_visit(
        known_from("visit", "duration", FRIDAY),
        known_from("lunch", "start", WEDNESDAY),
        known_from("lunch", "cutoff", THURSDAY),
    )
    assert [fact for fact in file.facts if isinstance(fact, KnownFrom)] == [
        KnownFrom("visit-duration-known", "visit", "duration", instant(FRIDAY)),
        KnownFrom("lunch-start-known", "lunch", "start", instant(WEDNESDAY)),
        KnownFrom("lunch-cutoff-known", "lunch", "cutoff", instant(THURSDAY)),
    ]
    assert file.known_from("visit", "duration") == KnownFrom(
        "visit-duration-known", "visit", "duration", instant(FRIDAY)
    )
    assert file.known_from("visit", "start") is None
    assert file.known_from("lunch", "duration") is None


def test_a_file_states_such_a_time_once_for_an_option() -> None:
    again = {"id": "again", "option": "visit", "duration_known_from": WEDNESDAY}
    with pytest.raises(FileError) as refused:
        a_visit(known_from("visit", "duration", FRIDAY), again)
    assert "/facts/9: another FACT already states this about visit" in str(refused.value)
    # One for each thing that can be known, and one for each OPTION.
    a_visit(
        known_from("visit", "duration", FRIDAY),
        known_from("visit", "start", FRIDAY),
        known_from("visit", "cutoff", FRIDAY),
        known_from("lunch", "duration", FRIDAY),
    )


def test_such_a_fact_names_an_option_of_the_file_and_a_real_time() -> None:
    with pytest.raises(FileError) as refused:
        a_visit(known_from("dinner", "duration", FRIDAY))
    assert "dinner is not an OPTION in this FILE" in str(refused.value)
    wrong = "2027-02-30T09:00:00-06:00[America/Chicago]"
    with pytest.raises(FileError) as refused:
        a_visit(known_from("visit", "duration", wrong))
    assert f"{wrong} is not a real date and time" in str(refused.value)


def test_a_fact_states_one_such_time_and_nothing_else() -> None:
    both = {"id": "both", "option": "visit", "duration": "PT1H", "duration_known_from": FRIDAY}
    with pytest.raises(FileError) as refused:
        a_visit(both)
    assert "/facts/8: fits no known shape" in str(refused.value)


def test_a_file_can_state_the_answer_and_when_it_could_first_be_known() -> None:
    """Nothing reads the time then: no plan relies on it, and the report is as without it."""
    stated = [lasts("visit", "PT1H"), on_offer(), MONDAY]
    with_it = a_visit(*stated, known_from("visit", "duration", FRIDAY))
    found, plain = checked(with_it), checked(a_visit(*stated))
    assert found.answer is Answer.FEASIBLE
    assert found == plain
    assert "visit-duration-known" not in found.relies_on
    assert report.as_text(with_it, found) == report.as_text(a_visit(*stated), plain)


def test_no_conflict_holds_such_a_fact() -> None:
    """Lunch starts before the visit can end, whatever anybody comes to know."""
    late = known_from("lunch", "duration", FRIDAY)
    file = a_visit(lasts("visit", "PT3H"), on_offer(), MONDAY, late)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "lunch-duration-known" not in found.conflict


def test_the_fact_in_words_as_a_record() -> None:
    file = a_visit(on_offer(), MONDAY, known_from("visit", "duration", FRIDAY))
    clock = report.clock_for(file, checked(file))
    record = report._record(file, clock, "visit-duration-known")  # pyright: ignore[reportPrivateUsage]
    assert record == "how long visit takes can first be known at 9:00 am on Friday 14 May 2027"
    for what, words in (
        ("start", "when visit starts"),
        ("cutoff", "how long before visit starts people must be at tower"),
    ):
        other = a_visit(on_offer(), MONDAY, known_from("visit", what, FRIDAY))
        record = report._record(other, clock, f"visit-{what}-known")  # pyright: ignore[reportPrivateUsage]
        assert record == f"{words} can first be known at 9:00 am on Friday 14 May 2027"
