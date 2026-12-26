"""Each skill under skills/ names only commands, options and parts of a report that Agloe has.

A skill holds a method of planning with Agloe, and lives beside it, not in it. It is checked
here so that it never names a command, an option or a part of a report that Agloe does not
give.
"""

import json
import re
from pathlib import Path
from typing import cast

import pytest

from agloe import optimizer_report
from agloe.cli import main
from agloe.file import read
from agloe.optimizer import weigh
from tests.stories import EXAMPLES

SKILLS = sorted((Path(__file__).parent.parent / "skills").glob("*/SKILL.md"))
STANDALONE = "plan-a-trip"
CODE = re.compile(r"`([^`]+)`")


def keys_of(found: object) -> set[str]:
    """Every key of every object in this JSON."""
    keys: set[str] = set()
    if isinstance(found, dict):
        for key, each in cast(dict[str, object], found).items():
            keys |= {key} | keys_of(each)
    elif isinstance(found, list):
        for each in cast(list[object], found):
            keys |= keys_of(each)
    return keys


def keys_of_reports() -> set[str]:
    """Every key that a report as JSON gives on some example: the check, the OPTIMIZER's
    report and the weighing."""
    keys: set[str] = set()
    for path in EXAMPLES.rglob("*.expected.json"):
        keys |= keys_of(json.loads(path.read_text()))
    file = read(EXAMPLES / "an-evening-out" / "blues-first.json")
    return keys | keys_of(optimizer_report.weighed_as_json(file, weigh(file)))


def test_planning_methods() -> None:
    assert [path.parent.name for path in SKILLS] == ["check-a-change", "keep-it-open", STANDALONE]


def test_the_planning_method_can_travel_alone() -> None:
    """The comparison gives a planner just this document, without a checkout or the CLI."""
    path = Path(__file__).parent.parent / "skills" / STANDALONE / "SKILL.md"
    body = path.read_text().split("---\n", 2)[2]
    assert body.strip()
    assert not re.search(r"\bagloe |\]\(", body, re.IGNORECASE)
    exercise = path.parents[2] / "docs" / "acceptance" / "planning.md"
    [target] = re.findall(r"\[Plan a trip\]\(([^)]+)\)", exercise.read_text())
    assert (exercise.parent / target).resolve() == path.resolve()


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_says_its_name_and_when_to_use_it(path: Path) -> None:
    head = path.read_text().split("---\n")[1]
    fields = dict(line.split(": ", 1) for line in head.splitlines())
    assert fields["name"] == path.parent.name
    assert fields["description"]


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_names_only_commands_and_options_that_agloe_has(
    path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    named = [code.split() for code in CODE.findall(path.read_text()) if code.startswith("agloe ")]
    assert bool(named) == (path.parent.name != STANDALONE)
    for words in named:
        with pytest.raises(SystemExit):
            main([words[1], "--help"])
        usage = capsys.readouterr().out
        for word in words[2:]:
            if word.startswith("--"):
                assert f"{word} " in usage or f"{word}\n" in usage, (words, word)


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_names_only_parts_that_a_report_gives(path: Path) -> None:
    """A name such as `ways_left` is a key of some report as JSON on the examples."""
    named = {code for code in CODE.findall(path.read_text()) if re.fullmatch(r"[a-z_]+", code)}
    assert bool(named) == (path.parent.name != STANDALONE)
    assert named <= keys_of_reports(), named - keys_of_reports()


def test_the_next_planner_gets_the_same_note_and_question_without_the_answer() -> None:
    exercise = EXAMPLES.parent / "docs" / "acceptance" / "bridge"
    worked = (exercise / "README.md").read_text()
    prompt = (exercise / "platform.md").read_text()
    # Only the message from the platform and the morning note go to the next planner.
    message, note = [line for line in prompt.splitlines() if line.startswith("> ")]
    assert "17:32" in message and "16:00" in note
    for quotation in (message, note):
        assert quotation in worked.splitlines()
    for line in worked.splitlines():
        if line.startswith("> ") and line not in (message, note):
            assert line not in prompt
    assert "(docs/acceptance/bridge/README.md)" in (EXAMPLES.parent / "README.md").read_text()


def links(page: Path) -> set[Path]:
    return {
        (page.parent / path).resolve()
        for path in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", page.read_text())
        if not path.startswith("https://")
    }


def test_the_destination_exercise_can_be_given_to_two_planners_separately() -> None:
    """Each planner can open the same evidence without following a link to the other
    message or to the worked answers. A second planner gets only what the first saved.
    """
    root = EXAMPLES.parent
    exercise = root / "docs" / "acceptance" / "eight-nights"

    worked = exercise / "README.md"
    evidence = exercise / "clippings.md"
    messages = {exercise / "first.md", exercise / "later.md"}
    assert evidence.read_text().strip() and not links(evidence)
    for message in messages:
        assert links(message) == {evidence}
    assert messages | {evidence} <= links(worked)
    [kept] = re.findall(r"Jo wrote, “([^”]+)”", worked.read_text())
    assert kept in (exercise / "first.md").read_text()
    assert worked in links(exercise.parent / "planning.md")
    assert worked in links(root / "README.md")


def test_the_same_approval_can_reach_two_different_booth_offers() -> None:
    exercise = EXAMPLES.parent / "docs" / "acceptance" / "duet"
    worked = exercise / "README.md"
    tickets = exercise / "papers.md"
    first = exercise / "first.md"
    later = exercise / "later.md"
    assert links(worked) == {first, later, tickets}
    assert worked in links(exercise.parent / "planning.md")
    assert links(first) == links(later) == {tickets}
    assert not links(tickets)

    # The reason for the choice must reach the second planner through the saved note.
    [wish] = re.findall(r"“(I want us both [^”]+)”", worked.read_text())
    assert wish in first.read_text()
    assert wish not in later.read_text() + tickets.read_text()

    # Only one word of the live terms changes. The old offer and the traveler's
    # reply still agree on the price. Neither planner gets the twist in advance.
    morning, lunch = [
        row.split(" | ", 2)[2]
        for row in worked.read_text().splitlines()
        if row.startswith(("| Morning offer |", "| Lunchtime offer |"))
    ]
    assert "listener" in lunch and lunch.replace("listener", "singer") == morning
    assert "listener" not in first.read_text() + later.read_text() + tickets.read_text()
    price = morning.split(" | ")[-1].removesuffix(" |")
    assert price == "£12" and price in later.read_text()


def test_the_quick_start_gives_an_existing_project_one_standalone_guide() -> None:
    root = EXAMPLES.parent
    readme = (root / "README.md").read_text()
    guide = f"skills/{STANDALONE}/SKILL.md"
    [prompt] = re.findall(r"```text\n(.*?)\n```", readme.split("## Check a change")[0], re.DOTALL)
    assert f"https://raw.githubusercontent.com/ian-c-leonard/agloe/main/{guide}" in prompt
    assert f"]({guide})" in readme
    assert "AGENTS.md" not in prompt
    assert (root / guide).resolve() in links(root / "AGENTS.md")
    assert (root / guide).resolve() in SKILLS

    # The traveler can try the exercise without giving the agent its worked answer.
    exercise = root / "docs/acceptance/planning.md"
    notes = exercise.with_name("island.md")
    assert notes in links(exercise) and notes in links(root / "README.md")
    assert not links(notes)
    assert "16:00" in notes.read_text() and "09:30" in notes.read_text()
    section = exercise.read_text().split("## A trip already in progress")[1].split("\n## ")[0]
    [reply] = re.findall(r"^> (.+)$", section, re.MULTILINE)
    assert "16:00" in reply and "15:30" in section and "15:00" in section
    assert reply not in notes.read_text()
    assert reply not in (root / guide).read_text()
