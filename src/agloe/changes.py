"""Preview the effect of added records, then write only the FILE and proposal reviewed."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from agloe import compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, Satisfies, asking, json_document, load, parse, the_schema
from agloe.names import to_show
from agloe.view.write import Changed, put_into, with_records

type Records = dict[str, list[dict[str, Any]]]
_STALE = "The FILE or proposal has changed. Preview them again before applying."


def _read(path: Path) -> bytes:
    if not path.is_file():
        raise FileError([f"{path} must be a regular file."])
    return path.read_bytes()


def _proposed(text: str, proposal: object) -> tuple[File, File, bytes]:
    original = parse(text)
    if not isinstance(proposal, dict) or not proposal:
        raise FileError(["Propose one or more lists of records to append."])
    document = cast(Records, json_document(text))
    lists = json.loads(the_schema())["properties"]
    additions = cast(dict[str, object], proposal)
    for name, group in additions.items():
        if name not in lists or not isinstance(group, list) or not group:
            raise FileError([f"/{name} must name a nonempty list of FILE records."])
        document.setdefault(name, []).extend(cast(list[dict[str, Any]], group))
    # Validate before serialization. In particular a nonintegral number must never round
    # to an acceptable integer on its way through the writer.
    changed = load(document)
    for name, group in additions.items():
        text = with_records(text, name, cast(list[object], group))
    if json_document(text) != document:
        raise AssertionError("the writer changed more than the proposed records")
    return original, changed, text.encode("utf-8")


def _impact(file: File, result: Report) -> dict[str, object]:
    """The amounts known even when no itinerary is shown. No plan gives no purchase total."""
    known = report.known_money(file, result)
    impact: dict[str, object] = {
        "answer": result.answer.value,
        "robust": result.robust,
        "known_money": known,
    }
    if result.variants:
        impact["variants"] = [
            {"id": v.id, "name": v.name, **_impact(file.supposing(v), checked.report)}
            for v, checked in zip(file.variants, result.variants, strict=True)
        ]
    return impact


def _asking(file: File, variants: Sequence[str], side: str) -> File:
    try:
        return asking(file, variants)
    except FileError as error:
        raise FileError([f"{side}: {p}" for p in error.problems]) from error


def _decisions(file: File) -> set[str]:
    # A DECISION to undo another counts too. Losing it can restore an earlier LOCK.
    return {d.decision for d in file.made} - {d.decision.id for d in file.undone}


def _only_in_force_in(one: File, other: File) -> dict[str, list[str]]:
    """Of the records in both FILEs, which hold only in the first?"""
    wants = {w.id for w in other.wants}
    decisions = (_decisions(one) - _decisions(other)) & other.ids
    groups = {
        "wants": [w.id for w in one.wants if w.id in other.ids and w.id not in wants],
        "decisions": [d.decision for d in one.made if d.decision in decisions],
    }
    return {kind: ids for kind, ids in groups.items() if ids}


def _review_changes(
    heading: str, file: File, groups: dict[str, list[str]], after: File | None = None
) -> list[str]:
    if not groups:
        return []
    lines = [heading]
    replacements: dict[str, str] = {}
    if after is not None:
        active = _decisions(after)
        replacements = {
            d.decision.id: d.by.id for d in after.undone if d.by.replaces and d.by.id in active
        }
    if facts := groups.get("facts"):
        levels = {f.fact: f.evidence for f in file.found if f.evidence}
        for fact in facts:
            level = f" ({levels[fact]})" if fact in levels else ""
            lines.append(f"  FACT {fact} — {report.record_in_words(file, fact)}{level}")
    for want in groups.get("wants", []):
        lines.append(f"  WANT {want} — {report.record_in_words(file, want)}")
    for decision in groups.get("decisions", []):
        lines.append(f"  DECISION {decision} — {report.record_in_words(file, decision)}")
        replacement = replacements.get(decision)
        if after is not None and replacement is not None:
            words = report.record_in_words(after, replacement)
            lines.append(f"    In its place, {replacement} — {words}")
    return [*lines, ""]


def _changed_degrees(before: File, after: File) -> list[tuple[Satisfies, Satisfies]]:
    """Compare statements about the same visit and WANT, even outside the plan shown."""
    changes: list[tuple[Satisfies, Satisfies]] = []
    for fact in before.facts:
        if not isinstance(fact, Satisfies) or before.satisfies(fact.option, fact.want) != fact:
            continue
        current = after.satisfies(fact.option, fact.want)
        if current is not None and current.degree != fact.degree:
            changes.append((fact, current))
    return changes


def _degrees_in_words(
    before: File, after: File, changes: list[tuple[Satisfies, Satisfies]]
) -> list[str]:
    if not changes:
        return []
    sources = {f.fact: f for f in (*before.found, *after.found)}
    options, wants = to_show(after.options), to_show(after.wants)

    def statement(fact: Satisfies) -> str:
        level = sources[fact.id].evidence
        evidence = f", {level}" if level else ""
        return f"{fact.degree}/10 (FACT {fact.id}{evidence})"

    lines = ["What the same visits offer"]
    for left, right in changes:
        lines += [
            f"  Name on file — {options[right.option]}",
            f"    WANT    {wants[right.want]}",
            f"    Before  {statement(left)}",
            f"    After   {statement(right)}",
        ]
        if text := sources[right.id].text:
            lines.append(f"    Source note — {json.dumps(text, ensure_ascii=False)}")
    return [*lines, ""]


def _answer(result: Report) -> str:
    return result.answer.value + (" (timing at risk)" if result.robust is False else "")


def _summary(which: str, file: File, result: Report) -> list[str]:
    if result.answer is not Answer.FEASIBLE:
        timing = "no plan to price"
    elif not result.itinerary:
        timing = "no steps"
    elif result.robust:
        timing = "holds at the longest durations"
    else:
        timing = "timing at risk"
    return [f"{which} — {timing}", *report.money_by_currency(file, result)]


def review(
    path: Path, change: Path, expect: str | None, as_json: bool, variants: Sequence[str] = ()
) -> str:
    """Check the inputs, including any questions, and render both reports before writing."""
    was, more = _read(path), _read(change)
    revision = hashlib.sha256(was).hexdigest()
    digest = hashlib.sha256(bytes.fromhex(revision) + more).hexdigest()
    if variants:
        questions = json.dumps(list(variants), separators=(",", ":")).encode("ascii")
        digest = hashlib.sha256(
            b"agloe preview variants\0" + bytes.fromhex(digest) + questions
        ).hexdigest()
    if expect is not None and expect != digest:
        raise FileError(
            ["The FILE, proposal or VARIANT arguments changed. Preview again before applying."]
        )
    try:
        proposal = json_document(more.decode("utf-8"))
        before, after, content = _proposed(was.decode("utf-8"), proposal)
    except UnicodeError as problem:
        raise FileError([f"The FILE and proposal must be UTF-8. {problem}"]) from problem
    if variants:
        before = _asking(before, variants, "Before")
        after = _asking(after, variants, "After")
    old, new = compiler.check(before), compiler.check(after)
    already = {each.fact.id for each in before.outranked}
    displaced = [each.fact.id for each in after.outranked if each.fact.id not in already]
    aside = _only_in_force_in(before, after)
    back = _only_in_force_in(after, before)
    if restored := [fact.id for fact in after.facts_read if fact.id in already]:
        back["facts"] = restored
    degrees = _changed_degrees(before, after)
    if as_json:
        changed = [
            {
                "option": left.option,
                "want": left.want,
                "before": {"fact": left.id, "degree": left.degree},
                "after": {"fact": right.id, "degree": right.degree},
            }
            for left, right in degrees
        ]
        shape = {
            "impact": {
                "before": _impact(before, old),
                "after": _impact(after, new),
                "superseded": displaced,
                **({"changed_degrees": changed} if changed else {}),
                **({"set_aside": aside} if aside else {}),
                **({"back_in_force": back} if back else {}),
            },
            "revision": revision,
            "expect": digest,
            "written": expect is not None,
            "proposal": proposal,
            "before": report.as_json(before, old),
            "after": report.as_json(after, new),
        }
        result = json.dumps(shape, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        status = "Preview only. Nothing written." if expect is None else "Applied."
        unchecked = [w.id for w in after.in_words if w.musts or w.must_nots]
        # A replacement can itself be replaced. Show only the ones that still hold,
        # once even where several requests gave way to the same one.
        active = {w.id for w in after.wants}.difference(unchecked)
        added = cast(Records, proposal).get("wants", [])
        current = [w["id"] for w in added if w.get("replaces") and w["id"] in active]
        unused = [fact for fact in displaced if fact not in before.ids]
        lines = [
            f"{old.answer.value} → {new.answer.value}. {status}",
            *report.changed_dates_in_words(before, after),
            "",
            *(
                f"VARIANT {v.id} — {v.name}: {_answer(left.report)} → {_answer(right.report)}"
                for v, left, right in zip(before.variants, old.variants, new.variants, strict=True)
            ),
            *_summary("TRIP before" if variants else "Before", before, old),
            *_summary("TRIP after" if variants else "After", after, new),
            *(["FACTs set aside — " + ", ".join(displaced)] if displaced else []),
            "",
            *_review_changes(
                "New requests in place of earlier ones",
                after,
                {"wants": current} if current else {},
            ),
            *_review_changes(
                "Requirements to check with the travelers in the proposed plan",
                after,
                {"wants": unchecked} if unchecked else {},
            ),
            *_degrees_in_words(before, after, degrees),
            *_review_changes("Set aside by this change", before, aside, after),
            *_review_changes("Back in force", after, back),
            *_review_changes(
                "Proposed FACTs the checker set aside", after, {"facts": unused} if unused else {}
            ),
            "Records to append" if expect is None else "Records added",
            json.dumps(proposal, ensure_ascii=False, indent=2),
            "",
            "Before",
            report.as_text(before, old),
            "After",
            report.as_text(after, new),
        ]
        if expect is None:
            repeat = "the same --variant arguments and " if variants else ""
            lines.append(f"After approval, apply with {repeat}--expect {digest}")
        result = "\n".join(lines) + "\n"
    if expect is not None:
        try:
            put_into(path, was, content)
        except Changed as error:
            raise FileError([_STALE]) from error
    return result
