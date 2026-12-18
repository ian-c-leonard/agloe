"""A LOCK can list OPTIONs in order: the TRIP includes the first of them that is still possible,
where a plan that might work has the LOCK's PERSONs in it. Both checkers take the same one."""

import json
import random
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from agloe import answers, compiler, optimizer, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, asking, load, read
from tests.stories import (
    EXAMPLES,
    FOUND,
    cutoff,
    lasts,
    lock,
    needs_no_right,
    needs_right,
    offer,
    starts_at,
    stays,
    trip_document,
)

STORY = EXAMPLES / "the-first-table-still-free"
SOLD_OUT_AT = "2027-05-08T10:30:00-05:00[America/Chicago]"


def checked(file: File) -> Report:
    """The Report, which both checkers give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


def document(name: str) -> Any:
    return json.loads((STORY / f"{name}.json").read_text())


def text(file: File, found: Report) -> str:
    return report.as_text(file, found)


def test_the_lock_takes_the_first_it_lists_while_all_are_possible() -> None:
    file = load(document("all-three-free"))
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.firsts == (("lock-dinner", "steak-early"),)
    assert (
        "  lock-dinner takes Dinner at 7 pm on Saturday, the first it lists."
        in text(file, found).splitlines()
    )


def test_a_sold_out_option_moves_the_lock_on_to_the_next() -> None:
    """The 7 pm table is gone. A LOCK on it alone would leave no plan; the LOCK that lists it
    takes the 9 pm table, and the report names what ruled out the 7 pm one."""
    written = document("seven-is-gone")
    file = load(written)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert found.firsts == (("lock-dinner", "steak-late"),)
    assert (
        "  lock-dinner takes Dinner at 9 pm on Saturday. No plan that might work has Alex and"
        " Sam in Dinner at 7 pm on Saturday."
    ) in text(file, found).splitlines()
    assert report.as_json(file, found)["firsts"] == [
        {"lock": "lock-dinner", "takes": "steak-late", "not_possible": ["steak-early"]}
    ]

    written["decisions"][0]["lock"] = "steak-early"
    assert checked(load(written)).answer is Answer.INFEASIBLE


def test_a_report_on_a_list_says_what_the_trip_with_the_option_taken_says() -> None:
    """What the report says, apart from which OPTION each LOCK takes, is what it says of the
    FILE with a LOCK on that OPTION."""
    file = load(document("seven-is-gone"))
    found = checked(file)
    taken = file.taking(dict(found.firsts))
    assert replace(found, firsts=()) == answers.check(taken)


def test_nothing_still_possible_leaves_no_plan() -> None:
    file = load(document("all-are-gone"))
    found = checked(file)
    assert found.answer is Answer.INFEASIBLE
    assert found.firsts == ()
    assert {"early-sold-out", "late-sold-out", "sunday-sold-out", "lock-dinner"} <= set(
        found.conflict
    )


def test_the_last_list_can_drop_out_of_a_conflict_in_a_variant() -> None:
    pin = {"id": "seven", "lock": "steak-early", "persons": ["alex", "sam"]}
    question = json.dumps({"id": "try", "name": "Dinner at seven", "pins": [pin]})
    file = asking(load(document("all-are-gone")), [question])
    found = checked(file)
    assert "lock-dinner" in found.conflict
    (variant,) = found.variants
    pinned = file.supposing(file.variants[0])
    assert variant.report.answer is Answer.INFEASIBLE
    assert variant.report.conflict == checked(pinned.without("lock-dinner")).conflict
    assert set(variant.report.conflict) == {"early-needs-a-table", "early-sold-out", "seven"}
    for record in variant.report.conflict:
        assert (
            checked(pinned.without("lock-dinner").without(record)).answer is not Answer.INFEASIBLE
        )


def test_asking_about_a_skipped_table_shows_the_estimate_that_ruled_it_out() -> None:
    doc = document("all-three-free")
    doc["options"].append(stays("show", "river-north"))
    doc["facts"] += [
        starts_at("show", 20),
        lasts("show", "PT1H"),
        cutoff("show", "PT0S"),
        needs_no_right("show"),
    ]
    doc["decisions"].append(lock("show", "alex", "sam"))
    early = next(f for f in doc["facts"] if f["id"] == "early-length")
    early["source"] = {"text": "Usual time for dinner", "evidence": "estimated"}
    pin = {"id": "seven", "lock": "steak-early", "persons": ["alex", "sam"]}
    question = json.dumps({"id": "try", "name": "Before the show", "pins": [pin]})
    file = asking(load(doc), [question])
    result = checked(file)
    assert result.firsts == (("lock-dinner", "steak-late"),)
    assert "early-length" not in result.relies_on
    (earlier,) = result.variants
    assert earlier.report.answer is Answer.INFEASIBLE
    assert "early-length" in earlier.report.conflict
    assert "lock-dinner" not in earlier.report.conflict
    assert "Verify early-length (estimated" in text(file, result)
    assert report.as_json(file.supposing(file.variants[0]), earlier.report)["verify"] == [
        "early-length"
    ]

    early.update(duration="PT1H", source={"text": "One-hour menu", "evidence": "confirmed"})
    changed = asking(load(doc), [question])
    now = checked(changed)
    assert now.firsts == (("lock-dinner", "steak-early"),)
    assert now.variants[0].report.answer is Answer.FEASIBLE
    assert "Verify early-length" not in text(changed, now)


def test_a_report_that_might_work_says_which_option_it_is_about() -> None:
    """Nobody has said whether the 7 pm dinner needs a table, and no table is left. The LOCK
    takes it, since it might work, and the report says so. The FACT that it needs a table moves
    the LOCK on."""
    written = document("seven-is-gone")
    written["facts"] = [fact for fact in written["facts"] if fact["id"] != "early-needs-a-table"]
    file = load(written)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert found.firsts == (("lock-dinner", "steak-early"),)
    said = text(file, found)
    assert "What this report says is about the trip with the LOCK on that OPTION" in said

    written["facts"].append(
        {"id": "early-needs-a-table", "option": "steak-early", "needs_right": True, "at": FOUND}
    )
    assert checked(load(written)).firsts == (("lock-dinner", "steak-late"),)


def two_lists(first: str, second: str) -> File:
    """Alex and Sam each list the 7 pm table and then the 9 pm one, each in a LOCK of their own,
    in this order. One table is left at 7 pm, and the restaurant has no other."""
    written = document("all-three-free")
    for fact in written["facts"]:
        if fact["id"] == "early-tables":
            fact["offer"]["places"] = 1
    whole = {"rights_to": "steak-early", "offers": ["early-tables"]}
    written["facts"].append({"id": "no-other-table", "complete": whole, "at": FOUND})
    listed = ["steak-early", "steak-late"]
    at = "2027-05-08T10:00:00-05:00[America/Chicago]"
    written["decisions"] = [
        {"id": f"lock-{person}", "lock": listed, "persons": [person], "by": person, "at": at}
        for person in (first, second)
    ]
    return load(written)


def test_lists_take_theirs_in_the_files_order() -> None:
    """The LOCK written first takes the last table at 7 pm, and the other takes 9 pm."""
    assert checked(two_lists("alex", "sam")).firsts == (
        ("lock-alex", "steak-early"),
        ("lock-sam", "steak-late"),
    )
    assert checked(two_lists("sam", "alex")).firsts == (
        ("lock-sam", "steak-early"),
        ("lock-alex", "steak-late"),
    )


def test_a_variant_takes_its_own_first() -> None:
    """In a what-if, Sam is at a show at 9 pm on Saturday: the LOCK takes Sunday there, and
    still 9 pm in the TRIP."""
    written = document("seven-is-gone")
    written["options"].append({"id": "show", "name": "The late show", "place": "river-north"})
    written["facts"] += [
        {
            "id": "show-time",
            "option": "show",
            "starts_at": "2027-05-15T21:30:00-05:00[America/Chicago]",
            "at": FOUND,
        },
        {"id": "show-length", "option": "show", "duration": "PT1H", "at": FOUND},
        {"id": "show-open", "option": "show", "needs_right": False, "at": FOUND},
    ]
    pins = [{"id": "pin-show", "lock": "show", "persons": ["sam"]}]
    variant = {"id": "sam-at-the-show", "name": "Sam at the show", "pins": pins}
    file = asking(load(written), [json.dumps(variant)])
    found = checked(file)
    assert found.firsts == (("lock-dinner", "steak-late"),)
    (supposed,) = found.variants
    assert supposed.report.answer is Answer.FEASIBLE
    assert supposed.report.firsts == (("lock-dinner", "steak-sunday"),)


def test_weighing_a_listed_option_moves_the_lock_on() -> None:
    """Without the 9 pm table, the LOCK that lists it takes Sunday, so a plan still works. A
    LOCK on the 9 pm table alone would leave none."""
    written = document("seven-is-gone")
    file = load(written)
    weighed = optimizer.weigh(file)
    assert compiler.weigh(file) == weighed
    late = next(each for each in weighed.unavailable if each.about == ("option", "steak-late"))
    assert late.best is not None
    assert late.locks == ()

    written["decisions"][0]["lock"] = "steak-late"
    plain = load(written)
    late = next(
        each
        for each in optimizer.weigh(plain).unavailable
        if each.about == ("option", "steak-late")
    )
    assert late.best is None
    assert late.locks == ("lock-dinner",)


def test_a_fix_takes_the_persons_out_of_a_list() -> None:
    file = load(document("all-are-gone"))
    found = optimizer.repair(file, 3)
    assert compiler.repair(file, 3) == found
    assert [fix.out for fix in found.fixes] == [(("lock-dinner", ("alex", "sam")),)]


def test_the_plans_ranked_are_plans_with_the_option_taken() -> None:
    file = load(document("seven-is-gone"))
    ranked = optimizer.rank(file)
    assert ranked is not None
    assert compiler.rank(file) == ranked
    assert ranked.report.firsts == (("lock-dinner", "steak-late"),)


def a_random_morning(seed: int) -> File:
    """Alex and Sam's morning, with four OPTIONs at random hours, of which some need a right
    with a few places or none left, some do not, and of some nobody has said. One or two LOCKs
    list OPTIONs, for one of them or both."""
    chance = random.Random(seed)
    persons = ["alex", "sam"]
    names = ["a", "b", "c", "d"]
    facts: list[Any] = []
    for name in names:
        facts += [starts_at(name, chance.choice([9, 10, 11])), lasts(name, "PT1H")]
        facts.append(cutoff(name, "PT0S"))
        kind = chance.choice(["open", "places", "gone", "unsaid"])
        if kind == "open":
            facts.append(needs_no_right(name))
        elif kind == "places":
            facts += [needs_right(name), offer(name, chance.choice([1, 2]))]
        elif kind == "gone":
            gone: dict[str, Any] = {"rights_to": name, "offers": []}
            facts += [needs_right(name), {"id": f"{name}-gone", "complete": gone, "at": FOUND}]
    decisions: list[Any] = []
    for number in range(chance.choice([1, 2])):
        listed = chance.sample(names, chance.choice([2, 3]))
        who = chance.choice([["alex"], ["sam"], persons])
        decisions.append(
            {
                "id": f"list-{number}",
                "lock": listed,
                "persons": who,
                "by": who[0],
                "at": FOUND,
            }
        )
    options = [stays(name, "tower") for name in names]
    written = trip_document(persons, ["tower"], options, facts, decisions, rights=True)
    return load(written)


def by_definition(file: File) -> tuple[tuple[str, str], ...] | None:
    """The OPTION that each list takes, as the rules define it: of the choices of one OPTION
    for each list, in order, the first with which the reference checker does not find the
    TRIP INFEASIBLE. None where there is none."""
    firsts = file.firsts
    for choice in product(*(each.options for each in firsts)):
        taken = {each.id: option for each, option in zip(firsts, choice, strict=True)}
        if answers.check(file.taking(taken)).answer is not Answer.INFEASIBLE:
            return tuple(taken.items())
    return None


@pytest.mark.parametrize("seed", range(40))
def test_both_checkers_take_the_first_still_possible(seed: int) -> None:
    file = a_random_morning(seed)
    found = checked(file)
    expected = by_definition(file)
    if expected is None:
        assert found.answer is Answer.INFEASIBLE
        assert found.firsts == ()
        return
    assert found.firsts == expected
    assert replace(found, firsts=()) == answers.check(file.taking(dict(expected)))


def test_a_list_names_each_option_once(tmp_path: Path) -> None:
    written = document("all-three-free")
    written["decisions"][0]["lock"] = ["steak-early", "steak-early"]
    path = tmp_path / "twice.json"
    path.write_text(json.dumps(written))
    with pytest.raises(FileError):
        read(path)
