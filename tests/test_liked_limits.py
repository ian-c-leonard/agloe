"""A limit that a PERSON likes: the OPTIMIZER counts it where a plan keeps it."""

import json
from dataclasses import replace
from random import Random
from typing import Any, cast

from agloe import compiler, optimizer_report
from agloe.file import AtMost, EachDay, File, Want, instant, load
from agloe.optimizer import (
    delivered,
    keeping,
    plan_order,
    plans_that_work,
    rank,
    ranked_plans,
    whole_preferences,
)
from agloe.reference import broken, worst_case
from tests.stories import (
    FOUND,
    at,
    at_most,
    cutoff,
    every,
    lasts,
    must,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip,
    trip_document,
    window,
    within,
)
from tests.test_cross_check import random_trip
from tests.test_preferences import with_preferences

# Sam's day of museums: art at 9:00 am, science at 11:00 am and history at 2:00 pm, an hour
# each. Each is a museum, and Sam likes what each has: paintings at the art museum, a 9,
# planets at the science museum, an 8, and dinosaurs at the history museum, a 10. Sam would
# rather see two museums at most.
MUSEUMS = ("art", "science", "history")
TWO_AT_MOST = ("few-museum", "sam")
ART_AND_HISTORY = (("sam",), (), ("sam",))
ALL_THREE = (("sam",), ("sam",), ("sam",))


def museums(*decisions: Any, limit: Any = None) -> dict[str, Any]:
    """Sam's day of museums, as JSON, with whatever Sam has ranked."""
    timed: list[Any] = []
    for hour, name in zip((9, 11, 14), MUSEUMS, strict=True):
        timed += [starts_at(name, hour), lasts(name, "PT1H"), cutoff(name, "PT0S")]
    degrees = [satisfies(name, "museum") for name in MUSEUMS]
    degrees += [
        satisfies("art", "paintings", 9),
        satisfies("science", "planets", 8),
        satisfies("history", "dinosaurs", 10),
    ]
    liked = [must(want, likes=("sam",)) for want in ("paintings", "planets", "dinosaurs")]
    return trip_document(
        ["sam"],
        ["town"],
        [stays(name, "town") for name in MUSEUMS],
        [*timed, *degrees, every("museum")],
        list(decisions),
        wants=[
            must("museum", indifferent=("sam",)),
            *liked,
            at_most(2, "museum", likes=("sam",)) if limit is None else limit,
        ],
    )


def museum_day(*decisions: Any) -> File:
    return load(museums(*decisions))


def test_a_plan_delivers_a_liked_limit_where_it_keeps_it() -> None:
    file = museum_day()
    assert whole_preferences(file) == (TWO_AT_MOST,)
    assert delivered(file, ART_AND_HISTORY, (TWO_AT_MOST,))["sam"]["few-museum"] == 10
    assert delivered(file, ART_AND_HISTORY)["sam"]["few-museum"] == 0
    # Kept, the limit is a must for Sam, and three museums break it.
    kept = keeping(file, [TWO_AT_MOST])
    assert kept.wants[-1].musts == ("sam",)
    assert kept.wants[-1].likes == ()
    assert keeping(file, ()) is file


def test_a_plan_keeps_each_liked_limit_that_it_can() -> None:
    plans = {who: keeps for who, keeps, *_ in plans_that_work(museum_day())}
    # With two museums or fewer, the plan keeps the limit. With three, it cannot.
    assert plans[ART_AND_HISTORY] == (TWO_AT_MOST,)
    assert plans[ALL_THREE] == ()
    assert plans[((), (), ())] == (TWO_AT_MOST,)
    assert len(plans) == 8
    # A plan that could keep the limit and does not is not ranked.
    assert (ART_AND_HISTORY, (), ()) not in ranked_plans(museum_day())


def test_a_liked_limit_weighs_as_its_place_in_the_ranking_says() -> None:
    # Two museums at most comes second for Sam, after dinosaurs: art and history keep it,
    # and give Sam the two exhibits they like most.
    found = rank(museum_day(ranks("sam", "dinosaurs", "few-museum", "paintings", "planets")))
    assert found is not None
    assert (found.who, found.keeps, found.sure) == (ART_AND_HISTORY, (TWO_AT_MOST,), True)
    # Last in the ranking, it can still beat seeing all three, under some weights.
    last = museum_day(ranks("sam", "dinosaurs", "paintings", "planets", "few-museum"))
    found = rank(last)
    assert found is not None
    assert (found.who, found.keeps, found.sure) == (ALL_THREE, (), False)
    assert found.shortfall == 5
    assert found.rival is not None
    assert (found.rival.who, found.rival.keeps) == (ART_AND_HISTORY, (TWO_AT_MOST,))
    assert compiler.rank(last) == found


def test_the_report_names_the_liked_limits_that_each_plan_keeps() -> None:
    file = museum_day(ranks("sam", "dinosaurs", "paintings", "planets", "few-museum"))
    found = rank(file, 2)
    assert found is not None
    text = optimizer_report.as_text(file, found)
    assert (
        "The plan that can beat it by 5:\n"
        "  art: sam\n"
        "  history: sam\n"
        "  few-museum: liked by sam\n"
        "\n"
        "One question would settle the two plans for sam: which would sam rather have?\n"
        "  - this plan: art, science and history, with planets at 8 and few-museum at 0\n"
        "  - the other plan: art and history, with planets at 0 and few-museum at 10\n"
    ) in text
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["keeps"] == []
    assert first["rival"]["keeps"] == [{"want": "few-museum", "person": "sam"}]
    assert [plan["keeps"] for plan in first["next"]] == [[{"want": "few-museum", "person": "sam"}]]
    # The plan shown first keeps the limit where it can, and the report says so.
    kept = museum_day(ranks("sam", "dinosaurs", "few-museum", "paintings", "planets"))
    found = rank(kept)
    assert found is not None
    text = optimizer_report.as_text(kept, found)
    heading = "\nThis plan keeps likes and dislikes about the whole ITINERARY:\n"
    assert heading + "  few-museum: liked by sam\n" in text
    first = cast("dict[str, Any]", optimizer_report.as_json(kept, found)["first"])
    assert first["keeps"] == [{"want": "few-museum", "person": "sam"}]
    assert json.loads(json.dumps(first))["keeps"] == first["keeps"]


def test_a_limit_kept_counts_every_option_that_might_count_toward_it() -> None:
    # Where the science museum is known to be no museum, seeing all three keeps the limit.
    document = museums()
    for fact in document["facts"]:
        if fact["id"] == "science-gives-museum":
            fact["satisfies"]["degree"] = 0
    assert {who: keeps for who, keeps, *_ in plans_that_work(load(document))}[ALL_THREE] == (
        TWO_AT_MOST,
    )
    # Where nobody has said, seeing all three may break it, so no plan with all three keeps
    # it, as for a must.
    document["facts"] = [
        fact
        for fact in document["facts"]
        if fact["id"] not in ("science-gives-museum", "every-museum")
    ]
    plans = {who: keeps for who, keeps, *_ in plans_that_work(load(document))}
    assert plans[ALL_THREE] == ()
    assert plans[ART_AND_HISTORY] == (TWO_AT_MOST,)


# Two limits that one plan cannot both keep. Sam sees the art museum at 10:00 am on Saturday,
# walks in the park at 10:00 am on Sunday, and takes a walking tour of the old museums at
# 2:00 pm on either day. The tour is a museum and a walk. Sam would rather see one museum a
# day at most, and take one walk a day at most. On Saturday the tour is a second museum, and
# on Sunday a second walk.
WEEKEND = ("art", "park", "tour")
ONE_MUSEUM, ONE_WALK = ("one-museum", "sam"), ("one-walk", "sam")


def weekend(*decisions: Any, degrees: tuple[int, int, int] = (8, 7, 9)) -> File:
    """Sam's weekend, with whatever Sam has ranked. ``degrees`` are those of the paintings,
    the trees and the history."""
    timed: list[Any] = []
    for name, day in (("art", 15), ("park", 16)):
        timed += [
            {"id": f"{name}-time", "option": name, "starts_at": at(10, day=day), "at": FOUND},
            lasts(name, "PT1H"),
            cutoff(name, "PT0S"),
        ]
    either = [window(at(14, day=day), at(14, day=day)) for day in (15, 16)]
    timed += [within("tour", *either), lasts("tour", "PT1H"), cutoff("tour", "PT0S")]
    delivers = [
        satisfies("art", "museum"),
        satisfies("tour", "museum"),
        satisfies("park", "walk"),
        satisfies("tour", "walk"),
        *(
            satisfies(option, want, degree)
            for option, want, degree in zip(
                WEEKEND, ("paintings", "trees", "history"), degrees, strict=True
            )
        ),
    ]
    return trip(
        ["sam"],
        ["town"],
        [stays(name, "town") for name in WEEKEND],
        [*timed, *delivers, every("museum"), every("walk")],
        list(decisions),
        wants=[
            must("museum", indifferent=("sam",)),
            must("walk", indifferent=("sam",)),
            *(must(want, likes=("sam",)) for want in ("paintings", "trees", "history")),
            at_most(1, "museum", likes=("sam",), id="one-museum", each_day=True),
            at_most(1, "walk", likes=("sam",), id="one-walk", each_day=True),
        ],
    )


def test_a_plan_that_can_keep_one_limit_or_another_is_two_plans() -> None:
    every_one = (("sam",), ("sam",), ("sam",))
    file = weekend()
    plans = [keeps for who, keeps, *_ in plans_that_work(file) if who == every_one]
    # The plan that keeps the limit listed first in the FILE comes first.
    assert plans == [(ONE_MUSEUM,), (ONE_WALK,)]
    assert plan_order(file, every_one, (ONE_MUSEUM,)) < plan_order(file, every_one, (ONE_WALK,))
    # Each is shown with the tour on the day that keeps its limit.
    file = weekend(ranks("sam", "history", "one-walk", "paintings", "trees", "one-museum"))
    found = rank(file)
    assert found is not None
    assert (found.who, found.keeps) == (every_one, (ONE_WALK,))
    # The tour is on Saturday, so Sam takes one walk on each day.
    (tour,) = (step for step in found.report.itinerary if step.option == "tour")
    assert tour.start == instant(at(14, day=15))
    assert broken(keeping(file, found.keeps), worst_case(file), found.report.itinerary) == []
    assert compiler.rank(file) == found


def random_day(rng: Random) -> File:
    """A day or two of museums at random, for one or two PERSONs who like what the museums
    have and would rather see few of them.

    Each museum is an hour long, at a fixed time or at one of two times on different days.
    Each is a museum, or nobody has said, and each has some of three exhibits, as well as
    the FACTs say or unknown. Each PERSON likes or dislikes some exhibits, and has a limit on
    museums for the whole TRIP or for each day, mostly as a like. Some have another limit,
    on one of the exhibits. Some PERSONs rank.
    """
    persons = rng.choice([["sam"], ["sam"], ["sam", "jo"]])
    count = rng.choice([3, 3, 4])
    slots = [(hour, day) for day in (15, 16) for hour in (9, 11, 14, 16)]
    names = [f"m{number}" for number in range(count)]
    facts: list[Any] = []
    for name in names:
        times = rng.sample(slots, rng.choice([1, 2]))
        if len(times) == 1:
            ((hour, day),) = times
            facts.append(
                {"id": f"{name}-time", "option": name, "starts_at": at(hour, day=day), "at": FOUND}
            )
        else:
            either = [window(at(hour, day=day), at(hour, day=day)) for hour, day in times]
            facts.append(within(name, *either))
        facts += [lasts(name, "PT1H"), cutoff(name, "PT0S")]
        if rng.random() < 0.85:
            facts.append(satisfies(name, "museum"))
        for exhibit in ("e0", "e1", "e2"):
            if rng.random() < 0.9:
                facts.append(satisfies(name, exhibit, rng.choice([0, 0, 4, 7, 9, 10])))
    wants: list[Any] = [must("museum", indifferent=persons)]
    for exhibit in ("e0", "e1", "e2"):
        likes = [person for person in persons if rng.random() < 0.8]
        dislikes = [person for person in persons if person not in likes and rng.random() < 0.5]
        others = [person for person in persons if person not in (*likes, *dislikes)]
        wants.append(must(exhibit, likes=likes, dislikes=dislikes, indifferent=others))
    for number in range(rng.choice([1, 1, 2])):
        musts = [person for person in persons if rng.random() < 0.15]
        likes = [person for person in persons if person not in musts]
        wants.append(
            at_most(
                rng.choice([1, 2]),
                rng.choice(["e0", "e1", "e2"]) if number else "museum",
                *musts,
                id=f"few-{number}",
                each_day=rng.random() < 0.5,
                likes=likes,
            )
        )
    decisions: list[Any] = []
    for person in persons:
        held = [
            want["id"]
            for want in wants
            if any(each["person"] == person and each["degree"] != 0 for each in want["holders"])
        ]
        if held and rng.random() < 0.7:
            decisions.append(ranks(person, *rng.sample(held, rng.randrange(1, len(held) + 1))))
    return trip(
        persons,
        ["town"],
        [stays(name, "town") for name in names],
        [*facts, every("museum")] if rng.random() < 0.5 else facts,
        decisions,
        wants=wants,
    )


def test_the_solver_keeps_liked_limits_as_the_reference_does_on_museum_days() -> None:
    """On random days of museums, the OPTIMIZER with the solver ranks the plans, keeps the
    limits and shows the plans as the OPTIMIZER does by trying every plan."""
    rng = Random(2026120402)
    shown = kept = dropped = moved = 0
    for _ in range(80):
        file = random_day(rng)
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None:
            continue
        shown += 1
        kept += bool(expected.keeps)
        dropped += len(expected.keeps) < len(whole_preferences(file))
        found = rank(unliked(file), 3)
        moved += found is None or found.who != expected.who
        itinerary = expected.report.itinerary
        assert broken(keeping(file, expected.keeps), worst_case(file), itinerary) == []
    # Some plan works on each of the 80 days. On 72 the plan shown first keeps a limit that
    # somebody likes, and on 3 it leaves out one that somebody likes. On 16 days, another
    # plan would come first if nobody liked a limit.
    assert shown > 70
    assert kept > 60
    assert dropped > 1
    assert moved > 10


def test_the_solver_keeps_one_limit_or_another_as_the_reference_does() -> None:
    """On Sam's weekend with random degrees and rankings, the OPTIMIZER with the solver ranks
    the plans as the OPTIMIZER does by trying every plan, also where a plan with the same
    OPTIONs can keep one limit or the other."""
    rng = Random(2026120403)
    exhibits, limits = ("paintings", "trees", "history"), ("one-museum", "one-walk")
    two_ways = first_two = 0
    for _ in range(24):
        # Mostly, Sam ranks what the OPTIONs have above the limits, so that a plan with all
        # three OPTIONs can rank.
        order = [*rng.sample(exhibits, 3), *rng.sample(limits, 2)]
        if rng.random() < 0.3:
            order = rng.sample(order, len(order))
        degrees = (rng.randrange(4, 11), rng.randrange(4, 11), rng.randrange(4, 11))
        file = weekend(ranks("sam", *order), degrees=degrees)
        expected = rank(file, 6)
        assert compiler.rank(file, 6) == expected
        assert expected is not None
        plans = [expected.who, *(plan.who for plan in expected.next)]
        two_ways += len(plans) > len(set(plans))
        first_two += plans[:2].count(expected.who) == 2
    # In 18 of the 24 weekends, two of the plans ranked have Sam in all three OPTIONs, and
    # keep one limit or the other. In 8 those are the first two.
    assert two_ways > 12
    assert first_two > 4


# Stretches of each day that a limit for each day can name, from and until, as seconds after
# midnight: a whole day from midnight or from 5 am, an evening, and a night past midnight.
STRETCHES = [(0, 0), (5 * 3600, 5 * 3600), (17 * 3600, 23 * 3600), (15 * 3600, 6 * 3600)]


def with_liked_limits(rng: Random, file: File) -> File:
    """The same FILE with a limit on some of the WANTs that an OPTION can deliver, each a must
    or a like for some PERSONs, for the whole TRIP or for each day."""
    people = [person.id for person in file.persons]
    limits: list[Want] = []
    for want in file.wants:
        if not want.delivered or rng.random() < 0.3:
            continue
        holders = rng.sample(people, rng.randrange(1, len(people) + 1))
        musts = tuple(person for person in holders if rng.random() < 0.3)
        likes = tuple(person for person in holders if person not in musts)
        stretch = None
        if rng.random() < 0.3:
            stretch = EachDay(*rng.choice(STRETCHES), "America/Chicago")
        limit = AtMost(rng.choice([1, 1, 2]), want.id, stretch)
        limits.append(Want(f"few-{want.id}", f"few-{want.id}", musts, (), None, limit))
        limits[-1] = replace(limits[-1], likes=likes)
    return replace(file, wants=(*file.wants, *limits))


def test_the_solver_keeps_liked_limits_as_the_reference_does() -> None:
    """On random small TRIPs with limits that PERSONs like, the OPTIMIZER with the solver
    ranks the plans as the OPTIMIZER does by trying every plan."""
    rng = Random(20261204)
    shown = liked = kept = 0
    for number in range(160):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam"],
            count=3,
            with_wants=1,
            whole_sets=0.4,
            with_ways=0.3 if number % 2 else 0,
        )
        file = with_preferences(rng, with_liked_limits(rng, plain))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None:
            continue
        shown += 1
        liked += bool(whole_preferences(file))
        kept += bool(expected.keeps)
    # 48 of the 160 TRIPs have a plan that works, and 22 of those have a limit that
    # somebody likes. The plan shown first keeps one in each of them.
    assert shown > 40
    assert liked > 15
    assert kept > 15


def unliked(file: File) -> File:
    """The same FILE where nobody likes a limit, and no ranking lists one that they did."""
    liked = {want for want, _ in whole_preferences(file)}
    wants = tuple(replace(want, likes=()) if want.id in liked else want for want in file.wants)
    rankings = tuple(
        replace(
            ranking,
            order=tuple(
                kept
                for place in ranking.order
                if (kept := tuple(want for want in place if want not in liked))
            ),
        )
        for ranking in file.rankings
    )
    return replace(
        file, wants=wants, said=(*(each for each in rankings if each.order), *file.choices)
    )
