"""Preview the effect of added records, then write only the FILE and proposal reviewed."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from agloe import compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, asking, json_document, load, parse, the_schema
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


def _answer(result: Report) -> str:
    return result.answer.value + (" (timing at risk)" if result.robust is False else "")


def _summary(which: str, file: File, result: Report) -> list[str]:
    if result.answer is not Answer.FEASIBLE:
        timing = "no plan to price"
    elif not result.itinerary:
        timing = "no steps"
    elif result.robust:
        timing = "holds throughout the stated duration ranges"
    else:
        timing = "timing at risk"
    return [
        f"{which} — {timing}",
        *report.checks_in_preview(file, result),
        *report.money_by_currency(file, result),
    ]


def _compare_variants(before: File, old: Report, after: File, new: Report) -> list[str]:
    lines: list[str] = []
    for v, left, right in zip(before.variants, old.variants, new.variants, strict=True):
        label = f"VARIANT {v.id}"
        lines.append(f"{label} — {v.name}: {_answer(left.report)} → {_answer(right.report)}")
        if left.report.at_worst or left.report.missing:
            lines += report.checks_in_preview(before.supposing(v), left.report, f"{label} before")
        if right.report.at_worst or right.report.missing:
            lines += report.checks_in_preview(after.supposing(v), right.report, f"{label} after")
    return lines


def _compare_plans(before: File, old: Report, after: File, new: Report) -> list[str]:
    times, parties = report.different_steps_in_words(before, old, after, new, "TRIP")
    people = report.different_recipients_in_words(after, old, new, "TRIP")
    for v, left, right in zip(before.variants, old.variants, new.variants, strict=True):
        label = f"VARIANT {v.id}"
        revised = after.supposing(v)
        moved, changed = report.different_steps_in_words(
            before.supposing(v), left.report, revised, right.report, label
        )
        times += moved
        parties += changed
        people += report.different_recipients_in_words(revised, left.report, right.report, label)
    lines: list[str] = []
    if times:
        lines += [
            "Times that differ between the ITINERARIES shown",
            "A time chosen within a window can change while the old time still works.",
            "Check what the travelers were counting on.",
            *times,
            "",
        ]
    if parties:
        lines += [
            "Who takes part when the times stay the same",
            "Check who planned to go. Other groups may still work.",
            *parties,
            "",
        ]
    if people:
        lines += [
            "Who takes an OBJECT in the ITINERARIES shown",
            "Check that the new person agrees and has any permission needed.",
            *people,
            "",
        ]
    return lines


def _changed_choices(old: Report, new: Report) -> list[dict[str, str]]:
    """Compare selections of the same LOCK in the same question, in report order."""
    changed: list[dict[str, str]] = []

    def compare(left: Report, right: Report, variant: str | None = None) -> None:
        taken = dict(right.firsts)
        for lock, option in left.firsts:
            if lock in taken and option != taken[lock]:
                row = {"lock": lock, "before": option, "after": taken[lock]}
                if variant is not None:
                    row["variant"] = variant
                changed.append(row)

    compare(old, new)
    for left, right in zip(old.variants, new.variants, strict=True):
        assert left.variant == right.variant
        compare(left.report, right.report, left.variant)
    return changed


def _superseded(after: File, displaced: Sequence[str]) -> list[str]:
    """Keep the direction of a correction clear even when a plan disappears."""
    changed = set(displaced)
    lines: list[str] = []
    for row in after.outranked:
        if row.fact.id not in changed:
            continue
        if row.replaced_by:
            lines.extend(f"FACT {new} replaces {row.fact.id}." for new in row.replaced_by)
        else:
            lines.append(f"FACT {row.by} outranks {row.fact.id}.")
    return lines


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
    choices = _changed_choices(old, new)
    already = {each.fact.id for each in before.outranked}
    displaced = [each.fact.id for each in after.outranked if each.fact.id not in already]
    if as_json:
        shape = {
            "impact": {
                **({"changed_choices": choices} if choices else {}),
                "before": _impact(before, old),
                "after": _impact(after, new),
                "superseded": displaced,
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
        lines = [
            f"{old.answer.value} → {new.answer.value}. {status}",
            "",
            *_compare_variants(before, old, after, new),
            *(report.changed_choice_in_words(before, after, **row) for row in choices),
            *_compare_plans(before, old, after, new),
            *_summary("TRIP before" if variants else "Before", before, old),
            *_summary("TRIP after" if variants else "After", after, new),
            *report.purchases_in_preview(before, old, after, new),
            *_superseded(after, displaced),
            "",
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
