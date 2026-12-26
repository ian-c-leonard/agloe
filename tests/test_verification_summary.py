"""The first line counts the checks. Every supporting source still has its own mark."""

from typing import cast

from agloe import answers, compiler, report
from agloe.file import load
from tests.stories import flight_home


def test_a_long_verification_list_does_not_hide_the_plan() -> None:
    trip = flight_home()
    for fact in trip["facts"]:
        fact["source"] = {"text": "Practice assumption", "evidence": "assumed"}
    file = load(trip)
    result = answers.check(file)
    assert result == compiler.check(file)
    data = report.as_json(file, result)
    ids = cast(list[str], data["verify"])
    assert len(ids) > 3
    words = report.as_text(file, result).splitlines()
    assert words[0].endswith(f"Verify {len(ids)} assumptions.")
    assert all(key not in words[0] for key in ids)
    marked = [line.split()[1] for line in words if line.startswith("  Verify ")]
    assert marked == ids

    for fact in trip["facts"]:
        if fact["id"] == ids[0]:
            fact["source"]["evidence"] = "estimated"
    mixed = load(trip)
    first = report.as_text(mixed, answers.check(mixed)).splitlines()[0]
    assert first.endswith(f"Verify 1 estimate and {len(ids) - 1} assumptions.")
