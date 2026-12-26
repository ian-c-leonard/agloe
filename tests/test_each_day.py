"""A WANT for each day: its days, the day on which each OPTION counts, and what a plan delivers
of it, as "What a FILE holds" and "What a plan delivers" say."""

import json
from datetime import date
from fractions import Fraction
from random import Random
from typing import Any

import pytest

from agloe import compiler, optimizer_report
from agloe.file import FileError, instant, load, moment_on, read
from agloe.optimizer import (
    Gain,
    Question,
    Unknown,
    Without,
    could_gain,
    days_without,
    delivered,
    questions,
    rank,
)
from agloe.optimizer_report import _days  # pyright: ignore[reportPrivateUsage]
from agloe.weights import to_the_millionth
from tests.stories import (
    EXAMPLES,
    any_time,
    at,
    chooses,
    cutoff,
    every,
    lasts,
    must,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip_document,
    window,
    within,
)

NIGHTS = EXAMPLES / "a-bed-each-night"
FRIDAY, SATURDAY, SUNDAY = (date(2027, 5, day).toordinal() for day in (14, 15, 16))
# Jo's plan: the inn on Friday, the night boat on Saturday and the cottage on Sunday.
ALL_THREE = (("jo",), ("jo",), ("jo",))


def each_day(
    want: dict[str, Any], starts: str = "15:00", until: str = "06:00", zone: str = "America/Chicago"
) -> dict[str, Any]:
    """The WANT as one for each day, with this stretch of each day."""
    return {**want, "each_day": {"from": starts, "until": until, "time_zone": zone}}


def weekend(
    options: list[dict[str, Any]],
    facts: list[dict[str, Any]],
    wants: list[dict[str, Any]],
    *decisions: dict[str, Any],
    starts: str = at(12, day=14),
    ends: str = at(14, day=17),
) -> dict[str, Any]:
    """Jo's long weekend in town, from noon on Friday until 2:00 pm on Monday, as JSON."""
    times = [
        {"id": "trip-start", "trip_starts_at": starts},
        {"id": "trip-end", "trip_ends_at": ends},
    ]
    return trip_document(["jo"], ["town"], options, facts, [*times, *decisions], wants=wants)


def bed(**stretch: str) -> dict[str, Any]:
    """A bed each night, which Jo likes, with a stretch from 3:00 pm until 6:00 am."""
    return each_day(must("bed", likes=("jo",)), **stretch)


def test_the_days_of_a_want_are_those_whose_stretch_lies_within_the_trip() -> None:
    """Jo's weekend has three nights: Friday, Saturday and Sunday. Monday's stretch starts at
    3:00 pm, after the TRIP ends."""
    days = read(NIGHTS / "three-nights.json").days("bed")
    assert (days.first, days.count) == (FRIDAY, 3)
    assert days.on == {"inn-friday": FRIDAY, "night-boat": SATURDAY, "cottage-sunday": SUNDAY}

    def count(want: dict[str, Any], **times: str) -> tuple[int, int]:
        found = load(weekend([], [], [want], **times)).days("bed")
        return found.first, found.count

    # Where the TRIP starts at 4:00 pm on Friday, Friday's stretch is not within it.
    assert count(bed(), starts=at(16, day=14)) == (SATURDAY, 2)
    # Where it ends at 5:00 am on Monday, Sunday's stretch ends after it does.
    assert count(bed(), ends=at(5, day=17)) == (FRIDAY, 2)
    # A stretch from midnight until midnight is a whole day.
    assert count(bed(starts="00:00", until="00:00")) == (SATURDAY, 2)
    # A stretch that ends later on the clock than it starts ends on the same day.
    assert count(bed(starts="17:00", until="22:00")) == (FRIDAY, 3)
    # A TRIP shorter than one stretch has none of its days.
    assert count(bed(), ends=at(20, day=14))[1] == 0
    # The days follow the clocks of the WANT's time zone: 3:00 pm in Tokyo is 1:00 am in
    # Chicago, so Friday's stretch there starts before the TRIP does.
    tokyo = bed(zone="Asia/Tokyo")
    assert count(tokyo) == (SATURDAY, 2)


def test_a_want_can_name_its_first_and_its_last_day() -> None:
    """Its days are then only those from the first and up to the last, of those of the TRIP."""

    def count(**named: str) -> tuple[int, int]:
        want = bed()
        want["each_day"] |= named
        found = load(weekend([], [], [want])).days("bed")
        return found.first, found.count

    assert count(first_day="2027-05-15") == (SATURDAY, 2)
    assert count(last_day="2027-05-15") == (FRIDAY, 2)
    assert count(first_day="2027-05-15", last_day="2027-05-15") == (SATURDAY, 1)
    # A day that the TRIP does not hold is none of its days.
    assert count(first_day="2027-05-10", last_day="2027-05-20") == (FRIDAY, 3)
    assert count(first_day="2027-05-20")[1] == 0
    # An OPTION counts only on a day of the WANT: the cottage counts on Sunday.
    days = read(NIGHTS / "the-first-two-nights.json").days("bed")
    assert (days.first, days.count) == (FRIDAY, 2)
    assert days.on == {"inn-friday": FRIDAY, "night-boat": SATURDAY}


def test_named_days_are_real_dates_in_their_order() -> None:
    want = bed()
    want["each_day"] |= {"first_day": "2027-02-30"}
    assert refused(weekend([], [], [want])) == (
        "/wants/0/each_day/first_day: 2027-02-30 is not a real date",
    )
    want["each_day"] |= {"first_day": "2027-05-16", "last_day": "2027-05-15"}
    assert refused(weekend([], [], [want])) == (
        "/wants/0/each_day: the last day is before the first day",
    )


def test_a_time_that_the_clocks_skip_is_read_with_the_offset_from_before_the_skip() -> None:
    """In Chicago the clocks skip from 2:00 am to 3:00 am on 14 March 2027, and show 1:00 am
    to 2:00 am twice on 7 November."""
    skipped = date(2027, 3, 14).toordinal()
    assert moment_on(skipped, 2 * 3600 + 1800, "America/Chicago") == instant(
        "2027-03-14T03:30:00-05:00[America/Chicago]"
    )
    twice = date(2027, 11, 7).toordinal()
    assert moment_on(twice, 3600 + 1800, "America/Chicago") == instant(
        "2027-11-07T01:30:00-05:00[America/Chicago]"
    )


def test_an_option_counts_on_the_day_whose_stretch_holds_every_start_it_can_take() -> None:
    names = [
        "fixed",
        "evening",
        "into-the-morning",
        "after-midnight",
        "ends-by",
        "ends-too-late",
        "two-days",
        "nobody-knows",
        "any-time",
        "on-monday",
    ]
    facts = [
        starts_at("fixed", 22) | {"starts_at": at(22, day=15)},
        within("evening", window(at(15, day=14), at(23, day=14))),
        within("into-the-morning", window(at(15, day=14), at(7, day=15))),
        within("after-midnight", window(at(1, day=15), at(5, day=15))),
        within("ends-by", window(at(16, day=15), ends_by=at(23, day=15))),
        lasts("ends-by", "PT2H"),
        within("ends-too-late", window(at(16, day=15), ends_by=at(8, day=16))),
        lasts("ends-too-late", "PT1H"),
        within(
            "two-days",
            window(at(16, day=14), at(17, day=14)),
            window(at(16, day=15), at(17, day=15)),
        ),
        any_time("any-time"),
        starts_at("on-monday", 15) | {"starts_at": at(15, day=17)},
    ]
    file = load(weekend([stays(name, "town") for name in names], facts, [bed()]))
    assert file.days("bed").on == {
        "fixed": SATURDAY,
        "evening": FRIDAY,
        "after-midnight": FRIDAY,
        "ends-by": SATURDAY,
    }


def test_a_plan_delivers_the_mean_over_the_days() -> None:
    """Two nights of three with a bed deliver 20/3. With cabins on the boat at 7, the plan
    delivers 9."""
    nights = read(NIGHTS / "three-nights.json")
    assert delivered(nights, ALL_THREE)["jo"]["bed"] == Fraction(20, 3)
    assert delivered(nights, (("jo",), (), ()))["jo"]["bed"] == Fraction(10, 3)
    cabins = read(NIGHTS / "the-boat-has-cabins.json")
    assert delivered(cabins, ALL_THREE)["jo"]["bed"] == 9
    # Nobody has said whether the boat has a bed, so the plan counts nothing for it, and it
    # could gain a third of the WANT's weight.
    assert could_gain(nights, ALL_THREE) == (
        Gain("jo", "bed", ("night-boat",), True, Fraction(100, 3)),
    )
    assert could_gain(cabins, ALL_THREE) == ()


def test_the_report_names_the_days_on_which_a_plan_delivers_nothing_of_a_like() -> None:
    """Nobody has said whether the boat has a bed, so Saturday is a night without one. With
    cabins on the boat, no night is. A plan with the inn alone leaves Saturday and Sunday
    without, and the dislike of an early start has no days without."""
    nights = read(NIGHTS / "three-nights.json")
    # Jo ranks only the bed, so each night is a third of its weight of 100.
    third = Fraction(100, 3)
    assert days_without(nights, ALL_THREE) == (Without("jo", "bed", (SATURDAY,), third),)
    both = Without("jo", "bed", (SATURDAY, SUNDAY), 2 * third)
    assert days_without(nights, (("jo",), (), ())) == (both,)
    assert days_without(read(NIGHTS / "the-boat-has-cabins.json"), ALL_THREE) == ()
    # The boat stated at 0 leaves Saturday without, as a boat nobody has said about does.
    document = json.loads((NIGHTS / "three-nights.json").read_text())
    document["facts"].append(satisfies("night-boat", "bed", 0))
    stated = load(document)
    assert days_without(stated, ALL_THREE) == (Without("jo", "bed", (SATURDAY,), third),)
    early = each_day(must("early", dislikes=("jo",)), starts="05:00", until="09:00")
    assert days_without(load(weekend([], [], [early])), ()) == ()
    ranked = rank(nights)
    assert ranked is not None
    shape = optimizer_report.as_json(nights, ranked)["first"]
    assert isinstance(shape, dict)
    assert shape["days_without"] == [
        {"person": "jo", "want": "bed", "days": ["2027-05-15"], "rise": "100/3"}
    ]


def test_nothing_is_asked_about_days_on_which_the_file_lists_all_that_could_deliver() -> None:
    """Jo chose the inn and the jazz, and the FILE states every OPTION that SATISFIES a bed each
    night. So Saturday and Sunday are nights without a bed for sure: nothing that nobody has
    said could give Jo one, the SCORE could rise by nothing, and the report asks nothing about
    them. Where the FILE says the same for "three nights", the boat gives no bed for sure."""
    jazz = read(NIGHTS / "jo-chose-the-jazz.json")
    ranked = rank(jazz)
    assert ranked is not None and ranked.who == (("jo",), (), (), ("jo",))
    assert days_without(jazz, ranked.who) == (
        Without("jo", "bed", (SATURDAY, SUNDAY), Fraction(0)),
    )
    assert questions(jazz, ranked) == ()
    lines = optimizer_report.as_text(jazz, ranked).split("\n")
    assert not any(line.startswith("The question that could change") for line in lines)
    assert (
        "  Jo, a bed each night, none for sure, since the FILE lists all that can deliver it:"
        " Saturday 15 May 2027 and Sunday 16 May 2027"
    ) in lines
    shape = optimizer_report.as_json(jazz, ranked)["first"]
    assert isinstance(shape, dict)
    assert shape["days_without"] == [
        {"person": "jo", "want": "bed", "days": ["2027-05-15", "2027-05-16"], "rise": "0"}
    ]
    assert shape["questions"] == []

    document = json.loads((NIGHTS / "three-nights.json").read_text())
    document["facts"].append(every("bed"))
    closed = load(document)
    assert days_without(closed, ALL_THREE) == (Without("jo", "bed", (SATURDAY,), Fraction(0)),)
    closed_ranked = rank(closed)
    assert closed_ranked is not None
    assert questions(closed, closed_ranked) == ()


def test_the_question_that_could_change_a_score_the_most_comes_first() -> None:
    """Jo also likes dinner each day, from 5:00 pm until 10:00 pm, as much as a bed: half the
    weight each. Nothing gives Jo dinner on any of the three days, which could add 50. A bed
    on Saturday could add a third of 50: nobody has said whether the boat has one, and that
    question, about a FACT, comes before the one about the night without."""
    document = json.loads((NIGHTS / "three-nights.json").read_text())
    dinner = each_day(must("dinner", likes=("jo",)), starts="17:00", until="22:00")
    document["wants"].append(dinner)
    document["decisions"] = [
        {**each, "ranking": [["bed", "dinner"]]} if each["id"] == "jo-ranks" else each
        for each in document["decisions"]
    ]
    file = load(document)
    ranked = rank(file)
    assert ranked is not None and ranked.who == ALL_THREE
    sixth = Fraction(50, 3)
    # The best SCORE could rise by as much, to the millionth.
    boat = Unknown("night-boat", "bed", 10, to_the_millionth(sixth))
    assert ranked.unknowns == (boat,)
    assert questions(file, ranked) == (
        Question(
            "jo", Fraction(50), Without("jo", "dinner", (FRIDAY, SATURDAY, SUNDAY), Fraction(50))
        ),
        Question(None, boat.rise, boat),
        Question("jo", sixth, Without("jo", "bed", (SATURDAY,), sixth)),
    )
    text = optimizer_report.as_text(file, ranked)
    assert text.split("\n")[2] == (
        "The question that could change a SCORE the most: what could deliver dinner to Jo on"
        " Friday 14 May 2027 to Sunday 16 May 2027. Jo's SCORE could rise by up to 50."
    )
    assert (
        text.index("The question that could change")
        < text.index("  Ranked second:")
        < text.index("SCOREs under the middle weights")
    )
    shape = optimizer_report.as_json(file, ranked)["first"]
    assert isinstance(shape, dict)
    assert shape["questions"][:2] == [
        {
            "kind": "days",
            "person": "jo",
            "change": "50",
            "want": "dinner",
            "days": ["2027-05-14", "2027-05-15", "2027-05-16"],
        },
        {
            "kind": "satisfies",
            "change": "16666667/1000000",
            "option": "night-boat",
            "want": "bed",
            "degree": 10,
        },
    ]
    # Where Jo could rather have another plan, that question comes first.
    jazz = read(NIGHTS / "jazz-on-saturday.json")
    rival = rank(jazz)
    assert rival is not None
    assert questions(jazz, rival) == (Question("jo", Fraction(65, 3), None),)


def test_in_words_three_days_or_more_one_after_another_are_named_by_the_first_and_last() -> None:
    days = [date(2027, 4, day).toordinal() for day in (2, 3, 4, 5, 7, 9, 10)]
    assert _days(days) == (
        "Friday 2 April 2027 to Monday 5 April 2027, Wednesday 7 April 2027, Friday 9 April 2027"
        " and Saturday 10 April 2027"
    )
    assert _days(days[:1]) == "Friday 2 April 2027"


def test_a_dislike_for_each_day_counts_what_the_plan_keeps_clear_of_each_day() -> None:
    """Jo dislikes an early start: anything from 5:00 am until 9:00 am. The early walk on
    Saturday is one, and nobody has said whether Sunday's early swim is."""
    facts = [
        starts_at("walk", 6) | {"starts_at": at(6, day=15)},
        starts_at("swim", 7) | {"starts_at": at(7, day=16)},
        starts_at("brunch", 11) | {"starts_at": at(11, day=16)},
        satisfies("walk", "early", 10),
        satisfies("brunch", "early", 0),
    ]
    for name in ("walk", "swim", "brunch"):
        facts += [lasts(name, "PT1H"), cutoff(name, "PT0S")]
    early = each_day(must("early", dislikes=("jo",)), starts="05:00", until="09:00")
    file = load(
        weekend([stays(name, "town") for name in ("walk", "swim", "brunch")], facts, [early])
    )
    # Saturday, Sunday and Monday each have a morning within the TRIP.
    assert file.days("early").count == 3
    assert delivered(file, ((), (), ()))["jo"]["early"] == 0
    assert delivered(file, (("jo",), (), ()))["jo"]["early"] == Fraction(10, 3)
    # Where nobody has said, the plan counts the swim as early: what it is sure to keep clear of.
    assert delivered(file, ((), ("jo",), ()))["jo"]["early"] == Fraction(10, 3)
    assert delivered(file, ((), (), ("jo",)))["jo"]["early"] == 0
    assert could_gain(file, ((), ("jo",), ())) == (
        Gain("jo", "early", ("swim",), False, Fraction(100, 3)),
    )


def test_a_want_for_each_day_with_no_day_in_the_trip_asks_nothing() -> None:
    file = load(weekend([stays("inn", "town")], [], [bed()], ends=at(20, day=14)))
    assert delivered(file, ((),))["jo"]["bed"] == 10
    dislike = each_day(must("bed", dislikes=("jo",)))
    file = load(weekend([stays("inn", "town")], [], [dislike], ends=at(20, day=14)))
    assert delivered(file, ((),))["jo"]["bed"] == 0


def refused(document: dict[str, Any]) -> tuple[str, ...]:
    with pytest.raises(FileError) as found:
        load(document)
    return found.value.problems


def test_a_want_for_each_day_is_a_like_a_dislike_or_at_0_and_needs_the_times_of_the_trip() -> None:
    assert load(weekend([], [], [each_day(must("bed", indifferent=("jo",)))]))
    (said,) = refused(weekend([], [], [each_day(must("bed", "jo"))]))
    assert said == "/wants/0/holders/0/degree: 10 is not one of ['like', 0, 'dislike']"
    (said,) = refused(weekend([], [], [each_day(must("bed", never=("jo",)))]))
    assert said == "/wants/0/holders/0/degree: -10 is not one of ['like', 0, 'dislike']"
    ending = {**bed(), "itinerary": {"ends_at": "town"}}
    (said,) = refused(weekend([], [], [ending]))
    assert said == (
        "/wants/0: a WANT for each day is one that an OPTION can deliver: it asks nothing of the"
        " whole ITINERARY"
    )
    (said,) = refused(weekend([], [], [bed(zone="Mars/Base")]))
    assert said == "/wants/0: Mars/Base is not a time zone in the time-zone database"
    (said,) = refused(weekend([], [], [bed(starts="24:00")]))
    assert said == "/wants/0/each_day/from: '24:00' is not written like 15:00"
    document = weekend([], [], [bed()])
    document["decisions"] = [document["decisions"][1]]
    assert refused(document) == (
        "/wants/0: a WANT for each day needs to know when the TRIP starts: no DECISION says so",
    )
    document["decisions"] = []
    assert refused(document) == (
        "/wants/0: a WANT for each day needs to know when the TRIP starts and ends: no"
        " DECISION says so",
    )


def test_a_choice_records_what_a_plan_delivered_of_a_want_for_each_day_as_a_fraction() -> None:
    wants = [bed(), must("jazz", likes=("jo",))]
    options = [stays("inn", "town"), stays("club", "town")]

    def choice(bed: object, jazz: object = 10) -> dict[str, Any]:
        made = chooses("jo", (["club"], {}), (["inn"], {}))
        made["chose"]["delivers"] = [{"want": "bed", "degree": bed}]
        made["over"]["delivers"] = [{"want": "jazz", "degree": jazz}]
        return made

    file = load(weekend(options, [], wants, choice("10/3")))
    assert file.choices[0].chose.degree("bed") == Fraction(10, 3)
    (said,) = refused(weekend(options, [], wants, choice("31/3")))
    assert said == "/decisions/2/chose: 31/3 is more than 10"
    (said,) = refused(weekend(options, [], wants, choice(9, "1/2")))
    assert said == (
        "/decisions/2/over: what a plan delivers of jazz is a whole number: it is no WANT for"
        " each day and no WANT to spend less"
    )
    (said,) = refused(weekend(options, [], wants, choice("ten")))
    assert "/decisions/2" in said


def random_weekend(rng: Random) -> dict[str, Any]:
    """A weekend at random, for one or two PERSONs, with stays and things to do at fixed
    times or in windows, a bed each night that some like and early starts that some
    dislike, as well as the FACTs say or unknown, and some rankings."""
    persons = rng.choice([["jo"], ["jo"], ["jo", "sam"]])
    names = [f"o{number}" for number in range(rng.choice([3, 4, 5]))]
    facts: list[dict[str, Any]] = []
    for name in names:
        day = rng.choice([14, 15, 16])
        hour = rng.choice([6, 8, 18, 21, 22])
        if rng.random() < 0.5:
            facts.append(starts_at(name, hour) | {"starts_at": at(hour, day=day)})
        else:
            facts.append(within(name, window(at(hour, day=day), at(hour + 1, day=day))))
        facts += [lasts(name, rng.choice(["PT1H", "PT3H", "PT9H"])), cutoff(name, "PT0S")]
        for want in ("bed", "early"):
            if rng.random() < 0.8:
                facts.append(satisfies(name, want, rng.choice([0, 0, 5, 8, 10])))
    wants: list[dict[str, Any]] = []
    for want, kind, stretch in (
        ("bed", "likes", ("15:00", "06:00")),
        ("early", "dislikes", ("05:00", "09:00")),
    ):
        holders = [person for person in persons if rng.random() < 0.85]
        others = [person for person in persons if person not in holders]
        held = must(want, **{kind: holders}, indifferent=others) if holders or others else None
        if held is not None and held["holders"]:
            wants.append(each_day(held, starts=stretch[0], until=stretch[1]))
    wants.append(must("fun", likes=persons))
    facts += [satisfies(name, "fun", rng.choice([0, 4, 9])) for name in names]
    decisions: list[dict[str, Any]] = []
    for person in persons:
        held = [
            want["id"]
            for want in wants
            if any(each["person"] == person and each["degree"] != 0 for each in want["holders"])
        ]
        if held and rng.random() < 0.7:
            decisions.append(ranks(person, *rng.sample(held, rng.randrange(1, len(held) + 1))))
    times = [
        {"id": "trip-start", "trip_starts_at": at(12, day=14)},
        {"id": "trip-end", "trip_ends_at": at(14, day=17)},
    ]
    return trip_document(
        persons,
        ["town"],
        [stays(name, "town") for name in names],
        facts,
        [*times, *decisions],
        wants=wants,
    )


def test_the_solver_ranks_wants_that_name_their_days_as_the_reference_does() -> None:
    """On random weekends whose WANTs for each day name some of their days, the OPTIMIZER with
    the solver ranks the plans as the OPTIMIZER does by trying every plan."""
    rng, days = Random(2026120700), Random(2026120701)
    for _ in range(30):
        document = random_weekend(rng)
        for want in document["wants"]:
            if "each_day" in want:
                for end in ("first_day", "last_day"):
                    if days.random() < 0.5:
                        want["each_day"][end] = (
                            f"2027-05-{days.choice([14, 15, 16]) + (end == 'last_day')}"
                        )
                stretch = want["each_day"]
                if stretch.get("first_day", "") > stretch.get("last_day", "9"):
                    del stretch["last_day"]
        file = load(document)
        assert compiler.rank(file, 3) == rank(file, 3)


def test_the_solver_ranks_wants_for_each_day_as_the_reference_does() -> None:
    """On random weekends, the OPTIMIZER with the solver ranks the plans as the OPTIMIZER
    does by trying every plan, where likes and dislikes count each day."""
    rng = Random(2026120404)
    shown = split = 0
    for _ in range(60):
        file = load(random_weekend(rng))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None:
            continue
        shown += 1
        gives = delivered(file, expected.who)
        split += any(
            isinstance(each, Fraction) and each.denominator > 1
            for theirs in gives.values()
            for each in theirs.values()
        )
    # Some plan works on every weekend, and on many the plan shown first delivers part of a
    # WANT for each day.
    assert shown == 60
    assert split > 20
