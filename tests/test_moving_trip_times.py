"""A DECISION about when the TRIP starts or ends that counts by hours, minutes and seconds from the
start of an OPTION that the FILE does not fix moves with the plan: "the TRIP ends when the drive
home ends", where the planners choose when to drive home and the drive takes four hours. Each
plan in which that OPTION happens gives the time. In a plan without it, nobody knows the time:
at worst nothing is within the TRIP, and at best that time sets no limit."""

import copy
import json
from pathlib import Path
from random import Random
from typing import Any, cast

import pytest

from agloe import answers, compiler, report, starters
from agloe.answers import Answer
from agloe.file import File, FileError, TripEnd, load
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
    starts_from,
    stays,
    takes,
    trip,
    trip_document,
    way_between,
    window,
    within,
)
from tests.test_counted_trip_times import the_story
from tests.test_limits import is_one_conflict
from tests.test_tied_starts import counts, moment
from tests.test_times_of_day import checked
from tests.test_view_calendar import calendar, in_words

STORY = EXAMPLES / "home-when-the-drive-ends"
DRIVES = 4 * 3600  # how long the drive home takes

type Document = dict[str, Any]


def the_drive(**changed: object) -> Document:
    """Brunch at the lodge from 11:00 am, and the drive home, which leaves between 9:00 am and
    6:00 pm and takes four hours. The TRIP ends when the drive home ends. ``changed`` gives
    the TRIP's end another time, or leaves out a FACT or a DECISION with None."""
    document = cast("Document", json.loads((STORY / "ends-when-the-drive-ends.json").read_text()))
    for key in ("facts", "decisions"):
        document[key] = [each for each in document[key] if changed.get(each["id"], 1) is not None]
    for decision in document["decisions"]:
        if decision["id"] == "trip-end" and "trip-end" in changed:
            decision["trip_ends_at"] = changed["trip-end"]
    return document


def drive_leaves(earliest: int, latest: int) -> Document:
    """The drive home leaves within these hours."""
    window = {"earliest_start": at(earliest, day=16), "latest_start": at(latest, day=16)}
    return {"starts_within": [window]}


def with_fact(document: Document, id: str, **said: object) -> Document:
    """The same FILE with one FACT stating this instead."""
    changed = copy.deepcopy(document)
    for fact in changed["facts"]:
        if fact["id"] == id:
            kept = {key: fact[key] for key in ("id", "option", "at")}
            fact.clear()
            fact.update(kept | said)
    return changed


def times(file: File) -> dict[str | None, tuple[int, int | None]]:
    return {step.option: (step.start, step.end) for step in checked(file).itinerary}


# Which DECISIONs move with the plan.


def test_a_trip_end_counted_from_a_drive_the_plan_times_moves_with_it() -> None:
    file = load(the_drive())
    end = file.trip_end()
    assert end == TripEnd(
        "trip-end", None, counts("PT0S", "after", "end", "drive-home"), ("drive-home", DRIVES)
    )
    assert (file.trip_closes(), file.trip_moves(), file.trip_not_known()) == (None, (end,), ())
    assert file.anchors == frozenset({"drive-home"})
    assert unknowns(file)[-1] == Unknown("trip end")


@pytest.mark.parametrize(
    "stated",
    [
        {"length": "P1D", "after": "start", "of": "drive-home"},
        {"length": "PT1H", "after": "end", "of": "brunch"},
    ],
    ids=["a day", "a fixed end"],
)
def test_a_time_that_counts_a_day_or_from_a_fixed_moment_does_not_move(stated: Document) -> None:
    """A day counts on the clock, so nobody knows that time yet. Brunch ends at a time that
    the FILE fixes, so the TRIP ends at a fixed time."""
    file = load(the_drive(**{"trip-end": stated}))
    assert file.trip_moves() == ()
    if "P1D" in stated.values():
        assert file.trip_not_known() == (file.trip_end(),)
    else:
        assert file.trip_closes() == moment(13, 30, 16)


def test_leaving_out_the_length_of_the_drive_stops_the_time_moving() -> None:
    """Without the FACT about how long the drive takes, nobody knows when it ends: in the FILE
    as read, and with the FACT taken out while looking for a conflict."""
    file = load(the_drive(**{"drive-length": None}))
    assert (file.trip_moves(), file.trip_not_known()) == ((), (file.trip_end(),))
    taken_out = load(the_drive()).without("drive-length")
    assert (taken_out.trip_moves(), taken_out.trip_not_known()) == ((), (taken_out.trip_end(),))


def test_a_want_for_each_day_needs_a_day_that_it_names() -> None:
    document = the_drive()
    said = {"by": "alex", "at": at(9, day=8)}
    document["wants"] = [
        {
            "id": "bed",
            "name": "a bed each night",
            "each_day": {"from": "21:00", "until": "07:00", "time_zone": "America/Chicago"},
            "holders": [{"person": "alex", "degree": "like", **said}],
            **said,
        }
    ]
    with pytest.raises(FileError, match="each plan gives, and the days do not move with the plan"):
        load(document)


# What the checkers find.


def test_the_plan_gives_the_trip_its_end() -> None:
    """They drive home after brunch, at 12:30 pm, and the TRIP ends at 4:30 pm."""
    file = load(the_drive())
    assert times(file)["drive-home"] == (moment(12, 30, 16), moment(16, 30, 16))


def test_nothing_comes_after_the_trip_ends() -> None:
    """The dog sitter brings Rufus home at 6:00 pm, after Alex can be home and the TRIP over."""
    file = load(json.loads((STORY / "rufus-comes-home-after.json").read_text()))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert set(found.conflict) == {
        "drive-time",
        "drive-length",
        "rufus-time",
        "rufus-length",
        "trip-end",
        "lock-drive",
        "lock-rufus",
    }
    assert is_one_conflict(file, found.conflict)


def test_the_option_it_counts_from_is_within_the_trip_too() -> None:
    """The TRIP ends three hours after the drive home starts, and the drive takes four."""
    file = load(the_drive(**{"trip-end": {"length": "PT3H", "after": "start", "of": "drive-home"}}))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert set(found.conflict) == {"drive-length", "trip-end", "lock-drive"}


def test_a_trip_that_starts_an_hour_before_the_train_starts_when_the_plan_says() -> None:
    """The TRIP starts an hour before the Blue Line leaves, and the visit is at 2:00 pm, so the
    train leaves at 3:00 pm, as the visit ends."""
    before = {"length": "PT1H", "before": "start", "of": "blue-line"}
    file = load(the_story(**{"trip-start": before}))
    assert checked(file).answer is Answer.FEASIBLE
    assert times(file)["blue-line"][0] == moment(15)


def test_a_person_takes_the_drive_to_give_the_trip_its_end() -> None:
    """Nobody is LOCKed into the drive home. Without it nobody knows when the TRIP ends, so
    somebody drives home after brunch."""
    file = load(the_drive(**{"lock-drive": None}))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert "drive-home" in times(file)


def test_without_the_option_nobody_knows_the_time() -> None:
    """The drive home leaves by 10:00 am, before brunch, so no plan with brunch has it. Then the
    TRIP has an end only if that time sets no limit."""
    document = with_fact(the_drive(**{"lock-drive": None}), "drive-time", **drive_leaves(9, 10))
    file = load(document)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert (
        "The trip works if the end of the TRIP, which counts from an OPTION outside the plan,"
        " sets no limit."
    ) in report.as_text(file, found)


def test_the_walk_there_is_within_a_trip_that_starts_with_the_swim() -> None:
    """Sam starts from the cabin and walks 20 minutes to the lake for a swim at a time the
    planners choose. Where the TRIP starts when the swim starts, the walk comes before it:
    only another WAY that takes no time would do. Where it starts 20 minutes earlier, the walk
    fits."""
    found: dict[str, str] = {}
    for starts in ("PT0S", "PT20M"):
        file = trip(
            ["sam"],
            ["cabin", "lake"],
            [stays("swim", "lake")],
            [
                starts_from("sam", "cabin"),
                any_time("swim"),
                lasts("swim", "PT1H"),
                cutoff("swim", "PT0S"),
                takes("walk", "PT20M"),
            ],
            [
                lock("swim", "sam"),
                {
                    "id": "trip-start",
                    "trip_starts_at": {"length": starts, "before": "start", "of": "swim"},
                },
            ],
            [way_between("walk", "cabin", "lake")],
        )
        found[starts] = report.as_text(file, checked(file))
    assert (
        "The trip works if there are other WAYs from cabin to lake that take no time."
        in (found["PT0S"])
    )
    assert found["PT20M"].startswith("FEASIBLE")


def test_a_trip_end_that_moves_limits_a_length_with_no_fixed_time() -> None:
    """Sam looks round the dock and then takes a ferry of unknown length to the pier. The TRIP
    ends two hours after the look round starts. Nothing in the FILE is at a fixed time, yet
    the ferry has to take two hours or less."""
    file = trip(
        ["sam"],
        ["dock", "pier"],
        [stays("look", "dock"), moves("ferry", "dock", "pier")],
        [
            starts_from("sam", "dock"),
            any_time("look"),
            lasts("look", "PT0S"),
            any_time("ferry"),
            *(cutoff(option, "PT0S") for option in ("look", "ferry")),
        ],
        [
            *(lock(option, "sam") for option in ("look", "ferry")),
            {"id": "trip-end", "trip_ends_at": {"length": "PT2H", "after": "start", "of": "look"}},
        ],
    )
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert "The trip works if ferry takes 2 h or less." in report.as_text(file, found)


# The report and the page.


def test_the_report_says_how_the_file_states_the_end() -> None:
    file = load(the_drive())
    found = checked(file)
    assert "  trip-end: the TRIP ends when Drive home ends" in report.as_text(file, found).split(
        "\n"
    )
    assert "trip_not_known" not in report.as_json(file, found)


def test_the_starter_wants_wait_for_the_time() -> None:
    fitted = starters.fit(load(the_drive()), "America/Chicago")
    assert any("nobody knows that yet" in each for each in fitted.not_yet)


def test_the_page_has_no_line_for_the_end_and_says_it_in_words() -> None:
    file = load(the_drive())
    sent = view.shown(file, checked(file))
    assert sent is not None
    assert (sent["ends"], sent["trip_not_known"]) == (None, [])
    assert sent["trip_moves"] == [
        {"record": "trip-end", "ends": True, "says": "the TRIP ends when Drive home ends"}
    ]
    sent, found, text = in_words(STORY / "ends-when-the-drive-ends.json")
    laid = calendar(sent, found, text)
    assert " trip-end says that the TRIP ends when Drive home ends." in laid["says"]
    assert all(bound["edge"] != "ends" for day in laid["days"] for bound in day["bounds"])


# Both checkers.


def test_both_checkers_agree_at_random() -> None:
    """Two PERSONs and up to four OPTIONs in two PLACEs, each with a fixed start, a window, any
    time or no start. The TRIP starts or ends at a fixed time, or counts by hours from the
    start or the end of an OPTION, which need not be in the plan."""
    rng = Random(9)
    for _ in range(60):
        document = _a_trip(rng)
        try:
            file = load(document)
        except FileError:
            continue  # the TRIP ends before it starts
        assert compiler.check(file) == answers.check(file)


def _a_trip(rng: Random) -> Document:
    count = rng.randint(2, 4)
    names = [f"o{number}" for number in range(count)]
    options = [stays(name, "a") if rng.random() < 0.5 else moves(name, "a", "b") for name in names]
    facts: list[Document] = []
    for name in names:
        if rng.random() < 0.85:
            facts.append(lasts(name, rng.choice(["PT0S", "PT30M", "PT1H", "PT2H"])))
        kind = rng.random()
        if kind < 0.3:
            facts.append(starts_at(name, rng.randint(8, 18)))
        elif kind < 0.6:
            first = rng.randint(8, 16)
            facts.append(within(name, window(at(first), at(first + rng.randint(0, 3)))))
        elif kind < 0.9:
            facts.append(any_time(name))
    decisions: list[Document] = []
    for key in ("trip_starts_at", "trip_ends_at"):
        kind = rng.random()
        if kind < 0.2:
            stated: object = at(
                rng.randint(6, 10) if key == "trip_starts_at" else rng.randint(14, 22)
            )
        elif kind < 0.85:
            side = rng.choice(["before", "after"])
            stated = {
                "length": rng.choice(["PT0S", "PT30M", "PT1H", "PT3H"]),
                side: rng.choice(["start", "end"]),
                "of": rng.choice(names),
            }
        else:
            continue
        decisions.append({"id": key.replace("_at", "").replace("_", "-"), key: stated})
    decisions += [
        lock(name, *rng.sample(["alex", "sam"], rng.randint(1, 2)))
        for name in names
        if rng.random() < 0.6
    ]
    facts += [takes("walk", "PT20M"), *(cutoff(name, "PT10M") for name in names)]
    return trip_document(
        ["alex", "sam"], ["a", "b"], options, facts, decisions, [way_between("walk", "a", "b")]
    )


def json_of(path: Path) -> Any:
    return json.loads(path.read_text())
