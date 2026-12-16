"""The program behind ``agloe view FILE``: it serves the page and checks the FILE as it changes.

It listens on this machine only, and serves the page, the page's own files, and what the page
is to show. It writes one thing: a DECISION that a person makes on its page, into the FILE.
It answers a browser that asks for this machine by its own address. Its owner can give it one
more name to answer under: the name of a gateway of their own, which passes requests on to
it. The view has no sign-in, so such a gateway needs one.

A state of the FILE is its content at one look. Each new state gets a number, its revision, and
every event that a page is sent names the revision it is about. So a page can never take an
answer on one state of the FILE for an answer on another. The COMPILER checks each state in a
process of its own, from the content that was seen, and a check that is still running when the
FILE changes is ended.

A page sends a DECISION with the name of the view that it hears and the revision that it shows.
The view adds it only where that revision is the current one, where the regular file that the
view opens by the FILE's name holds the content of that state when the view reads it for the
last time, and where the reader that the COMPILER uses takes the FILE with the DECISION. Then
it sees the change as it sees every change.

The view takes such a request only where the request says that it comes from the view's own
site. A browser says that of every page truthfully, so a page of another site cannot make the
view write. Under the name of a gateway, every page that the gateway serves under that name
counts as the view's. Another program on this machine can say what it likes, and the view has
no sign-in. The view writes with the rights of whoever started it: on a machine that several
people use, another of them can add a DECISION through it, as they can read the FILE through
it.
"""

import contextlib
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import socketserver
import stat
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, cast

from agloe.view.trip import holds
from agloe.view.write import Changed, Damaged, Faulty, Refused, put_into, with_the_decision

if TYPE_CHECKING:
    # Only the name of the type is needed here. The check itself runs in a process of its own.
    from agloe.view.check import Event

PAGE = (
    "index.html",
    "view.css",
    "view.js",
    "state.js",
    "calendar.js",
    "lines.js",
    "strip.js",
    "named.js",
    "wants.js",
    "times.js",
    "options.js",
    "who.js",
    "capabilities.js",
    "ways.js",
    "persons.js",
    "rights.js",
    "money.js",
    "budgets.js",
    "objects.js",
    "places.js",
    "open.js",
)  # the page and its files
NEEDED = PAGE[:4]  # those that the answer and the report need: the page shows them without the rest
KINDS = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
LOOK = 0.1  # seconds between two looks at the FILE, and at whether the view is closed
QUIET = 15.0  # seconds after which a page with nothing new is told that the view is still there
LONGEST = 1e9  # seconds: no check takes this long, and a page can still write the number
MOST = 64 * 1024  # bytes: no request to add a DECISION is longer
LINGER = 1.0  # seconds that the view still listens to a request that it has answered
PATIENCE = 10.0  # seconds that the view waits for the whole of such a request
AT_ONCE = 8  # such requests that the view has in hand at one time
# What the view says where a page sends a DECISION for a state of the FILE that is no more.
CHANGED = "the FILE is no longer as the page shows it"
STOPPED = "the view has stopped"
BUSY = "the view is busy with other requests"
NO_REQUEST = "this is no request to add a DECISION"
NOT_JSON = "a request to add a DECISION is sent as JSON"
NO_LENGTH = "a request to add a DECISION says how long it is"
TOO_LONG = "the request is too long"
NOWHERE_ELSE = "the view takes a DECISION at /decisions, and nowhere else"
# The lines that a request says once at most: where it goes, where it comes from, what it is.
_ONCE = (
    *("Host", "Origin", "Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-Dest"),
    *("Sec-Purpose", "Purpose"),
)
# What a request to add a DECISION says once at most about what it sends.
_ONCE_MORE = ("Content-Type", "Content-Length")
# The name of a host, with a port or without, as a browser sends it: parts of letters, digits
# and hyphens with dots between them, and no part that starts or ends with a hyphen. A name
# can end in a dot, and a browser then sends it with the dot.
_PART = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"({_PART}(?:\.{_PART})*)(\.?)(?::0*([0-9]{{1,5}}))?")
_LONGEST_NAME = 253  # letters and dots: the names of the internet are no longer
# A name whose last part is a number is an address made of numbers to a browser. It rewrites
# such an address, or refuses it. So the view takes one only as a browser writes it.
_A_NUMBER = re.compile(r"[0-9]+|0x[0-9a-f]*")
# The port that a browser leaves out of what it sends over a secured line.
_USUAL = 443
# The ports from 1024 up that browsers refuse to open a page on: the bad ports of the Fetch
# Standard.
REFUSED_BY_BROWSERS = frozenset(
    {1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061, 6000, 6566}
    | {6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080}
)
# The rest of those bad ports. The view never serves on a port below 1024. A gateway can.
_REFUSED_FOR_A_GATEWAY = REFUSED_BY_BROWSERS | frozenset(
    {0, 1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53, 69, 77, 79, 87, 95}
    | {101, 102, 103, 104, 109, 110, 111, 113, 115, 117, 119, 123, 135, 137, 139, 143, 161}
    | {179, 389, 427, 465, 512, 513, 514, 515, 526, 530, 531, 532, 540, 548, 554, 556, 563}
    | {587, 601, 636, 989, 990, 993, 995}
)
ANSWERS = {"FEASIBLE", "INFEASIBLE", "UNDETERMINED"}
# What a check can say, and what each of its events must hold. A check ends with one of ENDS.
SHAPES: dict[str, dict[str, type | tuple[type, ...]]] = {
    "read": {},
    "answer": {"answer": str, "seconds": (int, float)},
    "report": {"answer": str, "json": dict, "text": str, "seconds": (int, float)},
    "refused": {"problems": list},
    "unwritable": {},
}
ENDS = {"report", "refused", "unwritable"}
WITH_A_TRIP = {"read", "report"}  # the events that come with the TRIP as a page draws it
# The page loads nothing from any other host, sends nothing to one, and sits in no other page.
POLICY = "default-src 'self'; frame-ancestors 'none'"


def _static() -> dict[str, tuple[str, bytes]]:
    """The page and its files, each by the path a browser asks for: its kind and its content.

    A file that the answer and the report do not need is left out where it cannot be read. The
    page then shows them without the calendar, or with no line tied, and says so.
    """
    parts: dict[str, tuple[str, bytes]] = {}
    folder = resources.files("agloe.view").joinpath("static")
    for name in PAGE:
        try:
            content = folder.joinpath(name).read_bytes()
        except OSError:
            if name in NEEDED:
                raise
            continue
        parts[f"/{name}"] = (f"{KINDS[Path(name).suffix]}; charset=utf-8", content)
    parts["/"] = parts.pop("/index.html")
    return parts


def _stated_once(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """One record of a request as JSON. A name that is there twice is no request."""
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("a name is there twice")
    return record


def _no_number(name: str) -> object:
    raise ValueError(f"{name} is not a JSON value")


def _finite(written: str) -> float:
    """A number as JSON writes it. One too large to hold is no number that a page can read."""
    number = float(written)
    if not math.isfinite(number):
        raise ValueError(f"{written} is too large a number")
    return number


def _without_its_trip(line: bytes) -> object:
    """What a check printed, without the TRIP, where the line is no event as it stands.

    What is wrong may be in the TRIP alone: a number that no page can read. The rest is then
    read again as strictly as any event. Raises ValueError where the rest is no event either.
    """
    loose: object = json.loads(line.decode())
    if not isinstance(loose, dict) or cast("Event", loose).get("kind") not in WITH_A_TRIP:
        raise ValueError("a check printed something that is no event")
    rest = {name: held for name, held in cast("Event", loose).items() if name != "trip"}
    again = json.dumps(rest, allow_nan=False)
    return json.loads(again, parse_constant=_no_number, parse_float=_finite)


def _said(line: bytes) -> Event:
    """One line that a check printed, as the event it is. Raises ValueError where it is none.

    An event is passed on only if it holds all that a page reads from it, so that no page is
    ever left with half an event.

    A report is whole without the TRIP that the calendar draws. So a report comes with its TRIP
    where that is one a page can draw, and with none where it is not: what is wrong with a
    calendar never costs the reader the report. So it is with the TRIP that the check sends as
    soon as it has read the FILE: that one says that it has no report.
    """
    try:
        said: object = json.loads(line.decode(), parse_constant=_no_number, parse_float=_finite)
    except ValueError:
        said = _without_its_trip(line)
    if not isinstance(said, dict):
        raise ValueError("a check printed something that is no event")
    event = cast("Event", said)
    kind = event.get("kind")
    trip = event.pop("trip", None) if kind in WITH_A_TRIP else None
    shape = SHAPES.get(kind) if isinstance(kind, str) else None
    if shape is None or set(event) != {"kind", *shape}:
        raise ValueError("a check printed something that is no event")
    for name, kinds in shape.items():
        if isinstance(event[name], bool) or not isinstance(event[name], kinds):
            raise ValueError("a check printed an event that does not hold what it must")
    if "answer" in event and event["answer"] not in ANSWERS:
        raise ValueError("a check printed an answer that is none of the three")
    seconds = event.get("seconds")
    if isinstance(seconds, int | float) and not 0 <= seconds < LONGEST:
        raise ValueError("a check printed a length of time that is none")
    if "json" in event and cast("Event", event["json"]).get("answer") != event["answer"]:
        raise ValueError("a check printed a report with another answer than its own")
    if "problems" in event and not all(
        isinstance(problem, str) for problem in cast("list[object]", event["problems"])
    ):
        raise ValueError("a check printed a problem that is no text")
    if kind == "report":
        planned = cast("Event", trip).get("itinerary") if holds(trip) else None
        event["trip"] = trip if planned is (event["answer"] == "FEASIBLE") else None
    if kind == "read":
        # The TRIP of a FILE that has no report yet says so.
        event["trip"] = trip if holds(trip) and cast("Event", trip)["itinerary"] is None else None
    return event


def now() -> int:
    """The time now, in whole seconds since 1970: when a DECISION that a page sends is made."""
    return int(time.time())


class NotAHost(ValueError):
    """What was given as one more name for the view is no name of a host."""


def _named(name: str) -> tuple[str, int | None]:
    """One more name for the view, as a browser sends it: in small letters, and its port
    where it has one.

    The view takes the name of a host in letters, digits, hyphens and dots, or an address
    of four numbers, with a port or without. It raises NotAHost for anything else, and for
    a port that browsers refuse to open a page on. So nothing that is given as a name can
    match a request that it was not meant for. An address of the newer kind, in brackets, is
    not taken.
    """
    found = _HOST.fullmatch(name.lower()) if name.isascii() else None
    if found is not None and len(found[1]) <= _LONGEST_NAME:
        host, port = found[1] + found[2], None if found[3] is None else int(found[3])
        whole = True
        if _A_NUMBER.fullmatch(found[1].rsplit(".", 1)[-1]):
            # An address made of numbers: four numbers up to 255, with no dot after them.
            whole = False
            with contextlib.suppress(ValueError):
                whole = str(ipaddress.IPv4Address(host)) == host
        if whole and port in _REFUSED_FOR_A_GATEWAY:
            raise NotAHost(
                f"{name!r}: port {port} is on the list of ports that browsers refuse to open "
                "a page on, the blocked ports of the Fetch Standard"
            )
        if whole and (port is None or 1 <= port <= 65535):
            return host, port
    raise NotAHost(
        f"{name!r} is no name that the view can answer under: give the name of a host, like "
        "view.example.org, or an address of four numbers, like 10.0.0.5, with the port after "
        "a colon where the gateway has one"
    )


class View:
    """The view of one FILE. ``serve`` runs it until ``close``. ``address`` is where the page is.

    ``python`` is the Python that runs each check. ``allowed_host`` is one more name that the
    view answers under: the name of a gateway that passes requests on to it.
    """

    def __init__(
        self,
        path: Path,
        port: int = 0,
        python: str = sys.executable,
        allowed_host: str | None = None,
    ) -> None:
        self.path = path
        self.python = python
        # The name is looked at before the view takes a port, so a bad one holds nothing.
        self._gateway = None if allowed_host is None else _named(allowed_host)
        self.allowed_host: str | None = None
        if self._gateway is not None:
            name, at = self._gateway
            self.allowed_host = name if at is None else f"{name}:{at}"
        self._server = _listening(port)
        self._server.view = self
        self._server.timeout = LOOK
        self._port = int(self._server.server_address[1])
        self.address = f"http://127.0.0.1:{self._port}/"
        # A name of its own, so that a page can tell this view from one that served the same
        # address before it. The page keeps nothing that another view told it.
        self.id = secrets.token_hex(8)
        self.static = _static()
        self.changed = threading.Condition()
        self.revision = 0  # counts the states of the FILE that have been seen
        # The FILE at the last look: its content, or why it could not be read.
        self.seen: bytes | str | None = None
        self.events: list[Event] = []  # what a page is told about the FILE as it is now
        self.pages: set[socket.socket] = set()  # the connections that are open
        self.closed = False
        self._deciding = threading.Lock()  # one DECISION is made ready at a time
        # Held while the view writes the FILE, while it looks at it, and while it stops. So
        # the view never reads half of what it writes itself, no state comes between its
        # last check and its write, and a view that has stopped writes nothing more.
        self._writing = threading.Lock()
        # The requests to add a DECISION that the view has in hand: a few, and no more.
        self.in_hand = threading.BoundedSemaphore(AT_ONCE)
        self._serving = False
        self._check: subprocess.Popen[bytes] | None = None

    def sites(self) -> dict[str, set[str]]:
        """Each name by which a browser reaches the view, with the sites that its page can say
        it comes from.

        A browser on this machine reaches the view by the address of this machine. Where the
        owner has given one more name, a browser reaches it by that name too, through the
        gateway that has the name. The gateway speaks to browsers over a secured line, so
        a page that came through it says that it comes from one. A browser leaves the usual
        port of such a line, 443, out of what it sends.
        """
        own = (f"127.0.0.1:{self._port}", f"localhost:{self._port}")
        sites = {host: {f"http://{host}"} for host in own}
        if self._gateway is not None:
            name, port = self._gateway
            sent = name if port is None or port == _USUAL else f"{name}:{port}"
            sites.setdefault(sent, set()).add(f"https://{sent}")
        return sites

    def serve(self) -> None:
        """Serve the page and watch the FILE, until ``close`` or until the command is stopped.

        However it ends, it ends the check that is running, lets every page go, and gives the
        port back, before it returns.
        """
        watching: threading.Thread | None = None
        try:
            self._serving = True
            watching = threading.Thread(target=self._watch, daemon=True)
            watching.start()
            # One request at a time is taken up, so that the view sees soon that it is closed.
            while not self.closed:
                self._server.handle_request()
        finally:
            self._stop()
            self._server.server_close()
            if watching is not None and watching.is_alive():
                watching.join()

    def close(self) -> None:
        """Stop the view. ``serve`` returns soon after, from whichever thread it runs in."""
        self._stop()
        if not self._serving:
            self._server.server_close()

    def _stop(self) -> None:
        with self.changed:
            self.closed = True
            self._end_the_check()
            pages = list(self.pages)
            self.changed.notify_all()
        # From here on no write starts. One that is under way is done before the view lets go.
        with self._writing:
            pass
        for page in pages:
            # A page that is slow to read, or that has sent half a request, holds a thread.
            with contextlib.suppress(OSError):
                page.shutdown(socket.SHUT_RDWR)

    def news(self, revision: int, sent: int) -> tuple[int, int, list[Event]] | None:
        """What to send next to a page that has had ``sent`` events of the state ``revision``.

        Waits until there is something, or until it is time to say that the view is still
        there. Gives the revision of the FILE now, how many of its events the page will then
        have had, and the events to send. Gives None once the view is closed.
        """
        with self.changed:
            self.changed.wait_for(
                lambda: self.closed or self.revision != revision or len(self.events) > sent, QUIET
            )
            if self.closed:
                return None
            if self.revision != revision:
                sent = 0
            fresh = self.events[sent:]
            return self.revision, sent + len(fresh), fresh

    def _look(self) -> bytes | str:
        """The content of the FILE now, or the reason why it cannot be read.

        Only a regular file is read. Whatever else has the FILE's name is opened without
        waiting for it, so a pipe with nobody writing to it cannot hold the view up.
        """
        try:
            # Where the system has no way to open without waiting, it has no such pipes either.
            how = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
            opened = os.open(self.path, how)
        except OSError as problem:
            return problem.strerror or str(problem)
        try:
            if not stat.S_ISREG(os.fstat(opened).st_mode):
                return "It is not a regular file"
            with open(opened, "rb", closefd=False) as file:
                return file.read()
        except OSError as problem:
            return problem.strerror or str(problem)
        finally:
            os.close(opened)

    def _watch(self) -> None:
        """Check the FILE now, and again each time its content is another than at the last look.

        A new state is announced to the pages in the same step that makes it the current one,
        so no page is ever told of a state with nothing said about which FILE it is.
        """
        while True:
            # What a look finds is made known before a write can start: a DECISION is never
            # written for a state that the view has already seen go by.
            with self._writing:
                now = self._look()
                with self.changed:
                    if self.closed:
                        return
                    if now != self.seen:
                        self.seen = now
                        self.revision += 1
                        self._end_the_check()
                        self.events = [self._about("file", name=self.path.name, view=self.id)]
                        if isinstance(now, str):
                            self.events.append(self._about("unreadable", problem=now))
                        else:
                            check = threading.Thread(target=self._run, args=(self.revision, now))
                            check.daemon = True
                            check.start()
                        self.changed.notify_all()
            with self.changed:
                if self.closed:
                    return
                self.changed.wait(LOOK)

    def decide(self, view: object, revision: object, sent: object) -> tuple[int, dict[str, object]]:
        """Add a DECISION that a page sends to the FILE, where the FILE is as that page shows it.

        ``view`` is the name of the view that the page hears, ``revision`` is the state of the
        FILE that the page shows, and ``sent`` is the DECISION: a LOCK, or one that undoes
        another. Gives the status for the answer and what to say: the id that the DECISION
        got, or the problems for which nothing was written, or, where a write failed halfway
        and could not be undone, what is ``damaged``.

        The DECISION is written only where the page hears this view and shows the current
        state of the FILE. A view that served the same address before has states with the
        same numbers, and its page is the page of another FILE. The new content is made from
        the content of that state: the old with one record more, checked by the reader that
        the COMPILER uses. Then the view takes the lock that it holds for every look at the
        FILE, so that no new state can come in between. It checks that it is still open and
        that the state is still the current one, and writes into the file that the FILE's
        name leads to, where that file holds the content of the state. The pages are not
        held up while the new content is made, or while the disk works. The view sees the
        change at its next look.
        """
        with self._deciding:
            with self.changed:
                if self.closed:
                    return HTTPStatus.SERVICE_UNAVAILABLE, {"problems": [STOPPED]}
                was = self.seen
                if view != self.id or revision != self.revision or was is None:
                    return HTTPStatus.CONFLICT, {"problems": [CHANGED]}
            if isinstance(was, str):
                return HTTPStatus.CONFLICT, {"problems": [f"the FILE cannot be read: {was}"]}
            try:
                after, given = with_the_decision(was, sent, now())
                with self._writing:
                    with self.changed:
                        if self.closed:
                            return HTTPStatus.SERVICE_UNAVAILABLE, {"problems": [STOPPED]}
                        if revision != self.revision:
                            return HTTPStatus.CONFLICT, {"problems": [CHANGED]}
                    put_into(self.path, was, after)
            except Refused as refused:
                status = (
                    HTTPStatus.UNPROCESSABLE_CONTENT
                    if refused.by_the_format
                    else HTTPStatus.BAD_REQUEST
                )
                return status, {"problems": list(refused.problems)}
            except Changed:
                return HTTPStatus.CONFLICT, {"problems": [CHANGED]}
            except Faulty:
                wrong = "the view made a mistake and wrote nothing"
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"problems": [wrong]}
            except Damaged as problem:
                # The one answer that does not say that nothing was written.
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"damaged": [str(problem)]}
            except OSError as problem:
                why = problem.strerror or str(problem)
                wrong = f"the FILE could not be written: {why}"
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"problems": [wrong]}
            return HTTPStatus.OK, {"id": given}

    def _about(self, kind: str, **said: object) -> Event:
        """An event about the state of the FILE that is the current one."""
        return {"kind": kind, "revision": self.revision, **said}

    def _run(self, revision: int, content: bytes) -> None:
        """One check of one state of the FILE, in a process of its own.

        What the check says is passed on while that state is the current one. A check ends with
        a report, with the problems of a FILE that has none, or with a report that cannot be
        written. A check that ends any other way has stopped, and the pages are told so.
        """
        with self.changed:
            if revision != self.revision or self.closed:
                return
            try:
                check = subprocess.Popen(
                    [self.python, "-m", "agloe.view.check"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
            except OSError:
                self.events.append(self._about("stopped"))
                self.changed.notify_all()
                return
            self._check = check
        assert check.stdin is not None
        assert check.stdout is not None
        ended = False
        try:
            check.stdin.write(content)
            check.stdin.close()
            for line in check.stdout:
                event = _said(line)
                with self.changed:
                    if revision != self.revision or self.closed:
                        return
                    self.events.append({**event, "revision": revision})
                    self.changed.notify_all()
                    ended = event["kind"] in ENDS
        except OSError, ValueError:
            # The check was ended while it wrote, or it printed something that is no event.
            ended = False
        finally:
            check.kill()
            check.stdout.close()
            check.wait()
            with self.changed:
                if revision == self.revision and not self.closed and not ended:
                    self.events.append(self._about("stopped"))
                    self.changed.notify_all()

    def _end_the_check(self) -> None:
        if self._check is not None:
            self._check.kill()
            self._check = None


class _Server(ThreadingHTTPServer):
    # A browser loads the modules together, with an event stream already open.
    # Allow the requests for a whole page to arrive before the first is accepted.
    request_queue_size = len(PAGE) + 1
    daemon_threads = True
    view: View

    def server_bind(self) -> None:
        """Take the port, and ask the system for no name.

        Python's server looks up a name for its address as it starts. The view never uses that
        name, and on some machines the answer takes seconds.
        """
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def _listening(port: int) -> _Server:
    """A server on this port of this machine, or on a free port where the port is 0.

    Raises ValueError for a port that the view does not serve, and OSError where the port
    cannot be had. A free port is one that browsers open: one that they refuse is held until
    another is found, so that the system does not offer it again.
    """
    if port != 0 and not 1024 <= port <= 65535:
        raise ValueError(f"{port} is no port for the view: give one from 1024 to 65535")
    if port in REFUSED_BY_BROWSERS:
        raise ValueError(f"browsers refuse to open a page on port {port}")
    refused: list[_Server] = []
    try:
        for _ in range(len(REFUSED_BY_BROWSERS) + 1):
            server = _Server(("127.0.0.1", port), _Asked)
            if server.server_address[1] not in REFUSED_BY_BROWSERS:
                return server
            refused.append(server)
        raise OSError("the system offers no free port that browsers open")
    finally:
        for server in refused:
            server.server_close()


class _Asked(BaseHTTPRequestHandler):
    """One request of a browser: the page, one of its files, or what the page is to show."""

    server: _Server  # pyright: ignore[reportIncompatibleVariableOverride]

    def setup(self) -> None:
        super().setup()
        view = self.server.view
        with view.changed:
            if view.closed:
                # The view closed while this connection was on its way in. It is let go at once.
                with contextlib.suppress(OSError):
                    self.connection.shutdown(socket.SHUT_RDWR)
            else:
                view.pages.add(self.connection)

    def finish(self) -> None:
        view = self.server.view
        with view.changed:
            view.pages.discard(self.connection)
        super().finish()

    def log_message(self, format: str, *args: object) -> None:
        """Nothing is logged: a FILE can hold what its PERSONs would rather keep to themselves."""

    def do_GET(self) -> None:
        view = self.server.view
        # A request that names two hosts, or says twice where it comes from, is no request.
        if any(len(self.headers.get_all(name) or []) > 1 for name in _ONCE):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        path = self.path.split("?", 1)[0]
        if not self._for_the_view(view, path):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if path == "/events":
            self._tell(view)
        elif path in view.static:
            kind, content = view.static[path]
            self._begin(kind, len(content))
            self.wfile.write(content)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        """A DECISION that a page of this view sends, to be added to the FILE.

        It is sent as JSON: the name of the view that the page hears, the state of the FILE
        that the page shows, by its number, and the DECISION. The answer is JSON too: the id
        that the DECISION got, or the problems for which nothing was written, or what is
        damaged where a write failed halfway and could not be undone.
        """
        try:
            self._take(self.server.view)
        finally:
            self._let_go()

    def _let_go(self) -> None:
        """End a request that sent something, so that its answer arrives.

        The view answers some requests before it has read all that they sent. A system that
        closes a connection with bytes still unread tells the other side that the connection
        broke, and the answer can be lost on the way. So the view says that it has no more to
        send, and reads what still comes for a moment, before it closes.
        """
        with contextlib.suppress(OSError):
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            late, left = time.monotonic() + LINGER, 2 * MOST
            while left > 0 and (wait := late - time.monotonic()) > 0:
                self.connection.settimeout(wait)
                came = self.connection.recv(left)
                if not came:
                    break
                left -= len(came)

    def _take(self, view: View) -> None:
        """Answer a request to add a DECISION."""
        if any(len(self.headers.get_all(name) or []) > 1 for name in _ONCE):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        if not self._from_the_page(view):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if self.path.split("?", 1)[0] != "/decisions":
            return self._answer(HTTPStatus.NOT_FOUND, {"problems": [NOWHERE_ELSE]})
        if any(len(self.headers.get_all(name) or []) > 1 for name in _ONCE_MORE):
            return self._answer(HTTPStatus.BAD_REQUEST, {"problems": [NO_REQUEST]})
        if self.headers.get_content_type() != "application/json":
            return self._answer(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"problems": [NOT_JSON]})
        length = (self.headers.get("Content-Length") or "").strip(" \t")
        if not (length.isascii() and length.isdigit()):
            return self._answer(HTTPStatus.LENGTH_REQUIRED, {"problems": [NO_LENGTH]})
        # A length can be written with zeros before it. One of many digits is too long.
        length = length.lstrip("0") or "0"
        if len(length) > len(str(MOST)) or int(length) > MOST:
            return self._answer(HTTPStatus.CONTENT_TOO_LARGE, {"problems": [TOO_LONG]})
        # A request is in hand from here until it has its answer: while it is read, while
        # it waits for the one before it, while its DECISION is written, and while the
        # answer is sent.
        # A view that stops lets go of its pages. A request to add a DECISION is no page: it
        # is told what became of its DECISION, also by a view that has just stopped, and also
        # where the view does not take it in hand. So it is taken from the pages in the step
        # in which the view takes it in hand, or does not.
        with view.changed:
            stopped = view.closed
            taken = view.in_hand.acquire(blocking=False)
            view.pages.discard(self.connection)
        if not taken:
            why = STOPPED if stopped else BUSY
            return self._answer(HTTPStatus.SERVICE_UNAVAILABLE, {"problems": [why]})
        try:
            self._answer(*self._decided(view, self._body(int(length))))
        finally:
            view.in_hand.release()

    def _decided(self, view: View, body: bytes | None) -> tuple[int, dict[str, object]]:
        """What the view answers to a request to add a DECISION that sent this."""
        try:
            if body is None:
                raise ValueError("the request did not come whole in time")
            asked: object = json.loads(body.decode("utf-8"), object_pairs_hook=_stated_once)
        except ValueError, RecursionError:
            return HTTPStatus.BAD_REQUEST, {"problems": [NO_REQUEST]}
        said = cast("dict[object, object]", asked) if isinstance(asked, dict) else {}
        revision = said.get("revision")
        if set(said) != {"view", "revision", "decision"} or type(revision) is not int:
            return HTTPStatus.BAD_REQUEST, {"problems": [NO_REQUEST]}
        return view.decide(said["view"], revision, said["decision"])

    def _body(self, length: int) -> bytes | None:
        """What a request sends after its lines: exactly this many bytes, or None.

        The whole of it has to come within a time. A request that sends a byte now and then
        is given up like one that sends nothing, and so is one that ends before its length.
        """
        late = time.monotonic() + PATIENCE
        parts: list[bytes] = []
        try:
            while length:
                left = late - time.monotonic()
                if left <= 0:
                    return None
                self.connection.settimeout(left)
                part = self.rfile.read1(length)
                if not part:
                    return None
                parts.append(part)
                length -= len(part)
        except OSError:
            return None
        finally:
            with contextlib.suppress(OSError):
                self.connection.settimeout(PATIENCE)
        return b"".join(parts)

    def _answer(self, status: int, said: dict[str, object]) -> None:
        """Answer a request to add a DECISION, as JSON."""
        # Plain ASCII, so that whatever a problem quotes from the FILE can be sent.
        content = json.dumps(said).encode("ascii")
        with contextlib.suppress(OSError):  # the page may have gone
            self._begin("application/json", len(content), status)
            self.wfile.write(content)

    def _said(self, name: str) -> str | None:
        """What a request says in the line of this name, without the blanks around it."""
        value = self.headers.get(name)
        return None if value is None else value.strip(" \t")

    def _from_the_page(self, view: View) -> bool:
        """Whether the page of this view makes the request, as far as a request can say.

        It is made to the view under one of its names, and it says that it comes from the site
        of that name. A browser says so of every request that a page makes to send something.
        One that says nothing of where it comes from is refused, and so is one that a page of
        another site makes, whatever it sends. A browser that says of what kind a request is
        says that the page asks its own site.
        """
        if self._said("Sec-Purpose") is not None:
            return False
        if (self._said("Purpose") or "").lower() == "prefetch":
            return False
        sites = view.sites().get((self._said("Host") or "").lower())
        origin = self._said("Origin")
        if sites is None or origin is None or origin.lower() not in sites:
            return False
        return self._said("Sec-Fetch-Site") in {None, "same-origin"}

    def _for_the_view(self, view: View, path: str) -> bool:
        """Whether the request is made to the view under one of its names, and does not say
        that a page of another site makes it.

        A page from elsewhere reaches this machine under a name of its own, or its browser
        says in the request that it comes from another site. Both are refused. A request
        that says nothing of where it comes from is taken. One thing is taken from another
        site: a request to open the page itself in a window of its own, as a link, a form
        or a redirect makes one. A sign-in at a gateway sends its reader back to the page
        that way. What the page is to show, and the page's own files, are for the page
        alone. A request that a browser makes ahead of its reader, to have a page ready, is
        refused: the view answers when somebody opens the page. The names of hosts count
        whatever the case of their letters, and blanks around what a line says are no part
        of it.
        """

        said = self._said
        if said("Sec-Purpose") is not None or (said("Purpose") or "").lower() == "prefetch":
            return False
        sites = view.sites().get((said("Host") or "").lower())
        if sites is None:
            return False
        origin = said("Origin")
        if origin is not None and origin.lower() not in sites:
            return False
        if said("Sec-Fetch-Site") in {None, "same-origin", "none"}:
            return True
        return path == "/" and (said("Sec-Fetch-Mode"), said("Sec-Fetch-Dest")) == (
            "navigate",
            "document",
        )

    def _begin(self, kind: str, length: int | None = None, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def _tell(self, view: View) -> None:
        """Send the events of the FILE as it is now, and then each new one as it comes."""
        self._begin("text/event-stream")
        revision, sent = 0, 0
        try:
            while True:
                news = view.news(revision, sent)
                if news is None:
                    return
                revision, sent, fresh = news
                for event in fresh:
                    # Plain ASCII, so that whatever the FILE's name holds can be sent.
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode("ascii"))
                if not fresh:
                    self.wfile.write(b": the view is still here\n\n")
                self.wfile.flush()
        except OSError:
            return  # the page has gone
