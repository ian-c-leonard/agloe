"""A check can work in several processes at once, and its report is the same as with one. So
can the checks that the OPTIMIZER's report holds.

Only how soon the report comes changes. The processes start when the check first needs them
and stop when it is done.
"""

import json
from pathlib import Path
from random import Random

import pytest

from agloe import answers, compiler
from agloe.answers import Answer
from agloe.cli import main
from agloe.file import File, read
from tests.stories import EXAMPLES
from tests.test_cross_check import random_trip
from tests.test_offers_for_objects import a_trip_with_offers
from tests.test_offers_that_expire import generated, with_a_cap

UNDETERMINED = sorted(
    path
    for path in EXAMPLES.rglob("*.json")
    if not path.name.endswith(".expected.json")
    and json.loads(path.with_name(path.stem + ".expected.json").read_text())["answer"]
    == "UNDETERMINED"
)


def test_there_are_undetermined_examples() -> None:
    assert len(UNDETERMINED) > 20


def test_every_undetermined_example_gives_the_same_report_in_two_processes() -> None:
    for path in UNDETERMINED:
        file = read(path)
        assert compiler.check(file, jobs=2) == compiler.check(file), path


def random_files() -> list[File]:
    """Random UNDETERMINED trips: plain ones, ones with OFFERs, OBJECTs and caps, and ones whose
    OFFERs expire in a FILE that states no time now, with a cap."""
    rng = Random(4)
    files = [random_trip(rng, 0.3, with_wants=0.5, with_rights=0.5) for _ in range(60)]
    files += [a_trip_with_offers(rng, number) for number in range(20)]
    for file in map(with_a_cap, generated(30, with_now=False, seed=5)):
        if all(each.budget in {pot.id for pot in file.budgets} for each in file.caps.values()):
            files.append(file)
    return [file for file in files if compiler.check(file).answer is Answer.UNDETERMINED]


def test_random_trips_give_the_same_report_in_three_processes() -> None:
    files = random_files()
    assert len(files) > 20
    for file in files:
        assert compiler.check(file, jobs=3) == compiler.check(file)
        assert answers.check(file, jobs=3) == answers.check(file)


def leaves_something_out(expected: Path) -> bool:
    """Whether the OPTIMIZER's expected report on an example names something that the plan
    shown first leaves out."""
    first: dict[str, object] | None = json.loads(expected.read_text())["first"]
    return bool(first and first["left_out"])


LEAVES_OUT = sorted(
    path.with_name(path.name.removesuffix(".optimize.expected.json") + ".json")
    for path in EXAMPLES.rglob("*.optimize.expected.json")
    if leaves_something_out(path)
)


def test_the_ranking_says_the_same_of_what_it_leaves_out_in_two_processes() -> None:
    assert len(LEAVES_OUT) > 5
    for path in LEAVES_OUT:
        file = read(path)
        ranked = compiler.rank(file, 1)
        assert ranked is not None, path
        alone = compiler.left_out(file, ranked)
        assert alone, path
        assert compiler.left_out(file, ranked, jobs=2) == alone, path


@pytest.mark.parametrize("words", [[], ["--json"]])
def test_the_ranking_prints_the_same_report_with_jobs(
    words: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    for path in (LEAVES_OUT[0], EXAMPLES / "a-must" / "depends-on-the-menu.json"):
        ended = main(["optimize", str(path), *words])
        alone = capsys.readouterr().out
        assert main(["optimize", str(path), *words, "--jobs", "2"]) == ended
        assert capsys.readouterr().out == alone


def test_the_answer_first_and_then_the_same_report() -> None:
    file = read(EXAMPLES / "a-must" / "depends-on-two-menus.json")
    assert list(compiler.reports(file, jobs=2)) == list(compiler.reports(file))


def test_the_processes_stop_when_the_check_is_done() -> None:
    here = answers._HERE  # pyright: ignore[reportPrivateUsage]
    compiler.check(read(EXAMPLES / "a-must" / "depends-on-two-menus.json"), jobs=2)
    assert (here.jobs, here.others) == (1, None)


def too_big(number: int) -> int:
    raise compiler.DoesNotFit(number)


def test_numbers_that_do_not_fit_in_another_process_end_the_check_here() -> None:
    """Where the solver's numbers do not fit, the COMPILER starts over with the reference
    checker. That holds where it happens in another process too."""
    with pytest.raises(compiler.DoesNotFit), answers._processes(2):  # pyright: ignore[reportPrivateUsage]
        answers._each(too_big, [1, 2, 3])  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("words", [[], ["--json"]])
def test_the_command_prints_the_same_report_with_jobs(
    words: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    path = str(EXAMPLES / "a-ticket" / "depends-on-the-price.json")
    assert main(["check", path, *words]) == 1
    alone = capsys.readouterr().out
    assert main(["check", path, *words, "--jobs", "2"]) == 1
    assert capsys.readouterr().out == alone


@pytest.mark.parametrize("jobs", ["0", "-1", "two", "1.5"])
def test_the_command_refuses_a_number_of_processes_that_is_not_one_or_more(
    jobs: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = Path(EXAMPLES / "a-must" / "depends-on-the-menu.json")
    for command in ("check", "optimize"):
        with pytest.raises(SystemExit) as ended:
            main([command, str(path), "--jobs", jobs])
        assert ended.value.code == 2
        assert "is not a whole number of processes, 1 or more" in capsys.readouterr().err
