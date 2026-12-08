"""The report lists each OPTION of its plan whose start the planners choose and nobody has
chosen yet: the plan shows it at the time that a fixed rule gives."""

from agloe import compiler, optimizer_report, report
from agloe.answers import Answer
from agloe.file import read
from tests.stories import EXAMPLES, FOUND, any_time, at, window, within
from tests.test_windows import LUNCH, ONE_HOUR, START, WITH_LUNCH, a_day, checked

ONE = (
    "The planners choose when this starts, and nobody has chosen yet. The plan shows it at the"
    " time that a fixed rule gives:"
)
SEVERAL = (
    "The planners choose when these start, and nobody has chosen yet. The plan shows each at"
    " the time that a fixed rule gives:"
)


def test_the_report_lists_a_start_in_a_window() -> None:
    """The visit can start between 10 am and 4 pm, and lunch starts at noon. Nobody has said
    when the visit starts: the report says so, and says nothing of lunch."""
    file = a_day(*ONE_HOUR, within("visit", window(at(10), at(16))), *LUNCH, decisions=WITH_LUNCH)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert {step.option for step in found.itinerary} >= {"visit", "lunch"}
    assert report.as_json(file, found)["starts_to_choose"] == ["visit"]
    assert f"\n\n{ONE}\n  visit\n\n" in report.as_text(file, found)


def test_the_report_lists_a_start_at_any_time_and_each_in_the_files_order() -> None:
    file = a_day(*ONE_HOUR, any_time("visit"), *LUNCH, decisions=(*WITH_LUNCH, *START))
    found = checked(file)
    assert report.as_json(file, found)["starts_to_choose"] == ["visit"]
    # Lunch at any time too: both, in the FILE's order of OPTIONs.
    stated = [fact for fact in LUNCH if fact["id"] != "lunch-time"]
    file = a_day(
        *ONE_HOUR, any_time("visit"), any_time("lunch"), *stated, decisions=(*WITH_LUNCH, *START)
    )
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert report.as_json(file, found)["starts_to_choose"] == ["visit", "lunch"]
    assert f"\n\n{SEVERAL}\n  visit\n  lunch\n\n" in report.as_text(file, found)


def test_a_fixed_start_and_an_option_outside_the_plan_are_not_listed() -> None:
    """Lunch can start at any time, but nobody is in it: the plan does not have it. The visit
    starts at 10 am."""
    fixed = {"id": "visit-time", "option": "visit", "starts_at": at(10), "at": FOUND}
    stated = [fact for fact in LUNCH if fact["id"] != "lunch-time"]
    file = a_day(*ONE_HOUR, fixed, any_time("lunch"), *stated)
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert "lunch" not in {step.option for step in found.itinerary}
    assert "starts_to_choose" not in report.as_json(file, found)
    assert "nobody has chosen yet" not in report.as_text(file, found)


def test_the_plan_shown_first_leaves_out_a_start_that_it_sets() -> None:
    """Sam would like dinner over by 8:30 pm. The COMPILER's plan has dinner at 5 pm, at the
    time that the fixed rule gives, and lists it. The OPTIMIZER's plan shown first sets it at
    7 pm, and does not."""
    file = read(EXAMPLES / "a-table-for-two" / "over-by-half-past-eight.json")
    found = compiler.check(file)
    assert report.as_json(file, found)["starts_to_choose"] == ["steak"]
    ranked = compiler.rank(file)
    assert ranked is not None and [option for option, _ in ranked.starts] == ["steak"]
    shape = optimizer_report.as_json(file, ranked)["report"]
    assert isinstance(shape, dict) and "starts_to_choose" not in shape
    assert "nobody has chosen yet" not in optimizer_report.as_text(file, ranked)
