"""A second night ashore may buy Jo a better bed or the start of a free day."""

import json
from pathlib import Path

from agloe import answers, compiler, optimizer, report
from agloe.changes import review
from agloe.file import asking, instant, read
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
