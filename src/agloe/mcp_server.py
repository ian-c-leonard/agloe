"""``agloe mcp``: the command line for an AI agent that speaks MCP, over standard input and output.

Each tool runs the command that a shell would run, so an agent gets exactly what
``agloe check --json`` and ``agloe schema`` print. A check runs in a process of its own, because a
check can only be stopped by ending its process: when the agent cancels the call, or goes away,
the process is ended with it.
"""

import json
import sys
from typing import Annotated, Any

import anyio
from anyio.abc import Process
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from agloe.file import the_schema

INSTRUCTIONS = (
    "Agloe checks a TRIP written as one JSON FILE. The tool schema gives the format, and "
    "check says whether the TRIP is FEASIBLE, INFEASIBLE or UNDETERMINED, with the evidence: "
    "the plan, the records that conflict, or what is still to be found out."
)

server: MCPServer[Any] = MCPServer(name="agloe", instructions=INSTRUCTIONS)
_READS_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)


@server.tool(
    description=(
        "Check a TRIP. Give the FILE in `file`, as a JSON object or as its text, or the path of "
        "a FILE on this machine in `path`, not both. Returns what `agloe check --json` prints: "
        "the report, with `answer` FEASIBLE, INFEASIBLE or UNDETERMINED and its evidence, or "
        '{"refused": [...]} where the FILE does not follow the format.'
    ),
    annotations=_READS_ONLY,
)
async def check(
    file: Annotated[
        dict[str, Any] | str | None, Field(description="the FILE, as a JSON object or its text")
    ] = None,
    path: Annotated[str | None, Field(description="the path of a FILE on this machine")] = None,
) -> dict[str, Any]:
    if (file is None) == (path is None):
        raise ToolError("give the FILE in `file` or its path in `path`, and only one of them")
    # A path that is only a dash would be standard input: written as a path, it is the FILE.
    named = "-" if path is None else "./-" if path == "-" else path
    text = file if isinstance(file, str | None) else json.dumps(file, ensure_ascii=False)
    content = b"" if text is None else text.encode("utf-8")
    code, printed, problems = await _run(
        [sys.executable, "-m", "agloe", "check", named, "--json"], content
    )
    if code == 2 and not printed:
        raise ToolError(problems.strip() or "the check ended with no report")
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
