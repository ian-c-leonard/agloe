"""The lines of a report in words, and what on the calendar each line is about.

A report in words shows the plan one step to a line, and under a step what it warns of. It shows
each FACT, WANT and DECISION that it names on a line that starts with its id. Where a trip
depends on what the FILE does not say, it shows each case in which the trip works on a line.
So the page can tie a line to the step it shows, to the record it names, or to the case it
states. ``src/agloe/view/static/lines.js`` does that. It has no page in it, so Node runs it
here, through ``view_lines.mjs``.

Nothing in it judges a TRIP. It finds what the report already says, line by line.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import compiler, report
from agloe.file import File, parse, read
from agloe.view.trip import shown
from tests.stories import (
    EXAMPLES,
    FOUND,
    FOUND_LATER,
    at,
    budget,
    cap,
    cutoff,
    every_use,
    has_object,
    lasts,
    lasts_as_chosen,
    lock,
    made,
    moves,
    needs_right,
    needs_right_for,
    no_other_right_for,
    offer,
    starts_at,
    starts_from,
    stays,
    trip,
    undoes,
)
from tests.test_bets import the_driver
from tests.test_offers_for_objects import a_crossing, car_deck, two_trains

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)

type Line = dict[str, Any]

# Prints what the page keeps of the report's own words, for one report given on standard input.
STATED = """
import { readFileSync } from "node:fs";
import { lines, statedIn } from "../src/agloe/view/static/lines.js";
const { text, report, trip } = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(statedIn(lines(text, report, trip))));
"""


def offers_of(line: Line) -> list[str]:
    """The OFFERs that a line is tied to: those that it says somebody buys a place of."""
    return [thing[len("offer:") :] for thing in line["about"] if thing.startswith("offer:")]


def asked_of(path: Path) -> dict[str, Any]:
    """The report on this FILE in words and as JSON, and the TRIP that the view sends with it."""
    return asked_about(read(path))


def asked_about(file: File) -> dict[str, Any]:
    found = compiler.check(file)
    return {
        "text": report.as_text(file, found),
        "report": report.as_json(file, found),
        "trip": shown(file, found),
    }


def node() -> str:
    """Where Node is. The tests of the view need it, and are skipped where it is not."""
    found = shutil.which("node")
    if found is None:
        if os.environ.get("CI"):
            pytest.fail("the tests of the view need Node")
        pytest.skip("needs Node")
    return found


def stated_of(asked: dict[str, Any]) -> dict[str, Any]:
    """What the page keeps of the report's own words, by the page's own code."""
    done = subprocess.run(
        [node(), "--input-type=module", "--eval", STATED],
        input=json.dumps(asked),
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(__file__).parent,
    )
    assert done.returncode == 0, done.stderr
    stated: dict[str, Any] = json.loads(done.stdout)
    return stated


WAYS_LEFT = (
    "Ways left to deliver each WANT that somebody must have or likes:",
    "Ways left to travel straight from one PLACE to another:",
    "Rights left to each OPTION that needs one:",
)


def up_to_the_ways(found: list[Line]) -> list[Line]:
    """The lines of a report before the ways left, which are tied by themselves."""
    at = next((n for n, line in enumerate(found) if line["text"] in WAYS_LEFT), len(found))
    return found[:at]


def but_the_starts(found: list[Line]) -> list[Line]:
    """The lines of a report but those under the starts that nobody has chosen yet, which are
    tied by themselves."""
    at = next((n for n, line in enumerate(found) if line["text"] in (ONE_START, STARTS)), None)
    if at is None:
        return found
    end = at + 1
    while end < len(found) and found[end]["text"].startswith("  "):
        end += 1
    return found[: at + 1] + found[end:]


def lines_of(asked: list[dict[str, Any]]) -> list[list[Line]]:
    """The lines of each report, by the page's own code."""
    done = subprocess.run(
        [node(), str(Path(__file__).parent / "view_lines.mjs")],
        input=json.dumps(asked),
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    found: list[list[Line]] = json.loads(done.stdout)
    return found


def test_the_lines_are_the_report_and_each_is_tied_to_what_it_is_about() -> None:
    """For every example: nothing of the report is lost, and each tie is one the report makes."""
    asked = [asked_of(path) for path in FILES]
    plans = depends = requirements = purchases = stated = carried = 0
    for path, each, found in zip(FILES, asked, lines_of(asked), strict=True):
        name = f"{path.parent.name}/{path.stem}"
        assert "\n".join(line["text"] for line in found) == each["text"], name
        said = each["report"]
        trip = cast("dict[str, Any]", each["trip"])
        # Each record that the report names has a line that starts with its id. A report can
        # say more of a record further down, such as what a BOOKING paid: that line is its too.
        # It says what every BOOKING that states a payment paid, whether the plan relies on it
        # or not, with one line for one that paid in parts.
        money = cast("dict[str, Any]", said.get("money") or {})
        paid = [each["booking"] for each in money.get("paid", [])]
        paid = [id for at, id in enumerate(paid) if at == 0 or id != paid[at - 1]]
        ids = [*said.get("relies_on", []), *said.get("conflict", []), *paid]
        records = [line["record"] for line in found if line["record"] is not None]
        assert set(records) == set(ids), name
        assert len(records) >= len(ids), name
        for line in found:
            if line["record"] is not None:
                assert line["text"].startswith(f"  {line['record']}: "), name
                assert line["step"] is None, name
        # Each step of a plan has one line, in the plan's order, and that line names the step.
        shows = [
            line
            for line in found
            if line["step"] is not None and not line["warns"] and line["meets"] is None
        ]
        if said["answer"] == "FEASIBLE":
            plans += 1
            assert [line["step"] for line in shows] == list(range(len(trip["steps"]))), name
            for line in shows:
                step = trip["steps"][line["step"]]
                what = step["name"] or "another WAY"
                # A step with nobody of the TRIP in it names nobody after the OPTION.
                if step["persons"]:
                    assert f": {what}, " in line["text"], name
                else:
                    assert line["text"].endswith(f": {what}"), name
        else:
            assert shows == [], name
        # A warning is under the step that it is about.
        position = {id(line): at for at, line in enumerate(found)}
        for line in found:
            if line["warns"]:
                assert line["text"].startswith("    ! "), name
                above = [other for other in shows if position[id(other)] < position[id(line)]]
                assert above[-1]["step"] == line["step"], name
        warnings = sum(1 for line in each["text"].split("\n") if line.startswith("    ! "))
        assert sum(1 for line in found if line["warns"]) == warnings, name
        # Each requirement that the report says somebody meets has one line, in the order of
        # the report as JSON, and that line is about the step that its OPTION is.
        met = said.get("requirements", [])
        meets = [line for line in found if line["meets"] is not None]
        assert [line["meets"] for line in meets] == list(range(len(met))), name
        requirements += bool(met)
        for line in meets:
            step = trip["steps"][line["step"]]
            assert step["option"] == met[line["meets"]]["option"], name
            # Where the FILE does not say what the OPTION requires, the line says that first.
            assert f"{step['name']} requires " in line["text"], name
            assert line["record"] is None and line["case"] is None and not line["warns"], name
        # Each place that the plan still buys has a warning that is tied to its OFFER, and no
        # line is tied to an OFFER that the report as JSON does not have somebody buy from.
        to_buy = {buy["offer"] for buy in said.get("to_buy", [])}
        in_plans = {buy["offer"] for plan in said.get("plans", []) for buy in plan["buys"]}
        tied_to = {offer for line in found for offer in offers_of(line)}
        # The last part of a report ties a line to an OFFER too: one that says when the
        # OFFER expires, and the one that names the OFFERs with no time of expiry.
        expiring = {each["offer"] for each in said.get("deadlines", []) if "offer" in each}
        undated = set(said.get("no_expiry_stated", []))
        assert tied_to <= to_buy | in_plans | expiring | undated, name
        assert to_buy | expiring | undated <= tied_to, name
        purchases += bool(tied_to & (to_buy | in_plans))
        # Where the report states the BUDGETs of the FILE, each has its line, in the FILE's
        # order, and that line starts with its name.
        pots = [
            line for line in found if any(thing.startswith("budget:") for thing in line["about"])
        ]
        if any(line["text"].endswith(" The BUDGETs of this FILE:") for line in found):
            stated += 1
            assert [line["about"] for line in pots] == [
                [f"budget:{budget['id']}"] for budget in trip["budgets"]
            ], name
            for line, budget in zip(pots, trip["budgets"], strict=True):
                assert line["text"].startswith(f"  {budget['name']}: "), name
                assert line["step"] is None and line["record"] is None, name
        else:
            assert pots == [], name
        # Each OBJECT of a plan has its line, each OPTION that requires it or refuses it has
        # one under it, and each OBJECT that somebody takes at a step has a line under that
        # step. So has each OBJECT that is carried in a step, and each OBJECT that would not
        # be at hand at a step if the uncertain parts took their longest.
        about = [thing for line in found for thing in line["about"] if thing.startswith("object:")]
        expected: list[str] = []
        for step in said.get("itinerary", []):
            expected += [f"object:{thing}" for thing in step.get("hands_over", {})]
            expected += [f"object:{thing}" for thing in step.get("carries", [])]
        late = {
            (each["option"], each["object"])
            for each in said.get("at_worst", [])
            if "object" in each
        }
        expected += [f"object:{thing}" for _, thing in late]
        # A warning that an OBJECT still needs a right is about that OBJECT too.
        expected += [
            f"object:{thing}" for buy in said.get("to_buy", []) for thing in buy.get("objects", [])
        ]
        in_sets = {each["object"] for each in said.get("places_together", [])}
        for thing in said.get("objects", []):
            checks = len(thing["required_by"]) + len(thing["refused_by"])
            checks += len(thing["covered_in"])
            # One more line where the report says in which OPTIONs it takes places together.
            checks += thing["object"] in in_sets
            expected += [f"object:{thing['object']}"] * (1 + checks)
        assert sorted(about) == sorted(expected), name
        carried += bool(expected)
        # Each case in which the trip works has one line, in the order of the report as JSON.
        # Where the report writes them in lists, each part of them has one line.
        missing: list[Any] = said.get("missing", [])
        listed: dict[str, Any] = said.get("missing_in_lists", {"all_of": [], "one_from_each": []})
        starts_of: list[str] = [
            *(["  - "] * len(listed["all_of"])),
            *(
                f"  {n}. "
                for entries in listed["one_from_each"]
                for n in range(1, len(entries) + 1)
            ),
        ]
        states = [line for line in found if line["case"] is not None]
        parts = len(missing) + len(starts_of)
        assert [line["case"] for line in states] == list(range(parts)), name
        depends += bool(parts)
        for line in states:
            assert line["step"] is None and line["record"] is None, name
            # One case is a sentence. It says that the trip works, or that it might.
            one = ("The trip works if ", "The trip might work if ")
            starts: tuple[str, ...] = one if len(missing) == 1 else (f"  {line['case'] + 1}. ",)
            if starts_of:
                starts = (starts_of[cast("int", line["case"])],)
            assert line["text"].startswith(starts), name
    assert plans > 10
    assert depends > 10
    assert requirements > 2
    assert purchases > 2
    assert stated > 2
    assert carried > 2


def test_a_line_about_a_requirement_is_tied_whatever_the_name_of_its_option_starts_with(
    tmp_path: Path,
) -> None:
    """The name of the first drive starts with a space. The report sets its line in further."""
    content = json.loads((EXAMPLES / "a-driver" / "works.json").read_text())
    content["options"][0]["name"] = " Drive to the dunes"
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    asked = asked_of(path)
    assert "\n   Drive to the dunes requires driving a manual car of one PERSON." in asked["text"]
    (found,) = lines_of([asked])
    meets = [line for line in found if line["meets"] is not None]
    assert [(line["meets"], line["step"]) for line in meets] == [(0, 0), (1, 1)]
    assert meets[1]["text"].startswith("  Drive back to the hotel requires ")


def test_a_line_that_says_who_buys_a_place_is_tied_to_the_offer() -> None:
    """Sam still has to buy a right to the Skydeck visit, from the OFFER skydeck-tickets."""
    asked = asked_of(EXAMPLES / "a-ticket" / "not-bought-yet.json")
    (found,) = lines_of([asked])
    buys = [line for line in found if offers_of(line)]
    assert [(line["about"], line["step"], line["warns"]) for line in buys] == [
        (["offer:skydeck-tickets"], 0, True),
        # The sum in USD of what the plan pays: it still buys a place of the OFFER.
        (["offer:skydeck-tickets"], None, False),
    ]
    assert buys[0]["text"].startswith("    ! Sam still has to buy a right to this, from ")
    assert buys[1]["text"] == "  USD: 32.00 paid; 32.00 still to buy (skydeck-tickets)"
    # A report that names another OFFER for that step, or none, leaves the line tied to none.
    # So does a report that says the right only might be needed, where the line does not.
    odd: list[Any] = [
        [{**asked["report"]["to_buy"][0], "offer": "skydeck"}],
        [{**asked["report"]["to_buy"][0], "option": "lunch"}],
        [{**asked["report"]["to_buy"][0], "only_if_needed": True}],
        "skydeck-tickets",
        [],
    ]
    for to_buy in odd:
        (other,) = lines_of([{**asked, "report": {**asked["report"], "to_buy": to_buy}}])
        assert all(line["about"] == [] for line in other if line["warns"])
        # The sum is tied to an OFFER only where the line and the report as JSON both name it.
        both = isinstance(to_buy, list) and '"skydeck-tickets"' in json.dumps(to_buy)
        expected = ["offer:skydeck-tickets"] if both else []
        assert [line["about"] for line in other if line["text"].startswith("  USD: ")] == [expected]
    # A warning about something else names no OFFER.
    (late,) = lines_of([asked_of(EXAMPLES / "flight-home" / "works-but-risky.json")])
    assert any(line["warns"] for line in late)
    assert all(line["about"] == [] for line in but_the_starts(up_to_the_ways(late)))


def bet_lines(found: list[Line]) -> list[Line]:
    """The lines that a report has for its BETs, three for each, in its order."""
    starts = (" is a BET for ", " might be a BET for ")
    at = [n for n, line in enumerate(found) if any(each in line["text"] for each in starts)]
    return [line for n in at for line in found[n : n + 3]]


def test_the_lines_of_a_bet_are_tied_to_the_offer_and_the_options_that_they_name() -> None:
    """Sam has to buy a place for the Skydeck before anybody can know how long the visit
    takes. If it takes long, Sam misses lunch, which a LOCK names Sam for."""
    asked = asked_of(EXAMPLES / "a-ticket" / "the-length-comes-out-on-friday.json")
    (found,) = lines_of([asked])
    first, second, stake = bet_lines(found)
    steps = [step["option"] for step in asked["trip"]["steps"]]
    skydeck, lunch = str(steps.index("skydeck")), str(steps.index("lunch"))
    # The first line names the OFFER that the plan takes the place from, and the OPTION
    # that the place is for.
    assert first["text"].lstrip().startswith("Skydeck visit is a BET for Sam: ")
    assert first["about"] == ["offer:skydeck-tickets", skydeck]
    # The second says what a longer visit does: Sam cannot be at lunch too. It names the
    # places that the report counts as bought.
    assert second["text"].lstrip().startswith("If Skydeck visit takes longer than 1 h 55 min, ")
    assert second["about"] == [skydeck, lunch, "offer:skydeck-tickets"]
    # The third is about what cancelling a place of that OFFER costs.
    assert stake["text"].lstrip().startswith("At STAKE: unknown. ")
    assert stake["about"] == ["offer:skydeck-tickets"]
    # Each is a line under its case, and of no step and no record itself.
    assert all(
        (line["under"], line["step"], line["record"]) == (0, None, None)
        for line in (first, second, stake)
    )
    # The case itself is tied as before, and the paragraph after the cases to nothing.
    (case,) = [line for line in found if line["case"] == 0]
    assert case["about"] == []
    (looks,) = [line for line in found if line["text"].startswith("The report looks for one")]
    assert (looks["about"], looks["under"]) == ([], None)
    # A BET that only might be one is tied in the same way.
    (found,) = lines_of(
        [asked_of(EXAMPLES / "a-ticket" / "nobody-said-when-the-length-comes-out.json")]
    )
    first, second, stake = bet_lines(found)
    assert first["text"].lstrip().startswith("Skydeck visit might be a BET for Sam: ")
    assert [line["about"] for line in (first, second, stake)] == [
        ["offer:skydeck-tickets", skydeck],
        [skydeck, lunch, "offer:skydeck-tickets"],
        ["offer:skydeck-tickets"],
    ]


def test_the_lines_of_a_bet_are_tied_only_where_the_words_and_the_json_agree() -> None:
    """The ties come from the report as JSON. Where the words name another OFFER, or have
    another number of lines, the lines stay as they are and are tied to nothing."""
    asked = asked_of(EXAMPLES / "a-ticket" / "the-length-comes-out-on-friday.json")
    bets = asked["report"]["missing"][0][0]["bets"]
    assert len(bets) == 1

    def with_bets(other: Any) -> dict[str, Any]:
        entry = {**asked["report"]["missing"][0][0], "bets": other}
        return {**asked, "report": {**asked["report"], "missing": [[entry]]}}

    odd: list[Any] = [
        # The JSON names another OFFER than the words.
        [{**bets[0], "offer": "skydeck-desk"}],
        # The JSON has two BETs, and the words have three lines.
        [bets[0], bets[0]],
        # The JSON has none, or something that is no BET.
        [],
        "skydeck-tickets",
        [{"offer": "skydeck-tickets"}],
        [{**bets[0], "clashes_with": "lunch"}],
        [{**bets[0], "bought_by_then": "skydeck-tickets"}],
    ]
    for other in odd:
        (found,) = lines_of([with_bets(other)])
        assert [line["about"] for line in bet_lines(found)] == [[], [], []], other
    # The words lose the line about the STAKE: two lines are no BET.
    text = asked["text"]
    stake = next(line for line in text.split("\n") if line.lstrip().startswith("At STAKE: "))
    (found,) = lines_of([{**asked, "text": text.replace(stake + "\n", "")}])
    assert all(line["about"] == [] for line in found if line["under"] == 0)
    # Each thing that makes three lines the lines of this BET, changed alone: the first line
    # does not say that it is a BET, it names another OFFER, or the third names another.
    for was, now in (
        (" is a BET for ", " is a risk for "),
        (" takes the place from skydeck-tickets, which", " takes the place from the desk, which"),
        (" a place of skydeck-tickets.", " a place of the desk."),
    ):
        assert text.count(was) == 1, was
        (found,) = lines_of([{**asked, "text": text.replace(was, now)}])
        under = [line for line in found if line["under"] == 0]
        assert len(under) == 3 and all(line["about"] == [] for line in under), was
    # The second line does not start as the line that says what a longer length does.
    was = " If Skydeck visit takes longer than "
    assert text.count(was) == 1
    (found,) = lines_of(
        [{**asked, "text": text.replace(was, " When Skydeck visit takes longer than ")}]
    )
    assert all(line["about"] == [] for line in found if line["under"] == 0)
    # The words have two whole BETs under the case, where the JSON has one: one of them is a
    # BET that the JSON does not name, and nothing says which.
    said = text.split("\n")
    at = next(n for n, line in enumerate(said) if " is a BET for " in line)
    whole = "\n".join(said[at : at + 3]) + "\n"
    assert whole.endswith(stake + "\n")
    (found,) = lines_of([{**asked, "text": text.replace(whole, whole + whole)}])
    under = [line for line in found if line["under"] == 0]
    assert len(under) == 6 and all(line["about"] == [] for line in under)
    # The line that says it is a BET is the second of the three, and not the first.
    moved = text.replace(" is a BET for ", " is a risk for ").replace(
        " If Skydeck visit takes longer than ",
        " If Skydeck visit is a BET for now and takes longer than ",
    )
    (found,) = lines_of([{**asked, "text": moved}])
    under = [line for line in found if line["under"] == 0]
    assert len(under) == 3 and all(line["about"] == [] for line in under)
    # The second line names another OFFER for the place that the report counts as bought.
    was = " from skydeck-tickets for 32.00 USD"
    assert text.count(was) == 1
    (found,) = lines_of([{**asked, "text": text.replace(was, " from the desk for 32.00 USD")}])
    assert all(line["about"] == [] for line in found if line["under"] == 0)
    # What the PERSON then misses comes from the report as JSON: a must is that WANT, and
    # nothing is the OPTION alone.
    for clash, expected in (
        ({"want": "see-the-view", "person": "sam"}, ["want:see-the-view"]),
        (None, []),
    ):
        (found,) = lines_of([with_bets([{**bets[0], "clashes_with": clash}])])
        second = bet_lines(found)[1]
        assert second["about"] == [second["about"][0], *expected, "offer:skydeck-tickets"], clash


def ties_of(asked: dict[str, Any]) -> list[list[str]]:
    """What each line of each BET of a report is of, worked out from the report as JSON and
    from the TRIP as the view sends it: three lists for each BET, in the report's order."""
    trip = asked["trip"]
    steps = [step["option"] for step in trip["steps"]]

    def thing(option: str) -> str:
        return str(steps.index(option)) if option in steps else f"option:{option}"

    def once(things: list[str]) -> list[str]:
        return list(dict.fromkeys(things))

    expected: list[list[str]] = []
    for case in asked["report"].get("missing", []):
        for entry in case:
            for bet in entry.get("bets", []):
                offer, clash = f"offer:{bet['offer']}", bet["clashes_with"]
                both = [thing(bet["option"]), thing(entry["option"])]
                missed: list[str] = []
                if clash is not None and "want" in clash:
                    missed = [f"want:{clash['want']}"]
                elif clash is not None:
                    missed = [
                        thing(option["id"])
                        for option in trip["options"]
                        if clash["lock"] in option["records"]
                    ]
                bought = [f"offer:{place['offer']}" for place in bet["bought_by_then"]]
                expected += [once([offer, *both]), once([*both, *missed, *bought]), [offer]]
    return expected


def test_a_bet_about_two_options_is_tied_to_both_on_both_lines() -> None:
    """Only Alex can drive Sam to the boat, and Alex has a briefing first, of unknown length.
    Sam's place on the boat is the BET, and the length is the briefing's: both lines name
    the boat and the briefing."""
    asked = asked_about(the_driver())
    (found,) = lines_of([asked])
    first, second, stake = bet_lines(found)
    assert first["text"].lstrip().startswith("boat is a BET for sam: ")
    assert "how long briefing takes can first be known at" in first["text"]
    assert second["text"].lstrip().startswith("If briefing takes longer than ")
    steps = [step["option"] for step in asked["trip"]["steps"]]
    boat, briefing = str(steps.index("boat")), str(steps.index("briefing"))
    (offer,) = offers_of(stake)
    assert first["about"] == [f"offer:{offer}", boat, briefing]
    assert second["about"][:2] == [boat, briefing]
    assert stake["about"] == [f"offer:{offer}"]
    assert [line["about"] for line in (first, second, stake)] == ties_of(asked)


def test_every_example_ties_the_lines_of_its_bets() -> None:
    """For every example with a BET: three lines for each BET of the report as JSON, each of
    exactly what the report as JSON names for that BET."""
    seen = 0
    for path in sorted(EXAMPLES.rglob("*.json")):
        if path.name.endswith(".expected.json"):
            continue
        expected = json.loads(path.with_suffix("").with_suffix(".expected.json").read_text())
        if not any(entry.get("bets") for case in expected.get("missing", []) for entry in case):
            continue
        asked = asked_of(path)
        (found,) = lines_of([asked])
        ties = ties_of(asked)
        seen += len(ties) // 3
        assert [line["about"] for line in bet_lines(found)] == ties, path.name
    assert seen >= 2


UNDONE = "DECISIONs that are undone. This report reads the FILE without them"


def undone_lines(found: list[Line]) -> list[Line]:
    """The lines under the heading of the DECISIONs that are undone: the last of a report."""
    at = next(n for n, line in enumerate(found) if line["text"].startswith(UNDONE))
    assert found[at - 1]["text"] == "" and found[-1]["text"] == ""
    return found[at + 1 : -1]


def without(path: Path, *decisions: str) -> dict[str, Any]:
    """The report on an example as it is with these DECISIONs taken out of the FILE."""
    content = json.loads(path.read_text())
    content["decisions"] = [each for each in content["decisions"] if each["id"] not in decisions]
    return asked_about(parse(json.dumps(content)))


def test_the_line_of_a_decision_that_is_undone_is_tied_to_what_the_decision_was_about() -> None:
    """Sam skips the visit: a LOCK is undone. The cap is raised: a cap is undone."""
    story = EXAMPLES / "a-ticket"
    asked = asked_of(story / "sam-skips-the-visit.json")
    (found,) = lines_of([asked])
    (line,) = undone_lines(found)
    assert line["text"] == (
        "  lock-skydeck: Alex and Sam take part in Skydeck visit. sam-skips-skydeck undoes it."
        ' Why: "The 10:00 am visit is sold out, so Sam skips it."'
    )
    # The visit is the first step of the plan. The line is no step, and lists no record.
    assert asked["trip"]["steps"][0]["option"] == "skydeck"
    assert (line["about"], line["step"], line["record"], line["case"]) == (["0"], None, None, None)
    # Every line before the list is as in the report on the FILE that never had the two.
    (never,) = lines_of(
        [without(story / "sam-skips-the-visit.json", "lock-skydeck", "sam-skips-skydeck")]
    )
    assert len(found) == len(never) + 3 and found[: len(never) - 1] == never[:-1]
    # A cap that is undone: the line is of that cap.
    asked = asked_of(story / "the-cap-is-raised.json")
    (found,) = lines_of([asked])
    (line,) = undone_lines(found)
    assert line["text"] == (
        "  trip-cap: the TRIP spends at most 50.00 USD from the trip money."
        " raise-the-cap undoes it."
    )
    assert line["about"] == ["cap:trip-cap"]
    (never,) = lines_of([without(story / "the-cap-is-raised.json", "trip-cap", "raise-the-cap")])
    assert found[: len(never) - 1] == never[:-1]
    # The heading is tied to nothing.
    heading = next(line for line in found if line["text"].startswith(UNDONE))
    assert (heading["about"], heading["step"], heading["record"]) == ([], None, None)


def test_the_lines_of_a_fact_that_a_later_one_outranks_are_read_by_themselves() -> None:
    """The flight now leaves at 6:00 pm. The FACT of 5:00 pm stays in the FILE, outranked, and
    every line before the list is as in the report on the FILE that never had it. The ways
    left are still read under their headings."""
    path = EXAMPLES / "flight-home" / "works.json"
    content = json.loads(path.read_text())
    later = {"id": "flight-time-2", "option": "flight", "starts_at": at(18), "at": FOUND_LATER}
    content["facts"].append(later)
    asked = asked_about(parse(json.dumps(content)))
    (found,) = lines_of([asked])
    heading = next(n for n, line in enumerate(found) if line["text"].startswith("FACTs that"))
    (line,) = found[heading + 1 : -1]
    assert line["text"].startswith("  flight-time, found out at ")
    assert line["text"].endswith(", outranks it.")
    assert (line["about"], line["step"], line["record"]) == ([], None, None)
    never = {**content, "facts": [each for each in content["facts"] if each["id"] != "flight-time"]}
    alone = asked_about(parse(json.dumps(never)))
    (before,) = lines_of([alone])
    assert len(found) == len(before) + 3 and found[: len(before) - 1] == before[:-1]
    rights = next(n for n, line in enumerate(found) if line["text"].startswith("Rights left"))
    assert found[rights + 1]["about"]
    assert stated_of(asked) == stated_of(alone)


def test_the_lines_of_a_degree_of_want_that_a_later_one_outranks_are_read_by_themselves() -> None:
    """Alex said that deep-dish pizza was a must, and later that it is only a like. Every line
    before the list is as in the report on the FILE that has only the like, and the page keeps
    the same of the report's own words."""
    content = json.loads((EXAMPLES / "a-must" / "alex-only-likes-it.json").read_text())
    asked = asked_about(parse(json.dumps(content)))
    (found,) = lines_of([asked])
    heading = next(n for n, line in enumerate(found) if line["text"].startswith("DEGREEs OF"))
    (line,) = found[heading + 1 : -1]
    assert line["text"].startswith("  deep-dish pizza, for Alex: Alex stated at ")
    assert line["text"].endswith(" that it is a like, which outranks it.")
    assert (line["about"], line["step"], line["record"]) == ([], None, None)
    (want,) = content["wants"]
    never = {**content, "wants": [{**want, "holders": want["holders"][1:]}]}
    alone = asked_about(parse(json.dumps(never)))
    (before,) = lines_of([alone])
    assert len(found) == len(before) + 3 and found[: len(before) - 1] == before[:-1]
    rights = next(n for n, line in enumerate(found) if line["text"].startswith("Rights left"))
    assert found[rights + 1]["about"]
    assert stated_of(asked) == stated_of(alone)


def test_the_lines_of_a_want_that_another_replaces_are_read_by_themselves() -> None:
    """Any pizza will do for Alex now. The WANT for deep-dish pizza and the FACTs about it stay
    in the FILE, and every line before their list is as in the report on the FILE that never
    had them."""
    content = json.loads((EXAMPLES / "a-must" / "any-pizza-will-do.json").read_text())
    asked = asked_about(parse(json.dumps(content)))
    (found,) = lines_of([asked])
    heading = next(n for n, line in enumerate(found) if line["text"].startswith("WANTs that"))
    rows = found[heading + 1 : -1]
    assert [line["text"].split(",")[0] for line in rows] == [
        "  deep-dish",
        "    pizzeria-serves-it",
        "    every-deep-dish-place",
    ]
    assert all((line["about"], line["step"], line["record"]) == ([], None, None) for line in rows)
    aside = {"deep-dish", "pizzeria-serves-it", "every-deep-dish-place"}
    never = {
        **content,
        "wants": [
            {key: value for key, value in each.items() if key != "replaces"}
            for each in content["wants"]
            if each["id"] not in aside
        ],
        "facts": [each for each in content["facts"] if each["id"] not in aside],
    }
    alone = asked_about(parse(json.dumps(never)))
    (before,) = lines_of([alone])
    assert len(found) == len(before) + 5 and found[: len(before) - 1] == before[:-1]
    assert stated_of(asked) == stated_of(alone)


def a_busy_morning(*decisions: dict[str, Any]) -> File:
    """LOCKs put Alex in a visit and in a tour at one time, so no plan works."""
    return trip(
        ["alex", "sam"],
        ["museum", "pier"],
        [stays("visit", "museum"), stays("tour", "pier")],
        [
            starts_at("visit", 10),
            lasts("visit", "PT2H"),
            starts_at("tour", 11),
            lasts("tour", "PT1H"),
        ],
        [lock("visit", "alex"), lock("tour", "alex"), *decisions],
    )


def test_a_lock_that_is_undone_for_an_option_with_no_step_is_tied_to_the_option() -> None:
    """A LOCK for Sam in the tour is undone, and so is a start of the TRIP. No plan works."""
    file = a_busy_morning(
        {"id": "sam-too", "lock": "tour", "persons": ["sam"]},
        {"id": "early-start", "trip_starts_at": at(8)},
        undoes("early-start", id="no-early-start"),
        undoes("sam-too", "Sam sleeps in.", "sam-sleeps-in"),
    )
    asked = asked_about(file)
    assert asked["report"]["answer"] == "INFEASIBLE"
    (found,) = lines_of([asked])
    heading = next(line["text"] for line in found if line["text"].startswith(UNDONE))
    # A time that is undone has its offset, and the heading names the time zone.
    assert heading == f"{UNDONE} (times in America/Chicago, each with its offset from UTC):"
    start, sam = undone_lines(found)
    assert start["text"] == (
        "  early-start: the TRIP starts at 8:00 am (UTC-5) on Saturday 15 May 2027."
        " no-early-start undoes it."
    )
    # A time of the TRIP that is undone is on no drawing: its line is tied to nothing.
    assert start["about"] == []
    # The tour is a step of the TRIP that the view sends: a LOCK names Alex for it.
    assert [step["option"] for step in asked["trip"]["steps"]] == ["visit", "tour"]
    assert sam["about"] == ["1"]
    # Where the view sends no step for the OPTION, the line is of the OPTION itself.
    asked["trip"]["steps"] = asked["trip"]["steps"][:1]
    (found,) = lines_of([asked])
    assert undone_lines(found)[1]["about"] == ["option:tour"]


def test_the_lines_of_undone_decisions_are_tied_only_where_the_words_and_the_json_agree() -> None:
    asked = asked_of(EXAMPLES / "a-ticket" / "sam-skips-the-visit.json")

    def tied(change: Any) -> list[list[str]]:
        other = json.loads(json.dumps(asked))
        change(other)
        (found,) = lines_of([other])
        return [line["about"] for line in undone_lines(found)]

    def set_to(*path: str | int, to: object) -> Any:
        def change(other: dict[str, Any]) -> None:
            held: Any = other
            for key in path[:-1]:
                held = held[key]
            held[path[-1]] = to

        return change

    def as_it_is(other: dict[str, Any]) -> None:
        """No change."""

    def with_no_list(other: dict[str, Any]) -> None:
        del other["report"]["undone"]

    def text_with(old: str, new: str) -> Any:
        def change(other: dict[str, Any]) -> None:
            assert other["text"].count(old) == 1
            other["text"] = other["text"].replace(old, new)

        return change

    assert tied(as_it_is) == [["0"]]
    # The report as JSON names another DECISION that is undone, or another that undoes it.
    assert tied(set_to("report", "undone", 0, "decision", to="lock-lunch")) == [[]]
    assert tied(set_to("report", "undone", 0, "by", to="sam-skips")) == [[]]
    # It states another reason, or none.
    assert tied(set_to("report", "undone", 0, "why", to="Sam skips it.")) == [[]]
    assert tied(set_to("report", "undone", 0, "why", to=None)) == [[]]
    # It lists none, or two, or something that is no list of such records.
    assert tied(set_to("report", "undone", to=[])) == [[]]
    one = asked["report"]["undone"][0]
    assert tied(set_to("report", "undone", to=[one, one])) == [[]]
    assert tied(set_to("report", "undone", to="lock-skydeck")) == [[]]
    assert tied(set_to("report", "undone", to=[{**one, "why": 1}])) == [[]]
    assert tied(set_to("report", "undone", to=[None])) == [[]]
    assert tied(set_to("report", "undone", to=[{"decision": "lock-skydeck"}])) == [[]]
    assert tied(with_no_list) == [[]]
    # The view sends another DECISION as undone, or none, or the same one twice.
    assert tied(set_to("trip", "undone", 0, "decision", to="lock-lunch")) == [[]]
    assert tied(set_to("trip", "undone", 0, "by", to="sam-skips")) == [[]]
    # The view sends another reason for it than the report states.
    assert tied(set_to("trip", "undone", 0, "why", to="Sam skips it.")) == [[]]
    assert tied(set_to("trip", "undone", to=[])) == [[]]
    sent = asked["trip"]["undone"][0]
    assert tied(set_to("trip", "undone", to=[sent, sent])) == [[]]
    # With no TRIP, nothing says what the DECISION was about.
    assert tied(set_to("trip", to=None)) == [[]]
    # The words have a line more than the JSON has DECISIONs: nothing says which is which.
    line = asked["text"].split("\n")[-2]
    assert line.startswith("  lock-skydeck: ")
    assert tied(text_with(line, f"{line}\n{line}")) == [[], []]
    # The line ends in another way: with no reason, or with words after it.
    assert tied(text_with(' Why: "The 10:00 am visit is sold out, so Sam skips it."', "")) == [[]]
    assert tied(text_with('so Sam skips it."', 'so Sam skips it." More.')) == [[]]
    # The line starts with another id.
    assert tied(text_with("  lock-skydeck: Alex and Sam", "  lock-skydeck-2: Alex and Sam")) == [[]]


def test_nothing_in_the_list_of_undone_decisions_is_read_as_anything_else() -> None:
    """The reasons and the ids of the list look like other lines of a report."""
    file = a_busy_morning(
        cap("money", "50.00 USD", "caps"),
        undoes("caps", "The caps:", "no-caps"),
        {"id": "sam-too", "lock": "tour", "persons": ["sam"]},
        undoes("sam-too", "These FACTs rule out every plan: The BUDGETs of this FILE:", "no-sam"),
    )
    asked = asked_about(file)
    (found,) = lines_of([asked])
    assert [line["about"] for line in undone_lines(found)] == [["cap:caps"], ["1"]]
    # Each line before the list is tied as in the report on the FILE that never had them.
    (never,) = lines_of([asked_about(a_busy_morning())])
    assert found[: len(never) - 1] == never[:-1]
    assert [line["text"] for line in found[len(never) - 1 :]] == [
        "",
        f"{UNDONE}:",
        '  caps: the TRIP spends at most 50.00 USD from money. no-caps undoes it. Why: "The caps:"',
        "  sam-too: sam takes part in tour. no-sam undoes it."
        ' Why: "These FACTs rule out every plan: The BUDGETs of this FILE:"',
        "",
    ]
    # What the page keeps of the report's own words is the same too.
    assert stated_of(asked) == stated_of(asked_about(a_busy_morning()))


def test_every_example_ties_the_lines_of_its_undone_decisions() -> None:
    """Each DECISION that an example undoes has one line, tied to what it was about."""
    with_some = 0
    for path in FILES:
        asked = asked_of(path)
        undone = asked["report"].get("undone", [])
        assert [each["decision"] for each in asked["trip"]["undone"]] == [
            each["decision"] for each in undone
        ], path.stem
        if not undone:
            assert UNDONE not in asked["text"], path.stem
            continue
        with_some += 1
        (found,) = lines_of([asked])
        said = undone_lines(found)
        assert len(said) == len(undone), path.stem
        for line, sent in zip(said, asked["trip"]["undone"], strict=True):
            assert line["text"].startswith(f"  {sent['decision']}: "), path.stem
            # A LOCK is of its OPTION, a cap of itself, and a time of the TRIP of nothing.
            assert bool(line["about"]) is (sent["starts"] is None and sent["ends"] is None), (
                path.stem
            )
    assert with_some >= 2


def test_a_line_about_who_buys_is_tied_whatever_the_travelers_are_called() -> None:
    """Four travelers still take a place each, and one of them is called "from home". Their
    names are a list with commas, and the OFFER comes after it."""
    asked = asked_of(EXAMPLES / "a-ticket" / "not-bought-yet.json")
    (line,) = [each for each in lines_of([asked])[0] if each["warns"]]
    start = "    ! Sam still has to buy a right to this, from "
    assert line["text"].startswith(start)
    many = "    ! alex, from home, cy and di still have to buy a right to this, from "
    renamed = {**asked, "text": asked["text"].replace(start, many)}
    (other,) = lines_of([renamed])
    (line,) = [each for each in other if each["warns"]]
    assert line["text"].startswith(many) and line["about"] == ["offer:skydeck-tickets"]


def test_a_line_about_a_right_that_an_object_still_needs_is_tied_to_its_offer() -> None:
    """A right to the ferry still has to be bought for the car, from the OFFER car-deck."""
    asked = asked_of(EXAMPLES / "a-car-ferry" / "a-place-on-the-car-deck.json")
    (found,) = lines_of([asked])
    buys = [line for line in found if offers_of(line)]
    assert [(line["about"], line["step"], line["warns"]) for line in buys] == [
        (["offer:car-deck", "object:car"], 0, True),
        # Under the car: the ferry needs a right for it, and a place of the OFFER covers it.
        (["0", "object:car", "offer:car-deck"], None, False),
        # The sum in USD of what the plan pays: it still buys a place of the OFFER.
        (["offer:car-deck"], None, False),
    ]
    start = "    ! A right to this still has to be bought for the car, from car-deck, "
    assert buys[0]["text"].startswith(start)
    assert buys[1]["text"].endswith("A place from car-deck covers the car, once it is bought.")
    # A right that might be needed has other words. The line is tied to the OBJECTs of which
    # the report as JSON says the same.
    (buy,) = asked["report"]["to_buy"]
    maybe = "    ! A right to this might still have to be bought for the car, from car-deck."
    text = asked["text"].replace(buys[0]["text"], maybe)
    if_needed = {
        **asked,
        "text": text,
        "report": {**asked["report"], "to_buy": [{**buy, "only_if_needed": True}]},
    }
    (other,) = lines_of([if_needed])
    (line,) = [line for line in other if line["warns"]]
    assert (line["text"], line["about"]) == (maybe, ["offer:car-deck", "object:car"])
    # A report that names another OFFER for that step, an OBJECT that the TRIP does not
    # have, or a place of the other kind leaves the line tied to none.
    odd: list[Any] = [
        [{**buy, "offer": "seats"}],
        [{**buy, "option": "drive"}],
        [{**buy, "objects": ["boat"]}],
        [{**buy, "only_if_needed": True}],
        [{key: value for key, value in buy.items() if key != "objects"}],
        [],
    ]
    for to_buy in odd:
        (other,) = lines_of([{**asked, "report": {**asked["report"], "to_buy": to_buy}}])
        assert all(line["about"] == [] for line in other if line["warns"])


def test_two_objects_that_take_places_of_one_offer_each_have_their_own_line() -> None:
    """The car and the bike each take a place on the rack, and each has its own BUDGET. The
    report has a warning for each, and each is tied to its own OBJECT."""
    rack = offer("ferry", 2, "rack", "5.00 USD", objects=["car", "bike"])
    pots = [budget("car-money", objects=["car"]), budget("bike-money", objects=["bike"])]
    file = a_crossing(rack, budgets=[budget("money", "alex", "sam"), *pots], bike=True)
    asked = asked_about(file)
    said = asked["report"]
    (tied,) = lines_of([asked])
    warned = [(line["text"], line["about"]) for line in tied if line["warns"]]
    start = "    ! A right to this still has to be bought for"
    assert warned == [
        (f"{start} car, from rack, for 5.00 USD from car-money.", ["offer:rack", "object:car"]),
        (f"{start} bike, from rack, for 5.00 USD from bike-money.", ["offer:rack", "object:bike"]),
    ]
    # Where the report as JSON names one of the two purchases only, the lines and the
    # purchases do not agree one by one, and none is tied.
    first, _ = cast("list[dict[str, object]]", said["to_buy"])
    (other,) = lines_of([{**asked, "report": {**said, "to_buy": [first]}}])
    assert all(line["about"] == [] for line in other if line["warns"])


def test_a_line_about_a_place_is_tied_whatever_the_name_of_the_budget_that_pays() -> None:
    """Alex and Sam each still buy a seat, and the car a place on the car deck. The BUDGET
    that pays is called "Travel fund, from savings". Its name comes after the OFFER in each
    line, and the lines are tied to their OFFERs all the same."""
    fund = {**budget("fund", "alex", "sam", objects=["car"]), "name": "Travel fund, from savings"}
    people = [needs_right("ferry"), offer("ferry", 20, "seats")]
    asked = asked_about(a_crossing(car_deck(), *people, budgets=[fund], rights=True))
    (tied,) = lines_of([asked])
    warned = [(line["text"], line["about"]) for line in tied if line["warns"]]
    paid = 'from "Travel fund, from savings".'
    assert warned == [
        (
            f"    ! alex and sam still have to buy a right to this, from seats, "
            f"for 10.00 USD each {paid}",
            ["offer:seats"],
        ),
        (
            f"    ! A right to this still has to be bought for car, from car-deck, "
            f"for 90.00 USD {paid}",
            ["offer:car-deck", "object:car"],
        ),
    ]
    # Where only the if of the seats is unlike the report as JSON, no line of the step is tied.
    seats, deck = asked["report"]["to_buy"]
    unlike = {**asked["report"], "to_buy": [{**seats, "only_if_needed": True}, deck]}
    (other,) = lines_of([{**asked, "report": unlike}])
    assert all(line["about"] == [] for line in other if line["warns"])
    # A word of the name is no OFFER, though ", from " comes before it and a comma after it.
    named_so = {**asked["report"], "to_buy": [seats, {**deck, "offer": "savings"}]}
    asked["text"] = asked["text"].replace("from savings", "from savings, for rail")
    (other,) = lines_of([{**asked, "report": named_so}])
    assert any('"Travel fund, from savings, for rail"' in line["text"] for line in other)
    assert all(line["about"] == [] for line in other if line["warns"])


def test_a_line_about_a_place_that_persons_share_is_tied_to_the_offer() -> None:
    """The line says who shares the place after the OFFER, and where BUDGETs share its price,
    what each pays. It is tied to the OFFER all the same."""
    shared = EXAMPLES / "rooms-to-share"
    asked = [
        asked_of(shared / f"{name}.json") for name in ("alex-pays", "two-cards-share-the-price")
    ]
    for tied in lines_of(asked):
        (warned,) = [line for line in tied if line["warns"]]
        assert warned["text"].endswith(": Alex, Sam and Jo share one place.")
        assert warned["about"] == ["offer:rooms"]
    assert "of which Alex's card pays 150.00 USD and Sam's card pays 50.00 USD" in asked[1]["text"]


def test_the_line_about_places_that_are_bought_together_is_tied_to_its_object() -> None:
    """Nobody said where the bike is. Under the bike, the report says that at most one of
    its two places has to be bought, and that line is about the bike."""
    asked = asked_of(EXAMPLES / "a-car-ferry" / "nobody-said-where-the-bike-is.json")
    (found,) = lines_of([asked])
    (line,) = [line for line in found if line["text"].startswith("    Of the places for ")]
    assert line["about"] == ["object:bike"]
    assert (line["step"], line["record"], line["warns"]) == (None, None, False)
    # Where the report as JSON does not say so, the lines under the OBJECTs are one more
    # than it accounts for, and none of them is tied.
    said = {key: value for key, value in asked["report"].items() if key != "places_together"}
    (other,) = lines_of([{**asked, "report": said}])
    under = other[[line["text"] for line in other].index("Where each OBJECT is:") + 1 :]
    assert all(line["about"] == [] for line in under if line["text"].startswith("  the "))


def test_the_line_about_places_under_a_case_is_tied_to_its_object() -> None:
    """Nobody knows the price of a seat, and the plan for each case has a place for the
    bike on two trains. Under each case, the line that says that one of them is bought at
    most is about the bike."""
    seats = [needs_right("north"), offer("north", 5, "seats", None)]
    seats.append({"id": "south-open", "option": "south", "needs_right": False, "at": FOUND})
    asked = asked_about(two_trains("30.00", *seats, rights=True))
    assert asked["report"]["answer"] == "UNDETERMINED"
    (found,) = lines_of([asked])
    said = [line for line in found if line["text"].lstrip().startswith("Of the places for ")]
    assert len(said) == len(asked["report"]["plans"]) > 1
    assert all(line["about"] == ["object:bike"] and line["under"] is not None for line in said)
    # Where the report as JSON names no such OBJECT for a plan, the line is tied to nothing.
    plans = [
        {key: value for key, value in plan.items() if key != "places_together"}
        for plan in asked["report"]["plans"]
    ]
    (other,) = lines_of([{**asked, "report": {**asked["report"], "plans": plans}}])
    said = [line for line in other if line["text"].lstrip().startswith("Of the places for ")]
    assert said and all(line["about"] == [] for line in said)


def test_the_plan_that_a_report_gives_for_a_case_is_tied_to_the_offers_it_buys_from() -> None:
    """The trip works if the FILE states what a BOOKING paid. Then Sam buys a place."""
    asked = asked_of(EXAMPLES / "a-ticket" / "depends-on-the-receipt.json")
    (found,) = lines_of([asked])
    buys = [line for line in found if offers_of(line)]
    assert [(line["about"], line["case"], line["step"]) for line in buys] == [
        (["offer:skydeck-tickets"], None, None)
    ]
    assert buys[0]["text"].startswith("  One plan that works then: Sam buys a place from ")
    # The line of the case is above it, and is tied to the case alone.
    (case,) = [line for line in found if line["case"] is not None]
    assert (case["case"], case["about"]) == (0, [])
    # A report with no plan for each of its cases ties no line to an OFFER.
    odd: list[Any] = [[], "x", [{"buys": [{"offer": 1}]}], [{}, {}]]
    for plans in odd:
        (other,) = lines_of([{**asked, "report": {**asked["report"], "plans": plans}}])
        assert all(offers_of(line) == [] for line in other)
    # The report states the BUDGETs of the FILE under that case. The line of each is tied to it.
    (pot,) = [line for line in found if line["about"] == ["budget:trip-money"]]
    assert pot["text"] == "  the trip money: for Alex and Sam; it holds USD"
    # Under the plan, the report states the cap with what that plan charges to it.
    (cap,) = [line for line in found if line["about"] == ["cap:trip-cap"]]
    assert cap["text"].startswith("  trip-cap, on the trip money: 32.00 still to buy, of at most ")
    assert (cap["record"], cap["case"]) == (None, None)
    no_caps: list[Any] = [[{**asked["report"]["plans"][0], "caps": "trip-cap"}], [{"buys": []}]]
    for plans in no_caps:
        (other,) = lines_of([{**asked, "report": {**asked["report"], "plans": plans}}])
        assert not any(line["about"] == ["cap:trip-cap"] for line in other)


def test_the_lines_of_unpaid_installments_still_name_the_booking_without_a_plan() -> None:
    doc = json.loads((EXAMPLES / "the-room/paid-at-the-hotel.json").read_text())
    doc["facts"] = [fact for fact in doc["facts"] if fact["id"] != "skydeck-time"]
    room = next(fact["booking"] for fact in doc["facts"] if fact["id"] == "room")
    room["paid"].append({**room["paid"][0], "amount": "10.00"})
    asked = asked_about(parse(json.dumps(doc)))
    (found,) = lines_of([asked])
    assert [line["record"] for line in found if "still to pay" in line["text"]] == ["room", "room"]
    # A payment is not a condition that would make the trip work.
    also = stated_of(asked)["also"]
    assert any("Each case asks" in row["says"] for group in also for row in group)
    assert not any("still to pay" in row["says"] for group in also for row in group)
    wrong = {**asked["report"], "still_to_pay": [{"booking": "room"}, {"booking": "other"}]}
    (mismatch,) = lines_of([{**asked, "report": wrong}])
    assert not any(line["record"] for line in mismatch if "still to pay" in line["text"])


def renamed(asked: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    """The same report, in words and as JSON, with another id in the place of one."""
    report = json.loads(json.dumps(asked["report"]).replace(f'"{old}"', f'"{new}"'))
    return {**asked, "text": asked["text"].replace(old, new), "report": report}


def test_a_list_of_records_is_read_under_its_own_heading() -> None:
    """An id can start a line about something else: here a cap has the id of a currency."""
    asked = renamed(asked_of(EXAMPLES / "a-ticket" / "within-the-cap.json"), "trip-cap", "USD")
    assert "\n  USD: 32.00 paid; 32.00 still to buy (skydeck-tickets)\n" in asked["text"]
    (found,) = lines_of([asked])
    assert [line["text"][:30] for line in found if line["record"] == "USD"] == [
        "  USD: the TRIP spends at most",
        "  USD: at most 200.00 USD from",
    ]
    # A BOOKING has the id that an earlier line starts with: here a line about an OBJECT.
    asked = asked_of(EXAMPLES / "a-ticket" / "not-bought-yet.json")
    first, rest = asked["text"].split("\nPayments recorded on BOOKINGs\n")
    other = "\nWhere each OBJECT is:\n  alex-skydeck-ticket: with Alex when the TRIP starts\n"
    text = f"{first}{other}\nPayments recorded on BOOKINGs\n{rest}"
    (found,) = lines_of([{**asked, "text": text}])
    tied = [line["text"] for line in found if line["record"] == "alex-skydeck-ticket"]
    assert tied == [
        "  alex-skydeck-ticket: a BOOKING for Skydeck visit covers Alex",
        "  alex-skydeck-ticket: 32.00 USD, paid by Alex, from the trip money",
    ]
    # A list under no heading, or under a heading that is there twice, is tied to nothing.
    for text in (asked["text"].replace("Payments recorded on BOOKINGs", "Paid:"),):
        (found,) = lines_of([{**asked, "text": text}])
        assert [line["text"] for line in found if line["record"] == "alex-skydeck-ticket"] == [
            "  alex-skydeck-ticket: a BOOKING for Skydeck visit covers Alex"
        ]


def test_the_line_of_a_budget_is_tied_though_the_page_shows_its_name_with_its_id() -> None:
    """Two BUDGETs whose names look alike on a page come with their ids there."""
    asked = asked_of(EXAMPLES / "a-ticket" / "depends-on-the-receipt.json")
    trip = json.loads(json.dumps(asked["trip"]))
    (money,) = trip["budgets"]
    assert money["name"] == "the trip money"
    money["name"] = "the trip money (trip-money)"
    (found,) = lines_of([{**asked, "trip": trip}])
    (pot,) = [line for line in found if line["about"] == ["budget:trip-money"]]
    assert pot["text"] == "  the trip money: for Alex and Sam; it holds USD"
    # The words hold one line for each BUDGET that the view sent, or none is tied.
    trip["budgets"].append({**money, "id": "kitty", "name": "the kitty"})
    (found,) = lines_of([{**asked, "trip": trip}])
    assert all(line["about"] == [] for line in found if line["text"].startswith("  the trip"))


def test_the_line_about_bookings_that_state_no_payment_is_tied_to_each_of_them(
    tmp_path: Path,
) -> None:
    """Alex's BOOKING states what it paid, and Sam's does not."""
    content = json.loads((EXAMPLES / "a-ticket" / "works.json").read_text())
    (booking,) = [fact for fact in content["facts"] if fact["id"] == "sam-skydeck-ticket"]
    del booking["booking"]["paid"]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    asked = asked_of(path)
    assert asked["report"]["money"]["not_stated"] == ["sam-skydeck-ticket"]
    (found,) = lines_of([asked])
    (unstated,) = [line for line in up_to_the_ways(found) if line["about"]]
    assert unstated["text"] == "  No payment is stated for sam-skydeck-ticket."
    assert unstated["about"] == ["booking:sam-skydeck-ticket"]
    # A report that names other BOOKINGs than the line does ties it to none.
    for not_stated in (["alex-skydeck-ticket"], [], "sam-skydeck-ticket"):
        money = {**asked["report"]["money"], "not_stated": not_stated}
        (other,) = lines_of([{**asked, "report": {**asked["report"], "money": money}}])
        assert all(line["about"] == [] for line in up_to_the_ways(other))


def test_the_lines_about_cancelling_are_tied_to_their_bookings(tmp_path: Path) -> None:
    """The room has two DEADLINEs, and the ticket costs 32 dollars at any time."""

    def about(asked: dict[str, Any]) -> dict[str, list[str]]:
        (found,) = lines_of([asked])
        return {
            line["text"].strip()[:60]: line["about"]
            for line in up_to_the_ways(found)
            if line["about"]
        }

    start = "a term for cancelling room, the BOO"
    steps = asked_of(EXAMPLES / "the-room" / "in-steps.json")
    assert about(steps) == {
        f"12:00 pm on Tuesday 11 May 2027: {start}"[:60]: ["booking:room"],
        f"6:00 pm on Wednesday 12 May 2027: {start}"[:60]: ["booking:room"],
        "room, the BOOKING for Night at the hotel: nothing": ["booking:room"],
        "skydeck-ticket, the BOOKING for Skydeck visit: 32.00 USD": ["booking:skydeck-ticket"],
        "No terms for changing are stated for room and skydeck-ticket."[:60]: [
            "booking:room",
            "booking:skydeck-ticket",
        ],
    }
    # A report as JSON that does not name the same BOOKINGs ties none of those lines.
    report = steps["report"]
    fewer = {**report, "deadlines": report["deadlines"][:1]}
    assert all("a term for" not in text for text in about({**steps, "report": fewer}))
    more = {**report, "deadlines": [*report["deadlines"], report["deadlines"][-1]]}
    assert all("a term for" not in text for text in about({**steps, "report": more}))
    wrong = [{**each, "booking": "skydeck-ticket"} for each in report["deadlines"]]
    assert all(
        "a term for" not in text
        for text in about({**steps, "report": {**report, "deadlines": wrong}})
    )
    other = {**report, "cancelling_now": list(reversed(report["cancelling_now"]))}
    assert all("the BOOKING for" not in text[:30] for text in about({**steps, "report": other}))
    # Fewer entries for the costs now than the words have lines: none of those lines is tied.
    partly = {**report, "cancelling_now": report["cancelling_now"][:1]}
    assert all("the BOOKING for" not in text[:30] for text in about({**steps, "report": partly}))
    # The name of an OPTION can read like the start of a DEADLINE line. A line names its
    # BOOKING before that name, and only the lines under the heading are DEADLINEs.
    odd = json.loads((EXAMPLES / "the-room" / "on-monday.json").read_text())
    title = "Read: a term for cancelling skydeck-ticket, the BOOKING for night, starts. More"
    for option in odd["options"]:
        if option["id"] == "night":
            option["name"] = title
    path = tmp_path / "odd.json"
    path.write_text(json.dumps(odd))
    asked = asked_of(path)
    tied = about(asked)
    assert tied[f"6:00 pm on Wednesday 12 May 2027: {start}"[:60]] == ["booking:room"]
    assert tied[f'room, the BOOKING for "{title}"'[:60]] == ["booking:room"]
    renamed = [{**each, "booking": "skydeck-ticket"} for each in asked["report"]["deadlines"]]
    other_report = {**asked["report"], "deadlines": renamed}
    mistied = about({**asked, "report": other_report})
    assert f"6:00 pm on Wednesday 12 May 2027: {start}"[:60] not in mistied
    assert mistied[f'room, the BOOKING for "{title}"'[:60]] == ["booking:room"]
    # A DEADLINE of the report as JSON has a kind, and names the record of that kind only.
    for wrong in ({"kind": "typo"}, {"offer": "skydeck-ticket"}, {"kind": "expiry"}):
        odd_kind = [{**each, **wrong} for each in report["deadlines"]]
        assert all(
            "a term for" not in text
            for text in about({**steps, "report": {**report, "deadlines": odd_kind}})
        )
    # The one line about the BOOKINGs with no terms is about each of them.
    # The ticket states neither kind of terms, and the room none for changing.
    free = asked_of(EXAMPLES / "the-room" / "free-until-wednesday.json")
    neither = "No terms for cancelling or for changing are stated for skydeck-ticket."[:60]
    only = "No terms for changing are stated for room."
    assert about(free)[neither] == ["booking:skydeck-ticket"]
    assert about(free)[only] == ["booking:room"]
    named = {**free["report"], "no_terms_for_cancelling": ["room"]}
    assert not {neither, only} & set(about({**free, "report": named}))
    # Each of the lines is tied by itself: the one that still names what the JSON names is.
    fewer = {**free["report"], "no_terms_for_changing": ["room"]}
    assert neither not in about({**free, "report": fewer})
    assert about({**free, "report": fewer})[only] == ["booking:room"]
    # With no time now, a line says what cancelling costs at any time.
    untimed = asked_of(EXAMPLES / "the-room" / "nobody-said-what-time-it-is.json")
    assert about(untimed)["skydeck-ticket, the BOOKING for Skydeck visit: 32.00 USD"] == [
        "booking:skydeck-ticket"
    ]
    assert about(untimed)[f"6:00 pm on Wednesday 12 May 2027: {start}"[:60]] == ["booking:room"]
    # A BOOKING whose id reads like a number is tied like any other.
    content = json.loads((EXAMPLES / "the-room" / "nobody-said-what-time-it-is.json").read_text())
    for fact in content["facts"]:
        if fact["id"] == "skydeck-ticket":
            fact["id"] = "24"
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    assert about(asked_of(path))["24, the BOOKING for Skydeck visit: 32.00 USD"] == ["booking:24"]


def test_the_lines_about_changing_are_tied_to_their_bookings(tmp_path: Path) -> None:
    """A change to the room costs 25 dollars from Tuesday, and cancelling it 189 from Wednesday."""

    def tied(asked: dict[str, Any]) -> list[tuple[str, list[str]]]:
        (found,) = lines_of([asked])
        return [
            (line["text"].strip()[:52], line["about"])
            for line in up_to_the_ways(found)
            if line["about"]
        ]

    change = "12:00 pm on Tuesday 11 May 2027: a term for changes to room, the BOOKING"[:52]
    cancel = "6:00 pm on Wednesday 12 May 2027: a term for cancelling room, the BOOKING"[:52]
    room = "room, the BOOKING for Night at the hotel: nothing"
    ticket = "skydeck-ticket, the BOOKING for Skydeck visit: 32.00 USD"[:52]
    asked = asked_of(EXAMPLES / "the-room" / "a-change.json")
    assert tied(asked) == [
        (change, ["booking:room"]),
        (cancel, ["booking:room"]),
        (room, ["booking:room"]),
        (ticket, ["booking:skydeck-ticket"]),
        (room, ["booking:room"]),
        ("No terms for changing are stated for skydeck-ticket.", ["booking:skydeck-ticket"]),
    ]
    # A line says which kind of term starts, and the report as JSON has to say the same.
    report = asked["report"]
    kinds = {"changing": "cancelling", "cancelling": "changing"}
    swapped = [{**each, "kind": kinds[each["kind"]]} for each in report["deadlines"]]
    assert tied({**asked, "report": {**report, "deadlines": swapped}}) == tied(asked)[2:]
    # The fees are tied under their own heading, apart from what cancelling costs.
    no_fee = {key: value for key, value in report.items() if key != "changing_now"}
    assert tied({**asked, "report": no_fee}) == [*tied(asked)[:4], tied(asked)[5]]
    both = {**report, "changing_now": [*report["changing_now"], report["cancelling_now"][1]]}
    assert tied({**asked, "report": both}) == [*tied(asked)[:4], tied(asked)[5]]
    no_cost = {key: value for key, value in report.items() if key != "cancelling_now"}
    assert tied({**asked, "report": no_cost}) == [*tied(asked)[:2], *tied(asked)[4:]]
    # With no time now, a line says what a change costs at any time.
    untimed = asked_of(EXAMPLES / "the-room" / "a-change-with-no-time-now.json")
    assert tied(untimed) == [
        (change, ["booking:room"]),
        (cancel, ["booking:room"]),
        (ticket, ["booking:skydeck-ticket"]),
        (
            "skydeck-ticket, the BOOKING for Skydeck visit: 5.00 USD"[:52],
            ["booking:skydeck-ticket"],
        ),
    ]
    # The fee at any time is tied by what the report as JSON says of the fee, and of nothing else.
    report = untimed["report"]
    no_fee = {key: value for key, value in report.items() if key != "changing_at_any_time"}
    assert tied({**untimed, "report": no_fee}) == tied(untimed)[:3]
    no_cost = {key: value for key, value in report.items() if key != "cancelling_at_any_time"}
    assert tied({**untimed, "report": no_cost}) == [*tied(untimed)[:2], tied(untimed)[3]]
    # A term of each kind for one BOOKING at one instant, beside an OFFER that expires then.
    content = json.loads((EXAMPLES / "the-room" / "a-change.json").read_text())
    wednesday = "2027-05-12T18:00:00-05:00[America/Chicago]"
    for fact in content["facts"]:
        if fact["id"] == "room":
            fact["booking"]["changing"][1]["from"] = wednesday
    content["facts"].append(
        {
            "id": "late-checkout",
            "offer": {"options": ["night"], "places": 1, "expires": wednesday},
            "at": FOUND,
        }
    )
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    together = asked_of(path)
    at = "6:00 pm on Wednesday 12 May 2027: "
    assert tied(together)[:3] == [
        (f"{at}a term for cancelling room, the BOOKING"[:52], ["booking:room"]),
        (f"{at}a term for changes to room, the BOOKING"[:52], ["booking:room"]),
        (f"{at}late-checkout, the OFFER for Night at the hotel"[:52], ["offer:late-checkout"]),
    ]
    report = together["report"]
    swapped = [
        {**each, "kind": kinds.get(each["kind"], each["kind"])} for each in report["deadlines"]
    ]
    assert tied({**together, "report": {**report, "deadlines": swapped}}) == tied(together)[3:]


def test_a_line_that_says_the_seller_accepts_none_is_tied_to_its_booking() -> None:
    """From Tuesday the hotel accepts no change to the room. The Skydeck accepts no
    cancellation of the ticket."""

    def tied(asked: dict[str, Any]) -> list[tuple[str, list[str]]]:
        (found,) = lines_of([asked])
        return [
            (line["text"].strip()[:52], line["about"])
            for line in up_to_the_ways(found)
            if line["about"]
        ]

    change = "12:00 pm on Tuesday 11 May 2027: a term for changes to room, the BOOKING"[:52]
    cancel = "6:00 pm on Wednesday 12 May 2027: a term for cancelling room, the BOOKING"[:52]
    ticket = "skydeck-ticket, the BOOKING for Skydeck visit: 32.00 USD"[:52]
    monday = asked_of(EXAMPLES / "the-room" / "no-change-from-tuesday.json")
    assert tied(monday)[:2] == [(change, ["booking:room"]), (cancel, ["booking:room"])]
    thursday = asked_of(EXAMPLES / "the-room" / "no-change-on-thursday.json")
    assert tied(thursday) == [
        ("room, the BOOKING for Night at the hotel: 189.00 USD", ["booking:room"]),
        (ticket, ["booking:skydeck-ticket"]),
        (
            "room, the BOOKING for Night at the hotel: the seller accepts no change"[:52],
            ["booking:room"],
        ),
        ("No terms for changing are stated for skydeck-ticket.", ["booking:skydeck-ticket"]),
    ]
    untimed = asked_of(EXAMPLES / "the-room" / "the-ticket-cannot-be-cancelled.json")
    never = "skydeck-ticket, the BOOKING for Skydeck visit: the seller accepts no"[:52]
    assert tied(untimed)[1] == (never, ["booking:skydeck-ticket"])


def test_the_lines_about_an_offer_that_expires_are_tied_to_it(tmp_path: Path) -> None:
    """Sam still has to buy a ticket, before Thursday. A second OFFER states no expiry."""
    content = json.loads((EXAMPLES / "a-ticket" / "the-offer-ends-on-thursday.json").read_text())
    spare = {"id": "spare-tickets", "offer": {"options": ["skydeck"], "places": 1}, "at": FOUND}
    content["facts"].append(spare)
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    (found,) = lines_of([asked_of(path)])
    tied = {line["text"].strip()[:40]: line["about"] for line in found if offers_of(line)}
    assert tied == {
        # The purchase under its step, which ends with the time to buy before.
        "! Sam still has to buy a right to this, ": ["offer:skydeck-tickets"],
        # What the plan still pays in dollars.
        "USD: 32.00 paid; 32.00 still to buy (sky": ["offer:skydeck-tickets"],
        # The expiry among the DEADLINEs, and the OFFER that states none.
        "5:00 pm on Thursday 13 May 2027: skydeck": ["offer:skydeck-tickets"],
        "No time of expiry is stated for spare-ti": ["offer:spare-tickets"],
    }
    (purchase,) = [line for line in found if line["warns"]]
    assert purchase["text"].endswith(", before 5:00 pm on Thursday 13 May 2027.")


def test_cases_are_tied_under_a_heading_that_says_some_are_not_settled() -> None:
    """A bike on a train: another transfer might help at any time, and the rack until Thursday."""
    facts = [
        starts_at("train", 6),
        lasts("train", "PT1H"),
        cutoff("train", "PT0S"),
        starts_from("alex", "home"),
        has_object("alex", "bike"),
        every_use("bike"),
        needs_right_for("train", "bike"),
        offer("train", 1, "rack", "0.00 USD", objects=["bike"], expires=at(17, day=13)),
        no_other_right_for("train", "bike", "rack"),
    ]
    file = trip(
        ["alex"],
        ["home", "town"],
        [moves("train", "home", "town")],
        facts,
        [lock("train", "alex")],
        objects=["bike"],
    )
    asked = asked_about(file)
    assert "The trip works, or might work, in any of these cases:\n" in asked["text"]
    (found,) = lines_of([asked])
    assert [line["case"] for line in found if line["case"] is not None] == [0, 1]
    # With a cap, each case has a plan. Alex needs a seat too, from an OFFER with no price.
    # The plan under the case that is not settled might work, and both name the OFFER.
    fare = [needs_right("train"), offer("train", 1, "fare", None)]
    capped = trip(
        ["alex"],
        ["home", "town"],
        [moves("train", "home", "town")],
        [*facts, *fare],
        [lock("train", "alex"), cap("money", "1.00 USD")],
        rights=True,
        objects=["bike"],
    )
    asked = asked_about(capped)
    (found,) = lines_of([asked])
    plans = {
        line["text"].strip()[:30]: offers_of(line)
        for line in found
        if line["text"].strip().startswith("One plan that")
    }
    assert plans == {
        # Another transfer and the price of the seat, at any time: not settled.
        "One plan that might work then:": ["fare"],
        # The price of the seat, before the rack expires: the bike takes a place too.
        "One plan that works then: alex": ["fare", "rack"],
        # Another right for Alex, before the rack expires.
        "One plan that works then: a pl": ["rack"],
    }


def test_what_the_report_says_is_charged_to_a_cap_is_kept_in_its_own_words(
    tmp_path: Path,
) -> None:
    """For the cards of the BUDGETs, which say it again."""
    story = EXAMPLES / "a-ticket" / "within-the-cap.json"
    stated = stated_of(asked_of(story))
    assert stated["charged"] == {"trip-cap": "32.00 paid; 32.00 still to buy; 136.00 left"}
    assert (stated["heading"], stated["cases"]) == (None, [])
    # Each of two caps keeps its own words. They are read only under the heading of the caps:
    # a line about a FACT can start as the line of a cap does, after the name of its OPTION.
    content = json.loads(story.read_text())
    (skydeck,) = [option for option in content["options"] if option["id"] == "skydeck"]
    skydeck["name"] = "at most an hour upstairs"
    jos = {"id": "jo-money", "name": "Jo's money", "persons": ["jo"], "currencies": ["USD"]}
    content["budgets"].append(jos)
    limit = {"amount": "50.00", "currency": "USD"}
    content["decisions"].append(
        made({"id": "jo-cap", "budget": "jo-money", "spend_at_most": limit}, "jo")
    )
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    asked = asked_of(path)
    assert "\n  skydeck-time: at most an hour upstairs starts at " in asked["text"]
    assert stated_of(asked)["charged"] == {
        "trip-cap": "32.00 paid; 32.00 still to buy; 136.00 left",
        "jo-cap": "0.00 paid; 0.00 still to buy; 50.00 left",
    }


def test_a_report_on_a_plan_states_each_cap_once_more_and_both_lines_are_tied_to_it() -> None:
    """The TRIP spends at most 200.00 USD from the trip money, and the plan stays under it."""
    asked = asked_of(EXAMPLES / "a-ticket" / "within-the-cap.json")
    (found,) = lines_of([asked])
    capped = [line["text"] for line in found if line["record"] == "trip-cap"]
    assert capped == [
        "  trip-cap: the TRIP spends at most 200.00 USD from the trip money",
        "  trip-cap: at most 200.00 USD from the trip money: 32.00 paid; 32.00 still to buy;"
        " 136.00 left",
    ]


def test_the_lines_about_an_object_are_tied_to_it_and_to_the_step_they_are_about() -> None:
    """Alex collects the bags at the hotel, and has them when the flight leaves."""
    asked = asked_of(EXAMPLES / "the-bags" / "they-collect-them.json")
    (found,) = lines_of([asked])
    steps = {step["option"]: str(at) for at, step in enumerate(asked["trip"]["steps"])}
    about = {line["text"].strip(): line["about"] for line in up_to_the_ways(found) if line["about"]}
    assert about == {
        # Under the step in which Alex collects them.
        "Alex takes the bags here.": [steps["collect-bags"], "object:bags"],
        # Under "Where each OBJECT is:".
        "the bags: at the hotel when the TRIP starts; with Alex from 2:45 pm (handed over in"
        " Collect the bags)": ["object:bags"],
        "Flight home requires the bags. Just before it starts: with Alex.": [
            steps["flight"],
            "object:bags",
        ],
        # Under the starts that nobody has chosen yet.
        "Collect the bags": [steps["collect-bags"]],
    }
    # None of them is a line of the plan, a record or a case.
    for line in found:
        if line["about"]:
            assert (line["step"], line["record"], line["case"], line["warns"]) == (
                None,
                None,
                None,
                False,
            )
    # A report that states other OBJECTs than the words do ties none of those lines.
    said = asked["report"]
    one = said["objects"][0]
    odd: list[Any] = [
        [one, one],
        [{**one, "required_by": []}],
        [{**one, "required_by": [*one["required_by"], *one["required_by"]]}],
        "bags",
    ]
    for objects in odd:
        (other,) = lines_of([{**asked, "report": {**said, "objects": objects}}])
        assert not any(thing == "object:bags" for line in other[20:] for thing in line["about"])
    # So does a report in which nobody takes an OBJECT at that step, or somebody takes two.
    for hands_over in ({}, {"bags": "alex", "key": "alex"}):
        steps_said = [
            {**step, "hands_over": hands_over} if step.get("option") == "collect-bags" else step
            for step in said["itinerary"]
        ]
        (other,) = lines_of([{**asked, "report": {**said, "itinerary": steps_said}}])
        (takes,) = [line for line in other if line["text"].strip() == "Alex takes the bags here."]
        assert takes["about"] == []


def test_a_line_about_an_option_that_refuses_an_object_is_tied_to_both() -> None:
    """Alex leaves the bags at the cloakroom, and the galleries refuse them."""
    asked = asked_of(EXAMPLES / "the-bags" / "they-leave-them-at-the-cloakroom.json")
    (found,) = lines_of([asked])
    steps = {step["option"]: str(at) for at, step in enumerate(asked["trip"]["steps"])}
    under = [line for line in found if line["about"] and "Just before it starts" in line["text"]]
    # The lines go in the order of the steps, and the report as JSON lists the OPTIONs that
    # require the OBJECT apart from those that refuse it.
    assert [(line["text"].strip(), line["about"]) for line in under] == [
        (
            "Museum visit refuses the bags. Just before it starts: at the Art Institute.",
            [steps["museum-visit"], "object:bags"],
        ),
        (
            "Flight home requires the bags. Just before it starts: with Alex.",
            [steps["flight"], "object:bags"],
        ),
    ]
    said = asked["report"]
    (one,) = said["objects"]
    (bars,), (needs,) = one["refused_by"], one["required_by"]

    def tied(**other: Any) -> list[list[str]]:
        report = {**said, "objects": [{**one, **other}]}
        (lines,) = lines_of([{**asked, "report": report}])
        return [line["about"] for line in lines if "Just before it starts" in line["text"]]

    # An OPTION that requires the OBJECT and refuses it has its line about requiring first.
    both = {"required_by": [{**needs, "option": "museum-visit"}], "refused_by": [bars]}
    assert tied(**both) == [[steps["museum-visit"], "object:bags"]] * 2
    # A report that names an OPTION that the plan does not hold gives its lines no order, and
    # one with fewer OPTIONs than the words have lines says less than they do. Neither is tied.
    assert tied(refused_by=[{**bars, "option": "dinner"}]) == [[], []]
    assert tied(refused_by=[]) == [[], []]
    # A report with no list of the OPTIONs that refuse the OBJECT is not one the page knows.
    short = {key: value for key, value in one.items() if key != "refused_by"}
    (lines,) = lines_of([{**asked, "report": {**said, "objects": [short]}}])
    assert not any(line["about"] for line in lines if "Just before it starts" in line["text"])


def with_a_passport(content: dict[str, Any]) -> dict[str, Any]:
    """The FILE of the bags with a passport too, which starts, moves and is required as they are.

    Its id is a number. A page lists such a key before any other, whatever the order it came in.
    """
    content["objects"].append({"id": "17", "name": "the passport"})
    about = [fact for fact in content["facts"] if '"bags"' in json.dumps(fact)]
    for fact in about:
        other = json.loads(json.dumps(fact).replace('"bags"', '"17"'))
        content["facts"].append({**other, "id": f"{fact['id']}-too"})
    return content


def test_two_objects_taken_at_one_step_each_light_up_their_own_line(tmp_path: Path) -> None:
    content = json.loads((EXAMPLES / "the-bags" / "they-collect-them.json").read_text())
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(with_a_passport(content)))
    asked = asked_of(path)
    assert asked["report"]["answer"] == "FEASIBLE"
    (found,) = lines_of([asked])
    about = {line["text"].strip(): line["about"][-1] for line in found if line["about"]}
    assert about["Alex takes the bags here."] == "object:bags"
    assert about["Alex takes the passport here."] == "object:17"
    assert [thing for words, thing in about.items() if words.startswith("the ")] == [
        "object:bags",
        "object:17",
    ]


def test_a_line_about_an_object_is_tied_whatever_the_names_in_it_start_with(tmp_path: Path) -> None:
    """A name can start with a space. The report sets its line in by one space more."""
    content = json.loads((EXAMPLES / "the-bags" / "they-collect-them.json").read_text())
    for kind, id in (("persons", "alex"), ("objects", "bags"), ("options", "flight")):
        (named,) = [each for each in content[kind] if each["id"] == id]
        named["name"] = f" {named['name']}"
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    asked = asked_of(path)
    assert "\n     Alex takes  the bags here.\n" in asked["text"]
    (found,) = lines_of([asked])
    steps = {step["option"]: str(at) for at, step in enumerate(asked["trip"]["steps"])}
    about = [line["about"] for line in up_to_the_ways(found) if line["about"]]
    # The line that names the bags' collection among the starts that nobody has chosen is
    # about its step alone.
    assert about == [
        [steps["collect-bags"], "object:bags"],
        [steps["collect-bags"]],
        ["object:bags"],
        [steps["flight"], "object:bags"],
    ]


def test_a_warning_is_tied_to_the_step_above_it() -> None:
    """Alex and Sam would be too late for the flight if the train took its longest."""
    asked = asked_of(EXAMPLES / "flight-home" / "works-but-risky.json")
    (found,) = lines_of([asked])
    trip = cast("dict[str, Any]", asked["trip"])
    flight = [step["option"] for step in trip["steps"]].index("flight")
    (warning,) = [line for line in found if line["warns"]]
    assert warning["text"] == "    ! Alex and Sam would be 5 min too late for this."
    assert warning["step"] == flight
    shows = {
        line["step"]: line["text"]
        for line in found
        if not line["warns"] and line["step"] is not None
    }
    assert (
        shows[flight] == "  5:00 pm to 7:30 pm: Flight home, Alex and Sam. Be at O'Hare by 4:15 pm."
    )


def test_lines_are_tied_to_steps_only_where_the_plan_is_the_one_that_the_view_sent() -> None:
    """With another plan, or with no TRIP, the report is whole and no line names a step."""
    asked = asked_of(EXAMPLES / "flight-home" / "works.json")
    trip = cast("dict[str, Any]", asked["trip"])
    fewer = {**trip, "steps": trip["steps"][:-1]}
    not_a_plan = {**trip, "itinerary": False}
    for other in (fewer, not_a_plan, None):
        (found,) = lines_of([{**asked, "trip": other}])
        assert "\n".join(line["text"] for line in found) == asked["text"]
        assert all(line["step"] is None and not line["warns"] for line in found)
        # The records are still tied: they do not depend on the plan.
        assert sum(1 for line in found if line["record"] is not None) == len(
            asked["report"]["relies_on"]
        )


def test_a_line_that_only_starts_like_a_record_is_tied_to_none() -> None:
    """The money is in a currency called miles, and a BOOKING has the id miles too.

    The report says what that BOOKING paid on a line that starts with its id, and it gives the
    total in the currency on a line that starts the same way. Only the first names the record.
    """
    written = (EXAMPLES / "a-ticket" / "within-the-cap.json").read_text()
    assert "alex-skydeck-ticket" in written
    file = parse(written.replace("USD", "miles").replace("alex-skydeck-ticket", "miles"))
    found = compiler.check(file)
    as_json = report.as_json(file, found)
    assert "miles" in cast("list[str]", as_json["relies_on"])
    asked = {"text": report.as_text(file, found), "report": as_json, "trip": shown(file, found)}
    (tied,) = lines_of([asked])
    starts_so = [line for line in tied if line["text"].startswith("  miles: ")]
    assert len(starts_so) >= 3
    total = [
        line for line in starts_so if "still to buy" in line["text"] or " paid; " in line["text"]
    ]
    assert total
    assert all(line["record"] is None for line in total)
    assert sum(1 for line in starts_so if line["record"] == "miles") == len(starts_so) - len(total)


def test_a_case_in_which_the_trip_works_is_tied_to_its_line() -> None:
    """One case is a sentence. Several are a list, numbered in the order of the report as JSON."""
    one = asked_of(EXAMPLES / "several-days" / "depends-on-the-night.json")
    two = asked_of(EXAMPLES / "a-kayak-tour" / "two-things-left-open.json")
    assert (len(one["report"]["missing"]), len(two["report"]["missing"])) == (1, 2)
    first, second = lines_of([one, two])
    assert [(line["case"], line["text"]) for line in first if line["case"] is not None] == [
        (0, "The trip works if Night at the hotel takes 8 h 30 min or less.")
    ]
    assert [(line["case"], line["text"]) for line in second if line["case"] is not None] == [
        (
            0,
            "  1. Kayak tour requires swimming of one PERSON who takes part, or does not"
            " require it.",
        ),
        (1, "  2. Jo has the CAPABILITY swimming."),
    ]


def test_a_line_that_only_looks_like_a_case_is_tied_to_none() -> None:
    """A BUDGET is named like the first of a list, and the report lists the BUDGETs of the FILE."""
    written = (EXAMPLES / "a-ticket" / "depends-on-the-price.json").read_text()
    assert '"the trip money"' in written
    file = parse(written.replace('"the trip money"', '"1. the trip money"'))
    found = compiler.check(file)
    asked = {
        "text": report.as_text(file, found),
        "report": report.as_json(file, found),
        "trip": shown(file, found),
    }
    (tied,) = lines_of([asked])
    numbered = [line for line in tied if line["text"].startswith("  1. ")]
    assert [line["text"][:24] for line in numbered] == [
        "  1. A right to Skydeck ",
        "  1. the trip money: for",
    ]
    assert [line["case"] for line in numbered] == [0, None]
    assert [line["case"] for line in tied if line["case"] is not None] == [0, 1]


def test_what_a_report_says_under_a_case_is_between_the_lines_of_the_cases() -> None:
    """With a cap on what a BUDGET spends, the report shows a plan under each case.

    Each case also asks what a BOOKING paid, so the report writes them as that and one entry
    of a list. The plan is under each entry, and each line of a part is tied like a case.
    """
    written = json.loads((EXAMPLES / "a-ticket" / "depends-on-the-price.json").read_text())
    cap = {
        "id": "trip-cap",
        "budget": "trip-money",
        "spend_at_most": {"amount": "200.00", "currency": "USD"},
    }
    written["decisions"].append(made(cap, written["persons"][0]["id"]))
    file = parse(json.dumps(written))
    found = compiler.check(file)
    in_words = report.as_text(file, found)
    as_json = report.as_json(file, found)
    listed = cast("dict[str, Any]", as_json["missing_in_lists"])
    assert [len(entries) for entries in listed["one_from_each"]] == [2]
    asked = {"text": in_words, "report": as_json, "trip": shown(file, found)}
    (tied,) = lines_of([asked])
    states = [line for line in tied if line["case"] is not None]
    assert [(line["case"], line["text"][:30]) for line in states] == [
        (0, "  - The FILE states what alex-"),
        (1, "  1. A right to Skydeck visit "),
        (2, "  2. A place from skydeck-tick"),
    ]
    # Between the two entries is what the report says of the first, further in: its plan.
    first, second = (tied.index(line) for line in states[1:])
    between = tied[first + 1 : second]
    assert between
    assert all(line["text"].startswith("     ") and line["case"] is None for line in between)
    assert all(line["under"] == 1 for line in between)
    # With a line numbered out of turn under the list, the words are not the cases of the
    # report as JSON, and nothing is tied.
    lines = in_words.split("\n")
    after = tied.index(states[-1]) + 3
    out_of_turn = "\n".join([*lines[:after], "  4. Something else.", *lines[after:]])
    (tied,) = lines_of([{**asked, "text": out_of_turn}])
    assert all(line["case"] is None for line in tied)
    # Nor with a list of another length than the JSON's.
    other = in_words.replace("one entry of these 2.", "one entry of these 3.")
    (tied,) = lines_of([{**asked, "text": other}])
    assert all(line["case"] is None for line in tied)


def test_cases_are_tied_only_where_the_report_states_each_of_them() -> None:
    """With another report as JSON, the report in words is whole and no line states a case."""
    asked = asked_of(EXAMPLES / "a-kayak-tour" / "two-things-left-open.json")
    said = asked["report"]
    odd: list[Any] = [
        None,
        {},
        # Another answer, more cases or fewer than the words list, and what is no list of cases.
        {**said, "answer": "FEASIBLE"},
        {**said, "missing": [*said["missing"], said["missing"][0]]},
        {**said, "missing": said["missing"][:1]},
        {**said, "missing": "swimming"},
        {**said, "missing": [said["missing"][0], "swimming"]},
        {**said, "missing": [said["missing"][0], [None]]},
        {**said, "missing": []},
    ]
    for found in lines_of([{**asked, "report": other} for other in odd]):
        assert "\n".join(line["text"] for line in found) == asked["text"]
        assert all(line["case"] is None for line in found)


def test_a_report_that_names_nothing_the_page_can_read_ties_no_record() -> None:
    asked = asked_of(EXAMPLES / "flight-home" / "cannot-work.json")
    odd: list[Any] = [
        None,
        {},
        {"conflict": "visit-time"},
        {"conflict": [1, None, ["visit-time"]], "relies_on": {"visit-time": True}},
    ]
    for found in lines_of([{**asked, "report": other} for other in odd]):
        assert "\n".join(line["text"] for line in found) == asked["text"]
        assert all(line["record"] is None for line in found)
    # A line that starts like a record, with an id that the report does not name, is tied to none.
    (found,) = lines_of([{**asked, "report": {"conflict": ["visit-time"]}}])
    assert [line["record"] for line in found if line["record"] is not None] == ["visit-time"]


CHOSEN = EXAMPLES / "opening-hours" / "one-to-three-hours.json"
ONE_LENGTH = "The planners choose this length. The plan shows the shortest with which it works:"
LENGTHS = (
    "The planners choose these lengths. The plan shows the shortest with which it works for each:"
)


# Where a limit from below on the time spent might add up two or more OPTIONs of the plan.
GIVEN = ", given the lengths of the OPTIONs before it in the FILE:"


def chosen_lines(found: list[Line]) -> tuple[Line, list[Line]]:
    """The line over the lengths that the planners choose, and the lines under it."""
    added_up = tuple(heading.removesuffix(":") + GIVEN for heading in (ONE_LENGTH, LENGTHS))
    return lines_under(found, (ONE_LENGTH, LENGTHS, *added_up))


def lines_under(found: list[Line], headings: tuple[str, ...]) -> tuple[Line, list[Line]]:
    """The first line that is one of these headings, and the lines set in under it."""
    at = next(n for n, line in enumerate(found) if line["text"] in headings)
    rows: list[Line] = []
    for line in found[at + 1 :]:
        if not line["text"].startswith("  "):
            break
        rows.append(line)
    return found[at], rows


def step_of(asked: dict[str, Any], option: str) -> str:
    """The step that this OPTION is in the TRIP that the view sent, as the page names a step."""
    return str([step["option"] for step in asked["trip"]["steps"]].index(option))


def test_the_line_of_a_length_that_the_planners_choose_is_tied_to_its_step() -> None:
    """The museum visit takes between one hour and three, as the planners choose. The plan has
    it take one hour, and the report says so on a line of its own. That line is about the step
    of the visit."""
    asked = asked_of(CHOSEN)
    assert asked["report"]["controllable"] == ["museum"]
    (found,) = lines_of([asked])
    heading, (line,) = chosen_lines(found)
    assert heading["text"] == ONE_LENGTH
    assert line["text"] == "  1 h for Museum visit"
    assert (line["about"], line["step"], line["record"], line["case"]) == (
        [step_of(asked, "museum")],
        None,
        None,
        None,
    )
    # The heading is tied to nothing.
    assert (heading["about"], heading["step"], heading["record"]) == ([], None, None)


def two_chosen() -> dict[str, Any]:
    """The same day, where the planners also choose how long lunch takes: an hour or longer."""
    content = json.loads(CHOSEN.read_text())
    content["facts"] = [
        lasts_as_chosen("lunch", "PT1H") if fact["id"] == "lunch-length" else fact
        for fact in content["facts"]
    ]
    return asked_about(parse(json.dumps(content)))


def test_each_length_that_the_planners_choose_has_a_line_of_its_own_step() -> None:
    asked = two_chosen()
    assert asked["report"]["controllable"] == ["museum", "lunch"]
    (found,) = lines_of([asked])
    heading, rows = chosen_lines(found)
    assert heading["text"] == LENGTHS
    assert [line["text"] for line in rows] == [
        "  1 h for Museum visit",
        "  1 h for Lunch in the park",
    ]
    assert [line["about"] for line in rows] == [
        [step_of(asked, "museum")],
        [step_of(asked, "lunch")],
    ]
    assert (heading["about"], heading["step"], heading["record"]) == ([], None, None)


def test_the_lines_of_chosen_lengths_are_tied_only_where_the_words_and_the_json_agree() -> None:
    """The page ties these lines by what the report as JSON lists and by what the view sent.
    Where the three do not say the same, it ties none of them."""
    asked = two_chosen()
    found, sent, words = asked["report"], asked["trip"], asked["text"]

    def tied(other: dict[str, Any]) -> list[list[str]]:
        (lines,) = lines_of([{**asked, **other}])
        return [line["about"] for line in chosen_lines(lines)[1]]

    assert tied({}) == [[step_of(asked, "museum")], [step_of(asked, "lunch")]]
    untied: list[list[str]] = [[], []]
    # The report as JSON lists fewer OPTIONs, more, the two in the other order, or no ids.
    odd: list[Any] = [
        ["museum"],
        ["museum", "lunch", "breakfast"],
        ["lunch", "museum"],
        [],
        None,
        "museum",
        ["museum", 3],
        ["museum", "nothing"],
    ]
    for listed in odd:
        assert tied({"report": {**found, "controllable": listed}}) == untied, listed
    assert tied({"report": None}) == untied

    def with_option(id: str, **changed: Any) -> dict[str, Any]:
        options = [{**each, **changed} if each["id"] == id else each for each in sent["options"]]
        return {"trip": {**sent, "options": options}}

    # The view sent the visit with a length that nobody chooses, with no length, or under
    # another name.
    (visit,) = [each for each in sent["options"] if each["id"] == "museum"]
    assert visit["length"] == {
        "shortest": 3600,
        "longest": 10800,
        "contingent": False,
        "controllable": True,
    }
    assert tied(with_option("museum", length={**visit["length"], "controllable": False})) == untied
    assert tied(with_option("museum", length=None)) == untied
    assert tied(with_option("museum", name="Museum")) == untied
    assert tied({"trip": None}) == untied
    # The report as JSON gives the visit's step another length, or no end.
    itinerary: list[dict[str, Any]] = found["itinerary"]
    for end in ("start", None):
        steps = [
            {**step, "end": None if end is None else step[end]}
            if step.get("option") == "museum"
            else step
            for step in itinerary
        ]
        assert tied({"report": {**found, "itinerary": steps}}) == untied
    # The words hold the heading twice, the heading for one length, or a line too few.
    part = f"{LENGTHS}\n  1 h for Museum visit\n  1 h for Lunch in the park\n"
    assert words.count(part) == 1
    # With the heading twice, no line under either is tied.
    (twice,) = lines_of([{**asked, "text": words.replace(part, f"{part}\n{part}")}])
    assert [line["about"] for line in twice if line["text"].startswith("  1 h for ")] == [[]] * 4
    one = part.replace(LENGTHS, ONE_LENGTH)
    assert tied({"text": words.replace(part, one)}) == untied
    assert tied({"text": words.replace(part, f"{LENGTHS}\n  1 h for Museum visit\n")}) == [[]]


def test_every_example_ties_the_lines_of_the_lengths_that_the_planners_choose() -> None:
    """Each example whose plan has such a length: one line for each, about the step of its
    OPTION."""
    met = 0
    for path in FILES:
        asked = asked_of(path)
        chosen = asked["report"].get("controllable")
        if chosen is None:
            assert "The planners choose th" not in asked["text"], path.name
            continue
        met += 1
        (found,) = lines_of([asked])
        _, rows = chosen_lines(found)
        assert [line["about"] for line in rows] == [[step_of(asked, id)] for id in chosen], (
            path.name
        )
    assert met >= 2


ONE_START = (
    "The planners choose when this starts, and nobody has chosen yet. The plan shows it at the"
    " time that a fixed rule gives:"
)
STARTS = (
    "The planners choose when these start, and nobody has chosen yet. The plan shows each at"
    " the time that a fixed rule gives:"
)


def starts_lines(found: list[Line]) -> tuple[Line, list[Line]]:
    """The line over the starts that the planners choose and nobody has chosen yet, and the
    lines under it."""
    return lines_under(found, (ONE_START, STARTS))


def test_the_line_of_a_start_that_nobody_has_chosen_is_tied_to_its_step() -> None:
    """The museum opens from 11 am to 1 pm, and nobody has said when Alex goes. The report
    names the visit on a line of its own, and that line is about the step of the visit."""
    asked = asked_of(CHOSEN)
    assert asked["report"]["starts_to_choose"] == ["museum"]
    (found,) = lines_of([asked])
    heading, (line,) = starts_lines(found)
    assert heading["text"] == ONE_START
    assert line["text"] == "  Museum visit"
    assert (line["about"], line["step"], line["record"], line["case"]) == (
        [step_of(asked, "museum")],
        None,
        None,
        None,
    )
    assert (heading["about"], heading["step"], heading["record"]) == ([], None, None)


def two_to_choose() -> dict[str, Any]:
    """The same day, where lunch in the park can start at any time too."""
    content = json.loads(CHOSEN.read_text())
    content["facts"] = [
        {"id": "lunch-time", "option": "lunch", "starts_any_time": True, "at": fact["at"]}
        if fact["id"] == "lunch-time"
        else fact
        for fact in content["facts"]
    ]
    return asked_about(parse(json.dumps(content)))


def test_the_lines_of_starts_to_choose_are_tied_only_where_the_words_and_the_json_agree() -> None:
    """The page ties these lines by what the report as JSON lists and by what the view sent.
    Where the three do not say the same, it ties none of them."""
    asked = two_to_choose()
    found, sent, words = asked["report"], asked["trip"], asked["text"]
    assert found["starts_to_choose"] == ["museum", "lunch"]

    def tied(other: dict[str, Any]) -> list[list[str]]:
        (lines,) = lines_of([{**asked, **other}])
        return [line["about"] for line in starts_lines(lines)[1]]

    assert tied({}) == [[step_of(asked, "museum")], [step_of(asked, "lunch")]]
    untied: list[list[str]] = [[], []]
    odd: list[Any] = [
        ["museum"],
        ["museum", "lunch", "breakfast"],
        ["lunch", "museum"],
        [],
        None,
        "museum",
        ["museum", 3],
        ["museum", "nothing"],
    ]
    for listed in odd:
        assert tied({"report": {**found, "starts_to_choose": listed}}) == untied, listed
    assert tied({"report": None}) == untied

    def with_option(id: str, **changed: Any) -> dict[str, Any]:
        options = [{**each, **changed} if each["id"] == id else each for each in sent["options"]]
        return {"trip": {**sent, "options": options}}

    # The view sent lunch with a fixed start, with no window and not at any time, or under
    # another name.
    (lunch,) = [each for each in sent["options"] if each["id"] == "lunch"]
    assert (lunch["start"], lunch["any_time"], lunch["windows"]) == (None, True, [])
    (museum,) = [each for each in sent["options"] if each["id"] == "museum"]
    assert museum["start"] is None and museum["windows"]
    assert tied(with_option("lunch", start=museum["windows"][0]["earliest"])) == untied
    assert tied(with_option("lunch", any_time=False)) == untied
    assert tied(with_option("museum", windows=[])) == untied
    assert tied(with_option("lunch", name="Lunch")) == untied
    assert tied({"trip": None}) == untied
    # The words hold the heading twice, the heading for one start, or a line too few.
    part = f"{STARTS}\n  Museum visit\n  Lunch in the park\n"
    assert words.count(part) == 1
    (twice,) = lines_of([{**asked, "text": words.replace(part, f"{part}\n{part}")}])
    named = ("  Museum visit", "  Lunch in the park")
    assert [line["about"] for line in twice if line["text"] in named] == [[]] * 4
    assert tied({"text": words.replace(part, part.replace(STARTS, ONE_START))}) == untied
    assert tied({"text": words.replace(part, f"{STARTS}\n  Museum visit\n")}) == [[]]


def test_every_example_ties_the_lines_of_the_starts_to_choose() -> None:
    """Each example whose plan has a start that the planners choose and nobody has chosen:
    one line for each, about the step of its OPTION."""
    met = 0
    for path in FILES:
        asked = asked_of(path)
        listed = asked["report"].get("starts_to_choose")
        if listed is None:
            assert "nobody has chosen yet" not in asked["text"], path.name
            continue
        met += 1
        (found,) = lines_of([asked])
        _, rows = starts_lines(found)
        assert [line["about"] for line in rows] == [[step_of(asked, id)] for id in listed], (
            path.name
        )
    assert met >= 2


def test_the_lines_about_a_place_of_the_weekend_are_tied_to_its_offer() -> None:
    """Alex still has to buy the weekend, at the step of Friday night, and has a right to
    Saturday night with that place. Both lines are tied to the OFFER."""
    asked = asked_of(EXAMPLES / "a-weekend-stay" / "the-weekend-is-offered.json")
    (found,) = lines_of([asked])
    warned = [(line["text"], line["step"], line["about"]) for line in found if line["warns"]]
    assert warned == [
        (
            "    ! Alex still has to buy a right to this and Saturday night at the hotel, from"
            " the-weekend, for 300.00 USD from Alex's card.",
            0,
            ["offer:the-weekend"],
        ),
        (
            "    ! Alex has a right to this with the place from the-weekend bought for Friday"
            " night at the hotel.",
            1,
            ["offer:the-weekend"],
        ),
    ]
    # Where the report as JSON buys no place of it, neither line is tied.
    (other,) = lines_of([{**asked, "report": {**asked["report"], "to_buy": []}}])
    assert all(line["about"] == [] for line in other if line["warns"])


def test_the_lines_of_the_ways_left_are_tied_to_what_each_is_about() -> None:
    """Alex and Sam fly home to Denver. Each line of the ways left is tied to its WANT, its two
    PLACEs or its OPTION, one line to an entry of the report as JSON."""
    asked = asked_of(EXAMPLES / "ending-in-denver" / "works.json")
    (found,) = lines_of([asked])
    steps = {step["option"]: str(at) for at, step in enumerate(asked["trip"]["steps"])}
    ways = found[found.index(next(line for line in found if line["text"] in WAYS_LEFT)) :]
    assert [line["about"] for line in ways if line["text"].startswith("  ")] == [
        ["place:hotel", "place:art-institute"],
        ["place:art-institute", "place:hotel"],
        ["place:art-institute", "place:ohare"],
        ["place:ohare", "place:denver"],
        [steps["museum-visit"]],
        [steps["flight"]],
    ]
    # Nothing else in the report is about them: they are read by themselves.
    assert all(
        not line["about"] for line in but_the_starts(up_to_the_ways(found)) if line["text"].strip()
    )
    # Where a list of the report as JSON has another number of entries than the words have
    # lines, its lines are tied to nothing. The other lists are tied as before.
    left = asked["report"]["ways_left"]
    fewer = {
        **asked,
        "report": {**asked["report"], "ways_left": {**left, "travel": left["travel"][1:]}},
    }
    (other,) = lines_of([fewer])
    shown = other[other.index(next(line for line in other if line["text"] in WAYS_LEFT)) :]
    assert [line["about"] for line in shown if line["text"].startswith("  ")] == [
        *([[]] * 4),
        [steps["museum-visit"]],
        [steps["flight"]],
    ]
    # A WANT that somebody must have or likes is tied to its WANT.
    (late,) = lines_of([asked_of(EXAMPLES / "an-evening-out" / "a-late-show.json")])
    assert [line["about"] for line in late if line["about"]] == [
        ["want:blues"],
        ["want:deep-dish"],
        ["want:view"],
    ]


def test_the_lines_of_what_a_place_costs_to_take_back_are_tied_to_each_offer() -> None:
    """Sam may buy a Skydeck ticket that is free to cancel until noon on Friday. The line that
    says what a place of the OFFER costs to take back is tied to the OFFER."""
    asked = asked_of(EXAMPLES / "a-ticket" / "refundable-until-friday-noon.json")
    (found,) = lines_of([asked])
    heading = next(
        at for at, line in enumerate(found) if line["text"].startswith("What a place of each OFFER")
    )
    rows = [line["about"] for line in found[heading + 1 :] if line["text"].strip()]
    assert rows == [["offer:skydeck-tickets"]]
    # Where the report as JSON lists another number of OFFERs than the words have lines, the
    # line is tied to nothing.
    (other,) = lines_of([{**asked, "report": {**asked["report"], "offer_terms": []}}])
    assert [line["about"] for line in other[heading + 1 :] if line["text"].strip()] == [[]]


def test_the_lines_of_the_wants_in_words_only_are_tied_to_each_want() -> None:
    """Sam must not rush from one thing to the next, in Sam's words. The line that lists the
    WANT, right after what the report says of the answer, is tied to the WANT."""
    asked = asked_of(EXAMPLES / "an-evening-out" / "in-no-rush.json")
    (found,) = lines_of([asked])
    heading = next(
        at for at, line in enumerate(found) if line["text"].startswith("WANTs in words only")
    )
    assert found[heading + 1]["text"].startswith("  no-rush: ")
    assert found[heading + 1]["about"] == ["want:no-rush"]
    assert found[heading + 2]["text"] == ""
    # Where the report as JSON lists another number of WANTs than the words have lines, or
    # another WANT, the line is tied to nothing.
    for in_words in ([], [{**asked["report"]["in_words"][0], "want": "blues"}], "no-rush"):
        (other,) = lines_of([{**asked, "report": {**asked["report"], "in_words": in_words}}])
        assert other[heading + 1]["about"] == []
