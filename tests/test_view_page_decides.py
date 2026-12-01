"""What the page asks of a reason, and how it reads the view's answer to a DECISION.

Both are in ``src/agloe/view/static/state.js``. It has no page in it, so Node runs it here,
through ``view_decides.mjs``.
"""

import json
import os
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

from agloe.view.serve import BUSY, CHANGED, NO_REQUEST, STOPPED
from agloe.view.write import NO_REASON, NOT_A_LINE, NOT_BACK, Refused, with_the_decision
from tests.test_view_write import a_file

type Answer = tuple[int | None, object]

# What the page says where a reason lacks something.
SAY_WHY = "Say why the LOCK is taken back."
ONE_LINE = (
    "A reason is one line of text. This one holds a tab, or another character that a line of"
    " text does not hold."
)
CANNOT_TELL = (
    "The view did not answer as expected. The page cannot tell whether the DECISION was"
    " written. If the page stays as it is, load it again."
)
THE_FILE = a_file('[{ "id": "lock-a", "lock": "visit", "persons": ["sam"] }]')


def the_page(
    reasons: list[str], answers: list[Answer]
) -> tuple[list[str], list[dict[str, object]]]:
    """What the page's own code says each reason lacks, and what it says of each answer."""
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("the tests of the view need Node")
        pytest.skip("needs Node")
    done = subprocess.run(
        [node, str(Path(__file__).parent / "view_decides.mjs")],
        input=json.dumps({"reasons": reasons, "answers": answers}),
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    return found["lacks"], found["heard"]


def the_view_says(why: str) -> str | None:
    """The problem that the view has with this reason for taking a LOCK back, or None."""
    try:
        with_the_decision(THE_FILE, {"undoes": "lock-a", "why": why})
    except Refused as refused:
        (problem,) = refused.problems
        return problem
    return None


def test_the_page_takes_the_reasons_that_the_view_takes() -> None:
    """The button that takes a LOCK back can be pressed only with a reason that the view
    takes. So the page asks of a reason what the view asks: one line of text that shows
    something."""
    unseen = chr(0x200B)
    named = [
        "",
        " ",
        "   ",
        unseen,
        f" {unseen} {chr(0x200D)} ",
        chr(0xAD),
        chr(0xFEFF),
        chr(0x3000),
        chr(0x3164),
        chr(0xA0) + chr(0x2003),
        "a\nb",
        "a\rb",
        "a\tb",
        "\t",
        f"a{chr(0x2028)}b",
        f"a{chr(0x2029)}b",
        f"a{chr(0x7F)}b",
        f"a{chr(0x85)}b",
        f"a{chr(0)}b",
        "The museum is closed.",
        " x ",
        f"{unseen}x{unseen}",
        "We take a cab  instead.",
        chr(0x301),
        chr(0xA8),
        "-",
        chr(0x2010),
        chr(0x202E) + "x",
        chr(0x65E5) + chr(0x672C),
        chr(0x1F600),
    ]
    # And each character of the first planes that is a blank, a control or a format character,
    # alone and between two letters: these are where the two could differ.
    odd = [
        chr(code)
        for code in [*range(0x3200), 0xFE00, 0xFE0F, 0xFFA0, 0xFFF0, 0xFFF8]
        if unicodedata.category(chr(code))[0] in "CZ" and unicodedata.category(chr(code)) != "Cn"
    ]
    assert len(odd) > 100
    reasons = [*named, *odd, *(f"a{each}b" for each in odd)]
    lacks, _ = the_page(reasons, [])
    to_the_page = {NOT_A_LINE: ONE_LINE, NO_REASON: SAY_WHY, None: ""}
    differ = [
        (why.encode("unicode_escape").decode(), said)
        for why, said in zip(reasons, lacks, strict=True)
        if said != to_the_page[the_view_says(why)]
    ]
    assert differ == []
    # Both kinds of refusal are among them, and reasons that the view takes.
    assert {SAY_WHY, ONE_LINE, ""} == set(lacks)


WRITTEN = "The DECISION was written into the FILE, as {}."
NOTHING = "Nothing was written: {}."


@pytest.mark.parametrize(
    ("status", "body", "says", "again"),
    [
        # What the view answers a DECISION with.
        (200, {"id": "lock-a"}, WRITTEN.format("lock-a"), False),
        (422, {"problems": ["one", "two"]}, NOTHING.format("one; two"), True),
        (400, {"problems": [NO_REQUEST]}, NOTHING.format(NO_REQUEST), True),
        (503, {"problems": [BUSY]}, NOTHING.format(BUSY), True),
        (503, {"problems": [STOPPED]}, NOTHING.format(STOPPED), True),
        (500, {"problems": ["the FILE could not be written: no room"]}, None, True),
        (404, {"problems": ["a"]}, None, True),
        (411, {"problems": ["a"]}, None, True),
        (413, {"problems": ["a"]}, None, True),
        (415, {"problems": ["a"]}, None, True),
        # The FILE is another by now: the page waits for it.
        (409, {"problems": [CHANGED]}, NOTHING.format(CHANGED), False),
        (500, {"damaged": [NOT_BACK]}, f"The FILE may be damaged: {NOT_BACK}.", False),
    ],
    ids=str,
)
def test_the_page_says_what_the_view_answers(
    status: int, body: dict[str, list[str]], says: str | None, again: bool
) -> None:
    if says is None:
        says = NOTHING.format("; ".join(body["problems"]))
    _, (heard,) = the_page([], [(status, body)])
    # Only an answer with problems is a refusal: the page says it beside the OPTION too.
    refused = "problems" in body
    assert heard == {"says": says, "again": again, "refused": refused}


@pytest.mark.parametrize(
    "answer",
    [
        # A gateway that did or did not reach the view can answer so.
        (502, {"problems": ["upstream timed out"]}),
        (504, {"problems": ["upstream timed out"]}),
        (403, {"problems": ["forbidden"]}),
        (200, {"problems": ["nothing"]}),
        (502, {"error": "bad gateway"}),
        (None, None),
        (502, None),
        # The status of the view's own answer, and not its shape.
        (200, {"ok": True}),
        (200, {"id": 5}),
        (200, {"id": "lock-a", "more": 1}),
        (201, {"id": "lock-a"}),
        (200, "lock-a"),
        (200, ["lock-a"]),
        (409, {"problems": []}),
        (409, {"problems": "the FILE has changed"}),
        (422, {"problems": ["one", 2]}),
        (422, {"problems": ["one"], "id": "lock-a"}),
        (422, ["one"]),
        (422, None),
        (500, {"damaged": []}),
        (500, {"damaged": ["a part"], "problems": ["one"]}),
        (200, {"damaged": ["a part"]}),
        (409, {"damaged": ["a part"]}),
    ],
    ids=str,
)
def test_the_page_cannot_tell_from_an_answer_that_is_not_the_views_own(answer: Answer) -> None:
    """The page says that a DECISION was written, or that nothing was, only where the answer
    has the status and the shape of the view's own. After any other, it sends no second
    DECISION for the same state of the FILE."""
    _, (heard,) = the_page([], [answer])
    assert heard == {"says": CANNOT_TELL, "again": False, "refused": False}
