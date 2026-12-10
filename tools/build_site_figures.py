"""Draws the figures of the home page of agloe.ai from FILEs and the reports on them.

Each figure stands in ``pages/index.html`` between ``<!-- figure NAME -->`` and
``<!-- /figure NAME -->``. This script runs the COMPILER and the OPTIMIZER on the FILEs that the
figures are drawn from, draws each figure again, and writes it in its place. With ``--check`` it
writes nothing, and ends with 1 where a figure in the page is not the one it draws, so a test can
tell when a figure no longer says what the reports say.

- ``day``: the plan that the OPTIMIZER shows first for ``pages/files/three-travelers.json``, as a
  day on which each PERSON's line moves from PLACE to PLACE.
- ``said``: things travelers say, each a record of an example, with a small drawing of what the
  plan does with it.
- ``answers``: three versions of the first story, ``examples/flight-home``: one that works, one
  that cannot work and one that depends on what nobody has found out yet, each with its answer.
- ``search``: every way to choose who takes part in what for the three travelers, the ones that
  some plan that works makes, and the one shown first.
- ``ranking``: the plans that the OPTIMIZER ranks first, second and third, with each PERSON's
  SCORE.
- ``question``: two plans of ``examples/a-bed-each-night/jazz-on-saturday`` that the OPTIMIZER
  cannot order, and the question it asks to settle them.
"""

import argparse
import html
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "pages" / "index.html"
THREE = ROOT / "pages" / "files" / "three-travelers.json"
STORY = ROOT / "examples" / "flight-home"
# The versions of the first story that the figure of answers shows, in its order.
VERSIONS = ["works", "cannot-work", "depends-on-the-cab"]
# Each PERSON's colour, in the order of the FILE: the colours of the view.
HUES = ["#284ba4", "#5f8f22", "#84266c", "#3e96ea", "#236228", "#cd6aaf"]


def run(*args: str) -> dict[str, Any]:
    """What ``agloe`` prints as JSON for these arguments."""
    done = subprocess.run(
        [sys.executable, "-m", "agloe", *args, "--json"], capture_output=True, text=True, cwd=ROOT
    )
    if done.returncode == 2:
        raise SystemExit(done.stderr or done.stdout)
    return json.loads(done.stdout)


def moment(text: str) -> datetime:
    """A time of the FILE, on its own clock."""
    return datetime.fromisoformat(text.split("[")[0])


def clock(at: datetime) -> str:
    """A time as the report writes it: 9:00 pm."""
    hour = at.hour % 12 or 12
    return f"{hour}:{at.minute:02d} {'am' if at.hour < 12 else 'pm'}"


def hour_name(at: datetime) -> str:
    """A whole hour, for an axis: 9 pm, noon."""
    if at.hour == 12:
        return "noon"
    return f"{at.hour % 12 or 12} {'am' if at.hour < 12 else 'pm'}"


def e(text: str) -> str:
    return html.escape(text, quote=True)


def tag(name: str, text: str | None = None, /, **attributes: object) -> str:
    """An element of SVG or HTML. ``class_`` is its class, and ``_`` in a name is ``-``."""
    said = "".join(
        f' {key.rstrip("_").replace("_", "-")}="{e(str(value))}"'
        for key, value in attributes.items()
    )
    return f"<{name}{said}/>" if text is None else f"<{name}{said}>{text}</{name}>"


def svg(kind: str, width: float, height: float, title: str, named: str) -> list[str]:
    """The start of a drawing: its frame and its title, which says in words what it shows."""
    return [
        f'<svg class="drawing {kind}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="{named}">',
        tag("title", e(title), id=named),
    ]


class Axis:
    """Time across the page, in pieces with a gap between them where nothing happens."""

    GAP = 28

    def __init__(self, pieces: list[tuple[datetime, datetime]], left: float, width: float) -> None:
        self.pieces = pieces
        self.left = left
        minutes = sum((end - start).total_seconds() / 60 for start, end in pieces)
        self.scale = (width - self.GAP * (len(pieces) - 1)) / minutes
        self.right = left + width

    def x(self, at: datetime) -> float:
        x = self.left
        for start, end in self.pieces:
            if at <= end:
                return round(x + max(0.0, (at - start).total_seconds() / 60) * self.scale, 1)
            x += (end - start).total_seconds() / 60 * self.scale + self.GAP
        return round(x - self.GAP, 1)

    def hours(self) -> list[datetime]:
        """Each whole hour on the axis, or every other hour where there are more than eight."""
        found: list[datetime] = []
        for start, end in self.pieces:
            at = start.replace(minute=0, second=0) + (
                timedelta(hours=1) if start.minute else timedelta()
            )
            while at <= end:
                found.append(at)
                at += timedelta(hours=1)
        return found if len(found) <= 8 else [at for at in found if at.hour % 2 == 0]

    def breaks(self) -> list[float]:
        """Where each gap in time is: the middle of the gap."""
        return [self.x(end) + self.GAP / 2 for _, end in self.pieces[:-1]]


def ticks(axis: Axis, top: float, bottom: float, under: bool = False) -> list[str]:
    out: list[str] = []
    for at in axis.hours():
        x = axis.x(at)
        out.append(tag("line", class_="grid", x1=x, y1=top, x2=x, y2=bottom))
        y = bottom + 16 if under else top - 10
        # An hour at the very edge of the axis is drawn, but not named: its name would be cut.
        if axis.left + 12 <= x <= axis.right - 12:
            out.append(tag("text", hour_name(at), class_="hour", x=x, y=y))
    for x in axis.breaks():
        out.append(f'<path class="gap" d="M{x - 5} {top - 4} l6 -12 M{x + 1} {top - 4} l6 -12"/>')
    return out


def day() -> str:
    """The plan shown first for the three travelers, as lines that move from PLACE to PLACE."""
    trip = json.loads(THREE.read_text())
    ranked = run("optimize", str(THREE.relative_to(ROOT)))
    assert ranked["answer"] == "FEASIBLE"
    steps = ranked["report"]["itinerary"]
    persons = [person["id"] for person in trip["persons"]]
    names = {
        each["id"]: each["name"]
        for key in ("persons", "places", "options", "ways")
        for each in trip[key]
    }
    option_place = {
        option["id"]: option["place"] for option in trip["options"] if "place" in option
    }
    places = [place["id"] for place in trip["places"]]
    starts = [moment(step["start"]) for step in steps]
    ends = [moment(step["end"]) for step in steps]
    # Time is drawn in stretches around what happens, and the hours between them are left out.
    pieces: list[tuple[datetime, datetime]] = []
    for start, end in sorted(zip(starts, ends, strict=True)):
        start = start.replace(minute=0) - timedelta(minutes=30)
        end = end.replace(minute=0) + timedelta(minutes=90 if end.minute else 30)
        if pieces and start <= pieces[-1][1] + timedelta(hours=2):
            pieces[-1] = (pieces[-1][0], max(pieces[-1][1], end))
        else:
            pieces.append((start, end))
    width, left, top, lane, band, between = 1040, 150, 46, 13, 0, 44
    band = 22 + lane * len(persons) + 8
    axis = Axis(pieces, left, width - left - 16)
    row = {place: top + 12 + index * (band + between) for index, place in enumerate(places)}
    bottom = row[places[-1]] + band
    out = svg("day-figure", width, bottom + 8, said_day(steps, names), "day-title")
    out += ticks(axis, top, bottom)
    for place in places:
        y = row[place]
        out.append(
            tag("rect", class_="band", x=left - 8, y=y, width=width - left - 8, height=band, rx=8)
        )
        out.append(tag("text", e(names[place]), class_="place", x=left - 20, y=y + band / 2 + 5))

    def middle(place: str, person: str) -> float:
        return row[place] + 22 + persons.index(person) * lane + lane / 2

    for step in steps:
        start, end = moment(step["start"]), moment(step["end"])
        x1, x2 = axis.x(start), axis.x(end)
        if "option" in step:
            place = option_place[step["option"]]
            out.append(
                tag("text", e(names[step["option"]]), class_="step", x=x1, y=row[place] + 15)
            )
            for person in step["persons"]:
                hue = HUES[persons.index(person)]
                y = middle(place, person) - 4.5
                width_of = round(x2 - x1, 1)
                out.append(
                    tag(
                        "rect", class_="stay", x=x1, y=y, width=width_of, height=9, rx=4.5, fill=hue
                    )
                )
        else:
            for person in step["persons"]:
                hue = HUES[persons.index(person)]
                y1, y2 = middle(step["from"], person), middle(step["to"], person)
                out.append(tag("line", class_="move", x1=x1, y1=y1, x2=x2, y2=y2, stroke=hue))
                out.append(tag("circle", class_="stop", cx=x1, cy=y1, r=3.5, fill=hue))
                out.append(tag("circle", class_="stop", cx=x2, cy=y2, r=3.5, fill=hue))
    out.append("</svg>")
    return "\n".join(out)


def said_day(steps: list[dict[str, Any]], names: dict[str, str]) -> str:
    parts: list[str] = []
    for step in steps:
        what = names[step.get("option") or step["way"]]
        who = " and ".join(names[person] for person in step["persons"])
        parts.append(
            f"{clock(moment(step['start']))} to {clock(moment(step['end']))}, {what}: {who}"
        )
    return "The plan shown first, on Saturday 15 May 2027. " + "; ".join(parts) + "."


# What people say, each as one record of a FILE of the examples: the FILE, the record, who said
# it, the words, and how to draw what the plan does with it.
SAID = [
    (
        "the-first-table-still-free/seven-is-gone",
        "lock-dinner",
        "alex",
        "The 7 o'clock table. If that's gone, 9. If that's gone too, Sunday.",
    ),
    (
        "big-days-together/jo-keeps-apart-from-alex",
        "apart",
        "jo",
        "Big day out, sure. Just not with Alex.",
    ),
    ("an-evening-out/blues-first", "sam-ranks", "sam", "Blues first. Then deep-dish. Then a view."),
    (
        "a-cheap-flight/two-fares",
        "cheap-flight",
        "sam",
        "$280 for the flight is fine. $400 is too much.",
    ),
    ("a-table-for-two/they-pull-apart", "late-dinner", "alex", "Dinner at 7:30, or later."),
    (
        "rooms-to-share/jo-sleeps-apart-from-alex",
        "jo-and-alex",
        "jo",
        "I'm not sharing a room with Alex.",
    ),
    (
        "ending-in-denver/lands-on-denver-time",
        "trip-end",
        "alex",
        "We're done in Denver by 6:30. Their time.",
    ),
    ("a-long-soak/more-is-better", "long-soak", "kai", "The longer the soak, the better."),
    (
        "eight-hours-each-night/works",
        "eight-hours",
        "jo",
        "Eight hours in bed every night. Yes, even before the sunrise hike.",
    ),
    ("hours-in-museums/works", "four-hours", "jo", "No more than four hours of museums."),
    ("a-gallery-hop/two-give-or-take-one", "galleries", "sam", "Two galleries, give or take one."),
    (
        "the-show-over-by-half-past-ten/works",
        "home-early",
        "sam",
        "The show has to be over by 10:30.",
    ),
]
# How many of them show before a reader asks for more.
SAID_SHOWN = 6
SPEAKERS = {
    "alex": ("Alex", HUES[0]),
    "sam": ("Sam", HUES[1]),
    "jo": ("Jo", HUES[2]),
    "kai": ("Kai", HUES[3]),
}


def example(name: str, ending: str = ".json") -> dict[str, Any]:
    return json.loads((ROOT / "examples" / f"{name}{ending}").read_text())


def facts_of(trip: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {fact["id"]: fact for fact in trip["facts"]}


def small(axis: Axis, title: str, named: str, height: float = 120) -> list[str]:
    """The start of a small drawing of one stretch of time, with its hours under it."""
    drawing = svg("said-figure", 320, height, title, named)
    return drawing + ticks(axis, 8, height - 26, under=True)


def block(axis: Axis, start: datetime, end: datetime, y: float, kind: str, name: str) -> list[str]:
    x1, x2 = axis.x(start), axis.x(end)
    return [
        tag("rect", class_=f"slot {kind}", x=x1, y=y, width=round(x2 - x1, 1), height=22, rx=5),
        tag("text", e(name), class_=f"slot-name {kind}", x=x1 + 7, y=y + 15),
    ]


def no_go(axis: Axis, start: datetime, end: datetime, top: float, bottom: float) -> str:
    x1, x2 = axis.x(start), axis.x(end)
    return tag("rect", class_="no-go", x=x1, y=top, width=round(x2 - x1, 1), height=bottom - top)


def line_at(axis: Axis, at: datetime, top: float, bottom: float, words: str) -> list[str]:
    x = axis.x(at)
    return [
        tag("line", class_="limit", x1=x, y1=top, x2=x, y2=bottom),
        tag("text", e(words), class_="limit-name", x=x + 5, y=top + 9),
    ]


def steps_of(report: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for step in report["itinerary"] if "option" in step]


def draw_dinner(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    [window] = facts_of(trip)["steak-time"]["starts_within"]
    early, late = moment(window["earliest_start"]), moment(window["latest_start"])
    step = next(step for step in steps_of(report) if step["option"] == "steak")
    start, end = moment(step["start"]), moment(step["end"])
    axis = Axis([(early - timedelta(hours=1), late + timedelta(hours=2))], 10, 300)
    floor = start.replace(hour=19, minute=0)
    title = f"The steakhouse can seat them from {clock(early)} to {clock(late)}."
    drawing = small(axis, title, named)
    drawing.append(no_go(axis, early, floor, 14, 70))
    drawing += line_at(axis, floor, 14, 70, "not before 7")
    x1, x2 = axis.x(early), axis.x(late)
    drawing.append(tag("rect", class_="window", x=x1, y=76, width=x2 - x1, height=6, rx=3))
    drawing += block(axis, start, end, 40, "taken", "steakhouse")
    said = f"Dinner goes at {clock(start)}. The steakhouse could seat them from {clock(early)}."
    return drawing, said


def draw_tables(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    facts = facts_of(trip)
    [lock] = [each for each in trip["decisions"] if each["id"] == "lock-dinner"]
    gone = {
        fact["complete"]["rights_to"]
        for fact in trip["facts"]
        if "rights_to" in fact.get("complete", {}) and not fact["complete"]["offers"]
    }
    taken = {step["option"] for step in steps_of(report)}
    starts = {
        fact["option"]: moment(fact["starts_at"]) for fact in facts.values() if "starts_at" in fact
    }
    drawing = svg("said-figure", 320, 120, "Three tables, in the order Alex asked for them.", named)
    for index, option in enumerate(lock["lock"]):
        x = 10 + index * 104
        kind = "taken" if option in taken else "gone" if option in gone else "unused"
        at = starts[option]
        drawing.append(tag("rect", class_=f"table {kind}", x=x, y=26, width=92, height=50, rx=8))
        drawing.append(tag("text", at.strftime("%a"), class_=f"table-day {kind}", x=x + 12, y=46))
        drawing.append(
            tag("text", clock(at).replace(":00", ""), class_=f"table-time {kind}", x=x + 12, y=66)
        )
        word = {"taken": "the plan", "gone": "sold out", "unused": "not needed"}[kind]
        drawing.append(tag("text", word, class_=f"table-word {kind}", x=x + 2, y=96))
        if index:
            drawing.append(tag("path", class_="then", d=f"M{x - 9} 51 l5 0"))
    [chosen] = [option for option in lock["lock"] if option in taken]
    said = f"7 pm is sold out, so the plan takes the table at {clock(starts[chosen])}."
    return drawing, said


def draw_museums(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    names = {option["id"]: option["name"].replace(" visit", "") for option in trip["options"]}
    jo = [step for step in steps_of(report) if "jo" in step["persons"]]
    used = [(names[step["option"]], moment(step["end"]) - moment(step["start"])) for step in jo]
    most = length(
        next(w for w in trip["wants"] if w["id"] == "four-hours")["itinerary"]["at_most"][
            "duration"
        ]
    )
    scale = 280 / 6
    drawing = svg("said-figure", 320, 120, "Jo's hours in museums in the plan.", named)
    x = 10.0
    for name_of, span in used:
        hours = span.total_seconds() / 3600
        drawing.append(
            tag(
                "rect",
                class_="slot taken",
                x=round(x, 1),
                y=40,
                width=round(hours * scale - 3, 1),
                height=22,
                rx=5,
            )
        )
        drawing.append(tag("text", e(name_of), class_="slot-name taken", x=round(x + 7, 1), y=55))
        x += hours * scale
    for hour in range(0, 7):
        at = 10 + hour * scale
        drawing.append(tag("text", f"{hour} h", class_="hour", x=round(at, 1), y=94))
    limit = 10 + most.total_seconds() / 3600 * scale
    drawing.append(
        tag("line", class_="limit", x1=round(limit, 1), y1=24, x2=round(limit, 1), y2=74)
    )
    drawing.append(tag("text", "Jo's limit", class_="limit-name", x=round(limit + 5, 1), y=33))
    total = sum((span for _, span in used), timedelta())
    said = f"The plan has Jo in museums for {minutes(total)}, and no more."
    return drawing, said


def draw_fares(name: str, named: str) -> tuple[list[str], str]:
    trip = example(name)
    ranked = example(name, ".optimize.expected.json")
    want = next(w for w in trip["wants"] if w["id"] == "cheap-flight")["itinerary"]["less"]["money"]
    fine, too_much = float(want["fine"]), float(want["too_much"])
    fares = [
        (fact["id"], float(fact["offer"]["prices"][0]["amount"]))
        for fact in trip["facts"]
        if "offer" in fact
    ]
    [spent] = ranked["first"]["spends"]
    chosen = float(spent["amount"]["amount"])
    low, high = 200.0, 440.0

    def x(amount: float) -> float:
        return round(10 + (amount - low) / (high - low) * 300, 1)

    drawing = svg(
        "said-figure", 320, 120, f"Sam: {fine:.0f} dollars is fine, {too_much:.0f} too much.", named
    )
    drawing.append(
        tag("rect", class_="fine", x=x(low), y=44, width=x(fine) - x(low), height=8, rx=4)
    )
    drawing.append(
        tag("rect", class_="worse", x=x(fine), y=44, width=x(too_much) - x(fine), height=8)
    )
    drawing.append(
        tag("rect", class_="no-go", x=x(too_much), y=44, width=x(high) - x(too_much), height=8)
    )
    for amount, words, side in ((fine, "fine", "middle"), (too_much, "too much", "end")):
        drawing.append(
            tag(
                "text",
                f"${amount:.0f} {words}",
                class_="limit-name",
                x=x(amount),
                y=36,
                style=f"text-anchor: {side}",
            )
        )
    for _, amount in fares:
        kind = "taken" if amount == chosen else "unused"
        drawing.append(tag("circle", class_=f"fare {kind}", cx=x(amount), cy=48, r=8))
        drawing.append(tag("text", f"${amount:.0f}", class_=f"fare-name {kind}", x=x(amount), y=78))
    said = f"Two fares are on offer. Agloe ranks the ${chosen:.0f} one first."
    return drawing, said


def draw_waking(name: str, named: str) -> tuple[list[str], str]:
    report = example(name, ".expected.json")
    night = next(step for step in steps_of(report) if step["option"] == "night")
    train = next(step for step in steps_of(report) if step["option"] == "train")
    start, end = moment(night["start"]), moment(night["end"])
    floor = end.replace(hour=7, minute=0)
    axis = Axis([(start - timedelta(hours=1), moment(train["end"]))], 10, 300)
    drawing = small(axis, f"Jo's night from {clock(start)} to {clock(end)}.", named)
    drawing += line_at(axis, floor, 14, 70, "not before 7")
    drawing += block(axis, start, end, 40, "taken", "night at the inn")
    drawing += block(axis, moment(train["start"]), moment(train["end"]), 40, "taken", "train")
    said = (
        f"Jo sleeps until {clock(end)}, and still makes the {clock(moment(train['start']))} train."
    )
    return drawing, said


def draw_show(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    facts = facts_of(trip)
    names = {
        option["id"]: option["name"].replace("The ", "").replace(" improv", "")
        for option in trip["options"]
    }
    taken = {step["option"] for step in steps_of(report)}
    sets: list[tuple[str, datetime, datetime]] = []
    for option in names:
        start = moment(facts[f"{option}-time"]["starts_at"])
        sets.append((option, start, start + length(facts[f"{option}-length"]["duration"])))
    first = min(start for _, start, _ in sets)
    axis = Axis([(first - timedelta(hours=1), first + timedelta(hours=4))], 10, 300)
    drawing = small(axis, "Two sets of the improv show.", named)
    deadline = first.replace(hour=22, minute=30)
    drawing += line_at(axis, deadline, 14, 74, "over by 10:30")
    for index, (option, start, end) in enumerate(sorted(sets, key=lambda each: each[1])):
        kind = "taken" if option in taken else "unused"
        drawing += block(axis, start, end, 22 + index * 26, kind, names[option])
    [chosen] = [start for option, start, _ in sets if option in taken]
    said = f"The late set runs past 10:30, so the plan has Sam at the {clock(chosen)} set."
    return drawing, said


def shown(name: str) -> list[dict[str, Any]]:
    """The steps of the plan that the OPTIMIZER shows first for an example."""
    return steps_of(example(name, ".optimize.expected.json")["report"])


def option_times(trip: dict[str, Any]) -> dict[str, tuple[datetime, datetime]]:
    """When each OPTION with a fixed start and length happens."""
    facts = trip["facts"]
    starts = {f["option"]: moment(f["starts_at"]) for f in facts if "starts_at" in f}
    takes = {f["option"]: length(f["duration"]) for f in facts if "duration" in f and "option" in f}
    return {option: (at, at + takes[option]) for option, at in starts.items() if option in takes}


def lineup(
    name: str, named: str, title: str, short: dict[str, str]
) -> tuple[list[str], set[str], dict[str, tuple[datetime, datetime]]]:
    """The OPTIONs of an example on one stretch of time: the plan's on top, the rest under them."""
    trip = example(name)
    times = option_times(trip)
    taken = {step["option"] for step in shown(name)}
    first = min(start for start, _ in times.values())
    last = max(end for _, end in times.values())
    axis = Axis([(first - timedelta(minutes=30), last + timedelta(minutes=15))], 10, 300)
    drawing = small(axis, title, named)
    for option, (start, end) in sorted(times.items(), key=lambda each: each[1][0]):
        y = 18 if option in taken else 46
        drawing += block(
            axis, start, end, y, "taken" if option in taken else "unused", short[option]
        )
    return drawing, taken, times


def draw_galleries(name: str, named: str) -> tuple[list[str], str]:
    trip = example(name)
    short = {
        o["id"]: o["name"]
        .replace("Gallery on ", "")
        .replace(" Street", "")
        .replace("Architecture walk", "walk")
        for o in trip["options"]
    }
    drawing, _, _ = lineup(name, named, "Sam's afternoon of galleries.", short)
    galleries = [
        short[step["option"]] for step in shown(name) if step["option"].startswith("gallery")
    ]
    said = (
        f"The plan takes {len(galleries)} galleries, {galleries[0]} and {galleries[1]}, "
        "and fits the walk in between."
    )
    return drawing, said


def draw_evening(name: str, named: str) -> tuple[list[str], str]:
    trip = example(name)
    short = {
        "dinner-pizzeria": "deep-dish",
        "rooftop-band": "rooftop band",
        "blues-bar": "blues bar",
    }
    drawing, taken, _ = lineup(name, named, "Sam's evening.", short)
    [ranks] = [d for d in trip["decisions"] if d["id"] == "sam-ranks"]
    wanted = {want for tier in ranks["ranking"] for want in tier}
    met = {
        fact["satisfies"]["want"]
        for fact in trip["facts"]
        if "satisfies" in fact and fact["option"] in taken and fact["satisfies"]["degree"] > 0
    }
    assert met == wanted, met
    said = "The rooftop band plays blues with a view of the skyline, so Sam gets all three."
    return drawing, said


def draw_apart(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    names = {p["id"]: p["name"] for p in trip["persons"]}
    steps = steps_of(report)
    first = min(moment(step["start"]) for step in steps)
    last = max(moment(step["end"]) for step in steps)
    axis = Axis([(first - timedelta(hours=1), last + timedelta(hours=1))], 44, 266)
    drawing = small(axis, "Who is on which boat.", named)
    lines: list[str] = []
    for index, step in enumerate(steps):
        [person] = step["persons"]
        y = 18 + index * 30
        who, hue = SPEAKERS[person]
        drawing.append(tag("text", who, class_="lane-name", x=6, y=y + 15, style=f"fill: {hue}"))
        start, end = moment(step["start"]), moment(step["end"])
        x1, x2 = axis.x(start), axis.x(end)
        drawing.append(
            tag(
                "rect",
                class_="slot own",
                x=x1,
                y=y,
                width=x2 - x1,
                height=22,
                rx=5,
                style=f"fill: {hue}",
            )
        )
        drawing.append(tag("text", "boat tour", class_="slot-name taken", x=x1 + 7, y=y + 15))
        lines.append(f"{names[person]} takes the {clock(start)} boat")
    return drawing, ". ".join(lines) + ". Both get their big day out."


def draw_pull(name: str, named: str) -> tuple[list[str], str]:
    trip = example(name)
    first = example(name, ".optimize.expected.json")["first"]
    [window] = facts_of(trip)["steak-time"]["starts_within"]
    early, late = moment(window["earliest_start"]), moment(window["latest_start"])
    [start] = [moment(s["at"]) for s in first["starts"]]
    end = start + length(facts_of(trip)["steak-length"]["duration"])
    wants = {w["id"]: w["itinerary"] for w in trip["wants"] if "itinerary" in w}
    alex_fine = wants["late-dinner"]["more"]["starts"]["fine"]
    sam_fine = wants["early-dinner"]["less"]["starts"]["fine"]
    axis = Axis([(early - timedelta(minutes=30), late + timedelta(minutes=30))], 10, 300)
    drawing = small(axis, "When Alex and Sam would each like dinner.", named)
    for person, fine in (("sam", sam_fine), ("alex", alex_fine)):
        who, hue = SPEAKERS[person]
        hour, minute = (int(part) for part in fine.split(":"))
        at = axis.x(start.replace(hour=hour, minute=minute))
        drawing.append(
            tag("line", class_="wish", x1=at, y1=14, x2=at, y2=72, style=f"stroke: {hue}")
        )
        drawing.append(
            tag(
                "text",
                f"{who} {clock(start.replace(hour=hour, minute=minute))}",
                class_="wish-name",
                x=at,
                y=12,
                style=f"fill: {hue}",
            )
        )
    drawing += block(axis, start, end, 40, "taken", "steakhouse")
    scores = {s["person"]: s["score"] for s in first["scores"]}
    assert len(set(scores.values())) == 1, scores
    said = (
        f"Sam would rather eat at 6:00. The plan books {clock(start)}, halfway between, "
        f"and each of them scores {scores['alex']}."
    )
    return drawing, said


def draw_soak(name: str, named: str) -> tuple[list[str], str]:
    trip = example(name)
    first = example(name, ".optimize.expected.json")["first"]
    facts = facts_of(trip)
    start = moment(facts["soak-time"]["starts_at"])
    span = facts["soak-length"]["controllable_duration"]
    shortest, longest = length(span["shortest"]), length(span["longest"])
    [takes] = [length(each["takes"]) for each in first["lengths"]]
    axis = Axis([(start - timedelta(hours=1), start + longest + timedelta(hours=1))], 10, 300)
    drawing = small(axis, "How long the soak can run, and how long the plan makes it.", named)
    x1, x2 = axis.x(start + shortest), axis.x(start + longest)
    drawing.append(tag("rect", class_="window", x=x1, y=70, width=x2 - x1, height=6, rx=3))
    drawing.append(tag("text", "it can end here", class_="window-name", x=x1, y=88))
    drawing += block(axis, start, start + takes, 40, "taken", "soak in the onsen")
    said = (
        f"The onsen allows {minutes(shortest)} to {minutes(longest)}. "
        f"The plan gives Kai all {minutes(takes)}."
    )
    return drawing, said


def draw_denver(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    [end] = [d["trip_ends_at"] for d in trip["decisions"] if d["id"] == "trip-end"]
    zone = ZoneInfo(end.split("[")[1].rstrip("]"))
    home = ZoneInfo("America/Chicago")
    due = moment(end)
    steps = steps_of(report)
    flight = next(step for step in steps if step["option"] == "flight")
    lands = moment(flight["end"])
    first = min(moment(step["start"]) for step in steps)
    axis = Axis([(first - timedelta(minutes=30), lands + timedelta(minutes=30))], 62, 250)
    drawing = svg("said-figure", 320, 120, "The afternoon, on Chicago and Denver clocks.", named)
    for at in axis.hours():
        x = axis.x(at)
        drawing.append(tag("line", class_="grid", x1=x, y1=22, x2=x, y2=78))
        if axis.left + 12 <= x <= axis.right - 12:
            drawing.append(tag("text", hour_name(at.astimezone(home)), class_="hour", x=x, y=14))
            drawing.append(
                tag("text", hour_name(at.astimezone(zone)), class_="hour zone", x=x, y=94)
            )
    drawing.append(tag("text", "Chicago", class_="clock-name", x=4, y=14))
    drawing.append(tag("text", "Denver", class_="clock-name", x=4, y=94))
    names = {"museum-visit": "art", "blue-line": "train", "flight": "flight"}
    for step in steps:
        drawing += block(
            axis, moment(step["start"]), moment(step["end"]), 38, "taken", names[step["option"]]
        )
    drawing += line_at(axis, due, 26, 72, "")
    local = lands.astimezone(zone)
    said = (
        f"The flight lands at {clock(local)} in Denver, which is "
        f"{clock(lands.astimezone(home))} back in Chicago."
    )
    return drawing, said


def draw_room(name: str, named: str) -> tuple[list[str], str]:
    trip, report = example(name), example(name, ".expected.json")
    assert report["answer"] == "INFEASIBLE"
    [offer] = [f["offer"] for f in trip["facts"] if "offer" in f]
    drawing = svg("said-figure", 320, 120, "The one room left, and who would be in it.", named)
    drawing.append(tag("rect", class_="room", x=10, y=14, width=190, height=72, rx=10))
    drawing.append(
        tag(
            "text",
            f"{offer['places']} room left, sleeps {offer['holds']}",
            class_="room-name",
            x=22,
            y=34,
        )
    )
    for index, person in enumerate(("alex", "jo", "sam")):
        who, hue = SPEAKERS[person]
        x = 42 + index * 52
        drawing.append(tag("circle", class_="sleeper", cx=x, cy=60, r=14, style=f"fill: {hue}"))
        drawing.append(tag("text", who[0], class_="sleeper-name", x=x, y=65))
    drawing.append(tag("path", class_="clash", d="M58 46 l42 28 M100 46 l-42 28"))
    drawing.append(tag("text", "cannot work", class_="verdict", x=214, y=56))
    said = (
        f"One room is left, for all three. Agloe says no plan works, and names the "
        f"{len(report['conflict'])} records that say why."
    )
    return drawing, said


def draw_beds(name: str, named: str) -> tuple[list[str], str]:
    report = example(name, ".expected.json")
    steps = steps_of(report)
    night, hike = steps[0], steps[1]
    start, end = moment(night["start"]), moment(night["end"])
    hike_end = moment(hike["end"])
    axis = Axis([(start - timedelta(hours=1), hike_end + timedelta(minutes=30))], 10, 300)
    drawing = small(axis, f"Jo's Friday night from {clock(start)} to {clock(end)}.", named)
    drawing += block(axis, start, end, 40, "taken", f"{minutes(end - start)} in bed")
    drawing += block(axis, moment(hike["start"]), hike_end, 40, "taken", "hike")
    said = (
        f"Jo goes to bed at {clock(start)}, gets {minutes(end - start)}, and is up for the "
        f"{clock(moment(hike['start']))} hike."
    )
    return drawing, said


DRAWERS = {
    "dinner-not-before-seven/works": draw_dinner,
    "the-first-table-still-free/seven-is-gone": draw_tables,
    "hours-in-museums/works": draw_museums,
    "a-cheap-flight/two-fares": draw_fares,
    "not-up-before-seven/works": draw_waking,
    "the-show-over-by-half-past-ten/works": draw_show,
    "big-days-together/jo-keeps-apart-from-alex": draw_apart,
    "an-evening-out/blues-first": draw_evening,
    "a-table-for-two/they-pull-apart": draw_pull,
    "rooms-to-share/jo-sleeps-apart-from-alex": draw_room,
    "ending-in-denver/lands-on-denver-time": draw_denver,
    "a-long-soak/more-is-better": draw_soak,
    "eight-hours-each-night/works": draw_beds,
    "a-gallery-hop/two-give-or-take-one": draw_galleries,
}


def gallery() -> str:
    """What people say, each with a small drawing of what the plan does with it."""
    out = [f'<div class="said-all" data-shown="{SAID_SHOWN}">', '<ul class="said">']
    for index, (name, record, speaker, words) in enumerate(SAID):
        who, hue = SPEAKERS[speaker]
        drawing, said = DRAWERS[name](name, f"said-{index + 1}")
        drawing.append("</svg>")
        out.append(
            f'<li data-file="examples/{name}.json" data-record="{record}" data-by="{speaker}">'
        )
        out.append(f'<p class="quote" style="--hue: {hue}"><b>{who}</b> {e(words)}</p>')
        out += drawing
        out.append(f'<p class="does">{e(said)}</p>')
        out.append("</li>")
    out.append("</ul>")
    out.append('<button class="button quiet more" type="button" hidden>Show more</button>')
    out.append("</div>")
    return "\n".join(out)


def answers() -> str:
    """Three versions of the first story, each drawn with the COMPILER's answer."""
    out = ['<ul class="said verdicts">']
    for version in VERSIONS:
        path = STORY / f"{version}.json"
        trip = json.loads(path.read_text())
        report = run("check", str(path.relative_to(ROOT)))
        facts = {fact["id"]: fact for fact in trip["facts"]}
        visit = moment(facts["visit-time"]["starts_at"])
        visit_end = visit + length(facts["visit-length"]["duration"])
        flight = moment(facts["flight-time"]["starts_at"])
        due = flight - length(facts["bag-drop"]["arrive_before_start"])
        ride = length(facts["train-length"]["duration"])
        axis = Axis([(visit.replace(hour=13, minute=30), flight + timedelta(minutes=50))], 10, 300)
        title = (
            f"Museum visit {clock(visit)} to {clock(visit_end)}; the bag drop for the "
            f"{clock(flight)} flight closes at {clock(due)}."
        )
        drawing = small(axis, title, f"answer-{version}")
        drawing += block(axis, visit, visit_end, 16, "taken", "museum")
        drawing += block(axis, flight, flight + timedelta(minutes=50), 44, "taken", "flight")
        drawing += line_at(axis, due, 12, 74, f"bags by {clock(due)}".replace(":00", ""))
        answer = report["answer"]
        if answer == "FEASIBLE":
            step = next(step for step in report["itinerary"] if step.get("option") == "blue-line")
            start, end = moment(step["start"]), moment(step["end"])
            drawing += block(axis, start, end, 44, "taken", "Blue Line")
            head = f"Leave at {clock(start)} on the Blue Line."
            line = f"They reach O'Hare at {clock(end)}, before the bag drop closes at {clock(due)}."
        elif answer == "INFEASIBLE":
            drawing += block(axis, visit_end, visit_end + ride, 44, "late", "Blue Line")
            head = "This cannot work."
            line = (
                f"With the museum at {clock(visit)}, the train is too late for the bags. Agloe "
                f"names the {len(report['conflict'])} records that clash."
            )
        else:
            [[case]] = report["missing"]
            assert case["option"] == "cab", case
            most = length(case["at_most"])
            drawing += block(axis, visit_end, visit_end + ride, 44, "late", "Blue Line")
            x1, x2 = axis.x(visit_end), axis.x(visit_end + most)
            drawing.append(
                tag("rect", class_="slot open", x=x1, y=72, width=x2 - x1, height=22, rx=5)
            )
            drawing.append(tag("text", "cab: how long?", class_="slot-name open", x=x1 + 7, y=87))
            head = f"It works if the cab takes {minutes(most)} or less."
            line = (
                "Nobody has found out yet how long the cab takes. That one fact decides it, "
                "so Agloe asks for it."
            )
        drawing.append("</svg>")
        kind = answer.lower()
        word = {"FEASIBLE": "Works", "INFEASIBLE": "Cannot work"}.get(answer, "Not known yet")
        out.append(f'<li class="verdict {kind}" data-file="examples/flight-home/{version}.json">')
        out.append(f'<p class="quote"><b>{word}</b> {e(head)}</p>')
        out += drawing
        out.append(f'<p class="does">{e(line)}</p>')
        out.append("</li>")
    out.append("</ul>")
    return "\n".join(out)


def move(x1: float, y1: float, x2: float, y2: float, kind: str) -> str:
    return (
        f'<g class="ride {kind}"><line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>'
        f'<circle cx="{x2}" cy="{y2}" r="4"/></g>'
    )


def length(text: str) -> timedelta:
    found = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text)
    assert found, text
    hours, mins, secs = (int(part or 0) for part in found.groups())
    return timedelta(hours=hours, minutes=mins, seconds=secs)


def minutes(span: timedelta) -> str:
    total = int(span.total_seconds() // 60)
    return (
        f"{total} min" if total < 60 else f"{total // 60} h {total % 60} min".replace(" 0 min", "")
    )


def choices() -> tuple[int, int, list[int]]:
    """How many ways there are to choose who takes part in what, and which of them work.

    Each way is one choice of PERSONs for each OPTION that honors the LOCKs, as the OPTIMIZER
    tries them, in the order it tries them. It gives their number, the place among them of the
    one shown first, and the places of the choices that some plan that works makes.
    """
    sys.path.insert(0, str(ROOT / "src"))
    from agloe import file, optimizer

    trip = file.read(THREE)
    every = {who: index for index, who in enumerate(product(*optimizer.Trying(trip).groups()))}
    working = sorted({every[plan[0]] for plan in optimizer.plans_that_work(trip)})
    shown = optimizer.rank(trip)
    assert shown is not None
    return len(every), every[shown.who], working


def search() -> str:
    """Every way to choose who takes part in what, the ones that work, and the one shown first."""
    count, first, working = choices()
    columns = 256
    rows = -(-count // columns)
    pitch = 2.5
    width, top = columns * pitch, 8
    title = (
        f"{count:,} ways to choose who takes part in what. {len(working)} of them work, "
        "and one is shown first."
    )
    out = svg("search-figure", width + 300, rows * pitch + top * 2, title, "search-title")
    out.append(
        '<defs><pattern id="a-choice" width="2.5" height="2.5" patternUnits="userSpaceOnUse">'
        '<rect class="choice" width="1.7" height="1.7"/></pattern></defs>'
    )
    out.append(tag("rect", x=0, y=top, width=width, height=rows * pitch, fill="url(#a-choice)"))

    def cell(index: int) -> tuple[float, float]:
        return (
            round(index % columns * pitch + 0.85, 2),
            round(top + index // columns * pitch + 0.85, 2),
        )

    for index in working:
        x, y = cell(index)
        out.append(tag("circle", class_="works", cx=x, cy=y, r=2.6))
    x, y = cell(first)
    out.append(tag("circle", class_="first", cx=x, cy=y, r=9))
    label = width + 36
    out.append(tag("text", f"{count:,}", class_="count", x=label, y=top + 40))
    out.append(
        tag("text", "ways to choose who does what", class_="count-name", x=label, y=top + 62)
    )
    out.append(tag("text", str(len(working)), class_="count works", x=label, y=top + 140))
    out.append(tag("text", "of them work", class_="count-name", x=label, y=top + 162))
    out.append(tag("text", "1", class_="count first", x=label, y=top + 240))
    out.append(tag("text", "comes first", class_="count-name", x=label, y=top + 262))
    out.append(tag("line", class_="pointer", x1=x + 10, y1=y, x2=label - 10, y2=top + 232))
    out.append("</svg>")
    return "\n".join(out)


def ranking() -> str:
    """The plans ranked first, second and third, each as a day with each PERSON's SCORE."""
    trip = json.loads(THREE.read_text())
    persons = [person["id"] for person in trip["persons"]]
    names = {each["id"]: each["name"] for key in ("persons", "options") for each in trip[key]}
    times = option_times(trip)
    ranked = run("optimize", str(THREE.relative_to(ROOT)))
    first = ranked["first"]
    shown = steps_of(ranked["report"])
    plans = [(shown, first["scores"], first["total"])] + [
        (plan["plan"], plan["scores"], plan["total"]) for plan in first["next"]
    ]
    short = {
        "skydeck": "Skydeck",
        "dinner-pizzeria": "deep-dish",
        "dinner-tavern": "tavern",
        "rooftop-set": "rooftop",
        "blues-show": "blues club",
    }
    took = [
        {person: [s["option"] for s in plan if person in s["persons"]] for person in persons}
        for plan, _, _ in plans
    ]
    out = ['<ul class="said ranked-plans">']
    for index, (_, scores, total) in enumerate(plans):
        place = ["First", "Second", "Third"][index]
        given = {score["person"]: int(score["score"]) for score in scores}
        title = (
            f"{place}: "
            + ", ".join(f"{names[person]} {given[person]}" for person in persons)
            + f", {total} in all."
        )
        drawing = svg("said-figure", 320, 96, title, f"ranked-{index + 1}")
        for number, person in enumerate(persons):
            who, hue = SPEAKERS[person]
            y = 6 + number * 30
            drawing.append(
                tag("text", who, class_="lane-name", x=0, y=y + 15, style=f"fill: {hue}")
            )
            x = 40.0
            for option in sorted(took[index][person], key=lambda o: times[o]):
                wide = round(len(short[option]) * 6.4 + 14, 1)
                drawing.append(
                    tag(
                        "rect",
                        class_="slot own",
                        x=x,
                        y=y,
                        width=wide,
                        height=22,
                        rx=5,
                        style=f"fill: {hue}",
                    )
                )
                drawing.append(
                    tag("text", short[option], class_="slot-name taken", x=x + 7, y=y + 15)
                )
                x += wide + 6
            drawing.append(tag("text", str(given[person]), class_="lane-score", x=316, y=y + 15))
        drawing.append("</svg>")
        if index == 0:
            assert first["sure"]
            head = f"{place}, for sure."
            does = "However each of them weighs what they ranked, no other plan comes out ahead."
        else:
            head = place + "."
            changes: list[str] = []
            before = {score["person"]: int(score["score"]) for score in plans[0][1]}
            for person in persons:
                lost = [o for o in took[0][person] if o not in took[index][person]]
                gained = [o for o in took[index][person] if o not in took[0][person]]
                if given[person] < before[person]:
                    instead = " and ".join(short[o] for o in gained) or "nothing"
                    dropped = " and ".join(short[o] for o in lost)
                    changes.append(
                        f"{names[person]} gets the {instead} instead of the {dropped}: "
                        f"{given[person]}, not {before[person]}."
                    )
            does = " ".join(changes)
        out.append(f'<li class="ranked-plan" data-place="{index + 1}">')
        out.append(f'<p class="quote"><b>Ranked</b> {e(head)}</p>')
        out += drawing
        out.append(f'<p class="does">{e(does)}</p>')
        out.append("</li>")
    out.append("</ul>")
    return "\n".join(out)


QUESTION = "a-bed-each-night/jazz-on-saturday"


def question() -> str:
    """Two real plans that the OPTIMIZER cannot order, and the question it asks to settle them."""
    trip = example(QUESTION)
    first = example(QUESTION, ".optimize.expected.json")["first"]
    [asked] = first["rival"]["questions"]
    [change] = first["questions"]
    gain = float(Fraction(change["change"]))
    names = {option["id"]: option["name"] for option in trip["options"]}
    nights: dict[str, date] = {}
    for fact in trip["facts"]:
        if "starts_at" in fact:
            nights[fact["option"]] = moment(fact["starts_at"]).date()
        elif "starts_within" in fact:
            nights[fact["option"]] = moment(fact["starts_within"][0]["earliest_start"]).date()
    days = sorted(set(nights.values()))
    short = {
        "inn-friday": "the inn",
        "night-boat": "night boat",
        "cottage-sunday": "cottage",
        "jazz-until-dawn": "jazz until dawn",
    }
    rows = (("this plan", asked["shown"]["options"]), ("the other plan", asked["rival"]["options"]))
    who, hue = SPEAKERS[asked["person"]]
    title = "; ".join(
        f"{label}: " + ", ".join(names[option] for option in options) for label, options in rows
    )
    drawing = svg("said-figure question-figure", 640, 140, title + ".", "question-title")
    for column, day in enumerate(days):
        x = 120 + column * 172
        drawing.append(tag("text", day.strftime("%A night"), class_="hour", x=x + 80, y=14))
    for row, (label, options) in enumerate(rows):
        y = 26 + row * 60
        drawing.append(tag("text", label, class_="row-name", x=0, y=y + 27))
        taken = {nights[option]: option for option in options}
        for column, day in enumerate(days):
            x = 120 + column * 172
            option = taken.get(day)
            kind = "taken" if option else "unused"
            drawing.append(
                tag("rect", class_=f"table {kind}", x=x, y=y, width=160, height=44, rx=8)
            )
            drawing.append(
                tag(
                    "text",
                    e(short[option]) if option else "no bed",
                    class_=f"night-name {kind}",
                    x=x + 14,
                    y=y + 27,
                )
            )
    drawing.append("</svg>")
    out = ['<div class="question">', f'<p class="quote" style="--hue: {hue}">']
    out.append(f"<b>Agloe asks {who}</b> Jazz until dawn on Saturday, or a bed every night?</p>")
    out += drawing
    out.append(
        f'<p class="does">Both plans are real, and Agloe cannot tell which {who} would rather '
        f"have. {who}'s answer could change {who}'s score by up to {gain:.1f}, so that is the one "
        "question it asks.</p>"
    )
    out.append("</div>")
    return "\n".join(out)


FIGURES = {
    "day": day,
    "said": gallery,
    "answers": answers,
    "search": search,
    "ranking": ranking,
    "question": question,
}


def drawn(page: str) -> str:
    """The page with each figure drawn afresh."""
    for name, draw in FIGURES.items():
        pattern = re.compile(
            rf"(<!-- figure {name} -->\n)(?:.*?\n)?([ ]*<!-- /figure {name} -->)", re.S
        )
        assert pattern.search(page), f"the page has no place for the figure {name}"
        figure = draw()
        page = pattern.sub(
            lambda found, figure=figure: found.group(1) + figure + "\n" + found.group(2), page
        )
    return page


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; end with 1 where a figure is not as drawn",
    )
    args = parser.parse_args()
    page = PAGE.read_text()
    new = drawn(page)
    if args.check:
        return 0 if new == page else 1
    PAGE.write_text(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
