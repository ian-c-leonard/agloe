"""A WANT in words only: the PERSON's own words, which nothing checks.

Sam and Alex spend a day in town, with three museums and lunch. Alex must visit a museum, and Sam
says "I don't want to feel rushed." No kind of WANT says that, so the FILE keeps Sam's words.
"""

from typing import Any, cast

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.answers import Answer
from agloe.file import File, FileError
from tests.stories import holding, lock, must, ranks, wanted
from tests.test_limits import EVERY, a_day, checked
from tests.test_variants import asked, variant

WORDS = "I don't want to feel rushed."
ALEX_WANTS_ONE = must("museum", "alex")
REVIEW = "Check whether this plan meets the requirements left in words."


def in_words(*holders: tuple[str, int | str], words: str = WORDS) -> dict[str, Any]:
    """Sam's WANT not to feel rushed, in Sam's words, held as each pair says."""
    want = {
        "id": "not-rushed",
        "name": "not feeling rushed",
        "itinerary": {"words": words},
        "holders": [holding(person, degree) for person, degree in holders],
    }
    return wanted(want)


SAM_MUST = in_words(("sam", 10))


def said(file: File) -> str:
    return report.as_text(file, checked(file))


# The format.


def test_a_want_holds_the_words_of_the_person_who_stated_it() -> None:
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, SAM_MUST))
    museum, rushed = file.wants
    assert (rushed.words, rushed.musts) == (WORDS, ("sam",))
    assert museum.words is None
    assert file.in_words == (rushed,)
    # Nothing delivers it, and it weighs nothing.
    assert (rushed.delivered, rushed.weighs) == (False, False)
    assert (museum.delivered, museum.weighs) == (True, True)
    # A must stated in words is one that nothing checks.
    assert file.unchecked
    # A like is not: nothing has to hold for the trip to work.
    liked = a_day(*EVERY, wants=(ALEX_WANTS_ONE, in_words(("sam", "like"))))
    assert liked.in_words and not liked.unchecked


def test_words_go_with_nothing_else_about_the_itinerary() -> None:
    both = {**SAM_MUST, "itinerary": {"words": WORDS, "at_most": {"count": 2, "of": "museum"}}}
    with pytest.raises(FileError):
        a_day(*EVERY, wants=(ALEX_WANTS_ONE, both))
    with pytest.raises(FileError):
        a_day(*EVERY, wants=(ALEX_WANTS_ONE, in_words(("sam", 10), words="")))


# The COMPILER's report.


def test_the_compiler_checks_nothing_of_it_and_the_report_lists_it() -> None:
    without = a_day(*EVERY, wants=(ALEX_WANTS_ONE,))
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, SAM_MUST))
    found, before = checked(file), checked(without)
    assert found.answer is Answer.FEASIBLE
    assert (found.itinerary, found.relies_on) == (before.itinerary, before.relies_on)
    words = said(file)
    assert words.startswith("FEASIBLE: this trip works by everything that can be checked.")
    assert (
        "\nWANTs in words only, which nothing checks. Whoever holds one judges a plan by it:\n"
        "  not-rushed: not feeling rushed is a must for sam, in words only: \"I don't want to"
        ' feel rushed."\n'
    ) in words
    shape = report.as_json(file, found)
    assert shape["in_words"] == [
        {"want": "not-rushed", "words": WORDS, "holders": [{"person": "sam", "degree": 10}]}
    ]
    # Where nobody must have it or must not, the trip works as the report has always said.
    liked = a_day(*EVERY, wants=(ALEX_WANTS_ONE, in_words(("sam", "like"), ("alex", 0))))
    words = said(liked)
    assert words.startswith("FEASIBLE: this trip works.")
    assert "  not-rushed: not feeling rushed is a like for sam" in words
    assert report.as_json(liked, checked(liked))["in_words"] == [
        {
            "want": "not-rushed",
            "words": WORDS,
            "holders": [{"person": "sam", "degree": "like"}, {"person": "alex", "degree": 0}],
        }
    ]
    # A FILE with no such WANT lists none.
    assert "in words only" not in said(without)
    assert "in_words" not in report.as_json(without, before)


def test_no_want_in_words_makes_a_trip_work_or_conflicts() -> None:
    # Alex is LOCKed into the art museum, and must not visit a museum: nothing works.
    never = must("museum", never=["alex"])
    locked = (lock("art", "alex"),)
    file = a_day(*EVERY, wants=(never, SAM_MUST), locks=locked)
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert found == checked(a_day(*EVERY, wants=(never,), locks=locked))
    words = said(file)
    assert words.startswith("INFEASIBLE")
    assert "by everything that can be checked" not in words
    assert "  not-rushed: not feeling rushed is a must for sam" in words


# The OPTIMIZER.


def test_the_optimizer_counts_none_of_it() -> None:
    sam_likes = must("museum", "alex", likes=["sam"])
    without = a_day(*EVERY, wants=(sam_likes,))
    file = a_day(*EVERY, wants=(sam_likes, SAM_MUST))
    found = optimizer.rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    plain = optimizer.rank(without, 2)
    assert plain is not None
    assert (found.who, found.scores) == (plain.who, plain.scores)
    assert optimizer.not_counted(file) == (("not-rushed", ("sam",)),)
    words = optimizer_report.as_text(file, found)
    assert words.startswith("OPEN: The OPTIMIZER does not count")
    assert words.index(WORDS) < words.index("SCOREs under the middle weights")
    assert "not-rushed: not feeling rushed is a must for sam" in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["not_counted"] == [{"want": "not-rushed", "persons": ["sam"]}]
    plain_first = cast("dict[str, Any]", optimizer_report.as_json(without, plain)["first"])
    assert plain_first["not_counted"] == []
    # A WANT that everybody holds at 0 asks nothing, and is not listed.
    shrugged = a_day(*EVERY, wants=(sam_likes, in_words(("sam", 0))))
    assert optimizer.not_counted(shrugged) == ()
    neutral = compiler.rank(shrugged)
    assert neutral is not None
    assert "does not count" not in optimizer_report.as_text(shrugged, neutral)


def test_a_seating_request_applies_to_every_plan_even_when_one_ranks_first_for_sure() -> None:
    words = 'Only split up if Sam gets the seat marked "A".'
    seats = {
        **in_words(("sam", 10), ("alex", "like"), words=words),
        "name": "a seat together",
        "id": "seats",
    }
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, seats))
    found = optimizer.rank(file)
    assert found is not None and found.sure
    assert compiler.rank(file) == found
    text = optimizer_report.as_text(file, found)
    before, _ = text.split("SCOREs under the middle weights", 1)
    assert before.startswith("OPEN: The OPTIMIZER does not count")
    assert "seats: a seat together is a must for sam" in before
    assert "alex likes it" in before
    assert r"Only split up if Sam gets the seat marked \"A\"." in before
    assert before.index("seats:") < before.index(REVIEW)
    assert "first for sure" not in before
    assert before.count("Only split up") == 1


@pytest.mark.parametrize("degree", [10, -10, "like", "dislike", 0])
def test_each_ranking_distinguishes_a_requirement_from_a_preference(degree: int | str) -> None:
    # Both have a seat. The FILE cannot check whether both can use the equipment.
    request = {
        **in_words(("sam", degree), words="We take turns at the printing press."),
        "id": "turns",
        "name": "taking turns",
    }
    file = asked(
        a_day(*EVERY, wants=(ALEX_WANTS_ONE, request)),
        variant("print", ("at-art", "art", ("sam", "alex"))),
    )
    ranked = compiler.rank(file)
    beside = compiler.side_by_side(file)
    assert ranked is not None and ranked.sure and optimizer.rank(file) == ranked
    assert optimizer.side_by_side(file) == beside
    pinned = beside[0].found
    assert isinstance(pinned, optimizer.Ranked) and pinned.sure
    text = optimizer_report.as_text(file, ranked, variants=beside)
    trip, printing = text.split("VARIANT print:", 1)
    for section in (trip.split("SCOREs under", 1)[0], printing):
        if degree in (10, -10):
            assert REVIEW in section and "first for sure" not in section
            assert "weights" in section
        else:
            assert REVIEW not in section and "first for sure" in section
    first = cast("dict[str, Any]", optimizer_report.as_json(file, ranked)["first"])
    assert first["sure"] is True


def test_a_single_plan_can_still_miss_a_requirement() -> None:
    file = a_day(*EVERY, wants=(ALEX_WANTS_ONE, SAM_MUST), locks=(lock("art", "alex"),))
    ranked = compiler.rank(file)
    assert ranked is not None and ranked.alone and optimizer.rank(file) == ranked
    text = optimizer_report.as_text(file, ranked)
    assert "Only this plan passes the checks and holds nothing needless. " + REVIEW in text


def test_the_optimizer_shows_the_request_before_suggesting_a_fix() -> None:
    never = must("museum", never=["alex"])
    file = a_day(*EVERY, wants=(never, SAM_MUST), locks=(lock("art", "alex"),))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    repair = compiler.repair(file)
    assert repair.fixes and optimizer.repair(file) == repair
    text = optimizer_report.as_text(file, found, repair)
    assert text.index(WORDS) < text.index("Fix 1:")
    assert text.startswith("No plan of the TRIP works.")
    fix = text.split("Fix 1:", 1)[1].split("The COMPILER's report", 1)[0]
    assert REVIEW in fix and "first for sure" not in fix


def test_a_ranking_may_name_it_and_weighs_the_other_wants_by_it() -> None:
    # Sam ranks not feeling rushed above the museums. The OPTIMIZER weighs Sam's like of a
    # museum by that ranking, and counts nothing of the words.
    sam_likes = must("museum", "alex", likes=["sam"])
    wants = (sam_likes, in_words(("sam", "like")))
    file = a_day(*EVERY, wants=wants, locks=(ranks("sam", "not-rushed", "museum"),))
    found = optimizer.rank(file, 2)
    assert found is not None
    assert compiler.rank(file, 2) == found
    plain = optimizer.rank(a_day(*EVERY, wants=wants), 2)
    assert plain is not None
    assert found.who == plain.who
    assert optimizer.not_counted(file) == (("not-rushed", ("sam",)),)
