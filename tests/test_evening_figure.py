"""Check every answer and every half-hour in the evening figure against both checkers."""

import json
import re
from datetime import datetime
from typing import Any, cast
from xml.etree import ElementTree

from agloe import answers, compiler, report
from agloe.changes import review
from agloe.file import asking, load
from tests.stories import EXAMPLES
from tests.test_preview_variants import BAR, EVENING, NOTICE, ROOF


def evening_figure() -> ElementTree.Element:
    page = (EXAMPLES.parent / "pages" / "compiler" / "index.html").read_text()
    body = re.search(r'<figure class="sets".*?</figure>', page, re.S)
    assert body is not None
    # Close the two HTML void elements for the XML reader.
    return ElementTree.fromstring(re.sub(r"(<(?:input|br)\b[^>]*)>", r"\1/>", body[0]))


def test_sams_reply_changes_the_advice_when_both_evenings_work_again() -> None:
    figure = evening_figure()
    (reply,) = figure.findall(".//input[@name='reply']")
    assert reply.get("type") == "checkbox" and "checked" not in reply.attrib
    assert figure.findtext(".//div[@data-plan='roof']//span[@data-choice='roof']")
    replies = {
        node.attrib["data-response"]: "".join(node.itertext())
        for node in figure.findall(".//p[@data-response]")
    }
    assert set(replies) == {
        "before",
        "after",
        "after-chosen",
        "back",
        "back-chosen",
        "both",
        "both-chosen",
    }
    guide = NOTICE.with_name("README.md").read_text()
    answer = replies["back-chosen"].strip(
        "\N{LEFT DOUBLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}"
    )
    assert f"> {answer}" in guide.splitlines()
    assert "Would you still" in replies["back"]
    assert "kept dinner" in replies["back-chosen"] and "kept dinner" not in replies["back"]
    assert all("walk" in replies[key] for key in ("back", "back-chosen"))
    assert "Would you still" in replies["both"]
    assert "keep the pizza" in replies["both-chosen"]
    assert f"> {replies['both-chosen'][1:-1]}" in guide.splitlines()
    assert all("check whether" in replies[key] for key in ("both", "both-chosen"))


def test_sam_loses_one_of_two_evenings_and_gets_it_back() -> None:
    figure = evening_figure()
    assert figure.attrib["data-file"] == str(EVENING.relative_to(EXAMPLES.parent))
    assert figure.attrib["data-change"] == str(NOTICE.relative_to(EXAMPLES.parent))
    back = NOTICE.with_name("reinstated.json")
    assert figure.attrib["data-return"] == str(back.relative_to(EXAMPLES.parent))
    rows = {
        node.attrib["data-plan"]: node for node in figure.iter("div") if "data-plan" in node.attrib
    }
    assert list(rows) == ["trip", "bar", "roof", "dinner"]
    trip = json.loads(EVENING.read_text())
    controls = figure.findall(".//input[@name='notice']")
    assert [elem.get("value") for elem in controls] == ["before", "after", "back", "both"]
    assert all(elem.get("type") == "radio" for elem in controls)
    for side, change in (("before", None), ("after", NOTICE), ("back", back)):
        if change is not None:
            update = json.loads(change.read_text())
            assert set(update) == {"facts"}
            (news,) = update["facts"]
            trip["facts"].append(news)
            assert news["option"] == "blues-bar"
            assert news["unavailable"] == (side == "after")
            assert news["source"]["evidence"] == "confirmed"
            at = datetime.fromisoformat(news["at"].split("[")[0])
            assert at.weekday() == (4 if side == "after" else 5)
        file = asking(load(trip), (BAR, ROOF))
        found = answers.check(file)
        assert compiler.check(file) == found
        data = report.as_json(file, found)
        assert rows["trip"].findtext(f"strong[@data-side='{side}']") == data["answer"]
        assert not data["itinerary"]
        assert data["answer"] == "FEASIBLE"
        for variant in cast(list[dict[str, Any]], data["variants"]):
            row = rows[variant["id"]]
            plan = variant["report"]
            assert row.findtext(f"strong[@data-side='{side}']") == plan["answer"]
            cancelled = variant["id"] == "bar" and side == "after"
            assert plan["answer"] == ("INFEASIBLE" if cancelled else "FEASIBLE")
            if cancelled:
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


def test_when_both_bands_cancel_the_pizzeria_still_works() -> None:
    original = EVENING.read_bytes()
    trip = json.loads(original)
    news = NOTICE.with_name("both-off.json")
    changes = json.loads(news.read_bytes())["facts"]
    assert changes[:1] == json.loads(NOTICE.read_bytes())["facts"]
    assert changes[1]["option"] == "rooftop-band"
    assert changes[1]["unavailable"] and changes[1]["source"]["evidence"] == "confirmed"
    dinner = NOTICE.with_name("pizza-only.json").read_text()
    variants = [BAR, ROOF, dinner]
    preview = json.loads(review(EVENING, news, None, True, variants))
    assert EVENING.read_bytes() == original and not preview["written"]
    trip["facts"] += changes
    file = asking(load(trip), variants)
    found = answers.check(file)
    assert found == compiler.check(file)
    assert report.as_json(file, found) == preview["after"]
    figure = evening_figure()
    assert figure.attrib["data-both"] == str(news.relative_to(EXAMPLES.parent))
    assert (
        figure.findtext(".//div[@data-plan='trip']/strong[@data-side='both']")
        == preview["after"]["answer"]
        == "FEASIBLE"
    )
    assert [v["id"] for v in preview["after"]["variants"]] == ["bar", "roof", "dinner"]
    for after in preview["after"]["variants"]:
        key, plan = after["id"], after["report"]
        row = figure.find(f".//div[@data-plan='{key}']")
        assert row is not None
        assert row.findtext("strong[@data-side='both']") == plan["answer"]
        if key == "dinner":
            assert plan["answer"] == "FEASIBLE"
            (step,) = plan["itinerary"]
            assert step["option"] == "dinner-pizzeria" and step["persons"] == ["sam"]
            assert (step["start"][11:16], step["end"][11:16]) == ("19:00", "20:30")
        else:
            assert plan["answer"] == "INFEASIBLE" and f"{key}-closed" in plan["conflict"]
            assert row.findtext(".//em") == "Cancelled"
