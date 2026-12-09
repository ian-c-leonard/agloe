"""A preference about an amount can be for each day: "more time in bed each night is better:
six hours is too little, and eight are fine". It names its stretch, its days are those of a
WANT for each day, and on each of them it counts the OPTIONs that count on that day, as a WANT
for each day does. A plan delivers the mean over its days of what it delivers on each."""

import json
from fractions import Fraction
from random import Random
from typing import Any

import pytest

from agloe import compiler, optimizer, report
from agloe.file import File, FileError, load, read
from tests.stories import (
    EXAMPLES,
    any_time,
    at,
    at_most,
    cutoff,
    does_not_mind,
    every,
    holding,
    lasts,
    lasts_as_chosen,
    lasts_between,
    lock,
    satisfies,
    stays,
    trip_document,
    wanted,
    window,
    within,
)
from tests.test_limits_each_day import on
from tests.test_times_of_day import checked
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

HOUR = 3600
NIGHTS = EXAMPLES / "more-sleep-each-night"
NIGHT = {"from": "15:00", "until": "06:00", "time_zone": "America/Chicago"}


def each_night(
    key: str = "more",
    amount: str = "duration",
    named: dict[str, Any] | None = None,
    **stretch: Any,
) -> Any:
    """Sam's preference for each night about the OPTIONs that SATISFY a bed: more or less, of
    their time or of their count, with what is fine and what is too little or too much, or
    with neither where ``named`` is empty."""
    if named is None:
        named = {"fine": "PT8H", "too_little": "PT6H"}
    asked = {key: {"of": "bed", amount: named, "each_day": {**NIGHT, **stretch}}}
    holders = [holding("sam", "like")]
    return wanted({"id": "sleep", "name": "sleep", "itinerary": asked, "holders": holders})


def nights(
    *beds: tuple[str, Any, Any], ends: int = 16, more: tuple[Any, ...] = (), **asked: Any
) -> File:
    """Sam's beds in town, each a name, the FACT about when it starts and the FACT about how
    long it takes, all LOCKed and each SATISFYING a bed, from noon on Friday 14 May until 2 pm
    on ``ends``, with a preference for each night, as ``each_night`` writes it."""
    facts: list[Any] = []
    for name, start, length in beds:
        facts += [start, length, cutoff(name, "PT0S"), satisfies(name, "bed")]
    decisions = [
        {"id": "trip-start", "trip_starts_at": at(12, 0, 14)},
        {"id": "trip-end", "trip_ends_at": at(14, 0, ends)},
        *(lock(name, "sam") for name, _, _ in beds),
    ]
    document = trip_document(
        ["sam"],
        ["town"],
        [stays(name, "town") for name, _, _ in beds],
        [*facts, every("bed"), *more],
        decisions,
        wants=[does_not_mind("bed", "sam"), each_night(**asked)],
    )
    return load(document)


def bed(name: str, day: int, hour: int, length: Any = None) -> tuple[str, Any, Any]:
    """A bed from a fixed time on a day of May 2027, eight hours long unless ``length`` says."""
    return (name, on(name, day, hour), length or lasts(name, "PT8H"))


def ranked(file: File) -> optimizer.Ranked:
    """The OPTIMIZER's ranking, which the solver gives alike."""
    found = optimizer.rank(file, 3)
    assert found is not None
    assert compiler.rank(file, 3) == found
    return found


def sleep(file: File, ranking: optimizer.Ranked) -> object:
    """What the plan shown first delivers of the preference to Sam."""
    return optimizer.delivered(file, *ranking.plan)["sam"]["sleep"]


def lengths_of(file: File) -> list[optimizer.Lengths]:
    """The lengths that the plans that work take, in plan order."""
    return [plan[4] for plan in optimizer.plans_that_work(file)]


# The format.


def test_more_and_less_can_be_for_each_day() -> None:
    file = nights(bed("friday", 14, 22))
    counts = next(want.counts for want in file.wants if want.counts is not None)
    assert counts.stretch is not None
    assert counts.more and counts.time
    fewer = nights(bed("friday", 14, 22), key="less", amount="times", named={})
    counts = next(want.counts for want in fewer.wants if want.counts is not None)
    assert counts.stretch is not None
    assert counts.more is False and not counts.time


def test_a_preference_about_the_time_of_day_is_for_the_whole_trip() -> None:
    with pytest.raises(FileError):
        nights(bed("friday", 14, 22), amount="starts", named={"time_zone": "America/Chicago"})


def test_a_file_with_one_says_when_the_trip_starts_and_ends() -> None:
    document = json.loads((NIGHTS / "eight-hours-is-fine.json").read_text())
    document["decisions"] = [each for each in document["decisions"] if each["id"] != "trip-end"]
    with pytest.raises(FileError, match="a WANT for each day needs to know when the TRIP ends"):
        load(document)


# What a plan delivers.


def test_it_delivers_the_mean_over_its_days() -> None:
    # Seven and a half hours on Friday deliver 15/2, and eight on Saturday 10.
    file = nights(bed("friday", 14, 22, lasts("friday", "PT7H30M")), bed("saturday", 15, 22))
    assert sleep(file, ranked(file)) == Fraction(35, 4)


def test_a_night_with_nothing_delivers_nothing_of_more() -> None:
    file = nights(bed("friday", 14, 22), ends=17)
    assert sleep(file, ranked(file)) == Fraction(10, 3)


def test_a_night_with_nothing_delivers_all_of_less() -> None:
    named = {"fine": "PT6H", "too_much": "PT10H"}
    file = nights(bed("friday", 14, 22), ends=17, key="less", named=named)
    # Eight hours deliver 5 on Friday, and nothing delivers 10 on the other two nights.
    assert sleep(file, ranked(file)) == Fraction(25, 3)


def test_a_bed_that_counts_on_no_night_counts_for_nothing() -> None:
    # A bed whose start the planners choose freely counts on no night.
    file = nights(("any", any_time("any"), lasts("any", "PT8H")))
    assert sleep(file, ranked(file)) == 0


def test_with_none_of_its_days_in_the_trip_it_asks_nothing() -> None:
    file = nights(bed("friday", 14, 22), first_day="2027-06-01")
    assert sleep(file, ranked(file)) == 10


# The amounts a plan is set at.


def test_the_plans_are_set_at_no_amount_the_midpoint_and_fine() -> None:
    file = read(NIGHTS / "eight-hours-is-fine.json")
    assert lengths_of(file) == [
        (("inn-friday", 6 * HOUR), ("inn-saturday", 6 * HOUR)),
        (("inn-friday", 7 * HOUR), ("inn-saturday", 7 * HOUR)),
        (("inn-friday", 8 * HOUR), ("inn-saturday", 8 * HOUR)),
    ]
    assert ranked(file).lengths == (("inn-friday", 8 * HOUR), ("inn-saturday", 8 * HOUR))


def test_an_early_start_shortens_only_the_night_before_it() -> None:
    file = read(NIGHTS / "the-early-hike.json")
    assert lengths_of(file)[-1] == (("inn-friday", 7 * HOUR + 1800), ("inn-saturday", 8 * HOUR))
    found = ranked(file)
    assert found.lengths == (("inn-friday", 7 * HOUR + 1800), ("inn-saturday", 8 * HOUR))
    assert optimizer.delivered(file, *found.plan)["jo"]["more-sleep"] == Fraction(35, 4)


def test_without_lengths_named_the_most_of_any_night() -> None:
    document = json.loads((NIGHTS / "eight-hours-is-fine.json").read_text())
    document["wants"][1]["itinerary"]["more"]["duration"] = {}
    file = load(document)
    # Friday's night can take no more than nine and a half hours before the hike, and
    # Saturday's ten. The midpoint of six hours and ten is eight. More time comes first in
    # plan order: the WANT weighs nothing, and breaks the ties.
    assert lengths_of(file) == [
        (("inn-friday", 9 * HOUR + 1800), ("inn-saturday", 10 * HOUR)),
        (("inn-friday", 8 * HOUR), ("inn-saturday", 8 * HOUR)),
        (("inn-friday", 6 * HOUR), ("inn-saturday", 6 * HOUR)),
    ]
    assert ranked(file).lengths == (("inn-friday", 9 * HOUR + 1800), ("inn-saturday", 10 * HOUR))


def test_a_plan_is_set_with_the_options_that_the_want_counts() -> None:
    # A nap whose start the planners choose freely counts on no night, so it does not make up
    # the eight hours that a plan set at them asks for: the night takes them.
    nap = ("nap", any_time("nap"), lasts("nap", "PT3H"))
    inn = (
        "inn",
        within("inn", window(at(21, 0, 14), at(23, 0, 14))),
        lasts_as_chosen("inn", "PT6H", "PT10H"),
    )
    file = nights(inn, nap, ends=15)
    found = ranked(file)
    assert found.lengths == (("inn", 8 * HOUR),)
    assert sleep(file, found) == 10


def test_the_examples_rank_alike() -> None:
    for name in ("eight-hours-is-fine", "the-early-hike"):
        ranked(read(NIGHTS / f"{name}.json"))


# In words and on the page.


def test_it_says_its_stretch_in_words() -> None:
    file = read(NIGHTS / "eight-hours-is-fine.json")
    assert report.record_in_words(file, "more-sleep") == (
        "more sleep each night is a like for Jo: to spend more time in OPTIONs that SATISFY a"
        " bed on each day of the TRIP, from 3:00 pm until 6:00 am the next day by the clocks of"
        " America/Chicago, where 6 h is too little and 8 h is fine"
    )


def test_the_page_is_sent_that_it_is_for_each_day() -> None:
    file = read(NIGHTS / "eight-hours-is-fine.json")
    sent = sent_for(file, checked(file))
    assert holds(sent)
    assert sent["wants"][1]["more_time"] == {
        "of": "bed",
        "fine": 8 * HOUR,
        "too_little": 6 * HOUR,
        "each_day": {
            "from": "15:00",
            "until": "06:00",
            "time_zone": "America/Chicago",
            "first_day": None,
            "last_day": None,
        },
    }
    (shown_wants,) = all_wants([sent])
    assert shown_wants["wants"][1]["holds"] == (
        "Jo would rather spend more time in OPTIONs that SATISFY a bed on each day of the TRIP,"
        " from 3:00 pm until 6:00 am the next day by the clocks of America/Chicago, where 6 h"
        " is too little and 8 h is fine."
    )


# Both rankers, at random.

STRETCHES = [("15:00", "06:00"), ("15:00", "06:00"), ("18:00", "10:00"), ("00:00", "00:00")]


def random_nights(rng: Random) -> File:
    """Beds for Sam, and sometimes Jo, on two or three nights, with a preference for each
    night about the beds.

    A bed starts at a fixed time, in a window or at any time, and takes a fixed length, one
    that the planners choose or one that the world chooses. Most of them SATISFY the bed, and
    most are LOCKed for some of the PERSONs. Sometimes an early hike holds a bed back, the set
    of beds is open, or a limit on the time in bed for the whole TRIP is a must too. The
    preference is for more time or less, or more beds or fewer, with amounts or without,
    from one of four stretches, and sometimes from its first day or up to its last.
    """
    persons = ["sam"] if rng.random() < 0.7 else ["sam", "jo"]
    end = rng.choice([16, 17])
    every_night = list(range(14, end))
    beds = [day for day in every_night if rng.random() < 0.85]
    if rng.random() < 0.3:
        beds.append(rng.choice(every_night))
    names = [f"bed{number}" for number in range(len(beds))]
    facts: list[Any] = []
    for name, day in zip(names, beds, strict=True):
        kind = rng.random()
        if kind < 0.4:
            hour = rng.choice([20, 22, 23, 1])
            facts.append(on(name, day + (hour == 1), hour))
        elif kind < 0.5:
            facts.append(any_time(name))
        else:
            hour = rng.choice([19, 20, 21])
            facts.append(within(name, window(at(hour, 0, day), at(hour + 2, 0, day))))
        length = rng.random()
        if length < 0.3:
            facts.append(lasts(name, rng.choice(["PT6H", "PT8H", "PT9H"])))
        elif length < 0.85:
            shortest, longest = rng.choice(["PT4H", "PT6H"]), rng.choice(["PT8H", "PT10H"])
            facts.append(lasts_as_chosen(name, shortest, longest))
        else:
            facts.append(lasts_between(name, "PT5H", "PT8H"))
        facts.append(cutoff(name, "PT0S"))
        degree = rng.choice([10, 10, 10, 10, 0, None])
        if degree is not None:
            facts.append(satisfies(name, "bed", degree))
    options = [stays(name, "town") for name in names]
    if rng.random() < 0.5:
        options.append(stays("hike", "town"))
        hike = on("hike", rng.choice(every_night[1:]), rng.choice([4, 5, 6, 7]))
        facts += [hike, lasts("hike", "PT3H"), cutoff("hike", "PT0S")]
    if rng.random() < 0.7:
        facts.append(every("bed"))
    decisions: list[Any] = []
    for option in options:
        locked = [person for person in persons if rng.random() < 0.7]
        if locked:
            decisions.append(lock(option["id"], *locked))
    decisions.append({"id": "trip-start", "trip_starts_at": at(12, 0, 14)})
    decisions.append({"id": "trip-end", "trip_ends_at": at(14, 0, end)})
    kinds: list[tuple[str, str, dict[str, Any]]] = [
        ("more", "duration", {"fine": "PT8H", "too_little": "PT6H"}),
        ("more", "duration", {"fine": "PT9H", "too_little": "PT5H"}),
        ("more", "duration", {}),
        ("less", "duration", {"fine": "PT6H", "too_much": "PT10H"}),
        ("more", "times", {"fine": 1, "too_little": 0}),
        ("less", "times", {"fine": 1, "too_much": 2}),
    ]
    key, amount, named = rng.choice(kinds)
    since, until = rng.choice(STRETCHES)
    days: dict[str, str] = {}
    if rng.random() < 0.15:
        days["first_day"] = "2027-05-15"
    if rng.random() < 0.1:
        days["last_day"] = "2027-05-15"
    each = {"from": since, "until": until, "time_zone": "America/Chicago", **days}
    holders = [holding(person, "like") for person in persons if rng.random() < 0.8]
    preference = {
        "id": "sleep",
        "name": "sleep",
        "itinerary": {key: {"of": "bed", amount: named, "each_day": each}},
        "holders": holders or [holding("sam", "like")],
    }
    wants = [does_not_mind("bed", *persons), wanted(preference)]
    if rng.random() < 0.2:
        wants.append(at_most("PT20H", "bed", "sam", id="not-too-much"))
    return load(trip_document(persons, ["town"], options, facts, decisions, wants=wants))


@pytest.mark.parametrize("seed", range(40))
def test_both_rankers_agree_at_random(seed: int) -> None:
    file = random_nights(Random(seed))
    assert compiler.rank(file, 3) == optimizer.rank(file, 3)


def test_the_random_trips_set_lengths_and_rank() -> None:
    found = [optimizer.rank(random_nights(Random(seed)), 3) for seed in range(40)]
    assert sum(each is not None and bool(each.lengths) for each in found) >= 5
    assert any(each is None for each in found)
