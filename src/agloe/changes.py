"""Preview the effect of added records, then write only the FILE and proposal reviewed."""

import hashlib
import json
from pathlib import Path
from typing import Any, cast

from agloe import compiler, report
from agloe.answers import Answer, Report
from agloe.file import File, FileError, json_document, load, parse, the_schema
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
    known = report.money_totals(file, result)
    if result.answer is not Answer.FEASIBLE:
        known = [{k: row[k] for k in ("currency", "paid", "to_pay")} for row in known]
    return {"answer": result.answer.value, "robust": result.robust, "known_money": known}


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


def review(path: Path, change: Path, expect: str | None, as_json: bool) -> str:
    """No write unless the caller supplies the digest of both inputs and both reports print."""
    was, more = _read(path), _read(change)
    revision = hashlib.sha256(was).hexdigest()
    digest = hashlib.sha256(bytes.fromhex(revision) + more).hexdigest()
    if expect is not None and expect != digest:
        raise FileError([_STALE])
    try:
        proposal = json_document(more.decode("utf-8"))
        before, after, content = _proposed(was.decode("utf-8"), proposal)
    except UnicodeError as problem:
        raise FileError([f"The FILE and proposal must be UTF-8. {problem}"]) from problem
    old, new = compiler.check(before), compiler.check(after)
    already = {each.fact.id for each in before.outranked}
    displaced = [each.fact.id for each in after.outranked if each.fact.id not in already]
    if as_json:
        shape = {
            "impact": {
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
            *_summary("Before", before, old),
            *_summary("After", after, new),
            *(["FACTs set aside — " + ", ".join(displaced)] if displaced else []),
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
            lines.append(f"After approval, apply with --expect {digest}")
        result = "\n".join(lines) + "\n"
    if expect is not None:
        try:
            put_into(path, was, content)
        except Changed as error:
            raise FileError([_STALE]) from error
    return result
