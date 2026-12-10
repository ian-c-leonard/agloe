"""The pages of agloe.ai, under ``pages/``, agree with the documents and the examples.

A page marks what it takes from elsewhere with the path of its source:

- ``data-from``: a passage from a document must be in that document, word for word, and an
  example must be shown whole.
- ``data-lines-from``: the words are whole lines of that file, one after another.

The pages share one style sheet, ``pages/site.css``. Every link of a page and of the style sheet
must lead somewhere.

One page is not in the repository: ``tools/build_site_examples.py`` writes the page of examples
from the examples section of ``spec/rules.md`` when the site is published. The tests run that
script and read what it writes as one more page of the site. It must show every example FILE
with its report.

The page for trying a trip draws the first story as a day that a reader can change. It draws the
day from a FILE, and it carries each version of the story whole: its FILE, and the report the
example expects, in words and as data. When a reader changes the trip, the page runs the
reference checker in the reader's browser, through ``pages/checker.py``. That program must give
the examples their expected reports where the solver is missing, as it is in a browser.

``pages/trip-file.js`` is the page's own code for reading and changing a FILE. Node runs it here,
through ``website_gestures.mjs``: each change a reader can make must write a FILE that the format
accepts, and the page must be able to read the report on it.

The home page has figures that ``tools/build_site_figures.py`` draws from FILEs and the reports
on them. The script must draw each one as it stands. The SCOREs of the ranking figure must be
the ones the vocabulary defines.
"""

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from functools import cache
from html.parser import HTMLParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pytest

from agloe import answers
from agloe import report as reports_in
from agloe.file import FileError, load, parse, read
from agloe.reference import Constraint
from tests.stories import made

ROOT = Path(__file__).parent.parent
PAGES = ROOT / "pages"
SITE = "https://agloe.ai/"
REPOSITORY = "https://github.com/ian-c-leonard/agloe"
STORY = "examples/flight-home"

# Elements that have no end tag.
VOID = {"br", "hr", "img", "input", "link", "meta"}
MARKS = {"data-from": "passage", "data-lines-from": "lines"}


class Page(HTMLParser):
    """Reads a page into its marked passages, its links, its ids and its style sheets."""

    def __init__(self) -> None:
        super().__init__()
        self.passages: list[tuple[str, str, str]] = []
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.text: list[str] = []
        self.sheets: list[str] = []
        self.open: list[tuple[str, str | None, str | None, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        named = dict(attrs)
        self.links += [value for name in ("href", "src") if (value := named.get(name))]
        if tag == "link" and named.get("rel") == "stylesheet" and (sheet := named.get("href")):
            self.sheets.append(sheet)
        if (content := named.get("content")) and content.startswith(SITE):
            self.links.append(content)
        if identity := named.get("id"):
            self.ids.add(identity)
        if tag in VOID:
            return
        marked = [(kind, named[name]) for name, kind in MARKS.items() if named.get(name)]
        assert len(marked) <= 1, f"<{tag}> names two sources"
        kind, source = marked[0] if marked else (None, None)
        self.open.append((tag, kind, source, []))

    def handle_endtag(self, tag: str) -> None:
        opened, kind, source, parts = self.open.pop()
        assert opened == tag, f"<{opened}> is closed by </{tag}>"
        if kind is not None and source is not None:
            self.passages.append((kind, source, "".join(parts)))

    def handle_data(self, data: str) -> None:
        inside = self.open[-1][0] if self.open else ""
        if inside == "style":
            self.links += re.findall(r'url\("([^"]+)"\)', data)
            return
        if inside == "script":
            return
        self.text.append(data)
        for _, kind, _, parts in self.open:
            if kind is not None:
                parts.append(data)


def read_page(name: str, written: str) -> Page:
    page = Page()
    page.feed(written)
    page.close()
    assert page.open == [], f"{name} ends with an element still open"
    return page


EXAMPLES_TOOL = ROOT / "tools" / "build_site_examples.py"
FIGURES_TOOL = ROOT / "tools" / "build_site_figures.py"


def built_examples() -> str:
    """The page of examples as the script writes it now."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "index.html"
        subprocess.run(
            [sys.executable, str(EXAMPLES_TOOL), "--out", str(out)], check=True, capture_output=True
        )
        return out.read_text()


# The words of every page of the site, by its path under pages/. What the site needs from
# elsewhere is no page. The page of examples is written when the site is published, so a copy
# that may lie in pages/ is left out, and the page is written afresh here.
SITE_TEXT = {
    path.relative_to(PAGES).as_posix(): path.read_text()
    for path in sorted(PAGES.rglob("*.html"))
    if not {"vendor", "examples"} & set(path.parts)
} | {"examples/index.html": built_examples()}
SITE_PAGES = {name: read_page(name, written) for name, written in SITE_TEXT.items()}
# The page with the trip that a reader can change.
TRIP = "check-a-trip/index.html"
PAGE = SITE_PAGES[TRIP]
# The home page.
HOME = SITE_TEXT["index.html"]
# The FILE that the figures of the home page are drawn from.
THREE = "pages/files/three-travelers.json"
PASSAGES = [
    (name, kind, source, text)
    for name, page in SITE_PAGES.items()
    for kind, source, text in page.passages
]


def words(text: str) -> str:
    """The text with every run of white space as one space."""
    return " ".join(text.split())


def plain(document: str) -> str:
    """The words of a Markdown document, without the marks that set them."""
    text = re.sub(r"^\s*(?:-|\d+\.|#+)\s+", "", document, flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return words(re.sub(r"[*`]", "", text))


def lines(text: str) -> list[str]:
    """The lines of a text, each without the white space around it."""
    return [line.strip() for line in text.strip("\n").split("\n")]


def test_the_page_takes_passages_from_documents_and_shows_examples() -> None:
    kinds = {(kind, Path(source).suffix) for kind, source, _ in PAGE.passages}
    assert {
        ("passage", ".md"),
        ("passage", ".json"),
        ("passage", ".txt"),
        ("lines", ".txt"),
    } <= kinds


@pytest.mark.parametrize(
    ("name", "kind", "source", "text"), PASSAGES, ids=lambda value: words(str(value))[:50]
)
def test_a_page_says_what_its_source_says(name: str, kind: str, source: str, text: str) -> None:
    assert (ROOT / source).is_file(), f"{name} names {source}"
    there = (ROOT / source).read_text()
    if kind == "lines":
        wanted, all_lines = lines(text), lines(there)
        runs = [all_lines[at : at + len(wanted)] for at in range(len(all_lines))]
        assert wanted in runs
    elif source.endswith(".md"):
        assert words(text) in plain(there)
    else:
        assert text.strip("\n") == there.strip("\n")


def test_each_report_stands_under_the_command_that_gives_it() -> None:
    reports = [
        (name, source)
        for name, kind, source, _ in PASSAGES
        if kind == "passage" and source.endswith(".expected.txt")
    ]
    assert reports
    for name, report in reports:
        file = report.replace(".expected.txt", ".json")
        assert f"uv run agloe check {file}" in words("".join(SITE_PAGES[name].text)), name


def test_every_example_a_page_names_exists() -> None:
    for name, page in SITE_PAGES.items():
        named = set(re.findall(r"examples/[\w/-]+\.json", "".join(page.text)))
        for file in named:
            assert (ROOT / file).is_file(), f"{name} names {file}"
    assert re.findall(r"examples/[\w/-]+\.json", "".join(PAGE.text))


def offered() -> list[str]:
    """The versions of the story that the page offers, in the order it offers them."""
    return re.findall(r'name="version" value="([\w-]+)"', (PAGES / TRIP).read_text())


def test_the_page_carries_each_version_of_the_story_whole() -> None:
    carried = {source for kind, source, _ in PAGE.passages if kind == "passage"}
    assert offered()
    for version in offered():
        for ending in (".json", ".expected.txt", ".expected.json"):
            assert f"{STORY}/{version}{ending}" in carried, f"{version}{ending}"


def checked_in_a_browser(files: list[str]) -> list[dict[str, Any]]:
    """What ``pages/checker.py`` says about each FILE where there is no solver, as in a browser."""
    program = (
        "import json, sys\n"
        "sys.modules['ortools'] = None\n"  # so that importing the solver fails
        f"exec(compile(open({str(PAGES / 'checker.py')!r}).read(), 'checker.py', 'exec'))\n"
        "print(json.dumps([json.loads(check(text)) for text in json.load(sys.stdin)]))\n"
    )
    ran = subprocess.run(
        [sys.executable, "-c", program],
        input=json.dumps(files),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(ran.stdout)


def test_the_page_checks_a_trip_as_the_examples_expect() -> None:
    versions = offered()
    found = checked_in_a_browser([(ROOT / STORY / f"{name}.json").read_text() for name in versions])
    for version, report in zip(versions, found, strict=True):
        words = (ROOT / STORY / f"{version}.expected.txt").read_text()
        data = json.loads((ROOT / STORY / f"{version}.expected.json").read_text())
        assert report["text"] == words, version
        assert report["json"] == data, version


def test_the_page_says_how_a_file_breaks_the_format() -> None:
    (report,) = checked_in_a_browser(['{"persons": 3}'])
    assert "/persons: 3 is not of type 'array'" in report["refused"]


def test_the_page_reads_the_text_of_a_file_as_the_command_does() -> None:
    """Text that the package's reader refuses is refused in the browser, in the same words."""
    texts = [
        '{"persons": [], "persons": []}',  # a member stated twice
        '{"persons": [',  # not JSON
        '{"persons": NaN}',  # not a JSON value
    ]
    for written, report in zip(texts, checked_in_a_browser(texts), strict=True):
        with pytest.raises(FileError) as refused:
            parse(written)
        assert report == {"refused": list(refused.value.problems)}, written


def test_each_thing_a_reader_can_add_gives_a_report() -> None:
    """Each addition is records for a FILE: added to the first version, alone and together."""
    additions: dict[str, dict[str, Any]] = json.loads(
        (PAGES / "trip" / "additions.json").read_text()
    )
    first: dict[str, list[Any]] = json.loads((ROOT / STORY / "works.json").read_text())
    buttons = set(re.findall(r'data-add="([\w-]+)"', (PAGES / TRIP).read_text()))
    assert buttons | {"complete"} == set(additions)

    def with_these(names: list[str]) -> str:
        file = {kind: list(records) for kind, records in first.items()}
        for name in names:
            for kind, records in additions[name].items():
                if kind != "label":
                    file[kind] += records
        return json.dumps(file)

    tried = [[name] for name in additions] + [[name for name in additions if name != "coffee"]]
    reports = checked_in_a_browser([with_these(names) for names in tried])
    for names, report in zip(tried, reports, strict=True):
        assert "refused" not in report, (names, report)
        assert report["answer"] in {"FEASIBLE", "INFEASIBLE", "UNDETERMINED"}, names


def page_code(
    mode: str, given: object, script: str = "website_gestures.mjs"
) -> list[dict[str, Any]]:
    """What a page's own code makes of this. Node runs it, through a script beside this file."""
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("the tests of the home page need Node")
        pytest.skip("needs Node")
    ran = subprocess.run(
        [node, str(Path(__file__).parent / script), mode],
        input=json.dumps(given),
        capture_output=True,
        text=True,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr
    return json.loads(ran.stdout)


@cache
def changed_trips() -> list[dict[str, Any]]:
    """Each version of the story after each change a reader can make to it: a name and a FILE."""
    stories = {name: json.loads((ROOT / STORY / f"{name}.json").read_text()) for name in offered()}
    additions = json.loads((PAGES / "trip" / "additions.json").read_text())
    return page_code("files", {"stories": stories, "additions": additions})


def test_each_change_a_reader_can_make_writes_a_file_in_the_format() -> None:
    changed = changed_trips()
    assert len(changed) > 100
    for trip in changed:
        load(trip["file"])


@cache
def reported_trips() -> list[dict[str, Any]]:
    """The trips with one change, each with the reference checker's report on it.

    Only these are checked, because the reference checker is slow on a busy day.
    """
    once = [trip for trip in changed_trips() if " with " not in trip["name"]]
    assert len(once) > 40
    for trip in once:
        file = load(trip["file"])
        found = answers.check(file)
        trip["report"] = {
            "text": reports_in.as_text(file, found),
            "json": reports_in.as_json(file, found),
        }
    return once


def test_the_page_can_read_the_report_on_a_changed_trip() -> None:
    """Each further change that the page would write from a report must be in the format too."""
    for further in page_code("draw", reported_trips()):
        load(further["file"])


def test_the_lines_under_the_day_leave_nothing_out() -> None:
    """Under the day the page puts the answer and every line that says what the answer turns on.

    An UNDETERMINED report says what the FILE would have to say: one condition, or several
    cases, and then what else has to be true for that to help. The page shows all of it. A report
    with a WARNING marks each step that may go wrong: the page shows each such step with what
    would go wrong at it.
    """
    # No change of the page's trip leaves several cases that ask only about what the FILE
    # lists, so the page is also given the report on a FILE of another story that does.
    file = read(Path("examples/a-ticket/depends-on-the-price.json"))
    found = answers.check(file)
    report: dict[str, Any] = {
        "text": reports_in.as_text(file, found),
        "json": reports_in.as_json(file, found),
    }
    # A new list: the trips are worked out once for every test that asks for them.
    another: dict[str, Any] = {"name": "a ticket: depends on the price", "report": report}
    trips: list[dict[str, Any]] = [*reported_trips(), another]
    shown = page_code("said", [{"name": trip["name"], "report": trip["report"]} for trip in trips])
    several = 0
    for trip, under in zip(trips, shown, strict=True):
        name = trip["name"]
        lines = trip["report"]["text"].split("\n")
        said = [line["words"] for line in under["said"]]
        assert said[0] == lines[0], name
        answer = trip["report"]["json"]["answer"]
        if answer == "UNDETERMINED":
            assert said[1:] == [line.strip() for line in lines[1:] if line.strip()], name
            several += "The trip works in any of these cases:" in said
        elif trip["report"]["json"].get("robust") is False:
            for at, line in enumerate(lines):
                if line.strip().startswith("!"):
                    step = next(before for before in reversed(lines[:at]) if "!" not in before[:6])
                    assert said.index(step.strip()) < said.index(line.strip()), name
        else:
            assert len(said) == 1, name
    assert several, "no report offered several cases"


def test_the_day_shows_what_the_report_says() -> None:
    """The day draws each other way that a report asks about, and how late people would be.

    Too late to arrive is counted from the time to be there. Still busy when something starts is
    counted from its start. The page tells the two apart by the name of the rule in the report.
    """
    trips = reported_trips()
    shown = {each["name"]: each for each in page_code("scene", trips)}
    rules = {Constraint.ARRIVAL.value, Constraint.PLACE.value}
    for trip in trips:
        found = trip["report"]["json"]
        day = shown[trip["name"]]
        asked = {
            (need["from"], need["to"])
            for enough in found.get("missing", [])
            for need in enough
            if need["what"] == "other ways" and need.get("from") and need.get("to")
        }
        assert {(way["from"], way["to"]) for way in day["ways"]} == asked, trip["name"]
        late = [worst for worst in found.get("at_worst", []) if worst.get("late")]
        assert all(worst["constraint"] in rules for worst in late), trip["name"]
        assert len(day["late"]) == len(late), trip["name"]
    # The train may take three hours, so it may land at 6:00 pm. People must be there by 4:15 pm,
    # and the flight leaves at 5:00 pm.
    bars = sorted(
        (bar["from"], bar["minutes"]) for bar in shown["works: late blue-line by 400"]["late"]
    )
    assert bars == [(16 * 60 + 15, 105), (17 * 60, 60)]
    # Coffee at O'Hare comes before the visit, so the report asks about ways there and back.
    there_and_back = shown["cannot-work: the ways are not all listed, and coffee is at 1:30 pm"]
    assert len(there_and_back["ways"]) == 2
    # The flight lands at 3:45 pm. Another way back to the visit is drawn from then, to its start.
    back = shown["works: the flight leaves at 1:15 pm, and the visit starts at 4:00 pm"]["ways"]
    assert [(way["leaves"], way["shown"]) for way in back] == [(15 * 60 + 45, 15)]
    # Lunch ends at 1:30 pm as coffee starts at O'Hare, and coffee ends at 2:00 pm as the visit
    # starts. Each other way is drawn in the gap that it has to fill.
    tight = shown["works: lunch, and coffee at 1:30 pm"]["ways"]
    assert {(way["from"], way["to"]): way["leaves"] for way in tight} == {
        ("art-institute", "ohare"): 13 * 60 + 30,
        ("ohare", "art-institute"): 14 * 60,
    }


def three_travelers() -> dict[str, Any]:
    """The FILE for three travelers, as JSON."""
    return json.loads((ROOT / THREE).read_text())


def score(document: dict[str, Any], plan: dict[str, list[str]]) -> dict[str, Fraction]:
    """Each PERSON's SCORE for a plan, as the vocabulary defines SCORE, and the total.

    A plan says who takes part in each OPTION. For every PERSON and every WANT they hold that
    is not at 0, the weight of the WANT for them times the share of it that counts: for a must
    or a like, the share that the plan delivers, the highest DEGREE OF SATISFACTION among their
    OPTIONs out of 10, and for a must-not or a dislike, the share it keeps clear of, 10 less
    that, out of 10. Nobody in the FILE has
    ranked their WANTs, so all of a PERSON's WANTs are tied, and the middle of the weights
    that agree with that gives each the same size. Each PERSON's sizes add up to 100.
    """
    delivered = {
        (fact["option"], fact["satisfies"]["want"]): fact["satisfies"]["degree"]
        for fact in document["facts"]
        if "satisfies" in fact
    }
    held: dict[str, list[tuple[str, int]]] = {person["id"]: [] for person in document["persons"]}
    for want in document["wants"]:
        for holder in want["holders"]:
            if holder["degree"]:
                held[holder["person"]].append((want["id"], 1 if holder["degree"] > 0 else -1))
    scores: dict[str, Fraction] = {}
    for person, wants in held.items():
        size = Fraction(100, len(wants)) if wants else Fraction(0)
        scores[person] = Fraction(0)
        for want, sign in wants:
            got = [
                delivered.get((option, want), 0)
                for option, persons in plan.items()
                if person in persons
            ]
            share = max(got, default=0) if sign > 0 else 10 - max(got, default=0)
            scores[person] += size * Fraction(share, 10)
    return scores | {"total": sum(scores.values(), Fraction(0))}


def test_the_figures_of_the_home_page_are_drawn_from_the_reports() -> None:
    """The script that draws the figures of the home page would draw each of them as it stands."""
    ran = subprocess.run(
        [sys.executable, str(FIGURES_TOOL), "--check"], capture_output=True, text=True, cwd=ROOT
    )
    assert ran.returncode == 0, "run tools/build_site_figures.py: " + ran.stderr


def test_the_ranked_plans_score_as_the_vocabulary_defines_score() -> None:
    """Each PERSON's SCORE in the plans of the ranking figure is the one the definition gives.

    The figure shows the plan that the OPTIMIZER shows first and the two ranked after it. Their
    SCOREs are worked out here from the FILE alone, and the figure says them in its title. The
    plan shown first is also a plan that the reference checker finds works.
    """
    document = three_travelers()
    ranked = json.loads(
        subprocess.run(
            [sys.executable, "-m", "agloe", "optimize", THREE, "--json"],
            capture_output=True,
            text=True,
            cwd=ROOT,
            check=True,
        ).stdout
    )
    first = ranked["first"]
    shown = {
        step["option"]: step["persons"]
        for step in ranked["report"]["itinerary"]
        if "option" in step
    }
    plans = [(shown, first["scores"], first["total"])] + [
        (
            {step["option"]: step["persons"] for step in plan["plan"]},
            plan["scores"],
            plan["total"],
        )
        for plan in first["next"]
    ]
    assert len(plans) == 3
    names = {person["id"]: person["name"] for person in document["persons"]}
    titles: list[str] = []
    for place, (plan, scores, total) in zip(("First", "Second", "Third"), plans, strict=True):
        worked = score(document, plan)
        assert {each["person"]: Fraction(each["score"]) for each in scores} == {
            person: points for person, points in worked.items() if person != "total"
        }
        assert Fraction(total) == worked["total"]
        given = {each["person"]: int(each["score"]) for each in scores}
        titles.append(
            f"{place}: "
            + ", ".join(f"{name} {given[person]}" for person, name in names.items())
            + f", {total} in all"
        )
    for number, title in enumerate(titles, start=1):
        assert f'<title id="ranked-{number}">{title}.</title>' in HOME
    locked = json.loads(json.dumps(document))
    locked["decisions"] = [
        made({"id": f"lock-{option}", "lock": option, "persons": persons}, persons[0])
        for option, persons in shown.items()
    ]
    with_locks = load(locked)
    assert answers.check(with_locks).answer.name == "FEASIBLE"


def test_what_people_say_on_the_home_page_is_in_the_files() -> None:
    """Each thing a traveler says on the home page is a record of a FILE, and theirs.

    Above the day, each line is a WANT of the FILE for three travelers that the PERSON holds as
    the page says. Under it, each line names a record of an example: a WANT that the PERSON
    holds, or a DECISION that the PERSON made. Each such example has its expected report.
    """
    document = three_travelers()
    holders = {
        (want["id"], holder["person"]): holder["degree"]
        for want in document["wants"]
        for holder in want["holders"]
    }
    voices = re.findall(r'<li data-want="([\w-]+)" data-person="(\w+)" data-degree="(-?\d+)"', HOME)
    assert len(voices) == 4
    for want, person, degree in voices:
        assert holders[want, person] == int(degree), (want, person)
    said = re.findall(
        r'<li data-file="(examples/[\w/-]+\.json)" data-record="([\w-]+)" data-by="(\w+)">',
        HOME,
    )
    assert len(said) == 12
    for name, record, person in said:
        trip = json.loads((ROOT / name).read_text())
        assert (ROOT / name.replace(".json", ".expected.json")).is_file()
        wants = {want["id"]: want for want in trip["wants"]}
        decisions = {decision["id"]: decision for decision in trip["decisions"]}
        if record in wants:
            assert person in {holder["person"] for holder in wants[record]["holders"]}, record
        else:
            assert decisions[record]["by"] == person, record


def test_the_three_answers_are_the_answers_of_the_examples() -> None:
    """The figure of answers shows three versions of the first story with their expected answers."""
    figures = re.findall(r'<li class="verdict (\w+)"', HOME)
    expected = [
        json.loads((ROOT / STORY / f"{version}.expected.json").read_text())["answer"].lower()
        for version in ("works", "cannot-work", "depends-on-the-cab")
    ]
    assert figures == expected == ["feasible", "infeasible", "undetermined"]


def test_the_pages_have_the_same_header_and_footer() -> None:
    """The header and the footer are written out in each page, and they must stay the same.

    They name their targets from the root of the site, so the text is the same on every page.
    """

    def part(name: str, start: str, end: str) -> str:
        page = SITE_TEXT[name]
        return page[page.rindex(start) : page.rindex(end) + len(end)]

    for start, end in (('<header class="top">', "</header>"), ("<footer>", "</footer>")):
        assert len({part(name, start, end) for name in SITE_PAGES}) == 1, start


def test_the_sitemap_lists_every_page_under_its_own_address() -> None:
    """The page for a wrong address is no page of the site, and it asks not to be listed."""
    listed = re.findall(r"<loc>([^<]+)</loc>", (PAGES / "sitemap.xml").read_text())
    pages = {name: SITE + name.removesuffix("index.html") for name in SITE_PAGES}
    assert '<meta name="robots" content="noindex">' in SITE_TEXT["404.html"]
    del pages["404.html"]
    assert sorted(listed) == sorted(pages.values())
    assert f"Sitemap: {SITE}sitemap.xml" in (PAGES / "robots.txt").read_text()
    for name, address in pages.items():
        assert f'<link rel="canonical" href="{address}">' in SITE_TEXT[name], name


def test_the_page_of_examples_shows_every_example_as_the_rules_page_tells_it() -> None:
    """Each FILE has one row: its name, what it says and the answer, in the words of the rules page.

    Under the row are the command, the whole expected report, and links to the FILE and to the
    report as JSON. The row has the class of the answer in the expected result, and the numbers
    beside the answers to pick out are the numbers of FILEs with each answer.

    Picking out one answer hides the other rows, except a row that a shown row starts from: "As
    above", or 'As "name"'. Such a row names the answers of every row that starts from it, directly
    or through other rows, and the quoted start of a row leads to the row it starts from.
    """
    page = SITE_TEXT["examples/index.html"]
    rules = (ROOT / "spec" / "rules.md").read_text().split("\n## Examples\n")[1]
    told = {
        file: (name, says, answer)
        for name, file, says, answer in re.findall(
            r"^\| \[([^\]]+)\]\(\.\./(examples/[\w/-]+\.json)\) \| (.+?) \| (.+?) \|$", rules, re.M
        )
    }
    files = sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "examples").rglob("*.json")
        if not path.name.endswith(".expected.json")
    )
    assert files and sorted(told) == files
    assert page.count('<li class="case ') == len(files)
    kinds = {"FEASIBLE": "feasible", "INFEASIBLE": "infeasible", "UNDETERMINED": "undetermined"}
    shown: dict[str, int] = dict.fromkeys(kinds, 0)

    answers = {
        name: json.loads((ROOT / name.replace(".json", ".expected.json")).read_text())["answer"]
        for name in told
    }
    # The row each row starts from: the row above it, or the row it names in its folder, looked
    # for first in its own table.
    tables = [
        re.findall(r"^\| \[[^\]]+\]\(\.\./(examples/[\w/-]+\.json)\)", table, re.M)
        for table in rules.split("\n\n")
        if table.startswith("| FILE |")
    ]
    starts: dict[str, str] = {}
    for table in tables:
        folder = table[0].split("/")[1]
        before = [n for t in tables[: tables.index(table)] for n in t if n.split("/")[1] == folder]
        for at, name in enumerate(table):
            named = re.match(r'As (?:(above)|"([^"]+)")', told[name][1])
            if named and named[1]:
                starts[name] = table[at - 1]
            elif named:
                found = [n for n in table if told[n][0] == named[2]] or [
                    n for n in before if told[n][0] == named[2]
                ]
                assert len(found) == 1, name
                starts[name] = found[0]

    def starting(name: str) -> set[str]:
        """The FILEs that start from this one, directly or through others."""
        direct = {other for other, start in starts.items() if start == name}
        return direct.union(*(starting(other) for other in direct))

    def read(part: str) -> str:
        """The words of a piece of the page, without its marks."""
        return words(html.unescape(re.sub(r"<[^>]+>", "", part)))

    # The FILEs of the tables of the OPTIMIZER have its report beside them, not the COMPILER's.
    optimized = {
        name
        for table in rules.split("\n\n")
        if table.startswith("| FILE | What it says | Answer and the plan shown first |\n")
        for name in re.findall(r"^\| \[[^\]]+\]\(\.\./(examples/[\w/-]+\.json)\)", table, re.M)
    }
    assert optimized
    for name in files:
        stem = name.removesuffix(".json")
        command = "optimize" if name in optimized else "check"
        result = f"{stem}.optimize.expected" if name in optimized else f"{stem}.expected"
        report = (ROOT / f"{result}.txt").read_text()
        answer = json.loads((ROOT / f"{stem}.expected.json").read_text())["answer"]
        mark = stem.removeprefix("examples/").replace("/", "-")
        assert page.count(f'id="{mark}"') == 1, name
        opened = re.search(
            rf'<li class="case {kinds[answer]}( warned)?" id="{mark}"( data-for="([a-z ]+)")?>',
            page,
        )
        assert opened is not None, name
        row = page[opened.start() : page.index("</li>", opened.start())]
        title, says, said = told[name]
        kept = '<span class="kept">A FILE below starts from it</span>' if opened[3] else ""
        assert f"<h4>{html.escape(title)}{kept}</h4>" in row, name
        assert set((opened[3] or "").split()) == {
            kinds[answers[other]] for other in starting(name)
        }, name
        if name in starts:
            to = starts[name].removesuffix(".json").removeprefix("examples/").replace("/", "-")
            assert re.search(rf'<p class="case-says">As <a href="#{to}">', row), name
        cells = re.findall(r'<p class="case-(?:says|answer)">(.*?)</p>', row, re.S)
        assert [read(cell) for cell in cells] == [plain(says), plain(said)], name
        assert plain(said).startswith(answer), name
        assert f"uv run agloe {command} {name}</p>" in row, name
        assert f'<pre tabindex="0">{html.escape(report, quote=False)}</pre>' in row, name
        assert f'<a href="{REPOSITORY}/blob/main/{name}">FILE</a>' in row, name
        assert f'<a href="{REPOSITORY}/blob/main/{result}.json">JSON report</a>' in row, name
        shown[answer] += 1
    for answer, count in shown.items():
        assert f'value="{kinds[answer]}"><span>{answer} <b>{count}</b></span>' in page, answer
    assert f'value="all" checked><span>All <b>{len(files)}</b></span>' in page


def test_the_script_for_the_page_of_examples_refuses_a_section_it_cannot_read() -> None:
    spec = spec_from_file_location("build_site_examples", EXAMPLES_TOOL)
    assert spec is not None and spec.loader is not None
    tool = module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    rules = (ROOT / "spec" / "rules.md").read_text()
    assert tool.stories(rules)
    row = "| [works](../examples/flight-home/works.json) | They leave the museum at 3:00 pm. |"
    assert rules.count(row) == 1
    for broken in (
        # No section, a row with no FILE, a table with other columns, a FILE that is not there.
        rules.replace("\n## Examples\n", "\n## Stories\n"),
        rules.replace(row, "| works | They leave the museum at 3:00 pm. |"),
        rules.replace("| FILE | What it says | Answer |", "| FILE | Answer |", 1),
        rules.replace(row, row.replace("works.json", "missing.json")),
        # A fourth cell, an answer that is not the expected one, and a FILE listed twice.
        rules.replace(row, row + " One more cell. |"),
        rules.replace(row + " FEASIBLE.", row + " INFEASIBLE."),
        rules.replace(row, row + " FEASIBLE. |\n" + row),
        # The first row of a table starts from the row above it, or from a row that is not there.
        rules.replace(row, row.replace("They leave the museum at 3:00 pm.", "As above.")),
        rules.replace(row, row.replace("They leave the museum at 3:00 pm.", 'As "nowhere".')),
        # A table of the OPTIMIZER with a FILE that has no report of it beside it, and a table
        # of the COMPILER with one that has.
        rules.replace(
            "| FILE | What it says | Answer |",
            "| FILE | What it says | Answer and the plan shown first |",
            1,
        ),
        rules.replace(
            "| FILE | What it says | Answer and the plan shown first |",
            "| FILE | What it says | Answer |",
        ),
    ):
        assert broken != rules
        with pytest.raises(SystemExit, match="cannot be read"):
            tool.page(broken, (PAGES / "index.html").read_text())
    # A pipe inside a cell is written with a backslash, and the page shows the pipe alone.
    piped = tool.stories(rules.replace(row, row.replace("3:00 pm.", "3:00 pm \\| sharp.")))
    assert piped["flight-home"][0].cases[0].says == "They leave the museum at 3:00 pm | sharp."


def test_the_page_for_a_wrong_address_names_everything_from_the_root() -> None:
    """A wrong address can be any number of folders deep, so nothing on its page is relative."""
    page = SITE_PAGES["404.html"]
    assert page.links
    for link in [*page.links, *page.sheets]:
        assert link.startswith(("/", "#", "https://")), link


def target_of(folder: Path, link: str) -> Path:
    """The file or folder of the site that a link leads to, read from this folder."""
    if link.startswith(SITE):
        return (PAGES / link.removeprefix(SITE)).resolve()
    if link.startswith("/"):
        return (PAGES / link.lstrip("/")).resolve()
    return (folder / link).resolve()


def links_of(name: str) -> list[tuple[Path, str]]:
    """Each link of a page and of its style sheets, with the folder it is read from."""
    folder = (PAGES / name).parent
    found = [(folder, link) for link in SITE_PAGES[name].links]
    for sheet in SITE_PAGES[name].sheets:
        styles = target_of(folder, sheet)
        found += [
            (styles.parent, link) for link in re.findall(r'url\("([^"]+)"\)', styles.read_text())
        ]
    return found


def headings_of(document: Path) -> set[str]:
    """The headings of a document, each as GitHub names it in a link."""
    return {
        re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+ (.+)$", document.read_text(), flags=re.MULTILINE)
    }


@pytest.mark.parametrize("name", SITE_PAGES)
def test_every_link_leads_somewhere(name: str) -> None:
    page = SITE_PAGES[name]
    for folder, link in links_of(name):
        if link.startswith("#"):
            assert link[1:] in page.ids, link
            continue
        if link.startswith("data:"):
            continue
        for start in (f"{REPOSITORY}/blob/main/", f"{REPOSITORY}/tree/main/"):
            if link.startswith(start):
                path, _, mark = link.removeprefix(start).partition("#")
                assert (ROOT / path).exists(), link
                if mark:
                    assert mark in headings_of(ROOT / path), link
                break
        else:
            if "://" in link and not link.startswith(SITE):
                continue
            # A link inside the site: to a file, or to a folder that holds a page.
            path, _, mark = link.partition("#")
            target = target_of(folder, path)
            assert PAGES.resolve() in (target, *target.parents), f"{link} leaves the site"
            # A page of the site, by its own name or by the folder it is the page of.
            there = target.relative_to(PAGES.resolve()).as_posix()
            pages = [
                each
                for each in (there, f"{there}/index.html".removeprefix("./"))
                if each in SITE_PAGES
            ]
            assert pages or target.is_file(), link
            if mark:
                assert mark in SITE_PAGES[pages[0]].ids, link


def test_the_pages_share_one_style_sheet() -> None:
    for name, page in SITE_PAGES.items():
        sheets = {target_of((PAGES / name).parent, sheet) for sheet in page.sheets}
        assert sheets == {(PAGES / "site.css").resolve()}, name


def test_the_ranking_heading_counts_what_the_figure_counts() -> None:
    """The heading over the ranking names as many ways to choose as the figure under it draws."""
    [said] = re.findall(r"<h2>([\d,]+) ways to split up Saturday", HOME)
    [drawn] = re.findall(r'<title id="search-title">([\d,]+) ways to choose', HOME)
    assert said == drawn
