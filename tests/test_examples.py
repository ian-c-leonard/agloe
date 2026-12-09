"""Every example FILE gives the result written beside it."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.answers import check
from agloe.cli import main
from agloe.file import comes_twice, read
from agloe.reference import broken, needless, worst_case
from tests.stories import EXAMPLES

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)


def expected_beside(path: Path) -> Path:
    return path.with_name(path.stem + ".expected.json")


def test_there_are_examples() -> None:
    assert len(FILES) >= 5


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_example_gives_its_expected_result(path: Path) -> None:
    file = read(path)
    assert report.as_json(file, check(file)) == json.loads(expected_beside(path).read_text())


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_example_gives_the_same_result_every_time(path: Path) -> None:
    assert check(read(path)) == check(read(path))


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_the_itinerary_shown_works_and_has_nothing_needless(path: Path) -> None:
    file = read(path)
    found = check(file)
    itinerary = found.itinerary
    # Each LOCK that lists OPTIONs is a LOCK of the one that it takes.
    file = file.taking(dict(found.firsts))
    if itinerary:
        assert broken(file, worst_case(file), itinerary) == []
        assert needless(file, worst_case(file), itinerary) == []


def test_every_expected_result_has_its_file() -> None:
    for result in EXAMPLES.rglob("*.expected.json"):
        name = result.name.replace(".optimize.expected.json", ".json")
        assert result.with_name(name.replace(".expected.json", ".json")) in FILES


# The FILEs whose TRIP cannot work.
INFEASIBLE = [
    path
    for path in FILES
    if json.loads(expected_beside(path).read_text())["answer"] == "INFEASIBLE"
]


@pytest.mark.parametrize("path", INFEASIBLE, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_the_solver_finds_the_fixes_that_trying_every_plan_finds(path: Path) -> None:
    """Each fix that takes PERSONs out of LOCKs works, and both searches find the same."""
    file = read(path)
    found = compiler.repair(file)
    assert optimizer.repair(file) == found
    for fix in found.fixes:
        taken = [(lock, person) for lock, persons in fix.out for person in persons]
        assert compiler.check(optimizer.taken_out(file, taken)).answer.value == "FEASIBLE"


# The FILEs that have the OPTIMIZER's expected report beside them as well.
OPTIMIZED = [
    path for path in FILES if path.with_name(path.stem + ".optimize.expected.json").exists()
]


def test_there_are_examples_of_the_optimizer() -> None:
    assert len(OPTIMIZED) >= 5
    for path in OPTIMIZED:
        assert path.with_name(path.stem + ".optimize.expected.txt").is_file()


@pytest.mark.parametrize("path", OPTIMIZED, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_example_gives_the_optimizers_expected_result(
    path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The OPTIMIZER with the solver gives the expected report, as JSON and in words, and the
    reference OPTIMIZER, which tries every plan, ranks the plans the same way, finds the same
    likes and dislikes left out, with the same answers, and finds the same fixes where no plan
    works."""
    file = read(path)
    expected = json.loads(path.with_name(path.stem + ".optimize.expected.json").read_text())
    found = compiler.rank(file)
    assert optimizer.rank(file) == found
    if found is None:
        report = compiler.check(file)
        mended = compiler.repair(file)
        assert optimizer.repair(file) == mended
        assert optimizer_report.as_json(file, report, mended) == expected
        assert main(["optimize", str(path)]) == 1
    else:
        left = compiler.left_out(file, found)
        assert optimizer.left_out(file, found) == left
        assert optimizer_report.as_json(file, found, left_out=left) == expected
        assert main(["optimize", str(path)]) == 0
    assert (
        capsys.readouterr().out == path.with_name(path.stem + ".optimize.expected.txt").read_text()
    )


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_the_clock_of_a_report_is_the_one_its_text_uses(path: Path) -> None:
    """Each time is on the clocks where it happens, with offsets only where they change.

    Each step of the plan is shown with its start on the clocks on which it starts, which the
    heading of its day names. That start has its offset where the times shown on the clocks of
    one zone have more than one, and where the clocks show it twice.
    """
    file = read(path)
    found = check(file)
    clock = report.clock_for(file, found)
    assert clock.zone == file.zone
    lines = path.with_name(path.stem + ".expected.txt").read_text().split("\n")
    zones = report.step_zones(file, found.itinerary)
    for step, (starts, _) in zip(found.itinerary, zones, strict=True):
        start = replace(clock.on(starts), labels=False).time(step.start)
        assert any(line.startswith(f"  {start} to ") for line in lines), start
        assert ("(UTC" in start) == (clock.offsets or comes_twice(step.start, starts))
        assert any(line.endswith(f" (times in {starts})") for line in lines), starts


def test_an_offset_from_utc_is_written_to_the_second_where_it_has_seconds() -> None:
    assert report.offset_from_utc(timedelta(hours=-5)) == "UTC-5"
    assert report.offset_from_utc(timedelta(hours=5, minutes=30)) == "UTC+5:30"
    assert report.offset_from_utc(timedelta(minutes=9, seconds=21)) == "UTC+0:09:21"
