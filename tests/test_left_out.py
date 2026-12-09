"""What the plan shown first leaves out, and why, as "What the plan shown first leaves out"
says: each like that it delivers nothing of and each dislike that it does not keep a PERSON
clear of, with the COMPILER's answer for the TRIP with it as a must or a must-not."""

import json
from datetime import date
from typing import Any, cast

from agloe import compiler, optimizer, optimizer_report
from agloe.answers import Answer
from agloe.file import File, Satisfies, load, read
from agloe.optimizer import LeftOut, asking, left_out, rank
from tests.stories import EXAMPLES, every, lock, must, satisfies

NIGHTS = EXAMPLES / "a-bed-each-night"
SATURDAY = date(2027, 5, 15).toordinal()


def both(file: File) -> tuple[LeftOut, ...]:
    """What the plan shown first leaves out, found by the rules and with the solver: the two
    agree."""
    ranked = rank(file)
    assert ranked is not None
    assert compiler.rank(file) == ranked
    found = left_out(file, ranked)
    assert compiler.left_out(file, ranked) == found
    assert compiler.left_out(file, ranked, jobs=2) == found
    return found


def test_a_night_without_a_bed_is_asked_as_a_must_of_its_own() -> None:
    """The plan shown first gives Jo no bed on Saturday: nobody has said whether the night
    boat has one. Saturday is asked as a WANT of its own, a must for Jo, and the TRIP with it
    works if the boat SATISFIES it. The inn and the cottage count on other nights, so they do
    not SATISFY it."""
    nights = read(NIGHTS / "three-nights.json")
    (found,) = both(nights)
    assert (found.person, found.want, found.dislike, found.days) == (
        "jo",
        "bed",
        False,
        (SATURDAY,),
    )
    assert found.why.answer is Answer.UNDETERMINED
    ((needed,),) = found.why.missing
    assert (needed.unknown.what, needed.unknown.option) == ("satisfies", "night-boat")
    assert needed.unknown.want == "bed@2027-05-15"
    asked = next(want for want in found.asked.wants if want.id == "bed@2027-05-15")
    assert asked.name == "a bed each night on Saturday 15 May 2027"
    assert asked.musts == ("jo",)
    # The inn's FACT is the same record for the night's WANT: it SATISFIES it at 0, as the
    # rules settle, since the inn counts on Friday.
    said = [
        fact
        for fact in found.asked.facts
        if isinstance(fact, Satisfies) and fact.want == "bed@2027-05-15"
    ]
    assert {(fact.option, fact.degree) for fact in said} == {
        ("inn-friday", 0),
        ("cottage-sunday", 0),
    }
    assert found.asked.settled == {"inn-friday@bed@2027-05-15", "cottage-sunday@bed@2027-05-15"}
    ranked = rank(nights)
    assert ranked is not None
    lines = optimizer_report.as_text(nights, ranked, left_out=[found]).split("\n")
    at = lines.index("  Jo likes a bed each night, on Saturday 15 May 2027: UNDETERMINED.")
    assert lines[at + 1] == (
        "    The trip works if The night boat to the island SATISFIES a bed each night on"
        " Saturday 15 May 2027."
    )
    first = cast(
        "dict[str, Any]", optimizer_report.as_json(nights, ranked, left_out=[found])["first"]
    )
    assert first["left_out"] == [
        {
            "person": "jo",
            "want": "bed",
            "dislike": False,
            "days": ["2027-05-15"],
            "report": {
                "answer": "UNDETERMINED",
                "missing": [
                    [
                        {
                            "what": "satisfies",
                            "option": "night-boat",
                            "want": "bed@2027-05-15",
                            "at_most": None,
                        }
                    ]
                ],
            },
        }
    ]


def test_a_night_that_nothing_can_give_a_bed_names_the_records_but_not_what_the_rules_settle() -> (
    None
):
    """Where the FILE states every OPTION with a bed, the boat has none for sure. The TRIP with
    Saturday's bed as a must is INFEASIBLE, and the records that conflict are that WANT and the
    FACT that the set is COMPLETE, the same record as for a bed each night. That the inn and
    the cottage count on other nights is no record, and no conflict names it."""
    document = json.loads((NIGHTS / "three-nights.json").read_text())
    document["facts"].append(every("bed"))
    nights = load(document)
    (found,) = both(nights)
    assert found.why.answer is Answer.INFEASIBLE
    assert set(found.why.conflict) == {"every-bed", "bed@2027-05-15"}
    ranked = rank(nights)
    assert ranked is not None
    lines = optimizer_report.as_text(nights, ranked, left_out=[found]).split("\n")
    at = lines.index("  Jo likes a bed each night, on Saturday 15 May 2027: INFEASIBLE.")
    assert lines[at + 1].startswith("    These ")
    assert "      every-bed: the FILE states every OPTION that SATISFIES a bed each night:" in [
        line[
            : len("      every-bed: the FILE states every OPTION that SATISFIES a bed each night:")
        ]
        for line in lines
    ]


def test_a_like_that_no_plan_can_have_names_what_rules_it_out() -> None:
    """Alex only likes deep-dish pizza, and is locked into the blues show. Only one plan works:
    the report says so. The plan leaves the pizza out, and the TRIP with it as a must for Alex
    is INFEASIBLE: dinner at the pizza place runs until 9:15 pm, and the show starts at 9."""
    pizza = read(EXAMPLES / "a-must" / "alex-only-likes-it.json")
    ranked = rank(pizza)
    assert ranked is not None and ranked.alone and ranked.sure
    (found,) = both(pizza)
    assert (found.person, found.want, found.days) == ("alex", "deep-dish", ())
    assert found.why.answer is Answer.INFEASIBLE
    assert {"deep-dish", "lock-show", "pizzeria-time", "show-time"} <= set(found.why.conflict)
    text = optimizer_report.as_text(pizza, ranked, left_out=[found])
    assert text.startswith(
        "This is the only plan that works and holds nothing needless, so it comes first for sure.\n"
    )
    assert "\n  Alex likes deep-dish pizza: INFEASIBLE.\n" in text
    first = cast("dict[str, Any]", optimizer_report.as_json(pizza, ranked)["first"])
    assert first["alone"] is True and first["left_out"] == []


def test_a_like_that_another_plan_has_is_feasible() -> None:
    """Sam chose the blues bar over dinner and the rooftop band, so the plan shown first has
    neither deep-dish pizza nor a view. Some plan that works has each."""
    evening = read(EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json")
    found = both(evening)
    assert [(each.want, each.why.answer) for each in found] == [
        ("deep-dish", Answer.FEASIBLE),
        ("view", Answer.FEASIBLE),
    ]
    ranked = rank(evening)
    assert ranked is not None and not ranked.alone
    lines = optimizer_report.as_text(evening, ranked, left_out=found).split("\n")
    assert (
        "  Sam likes deep-dish pizza: FEASIBLE. Some plan that works has it for Sam, and the"
        " OPTIMIZER puts this plan ahead of each such plan."
    ) in lines


def test_a_dislike_the_plan_does_not_keep_clear_of_is_asked_as_a_must_not() -> None:
    """Sam dislikes loud music, and the blues bar is loud. Sam is locked into the blues bar,
    so every plan has it. The TRIP with loud music as a must-not for Sam is INFEASIBLE: the
    LOCK and the FACT that the bar is loud rule it out, with the must-not that is asked."""
    document = json.loads(
        (EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json").read_text()
    )
    document["wants"].append(must("loud", dislikes=("sam",)))
    document["facts"] += [
        satisfies("blues-bar", "loud", 8),
        satisfies("rooftop-band", "loud", 0),
        satisfies("dinner-pizzeria", "loud", 0),
    ]
    document["decisions"].append(lock("blues-bar", "sam"))
    evening = load(document)
    found = both(evening)
    (loud,) = [each for each in found if each.want == "loud"]
    assert loud.dislike and loud.days == ()
    asked = next(want for want in loud.asked.wants if want.id == "loud")
    assert asked.must_nots == ("sam",) and asked.dislikes == ()
    assert loud.why.answer is Answer.INFEASIBLE
    assert set(loud.why.conflict) == {"blues-bar-gives-loud", "loud", "lock-blues-bar"}
    ranked = rank(evening)
    assert ranked is not None
    lines = optimizer_report.as_text(evening, ranked, left_out=found).split("\n")
    assert "  Sam dislikes loud: INFEASIBLE." in lines

    # Without the LOCK, Sam's choice of the blues bar weighs live blues, and nothing weighs
    # loud music yet: a plan keeps Sam clear of it, and the plan shown first is another.
    document["decisions"].pop()
    free = load(document)
    assert all(not each.dislike for each in both(free))


def test_asking_a_like_of_a_want_about_the_whole_itinerary_makes_it_a_must() -> None:
    """A like of a WANT that is not for each day is asked as the OPTIMIZER keeps one: a must
    for that PERSON, in place of the like."""
    evening = read(EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json")
    asked = asking(evening, "sam", "view")
    view = next(want for want in asked.wants if want.id == "view")
    assert view.musts == ("sam",) and view.likes == ()
    assert asked.settled == frozenset()
    assert optimizer.keeping(evening, [("view", "sam")]) == asked
