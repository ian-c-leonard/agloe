"""``agloe optimize`` and the MCP tool ``optimize``: the OPTIMIZER's report on one FILE."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from agloe import compiler, report
from agloe.cli import main
from agloe.compiler import rank
from agloe.file import read
from agloe.optimizer_report import points
from tests.stories import (
    EXAMPLES,
    any_time,
    every,
    flight_home,
    made,
    must,
    ranks,
    satisfies,
    stays,
    takes,
    trip_document,
    way,
)
from tests.test_mcp import call
from tests.test_optimizer import DEGREES, THREE_TRAVELERS, evening_document, lake_document

CANNOT_WORK = EXAMPLES / "a-must" / "cannot-work.json"


def written(tmp_path: Path, document: object) -> Path:
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(document))
    return path


def test_a_score_is_written_to_a_tenth() -> None:
    assert [points(Fraction(each)) for each in (95, -3, 0)] == ["95", "-3", "0"]
    assert points(Fraction(670, 9)) == "74.4"
    assert points(Fraction(-10, 3)) == "-3.3"
    # A half goes to the even tenth.
    assert [points(Fraction(each, 100)) for each in (25, 35, -25)] == ["0.2", "0.4", "-0.2"]


def test_the_command_ranks_the_plans_of_the_three_travelers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["optimize", str(THREE_TRAVELERS)]) == 0
    said = capsys.readouterr().out
    file = read(THREE_TRAVELERS)
    found = rank(file)
    assert found is not None
    plan = report.as_text(file, found.report)
    # The COMPILER shows the plan with the tavern for Jo, and the OPTIMIZER the one with the
    # club for Sam and Jo. Jo hears blues at 9 and keeps away from heights: 45 and 50.
    assert "Dinner at the tavern, Jo" in report.as_text(file, compiler.check(file))
    assert (
        "  9:00 pm to 11:00 pm: Blues show at the club, Sam and Jo."
        " Be at the blues club by 8:50 pm.\n"
    ) in plan
    assert said == (
        "Of the plans that work, this one comes first for sure: no set of weights that agrees"
        " with every PERSON's ranking and choices gives another a higher total.\n"
        "\n"
        "OPEN: Alex has not ranked a view from high up and deep-dish pizza. Until Alex does, the"
        " OPTIMIZER assumes nothing about how much they weigh for Alex beyond what Alex's"
        " choices between two plans say.\n"
        "\n"
        "OPEN: Sam has not ranked deep-dish pizza and live blues. Until Sam does, the OPTIMIZER"
        " assumes nothing about how much they weigh for Sam beyond what Sam's choices between"
        " two plans say.\n"
        "\n"
        "OPEN: Jo has not ranked a view from high up and live blues. Until Jo does, the"
        " OPTIMIZER assumes nothing about how much they weigh for Jo beyond what Jo's choices"
        " between two plans say.\n"
        "\n"
        "Where the plans differ in who takes part, start time or length:\n"
        "  Ranked first:\n"
        "    Blues show at the club: Sam and Jo\n"
        "  Ranked second:\n"
        "    Blues on the rooftop: Sam\n"
        "    Blues show at the club: Jo\n"
        "\n"
        "SCOREs under the middle weights of each PERSON's ranking and choices:\n"
        "  Alex: 95\n"
        "  Sam: 90\n"
        "  Jo: 95\n"
        "  in all: 280\n"
        "\n"
        "Ranked 2nd: another plan can have a higher total, by 20 at most.\n"
        "  Skydeck visit: Alex\n"
        "  Dinner at the deep-dish place: Alex and Sam\n"
        "  Blues on the rooftop: Sam\n"
        "  Blues show at the club: Jo\n"
        "  SCOREs: Alex 95; Sam 80; Jo 95; in all 270\n"
        "\n"
        "Ranked 3rd: another plan can have a higher total, by 40 at most.\n"
        "  Dinner at the deep-dish place: Alex and Sam\n"
        "  Blues on the rooftop: Alex\n"
        "  Blues show at the club: Sam and Jo\n"
        "  SCOREs: Alex 75; Sam 90; Jo 95; in all 260\n"
        "\n"
        "The plan shown first:\n"
        "\n" + plan
    )


def test_a_choice_settles_the_ranking_but_the_report_still_shows_the_trade(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sam chose the bar. The second plan has pizza and a show on the roof."""
    path = str(EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json")
    assert main(["optimize", path, "--plans", "2"]) == 0
    opening, _, _ = capsys.readouterr().out.partition("SCOREs under")
    assert "first for sure" in opening
    assert "The plan that can beat it" not in opening
    assert (
        "  Ranked first:\n"
        "    Show at the blues bar: Sam\n"
        "  Ranked second:\n"
        "    Dinner at the deep-dish place: Sam\n"
        "    Rooftop band: Sam\n"
    ) in opening

    assert main(["optimize", path, "--plans", "1"]) == 0
    assert "Where the plans differ" not in capsys.readouterr().out


def test_the_command_says_when_the_plan_is_not_first_for_sure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sam ranks blues first: the pizzeria and the rooftop come first, and the club is close.

    One question would settle it for Sam: the pizzeria and the rooftop band, or the club?
    The FILE states every OPTION that SATISFIES each WANT, so nothing more could be gained.
    """
    document = evening_document(ranks("sam", "blues", "pizza", "view"))
    document["facts"] += [every(want) for want in ("blues", "pizza", "view")]
    document["persons"] = [{"id": "sam", "name": "Sam"}]
    for option in document["options"]:
        option["name"] = f"the {option['id']}"
    named = {"blues": "live blues", "pizza": "deep-dish pizza", "view": "a view"}
    for want in document["wants"]:
        want["name"] = named[want["id"]]
    assert main(["optimize", str(written(tmp_path, document))]) == 0
    said = capsys.readouterr().out.splitlines()
    assert said[:21] == [
        "Of the plans that work, this one comes first, though not for sure: under some sets of"
        " weights that agree with every PERSON's ranking and choices, another plan has a"
        " higher total, by 20 at most. Each other plan can fall at least as far behind.",
        "",
        "Where the plans differ in who takes part, start time or length:",
        "  Ranked first:",
        "    the pizzeria: Sam",
        "    the rooftop: Sam",
        "  The plan that can beat it:",
        "    the club: Sam",
        "",
        "The question that could change a SCORE the most: which of the two plans below Sam"
        " would rather have. Sam's SCORE could be up to 20 higher with the other one.",
        "",
        "SCOREs under the middle weights of each PERSON's ranking and choices:",
        "  Sam: 74.4",
        "  in all: 74.4",
        "",
        "The plan that can beat it by 20:",
        "  the club: Sam",
        "",
        "One question would settle the two plans for Sam: which would Sam rather have?",
        "  - this plan: the pizzeria and the rooftop, with live blues at 7, deep-dish pizza at 9"
        " and a view at 6",
        "  - the other plan: the club, with live blues at 9, deep-dish pizza at 0 and a view at 0",
    ]
    assert said[21:30] == [
        "",
        "Ranked 2nd: another plan can have a higher total, by 43.3 at most.",
        "  the club: Sam",
        "  SCOREs: Sam 55; in all 55",
        "",
        "Ranked 3rd: another plan can have a higher total, by 45 at most.",
        "  the rooftop: Sam",
        "  SCOREs: Sam 49.4; in all 49.4",
        "",
    ]
    # Sam has ranked every WANT they hold, so there is no NOTE.
    assert said[30] == "The plan shown first:"
    assert main(["optimize", str(written(tmp_path, document)), "--json"]) == 0
    shape = json.loads(capsys.readouterr().out)
    assert shape["answer"] == "FEASIBLE"
    shown = [{"want": "blues", "degree": 7}, {"want": "pizza", "degree": 9}]
    rival = [{"want": "blues", "degree": 9}, {"want": "pizza", "degree": 0}]
    question = {
        "person": "sam",
        "shown": {
            "options": ["pizzeria", "rooftop"],
            "delivers": [*shown, {"want": "view", "degree": 6}],
        },
        "rival": {"options": ["club"], "delivers": [*rival, {"want": "view", "degree": 0}]},
    }
    club = {
        "plan": [{"option": "club", "persons": ["sam"]}],
        "keeps": [],
        "spends": [],
        "starts": [],
        # 43 1/3, to the millionth.
        "shortfall": "43333333/1000000",
        "scores": [{"person": "sam", "score": "55"}],
        "total": "55",
        "far_behind": [],
    }
    assert shape["first"] == {
        "sure": False,
        "alone": False,
        "shortfall": "20",
        "keeps": [],
        "spends": [],
        "starts": [],
        "rival": {
            "plan": club["plan"],
            "keeps": [],
            "spends": [],
            "starts": [],
            "questions": [question],
        },
        "scores": [{"person": "sam", "score": "670/9"}],
        "total": "670/9",
        "could_gain": [],
        "could_reach": [],
        "days_without": [],
        "left_out": [],
        # 74 4/9, to the millionth. Nothing more could raise it.
        "best": "18611111/250000",
        "unknowns": [],
        "questions": [{"kind": "choose", "person": "sam", "change": "20"}],
        "far_behind": [],
        "next": [club, shape["first"]["next"][1]],
        "raising_the_lowest": [],
        "unranked": [],
        "no_wants_yet": [],
        "gone_ahead": [],
        "set_aside": [],
        "no_amounts": [],
        "not_counted": [],
        "weighs_nothing": [],
    }
    # With one plan asked for, none comes next.
    assert main(["optimize", str(written(tmp_path, document)), "--json", "--plans", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["first"]["next"] == []
    steps = [step["option"] for step in shape["report"]["itinerary"]]
    assert steps == ["pizzeria", "rooftop"]


def test_the_answer_to_the_question_goes_into_the_file_and_settles_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An agent asks Sam the question of the report as JSON, and writes Sam's answer into the
    FILE as a choice: the two plans as the question gives them. Either answer settles it."""
    document = evening_document(ranks("sam", "blues", "pizza", "view"))
    assert main(["optimize", str(written(tmp_path, document)), "--json"]) == 0
    (question,) = json.loads(capsys.readouterr().out)["first"]["rival"]["questions"]
    for chose, over, first in (
        ("rival", "shown", ["club"]),
        ("shown", "rival", ["pizzeria", "rooftop"]),
    ):
        answer = made(
            {
                "id": "sam-answers",
                "person": question["person"],
                "chose": question[chose],
                "over": question[over],
            },
            question["person"],
        )
        answered = {**document, "decisions": [*document["decisions"], answer]}
        assert main(["optimize", str(written(tmp_path, answered)), "--json"]) == 0
        shape = json.loads(capsys.readouterr().out)
        assert (shape["first"]["sure"], shape["first"]["rival"]) == (True, None)
        assert [step["option"] for step in shape["report"]["itinerary"]] == first
        assert main(["optimize", str(written(tmp_path, answered))]) == 0
        said = capsys.readouterr().out
        # Sam settled which plan to prefer. Nobody said whether the pizzeria plays blues.
        question_left = shape["first"]["unknowns"][0]
        assert (question_left["option"], question_left["want"]) == ("pizzeria", "blues")
        assert said.startswith(
            "Of the plans that work, this plan ranks first for every set of weights that"
            " agrees with the travelers' choices. An open question could raise the best SCORE.\n"
        )


def test_the_command_says_what_nobody_has_said_could_raise_a_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sam also likes a good cocktail and dislikes noise. Nobody has said whether the rooftop
    serves cocktails, or whether either place is noisy. The plan counts what it is sure of:
    no cocktail at the rooftop, and noise at both, which counts nothing of the 4 that keeping
    clear of noise would."""
    wants = [*(must(want, likes=("sam",)) for want in ("blues", "pizza", "view", "cocktail"))]
    wants.append(must("noise", dislikes=("sam",)))
    facts = [satisfies("pizzeria", "cocktail", 0), satisfies("club", "cocktail", 8)]
    document = evening_document(
        ranks("sam", "blues", "pizza", "view", "cocktail", "noise"),
        wants=tuple(wants),
        degrees=(*DEGREES, *facts),
    )
    document["facts"] += [every(want) for want in ("blues", "pizza", "view")]
    document["persons"] = [{"id": "sam", "name": "Sam"}]
    for option in document["options"]:
        option["name"] = f"the {option['id']}"
    assert main(["optimize", str(written(tmp_path, document)), "--plans", "1"]) == 0
    said = capsys.readouterr().out.splitlines()
    # Sam could rather have the other plan, by more than any of this could raise the SCORE.
    assert said[9].startswith("The question that could change a SCORE the most: which of")
    assert said[11:19] == [
        "SCOREs under the middle weights of each PERSON's ranking and choices:",
        "  Sam: 64.5",
        "  in all: 64.5",
        "",
        "What nobody has said yet could raise these SCOREs:",
        "  Sam, by up to 9, if the rooftop SATISFIES cocktail at 10",
        "  Sam, by up to 4, if none of the pizzeria and the rooftop SATISFIES noise",
        "  If each turns out so: Sam 77.5",
    ]
    assert main(["optimize", str(written(tmp_path, document)), "--json", "--plans", "1"]) == 0
    first = json.loads(capsys.readouterr().out)["first"]
    assert first["could_gain"] == [
        {
            "person": "sam",
            "want": "cocktail",
            "options": ["rooftop"],
            "satisfies": True,
            "exactly": None,
            "rise": "9",
        },
        {
            "person": "sam",
            "want": "noise",
            "options": ["pizzeria", "rooftop"],
            "satisfies": False,
            "exactly": None,
            "rise": "4",
        },
    ]
    assert first["could_reach"] == [{"person": "sam", "score": "1162/15"}]


def test_the_command_gives_the_plans_that_raise_the_lowest_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """At the club, jo has nothing. Where sam drives jo to the lake, jo has 40, and so does
    sam."""
    path = written(tmp_path, lake_document())
    assert main(["optimize", str(path), "--plans", "1"]) == 0
    said = capsys.readouterr().out.split("\n")
    assert said[2:21] == [
        "SCOREs under the middle weights of each PERSON's ranking and choices:",
        "  alex: 90",
        "  sam: 90",
        "  jo: 0",
        "  in all: 180",
        "",
        "What this plan leaves out of what each PERSON likes and dislikes, and why: the"
        " COMPILER's answer for the TRIP with each as a must for that PERSON alone, or a"
        " must-not for a dislike. A WANT for each day is asked of each day that the plan leaves"
        " out.",
        "",
        "  jo likes swim: FEASIBLE. Some plan that works has it for jo, and the OPTIMIZER puts"
        " this plan ahead of each such plan.",
        "",
        "This plan leaves jo far behind: jo's SCORE is less than half the average of the"
        " others' SCOREs.",
        "",
        "Plans that raise the lowest SCORE, from 0 in this plan. Each has the highest total of"
        " the plans that give every PERSON who holds a WANT more than the lowest SCORE before"
        " it:",
        "To 40: another plan can have a higher total, by 10 at most.",
        "  club: alex",
        "  lake: sam and jo",
        "  SCOREs: alex 90; sam 40; jo 40; in all 170",
        "",
        "The plan shown first:",
    ]
    assert main(["optimize", str(path), "--json"]) == 0
    first = json.loads(capsys.readouterr().out)["first"]
    assert first["raising_the_lowest"] == [first["next"][0]]
    assert first["raising_the_lowest"][0]["scores"] == [
        {"person": "alex", "score": "90"},
        {"person": "sam", "score": "40"},
        {"person": "jo", "score": "40"},
    ]


def test_a_trip_with_no_plan_that_works_gets_the_compilers_report(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The TRIP is INFEASIBLE, so the fixes that take PERSONs out of LOCKs come first.
    assert main(["optimize", str(CANNOT_WORK)]) == 1
    file = read(CANNOT_WORK)
    printed = capsys.readouterr().out
    fixes, compilers = printed.split("\n\nThe COMPILER's report on the TRIP:\n\n")
    assert compilers == report.as_text(file, compiler.check(file))
    assert fixes.split("\n")[2:] == [
        "Fix 1: take Alex out of lock-show",
        "  2 changes and 1 PERSON affected. It touches lock-show, and leaves show-ticket unused.",
        "  The DECISIONs that would make it: undo lock-show.",
        "  With it, this plan comes first for sure.",
        "  Dinner at the deep-dish place: Alex",
        "  SCOREs: Alex 90; in all 90",
    ]
    assert main(["optimize", str(CANNOT_WORK), "--json"]) == 1
    shape = json.loads(capsys.readouterr().out)
    expected = json.loads(CANNOT_WORK.with_name("cannot-work.expected.json").read_text())
    assert shape["report"] == expected
    assert (shape["answer"], shape["first"], len(shape["repair"]["fixes"])) == (
        "INFEASIBLE",
        None,
        1,
    )


def test_a_trip_too_large_for_the_solver_and_with_too_many_plans_is_not_ranked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sam can make 63 visits or not. One WAY far away takes over 100,000 years.

    The solver has to leave room for that WAY, which its numbers cannot hold. Trying each
    plan instead would mean trying two to the power 63 of them.
    """
    places = [f"p{number}" for number in range(200)]
    visits = [stays(f"visit-{number}", "p0") for number in range(63)]
    facts = [takes("far", "PT999999999H"), *(any_time(each["id"]) for each in visits)]
    document = trip_document(["sam"], places, visits, facts, [], ways=[way("far", "p1", "p2")])
    path = written(tmp_path, document)
    why = (
        "the numbers of this TRIP's model are too large to add up, so the solver cannot rank"
        " it, and this TRIP has too many plans for the OPTIMIZER to try one by one"
    )
    assert main(["optimize", str(path)]) == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err == f"{path}: {why}\n"
    assert main(["optimize", str(path), "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {"too_many_plans": why}


def test_a_file_that_breaks_the_format_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = flight_home()
    del document["places"][0]["name"]
    path = written(tmp_path, document)
    assert main(["optimize", str(path), "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "refused": ["/places/0: 'name' is a required property"]
    }


def test_the_mcp_tool_gives_what_the_command_prints(capsys: pytest.CaptureFixture[str]) -> None:
    main(["optimize", str(THREE_TRAVELERS), "--json"])
    printed = json.loads(capsys.readouterr().out)
    result = call("optimize", {"path": str(THREE_TRAVELERS)})
    assert not result.is_error
    assert result.structured_content == printed
    result = call("optimize", {"file": json.loads(THREE_TRAVELERS.read_text())})
    assert result.structured_content == printed
    main(["optimize", str(THREE_TRAVELERS), "--json", "--plans", "1"])
    printed = json.loads(capsys.readouterr().out)
    result = call("optimize", {"path": str(THREE_TRAVELERS), "plans": 1})
    assert result.structured_content == printed


def test_a_number_of_plans_below_one_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["optimize", str(THREE_TRAVELERS), "--plans", "0"])
    assert "'0' is not a whole number of 1 or more" in capsys.readouterr().err
