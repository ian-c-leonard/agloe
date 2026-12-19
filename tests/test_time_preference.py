"""A WANT that prefers a time of day: dinner later, or earlier.

Alex and Sam have dinner at a steakhouse that takes a table from 5:00 pm to 9:00 pm, and
dinner takes two hours. Alex finds dinner at 7:30 pm fine and 6:00 pm too early. Sam finds
6:00 pm fine and 7:30 pm too late. The plans start dinner at the times they named and at
times in between, and never at the time that scores best by the numbers.
"""

import copy
import json
from collections.abc import Callable
from datetime import datetime
from fractions import Fraction
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from agloe import compiler, optimizer, optimizer_report, reference, report
from agloe.file import File, FileError, StartPreferred, load, read
from agloe.optimizer import nearest_start, weighs_nothing
from tests.stories import EXAMPLES, Document, budget, lock, needs_right, offer
from tests.stories import at as clock_time
from tests.test_times_of_day import late

TABLE = EXAMPLES / "a-table-for-two"
CHICAGO = ZoneInfo("America/Chicago")
BOTH = ("alex", "sam")
STATED = "2027-04-28T09:04:00-05:00[America/Chicago]"
type Change = Callable[[Document], None]


def at(hour: int, minute: int = 0) -> int:
    """A moment on Saturday 15 May 2027 on the clocks of Chicago, in seconds."""
    return int(datetime(2027, 5, 15, hour, minute, tzinfo=CHICAGO).timestamp())


def document(name: str) -> Document:
    return cast("Document", json.loads((TABLE / f"{name}.json").read_text()))


def changed(name: str, change: Change) -> File:
    """An example FILE, with ``change`` made to it as JSON."""
    said = copy.deepcopy(document(name))
    change(said)
    return load(said)


def refused(change: Change) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        changed("they-pull-apart", change)
    return said.value.problems


def ranked_alike(file: File, plans: int = 3) -> optimizer.Ranked:
    """The OPTIMIZER's ranking, which both OPTIMIZERs give alike."""
    found = optimizer.rank(file, plans)
    assert found is not None
    assert compiler.rank(file, plans) == found
    return found


def starts_of(plans: list[optimizer.Plan]) -> list[tuple[tuple[str, int], ...]]:
    return [plan[3] for plan in plans]


# The format.


def test_a_want_prefers_a_time_of_day() -> None:
    file = read(TABLE / "they-pull-apart.json")
    _, late, early = file.wants
    hour = 3600
    assert late.starts_preferred == StartPreferred(
        "dinner", True, "America/Chicago", 19 * hour + 30 * 60, 18 * hour
    )
    assert early.starts_preferred == StartPreferred(
        "dinner", False, "America/Chicago", 18 * hour, 19 * hour + 30 * 60
    )
    # It is about the whole ITINERARY, and it weighs against each PERSON's other WANTs.
    assert (late.delivered, late.weighs, late.likes) == (False, True, ("alex",))
    # 10 at what is fine or beyond it, nothing at what is too early or too late or beyond
    # that, and in between the share of the way. Where nobody knows when, nothing.
    moments = (at(17), at(18), at(18, 45), at(19), at(19, 30), at(21), None)
    assert late.starts_preferred is not None and early.starts_preferred is not None
    later = [late.starts_preferred.delivers(each) for each in moments]
    earlier = [early.starts_preferred.delivers(each) for each in moments]
    assert later == [0, 0, 5, Fraction(20, 3), 10, 10, 0]
    assert earlier == [10, 10, 5, Fraction(10, 3), 0, 0, 0]


def test_what_a_preference_about_the_time_of_day_can_say() -> None:
    def more(**said: str) -> Change:
        def change(file: Document) -> None:
            file["wants"][1]["itinerary"]["more"]["starts"].update(said)

        return change

    def less(**said: str) -> Change:
        def change(file: Document) -> None:
            file["wants"][2]["itinerary"]["less"]["starts"].update(said)

        return change

    assert refused(more(fine="17:00")) == (
        "/wants/1: the time that is fine is not later than what is too early",
    )
    assert refused(less(fine="20:00")) == (
        "/wants/2: the time that is fine is not earlier than what is too late",
    )
    assert refused(more(time_zone="Mars/Base")) == (
        "/wants/1: Mars/Base is not a time zone in the time-zone database",
    )

    def of(want: str) -> Change:
        def change(file: Document) -> None:
            file["wants"][1]["itinerary"]["more"]["of"] = want

        return change

    assert refused(of("lunch")) == ("/wants/1: lunch is not a WANT in this FILE",)
    assert refused(of("early-dinner")) == ("/wants/1: no OPTION delivers early-dinner",)

    # It names both times or neither, a time of day of the clock and a time zone, and the
    # times that fit its direction. It is a like or at 0 for each holder.
    def without(key: str) -> Change:
        def change(file: Document) -> None:
            del file["wants"][1]["itinerary"]["more"]["starts"][key]

        return change

    def must(file: Document) -> None:
        file["wants"][1]["holders"][0]["degree"] = 10

    for change in (
        without("too_little"),
        without("time_zone"),
        more(too_much="20:00"),
        more(fine="25:00"),
        must,
    ):
        problems = refused(change)
        assert problems and all(problem.startswith("/wants/1") for problem in problems)


# The times a plan is set at.


def test_the_plans_start_dinner_at_the_named_times_and_in_between() -> None:
    file = read(TABLE / "they-pull-apart.json")
    plans = optimizer.plans_that_work(file)
    # Sam's 6:00 pm, Alex's 7:30 pm, and the midpoint, 6:45 pm. Never the time that scores
    # best by the numbers: each is a plan of its own.
    assert starts_of(plans) == [
        (("steak", at(18)),),
        (("steak", at(18, 45)),),
        (("steak", at(19, 30)),),
    ]
    assert {plan[0] for plan in plans} == {(BOTH,)}
    gives = [optimizer.delivered(file, *plan) for plan in plans]
    assert [(each["alex"]["late-dinner"], each["sam"]["early-dinner"]) for each in gives] == [
        (0, 10),
        (5, 5),
        (10, 0),
    ]


def test_a_start_that_no_fact_writes_is_shown_on_the_clocks_that_set_it() -> None:
    """Where no FACT about an OPTION writes a time, the start that a plan sets is shown on the
    clocks of the preference about the time of day that sets it, with its zone where those are
    not the TRIP's: a dinner set at 6 pm by Denver's clocks is not shown at 7 pm."""

    def anywhere(file: Document) -> None:
        file["facts"][0] = {
            "id": "steak-time",
            "option": "steak",
            "starts_any_time": True,
            "at": "2027-05-06T09:00:00-05:00[America/Chicago]",
        }
        file["decisions"] += [
            {
                "id": "trip-start",
                "trip_starts_at": "2027-05-15T16:00:00-05:00[America/Chicago]",
                "by": "alex",
                "at": STATED,
            },
            {
                "id": "trip-end",
                "trip_ends_at": "2027-05-15T23:30:00-05:00[America/Chicago]",
                "by": "alex",
                "at": STATED,
            },
        ]
        for want in file["wants"][1:]:
            for side in want["itinerary"].values():
                side["starts"]["time_zone"] = "America/Denver"

    file = changed("they-pull-apart", anywhere)
    assert file.zone == "America/Chicago"
    found = ranked_alike(file)
    assert found.starts == (("steak", at(19, 45)),)
    words = optimizer_report.as_text(file, found)
    assert "starting at 6:00 pm (America/Denver) on Saturday 15 May 2027" in words
    assert "starting at 7:00 pm" not in words


def test_a_time_named_for_a_date_sets_a_start_on_that_date_only() -> None:
    """A time that somebody named sets the start nearest to it on its own date. Where the plan
    cannot start the OPTION on that date, the time sets none: Alex's dinner at 7:30 pm on the
    evening of a show that runs until 11 pm does not set dinner at 5 pm the next day."""

    def show_first(file: Document) -> None:
        file["facts"][0]["starts_within"] = [
            {
                "earliest_start": f"2027-05-{day}T17:00:00-05:00[America/Chicago]",
                "latest_start": f"2027-05-{day}T21:00:00-05:00[America/Chicago]",
            }
            for day in (15, 16)
        ]
        jazz = next(each for each in file["facts"] if each["id"] == "jazz-time")
        jazz["starts_at"] = "2027-05-15T17:00:00-05:00[America/Chicago]"
        length = next(each for each in file["facts"] if each["id"] == "jazz-length")
        length["duration"] = "PT6H"
        file["decisions"].append(
            {"id": "to-the-show", "lock": "jazz", "persons": list(BOTH), "by": "alex", "at": STATED}
        )

    file = changed("jazz-at-nine", show_first)

    def next_day(hour: int, minute: int = 0) -> int:
        return int(datetime(2027, 5, 16, hour, minute, tzinfo=CHICAGO).timestamp())

    assert starts_of(optimizer.plans_that_work(file)) == [(("steak", next_day(19, 30)),)]
    assert ranked_alike(file).starts == (("steak", next_day(19, 30)),)


def test_where_plans_trade_off_the_people_choose() -> None:
    file = read(TABLE / "they-pull-apart.json")
    found = ranked_alike(file)
    # Dinner at 6:45 pm can fall least far behind, but it is not first for sure.
    assert (found.who, found.starts, found.sure) == ((BOTH,), (("steak", at(18, 45)),), False)
    assert found.rival is not None
    assert found.rival.starts == (("steak", at(18)),)
    # The later dinner is no worse for Alex whatever the weights, and the earlier one no worse
    # for Sam: no question to one PERSON settles the two.
    assert found.rival.closer == ()
    words = optimizer_report.as_text(file, found)
    assert (
        "No question to one PERSON would settle the two plans: each PERSON for whom one of them"
        " can be better finds it no worse whatever the weights. How much each weighs their WANTs"
        " against each other settles it."
    ) in words
    assert (
        "The plan that can beat it by 50:\n  Dinner at the steakhouse: Alex and Sam, starting at"
        " 6:00 pm on Saturday 15 May 2027"
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["starts"] == [
        {"option": "steak", "at": "2027-05-15T18:45:00-05:00[America/Chicago]"}
    ]
    assert first["rival"]["starts"] == [
        {"option": "steak", "at": "2027-05-15T18:00:00-05:00[America/Chicago]"}
    ]
    assert first["rival"]["questions"] == []


def test_where_both_rank_it_one_plan_is_first_for_sure() -> None:
    found = ranked_alike(read(TABLE / "both-rank-it.json"))
    assert (found.starts, found.sure) == ((("steak", at(19, 30)),), True)
    assert [each.starts for each in found.next] == [
        (("steak", at(18, 45)),),
        (("steak", at(18)),),
    ]


def test_a_plan_starts_nearest_to_a_named_time_that_works() -> None:
    file = read(TABLE / "jazz-at-nine.json")
    plans = optimizer.plans_that_work(file)
    # Without the jazz, dinner starts at 7:30 pm. With either of them at the jazz at 9:00 pm,
    # dinner has to end by then, so it starts at 7:00 pm, which delivers 20/3 to Alex.
    assert [(plan[0], plan[3]) for plan in plans] == [
        ((BOTH, ()), (("steak", at(19, 30)),)),
        ((BOTH, ("alex",)), (("steak", at(19)),)),
        ((BOTH, ("sam",)), (("steak", at(19)),)),
        ((BOTH, BOTH), (("steak", at(19)),)),
    ]
    found = ranked_alike(file)
    assert (found.who, found.starts, found.sure) == ((BOTH, BOTH), (("steak", at(19)),), False)
    assert optimizer.delivered(file, found.who, found.keeps, found.spent, found.starts)["alex"][
        "late-dinner"
    ] == Fraction(20, 3)
    # The late dinner against the jazz: a trade-off for Alex, so one question settles it.
    assert found.rival is not None
    assert (found.rival.who, found.rival.closer) == ((BOTH, ()), ("alex",))


def test_each_start_is_set_with_those_before_it_set() -> None:
    # The jazz takes walk-ups from 5:00 pm to 11:00 pm, and Alex would rather hear it late:
    # 9:00 pm is fine, and 7:00 pm too early. Setting jazz first leaves dinner at
    # 7 pm. Setting dinner first leaves jazz at 9:30 pm. Both are candidates.
    def change(file: Document) -> None:
        for fact in file["facts"]:
            if fact["id"] == "jazz-time":
                del fact["starts_at"]
                fact["starts_within"] = [
                    {
                        "earliest_start": "2027-05-15T17:00:00-05:00[America/Chicago]",
                        "latest_start": "2027-05-15T23:00:00-05:00[America/Chicago]",
                    }
                ]
        file["wants"].append(
            {
                "id": "late-jazz",
                "name": "late jazz",
                "itinerary": {
                    "more": {
                        "of": "live-jazz",
                        "starts": {
                            "time_zone": "America/Chicago",
                            "fine": "21:00",
                            "too_little": "19:00",
                        },
                    }
                },
                "holders": [{"person": "alex", "degree": "like", "by": "alex", "at": STATED}],
                "by": "alex",
                "at": STATED,
            }
        )

    file = changed("jazz-at-nine", change)
    found = [plan[3] for plan in optimizer.plans_that_work(file) if plan[0] == (BOTH, ("alex",))]
    assert found == [
        (("steak", at(19)), ("jazz", at(21))),
        (("steak", at(19, 30)), ("jazz", at(21, 30))),
    ]
    # No mixing the later dinner with the earlier jazz, even if each start works
    # in another plan. Compare the ranking through the last plan.
    ranked_alike(file, plans=12)


def test_three_dinners_have_27_choices_without_solving_each_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = document("they-pull-apart")
    (dinner,) = doc["options"]
    facts = [f for f in doc["facts"] if "option" in f]
    doc["options"].clear()
    doc["facts"] = [f for f in doc["facts"] if "option" not in f]
    for day in (15, 16, 17):
        name = f"dinner-{day}"
        doc["options"].append({**dinner, "id": name})
        doc["decisions"].append(lock(name, *BOTH))
        for fact in facts:
            copy_for_day = copy.deepcopy(fact)
            copy_for_day.update(id=f"{fact['id']}-{day}", option=name)
            for window in copy_for_day.get("starts_within", []):
                for key, time in window.items():
                    window[key] = time.replace("2027-05-15", f"2027-05-{day}")
            doc["facts"].append(copy_for_day)
    file = load(doc)
    plans = optimizer.plans_that_work(file)
    assert len({plan[3] for plan in plans}) == 27
    expected = optimizer.rank(file, 1)
    assert expected is not None
    asked = 0
    plan = compiler._plan  # pyright: ignore[reportPrivateUsage]

    def counted(search: Any, previous: Any) -> Any:
        nonlocal asked
        if search.only is not None:
            asked += 1
        return plan(search, previous)

    built: list[tuple[int, int]] = []
    ranking = compiler._Ranking  # pyright: ignore[reportPrivateUsage]
    set_starts = ranking._set_starts  # pyright: ignore[reportPrivateUsage]

    def inspect_starts(self: Any, search: Any) -> None:
        set_starts(self, search)
        if len(search.starting) == 27:
            # Each dinner can start at three times, whatever the other dinners do.
            pairs = [(i, moment) for i, pins in search.pins.items() for _, moment in pins]
            built.append((len(pairs), len(set(pairs))))

    monkeypatch.setattr(ranking, "_set_starts", inspect_starts)
    monkeypatch.setattr(compiler, "_plan", counted)
    assert compiler.rank(file, 1) == expected
    assert asked < 27
    assert set(built) == {(9, 9)}


@pytest.mark.parametrize("condition", ["sale", "hours", "windows"])
def test_a_second_timing_search_is_left_to_the_solver(
    condition: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = document("they-pull-apart")
    if condition == "sale":
        doc["budgets"] = [budget("money", *BOTH)]
        doc["facts"][-2] = needs_right("steak")
        doc["facts"].append(offer("steak", 2, opens=clock_time(17)))
    elif condition == "hours":
        doc["wants"].append(late("19:00"))
    else:
        windows = doc["facts"][0]["starts_within"]
        windows[0]["latest_start"] = clock_time(18, 30)
        windows.append({"earliest_start": clock_time(19), "latest_start": clock_time(21)})
    doc["decisions"].append(lock("steak", *BOTH))
    asked = compiler._Asked  # pyright: ignore[reportPrivateUsage]
    again = asked.works_again

    def checked(
        self: Any, file: File, world: reference.World, only: reference.Who | None = None
    ) -> bool:
        # Keep using orders in ordinary checks. Do not re-time one for the ranking.
        assert only is None
        return again(self, file, world)

    monkeypatch.setattr(asked, "works_again", checked)
    ranked_alike(load(doc), 1)


def test_retiming_does_not_try_all_subsets_of_sale_times(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = document("they-pull-apart")
    doc["wants"].append(late("19:00"))
    doc["budgets"] = [budget("money", *BOTH)]
    doc["facts"][-2] = needs_right("steak")
    doc["facts"].append(offer("steak", 2, id="standard"))
    for i in range(8):
        doc["facts"].append(offer("steak", 2, id=f"seller-{i}", opens=clock_time(20, i)))
    doc["decisions"].append(lock("steak", *BOTH))
    times = reference._times  # pyright: ignore[reportPrivateUsage]
    checks = 0

    def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal checks
        checks += 1
        return times(*args, **kwargs)

    monkeypatch.setattr(reference, "_times", counted)
    result = compiler.rank(load(doc), 1)
    assert result is not None
    assert checks < 2**8


def test_the_nearest_start_that_works() -> None:
    # Of two starts as near, the earlier.
    def at_40_or_60(earliest: int, latest: int) -> bool:
        return any(earliest <= each <= latest for each in (40, 60))

    assert nearest_start(at_40_or_60, [(0, 100)], 50) == 40
    assert nearest_start(at_40_or_60, [(0, 100)], 55) == 60
    assert nearest_start(lambda _, __: False, [(0, 100)], 50) is None
    # Only a time within the bounds.
    assert nearest_start(lambda _, __: True, [(0, 10), (90, 100)], 50) == 10
    assert nearest_start(lambda _, __: True, [(0, 10), (90, 100)], 120) == 100


def test_a_time_no_better_for_anybody_is_not_ranked() -> None:
    # Sam would rather eat late too: 7:00 pm is fine, and 6:00 pm too early. Dinner at
    # 7:30 pm is fine for both, so dinner at 7:00 pm and at 7:15 pm hold something needless.
    def change(file: Document) -> None:
        file["wants"][2]["itinerary"] = {
            "more": {
                "of": "dinner",
                "starts": {"time_zone": "America/Chicago", "fine": "19:00", "too_little": "18:00"},
            }
        }

    file = changed("they-pull-apart", change)
    every = optimizer.plans_that_work(file)
    assert starts_of(every) == [
        (("steak", at(19)),),
        (("steak", at(19, 15)),),
        (("steak", at(19, 30)),),
    ]
    assert starts_of(optimizer.ranked_plans(file, every)) == [(("steak", at(19, 30)),)]
    found = ranked_alike(file)
    assert (found.starts, found.sure) == ((("steak", at(19, 30)),), True)


def test_coming_along_only_to_move_a_start_is_needless() -> None:
    # Jazz at 9:00 pm that nobody wants. With Alex at it, dinner has to end by then, and the
    # plans with Alex there start dinner at 6:00 pm, 6:30 pm and 7:00 pm, not at 6:45 pm and
    # 7:30 pm. Without Alex at the jazz, dinner at 6:30 pm still works, and nobody's SCORE is
    # lower: Alex comes along only to move the times in between, so that holds something
    # needless, though the plans without Alex at the jazz start dinner at other times.
    def change(file: Document) -> None:
        stated = "2027-05-06T09:20:00-05:00[America/Chicago]"
        file["options"].append(
            {"id": "jazz", "name": "Jazz at the Green Room", "place": "river-north"}
        )
        file["facts"] += [
            {
                "id": "jazz-time",
                "option": "jazz",
                "starts_at": "2027-05-15T21:00:00-05:00[America/Chicago]",
                "at": stated,
            },
            {"id": "jazz-length", "option": "jazz", "duration": "PT1H30M", "at": stated},
            {"id": "jazz-entry", "option": "jazz", "arrive_before_start": "PT0S", "at": stated},
            {"id": "jazz-is-walk-up", "option": "jazz", "needs_right": False, "at": stated},
        ]

    file = changed("they-pull-apart", change)
    every = optimizer.plans_that_work(file)
    with_alex = [plan[3] for plan in every if plan[0] == (BOTH, ("alex",))]
    assert with_alex == [
        (("steak", at(18)),),
        (("steak", at(18, 30)),),
        (("steak", at(19)),),
    ]
    assert {plan[0] for plan in optimizer.ranked_plans(file, every)} == {(BOTH, ())}
    found = ranked_alike(file)
    assert (found.who, found.starts) == ((BOTH, ()), (("steak", at(18, 45)),))
    assert [each.starts for each in found.next] == [
        (("steak", at(18)),),
        (("steak", at(19, 30)),),
    ]


def test_a_plan_that_holds_something_needless_sets_no_best_score() -> None:
    # Dinner can start as late as 11:00 pm, and Alex likes a short show at 9:00 pm. Sam ranks
    # dinner above an early one. With Alex at the show, dinner ends by 9:00 pm, at 6:00 pm,
    # 6:30 pm or 7:00 pm. With Sam at a cooking class from 7:00 pm to 9:30 pm too, which
    # nobody wants, the plans start dinner at 5:00 pm or 9:30 pm, and 9:30 pm has the highest
    # total of all. Without Sam at the class, dinner at 9:30 pm still works and gives nobody
    # less, so that plan holds something needless, and it sets no best SCORE.
    def change(file: Document) -> None:
        stated = "2027-05-06T09:20:00-05:00[America/Chicago]"
        file["persons"].append({"id": "jo", "name": "Jo"})
        file["facts"][0]["starts_within"][0]["latest_start"] = (
            "2027-05-15T23:00:00-05:00[America/Chicago]"
        )
        file["wants"].append(
            {
                "id": "live-show",
                "name": "a live show",
                "holders": [{"person": "alex", "degree": "like", "by": "alex", "at": STATED}],
                "by": "alex",
                "at": STATED,
            }
        )
        for option, name, start, length in (
            ("show", "A short show", "21:00", "PT30M"),
            ("class", "A cooking class", "19:00", "PT2H30M"),
        ):
            file["options"].append({"id": option, "name": name, "place": "river-north"})
            file["facts"] += [
                {
                    "id": f"{option}-time",
                    "option": option,
                    "starts_at": f"2027-05-15T{start}:00-05:00[America/Chicago]",
                    "at": stated,
                },
                {"id": f"{option}-length", "option": option, "duration": length, "at": stated},
                {
                    "id": f"{option}-entry",
                    "option": option,
                    "arrive_before_start": "PT0S",
                    "at": stated,
                },
                {"id": f"{option}-walk-up", "option": option, "needs_right": False, "at": stated},
            ]
        file["facts"] += [
            {
                "id": "show-is-a-show",
                "option": "show",
                "satisfies": {"want": "live-show", "degree": 10},
                "at": stated,
            },
            {"id": "every-show", "complete": {"satisfies": "live-show"}, "at": stated},
        ]
        file["decisions"].append(
            {
                "id": "sam-ranks",
                "person": "sam",
                "ranking": [["dinner"], ["early-dinner"]],
                "by": "sam",
                "at": "2027-05-06T10:00:00-05:00[America/Chicago]",
            }
        )

    file = changed("they-pull-apart", change)
    every = optimizer.plans_that_work(file)
    ranked = optimizer.ranked_plans(file, every)
    along = [plan for plan in every if plan[0] == (BOTH, ("alex",), ("sam",))]
    assert starts_of(along) == [(("steak", at(17)),), (("steak", at(21, 30)),)]
    assert not set(along) & set(ranked)
    best = optimizer.best_of(file)
    assert best == optimizer.best_score(file, ranked)
    assert best is not None and best < optimizer.best_score(file, along)
    found = ranked_alike(file)
    assert (found.who, found.starts) == ((BOTH, ("alex",), ()), (("steak", at(19)),))


def test_the_solver_tries_only_the_stays_that_could_gain() -> None:
    # Nine talks before dinner that nobody wants, each of which Alex or Sam could go to: far too
    # many plans to try one by one. A stay at a talk gains nobody anything, so a plan with one
    # holds something needless, and the solver tries only the plans without them.
    def change(file: Document) -> None:
        stated = "2027-05-06T09:20:00-05:00[America/Chicago]"
        for number in range(9):
            talk = f"talk-{number}"
            file["options"].append({"id": talk, "name": f"Talk {number}", "place": "river-north"})
            file["facts"] += [
                {
                    "id": f"{talk}-time",
                    "option": talk,
                    "starts_at": f"2027-05-15T{8 + number:02d}:00:00-05:00[America/Chicago]",
                    "at": stated,
                },
                {"id": f"{talk}-length", "option": talk, "duration": "PT30M", "at": stated},
                {
                    "id": f"{talk}-entry",
                    "option": talk,
                    "arrive_before_start": "PT0S",
                    "at": stated,
                },
                {"id": f"{talk}-walk-up", "option": talk, "needs_right": False, "at": stated},
            ]

    file = changed("they-pull-apart", change)
    with pytest.raises(optimizer.TooLarge):
        optimizer.rank(file)
    found = compiler.rank(file)
    assert found is not None
    alone = read(TABLE / "they-pull-apart.json")
    first = optimizer.rank(alone)
    assert first is not None
    assert (found.who[:1], found.starts, found.sure) == (first.who, first.starts, first.sure)
    assert not any(found.who[1:])
    assert [each.starts for each in found.next] == [each.starts for each in first.next]


# Later is better, with no times.


def test_later_is_better_starts_as_late_as_it_can() -> None:
    file = read(TABLE / "later-is-better.json")
    late = file.wants[1]
    assert late.starts_preferred == StartPreferred("dinner", True, "America/Chicago")
    assert not late.weighs
    assert starts_of(optimizer.plans_that_work(file)) == [(("steak", at(21)),)]
    found = ranked_alike(file)
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: Alex has not said, for a late dinner, what time is fine and what is too early."
        " Until Alex does, it weighs nothing against Alex's other WANTs, and only breaks ties: of"
        " two plans that come out the same, the one in which a restaurant dinner starts later"
        " comes first."
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["no_amounts"] == [{"want": "late-dinner", "persons": ["alex"]}]


def test_later_is_better_breaks_ties() -> None:
    # A diner seats walk-ups at 9:30 pm only, and its dinner is as good as the steakhouse's.
    # Dinner at the diner comes out the same as dinner at the steakhouse at 9:00 pm, and the
    # later dinner comes first, though the steakhouse comes first in the FILE.
    def change(file: Document) -> None:
        diner = {"id": "diner", "name": "Dinner at the diner", "place": "river-north"}
        file["options"].append(diner)
        found = "2027-05-06T09:20:00-05:00[America/Chicago]"
        facts = [
            ("diner-time", {"starts_at": "2027-05-15T21:30:00-05:00[America/Chicago]"}),
            ("diner-length", {"duration": "PT1H"}),
            ("diner-entry", {"arrive_before_start": "PT0S"}),
            ("diner-is-dinner", {"satisfies": {"want": "dinner", "degree": 8}}),
            ("diner-is-walk-up", {"needs_right": False}),
        ]
        file["facts"] += [{"id": id, "option": "diner", **said, "at": found} for id, said in facts]

    file = changed("later-is-better", change)
    found = ranked_alike(file, 4)
    plans = [(found.who, found.starts), *((each.who, each.starts) for each in found.next)]
    assert plans[0] == (((), BOTH), ())
    steak = ((BOTH, ()), (("steak", at(21)),))
    assert steak in plans[1:]
    assert optimizer.tie_starts(file, ((), BOTH)) < optimizer.tie_starts(file, *steak)


# A time, give or take.


def test_a_time_give_or_take_is_one_want() -> None:
    """Alex says "dinner at 7:30, give or take an hour": one WANT, ranked once."""
    file = read(TABLE / "give-or-take.json")
    near = file.wants[1]
    hour = 3600
    preferred = StartPreferred("dinner", None, "America/Chicago", 19 * hour + 30 * 60, None, hour)
    assert near.starts_preferred == preferred
    assert (near.delivered, near.weighs, near.likes) == (False, True, ("alex",))
    # 10 at the best time, nothing an hour from it or further, and the share of the way in
    # between. Where nobody knows when, nothing.
    moments = (at(18), at(18, 30), at(18, 45), at(19), at(19, 30), at(20), at(20, 30), None)
    assert [preferred.delivers(each) for each in moments] == [0, 0, Fraction(5, 2), 5, 10, 5, 0, 0]
    # It delivers what the two preferences with those times deliver, the worse of them.
    early = StartPreferred("dinner", True, "America/Chicago", 19 * hour + 30 * 60, 18 * hour + 1800)
    late = StartPreferred("dinner", False, "America/Chicago", 19 * hour + 30 * 60, 20 * hour + 1800)
    for minute in range(16 * 60, 23 * 60, 5):
        start = at(minute // 60, minute % 60)
        assert preferred.delivers(start) == min(early.delivers(start), late.delivers(start))
    # The plans start dinner at Sam's 6:00 pm, Alex's best time and the midpoint.
    assert starts_of(optimizer.plans_that_work(file)) == [
        (("steak", at(18)),),
        (("steak", at(18, 45)),),
        (("steak", at(19, 30)),),
    ]
    found = ranked_alike(file)
    assert found.starts == (("steak", at(18, 45)),)
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["unranked"][0] == {"person": "alex", "wants": ["dinner", near.id]}


def test_what_a_time_give_or_take_can_say() -> None:
    def near(**said: str) -> Change:
        def change(file: Document) -> None:
            starts = {"time_zone": "America/Chicago", "best": "19:30", "give_or_take": "PT1H"}
            starts.update(said)
            file["wants"][1]["itinerary"] = {"about": {"of": "dinner", "starts": starts}}

        return change

    assert refused(near(give_or_take="PT0M")) == (
        "/wants/1: the time give or take is no time at all",
    )
    assert refused(near(best="23:30")) == (
        "/wants/1: 23:30 give or take PT1H runs past midnight: both edges lie on one day",
    )
    assert refused(near(best="00:30")) == (
        "/wants/1: 00:30 give or take PT1H runs past midnight: both edges lie on one day",
    )
    assert refused(near(time_zone="Mars/Base")) == (
        "/wants/1: Mars/Base is not a time zone in the time-zone database",
    )
    # Both edges on one day, from 00:00 to 23:59.
    for best, leeway in (("22:59", "PT1H"), ("01:00", "PT1H"), ("12:00", "PT11H59M")):
        file = changed("they-pull-apart", near(best=best, give_or_take=leeway))
        assert file.wants[1].starts_preferred is not None

    def must(file: Document) -> None:
        near()(file)
        file["wants"][1]["holders"][0]["degree"] = 10

    def without_best(file: Document) -> None:
        near()(file)
        del file["wants"][1]["itinerary"]["about"]["starts"]["best"]

    for change in (must, without_best, near(fine="19:00")):
        problems = refused(change)
        assert problems and all(problem.startswith("/wants/1") for problem in problems)


def test_a_time_with_no_leeway_breaks_ties_by_nearness() -> None:
    file = read(TABLE / "about-seven.json")
    near = file.wants[1]
    assert near.starts_preferred == StartPreferred("dinner", None, "America/Chicago", 19 * 3600)
    assert not near.weighs
    assert starts_of(optimizer.plans_that_work(file)) == [(("steak", at(19)),)]
    found = ranked_alike(file)
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: Alex has not said, for dinner at about 7, how far from 7:00 pm is too early and"
        " too late. Until Alex does, it weighs nothing against Alex's other WANTs, and only"
        " breaks ties: of two plans that come out the same, the one in which a restaurant dinner"
        " starts nearer 7:00 pm comes first."
    ) in words
    # The plan whose worst start is nearer to 7:00 pm comes first, either side of it.
    who = ((BOTH,),)
    ties = [
        optimizer.tie_starts(file, *who, (("steak", at(*time)),))
        for time in ((18, 30), (19, 15), (19, 45))
    ]
    assert ties == [[(1, 1800)], [(1, 900)], [(1, 2700)]]
    assert optimizer.tie_starts(file, ((),)) == [(0, 0)]


# A choice never moves the line.


def test_a_choice_that_leaves_a_want_weighing_nothing_is_open() -> None:
    # Alex, who finds 7:30 pm fine, chooses dinner at 6:45 pm over dinner at 7:30 pm with
    # nothing else different. No set of weights that agrees with Alex lets the late dinner
    # weigh anything: Alex should be asked again what time is fine.
    def change(file: Document) -> None:
        def seen(degree: int) -> Document:
            return {"options": ["steak"], "delivers": [{"want": "late-dinner", "degree": degree}]}

        file["decisions"].append(
            {
                "id": "alex-chose",
                "person": "alex",
                "chose": seen(5),
                "over": seen(10),
                "by": "alex",
                "at": "2027-05-08T19:10:00-05:00[America/Chicago]",
            }
        )

    file = changed("they-pull-apart", change)
    assert weighs_nothing(file) == (("alex", ("late-dinner",)),)
    found = ranked_alike(file)
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: Alex's choices between two plans leave a late dinner weighing nothing for Alex,"
        " though Alex holds it. A choice weighs a WANT and never moves its amounts: ask Alex"
        " again what time is fine and what is too early."
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["weighs_nothing"] == [{"person": "alex", "wants": ["late-dinner"]}]
    # Without the choice, nothing is open of it.
    assert weighs_nothing(read(TABLE / "they-pull-apart.json")) == ()


# When an OPTION is over.


def test_a_preference_about_when_an_option_is_over() -> None:
    file = read(TABLE / "over-by-half-past-eight.json")
    over = file.wants[2].starts_preferred
    hour = 3600
    assert over == StartPreferred(
        "dinner", False, "America/Chicago", 20 * hour + 30 * 60, 21 * hour + 30 * 60, ends=True
    )
    assert over is not None and file.wants[2].weighs
    # 10 where it is over by what is fine, nothing where it runs past what is too late, and in
    # between the share of the way: two hours from 7:00 pm, over at 9:00 pm, deliver 5.
    two = 2 * hour
    assert [over.delivers(at(h, m), two) for h, m in ((18, 0), (18, 30), (19, 0), (19, 30))] == [
        10,
        10,
        5,
        0,
    ]
    # What is fine can lie before the start: from 8:40 pm, 40 minutes are over at 9:20 pm.
    assert over.delivers(at(20, 40), 40 * 60) == Fraction(5, 3)
    # Read as a WANT about when an OPTION is over reads its time: an OPTION that starts after
    # 9:30 pm is over long before 9:30 pm comes again.
    assert over.delivers(at(20, 50), hour) == 0
    assert over.delivers(at(21, 40), 30 * 60) == 10
    # Nobody knows the length, or it takes a day or more, or nobody knows the start: nothing.
    assert [over.delivers(at(18), None), over.delivers(at(18), 24 * hour)] == [0, 0]
    assert over.delivers(None, two) == 0
    # A preference about the start reads no length.
    early = read(TABLE / "they-pull-apart.json").wants[2].starts_preferred
    assert early is not None and early.delivers(at(18), two) == early.delivers(at(18)) == 10


def test_what_a_preference_about_when_an_option_is_over_can_say() -> None:
    def ends(**said: str) -> Change:
        def change(file: Document) -> None:
            file["wants"][2]["itinerary"]["less"]["ends"].update(said)

        return change

    def refused_here(change: Change) -> tuple[str, ...]:
        with pytest.raises(FileError) as said:
            changed("over-by-half-past-eight", change)
        return said.value.problems

    assert refused_here(ends(fine="22:00")) == (
        "/wants/2: the time that is fine is not earlier than what is too late",
    )
    assert refused_here(ends(time_zone="Mars/Base")) == (
        "/wants/2: Mars/Base is not a time zone in the time-zone database",
    )

    def without(key: str) -> Change:
        def change(file: Document) -> None:
            del file["wants"][2]["itinerary"]["less"]["ends"][key]

        return change

    def more(file: Document) -> None:
        itinerary = file["wants"][2]["itinerary"]
        itinerary["more"] = itinerary.pop("less")

    # It names both times or neither, each under the name for its direction, and it is a like
    # or at 0.
    for change in (without("too_much"), without("time_zone"), ends(too_little="20:00"), more):
        problems = refused_here(change)
        assert problems and all(problem.startswith("/wants/2") for problem in problems)


def test_the_plans_set_dinner_over_at_the_named_time() -> None:
    file = read(TABLE / "over-by-half-past-eight.json")
    plans = optimizer.plans_that_work(file)
    # Sam's 8:30 pm less the two hours of dinner, Alex's 7:30 pm, and the midpoint.
    assert starts_of(plans) == [
        (("steak", at(18, 30)),),
        (("steak", at(19)),),
        (("steak", at(19, 30)),),
    ]
    gives = [optimizer.delivered(file, *plan) for plan in plans]
    assert [(each["alex"]["late-dinner"], each["sam"]["done-early"]) for each in gives] == [
        (Fraction(10, 3), 10),
        (Fraction(20, 3), 5),
        (10, 0),
    ]
    found = ranked_alike(file)
    assert found.starts == (("steak", at(19)),)


def test_the_length_that_an_end_counts_is_what_the_plan_is_sure_of() -> None:
    def lasting(kind: str, shortest: str, longest: str) -> Change:
        def change(file: Document) -> None:
            length = next(fact for fact in file["facts"] if fact["id"] == "steak-length")
            del length["duration"]
            length[kind] = {"shortest": shortest, "longest": longest}

        return change

    # The world decides: the longest, two hours. The planners decide: the shortest, which the
    # plan chooses, an hour and a half.
    for kind, shortest, longest, start in (
        ("contingent_duration", "PT1H30M", "PT2H", at(18, 30)),
        ("controllable_duration", "PT1H30M", "PT2H", at(19)),
    ):
        file = changed("over-by-half-past-eight", lasting(kind, shortest, longest))
        plans = optimizer.plans_that_work(file)
        assert (("steak", start),) in starts_of(plans), kind
        gives = [optimizer.delivered(file, *plan)["sam"]["done-early"] for plan in plans]
        assert gives[starts_of(plans).index((("steak", start),))] == 10, kind
        ranked_alike(file)


def test_over_earlier_is_better_starts_as_early_as_it_can() -> None:
    file = read(TABLE / "over-earlier.json")
    over = file.wants[1]
    assert over.starts_preferred == StartPreferred("dinner", False, "America/Chicago", ends=True)
    assert not over.weighs
    assert starts_of(optimizer.plans_that_work(file)) == [(("steak", at(17)),)]
    found = ranked_alike(file)
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: Sam has not said, for dinner over early, what time is fine and what is too late."
        " Until Sam does, it weighs nothing against Sam's other WANTs, and only breaks ties: of"
        " two plans that come out the same, the one in which a restaurant dinner is over earlier"
        " comes first."
    ) in words


def test_over_earlier_is_better_breaks_ties_by_the_end() -> None:
    # A diner seats walk-ups at 5:30 pm only, for half an hour, and its dinner is as good as
    # the steakhouse's. Dinner at the diner starts later than dinner at the steakhouse at 5:00
    # pm, but is over earlier, so it comes first, though the steakhouse comes first in the FILE.
    def change(file: Document) -> None:
        diner = {"id": "diner", "name": "Dinner at the diner", "place": "river-north"}
        file["options"].append(diner)
        found = "2027-05-06T09:20:00-05:00[America/Chicago]"
        facts = [
            ("diner-time", {"starts_at": "2027-05-15T17:30:00-05:00[America/Chicago]"}),
            ("diner-length", {"duration": "PT30M"}),
            ("diner-entry", {"arrive_before_start": "PT0S"}),
            ("diner-is-dinner", {"satisfies": {"want": "dinner", "degree": 8}}),
            ("diner-is-walk-up", {"needs_right": False}),
        ]
        file["facts"] += [{"id": id, "option": "diner", **said, "at": found} for id, said in facts]

    file = changed("over-earlier", change)
    found = ranked_alike(file, 4)
    plans = [(found.who, found.starts), *((each.who, each.starts) for each in found.next)]
    assert plans[0] == (((), BOTH), ())
    steak = ((BOTH, ()), (("steak", at(17)),))
    assert steak in plans[1:]
    assert optimizer.tie_starts(file, ((), BOTH)) < optimizer.tie_starts(file, *steak)


def test_an_end_after_midnight_is_later_than_any_on_the_date_of_the_start() -> None:
    over = StartPreferred("dinner", False, "America/Chicago", ends=True)
    hour = 3600
    assert over.clock(at(22), 2 * hour + 30 * 60) == 24 * hour + 30 * 60
    assert over.clock(at(22), 30 * 60) == 22 * hour + 30 * 60
    assert over.clock(at(22), None) is None
    # A preference about the start reads the start.
    assert StartPreferred("dinner", False, "America/Chicago").clock(at(22), hour) == 22 * hour


# The words.


def test_the_report_words_a_preference_about_the_time_of_day() -> None:
    file = read(TABLE / "they-pull-apart.json")
    assert report.record_in_words(file, "late-dinner") == (
        "a late dinner is a like for Alex: to take part in OPTIONs that SATISFY a restaurant"
        " dinner starting later, where 6:00 pm is too early and 7:30 pm is fine, by the clocks"
        " of America/Chicago"
    )
    assert report.record_in_words(file, "early-dinner") == (
        "an early dinner is a like for Sam: to take part in OPTIONs that SATISFY a restaurant"
        " dinner starting earlier, where 6:00 pm is fine and 7:30 pm is too late, by the clocks"
        " of America/Chicago"
    )
    unsaid = read(TABLE / "later-is-better.json")
    assert report.record_in_words(unsaid, "late-dinner") == (
        "a late dinner is a like for Alex: to take part in OPTIONs that SATISFY a restaurant"
        " dinner starting later, by the clocks of America/Chicago"
    )
    near = read(TABLE / "give-or-take.json")
    assert report.record_in_words(near, "dinner-near-half-past-seven") == (
        '"dinner at 7:30, give or take an hour" is a like for Alex: to take part in OPTIONs that'
        " SATISFY a restaurant dinner starting near 7:30 pm, give or take 1 h, by the clocks of"
        " America/Chicago"
    )
    about = read(TABLE / "about-seven.json")
    assert report.record_in_words(about, "dinner-near-seven") == (
        "dinner at about 7 is a like for Alex: to take part in OPTIONs that SATISFY a restaurant"
        " dinner starting near 7:00 pm, by the clocks of America/Chicago"
    )
    over = read(TABLE / "over-by-half-past-eight.json")
    assert report.record_in_words(over, "done-early") == (
        "dinner over early is a like for Sam: to take part in OPTIONs that SATISFY a restaurant"
        " dinner over earlier, where 8:30 pm is fine and 9:30 pm is too late, by the clocks of"
        " America/Chicago"
    )


def test_dinner_before_jazz_scores_one_hundred_in_either_option_order() -> None:
    doc = document("both-rank-it")
    doc["persons"] = doc["persons"][:1]
    meal, late, early = doc["wants"]
    meal["holders"] = meal["holders"][:1]
    early["holders"] = copy.deepcopy(late["holders"])
    early["by"] = "alex"
    early["itinerary"]["less"]["starts"].update(fine="19:00", too_much="20:00")
    late["id"] = "late-jazz"
    late["itinerary"]["more"]["of"] = "music"
    late["itinerary"]["more"]["starts"]["fine"] = "19:00"
    doc["wants"].append({**meal, "id": "music", "name": "Music"})
    doc["options"].append({**doc["options"][0], "id": "jazz", "name": "Jazz"})
    doc["facts"][1]["duration"] = "PT1H"
    doc["facts"][3]["satisfies"]["degree"] = 10
    doc["facts"] += json.loads(
        json.dumps(doc["facts"]).replace("steak", "jazz").replace("dinner", "music")
    )
    doc["decisions"] = doc["decisions"][:1]
    doc["decisions"][0]["ranking"] = [["dinner", "music", "early-dinner", "late-jazz"]]
    for _ in range(2):
        file = load(doc)
        first = ranked_alike(file)
        assert first.total == 100
        times = dict(first.starts)
        assert times["steak"] <= at(19) <= times["jazz"]
        assert times["steak"] + 3600 <= times["jazz"]
        assert "schedules considered" in optimizer_report.as_text(file, first).splitlines()[0]
        assert optimizer_report.as_json(file, first)["schedule_search"] == "sampled"
        doc["options"].reverse()
