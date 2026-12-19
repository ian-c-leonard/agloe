"""The illustrated requests belong to fictional travelers in separate examples."""

import html
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from agloe import file, optimizer

ROOT = Path(__file__).parents[1]
HOME = (ROOT / "pages/index.html").read_text()
FILE = (ROOT / "pages/file/index.html").read_text()


def example(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "examples" / f"{name}.json").read_text())


def test_the_museum_connection_shows_the_reports_and_the_time_left() -> None:
    panels = re.findall(r'<div class="journey" data-case="([\w-]+)">(.*?)</div>', HOME, re.S)
    assert [name for name, _ in panels] == ["works", "cannot-work", "depends-on-the-cab"]
    for name, panel in panels:
        trip = example(f"flight-home/{name}")
        result = example(f"flight-home/{name}.expected")
        facts = {row["id"]: row for row in trip["facts"]}

        starts = {
            key: datetime.fromisoformat(row["starts_at"].split("[")[0])
            for key, row in facts.items()
            if "starts_at" in row
        }

        assert facts["bag-drop"]["arrive_before_start"] == "PT45M"
        assert facts["visit-length"]["duration"] == facts["train-length"]["duration"] == "PT1H"
        close = starts["flight-time"] - timedelta(minutes=45)
        leave = starts["visit-time"] + timedelta(hours=1)
        assert close.strftime("%I:%M").lstrip("0") == "4:15" and "4:15" in HOME
        assert leave.strftime("%I:%M").lstrip("0") in panel
        assert result["answer"] in panel
        if result["answer"] == "UNDETERMINED":
            assert result["missing"] == [
                [{"option": "cab", "what": "duration", "at_most": "PT45M"}]
            ]
            assert close - leave == timedelta(minutes=45)
            assert "45 minutes" in panel
        else:
            arrival = leave + timedelta(hours=1)
            margin = (close - arrival) // timedelta(minutes=1)
            assert arrival.strftime("%I:%M").lstrip("0") in panel
            assert f"{abs(margin)} minutes " + ("to spare" if margin > 0 else "late") in panel


def test_the_disclosures_show_the_actual_record_behind_each_drawing() -> None:
    seen: set[str] = set()
    for name, body in re.findall(
        r'<article class="request" data-story="([\w/-]+)">(.*?)</article>', FILE, re.S
    ):
        story = example(name)
        found = re.search(r"<pre><code>(.*?)</code></pre>", body, re.S)
        assert found is not None
        records = json.loads(html.unescape(found[1]))
        assert records and all(row in story["wants"] + story["decisions"] for row in records)
        seen.update(row["id"] for row in records)
        assert f"examples/{name}.json" in body
    assert seen == {"lock-dinner", "jo-and-alex", "late-dinner", "early-dinner", "eight-hours"}


def test_what_happens_to_each_request() -> None:
    late = example("the-first-table-still-free/seven-is-gone.expected")
    assert late["firsts"] == [
        {"lock": "lock-dinner", "takes": "steak-late", "not_possible": ["steak-early"]}
    ]
    assert "T21:00" in late["itinerary"][0]["start"]
    assert late["to_buy"][0]["price"] == {"currency": "USD", "amount": "20.00"}
    assert "9 pm" in FILE and "$20 each" in FILE
    assert late["to_buy"][0]["persons"] == ["alex", "sam"]
    assert late["money"]["totals"][0]["to_buy"] == "40.00"
    room = example("rooms-to-share/jo-sleeps-apart-from-alex.expected")
    assert room["answer"] == "INFEASIBLE"
    assert {"jo-and-alex", "no-other-room", "rooms"} <= set(room["conflict"])
    preference = example("a-table-for-two/they-pull-apart.optimize.expected")
    assert preference["schedule_search"] == "sampled" and not preference["first"]["sure"]
    assert "T18:45" in preference["first"]["starts"][0]["at"] and "6:45 pm" in FILE
    report = (ROOT / "examples/a-table-for-two/they-pull-apart.optimize.expected.txt").read_text()
    warning = "Other start times may score higher."
    dinner = FILE.split('data-story="a-table-for-two/they-pull-apart"')[1].split("</article>")[0]
    assert warning in report.splitlines()[0] and warning in dinner
    night = example("eight-hours-each-night/works.expected")["itinerary"][0]
    assert "T22:30" in night["start"] and "T06:30" in night["end"]
    assert "10:30 pm" in FILE and "6:30 am" in FILE


def drawing(name: str) -> ElementTree.Element:
    return ElementTree.parse(ROOT / "pages/img" / f"{name}.svg").getroot()


def labels(name: str) -> list[str | None]:
    return [node.text for node in drawing(name).findall(".//{*}text")]


def test_the_times_and_travelers_in_the_drawings() -> None:
    tables = example("the-first-table-still-free/seven-is-gone")
    days = [
        datetime.fromisoformat(row["starts_at"].split("[")[0])
        for row in tables["facts"]
        if "starts_at" in row
    ]
    assert [(day.weekday(), day.hour) for day in days] == [(5, 19), (5, 21), (6, 19)]
    assert labels("supper") == [
        "Saturday",
        "7 pm",
        "Sold out",
        "Saturday",
        "9 pm",
        "In the plan",
        "Sunday",
        "7 pm",
        "Next choice",
    ]
    clocks = example("a-table-for-two/they-pull-apart")
    wants = {row["id"]: row for row in clocks["wants"]}
    assert wants["early-dinner"]["itinerary"]["less"]["starts"]["fine"] == "18:00"
    assert wants["late-dinner"]["itinerary"]["more"]["starts"]["fine"] == "19:30"
    assert labels("dinner-clocks") == ["Sam", "6:00 pm", "Suggestion", "6:45 pm", "Alex", "7:30 pm"]
    assert labels("night") == ["8 hours", "10:30 pm", "6:30 am"]
    hotel = example("rooms-to-share/jo-sleeps-apart-from-alex")
    offer = next(row["offer"] for row in hotel["facts"] if row["id"] == "rooms")
    assert (offer["places"], offer["holds"]) == (1, 3)
    assert hotel["wants"][0]["holders"][0]["degree"] == -10
    assert labels("hotel") == ["One room left", "Jo", "Sam", "Alex"]


def test_the_lit_window_shows_the_share_of_choices_that_work() -> None:
    trip = file.read(ROOT / "pages/files/three-travelers.json")
    total = 2 ** (len(trip.options) * len(trip.persons))
    working = {plan[0] for plan in optimizer.plans_that_work(trip)}
    assert (total, len(working)) == (32768, 64)
    city = drawing("windows")
    floors = city.findall(".//{*}use[@href='#floor']")
    windows = city.findall(".//{*}g[@id='floor']/{*}rect")
    assert len(floors) * len(windows) * len(working) == total
    assert len(city.findall(".//{*}rect[@id='lit']")) == 1
    page = (ROOT / "pages/compiler/index.html").read_text()
    assert f"{len(working)} of {total:,}" in page
    assert f"one window in {total // len(working)}" in page
    assert f"Only {len(working)} work." in HOME
    assert f"one lit window in {total // len(working)}." in HOME


def test_when_the_club_sells_out_every_remaining_plan_splits_sam_and_jo() -> None:
    path = ROOT / "pages/files/three-travelers.json"
    music = {
        fact["option"]
        for fact in json.loads(path.read_text())["facts"]
        if fact.get("satisfies", {}).get("want") == "blues" and fact["satisfies"]["degree"] > 0
    }
    trip = file.read(path)
    names = [option.id for option in trip.options]
    choices = {plan[0] for plan in optimizer.plans_that_work(trip)}
    groups = [dict(zip(names, who, strict=True)) for who in choices]
    same_set = [g for g in groups if any({"sam", "jo"} <= set(g[show]) for show in music)]
    without_club = [g for g in groups if not g["blues-show"]]
    assert len(same_set) == 24 and all({"sam", "jo"} <= set(g["blues-show"]) for g in same_set)
    assert len(without_club) == 6
    assert all("sam" in g["rooftop-set"] and "jo" in g["dinner-tavern"] for g in without_club)
    assert f"Sam and Jo hear the same set in {len(same_set)} of the {len(groups)}" in HOME
    assert f"Only {len(without_club)} choices work without the club" in HOME


def test_the_cutoff_and_the_driver_come_from_the_examples() -> None:
    missing = example("flight-home/depends-on-the-cab.expected")["missing"]
    assert missing[0][0]["at_most"] == "PT45M"
    assert labels("cutoff") == ["Leave", "3:30 pm", "45 minutes", "Bag drop", "4:15 pm"]
    driving = example("a-driver/the-driver-comes-along")
    drivers = [
        row["person"]
        for row in driving["facts"]
        if row.get("capability") == "drive-manual" and row["has"]
    ]
    assert drivers == ["sam"]
    assert "Sam" in labels("dunes")


def test_the_records_show_how_much_music_jo_gets() -> None:
    trip = json.loads((ROOT / "pages/files/three-travelers.json").read_text())
    music = drawing("records")
    for venue in ("dinner-tavern", "blues-show"):
        degree = next(
            fact["satisfies"]["degree"]
            for fact in trip["facts"]
            if fact.get("option") == venue and fact.get("satisfies", {}).get("want") == "blues"
        )
        notes = music.findall(f".//{{*}}g[@id='{venue}']/{{*}}use")
        assert len(notes) == 10
        assert sum(note.attrib["href"] == "#played" for note in notes) == degree
        assert f"{degree} / 10" in labels("records")
