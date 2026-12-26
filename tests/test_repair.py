"""Repair: where no plan of a TRIP works, the OPTIMIZER finds the smallest ways out of LOCKs."""

import json
import random
from itertools import combinations
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import compiler, optimizer, optimizer_report
from agloe.answers import Answer
from agloe.cli import main
from agloe.file import Booking, File, load
from agloe.optimizer import Repair
from agloe.reference import any_works, worst_case
from tests.stories import (
    booking,
    cutoff,
    every,
    every_right,
    lasts,
    lock,
    made,
    must,
    needs_right,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip_document,
    trip_ends,
)


def morning(*decisions: Any, facts: Any = (), wants: Any = ()) -> Any:
    """Alex and Sam's morning at the tower. The visit runs from 10:00 am to noon, and the boat
    tour from 11:00 am to noon. The FILE says nothing of when the cafe opens. Nothing is
    LOCKed, unless a DECISION says so."""
    facts_of = [starts_at("visit", 10), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    facts_of += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts_of += [lasts("cafe", "PT1H"), cutoff("cafe", "PT0S")]
    options = [stays("visit", "tower"), stays("boat", "tower"), stays("cafe", "tower")]
    document = trip_document(["alex", "sam"], ["tower"], options, facts_of, list(decisions))
    document["facts"] += list(facts)
    document["wants"] += list(wants)
    return document


def a_morning(*decisions: Any, facts: Any = (), wants: Any = ()) -> File:
    return load(morning(*decisions, facts=facts, wants=wants))


# Alex and Sam have tickets for the boat tour, and both are LOCKed into it. Alex is also LOCKed
# into the visit, which runs until noon. Alex cannot be in both.
ON_THE_BOAT = lock("boat", "alex", "sam")
AT_THE_VISIT = lock("visit", "alex")
TICKETS = booking("boat", "alex", "sam", id="tickets")


def repaired(file: File, fixes: int = 3) -> Repair:
    """The fixes, which the OPTIMIZER and the COMPILER find alike."""
    found = optimizer.repair(file, fixes)
    assert compiler.repair(file, fixes) == found
    return found


def taken_out(repair: Repair) -> list[tuple[tuple[str, tuple[str, ...]], ...]]:
    return [fix.out for fix in repair.fixes]


def test_a_fix_takes_a_person_out_of_a_lock_and_keeps_it_for_the_others() -> None:
    file = a_morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    assert compiler.check(file).answer is Answer.INFEASIBLE
    found = repaired(file, fixes=10)
    assert found.unlocked is Answer.FEASIBLE
    # Taking Alex out of the visit changes one LOCK. Taking Alex out of the boat tour changes
    # its LOCK and leaves the tickets unused for Alex: two changes. Sam stays on the boat.
    first, second = found.fixes
    assert (first.out, first.unused, first.affected, first.changes) == (
        (("lock-visit", ("alex",)),),
        (),
        ("alex",),
        1,
    )
    assert (second.out, second.unused, second.affected, second.changes) == (
        (("lock-boat", ("alex",)),),
        ("tickets",),
        ("alex",),
        2,
    )
    # Each with the plan that comes first for the TRIP with the fix.
    assert first.first.who == ((), ("alex", "sam"), ())
    assert second.first.who == (("alex",), ("sam",), ())
    assert first.first.sure and second.first.sure


def test_a_fix_holds_nothing_needless() -> None:
    # Taking Sam off the boat as well as Alex changes nothing that helps, and taking Sam
    # alone helps nothing.
    file = a_morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    assert ("lock-boat", ("alex", "sam")) not in [
        each for fix in repaired(file, fixes=10).fixes for each in fix.out
    ]
    assert len(repaired(file, fixes=10).fixes) == 2


def test_the_report_gives_as_many_fixes_as_asked_for() -> None:
    file = a_morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    assert taken_out(repaired(file, fixes=1)) == [(("lock-visit", ("alex",)),)]


def test_a_lock_with_nobody_left_is_undone_whole() -> None:
    # The TRIP ends at 11:30 am, before the boat tour comes back.
    file = a_morning(ON_THE_BOAT, trip_ends(11, 30), facts=[TICKETS])
    (fix,) = repaired(file).fixes
    assert (fix.out, fix.unused, fix.affected, fix.changes) == (
        (("lock-boat", ("alex", "sam")),),
        ("tickets",),
        ("alex", "sam"),
        2,
    )
    assert fix.first.who == ((), (), ())


ART = must("art", likes=["alex"])
WATER = must("water", likes=["alex", "sam"])
THE_VISIT_HAS_ART = satisfies("visit", "art")
THE_BOAT_IS_ON_THE_WATER = satisfies("boat", "water")
MUSEUM_TICKET = booking("visit", "alex", id="museum-ticket")


def test_fixes_that_count_the_same_come_in_the_order_of_their_plans() -> None:
    facts = [TICKETS, MUSEUM_TICKET, THE_VISIT_HAS_ART, THE_BOAT_IS_ON_THE_WATER]
    wants = [ART, WATER]
    # Each fix now leaves one BOOKING unused: two changes, and Alex alone affected. Alex
    # would rather see the art than be on the water, so the fix that keeps the visit for
    # Alex comes first.
    art_first = a_morning(
        ON_THE_BOAT, AT_THE_VISIT, ranks("alex", "art", "water"), facts=facts, wants=wants
    )
    found = repaired(art_first)
    assert taken_out(found) == [(("lock-boat", ("alex",)),), (("lock-visit", ("alex",)),)]
    assert [fix.changes for fix in found.fixes] == [2, 2]
    water_first = a_morning(
        ON_THE_BOAT, AT_THE_VISIT, ranks("alex", "water", "art"), facts=facts, wants=wants
    )
    assert taken_out(repaired(water_first)) == [
        (("lock-visit", ("alex",)),),
        (("lock-boat", ("alex",)),),
    ]
    # Where the plans tie, the LOCK listed first in the FILE comes first.
    tied = a_morning(
        ON_THE_BOAT, AT_THE_VISIT, ranks("alex", ["art", "water"]), facts=facts, wants=wants
    )
    assert taken_out(repaired(tied)) == [(("lock-boat", ("alex",)),), (("lock-visit", ("alex",)),)]


def test_the_decisions_of_a_fix_make_its_plan_work() -> None:
    document = morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    file = load(document)
    for number, fix in enumerate(repaired(file).fixes):
        shape = cast(
            dict[str, Any],
            optimizer_report.as_json(file, compiler.check(file), Repair((fix,), Answer.FEASIBLE)),
        )
        suggested = shape["repair"]["fixes"][0]["decisions"]
        decisions = list(document["decisions"])
        for count, decision in enumerate(suggested):
            written = {"id": f"fix-{number}-{count}", **decision}
            if "undoes" in written:
                written["why"] = "The visit runs until noon"
            decisions.append(made(written, document["persons"][0]["id"]))
        mended = load({**document, "decisions": decisions})
        ranked = compiler.rank(mended, 1)
        assert ranked is not None
        assert ranked.who == fix.first.who


def test_no_fix_helps_where_the_trip_fails_with_every_lock_undone() -> None:
    # Alex has to swim, and nothing here is a swim.
    swim = must("swim", "alex")
    file = a_morning(ON_THE_BOAT, facts=[every("swim")], wants=[swim])
    assert compiler.check(file).answer is Answer.INFEASIBLE
    assert repaired(file) == Repair((), Answer.INFEASIBLE)
    # A TRIP with no LOCK has nobody to take out of one.
    unlocked = a_morning(facts=[every("swim")], wants=[swim])
    assert repaired(unlocked) == Repair((), None)
    # Alex has to have a coffee, and nobody knows when the cafe opens: with every LOCK undone,
    # the TRIP is UNDETERMINED.
    coffee = must("coffee", "alex")
    facts = [satisfies("cafe", "coffee"), every("coffee")]
    waiting = a_morning(ON_THE_BOAT, AT_THE_VISIT, facts=facts, wants=[coffee])
    assert compiler.check(waiting).answer is Answer.INFEASIBLE
    assert repaired(waiting) == Repair((), Answer.UNDETERMINED)


def test_too_many_sets_to_try(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(optimizer, "MOST_FIXES_TO_TRY", 1)
    file = a_morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    with pytest.raises(optimizer.TooLarge):
        optimizer.repair(file)


# The report.

WORDS = """\
No plan of the TRIP works. Each fix below takes PERSONs out of LOCKs so that one does, the \
fewest changes first, and then the fewest PERSONs affected. Each LOCK that a fix touches is a \
change, and so is each BOOKING that it leaves unused. Where a fix leaves PERSONs in a LOCK, \
undoing that LOCK whole works too. The PERSONs of each LOCK accept a fix or decline it. No WANT \
is recorded. This order says nothing about which plan the travelers prefer.

Fix 1: take alex out of lock-visit
  1 change and 1 PERSON affected. It touches lock-visit.
  The DECISIONs that would make it: undo lock-visit.
  With it, this plan works.
  boat: alex and sam
  No traveler has a SCORE. The total is 0.

Fix 2: take alex out of lock-boat
  2 changes and 1 PERSON affected. It touches lock-boat, and leaves tickets unused.
  The DECISIONs that would make it: undo lock-boat and LOCK sam into boat.
  With it, this plan works.
  visit: alex
  boat: sam
  No traveler has a SCORE. The total is 0.

The COMPILER's report on the TRIP:

INFEASIBLE: this trip cannot work.
"""


def run(document: Any, tmp_path: Path, *flags: str) -> tuple[int, str]:
    path = tmp_path / "morning.json"
    path.write_text(json.dumps(document))
    ended = main(["optimize", str(path), *flags])
    return ended, path.name


def test_the_report_in_words_gives_the_fixes_before_the_compilers_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    ended, _ = run(document, tmp_path)
    printed = capsys.readouterr().out
    assert ended == 1
    assert printed.startswith(WORDS)
    file = load(document)
    found = compiler.check(file)
    assert printed == optimizer_report.as_text(file, found, repaired(file))


def test_the_report_in_words_says_why_there_is_no_fix() -> None:
    swim, coffee = must("swim", "alex"), must("coffee", "alex")
    cases = [
        (
            a_morning(ON_THE_BOAT, facts=[every("swim")], wants=[swim]),
            "No plan of the TRIP works, and no fix that takes PERSONs out of LOCKs helps: with"
            " every LOCK undone, the TRIP is still INFEASIBLE.",
        ),
        (
            a_morning(facts=[every("swim")], wants=[swim]),
            "No plan of the TRIP works, and no fix that takes PERSONs out of LOCKs helps: the"
            " TRIP has no LOCK.",
        ),
        (
            a_morning(
                ON_THE_BOAT,
                AT_THE_VISIT,
                facts=[satisfies("cafe", "coffee"), every("coffee")],
                wants=[coffee],
            ),
            "No plan of the TRIP works, and no fix that takes PERSONs out of LOCKs makes one work"
            " for sure: with every LOCK undone, the TRIP is UNDETERMINED. No plan works for sure"
            " until more is found out.",
        ),
    ]
    for file, said in cases:
        words = optimizer_report.as_text(file, compiler.check(file), repaired(file))
        assert words.startswith(f"{said}\n\nThe COMPILER's report on the TRIP:\n\nINFEASIBLE:")


def test_the_report_as_json_has_the_fixes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS])
    ended, _ = run(document, tmp_path, "--json")
    printed = json.loads(capsys.readouterr().out)
    assert ended == 1
    assert list(printed) == ["answer", "first", "repair", "report"]
    assert (printed["answer"], printed["first"]) == ("INFEASIBLE", None)
    # Neither holds a WANT, so neither has a SCORE.
    nobody: list[object] = []
    assert printed["repair"] == {
        "fixes": [
            {
                "out": [{"lock": "lock-visit", "persons": ["alex"]}],
                "unused": [],
                "changes": 1,
                "affected": ["alex"],
                "decisions": [{"undoes": "lock-visit"}],
                "first": {
                    "sure": True,
                    "plan": [{"option": "boat", "persons": ["alex", "sam"]}],
                    "keeps": [],
                    "spends": [],
                    "starts": [],
                    "shortfall": "0",
                    "scores": nobody,
                    "total": "0",
                    "far_behind": [],
                },
            },
            {
                "out": [{"lock": "lock-boat", "persons": ["alex"]}],
                "unused": ["tickets"],
                "changes": 2,
                "affected": ["alex"],
                "decisions": [{"undoes": "lock-boat"}, {"lock": "boat", "persons": ["sam"]}],
                "first": {
                    "sure": True,
                    "plan": [
                        {"option": "visit", "persons": ["alex"]},
                        {"option": "boat", "persons": ["sam"]},
                    ],
                    "keeps": [],
                    "spends": [],
                    "starts": [],
                    "shortfall": "0",
                    "scores": nobody,
                    "total": "0",
                    "far_behind": [],
                },
            },
        ],
        "unlocked": "FEASIBLE",
    }
    # An UNDETERMINED TRIP gets no fix: its report says what would have to be found out.
    coffee = [satisfies("cafe", "coffee"), every("coffee")]
    waiting = morning(facts=coffee, wants=[must("coffee", "alex")])
    run(waiting, tmp_path, "--json")
    printed = json.loads(capsys.readouterr().out)
    assert (printed["answer"], "repair" in printed) == ("UNDETERMINED", False)


def test_too_many_sets_to_try_ends_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(optimizer, "MOST_FIXES_TO_TRY", 1)
    ended, _ = run(morning(ON_THE_BOAT, AT_THE_VISIT, facts=[TICKETS]), tmp_path, "--json")
    assert ended == 2
    assert json.loads(capsys.readouterr().out) == {
        "too_many_plans": "this TRIP has too many sets of PERSONs in LOCKs for the OPTIMIZER to"
        " try one by one"
    }


def three_at_the_tower(decisions: Any, facts: Any) -> File:
    """Alex, Sam and Jo at the tower: the visit from 10:00 am to noon, the boat tour from
    11:00 am to noon and the cafe from 11:30 am to 12:30 pm."""
    stated = [starts_at("visit", 10), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    stated += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    stated += [starts_at("cafe", 11, 30), lasts("cafe", "PT1H"), cutoff("cafe", "PT0S")]
    options = [stays("visit", "tower"), stays("boat", "tower"), stays("cafe", "tower")]
    people = ["alex", "sam", "jo"]
    return load(trip_document(people, ["tower"], options, [*stated, *facts], list(decisions)))


def test_the_search_finds_what_trying_every_set_finds() -> None:
    """The search leaves out sets that hold a fix or count too much. Trying every set of
    PERSONs in LOCKs finds the same fixes, counted the same."""
    chance = random.Random(7)
    tried = 0
    while tried < 8:
        decisions: list[Any] = []
        facts: list[Any] = []
        for option in ("visit", "boat", "cafe"):
            locked = [person for person in ("alex", "sam", "jo") if chance.random() < 0.5]
            if locked:
                decisions.append({"id": f"lock-{option}", "lock": option, "persons": locked})
            bought = [person for person in ("alex", "sam", "jo") if chance.random() < 0.3]
            if bought:
                facts.append(booking(option, *bought, id=f"{option}-ticket"))
        file = three_at_the_tower(decisions, facts)
        if compiler.check(file).answer is not Answer.INFEASIBLE:
            continue
        tried += 1
        pairs = optimizer.lock_pairs(file)
        works: dict[tuple[int, ...], bool] = {}
        for size in range(len(pairs) + 1):
            for chosen in combinations(range(len(pairs)), size):
                fixed = optimizer.taken_out(file, [pairs[each] for each in chosen])
                works[chosen] = any_works(fixed, worst_case(fixed))
        smallest = [
            chosen
            for chosen, it_works in works.items()
            if it_works and not any(works[tuple(x for x in chosen if x != y)] for y in chosen)
        ]
        counts = sorted(_counted(file, [pairs[each] for each in chosen]) for chosen in smallest)
        for fixes in (1, 3, 10):
            found = repaired(file, fixes)
            taken = [
                tuple(
                    sorted(pairs.index((lock, person)) for lock, out in fix.out for person in out)
                )
                for fix in found.fixes
            ]
            assert all(each in smallest for each in taken)
            assert [(fix.changes, len(fix.affected)) for fix in found.fixes] == counts[:fixes]


def _counted(file: File, pairs: list[tuple[str, str]]) -> tuple[int, int]:
    """A fix's changes and the PERSONs it affects, counted as the rules say."""
    options = {each.id: each.option for each in file.locks}
    unused = {
        fact.id
        for fact in file.facts
        if isinstance(fact, Booking)
        and any(options[lock] in fact.options and person in fact.covers for lock, person in pairs)
    }
    return len({lock for lock, _ in pairs}) + len(unused), len({person for _, person in pairs})


def test_leaving_a_group_lock_can_keep_both_reservations() -> None:
    facts: list[Any] = []
    wants: list[Any] = []
    for hour, dinner, person in [(19, "early", "alex"), (21, "late", "sam")]:
        facts += [
            starts_at(dinner, hour),
            lasts(dinner, "PT1H"),
            cutoff(dinner, "PT0S"),
            needs_right(dinner),
            every_right(dinner),
            booking(dinner, person, id=f"table-{person}"),
            satisfies(dinner, f"meal-{person}"),
            every(f"meal-{person}"),
        ]
        wants.append(must(f"meal-{person}", person))
    together = {"id": "together", "lock": ["early", "late"], "persons": ["alex", "sam"]}
    options = [stays(dinner, "cafe") for dinner in ("early", "late")]
    file = load(
        trip_document(
            ["alex", "sam"], ["cafe"], options, facts, [together], wants=wants, rights=True
        )
    )
    found = compiler.check(file)
    assert found.answer is Answer.INFEASIBLE
    fixes = repaired(file)
    assert len(fixes.fixes) == 2
    for fix in fixes.fixes:
        assert fix.first.who == (("alex",), ("sam",))
        assert fix.unused == ()
        assert fix.changes == 1
    words = optimizer_report.as_text(file, found, fixes)
    assert "leaves table-" not in words
    assert "undoing that LOCK whole works too" not in words
