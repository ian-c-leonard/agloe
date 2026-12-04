"""The OPTIMIZER's report, as JSON and in plain words.

It says whether the plan shown first is first for sure, and each PERSON's SCORE for it. Then
comes the COMPILER's report on that plan, which shows its ITINERARY, as ``agloe check`` would
print it. For a TRIP with no plan that works, the report is the COMPILER's alone.
"""

from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction

from agloe import report
from agloe.answers import Report
from agloe.file import File
from agloe.names import to_show
from agloe.optimizer import Ranked, delivered, holders
from agloe.reference import Who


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
    if ranked.rival is not None:
        lines += ["", f"The plan that can beat it by {points(ranked.shortfall)}:"]
        lines += _plan(file, ranked.rival.who)
        for person, shown, other in _questions(file, ranked):
            lines += [
                "",
                f"One question would settle the two plans for {names[person]}: which would"
                f" {names[person]} rather have?",
                f"  - this plan: {shown}",
                f"  - the other plan: {other}",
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
    ``rival`` is the plan that can beat it by its worst shortfall, or None where it is first
    for sure: who takes part in which OPTION, and for each PERSON for whom it can be better,
    the OPTIONs that each plan has them in and the DEGREE OF SATISFACTION that each delivers
    of each WANT they hold, where the two plans differ.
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
            "rival": None if ranked.rival is None else _rival_as_json(file, ranked),
            "scores": [{"person": person, "score": str(score)} for person, score in ranked.scores],
            "total": str(ranked.total),
            "unranked": list(ranked.unranked),
        },
        "report": report.as_json(file, ranked.report),
    }


def _rival_as_json(file: File, ranked: Ranked) -> dict[str, object]:
    """The rival of the plan shown first, as JSON."""
    if ranked.rival is None:
        raise ValueError("the plan shown first is first for sure")
    plan = [
        {"option": option.id, "persons": list(persons)}
        for option, persons in zip(file.options, ranked.rival.who, strict=True)
        if persons
    ]
    questions: list[dict[str, object]] = []
    for person in ranked.rival.closer:
        differ, sides = _sides(file, ranked.who, ranked.rival.who, person)
        shown, other = (
            {
                "options": options,
                "delivers": [{"want": want, "degree": gives.get(want, 0)} for want in differ],
            }
            for options, gives in sides
        )
        questions.append({"person": person, "shown": shown, "rival": other})
    return {"plan": plan, "questions": questions}


def _plan(file: File, who: Who) -> list[str]:
    """Who takes part in which OPTION of a plan, one OPTION to a line."""
    options = to_show(file.options)
    names = to_show(file.persons, "and")
    lines = [
        f"  {options[option.id]}: {_listed([names[person] for person in persons])}"
        for option, persons in zip(file.options, who, strict=True)
        if persons
    ]
    return lines or ["  nobody takes part in any OPTION"]


def _questions(file: File, ranked: Ranked) -> list[tuple[str, str, str]]:
    """For each PERSON for whom the rival can be better, each of the two plans for them alone,
    in words.

    Each says which OPTIONs the plan has them in, and what it delivers of each WANT they
    hold, where the two plans differ.
    """
    if ranked.rival is None:
        return []
    options = to_show(file.options, "and")
    wants = to_show(file.wants, "and")
    signs = {holder.person: holder.signs for holder in holders(file)}
    found: list[tuple[str, str, str]] = []
    for person in ranked.rival.closer:
        differ, sides = _sides(file, ranked.who, ranked.rival.who, person)
        said: list[str] = []
        for taken, gives in sides:
            parts = [
                f"{wants[want]}{' (disliked)' if signs[person][want] < 0 else ''} at"
                f" {gives.get(want, 0)}"
                for want in differ
            ]
            where = _listed([options[option] for option in taken]) or "no OPTION"
            said.append(f"{where}, with {_listed(parts)}")
        found.append((person, said[0], said[1]))
    return found


def _sides(
    file: File, shown: Who, rival: Who, person: str
) -> tuple[list[str], list[tuple[list[str], Mapping[str, int]]]]:
    """The two plans for one PERSON alone.

    First the WANTs they hold, not at 0, on which the two plans differ, in the FILE's order.
    Then for each plan, the OPTIONs it has them in, in the FILE's order, and what it delivers
    to them.
    """
    sides = [
        (
            [
                option.id
                for option, persons in zip(file.options, who, strict=True)
                if person in persons
            ],
            delivered(file, who)[person],
        )
        for who in (shown, rival)
    ]
    held = next(holder.signs for holder in holders(file) if holder.person == person)
    (_, mine), (_, theirs) = sides
    return [want for want in held if mine.get(want, 0) != theirs.get(want, 0)], sides


def points(amount: Fraction) -> str:
    """A SCORE in words, to a tenth: 95, 74.4, -3.3. A half goes to the even tenth."""
    tenths = round(amount * 10)
    return str(Decimal(tenths).scaleb(-1)) if tenths % 10 else str(tenths // 10)


def _listed(names: list[str]) -> str:
    """Names joined as a sentence would: Alex, Sam and Jo."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"
