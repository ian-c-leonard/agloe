"""The OPTIMIZER's report, as JSON and in plain words.

It says whether the plan shown first is first for sure, and each PERSON's SCORE for it. Then
comes the COMPILER's report on that plan, which shows its ITINERARY, as ``agloe check`` would
print it. For a TRIP with no plan that works, the report is the COMPILER's alone.
"""

from decimal import Decimal
from fractions import Fraction

from agloe import report
from agloe.answers import Report
from agloe.file import File
from agloe.names import to_show
from agloe.optimizer import Ranked


def as_text(file: File, ranked: Ranked | Report) -> str:
    """The OPTIMIZER's report in plain words, ending with a line break.

    ``ranked`` is what the OPTIMIZER found, or the COMPILER's report where no plan works.
    """
    if isinstance(ranked, Report):
        return report.as_text(file, ranked)
    weights = "no set of weights that agrees with every PERSON's ranking"
    if ranked.sure:
        first = f"comes first for sure: {weights} gives another a higher total."
    else:
        first = (
            "comes first, though not for sure: under some sets of weights that agree"
            " with every PERSON's ranking, another plan has a higher total, by"
            f" {points(ranked.shortfall)} at most. Each other plan can fall at least as far behind."
        )
    names = to_show(file.persons, "and")
    lines = [
        f"Of the plans that work, this one {first}",
        "",
        "SCOREs under the middle weights of each PERSON's ranking:",
        *(f"  {names[person]}: {points(score)}" for person, score in ranked.scores),
        f"  in all: {points(ranked.total)}",
    ]
    if ranked.unranked:
        who = [names[person] for person in ranked.unranked]
        holds = "holds" if len(who) == 1 else "hold"
        their = "their ranking" if len(who) == 1 else "each one's ranking"
        lines += [
            "",
            f"NOTE: {_listed(who)} {holds} WANTs that they have not ranked. Those WANTs tie at"
            f" the bottom of {their}.",
        ]
    lines += ["", "The plan shown first:", ""]
    return "\n".join(lines) + "\n" + report.as_text(file, ranked.report)


def as_json(file: File, ranked: Ranked | Report) -> dict[str, object]:
    """The OPTIMIZER's report as JSON.

    ``first`` is about the plan shown first, or None where no plan works. Each SCORE, the
    total and the worst shortfall are exact, as fractions written as text: "95", or "670/9".
    ``report`` is the COMPILER's report on the plan shown first, or on the TRIP where no
    plan works.
    """
    if isinstance(ranked, Report):
        found = report.as_json(file, ranked)
        return {"answer": found["answer"], "first": None, "report": found}
    return {
        "answer": ranked.report.answer.value,
        "first": {
            "sure": ranked.sure,
            "shortfall": str(ranked.shortfall),
            "scores": [{"person": person, "score": str(score)} for person, score in ranked.scores],
            "total": str(ranked.total),
            "unranked": list(ranked.unranked),
        },
        "report": report.as_json(file, ranked.report),
    }


def points(amount: Fraction) -> str:
    """A SCORE in words, to a tenth: 95, 74.4, -3.3. A half goes to the even tenth."""
    tenths = round(amount * 10)
    return str(Decimal(tenths).scaleb(-1)) if tenths % 10 else str(tenths // 10)


def _listed(names: list[str]) -> str:
    """Names joined as a sentence would: Alex, Sam and Jo."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"
