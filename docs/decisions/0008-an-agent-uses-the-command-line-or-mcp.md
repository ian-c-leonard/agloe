# 0008. An agent uses the command line, or MCP tools that run it

- **Status:** Accepted
- **Date:** 2026-12-01
- **Decided by:** Ian Leonard

## Context

0.1 ends when an AI agent plans a TRIP with the COMPILER and no other help. The agent writes the FILE, checks it, reads the report and changes the FILE again. Some agents can run commands in a shell. Others reach tools only through the Model Context Protocol (MCP), where a program serves named tools to an agent over its standard input and output.

A check can take minutes, and it can only be stopped by ending its process. An agent that gives up on a check must not leave a solver running.

## Options considered

1. **The command line alone.** An agent runs `agloe check --json` in a shell. Nothing more to build, but an agent that has only MCP tools cannot use Agloe.
2. **MCP tools written on the official MCP library for Python.** The library speaks the protocol and keeps up with it. It is one more dependency.
3. **MCP tools with a protocol layer of our own.** No new dependency, but Agloe would own every detail of the protocol and every change to it.

## Decision

The command line comes first, and it does everything an agent needs. The MCP tools come second and run the command line, on the official MCP library.

- `agloe check FILE --json` prints the report as JSON. With `-` for the FILE it reads the FILE from standard input. A FILE that does not follow the format gets `{"refused": [...]}` on the same output, with each problem in words, so an agent reads one shape.
- `agloe schema` prints the JSON Schema that every FILE follows, so an agent can learn the format without a copy of the repository.
- `agloe mcp` serves five tools over standard input and output. `check` takes the FILE as a JSON object, as its text, or as a path on the machine, and gives what `agloe check --json` prints. `optimize` takes the FILE the same way, and gives what `agloe optimize --json` prints. `weigh` takes the FILE the same way, with the OPTIONs to weigh where not every one, and gives what `agloe weigh --json` prints. `starters` takes the FILE the same way, with a time zone, and gives what `agloe starters --json` prints. `schema` gives what `agloe schema` prints. All five say that they change nothing.
- Each check of the MCP tools runs `agloe check` in a process of its own, each ranking runs `agloe optimize` in one, and each weighing runs `agloe weigh` in one. Where the agent cancels the call, or goes away, the process is ended.
- The server lives in [`src/agloe/mcp_server.py`](../../src/agloe/mcp_server.py), and the version of the library is pinned.

## Consequences

- An agent gets the same answer, byte for byte, from a shell and from MCP. A test compares both with the expected reports of the examples.
- The MCP tools change nothing. An agent writes the FILE itself, with whatever tools it has for files.
- The library brings a web server and other packages with it, though `agloe mcp` uses only standard input and output. They are installed with Agloe.
