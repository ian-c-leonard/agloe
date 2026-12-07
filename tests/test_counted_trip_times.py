"""A DECISION can say when the TRIP starts or ends as a length of time from the start or the end
of an OPTION: "the TRIP ends when the flight home lands". Where the FILE fixes that moment, the
time is read as if the DECISION stated it. Where it does not, nobody knows the time yet: in the
worst case nothing is within the TRIP, and in the best case nothing limits it. The DECISION is
not set aside, since that would let a limit that people decided go unchecked."""

import json
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report, starters
from agloe.answers import Answer
from agloe.file import Counted, FileError, TripEnd, TripStart, counted, instant, load
from agloe.reference import Unknown, unknowns
from agloe.view import trip as view
from tests.stories import (
    EXAMPLES,
    any_time,
    at,
    cutoff,
    lasts,
    lock,
    moves,
    starts_at,
    stays,
    takes,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_tied_starts import tied
from tests.test_times_of_day import checked
from tests.test_view_calendar import calendar, in_words

STORY = EXAMPLES / "the-times-of-the-trip"
WHEN_IT_LANDS = {"length": "PT0S", "after": "end", "of": "flight"}

type Document = dict[str, Any]


def counts(length: str, side: str, moment: str, option: str) -> Counted:
    days, seconds = counted(length)
    return Counted(length, days, seconds, side == "after", moment, option)


def the_story(**decided: object) -> Document:
    """The FILE of the story in which Alex and Sam see the museum and fly home, with these
    DECISIONs about the TRIP stating these times: an id with what it states now."""
    document = cast("Document", json.loads((STORY / "works.json").read_text()))
    for decision in document["decisions"]:
        if decision["id"] in decided:
            key = "trip_starts_at" if "trip_starts_at" in decision else "trip_ends_at"
            decision[key] = decided[decision["id"]]
    return document


def without(document: Document, *records: str) -> Document:
    kept = dict(document)
    kept["facts"] = [each for each in document["facts"] if each["id"] not in records]
    return kept


def moment(hour: int, minute: int = 0, day: int = 15) -> int:
    return instant(at(hour, minute, day))


def words(document: Document) -> list[str]:
    file = load(document)
    return report.as_text(file, checked(file)).splitlines()


# The format.


def test_the_trip_ends_when_the_flight_lands() -> None:
    """The flight leaves at 5:00 pm and takes 2 h 30 min, so the TRIP ends at 7:30 pm."""
    file = load(the_story(**{"trip-end": WHEN_IT_LANDS}))
    assert file.trip_end() == TripEnd(
        "trip-end", moment(19, 30), counts("PT0S", "after", "end", "flight")
    )
    assert file.trip_closes() == moment(19, 30)
    assert file.trip_not_known() == ()


def test_the_trip_starts_a_day_before_the_visit_by_its_clock() -> None:
    """A day counts on the clock of the moment: the day before 2:00 pm on Saturday is 2:00 pm
    on Friday, and hours are exact."""
    before = {"length": "P1DT1H", "before": "start", "of": "museum-visit"}
    file = load(the_story(**{"trip-start": before}))
    assert file.trip_opens() == moment(13, day=14)
    assert file.trip_start() == TripStart(
        "trip-start", moment(13, day=14), counts("P1DT1H", "before", "start", "museum-visit")
    )


def test_a_trip_counts_from_no_purchase() -> None:
    with pytest.raises(FileError, match="only a term counts from the purchase"):
        load(the_story(**{"trip-end": {"length": "PT1H", "after": "purchase"}}))


def test_a_trip_counts_from_an_option_of_the_file() -> None:
    with pytest.raises(FileError, match="is not an OPTION in this FILE"):
        load(the_story(**{"trip-end": {"length": "PT1H", "after": "end", "of": "ferry"}}))


def test_a_trip_that_ends_before_it_starts_is_refused_where_that_can_be_told() -> None:
    """Both count from when the flight starts, by hours alone: nobody knows when that is, and
    still the TRIP ends before it starts."""
    document = the_story(
        **{
            "trip-start": {"length": "PT1H", "before": "start", "of": "flight"},
            "trip-end": {"length": "PT2H", "before": "start", "of": "flight"},
        }
    )
    document = without(document, "flight-time")
    with pytest.raises(FileError, match="the TRIP ends before it starts"):
        load(document)


def test_a_time_that_nobody_knows_yet_is_noted() -> None:
    """Nobody has said how long the flight takes, so nobody knows when it lands."""
    file = load(without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length"))
    end = file.trip_end()
    assert end is not None and end.at is None
    assert file.trip_closes() is None
    assert file.trip_not_known() == (end,)
    assert unknowns(file)[-1] == Unknown("trip end")


# What the checkers find.


def test_the_trip_works_with_the_end_that_the_flight_gives() -> None:
    """The flight lands at 7:30 pm, which is when the TRIP ends: the last second is in it."""
    file = load(the_story(**{"trip-end": WHEN_IT_LANDS}))
    assert checked(file).answer == Answer.FEASIBLE


def test_an_end_counted_too_early_rules_every_plan_out() -> None:
    """The TRIP ends half an hour before the flight lands: four records conflict, the
    DECISION among them."""
    early = {"length": "PT30M", "before": "end", "of": "flight"}
    file = load(the_story(**{"trip-end": early}))
    found = checked(file)
    assert found.answer == Answer.INFEASIBLE
    assert set(found.conflict) == {"flight-time", "flight-length", "trip-end", "lock-flight"}
    assert "  trip-end: the TRIP ends at 7:00 pm on Saturday 15 May 2027 (30 min before Flight" in (
        "\n".join(words(the_story(**{"trip-end": early})))
    )


def test_in_the_worst_case_nothing_is_within_a_trip_whose_end_nobody_knows() -> None:
    """Nobody knows when the flight lands, so nobody knows when the TRIP ends. The plan works
    if the TRIP ends late enough."""
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    found = checked(load(document))
    assert found.answer == Answer.UNDETERMINED
    said = words(document)
    assert "The trip works if the TRIP ends late enough." in said
    assert said[-2:] == [
        "When the TRIP starts or ends, where nobody knows it yet. In the worst case, nothing is"
        " within the TRIP:",
        "  trip-end: the TRIP ends when Flight home ends (not known yet, since no FACT fixes when"
        " Flight home ends).",
    ]


def test_a_trip_whose_start_nobody_knows_works_where_it_can_start_early_enough() -> None:
    """The TRIP starts a day before a train whose start the planners choose. A day counts on
    the clock, so that time does not move with the plan: nobody knows it. The visit at 2:00 pm
    then works if the TRIP starts early enough."""
    before = {"length": "P1D", "before": "start", "of": "blue-line"}
    document = the_story(**{"trip-start": before})
    found = checked(load(document))
    assert found.answer == Answer.UNDETERMINED
    assert "The trip works if the TRIP starts early enough." in words(document)


def test_a_trip_whose_time_nobody_knows_is_not_saved_by_it() -> None:
    """Even with no limit to when the TRIP ends, the flight leaves before the visit is over:
    the answer is INFEASIBLE, and the DECISION is no part of the conflict."""
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    for fact in document["facts"]:
        if fact["id"] == "flight-time":
            fact["starts_at"] = at(14, 30)
    found = checked(load(document))
    assert found.answer == Answer.INFEASIBLE
    assert "trip-end" not in found.conflict


def test_a_plan_with_nothing_in_it_is_within_any_trip() -> None:
    """With no LOCK, nobody has to do anything: the empty plan works in the worst case too."""
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    document["decisions"] = [
        each for each in document["decisions"] if not str(each["id"]).startswith("lock-")
    ]
    assert checked(load(document)).answer == Answer.FEASIBLE


# A WANT for each day.

NIGHTS = EXAMPLES / "a-bed-each-night" / "three-nights.json"


def nights(**changed: object) -> Document:
    """Three nights at a hotel, with the TRIP's end counted from the last night's end."""
    document = cast("Document", json.loads(NIGHTS.read_text()))
    for decision in document["decisions"]:
        if "trip_ends_at" in decision:
            decision["trip_ends_at"] = changed.get("ends", decision["trip_ends_at"])
    return document


def test_a_want_for_each_day_needs_to_know_when_the_trip_ends() -> None:
    document = nights(ends={"length": "PT1H", "after": "start", "of": "nobody-knows"})
    options = cast("list[Document]", document["options"])
    options.append({"id": "nobody-knows", "name": "Late checkout", "place": options[0]["place"]})
    with pytest.raises(FileError, match="Name the WANT's last day, or fix that moment"):
        load(document)


def test_a_want_for_each_day_that_names_its_last_day_counts_up_to_it() -> None:
    document = nights(ends={"length": "PT1H", "after": "start", "of": "nobody-knows"})
    options = cast("list[Document]", document["options"])
    options.append({"id": "nobody-knows", "name": "Late checkout", "place": options[0]["place"]})
    known = load(nights())
    for want in cast("list[Document]", document["wants"]):
        if "each_day" in want:
            want["each_day"]["last_day"] = "2027-05-16"
    file = load(document)
    daily = next(want for want in file.wants if want.each_day is not None)
    every = next(want for want in known.wants if want.each_day is not None)
    assert file.days(daily.id).first == known.days(every.id).first
    assert file.days(daily.id).count >= 1


def test_the_starter_wants_wait_for_the_time() -> None:
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    fitted = starters.fit(load(document), "America/Chicago")
    assert any("nobody knows that yet" in each for each in fitted.not_yet)


# What the report and the page say.


def test_the_report_lists_the_decision_as_json() -> None:
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    file = load(document)
    found = report.as_json(file, checked(file))
    assert found["trip_not_known"] == [
        {"decision": "trip-end", "waits": {"length": "PT0S", "after": "end", "of": "flight"}}
    ]
    assert {"what": "trip end", "at_most": None} in [
        needed for enough in cast("list[list[Any]]", found["missing"]) for needed in enough
    ]


def test_the_page_has_no_line_for_a_time_that_nobody_knows() -> None:
    document = without(the_story(**{"trip-end": WHEN_IT_LANDS}), "flight-length")
    sent = view.shown(load(document))
    assert sent is not None
    assert sent["ends"] is None
    assert sent["trip_not_known"] == [
        {
            "record": "trip-end",
            "ends": True,
            "says": "the TRIP ends when Flight home ends (not known yet, since no FACT fixes"
            " when Flight home ends)",
        }
    ]
    known = view.shown(load(the_story(**{"trip-end": WHEN_IT_LANDS})))
    assert known is not None
    assert cast("Document", known["ends"])["record"] == "trip-end"
    assert known["trip_not_known"] == []


def test_the_calendar_says_what_nobody_knows_yet() -> None:
    """The calendar has no line for when the TRIP ends, and says why in words."""
    sent, found, text = in_words(STORY / "the-landing-is-not-known.json")
    laid = calendar(sent, found, text)
    assert (
        " trip-end says that the TRIP ends when Flight home ends (not known yet, since no FACT"
        " fixes when Flight home ends)."
    ) in laid["says"]
    assert all(bound["edge"] != "ends" for day in laid["days"] for bound in day["bounds"])
    sent, found, text = in_words(STORY / "ends-when-the-flight-lands.json")
    ends = [bound for day in calendar(sent, found, text)["days"] for bound in day["bounds"]]
    assert [bound["says"] for bound in ends if bound["edge"] == "ends"] == [
        "The TRIP ends at 7:30 pm"
    ]


# Both checkers.


def test_both_checkers_agree_at_random() -> None:
    """Two PERSONs and up to four OPTIONs in two PLACEs, with the TRIP's start and end counted
    from one of them: one whose time the FILE fixes, or not."""
    rng = Random(7)
    for _ in range(60):
        count = rng.randint(2, 4)
        names = [f"o{number}" for number in range(count)]
        options = [
            stays(name, "a") if rng.random() < 0.5 else moves(name, "a", "b") for name in names
        ]
        facts: list[Document] = []
        for number, name in enumerate(names):
            if rng.random() < 0.85:
                facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])))
            kind = rng.random()
            others = names[:number] + names[number + 1 :]
            if kind < 0.15 and others:
                facts.append(tied(name, "PT1H", "after", "start", rng.choice(others)))
            elif kind < 0.55:
                facts.append(starts_at(name, rng.randint(8, 18)))
            elif kind < 0.8:
                first = rng.randint(8, 16)
                facts.append(within(name, window(at(first), at(first + rng.randint(0, 3)))))
            elif kind < 0.93:
                facts.append(any_time(name))
        decisions: list[Document] = []
        for key in ("trip_starts_at", "trip_ends_at"):
            if rng.random() < 0.7:
                length = rng.choice(["PT0S", "PT1H", "PT3H", "P1D"])
                side = rng.choice(["before", "after"])
                stated = {"length": length, side: rng.choice(["start", "end"])}
                stated["of"] = rng.choice(names)
                decisions.append({"id": key.replace("_at", "").replace("_", "-"), key: stated})
        decisions += [
            lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
            for name in names
            if rng.random() < 0.6
        ]
        facts += [takes("walk", "PT20M"), *(cutoff(name, "PT10M") for name in names)]
        document = trip_document(
            ["alex", "sam"], ["a", "b"], options, facts, decisions, [way_between("walk", "a", "b")]
        )
        try:
            file = load(document)
        except FileError as error:
            assert "the TRIP ends before it starts" in str(error)
            continue
        assert compiler.check(file) == answers.check(file)
