"""``agloe mcp``: the command line for an AI agent that speaks MCP, over standard input and output.

Each tool runs the command that a shell would run, so an agent gets exactly what
``agloe check --json``, ``agloe optimize --json``, ``agloe weigh --json``, ``agloe starters --json``
and ``agloe schema`` print. A check runs in a
process of its own, because a check can only be stopped by ending its process: when the agent
cancels the call, or goes away, the process is ended with it. So does the OPTIMIZER.
"""

import json
import sys
from collections.abc import Sequence
from typing import Annotated, Any

import anyio
from anyio.abc import Process
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from agloe.file import the_schema

INSTRUCTIONS = (
    "Agloe checks a TRIP written as one JSON FILE. "
    "Keep identity documents and medical records outside the FILE. "
    "Preserve the planning need and its priority. Cite private records by a short label. "
    "Leave out booking codes, credentials and private links. Reports can repeat text and links. "
    "Resolve ids against the same revision of the FILE that produced the report. "
    "If an unexplained id could change the advice, get the relevant record or ask what "
    "the traveler needs. Keep the advice conditional until then. Pass on the requirement, "
    "who needs it and what confirms it. "
    "The tool schema gives the format, and "
    "check says whether the TRIP is FEASIBLE, INFEASIBLE or UNDETERMINED, with the evidence: "
    "the plan, the records that conflict, or what is still to be found out. optimize says "
    "which plan ranks first by what each PERSON wants. When schedule_search is sampled, "
    "other times or durations may score higher. "
    "weigh says what each PIN would rule out and what hangs on each OPTION, WANT and route. "
    "starters gives the WANTs for basic needs that fit the TRIP, such as a bed each night, for "
    "the agent to add to the FILE where they fit. Agloe knows nothing about the world but what "
    "the FILE says. Cite each source and retrieval time. "
    "Mark source.evidence as confirmed, estimated or assumed when known. Leave guesses out of "
    "the FILE. Explicit confirmations outrank estimates. Review unchecked requests, excluded "
    "days and assumptions before acting. Claim a COMPLETE set only "
    "when a source establishes its scope and exhaustiveness. A shortlist is insufficient."
)

server: MCPServer[Any] = MCPServer(name="agloe", instructions=INSTRUCTIONS)
_READS_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)


# What a check or a ranking can ask about beside the TRIP: VARIANTs, never written in the FILE.
_VARIANTS = Field(
    description=(
        "what-if versions of the TRIP to show beside it, each a VARIANT as the schema's "
        '`variant` shapes it: {"id": ..., "name": ..., "pins": [{"id": ..., "lock": OPTION, '
        '"persons": [...]}]}, each PIN a LOCK that applies only inside the VARIANT'
    )
)


def _asked(variants: Sequence[dict[str, Any]] | None) -> list[str]:
    """The options of the command that ask about these VARIANTs."""
    found: list[str] = []
    for variant in variants or ():
        found += ["--variant", json.dumps(variant, ensure_ascii=False)]
    return found


@server.tool(
    description=(
        "Check a TRIP. Give the FILE in `file`, as a JSON object or as its text, or the path of "
        "a FILE on this machine in `path`, not both. Returns what `agloe check --json` prints: "
        "the report, with `answer` FEASIBLE, INFEASIBLE or UNDETERMINED and its evidence, or "
        '{"refused": [...]} where the FILE or a VARIANT does not follow the format. With '
        "`variants`, what-if versions of the TRIP that are not written in the FILE, the "
        "report has `variants` too: each with its id, its name, its PINs and its own report. "
        "With `jobs` above 1, the check works in that many processes at once, and the report "
        "is the same."
    ),
    annotations=_READS_ONLY,
)
async def check(
    file: Annotated[
        dict[str, Any] | str | None, Field(description="the FILE, as a JSON object or its text")
    ] = None,
    path: Annotated[str | None, Field(description="the path of a FILE on this machine")] = None,
    variants: Annotated[list[dict[str, Any]] | None, _VARIANTS] = None,
    jobs: Annotated[
        int, Field(ge=1, description="how many processes the check may work in at once")
    ] = 1,
) -> dict[str, Any]:
    return await _command("check", file, path, ["--jobs", str(jobs), *_asked(variants)])


@server.tool(
    description=(
        "Rank the plans that work for a TRIP. When `schedule_search` is `sampled`, "
        "`sure` applies only to the schedules considered. Check other promising start times "
        "or durations separately. A plan can rank first even when its timing is at risk. "
        "Check `report.robust` and `report.at_worst` for that plan and each variant. "
        "Check the FACTs in `verify_ratings` about what the OPTIONs offer, including "
        "alternatives. Check each request in `first.not_counted` "
        "against the travelers' words and holders in `report.in_words`, even when `first.sure` "
        "is true. Compare who does what in `report.itinerary` and `first.rival.plan` when "
        "there is a rival. Give the FILE in `file`, as a JSON object or as "
        "its text, or the path of a FILE on this machine in `path`, not both. Returns what "
        "`agloe optimize --json` prints: whether the plan shown first comes first for sure, "
        "`questions`, the questions that the report asks, the one whose answer could change a "
        "SCORE the most first, each PERSON's SCORE for it, the likes and dislikes about the "
        "whole ITINERARY that it keeps, what nobody has said yet could raise those SCOREs, the "
        "plan that could beat it with the question that would settle the two for each PERSON, "
        "whose answer goes into the FILE as a DECISION that says which plan they chose, "
        "whom it leaves far behind, the plans ranked next, the best plan that leaves nobody "
        "far behind, and the COMPILER's report on the plan shown first; or "
        '{"refused": [...]} where the FILE does not follow the format, or {"too_many_plans": '
        "...} where the TRIP is too large for the solver and has too many plans to try one by "
        "one. With `variants`, what-if versions of the TRIP that are not written in the FILE, "
        "`variants` gives the plan that comes first for each: first how it differs from the "
        "TRIP's plan shown first, then each PERSON's SCORE, its money and the COMPILER's whole "
        "report on it. Where the TRIP is "
        "INFEASIBLE, `repair` gives the fixes that take PERSONs out of LOCKs so that a plan "
        "works, the fewest changes first, each with the DECISIONs that would make it, for the "
        "PERSONs of each LOCK to accept or decline. With `jobs` above 1, the COMPILER's "
        "checks of what the plan shown first leaves out, or of a TRIP where no plan works, "
        "work in that many processes at once, and the report is the same."
    ),
    annotations=_READS_ONLY,
)
async def optimize(
    file: Annotated[
        dict[str, Any] | str | None, Field(description="the FILE, as a JSON object or its text")
    ] = None,
    path: Annotated[str | None, Field(description="the path of a FILE on this machine")] = None,
    plans: Annotated[
        int,
        Field(
            ge=1,
            description="how many plans of the ranking to give, the first included, or fixes",
        ),
    ] = 3,
    variants: Annotated[list[dict[str, Any]] | None, _VARIANTS] = None,
    jobs: Annotated[
        int, Field(ge=1, description="how many processes the checks may work in at once")
    ] = 1,
) -> dict[str, Any]:
    return await _command(
        "optimize",
        file,
        path,
        ["--plans", str(plans), "--jobs", str(jobs), *_asked(variants)],
    )


@server.tool(
    description=(
        "Weigh the open choices of a TRIP that has a plan that works: two measures that an "
        "agent can plan by, each worked out with a search, so ask for them when they help. "
        "When `schedule_search` is `sampled`, each `best` covers only the schedules considered. "
        "Other times or durations may score higher. The search for `rules_out` is separate. "
        "Give the FILE in `file`, as a JSON object or as its text, or the path of a FILE on "
        "this machine in `path`, not both. Returns what `agloe weigh --json` prints: `best`, "
        "the best SCORE of a plan that works, as a fraction, or null where no plan works and "
        "there is nothing to weigh; `pins`, what each PIN rules out: for each OPTION and each "
        "PERSON who can take part in it and whom no LOCK names for it, supposing that they "
        "take part, `rules_out` lists each OPTION with the PERSONs whom no plan that works "
        "then has in it, beside its `best`; and `unavailable`, what hangs on the ways: the "
        "`best` SCORE with each OPTION UNAVAILABLE, then with the OPTIONs that deliver each "
        "WANT, then with what goes straight from one PLACE to another, null where no plan "
        "works without them. With `options`, only the PINs of those OPTIONs and those OPTIONs "
        "alone, which is quicker on a large TRIP. With `variants`, each VARIANT asked about is "
        "weighed as a PIN is, such as one that pins an OPTION for several PERSONs at once. Or "
        '{"refused": [...]} where the FILE, a VARIANT or an OPTION asked about cannot be read, '
        'and {"too_many_plans": ...} where the TRIP is too large for the solver and has too '
        "many plans to try one by one."
    ),
    annotations=_READS_ONLY,
)
async def weigh(
    file: Annotated[
        dict[str, Any] | str | None, Field(description="the FILE, as a JSON object or its text")
    ] = None,
    path: Annotated[str | None, Field(description="the path of a FILE on this machine")] = None,
    options: Annotated[
        list[str] | None,
        Field(description="the ids of the OPTIONs to weigh, where not every one"),
    ] = None,
    variants: Annotated[list[dict[str, Any]] | None, _VARIANTS] = None,
) -> dict[str, Any]:
    chosen = [part for each in options or () for part in ("--option", each)]
    return await _command("weigh", file, path, [*chosen, *_asked(variants)])


@server.tool(
    description=(
        "The starter WANTs for basic needs that fit a TRIP, for the agent to add to the FILE "
        "where they fit, with the PERSON: a bed each night, breakfast, lunch and dinner each "
        "day, and getting back to where each PERSON starts from. Give the FILE in `file`, as a "
        "JSON object or as its text, or the path of a FILE on this machine in `path`, not "
        "both, and the time zone by whose clocks the PERSONs count their days in `time_zone`. "
        "Returns what `agloe starters --json` prints: `wants`, each as the FILE would hold it, "
        "`rankings`, each PERSON's ranking with a bed each night first, which takes the place "
        "of their ranking in the FILE, and `not_yet`, what it leaves out and why; or "
        '{"refused": [...]} where the FILE does not follow the format. It never changes the '
        "FILE."
    ),
    annotations=_READS_ONLY,
)
async def starters(
    time_zone: Annotated[
        str,
        Field(
            description=(
                "the time zone by whose clocks the PERSONs count their days, where they spend "
                "their nights, such as Asia/Tokyo"
            )
        ),
    ],
    file: Annotated[
        dict[str, Any] | str | None, Field(description="the FILE, as a JSON object or its text")
    ] = None,
    path: Annotated[str | None, Field(description="the path of a FILE on this machine")] = None,
) -> dict[str, Any]:
    return await _command("starters", file, path, ["--time-zone", time_zone])


async def _command(
    name: str, file: dict[str, Any] | str | None, path: str | None, options: Sequence[str] = ()
) -> dict[str, Any]:
    """What ``agloe NAME --json`` prints for the FILE, or for the FILE at the path, with these
    options of the command."""
    if (file is None) == (path is None):
        raise ToolError("give the FILE in `file` or its path in `path`, and only one of them")
    # A path that is only a dash would be standard input: written as a path, it is the FILE.
    named = "-" if path is None else "./-" if path == "-" else path
    text = file if isinstance(file, str | None) else json.dumps(file, ensure_ascii=False)
    content = b"" if text is None else text.encode("utf-8")
    code, printed, problems = await _run(
        [sys.executable, "-m", "agloe", name, named, "--json", *options], content
    )
    if code == 2 and not printed:
        raise ToolError(problems.strip() or f"the {name} command ended with no report")
    shape: dict[str, Any] = json.loads(printed)
    return shape


@server.tool(
    description=(
        "The JSON Schema that every FILE follows, as `agloe schema` prints it. spec/rules.md in "
        "the Agloe repository says what each part means."
    ),
    annotations=_READS_ONLY,
)
def schema() -> dict[str, Any]:
    shape: dict[str, Any] = json.loads(the_schema())
    return shape


async def _run(command: list[str], content: bytes) -> tuple[int, str, str]:
    """Run the command with this input. Returns how it ended, what it printed and its problems.

    The process is ended where the call is cancelled, and whatever else ends the wait.
    """
    process: Process = await anyio.open_process(command)
    try:
        assert process.stdin is not None and process.stdout is not None
        assert process.stderr is not None
        out, err = process.stdout, process.stderr
        printed: list[bytes] = []
        problems: list[bytes] = []

        async def gather(stream: Any, into: list[bytes]) -> None:
            async for chunk in stream:
                into.append(chunk)

        async with anyio.create_task_group() as group:
            group.start_soon(gather, out, printed)
            group.start_soon(gather, err, problems)
            await process.stdin.send(content)
            await process.stdin.aclose()
        code = await process.wait()
    finally:
        if process.returncode is None:
            process.kill()
            with anyio.CancelScope(shield=True):
                await process.wait()
    return code, b"".join(printed).decode("utf-8"), b"".join(problems).decode("utf-8")


def serve() -> None:
    """Serve the tools over standard input and output until the agent closes them."""
    server.run("stdio")
