"""The three answers, ROBUST, the ITINERARY shown and the evidence, on small TRIPs."""

from collections.abc import Sequence
from dataclasses import replace
from random import Random

from agloe import answers
from agloe.answers import Answer, Missing, check
from agloe.file import File, load
from agloe.reference import (
    Broken,
    Constraint,
    Remaining,
    Step,
    Unknown,
    World,
    best_case,
    broken,
    in_world,
    itineraries,
    routes,
    works_as_listed,
    worst_case,
)
from agloe.report import as_json, as_text, only_listed, together
from tests.stories import (
    FOUND,
    any_time,
    at,
    complete,
    cutoff,
    flight_home,
    lasts,
    lasts_between,
    lock,
    moves,
    needs_no_right,
    seconds,
    starts_at,
    stays,
    takes,
    takes_between,
    trip,
    way,
    way_between,
    without,
)

MORNING = [
    stays("breakfast", "hotel"),
    moves("walk", "hotel", "office"),
    stays("meeting", "office"),
]
MORNING_FACTS = [
    starts_at("breakfast", 8),
    lasts("breakfast", "PT1H"),
    any_time("walk"),
    starts_at("meeting", 10),
    lasts("meeting", "PT30M"),
]
MORNING_LOCKS = [lock("breakfast", "alex"), lock("meeting", "alex")]


def test_an_unrecorded_duration_is_not_a_choice() -> None:
    """Nobody recorded how long the walk takes, so the COMPILER does not pick a length.

    A short walk would be enough, and so would another way to the office. The report asks
    first about what the FILE lists: the walk. It says that something it does not list may
    work too, and the ways left name the walk as all that it lists.
    """
    facts = [*MORNING_FACTS, cutoff("meeting", "PT0S")]
    file = trip(["alex"], ["hotel", "office"], MORNING, facts, MORNING_LOCKS)
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("duration", "walk"), at_most=3600),),)
    assert only_listed(("other ways",)) in as_text(file, report)
    assert as_json(file, report)["beyond_the_file"] == ["other ways"]
    # Where the FILE lists no way to the office, the report asks for another.
    unwalked = [MORNING[0], MORNING[2]]
    no_walk = trip(["alex"], ["hotel", "office"], unwalked, facts[:2] + facts[3:], MORNING_LOCKS)
    another = Unknown("other ways", origin="hotel", destination="office")
    assert check(no_walk).missing == ((Missing(another, at_most=3600),),)


def test_two_unknown_facts_can_both_matter() -> None:
    """The walk's length and the meeting's cutoff are both needed. Another way to the office
    with the cutoff would be enough too, but the FILE lists the walk, so the report asks
    about the walk."""
    report = check(trip(["alex"], ["hotel", "office"], MORNING, MORNING_FACTS, MORNING_LOCKS))
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == (
        (
            Missing(Unknown("duration", "walk"), at_most=None),
            Missing(Unknown("cutoff", "meeting"), at_most=None),
        ),
    )


def test_each_unknown_fact_that_would_be_enough_is_named() -> None:
    """A cab and a bus both go to the office, and nobody recorded how long either takes."""
    options = [*MORNING[:1], moves("cab", "hotel", "office"), moves("bus", "hotel", "office")]
    facts = [
        starts_at("breakfast", 8),
        lasts("breakfast", "PT1H"),
        any_time("cab"),
        any_time("bus"),
        starts_at("meeting", 10),
        lasts("meeting", "PT30M"),
        cutoff("meeting", "PT0S"),
        complete("hotel", "office"),
    ]
    file = trip(["alex"], ["hotel", "office"], [*options, MORNING[2]], facts, MORNING_LOCKS)
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == (
        (Missing(Unknown("duration", "cab"), at_most=3600),),
        (Missing(Unknown("duration", "bus"), at_most=3600),),
    )


def test_a_limit_can_be_no_time_at_all() -> None:
    """Breakfast ends as the meeting starts, so the walk must take no time."""
    facts = [
        lasts("breakfast", "PT2H") if fact["id"] == "breakfast-length" else fact
        for fact in MORNING_FACTS
    ]
    file = trip(
        ["alex"],
        ["hotel", "office"],
        MORNING,
        [*facts, cutoff("meeting", "PT0S"), complete("hotel", "office")],
        MORNING_LOCKS,
    )
    report = check(file)
    assert report.missing == ((Missing(Unknown("duration", "walk"), at_most=0),),)


def test_a_limit_is_left_out_when_any_length_of_time_would_do() -> None:
    """The event can start at any time, so it can wait out any access cutoff.

    Nobody recorded the cutoff, though, so no start time can be fixed now. A way back to a would
    be enough too: Alex could then go to the event first. The FILE lists no such way, and the
    report asks first about what it lists: the cutoff.
    """
    file = trip(
        ["alex"],
        ["a", "b"],
        [moves("ride", "a", "b"), stays("event", "b")],
        [
            starts_at("ride", 9),
            lasts("ride", "PT0S"),
            cutoff("ride", "PT0S"),
            any_time("event"),
            lasts("event", "PT1H"),
        ],
        [lock("ride", "alex"), lock("event", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("cutoff", "event"), at_most=None),),)
    assert as_json(file, report)["beyond_the_file"] == ["other ways"]


def test_other_ways_are_as_many_as_the_persons_need() -> None:
    """Alex must go from a to b twice, with a listed ride back in between.

    The evidence names other ways from a to b. One more listed OPTION is not enough, because an
    OPTION happens once. Two are.
    """

    def with_ways(count: int) -> File:
        ways = [moves(f"way-{number}", "a", "b") for number in range(count)]
        return trip(
            ["alex"],
            ["a", "b"],
            [stays("first", "a"), moves("back", "b", "a"), stays("last", "b"), *ways],
            [
                starts_at("first", 9),
                lasts("first", "PT0S"),
                starts_at("back", 10),
                lasts("back", "PT0S"),
                cutoff("back", "PT0S"),
                starts_at("last", 11),
                cutoff("last", "PT0S"),
                *(
                    fact
                    for way in ways
                    for fact in (
                        any_time(way["id"]),
                        lasts(way["id"], "PT0S"),
                        cutoff(way["id"], "PT0S"),
                    )
                ),
            ],
            [lock("first", "alex"), lock("back", "alex"), lock("last", "alex")],
        )

    others = Unknown("other ways", origin="a", destination="b")
    assert check(with_ways(0)).missing == ((Missing(others, at_most=3600),),)
    assert check(with_ways(1)).missing == ((Missing(others, at_most=3600),),)
    assert check(with_ways(2)).answer is Answer.FEASIBLE


def test_an_unrecorded_start_is_not_a_choice() -> None:
    file = trip(
        ["alex"],
        ["hotel"],
        [stays("dinner", "hotel")],
        [lasts("dinner", "PT1H")],
        [lock("dinner", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("start", "dinner"), at_most=None),),)


def test_an_unrecorded_cutoff_matters_to_someone_who_travels() -> None:
    """With no FACT about bag drop, it works only if bag drop closes at most an hour before."""
    report = check(load(without(flight_home(), "bag-drop")))
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("cutoff", "flight"), at_most=3600),),)


def test_an_unrecorded_duration_does_not_matter_when_nothing_follows() -> None:
    report = check(load(without(flight_home(), "flight-length")))
    assert report.answer is Answer.FEASIBLE
    assert report.itinerary[-1].option == "flight"
    assert report.itinerary[-1].end is None
    assert "flight-length" not in report.relies_on


def test_being_in_two_places_at_once_needs_no_complete_fact() -> None:
    file = trip(
        ["alex"],
        ["museum", "theater"],
        [stays("visit", "museum"), stays("show", "theater")],
        [
            starts_at("visit", 14),
            lasts("visit", "PT1H"),
            starts_at("show", 14, 30),
            lasts("show", "PT1H"),
        ],
        [lock("visit", "alex"), lock("show", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.INFEASIBLE
    assert report.conflict == ("visit-time", "visit-length", "show-time", "lock-visit", "lock-show")


def test_listed_options_join_up() -> None:
    file = trip(
        ["alex"],
        ["a", "b", "c"],
        [
            stays("pack", "a"),
            moves("first-leg", "a", "b"),
            moves("second-leg", "b", "c"),
            stays("meeting", "c"),
        ],
        [
            starts_at("pack", 9),
            lasts("pack", "PT0S"),
            any_time("first-leg"),
            lasts("first-leg", "PT1M"),
            any_time("second-leg"),
            lasts("second-leg", "PT1M"),
            cutoff("second-leg", "PT0S"),
            starts_at("meeting", 9, 3),
            lasts("meeting", "PT10M"),
            cutoff("meeting", "PT0S"),
        ],
        [lock("pack", "alex"), lock("meeting", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert [(step.option, step.start) for step in report.itinerary] == [
        ("pack", seconds(9)),
        ("first-leg", seconds(9)),
        ("second-leg", seconds(9, 1)),
        ("meeting", seconds(9, 3)),
    ]


def test_an_option_nobody_needs_changes_nothing() -> None:
    document = flight_home()
    document["options"].append(stays("night-tour", "home"))
    document["facts"] += [starts_at("night-tour", 3), lasts("night-tour", "PT9H")]
    assert check(load(document)) == check(load(flight_home()))


def test_only_those_who_need_an_option_take_part() -> None:
    document = flight_home()
    document["decisions"][1]["persons"] = ["alex"]
    report = check(load(document))
    assert report.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in report.itinerary] == [
        ("museum-visit", ("alex", "sam")),
        ("blue-line", ("alex",)),
        ("flight", ("alex",)),
    ]


def with_a_cab_listed_first(length: dict[str, object]) -> dict[str, object]:
    document = flight_home()
    document["options"].insert(0, moves("cab", "art-institute", "ohare"))
    document["facts"] += [any_time("cab"), length, needs_no_right("cab")]
    return document


def test_the_itinerary_shown_uses_the_options_listed_first() -> None:
    report = check(load(with_a_cab_listed_first(lasts("cab", "PT30M"))))
    assert [step.option for step in report.itinerary] == ["museum-visit", "cab", "flight"]
    assert report.robust is True


def test_a_person_takes_the_option_listed_first() -> None:
    """Two shuttles run to the airport, and each already has a rider. Alex can take either."""

    def with_shuttles(*shuttles: str) -> File:
        return trip(
            ["alex", "carol", "dave"],
            ["hotel", "airport"],
            [
                stays("breakfast", "hotel"),
                *(moves(shuttle, "hotel", "airport") for shuttle in shuttles),
                stays("check-in", "airport"),
            ],
            [
                starts_at("breakfast", 8),
                lasts("breakfast", "PT30M"),
                starts_at("early-shuttle", 9),
                lasts("early-shuttle", "PT30M"),
                cutoff("early-shuttle", "PT0S"),
                starts_at("late-shuttle", 10),
                lasts("late-shuttle", "PT30M"),
                cutoff("late-shuttle", "PT0S"),
                starts_at("check-in", 11),
                lasts("check-in", "PT10M"),
                cutoff("check-in", "PT0S"),
            ],
            [
                lock("breakfast", "alex"),
                lock("check-in", "alex"),
                lock("early-shuttle", "carol"),
                lock("late-shuttle", "dave"),
            ],
        )

    def riders(file: File) -> dict[str | None, tuple[str, ...]]:
        return {step.option: step.persons for step in check(file).itinerary}

    early_first = riders(with_shuttles("early-shuttle", "late-shuttle"))
    assert early_first["early-shuttle"] == ("alex", "carol")
    assert early_first["late-shuttle"] == ("dave",)
    late_first = riders(with_shuttles("late-shuttle", "early-shuttle"))
    assert late_first["late-shuttle"] == ("alex", "dave")
    assert late_first["early-shuttle"] == ("carol",)


def test_each_person_does_their_options_in_the_files_order_where_they_can() -> None:
    """Lunch and a call can happen at any time, in either order."""

    def in_order(*ids: str) -> list[str | None]:
        file = trip(
            ["alex"],
            ["hotel"],
            [stays(id, "hotel") for id in ids],
            [fact for id in ids for fact in (any_time(id), lasts(id, "PT30M"))],
            [lock(id, "alex") for id in ids],
        )
        return [step.option for step in check(file).itinerary]

    assert in_order("lunch", "call") == ["lunch", "call"]
    assert in_order("call", "lunch") == ["call", "lunch"]


def test_the_files_order_decides_before_the_clock_does() -> None:
    """An errand takes half an hour and fits before or after a 10:00 meeting at the same PLACE."""

    def starts(*ids: str) -> list[tuple[str | None, int]]:
        file = trip(
            ["alex"],
            ["office"],
            [stays(id, "office") for id in ids],
            [
                starts_at("meeting", 10),
                lasts("meeting", "PT30M"),
                any_time("errand"),
                lasts("errand", "PT30M"),
            ],
            [lock(id, "alex") for id in ids],
        )
        return [(step.option, step.start) for step in check(file).itinerary]

    assert starts("errand", "meeting") == [("errand", seconds(9, 30)), ("meeting", seconds(10))]
    assert starts("meeting", "errand") == [("meeting", seconds(10)), ("errand", seconds(10, 30))]


def test_a_robust_itinerary_is_shown_before_any_other() -> None:
    """The cab is listed first but can take 90 minutes. The train always makes it."""
    report = check(load(with_a_cab_listed_first(lasts_between("cab", "PT30M", "PT1H30M"))))
    assert report.answer is Answer.FEASIBLE
    assert [step.option for step in report.itinerary] == ["museum-visit", "blue-line", "flight"]
    assert report.robust is True
    assert report.at_worst == ()


def test_a_robust_itinerary_allows_for_the_longest_durations() -> None:
    document = flight_home()
    document["facts"][5] = lasts_between("blue-line", "PT50M", "PT1H10M")
    document["facts"][5]["id"] = "train-length"
    report = check(load(document))
    assert report.robust is True
    train = report.itinerary[1]
    assert (train.start, train.end) == (seconds(15), seconds(16, 10))


def test_a_trip_with_no_fixed_time_still_has_an_order() -> None:
    file = trip(
        ["alex"],
        ["a", "b"],
        [stays("pack", "a"), moves("ride", "a", "b")],
        [any_time("pack"), lasts("pack", "PT30M"), any_time("ride"), lasts("ride", "PT1H")],
        [lock("pack", "alex"), lock("ride", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert [(step.option, step.start, step.end) for step in report.itinerary] == [
        ("pack", 0, 1800),
        ("ride", 1800, 5400),
    ]


def test_an_option_before_a_fixed_time_starts_as_late_as_it_can() -> None:
    file = trip(
        ["alex"],
        ["hotel", "office"],
        [moves("walk", "hotel", "office"), stays("meeting", "office")],
        [
            any_time("walk"),
            lasts("walk", "PT20M"),
            starts_at("meeting", 10),
            lasts("meeting", "PT30M"),
            cutoff("meeting", "PT10M"),
        ],
        [lock("meeting", "alex"), lock("walk", "alex")],
    )
    report = check(file)
    assert [(step.option, step.start) for step in report.itinerary] == [
        ("walk", seconds(9, 30)),
        ("meeting", seconds(10)),
    ]


def test_a_complete_set_says_nothing_after_its_span() -> None:
    """The listed train is far too slow. An unlisted way that leaves after the span might exist."""
    document = flight_home()
    document["facts"][5] = lasts("blue-line", "PT5H")
    document["facts"][7] = starts_at("flight", 19)
    ways = {
        "from": "art-institute",
        "to": "ohare",
        "leaving": {"earliest": at(12), "latest": at(16)},
    }
    document["facts"].append({"id": "ways-to-ohare", "complete": ways, "at": FOUND})
    report = check(load(document))
    assert report.answer is Answer.UNDETERMINED
    another = Unknown("other ways", origin="art-institute", destination="ohare")
    assert report.missing == ((Missing(another, at_most=2 * 3600 + 14 * 60 + 59),),)


def test_a_complete_set_says_nothing_before_its_span() -> None:
    """Packing can be done at any time, so Alex could leave before the span begins."""
    ways = {"from": "a", "to": "b", "leaving": {"earliest": at(9), "latest": at(10, 30)}}
    file = trip(
        ["alex"],
        ["a", "b"],
        [stays("pack", "a"), stays("meeting", "b")],
        [
            any_time("pack"),
            lasts("pack", "PT30M"),
            starts_at("meeting", 10),
            lasts("meeting", "PT1H"),
            cutoff("meeting", "PT0S"),
            {"id": "ways", "complete": ways, "at": FOUND},
        ],
        [lock("pack", "alex"), lock("meeting", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("other ways", origin="a", destination="b"), None),),)


def test_a_complete_set_that_covers_every_leaving_time_makes_it_infeasible() -> None:
    ways = {"from": "a", "to": "b", "leaving": {"earliest": at(0), "latest": at(23, 59)}}
    file = trip(
        ["alex"],
        ["a", "b"],
        [stays("breakfast", "a"), stays("meeting", "b")],
        [
            starts_at("breakfast", 8),
            lasts("breakfast", "PT30M"),
            starts_at("meeting", 10),
            lasts("meeting", "PT1H"),
            cutoff("meeting", "PT0S"),
            {"id": "ways", "complete": ways, "at": FOUND},
        ],
        [lock("breakfast", "alex"), lock("meeting", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.INFEASIBLE
    assert report.conflict == (
        "breakfast-time",
        "meeting-time",
        "ways",
        "lock-breakfast",
        "lock-meeting",
    )


def test_a_step_after_a_shared_step_takes_its_time_from_it() -> None:
    """Alex's meeting fixes when both finish packing. Sam's tram and nap follow from that."""
    file = trip(
        ["alex", "sam"],
        ["hotel", "office", "beach"],
        [
            stays("pack", "hotel"),
            moves("walk", "hotel", "office"),
            stays("meeting", "office"),
            moves("tram", "hotel", "beach"),
            stays("nap", "beach"),
        ],
        [
            any_time("pack"),
            lasts("pack", "PT30M"),
            any_time("walk"),
            lasts("walk", "PT15M"),
            starts_at("meeting", 10),
            lasts("meeting", "PT1H"),
            cutoff("meeting", "PT0S"),
            any_time("tram"),
            lasts("tram", "PT20M"),
            any_time("nap"),
            lasts("nap", "PT1H"),
            cutoff("nap", "PT0S"),
        ],
        [lock("pack", "alex", "sam"), lock("meeting", "alex"), lock("nap", "sam")],
    )
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert [(step.option, step.persons, step.start) for step in report.itinerary] == [
        ("pack", ("alex", "sam"), seconds(9, 15)),
        ("walk", ("alex",), seconds(9, 45)),
        ("tram", ("sam",), seconds(9, 45)),
        ("meeting", ("alex",), seconds(10)),
        ("nap", ("sam",), seconds(10, 5)),
    ]


def there_and_back(*more: dict[str, object]) -> File:
    """Alex must ride from a to b at 9:00 and be at b for an event at 9:00 that takes no time.

    A ride back leaves b at 9:00 and takes no time. Whether Alex needs it depends on how long the
    first ride takes.
    """
    return trip(
        ["alex"],
        ["a", "b"],
        [moves("ride", "a", "b"), stays("event", "b"), moves("back", "b", "a")],
        [
            starts_at("ride", 9),
            cutoff("ride", "PT0S"),
            *more,
            starts_at("event", 9),
            lasts("event", "PT0S"),
            cutoff("event", "PT0S"),
            starts_at("back", 9),
            lasts("back", "PT0S"),
        ],
        [lock("ride", "alex"), lock("event", "alex")],
    )


def when_it_takes(file: File, option: str, time: int) -> World:
    """The worst case, except that this OPTION takes exactly this many seconds."""
    world = worst_case(file)
    terms = {**world.terms, option: replace(world.terms[option], shortest=time, longest=time)}
    return replace(world, terms=terms)


def test_an_option_can_be_there_for_the_possible_worlds_that_need_it() -> None:
    """If the ride takes any time at all, Alex must do the event first and ride back to a.

    If it takes no time, the ride back is not needed, but taking it does no harm. So one choice
    of OPTIONs and start times works however long the ride takes.
    """
    file = there_and_back()
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert [(step.option, step.end) for step in report.itinerary] == [
        ("event", seconds(9)),
        ("back", seconds(9)),
        ("ride", None),
    ]
    for time in (0, 60, 86400):
        world = when_it_takes(file, "ride", time)
        assert broken(file, world, in_world(world, report.itinerary)) == []
    without_the_ride_back = tuple(step for step in report.itinerary if step.option != "back")
    world = when_it_takes(file, "ride", 60)
    assert broken(file, world, in_world(world, without_the_ride_back)) != []


def test_a_robust_itinerary_works_at_the_shortest_durations_too() -> None:
    file = there_and_back(lasts_between("ride", "PT0S", "PT1M"))
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert report.robust is True
    assert [step.option for step in report.itinerary] == ["event", "back", "ride"]
    for time in (0, 30, 60):
        world = when_it_takes(file, "ride", time)
        assert broken(file, world, in_world(world, report.itinerary)) == []


def test_a_warning_names_only_what_the_longest_durations_break() -> None:
    """The ride can take two hours, and the event at b starts an hour after the ride leaves.

    Nobody recorded how long the event takes. That is not part of the WARNING.
    """
    file = trip(
        ["alex"],
        ["a", "b"],
        [moves("ride", "a", "b"), stays("event", "b")],
        [
            starts_at("ride", 9),
            lasts_between("ride", "PT0S", "PT2H"),
            cutoff("ride", "PT0S"),
            starts_at("event", 10),
            cutoff("event", "PT0S"),
        ],
        [lock("ride", "alex"), lock("event", "alex")],
    )
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert report.robust is False
    assert report.at_worst == (
        Broken(Constraint.PLACE, "event", ("alex",), late=3600),
        Broken(Constraint.ARRIVAL, "event", ("alex",), late=3600),
    )


def test_unlisted_ways_join_up_one_after_another() -> None:
    """Alex must be at a at 9:00 and at c at 10:00. Unlisted WAYs join a to b and b to c."""
    file = trip(
        ["alex"],
        ["a", "b", "c"],
        [stays("first", "a"), stays("last", "c")],
        [
            starts_at("first", 9),
            lasts("first", "PT0S"),
            cutoff("first", "PT0S"),
            starts_at("last", 10),
            lasts("last", "PT0S"),
            cutoff("last", "PT0S"),
        ],
        [lock("first", "alex"), lock("last", "alex")],
    )
    world = World(worst_case(file).terms, frozenset({("a", "b"), ("b", "c")}))
    two_legs = (
        Step("first", "a", "a", ("alex",), seconds(9), seconds(9)),
        Step(None, "a", "b", ("alex",), seconds(9, 20), seconds(9, 20)),
        Step(None, "b", "c", ("alex",), seconds(9, 40), seconds(9, 40)),
        Step("last", "c", "c", ("alex",), seconds(10), seconds(10)),
    )
    assert broken(file, world, two_legs) == []
    assert [
        (step.option, step.origin, step.destination) for step in itineraries(file, world)[0]
    ] == [
        ("first", "a", "a"),
        (None, "a", "b"),
        (None, "b", "c"),
        ("last", "c", "c"),
    ]
    assert itineraries(file, World(world.terms, frozenset({("a", "b")}))) == []


def test_a_way_through_another_place_is_not_a_direct_way() -> None:
    """Alex must get from a to c, and Sam from b to c. Every way from a to b is listed: none.

    Unlisted WAYs from a to b and from b to c would not be enough. Alex would have to go
    straight from a to b, and the COMPLETE FACT rules that out.
    """
    file = trip(
        ["alex", "sam"],
        ["a", "b", "c"],
        [stays("first", "a"), stays("second", "b"), stays("last", "c")],
        [
            starts_at("first", 9),
            lasts("first", "PT0S"),
            starts_at("second", 9),
            lasts("second", "PT0S"),
            starts_at("last", 10),
            cutoff("last", "PT0S"),
            complete("a", "b"),
        ],
        [lock("first", "alex"), lock("second", "sam"), lock("last", "alex", "sam")],
    )
    report = check(file)
    assert report.answer is Answer.UNDETERMINED

    def way(origin: str, destination: str) -> Missing:
        return Missing(Unknown("other ways", origin=origin, destination=destination), None)

    assert report.missing == (
        (way("a", "c"), way("b", "a")),
        (way("a", "c"), way("b", "c")),
    )


def test_a_free_option_takes_its_time_from_what_comes_before_it() -> None:
    """The meeting is ten seconds before 1970. Sam's nap follows the ride they share."""
    before_1970 = {
        "id": "meeting-time",
        "option": "meeting",
        "starts_at": "1969-12-31T23:59:50+00:00[UTC]",
        "at": FOUND,
    }
    file = trip(
        ["alex", "sam"],
        ["a", "b"],
        [moves("ride", "a", "b"), stays("meeting", "b"), stays("nap", "b")],
        [
            any_time("ride"),
            lasts("ride", "PT0S"),
            before_1970,
            lasts("meeting", "PT0S"),
            cutoff("meeting", "PT0S"),
            any_time("nap"),
            lasts("nap", "PT0S"),
            cutoff("nap", "PT0S"),
        ],
        [lock("ride", "alex", "sam"), lock("meeting", "alex"), lock("nap", "sam")],
    )
    report = check(file)
    assert [(step.option, step.start) for step in report.itinerary] == [
        ("ride", -10),
        ("meeting", -10),
        ("nap", -10),
    ]


def test_a_free_option_before_a_timed_one_starts_as_late_as_it_can() -> None:
    """Alex's meeting times the packing, and the packing times Sam's tram and nap.

    Jo stretches on the beach before sharing the nap. The stretch has nothing before it, so it
    starts as late as the nap allows.
    """
    file = trip(
        ["alex", "sam", "jo"],
        ["hotel", "office", "beach"],
        [
            stays("pack", "hotel"),
            moves("walk", "hotel", "office"),
            stays("meeting", "office"),
            moves("tram", "hotel", "beach"),
            stays("stretch", "beach"),
            stays("nap", "beach"),
        ],
        [
            any_time("pack"),
            lasts("pack", "PT30M"),
            any_time("walk"),
            lasts("walk", "PT15M"),
            starts_at("meeting", 10),
            lasts("meeting", "PT1H"),
            cutoff("meeting", "PT0S"),
            any_time("tram"),
            lasts("tram", "PT20M"),
            any_time("stretch"),
            lasts("stretch", "PT10M"),
            any_time("nap"),
            lasts("nap", "PT1H"),
            cutoff("nap", "PT0S"),
        ],
        [
            lock("pack", "alex", "sam"),
            lock("meeting", "alex"),
            lock("stretch", "jo"),
            lock("nap", "sam", "jo"),
        ],
    )
    report = check(file)
    assert [(step.option, step.start) for step in report.itinerary] == [
        ("pack", seconds(9, 15)),
        ("walk", seconds(9, 45)),
        ("tram", seconds(9, 45)),
        ("stretch", seconds(9, 55)),
        ("meeting", seconds(10)),
        ("nap", seconds(10, 5)),
    ]


def test_options_at_one_instant_happen_in_one_order_for_everyone() -> None:
    """Two rides take no time and leave at 9:30: one from a to b, one from b to a.

    Alex starts at a and Sam at b, and both must take both rides. Alex would need the ride to b
    first, and Sam the ride to a first. No single order works for both.
    """

    def with_riders(*riders: str) -> File:
        return trip(
            ["alex", "sam"],
            ["a", "b"],
            [
                stays("first", "a"),
                stays("second", "b"),
                moves("out", "a", "b"),
                moves("back", "b", "a"),
            ],
            [
                starts_at("first", 9),
                lasts("first", "PT30M"),
                starts_at("second", 9),
                lasts("second", "PT30M"),
                starts_at("out", 9, 30),
                lasts("out", "PT0S"),
                cutoff("out", "PT0S"),
                starts_at("back", 9, 30),
                lasts("back", "PT0S"),
                cutoff("back", "PT0S"),
                complete("a", "b"),
                complete("b", "a"),
            ],
            [
                lock("first", "alex"),
                lock("second", "sam"),
                lock("out", *riders),
                lock("back", *riders),
            ],
        )

    assert check(with_riders("alex")).answer is Answer.FEASIBLE
    assert check(with_riders("sam")).answer is Answer.FEASIBLE
    report = check(with_riders("alex", "sam"))
    assert report.answer is Answer.INFEASIBLE
    assert report.conflict == (
        "first-time",
        "second-time",
        "out-time",
        "back-time",
        "ways-a-b",
        "ways-b-a",
        "lock-first",
        "lock-second",
        "lock-out",
        "lock-back",
    )


def a_morning(*ways: dict[str, object], more: Sequence[dict[str, object]] = ()) -> File:
    """Breakfast at the hotel until 9:00, the museum at 10:00, lunch at the cafe at 1:00 pm.

    Alex and Sam do all three. The FILE lists no OPTION that moves, only the WAYs given.
    """
    stops = [("breakfast", "hotel", 8, "PT1H"), ("museum", "gallery", 10, "PT2H")]
    stops.append(("lunch", "cafe", 13, "PT1H"))
    return trip(
        ["alex", "sam"],
        ["hotel", "gallery", "cafe", "station"],
        [stays(name, place) for name, place, _, _ in stops],
        [
            *(
                fact
                for name, _, hour, length in stops
                for fact in (starts_at(name, hour), lasts(name, length), cutoff(name, "PT0S"))
            ),
            *more,
        ],
        [lock(name, "alex", "sam") for name, _, _, _ in stops],
        ways,
    )


WALKS = [
    way_between("walk-to-gallery", "hotel", "gallery"),
    way_between("walk-to-cafe", "gallery", "cafe"),
]
BOTH = ("alex", "sam")


def taken(file: File) -> list[tuple[str | None, tuple[str, ...], int, int | None]]:
    """The WAYs in the ITINERARY shown: which, who, from when, until when."""
    found = check(file)
    assert found.answer is Answer.FEASIBLE
    return [
        (step.way, step.persons, step.start, step.end)
        for step in together(found.itinerary)
        if step.option is None
    ]


def test_persons_take_ways_between_their_options() -> None:
    file = a_morning(
        *WALKS, more=[takes("walk-to-gallery", "PT15M"), takes("walk-to-cafe", "PT10M")]
    )
    report = check(file)
    assert report.robust is True
    shown = together(report.itinerary)
    assert [(step.option or step.way, step.persons, step.start) for step in shown] == [
        ("breakfast", BOTH, seconds(8)),
        ("walk-to-gallery", BOTH, seconds(9)),
        ("museum", BOTH, seconds(10)),
        ("walk-to-cafe", BOTH, seconds(12)),
        ("lunch", BOTH, seconds(13)),
    ]
    assert taken(file) == [
        ("walk-to-gallery", BOTH, seconds(9), seconds(9, 15)),
        ("walk-to-cafe", BOTH, seconds(12), seconds(12, 10)),
    ]
    assert report.relies_on[-8:] == (
        "walk-to-gallery-length",
        "walk-to-cafe-length",
        "breakfast-open",
        "museum-open",
        "lunch-open",
        "lock-breakfast",
        "lock-museum",
        "lock-lunch",
    )
    assert broken(file, worst_case(file), report.itinerary) == []


def test_a_way_can_be_taken_in_both_directions_and_more_than_once() -> None:
    """Sam goes back to the hotel for a nap after the museum, then walks to the gallery again."""
    file = trip(
        ["sam"],
        ["hotel", "gallery"],
        [stays("museum", "gallery"), stays("nap", "hotel"), stays("talk", "gallery")],
        [
            starts_at("museum", 10),
            lasts("museum", "PT1H"),
            starts_at("nap", 12),
            lasts("nap", "PT1H"),
            cutoff("nap", "PT0S"),
            starts_at("talk", 14),
            lasts("talk", "PT1H"),
            cutoff("talk", "PT0S"),
            takes("walk", "PT15M"),
        ],
        [lock("museum", "sam"), lock("nap", "sam"), lock("talk", "sam")],
        [way_between("walk", "hotel", "gallery")],
    )
    report = check(file)
    walks = [step for step in report.itinerary if step.way == "walk"]
    assert [(step.origin, step.destination, step.start) for step in walks] == [
        ("gallery", "hotel", seconds(11)),
        ("hotel", "gallery", seconds(13)),
    ]


def test_a_way_in_one_direction_does_not_lead_back() -> None:
    file = a_morning(
        way("walk-to-gallery", "gallery", "hotel"),
        WALKS[1],
        more=[takes("walk-to-gallery", "PT15M"), takes("walk-to-cafe", "PT10M")],
    )
    assert check(file).answer is Answer.UNDETERMINED


def test_the_way_listed_first_is_taken_where_it_works() -> None:
    cab = way("cab", "hotel", "gallery")
    lengths = [takes("walk-to-cafe", "PT10M"), takes("cab", "PT5M")]
    quick = a_morning(*WALKS, cab, more=[*lengths, takes("walk-to-gallery", "PT15M")])
    assert taken(quick)[0] == ("walk-to-gallery", BOTH, seconds(9), seconds(9, 15))
    slow = a_morning(*WALKS, cab, more=[*lengths, takes("walk-to-gallery", "PT1H10M")])
    assert taken(slow)[0] == ("cab", BOTH, seconds(9), seconds(9, 5))


def test_ways_join_up_through_another_place() -> None:
    file = a_morning(
        way_between("to-station", "hotel", "station"),
        way_between("from-station", "station", "gallery"),
        WALKS[1],
        more=[
            takes("to-station", "PT5M"),
            takes("from-station", "PT20M"),
            takes("walk-to-cafe", "PT10M"),
        ],
    )
    assert taken(file)[:2] == [
        ("to-station", BOTH, seconds(9), seconds(9, 5)),
        ("from-station", BOTH, seconds(9, 5), seconds(9, 25)),
    ]


def test_one_way_is_taken_before_two() -> None:
    """Two short WAYs through the station are listed first. The direct walk is one WAY."""
    file = a_morning(
        way_between("to-station", "hotel", "station"),
        way_between("from-station", "station", "gallery"),
        *WALKS,
        more=[
            takes("to-station", "PT5M"),
            takes("from-station", "PT5M"),
            takes("walk-to-gallery", "PT15M"),
            takes("walk-to-cafe", "PT10M"),
        ],
    )
    assert taken(file)[0] == ("walk-to-gallery", BOTH, seconds(9), seconds(9, 15))


def test_a_way_nobody_timed_cannot_be_counted_on() -> None:
    """Nobody recorded how long the walk to the gallery takes. An hour or less would do.

    So would another WAY to the gallery, or one to the cafe that leaves ten minutes for the walk
    from the cafe to the gallery. The report asks first about the walk that the FILE lists, and
    about those other WAYs where the FILE lists no walk to the gallery.
    """
    file = a_morning(*WALKS, more=[takes("walk-to-cafe", "PT10M")])
    report = check(file)
    assert report.answer is Answer.UNDETERMINED
    assert report.missing == ((Missing(Unknown("duration", way="walk-to-gallery"), at_most=3600),),)
    unwalked = a_morning(WALKS[1], more=[takes("walk-to-cafe", "PT10M")])
    to_gallery = Unknown("other ways", origin="hotel", destination="gallery")
    to_cafe = Unknown("other ways", origin="hotel", destination="cafe")
    assert check(unwalked).missing == (
        (Missing(to_gallery, at_most=3600),),
        (Missing(to_cafe, at_most=3000),),
    )


def test_a_way_that_can_run_long_is_checked_at_its_longest_every_time() -> None:
    """The walk to the cafe takes between ten minutes and seventy. Lunch is an hour away."""
    risky = takes_between("walk-to-cafe", "PT10M", "PT1H10M")
    file = a_morning(*WALKS, more=[takes("walk-to-gallery", "PT15M"), risky])
    report = check(file)
    assert report.answer is Answer.FEASIBLE
    assert report.robust is False
    assert report.at_worst == (
        Broken(Constraint.PLACE, "lunch", BOTH, late=600),
        Broken(Constraint.ARRIVAL, "lunch", BOTH, late=600),
    )
    safe = takes_between("walk-to-cafe", "PT10M", "PT50M")
    file = a_morning(*WALKS, more=[takes("walk-to-gallery", "PT15M"), safe])
    assert check(file).robust is True
    assert taken(file)[1] == ("walk-to-cafe", BOTH, seconds(12), seconds(12, 50))


def test_a_listed_way_counts_as_listed_for_a_complete_fact() -> None:
    """Every way from the hotel is listed: the walk to the gallery, and it takes too long."""
    lengths = [takes("walk-to-gallery", "PT1H10M"), takes("walk-to-cafe", "PT10M")]
    file = a_morning(*WALKS, more=[*lengths, complete("hotel", None)])
    report = check(file)
    assert report.answer is Answer.INFEASIBLE
    assert report.conflict == (
        "breakfast-time",
        "breakfast-length",
        "museum-time",
        "walk-to-gallery-length",
        "ways-from-hotel",
        "lock-breakfast",
        "lock-museum",
    )
    in_time = [takes("walk-to-gallery", "PT1H"), takes("walk-to-cafe", "PT10M")]
    file = a_morning(*WALKS, more=[*in_time, complete("hotel", None)])
    assert check(file).answer is Answer.FEASIBLE


def test_an_empty_file_is_feasible() -> None:
    report = check(trip([], [], [], [], []))
    assert report.answer is Answer.FEASIBLE
    assert report.itinerary == ()


def a_ride_there_and_back(*more: dict[str, object]) -> File:
    """Alex rides from c to a at 8:00, must ride from c to b at 9:00, and be at a at 10:00.

    The FILE lists a WAY between a and b that takes no time, and nothing that leads to c. Every
    way straight from c to b is listed, and every way straight from b to a.
    """
    options = [moves("start", "c", "a"), *more, moves("finish", "c", "b"), stays("last", "a")]
    facts = [starts_at("start", 8), starts_at("finish", 9), starts_at("last", 10)]
    facts += [any_time(str(option["id"])) for option in more]
    for option in options:
        facts += [lasts(str(option["id"]), "PT0S"), cutoff(str(option["id"]), "PT0S")]
    facts += [takes("ab", "PT0S"), complete("c", "b"), complete("b", "a")]
    return trip(
        ["alex"],
        ["a", "b", "c"],
        options,
        facts,
        [lock(name, "alex") for name in ("start", "finish", "last")],
        [way_between("ab", "a", "b")],
    )


def test_a_stop_nobody_needs_does_not_change_which_travel_is_allowed() -> None:
    """The answer is the same with a pause listed at b, which no LOCK asks for, and without it."""
    from_a = Unknown("other ways", origin="a", destination="c")
    from_b = Unknown("other ways", origin="b", destination="c")
    for file in (a_ride_there_and_back(), a_ride_there_and_back(stays("pause", "b"))):
        report = check(file)
        assert report.answer is Answer.UNDETERMINED
        assert report.missing == (
            (Missing(from_a, at_most=3600),),
            (Missing(from_b, at_most=3600),),
        )


def lunch_away_from_the_museum(*more: dict[str, object]) -> File:
    """Alex walks from the museum to lunch and back, then takes the Blue Line to O'Hare.

    Nobody listed the walk to the cafe.
    """
    stops = [("visit", "museum", 10, "PT2H30M"), ("lunch", "cafe", 13, "PT1H")]
    stops += [("more-art", "museum", 15, "PT30M"), ("flight", "ohare", 18, "PT0S")]
    facts = [
        fact
        for name, _, hour, length in stops
        for fact in (starts_at(name, hour), lasts(name, length), cutoff(name, "PT0S"))
    ]
    return trip(
        ["alex"],
        ["museum", "cafe", "ohare"],
        [stays(name, place) for name, place, _, _ in stops],
        [*facts, takes("blue-line", "PT1H"), *more],
        [lock(name, "alex") for name, _, _, _ in stops],
        [way("blue-line", "museum", "ohare")],
    )


def test_a_side_trip_is_not_travel_between_the_places_of_a_complete_fact() -> None:
    """A FACT says the Blue Line is the only way straight from the museum to O'Hare.

    The walk to lunch and back is not such a way. So the FACT changes nothing, and neither does
    a FACT that every way to O'Hare is listed.
    """
    there = Unknown("other ways", origin="museum", destination="cafe")
    back = Unknown("other ways", origin="cafe", destination="museum")
    for more in ([], [complete("museum", "ohare")], [complete(None, "ohare")]):
        report = check(lunch_away_from_the_museum(*more))
        assert report.answer is Answer.UNDETERMINED
        assert report.missing == ((Missing(there, at_most=None), Missing(back, at_most=None)),)


def two_who_swap_places() -> File:
    """Alex is at a and Sam at b until 9:00. At 9:00 each does a stop at the other PLACE.

    Each is back for an hour at their own PLACE from 9:00. A WAY between a and b takes no time.
    So at 9:00 Alex goes to b and back, and Sam goes to a and back.
    """
    rows = [("a0", "a", "alex", 8, "PT1H"), ("a1", "b", "alex", 9, "PT0S")]
    rows += [("a2", "a", "alex", 9, "PT1H"), ("s0", "b", "sam", 8, "PT1H")]
    rows += [("s1", "a", "sam", 9, "PT0S"), ("s2", "b", "sam", 9, "PT1H")]
    facts = [
        fact
        for name, _, _, hour, length in rows
        for fact in (starts_at(name, hour), lasts(name, length), cutoff(name, "PT0S"))
    ]
    return trip(
        ["alex", "sam"],
        ["a", "b"],
        [stays(name, place) for name, place, _, _, _ in rows],
        [*facts, takes("ab", "PT0S")],
        [lock(name, person) for name, _, person, _, _ in rows],
        [way_between("ab", "a", "b")],
    )


def test_each_time_a_person_takes_a_way_is_a_step_of_its_own() -> None:
    """Alex and Sam take the same WAY at the same instant, in opposite orders.

    Shown as two shared steps, no order of those steps would suit them both. As four steps, one
    for each PERSON each time, the ITINERARY works.
    """
    file = two_who_swap_places()
    found = check(file)
    assert found.answer is Answer.FEASIBLE
    assert found.robust is True
    assert [(step.persons, step.origin) for step in found.itinerary if step.way] == [
        (("alex",), "a"),
        (("alex",), "b"),
        (("sam",), "b"),
        (("sam",), "a"),
    ]
    assert broken(file, worst_case(file), found.itinerary) == []
    assert works_as_listed(file, worst_case(file), found.itinerary)
    back_first = tuple(sorted(found.itinerary, key=lambda step: (step.start, step.origin != "b")))
    assert not works_as_listed(file, worst_case(file), back_first)


def test_a_warning_points_at_one_use_of_a_way() -> None:
    """Alex takes the same WAY twice at 9:00, before and after a ride that can take an hour.

    If the ride runs long, Alex is still riding when the second time should start. The warning
    gives the position of that step, since the two steps look the same.
    """
    file = trip(
        ["alex"],
        ["a", "b"],
        [stays("first", "a"), moves("ride", "b", "a"), stays("last", "b")],
        [
            starts_at("first", 8),
            lasts("first", "PT1H"),
            starts_at("ride", 9),
            lasts_between("ride", "PT0S", "PT1H"),
            cutoff("ride", "PT0S"),
            starts_at("last", 9),
            lasts("last", "PT1H"),
            cutoff("last", "PT0S"),
            takes("ab", "PT0S"),
        ],
        [lock("first", "alex"), lock("ride", "alex"), lock("last", "alex")],
        [way("ab", "a", "b")],
    )
    found = check(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.option or step.way for step in found.itinerary] == [
        "first",
        "ab",
        "ride",
        "ab",
        "last",
    ]
    assert found.itinerary[1] == found.itinerary[3]
    assert found.at_worst == (
        Broken(Constraint.PLACE, None, ("alex",), late=3600, step=3),
        Broken(Constraint.PLACE, "last", ("alex",), late=3600),
    )


def test_a_route_is_left_out_where_one_unlisted_way_is_never_worse() -> None:
    """Three PLACEs in a row, with a listed walk from a to b and one from b to c.

    With no COMPLETE FACT, an unlisted WAY straight from a to c is never worse than a route
    through b that takes an unlisted WAY. A FACT about a and c alone can rule the straight WAY
    out, so then the routes through b are tried. A FACT that is also about the unlisted WAY
    through b rules both out at the same times, so that route is left out again.
    """

    def tried(*more: dict[str, object]) -> list[list[tuple[str | None, str]]]:
        """The routes from a to c in the best case: each WAY, and the PLACE it leads to."""
        file = trip(
            ["alex"],
            ["a", "b", "c"],
            [stays("first", "a"), stays("last", "c")],
            [starts_at("first", 9), starts_at("last", 10), takes("ab", "PT10M"), *more],
            [lock("first", "alex"), lock("last", "alex")],
            [way_between("ab", "a", "b"), way_between("bc", "b", "c")],
        )
        found = routes(file, best_case(file), "a", "c")
        return [[(name, place) for name, _, place in route] for route in found]

    straight = [(None, "c")]
    walks = [("ab", "b"), ("bc", "c")]
    walk_then_other = [("ab", "b"), (None, "c")]
    other_then_walk = [(None, "b"), ("bc", "c")]
    others = [(None, "b"), (None, "c")]
    assert tried() == [straight, walks]
    assert tried(complete("a", "c")) == [straight, walks, walk_then_other, other_then_walk, others]
    assert tried(complete(None, "c")) == [straight, walks, other_then_walk]
    assert tried(complete("a", None)) == [straight, walks, walk_then_other]
    assert tried(complete(None, None)) == [straight, walks]


def test_records_taken_out_in_runs_leave_the_set_that_one_at_a_time_leaves() -> None:
    """The search for a conflict takes records out in runs. Whatever makes a TRIP INFEASIBLE,
    it finds the set that taking the records out one at a time, in the FILE's order, finds.
    Where the set is small among many records, it asks far fewer questions."""
    options = [stays(f"talk-{number}", "hall") for number in range(30)]
    facts = [
        fact
        for number in range(30)
        for fact in (starts_at(f"talk-{number}", 8), lasts(f"talk-{number}", "PT1H"))
    ]
    locks = [lock(option["id"], "sam") for option in options]
    file = trip(["sam"], ["hall"], options, facts, locks)
    records = answers._records(file)  # pyright: ignore[reportPrivateUsage]

    def search(
        conflicts: Sequence[frozenset[str]], longest_run: int
    ) -> tuple[tuple[str, ...], tuple[str, ...], int]:
        """The set found in runs, the set found one record at a time, and how many questions
        the search in runs asked."""
        asked = 0

        def can_work(left: Remaining) -> bool:
            nonlocal asked
            asked += 1
            kept = set(answers._records(left.file))  # pyright: ignore[reportPrivateUsage]
            return not any(conflict <= kept for conflict in conflicts)

        found, _ = answers._conflict(Remaining(file), can_work, longest_run)  # pyright: ignore[reportPrivateUsage]
        in_runs = asked
        kept = Remaining(file)
        for record in records:
            smaller = kept.without(record)
            if not can_work(smaller):
                kept = smaller
        return found, tuple(answers._records(kept.file)), in_runs  # pyright: ignore[reportPrivateUsage]

    rng = Random(17)
    for _ in range(300):
        conflicts = [
            frozenset(rng.sample(records, rng.randint(1, 5))) for _ in range(rng.randint(1, 4))
        ]
        found, one_at_a_time, _ = search(conflicts, rng.choice((2, 3, 16)))
        assert found == one_at_a_time
    found, _, asked = search([frozenset({records[3], records[70]})], 16)
    assert found == (records[3], records[70])
    assert asked < len(records) // 3


def test_the_longest_a_length_can_be_is_found_by_whole_minutes_first() -> None:
    """The search for the length at which a TRIP stops working finds what halving the seconds
    finds, wherever that is. Where the TRIP stops working past a whole minute, as it does
    where the FILE's times are whole minutes, it asks four or five questions fewer."""

    def search(under: int, over: int, works_up_to: int) -> tuple[int, list[int], int]:
        """The first length that fails, the lengths asked, and how many questions halving
        the seconds asks."""
        asked: list[int] = []

        def holds(seconds: int) -> bool:
            asked.append(seconds)
            return seconds <= works_up_to

        found = answers._first_failing(holds, under, over)  # pyright: ignore[reportPrivateUsage]
        halved = 0
        while over - under > 1:
            middle = (under + over) // 2
            halved += 1
            under, over = (middle, over) if middle <= works_up_to else (under, middle)
        return found, asked, halved

    rng = Random(23)
    fortnight = 14 * 24 * 3600
    for _ in range(2000):
        under = rng.randrange(0, 3600)
        over = under + rng.randrange(1, fortnight)
        works_up_to = rng.randrange(under, over)
        found, asked, _ = search(under, over, works_up_to)
        assert found == works_up_to + 1
        assert all(under < seconds <= over for seconds in asked)
    # A TRIP of a fortnight that works with three hours and twenty minutes, and no more.
    found, asked, halved = search(0, fortnight, 12000)
    assert found == 12001
    assert len(asked) <= halved - 4


def test_a_length_search_that_knows_of_plans_asks_one_second_past_them() -> None:
    """Where the search for the length at which a TRIP stops working knows, with no question,
    that some lengths work, it finds what it finds without that. Where it knows of a plan
    that works up to the limit, or comes to know one from its first question, it asks one or
    two questions. Where it never knows anything, it asks two questions more at most."""

    def search(
        rng: Random, under: int, over: int, works_up_to: int, tried: float
    ) -> tuple[int, list[int]]:
        """The first length that fails, and the lengths asked. Each length that works comes
        with a plan that works up to some longer length. The search knows of those, and
        tries one so often."""
        reaches: list[int] = []
        asked: list[int] = []

        def holds(seconds: int) -> bool:
            asked.append(seconds)
            if seconds > works_up_to:
                return False
            reaches.append(rng.randrange(seconds, works_up_to + 1))
            return True

        def known(seconds: int) -> bool:
            return any(seconds <= reach for reach in reaches) and rng.random() < tried

        found = answers._first_failing(holds, under, over, known)  # pyright: ignore[reportPrivateUsage]
        return found, asked

    def unknowing(under: int, over: int, works_up_to: int) -> list[int]:
        """The lengths that the search asks with nothing known."""
        asked: list[int] = []

        def holds(seconds: int) -> bool:
            asked.append(seconds)
            return seconds <= works_up_to

        answers._first_failing(holds, under, over)  # pyright: ignore[reportPrivateUsage]
        return asked

    rng = Random(24)
    fortnight = 14 * 24 * 3600
    for _ in range(2000):
        under = rng.randrange(0, 3600)
        over = under + rng.randrange(1, fortnight)
        works_up_to = rng.randrange(under, over)
        found, asked = search(rng, under, over, works_up_to, 0.9)
        assert found == works_up_to + 1
        assert all(under < seconds <= over for seconds in asked)
        found, asked = search(rng, under, over, works_up_to, 0)
        assert found == works_up_to + 1
        assert len(asked) <= len(unknowing(under, over, works_up_to)) + 2
    # A TRIP of a fortnight that works with three hours and twenty minutes, and no more.
    asked: list[int] = []

    def works_up_to_the_limit(seconds: int) -> bool:
        asked.append(seconds)
        return seconds <= 12000

    # A plan found before works with that long.
    found = answers._first_failing(  # pyright: ignore[reportPrivateUsage]
        works_up_to_the_limit, 0, fortnight, lambda seconds: seconds <= 12000
    )
    assert found == 12001
    assert asked == [12001]
    # The plan found with the shortest length works with that long.
    asked.clear()
    found = answers._first_failing(  # pyright: ignore[reportPrivateUsage]
        works_up_to_the_limit, 0, fortnight, lambda seconds: bool(asked) and seconds <= 12000
    )
    assert found == 12001
    assert asked == [1, 12001]
