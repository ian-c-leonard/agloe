"""Every row on the mill calendar answers the same two questions."""

import json
from itertools import product
from typing import Any
from xml.etree import ElementTree

import pytest

from agloe import answers, compiler, optimizer
from agloe.file import asking, load
from tests.stories import EXAMPLES

MILL = EXAMPLES.parent / "docs" / "walkthrough" / "dates"
CLASSES, TOUR = [(MILL / f"{name}.json").read_text() for name in ("classes", "tour")]


def example() -> dict[str, Any]:
    return json.loads((MILL / "trip.json").read_text())


def test_the_same_best_score_can_leave_less_choice_of_day() -> None:
    file = asking(load(example()), [CLASSES, TOUR])
    assert compiler.check(file) == answers.check(file)
    found = compiler.weigh(file)
    assert found == optimizer.weigh(file)
    assert found.best == 100
    assert [(p.best, p.rules_out) for p in found.pins if p.asked] == [(100, ()), (100, ())]


def test_each_date_in_the_table_is_checked_against_a_second_encoding() -> None:
    from docs.walkthrough.dates.compare import compare

    doc = example()
    saved = json.dumps(doc)
    rows = list(compare(doc, [CLASSES, TOUR]))
    assert json.dumps(doc) == saved
    printed = [
        line
        for line in (MILL / "README.md").read_text().splitlines()
        if line.startswith(("| Tue", "| Wed"))
    ]
    assert rows == printed
    assert len(rows) == 4
    for (paper, types), row in zip(product([9, 10], [10, 11]), rows, strict=True):
        expected = [
            "FEASIBLE" if paper != types and (not tour or paper != 9) else "INFEASIBLE"
            for tour in (False, True)
        ]
        assert row.split(" | ")[2:] == [expected[0], expected[1] + " |"]
        # Independently use fixed starts on the two OPTIONs.
        fixed = example()
        for f in fixed["facts"]:
            if "starts_within" in f:
                f.pop("starts_within")
                day = paper if f["option"] == "paper" else types
                f["starts_at"] = f"2028-05-{day:02}T10:00:00+00:00[Etc/UTC]"
        file = asking(load(fixed), [CLASSES, TOUR])
        direct = answers.check(file)
        assert compiler.check(file) == direct
        assert [v.report.answer.value for v in direct.variants] == expected


def test_missing_access_keeps_a_day_open_and_an_interval_is_not_a_single_start() -> None:
    from docs.walkthrough.dates.compare import compare

    doc = example()
    doc["facts"] = [f for f in doc["facts"] if f["id"] != "paper-needs-right"]
    assert list(compare(doc, [CLASSES, TOUR]))[-1].endswith("UNDETERMINED | UNDETERMINED |")
    windows = next(
        f["starts_within"] for f in doc["facts"] if f["option"] == "paper" and "starts_within" in f
    )
    windows[0]["latest_start"] = windows[0]["latest_start"].replace("10:00:00", "10:15:00")
    with pytest.raises(ValueError, match="exact"):
        list(compare(doc, [CLASSES, TOUR]))


def test_the_three_mornings_on_the_home_page() -> None:
    from docs.walkthrough.dates.compare import compare

    page = (EXAMPLES.parent / "pages/index.html").read_text()
    figure = page.split('<figure class="mill-week"', 1)[1].split("</figure>", 1)[0]
    grid = ElementTree.fromstring(
        "<table>" + figure.split("<table>", 1)[1].split("</table>")[0] + "</table>"
    )
    days = [cell.text for cell in grid.findall("thead/tr/th")]
    rows = list(compare(example(), [CLASSES, TOUR]))
    works = [r.strip("| ").split(" | ") for r in rows if r.split(" | ")[2] == "FEASIBLE"]
    assert len(works) == 3
    for tr, (paper, types, _, after) in zip(grid.findall("tbody/tr"), works, strict=True):
        cells = list(tr)
        assert len(cells) == len(days) == 3
        assert cells[days.index(paper)].text == "Paper"
        assert cells[days.index(types)].text == "Type"
        available = after == "FEASIBLE"
        assert (tr.attrib["class"] == "fits") == available
        if available:
            assert cells[0].findtext("span") == "Free"
            assert cells[0].findtext("b") == "Tour"
        else:
            assert cells[0].findtext("b") == "Clash"
