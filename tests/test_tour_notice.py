"""How much of a draft does one tour notice establish?"""

from typing import Any

from agloe import answers, compiler, report
from tests.stories import Document, cutoff, lasts, lock, moves, starts_at, stays, trip


def test_a_notice_can_confirm_the_start_and_only_estimate_the_length() -> None:
    """The mill notice says the tour starts at two and usually takes an hour.
    The bus gets there at 1:55. The planner tries a draft with no advance arrival."""
    notice = "Mill tours start at two and usually take an hour"
    facts: list[Document] = [
        starts_at("bus", 13, 30),
        lasts("bus", "PT25M"),
        {**starts_at("tour", 14), "source": {"text": notice, "evidence": "confirmed"}},
        {**lasts("tour", "PT1H"), "source": {"text": notice, "evidence": "estimated"}},
    ]

    def check(*extra: Document) -> dict[str, Any]:
        file = trip(
            ["sam"],
            ["town", "mill"],
            [moves("bus", "town", "mill"), stays("tour", "mill")],
            [*facts, *extra],
            [lock("bus", "sam"), lock("tour", "sam")],
        )
        result = compiler.check(file)
        assert result == answers.check(file)
        return report.as_json(file, result)

    assert check()["answer"] == "UNDETERMINED"
    draft = {
        **cutoff("tour", "PT0S"),
        "source": {"text": "Planner tries arrival at the start", "evidence": "assumed"},
    }
    comparison = check(draft)
    assert comparison["answer"] == "FEASIBLE"
    assert comparison["verify"] == ["tour-length", "tour-cutoff"]
    reply = {
        **cutoff("tour", "PT5M"),
        "id": "desk",
        "source": {"text": "Be here by 1:55", "evidence": "confirmed"},
    }
    updated = check(reply)
    assert updated["answer"] == "FEASIBLE"
    assert updated["verify"] == ["tour-length"]
