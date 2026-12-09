"""A limit from below, as the seventh CONSTRAINT says: each PERSON for whom it is a must takes
part in at least so many OPTIONs that SATISFY another WANT. Another OPTION outside the FILE
makes up what they lack, unless a limit on the times of that WANT does not allow it."""

import json
from typing import Any

import pytest

from agloe import answers, compiler, optimizer, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, load
from tests.stories import EXAMPLES, every, satisfies

MUSEUMS = EXAMPLES / "at-least-two-museums"
AT = "2027-05-07T09:02:00-05:00[America/Chicago]"


def story(name: str) -> dict[str, Any]:
    """One FILE of the story about at least two museums, as a document."""
    document: dict[str, Any] = json.loads((MUSEUMS / f"{name}.json").read_text())
    return document


def limit(name: str, at: str, times: int, degree: int | str = 10) -> dict[str, Any]:
    """A WANT with a limit on museum visits for Sam: ``at`` is at_most or at_least."""
    holder = {"person": "sam", "degree": degree, "by": "sam", "at": AT}
    asks = {at: {"times": times, "of": "museum"}}
    return {"id": name, "name": name, "itinerary": asks, "holders": [holder], "by": "sam", "at": AT}


def both(file: File) -> Report:
    """The report, which the reference checker and the solver agree on."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def test_two_museum_visits_meet_it() -> None:
    found = both(load(story("works")))
    assert found.answer is Answer.FEASIBLE
    steps = [(step.option, step.persons) for step in found.itinerary if step.option]
    assert [option for option, _ in steps] == ["art", "field"]


def test_one_visit_that_fits_is_not_enough_where_the_set_is_complete() -> None:
    found = both(load(story("cannot-work")))
    assert found.answer is Answer.INFEASIBLE
    assert set(found.conflict) == {
        "art-time",
        "art-length",
        "field-time",
        "field-length",
        "adler-time",
        "every-museum",
        "two-museums",
    }


def test_another_museum_makes_up_what_sam_lacks() -> None:
    found = both(load(story("depends-on-another-museum")))
    assert found.answer is Answer.UNDETERMINED
    ((needed,),) = found.missing
    assert (needed.unknown.what, needed.unknown.want, needed.unknown.person) == (
        "another option",
        "museum",
        "sam",
    )
    file = load(story("depends-on-another-museum"))
    said = report.as_text(file, found)
    assert (
        "The trip works if another OPTION that SATISFIES a museum visit is found for Sam." in said
    )
    assert (
        " For a PERSON who has to take part in at least so many OPTIONs that SATISFY a WANT, as"
        " many are found as they lack." in said
    )


def test_a_listed_visit_that_might_be_a_museum_comes_first() -> None:
    found = both(load(story("depends-on-the-planetarium")))
    assert found.answer is Answer.UNDETERMINED
    ((needed,),) = found.missing
    assert (needed.unknown.what, needed.unknown.option, needed.unknown.want) == (
        "satisfies",
        "adler",
        "museum",
    )


def test_more_than_a_limit_from_above_allows_cannot_be_found_elsewhere() -> None:
    """At least three, and at most two: no OPTION outside the FILE helps. At least two and at
    most two: one more visit outside the FILE does."""
    document = story("depends-on-another-museum")
    document["wants"][1] = limit("two-museums", "at_least", 3)
    document["wants"].append(limit("few", "at_most", 2))
    found = both(load(document))
    assert found.answer is Answer.INFEASIBLE
    assert {"two-museums", "few"} <= set(found.conflict)
    document["wants"][1] = limit("two-museums", "at_least", 2)
    assert both(load(document)).answer is Answer.UNDETERMINED


def test_at_least_one_asks_what_a_must_asks() -> None:
    """One visit fits, so at least one museum visit is met, as a must on a museum visit is."""
    document = story("cannot-work")
    document["wants"][1] = limit("a-museum", "at_least", 1)
    found = both(load(document))
    must = story("cannot-work")
    must["wants"] = [{**must["wants"][0], "holders": [{**must["wants"][1]["holders"][0]}]}]
    assert found.answer is both(load(must)).answer is Answer.FEASIBLE
    assert len(found.itinerary) == len(both(load(must)).itinerary) == 1


def test_four_of_three_cannot_work() -> None:
    document = story("works")
    document["wants"][1] = limit("four-museums", "at_least", 4)
    document["facts"].append(every("museum"))
    assert both(load(document)).answer is Answer.INFEASIBLE


def test_a_visit_that_might_be_a_museum_counts_only_where_it_does() -> None:
    """A limit from above on the same WANT makes the unknown pair turn out either way."""
    document = story("depends-on-the-planetarium")
    document["wants"].append(limit("few", "at_most", 3))
    found = both(load(document))
    assert found.answer is Answer.UNDETERMINED
    document["facts"].append(satisfies("adler", "museum", 0))
    assert both(load(document)).answer is Answer.UNDETERMINED


def test_a_like_of_it_is_kept_where_a_plan_can() -> None:
    document = story("works")
    document["wants"][1] = limit("two-museums", "at_least", 2, degree="like")
    file = load(document)
    ranked = optimizer.rank(file)
    assert ranked is not None and compiler.rank(file) == ranked
    assert ranked.keeps == (("two-museums", "sam"),)
    assert [persons for persons in ranked.who] == [("sam",), ("sam",), ()]


@pytest.mark.parametrize(
    ("asks", "problem"),
    [
        ({"times": 0, "of": "museum"}, "/wants/1/itinerary"),
        ({"times": 2, "of": "two-museums"}, "/wants/1: no OPTION delivers two-museums"),
        ({"times": 2, "of": "opera"}, "/wants/1"),
    ],
)
def test_a_limit_from_below_counts_something_an_option_delivers(
    asks: dict[str, Any], problem: str
) -> None:
    document = story("works")
    document["wants"][1]["itinerary"] = {"at_least": asks}
    with pytest.raises(FileError) as refused:
        load(document)
    assert any(problem in each for each in refused.value.problems)
