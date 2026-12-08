"""The view writes a DECISION that a page of its own sends, and nothing else.

A page sends a LOCK, or a DECISION that undoes another, with the name of the view that it
hears and the number of the state of the FILE that it shows. The view adds the record to the
FILE only where it is that view, the FILE is still in that state, and the reader that the
COMPILER uses takes the FILE with the record. It takes such a request only where the request
says that it comes from the view's own site.
"""

import http.client
import json
import os
import shutil
import socket
import sys
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from agloe.file import instant
from agloe.view import View, serve
from agloe.view.write import NEITHER, NO_REASON, Damaged, with_the_decision
from tests.stories import EXAMPLES
from tests.test_view import Sent, asked, kinds, port_of, put, serving

STORY = EXAMPLES / "flight-home"
# Nobody has decided that Alex and Sam take the train. Alex decides it on the page.
LOCK: dict[str, Any] = {"lock": "blue-line", "persons": ["alex", "sam"], "by": "alex"}
# When the view's clock says that the page's DECISIONs are made, in these tests.
AT = "2027-05-10T12:00:00-05:00[America/Chicago]"
NOW = instant(AT)
CHANGED = {"problems": ["the FILE is no longer as the page shows it"]}
NO_REQUEST = {"problems": ["this is no request to add a DECISION"]}

type Said = dict[str, Any]


@pytest.fixture(autouse=True)
def a_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """The view's clock says the same time in every test."""
    monkeypatch.setattr(serve, "now", lambda: NOW)


def a_trip(tmp_path: Path, name: str = "works") -> Path:
    path = tmp_path / "trip.json"
    shutil.copy(STORY / f"{name}.json", path)
    return path


def sent_by(view: View, other: Mapping[str, str | None]) -> dict[str, str]:
    """What a page of this view says of a request that it makes, but for these lines."""
    own = f"127.0.0.1:{port_of(view)}"
    lines: dict[str, str | None] = {
        "Host": own,
        "Origin": f"http://{own}",
        "Content-Type": "application/json",
        "Sec-Fetch-Site": "same-origin",
    }
    lines.update({name.replace("_", "-"): value for name, value in other.items()})
    return {name: value for name, value in lines.items() if value is not None}


def posted(
    view: View,
    body: object,
    lines: Mapping[str, str | None] | None = None,
    path: str = "/decisions",
    how: str = "POST",
) -> tuple[int, Said | None, http.client.HTTPMessage]:
    """The status, what the view says as JSON where it does, and the lines of its answer.

    ``body`` is sent as JSON, or as it is where it is bytes. ``lines`` are the lines of the
    request that differ from those of a page of this view: None for a line that is left out.
    """
    content = body if isinstance(body, bytes) else json.dumps(body).encode()
    connection = http.client.HTTPConnection("127.0.0.1", port_of(view), timeout=20)
    try:
        connection.request(how, path, body=content, headers=sent_by(view, lines or {}))
        reply = connection.getresponse()
        answer = reply.read()
        json_sent = reply.headers.get_content_type() == "application/json"
        return reply.status, json.loads(answer) if json_sent else None, reply.headers
    finally:
        connection.close()


def asked_to(view: View, revision: object, decision: object) -> Said:
    """What a page of this view sends to have a DECISION added."""
    return {"view": view.id, "revision": revision, "decision": decision}


def decided(view: View, revision: int, decision: object) -> tuple[int, Said | None]:
    status, said, _ = posted(view, asked_to(view, revision, decision))
    return status, said


def until_free(view: View) -> None:
    """Wait until the view has a place free for one more request, and leave it free."""
    deadline = time.monotonic() + 10
    while not view.in_hand.acquire(blocking=False):
        assert time.monotonic() < deadline, "no place came free"
        time.sleep(0.01)
    view.in_hand.release()


def beside(path: Path) -> list[str]:
    return sorted(each.name for each in path.parent.iterdir())


def led_to(path: Path, target: Path) -> None:
    """Make a link lead to another file in one step: the name always leads to a file."""
    new = path.with_name(f"{path.name}.new")
    new.symlink_to(target)
    os.replace(new, path)


def looked(view: View, path: Path, revision: int) -> None:
    """The view has looked at the FILE as it is, and counts this as that state of it."""
    view.revision, view.seen = revision, path.read_bytes()


def test_the_view_adds_a_lock_that_its_page_sends(tmp_path: Path) -> None:
    """Alex and Sam take the train to the flight, and no LOCK says so. A person decides it."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        page = Sent(view)
        first = page.until("report")[-1]
        assert (first["revision"], first["answer"]) == (1, "FEASIBLE")
        train = next(each for each in first["trip"]["options"] if each["id"] == "blue-line")
        assert train["locked"] == []
        status, said, headers = posted(view, asked_to(view, 1, LOCK))
        assert (status, said) == (200, {"id": "lock-blue-line"})
        # The answer is for the page alone, like everything that the view sends.
        assert headers["Cache-Control"] == "no-store"
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
        # The FILE is the FILE as it was with that one record more, and nothing is beside it.
        after, given = with_the_decision(before, LOCK, NOW)
        assert (path.read_bytes(), given) == (after, "lock-blue-line")
        # It says who made it, and when: the time of the view's clock.
        assert json.loads(after)["decisions"][-1] == {"id": "lock-blue-line", **LOCK, "at": AT}
        assert beside(path) == ["trip.json"]
        # The view sees the change as it sees every change, and the COMPILER checks the new FILE.
        second = page.until("report")[-1]
        assert (second["revision"], second["answer"]) == (2, "FEASIBLE")
        train = next(each for each in second["trip"]["options"] if each["id"] == "blue-line")
        assert train["locked"] == ["alex", "sam"]
        assert "lock-blue-line" in second["json"]["relies_on"]


def test_the_view_adds_a_decision_that_undoes_another(tmp_path: Path) -> None:
    path = a_trip(tmp_path)
    with serving(path) as view:
        page = Sent(view)
        page.until("report")
        why = "The museum is closed on Saturday — we go on Sunday."
        status, said = decided(view, 1, {"undoes": "lock-visit", "why": why, "by": "alex"})
        assert (status, said) == (200, {"id": "undo-lock-visit"})
        assert json.loads(path.read_bytes())["decisions"][-1] == {
            "id": "undo-lock-visit",
            "undoes": "lock-visit",
            "why": why,
            "by": "alex",
            "at": AT,
        }
        report = page.until("report")[-1]
        assert report["revision"] == 2
        assert report["json"]["undone"] == [
            {"decision": "lock-visit", "by": "undo-lock-visit", "replaces": False, "why": why}
        ]
        # The page shows state 2 now. A DECISION for state 1 is for a FILE that is no more.
        before = path.read_bytes()
        assert decided(view, 1, LOCK) == (409, CHANGED)
        assert path.read_bytes() == before
        # One for the state that the page shows is written.
        assert decided(view, 2, LOCK) == (200, {"id": "lock-blue-line"})


def test_a_decision_for_another_state_of_the_file_is_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page says which state of the FILE it shows. The view writes for that state alone."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    view = View(path)
    made = serve.with_the_decision
    readied: list[object] = []

    def and_counted(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
        readied.append(sent)
        return made(content, sent, now)

    monkeypatch.setattr(serve, "with_the_decision", and_counted)
    try:
        # The view has not looked at the FILE yet: it knows no state of it.
        assert view.decide(view.id, 0, LOCK) == (409, CHANGED)
        assert view.decide(view.id, 1, LOCK) == (409, CHANGED)
        # It has seen the FILE as it is, as its third state.
        looked(view, path, 3)
        for other in (2, 4, 0, -3, "3", 3.5, None):
            assert view.decide(view.id, other, LOCK) == (409, CHANGED), other
        assert path.read_bytes() == before
        # A DECISION for another state costs the view nothing: it is not even made ready.
        assert readied == []
        # The FILE changes, and the view has not looked again: an agent wrote it meanwhile.
        path.write_bytes(before + b"\n")
        assert view.decide(view.id, 3, LOCK) == (409, CHANGED)
        assert path.read_bytes() == before + b"\n"
        # The FILE is gone, or is no file: nothing is made in its place.
        path.unlink()
        assert view.decide(view.id, 3, LOCK) == (409, CHANGED)
        assert beside(path) == []
        path.mkdir()
        assert view.decide(view.id, 3, LOCK) == (409, CHANGED)
        # At its last look the view could not read the FILE: it says so.
        view.seen = "It is not a regular file"
        cannot = {"problems": ["the FILE cannot be read: It is not a regular file"]}
        assert view.decide(view.id, 3, LOCK) == (409, cannot)
        path.rmdir()
        # A new file is in the FILE's place, with the content of the state: it is the FILE,
        # and it is as the view saw it. The DECISION is written.
        path.write_bytes(before)
        view.seen = before
        assert view.decide(view.id, 3, LOCK) == (200, {"id": "lock-blue-line"})
        assert path.read_bytes() == with_the_decision(before, LOCK, NOW)[0]
        # A view that is closed writes nothing, and says that it has stopped.
        looked(view, path, 3)
        again = path.read_bytes()
        view.close()
        stopped = {"problems": ["the view has stopped"]}
        ready = len(readied)
        assert view.decide(
            view.id, 3, {"undoes": "lock-blue-line", "why": "A slip.", "by": "alex"}
        ) == (
            503,
            stopped,
        )
        assert path.read_bytes() == again
        # A view that has stopped makes no DECISION ready either.
        assert len(readied) == ready
    finally:
        view.close()


def test_a_page_of_another_view_cannot_have_a_decision_written(tmp_path: Path) -> None:
    """A view is stopped and another is started at the same address, for another FILE with
    the same OPTION and PERSONs. Both call their first state 1. A page that still shows the
    FILE of the first view sends a DECISION: it is not for this FILE."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    other_folder = tmp_path / "earlier"
    other_folder.mkdir()
    earlier = View(a_trip(other_folder))
    earlier.close()
    with serving(path) as view:
        Sent(view).until("report")
        assert earlier.id != view.id
        stale = {"view": earlier.id, "revision": 1, "decision": LOCK}
        assert posted(view, stale)[:2] == (409, CHANGED)
        # A request that names no view, or one in another way, is no request.
        for other in (None, 1, [view.id], ""):
            status, said, _ = posted(view, {"view": other, "revision": 1, "decision": LOCK})
            assert (status, said) == (409, CHANGED), other
        status, said, _ = posted(view, {"revision": 1, "decision": LOCK})
        assert (status, said) == (400, NO_REQUEST)
        assert path.read_bytes() == before
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})


def test_an_edit_that_somebody_makes_while_the_view_works_is_not_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The view has made the new content. Before it is in place, an agent writes the FILE."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    theirs = before.replace(b"Museum visit", b"Museum visit, with a guide")
    assert theirs != before
    made = serve.with_the_decision

    def and_meanwhile(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
        new = made(content, sent, now)
        put(path, theirs)
        return new

    monkeypatch.setattr(serve, "with_the_decision", and_meanwhile)
    with serving(path) as view:
        Sent(view).until("report")
        assert decided(view, 1, LOCK) == (409, CHANGED)
        # The agent's FILE is the FILE, and nothing is left beside it.
        assert path.read_bytes() == theirs
        assert beside(path) == ["trip.json"]


def test_a_view_that_stops_while_it_works_writes_nothing_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The view is closed while it makes the new content. The request that is in hand is
    told that the view has stopped, and the FILE is as it was."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    made = serve.with_the_decision
    stopped = {"problems": ["the view has stopped"]}
    with serving(path) as view:
        Sent(view).until("report")

        def and_closed(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
            new = made(content, sent, now)
            view.close()
            return new

        monkeypatch.setattr(serve, "with_the_decision", and_closed)
        # The view lets go of its pages as it stops. It still answers this request.
        assert decided(view, 1, LOCK) == (503, stopped)
        assert path.read_bytes() == before


def test_a_view_that_stops_waits_for_a_write_that_is_under_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The disk is slow. The view is closed while it writes: it is closed once the write is
    done, the request gets its answer, and nothing is written after that."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    writing, go_on = threading.Event(), threading.Event()
    put = serve.put_into

    def slowly(where: Path, was: bytes, after: bytes) -> None:
        writing.set()
        assert go_on.wait(20)
        put(where, was, after)

    monkeypatch.setattr(serve, "put_into", slowly)
    with serving(path) as view:
        page = Sent(view)
        page.until("report")
        answers: list[tuple[int, Said | None]] = []
        request = threading.Thread(target=lambda: answers.append(decided(view, 1, LOCK)))
        request.start()
        assert writing.wait(20)
        # While the disk works, the view serves its page and tells a new page of the FILE.
        started = time.monotonic()
        assert asked(view, "/")[0] == 200
        assert Sent(view).until("report")[-1]["revision"] == 1
        assert time.monotonic() - started < 10
        # It is told to stop, and waits for the write.
        closing = threading.Thread(target=view.close)
        closing.start()
        closing.join(0.5)
        assert closing.is_alive()
        assert path.read_bytes() == before
        go_on.set()
        closing.join(20)
        request.join(20)
        assert not closing.is_alive()
        assert answers == [(200, {"id": "lock-blue-line"})]
        after = path.read_bytes()
        assert after == with_the_decision(before, LOCK, NOW)[0]
        # The view has stopped: a second DECISION is not written.
        assert (
            view.decide(view.id, 1, {"undoes": "lock-visit", "why": "A slip.", "by": "alex"})[0]
            == 503
        )
        assert path.read_bytes() == after


def test_the_view_never_reads_half_of_what_it_writes_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The disk is slow, and for a while the FILE holds half of the new content. The view
    looks at the FILE ten times a second. It does not look while it writes: its pages are
    told of one new state, the FILE with the DECISION, and of no FILE that is no JSON."""
    path = a_trip(tmp_path)
    put = serve.put_into

    def in_two_halves(where: Path, was: bytes, after: bytes) -> None:
        where.write_bytes(after[: len(after) // 2])
        time.sleep(5 * serve.LOOK)
        where.write_bytes(was)
        put(where, was, after)

    monkeypatch.setattr(serve, "put_into", in_two_halves)
    with serving(path) as view:
        page = Sent(view)
        page.until("report")
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})
        events = page.until("report")
        assert kinds(events) == ["file", "read", "answer", "report"]
        assert {event["revision"] for event in events} == {2}
        assert view.revision == 2


def test_a_view_that_is_told_to_stop_starts_no_write(tmp_path: Path) -> None:
    """A DECISION is ready and waits for the view to finish a look at the FILE. The view is
    told to stop. The DECISION is not written: the view says that it has stopped."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    view = View(path)
    looked(view, path, 1)
    answers: list[tuple[int, dict[str, object]]] = []
    hold = view._writing  # pyright: ignore[reportPrivateUsage]
    hold.acquire()
    try:
        deciding = threading.Thread(target=lambda: answers.append(view.decide(view.id, 1, LOCK)))
        deciding.start()
        time.sleep(0.3)
        stopping = threading.Thread(target=view.close)
        stopping.start()
        time.sleep(0.3)
        # Neither is done: the write waits for the look, and the view waits to let go.
        assert answers == [] and stopping.is_alive()
    finally:
        hold.release()
    deciding.join(20)
    stopping.join(20)
    assert answers == [(503, {"problems": ["the view has stopped"]})]
    assert path.read_bytes() == before


def test_a_state_that_the_view_has_seen_go_by_gets_no_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page shows the first state. An agent writes the FILE, the view reads that, and
    the agent puts the old content back before the view has told its pages. A DECISION for
    the first state comes in: the FILE has what the page shows, and it is two states on."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    theirs = before.replace(b"Museum visit", b"Museum visit, with a guide")
    look = View._look  # pyright: ignore[reportPrivateUsage]
    answers: list[tuple[int, dict[str, object]]] = []
    waited: list[bool] = []

    def and_back(self: View) -> bytes | str:
        now = look(self)
        if now == theirs and not waited:
            put(path, before)
            sending = threading.Thread(target=lambda: answers.append(self.decide(self.id, 1, LOCK)))
            sending.start()
            sending.join(0.5)
            # The DECISION waits: the view has read a state that it has not made known yet.
            waited.append(sending.is_alive())
        return now

    monkeypatch.setattr(View, "_look", and_back)
    # Each new state is made known while the view still holds the lock of its look: no write
    # can start between the look and the word of it.
    about = View._about  # pyright: ignore[reportPrivateUsage]
    held: list[bool] = []

    def and_noted(self: View, kind: str, **said: object) -> dict[str, object]:
        if kind == "file":
            held.append(self._writing.locked())  # pyright: ignore[reportPrivateUsage]
        return about(self, kind, **said)

    monkeypatch.setattr(View, "_about", and_noted)
    with serving(path) as view:
        page = Sent(view)
        page.until("report")
        put(path, theirs)
        while page.until("report")[-1]["revision"] < 3:
            pass
        assert waited == [True]
        assert answers == [(409, CHANGED)]
        assert path.read_bytes() == before
        assert view.revision == 3
        assert held == [True, True, True]


@pytest.mark.skipif(sys.platform == "win32", reason="needs links as on Unix")
def test_a_decision_goes_into_the_file_that_the_name_leads_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The FILE's name is a link. While the view makes the new content, the link is made to
    lead to another file that holds the same, byte for byte. That file is the FILE now, and
    it is in the state that the page shows: the DECISION goes into it, and the first file
    is left as it was."""
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    shutil.copy(STORY / "works.json", first)
    shutil.copy(STORY / "works.json", second)
    before = first.read_bytes()
    path = tmp_path / "trip.json"
    path.symlink_to(first)
    made = serve.with_the_decision

    def and_led_elsewhere(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
        new = made(content, sent, now)
        led_to(path, second)
        return new

    monkeypatch.setattr(serve, "with_the_decision", and_led_elsewhere)
    with serving(path) as view:
        Sent(view).until("report")
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})
        assert first.read_bytes() == before
        assert second.read_bytes() == with_the_decision(before, LOCK, NOW)[0]
        monkeypatch.undo()

        # A file with other content takes the name: that is another state, and no DECISION
        # for the state that the page shows is written into it.
        def and_led_back(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
            new = made(content, sent, now)
            led_to(path, first)
            return new

        monkeypatch.setattr(serve, "with_the_decision", and_led_back)
        page = Sent(view)
        while page.until("report")[-1]["revision"] != 2:
            pass  # the view has not looked at the FILE again yet
        undoing = {"undoes": "lock-blue-line", "why": "A slip.", "by": "alex"}
        assert decided(view, 2, undoing) == (409, CHANGED)
        assert first.read_bytes() == before
        assert second.read_bytes() == with_the_decision(before, LOCK, NOW)[0]


def test_a_write_that_could_not_be_undone_is_not_answered_as_nothing_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = a_trip(tmp_path)

    def damaged(where: Path, was: bytes, after: bytes) -> None:
        raise Damaged("a part of it was written, and the old content could not be put back")

    monkeypatch.setattr(serve, "put_into", damaged)
    with serving(path) as view:
        Sent(view).until("report")
        # The answer names no problems for which nothing was written: it says what happened.
        assert decided(view, 1, LOCK) == (
            500,
            {"damaged": ["a part of it was written, and the old content could not be put back"]},
        )


def test_a_decision_that_takes_a_while_does_not_hold_the_pages_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Making the new content of a long FILE takes a moment. The view serves its pages
    meanwhile, and writes one DECISION at a time."""
    path = a_trip(tmp_path)
    making, go_on = threading.Event(), threading.Event()
    made = serve.with_the_decision

    def slowly(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
        making.set()
        assert go_on.wait(20)
        return made(content, sent, now)

    monkeypatch.setattr(serve, "with_the_decision", slowly)
    with serving(path) as view:
        page = Sent(view)
        page.until("report")
        answers: dict[str, tuple[int, Said | None]] = {}

        def sends(who: str, persons: list[str]) -> threading.Thread:
            request = {"lock": "blue-line", "persons": persons, "by": "alex"}
            thread = threading.Thread(
                target=lambda: answers.update({who: decided(view, 1, request)})
            )
            thread.start()
            return thread

        first = sends("first", ["alex", "sam"])
        assert making.wait(20)
        try:
            # The view serves its page and tells a new page of the FILE while it works.
            started = time.monotonic()
            assert asked(view, "/")[0] == 200
            assert Sent(view).until("report")[-1]["revision"] == 1
            assert time.monotonic() - started < 10
            # A second DECISION waits for the first, and then finds another state of the FILE.
            second = sends("second", ["sam"])
            time.sleep(0.3)
            assert answers == {}
        finally:
            go_on.set()
        first.join(20)
        second.join(20)
        assert answers == {"first": (200, {"id": "lock-blue-line"}), "second": (409, CHANGED)}
        assert json.loads(path.read_bytes())["decisions"][-1]["persons"] == ["alex", "sam"]


def test_the_view_writes_only_what_the_format_takes(tmp_path: Path) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        # What the reader refuses, in the reader's words.
        status, said = decided(view, 1, {"lock": "dinner", "persons": ["alex"], "by": "alex"})
        assert status == 422 and said is not None
        assert said["problems"] == ["/decisions/2: dinner is not an OPTION in this FILE"]
        # A reason that shows nothing: the view says what to do.
        blank = {"undoes": "lock-visit", "why": chr(0x200B), "by": "alex"}
        assert decided(view, 1, blank) == (400, {"problems": [NO_REASON]})
        # What is no LOCK and no DECISION that undoes another: a FACT, a time of the TRIP.
        for other in (
            {"option": "blue-line", "duration": "PT45M"},
            {"trip_starts_at": "2027-05-15T09:00:00-05:00[America/Chicago]"},
            {"lock": "blue-line", "persons": ["alex"], "by": "alex", "id": "mine"},
            # A LOCK that does not say who makes it.
            {"lock": "blue-line", "persons": ["alex"]},
            "lock-blue-line",
            None,
        ):
            assert decided(view, 1, other) == (400, {"problems": [NEITHER]}), other
        assert path.read_bytes() == before
        assert beside(path) == ["trip.json"]


def test_nothing_is_added_to_a_file_that_the_reader_refuses(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes(b'{"persons": []}')
    with serving(path) as view:
        Sent(view).until("refused")
        status, said = decided(view, 1, LOCK)
        assert status == 422 and said is not None and said["problems"]
        assert path.read_bytes() == b'{"persons": []}'


@pytest.mark.parametrize(
    "lines",
    [
        # It does not say which site it comes from.
        {"Origin": None},
        {"Origin": None, "Sec_Fetch_Site": None},
        # It comes from another site, or says so.
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Sec_Fetch_Site": "cross-site"},
        {"Sec_Fetch_Site": "same-site"},
        {"Sec_Fetch_Site": "none"},
        # It reaches this machine under another name.
        {"Host": "evil.example"},
        {"Host": "view.example.org", "Origin": "https://view.example.org"},
        # A browser makes it ahead of its reader.
        {"Sec_Purpose": "prefetch"},
        {"Purpose": "prefetch"},
    ],
    ids=str,
)
def test_the_view_takes_a_decision_only_from_a_page_of_its_own_site(
    lines: dict[str, str | None], tmp_path: Path
) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        status, said, _ = posted(view, asked_to(view, 1, LOCK), lines)
        assert (status, said) == (403, None)
        assert path.read_bytes() == before
        # A browser that says nothing of the kind of its request is one that knows no such line.
        status, said, _ = posted(view, asked_to(view, 1, LOCK), {"Sec_Fetch_Site": None})
        assert (status, said) == (200, {"id": "lock-blue-line"})


def test_a_page_that_came_through_the_gateway_can_send_a_decision(tmp_path: Path) -> None:
    """The owner gave the view one more name. A page under that name comes from a secured site."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path, allowed_host="view.example.org") as view:
        Sent(view).until("report")
        request = asked_to(view, 1, LOCK)
        through = {"Host": "view.example.org", "Origin": "https://view.example.org"}
        # Under that name, the page does not come from this machine's own address, or unsecured.
        for origin in (f"http://127.0.0.1:{port_of(view)}", "http://view.example.org"):
            status, _, _ = posted(view, request, {"Host": "view.example.org", "Origin": origin})
            assert status == 403, origin
        assert path.read_bytes() == before
        status, said, _ = posted(view, request, through)
        assert (status, said) == (200, {"id": "lock-blue-line"})


A_REQUEST = '{"view": "VIEW", "revision": 1, "decision": ' + json.dumps(LOCK) + "}"
NOT_JSON = {"problems": ["a request to add a DECISION is sent as JSON"]}
NO_LENGTH = {"problems": ["a request to add a DECISION says how long it is"]}
TOO_LONG = {"problems": ["the request is too long"]}


@pytest.mark.parametrize(
    ("body", "lines", "status", "said"),
    [
        # What is no request to decide.
        ("{", {}, 400, NO_REQUEST),
        (b"\xff", {}, 400, NO_REQUEST),
        ("[" * 20000 + "]" * 20000, {}, 400, NO_REQUEST),
        (f"[1, {A_REQUEST}]", {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"revision": 1, ', ""), {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"view": "VIEW", ', ""), {}, 400, NO_REQUEST),
        ('{"view": "VIEW", "revision": 1}', {}, 400, NO_REQUEST),
        # The DECISION is one that the view takes. The state is no whole number, or there is more.
        (A_REQUEST.replace('"revision": 1', '"revision": "1"'), {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"revision": 1', '"revision": true'), {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"revision": 1', '"revision": 1.0'), {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"revision": 1', '"revision": 1, "more": 1'), {}, 400, NO_REQUEST),
        # It says something twice: the first time a state that is no more, then the current one.
        (A_REQUEST.replace('"revision": 1', '"revision": 7, "revision": 1'), {}, 400, NO_REQUEST),
        (A_REQUEST.replace('"lock": ', '"lock": "flight", "lock": '), {}, 400, NO_REQUEST),
        # What is not sent as JSON, or says nothing of its length, or is too long.
        (A_REQUEST, {"Content_Type": "text/plain"}, 415, NOT_JSON),
        (A_REQUEST, {"Content_Type": None}, 415, NOT_JSON),
        (A_REQUEST, {"Content_Type": "application/x-www-form-urlencoded"}, 415, NOT_JSON),
        (A_REQUEST, {"Content_Length": "many"}, 411, NO_LENGTH),
        (A_REQUEST, {"Content_Length": "-1"}, 411, NO_LENGTH),
        (A_REQUEST, {"Content_Length": "9" * 5000}, 413, TOO_LONG),
        (" " * 70000, {}, 413, TOO_LONG),
    ],
    ids=[
        "half",
        "no text",
        "nested too deeply",
        "a list",
        "no state",
        "no view",
        "no decision",
        "a state in words",
        "a state that is yes",
        "a state with a fraction",
        "one thing more",
        "a state twice",
        "an option twice",
        "plain text",
        "no kind",
        "a form",
        "a length in words",
        "a length below nothing",
        "a length of five thousand digits",
        "too long",
    ],
)
def test_what_is_no_request_to_decide_is_refused(
    body: str | bytes, lines: dict[str, str | None], status: int, said: Said, tmp_path: Path
) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        content = body if isinstance(body, bytes) else body.replace("VIEW", view.id).encode()
        # The view says what is wrong as JSON, as it says everything about a DECISION.
        assert posted(view, content, lines)[:2] == (status, said)
        assert path.read_bytes() == before
        assert beside(path) == ["trip.json"]
        # The request as it is, sent whole and as JSON, is one that the view takes.
        assert posted(view, A_REQUEST.replace("VIEW", view.id).encode())[0] == 200


def reply_to(view: View, lines: list[str], *pieces: bytes, pause: float = 0.0) -> bytes:
    """What the view answers to a request that is sent as it is, piece after piece, with a
    pause before each piece after the lines. The pieces stop when the view lets go."""
    with socket.create_connection(("127.0.0.1", port_of(view)), timeout=20) as line:
        line.sendall("\r\n".join([*lines, "", ""]).encode())
        for piece in pieces:
            time.sleep(pause)
            try:
                line.sendall(piece)
            except OSError:
                break
        answer = b""
        try:
            while part := line.recv(65536):
                answer += part
        except OSError:
            pass
        return answer


def lines_of(view: View, length: int) -> list[str]:
    own = f"127.0.0.1:{port_of(view)}"
    return [
        "POST /decisions HTTP/1.1",
        f"Host: {own}",
        f"Origin: http://{own}",
        "Content-Type: application/json",
        f"Content-Length: {length}",
    ]


def test_a_request_that_does_not_come_whole_in_time_is_given_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(serve, "PATIENCE", 0.5)
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        whole = json.dumps(asked_to(view, 1, LOCK)).encode()
        # It says that 100 bytes follow, sends one, and then nothing.
        started = time.monotonic()
        answer = reply_to(view, lines_of(view, 100), b"{")
        assert answer.split(b"\r\n")[0].endswith(b"400 Bad Request")
        assert time.monotonic() - started < 10
        # It sends a byte now and then: the time is for the whole request, and not for each byte.
        # The view lets go long before the last of the 40 bytes. What it answers may be lost on
        # the way: bytes that it never read are still coming.
        started = time.monotonic()
        answer = reply_to(view, lines_of(view, len(whole)), *([b" "] * 40), pause=0.1)
        assert answer == b"" or answer.split(b"\r\n")[0].endswith(b"400 Bad Request")
        assert time.monotonic() - started < 3.5
        # It sends a whole DECISION, says that more follows, and ends: that is half a request.
        short = lines_of(view, len(whole) + 10)
        with socket.create_connection(("127.0.0.1", port_of(view)), timeout=20) as line:
            line.sendall("\r\n".join([*short, "", ""]).encode() + whole)
            line.shutdown(socket.SHUT_WR)
            answer = line.recv(65536)
        assert answer.split(b"\r\n")[0].endswith(b"400 Bad Request")
        assert path.read_bytes() == before
        # The view still serves its page, and still takes a DECISION.
        assert asked(view, "/")[0] == 200
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})


def test_the_view_has_a_few_requests_in_hand_at_a_time_and_no_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        # As many requests as the view takes at once are in hand.
        for _ in range(serve.AT_ONCE):
            assert view.in_hand.acquire(blocking=False)
        busy = {"problems": ["the view is busy with other requests"]}
        assert decided(view, 1, LOCK) == (503, busy)
        assert path.read_bytes() == before
        # One of them is done: the view takes the next. That one is in hand until it has its
        # answer: while the view makes its DECISION ready, and while it sends the answer,
        # none is free.
        view.in_hand.release()
        made = serve.with_the_decision
        answer = serve._Asked._answer  # pyright: ignore[reportPrivateUsage]
        free: list[tuple[str, bool]] = []

        def and_looks(content: bytes, sent: object, now: int) -> tuple[bytes, str]:
            free.append(("making", view.in_hand.acquire(blocking=False)))
            return made(content, sent, now)

        def and_looks_too(self: Any, status: int, said: dict[str, object]) -> None:
            free.append(("answering", view.in_hand.acquire(blocking=False)))
            answer(self, status, said)

        monkeypatch.setattr(serve, "with_the_decision", and_looks)
        monkeypatch.setattr(serve._Asked, "_answer", and_looks_too)  # pyright: ignore[reportPrivateUsage]
        assert decided(view, 1, {"lock": "dinner", "persons": ["alex"], "by": "alex"})[0] == 422
        # The view lets go of a request just after it has sent the answer, so the answer
        # can come before the place is free again.
        until_free(view)
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})
        assert free == [("making", False), ("answering", False)] * 2
        for _ in range(serve.AT_ONCE - 1):
            view.in_hand.release()


def test_a_view_that_has_stopped_says_so_and_not_that_it_is_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A request has reached the view, and the view is told to stop before it takes the
    request in hand. The view has stopped, and says that: with a place free for the request,
    and with none."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    from_the_page = serve._Asked._from_the_page  # pyright: ignore[reportPrivateUsage]
    places = [0, serve.AT_ONCE]

    def and_then_stopped(self: Any, view: View) -> bool:
        found = from_the_page(self, view)
        with view.changed:
            view.closed = True
        for _ in range(places.pop(0)):
            assert view.in_hand.acquire(blocking=False)
        return found

    monkeypatch.setattr(serve._Asked, "_from_the_page", and_then_stopped)  # pyright: ignore[reportPrivateUsage]
    for _ in range(2):
        with serving(path) as view:
            Sent(view).until("report")
            assert decided(view, 1, LOCK) == (503, {"problems": ["the view has stopped"]})
            assert path.read_bytes() == before
    assert places == []


def test_the_view_listens_on_for_a_moment_after_each_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The view answers some requests before it has read all that they sent. A connection
    that is closed with bytes unread can lose the answer on its way. So after each answer the
    view says that it has no more to send, and reads what still comes."""
    path = a_trip(tmp_path)
    let_go = serve._Asked._let_go  # pyright: ignore[reportPrivateUsage]
    ended: list[str] = []

    def and_noted(self: Any) -> None:
        ended.append(self.path)
        let_go(self)

    monkeypatch.setattr(serve._Asked, "_let_go", and_noted)  # pyright: ignore[reportPrivateUsage]
    with serving(path) as view:
        Sent(view).until("report")
        # One that it refuses unread, one that is no request, and one that it writes.
        assert posted(view, asked_to(view, 1, LOCK), {"Origin": None})[0] == 403
        assert posted(view, b"{", path="/decisions?first")[0] == 400
        assert decided(view, 1, LOCK)[0] == 200
        # The answer is on its way before the view lets go of the request, so the last one
        # can come a moment after its answer.
        deadline = time.monotonic() + 10
        while len(ended) < 3:
            assert time.monotonic() < deadline, "the view did not let go of each request"
            time.sleep(0.01)
        assert ended == ["/decisions", "/decisions?first", "/decisions"]
    # The way it lets go: the other side is told that no more comes, and what it still
    # sends is read, up to the end or for a moment.
    here, there = socket.socketpair()

    class Asked:
        connection = here
        wfile = here.makefile("wb")

    def more_and_done() -> None:
        there.sendall(b"x" * 5000)
        assert there.recv(100) == b""  # the view has said that it sends no more
        there.sendall(b"y" * 5000)
        there.shutdown(socket.SHUT_WR)

    sending = threading.Thread(target=more_and_done)
    sending.start()
    started = time.monotonic()
    request: Any = Asked()
    let_go(request)
    sending.join(20)
    assert time.monotonic() - started < serve.LINGER
    # Everything that was sent has been read: nothing is left for the close to break on.
    here.setblocking(False)
    assert here.recv(100) == b""
    here.close()
    there.close()


def test_json_that_this_python_cannot_read_for_its_depth_is_no_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Python can give up on JSON that is nested very deeply, in a way of its own. The view
    answers that like anything else that is no request, and stays up."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    read = json.loads

    def gives_up(text: str | bytes, **how: Any) -> object:
        # Every reader of JSON in this test goes through here: only the request gives up.
        if isinstance(text, str) and text.startswith("[[[["):
            raise RecursionError("maximum recursion depth exceeded")
        return read(text, **how)

    monkeypatch.setattr(serve.json, "loads", gives_up)
    with serving(path) as view:
        Sent(view).until("report")
        assert posted(view, b"[[[[1]]]]")[:2] == (400, NO_REQUEST)
        assert path.read_bytes() == before
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})


def test_a_request_says_once_what_it_sends_and_can_write_its_length_with_zeros(
    tmp_path: Path,
) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        whole = json.dumps(asked_to(view, 1, LOCK)).encode()
        lines = lines_of(view, len(whole))
        # Two words on what kind of content it sends, or on its length: the view says as JSON
        # that this is no request. It knows that the request comes from its own site.
        for twice in ("Content-Type: text/plain", f"Content-Length: {len(whole) + 1}"):
            answer = reply_to(view, [*lines, twice], whole)
            head, _, said = answer.partition(b"\r\n\r\n")
            assert head.split(b"\r\n")[0].endswith(b"400 Bad Request"), twice
            assert b"Content-Type: application/json" in head, twice
            assert json.loads(said) == NO_REQUEST, twice
        assert path.read_bytes() == before
        # A length with zeros before it is the same length.
        padded = [*lines[:-1], f"Content-Length: {len(whole):09d}"]
        answer = reply_to(view, padded, whole)
        assert answer.split(b"\r\n")[0].endswith(b"200 OK")
        assert json.loads(answer.partition(b"\r\n\r\n")[2]) == {"id": "lock-blue-line"}


def test_a_decision_is_sent_to_one_address_in_one_way(tmp_path: Path) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    with serving(path) as view:
        Sent(view).until("report")
        request = asked_to(view, 1, LOCK)
        nowhere = {"problems": ["the view takes a DECISION at /decisions, and nowhere else"]}
        for other in ("/", "/events", "/trip.json", "/decisions/1", "/decision"):
            assert posted(view, request, path=other)[:2] == (404, nowhere), other
        for how in ("GET", "PUT", "DELETE", "PATCH"):
            assert posted(view, request, how=how)[0] in {404, 501}, how
        assert path.read_bytes() == before
        # A question mark and what follows it are no part of the address.
        assert posted(view, request, path="/decisions?now")[0] == 200


@pytest.mark.skipif(sys.platform == "win32", reason="needs permissions as on Unix")
def test_a_file_that_cannot_be_written_stays_as_it_was(tmp_path: Path) -> None:
    path = a_trip(tmp_path)
    before = path.read_bytes()
    path.chmod(0o400)
    if os.access(path, os.W_OK):
        pytest.skip("this user can write any file")
    with serving(path) as view:
        Sent(view).until("report")
        cannot = {"problems": ["the FILE could not be written: Permission denied"]}
        assert decided(view, 1, LOCK) == (500, cannot)
        assert path.read_bytes() == before
        assert beside(path) == ["trip.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="needs links and permissions as on Unix")
def test_the_file_stays_the_same_file_with_all_that_belongs_to_it(tmp_path: Path) -> None:
    """The FILE has a second name, and only its owner may read it. A DECISION is written into
    the file itself: it is the same file under both names, with the same permissions, and
    nothing is made beside it."""
    path = a_trip(tmp_path)
    before = path.read_bytes()
    os.link(path, tmp_path / "copy.json")
    path.chmod(0o600)
    was = path.stat()
    with serving(path) as view:
        Sent(view).until("report")
        assert decided(view, 1, LOCK) == (200, {"id": "lock-blue-line"})
    after = with_the_decision(before, LOCK, NOW)[0]
    assert (path.read_bytes(), (tmp_path / "copy.json").read_bytes()) == (after, after)
    now = path.stat()
    assert (now.st_dev, now.st_ino, now.st_mode, now.st_uid, now.st_gid, now.st_nlink) == (
        was.st_dev,
        was.st_ino,
        was.st_mode,
        was.st_uid,
        was.st_gid,
        2,
    )
    assert beside(path) == ["copy.json", "trip.json"]
