"""A second night ashore may buy Jo a better bed or the start of a free day."""

import json
from pathlib import Path

from agloe import answers, compiler, optimizer, report
from agloe.answers import Answer
from agloe.changes import review
from agloe.file import asking, instant, load, read
from tests.stories import EXAMPLES

STORY = EXAMPLES.parent / "docs" / "walkthrough" / "ashore"


def test_the_boat_moves_but_the_scores_for_the_beds_stay_the_same(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((EXAMPLES / "a-bed-each-night" / "the-boat-has-cabins.json").read_bytes())
    questions = [(STORY / f"{name}.json").read_text() for name in ("cabin", "cottage")]
    message = (STORY / "README.md").read_text().split("> ", 1)[1].splitlines()[0]
    for addition, arrival in (("offer", "07:00"), ("notice", "08:00")):
        proposal = STORY / f"{addition}.json"
        preview = json.loads(review(path, proposal, None, True))
        review(path, proposal, preview["expect"], True)
        file = asking(read(path), questions)
        comparison = compiler.side_by_side(file)
        assert comparison == optimizer.side_by_side(file)
        for variant, result, score, morning in zip(
            file.variants, comparison, (90, 100), (arrival, "07:00"), strict=True
        ):
            ranked = result.found
            assert isinstance(ranked, optimizer.Ranked)
            assert ranked.scores == (("jo", score),)
            trip = file.supposing(variant)
            checked = compiler.check(trip)
            shown = report.as_json(trip, checked)
            assert shown == report.as_json(trip, answers.check(trip))
            assert shown["in_words"] == [
                {
                    "want": "sunday",
                    "words": message,
                    "holders": [{"person": "jo", "degree": "like"}],
                }
            ]
            steps = ranked.report.itinerary
            assert [s.option for s in steps] == [
                "inn-friday",
                *(["film", "night-boat"] if score == 90 else ["afternoon", "cottage-saturday"]),
                "cottage-sunday",
            ]
            end = instant(f"2027-05-16T{morning}:00-05:00[America/Chicago]")
            assert checked.itinerary[2].end == steps[2].end == end


def test_jo_can_see_the_film_but_miss_coffee_after_the_hold(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((EXAMPLES / "a-bed-each-night" / "the-boat-has-cabins.json").read_bytes())
    story = (STORY / "README.md").read_text().splitlines()
    current = {"landing": "own-landing", "friend": "company"}
    for name in ("offer", "notice", "landing", "friend"):
        change = STORY / f"{name}.json"
        proposed = json.loads(review(path, change, None, True))
        applied = json.loads(review(path, change, proposed["expect"], True))
        assert applied["after"] == proposed["after"]
        if name in current:
            (request,) = applied["after"]["in_words"]
            assert request["want"] == current[name]
            assert f"> {request['words']}" in story

    questions = [(STORY / f"{name}.json").read_text() for name in ("cabin", "cottage", "coffee")]
    saved = path.read_bytes()
    for minutes in (15, 14, 13):
        trial = json.loads(saved)
        walk = next(f for f in trial["facts"] if f["id"] == "walk-length")
        assert walk["duration"] == "PT15M"
        walk["duration"] = f"PT{minutes}M"
        file = asking(load(trial), questions)
        found = compiler.check(file)
        assert report.as_json(file, found) == report.as_json(file, answers.check(file))
        cabin, cottage, coffee = [v.report for v in found.variants]
        assert cabin.answer is cottage.answer is Answer.FEASIBLE
        assert cabin.itinerary[2].end == instant("2027-05-16T07:47:00-05:00[America/Chicago]")
        if minutes == 13:
            assert coffee.answer is Answer.FEASIBLE
            (step,) = [s for s in coffee.itinerary if s.option == "breakwater"]
            assert step.end == instant("2027-05-16T08:00:00-05:00[America/Chicago]")
        else:
            assert coffee.answer is Answer.INFEASIBLE

    # Recheck the actual estimate after the operator's message. Keep the last request.
    update = STORY / "release.json"
    preview = json.loads(review(path, update, None, True, [questions[2]]))
    before, after = (preview[side]["variants"][0]["report"] for side in ("before", "after"))
    assert before["answer"] == "INFEASIBLE" and after["answer"] == "FEASIBLE"
    assert before["in_words"] == after["in_words"]
    assert "I told my friend we hope to go." in after["in_words"][0]["words"]
    (walk_step,) = [s for s in after["itinerary"] if s["option"] == "breakwater"]
    assert walk_step["start"].startswith("2027-05-16T07:44:00")
    assert walk_step["end"].startswith("2027-05-16T07:59:00")
    assert path.read_bytes() == saved
