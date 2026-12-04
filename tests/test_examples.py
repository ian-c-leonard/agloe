"""Every example FILE gives the result written beside it."""

import json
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
    itinerary = check(file).itinerary
    if itinerary:
        assert broken(file, worst_case(file), itinerary) == []
        assert needless(file, worst_case(file), itinerary) == []


def test_every_expected_result_has_its_file() -> None:
    for result in EXAMPLES.rglob("*.expected.json"):
        name = result.name.replace(".optimize.expected.json", ".json")
        assert result.with_name(name.replace(".expected.json", ".json")) in FILES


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
    reference OPTIMIZER, which tries every plan, ranks the plans the same way."""
    file = read(path)
    found = compiler.rank(file)
    assert found is not None
    assert optimizer.rank(file) == found
    expected = json.loads(path.with_name(path.stem + ".optimize.expected.json").read_text())
    assert optimizer_report.as_json(file, found) == expected
    assert main(["optimize", str(path)]) == 0
    assert (
        capsys.readouterr().out == path.with_name(path.stem + ".optimize.expected.txt").read_text()
    )


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_the_clock_of_a_report_is_the_one_its_text_uses(path: Path) -> None:
    """Times are on the clocks of the FILE's time zone, with offsets only where they change.

    Each step of the plan is shown with its start as the clock writes it. That start has
    its offset where the times shown have more than one, and where the clocks show it twice.
    """
    file = read(path)
    found = check(file)
    clock = report.clock_for(file, found)
    assert clock.zone == file.zone
    lines = path.with_name(path.stem + ".expected.txt").read_text().split("\n")
    for step in found.itinerary:
        start = clock.time(step.start)
        assert any(line.startswith(f"  {start} to ") for line in lines), start
        assert ("(UTC" in start) == (clock.offsets or comes_twice(step.start, file.zone))


def test_an_offset_from_utc_is_written_to_the_second_where_it_has_seconds() -> None:
    assert report.offset_from_utc(timedelta(hours=-5)) == "UTC-5"
    assert report.offset_from_utc(timedelta(hours=5, minutes=30)) == "UTC+5:30"
    assert report.offset_from_utc(timedelta(minutes=9, seconds=21)) == "UTC+0:09:21"
