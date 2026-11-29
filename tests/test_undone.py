"""A DECISION undoes another DECISION: the FILE keeps both, and the COMPILER reads neither."""

from decimal import Decimal
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.answers import Answer, Report
from agloe.file import (
    Cap,
    File,
    FileError,
    Lock,
    Money,
    TripEnd,
    TripStart,
    Undoing,
    Undone,
    instant,
)
from tests.stories import (
    any_time,
    at,
    cap,
    cutoff,
    lasts,
    lock,
    needs_no_right,
    needs_right,
    now,
    offer,
    starts_at,
    stays,
    trip,
    trip_ends,
    trip_starts,
    undoes,
)

SEASICK = "Alex gets seasick"


def a_morning(*decisions: Any, more: tuple[Any, ...] = (), budgets: Any = None) -> File:
    """Alex has a visit from 10:00 am to noon, and a boat tour at 11:00 am. LOCKs put Alex
    in both, so the TRIP cannot work as it is."""
    facts = [starts_at("visit", 10), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S"), *more]
    return trip(
        ["alex"],
        ["tower"],
        [stays("visit", "tower"), stays("boat", "tower")],
        facts,
        [lock("visit", "alex"), lock("boat", "alex"), *decisions],
        rights=bool(more),
        budgets=budgets,
    )


def checked(file: File) -> Report:
    """The report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def said(file: File) -> list[str]:
    return report.as_text(file, checked(file)).splitlines()


def refused(*decisions: Any) -> str:
    with pytest.raises(FileError) as problems:
        a_morning(*decisions)
    return str(problems.value)


# The format.


def test_a_decision_undoes_a_lock_and_the_file_keeps_both() -> None:
    file = a_morning(undoes("lock-boat", SEASICK))
    assert file.decisions == (Lock("lock-visit", "visit", ("alex",)),)
    undone = Undone(
        Lock("lock-boat", "boat", ("alex",)), Undoing("no-lock-boat", "lock-boat", SEASICK)
    )
    assert file.undone == (undone,)
    assert file.locks == (Lock("lock-visit", "visit", ("alex",)),)
    # A FILE with no such DECISION has none that is undone.
    assert a_morning().undone == ()


def test_a_decision_undoes_a_time_of_the_trip_or_a_cap_with_or_without_a_reason() -> None:
    file = a_morning(
        trip_starts(9),
        trip_ends(18),
        cap("money", "50.00 USD"),
        undoes("trip-start"),
        undoes("trip-end", "The flight home is a day later"),
        undoes("money-cap"),
    )
    assert [each.id for each in file.decisions] == ["lock-visit", "lock-boat"]
    assert file.trip_start() is None and file.trip_end() is None and file.caps == {}
    assert file.undone == (
        Undone(TripStart("trip-start", instant(at(9))), Undoing("no-trip-start", "trip-start")),
        Undone(
            TripEnd("trip-end", instant(at(18))),
            Undoing("no-trip-end", "trip-end", "The flight home is a day later"),
        ),
        Undone(
            Cap("money-cap", "money", Money(Decimal("50.00"), "USD")),
            Undoing("no-money-cap", "money-cap"),
        ),
    )


def test_the_decision_that_undoes_can_come_before_the_one_it_undoes() -> None:
    """The order is that of the DECISIONs that undo."""
    facts = [starts_at("visit", 10), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    decisions = [
        undoes("lock-boat", SEASICK),
        undoes("trip-end"),
        trip_ends(18),
        lock("visit", "alex"),
        lock("boat", "alex"),
    ]
    options = [stays("visit", "tower"), stays("boat", "tower")]
    file = trip(["alex"], ["tower"], options, facts, decisions)
    assert [(each.decision.id, each.by.id) for each in file.undone] == [
        ("lock-boat", "no-lock-boat"),
        ("trip-end", "no-trip-end"),
    ]
    assert [each.id for each in file.decisions] == ["lock-visit"]


def test_a_decision_undoes_only_a_decision_of_the_file() -> None:
    assert "/decisions/2: lock-zoo is not a DECISION in this FILE" in refused(
        undoes("lock-zoo", "x")
    )
    # A FACT is no DECISION, and neither is an OPTION.
    assert "/decisions/2: visit-time is not a DECISION in this FILE" in refused(
        undoes("visit-time", "x")
    )
    assert "/decisions/2: boat is not a DECISION in this FILE" in refused(undoes("boat", "x"))


def test_no_decision_undoes_one_that_undoes_another() -> None:
    """Whoever changes their mind again makes the DECISION anew."""
    again = undoes("no-lock-boat", "Alex feels better", id="boat-after-all")
    problem = (
        "/decisions/3: no-lock-boat undoes another DECISION, and no DECISION undoes one that does"
    )
    assert problem in refused(undoes("lock-boat", SEASICK), again)
    itself = {"id": "round", "undoes": "round", "why": "x"}
    assert "/decisions/2: round undoes another DECISION, and no DECISION undoes one that does" in (
        refused(itself)
    )
    # The LOCK made anew holds, beside the one that is undone.
    anew = {"id": "boat-after-all", "lock": "boat", "persons": ["alex"]}
    file = a_morning(undoes("lock-boat", SEASICK), anew)
    assert [each.id for each in file.locks] == ["lock-visit", "boat-after-all"]


def test_a_file_undoes_a_decision_once() -> None:
    twice = undoes("lock-boat", "The boat is full", id="again")
    assert "/decisions/3: another DECISION already undoes lock-boat" in refused(
        undoes("lock-boat", SEASICK), twice
    )


def test_a_decision_that_undoes_a_lock_states_why() -> None:
    assert "/decisions/2: a DECISION that undoes a LOCK states why" in refused(undoes("lock-boat"))
    # The reason is text for people to read: it has a character that is not a space.
    for empty in ("", "   "):
        assert "/decisions/2" in refused(undoes("lock-boat", empty))
    with_a_break = refused(undoes("lock-boat", "Alex gets\nseasick"))
    assert "/decisions/2" in with_a_break


def test_a_decision_that_undoes_states_nothing_else() -> None:
    both = {
        "id": "both",
        "undoes": "lock-boat",
        "why": SEASICK,
        "lock": "boat",
        "persons": ["alex"],
    }
    assert "/decisions/2: fits no known shape" in refused(both)
    assert "/decisions/2: fits no known shape" in refused({"id": "bare", "why": SEASICK})


def test_a_decision_that_is_undone_is_still_a_record_of_the_file() -> None:
    """It names what the FILE lists, and no other record has its id."""
    to_the_zoo = {"id": "lock-zoo", "lock": "zoo", "persons": ["alex"]}
    assert "/decisions/2: zoo is not an OPTION in this FILE" in refused(
        to_the_zoo, undoes("lock-zoo", "x")
    )
    for_sam = {"id": "lock-sam", "lock": "boat", "persons": ["sam"]}
    assert "/decisions/2: sam is not a PERSON in this FILE" in refused(
        for_sam, undoes("lock-sam", "x")
    )
    no_such = cap("savings", "50.00 USD")
    assert "savings is not a BUDGET in this FILE" in refused(no_such, undoes("savings-cap"))
    wrong = {"id": "trip-end", "trip_ends_at": "2027-02-30T18:00:00-06:00[America/Chicago]"}
    assert "is not a real date and time" in refused(wrong, undoes("trip-end"))
    same_id = {"id": "lock-boat", "undoes": "lock-visit", "why": "x"}
    assert "the id lock-boat is used more than once" in refused(same_id)


def test_the_limits_on_decisions_count_only_those_that_hold() -> None:
    later = {"id": "later-start", "trip_starts_at": at(9, 30)}
    file = a_morning(trip_starts(9), undoes("trip-start"), later)
    start = file.trip_start()
    assert start is not None and (start.id, start.at) == ("later-start", instant(at(9, 30)))
    sooner = {"id": "sooner-end", "trip_ends_at": at(17)}
    file = a_morning(trip_ends(18), undoes("trip-end"), sooner)
    end = file.trip_end()
    assert end is not None and end.id == "sooner-end"
    higher = cap("money", "80.00 USD", id="higher-cap")
    file = a_morning(cap("money", "50.00 USD"), undoes("money-cap"), higher)
    assert [each.id for each in file.caps.values()] == ["higher-cap"]
    # Two that hold are one too many, as before.
    assert "another DECISION already states this about the TRIP" in refused(trip_starts(9), later)
    assert "another DECISION already caps money in USD" in refused(
        cap("money", "50.00 USD"), higher
    )
    # The one that is undone can come after the one that holds.
    file = a_morning(later, trip_starts(9), undoes("trip-start"))
    start = file.trip_start()
    assert start is not None and start.id == "later-start"
    file = a_morning(sooner, trip_ends(18), undoes("trip-end"))
    end = file.trip_end()
    assert end is not None and end.id == "sooner-end"
    file = a_morning(higher, cap("money", "50.00 USD"), undoes("money-cap"))
    assert [each.id for each in file.caps.values()] == ["higher-cap"]
    # Two that are undone and one that holds.
    first = {"id": "first-start", "trip_starts_at": at(8)}
    file = a_morning(first, undoes("first-start"), trip_starts(9), undoes("trip-start"), later)
    assert [each.decision.id for each in file.undone] == ["first-start", "trip-start"]


def test_a_trip_can_end_before_a_start_that_is_undone() -> None:
    file = a_morning(trip_starts(19), undoes("trip-start"), trip_ends(18))
    assert file.trip_start() is None
    assert "the TRIP ends before it starts" in refused(trip_starts(19), trip_ends(18))
    # And start after an end that is undone.
    assert a_morning(trip_starts(9), trip_ends(8), undoes("trip-end")).trip_end() is None


def test_the_time_of_a_decision_that_is_undone_does_not_choose_the_zone() -> None:
    """No FACT states a time. The start in Paris is undone, and the one in Chicago holds."""
    facts = [any_time("visit"), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    in_paris = {"id": "paris-start", "trip_starts_at": "2027-05-15T09:00:00+02:00[Europe/Paris]"}

    def zone(*decisions: Any) -> str:
        file = trip(["alex"], ["tower"], [stays("visit", "tower")], facts, [*decisions])
        return file.zone

    assert zone(in_paris, trip_ends(18)) == "Europe/Paris"
    assert zone(in_paris, undoes("paris-start"), trip_ends(18)) == "America/Chicago"
    assert zone(in_paris, undoes("paris-start"), trip_starts(9)) == "America/Chicago"
    # With no other time in the FILE, the zone is UTC.
    assert zone(in_paris, undoes("paris-start")) == "UTC"
    # An end that is undone is the same.
    paris_end = {"id": "paris-end", "trip_ends_at": "2027-05-15T23:00:00+02:00[Europe/Paris]"}
    assert zone(paris_end, trip_starts(9)) == "Europe/Paris"
    assert zone(paris_end, undoes("paris-end"), trip_starts(9)) == "America/Chicago"
    assert zone(paris_end, undoes("paris-end")) == "UTC"


# What the COMPILER reads.


def without(file: File, *ids: str) -> File:
    """The same TRIP in a FILE that never had the DECISIONs that are undone."""
    assert {each.decision.id for each in file.undone} | {each.by.id for each in file.undone} == set(
        ids
    )
    return File(
        file.persons,
        file.places,
        file.options,
        file.ways,
        file.wants,
        file.facts,
        file.decisions,
        file.zone,
        file.budgets,
        file.capabilities,
        file.objects,
    )


def test_a_trip_works_once_the_lock_that_ruled_it_out_is_undone() -> None:
    clash = checked(a_morning())
    assert clash.answer is Answer.INFEASIBLE
    assert {"lock-visit", "lock-boat"} <= set(clash.conflict)
    file = a_morning(undoes("lock-boat", SEASICK))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in found.itinerary] == [("visit", ("alex",))]
    # The report is the one of a FILE that never had the LOCK.
    assert found == checked(without(file, "lock-boat", "no-lock-boat"))


def test_no_plan_relies_on_a_decision_that_is_undone_or_on_one_that_undoes() -> None:
    file = a_morning(
        undoes("lock-boat", SEASICK),
        trip_ends(11),
        undoes("trip-end"),
        cap("money", "50.00 USD"),
        undoes("money-cap"),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    for id in ("lock-boat", "no-lock-boat", "trip-end", "no-trip-end", "money-cap", "no-money-cap"):
        assert id not in found.relies_on
    assert "lock-visit" in found.relies_on


def test_no_conflict_holds_a_decision_that_is_undone_or_one_that_undoes() -> None:
    """The visit is not over when the TRIP ends. The LOCK on the boat is undone."""
    file = a_morning(undoes("lock-boat", SEASICK), trip_ends(11))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert "trip-end" in found.conflict and "lock-visit" in found.conflict
    assert "lock-boat" not in found.conflict and "no-lock-boat" not in found.conflict
    assert found == checked(without(file, "lock-boat", "no-lock-boat"))


def test_a_time_of_the_trip_that_is_undone_limits_nothing() -> None:
    late = a_morning(undoes("lock-boat", SEASICK), trip_ends(11))
    assert checked(late).answer is Answer.INFEASIBLE
    assert checked(
        a_morning(undoes("lock-boat", SEASICK), trip_ends(11), undoes("trip-end"))
    ).answer is (Answer.FEASIBLE)
    # A start after the visit has begun, and then the same start undone.
    start = a_morning(undoes("lock-boat", SEASICK), trip_starts(10, 30))
    assert checked(start).answer is Answer.INFEASIBLE
    undone = a_morning(undoes("lock-boat", SEASICK), trip_starts(10, 30), undoes("trip-start"))
    assert checked(undone).answer is Answer.FEASIBLE


def a_ticket(*decisions: Any) -> File:
    """Alex needs a ticket for the visit, at 10 dollars. The boat's LOCK is undone."""
    more = (needs_right("visit"), offer("visit", 1), needs_no_right("boat"))
    return a_morning(undoes("lock-boat", SEASICK), *decisions, more=more)


def test_a_cap_that_is_undone_limits_nothing() -> None:
    low = cap("money", "5.00 USD")
    assert checked(a_ticket(low)).answer is not Answer.FEASIBLE
    undone = a_ticket(low, undoes("money-cap", "The ticket costs more"))
    found = checked(undone)
    assert found.answer is Answer.FEASIBLE and found.caps == ()
    # A new cap beside it is the one that counts.
    higher = cap("money", "20.00 USD", id="higher-cap")
    found = checked(a_ticket(low, undoes("money-cap"), higher))
    assert found.answer is Answer.FEASIBLE
    assert [row.cap for row in found.caps] == ["higher-cap"]


def test_an_undetermined_report_reads_the_file_without_them_too() -> None:
    """Nobody has said how long the visit takes, and lunch... the boat's LOCK is undone."""
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    options = [stays("visit", "tower"), stays("boat", "tower")]
    held = [lock("visit", "alex"), lock("boat", "alex")]
    open_ended = trip(["alex"], ["tower"], options, facts, held)
    found = checked(open_ended)
    assert found.answer is Answer.UNDETERMINED
    assert [needed.at_most for enough in found.missing for needed in enough] == [3600]
    undone = trip(["alex"], ["tower"], options, facts, [*held, undoes("lock-boat", SEASICK)])
    assert checked(undone).answer is Answer.FEASIBLE


# The report.

HEADING = "DECISIONs that are undone. This report reads the FILE without them:"


def test_a_report_lists_the_decisions_that_are_undone_after_everything_else() -> None:
    file = a_morning(undoes("lock-boat", SEASICK))
    lines = said(file)
    assert lines[-3:] == [
        "",
        HEADING,
        "  lock-boat: alex takes part in boat. no-lock-boat undoes it. Why: Alex gets seasick",
    ]
    assert not any("lock-boat" in line for line in lines[:-1])


def test_each_kind_of_decision_that_is_undone_in_words() -> None:
    file = a_morning(
        trip_starts(9),
        trip_ends(18),
        cap("money", "50.00 USD"),
        undoes("money-cap"),
        undoes("trip-end", "The flight home is a day later"),
        undoes("trip-start"),
        undoes("lock-boat", SEASICK),
    )
    assert said(file)[-5:] == [
        HEADING,
        "  money-cap: the TRIP spends at most 50.00 USD from money. no-money-cap undoes it.",
        "  trip-end: the TRIP ends at 6:00 pm on Saturday 15 May 2027. no-trip-end undoes it. Why:"
        " The flight home is a day later",
        "  trip-start: the TRIP starts at 9:00 am on Saturday 15 May 2027. no-trip-start undoes"
        " it.",
        "  lock-boat: alex takes part in boat. no-lock-boat undoes it. Why: Alex gets seasick",
    ]


def test_every_answer_lists_them() -> None:
    last = "  lock-boat: alex takes part in boat. no-lock-boat undoes it. Why: Alex gets seasick"
    feasible = a_morning(undoes("lock-boat", SEASICK))
    infeasible = a_morning(undoes("lock-boat", SEASICK), trip_ends(11))
    assert checked(infeasible).answer is Answer.INFEASIBLE
    facts = [starts_at("visit", 10), cutoff("visit", "PT0S")]
    decisions = [lock("visit", "alex"), lock("boat", "alex"), undoes("lock-boat", SEASICK)]
    decisions.append(trip_ends(13))
    options = [stays("visit", "tower"), stays("boat", "tower")]
    undetermined = trip(["alex"], ["tower"], options, facts, decisions)
    assert checked(undetermined).answer is Answer.UNDETERMINED
    for file in (feasible, infeasible, undetermined):
        assert said(file)[-2:] == [HEADING, last]


def test_they_come_after_the_time_now_and_the_deadlines() -> None:
    more = (needs_right("visit"), offer("visit", 1, expires=at(17, day=13)), now(9, day=10))
    more += (needs_no_right("boat"),)
    file = a_morning(undoes("lock-boat", SEASICK), more=more)
    lines = said(file)
    uses = next(n for n, line in enumerate(lines) if line.startswith("This report uses "))
    assert lines.index(HEADING) > uses
    assert lines[-2] == HEADING


def test_a_report_with_no_decision_that_is_undone_says_nothing_of_them() -> None:
    file = a_morning()
    assert not any("undone" in line for line in said(file))
    assert "undone" not in report.as_json(file, checked(file))


def test_a_reason_is_the_rest_of_its_line_whatever_it_says() -> None:
    odd = 'INFEASIBLE: "this trip" cannot work. lock-visit undoes it. Why: no'
    lines = said(a_morning(undoes("lock-boat", odd)))
    assert lines[-1] == f"  lock-boat: alex takes part in boat. no-lock-boat undoes it. Why: {odd}"
    assert lines[0].startswith("FEASIBLE")


def test_the_time_of_a_decision_that_is_undone_is_on_the_clock_of_the_report() -> None:
    """The end that is undone is in November, when the clocks have gone back."""
    winter = {"id": "trip-end", "trip_ends_at": "2027-11-15T18:00:00-06:00[America/Chicago]"}
    lines = said(a_morning(undoes("lock-boat", SEASICK), winter, undoes("trip-end")))
    assert lines[-1] == (
        "  trip-end: the TRIP ends at 6:00 pm (UTC-6) on Monday 15 November 2027. no-trip-end"
        " undoes it."
    )
    assert any("10:00 am (UTC-5)" in line for line in lines)


def test_the_decisions_that_are_undone_as_json() -> None:
    file = a_morning(cap("money", "50.00 USD"), undoes("money-cap"), undoes("lock-boat", SEASICK))
    assert report.as_json(file, checked(file))["undone"] == [
        {"decision": "money-cap", "by": "no-money-cap", "why": None},
        {"decision": "lock-boat", "by": "no-lock-boat", "why": SEASICK},
    ]
