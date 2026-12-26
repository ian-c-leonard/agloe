"""A read-only agent and the person reviewing the proposal can ask the same questions."""

import json
from pathlib import Path

import pytest

from agloe.changes import review
from agloe.file import FileError
from tests.test_mcp import call
from tests.test_preview_variants import BAR, EVENING, NOTICE, ROOF


def test_two_read_only_checks_give_the_reports_in_the_preview() -> None:
    before = json.loads(EVENING.read_bytes())
    after = json.loads(EVENING.read_bytes())
    after["facts"] += json.loads(NOTICE.read_bytes())["facts"]
    preview = json.loads(review(EVENING, NOTICE, None, True, [BAR, ROOF]))
    for side, file in [("before", before), ("after", after)]:
        compared = call("check", {"file": file, "variants": [json.loads(BAR), json.loads(ROOF)]})
        assert compared.structured_content == preview[side]
    assert before == json.loads(EVENING.read_bytes())
    assert not preview["written"]


def test_ask_about_a_new_option_on_the_proposed_copy_only(tmp_path: Path) -> None:
    original = json.loads(EVENING.read_bytes())
    additions = json.loads(NOTICE.read_bytes())
    additions["options"] = [o for o in original["options"] if o["id"] == "rooftop-band"]
    original["options"].remove(additions["options"][0])
    for fact in list(original["facts"]):
        if fact.get("option") == "rooftop-band":
            original["facts"].remove(fact)
            additions["facts"].append(fact)
    trip = tmp_path / "trip.json"
    trip.write_text(json.dumps(original))
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(additions))
    with pytest.raises(FileError, match="Before"):
        review(trip, proposal, None, True, [BAR, ROOF])
    preview = json.loads(review(trip, proposal, None, True, [BAR]))
    assert preview["after"]["variants"][0]["report"]["answer"] == "INFEASIBLE"
    for name, records in additions.items():
        original[name].extend(records)
    check = call("check", {"file": original, "variants": [json.loads(ROOF)]})
    assert check.structured_content is not None
    assert check.structured_content["variants"][0]["report"]["answer"] == "FEASIBLE"
