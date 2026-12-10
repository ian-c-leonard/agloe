"""Draws the figures of the home page of agloe.ai from FILEs and the reports on them.

Each figure stands in ``pages/index.html`` between ``<!-- figure NAME -->`` and
``<!-- /figure NAME -->``. This script runs the COMPILER and the OPTIMIZER on the FILEs that the
figures are drawn from, draws each figure again, and writes it in its place. With ``--check`` it
writes nothing, and ends with 1 where a figure in the page is not the one it draws, so a test can
tell when a figure no longer says what the reports say.

- ``day``: the plan that the OPTIMIZER shows first for ``pages/files/three-travelers.json``, as a
  day on which each PERSON's line moves from PLACE to PLACE.
- ``record``: what that FILE records, in the order it was said, with who said it.
- ``answers``: three versions of the first story, ``examples/flight-home``: one that works, one
  that cannot work and one that depends on what nobody has found out yet, each with its answer.
- ``ranking``: each PERSON's SCORE in the plans that the OPTIMIZER ranks first, second and third.
"""

import argparse
import html
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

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
    ("dinner-not-before-seven/works", "late-dinner", "alex", "Dinner, sure. Just not before 7."),
    (
        "the-first-table-still-free/seven-is-gone",
        "lock-dinner",
        "alex",
        "The 7 o'clock table. If that's gone, 9. If that's gone too, Sunday.",
    ),
    ("hours-in-museums/works", "four-hours", "jo", "No more than four hours of museums."),
    (
        "a-cheap-flight/two-fares",
        "cheap-flight",
        "sam",
        "$280 for the flight is fine. $400 is too much.",
    ),
    ("not-up-before-seven/works", "not-up-before-seven", "jo", "I'm not getting up before 7."),
    (
        "the-show-over-by-half-past-ten/works",
        "home-early",
        "sam",
        "The show has to be over by 10:30.",
    ),
]
SPEAKERS = {"alex": ("Alex", HUES[0]), "sam": ("Sam", HUES[1]), "jo": ("Jo", HUES[2])}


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


DRAWERS = {
    "late-dinner": draw_dinner,
    "lock-dinner": draw_tables,
    "four-hours": draw_museums,
    "cheap-flight": draw_fares,
    "not-up-before-seven": draw_waking,
    "home-early": draw_show,
}


def gallery() -> str:
    """What people say, each with a small drawing of what the plan does with it."""
    out = ['<ul class="said">']
    for name, record, speaker, words in SAID:
        who, hue = SPEAKERS[speaker]
        drawing, said = DRAWERS[record](name, f"said-{record}")
        drawing.append("</svg>")
        out.append(
            f'<li data-file="examples/{name}.json" data-record="{record}" data-by="{speaker}">'
        )
        out.append(f'<p class="quote" style="--hue: {hue}"><b>{who}</b> {e(words)}</p>')
        out += drawing
        out.append(f'<p class="does">{e(said)}</p>')
        out.append("</li>")
    out.append("</ul>")
    return "\n".join(out)


def answers() -> str:
    """Three versions of the first story, each drawn with the COMPILER's answer."""
    out = ['<div class="answers">']
    for version in VERSIONS:
        path = STORY / f"{version}.json"
        trip = json.loads(path.read_text())
        report = run("check", str(path.relative_to(ROOT)))
        facts = {fact["id"]: fact for fact in trip["facts"]}
        names = {option["id"]: option["name"] for option in trip["options"]}
        visit = moment(facts["visit-time"]["starts_at"])
        visit_end = visit + length(facts["visit-length"]["duration"])
        flight = moment(facts["flight-time"]["starts_at"])
        due = flight - length(facts["bag-drop"]["arrive_before_start"])
        ride = length(facts["train-length"]["duration"])
        axis = Axis(
            [(visit.replace(hour=13, minute=30), flight.replace(hour=18, minute=0))], 18, 322
        )
        top, low = 34, 112
        title = (
            f"Museum visit {clock(visit)} to {clock(visit_end)}; the bag drop for the "
            f"{clock(flight)} flight closes at {clock(due)}."
        )
        drawing = svg("answer-figure", 360, 186, title, f"answer-{version}")
        drawing += ticks(axis, 14, 160, under=True)
        # Each PLACE is named at the end of its band where nothing happens.
        for y, name, x, side in (
            (top, "the Art Institute", 342, "end"),
            (low, "O'Hare", 18, "start"),
        ):
            drawing.append(tag("rect", class_="band", x=10, y=y - 14, width=340, height=28, rx=7))
            style = f"text-anchor: {side}"
            drawing.append(tag("text", e(name), class_="place inside", x=x, y=y + 4, style=style))
        stays = ((axis.x(visit), top, axis.x(visit_end)), (axis.x(flight), low, 350))
        for x1, y, x2 in stays:
            drawing.append(
                tag("rect", class_="stay ink", x=x1, y=y - 5, width=x2 - x1, height=10, rx=5)
            )
        at = axis.x(due)
        drawing.append(tag("line", class_="due", x1=at, y1=low - 18, x2=at, y2=low + 22))
        drawing.append(
            tag("text", f"bags by {clock(due)}", class_="due-name", x=at - 4, y=low + 30)
        )
        answer = report["answer"]
        if answer == "FEASIBLE":
            step = next(step for step in report["itinerary"] if step.get("option") == "blue-line")
            start, end = moment(step["start"]), moment(step["end"])
            drawing.append(move(axis.x(start), top, axis.x(end), low, "ok"))
            head, line = (
                "Works",
                f"Leave at {clock(start)} on the Blue Line, at O'Hare by {clock(end)}.",
            )
        elif answer == "INFEASIBLE":
            drawing.append(move(axis.x(visit_end), top, axis.x(visit_end + ride), low, "late"))
            head = "Cannot work"
            line = (
                f"The report names the {len(report['conflict'])} records that rule out every "
                "plan together."
            )
        else:
            drawing.append(move(axis.x(visit_end), top, axis.x(visit_end + ride), low, "late"))
            [[case]] = report["missing"]
            most = length(case["at_most"])
            drawing.append(move(axis.x(visit_end), top, axis.x(visit_end + most), low, "open"))
            head = "Not known yet"
            line = (
                f"Works if {names[case['option']]} takes {minutes(most)} or less. "
                "Nobody has found out."
            )
        drawing.append("</svg>")
        out.append(f'<figure class="answer {answer.lower()}">')
        out += drawing
        out.append(f"<figcaption><strong>{head}</strong> <span>{e(line)}</span></figcaption>")
        out.append("</figure>")
    out.append("</div>")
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


def ranking() -> str:
    """Each PERSON's SCORE in the plans ranked first, second and third."""
    trip = json.loads(THREE.read_text())
    persons = [person["id"] for person in trip["persons"]]
    names = {each["id"]: each["name"] for key in ("persons", "options") for each in trip[key]}
    ranked = run("optimize", str(THREE.relative_to(ROOT)))
    first = ranked["first"]
    shown = [step for step in ranked["report"]["itinerary"] if "option" in step]
    plans = [(shown, first["scores"], first["total"])] + [
        (plan["plan"], plan["scores"], plan["total"]) for plan in first["next"]
    ]
    width, left, right, height = 1040, 370, 110, 104
    axis_left, axis_right = left + 10, width - right
    span = axis_right - axis_left
    out: list[str] = []
    titles: list[str] = []
    for at in range(0, 101, 25):
        x = axis_left + span * at / 100
        out.append(tag("line", class_="grid", x1=x, y1=30, x2=x, y2=30 + height * len(plans)))
        out.append(tag("text", str(at), class_="hour", x=x, y=20))
    out.append(f'<text class="hour total-head" x="{width - 20}" y="20">in all</text>')
    for index, (plan, scores, total) in enumerate(plans):
        y = 30 + height * index + height / 2
        who: dict[str, list[str]] = {person: [] for person in persons}
        for step in plan:
            for person in step["persons"]:
                who[person].append(names[step["option"]])
        place = ["First", "Second", "Third"][index]
        out.append(f'<text class="rank" x="0" y="{y - 20}">{place}</text>')
        for number, person in enumerate(persons):
            does = ", ".join(who[person]).lower() or "nothing"
            who_said = tag("tspan", e(names[person]), class_="who", fill=HUES[number])
            out.append(
                tag("text", f"{who_said} {e(does)}", class_="plan", x=0, y=y + 2 + number * 17)
            )
        given = {score["person"]: int(score["score"]) for score in scores}
        values = [(given[person], person) for person in persons]
        for number, (value, person) in enumerate(values):
            hue = HUES[persons.index(person)]
            row = y - 2 + number * 17
            reach = round(span * value / 100, 1)
            bar = {"x": axis_left, "y": row - 5, "height": 10, "rx": 5}
            out.append(tag("rect", class_="track", width=span, **bar))
            named = tag("title", f"{e(names[person])}: {value}")
            out.append(tag("rect", named, class_="score", width=reach, fill=hue, **bar))
            out.append(tag("text", str(value), class_="value", x=axis_left + reach + 8, y=row + 4))
        out.append(f'<text class="total" x="{width - 20}" y="{y + 20}">{total}</text>')
        titles.append(
            f"{place}: "
            + ", ".join(f"{names[person]} {value}" for value, person in values)
            + f", {total} in all"
        )
    title = "; ".join(titles) + "."
    out = svg("ranking-figure", width, 46 + height * len(plans), title, "ranking-title") + out
    out.append("</svg>")
    return "\n".join(out)


FIGURES = {"day": day, "said": gallery, "answers": answers, "ranking": ranking}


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
