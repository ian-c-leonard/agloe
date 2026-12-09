"""Sharing a place, as a like or a dislike: the OPTIMIZER counts it where a plan keeps it."""

import json
from dataclasses import replace
from random import Random
from typing import Any, cast

from agloe import answers, compiler, optimizer_report
from agloe.file import File, Lock, Want
from agloe.optimizer import (
    delivered,
    keeping,
    plans_that_work,
    rank,
    whole_preferences,
)
from tests.stories import Document, holding, ranks, wanted
from tests.test_preferences import with_preferences
from tests.test_rooms_for_the_weekend import PEOPLE, a_weekend, rooms, weekend

# A night at the hotel for Alex, Sam and Jo. Two rooms for two are left. Alex would rather
# share a room with Jo, and Sam and Jo would rather not share one with Alex.
WITH_JO, SAM_APART, JO_APART = (
    ("with-jo", "alex"),
    ("not-with-alex", "sam"),
    ("not-with-alex", "jo"),
)
EVERYBODY = (("alex", "sam", "jo"),)


def shares(
    id: str, *named: str, likes: tuple[str, ...] = (), dislikes: tuple[str, ...] = ()
) -> Document:
    """A WANT to share a place with the PERSONs ``named``, a like or a dislike for these."""
    holders = [holding(person, "like") for person in likes]
    holders += [holding(person, "dislike") for person in dislikes]
    return wanted(
        {"id": id, "name": id, "itinerary": {"shares_with": list(named)}, "holders": holders}
    )


WANTS = (
    shares("with-jo", "jo", likes=("alex",)),
    shares("not-with-alex", "alex", dislikes=("sam", "jo")),
)


def night(*decisions: Document, wants: tuple[Document, ...] = WANTS) -> File:
    """The night at the hotel, with whatever the PERSONs have ranked."""
    return weekend(
        rooms("rooms", "saturday", places=2, price="200.00 USD"),
        stays={"saturday": PEOPLE},
        caps=decisions,
        wants=wants,
    )


def test_a_plan_delivers_a_liked_or_disliked_share_where_it_keeps_it() -> None:
    file = night()
    assert whole_preferences(file) == (WITH_JO, SAM_APART, JO_APART)
    # Alex and Jo share: Alex's like is kept, and Jo's dislike is not.
    gives = delivered(file, EVERYBODY, (WITH_JO, SAM_APART))
    assert (gives["alex"]["with-jo"], gives["sam"]["not-with-alex"]) == (10, 0)
    assert gives["jo"]["not-with-alex"] == 10
    # Kept, a like is a must and a dislike a must-not.
    kept = keeping(file, [WITH_JO, JO_APART])
    assert (kept.wants[0].musts, kept.wants[0].likes) == (("alex",), ())
    assert (kept.wants[1].must_nots, kept.wants[1].dislikes) == (("jo",), ("sam",))
    # The COMPILER reads neither: any two can share.
    assert answers.check(file).answer is answers.Answer.FEASIBLE


def test_a_plan_keeps_each_like_and_dislike_that_it_can() -> None:
    # Alex and Jo share a room and Sam has the other, or Sam and Jo share and Alex has the
    # other. Alex sharing with Sam keeps less than the second.
    assert plans_that_work(night()) == [
        (EVERYBODY, (WITH_JO, SAM_APART), (), (), ()),
        (EVERYBODY, (SAM_APART, JO_APART), (), (), ()),
    ]


def test_the_plan_shown_first_shares_as_it_keeps() -> None:
    # Unranked, each PERSON's one WANT weighs 100. Both plans total 200, and the one that
    # keeps Alex's like, listed first in the FILE, comes first.
    file = night()
    found = rank(file, 2)
    assert found is not None
    assert (found.keeps, found.sure) == ((WITH_JO, SAM_APART), True)
    assert compiler.rank(file, 2) == found
    text = optimizer_report.as_text(file, found)
    assert (
        "This plan keeps likes and dislikes about the whole ITINERARY:\n"
        "  with-jo: liked by alex\n"
        "  not-with-alex: disliked by sam\n"
    ) in text
    assert "alex and jo share one place and sam has one" in text
    assert "  with-jo: with-jo is a like for alex: to share a place with jo\n" in text
    assert (
        "  not-with-alex: not-with-alex is a dislike for sam and jo: to share a place with alex"
        in text
    )
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert json.loads(json.dumps(first))["keeps"] == [
        {"want": "with-jo", "person": "alex"},
        {"want": "not-with-alex", "person": "sam"},
    ]
    assert [plan["keeps"] for plan in first["next"]] == [
        [{"want": "not-with-alex", "person": "sam"}, {"want": "not-with-alex", "person": "jo"}]
    ]
    # Where Alex would rather have a room alone, and ranks that above sharing with Jo, the
    # other plan comes first: Alex has a room alone, and Sam and Jo share.
    alone = shares("alone", "sam", "jo", dislikes=("alex",))
    file = night(ranks("alex", "alone", "with-jo"), wants=(*WANTS, alone))
    found = rank(file)
    assert found is not None
    assert found.keeps == (SAM_APART, JO_APART, ("alone", "alex"))
    assert compiler.rank(file) == found


def test_a_like_to_share_asks_nothing_where_the_other_does_not_come() -> None:
    # Jo comes only if somebody chooses to. Where Jo stays away, nobody shares with Alex, and
    # Alex's like asks nothing, as a must would not.
    file = weekend(
        rooms("rooms", "saturday", places=2, price="200.00 USD"),
        stays={"saturday": ["alex", "sam"]},
        wants=(shares("with-jo", "jo", likes=("alex",)),),
    )
    file = replace(file, decisions=())
    plans = {who: keeps for who, keeps, *_ in plans_that_work(file)}
    assert plans[((),)] == (WITH_JO,)
    assert plans[(("alex",),)] == (WITH_JO,)
    assert plans[(("alex", "jo"),)] == (WITH_JO,)


def with_shared_preferences(rng: Random, file: File) -> File:
    """The same FILE with a WANT to share that some PERSONs like or dislike, and some of its
    LOCKs gone."""
    wants: list[Want] = []
    for number in range(rng.choice([1, 1, 2])):
        named = tuple(rng.sample(PEOPLE, rng.choice([1, 2])))
        holders = rng.sample(PEOPLE, rng.randrange(1, 3))
        likes = tuple(person for person in holders if rng.random() < 0.5)
        dislikes = tuple(person for person in holders if person not in likes)
        wants.append(
            Want(
                f"share-{number}",
                f"share-{number}",
                (),
                shares_with=named,
                likes=likes,
                dislikes=dislikes,
            )
        )
    locks = tuple(
        each for each in file.decisions if not isinstance(each, Lock) or rng.random() < 0.6
    )
    return replace(file, wants=(*file.wants, *wants), decisions=locks)


def test_the_solver_keeps_shared_preferences_as_the_reference_does() -> None:
    """On random weekends at the hotel where PERSONs like or dislike sharing a room, the
    OPTIMIZER with the solver ranks the plans as the OPTIMIZER does by trying every plan."""
    rng = Random(20261206)
    shown = kept = dropped = disliked = 0
    for _ in range(120):
        file = with_preferences(rng, with_shared_preferences(rng, a_weekend(rng)))
        expected = rank(file, 3)
        assert compiler.rank(file, 3) == expected
        if expected is None:
            continue
        shown += 1
        kept += bool(expected.keeps)
        dropped += len(expected.keeps) < len(whole_preferences(file))
        dislikes = {(want.id, person) for want in file.wants for person in want.dislikes}
        disliked += bool(dislikes & set(expected.keeps))
    # 46 of the 120 weekends have a plan that works. The plan shown first keeps a like or a
    # dislike in 42 of them, a dislike in 25, and leaves one out in 6.
    assert shown > 35
    assert kept > 30
    assert disliked > 15
    assert dropped > 3
