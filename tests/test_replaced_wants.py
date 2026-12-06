"""A WANT that names the WANTs it replaces, because what they were about changed.

Alex must visit a museum, and now wants an art museum. The WANT for a museum stays in the FILE,
and so do the FACTs about it, but the FILE is read as if none of them had been stated.
"""

from typing import Any, cast

import pytest

from agloe import optimizer, report
from agloe.answers import Answer
from agloe.file import File, FileError
from agloe.view import trip
from tests.stories import (
    DECIDED,
    FOUND,
    FOUND_LATER,
    at_most,
    holding,
    must,
    ranks,
    satisfies,
    undoes,
    wanted,
)
from tests.test_limits import EVERY, a_day, checked

MUSEUM = must("museum", "alex")
ART = satisfies("art", "art-museum")


def art_museum(*replaced: str, at: str = FOUND, id: str = "art-museum") -> dict[str, Any]:
    """Alex's WANT for an art museum, a must, which replaces these WANTs where it names any."""
    want: dict[str, Any] = {"id": id, "name": id, "holders": [holding("alex", 10, at)], "at": at}
    if replaced:
        want["replaces"] = list(replaced)
    return wanted(want)


def refused(*wants: Any, locks: tuple[Any, ...] = ()) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        a_day(*EVERY, ART, locks=locks, wants=wants)
    return said.value.problems


def said(file: File) -> str:
    return report.as_text(file, checked(file))


def test_a_want_that_another_replaces_is_read_as_if_never_stated() -> None:
    file = a_day(*EVERY, ART, wants=(MUSEUM, art_museum("museum")))
    assert [want.id for want in file.wants] == ["art-museum"]
    (replaced,) = file.replaced
    assert (replaced.want.id, replaced.by) == ("museum", ("art-museum",))
    # The FACTs about the WANT for a museum are read without it, and stay in the FILE.
    about = ["art-gives-museum", "science-gives-museum", "history-gives-museum", "every-museum"]
    assert [fact.id for fact in replaced.facts] == about
    assert not {fact.id for fact in file.facts} & set(about)
    assert {"museum", *about} <= file.ids
    assert file.satisfies("science", "museum") is None
    # Only the art museum does now, so Alex goes there.
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert [step.option for step in found.itinerary if "alex" in step.persons] == ["art"]
    # The report is as without them, and then lists them.
    never = a_day(ART, wants=(art_museum(),))
    words = said(file)
    assert words.startswith(said(never))
    assert words[len(said(never)) :] == (
        "\nWANTs that another replaces. This report reads the FILE without them, and without what"
        " is about them alone (times in America/Chicago, each with its offset from UTC):\n"
        "  museum, stated by alex at 9:00 am (UTC-6) on Friday 1 January 2027: museum is a must"
        " for alex. art-museum, stated by alex at 9:00 am (UTC-5) on Friday 30 April 2027,"
        " replaces it.\n"
        "    art-gives-museum, found out at 9:00 am (UTC-5) on Friday 30 April 2027: art"
        " SATISFIES museum, 10 out of 10.\n"
        "    science-gives-museum, found out at 9:00 am (UTC-5) on Friday 30 April 2027: science"
        " SATISFIES museum, 10 out of 10.\n"
        "    history-gives-museum, found out at 9:00 am (UTC-5) on Friday 30 April 2027: history"
        " SATISFIES museum, 10 out of 10.\n"
        "    every-museum, found out at 9:00 am (UTC-5) on Friday 30 April 2027: the FILE states"
        " every OPTION that SATISFIES museum: art, science and history.\n"
    )
    assert report.as_json(file, found)["replaced"] == [
        {"want": "museum", "by": ["art-museum"], "with": about}
    ]


def test_a_limit_or_a_want_to_spend_less_that_names_it_is_read_without_it() -> None:
    limit = at_most(1, "museum", "sam")
    file = a_day(*EVERY, ART, wants=(MUSEUM, limit, art_museum("museum")))
    assert [want.id for want in file.wants] == ["art-museum"]
    (replaced,) = file.replaced
    assert [want.id for want in replaced.wants] == ["few-museum"]
    assert "    few-museum, stated by sam at 9:00 am (UTC-6) on Friday 1 January 2027:" in said(
        file
    )
    (listed,) = cast("list[dict[str, list[str]]]", report.as_json(file, checked(file))["replaced"])
    assert listed["with"][-1] == "few-museum"


def test_one_want_can_replace_several_and_several_can_replace_one() -> None:
    science = {**art_museum("museum", id="science-museum"), "name": "science museum"}
    file = a_day(*EVERY, ART, wants=(MUSEUM, art_museum("museum"), science))
    (replaced,) = file.replaced
    assert replaced.by == ("art-museum", "science-museum")
    assert (
        " art-museum, stated by alex at 9:00 am (UTC-5) on Friday 30 April 2027, and"
        " science-museum, stated by alex at 9:00 am (UTC-5) on Friday 30 April 2027, replace it."
    ) in said(file)
    gallery = must("gallery", "alex")
    file = a_day(*EVERY, ART, wants=(MUSEUM, gallery, art_museum("museum", "gallery")))
    assert [(each.want.id, each.by) for each in file.replaced] == [
        ("museum", ("art-museum",)),
        ("gallery", ("art-museum",)),
    ]
    # A WANT that is replaced can itself replace another.
    later = art_museum("art-museum", at=FOUND_LATER, id="modern-art")
    file = a_day(*EVERY, ART, wants=(MUSEUM, art_museum("museum"), later))
    assert [want.id for want in file.wants] == ["modern-art"]
    assert [each.want.id for each in file.replaced] == ["museum", "art-museum"]


def test_a_want_replaces_other_wants_of_the_file() -> None:
    assert refused(MUSEUM, art_museum("nothing")) == (
        "/wants/1: nothing is not a WANT in this FILE",
    )
    assert refused(MUSEUM, art_museum("art-museum")) == (
        "/wants/1: a WANT does not replace itself",
    )
    # A WANT that replaces one that replaces it, in the end, leaves none of them standing.
    circle = ({**MUSEUM, "replaces": ["art-museum"]}, art_museum("museum"))
    assert refused(*circle) == (
        "/wants/0: museum replaces a WANT that replaces it",
        "/wants/1: art-museum replaces a WANT that replaces it",
    )
    (problem,) = refused(MUSEUM, {**art_museum("museum"), "replaces": []})
    assert problem.startswith("/wants/1/replaces")
    (problem,) = refused(MUSEUM, art_museum("museum", "museum"))
    assert problem.startswith("/wants/1/replaces")


def test_a_ranking_names_a_want_as_it_was_when_it_was_made() -> None:
    """Alex ranked the museum, and only later came to want an art museum instead."""
    later = art_museum("museum", at=FOUND_LATER)
    file = a_day(*EVERY, ART, locks=(ranks("alex", "museum"),), wants=(MUSEUM, later))
    (alex,) = [each for each in optimizer.holders(file) if each.person == "alex"]
    assert (alex.ranking, alex.free) == ((), ("art-museum",))
    # A ranking made after the museum was replaced names a WANT that was gone by then.
    assert refused(MUSEUM, art_museum("museum"), locks=(ranks("alex", "museum"),)) == (
        "/decisions/0: art-museum replaces museum by the time this is made",
    )
    # Replaced at the very instant of the ranking, it is gone by then too.
    at_once = art_museum("museum", at=DECIDED)
    assert refused(MUSEUM, at_once, locks=(ranks("alex", "museum"),)) == (
        "/decisions/0: art-museum replaces museum by the time this is made",
    )


def test_the_entries_of_a_replaced_want_are_read_without_it() -> None:
    museum = {**MUSEUM, "holders": [*MUSEUM["holders"], holding("alex", "like", FOUND)]}
    assert a_day(*EVERY, wants=(museum,)).restated != ()
    assert a_day(*EVERY, ART, wants=(museum, art_museum("museum"))).restated == ()


def test_a_page_is_sent_the_wants_that_another_replaces_apart() -> None:
    """Alex ranked the museum, came to want an art museum instead, and then undid the ranking."""
    undone = {**undoes("alex-ranks"), "by": "alex", "at": FOUND_LATER}
    later = art_museum("museum", at=FOUND_LATER)
    file = a_day(*EVERY, ART, locks=(ranks("alex", "museum"), undone), wants=(MUSEUM, later))
    sent = trip.shown(file, checked(file))
    assert sent is not None
    wants = cast("list[dict[str, object]]", sent["wants"])
    assert [want["id"] for want in wants] == ["art-museum"]
    assert sent["replaced_wants"] == ["museum"]
    (ranking,) = cast("list[dict[str, object]]", sent["undone"])
    assert ranking["ranking"] == {"person": "alex", "order": [["museum"]]}
    assert trip.holds(sent)
