"""A limit from below can be for each day: "at least eight hours in bed each night". It names
its stretch, as a limit for each day does, and its days are the dates whose stretch lies
wholly within the TRIP. On each of them, each PERSON for whom it is a must takes part in so
many OPTIONs that start within that day's stretch, or spends so long in them."""

from datetime import date
from itertools import pairwise, permutations, product
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import File, FileError, date_changes, day_of, instant, load, stretch_of
from agloe.reference import best_case, longest_case, worst_case
from tests.stories import (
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
from tests.test_cross_check import possible_world
from tests.test_limits import is_one_conflict
from tests.test_limits_each_day import on, shown, stretch_holding
from tests.test_times_of_day import checked
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

BED = does_not_mind("bed", "sam")
NIGHT = ("15:00", "06:00")


def each_night(
    amount: int | str, *persons: str, stretch: tuple[str, str] = NIGHT, **days: str
) -> Any:
    """A limit from below for each night on OPTIONs that SATISFY a bed, as a must for these
    PERSONs, Sam by default: so many, or with a length of time such as "PT8H", so long."""
    how = "duration" if isinstance(amount, str) else "times"
    each = {"from": stretch[0], "until": stretch[1], "time_zone": "America/Chicago", **days}
    limit = {"at_least": {how: amount, "of": "bed", "each_day": each}}
    holders = [holding(person, 10) for person in persons or ("sam",)]
    return wanted({"id": "sleep", "name": "sleep", "itinerary": limit, "holders": holders})


def nights_document(
    *beds: tuple[str, Any, Any],
    need: int | str = "PT8H",
    ends: int = 17,
    complete: bool = True,
    more: tuple[Any, ...] = (),
    stretch: tuple[str, str] = NIGHT,
) -> dict[str, Any]:
    """Sam's beds in town, each a name, the FACT about when it starts and the FACT about how
    long it takes, or None for none, all LOCKed and each SATISFYING a bed, from noon on
    Friday 14 May until 2 pm on ``ends``, with a limit from below for each night."""
    facts: list[Any] = []
    for name, start, length in beds:
        facts += [cutoff(name, "PT0S"), satisfies(name, "bed")]
        facts += [each for each in (start, length) if each is not None]
    decisions = [
        {"id": "trip-start", "trip_starts_at": at(12, 0, 14)},
        {"id": "trip-end", "trip_ends_at": at(14, 0, ends)},
        *(lock(name, "sam") for name, _, _ in beds),
    ]
    return trip_document(
        ["sam"],
        ["town"],
        [stays(name, "town") for name, _, _ in beds],
        [*facts, *([every("bed")] if complete else [])],
        decisions,
        wants=[BED, each_night(need, stretch=stretch), *more],
    )


def nights(*beds: tuple[str, Any, Any], **more: Any) -> File:
    """The FILE that ``nights_document`` writes."""
    return load(nights_document(*beds, **more))


def bed(name: str, day: int, hour: int, length: str = "PT8H") -> tuple[str, Any, Any]:
    """A bed that starts at a fixed time on a day of May 2027 and takes so long."""
    return (name, on(name, day, hour), lasts(name, length))


THREE_NIGHTS = (bed("friday", 14, 22), bed("saturday", 15, 22), bed("sunday", 16, 22))


@pytest.mark.parametrize(
    "duration,answer", [("PT10H", Answer.UNDETERMINED), ("PT10H1S", Answer.INFEASIBLE)]
)
def test_two_nights_need_room_for_both_in_addition_to_a_day_out(
    duration: str, answer: Answer
) -> None:
    """Fifty hours for two twelve-hour stays, a day out and a sixteen-hour journey."""
    document = nights_document(
        bed("outing", 14, 12, duration),
        bed("ride", 15, 10, "PT16H"),
        need="PT12H",
        ends=16,
        complete=False,
    )
    for fact in document["facts"]:
        if "satisfies" in fact:
            fact["satisfies"]["degree"] = 0
    assert checked(load(document)).answer is answer


# The format.


def test_a_limit_from_below_can_be_for_each_day() -> None:
    file = nights(*THREE_NIGHTS)
    limit = file.wants[1].at_least
    assert limit is not None and limit.stretch is not None
    assert (limit.seconds, limit.of) == (8 * 3600, "bed")
    assert (limit.stretch.starts, limit.stretch.ends) == (15 * 3600, 6 * 3600)


def test_its_days_are_those_wholly_within_the_trip() -> None:
    def days_of(document: dict[str, Any]) -> list[int]:
        file = load(document)
        limit = file.wants[1].at_least
        assert limit is not None and limit.stretch is not None
        return list(file.days_from_below(limit.stretch))

    friday = date(2027, 5, 14).toordinal()
    # Friday's night to Sunday's: Monday's starts after the TRIP ends at 2 pm on Monday.
    assert days_of(nights_document(*THREE_NIGHTS)) == [friday, friday + 1, friday + 2]
    document = nights_document(*THREE_NIGHTS)
    document["wants"][1]["itinerary"]["at_least"]["each_day"]["first_day"] = "2027-05-15"
    assert days_of(document) == [friday + 1, friday + 2]
    # A TRIP that starts at 4 pm on Friday holds Friday's night only in part.
    document = nights_document(*THREE_NIGHTS)
    document["decisions"][0]["trip_starts_at"] = at(16, 0, 14)
    assert days_of(document) == [friday + 1, friday + 2]


def test_a_file_with_one_says_when_the_trip_starts_and_ends() -> None:
    document = nights_document(*THREE_NIGHTS)
    document["decisions"] = [
        each for each in document["decisions"] if each["id"] not in ("trip-start", "trip-end")
    ]
    with pytest.raises(FileError) as refused:
        load(document)
    assert (
        "/wants/1/itinerary/at_least: a limit from below for each day needs to know when the"
        " TRIP starts and ends: no DECISION says so"
    ) in refused.value.problems


# What it asks.


def test_each_night_has_enough() -> None:
    found = checked(nights(*THREE_NIGHTS))
    assert found.answer is Answer.FEASIBLE


def test_a_night_without_enough_rules_out_every_plan() -> None:
    file = nights(bed("friday", 14, 22), bed("saturday", 15, 22, "PT7H"), bed("sunday", 16, 22))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert is_one_conflict(file, found.conflict)
    assert "saturday-length" in found.conflict


def test_a_night_with_nothing_rules_out_every_plan() -> None:
    file = nights(bed("friday", 14, 22), bed("sunday", 16, 22))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert is_one_conflict(file, found.conflict)


def test_two_beds_on_one_night_add_up() -> None:
    file = nights(
        bed("friday", 14, 22),
        bed("nap", 15, 15, "PT3H"),
        bed("saturday", 15, 23, "PT5H"),
        bed("sunday", 16, 22),
    )
    assert checked(file).answer is Answer.FEASIBLE


def test_a_bed_counts_on_the_night_whose_stretch_holds_its_start() -> None:
    # A bed at 1 am on Saturday counts on Friday's night, which runs until 6 am.
    late = nights(bed("friday", 15, 1), bed("saturday", 15, 22), bed("sunday", 16, 22))
    assert checked(late).answer is Answer.FEASIBLE
    # One at 7 am on Saturday starts between Friday's night and Saturday's, on none.
    early = nights(bed("friday", 15, 7), bed("saturday", 15, 22), bed("sunday", 16, 22))
    assert checked(early).answer is Answer.INFEASIBLE


def test_a_bed_counts_with_all_of_its_time() -> None:
    # A bed from 4 am until noon starts on Friday's night and counts all of its eight hours.
    file = nights(bed("friday", 15, 4), bed("saturday", 15, 22), bed("sunday", 16, 22))
    assert checked(file).answer is Answer.FEASIBLE


def test_the_planners_choose_the_night() -> None:
    # One bed starts on Friday night, one on Sunday night, and one whenever the planners
    # choose: it is the Saturday night.
    file = nights(
        bed("friday", 14, 22),
        ("any", any_time("any"), lasts("any", "PT8H")),
        bed("sunday", 16, 22),
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    # It starts as soon as Saturday's night does.
    assert dict(shown(found))["any"] == "15 15:00"


def test_the_planners_choose_a_window_on_the_night_that_needs_it() -> None:
    windows = within(
        "either",
        window(at(22, 0, 14), at(23, 0, 14)),
        window(at(22, 0, 15), at(23, 0, 15)),
    )
    file = nights(bed("friday", 14, 22), ("either", windows, lasts("either", "PT8H")), ends=16)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert dict(shown(found))["either"] == "15 22:00"


def test_the_lengths_the_planners_choose_add_up_on_each_night() -> None:
    chosen = (
        ("friday", on("friday", 14, 22), lasts_as_chosen("friday", "PT6H", "PT10H")),
        ("saturday", on("saturday", 15, 22), lasts_as_chosen("saturday", "PT6H", "PT10H")),
    )
    found = checked(nights(*chosen, ends=16))
    assert found.answer is Answer.FEASIBLE
    lengths = {
        step.option: step.end - step.start
        for step in found.itinerary
        if step.option is not None and step.end is not None
    }
    assert lengths == {"friday": 8 * 3600, "saturday": 8 * 3600}


def test_a_nap_and_a_night_take_the_least_lengths_in_the_files_order() -> None:
    chosen = (
        ("nap", on("nap", 14, 16), lasts_as_chosen("nap", "PT1H", "PT3H")),
        ("night", on("night", 14, 23), lasts_as_chosen("night", "PT4H", "PT10H")),
    )
    found = checked(nights(*chosen, ends=15))
    lengths = {
        step.option: step.end - step.start
        for step in found.itinerary
        if step.option is not None and step.end is not None
    }
    # The nap comes first in the FILE, so it is as short as it can be, and the night makes up
    # the rest.
    assert lengths == {"nap": 3600, "night": 7 * 3600}


def test_an_early_start_cuts_a_night_short() -> None:
    chosen = (
        ("friday", on("friday", 14, 23), lasts_as_chosen("friday", "PT6H", "PT10H")),
        ("train", on("train", 15, 6), lasts("train", "PT1H")),
    )
    document = nights_document(*chosen, ends=15)
    # The train is no bed.
    (said,) = [fact for fact in document["facts"] if fact["id"] == "train-gives-bed"]
    said["satisfies"]["degree"] = 0
    found = checked(load(document))
    assert found.answer is Answer.INFEASIBLE


def test_times_count_on_each_night() -> None:
    assert checked(nights(*THREE_NIGHTS, need=1)).answer is Answer.FEASIBLE
    two = nights(*THREE_NIGHTS, bed("nap", 15, 16, "PT1H"), need=2)
    assert checked(two).answer is Answer.INFEASIBLE


# OPTIONs outside the FILE.


def test_another_option_makes_up_a_night() -> None:
    file = nights(bed("friday", 14, 22), bed("sunday", 16, 22), complete=False)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED


def test_another_option_puts_nobody_over_a_limit_on_the_times(*_: Any) -> None:
    two = at_most(2, "bed", "sam", id="two-beds")
    file = nights(bed("friday", 14, 22), complete=False, more=(two,), need=1)
    # Saturday and Sunday lack one each: with Friday's that is three beds.
    assert checked(file).answer is Answer.INFEASIBLE
    three = at_most(3, "bed", "sam", id="three-beds")
    assert checked(nights(bed("friday", 14, 22), complete=False, more=(three,), need=1)).answer is (
        Answer.UNDETERMINED
    )


def test_another_option_puts_nobody_over_a_limit_on_the_time_spent() -> None:
    # Friday's bed takes six hours. Two more are found for Friday and eight for Saturday:
    # sixteen hours in all, no more than twenty. With Saturday's bed it is sixteen too, and
    # more than fifteen.
    twenty = at_most("PT20H", "bed", "sam", id="twenty-hours")
    file = nights(bed("friday", 14, 22, "PT6H"), complete=False, more=(twenty,), ends=16)
    assert checked(file).answer is Answer.UNDETERMINED
    short = nights(
        bed("friday", 14, 22, "PT6H"),
        bed("saturday", 15, 22),
        complete=False,
        more=(twenty,),
        ends=16,
    )
    assert checked(short).answer is Answer.UNDETERMINED
    fifteen = at_most("PT15H", "bed", "sam", id="fifteen-hours")
    over = nights(
        bed("friday", 14, 22, "PT6H"),
        bed("saturday", 15, 22),
        complete=False,
        more=(fifteen,),
        ends=16,
    )
    assert checked(over).answer is Answer.INFEASIBLE


# In words.


def test_a_limit_from_below_for_each_day_in_words() -> None:
    file = nights(*THREE_NIGHTS)
    said = report.as_text(file, checked(file))
    assert (
        "  sleep: sleep is a must for sam: to take part in at least 8 h of OPTIONs that SATISFY"
        " bed on each day of the TRIP, from 3:00 pm until 6:00 am the next day by the clocks of"
        " America/Chicago"
    ) in said


def test_the_page_is_sent_that_a_limit_from_below_is_for_each_day() -> None:
    file = nights(*THREE_NIGHTS)
    sent = sent_for(file, checked(file))
    assert holds(sent)
    assert sent["wants"][1]["at_least"] == {
        "times": None,
        "duration": 8 * 3600,
        "of": "bed",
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
        "sam must take part in at least 8 h of OPTIONs that SATISFY bed on each day of the"
        " TRIP, from 3:00 pm until 6:00 am the next day by the clocks of America/Chicago."
    )


# Both checkers, at random.

STRETCHES = [NIGHT, NIGHT, ("18:00", "10:00"), ("00:00", "00:00"), ("21:00", "07:00")]


def random_nights(rng: Random) -> File:
    """Sam's beds on two or three nights, with a limit from below for each night.

    Most nights have a bed, and some a second one. A bed starts at a fixed time, in one or two
    windows, at any time, or at a time that nobody stated, and takes a fixed length, one that
    the planners choose, one the world chooses or one that nobody stated. Most of them SATISFY
    the bed, and most are LOCKed. Sometimes an early hike holds a bed back, the set of beds is
    open, and a limit on the beds or their time for the whole TRIP, or a limit for each day,
    is a must too. The limit asks for one or two beds, or seven, eight or twelve hours, from
    one of five stretches, and sometimes from its first day or up to its last.
    """
    end = rng.choice([16, 17])
    every_night = list(range(14, end))
    nights_of = [day for day in every_night if rng.random() < 0.85]
    if rng.random() < 0.3:
        nights_of.append(rng.choice(every_night))
    names = [f"bed{number}" for number in range(len(nights_of))]
    facts: list[Any] = []
    for name, day in zip(names, nights_of, strict=True):
        kind = rng.random()
        if kind < 0.35:
            hour = rng.choice([20, 22, 23, 1])
            facts.append(on(name, day + (hour == 1), hour))
        elif kind < 0.55:
            facts.append(any_time(name))
        elif kind >= 0.6:
            windows: list[Any] = []
            for _ in range(rng.choice([1, 1, 2])):
                when = rng.choice([day, day, day, *every_night])
                hour = rng.choice([19, 21, 23])
                later = when + (hour + 3 >= 24)
                windows.append(window(at(hour, 0, when), at((hour + 3) % 24, 0, later)))
            facts.append(within(name, *windows))
        length = rng.random()
        if length < 0.3:
            facts.append(lasts(name, rng.choice(["PT6H", "PT8H", "PT9H"])))
        elif length < 0.75:
            shortest, longest = rng.choice(["PT4H", "PT6H"]), rng.choice(["PT8H", "PT10H"])
            facts.append(lasts_as_chosen(name, shortest, longest))
        elif length < 0.9:
            shortest, longest = rng.choice(["PT5H", "PT7H"]), rng.choice(["PT8H", "PT9H"])
            facts.append(lasts_between(name, shortest, longest))
        facts.append(cutoff(name, "PT0S"))
        degree = rng.choice([10, 10, 10, 10, 0, None])
        if degree is not None:
            facts.append(satisfies(name, "bed", degree))
    options = [stays(name, "town") for name in names]
    if rng.random() < 0.4:
        options.append(stays("hike", "town"))
        hike = on("hike", rng.choice(every_night[1:]), rng.choice([5, 6, 7]))
        facts += [hike, lasts("hike", "PT3H"), cutoff("hike", "PT0S")]
    if rng.random() < 0.7:
        facts.append(every("bed"))
    decisions = [lock(option["id"], "sam") for option in options if rng.random() < 0.8]
    decisions.append({"id": "trip-start", "trip_starts_at": at(12, 0, 14)})
    decisions.append({"id": "trip-end", "trip_ends_at": at(14, 0, end)})
    days: dict[str, str] = {}
    if rng.random() < 0.15:
        days["first_day"] = "2027-05-15"
    if rng.random() < 0.15:
        days["last_day"] = "2027-05-15"
    amount = rng.choice([1, 1, 2, "PT7H", "PT8H", "PT8H", "PT12H"])
    wants = [BED, each_night(amount, stretch=rng.choice(STRETCHES), **days)]
    if rng.random() < 0.25:
        most = rng.choice([2, 3, "PT16H", "PT20H"])
        wants.append(at_most(most, "bed", "sam", id="not-too-much"))
    if rng.random() < 0.15:
        wants.append(at_most(1, "bed", "sam", id="one-a-day", each_day=True))
    return load(trip_document(["sam"], ["town"], options, facts, decisions, wants=wants))


def works_by_trying_every_night(file: File, ends: int) -> bool:
    """Whether Sam can take every bed he is LOCKed into, within the TRIP, with enough on each
    night, by trying every order of the beds and every night for each.

    This is for a FILE of ``nights_document`` with a fixed start or a start at any time for
    each bed, and a TRIP that ends at 2 pm on ``ends``. It knows nothing of the rule for
    start times. For each bed at any time it tries every piece of the TRIP, cut where a date
    changes and where the stretch of a night starts and ends. In each piece a bed starts as
    early as the bed before it allows.
    """
    limit = next(want.at_least for want in file.wants if want.at_least is not None)
    each = limit.stretch
    assert each is not None
    nights = file.days_from_below(each)
    terms = worst_case(file).terms
    fixed = [terms[option.id].fixed_start for option in file.options]
    lengths = [terms[option.id].shortest for option in file.options]
    first, last = instant(at(12, 0, 14)), instant(at(14, 0, ends))
    changes = set(date_changes(each.zone, first + 1, last))
    for day in range(day_of(first, each.zone) - 1, day_of(last, each.zone) + 1):
        changes.update(mark for mark in stretch_of(each, day) if first < mark < last)
    pieces = list(pairwise([first, *sorted(changes), last]))
    free = [index for index, moment in enumerate(fixed) if moment is None]
    for order in permutations(range(len(fixed))):
        for chosen in product(pieces, repeat=len(free)):
            held = dict(zip(free, chosen, strict=True))
            clock = first
            starts: dict[int, int] = {}
            for index in order:
                at_fixed = fixed[index]
                if at_fixed is not None:
                    start = at_fixed
                    if start < clock:
                        break
                else:
                    opens, closes = held[index]
                    start = max(clock, opens)
                    if start >= closes:
                        break
                starts[index] = start
                clock = start + lengths[index]
                if clock > last:
                    break
            else:
                had = dict.fromkeys(nights, 0)
                for index, start in starts.items():
                    night = stretch_holding(each, start)
                    if night in had:
                        had[night] += 1 if limit.seconds is None else lengths[index]
                need = limit.times if limit.seconds is None else limit.seconds
                if all(amount >= (need or 0) for amount in had.values()):
                    return True
    return False


def test_the_search_finds_the_nights_whenever_trying_every_night_does() -> None:
    rng = Random(20261209)
    feasible = 0
    for _ in range(120):
        beds: list[tuple[str, Any, Any]] = []
        free = 0
        for number in range(rng.choice([2, 3, 3, 4])):
            name = f"bed-{number}"
            length = rng.choice(["PT3H", "PT5H", "PT8H"])
            if free < 2 and rng.random() < 0.4:
                free += 1
                beds.append((name, any_time(name), lasts(name, length)))
            else:
                day, hour = rng.choice([(14, 22), (15, 1), (15, 5), (15, 16), (15, 22), (16, 2)])
                beds.append(bed(name, day, hour, length))
        ends = rng.choice([16, 17])
        need = rng.choice([1, 2, "PT6H", "PT8H", "PT10H"])
        file = nights(*beds, need=need, ends=ends, stretch=rng.choice(STRETCHES))
        found = checked(file)
        works = works_by_trying_every_night(file, ends)
        assert (found.answer is Answer.FEASIBLE) == works
        feasible += works
    assert 15 < feasible < 105


@pytest.mark.parametrize("seed", range(40))
def test_both_checkers_agree_at_random(seed: int) -> None:
    rng = Random(seed)
    file = random_nights(rng)
    assert compiler.check(file) == answers.check(file)
    for world in (worst_case(file), longest_case(file), best_case(file), possible_world(rng, file)):
        first = reference.first_shown(file, world)
        assert compiler.shown(file, world) == first
        assert compiler.works(file, world) is (first is not None)


def test_the_random_trips_give_every_answer() -> None:
    answered = {answers.check(random_nights(Random(seed))).answer for seed in range(40)}
    assert answered == {Answer.FEASIBLE, Answer.INFEASIBLE, Answer.UNDETERMINED}
