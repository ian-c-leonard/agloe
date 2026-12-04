"""Where the search for the smallest sets of unknown FACTs asks all the questions it may.

The report then names one set that is enough, from which no FACT can be left out, and says
that a set with fewer FACTs may be enough as well. The rules page says how that set is found.
"""

from dataclasses import replace
from itertools import product
from random import Random

import pytest

from agloe import answers, compiler
from agloe.answers import Answer
from agloe.file import File
from agloe.reference import Unknown, itineraries, unknowns, with_these_at_best
from agloe.report import as_json, as_text
from tests.stories import lets_in, lock, must, satisfies, stays, trip
from tests.test_objects import NEW, a_trip_with_objects, asked, at, carried_by_alex

LESS = {
    "hands over": ["does not keep or carry", "does not keep", "does not carry"],
    "does not keep or carry": ["does not keep", "does not carry"],
    "keeps": ["does not carry"],
    "carries": ["does not keep"],
}


def enough(file: File, named: tuple[Unknown, ...]) -> bool:
    return bool(itineraries(file, with_these_at_best(file, named)))


def test_with_no_questions_left_a_report_names_one_set_with_nothing_to_spare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On random trips with OBJECTs, the search for the smallest sets may ask nothing. The
    one set named is enough, none of its FACTs and none of its new things can be left out,
    and none of its FACTs can give way to one that says less. It asks for as many new things
    as the smallest sets do, and it holds as many FACTs as they do or more. The COMPILER
    names the same set."""
    rng = Random(5150)
    checked = larger = weakened = with_new = by_the_compiler = 0
    for number in range(160):
        file = a_trip_with_objects(rng, most=1, leave_out=0.08)
        monkeypatch.setattr(answers, "QUESTIONS", 10**9)
        smallest = answers.check(file)
        if smallest.answer is not Answer.UNDETERMINED:
            continue
        assert not smallest.smaller_may_exist
        monkeypatch.setattr(answers, "QUESTIONS", 0)
        found = answers.check(file)
        assert found.smaller_may_exist
        [named] = asked(found)
        assert enough(file, named)
        for left_out in named:
            assert not enough(file, tuple(each for each in named if each != left_out))
        listed = set(unknowns(file))
        for said in named:
            for what in LESS.get(said.what, []):
                less = replace(said, what=what)
                if less in listed:
                    weakened += 1
                    assert not enough(file, tuple(less if u == said else u for u in named))
        new = [u for u in named if u.what in NEW]
        first = asked(smallest)[0]
        assert len(new) == len([u for u in first if u.what in NEW])
        assert len(named) >= len(first)
        checked += 1
        larger += len(named) > len(first)
        with_new += bool(new)
        if number % 4 == 0:
            assert compiler.check(file) == found
            by_the_compiler += 1
    assert checked > 60
    assert larger > 3
    assert weakened > 2
    assert with_new > 5
    assert by_the_compiler > 15


def test_one_set_is_for_the_fewest_new_things_where_the_bound_says_more() -> None:
    """Alex wants a view and Jo must not have one, and both are LOCKed into the tour. Nobody
    said whether the tour has a view. In the upper bound it does for Alex and does not for
    Jo, but no possible world is like that. So no set of FACTs about the tour is enough by
    itself. The one set named says that the tour has no view, and asks for another OPTION for
    Alex, as the smallest set does."""
    options = [stays("tour", "hill")]
    wants = [must("view", "alex", never=["jo"])]
    facts = [*at("tour", 10)]
    file = trip(["alex", "jo"], ["hill"], options, facts, [lock("tour", "alex", "jo")], wants=wants)
    smallest = answers.check(file)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(answers, "QUESTIONS", 0)
        found = answers.check(file)
        assert compiler.check(file) == found
    assert found.smaller_may_exist
    assert asked(found) == asked(smallest)[:1]
    assert [u.what for u in asked(found)[0]] == ["does not satisfy", "another option"]


def test_a_cloakroom_and_a_gallery_with_few_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    """The story of the cloakroom and the gallery has eighty-one smallest sets. With five
    questions the search finds none of them, and the report names one set of the same size.
    The words and the JSON say that a set with fewer FACTs may be enough as well."""
    things = ["daypack", "camera", "stroller", "umbrella"]
    facts = [*at("cloakroom", 9), *at("gallery", 10), *carried_by_alex(things)]
    for thing in things:
        facts += lets_in(thing, "cloakroom")
    options = [stays("cloakroom", "museum"), stays("gallery", "museum")]
    file = trip(["alex"], ["museum"], options, facts, [lock("gallery", "alex")], objects=things)
    monkeypatch.setattr(answers, "QUESTIONS", 5)
    found = answers.check(file)
    either = [
        (
            Unknown("keeps", "cloakroom", about=thing),
            Unknown("carries", "cloakroom", about=thing),
            Unknown("does not refuse", "gallery", about=thing),
        )
        for thing in things
    ]
    [named] = asked(found)
    assert frozenset(named) in {frozenset(chosen) for chosen in product(*either)}
    words = as_text(file, found)
    assert (
        "The search for the smallest sets stopped after 5 questions. This set is enough, and"
        " no FACT can be left out of it. A set with fewer FACTs may be enough as well."
    ) in " ".join(line.strip() for line in words.splitlines())
    out = as_json(file, found)
    assert out["smaller_sets_may_exist"] is True
    monkeypatch.setattr(answers, "QUESTIONS", 10**9)
    every = answers.check(file)
    assert "smaller_sets_may_exist" not in as_json(file, every)
    assert "stopped after" not in as_text(file, every)


def test_satisfies_is_one_unknown_with_two_facts() -> None:
    """A FACT that an OPTION SATISFIES a WANT, and one that it does not, say different things
    about one unknown. The one set named holds one of them at most."""
    options = [stays("tour", "hill"), stays("lunch", "town")]
    wants = [must("view", "alex"), must("quiet", never=["alex"])]
    facts = [*at("tour", 10), *at("lunch", 13), satisfies("lunch", "view")]
    file = trip(["alex"], ["hill", "town"], options, facts, [lock("tour", "alex")], wants=wants)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(answers, "QUESTIONS", 0)
        found = answers.check(file)
    for named in asked(found):
        said = [(u.option, u.want) for u in named if u.what in ("satisfies", "does not satisfy")]
        assert len(said) == len(set(said))
        assert enough(file, named)
