"""The OPTIMIZER's report, as JSON and in plain words.

It says whether the plan shown first is first for sure, and each PERSON's SCORE for it. Then
comes the COMPILER's report on that plan, which shows its ITINERARY, as ``agloe check`` would
print it. For a TRIP with no plan that works, the report is the COMPILER's, after the fixes of
an INFEASIBLE TRIP.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from fractions import Fraction

from agloe import report
from agloe.answers import Answer, Report
from agloe.file import (
    Counts,
    Degree,
    File,
    FirstOf,
    Lock,
    Offer,
    Satisfies,
    StartPreferred,
    Want,
    length_written,
    written,
)
from agloe.measures import Unavailable, Weighed
from agloe.names import to_show
from agloe.optimizer import (
    Fix,
    Gain,
    Keeps,
    LeftOut,
    Lengths,
    Placed,
    Plan,
    Question,
    Ranked,
    Repair,
    Rival,
    Starts,
    Supposed,
    Unknown,
    UnknownPrice,
    Without,
    apart_in,
    counts_start,
    days_without,
    delivered,
    fewest_apart,
    holders,
    lengths_set,
    lowest,
    not_counted,
    questions,
    sets_length,
    weighs_nothing,
)
from agloe.reference import Besides, Spent, Who

_NO_WANT = "No WANT is recorded. This order says nothing about which plan the travelers prefer."
_NO_SCORES = "No traveler has a SCORE. The total is 0."


def _schedule_warning(file: File) -> str:
    """A preference can set a length even when every start is fixed. Include lengths
    available to competing plans, not just those set in the plan shown first."""
    times = any(want.starts_preferred is not None for want in file.wants)
    persons = [person.id for person in file.persons]
    if any(sets_length(file, option.id, persons) for option in file.options):
        if times:
            return "Other times or durations may score higher."
        return "Other durations may score higher."
    return "Other start times may score higher." if times else ""


def _has_ranking(repair: Repair | None, variants: Sequence[Supposed]) -> bool:
    """A TRIP with no plan of its own can still have a ranking to report."""
    return bool(repair and repair.fixes) or any(isinstance(v.found, Ranked) for v in variants)


def _ratings_to_check(file: File) -> dict[str, str]:
    """An assumed zero can keep an OPTION out of every plan shown. Include it too."""
    evidence = {source.fact: source.evidence for source in file.found}
    return {
        fact.id: level
        for fact in file.facts
        if isinstance(fact, Satisfies)
        and file.satisfies(fact.option, fact.want) == fact
        and (level := evidence.get(fact.id)) in ("assumed", "estimated")
    }


def _review(file: File, ranked: Ranked) -> str:
    """A VARIANT or a fix can be read on its own, away from the rest of the report."""
    words = ""
    if file.unchecked:
        words += " Check whether this plan meets the requirements left in words."
    if ranked.sure and ranked.unknowns:
        words += " An open question could raise the best SCORE."
    ratings = _ratings_to_check(file)
    if ratings:
        words += " Check what the OPTIONs offer, including alternatives."
        for fact in list(ratings)[:2]:
            words += f" {fact} ({ratings[fact]}) — {report.record_in_words(file, fact)}."
        if len(ratings) > 2:
            words += f" Other ratings to check: {len(ratings) - 2}."
    return words


def as_text(
    file: File,
    ranked: Ranked | Report,
    repair: Repair | None = None,
    variants: Sequence[Supposed] = (),
    left_out: Sequence[LeftOut] = (),
) -> str:
    """The OPTIMIZER's report in plain words, ending with a line break.

    ``ranked`` is what the OPTIMIZER found, or the COMPILER's report where no plan works.
    ``variants`` gives the plan that comes first for each VARIANT, beside it. ``repair``
    gives the fixes of an INFEASIBLE TRIP, which come before the COMPILER's report on it.
    ``left_out`` gives what the plan shown first leaves out, with why.
    """
    warning = _schedule_warning(file)
    if isinstance(ranked, Report):
        text = report.as_text(file, ranked)
        if repair is not None:
            lines = [
                *_repair(file, repair, bool(warning)),
                "",
                "The COMPILER's report on the TRIP:",
                "",
            ]
            text = "\n".join(lines) + "\n" + text
        if variants:
            text += "\n".join(_side_by_side(file, None, variants)) + "\n"
        if warning and _has_ranking(repair, variants):
            text = f"Rankings cover the schedules considered. {warning}\n\n{text}"
        return text
    review = _review(file, ranked)
    scope = "Of the plans that pass the checks" if file.unchecked else "Of the plans that work"
    if warning:
        scope = "Of the schedules considered"
    if not file.wants:
        detail = (
            "This is the only plan that works and holds nothing needless."
            if ranked.alone
            else "No plan has a higher total."
        )
        heading = f"{_NO_WANT}\n{detail}"
    elif ranked.alone:
        if warning:
            heading = (
                "Of the schedules considered, only this plan works and holds nothing needless."
            )
        elif file.unchecked:
            heading = "Only this plan passes the checks and holds nothing needless."
        else:
            only = "This is the only plan that works and holds nothing needless"
            heading = only + (
                ", so it comes first for sure." if ranked.report.robust and not review else "."
            )
    elif ranked.sure and (warning or not ranked.report.robust or review):
        heading = (
            f"{scope}, this plan ranks first for every set of weights"
            " that agrees with the travelers' choices."
        )
    elif ranked.sure:
        heading = (
            "Of the plans that work, this one comes first for sure: no set of weights that agrees"
            " with every PERSON's ranking and choices gives another a higher total."
        )
    else:
        heading = (
            f"{scope}, this one comes first, though not for sure: under some sets"
            " of weights that agree with every PERSON's ranking and choices, another plan has a"
            f" higher total, by {points(ranked.shortfall)} at most. Each other plan can fall at"
            " least as far behind."
        )
    if warning:
        heading += " " + warning
    if not ranked.report.robust:
        heading = "Timing at risk. " + heading
    names = to_show(file.persons, "and")
    lines = _not_counted(file)
    if lines:
        lines.append("")
    lines.append(heading + review)
    # A rival can be the subject of the question. A runner-up can wait until after it.
    if ranked.rival is not None:
        lines += _compare_plans(file, ranked)
    lines += _open(file, ranked)
    if asked := questions(file, ranked):
        lines += ["", f"The question that could change a SCORE the most: {_asked(file, asked[0])}"]
    if ranked.rival is None:
        lines += _compare_plans(file, ranked)
    if file.wants:
        lines += [
            "",
            "SCOREs under the middle weights of each PERSON's ranking and choices:",
            *(f"  {names[person]}: {points(score)}" for person, score in ranked.scores),
            f"  in all: {points(ranked.total)}",
        ]
    else:
        lines += ["", _NO_SCORES]
    if ranked.keeps:
        kept = _kept(file, ranked.keeps)
        lines += ["", "This plan keeps likes and dislikes about the whole ITINERARY:", *kept]
    if ranked.spent:
        lines += ["", "What this plan spends, for each WANT to spend less:"]
        lines += _spent(file, ranked.spent, "")
    if apart := _apart(file, ranked.who, ""):
        lines += [
            "",
            "How often this plan has each PERSON who likes a WANT to be together apart from the"
            " PERSONs it names, each OPTION once for each of them, with the fewest times that a"
            " plan that works can, where that is more than none:",
            *apart,
        ]
    if ranked.gains:
        reach = "; ".join(
            f"{names[person]} {points(score)}" for person, score in ranked.could_reach
        )
        lines += [
            "",
            "What nobody has said yet could raise these SCOREs:",
            *_gains(file, ranked),
            f"  If each turns out so: {reach}",
        ]
    if without := days_without(file, ranked.who):
        lines += [
            "",
            "Days on which this plan is not known to deliver a WANT for each day that somebody"
            " likes:",
            *_without(file, without),
        ]
    lines += _left_out(file, left_out)
    if ranked.unknowns:
        lines += [
            "",
            f"The best SCORE of a plan that works, under the middle weights: {points(ranked.best)}."
            " What nobody has said yet could raise it, in any plan that works:",
            *(
                f"  by up to {points(each.rise)}, if {_fact(file, each)}"
                for each in ranked.unknowns
            ),
        ]
    if ranked.far_behind:
        lines += ["", _left_behind(file, ranked.far_behind, "This plan")]
    if ranked.rival is not None:
        lines += ["", f"The plan that can beat it by {points(ranked.shortfall)}:"]
        rival = ranked.rival
        lines += _plan(file, rival.who, rival.keeps, rival.spent, rival.starts, rival.lengths)
        if not rival.closer:
            lines += [
                "",
                "No question to one PERSON would settle the two plans: each PERSON for whom one"
                " of them can be better finds it no worse whatever the weights. How much each"
                " weighs their WANTs against each other settles it.",
            ]
        for person, shown, other in _questions(file, ranked):
            lines += [
                "",
                f"One question would settle the two plans for {names[person]}: which would"
                f" {names[person]} rather have?",
                f"  - this plan: {shown}",
                f"  - the other plan: {other}",
            ]
    for place, plan in enumerate(ranked.next, 2):
        lines += ["", f"Ranked {_ordinal(place)}: {_behind(plan.shortfall)}", *_placed(file, plan)]
    if ranked.raising_the_lowest:
        listed = [plan.plan for plan in ranked.next]

        def low(scores: tuple[tuple[str, Fraction], ...]) -> str:
            found = lowest(holders(file), dict(scores))
            assert found is not None
            return points(found)

        lines += [
            "",
            f"Plans that raise the lowest SCORE, from {low(ranked.scores)} in this plan. Each has"
            " the highest total of the plans that give every PERSON who holds a WANT more than"
            " the lowest SCORE before it:",
        ]
        for plan in ranked.raising_the_lowest:
            to = f"To {low(plan.scores)}"
            if plan.plan in listed:
                place = _ordinal(listed.index(plan.plan) + 2)
                lines += [f"{to}: the plan ranked {place}."]
            else:
                lines += [f"{to}: {_behind(plan.shortfall)}", *_placed(file, plan)]
    lines += _side_by_side(file, ranked.who, variants)
    lines += ["", "The plan shown first:", ""]
    setting = [option for option, _ in ranked.starts]
    lengthened = lengths_set(file, ranked.who, ranked.lengths)
    return (
        "\n".join(lines)
        + "\n"
        + report.as_text(file, ranked.report, setting, lengthened, ranked_plan=True)
    )


def _open(file: File, ranked: Ranked) -> list[str]:
    """What is open of what the PERSONs say they want, in the FILE's order of PERSONs: who
    holds no WANT, who has not ranked the WANTs they hold, and whose rankings and choices do
    not fit together. The first two are a NOTE instead where a DECISION goes ahead without
    them. Then, in the FILE's order of WANTs, each WANT to spend less that names no amounts."""
    names, wants = to_show(file.persons, "and"), to_show(file.wants, "and")
    clock = report.Clock(file.zone, offsets=True)
    unranked = dict(ranked.unranked)
    aside = dict(ranked.set_aside)
    nothing = dict(weighs_nothing(file))
    went = {each.person: each for each in ranked.gone_ahead}

    def nothing_said(name: str) -> str:
        return (
            f"nobody has said what {name} wants. {name} has no SCORE, and the plans are ranked"
            " without them."
        )

    def assumed(name: str, free: Sequence[str]) -> str:
        them = "it weighs" if len(free) == 1 else "they weigh"
        return (
            f"the OPTIMIZER assumes nothing about how much {them} for {name} beyond what"
            f" {name}'s choices between two plans say."
        )

    lines: list[str] = []
    for person in (each.id for each in file.persons):
        name = names[person]
        if person in went:
            gone = went[person]
            by, at = names[gone.by], clock.moment(gone.at)
            if gone.unranked:
                listed = _listed([wants[want] for want in gone.unranked])
                said = (
                    f"{by} decided at {at} to go ahead without {name}'s ranking of {listed}:"
                    f" {assumed(name, gone.unranked)}"
                )
            else:
                said = (
                    f"{by} decided at {at} to go ahead without {name}'s input: {nothing_said(name)}"
                )
            lines += ["", f"NOTE: {said}"]
        if person in ranked.no_wants_yet:
            lines += ["", f"OPEN: {name} holds no WANT: {nothing_said(name)}"]
        elif person in unranked:
            free = unranked[person]
            lines += [
                "",
                f"OPEN: {name} has not ranked {_listed([wants[want] for want in free])}. Until"
                f" {name} does, {assumed(name, free)}",
            ]
        if person in aside:
            lines += ["", f"OPEN: {_not_fitting(file, name, aside[person])}"]
        for want in nothing.get(person, ()):
            lines += ["", f"OPEN: {_weighing_nothing(file, name, want)}"]
    for want, persons in ranked.no_amounts:
        found = next(each for each in file.wants if each.id == want)
        timed = found.starts_preferred
        said = _without_amounts(
            [names[each] for each in persons],
            wants[want],
            found.counts,
            timed,
            None if timed is None else wants[timed.of],
        )
        lines += ["", f"OPEN: {said}"]
    return lines


def _not_counted(file: File) -> list[str]:
    """What the travelers have to judge for themselves, before a ranking or a proposed fix."""
    wants = not_counted(file)
    if not wants:
        return []
    return [
        "OPEN: The OPTIMIZER does not count these requests. Check each plan against the"
        " travelers' words.",
        *(f"  {want}: {report.record_in_words(file, want)}" for want, _ in wants),
    ]


def _without_amounts(
    who: list[str],
    want: str,
    counts: Counts | None = None,
    timed: StartPreferred | None = None,
    of: str | None = None,
) -> str:
    """What the report says of a WANT to spend less, that counts or that prefers a time of day
    that names no amounts, and the PERSONs who like it. ``of`` is the name of the WANT whose
    OPTIONs a preference about the time of day counts."""
    if len(who) == 1:
        has, until, theirs = "has", f"{who[0]} does", f"{who[0]}'s"
    else:
        has, until, theirs = "have", "they do", "their"
    if timed is not None and timed.later is None and timed.fine is not None:
        best = report.of_the_clock(timed.fine)
        unsaid = f"how far from {best} is too early and too late"
        first = f"the one in which {of} starts nearer {best}"
    elif timed is not None:
        too = "too early" if timed.later else "too late"
        unsaid = f"what time is fine and what is {too}"
        first = f"the one in which {of} starts {'later' if timed.later else 'earlier'}"
        if timed.ends:
            first = f"the one in which {of} is over {'later' if timed.later else 'earlier'}"
    elif counts is None:
        unsaid = "what is fine to spend and what is too much"
        first = "the one that spends less"
    elif counts.time and counts.more:
        unsaid = "how much time is fine and how much is too little"
        first = "the one with more time"
    elif counts.time:
        unsaid = "how much time is fine and how much is too much"
        first = "the one with less time"
    elif counts.more is None and counts.fine is not None:
        unsaid = f"how far from {counts.fine} is too few and too many"
        first = f"the one with a number of them nearer {counts.fine}"
    else:
        unsaid = f"how many are fine and how many are too {'few' if counts.more else 'many'}"
        first = f"the one with {'more' if counts.more else 'fewer'} of them"
    return (
        f"{_listed(who)} {has} not said, for {want}, {unsaid}. Until {until}, it weighs"
        f" nothing against {theirs} other WANTs, and only breaks ties: of two plans that come"
        f" out the same, {first} comes first."
    )


def _weighing_nothing(file: File, name: str, id: str) -> str:
    """What the report says of a WANT that a PERSON's choices leave weighing nothing: what to
    ask them again."""
    want = next(each for each in file.wants if each.id == id)
    said = (
        f"{name}'s choices between two plans leave {to_show(file.wants)[id]} weighing nothing for"
        f" {name}, though {name} holds it."
    )
    if want.starts_preferred is not None and want.starts_preferred.later is None:
        ask = "what time is best and how far from it is too early and too late"
    elif want.starts_preferred is not None:
        too = "early" if want.starts_preferred.later else "late"
        ask = f"what time is fine and what is too {too}"
    elif want.spends is not None:
        ask = "what is fine to spend and what is too much"
    elif want.counts is not None and want.counts.time and want.counts.more:
        ask = "how much time is fine and how much is too little"
    elif want.counts is not None and want.counts.time:
        ask = "how much time is fine and how much is too much"
    elif want.counts is not None and want.counts.more is None:
        ask = "how many are best and how far from that is too few and too many"
    elif want.counts is not None:
        ask = f"how many are fine and how many are too {'few' if want.counts.more else 'many'}"
    else:
        return f"{said} Ask {name} whether it still holds."
    return f"{said} A choice weighs a WANT and never moves its amounts: ask {name} again {ask}."


def _not_fitting(file: File, name: str, ids: Sequence[str]) -> str:
    """What the report says of a PERSON whose rankings and choices do not fit together: which
    of them the OPTIMIZER sets aside, the ids in the FILE's order."""
    rankings = {each.id for each in file.rankings}
    ranked = [f"{name}'s ranking {id}" for id in ids if id in rankings]
    chose = [id for id in ids if id not in rankings]
    if chose:
        which = "choice" if len(chose) == 1 else "choices"
        ranked.append(f"{name}'s {which} {_listed(chose)} between two plans")
    still = "it still holds" if len(ids) == 1 else "they still hold"
    return (
        f"no set of weights agrees with all that {name} has said of how much {name} wants"
        f" things. A later statement outranks an earlier one, so the OPTIMIZER weighs {name}'s"
        f" WANTs by the latest that fit together, and sets aside {_listed(ranked)}. Ask {name}"
        f" whether {still}."
    )


def _position(file: File, first: Ranked) -> str:
    """The certainty of the ranking and the timing of this plan are separate questions."""
    review = _review(file, first)
    if not file.wants:
        words = "works."
    elif not first.sure:
        words = f"comes first though not for sure: {_behind(first.shortfall)}"
    elif first.report.robust and not review:
        return "comes first for sure."
    else:
        words = "comes first for every set of weights consistent with the travelers' choices."
    if not first.report.robust:
        words += " Timing at risk."
    return words + review


def _side_by_side(file: File, trip: Who | None, variants: Sequence[Supposed]) -> list[str]:
    """Each VARIANT asked about by the plan that comes first for it: first how it differs from
    ``trip``, the TRIP's plan shown first, then the plan with its SCOREs and its money. Where
    no plan of it works, its answer."""
    if not variants:
        return []
    shown = to_show(file.variants)
    lead = "Of the schedules considered, it" if _schedule_warning(file) else "It"
    lines = [
        "",
        "Each VARIANT asked about, by the plan that comes first for it: the TRIP with each PIN"
        " of the VARIANT as one more LOCK. Its SCOREs are under the same middle weights as those"
        " above. agloe check with the same VARIANTs gives the COMPILER's whole report on each.",
    ]
    if trip is None:
        lines[1] = "Each VARIANT has its own answer. The TRIP has no plan to compare it with."
    elif not file.wants:
        lines[1] = (
            "Each VARIANT tests a separate question. Its PINs apply only to that VARIANT."
            " agloe check with the same VARIANTs gives the COMPILER's whole report on each."
        )
    names, options = to_show(file.persons, "and"), to_show(file.options, "and")
    for supposed in variants:
        variant = next(each for each in file.variants if each.id == supposed.variant)
        lines += ["", f"VARIANT {variant.id}: {shown[variant.id]}"]
        found = supposed.found
        if isinstance(found, Report):
            if found.answer is Answer.UNDETERMINED:
                lines.append("  UNDETERMINED. The FILE does not say enough to tell.")
            else:
                lines.append(f"  {found.answer.value}: no plan of it works.")
            continue
        differs = [] if trip is None else _differs(file, trip, found.who)
        if differs:
            lines.append("  Beside the TRIP's plan shown first:")
        elif trip is not None:
            lines.append(
                "  It has the same PERSONs in the same OPTIONs as the TRIP's plan shown first."
            )
        for person, joins, leaves in differs:
            joined = _listed([options[option] for option in joins])
            left = _listed([options[option] for option in leaves])
            if joins and leaves:
                said = f"takes part in {joined} instead of {left}"
            elif joins:
                said = f"also takes part in {joined}"
            else:
                said = f"does not take part in {left}"
            lines.append(f"    {names[person]} {said}")
        first = Placed(
            found.who,
            found.shortfall,
            found.scores,
            found.far_behind,
            found.keeps,
            found.spent,
            found.starts,
            found.lengths,
        )
        lines += [f"  {lead} {_position(file, found)}", *_placed(file, first)]
        money = report.money_by_currency(file, found.report)
        if money:
            lines += ["  The money of this plan, by currency:", *(f"  {line}" for line in money)]
    return lines


def _left_out(file: File, left_out: Sequence[LeftOut]) -> list[str]:
    """What the plan shown first leaves out, of what each PERSON likes and dislikes, and why:
    the COMPILER's answer for the TRIP with each asked of it, and what that answer says."""
    if not left_out:
        return []
    names, wants = to_show(file.persons, "and"), to_show(file.wants, "and")
    lines = [
        "",
        "What this plan leaves out of what each PERSON likes and dislikes, and why: the"
        " COMPILER's answer for the TRIP with each as a must for that PERSON alone, or a must-not"
        " for a dislike. A WANT for each day is asked of each day that the plan leaves out.",
    ]
    for each in left_out:
        name = names[each.person]
        verb = "dislikes" if each.dislike else "likes"
        on = f", on {_days(each.days)}" if each.days else ""
        answer = each.why.answer
        said = f"  {name} {verb} {wants[each.want]}{on}: {answer.value}."
        if answer is Answer.FEASIBLE:
            has = f"keeps {name} clear of it" if each.dislike else f"has it for {name}"
            lines += [
                "",
                f"{said} Some plan that works {has}, and the OPTIMIZER puts this plan ahead of"
                " each such plan.",
            ]
            continue
        # What the answer says, without its first line, which names it, and the line after.
        lines += ["", said]
        lines += [
            f"    {line}" if line else ""
            for line in report.answer_in_words(each.asked, each.why)[2:]
        ]
    return lines


def _repair(file: File, repair: Repair, sampled: bool) -> list[str]:
    """The fixes of an INFEASIBLE TRIP in words, or why there is none."""
    nothing = "No plan of the TRIP works, and no fix that takes PERSONs out of LOCKs"
    if repair.unlocked is None:
        return [f"{nothing} helps: the TRIP has no LOCK."]
    if not repair.fixes:
        answer = repair.unlocked.value
        if answer == "UNDETERMINED":
            return [
                f"{nothing} makes one work for sure: with every LOCK undone, the TRIP is"
                " UNDETERMINED. No plan works for sure until more is found out."
            ]
        return [f"{nothing} helps: with every LOCK undone, the TRIP is still {answer}."]
    release = (
        " Check the TRIP again before undoing a whole LOCK. A different OPTION may be taken."
        if file.firsts
        else " Where a fix leaves PERSONs in a LOCK, undoing that LOCK whole works too."
    )
    scores = (
        "SCOREs are under the middle weights of each PERSON's ranking and choices."
        if file.wants
        else _NO_WANT
    )
    lines = [
        "No plan of the TRIP works. Each fix below takes PERSONs out of LOCKs so that one does,"
        " the fewest changes first, and then the fewest PERSONs affected. Each LOCK that a fix"
        " touches is a change, and so is each BOOKING that it leaves unused."
        f"{release} The PERSONs of each LOCK accept a fix or decline it. {scores}"
    ]
    if requests := _not_counted(file):
        lines += ["", *requests]
    for number, fix in enumerate(repair.fixes, 1):
        lines += ["", f"Fix {number}: take {_taken_out(file, fix)}", *_fixed(file, fix, sampled)]
    return lines


def _taken_out(file: File, fix: Fix) -> str:
    """Whom a fix takes out of which LOCK, in words."""
    names = to_show(file.persons, "and")
    return ", and ".join(
        f"{_listed([names[person] for person in persons])} out of {lock}"
        for lock, persons in fix.out
    )


def _fixed(file: File, fix: Fix, sampled: bool) -> list[str]:
    """What a fix counts, the DECISIONs that would make it and the plan that comes first with
    it, in words, after the line that names it."""
    names, options = to_show(file.persons, "and"), to_show(file.options, "and")
    changes = "1 change" if fix.changes == 1 else f"{fix.changes} changes"
    affected = len(fix.affected)
    persons = "1 PERSON" if affected == 1 else f"{affected} PERSONs"
    touches = f"It touches {_listed([lock for lock, _ in fix.out])}"
    if fix.unused:
        touches += f", and leaves {_listed(list(fix.unused))} unused"
    made: list[str] = []
    for lock, option, left in _decisions(file, fix):
        made.append(f"undo {lock}")
        if left:
            made.append(
                f"LOCK {_listed([names[person] for person in left])} into {_into(options, option)}"
            )
    lead = "Of the schedules considered with this fix" if sampled else "With it"
    first = fix.first
    placed = Placed(
        first.who,
        first.shortfall,
        first.scores,
        first.far_behind,
        first.keeps,
        first.spent,
        first.starts,
        first.lengths,
    )
    return [
        f"  {changes} and {persons} affected. {touches}.",
        f"  The DECISIONs that would make it: {_listed(made)}.",
        f"  {lead}, this plan {_position(file, first)}",
        *_placed(file, placed),
    ]


def _into(options: Mapping[str, str], named: str | list[str]) -> str:
    """What a LOCK puts PERSONs into, in words: its OPTION, or the first of its OPTIONs that is
    still possible."""
    if isinstance(named, str):
        return options[named]
    return f"the first of {_listed([options[option] for option in named])} that is still possible"


def _decisions(file: File, fix: Fix) -> list[tuple[str, str | list[str], tuple[str, ...]]]:
    """For each LOCK that a fix touches, its id, its OPTION and the PERSONs it leaves there, in
    the order that the LOCK names them. The fix undoes the LOCK, and LOCKs those PERSONs into
    the same OPTION where there are any. A LOCK that lists OPTIONs gives its list, in order:
    the new one lists the same."""
    found: list[tuple[str, str | list[str], tuple[str, ...]]] = []
    for id, persons in fix.out:
        lock = next(
            each for each in file.decisions if isinstance(each, Lock | FirstOf) and each.id == id
        )
        named = lock.option if isinstance(lock, Lock) else list(lock.options)
        found.append((id, named, tuple(each for each in lock.persons if each not in persons)))
    return found


def _differs(file: File, trip: Who, plan: Who) -> list[tuple[str, list[str], list[str]]]:
    """How a plan differs from the TRIP's plan shown first: for each PERSON who is in other
    OPTIONs, in the FILE's order, the OPTIONs that only the plan has them in and those that
    only the TRIP's plan has them in, each in the FILE's order."""
    differs: list[tuple[str, list[str], list[str]]] = []
    for person in file.persons:
        joins = [
            option.id
            for option, was, now in zip(file.options, trip, plan, strict=True)
            if person.id in now and person.id not in was
        ]
        leaves = [
            option.id
            for option, was, now in zip(file.options, trip, plan, strict=True)
            if person.id in was and person.id not in now
        ]
        if joins or leaves:
            differs.append((person.id, joins, leaves))
    return differs


def as_json(
    file: File,
    ranked: Ranked | Report,
    repair: Repair | None = None,
    variants: Sequence[Supposed] = (),
    left_out: Sequence[LeftOut] = (),
) -> dict[str, object]:
    """The OPTIMIZER's report as JSON.

    ``first`` is about the plan shown first, or None where no plan works. Each SCORE and the
    total are exact, as fractions written as text: "95", or "670/9". The worst shortfall is
    the millionth it comes to, written the same way: "21666667/1000000".
    Where the FILE relies on estimates or assumptions about what an OPTION delivers,
    ``verify_ratings`` lists the FACTs to check across all the rankings.
    ``rival`` is the plan that can beat it by its worst shortfall, or None where it is first
    for sure: who takes part in which OPTION, and for each PERSON for whom it can be better,
    the OPTIONs that each plan has them in and the DEGREE OF SATISFACTION that each delivers
    of each WANT they hold, where the two plans differ.
    ``keeps`` lists the likes and dislikes that the plan keeps, each a WANT
    and the PERSON, as it does for each plan below.
    ``could_gain`` says what the plan could deliver more of, where nobody has said: for each
    PERSON and WANT, the OPTIONs that nobody has said about, whether one of them would have to
    SATISFY the WANT at 10 or none of them SATISFY it, and how much the PERSON's SCORE could
    rise by. ``could_reach`` gives the SCORE that each of those PERSONs could reach.
    ``days_without`` gives, for each PERSON and each WANT for each day that they like, the
    days on which the plan delivers nothing of it, as it counts what it is sure of, each a date
    on the WANT's clocks: "2027-05-15", with how much the PERSON's SCORE could ``rise`` where
    what nobody has said yet delivered it at 10 on each of them, nothing where the FILE lists
    every OPTION that SATISFIES it.
    ``alone`` says whether the plan is the only one that works and holds nothing needless.
    ``left_out`` lists what the plan leaves out of what each PERSON likes and dislikes: the
    ``person``, the ``want``, whether it is a ``dislike``, the ``days`` of a WANT for each day
    that it leaves out, written as for ``days_without``, and under ``report`` what the
    COMPILER's report on the TRIP with it asked of it says of its answer.
    ``best`` is the best SCORE: the highest total under the middle weights of a plan that
    works, to the millionth. ``unknowns`` lists each FACT that nobody has stated and that
    could raise it: the ``option``, the ``want``, the ``degree`` that the FACT would state, and
    how much the best SCORE could ``rise``, the one that could raise it most first.
    ``questions`` lists the questions of the report, the one whose answer could change a SCORE
    the most first: each with its ``kind``, ``choose`` for which of the plan and its rival the
    PERSON would rather have, ``satisfies`` for a FACT of ``unknowns``, and ``days`` for days
    without, the most that a SCORE could ``change`` by, and what it is about: the PERSON whose
    SCORE it is and, for days, the WANT and the days as ``days_without`` writes them, or the
    FACT as ``unknowns`` writes it.
    ``far_behind`` names the PERSONs whom the plan leaves far behind. ``next`` lists the
    plans ranked next, in order, and ``raising_the_lowest`` the plans that raise the lowest
    SCORE, as ``optimizer.raising_the_lowest`` lists them. Each of
    these has who takes part in which OPTION, its worst shortfall, each PERSON's SCORE, the
    total and the PERSONs it leaves far behind.
    ``unranked`` gives each PERSON who holds a WANT they have not ranked, with those WANTs:
    what is left for them to rank. ``no_wants_yet`` names each PERSON who holds no WANT.
    ``gone_ahead`` lists what a DECISION goes ahead without, of what a PERSON has not said:
    the PERSON, the DECISION, who made it and when, as the FILE writes a time, and the WANTs
    whose ranking it goes ahead without, or none where the PERSON holds no WANT.
    ``set_aside`` gives each PERSON whose rankings and choices do not fit together, with the
    ids of those that the OPTIMIZER sets aside, under ``decisions``. ``no_amounts`` gives
    each WANT to spend less that names no amounts, with the ``persons`` who like it.
    ``report`` is the COMPILER's report on the plan shown first, or on the TRIP where no
    plan works.
    ``variants`` is there where ``variants`` are given: for each VARIANT asked about, its id,
    its name, its answer, and the plan that comes first for it, or None where no plan of it
    works. That plan has first, under ``differs``, each PERSON whom it has in other OPTIONs
    than the TRIP's plan shown first: the OPTIONs that only it has them in, under ``joins``,
    and those that only the TRIP's plan has them in, under ``leaves``. Then it is written as
    each plan ranked next is, with whether it comes first for sure, its money by currency as
    the COMPILER's report on it gives it under ``totals``, and that whole ``report``.
    ``repair`` is there where ``repair`` is given, for an INFEASIBLE TRIP: under ``fixes``,
    each fix with the PERSONs it takes ``out`` of each LOCK, the BOOKINGs it leaves
    ``unused``, its number of ``changes``, the PERSONs ``affected``, the ``decisions`` that
    would make it, as the FILE would write them but with no id and no reason, and the plan
    that comes ``first`` with it, written as each plan ranked next is, with whether it comes
    first for sure; and under ``unlocked`` the answer for the TRIP with every LOCK undone, or None
    where it has no LOCK.
    """
    search: dict[str, object] = {"schedule_search": "sampled"} if _schedule_warning(file) else {}
    if ratings := _ratings_to_check(file):
        search["verify_ratings"] = list(ratings)
    trip = None if isinstance(ranked, Report) else ranked.who
    side = (
        {"variants": [_supposed_as_json(file, trip, each) for each in variants]} if variants else {}
    )
    if isinstance(ranked, Report):
        found = report.as_json(file, ranked)
        mended = {} if repair is None else {"repair": _repair_as_json(file, repair)}
        return {
            "answer": found["answer"],
            **(search if _has_ranking(repair, variants) else {}),
            "first": None,
            **mended,
            **side,
            "report": found,
        }
    return {
        "answer": ranked.report.answer.value,
        **search,
        "first": {
            "sure": ranked.sure,
            "alone": ranked.alone,
            "shortfall": str(ranked.shortfall),
            "keeps": _keeps_as_json(ranked.keeps),
            "spends": _spent_as_json(file, ranked.spent),
            **_apart_as_json(file, ranked.who),
            "starts": _starts_as_json(file, ranked.starts),
            **_lengths_as_json(ranked.lengths),
            "rival": None if ranked.rival is None else _rival_as_json(file, ranked),
            "scores": [{"person": person, "score": str(score)} for person, score in ranked.scores],
            "total": str(ranked.total),
            "could_gain": [
                {
                    "person": gain.person,
                    "want": gain.want,
                    "options": list(gain.options),
                    "satisfies": gain.satisfies,
                    "exactly": gain.exactly,
                    "rise": str(gain.rise),
                }
                for gain in ranked.gains
            ],
            "could_reach": [
                {"person": person, "score": str(score)} for person, score in ranked.could_reach
            ],
            "days_without": [
                {
                    "person": each.person,
                    "want": each.want,
                    "days": [date.fromordinal(day).isoformat() for day in each.days],
                    "rise": str(each.rise),
                }
                for each in days_without(file, ranked.who)
            ],
            "left_out": [
                {
                    "person": each.person,
                    "want": each.want,
                    "dislike": each.dislike,
                    "days": [date.fromordinal(day).isoformat() for day in each.days],
                    "report": report.said_of_the_answer(each.asked, each.why),
                }
                for each in left_out
            ],
            "best": str(ranked.best),
            "unknowns": [
                {**_unknown_as_json(each), "rise": str(each.rise)} for each in ranked.unknowns
            ],
            "questions": [_question_as_json(each) for each in questions(file, ranked)],
            "far_behind": list(ranked.far_behind),
            "next": [_placed_as_json(file, plan) for plan in ranked.next],
            "raising_the_lowest": [
                _placed_as_json(file, plan) for plan in ranked.raising_the_lowest
            ],
            "unranked": [
                {"person": person, "wants": list(free)} for person, free in ranked.unranked
            ],
            "no_wants_yet": list(ranked.no_wants_yet),
            "gone_ahead": [
                {
                    "person": each.person,
                    "decision": each.decision,
                    "by": each.by,
                    "at": written(each.at, file.zone),
                    "unranked": list(each.unranked),
                }
                for each in ranked.gone_ahead
            ],
            "set_aside": [
                {"person": person, "decisions": list(ids)} for person, ids in ranked.set_aside
            ],
            "no_amounts": [
                {"want": want, "persons": list(persons)} for want, persons in ranked.no_amounts
            ],
            "not_counted": [
                {"want": want, "persons": list(persons)} for want, persons in not_counted(file)
            ],
            "weighs_nothing": [
                {"person": person, "wants": list(wants)} for person, wants in weighs_nothing(file)
            ],
        },
        **side,
        "report": report.as_json(
            file,
            ranked.report,
            [option for option, _ in ranked.starts],
            lengths_set(file, ranked.who, ranked.lengths),
        ),
    }


def _unknown_as_json(unknown: Unknown | UnknownPrice) -> dict[str, object]:
    """A FACT that nobody has stated or a price that nobody knows, as JSON, by its kind."""
    if isinstance(unknown, UnknownPrice):
        if isinstance(unknown.price_of, tuple):
            source, into = unknown.price_of
            return {"kind": "rate", "from": source, "to": into}
        return {"kind": "price", "price_of": unknown.price_of}
    fact = {"option": unknown.option, "want": unknown.want, "degree": unknown.degree}
    return {"kind": "satisfies", **fact}


def _question_as_json(question: Question) -> dict[str, object]:
    """One question of the report as JSON: its kind, by how much a SCORE could change, and
    what it is about: the PERSON whose SCORE it is, or the FACT that nobody has stated."""
    change = str(question.change)
    about = question.about
    if about is None:
        return {"kind": "choose", "person": question.person, "change": change}
    if isinstance(about, Unknown | UnknownPrice):
        fact = _unknown_as_json(about)
        return {"kind": fact.pop("kind"), "change": change, **fact}
    days = [date.fromordinal(day).isoformat() for day in about.days]
    shape = {"person": question.person, "change": change, "want": about.want, "days": days}
    return {"kind": "days", **shape}


def _supposed_as_json(file: File, trip: Who | None, supposed: Supposed) -> dict[str, object]:
    """One VARIANT by the plan that comes first for it, as JSON. ``trip`` is the TRIP's plan
    shown first."""
    variant = next(each for each in file.variants if each.id == supposed.variant)
    found = supposed.found
    first: dict[str, object] | None = None
    checked = found if isinstance(found, Report) else found.report
    setting = [] if isinstance(found, Report) else [option for option, _ in found.starts]
    lengthened = [] if isinstance(found, Report) else lengths_set(file, found.who, found.lengths)
    if not isinstance(found, Report):
        placed = Placed(
            found.who,
            found.shortfall,
            found.scores,
            found.far_behind,
            found.keeps,
            found.spent,
            found.starts,
            found.lengths,
        )
        money = report.money_totals(file, found.report)
        first = {}
        if trip is not None:
            first["differs"] = [
                {"person": person, "joins": joins, "leaves": leaves}
                for person, joins, leaves in _differs(file, trip, found.who)
            ]
        first.update({"sure": found.sure, **_placed_as_json(file, placed)})
        first["money"] = money
    return {
        "id": variant.id,
        "name": variant.name,
        "answer": checked.answer.value,
        "first": first,
        "report": report.as_json(file.supposing(variant), checked, setting, lengthened),
    }


def _repair_as_json(file: File, repair: Repair) -> dict[str, object]:
    """The fixes of an INFEASIBLE TRIP, as JSON."""
    fixes: list[dict[str, object]] = []
    for fix in repair.fixes:
        decisions: list[dict[str, object]] = []
        for lock, option, left in _decisions(file, fix):
            decisions.append({"undoes": lock})
            if left:
                decisions.append({"lock": option, "persons": list(left)})
        first = fix.first
        placed = Placed(
            first.who,
            first.shortfall,
            first.scores,
            first.far_behind,
            first.keeps,
            first.spent,
            first.starts,
            first.lengths,
        )
        fixes.append(
            {
                "out": [{"lock": lock, "persons": list(persons)} for lock, persons in fix.out],
                "unused": list(fix.unused),
                "changes": fix.changes,
                "affected": list(fix.affected),
                "decisions": decisions,
                "first": {"sure": first.sure, **_placed_as_json(file, placed)},
            }
        )
    unlocked = None if repair.unlocked is None else repair.unlocked.value
    return {"fixes": fixes, "unlocked": unlocked}


def _rival_as_json(file: File, ranked: Ranked) -> dict[str, object]:
    """The rival of the plan shown first, as JSON."""
    if ranked.rival is None:
        raise ValueError("the plan shown first is first for sure")
    plan = _plan_as_json(file, ranked.rival.who)
    questions: list[dict[str, object]] = []
    shown, rival = ranked.plan, ranked.rival.plan
    for person in ranked.rival.closer:
        differ, sides = _sides(file, shown, rival, person)
        # Each side is what a choice between the two plans records, as the FILE writes it.
        mine, other = (
            {
                "options": options,
                "delivers": [
                    {"want": want, "degree": _degree_as_json(gives.get(want, 0))} for want in differ
                ],
            }
            for options, gives in sides
        )
        questions.append({"person": person, "shown": mine, "rival": other})
    return {
        "plan": plan,
        "keeps": _keeps_as_json(ranked.rival.keeps),
        "spends": _spent_as_json(file, ranked.rival.spent),
        **_apart_as_json(file, ranked.rival.who),
        "starts": _starts_as_json(file, ranked.rival.starts),
        **_lengths_as_json(ranked.rival.lengths),
        "questions": questions,
    }


def _placed_as_json(file: File, plan: Placed) -> dict[str, object]:
    """A plan of the ranking, as JSON."""
    return {
        "plan": _plan_as_json(file, plan.who),
        "keeps": _keeps_as_json(plan.keeps),
        "spends": _spent_as_json(file, plan.spent),
        **_apart_as_json(file, plan.who),
        "starts": _starts_as_json(file, plan.starts),
        **_lengths_as_json(plan.lengths),
        "shortfall": str(plan.shortfall),
        "scores": [{"person": person, "score": str(score)} for person, score in plan.scores],
        "total": str(plan.total),
        "far_behind": list(plan.far_behind),
    }


def _plan_as_json(file: File, who: Who) -> list[dict[str, object]]:
    """Who takes part in which OPTION of a plan, as JSON: each OPTION with somebody in it."""
    return [
        {"option": option.id, "persons": list(persons)}
        for option, persons in zip(file.options, who, strict=True)
        if persons
    ]


def _lengths_as_json(lengths: Lengths) -> dict[str, object]:
    """How long a plan has each OPTION take whose length it counts, as JSON, where there is
    one: the OPTION and the length, as the FILE writes a length."""
    if not lengths:
        return {}
    return {
        "lengths": [{"option": option, "takes": length_written(took)} for option, took in lengths]
    }


def _starts_as_json(file: File, starts: Starts) -> list[dict[str, str]]:
    """When a plan has each OPTION start where it sets that, as JSON: the OPTION and the time,
    as the FILE writes a time, in the report's time zone."""
    return [{"option": option, "at": written(moment, file.zone)} for option, moment in starts]


def _keeps_as_json(keeps: Keeps) -> list[dict[str, str]]:
    """The likes and dislikes of WANTs about the whole ITINERARY that a plan keeps, as JSON."""
    return [{"want": want, "person": person} for want, person in keeps]


def _spent_as_json(file: File, spent: Spent) -> list[dict[str, object]]:
    """What a plan spends in the scope of each WANT to spend less, as JSON: the WANT, the
    amount as money, or None where nobody knows it, and the BOOKINGs whose payments nobody
    knows, which it spends besides that amount."""
    return [
        {
            "want": want.id,
            "amount": None
            if amount is None
            else {"amount": _spent_amount(want, amount), "currency": want.spends.currency},
            "besides": list(amount.bookings) if isinstance(amount, Besides) else [],
        }
        for want, amount in zip(file.spending, spent, strict=True)
        if want.spends is not None
    ]


def _apart_as_json(file: File, who: Who) -> dict[str, list[dict[str, object]]]:
    """How often a plan has each PERSON who likes a WANT to be together apart from the
    PERSONs it names, as ``apart_in`` counts it, as JSON: under ``apart``, the WANT, the
    PERSON, the ``times`` and the ``fewest`` times that a plan that works can, as
    ``fewest_apart`` gives them, for each such WANT in the FILE's order and each PERSON who
    likes it in theirs. Nothing where no PERSON likes such a WANT."""
    apart: list[dict[str, object]] = [
        {
            "want": want.id,
            "person": person.id,
            "times": apart_in(file, together, who, person.id),
            "fewest": fewest_apart(file, want, person.id),
        }
        for want in file.wants
        if (together := want.together) is not None
        for person in file.persons
        if person.id in want.likes
    ]
    return {"apart": apart} if apart else {}


def _apart(file: File, who: Who, before: str = "apart ") -> list[str]:
    """How often a plan has each PERSON who likes a WANT to be together apart from the
    PERSONs it names, as ``apart_in`` counts it, one WANT to a line, with the fewest times
    that a plan that works can, as ``fewest_apart`` gives them, where that is more than
    none."""
    wants = to_show(file.wants)
    names = to_show(file.persons, "and")
    lines: list[str] = []
    for want in file.wants:
        if want.together is None:
            continue
        times = [
            f"{apart_in(file, want.together, who, person.id)} for {names[person.id]}"
            + (f" ({fewest} at the fewest)" if fewest else "")
            for person in file.persons
            if person.id in want.likes
            for fewest in (fewest_apart(file, want, person.id),)
        ]
        if times:
            lines.append(f"  {wants[want.id]}: {before}{_listed(times)}")
    return lines


def _spent_amount(want: Want, amount: int) -> str:
    """An amount that a plan spends in the scope of a WANT to spend less, in its own unit, as
    text: with as many decimal places as the WANT's own amounts, and more where it needs
    them."""
    if want.spends is None:
        return report.amount(amount, 0)
    return report.amount(amount, want.spends.places, want.spends.shift)


def _spent(file: File, spent: Spent, before: str = "spends ") -> list[str]:
    """What a plan spends in the scope of each WANT to spend less, one WANT to a line."""
    wants = to_show(file.wants)
    lines: list[str] = []
    for want, amount in zip(file.spending, spent, strict=True):
        if want.spends is None:
            continue
        said = (
            "an amount that nobody knows"
            if amount is None
            else f"{_spent_amount(want, amount)} {want.spends.currency}"
        )
        if isinstance(amount, Besides):
            said += f", besides what {_listed(list(amount.bookings))} paid, which nobody knows"
        lines.append(f"  {wants[want.id]}: {before}{said}")
    return lines


def _behind(shortfall: Fraction) -> str:
    """What a plan's worst shortfall says, in words."""
    if shortfall <= 0:
        return (
            "no set of weights that agrees with every PERSON's ranking and choices puts another"
            " above it."
        )
    return f"another plan can have a higher total, by {points(shortfall)} at most."


def _placed(file: File, plan: Placed) -> list[str]:
    """A plan of the ranking in words, after the line that gives its place."""
    names = to_show(file.persons, "and")
    scores = [f"{names[person]} {points(score)}" for person, score in plan.scores]
    lines = [
        *_plan(file, plan.who, plan.keeps, plan.spent, plan.starts, plan.lengths),
        f"  SCOREs: {'; '.join([*scores, f'in all {points(plan.total)}'])}"
        if file.wants
        else f"  {_NO_SCORES}",
    ]
    if plan.far_behind:
        lines.append(f"  {_left_behind(file, plan.far_behind, 'It')}")
    return lines


def _left_behind(file: File, persons: Sequence[str], plan: str) -> str:
    """The sentence that names the PERSONs a plan leaves far behind."""
    names = to_show(file.persons, "and")
    who = _listed([names[person] for person in persons])
    each = f"{who}'s SCORE is" if len(persons) == 1 else "each one's SCORE is"
    return (
        f"{plan} leaves {who} far behind: {each} less than half the average of the others' SCOREs."
    )


def _ordinal(number: int) -> str:
    """1st, 2nd, 3rd, 4th, ..., 11th, 12th, 13th, ..., 21st."""
    if number % 100 in (11, 12, 13):
        return f"{number}th"
    return f"{number}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th') }"


def _compare_plans(file: File, ranked: Ranked) -> list[str]:
    """Show the rival when one can beat the first plan, otherwise the second if listed."""
    if ranked.rival is not None:
        alternative: Rival | Placed = ranked.rival
        label = "  The plan that can beat it:"
    elif ranked.next:
        alternative = ranked.next[0]
        label = "  Ranked second:"
    else:
        return []
    starts, other_starts = dict(ranked.starts), dict(alternative.starts)
    lengths, other_lengths = dict(ranked.lengths), dict(alternative.lengths)
    changed = {
        option.id
        for option, first, other in zip(file.options, ranked.who, alternative.who, strict=True)
        if first != other
        or starts.get(option.id) != other_starts.get(option.id)
        or lengths.get(option.id) != other_lengths.get(option.id)
    }
    if not changed:
        return []

    def side(plan: Ranked | Rival | Placed) -> list[str]:
        options = _participation(file, plan.who, plan.starts, plan.lengths, changed)
        return [f"  {line}" for line in options] or ["    None of these OPTIONs."]

    return [
        "",
        "Where the plans differ in who takes part, start time or length:",
        "  Ranked first:",
        *side(ranked),
        label,
        *side(alternative),
    ]


def _plan(
    file: File,
    who: Who,
    keeps: Keeps = (),
    spent: Spent = (),
    starts: Starts = (),
    lengths: Lengths = (),
) -> list[str]:
    """Who takes part in which OPTION of a plan, one OPTION to a line, with when it starts
    where the plan sets that and how long it takes where the plan counts that, and then the
    likes and dislikes it keeps and what it spends for each WANT to spend less, one WANT to a
    line."""
    lines = _participation(file, who, starts, lengths) or ["  nobody takes part in any OPTION"]
    return lines + _kept(file, keeps) + _spent(file, spent) + _apart(file, who)


def _participation(
    file: File, who: Who, starts: Starts, lengths: Lengths, only: set[str] | None = None
) -> list[str]:
    """The same OPTION lines for the full plan and the comparison."""
    options = to_show(file.options)
    names = to_show(file.persons, "and")
    return [
        f"  {options[option.id]}: {_listed([names[person] for person in persons])}"
        + _starting(file, option.id, starts, ", ")
        + _taking(option.id, lengths)
        for option, persons in zip(file.options, who, strict=True)
        if persons and (only is None or option.id in only)
    ]


def _taking(option: str, lengths: Lengths) -> str:
    """How long a plan has an OPTION take, in words, where it counts that: taking 3 h. Nothing
    where it does not."""
    for each, length in lengths:
        if each == option:
            return f", taking {report.length_in_words(length)}"
    return ""


def _starting(file: File, option: str, starts: Starts, before: str = " ") -> str:
    """When a plan has an OPTION start, in words, where it sets that: starting at 6:45 pm on
    Saturday 15 May 2027. Nothing where it does not.

    The start is on the clocks of the FACT about the OPTION's start, and where that writes no
    time, on those of the first preference about the time of day that counts the OPTION: the
    plan sets the start by them. On clocks other than the TRIP's, the time names its zone."""
    zone = file.zones_of(option)[0] or next(
        (
            want.starts_preferred.zone
            for want in file.wants
            if want.starts_preferred is not None
            and counts_start(file, want.starts_preferred, option)
        ),
        None,
    )
    clock = report.Clock(file.zone, offsets=False).on(zone)
    for each, moment in starts:
        if each == option:
            return f"{before}starting at {clock.moment(moment)}"
    return ""


def _kept(file: File, keeps: Keeps) -> list[str]:
    """The likes and dislikes of WANTs about the whole ITINERARY that a plan keeps, one WANT
    to a line, in the FILE's order: who likes it, and who dislikes it."""
    wants = to_show(file.wants)
    names = to_show(file.persons, "and")
    lines: list[str] = []
    for want in file.wants:
        kept = {person for each, person in keeps if each == want.id}
        said = [
            f"{how} by {_listed([names[person] for person in persons if person in kept])}"
            for how, persons in (("liked", want.likes), ("disliked", want.dislikes))
            if kept & set(persons)
        ]
        if said:
            lines.append(f"  {wants[want.id]}: {', '.join(said)}")
    return lines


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
    shown, rival = ranked.plan, ranked.rival.plan
    for person in ranked.rival.closer:
        differ, sides = _sides(file, shown, rival, person)
        said: list[str] = []
        for (taken, gives), (_, _, _, starts, lengths) in zip(sides, (shown, rival), strict=True):
            parts = [
                f"{wants[want]}{' (disliked)' if signs[person][want] < 0 else ''} at"
                f" {_degree(gives.get(want, 0))}"
                for want in differ
            ]
            named = [
                options[option] + _starting(file, option, starts) + _taking(option, lengths)
                for option in taken
            ]
            where = _listed(named) or "no OPTION"
            said.append(f"{where}, with {_listed(parts)}")
        found.append((person, said[0], said[1]))
    return found


def _gains(file: File, ranked: Ranked) -> list[str]:
    """What the plan shown first could gain, one line for each PERSON and WANT."""
    names = to_show(file.persons)
    return [
        f"  {names[gain.person]}, by up to {points(gain.rise)}, if {_turns_out(file, gain)}"
        for gain in ranked.gains
    ]


def _turns_out(file: File, gain: Gain) -> str:
    """What the OPTIONs that nobody has said about would have to turn out to be. Of a WANT that
    counts, they are about the WANT it names, and each of them counts."""
    wants = to_show(file.wants)
    counts = next(want.counts for want in file.wants if want.id == gain.want)
    if counts is not None:
        named = wants[counts.of]
        if len(gain.options) == 1:
            option = to_show(file.options)[gain.options[0]]
            verb = "SATISFIES" if gain.satisfies else "does not SATISFY"
            return f"{option} {verb} {named}"
        options = to_show(file.options, "and")
        which = _listed([options[option] for option in gain.options])
        if gain.exactly is not None:
            verb = "SATISFIES" if gain.exactly == 1 else "SATISFY"
            return f"exactly {gain.exactly} of {which} {verb} {named}"
        return f"{'each' if gain.satisfies else 'none'} of {which} SATISFIES {named}"
    if gain.satisfies:
        options = to_show(file.options, "or")
        which = _listed([options[option] for option in gain.options], "or")
        return f"{which} SATISFIES {wants[gain.want]} at 10"
    if len(gain.options) == 1:
        return f"{to_show(file.options)[gain.options[0]]} does not SATISFY {wants[gain.want]}"
    options = to_show(file.options, "and")
    which = _listed([options[option] for option in gain.options])
    return f"none of {which} SATISFIES {wants[gain.want]}"


def _fact(file: File, unknown: Unknown | UnknownPrice) -> str:
    """The FACT that nobody has stated, or the price that nobody knows turned out as well as it
    can, in words."""
    if isinstance(unknown, UnknownPrice):
        if isinstance(unknown.price_of, tuple):
            source, into = unknown.price_of
            return f"one {source} is worth nothing in {into}"
        record = next(fact for fact in file.facts if fact.id == unknown.price_of)
        if isinstance(record, Offer):
            return f"a place of {record.id} costs nothing"
        return f"{record.id} paid nothing"
    option = to_show(file.options)[unknown.option]
    want = to_show(file.wants)[unknown.want]
    if unknown.degree:
        return f"{option} SATISFIES {want} at {unknown.degree}"
    return f"{option} does not SATISFY {want}"


def _asked(file: File, question: Question) -> str:
    """One question of the report, in words, with how much its answer could change a SCORE."""
    name = "" if question.person is None else to_show(file.persons)[question.person]
    by = points(question.change)
    about = question.about
    if about is None:
        return (
            f"which of the two plans below {name} would rather have. {name}'s SCORE could be"
            f" up to {by} higher with the other one."
        )
    if isinstance(about, Unknown):
        return f"whether {_fact(file, about)}. The best SCORE could rise by up to {by}."
    if isinstance(about, UnknownPrice):
        if isinstance(about.price_of, tuple):
            source, into = about.price_of
            return f"what one {source} is worth in {into}. The best SCORE could rise by up to {by}."
        record = next(fact for fact in file.facts if fact.id == about.price_of)
        what = f"a place of {record.id} costs" if isinstance(record, Offer) else f"{record.id} paid"
        return f"what {what}. The best SCORE could rise by up to {by}."
    want = to_show(file.wants)[about.want]
    return (
        f"what could deliver {want} to {name} on {_days(about.days)}. {name}'s SCORE could rise"
        f" by up to {by}."
    )


def _without(file: File, without: Sequence[Without]) -> list[str]:
    """The days on which the plan shown first delivers nothing of a WANT for each day, one
    line for each PERSON and WANT."""
    names = to_show(file.persons)
    wants = to_show(file.wants)
    return [
        f"  {names[each.person]}, {wants[each.want]}, {_could_rise(file, each)}: {_days(each.days)}"
        for each in without
    ]


def _could_rise(file: File, without: Without) -> str:
    """By how much the SCORE could rise where what nobody has said delivered the WANT on those
    days, or that nothing could, where the FILE lists every OPTION that SATISFIES it."""
    if file.complete_for(without.want) is not None:
        return "none for sure, since the FILE lists all that can deliver it"
    return f"by up to {points(without.rise)}"


def _days(days: Sequence[int]) -> str:
    """Days in their order, as a sentence names them. Three or more one after another are
    named by the first and the last: Friday 2 April 2027 to Sunday 4 April 2027."""
    runs: list[list[int]] = []
    for day in days:
        if runs and runs[-1][-1] + 1 == day:
            runs[-1].append(day)
        else:
            runs.append([day])
    named: list[str] = []
    for run in runs:
        ends = [report.date_name(date.fromordinal(day)) for day in (run[0], run[-1])]
        if len(run) >= 3:
            named.append(" to ".join(ends))
        else:
            named += [report.date_name(date.fromordinal(day)) for day in run]
    return _listed(named)


def _sides(
    file: File, shown: Plan, rival: Plan, person: str
) -> tuple[list[str], list[tuple[list[str], Mapping[str, Degree]]]]:
    """The two plans for one PERSON alone.

    First the WANTs they hold, not at 0, on which the two plans differ, in the FILE's order.
    Then for each plan, the OPTIONs it has them in, in the FILE's order, and what it delivers
    to them.
    """
    sides = [
        (
            [
                option.id
                for option, persons in zip(file.options, plan[0], strict=True)
                if person in persons
            ],
            delivered(file, *plan)[person],
        )
        for plan in (shown, rival)
    ]
    held = next(holder.signs for holder in holders(file) if holder.person == person)
    (_, mine), (_, theirs) = sides
    return [want for want in held if mine.get(want, 0) != theirs.get(want, 0)], sides


def _degree(degree: Degree) -> str:
    """What a plan delivers of a WANT, in words: a whole number, or for a WANT for each day a
    mean, to a tenth."""
    return points(Fraction(degree))


def _degree_as_json(degree: Degree) -> int | str:
    """What a plan delivers of a WANT, as JSON: a whole number, or a fraction written as text,
    as a choice records it."""
    exact = Fraction(degree)
    return exact.numerator if exact.denominator == 1 else str(exact)


def points(amount: Fraction) -> str:
    """A SCORE in words, to a tenth: 95, 74.4, -3.3. A half goes to the even tenth."""
    tenths = round(amount * 10)
    return str(Decimal(tenths).scaleb(-1)) if tenths % 10 else str(tenths // 10)


def _listed(names: list[str], joins: str = "and") -> str:
    """Names joined as a sentence would: Alex, Sam and Jo, or with ``joins`` "or", Alex, Sam
    or Jo."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} {joins} {names[-1]}"


def weighed_as_text(file: File, weighed: Weighed) -> str:
    """What each PIN rules out, and what hangs on the ways, in plain words, ending with a line
    break, as "What a PIN rules out, and what hangs on the ways" says."""
    if weighed.best is None:
        return (
            "No plan of the TRIP works in the worst case, so there is nothing to weigh."
            " agloe check says why.\n"
        )
    persons, options = to_show(file.persons, "and"), to_show(file.options, "and")
    warning = _schedule_warning(file)
    if warning:
        lines = [
            f"The best SCORE under the middle weights is {points(weighed.best)}."
            f" Each SCORE covers only the schedules considered. {warning}"
        ]
    else:
        lines = [
            "The best SCORE of a plan that works, under the middle weights:"
            f" {points(weighed.best)}."
        ]
    if weighed.pins:
        variants = to_show(file.variants)
        lines += [
            "",
            "What each PIN rules out: each PERSON whom no plan that works then has in an OPTION"
            " that some plan of the TRIP has them in. Then the best SCORE left:",
        ]
        for pin in weighed.pins:
            if pin.asked:
                what = f"VARIANT {pin.variant.id}, {variants[pin.variant.id]}"
            else:
                (lock,) = pin.variant.pins
                what = f"{persons[lock.persons[0]]} in {options[lock.option]}"
            if pin.best is None:
                lines.append(
                    f"  {what}: no plan works with it, so it rules out every PERSON in every"
                    " OPTION."
                )
                continue
            out = "; ".join(
                f"{_listed([persons[person] for person in ruled])} in {options[option]}"
                for option, ruled in pin.rules_out
            )
            said = f"rules out {out}" if out else "rules out nothing"
            lines.append(f"  {what}: {said}. Best SCORE left: {points(pin.best)}.")
    if weighed.unavailable:
        lines += [
            "",
            "What hangs on the ways: the best SCORE with them UNAVAILABLE, in no ITINERARY:",
        ]
        for each in weighed.unavailable:
            lines.append(f"  {_unavailable(file, each)}")
    return "\n".join(lines) + "\n"


def _unavailable(file: File, each: Unavailable) -> str:
    """One set of OPTIONs and WAYs supposed UNAVAILABLE, and what hangs on them, in words."""
    options, ways = to_show(file.options, "and"), to_show(file.ways, "and")
    listed = _listed(
        [
            *(options[option] for option in each.options),
            *(f"the WAY {ways[way]}" for way in each.ways),
        ]
    )
    kind = each.about[0]
    if kind == "option":
        what, them = options[each.about[1]], "it"
    elif kind == "want":
        what, them = f"The ways to deliver {to_show(file.wants)[each.about[1]]}, {listed}", "them"
    else:
        places = to_show(file.places)
        what = f"From {places[each.about[1]]} to {places[each.about[2]]}, {listed}"
        them = "them"
    if each.locks:
        locks = _listed(list(each.locks))
        naming = f"the LOCK {locks} names" if len(each.locks) == 1 else f"the LOCKs {locks} name"
        return f"{what}: no plan works without {them}, since {naming} {them}."
    if each.best is None:
        return f"{what}: no plan works without {them}."
    return f"{what}: {points(each.best)} without {them}."


def weighed_as_json(file: File, weighed: Weighed) -> dict[str, object]:
    """What each PIN rules out, and what hangs on the ways, as JSON."""

    def score(best: Fraction | None) -> str | None:
        return None if best is None else str(best)

    pins: list[dict[str, object]] = []
    for pin in weighed.pins:
        if pin.asked:
            what: dict[str, object] = {"variant": pin.variant.id}
        else:
            (lock,) = pin.variant.pins
            what = {"option": lock.option, "person": lock.persons[0]}
        ruled = [{"option": option, "persons": list(persons)} for option, persons in pin.rules_out]
        pins.append({**what, "rules_out": ruled, "best": score(pin.best)})
    unavailable: list[dict[str, object]] = []
    for each in weighed.unavailable:
        kind = each.about[0]
        if kind == "travel":
            about: dict[str, str] = {"origin": each.about[1], "destination": each.about[2]}
        else:
            about = {kind: each.about[1]}
        unavailable.append(
            {
                "about": about,
                "options": list(each.options),
                "ways": list(each.ways),
                "locks": list(each.locks),
                "best": score(each.best),
            }
        )
    result: dict[str, object] = {
        "best": score(weighed.best),
        "pins": pins,
        "unavailable": unavailable,
    }
    if weighed.best is not None and _schedule_warning(file):
        result["schedule_search"] = "sampled"
    return result
