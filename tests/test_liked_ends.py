"""Where the TRIP ends, as a like: the OPTIMIZER counts it where a plan keeps it."""

import json
from dataclasses import replace
from random import Random
from typing import Any, cast

from agloe import answers, compiler, optimizer_report
from agloe.file import File, Want
from agloe.optimizer import (
    delivered,
    keeping,
    plans_that_work,
    rank,
    ranked_plans,
    whole_preferences,
)
from tests.stories import (
    FOUND,
    Document,
    at,
    cutoff,
    ends_at,
    holding,
    lasts,
    moves,
    must,
    ranks,
    satisfies,
    starts_from,
    stays,
    takes,
    trip,
    way_between,
)
from tests.test_cross_check import PLACES, random_trip
from tests.test_preferences import with_preferences

# Sam's evening at the pier. Sam starts from the pier. A show there starts at 9:30 pm and
# ends at 11:00 pm, and Sam likes its music, a 9. The last ferry to the hotel leaves at
# 10:30 pm. Sam would rather end the TRIP at the hotel. The show and the ferry overlap.
HOME = ("home", "sam")
SHOW, FERRY, NOTHING = (("sam",), ()), ((), ("sam",)), ((), ())
WALK = way_between("walk", "pier", "hotel")


def evening(
    *decisions: Document,
    ways: tuple[Document, ...] = (),
    wants: tuple[Document, ...] = (),
) -> File:
    """Sam's evening at the pier, with whatever Sam has ranked, these WAYs and more WANTs."""
    home = ends_at("hotel", id="home")
    home.update(holders=[holding("sam", "like")], by="sam")
    facts = [
        starts_from("sam", "pier"),
        {"id": "show-time", "option": "show", "starts_at": at(21, 30), "at": FOUND},
        lasts("show", "PT1H30M"),
        cutoff("show", "PT0S"),
        {"id": "ferry-time", "option": "ferry", "starts_at": at(22, 30), "at": FOUND},
        lasts("ferry", "PT30M"),
        cutoff("ferry", "PT0S"),
        satisfies("show", "music", 9),
        *(takes(way["id"], "PT20M") for way in ways),
    ]
    return trip(
        ["sam"],
        ["pier", "hotel", "station"],
        [stays("show", "pier"), moves("ferry", "pier", "hotel")],
        facts,
        list(decisions),
        list(ways),
        [must("music", likes=("sam",)), home, *wants],
    )


def test_a_plan_delivers_a_liked_end_where_it_keeps_it() -> None:
    file = evening()
    assert whole_preferences(file) == (HOME,)
    assert delivered(file, FERRY, (HOME,))["sam"]["home"] == 10
    assert delivered(file, FERRY)["sam"]["home"] == 0
    # Kept, the end is a must for Sam.
    kept = keeping(file, [HOME])
    assert (kept.wants[1].musts, kept.wants[1].likes) == (("sam",), ())
    # The COMPILER reads no like: the TRIP works with Sam at the show.
    assert answers.check(file).answer is answers.Answer.FEASIBLE


def test_a_plan_keeps_a_liked_end_where_the_path_ends_there() -> None:
    plans = {who: keeps for who, keeps, *_ in plans_that_work(evening())}
    # Only the ferry takes Sam to the hotel. At the show, or doing nothing, Sam ends the TRIP
    # at the pier, where Sam starts from.
    assert plans == {FERRY: (HOME,), SHOW: (), NOTHING: ()}
    # A walk takes Sam home after the show, or with nothing else to do.
    plans = {who: keeps for who, keeps, *_ in plans_that_work(evening(ways=(WALK,)))}
    assert plans == {FERRY: (HOME,), SHOW: (HOME,), NOTHING: (HOME,)}
    assert (SHOW, (), ()) not in ranked_plans(evening(ways=(WALK,)))


def test_a_liked_end_weighs_as_its_place_in_the_ranking_says() -> None:
    # Sam ranks the end above the music: the ferry home is first for sure.
    found = rank(evening(ranks("sam", "home", "music")))
    assert found is not None
    assert (found.who, found.keeps, found.sure) == (FERRY, (HOME,), True)
    # Sam ranks the music first. The show comes first, and the ferry can beat it by 5, where
    # the two weigh the same.
    file = evening(ranks("sam", "music", "home"))
    found = rank(file)
    assert found is not None
    assert (found.who, found.keeps, found.shortfall) == (SHOW, (), 5)
    assert found.rival is not None
    assert (found.rival.who, found.rival.keeps) == (FERRY, (HOME,))
    assert compiler.rank(file) == found
    # With the walk, the show keeps the end too, and it is first for sure. The ITINERARY
    # shown has Sam walk to the hotel after the show.
    file = evening(ranks("sam", "music", "home"), ways=(WALK,))
    found = rank(file)
    assert found is not None
    assert (found.who, found.keeps, found.sure) == (SHOW, (HOME,), True)
    assert compiler.rank(file) == found
    text = optimizer_report.as_text(file, found)
    assert "walk" in text.split("This plan keeps", 1)[1]


def test_the_report_names_the_liked_end_that_each_plan_keeps() -> None:
    file = evening(ranks("sam", "music", "home"))
    found = rank(file, 2)
    assert found is not None
    text = optimizer_report.as_text(file, found)
    assert (
        "The plan that can beat it by 5:\n"
        "  ferry: sam\n"
        "  home: liked by sam\n"
        "\n"
        "One question would settle the two plans for sam: which would sam rather have?\n"
        "  - this plan: show, with music at 9 and home at 0\n"
        "  - the other plan: ferry, with music at 0 and home at 10\n"
    ) in text
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["keeps"] == []
    assert first["rival"]["keeps"] == [{"want": "home", "person": "sam"}]
    kept = evening(ranks("sam", "home", "music"))
    found = rank(kept)
    assert found is not None
    heading = "\nThis plan keeps likes and dislikes about the whole ITINERARY:\n"
    assert heading + "  home: liked by sam\n" in optimizer_report.as_text(kept, found)
    first = cast("dict[str, Any]", optimizer_report.as_json(kept, found)["first"])
    assert json.loads(json.dumps(first))["keeps"] == [{"want": "home", "person": "sam"}]


def ending(place: str, *, id: str, must: bool = False) -> Document:
    """A WANT to end the TRIP at a PLACE, a like for Sam, or a must."""
    found = ends_at(place, id=id)
    found.update(holders=[holding("sam", 10 if must else "like")], by="sam")
    return found


def test_two_liked_ends_at_two_places_are_two_plans() -> None:
    # Sam would also rather end the TRIP at the station, a walk from the pier. Doing nothing
    # else, Sam can walk to one or the other: those are two plans.
    station = way_between("stroll", "pier", "station")
    file = evening(ways=(WALK, station), wants=(ending("station", id="at-station"),))
    plans = plans_that_work(file)
    assert [plan for plan in plans if plan[0] == NOTHING] == [
        (NOTHING, (HOME,), (), (), ()),
        (NOTHING, (("at-station", "sam"),), (), (), ()),
    ]
    assert compiler.rank(file, 6) == rank(file, 6)
    # Where Sam must end the TRIP at the station, no plan keeps the end at the hotel.
    file = evening(ways=(WALK, station), wants=(ending("station", id="at-station", must=True),))
    assert {keeps for _, keeps, *_ in plans_that_work(file)} == {()}
    # Two WANTs that Sam likes at one PLACE are kept together.
    file = evening(ways=(WALK,), wants=(ending("hotel", id="at-hotel"),))
    assert {who: keeps for who, keeps, *_ in plans_that_work(file)}[SHOW] == (
        HOME,
        ("at-hotel", "sam"),
    )
    assert compiler.rank(file, 4) == rank(file, 4)


def with_liked_ends(rng: Random, file: File) -> File:
    """The same FILE where some PERSONs like to end the TRIP at a PLACE.

    Each must to end somewhere becomes a like two times in three. Then each PERSON likes to
    end the TRIP at a PLACE one time in three more.
    """
    wants: list[Want] = []
    for want in file.wants:
        if want.ends_at is None:
            wants.append(want)
            continue
        liked = tuple(person for person in want.musts if rng.random() < 2 / 3)
        musts = tuple(person for person in want.musts if person not in liked)
        wants.append(replace(want, musts=musts, likes=(*want.likes, *liked)))
    for person in file.persons:
        if rng.random() < 1 / 3:
            place = rng.choice(PLACES)
            wants.append(Want(f"{person.id}-likes-{place}", place, (), ends_at=place))
            wants[-1] = replace(wants[-1], likes=(person.id,))
    return replace(file, wants=tuple(wants))


def test_the_solver_keeps_liked_ends_as_the_reference_does() -> None:
    """On random small TRIPs where PERSONs like to end the TRIP somewhere, the OPTIMIZER with
    the solver ranks the plans as the OPTIMIZER does by trying every plan."""
    rng = Random(20261205)
    shown = liked = kept = dropped = two_ways = 0
    for number in range(240):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam"] if number % 3 else ["alex"],
            count=rng.choice([2, 3]),
            with_wants=0.6,
            with_ends=0.6,
            with_ways=0.5 if number % 2 else 0,
        )
        file = with_preferences(rng, with_liked_ends(rng, plain))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None:
            continue
        shown += 1
        liked += bool(whole_preferences(file))
        kept += bool(expected.keeps)
        dropped += len(expected.keeps) < len(whole_preferences(file))
        plans = [expected.who, *(plan.who for plan in expected.next)]
        two_ways += len(plans) > len(set(plans))
    # 62 of the 240 TRIPs have a plan that works, and 53 of those have an end that somebody
    # likes. The plan shown first keeps one in 32, and leaves one out in 39. In 3, two of the
    # plans ranked have the same PERSONs in the same OPTIONs and keep different ends.
    assert shown > 50
    assert liked > 40
    assert kept > 25
    assert dropped > 30
    assert two_ways > 0
