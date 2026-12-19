"""``agloe mcp``: an agent gets over MCP exactly what the command prints in a shell."""

import json
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.types import CallToolResult, TextContent

from agloe.cli import main
from agloe.file import the_schema
from agloe.mcp_server import _run, server  # pyright: ignore[reportPrivateUsage]
from tests.stories import EXAMPLES, flight_home

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)


def beside(path: Path, ending: str) -> Path:
    return path.with_name(path.stem + ending)


def talk[T](to: Any, conversation: Callable[[Client], Awaitable[T]]) -> T:
    """Connect a client to the server, hold the conversation, and return what it found."""

    async def held() -> T:
        async with Client(to) as client:
            return await conversation(client)

    return anyio.run(held)


def call(name: str, arguments: dict[str, Any], to: Any = server) -> CallToolResult:
    return talk(to, lambda client: client.call_tool(name, arguments))


def words(result: CallToolResult) -> str:
    return "".join(block.text for block in result.content if isinstance(block, TextContent))


def test_agents_see_the_privacy_instruction_before_sending_a_trip() -> None:
    async def instructions(client: Client) -> str | None:
        return client.instructions

    guidance = talk(server, instructions)
    assert guidance is not None
    warning = "Keep identity documents and medical records outside the FILE."
    assert warning in (EXAMPLES.parent / "spec" / "foundation.md").read_text()
    assert warning in guidance
    assert "same revision of the FILE" in guidance and "unexplained id" in guidance
    assert warning in json.loads(the_schema())["description"]


def test_a_report_id_can_refer_to_different_requests_in_different_files() -> None:
    """The pizzeria still has mushroom pizza but has run out of deep-dish crusts."""
    path = EXAMPLES / "a-must" / "works.json"
    answers: list[dict[str, Any]] = []
    for dish in ("deep-dish pizza", "mushroom pizza"):
        document = json.loads(path.read_text())
        (want,) = document["wants"]
        want.update(id="supper", name=dish)
        for fact in document["facts"]:
            if "satisfies" in fact:
                assert fact["satisfies"]["want"] == "deep-dish"
                fact["satisfies"]["want"] = "supper"
        checked = call("check", {"file": document})
        assert not checked.is_error
        before = json.loads(words(checked))
        assert "supper" in before["relies_on"]
        answers.append(before)

        if dish == "deep-dish pizza":
            menu = next(f for f in document["facts"] if f["id"] == "pizzeria-serves-it")
            menu["satisfies"]["degree"] = 0
        after = call("check", {"file": document})
        assert not after.is_error
        expected = "UNDETERMINED" if dish == "deep-dish pizza" else "FEASIBLE"
        assert json.loads(words(after))["answer"] == expected
    assert answers[0] == answers[1]


def test_the_tools_are_check_optimize_weigh_starters_and_schema() -> None:
    listed = talk(server, lambda client: client.list_tools())
    names = sorted(tool.name for tool in listed.tools)
    assert names == ["check", "optimize", "schema", "starters", "weigh"]
    for tool in listed.tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True


@pytest.mark.parametrize("path", FILES[:4], ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_a_check_of_the_file_gives_the_expected_result(path: Path) -> None:
    result = call("check", {"file": json.loads(path.read_text())})
    assert not result.is_error
    assert result.structured_content == json.loads(beside(path, ".expected.json").read_text())


def test_a_check_of_a_path_gives_the_expected_result() -> None:
    path = FILES[0]
    result = call("check", {"path": str(path)})
    assert not result.is_error
    assert result.structured_content == json.loads(beside(path, ".expected.json").read_text())


def test_a_check_of_the_file_as_text_gives_the_same() -> None:
    """A FILE can come as its text too, which an object cannot hold when it is no JSON."""
    path = FILES[0]
    result = call("check", {"file": path.read_text()})
    assert result.structured_content == json.loads(beside(path, ".expected.json").read_text())
    refused = call("check", {"file": "{"})
    assert refused.structured_content is not None
    assert refused.structured_content["refused"][0].startswith("not readable as JSON")


def test_a_file_that_breaks_the_format_is_refused() -> None:
    document = flight_home()
    del document["places"][0]["name"]
    result = call("check", {"file": document})
    assert not result.is_error
    assert result.structured_content == {"refused": ["/places/0: 'name' is a required property"]}


def test_a_check_in_several_processes_gives_the_same() -> None:
    path = EXAMPLES / "a-must" / "depends-on-two-menus.json"
    result = call("check", {"path": str(path), "jobs": 2})
    assert not result.is_error
    assert result.structured_content == json.loads(beside(path, ".expected.json").read_text())
    refused = call("check", {"path": str(path), "jobs": 0})
    assert refused.is_error


def test_agents_can_compare_the_two_plans_with_the_request_that_neither_checks() -> None:
    listed = talk(server, lambda client: client.list_tools())
    guidance = next(tool.description for tool in listed.tools if tool.name == "optimize")
    assert guidance and "not_counted" in guidance and "in_words" in guidance
    path = EXAMPLES / "an-evening-out" / "in-no-rush.json"
    result = call("optimize", {"path": str(path), "plans": 1})
    assert not result.is_error
    data = json.loads(words(result))
    first, report = data["first"], data["report"]
    (request,) = report["in_words"]
    assert first["not_counted"] == [{"want": request["want"], "persons": ["sam"]}]
    assert request["holders"] == [{"person": "sam", "degree": 10}]
    assert request["words"] == "I don't want to rush from one thing to the next."
    assert [item["option"] for item in report["itinerary"]] == ["dinner-pizzeria", "rooftop-band"]
    assert first["rival"]["plan"] == [{"option": "blues-bar", "persons": ["sam"]}]


def test_a_ranking_in_several_processes_gives_the_same() -> None:
    path = EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json"
    result = call("optimize", {"path": str(path), "jobs": 2, "plans": 1})
    assert not result.is_error
    alone = call("optimize", {"path": str(path), "plans": 1})
    assert result.structured_content == alone.structured_content
    assert call("optimize", {"path": str(path), "jobs": 0}).is_error


@pytest.mark.parametrize("arguments", [{}, {"file": {}, "path": "trip.json"}])
def test_a_check_takes_the_text_or_the_path(arguments: dict[str, Any]) -> None:
    result = call("check", arguments)
    assert result.is_error
    assert "only one of them" in words(result)


def test_a_check_or_a_ranking_asks_about_the_variants_it_is_given(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """VARIANTs come with the question, as the command's --variant gives them."""
    path = EXAMPLES / "an-evening-out" / "blues-first.json"
    the_bar = {
        "id": "the-blues-bar",
        "name": "Sam goes to the blues bar",
        "pins": [{"id": "pin-the-bar", "lock": "blues-bar", "persons": ["sam"]}],
    }
    for tool in ("check", "optimize"):
        result = call(tool, {"path": str(path), "variants": [the_bar]})
        assert not result.is_error
        assert main([tool, "--json", str(path), "--variant", json.dumps(the_bar)]) == 0
        assert result.structured_content == json.loads(capsys.readouterr().out)
    wrong = {**the_bar, "pins": [{"id": "pin-the-bar", "lock": "ferry", "persons": ["sam"]}]}
    refused = call("check", {"path": str(path), "variants": [wrong]})
    assert refused.structured_content == {
        "refused": ["/variants/0/pins/0: ferry is not an OPTION in this FILE"]
    }


def test_weigh_qualifies_scores_when_the_plan_sets_a_start(
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = EXAMPLES / "a-table-for-two" / "they-pull-apart.json"
    result = call("weigh", {"path": str(path), "options": ["steak"]})
    assert not result.is_error
    assert main(["weigh", "--json", str(path), "--option", "steak"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert result.structured_content == shown
    assert shown["schedule_search"] == "sampled"
    assert main(["weigh", str(path), "--option", "steak"]) == 0
    assert "Other start times may score higher." in capsys.readouterr().out


def test_the_weighing_is_what_the_command_prints(capsys: pytest.CaptureFixture[str]) -> None:
    """The OPTIONs and the VARIANTs to weigh come as the command's --option and --variant."""
    path = EXAMPLES / "an-evening-out" / "blues-first.json"
    both = {
        "id": "dinner-and-the-bar",
        "name": "Sam has dinner and goes to the blues bar",
        "pins": [
            {"id": "pin-dinner", "lock": "dinner-pizzeria", "persons": ["sam"]},
            {"id": "pin-the-bar", "lock": "blues-bar", "persons": ["sam"]},
        ],
    }
    result = call("weigh", {"path": str(path), "options": ["blues-bar"], "variants": [both]})
    assert not result.is_error
    asked = ["--option", "blues-bar", "--variant", json.dumps(both)]
    assert main(["weigh", "--json", str(path), *asked]) == 0
    assert result.structured_content == json.loads(capsys.readouterr().out)
    every = call("weigh", {"path": str(path)})
    assert main(["weigh", "--json", str(path)]) == 0
    assert every.structured_content == json.loads(capsys.readouterr().out)
    refused = call("weigh", {"path": str(path), "options": ["ferry"]})
    assert refused.structured_content == {
        "refused": ["--option ferry: the FILE has no OPTION with this id"]
    }


def test_a_path_that_is_not_there_is_an_error(tmp_path: Path) -> None:
    result = call("check", {"path": str(tmp_path / "-")})
    assert result.is_error
    assert "No such file" in words(result)


def test_the_starters_are_those_the_command_prints(capsys: pytest.CaptureFixture[str]) -> None:
    path = EXAMPLES / "a-bed-each-night" / "three-nights.json"
    result = call("starters", {"path": str(path), "time_zone": "America/Chicago"})
    assert not result.is_error
    assert main(["starters", str(path), "--time-zone", "America/Chicago", "--json"]) == 0
    assert result.structured_content == json.loads(capsys.readouterr().out)
    unknown = call("starters", {"path": str(path), "time_zone": "Mars/Base"})
    assert unknown.is_error
    assert "Mars/Base is not a time zone" in words(unknown)


def test_the_schema_is_the_one_the_command_prints() -> None:
    result = call("schema", {})
    assert not result.is_error
    assert result.structured_content == json.loads(the_schema())


def test_the_command_serves_the_tools_over_standard_input_and_output() -> None:
    """``agloe mcp`` is a server that an agent starts as a command."""
    path = FILES[0]
    # The MCP client passes only selected environment variables to its server. A shared
    # interpreter may otherwise start a different checkout with different instructions.
    command = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agloe", "mcp"],
        env={"PYTHONPATH": str(EXAMPLES.parent / "src")},
    )

    async def ask(client: Client) -> CallToolResult:
        assert client.instructions == server.instructions
        return await client.call_tool("check", {"file": json.loads(path.read_text())})

    result = talk(command, ask)
    assert result.structured_content == json.loads(beside(path, ".expected.json").read_text())


def test_a_check_that_is_cancelled_ends_its_process(tmp_path: Path) -> None:
    """A check can only be stopped by ending its process, so a cancelled call ends it."""
    told = tmp_path / "pid"
    waits = f"import os, time; open({str(told)!r}, 'w').write(str(os.getpid())); time.sleep(60)"

    async def cancelled() -> None:
        async with anyio.create_task_group() as group:
            group.start_soon(_run, [sys.executable, "-c", waits], b"")
            with anyio.fail_after(60):
                while not told.exists() or not told.read_text():
                    await anyio.sleep(0.05)
            group.cancel_scope.cancel()

    anyio.run(cancelled)
    pid = int(told.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
