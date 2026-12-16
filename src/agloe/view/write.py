"""A DECISION that a person makes on the page, put into a FILE.

The page sends a LOCK, or a DECISION that undoes another, with the PERSON who makes it.
``with_the_decision`` gives the content of the FILE with that one record more, at the end of
its list of DECISIONs, and the id that the record got. The record says who made it, and when:
the time at which the view writes it, on the clocks of the time zone that the FILE's reports
use. The record is put into the text at one place, written as the list around
it is written: every character that was in the FILE is still there, in its place. The reader
that the COMPILER uses has to accept the FILE as it is and as it would be, so the page can
write nothing that the format refuses.

``put_into`` writes the new content into the FILE itself, where the FILE still holds what the
DECISION was made for. The FILE is the regular file that the view opens by the FILE's name,
once. It stays the same file: its owner, its group, its access list, its tags and its other
names are as they were, because nothing is done to them. Its permissions are as they were
too, but for two that a system may take away on a write: the right of a program to run as
its owner, and as its group.

The new content is the old with one piece more. The view first puts the last bytes after the
old end: where that step fails, not one old byte has changed. Then
it writes the part between. Another program can still write the FILE between the view's read
of it and the end of the view's write, or of its putting the old content back: the view cannot
rule that out, and it makes that time as short as it can.
"""

import contextlib
import errno
import json
import os
import stat
from pathlib import Path
from typing import cast

from agloe.file import FileError, parse, written
from agloe.names import seen_as

NEITHER = (
    "the page can add a LOCK, or a DECISION that undoes another, with the PERSON who makes it,"
    " and this is neither"
)
NO_REASON = "give a reason for taking back this DECISION"
NOT_A_LINE = "a reason is one line of text: it holds no line break and no control character"
NOT_BACK = "a part of it was written, and the old content could not be put back"
NOT_SURE = "the write failed, and the view could not check that the FILE is as it was"
_BLANK = " \t\n\r"  # what JSON allows between its parts
_SEPARATORS = (chr(0x2028), chr(0x2029))  # the characters that end a line or a paragraph


class Refused(Exception):
    """Nothing is written. ``problems`` say why, one to a line.

    ``by_the_format`` says that the reader refuses the FILE, as it is or as it would be with
    the DECISION. Where it is false, what the page sent is no DECISION that the page may add.
    """

    def __init__(self, problems: tuple[str, ...], by_the_format: bool) -> None:
        self.problems = problems
        self.by_the_format = by_the_format
        super().__init__("\n".join(problems))


class Faulty(Exception):
    """The view's own mistake: what it was about to write is not the FILE with one record more."""


class Changed(Exception):
    """The FILE no longer holds what the DECISION was made for. Nothing is written."""


class Damaged(OSError):
    """A write failed halfway, and the old content could not be put back."""


def with_the_decision(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
    """The content of a FILE with one DECISION more, and the id that the DECISION got.

    ``content`` is the FILE as it is. ``sent`` is what the page sent: a LOCK as
    ``{"lock": OPTION, "persons": [PERSON, ...], "by": PERSON}``, or a DECISION that undoes
    another as ``{"undoes": DECISION, "why": TEXT, "by": PERSON}``. ``by`` is the PERSON who
    makes it, and ``now`` the moment at which it is made, in whole seconds since 1970. The id
    is of the kind and of what the DECISION is about, such as ``lock-dinner``, with a number
    after it where the FILE has that id already.

    Raises ``Refused`` where what the page sent is neither of the two, where the reader
    refuses the FILE as it is, and where the reader refuses the FILE with the DECISION.
    """
    said, by = _said(sent)
    try:
        text = content.decode("utf-8")
        zone = parse(text).zone
    except UnicodeDecodeError as problem:
        raise Refused((f"not readable as JSON: {problem}",), True) from problem
    except FileError as refused:
        raise Refused(refused.problems, True) from refused
    before = _document(text)
    record: dict[str, object] = {"id": _free(before, said), **said, "by": by}
    record["at"] = written(now, zone)
    at, more = _to_add(text, json.dumps(record, ensure_ascii=False))
    new = f"{text[:at]}{more}{text[at:]}"
    try:
        parse(new)
        after = new.encode("utf-8")
    except FileError as refused:
        raise Refused(refused.problems, True) from refused
    except UnicodeEncodeError as problem:
        raise Refused((f"not writable as JSON: {problem}",), True) from problem
    if _document(new) != {**before, "decisions": [*_records(before, "decisions"), record]}:
        raise Faulty("the new content is not the FILE with one DECISION more")
    return after, cast("str", record["id"])


def _said(sent: object) -> tuple[dict[str, object], str]:
    """What the page sent, where it is a LOCK or a DECISION that undoes another, and no more,
    and the PERSON who makes it.

    A reason is checked here, one character after another, in the way the format asks of text
    for people: one line, with something in it that shows. So the page gets a plain word on
    what is wrong with it, and a long text of blanks costs the reader no time.
    """
    given = cast("dict[object, object]", sent) if isinstance(sent, dict) else {}
    by = given.get("by")
    if not isinstance(by, str):
        raise Refused((NEITHER,), False)
    if set(given) == {"lock", "persons", "by"}:
        option, persons = given["lock"], given["persons"]
        if isinstance(option, str) and isinstance(persons, list):
            named = cast("list[object]", persons)
            if all(isinstance(person, str) for person in named):
                return {"lock": option, "persons": list(named)}, by
    if set(given) == {"undoes", "why", "by"}:
        undone, why = given["undoes"], given["why"]
        if isinstance(undone, str) and isinstance(why, str):
            if any(_ends_a_line(character) for character in why):
                raise Refused((NOT_A_LINE,), False)
            if not seen_as(why):
                raise Refused((NO_REASON,), False)
            return {"undoes": undone, "why": why}, by
    raise Refused((NEITHER,), False)


def _ends_a_line(character: str) -> bool:
    """Whether the format keeps this character out of text for people: a control character,
    or one that ends a line or a paragraph."""
    return character < " " or "\x7f" <= character <= "\x9f" or character in _SEPARATORS


def _as_written(number: str) -> tuple[str, str]:
    """A number of the FILE, kept as the FILE writes it: 2, 2.0 and 2e0 are three."""
    return ("number", number)


def _document(text: str) -> dict[str, object]:
    """The FILE as JSON, with each number kept as it is written."""
    loaded: object = json.loads(text, parse_float=_as_written, parse_int=_as_written)
    return cast("dict[str, object]", loaded)


def _records(document: dict[str, object], kind: str) -> list[object]:
    return cast("list[object]", document[kind])


def _free(document: dict[str, object], said: dict[str, object]) -> str:
    """An id for a new DECISION that nothing in the FILE has: every id is the FILE's own."""
    taken = {
        cast("dict[str, object]", record).get("id")
        for records in document.values()
        if isinstance(records, list)
        for record in cast("list[object]", records)
        if isinstance(record, dict)
    }
    wanted = f"lock-{said['lock']}" if "lock" in said else f"undo-{said['undoes']}"
    count, given = 1, wanted
    while given in taken:
        count += 1
        given = f"{wanted}-{count}"
    return given


def _to_add(text: str, record: str) -> tuple[int, str]:
    """Where in the text of a FILE one more DECISION goes, and what is put there.

    One piece of text goes in at one place, and nothing else changes. The record goes after
    the last one of the list: on a line of its own that is set in as the last one is, where
    the last one starts a line, and on the same line otherwise. In an empty list it gets a
    line of its own, set in one step further than the line of the list. A FILE that is all on
    one line stays on one line. The FILE's own line ending is used.
    """
    return _in_list(text, record, *_the_list(text))


def with_records(text: str, kind: str, records: list[object]) -> str:
    """Append records to a validated FILE, preserving its text and number spellings."""
    encoded = [json.dumps(record, ensure_ascii=False) for record in records]
    if kind not in _document(text):
        # Optional lists such as BUDGETs need not be there yet.
        end = len(text.rstrip(_BLANK)) - 1
        at = len(text[:end].rstrip(_BLANK))
        field = f', "{kind}": [{", ".join(encoded)}]'
        return text[:at] + field + text[at:]
    for record in encoded:
        at, more = _in_list(text, record, *_the_list(text, kind))
        text = text[:at] + more + text[at:]
    return text


def _in_list(text: str, record: str, opens: int, closes: int) -> tuple[int, str]:
    # A line break after the last brace ends the FILE, and no line of it.
    inside = text.rstrip(_BLANK)
    line = next((ending for ending in ("\r\n", "\n", "\r") if ending in inside), "")
    last = _the_last(text, opens, closes)
    if last is not None:
        starts, ends = last
        first = starts
        while text[first - 1] in " \t":
            first -= 1
        own_line = text[first - 1] in "\n\r"
        return ends, f",{line}{text[first:starts]}{record}" if own_line else f", {record}"
    if not line:
        return closes, record
    start = max(text.rfind("\n", 0, opens), text.rfind("\r", 0, opens)) + 1
    inset = text[start : start + len(text[start:opens]) - len(text[start:opens].lstrip(" \t"))]
    step = "\t" if "\t" in inset else "  "
    if "\n" in text[opens:closes] or "\r" in text[opens:closes]:
        # The list is empty over two lines or more: the line that closes it stays as it is.
        return opens + 1, f"{line}{inset}{step}{record}"
    return closes, f"{line}{inset}{step}{record}{line}{inset}"


def _the_list(text: str, kind: str = "decisions") -> tuple[int, int]:
    """Where a given list opens and where it closes, in the text of a FILE.

    The reader has taken the text: it is one JSON object that names this field once, and
    the value is a list. A name or a text can hold a bracket, a comma or the word itself, so
    the text is walked part by part, and never searched.
    """
    at = _past_blanks(text, 0) + 1  # past the brace that opens the FILE
    while True:
        at = _past_blanks(text, at)
        end = _past_a_text(text, at)
        name: object = json.loads(text[at:end])
        at = _past_blanks(text, _past_blanks(text, end) + 1)  # past the colon
        end = _past_a_value(text, at)
        if name == kind:
            return at, end - 1
        at = _past_blanks(text, end) + 1  # past the comma


def _the_last(text: str, opens: int, closes: int) -> tuple[int, int] | None:
    """Where the last record of a list starts and ends, or None where the list is empty."""
    last: tuple[int, int] | None = None
    at = _past_blanks(text, opens + 1)
    while at < closes:
        end = _past_a_value(text, at)
        last = (at, end)
        at = _past_blanks(text, end)
        if text[at] == ",":
            at = _past_blanks(text, at + 1)
    return last


def _past_blanks(text: str, at: int) -> int:
    while text[at] in _BLANK:
        at += 1
    return at


def _past_a_text(text: str, at: int) -> int:
    """The place after a text in quotation marks that starts here."""
    at += 1
    while text[at] != '"':
        at += 2 if text[at] == "\\" else 1
    return at + 1


def _past_a_value(text: str, at: int) -> int:
    """The place after the JSON value that starts here: a text, a list, a record or a word."""
    if text[at] == '"':
        return _past_a_text(text, at)
    if text[at] not in "[{":
        while text[at] not in f"{_BLANK},]}}":
            at += 1
        return at
    depth = 0
    while True:
        if text[at] == '"':
            at = _past_a_text(text, at)
            continue
        depth += (text[at] in "[{") - (text[at] in "]}")
        at += 1
        if not depth:
            return at


def put_into(path: Path, was: bytes, after: bytes) -> None:
    """Make a FILE that holds ``was`` hold ``after``, by writing into the file itself.

    ``after`` is ``was`` with one piece more. The FILE is the regular file that the view
    opens by the FILE's name, once. What was opened is checked and written, whatever becomes
    of the name after that: it has to hold ``was``, byte for byte. A file with the same
    content that has taken the FILE's name is the FILE.

    The write has two steps. First the last bytes of the new content go after the old end:
    where that fails, no old byte has changed, and the FILE is cut back to its old length.
    Then the part between is written, from the place where the two contents part. Last the
    system is asked to put it all on the disk. The view waits for the answer and takes either:
    the writes were made.

    Raises ``Changed`` where the FILE holds something else, is gone or is no regular file,
    and OSError where it cannot be reached or written: nothing has changed then. Where a step
    fails, the FILE is put back as it was. Raises ``Damaged`` where that fails, or where the
    view cannot check it. What the system says when the file is closed changes none of this:
    the write was made, or it was not.
    """
    # Everything for the write and for the way back is ready before a byte changes.
    at = _where_they_part(was, after)
    end, between, old = after[len(was) :], after[at : len(was)], was[at:]
    # Where the system has no way to open without waiting, it has no pipes to wait for either.
    how = os.O_RDWR | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        opened = os.open(path, how)
    except OSError as problem:
        # The FILE is gone, or what has its name now is no regular file: that is not the FILE.
        # Where the view cannot tell what is there, it says what kept it from looking.
        gone = isinstance(problem, FileNotFoundError | NotADirectoryError | IsADirectoryError)
        if gone or _is_no_file(path):
            raise Changed from None
        raise
    try:
        if not stat.S_ISREG(os.fstat(opened).st_mode):
            raise Changed
        if os.name == "posix":
            # Serialize the view and apply from the final revision check through rollback.
            import fcntl

            fcntl.flock(opened, fcntl.LOCK_EX)
        if _held_by(opened) != was:
            raise Changed
        try:
            _write(opened, len(was), end)
        except BaseException as problem:
            # No old byte has changed. What came after the old end is taken away again.
            _put_back(opened, at, b"", len(was), problem)
            raise
        try:
            _write(opened, at, between)
        except BaseException as problem:
            _put_back(opened, at, old, len(was), problem)
            raise
        # The view waits for the system to say that it is on the disk, and takes either answer.
        with contextlib.suppress(OSError):
            os.fsync(opened)
    finally:
        with contextlib.suppress(OSError):
            os.close(opened)


def _put_back(opened: int, at: int, old: bytes, length: int, problem: BaseException) -> None:
    """Write the old content back from this place on, and cut the file to its old length.

    Raises ``Damaged`` where the old content cannot be written back or the file is not as
    long as it was after that: a part of the new content is in it then. Raises it too where
    the view cannot find out how long the file is: it cannot check then that all is back.
    """
    try:
        if old:
            _write(opened, at, old)
    except BaseException:
        # Whatever breaks the way back off, a part of the new content is in the FILE.
        raise Damaged(NOT_BACK) from problem
    # A cut that fails matters only where there is something to cut.
    with contextlib.suppress(OSError):
        os.ftruncate(opened, length)
    try:
        as_long = os.fstat(opened).st_size == length
    except OSError:
        raise Damaged(NOT_SURE) from problem
    if not as_long:
        raise Damaged(NOT_BACK) from problem


def _is_no_file(path: Path) -> bool:
    """Whether a name leads to something that is no regular file. False where the view
    cannot find out what the name leads to."""
    try:
        return not stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return False


def _where_they_part(was: bytes, after: bytes) -> int:
    """How many bytes two contents have in common at their start.

    Found by halving, with whole stretches compared at once and no byte looked at one by one.
    """
    low, high = 0, min(len(was), len(after))
    while low < high:
        middle = (low + high + 1) // 2
        if was[low:middle] == after[low:middle]:
            low = middle
        else:
            high = middle - 1
    return low


def _held_by(opened: int) -> bytes:
    """Everything that a file holds that was opened just now."""
    parts: list[bytes] = []
    while part := os.read(opened, 1 << 20):
        parts.append(part)
    return b"".join(parts)


def _write(opened: int, at: int, content: bytes) -> None:
    """Write this content into an open file from this place on, all of it. The system can
    take a part of it at a time: what is left is written again."""
    os.lseek(opened, at, os.SEEK_SET)
    left = memoryview(content)
    while left:
        taken = os.write(opened, left)
        if not taken:
            # A system that takes nothing would be asked again without end.
            raise OSError(errno.EIO, "the system wrote nothing")
        left = left[taken:]
