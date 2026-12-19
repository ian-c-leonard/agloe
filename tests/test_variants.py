"""A VARIANT is a what-if version of the TRIP, asked about with the FILE and never written in it:
the COMPILER checks it apart, with its PINs, and the OPTIMIZER shows it beside the TRIP."""

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import answers, compiler, optimizer, optimizer_report, report
from agloe.answers import Answer, Report, Supposed
from agloe.cli import main
from agloe.file import File, FileError, Lock, Variant, asking, load, read
from tests.stories import (
    EXAMPLES,
    cutoff,
    lasts,
    lock,
    needs_right,
    offer,
    starts_at,
    stays,
    trip_document,
)


def variant(id: str, *pins: tuple[str, str, tuple[str, ...]], name: str | None = None) -> Any:
    """A VARIANT with these PINs, each an id, an OPTION and the PERSONs who take part."""
    written = [
        {"id": pin, "lock": option, "persons": list(persons)} for pin, option, persons in pins
    ]
    return {"id": id, "name": name or id, "pins": written}


def morning_document(*decisions: Any) -> Any:
    """Alex and Sam's morning at the tower. The visit runs from 10:00 am to noon, and the boat
    tour from 11:00 am to noon. The FILE says nothing of when the cafe opens. Nothing is
    LOCKed, unless a DECISION says so."""
    facts = [starts_at("visit", 10), lasts("visit", "PT2H"), cutoff("visit", "PT0S")]
    facts += [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts += [lasts("cafe", "PT1H"), cutoff("cafe", "PT0S")]
    options = [stays("visit", "tower"), stays("boat", "tower"), stays("cafe", "tower")]
    return trip_document(["alex", "sam"], ["tower"], options, facts, list(decisions))


def a_morning(*decisions: Any) -> File:
    return load(morning_document(*decisions))


def asked(file: File, *variants: Any) -> File:
    """The FILE with these VARIANTs asked about, as a command is given them: JSON text."""
    return asking(file, [json.dumps(each) for each in variants])


THE_VISIT = variant("the-visit", ("pin-visit", "visit", ("alex", "sam")))
BOTH = variant("both", ("pin-both-visit", "visit", ("alex",)), ("pin-both-boat", "boat", ("alex",)))
THE_CAFE = variant("the-cafe", ("pin-cafe", "cafe", ("sam",)))
BLUES_FIRST = EXAMPLES / "an-evening-out" / "blues-first.json"
# Two evenings that Sam asks about with "blues first": one at the blues bar, and one with dinner
# before it.
EVENING = (
    variant(
        "the-blues-bar", ("pin-the-bar", "blues-bar", ("sam",)), name="Sam goes to the blues bar"
    ),
    variant(
        "dinner-first",
        ("pin-dinner", "dinner-pizzeria", ("sam",)),
        ("pin-the-bar-after-dinner", "blues-bar", ("sam",)),
        name="Dinner before the blues bar",
    ),
)


def checked_both_ways(file: File) -> Report:
    """The Report, which the reference checker and the COMPILER give alike."""
    found = answers.check(file)
    assert compiler.check(file) == found
    return found


# What a question asks.


def test_a_variant_comes_with_the_question_and_holds_its_pins() -> None:
    file = asked(a_morning(), THE_VISIT, BOTH)
    assert file.decisions == ()
    assert file.variants == (
        Variant("the-visit", "the-visit", (Lock("pin-visit", "visit", ("alex", "sam")),)),
        Variant(
            "both",
            "both",
            (Lock("pin-both-visit", "visit", ("alex",)), Lock("pin-both-boat", "boat", ("alex",))),
        ),
    )
    # The TRIP as a VARIANT supposes it: each PIN is one more LOCK, after those that hold.
    locked = asked(a_morning(lock("boat", "sam")), BOTH)
    supposed = locked.supposing(locked.variants[0])
    assert [each.id for each in supposed.locks] == ["lock-boat", "pin-both-visit", "pin-both-boat"]
    assert (supposed.variants, locked.without_variants().variants) == ((), ())


def test_a_file_never_holds_a_variant() -> None:
    with pytest.raises(FileError):
        a_morning(THE_VISIT)


def refused(file: File, *variants: Any) -> list[str]:
    with pytest.raises(FileError) as problems:
        asked(file, *variants)
    return list(problems.value.problems)


def test_a_pin_names_an_option_and_persons_of_the_file_with_an_id_of_its_own() -> None:
    morning = a_morning(lock("boat", "alex"))
    assert refused(morning, variant("v", ("pin", "ferry", ("alex",)))) == [
        "/variants/0/pins/0: ferry is not an OPTION in this FILE"
    ]
    assert refused(morning, THE_VISIT, variant("v", ("pin", "visit", ("kim",)))) == [
        "/variants/1/pins/0: kim is not a PERSON in this FILE"
    ]
    assert refused(morning, variant("v", ("visit", "visit", ("alex",)))) == [
        "/variants/0/pins/0: the id visit is used more than once"
    ]
    assert refused(morning, variant("lock-boat", ("pin", "visit", ("alex",)))) == [
        "/variants/0: the id lock-boat is used more than once"
    ]
    assert refused(morning, THE_VISIT, variant("w", ("pin-visit", "boat", ("alex",)))) == [
        "/variants/1/pins/0: the id pin-visit is used more than once"
    ]
    # A VARIANT has a name and one PIN or more, and a PIN names a PERSON or more, each once.
    wrongs: list[dict[str, Any]] = [
        {"id": "v", "pins": [{"id": "pin", "lock": "visit", "persons": ["alex"]}]},
        {"id": "v", "name": "v", "pins": []},
        {"id": "v", "name": " ", "pins": [{"id": "pin", "lock": "visit", "persons": ["alex"]}]},
        {"id": "v", "name": "v", "pins": [{"id": "pin", "lock": "visit", "persons": []}]},
        {"id": "v", "name": "v", "pins": [{"id": "p", "lock": "visit", "persons": ["sam", "sam"]}]},
    ]
    for wrong in wrongs:
        (problem,) = refused(morning, wrong)
        assert problem.startswith("/variants/0")


def test_a_variant_is_read_as_strictly_as_a_file() -> None:
    morning = a_morning()
    with pytest.raises(FileError) as unreadable:
        asking(morning, ['{"id": "v",'])
    (problem,) = unreadable.value.problems
    assert problem.startswith("/variants/0: not readable as JSON")
    with pytest.raises(FileError) as twice:
        asking(morning, ['{"id": "v", "id": "w", "name": "v", "pins": []}'])
    assert twice.value.problems[0] == "/variants/0: states id more than once"


# The check.


def test_each_variant_has_its_own_report_and_the_trip_keeps_its_own() -> None:
    file = asked(a_morning(), THE_VISIT, BOTH, THE_CAFE)
    found = checked_both_ways(file)
    # Nothing is LOCKed, so the TRIP works with nobody doing anything.
    assert (found.answer, found.itinerary) == (Answer.FEASIBLE, ())
    assert replace(found, variants=()) == checked_both_ways(file.without_variants())
    # Each VARIANT's report is the report on the TRIP as it supposes it.
    assert found.variants == tuple(
        Supposed(each.id, checked_both_ways(file.supposing(each))) for each in file.variants
    )
    visit, both, cafe = (each.report for each in found.variants)
    assert visit.answer is Answer.FEASIBLE
    assert [(step.option, step.persons) for step in visit.itinerary] == [("visit", ("alex", "sam"))]
    assert "pin-visit" in visit.relies_on
    # Alex cannot be in the visit and on the boat at once. The conflict names both PINs.
    assert both.answer is Answer.INFEASIBLE
    assert set(both.conflict) == {
        "visit-time",
        "visit-length",
        "boat-time",
        "pin-both-visit",
        "pin-both-boat",
    }
    # Nobody has said when the cafe opens.
    assert cafe.answer is Answer.UNDETERMINED


def test_one_variant_never_changes_another_or_the_trip() -> None:
    together = checked_both_ways(asked(a_morning(), THE_VISIT, BOTH, THE_CAFE))
    for alone in (THE_VISIT, BOTH, THE_CAFE):
        (own,) = checked_both_ways(asked(a_morning(), alone)).variants
        assert own in together.variants
    # A LOCK of the TRIP holds in every VARIANT. The TRIP's own answer stays its own.
    locked = checked_both_ways(asked(a_morning(lock("boat", "alex")), THE_VISIT, BOTH))
    assert locked.answer is Answer.FEASIBLE
    assert [each.report.answer for each in locked.variants] == [Answer.INFEASIBLE] * 2
    assert "lock-boat" in locked.variants[0].report.conflict


# The report.


def test_the_report_in_words_gives_each_variant_after_the_trip() -> None:
    file = asked(a_morning(), THE_VISIT)
    text = report.as_text(file, checked_both_ways(file))
    trip_alone = file.without_variants()
    plain = report.as_text(trip_alone, checked_both_ways(trip_alone))
    supposed = file.supposing(file.variants[0])
    own = report.as_text(supposed, checked_both_ways(supposed))
    assert text == (
        f"{plain}"
        "\nVARIANT the-visit: the-visit\n"
        "This is the trip with each PIN of the VARIANT as one more LOCK:\n"
        "  pin-visit: alex and sam take part in visit\n"
        f"\n{own}"
    )


def test_the_report_as_json_has_each_variant() -> None:
    file = asked(a_morning(), THE_VISIT, BOTH)
    found = checked_both_ways(file)
    shape = report.as_json(file, found)
    assert shape["answer"] == "FEASIBLE"
    variants = cast("list[dict[str, object]]", shape["variants"])
    assert [each["id"] for each in variants] == ["the-visit", "both"]
    first = variants[0]
    assert first["name"] == "the-visit"
    assert first["pins"] == [{"id": "pin-visit", "lock": "visit", "persons": ["alex", "sam"]}]
    supposed = file.supposing(file.variants[0])
    assert first["report"] == report.as_json(supposed, found.variants[0].report)
    assert "variants" not in report.as_json(supposed, found.variants[0].report)
    assert "variants" not in report.as_json(a_morning(), checked_both_ways(a_morning()))


def test_the_command_asks_about_each_variant_and_ends_by_the_answer_about_the_trip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "morning.json"
    path.write_text(json.dumps(morning_document(lock("visit", "alex"), lock("boat", "alex"))))
    assert main(["check", str(path)]) == 1
    capsys.readouterr()
    # A VARIANT that works changes nothing of how the command ends.
    cafe = ["--variant", json.dumps(THE_CAFE)]
    assert main(["check", "--json", "--answer-first", str(path), *cafe]) == 1
    ahead, whole = capsys.readouterr().out.splitlines()
    assert json.loads(ahead) == {"answer": "INFEASIBLE", "unfinished": True}
    assert [each["report"]["answer"] for each in json.loads(whole)["variants"]] == ["INFEASIBLE"]
    # Each --variant asks about one more, in the order given.
    path.write_text(json.dumps(morning_document()))
    visit = ["--variant", json.dumps(THE_VISIT)]
    assert main(["check", "--json", str(path), *visit, *cafe]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert [each["id"] for each in shown["variants"]] == ["the-visit", "the-cafe"]


def test_the_command_refuses_a_variant_that_does_not_follow_the_format(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "morning.json"
    path.write_text(json.dumps(morning_document()))
    ferry = ["--variant", json.dumps(variant("v", ("pin", "ferry", ("alex",))))]
    for command in ("check", "optimize"):
        assert main([command, "--json", str(path), *ferry]) == 2
        assert json.loads(capsys.readouterr().out) == {
            "refused": ["/variants/0/pins/0: ferry is not an OPTION in this FILE"]
        }
        assert main([command, str(path), *ferry]) == 2
        assert capsys.readouterr().err == (
            f"The VARIANTs asked about with {path} do not follow the format:\n"
            "  /variants/0/pins/0: ferry is not an OPTION in this FILE\n"
        )


# Beside the TRIP.


def test_the_optimizer_ranks_the_trip_and_shows_each_variant_beside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plain = read(BLUES_FIRST)
    file = asked(plain, *EVENING)
    # The TRIP's plans are ranked as if no VARIANT were asked about.
    found = compiler.rank(file)
    assert found is not None
    assert (optimizer.rank(file), compiler.rank(plain)) == (found, found)
    # Each VARIANT by the plan that comes first for it, under the same weights.
    beside = compiler.side_by_side(file)
    assert optimizer.side_by_side(file) == beside
    bar, dinner = (each.found for each in beside)
    assert isinstance(bar, optimizer.Ranked) and isinstance(dinner, Report)
    assert (bar.sure, bar.scores, dinner.answer) == (True, (("sam", 55),), Answer.INFEASIBLE)
    assert dict(found.scores)["sam"] > 74
    text = optimizer_report.as_text(file, found, None, beside)
    # How each plan differs from the TRIP's plan comes first.
    assert (
        "\nVARIANT the-blues-bar: Sam goes to the blues bar\n"
        "  Beside the TRIP's plan shown first:\n"
        "    Sam takes part in Show at the blues bar instead of Dinner at the deep-dish place and"
        " Rooftop band\n"
        "  What meets a WANT differently (only the highest stated degree counts)\n"
        "    Sam — live blues\n"
        "      TRIP     Rooftop band (7/10)\n"
        "      VARIANT  Show at the blues bar (9/10)\n"
        "    Sam — deep-dish pizza\n"
        "      TRIP     Dinner at the deep-dish place (9/10)\n"
        "      VARIANT  no stated match\n"
        "    Sam — a view of the skyline\n"
        "      TRIP     Rooftop band (6/10)\n"
        "      VARIANT  no stated match\n"
        "  It comes first for sure.\n"
        "  Show at the blues bar: Sam\n"
        "  SCOREs: Sam 55; in all 55\n"
        "  PIN pin-the-bar: Sam takes part in Show at the blues bar\n"
        "\n"
        "VARIANT dinner-first: Dinner before the blues bar\n"
        "  INFEASIBLE: no plan of it works.\n"
        "  PIN pin-dinner: Sam takes part in Dinner at the deep-dish place\n"
        "  PIN pin-the-bar-after-dinner: Sam takes part in Show at the blues bar\n"
        "\n"
        "The plan shown first:\n"
    ) in text
    # Where Sam goes to the rooftop, the plan is the TRIP's own.
    rooftop = asked(
        plain, variant("the-rooftop", ("pin-rooftop", "rooftop-band", ("sam",)), name="Rooftop")
    )
    ranked = compiler.rank(rooftop)
    assert ranked is not None
    assert (
        "VARIANT the-rooftop: Rooftop\n"
        "  It has the same PERSONs in the same OPTIONs as the TRIP's plan shown first.\n"
        "  It comes first for sure.\n"
        "  Dinner at the deep-dish place: Sam\n"
        "  Rooftop band: Sam\n"
        "  SCOREs: Sam 74.4; in all 74.4\n"
    ) in optimizer_report.as_text(rooftop, ranked, None, compiler.side_by_side(rooftop))
    # As JSON, a VARIANT that cannot work has no plan, and its report says why.
    _, dinner_first = cast(
        "list[dict[str, Any]]", optimizer_report.as_json(file, found, None, beside)["variants"]
    )
    assert (dinner_first["answer"], dinner_first["first"]) == ("INFEASIBLE", None)
    assert dinner_first["report"] == report.as_json(file.supposing(file.variants[1]), dinner)
    assert {"pin-dinner", "pin-the-bar-after-dinner"} <= set(dinner_first["report"]["conflict"])
    # The command gives the same.
    capsys.readouterr()
    asking_both = [part for each in EVENING for part in ("--variant", json.dumps(each))]
    assert main(["optimize", str(BLUES_FIRST), *asking_both]) == 0
    assert capsys.readouterr().out == text
    # The morning's VARIANTs: one with a plan, one that cannot work and one that the FILE does
    # not say enough about.
    morning = asked(a_morning(), THE_VISIT, BOTH, THE_CAFE)
    side = compiler.side_by_side(morning)
    assert side == optimizer.side_by_side(morning)
    shown = [each.found for each in side]
    assert isinstance(shown[0], optimizer.Ranked)
    assert [each.answer for each in shown[1:] if isinstance(each, Report)] == [
        Answer.INFEASIBLE,
        Answer.UNDETERMINED,
    ]
    ranked = compiler.rank(morning)
    assert ranked is not None
    assert (
        "  UNDETERMINED. The FILE does not say enough to tell.\n"
        "  PIN pin-cafe: sam takes part in cafe\n"
    ) in optimizer_report.as_text(morning, ranked, None, side)
    # The base TRIP and the VARIANT each get an answer, even when neither works.
    path = tmp_path / "morning.json"
    path.write_text(json.dumps(morning_document(lock("visit", "alex"), lock("boat", "alex"))))
    cafe = ["--variant", json.dumps(THE_CAFE)]
    capsys.readouterr()
    assert main(["optimize", str(path), *cafe]) == 1
    assert "  PIN pin-cafe: sam takes part in cafe\n" in capsys.readouterr().out
    assert main(["optimize", "--json", str(path), *cafe]) == 1
    result = json.loads(capsys.readouterr().out)
    assert "variants" not in result["report"]
    assert result["variants"][0]["pins"] == THE_CAFE["pins"]


@pytest.mark.parametrize("command", ["check", "optimize", "weigh"])
def test_the_report_keeps_the_variants_as_asked(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The two questions about Sam's evening, including both PINs of the one that cannot work."""
    args = [command, "--json", str(BLUES_FIRST)]
    assert main(args) == 0
    assert "variants" not in json.loads(capsys.readouterr().out)
    for each in EVENING:
        args.extend(["--variant", json.dumps(each)])
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    for shown, asked in zip(result["variants"], EVENING, strict=True):
        assert {key: shown[key] for key in asked} == asked
    if command == "weigh":
        assert [pin["variant"] for pin in result["pins"] if "variant" in pin] == [
            "the-blues-bar",
            "dinner-first",
        ]
        assert result["pins"][-1]["best"] is None


def test_weigh_shows_the_pins_of_each_question(capsys: pytest.CaptureFixture[str]) -> None:
    asking_both = [part for each in EVENING for part in ("--variant", json.dumps(each))]
    assert main(["weigh", str(BLUES_FIRST), "--option", "rooftop-band", *asking_both]) == 0
    assert (
        "  VARIANT the-blues-bar, Sam goes to the blues bar: rules out Sam in Dinner at the"
        " deep-dish place; Sam in Rooftop band. Best SCORE left: 55.\n"
        "    PIN pin-the-bar: Sam takes part in Show at the blues bar\n"
        "  VARIANT dinner-first, Dinner before the blues bar: no plan works with it, so it rules"
        " out every PERSON in every OPTION.\n"
        "    PIN pin-dinner: Sam takes part in Dinner at the deep-dish place\n"
        "    PIN pin-the-bar-after-dinner: Sam takes part in Show at the blues bar\n"
    ) in capsys.readouterr().out


def test_no_plan_to_weigh_leaves_the_questions_unanswered(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "morning.json"
    path.write_text(json.dumps(morning_document(lock("visit", "alex"), lock("boat", "alex"))))
    args = ["weigh", str(path), "--variant", json.dumps(THE_VISIT)]
    assert main([*args, "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "best": None,
        "pins": [],
        "unavailable": [],
        "variants": [THE_VISIT],
    }
    assert main(args) == 1
    assert capsys.readouterr().out.endswith(
        "These VARIANTs were not weighed.\n"
        "  VARIANT the-visit, the-visit\n"
        "    PIN pin-visit: alex and sam take part in visit\n"
    )


def test_each_variant_has_the_money_of_its_plan_and_its_whole_report() -> None:
    """The boat tour needs a ticket, and two are on sale at 25 dollars each."""
    facts = [starts_at("boat", 11), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts += [needs_right("boat"), offer("boat", 2, price="25.00 USD")]
    boat = variant("the-boat", ("pin-boat", "boat", ("alex", "sam")))
    document = trip_document(
        ["alex", "sam"], ["tower"], [stays("boat", "tower")], facts, [], rights=True
    )
    file = asked(load(document), boat)
    found = compiler.rank(file)
    assert found is not None
    beside = compiler.side_by_side(file)
    assert beside == optimizer.side_by_side(file)
    assert (
        "VARIANT the-boat: the-boat\n"
        "  Beside the TRIP's plan shown first:\n"
        "    alex also takes part in boat\n"
        "    sam also takes part in boat\n"
        "  It comes first for sure.\n"
        "  boat: alex and sam\n"
        "  SCOREs: in all 0\n"
        "  The money of this plan, by currency:\n"
        "    USD: 50.00 still to buy (boat-offer)\n"
    ) in optimizer_report.as_text(file, found, None, beside)
    (shown,) = cast(
        "list[dict[str, Any]]", optimizer_report.as_json(file, found, None, beside)["variants"]
    )
    assert next(iter(shown["first"])) == "differs"
    assert shown["first"]["differs"] == [
        {"person": "alex", "joins": ["boat"], "leaves": []},
        {"person": "sam", "joins": ["boat"], "leaves": []},
    ]
    assert shown["first"]["money"] == [
        {
            "currency": "USD",
            "paid": "0",
            "to_pay": "0",
            "to_buy": "50.00",
            "to_buy_at_most_if_needed": "0",
        }
    ]
    # Anything about the VARIANT is in the COMPILER's whole report on it, with the plan that
    # comes first for it.
    (supposed,) = beside
    ranked = cast("optimizer.Ranked", supposed.found)
    assert shown["report"] == report.as_json(file.supposing(file.variants[0]), ranked.report)


def test_a_higher_total_at_the_middle_weights_does_not_decide_a_variant() -> None:
    """Dinner at six totals 130 at the middle weights but can fall 100 behind.
    Dinner at 6:45 totals 117.5 and can fall only 75 behind."""
    file = asked(
        read(EXAMPLES / "a-table-for-two" / "give-or-take.json"),
        variant("both", ("dine", "steak", ("alex", "sam"))),
    )
    first = compiler.rank(file)
    assert first is not None and first == optimizer.rank(file)
    beside = compiler.side_by_side(file)
    assert beside == optimizer.side_by_side(file)
    (question,) = beside
    found = question.found
    assert isinstance(found, optimizer.Ranked)
    assert first.total == found.total == 117.5
    assert first.best == found.best == 130
    assert first.shortfall == found.shortfall == 75
    assert first.next[0].shortfall == 100
    result = optimizer_report.as_json(file, first, variants=beside)
    (answer,) = cast("list[dict[str, Any]]", result["variants"])
    assert answer["first"]["total"] == "235/2"
    assert answer["first"]["starts"][0]["at"][11:16] == "18:45"
    assert answer["first"]["shortfall"] == "75"
    words = optimizer_report.as_text(file, first, variants=beside)
    assert words.count("Another plan totals 130 under the middle weights.") == 2

    # The comparison uses millionths, though the report in words shows tenths.
    (person, score), *others = first.scores
    scores = ((person, score - Fraction(1, 10_000_000)), *others)
    tied = replace(first, scores=scores, best=first.total)
    assert "Another plan totals" not in optimizer_report.as_text(file, tied)
    close = replace(first, best=first.total + Fraction(1, 100))
    assert "before rounding" in optimizer_report.as_text(file, close)


def test_a_pin_can_make_the_second_choice_certain(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The visit may need a ticket. The boat conflicts with it, so the PIN makes
    # the LOCK take its second choice, the boat itself.
    doc = morning_document({"id": "ordered", "lock": ["visit", "boat"], "persons": ["alex"]})
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "visit-open"]
    boat = variant("on-board", ("pin-boat", "boat", ("alex",)))
    base = asked(load(doc), boat)
    checked = checked_both_ways(base)
    assert checked.answer is Answer.UNDETERMINED
    assert checked.variants[0].report.answer is Answer.FEASIBLE
    path = tmp_path / "visit.json"
    path.write_text(json.dumps(doc))
    args = ["optimize", str(path), "--variant", json.dumps(boat)]
    assert main([*args, "--json"]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["first"] is None
    (shown,) = printed["variants"]
    assert shown["pins"] == boat["pins"]
    assert shown["answer"] == "FEASIBLE"
    assert shown["first"]["plan"] == [{"option": "boat", "persons": ["alex"]}]
    assert "differs" not in shown["first"]
    assert main(args) == 1
    words = capsys.readouterr().out
    assert "VARIANT on-board" in words and "boat: alex" in words
    assert "  PIN pin-boat: alex takes part in boat\n" in words
    assert "same PERSONs" not in words
