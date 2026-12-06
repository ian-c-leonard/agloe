"""A DECISION that a person makes on the page, put into the text of a FILE.

``src/agloe/view/write.py`` takes the content of a FILE and what the page sends: a LOCK, or a
DECISION that undoes another. It gives the content with that one record more, at the end of the
FILE's DECISIONs, and the id that it gave the record. One piece of text goes in at one place:
every character that was in the FILE is still there. The reader that the COMPILER uses has to
accept the FILE before and after.

It then writes the new content into the FILE itself, where the FILE still holds what the
DECISION was made for. The file stays the same file.
"""

import json
import os
import socket
import stat
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, cast

import pytest

from agloe.file import Lock, instant, parse
from agloe.file import written as time_written
from agloe.view import write
from agloe.view.write import (
    NEITHER,
    NO_REASON,
    NOT_A_LINE,
    NOT_BACK,
    NOT_SURE,
    Changed,
    Damaged,
    Faulty,
    Refused,
    put_into,
    with_the_decision,
)
from tests.stories import EXAMPLES, FOUND

STORY = EXAMPLES / "a-ticket"
FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)
# A character that a page shows nothing for.
UNSEEN = chr(0x200B)

type Document = dict[str, Any]


def content_of(name: str) -> bytes:
    return (STORY / f"{name}.json").read_bytes()


def decisions_of(content: bytes) -> list[Document]:
    found: list[Document] = json.loads(content)["decisions"]
    return found


def a_file(decisions: str, ending: str = "\n") -> bytes:
    """A small FILE whose list of DECISIONs is written in this way."""
    lines = [
        "{",
        '  "persons": [{ "id": "alex", "name": "Alex" }, { "id": "sam", "name": "Sam" }],',
        '  "places": [{ "id": "museum", "name": "the museum" }],',
        '  "options": [{ "id": "visit", "name": "Visit", "place": "museum" }],',
        '  "ways": [],',
        '  "wants": [],',
        '  "facts": [',
        '    { "id": "visit-time", "option": "visit",'
        ' "starts_at": "2027-05-15T10:00:00-05:00[America/Chicago]",'
        f' "at": "{FOUND}" }},',
        '    { "id": "visit-is-free", "option": "visit", "needs_right": false,'
        f' "at": "{FOUND}" }}',
        "  ],",
        f'  "decisions": {decisions}',
        "}",
        "",
    ]
    return ending.join(lines).encode()


def the_piece(before: bytes, after: bytes) -> bytes:
    """What was put into a FILE: the new content is the old with this one piece more, at one
    place. Taking the piece out again gives the old content, byte for byte."""
    more = len(after) - len(before)
    assert more > 0
    at = next(
        (n for n, (old, new) in enumerate(zip(before, after, strict=False)) if old != new),
        len(before),
    )
    assert after[:at] + after[at + more :] == before
    return after[at : at + more]


# When the page's DECISIONs are made in these tests: the view writes the time of its clock.
NOW = "2027-05-10T12:00:00-05:00[America/Chicago]"
MADE = f'"by": "alex", "at": "{NOW}"'
LOCK: Document = {"lock": "visit", "persons": ["alex"]}
START = (
    '{"id": "trip-start", "trip_starts_at": "2027-05-15T09:00:00-05:00[America/Chicago]", '
    f"{MADE}}}"
)
ADDED = f'{{"id": "lock-visit", "lock": "visit", "persons": ["alex"], {MADE}}}'
BY: Document = {"by": "alex", "at": NOW}
ONE_LOCK = f'[{{ "id": "lock-a", "lock": "visit", "persons": ["sam"], {MADE} }}]'


def deciding(content: bytes, sent: object, by: str = "alex") -> tuple[bytes, str]:
    """What the view writes where the page sends this, made by ``by`` at ``NOW``."""
    given = {**cast("Document", sent), "by": by} if isinstance(sent, dict) else sent
    return with_the_decision(content, given, instant(NOW))


def test_a_lock_goes_to_the_end_of_the_decisions_and_nothing_else_changes() -> None:
    """Nobody has decided that Sam takes the visit. A person decides it on the page."""
    before = content_of("sam-skips-the-visit")
    after, given = deciding(before, {"lock": "lunch", "persons": ["sam"]}, by="sam")
    # The id is of the kind and of what the DECISION is about. This one is taken, so it counts on.
    assert "lock-lunch" in {each["id"] for each in decisions_of(before)}
    assert given == "lock-lunch-2"
    # It says who made it, and when: the time of the view's clock, as the FILE's reports
    # show times.
    added = (
        '    {"id": "lock-lunch-2", "lock": "lunch", "persons": ["sam"],'
        f' "by": "sam", "at": "{NOW}"}}'
    )
    # One line more, after the last DECISION, set in as that one is. Every other line is as it was.
    was, now = before.decode().split("\n"), after.decode().split("\n")
    at = now.index(added)
    assert now[:at] == [*was[: at - 1], was[at - 1] + ","]
    assert now[at + 1 :] == was[at:]
    assert the_piece(before, after) == f",\n{added}".encode()
    # The reader takes the new FILE, and it holds the LOCK.
    assert Lock("lock-lunch-2", "lunch", ("sam",)) in parse(after.decode()).locks


def test_a_decision_that_undoes_another_names_it_and_states_why() -> None:
    before = content_of("works")
    after, given = deciding(
        before, {"undoes": "lock-skydeck", "why": 'Sam said "no" — the café is closed.'}
    )
    assert given == "undo-lock-skydeck"
    assert decisions_of(after) == [
        *decisions_of(before),
        {
            "id": "undo-lock-skydeck",
            "undoes": "lock-skydeck",
            "why": 'Sam said "no" — the café is closed.',
            "by": "alex",
            "at": NOW,
        },
    ]
    # The reason is written as the person wrote it, in the letters of the FILE.
    assert "— the café is closed." in after.decode()
    (undone,) = parse(after.decode()).undone
    assert (undone.decision.id, undone.by.id) == ("lock-skydeck", "undo-lock-skydeck")


@pytest.mark.parametrize(
    ("decisions", "written"),
    [
        # An empty list on one line gets a line for the record, and closes on a line of its own.
        ("[]", f"[\n    {ADDED}\n  ]"),
        # Blanks between its brackets stay where they are.
        ("[ ]", f"[ \n    {ADDED}\n  ]"),
        ("[\t \t]", f"[\t \t\n    {ADDED}\n  ]"),
        # An empty list over two lines: the line that closes it stays as it is.
        ("[\n  ]", f"[\n    {ADDED}\n  ]"),
        ("[\n\n      ]", f"[\n    {ADDED}\n\n      ]"),
        # A list on one line stays on one line.
        (f"[{START}]", f"[{START}, {ADDED}]"),
        (f"[ {START} ]", f"[ {START}, {ADDED} ]"),
        # A record to a line: the new one is set in as the last one is, whatever sets it in.
        (
            f'[\n\t\t{{ "id": "lock-a", "lock": "visit", "persons": ["sam"], {MADE} }}\n\t]',
            f'[\n\t\t{{ "id": "lock-a", "lock": "visit", "persons": ["sam"], {MADE} }},\n\t\t'
            f"{ADDED}\n\t]",
        ),
        # A record over several lines, with blanks after it.
        (
            '[\n    {\n      "id": "lock-a",\n      "lock": "visit",\n      "persons": [\n'
            f'        "sam"\n      ],\n      {MADE}\n    }}  \n  ]',
            '[\n    {\n      "id": "lock-a",\n      "lock": "visit",\n      "persons": [\n'
            f'        "sam"\n      ],\n      {MADE}\n    }},\n'
            f"    {ADDED}  \n  ]",
        ),
    ],
    ids=[
        "empty",
        "empty with a space",
        "empty with tabs",
        "empty over two lines",
        "empty over three lines",
        "one line",
        "one line with spaces",
        "tabs",
        "spread out",
    ],
)
def test_the_new_record_is_written_as_the_list_is(decisions: str, written: str) -> None:
    before = a_file(decisions)
    after, given = deciding(before, LOCK)
    assert given == "lock-visit"
    assert after == a_file(written)
    # One piece went in, and it holds the record. Nothing that was there is gone.
    assert ADDED.encode() in the_piece(before, after)


@pytest.mark.parametrize("ending", ["\r\n", "\r"], ids=["CRLF", "CR"])
def test_the_line_endings_of_the_file_are_kept(ending: str) -> None:
    for decisions, written in (
        (f"[{ending}  ]", f"[{ending}    {ADDED}{ending}  ]"),
        ("[]", f"[{ending}    {ADDED}{ending}  ]"),
        (
            f"[{ending}    {START}{ending}  ]",
            f"[{ending}    {START},{ending}    {ADDED}{ending}  ]",
        ),
    ):
        before = a_file(decisions, ending=ending)
        after, _ = deciding(before, LOCK)
        assert after == a_file(written, ending=ending), decisions
        # No line ends in another way than the lines of the FILE do.
        assert after.count(b"\r") == after.count(ending.encode()), decisions
        assert after.count(b"\n") == (after.count(b"\r\n") if ending == "\r\n" else 0), decisions


def test_the_list_of_decisions_is_found_wherever_it_is_and_whatever_is_around_it() -> None:
    """The list is the first thing in the FILE, and texts before it hold its name and brackets.
    The FILE is all on one line, and stays so."""
    document = json.loads(a_file("[]"))
    tricky = {
        "decisions": [],
        "persons": [{"id": "alex", "name": 'The "decisions": [ of ] Alex \\'}],
        **{key: value for key, value in document.items() if key not in {"decisions", "persons"}},
    }
    before = json.dumps(tricky, ensure_ascii=False).encode()
    assert b"\n" not in before
    after, given = deciding(before, LOCK)
    assert given == "lock-visit"
    expected = {**tricky, "decisions": [{"id": "lock-visit", **LOCK, **BY}]}
    assert json.loads(after) == expected
    assert list(json.loads(after)) == list(tricky)
    # The record is all that went in, between the two brackets.
    assert the_piece(before, after) == ADDED.encode()
    assert after.startswith(b'{"decisions": [{"id": "lock-visit", ')
    assert b"\n" not in after
    # The name of the list can be written with a letter by its number, as JSON allows.
    spelled = before.replace(b'"decisions"', b'"decis\\u0069ons"')
    assert json.loads(spelled) == tricky
    after, given = deciding(spelled, LOCK)
    assert (given, json.loads(after)) == ("lock-visit", expected)
    assert the_piece(spelled, after) == ADDED.encode()
    # A line break after the last brace ends the FILE. It is one line all the same.
    ended, _ = deciding(before + b"\n", LOCK)
    assert ended == deciding(before, LOCK)[0] + b"\n"
    ended, _ = deciding(before + b"\r\n  ", LOCK)
    assert the_piece(before + b"\r\n  ", ended) == ADDED.encode()
    # A FILE on one line with a DECISION in it gets the next one on that line.
    again, given = deciding(after, {"lock": "visit", "persons": ["alex"]})
    assert given == "lock-visit-2"
    assert (
        the_piece(after, again)
        == f', {{"id": "lock-visit-2", "lock": "visit", "persons": ["alex"], {MADE}}}'.encode()
    )


def test_a_text_before_the_list_or_in_it_can_hold_what_json_is_made_of() -> None:
    """A name before the list of DECISIONs, and a reason in it, hold quotation marks,
    backslashes, brackets, braces and commas. The view reads past each text as one text."""
    odd = 'He said "no" ] } , [ { \\ and "decisions": ['
    document = json.loads(a_file("[]"))
    document["persons"][0]["name"] = odd
    document["decisions"] = [
        {"id": "lock-a", "lock": "visit", "persons": ["sam"], **BY},
        {"id": "no-lock-a", "undoes": "lock-a", "why": odd + '"', **BY},
    ]
    assert list(document).index("persons") < list(document).index("decisions")
    for before in (
        json.dumps(document, ensure_ascii=False).encode(),
        json.dumps(document, ensure_ascii=False, indent=2).encode() + b"\n",
    ):
        after, given = deciding(before, LOCK)
        assert given == "lock-visit"
        expected = {**document, "decisions": [*document["decisions"], {"id": given, **LOCK, **BY}]}
        assert json.loads(after) == expected
        # The record went in after the last DECISION, and nowhere else.
        piece = the_piece(before, after)
        assert piece.lstrip(b", \n") == ADDED.encode()
        assert after.index(piece) > after.index(b'"no-lock-a"')


def test_an_empty_list_on_a_line_set_in_by_a_tab_gets_a_tab_more() -> None:
    before = a_file("[]").replace(b"\n  ", b"\n\t")
    after, _ = deciding(before, LOCK)
    assert after == a_file(f"[\n\t\t{ADDED}\n\t]").replace(b"\n  ", b"\n\t")


def test_a_number_of_the_file_is_kept_as_it_is_written() -> None:
    """A FILE can write a whole number as 2.0 or 2e0. The view leaves it as it found it."""
    text = content_of("not-bought-yet").decode()
    assert text.count('"places": 2') == 1
    for number in ("2.0", "2e0", "2.000000000000000000000000000001e0"):
        before = text.replace('"places": 2', f'"places": {number}').encode()
        try:
            parse(before.decode())
        except Exception:  # the reader does not take this spelling of two: nothing to keep
            assert number.startswith("2.0000")
            continue
        after, _ = deciding(before, {"lock": "lunch", "persons": ["sam"]})
        assert f'"places": {number}'.encode() in after
        the_piece(before, after)
    # A number that no ordinary reader of numbers takes is read as it is written too.
    read = write._document  # pyright: ignore[reportPrivateUsage]
    assert read('{"a": 0e1000000000000000000, "b": 2, "c": 2.0}') == {
        "a": ("number", "0e1000000000000000000"),
        "b": ("number", "2"),
        "c": ("number", "2.0"),
    }


def test_an_id_is_given_that_nothing_in_the_file_has() -> None:
    """Ids are the FILE's own: a PERSON, a FACT or a DECISION can have the one that fits."""
    document = json.loads(a_file("[]"))
    document["persons"].append({"id": "lock-visit", "name": "Lo"})
    document["facts"].append(
        {"id": "lock-visit-2", "option": "visit", "duration": "PT1H", "at": FOUND}
    )
    document["decisions"].append({"id": "lock-visit-3", "lock": "visit", "persons": ["sam"], **BY})
    after, given = deciding(json.dumps(document).encode(), LOCK)
    assert given == "lock-visit-4"
    assert decisions_of(after)[-1] == {"id": "lock-visit-4", **LOCK, **BY}
    # One that undoes counts on in the same way.
    document["decisions"].append(
        {"id": "undo-lock-visit-3", "lock": "visit", "persons": ["alex"], **BY}
    )
    after, given = deciding(
        json.dumps(document).encode(), {"undoes": "lock-visit-3", "why": "A slip."}
    )
    assert given == "undo-lock-visit-3-2"


@pytest.mark.parametrize(
    "sent",
    [
        None,
        "lock-visit",
        [],
        {},
        ["lock", "visit"],
        # A LOCK with a part too few, a part too many, or a part of another kind.
        {"lock": "visit"},
        {"persons": ["alex"]},
        {"lock": "visit", "persons": ["alex"], "id": "mine"},
        {"lock": "visit", "persons": ["alex"], "why": "Because."},
        {"lock": 1, "persons": ["alex"]},
        {"lock": "visit", "persons": "alex"},
        {"lock": "visit", "persons": [1]},
        {"lock": "visit", "persons": [["alex"]]},
        # One that undoes, the same.
        {"undoes": "lock-a"},
        {"why": "Because."},
        {"undoes": "lock-a", "why": "Because.", "id": "mine"},
        {"undoes": 1, "why": "Because."},
        {"undoes": "lock-a", "why": None},
        {"undoes": "lock-a", "why": ["Because."]},
        # Both at once.
        {"lock": "visit", "persons": ["alex"], "undoes": "lock-a"},
        # A DECISION of another kind, and a FACT: the page writes neither.
        {"trip_starts_at": "2027-05-15T09:00:00-05:00[America/Chicago]"},
        {"budget": "money", "spend_at_most": {"amount": "50.00", "currency": "USD"}},
        {"option": "visit", "duration": "PT1H"},
    ],
    ids=str,
)
def test_what_is_no_lock_and_no_undoing_is_not_written(sent: object) -> None:
    before = a_file(ONE_LOCK)
    with pytest.raises(Refused) as refused:
        deciding(before, sent)
    assert refused.value.problems == (NEITHER,)
    assert not refused.value.by_the_format
    # It is refused whatever the FILE is: the view looks at what was sent first.
    with pytest.raises(Refused) as refused:
        deciding(b"{", sent)
    assert refused.value.problems == (NEITHER,)


@pytest.mark.parametrize(
    ("why", "problem"),
    [
        ("", NO_REASON),
        (" ", NO_REASON),
        ("   \t".replace("\t", " "), NO_REASON),
        (UNSEEN, NO_REASON),
        (f" {UNSEEN} {chr(0x200D)} ", NO_REASON),
        ("a\nb", NOT_A_LINE),
        ("a\rb", NOT_A_LINE),
        ("a\tb", NOT_A_LINE),
        (f"a{chr(0x2028)}b", NOT_A_LINE),
        (f"a{chr(0x2029)}b", NOT_A_LINE),
        (f"a{chr(0x7F)}b", NOT_A_LINE),
        (f"a{chr(0x85)}b", NOT_A_LINE),
        (f"a{chr(0)}b", NOT_A_LINE),
    ],
    ids=[
        "nothing",
        "a space",
        "spaces",
        "a character that shows nothing",
        "blanks and characters that show nothing",
        "two lines",
        "a carriage return",
        "a tab",
        "a line separator",
        "a paragraph separator",
        "a delete",
        "a next line",
        "a zero",
    ],
)
def test_a_reason_is_one_line_that_shows_something(why: str, problem: str) -> None:
    """The view says in plain words what is wrong with a reason, before the reader sees it."""
    before = a_file(ONE_LOCK)
    with pytest.raises(Refused) as refused:
        deciding(before, {"undoes": "lock-a", "why": why})
    assert refused.value.problems == (problem,)
    assert not refused.value.by_the_format


def test_a_long_reason_costs_no_more_time_than_its_length() -> None:
    """Sixty thousand blanks are no reason, and sixty thousand letters are one. A check that
    tried every way to split such a text would take minutes."""
    before = a_file(ONE_LOCK)
    started = time.monotonic()
    with pytest.raises(Refused) as refused:
        deciding(before, {"undoes": "lock-a", "why": " " * 60000})
    assert refused.value.problems == (NO_REASON,)
    with pytest.raises(Refused) as refused:
        deciding(before, {"undoes": "lock-a", "why": "a" * 30000 + "\n" + "a" * 30000})
    assert refused.value.problems == (NOT_A_LINE,)
    long = "word " * 12000
    after, _ = deciding(before, {"undoes": "lock-a", "why": long})
    assert decisions_of(after)[-1]["why"] == long
    assert time.monotonic() - started < 20


@pytest.mark.parametrize(
    ("sent", "problem"),
    [
        ({"lock": "dinner", "persons": ["alex"]}, "/decisions/1: dinner is not an OPTION"),
        ({"lock": "visit", "persons": ["jo"]}, "/decisions/1: jo is not a PERSON"),
        ({"lock": "visit", "persons": []}, "/decisions/1: fits no known shape"),
        ({"undoes": "lock-b", "why": "A slip."}, "/decisions/1: lock-b is not a DECISION"),
    ],
    ids=["no such OPTION", "no such PERSON", "nobody", "no such DECISION"],
)
def test_a_decision_that_the_format_refuses_is_not_written(sent: object, problem: str) -> None:
    """The reader that the COMPILER uses says what is wrong, in its own words."""
    before = a_file(ONE_LOCK)
    with pytest.raises(Refused) as refused:
        deciding(before, sent)
    assert any(problem in each for each in refused.value.problems), refused.value.problems
    assert refused.value.by_the_format


def test_a_decision_says_who_made_it() -> None:
    """The page sends the PERSON who makes the DECISION. Without one it sends no DECISION, and
    one that is not a PERSON of the FILE is refused by the format."""
    before = a_file(ONE_LOCK)
    for sent in (LOCK, {"undoes": "lock-a", "why": "A slip."}):
        with pytest.raises(Refused) as refused:
            with_the_decision(before, sent, instant(NOW))
        assert refused.value.problems == (NEITHER,)
        assert not refused.value.by_the_format
        with pytest.raises(Refused) as refused:
            with_the_decision(before, {**sent, "by": 7}, instant(NOW))
        assert refused.value.problems == (NEITHER,)
        with pytest.raises(Refused) as refused:
            deciding(before, sent, by="jo")
        assert refused.value.by_the_format
        assert any("jo is not a PERSON" in each for each in refused.value.problems)


def test_a_decision_is_undone_once_and_one_that_undoes_is_not_undone() -> None:
    before = content_of("sam-skips-the-visit")
    for target in ("lock-skydeck", "sam-skips-skydeck"):
        with pytest.raises(Refused) as refused:
            deciding(before, {"undoes": target, "why": "Again."})
        assert refused.value.by_the_format, target


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{",
        b"[]",
        b'{"decisions": []}',
        b"\xff\xfe",
        a_file("[]").replace(b'"decisions"', b'"decisions": [], "decisions"'),
        b"\xef\xbb\xbf" + a_file("[]"),
    ],
    ids=["empty", "half", "a list", "half a FILE", "no text", "two lists", "a mark at its start"],
)
def test_nothing_is_added_to_a_file_that_the_reader_refuses(content: bytes) -> None:
    with pytest.raises(Refused) as refused:
        deciding(content, LOCK)
    assert refused.value.by_the_format
    assert refused.value.problems


def test_every_example_takes_a_lock_and_keeps_every_character() -> None:
    """In each example a LOCK for its first OPTION and its first PERSON is one piece of text
    more, at one place."""
    for path in FILES:
        before = path.read_bytes()
        document = json.loads(before)
        if not document["options"] or not document["persons"]:
            continue
        option, person = document["options"][0]["id"], document["persons"][0]["id"]
        after, given = deciding(before, {"lock": option, "persons": [person]}, by=person)
        name = f"{path.parent.name}/{path.stem}"
        # The time is written as the FILE's reports show times.
        at = time_written(instant(NOW), parse(before.decode()).zone)
        record = {"id": given, "lock": option, "persons": [person], "by": person, "at": at}
        assert json.loads(after) == {**document, "decisions": [*document["decisions"], record]}, (
            name
        )
        piece = the_piece(before, after)
        assert json.dumps(record, ensure_ascii=False).encode() in piece, name
        assert given not in before.decode(), name


def test_the_view_writes_nothing_that_is_not_the_file_with_one_record_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Should the view ever take another list for the list of DECISIONs, or put the record
    where it changes what the FILE says, it sees that before anything is written."""
    before = a_file(ONE_LOCK)
    text = before.decode()
    # The list of FACTs in the place of the list of DECISIONs: the reader refuses a LOCK there.
    facts = text.index("[", text.index('"facts"'))
    place = (facts, text.index("]", facts))

    def of_the_facts(_: str) -> tuple[int, int]:
        return place

    monkeypatch.setattr(write, "_the_list", of_the_facts)
    with pytest.raises(Refused):
        deciding(before, LOCK)
    monkeypatch.undo()
    # The list of PERSONs of a LOCK in the place of the list of DECISIONs: the reader takes a
    # FILE in which one PERSON more is named, and it is another FILE.
    persons = text.index("[", text.index('"persons": ["sam"]'))
    inside = (persons, text.index("]", persons))

    def of_the_persons(_: str) -> tuple[int, int]:
        return inside

    def a_name(_: str, record: str) -> tuple[int, str]:
        return inside[1], ', "alex"'

    monkeypatch.setattr(write, "_the_list", of_the_persons)
    monkeypatch.setattr(write, "_to_add", a_name)
    with pytest.raises(Faulty):
        deciding(before, LOCK)


def beside(path: Path) -> list[str]:
    return sorted(each.name for each in path.parent.iterdir())


def file_of(path: Path) -> tuple[int, int]:
    """Which file a name leads to: its device, and its number on that device."""
    found = path.stat()
    return (found.st_dev, found.st_ino)


OLD = b'{"decisions": [],\n "more": "of the FILE"}\n'
NEW = b'{"decisions": [{"id": "lock-visit"}],\n "more": "of the FILE"}\n'


def test_the_new_content_is_written_into_the_file_itself(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    path.chmod(0o640)
    same = file_of(path)
    put_into(path, OLD, NEW)
    assert path.read_bytes() == NEW
    # The file is the same file, with the permissions that it had, and nothing is beside it.
    assert file_of(path) == same
    assert beside(path) == ["trip.json"]
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o640
    # A piece at the very end of the FILE, and one at its very start, are written as well.
    put_into(path, NEW, NEW + b" ")
    assert path.read_bytes() == NEW + b" "
    put_into(path, NEW + b" ", b" " + NEW + b" ")
    assert path.read_bytes() == b" " + NEW + b" "


def test_the_file_is_written_only_where_it_still_holds_what_the_decision_was_made_for(
    tmp_path: Path,
) -> None:
    """Somebody wrote the FILE while the view made the new content. Their FILE stays."""
    path = tmp_path / "trip.json"
    theirs = b"what an agent wrote meanwhile"
    path.write_bytes(theirs)
    with pytest.raises(Changed):
        put_into(path, OLD, NEW)
    assert path.read_bytes() == theirs
    # A FILE that is shorter or longer than it was, with the same start, has changed too.
    for other in (OLD[:-1], OLD + b" "):
        path.write_bytes(other)
        with pytest.raises(Changed):
            put_into(path, OLD, NEW)
        assert path.read_bytes() == other
    # A FILE that is gone is not made again, and a folder with its name is left alone.
    path.unlink()
    with pytest.raises(Changed):
        put_into(path, OLD, NEW)
    assert beside(path) == []
    path.mkdir()
    with pytest.raises(Changed):
        put_into(path, OLD, NEW)
    assert path.is_dir()
    assert beside(path) == ["trip.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="needs pipes and sockets as on Unix")
def test_what_has_the_name_of_the_file_and_is_no_file_is_not_the_file() -> None:
    """A pipe, and the address of a socket, have the FILE's name. Neither is opened as a
    FILE, and the view does not wait for either."""
    # The name of a socket has to be short: the folder for the tests has a long one.
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        path = Path(folder) / "trip.json"
        os.mkfifo(path)
        with pytest.raises(Changed):
            put_into(path, OLD, NEW)
        path.unlink()
        with socket.socket(socket.AF_UNIX) as listening:
            listening.bind(str(path))
            with pytest.raises(Changed):
                put_into(path, OLD, NEW)


def test_the_file_is_the_file_that_its_name_leads_to(tmp_path: Path) -> None:
    """An agent puts a new file in the FILE's place, with the same content, byte for byte.
    That file is the FILE now, and it holds what the DECISION was made for: it is written."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    first = file_of(path)
    other = tmp_path / "theirs"
    other.write_bytes(OLD)
    os.replace(other, path)
    assert file_of(path) != first
    put_into(path, OLD, NEW)
    assert path.read_bytes() == NEW
    assert beside(path) == ["trip.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="needs links as on Unix")
def test_a_file_that_is_a_link_or_has_a_second_name_stays_what_it_is(tmp_path: Path) -> None:
    """The FILE's name leads to a file in another folder, and that file has a second name.
    The one file gets the new content, under each of its names."""
    kept = tmp_path / "kept"
    kept.mkdir()
    real = kept / "the-trip.json"
    real.write_bytes(OLD)
    second = kept / "the-same-trip.json"
    os.link(real, second)
    path = tmp_path / "trip.json"
    path.symlink_to(real)
    put_into(path, OLD, NEW)
    assert path.is_symlink()
    assert os.readlink(path) == str(real)
    assert (real.read_bytes(), second.read_bytes()) == (NEW, NEW)
    assert file_of(real) == file_of(second)
    assert beside(path) == ["kept", "trip.json"]
    assert beside(real) == ["the-same-trip.json", "the-trip.json"]


class ADisk:
    """Stands in for the write to an open file, and fails at the calls that a test names.

    Each call is one piece of content at one place. A call that fails can first write a part
    of its piece, as a disk does that runs out of room halfway.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch, fails: dict[int, int]) -> None:
        self.calls: list[tuple[int, bytes]] = []
        self.fails = fails  # the number of the call, and how many bytes it writes before it fails
        self.real = write._write  # pyright: ignore[reportPrivateUsage]
        monkeypatch.setattr(write, "_write", self.write)

    def write(self, opened: int, at: int, content: bytes) -> None:
        self.calls.append((at, content))
        part = self.fails.get(len(self.calls))
        if part is None:
            self.real(opened, at, content)
            return
        self.real(opened, at, content[:part])
        raise OSError(28, "No space left on device")


def test_a_disk_with_no_room_says_so_before_an_old_byte_has_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The view first writes what comes after the old end. That fails, with a part of it
    written. The FILE is cut back to its old length: it is as it was, to the byte."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    disk = ADisk(monkeypatch, {1: 5})
    with pytest.raises(OSError, match="No space left on device") as failed:
        put_into(path, OLD, NEW)
    assert not isinstance(failed.value, Damaged)
    assert path.read_bytes() == OLD
    # One call: the last bytes of the new content, after the old end. Nothing else was tried.
    more = len(NEW) - len(OLD)
    assert disk.calls == [(len(OLD), NEW[-more:])]
    # The FILE cannot be cut back either: five bytes of the new content stay after its end,
    # and the view says that it could not put the FILE back as it was.
    cut = os.ftruncate

    def no_cut(opened: int, length: int) -> None:
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(write.os, "ftruncate", no_cut)
    disk.calls.clear()
    with pytest.raises(Damaged, match="the old content could not be put back") as failed:
        put_into(path, OLD, NEW)
    assert str(failed.value) == NOT_BACK
    assert "No space left on device" in str(failed.value.__cause__)
    assert path.read_bytes() == OLD + NEW[-more:][:5]
    # Not one byte is written after the old end, and the FILE cannot be cut: it is as it
    # was, and the view does not call it damaged.
    path.write_bytes(OLD)
    disk.fails = {1: 0}
    disk.calls.clear()
    with pytest.raises(OSError, match="No space left on device") as failed:
        put_into(path, OLD, NEW)
    assert not isinstance(failed.value, Damaged)
    assert path.read_bytes() == OLD
    # The FILE is cut back, and the system does not say how long it is now: the view cannot
    # check that the old content is back, and says that.
    monkeypatch.setattr(write.os, "ftruncate", cut)
    disk.fails = {1: 5}
    disk.calls.clear()
    stat_of = os.fstat
    looks: list[int] = []

    def blind_after_the_cut(opened: int) -> os.stat_result:
        looks.append(opened)
        if len(looks) > 1:
            raise OSError(5, "Input/output error")
        return stat_of(opened)

    monkeypatch.setattr(write.os, "fstat", blind_after_the_cut)
    with pytest.raises(Damaged) as failed:
        put_into(path, OLD, NEW)
    assert str(failed.value) == NOT_SURE
    assert path.read_bytes() == OLD
    monkeypatch.setattr(write.os, "fstat", stat_of)


def test_a_write_that_fails_halfway_is_undone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The end is written, and the part between fails after six bytes. The old content is
    put back, and the FILE has its old length."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    disk = ADisk(monkeypatch, {2: 6})
    with pytest.raises(OSError, match="No space left on device") as failed:
        put_into(path, OLD, NEW)
    assert not isinstance(failed.value, Damaged)
    assert path.read_bytes() == OLD
    at = len(b'{"decisions": [')
    assert [where for where, _ in disk.calls] == [len(OLD), at, at]
    # The third call wrote the old content back, from the place where the two part.
    assert disk.calls[2] == (at, OLD[at:])


def test_a_write_that_cannot_be_undone_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The part between fails after six bytes, and so does writing the old content back.
    The FILE is damaged, and the view does not say that nothing was written."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    ADisk(monkeypatch, {2: 6, 3: 0})
    with pytest.raises(Damaged, match="the old content could not be put back") as failed:
        put_into(path, OLD, NEW)
    # What went wrong first is kept with it.
    assert "No space left on device" in str(failed.value.__cause__)
    assert path.read_bytes() != OLD


def test_the_content_is_in_the_file_whatever_the_system_says_of_the_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The view asks the system to put the FILE on the disk, and the system fails at that.
    The new content is in the FILE: the view takes nothing back."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    asked: list[int] = []

    def fails(opened: int) -> None:
        asked.append(opened)
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(write.os, "fsync", fails)
    put_into(path, OLD, NEW)
    assert len(asked) == 1
    assert path.read_bytes() == NEW


@pytest.mark.skipif(sys.platform == "win32", reason="needs permissions as on Unix")
def test_a_file_that_cannot_be_written_stays_as_it_was(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    path.chmod(0o400)
    if os.access(path, os.W_OK):
        pytest.skip("this user can write any file")
    with pytest.raises(OSError, match="Permission denied"):
        put_into(path, OLD, NEW)
    assert path.read_bytes() == OLD
    # A folder that cannot be written is no hindrance: nothing is made beside the FILE.
    path.chmod(0o600)
    tmp_path.chmod(0o500)
    try:
        put_into(path, OLD, NEW)
    finally:
        tmp_path.chmod(0o700)
    assert path.read_bytes() == NEW


def test_the_marks_beside_the_permissions_of_a_file_are_kept(tmp_path: Path) -> None:
    """The file stays the same file, so what the system keeps of it stays: on Linux, the marks
    that a program can read."""
    if sys.platform != "linux":
        pytest.skip("a program can read these marks on Linux")
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    try:
        os.setxattr(path, "user.agloe-note", b"keep me")
    except OSError:
        pytest.skip("this folder keeps no such marks")
    put_into(path, OLD, NEW)
    assert path.read_bytes() == NEW
    assert os.getxattr(path, "user.agloe-note") == b"keep me"


def test_what_the_system_says_when_the_file_is_closed_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A system can tell of a fault of the disk when a file is closed. The write was made
    by then, or it was not: the view says the one or the other, and never both."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    close = os.close
    closed: list[int] = []

    def and_fails(opened: int) -> None:
        close(opened)
        closed.append(opened)
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(write.os, "close", and_fails)
    # The write is made: no error.
    put_into(path, OLD, NEW)
    assert path.read_bytes() == NEW
    # The FILE has changed: that is what the view says.
    with pytest.raises(Changed):
        put_into(path, OLD, NEW)
    # A write that cannot be undone is still that.
    ADisk(monkeypatch, {2: 6, 3: 0})
    with pytest.raises(Damaged):
        put_into(path, NEW, NEW.replace(b"lock-visit", b"lock-visit-and-more"))
    assert len(closed) == 3


def test_a_system_that_takes_a_few_bytes_at_a_time_gets_them_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    whole = os.write
    taken: list[int] = []

    def three_at_most(opened: int, content: bytes) -> int:
        taken.append(whole(opened, bytes(content[:3])))
        return taken[-1]

    monkeypatch.setattr(write.os, "write", three_at_most)
    put_into(path, OLD, NEW)
    assert path.read_bytes() == NEW
    assert max(taken) == 3 and sum(taken) == len(NEW) - len(b'{"decisions": [')


def test_where_two_contents_part_is_found_fast_and_right() -> None:
    part = write._where_they_part  # pyright: ignore[reportPrivateUsage]
    assert part(b"", b"") == 0
    assert part(b"", b"a") == 0
    assert part(b"a", b"b") == 0
    assert part(b"ab", b"ab") == 2
    assert part(b"ab", b"abc") == 2
    assert part(b"abc", b"ab") == 2
    assert part(b"abXd", b"abYd") == 2
    assert part(OLD, NEW) == len(b'{"decisions": [')
    # Every place in a longer content, and a content of many megabytes within a moment.
    base = bytes(range(256)) * 4
    for at in range(len(base) + 1):
        # One byte more, which is not the byte that was there.
        more = bytes([(base[at] + 1) % 256]) if at < len(base) else b"!"
        assert part(base, base[:at] + more + base[at:]) == at
    long = b"a" * (8 << 20)
    started = time.monotonic()
    assert part(long + b"b", long + b"c") == len(long)
    assert time.monotonic() - started < 2


def test_a_write_that_is_broken_off_by_anything_is_undone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The machine runs out of memory between the two steps of a write. Whatever breaks a
    write off, the old content goes back."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    real = write._write  # pyright: ignore[reportPrivateUsage]
    calls: list[int] = []

    def out_of_memory(opened: int, at: int, content: bytes) -> None:
        calls.append(at)
        if len(calls) == 2:
            raise MemoryError
        real(opened, at, content)

    monkeypatch.setattr(write, "_write", out_of_memory)
    with pytest.raises(MemoryError):
        put_into(path, OLD, NEW)
    assert path.read_bytes() == OLD
    # The end was written, the part between broke off, and the old content was written back.
    assert len(calls) == 3


def test_a_system_that_writes_nothing_is_not_asked_without_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    asked: list[int] = []

    def nothing(opened: int, content: bytes) -> int:
        asked.append(len(content))
        return 0

    monkeypatch.setattr(write.os, "write", nothing)
    with pytest.raises(OSError, match="the system wrote nothing") as failed:
        put_into(path, OLD, NEW)
    assert not isinstance(failed.value, Damaged)
    assert len(asked) == 1
    assert path.read_bytes() == OLD


@pytest.mark.skipif(sys.platform == "win32", reason="needs permissions as on Unix")
def test_a_file_that_cannot_be_reached_is_not_called_changed(tmp_path: Path) -> None:
    """The folder of the FILE is closed to this user while a DECISION is on its way. The
    view cannot tell what the FILE holds now: it says what kept it from looking."""
    folder = tmp_path / "kept"
    folder.mkdir()
    path = folder / "trip.json"
    path.write_bytes(OLD)
    folder.chmod(0o000)
    try:
        if os.access(folder, os.X_OK):
            pytest.skip("this user can go into any folder")
        with pytest.raises(OSError, match="Permission denied") as failed:
            put_into(path, OLD, NEW)
        assert not isinstance(failed.value, Changed)
    finally:
        folder.chmod(0o700)
    assert path.read_bytes() == OLD
    # A file is where the folder of the FILE was: the FILE is gone.
    path.unlink()
    folder.rmdir()
    folder.write_bytes(b"a file where the folder was")
    with pytest.raises(Changed):
        put_into(path, OLD, NEW)


def test_whatever_breaks_the_way_back_off_is_damage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The part between fails, and the machine has no memory for writing the old content
    back. A part of the new content is in the FILE: the view says so."""
    path = tmp_path / "trip.json"
    path.write_bytes(OLD)
    real = write._write  # pyright: ignore[reportPrivateUsage]
    calls: list[int] = []

    def fails_twice(opened: int, at: int, content: bytes) -> None:
        calls.append(at)
        if len(calls) == 2:
            real(opened, at, content[:6])
            raise OSError(28, "No space left on device")
        if len(calls) == 3:
            raise MemoryError
        real(opened, at, content)

    monkeypatch.setattr(write, "_write", fails_twice)
    with pytest.raises(Damaged) as failed:
        put_into(path, OLD, NEW)
    assert str(failed.value) == NOT_BACK
    assert "No space left on device" in str(failed.value.__cause__)
    assert path.read_bytes() != OLD
