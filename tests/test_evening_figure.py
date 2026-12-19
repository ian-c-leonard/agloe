"""Check every answer and every half-hour in the evening figure against both checkers."""

import json
import re
from datetime import datetime
from typing import Any, cast
from xml.etree import ElementTree

from agloe import answers, compiler, report
from agloe.file import asking, load
from tests.stories import EXAMPLES
from tests.test_preview_variants import BAR, EVENING, NOTICE, ROOF


def test_sam_loses_one_of_two_evenings() -> None:
    page = (EXAMPLES.parent / "pages" / "compiler" / "index.html").read_text()
    body = re.search(r'<figure class="sets".*?</figure>', page, re.S)
    assert body is not None
    figure = ElementTree.fromstring(re.sub(r"<input [^>]+>", "", body[0]))
    assert figure.attrib["data-file"] == str(EVENING.relative_to(EXAMPLES.parent))
    assert figure.attrib["data-change"] == str(NOTICE.relative_to(EXAMPLES.parent))
    rows = {
        node.attrib["data-plan"]: node for node in figure.iter("div") if "data-plan" in node.attrib
    }
    assert list(rows) == ["trip", "bar", "roof"]
    trip = json.loads(EVENING.read_text())
    for side in ("before", "after"):
        if side == "after":
            trip["facts"] += json.loads(NOTICE.read_text())["facts"]
        file = asking(load(trip), (BAR, ROOF))
        found = answers.check(file)
        assert compiler.check(file) == found
        data = report.as_json(file, found)
        assert rows["trip"].findtext(f"strong[@data-side='{side}']") == data["answer"]
        assert not data["itinerary"]
        for variant in cast(list[dict[str, Any]], data["variants"]):
            row = rows[variant["id"]]
            plan = variant["report"]
            assert row.findtext(f"strong[@data-side='{side}']") == plan["answer"]
            if plan["answer"] == "INFEASIBLE":
                assert variant["id"] == "bar" and "bar-closed" in plan["conflict"]
                assert row.findtext(".//em") == "Cancelled"
                continue
            bars = list(row.iter("b"))
            for bar, step in zip(bars, plan["itinerary"], strict=True):
                assert bar.attrib["data-option"] == step["option"]
                assert step["persons"] == ["sam"]
                start, end = [
                    datetime.fromisoformat(step[k].split("[")[0]) for k in ("start", "end")
                ]
                seven = start.replace(hour=19, minute=0)
                left = (start - seven).total_seconds() / 1800
                right = (end - seven).total_seconds() / 1800
                assert bar.attrib["style"] == f"grid-column: {left + 1:g} / {right + 1:g}"
                times = [t.strftime("%I:%M").lstrip("0") for t in (start, end)]
                assert bar.findtext("small") == "\N{EN DASH}".join(times)
