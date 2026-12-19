"""What the page shows of every OPTION of a FILE.

The view sends each OPTION with what the FILE says of it. ``src/agloe/view/static/options.js``
puts that in words, as the report words it, and says plainly what the FILE does not say. It
says who takes part in an OPTION in the plan of the report, and marks what the report names.
It has no page in it, so Node runs it here, through ``view_part.mjs``.

Nothing in it judges a TRIP. An OPTION that no LOCK names and no plan uses is shown like any
other: it is in the FILE.
"""

import json
from pathlib import Path
from typing import Any

from agloe.answers import Answer, Report
from agloe.file import read
from agloe.reference import Step
from agloe.view.trip import shown as shown_first
from tests.stories import EXAMPLES, FOUND, lock, moves, seconds, starts_at, stays, trip, undoes
from tests.test_view_calendar import drawn, in_words, parts, sent_for, with_its_report

STORY = EXAMPLES / "flight-home"
FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)
SAYS = "Every OPTION of the FILE, with what the FILE says of it."
CHICAGO = " Times are on the clocks of America/Chicago."
UNSAID = "The FILE does not say how early people must be there."
RED = " A red edge marks what the report names among what rules out every plan."
YELLOW = " A yellow edge marks what the report names in what the FILE does not say."

type Trip = dict[str, Any]
type Options = dict[str, Any]


def all_options(
    trips: list[Trip | None],
    reports: list[dict[str, Any] | None] | None = None,
    texts: list[str | None] | None = None,
) -> list[Options]:
    """What the page shows of the OPTIONs of each TRIP, by the page's own code."""
    return parts("options", trips, reports, texts)


def options_of(path: Path) -> Options:
    """What the page shows of the OPTIONs of an example, with the report on it."""
    sent, found, text = in_words(path)
    return all_options([sent], [found], [text])[0]


def test_an_option_says_what_the_file_says_of_it() -> None:
    """A visit, a train, a flight and a cab. The trip depends on how long the cab takes."""
    shown = options_of(STORY / "depends-on-the-cab.json")
    # A row shows a time, so the part says whose clocks show it.
    assert shown["says"] == SAYS + CHICAGO + YELLOW
    assert (shown["clash"], shown["asked"]) == (False, True)
    visit, train, flight, cab = shown["options"]
    assert visit == {
        "id": "museum-visit",
        "name": "Museum visit",
        "where": "the Art Institute",
        "when": "Starts at 2:30 pm on Saturday 15 May 2027.",
        "takes": "Takes 1 h.",
        # The FILE does not say how early to be at the museum, and the page says that.
        "arrive": UNSAID,
        # A FACT says that people need a right to the visit.
        "right": "People need a right to take part.",
        "lock": "Alex and Sam are each named by a LOCK.",
        # Each LOCK for it that holds, by its id: a person can take one back.
        "locks": [{"id": "lock-visit", "says": "LOCK lock-visit names Alex and Sam."}],
        # No LOCK for it is undone.
        "undone": [],
        # The report shows no plan, so the page says nothing of one.
        "plan": None,
        "step": 0,
        "records": [
            "visit-time",
            "visit-length",
            "visit-needs-a-ticket",
            "museum-tickets",
            "lock-visit",
        ],
        "clash": [],
        "finds": None,
        "cases": [],
        "asks": [],
    }
    # The train goes from one PLACE to another, and no LOCK names it: the calendar has no step.
    assert (train["where"], train["when"], train["lock"], train["step"]) == (
        "the Art Institute to O'Hare",
        "Can start at any time.",
        "No LOCK names it.",
        None,
    )
    assert (flight["takes"], flight["arrive"]) == (
        "Takes 2 h 30 min.",
        "People must be there 45 min before it starts.",
    )
    # The FILE does not say how long the cab takes, and the report names the cab.
    assert (cab["name"], cab["when"], cab["takes"], cab["arrive"]) == (
        "Cab to O'Hare",
        "Can start at any time.",
        "The FILE does not say how long it takes.",
        UNSAID,
    )
    assert cab["cases"] == [0]
    assert cab["asks"] == ["The trip works if Cab to O'Hare takes 45 min or less."]
    assert all(option["cases"] == [] for option in (visit, train, flight))
    # A FACT says of the train, and another of the cab, that nobody needs a right to it.
    assert (train["right"], cab["right"]) == ("Nobody needs a right to take part.",) * 2


def test_an_option_says_who_takes_part_in_it_in_the_plan() -> None:
    """Alex and Sam take the train to the flight, and no LOCK names the train."""
    shown = options_of(STORY / "works.json")
    assert shown["says"] == SAYS + CHICAGO
    said = {option["name"]: option for option in shown["options"]}
    assert said["Museum visit"]["plan"] == "In the plan: Alex and Sam take part."
    train = said["Blue Line to O'Hare"]
    assert (train["plan"], train["lock"]) == (
        "In the plan: Alex and Sam take part.",
        "No LOCK names it.",
    )
    assert train["step"] is not None
    assert said["Flight home"]["arrive"] == (
        "People must be there 45 min before it starts. "
        "For this plan, be at O'Hare by 4:15 pm on Saturday 15 May 2027."
    )
    # Alex must have deep-dish pizza, and the plan has no use for dinner at the tavern.
    shown = options_of(EXAMPLES / "a-must" / "works.json")
    said = {option["name"]: option for option in shown["options"]}
    tavern = said["Dinner at the tavern"]
    assert (tavern["plan"], tavern["step"]) == ("Not in the plan.", None)
    assert said["Dinner at the deep-dish place"]["plan"] == "In the plan: Alex takes part."


def test_a_person_called_nobody_is_told_from_nobody() -> None:
    """One PERSON of the TRIP is called nobody, and a LOCK names them for the visit. A van of
    the plan has nobody of the TRIP in it. The page writes the name in quotation marks, so
    that the two read differently."""
    file = trip(
        ["nobody", "alex"],
        ["hall", "port"],
        [stays("visit", "hall"), stays("lunch", "hall"), moves("van", "hall", "port")],
        [starts_at("visit", 10)],
        [lock("visit", "nobody")],
    )
    plan = (
        Step("visit", "hall", "hall", ("nobody",), seconds(10), seconds(11)),
        Step("lunch", "hall", "hall", ("nobody", "alex"), seconds(12), seconds(13)),
        Step("van", "hall", "port", (), seconds(14), seconds(15, 30)),
    )
    sent = sent_for(file, Report(Answer.FEASIBLE, itinerary=plan))
    (shown,) = all_options([sent])
    said = {option["name"]: (option["plan"], option["lock"]) for option in shown["options"]}
    assert said == {
        "visit": ('In the plan: "nobody" takes part.', '"nobody" is named by a LOCK.'),
        "lunch": ('In the plan: "nobody" and alex take part.', "No LOCK names it."),
        "van": ("In the plan, with nobody of the TRIP in it.", "No LOCK names it."),
    }


def test_an_option_says_which_lock_for_it_is_undone_and_why() -> None:
    """The visit is sold out. A DECISION undoes the LOCK for Alex and Sam, and Alex goes alone."""
    shown = options_of(EXAMPLES / "a-ticket" / "sam-skips-the-visit.json")
    visit, talk, lunch = shown["options"]
    assert visit["lock"] == "Alex is named by a LOCK."
    # The reason is what a person wrote. It is in quotation marks, as the report writes it.
    assert visit["undone"] == [
        "A LOCK that named Alex and Sam is undone."
        ' Why: "The 10:00 am visit is sold out, so Sam skips it."'
    ]
    assert (talk["undone"], lunch["undone"]) == ([], [])
    # A cap that is undone is no LOCK: the OPTIONs say nothing of it.
    shown = options_of(EXAMPLES / "a-ticket" / "the-cap-is-raised.json")
    assert [option["undone"] for option in shown["options"]] == [[], [], []]


def test_each_lock_that_holds_for_an_option_is_there_by_its_id() -> None:
    """Sam skips the visit: one LOCK for the visit holds, and it names Alex."""
    shown = options_of(EXAMPLES / "a-ticket" / "sam-skips-the-visit.json")
    visit, talk, lunch = shown["options"]
    # Each says its id: two LOCKs for one OPTION can name the same PERSONs.
    assert visit["locks"] == [
        {"id": "lock-skydeck-for-alex", "says": "LOCK lock-skydeck-for-alex names Alex."}
    ]
    assert talk["locks"] == [
        {"id": "lock-gallery-talk", "says": "LOCK lock-gallery-talk names Jo."}
    ]
    assert lunch["locks"] == [
        {"id": "lock-lunch", "says": "LOCK lock-lunch names Alex, Sam and Jo."}
    ]
    # Two LOCKs for one OPTION are two, in the FILE's order, and one PERSON is called nobody.
    file = trip(
        ["nobody", "alex"],
        ["hall"],
        [stays("visit", "hall")],
        [starts_at("visit", 10)],
        [lock("visit", "alex"), {"id": "both", "lock": "visit", "persons": ["alex", "nobody"]}],
    )
    (shown,) = all_options([sent_for(file, Report(Answer.UNDETERMINED))])
    assert shown["options"][0]["locks"] == [
        {"id": "lock-visit", "says": "LOCK lock-visit names alex."},
        {"id": "both", "says": 'LOCK both names "nobody" and alex.'},
    ]


SEVEN_IS_GONE = EXAMPLES / "the-first-table-still-free" / "seven-is-gone.json"


def test_a_lock_that_lists_options_is_beside_each_of_them() -> None:
    """Alex and Sam take the first table still free of three. The one at 7 pm is gone, and the
    report says that the LOCK takes the one at 9 pm."""
    shown = options_of(SEVEN_IS_GONE)
    early, late, sunday = shown["options"]
    listed = (
        "LOCK lock-dinner names Alex and Sam for the first of Dinner at 7 pm on Saturday, Dinner"
        " at 9 pm on Saturday and Dinner at 7 pm on Sunday that is still possible"
    )
    assert early["locks"] == [
        {
            "id": "lock-dinner",
            "says": f"{listed}, and the report says that is Dinner at 9 pm on Saturday.",
        }
    ]
    assert late["locks"] == [
        {"id": "lock-dinner", "says": f"{listed}, and the report says that is this one."}
    ]
    assert sunday["locks"] == early["locks"]
    # It names Alex and Sam for the one it takes, and for no other.
    assert late["lock"] == "Alex and Sam are each named by a LOCK."
    assert (early["lock"], sunday["lock"]) == ("No LOCK names it.", "No LOCK names it.")
    # With no report yet, nothing says which one it takes.
    (before,) = all_options([shown_first(read(SEVEN_IS_GONE))])
    assert before["options"][1]["locks"] == [{"id": "lock-dinner", "says": f"{listed}."}]


def test_each_lock_that_is_undone_has_a_sentence_of_its_own() -> None:
    """Two LOCKs for the visit are undone, and no LOCK names anybody for it. One PERSON is
    called nobody, and one reason holds a quotation mark."""
    file = trip(
        ["nobody", "alex"],
        ["hall"],
        [stays("visit", "hall"), stays("lunch", "hall")],
        [starts_at("visit", 10)],
        [
            {"id": "both", "lock": "visit", "persons": ["alex", "nobody"]},
            {"id": "one", "lock": "visit", "persons": ["alex"]},
            undoes("one", "A slip.", "no-one"),
            undoes("both", 'Alex said "no".', "no-both"),
            lock("lunch", "alex"),
        ],
    )
    sent = sent_for(file, Report(Answer.UNDETERMINED))
    (shown,) = all_options([sent])
    visit, lunch = shown["options"]
    assert (visit["lock"], visit["locks"]) == ("No LOCK names it.", [])
    assert lunch["locks"] == [{"id": "lock-lunch", "says": "LOCK lock-lunch names alex."}]
    # In the order of the DECISIONs that undo, each PERSON by the name that the page shows.
    assert visit["undone"] == [
        'A LOCK that named alex is undone. Why: "A slip."',
        'A LOCK that named "nobody" and alex is undone. Why: "Alex said \\"no\\"."',
    ]
    assert (lunch["lock"], lunch["undone"]) == ("alex is named by a LOCK.", [])
    # A name that the view sends bare is told from nobody here too.
    sent["persons"][0]["name"] = "nobody"
    (shown,) = all_options([sent])
    assert shown["options"][0]["undone"][1].startswith('A LOCK that named "nobody" and alex is')
    # A TRIP that states no reason says none.
    sent["undone"][0]["why"] = None
    (shown,) = all_options([sent])
    assert shown["options"][0]["undone"][0] == "A LOCK that named alex is undone."


CHOSEN = {"contingent": False, "controllable": True}  # a length that the planners choose


def test_an_option_has_the_words_for_each_kind_of_start_and_length() -> None:
    sent = drawn(STORY / "works.json")
    first = sent["options"][0]
    kinds: list[tuple[dict[str, Any], str, str, str]] = [
        (
            {
                "length": {
                    "shortest": 1200,
                    "longest": 2700,
                    "contingent": True,
                    "controllable": False,
                },
                "margin": 0,
            },
            first["start"] and "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes between 20 min and 45 min.",
            "Nobody has to be there before it starts.",
        ),
        (
            {"start": None, "any_time": False, "length": None, "margin": None},
            "The FILE does not say when it starts.",
            "The FILE does not say how long it takes.",
            UNSAID,
        ),
        (
            {
                "length": {"shortest": 0, "longest": 0, "contingent": False, "controllable": False},
                "margin": 3661,
            },
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes no time.",
            "People must be there 1 h 1 min 1 s before it starts.",
        ),
        (
            # A range that the world decides in, whose two ends are the same.
            {
                "length": {
                    "shortest": 3600,
                    "longest": 3600,
                    "contingent": True,
                    "controllable": False,
                }
            },
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes between 1 h and 1 h.",
            UNSAID,
        ),
        (
            # A range that the planners choose in, with both ends, or with one of them.
            {"length": {"shortest": 5400, "longest": 10800, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes between 1 h 30 min and 3 h, as the planners choose.",
            UNSAID,
        ),
        (
            {"length": {"shortest": 5400, "longest": None, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes 1 h 30 min or longer, as the planners choose.",
            UNSAID,
        ),
        (
            {"length": {"shortest": 0, "longest": 10800, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes 3 h or less, as the planners choose.",
            UNSAID,
        ),
        (
            {"length": {"shortest": 0, "longest": None, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes as long as the planners choose.",
            UNSAID,
        ),
        (
            # Nothing is less than no time.
            {"length": {"shortest": 0, "longest": 0, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes no time, as the planners choose.",
            UNSAID,
        ),
        (
            {"length": {"shortest": 3600, "longest": 3600, **CHOSEN}},
            "Starts at 2:00 pm on Saturday 15 May 2027.",
            "Takes between 1 h and 1 h, as the planners choose.",
            UNSAID,
        ),
        (
            # A time that Chicago's clocks show twice comes with its offset from UTC.
            {"start": {"at": "2027-11-07T01:30:00", "offset": "UTC-5"}},
            "Starts at 1:30 am (UTC-5) on Sunday 7 November 2027.",
            "Takes 1 h.",
            UNSAID,
        ),
    ]
    trips: list[Trip | None] = []
    for change, _, _, _ in kinds:
        other = json.loads(json.dumps(sent))
        other["options"][0].update(change)
        trips.append(other)
    for (_, when, takes, arrive), shown in zip(kinds, all_options(trips), strict=True):
        option = shown["options"][0]
        assert (option["when"], option["takes"], option["arrive"]) == (when, takes, arrive)


def test_an_option_with_windows_says_them_as_the_report_does() -> None:
    """Each example about opening hours: the card has the report's words for the window."""
    folder = EXAMPLES / "opening-hours"
    said = 0
    for path in sorted(folder.glob("*.json")):
        if path.name.endswith(".expected.json"):
            continue
        sent, found, words = in_words(path)
        (shown,) = all_options([sent], [found], [words])
        museum = next(option for option in shown["options"] if option["id"] == "museum")
        sent_museum = next(option for option in sent["options"] if option["id"] == "museum")
        assert " Times are on the clocks of America/Chicago." in shown["says"]
        # Some of these FILEs state when the visit ends, and no window.
        if not sent_museum["windows"]:
            continue
        assert (sent_museum["start"], sent_museum["any_time"]) == (None, False)
        # A fixed end comes after the window, in a sentence of its own.
        when = museum["when"].split(" Ends at ")[0]
        assert (when == museum["when"]) is (sent_museum["end"] is None)
        # The report names the OPTION and goes on in the same words. A report that lists
        # no FACT has no such line.
        lines = [line.strip() for line in words.splitlines()]
        line = next((line for line in lines if line.startswith("museum-hours: ")), None)
        if line is None:
            continue
        assert when[0].lower() + when[1:-1] == line.removeprefix("museum-hours: Museum visit ")
        said += 1
    # The report of a trip that depends on something lists no FACT, so it has no such line.
    assert said >= 4


def test_an_option_says_when_something_about_it_can_first_be_known(tmp_path: Path) -> None:
    """Nobody knows yet how long the Skydeck visit takes. Its programme comes out on Friday
    at nine: nobody can know the length before that."""
    story = EXAMPLES / "a-ticket" / "the-length-comes-out-on-friday.json"
    said = {option["name"]: option for option in options_of(story)["options"]}
    skydeck = said["Skydeck visit"]
    assert skydeck["takes"] == (
        "The FILE does not say how long it takes."
        " How long it takes can first be known at 9:00 am on Friday 14 May 2027."
    )
    # The FILE says nothing of the kind about its start or about how early to be there.
    assert skydeck["when"] == "Starts at 10:00 am on Saturday 15 May 2027."
    assert skydeck["arrive"] == "The FILE does not say how early people must be there."
    assert said["Lunch in the park"]["takes"] == "Takes 1 h."
    # The other two kinds of that FACT, on a talk whose time nobody has stated.
    content = json.loads(story.read_text())
    content["facts"] = [fact for fact in content["facts"] if fact["id"] != "talk-time"]
    content["facts"] += [
        {
            "id": "talk-timetable",
            "option": "gallery-talk",
            "start_known_from": "2027-05-13T12:00:00-05:00[America/Chicago]",
            "at": FOUND,
        },
        {
            "id": "talk-doors",
            "option": "gallery-talk",
            "cutoff_known_from": "2027-05-14T18:30:00-05:00[America/Chicago]",
            "at": FOUND,
        },
    ]
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    talk = {option["name"]: option for option in options_of(path)["options"]}["Gallery talk"]
    assert talk["when"] == (
        "The FILE does not say when it starts."
        " When it starts can first be known at 12:00 pm on Thursday 13 May 2027."
    )
    assert talk["arrive"] == (
        "The FILE does not say how early people must be there."
        " How early people must be there can first be known at 6:30 pm on Friday 14 May 2027."
    )
    # Each of those FACTs is about the OPTION: the card is tied to it.
    assert {"talk-timetable", "talk-doors"} <= set(talk["records"])


def test_a_start_that_moves_with_another_option_is_worded_as_the_report_words_it() -> None:
    """The shuttle leaves 30 minutes after the boat tour ends, whenever the plan has the tour
    start. The card says so, as the report's line on that FACT does, and says what holds in a
    plan without the tour."""
    path = EXAMPLES / "the-shuttle-after-the-tour" / "works.json"
    _, _, words = in_words(path)
    said = {option["name"]: option for option in options_of(path)["options"]}
    shuttle = said["Hotel shuttle to O'Hare"]
    assert shuttle["when"] == (
        "Starts 30 min after Architecture boat tour ends, in each plan with Architecture"
        " boat tour. In any other, the FILE does not say when it starts."
    )
    assert ": Hotel shuttle to O'Hare starts 30 min after Architecture boat tour ends\n" in words
    assert "shuttle-time" in shuttle["records"]


def test_a_window_that_moves_with_another_option_is_worded_as_the_report_words_it() -> None:
    """The shuttle leaves between 15 minutes and an hour after the boat tour ends, whenever the
    plan has the tour start. The card says so, as the report's line on that FACT does."""
    path = EXAMPLES / "the-shuttle-after-the-tour" / "leaves-within-the-hour.json"
    _, _, words = in_words(path)
    said = {option["name"]: option for option in options_of(path)["options"]}
    window = (
        "starts no earlier than 15 min after Architecture boat tour ends and no later than 1 h"
        " after Architecture boat tour ends"
    )
    assert said["Hotel shuttle to O'Hare"]["when"] == f"S{window[1:]}."
    assert f": Hotel shuttle to O'Hare {window}\n" in words


def test_a_range_with_two_ends_that_are_the_same_is_worded_as_the_report_words_it(
    tmp_path: Path,
) -> None:
    """The FILE says that the world decides how long the visit takes: between 1 h and 1 h."""
    content = json.loads((STORY / "cannot-work.json").read_text())
    (length,) = [fact for fact in content["facts"] if fact["id"] == "visit-length"]
    del length["duration"]
    length["contingent_duration"] = {"shortest": "PT1H", "longest": "PT1H"}
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(content))
    sent, found, words = in_words(path)
    assert "visit-length" in found["conflict"]
    assert "visit-length: Museum visit takes between 1 h and 1 h" in words
    (shown,) = all_options([sent], [found], [words])
    assert shown["options"][0]["takes"] == "Takes between 1 h and 1 h."


def test_an_option_says_so_where_the_file_does_not_say_whether_people_need_a_right() -> None:
    sent = drawn(STORY / "works.json")
    sent["rights"] = [each for each in sent["rights"] if each["option"] != "museum-visit"]
    (shown,) = all_options([sent])
    visit, train, *_ = shown["options"]
    assert visit["right"] == "The FILE does not say whether people need a right to take part."
    assert train["right"] == "Nobody needs a right to take part."


def test_an_option_that_an_object_has_to_be_at_hand_for_is_marked() -> None:
    """The trip might work if another transfer puts the bags at hand for the flight."""
    sent, found, words = in_words(EXAMPLES / "the-bags" / "somebody-might.json")
    (need,) = found["missing"][0]
    assert [each["option"] for each in need["at_hand_for"]] == ["flight"]
    (shown,) = all_options([sent], [found], [words])
    asked = {option["id"]: option["cases"] for option in shown["options"]}
    assert asked["flight"] == [0]
    assert all(cases == [] for id, cases in asked.items() if id != "flight")
    said = {option["id"]: option["asks"] for option in shown["options"]}
    assert said["flight"] == [
        "The trip might work if another transfer puts the bags at hand for Flight home."
    ]


def test_the_options_name_the_time_zone_only_where_a_row_shows_a_time() -> None:
    sent = drawn(STORY / "works.json")
    assert any(option["start"] for option in sent["options"])
    for option in sent["options"]:
        option["start"] = None
    (shown,) = all_options([sent])
    assert shown["says"] == SAYS
    # A time at which something can first be known is a time that a row shows.
    sent["options"][0]["known_from"]["duration"] = {"at": "2027-05-14T09:00:00", "offset": None}
    (shown,) = all_options([sent])
    assert shown["says"] == SAYS + CHICAGO
    assert shown["options"][0]["takes"].endswith(
        " How long it takes can first be known at 9:00 am on Friday 14 May 2027."
    )


def test_the_options_mark_what_the_report_names_as_ruling_out_every_plan() -> None:
    sent, found = with_its_report(STORY / "cannot-work.json")
    (shown,) = all_options([sent], [found])
    assert shown["says"] == SAYS + CHICAGO + RED
    assert shown["clash"] is True
    named = set(found["conflict"])
    for option in shown["options"]:
        assert option["clash"] == [each for each in option["records"] if each in named]
        assert (option["finds"] is None) is (option["clash"] == [])
    assert any(option["clash"] for option in shown["options"])
    # Only what a report names is marked.
    odd: list[Any] = [None, {}, {**found, "answer": "FEASIBLE"}, {**found, "conflict": "x"}]
    for other in all_options([sent] * len(odd), odd):
        assert other["says"] == SAYS + CHICAGO
        assert all(option["clash"] == [] for option in other["options"])


def test_a_trip_with_no_option_shows_none() -> None:
    sent = drawn(STORY / "works.json")
    sent["options"], sent["steps"] = [], []
    assert (
        all_options([sent, None])
        == [{"says": "", "clash": False, "asked": False, "options": []}] * 2
    )


def test_every_example_shows_its_options_in_the_words_of_the_report() -> None:
    """Each OPTION of each FILE is shown, and a start or a length is worded as the report does."""
    asked = [in_words(path) for path in FILES]
    shown = all_options(
        [sent for sent, _, _ in asked],
        [found for _, found, _ in asked],
        [words for _, _, words in asked],
    )
    starts = lengths = margins = ends = 0
    for path, (sent, _, words), each in zip(FILES, asked, shown, strict=True):
        file = read(path)
        name = f"{path.parent.name}/{path.stem}"
        assert [option["id"] for option in each["options"]] == [
            option.id for option in file.options
        ], name
        for option in each["options"]:
            if option["step"] is not None:
                assert sent["steps"][option["step"]]["option"] == option["id"], name
            # Where the report has a line about this OPTION's start, its length or how early
            # to be there, the page says the same of it.
            called = option["name"]
            # A fixed end has a sentence of its own, after what the card says of the start.
            when, _, ended = option["when"].partition(" Ends at ")
            if f": {called} starts at " in words:
                starts += 1
                assert f": {called} s{when[1:-1]}" in words, name
            if f": {called} ends at " in words:
                ends += 1
                assert f": {called} ends at {ended.split('. ')[0].removesuffix('.')}" in words, name
            if f": {called} takes " in words and option["takes"].startswith("Takes"):
                lengths += 1
                assert f": {called} t{option['takes'][1:-1]}" in words, name
            early = option["arrive"].partition(" For this plan, ")[0]
            # A line about how early to be there, and no other line that counts a time from
            # the start of the OPTION.
            about = (": people must be at ", ": nobody has to be at ")
            said = [
                line
                for line in words.splitlines()
                if f" before {called} starts" in line and any(each in line for each in about)
            ]
            if early != UNSAID and said:
                margins += 1
                if early.startswith("People must be there "):
                    span = early[len("People must be there ") : -len(" before it starts.")]
                    assert f" {span} before {called} starts" in words, name
                else:
                    assert ": nobody has to be at " in words, name
    assert min(starts, lengths, margins) > 20
    # Two examples state a fixed end.
    assert ends >= 2
