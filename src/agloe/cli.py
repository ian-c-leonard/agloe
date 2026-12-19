"""The command line: ``agloe check FILE`` prints the COMPILER's report for one FILE.

``agloe optimize FILE`` prints the OPTIMIZER's: which of the plans that work comes first.
``agloe weigh FILE`` prints what each PIN rules out and what hangs on the ways.
``agloe starters FILE --time-zone ZONE`` prints the starter WANTs that fit the TRIP.
``agloe view FILE`` serves a page that shows the report and follows the FILE as it changes.
"""

import argparse
import io
import json
import os
import signal
import sys
import threading
import webbrowser
from collections.abc import Sequence
from pathlib import Path

from agloe import compiler, optimizer, optimizer_report, report, starters
from agloe.answers import Answer, Report
from agloe.file import (
    File,
    FileError,
    Unwritable,
    asking,
    is_a_time_zone,
    parse,
    read,
    the_schema,
)


def _asks_about_variants(command: argparse.ArgumentParser) -> None:
    """Let a check or a ranking ask about VARIANTs, as JSON text: they are never in the FILE."""
    command.add_argument(
        "--variant",
        action="append",
        default=[],
        metavar="VARIANT",
        help=(
            "a what-if version of the trip to show beside it, as JSON text: "
            '{"id": ..., "name": ..., "pins": [{"id": ..., "lock": OPTION, "persons": [...]}]}, '
            "each PIN a LOCK that applies only inside the VARIANT. agloe schema gives its "
            "shape, as variant. Give --variant again for each VARIANT"
        ),
    )


def _jobs(text: str) -> int:
    """A number of processes: a whole number, 1 or more."""
    try:
        jobs = int(text)
    except ValueError:
        jobs = 0
    if jobs < 1:
        raise argparse.ArgumentTypeError(f"{text} is not a whole number of processes, 1 or more")
    return jobs


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command. Returns 0 for FEASIBLE, 1 for another answer, 2 when there is no report."""
    parser = argparse.ArgumentParser(
        prog="agloe",
        description="Check a trip: does it work, can it not work, or can nobody tell yet?",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check",
        help="say whether a trip is FEASIBLE, INFEASIBLE or UNDETERMINED, with the evidence",
        description=(
            "Reads one FILE and prints the COMPILER's report: on the trip, and then on each "
            "VARIANT that --variant asks about, a what-if version of the trip that is not "
            "written in the FILE. "
            "Ends with 0 for FEASIBLE, 1 for INFEASIBLE or UNDETERMINED, "
            "and 2 when the FILE or a VARIANT could not be read or the report could not be "
            "written. The answer of the trip decides that, and a VARIANT's answer plays no part. "
            "With --answer-first, the trip's answer is printed as soon as it is proved, and the "
            "report follows when the check is done. With --json as well, the answer is the "
            'line {"answer": ..., "unfinished": true}, and the report is one line after it. '
            "With --json, a FILE or a VARIANT that does not follow the format gets the line "
            '{"refused": [...]}, with each problem in words. '
            "To stop a check, end the command: closing its output does not stop the search. "
            "With --jobs N, the check works in N processes at once, and the report is the same "
            "as with one. "
            "Give - for the FILE to read it from standard input, as UTF-8."
        ),
    )
    check.add_argument(
        "file", type=Path, help="the trip, as a JSON FILE, or - to read it from standard input"
    )
    check.add_argument(
        "--jobs",
        type=_jobs,
        default=1,
        metavar="N",
        help="how many processes the check may work in at once, 1 by default",
    )
    check.add_argument("--json", action="store_true", help="print the report as JSON")
    _asks_about_variants(check)
    check.add_argument(
        "--answer-first",
        action="store_true",
        help="print the answer as soon as it is proved, ahead of the report",
    )
    optimize = commands.add_parser(
        "optimize",
        help="say which of the plans that work comes first, with each PERSON's SCORE",
        description=(
            "Reads one FILE and prints the OPTIMIZER's report: which of the plans that work it "
            "shows first, whether that plan comes first for sure, the question whose answer "
            "could change a SCORE the most, and each PERSON's SCORE for it, the plans ranked "
            "next, then the COMPILER's report on that plan. Where no plan works, it prints the "
            "COMPILER's report on the trip, and where the trip is INFEASIBLE, first the fixes "
            "that take PERSONs out of LOCKs so that a plan works, each with the DECISIONs that "
            "would make it. It ranks the plans of the trip. Then, for each VARIANT that "
            "--variant asks about, a what-if version of the trip that is not written in the "
            "FILE, it shows how the plan that comes first for it differs from the trip's plan "
            "shown first, and that plan with each PERSON's SCORE and its money. With --json, "
            "each VARIANT also has the COMPILER's whole report on that plan. "
            "Ends with 0 where a plan is ranked, 1 for INFEASIBLE or UNDETERMINED, and 2 when "
            "the FILE could not be read, its report could not be written, or the trip is too "
            "large for the solver and has too many plans to try one by one. "
            "With --json, a FILE or a VARIANT that does not follow the format gets the line "
            '{"refused": [...]}, and a trip that is too large the line {"too_many_plans": ...}. '
            "With --jobs N, the COMPILER's checks of what the plan shown first leaves out, or "
            "of a trip where no plan works, work in N processes at once, and the report is "
            "the same as with one. "
            "Give - for the FILE to read it from standard input, as UTF-8."
        ),
    )
    optimize.add_argument(
        "file", type=Path, help="the trip, as a JSON FILE, or - to read it from standard input"
    )
    optimize.add_argument(
        "--jobs",
        type=_jobs,
        default=1,
        metavar="N",
        help="how many processes the checks may work in at once, 1 by default",
    )
    optimize.add_argument("--json", action="store_true", help="print the report as JSON")
    _asks_about_variants(optimize)
    optimize.add_argument(
        "--plans",
        type=_at_least_one,
        default=3,
        help=(
            "how many plans of the ranking to give, the plan shown first included, or how many "
            "fixes of an INFEASIBLE trip (default 3)"
        ),
    )
    weighing = commands.add_parser(
        "weigh",
        help="say what each PIN rules out and what hangs on each OPTION, WANT and route",
        description=(
            "Reads one FILE and prints two measures that an agent can plan by, for a trip with "
            "a plan that works. What a PIN rules out: for each OPTION and each PERSON who can "
            "take part in it, supposing a VARIANT in which the PERSON takes part in it, whom no "
            "plan that works then has in which OPTION, and the best SCORE left. Each VARIANT "
            "that --variant asks about, such as one that pins an OPTION for several PERSONs, is "
            "weighed the same way. What hangs on the ways: the best SCORE with each OPTION "
            "UNAVAILABLE, then with the OPTIONs that deliver each WANT, then with what goes "
            "straight from each PLACE to another. When schedule_search is sampled, each SCORE "
            "covers only the schedules considered. Who can still take part is checked "
            "separately. Each takes a search, so this can take a while "
            "on a large trip: --option weighs only the PINs of that OPTION and the OPTION "
            "alone. Ends with 0 where the trip has a plan that works, 1 where it has none, and "
            "2 when the FILE or a VARIANT could not be read, an --option names no OPTION of the "
            "FILE, the report could not be written, or the trip is too large for the solver and "
            "has too many plans to try one by one. With --json, what could not be read gets "
            '{"refused": [...]}, and a trip that is too large {"too_many_plans": ...}. '
            "Give - for the FILE to read it from standard input, as UTF-8."
        ),
    )
    weighing.add_argument(
        "file", type=Path, help="the trip, as a JSON FILE, or - to read it from standard input"
    )
    weighing.add_argument("--json", action="store_true", help="print the report as JSON")
    _asks_about_variants(weighing)
    weighing.add_argument(
        "--option",
        action="append",
        default=None,
        metavar="OPTION",
        help="weigh only this OPTION, by its id. Give --option again for each OPTION",
    )
    starting = commands.add_parser(
        "starters",
        help="print the starter WANTs that fit a trip, for an agent to add",
        description=(
            "Reads one FILE and prints the starter WANTs for basic needs that fit the trip: a "
            "bed each night, breakfast, lunch and dinner each day, and getting back to where "
            "each PERSON starts from, each with its record as the FILE would hold it, and each "
            "PERSON's ranking with a bed each night first. spec/starters.md gives the set. It "
            "never changes the FILE: an agent adds the WANTs that fit, with the PERSON. "
            "Ends with 0, and with 2 when the FILE could not be read or the time zone is not one "
            'of the time-zone database. With --json, it prints {"wants": [...], "rankings": '
            '[...], "not_yet": [...]}, and a FILE that does not follow the format gets the line '
            '{"refused": [...]}. Give - for the FILE to read it from standard input, as UTF-8.'
        ),
    )
    starting.add_argument(
        "file", type=Path, help="the trip, as a JSON FILE, or - to read it from standard input"
    )
    starting.add_argument(
        "--time-zone",
        required=True,
        metavar="ZONE",
        help=(
            "the time zone by whose clocks the PERSONs count their days, where they spend their "
            "nights, such as Asia/Tokyo"
        ),
    )
    starting.add_argument("--json", action="store_true", help="print the WANTs as JSON")
    commands.add_parser(
        "schema",
        help="print the JSON Schema that every FILE follows",
        description=(
            "Prints the JSON Schema of the format, the one that the COMPILER checks each FILE "
            "against. spec/rules.md says what each part means."
        ),
    )
    commands.add_parser(
        "mcp",
        help=(
            "serve the check, the OPTIMIZER, the starter WANTs and the schema to an AI agent, "
            "as MCP tools"
        ),
        description=(
            "Serves four MCP tools over standard input and output, for an AI agent: check, which "
            "gives what agloe check --json prints, optimize, which gives what agloe optimize "
            "--json prints, starters, which gives what agloe starters --json prints, and "
            "schema, which gives what agloe schema prints. Each check and each ranking runs in "
            "a process of its own, and ends when the agent cancels it."
        ),
    )
    view = commands.add_parser(
        "view",
        help="show a trip on a page that follows the FILE as it changes",
        description=(
            "Serves a page on this machine that shows the COMPILER's answer and report on one "
            "FILE, with a calendar of the trip. Each time the FILE changes, the COMPILER checks "
            "it again and the page shows the new answer. Ends with 2 when the FILE is not there. "
            "Stop it with Ctrl-C. The view listens on this machine only, and it has no sign-in."
        ),
    )
    view.add_argument("file", type=Path, help="the trip, as a JSON FILE")
    view.add_argument(
        "--port",
        type=int,
        default=0,
        help=(
            "the port to serve on: one from 1024 to 65535 that browsers open, "
            "or a free port if not given"
        ),
    )
    view.add_argument("--no-browser", action="store_true", help="do not open the page in a browser")
    view.add_argument(
        "--allowed-host",
        metavar="NAME",
        help=(
            "one more name that the view answers under, such as view.example.org: the name of "
            "a gateway of your own that passes requests on to the view. It is the name of a "
            "host, or an address of four numbers, with the port after a colon where the gateway "
            "has one. The gateway has to speak to browsers over https, and to pass each "
            "request on with the name that the browser asked for, in its Host line. Give the "
            "view a --port for the gateway to pass requests to. The view has no sign-in, so "
            "the gateway needs one"
        ),
    )
    for verb, help_text in (
        ("preview", "check a proposal without changing the FILE"),
        ("apply", "append the exact proposal approved after preview"),
    ):
        change = commands.add_parser(verb, help=help_text, description=help_text)
        change.add_argument("file", type=Path, help="local TRIP FILE")
        change.add_argument("proposal", type=Path, help="JSON lists of records to append")
        change.add_argument("--json", action="store_true", help="print both reports as JSON")
        _asks_about_variants(change)
        if verb == "apply":
            change.add_argument(
                "--expect",
                required=True,
                help="digest printed by preview (repeat any --variant arguments exactly)",
            )
    chosen = parser.parse_args(arguments)
    if chosen.command in ("preview", "apply"):
        from agloe.changes import review

        try:
            result = review(
                chosen.file,
                chosen.proposal,
                getattr(chosen, "expect", None),
                chosen.json,
                chosen.variant,
            )
        except (FileError, OSError, Unwritable) as problem:
            problems = (
                problem.problems
                if isinstance(problem, FileError)
                else (str(problem) or "The report cannot be written.",)
            )
            if chosen.json:
                print(_as_json({"refused": problems}), end="")
            else:
                print(*problems, sep="\n", file=sys.stderr)
            return 2
        print(result, end="")
        return 0
    if chosen.command == "schema":
        # At a terminal, the file as Agloe ships it, which is laid out over many lines.
        text = the_schema()
        print(text if sys.stdout.isatty() else _as_json(json.loads(text)), end="", flush=True)
        return 0
    if chosen.command == "mcp":
        # The server needs the MCP library, so it is loaded only where it is asked for.
        from agloe.mcp_server import serve

        serve()
        return 0
    if chosen.command == "view":
        return _view(chosen.file, chosen.port, not chosen.no_browser, chosen.allowed_host)
    if chosen.command == "starters" and not is_a_time_zone(chosen.time_zone):
        print(f"{chosen.time_zone} is not a time zone in the time-zone database", file=sys.stderr)
        return 2

    from_input = str(chosen.file) == "-"
    name = "standard input" if from_input else str(chosen.file)
    try:
        file = _from_input() if from_input else read(chosen.file)
    except OSError as problem:
        print(f"{name}: {problem.strerror or problem}", file=sys.stderr)
        return 2
    except FileError as refused:
        if chosen.json:
            # An agent that asked for JSON reads one shape, whether there is a report or not.
            print(json.dumps({"refused": refused.problems}, ensure_ascii=False), flush=True)
            return 2
        print(f"{name} does not follow the format:", file=sys.stderr)
        for problem in refused.problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    if chosen.command in ("check", "optimize", "weigh") and chosen.variant:
        try:
            file = asking(file, chosen.variant)
        except FileError as refused:
            if chosen.json:
                print(json.dumps({"refused": refused.problems}, ensure_ascii=False), flush=True)
                return 2
            print(
                f"The VARIANTs asked about with {name} do not follow the format:", file=sys.stderr
            )
            for problem in refused.problems:
                print(f"  {problem}", file=sys.stderr)
            return 2
    if chosen.command == "optimize":
        return _optimize(file, name, chosen.json, chosen.plans, chosen.jobs)
    if chosen.command == "weigh":
        return _weigh(file, name, chosen.json, chosen.option)
    if chosen.command == "starters":
        return _starters(file, name, chosen.json, chosen.time_zone)
    # The answer comes ahead of the report where it is asked for. Each is written out at once,
    # so whoever reads the answer has it while the search for the evidence goes on.
    jobs = chosen.jobs
    series = (
        compiler.reports(file, jobs=jobs)
        if chosen.answer_first
        else iter([compiler.check(file, jobs=jobs)])
    )
    answer = None
    for found in series:
        try:
            printed = _in_print(file, found, chosen.json, chosen.answer_first)
        except Unwritable:
            print(
                f"{name}: the report holds a time outside the years 0001 to 9999, "
                "so it cannot be written",
                file=sys.stderr,
            )
            return 2
        try:
            print(printed, end="", flush=True)
        except BrokenPipeError:
            _leave_the_output()
            return 2
        except (OSError, UnicodeError) as problem:
            print(f"{name}: the output could not be written: {problem}", file=sys.stderr)
            return 2
        answer = found if isinstance(found, Answer) else found.answer
    return 0 if answer is Answer.FEASIBLE else 1


def _at_least_one(written: str) -> int:
    """A number of plans: a whole number, 1 or more."""
    try:
        number = int(written)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"{written!r} is not a whole number of 1 or more")
    return number


def _optimize(file: File, name: str, as_json: bool, plans: int, jobs: int = 1) -> int:
    """Print the OPTIMIZER's report on a FILE, with this many plans of the ranking, and each
    VARIANT asked about beside it. The COMPILER's checks work in ``jobs`` processes.

    Returns how the command ends.
    """
    try:
        # Each WANT to be together that somebody likes says how few times a plan of the TRIP
        # can have them apart, for the ranking, each VARIANT and the report alike.
        file = compiler.apart_least(file)
        the_trip = file.without_variants()
        ranked = compiler.rank(the_trip, plans)
        # A PIN may move an ordered LOCK past an uncertain first choice.
        beside = compiler.side_by_side(file) if file.variants else ()
        left = () if ranked is None else compiler.left_out(the_trip, ranked, jobs)
        found = ranked if ranked is not None else compiler.check(the_trip, jobs)
        # An INFEASIBLE TRIP gets the fixes that take PERSONs out of LOCKs.
        infeasible = isinstance(found, Report) and found.answer is Answer.INFEASIBLE
        mended = compiler.repair(the_trip, plans) if infeasible else None
    except optimizer.TooLarge as problem:
        if as_json:
            print(json.dumps({"too_many_plans": str(problem)}, ensure_ascii=False), flush=True)
        else:
            print(f"{name}: {problem}", file=sys.stderr)
        return 2
    try:
        if as_json:
            shape = optimizer_report.as_json(file, found, mended, beside, left)
            printed = _as_json(shape)
        else:
            printed = optimizer_report.as_text(file, found, mended, beside, left)
    except Unwritable:
        print(
            f"{name}: the report holds a time outside the years 0001 to 9999, "
            "so it cannot be written",
            file=sys.stderr,
        )
        return 2
    try:
        print(printed, end="", flush=True)
    except BrokenPipeError:
        _leave_the_output()
        return 2
    except (OSError, UnicodeError) as problem:
        print(f"{name}: the output could not be written: {problem}", file=sys.stderr)
        return 2
    return 0 if ranked is not None else 1


def _weigh(file: File, name: str, as_json: bool, options: Sequence[str] | None) -> int:
    """Print what each PIN rules out and what hangs on the ways, for every OPTION or for
    ``options`` alone.

    Returns how the command ends.
    """
    known = {option.id for option in file.options}
    unknown = [
        f"--option {each}: the FILE has no OPTION with this id"
        for each in options or ()
        if each not in known
    ]
    if unknown:
        if as_json:
            print(json.dumps({"refused": unknown}, ensure_ascii=False), flush=True)
        else:
            for problem in unknown:
                print(f"{name}: {problem}", file=sys.stderr)
        return 2
    try:
        weighed = compiler.weigh(file, options)
    except optimizer.TooLarge as problem:
        if as_json:
            print(json.dumps({"too_many_plans": str(problem)}, ensure_ascii=False), flush=True)
        else:
            print(f"{name}: {problem}", file=sys.stderr)
        return 2
    if as_json:
        shape = optimizer_report.weighed_as_json(file, weighed)
        printed = _as_json(shape)
    else:
        printed = optimizer_report.weighed_as_text(file, weighed)
    try:
        print(printed, end="", flush=True)
    except BrokenPipeError:
        _leave_the_output()
        return 2
    except (OSError, UnicodeError) as problem:
        print(f"{name}: the output could not be written: {problem}", file=sys.stderr)
        return 2
    return 0 if weighed.best is not None else 1


def _starters(file: File, name: str, as_json: bool, zone: str) -> int:
    """Print the starter WANTs that fit a FILE, with each stretch on the clocks of ``zone``.

    Returns how the command ends.
    """
    fitted = starters.fit(file, zone)
    printed = _as_json(starters.as_json(fitted)) if as_json else starters.as_text(file, fitted)
    try:
        print(printed, end="", flush=True)
    except BrokenPipeError:
        _leave_the_output()
        return 2
    except (OSError, UnicodeError) as problem:
        print(f"{name}: the output could not be written: {problem}", file=sys.stderr)
        return 2
    return 0


def _view(path: Path, port: int, in_a_browser: bool, allowed_host: str | None = None) -> int:
    """Serve the view of one FILE on this machine until the command is stopped.

    ``allowed_host`` is one more name that the view answers under, where the person gives one.
    """
    if not path.is_file():
        print(f"{path}: there is no such FILE", file=sys.stderr)
        return 2
    # The view needs sockets and processes, so it is loaded only where it is asked for.
    from agloe.view import View
    from agloe.view.serve import NotAHost

    try:
        view = View(path, port, allowed_host=allowed_host)
    except NotAHost as problem:
        print(f"{problem}.", file=sys.stderr)
        return 2
    except ValueError as problem:
        print(f"{problem}. Leave --port out, and the view takes a free port.", file=sys.stderr)
        return 2
    except OSError as problem:
        print(f"the view cannot be served on port {port}: {problem.strerror}", file=sys.stderr)
        return 2
    # However the command is stopped, and whenever, the check that is running is ended with it.
    signal.signal(signal.SIGTERM, _stopped)
    try:
        print(f"The view of {path} is at {view.address}", flush=True)
        if view.allowed_host is not None:
            print(
                f"It also answers under the name {view.allowed_host}, for a gateway of your own "
                "that speaks to browsers over https and passes requests on to it with the name "
                "that the browser asked for. The view has no sign-in: the gateway needs one.",
                flush=True,
            )
        if in_a_browser:
            # A browser can take its time, and some wait until they are closed. The view
            # serves meanwhile, or the browser would wait for a page that nobody sends.
            threading.Thread(target=webbrowser.open, args=(view.address,), daemon=True).start()
        view.serve()
    except KeyboardInterrupt:
        pass
    finally:
        view.close()
    return 0


def _as_json(shape: object) -> str:
    """JSON as a command prints a report or a schema, with a line ending.

    A person who reads it at a terminal gets it laid out over many lines. A program that
    reads it, such as an agent, gets it on one line, with no spaces between the parts: the
    same JSON in fewer characters.
    """
    if not sys.stdout.isatty():
        return json.dumps(shape, separators=(",", ":"), ensure_ascii=False) + "\n"
    return json.dumps(shape, indent=2, ensure_ascii=False) + "\n"


def _from_input() -> File:
    """Read a FILE from standard input, as ``read`` reads one from disk."""
    try:
        # Every kind of line ending is taken for one, as ``read`` takes them from disk, so that
        # both name the same line of a FILE that is no JSON.
        text = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8").read()
    except ValueError as problem:
        raise FileError([f"not readable as JSON: {problem}"]) from problem
    return parse(text)


def _stopped(signal_number: int, frame: object) -> None:
    """The command was told to end. It ends the way Ctrl-C ends it."""
    raise KeyboardInterrupt


def _in_print(file: File, found: Answer | Report, as_json: bool, on_one_line: bool) -> str:
    """What the command prints for an answer given ahead of its Report, or for a Report."""
    if as_json:
        ahead = isinstance(found, Answer)
        shape = report.answer_as_json(found) if ahead else report.as_json(file, found)
        if on_one_line:
            return json.dumps(shape, ensure_ascii=False) + "\n"
        return _as_json(shape)
    if isinstance(found, Answer):
        # An empty line parts the answer from the report that follows.
        return report.answer_as_text(found) + "\n"
    return report.as_text(file, found)


def _leave_the_output() -> None:
    """Whoever read the output has stopped reading. Nothing more is written to it.

    Python writes out what is left when it ends, and would report the same failure again. So
    the output is pointed at nothing first.
    """
    try:
        nothing = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nothing, sys.stdout.fileno())
        os.close(nothing)
    except OSError, ValueError:
        pass
