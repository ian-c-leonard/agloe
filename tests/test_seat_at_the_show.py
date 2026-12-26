"""The music is optional. If Sam goes to a show, a seat throughout is essential."""

import json
from pathlib import Path

from agloe import answers, compiler, report
from agloe.answers import Answer
from agloe.changes import review
from agloe.file import asking, read
from tests.test_preview_variants import BAR, EVENING, ROOF, STORY


def test_words_alone_leave_the_question_entirely_to_sam(tmp_path: Path) -> None:
    trip = json.loads(EVENING.read_bytes())
    (request,) = json.loads((STORY / "seat.json").read_text())["wants"]
    words = "I'll skip any show where I'd have to stand for part of the set."
    request["itinerary"] = {"words": words}
    trip["wants"].append(request)
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(trip))
    file = asking(read(path), [BAR, ROOF])
    assert file.unchecked and file.in_words[0].words == words
    for check in (answers.check, compiler.check):
        bar, roof = check(file).variants
        assert bar.report.answer is roof.report.answer is Answer.FEASIBLE


def test_the_same_question_can_rule_one_evening_out_or_let_it_back_in(tmp_path: Path) -> None:
    trip = tmp_path / "trip.json"
    trip.write_bytes(EVENING.read_bytes())
    request = STORY / "seat.json"
    digest = json.loads(review(trip, request, None, True))["expect"]
    review(trip, request, digest, True)
    original = trip.read_bytes()
    questions = [BAR, ROOF]
    for reply, expected in (("standing", "INFEASIBLE"), ("seated", "FEASIBLE")):
        proposal = STORY / f"{reply}.json"
        preview = json.loads(review(trip, proposal, None, True, questions))
        assert trip.read_bytes() == original
        scratch = tmp_path / f"{reply}.json"
        scratch.write_bytes(original)
        review(scratch, proposal, preview["expect"], True, questions)
        for side, path, bar in (
            ("before", trip, "UNDETERMINED"),
            ("after", scratch, expected),
        ):
            file = asking(read(path), questions)
            checked = preview[side]
            assert checked == report.as_json(file, answers.check(file))
            assert checked == report.as_json(file, compiler.check(file))
            assert checked["answer"] == "FEASIBLE"
            show, dinner = checked["variants"]
            assert show["report"]["answer"] == bar
            assert dinner["report"]["answer"] == "FEASIBLE"
            assert "in_words" not in checked
            if side == "before":
                ((missing,),) = show["report"]["missing"]
                assert missing["option"] == "blues-bar" and missing["want"] == "standing"
