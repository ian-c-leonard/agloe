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
from agloe.file import asking, read
from agloe.optimizer import rank, side_by_side, weigh
from tests.stories import EXAMPLES

SKILLS = sorted((Path(__file__).parent.parent / "skills").glob("*/SKILL.md"))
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
    keys |= keys_of(optimizer_report.weighed_as_json(file, weigh(file)))
    bar = EXAMPLES.parent / "docs" / "walkthrough" / "alternatives" / "bar.json"
    comparison = asking(file, [bar.read_text()])
    first = rank(comparison)
    assert first is not None
    return keys | keys_of(
        optimizer_report.as_json(comparison, first, variants=side_by_side(comparison))
    )


def test_there_is_a_skill() -> None:
    assert [path.parent.name for path in SKILLS] == ["check-a-change", "keep-it-open"]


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
    assert named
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
    assert named
    assert named <= keys_of_reports(), named - keys_of_reports()
