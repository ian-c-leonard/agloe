"""The two questions on the cinema page have different answers a minute apart."""

import html
import json
import re
import shlex
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from agloe import answers, compiler, report
from agloe.file import asking, load

PAGES = Path(__file__).parents[1] / "pages"


@pytest.mark.parametrize(("minutes", "fits"), [(120, False), (100, True), (101, False)])
def test_the_walk_after_the_organ(minutes: int, fits: bool) -> None:
    page = (PAGES / "after-the-encore/index.html").read_text()
    shown = re.search(rf'<article data-minutes="{minutes}">(.*?)</article>', page, re.S)
    assert shown
    panel = shown.group(1)
    command = re.search(r'<code id="questions">(.*?)</code>', page, re.S)
    assert command
    argv = shlex.split(html.unescape(command.group(1)).replace("\\\n", ""))
    assert argv[:5] == ["uv", "run", "agloe", "check", "pages/files/arcade.json"]
    assert argv[5::2] == ["--variant", "--variant"]
    raw = json.loads((PAGES.parent / argv[4]).read_text())
    if minutes != 120:
        record = re.search(r'<code id="confirmation">(.*?)</code>', page, re.S)
        assert record
        fact = json.loads(html.unescape(record.group(1)))
        assert fact["duration"] == "PT101M"
        raw["facts"].append(dict(fact, duration=f"PT{minutes}M"))
    trip = asking(load(raw), argv[6::2])
    result = answers.check(trip)
    assert compiler.check(trip) == result
    data: dict[str, Any] = report.as_json(trip, result)
    assert data.get("verify", []) == (["organ-length"] if minutes == 120 else [])
    assert result.answer is answers.Answer.FEASIBLE
    assert [tuple(p.option for p in v.pins) for v in trip.variants] == [("six",), ("six", "organ")]
    assert result.firsts == (("screening", "organ"), ("supper", "six" if fits else "eight"))
    assert result.in_no_plan == (() if fits else ("reservation",))
    assert data["deadlines"][0]["before"] == []
    assert data["deadlines"][0]["at"].startswith("2027-05-14T12:00:00")
    assert data["deadlines"][0]["from_then"] == [{"amount": "72.00", "currency": "USD"}]
    assert "$72" in panel and "noon" in panel and "11:35 am" in panel

    def local(timestamp: str) -> datetime:
        return datetime.fromisoformat(timestamp.split("[")[0])

    show, *walks, supper = data["itinerary"]
    assert local(show["end"]) - local(show["start"]) == timedelta(minutes=minutes)
    assert show["persons"] == supper["persons"] == ["mara", "jo"]
    assert {p for leg in walks for p in leg["persons"]} == {"mara", "jo"}
    for walk in walks:
        assert walk["way"] == "passage" and walk["start"] == show["end"]
        assert local(walk["end"]) - local(walk["start"]) == timedelta(minutes=5)
        for instant in (walk["start"], walk["end"]):
            assert local(instant).strftime("%I:%M").lstrip("0") in panel
    table, both = result.variants
    assert table.report.answer is answers.Answer.FEASIBLE
    assert table.report.firsts == (("screening", "organ" if fits else "matinee"), ("supper", "six"))
    assert ("recorded" in panel) == (not fits)
    assert both.report.answer.value == ("FEASIBLE" if fits else "INFEASIBLE")
    assert f"<strong>{both.report.answer.value}</strong>" in panel
    assert ("six-cutoff" in both.report.conflict) == (minutes == 101)
    assert all(pin.persons == ("mara", "jo") for variant in trip.variants for pin in variant.pins)
