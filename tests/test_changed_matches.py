"""What each alternative still delivers to the travelers who take part."""

import json
from typing import cast

from agloe import compiler, optimizer, optimizer_report
from agloe.file import File, asking, load
from tests.stories import (
    EXAMPLES,
    Document,
    cutoff,
    holding,
    lasts,
    satisfies,
    starts_at,
    stays,
    trip_document,
    trip_ends,
    trip_starts,
    wanted,
)
from tests.test_variants import asked, checked_both_ways, variant


def ranked(file: File) -> Document:
    checked_both_ways(file)
    first = compiler.rank(file)
    assert first is not None and optimizer.rank(file) == first
    beside = compiler.side_by_side(file)
    assert optimizer.side_by_side(file) == beside
    return optimizer_report.as_json(file, first, variants=beside)


def compared(file: File) -> list[Document]:
    return cast(list[Document], ranked(file)["variants"])


def test_two_bands_can_replace_one_and_the_higher_degree_counts_once() -> None:
    d = EXAMPLES.parent / "docs" / "walkthrough" / "alternatives"
    trip = json.loads((EXAMPLES / "an-evening-out" / "sam-chose-the-blues-bar.json").read_bytes())
    questions = [(d / name).read_text() for name in ("bar.json", "roof.json")]
    bar, roof = compared(asking(load(trip), questions))
    assert "changed_matches" not in bar["first"]
    show = {"option": "blues-bar", "fact": "bar-plays-blues", "degree": 9}
    band = {"option": "rooftop-band", "fact": "rooftop-band-plays-blues", "degree": 7}
    assert roof["first"]["changed_matches"][0] == {
        "person": "sam",
        "want": "blues",
        "trip": [show],
        "variant": [band],
    }
    trip["facts"].extend(json.loads((d / "guest.json").read_bytes())["facts"])
    guest, usual = compared(asking(load(trip), questions))
    assert "changed_matches" not in usual["first"]
    matches = guest["first"]["changed_matches"]
    assert [row["want"] for row in matches] == ["blues", "deep-dish", "view"]
    assert matches[0] == {
        "person": "sam",
        "want": "blues",
        "trip": [{"option": "dinner-pizzeria", "fact": "guest-set", "degree": 9}, band],
        "variant": [show],
    }
    assert matches[1]["variant"] == matches[2]["variant"] == []
    assert usual["first"]["total"] == "1690/19"
    trip["facts"].extend(json.loads((d / "no-guest.json").read_bytes())["facts"])
    again, without = compared(asking(load(trip), questions))
    assert "changed_matches" not in again["first"]
    assert without["first"]["changed_matches"] == roof["first"]["changed_matches"]


def test_only_the_holder_who_changes_visits_gets_a_comparison() -> None:
    options = [stays(k, "square") for k in ("early", "late")]
    facts: list[Document] = []
    for k in ("early", "late"):
        facts += [starts_at(k, 10), lasts(k, "PT1H"), cutoff(k, "PT0S")]
        facts += [satisfies(k, "listen", 10 if k == "early" else 6), satisfies(k, "daily")]
    holders = [holding("pat", "like"), holding("lee", "like"), holding("sam", 0)]
    wants = [
        wanted({"id": "listen", "name": "Hear music", "holders": holders}),
        wanted(
            {
                "id": "daily",
                "name": "Daily music",
                "holders": holders,
                "each_day": {"from": "09:00", "until": "12:00", "time_zone": "America/Chicago"},
            }
        ),
    ]
    doc = trip_document(
        ["sam", "lee", "pat"],
        ["square"],
        options,
        facts,
        [trip_starts(9), trip_ends(12)],
        wants=wants,
    )
    question = variant("late-only", ("seats", "late", ("lee", "sam")))
    (row,) = compared(asked(load(doc), question))
    assert row["first"]["changed_matches"] == [
        {
            "person": "lee",
            "want": "listen",
            "trip": [{"option": "early", "degree": 10, "fact": "early-gives-listen"}],
            "variant": [{"option": "late", "degree": 6, "fact": "late-gives-listen"}],
        }
    ]


def test_sam_can_choose_an_evening_without_ranking_the_view() -> None:
    trip = json.loads((EXAMPLES / "an-evening-out" / "blues-first.json").read_bytes())
    trip["decisions"][0]["ranking"] = [["blues"], ["deep-dish"]]
    d = EXAMPLES.parent / "docs" / "walkthrough" / "alternatives"
    variants = [(d / name).read_text() for name in ("bar.json", "roof.json")]

    before = ranked(asking(load(trip), variants))["first"]
    assert before["sure"] is False
    (question,) = before["rival"]["questions"]
    assert question["shown"]["options"] == ["dinner-pizzeria", "rooftop-band"]
    assert question["rival"]["options"] == ["blues-bar"]
    for pick, other in (("shown", "rival"), ("rival", "shown")):
        reply = {
            "id": "sam-picks",
            "person": "sam",
            "by": "sam",
            "at": "2027-05-08T19:10:00-05:00[America/Chicago]",
            "chose": question[pick],
            "over": question[other],
        }
        doc = {**trip, "decisions": [*trip["decisions"], reply]}
        shown = ranked(asking(load(doc), variants))
        assert [v["answer"] for v in shown["variants"]] == ["FEASIBLE", "FEASIBLE"]
        after = shown["first"]
        assert after["sure"] is True
        assert after["unranked"] == before["unranked"] == [{"person": "sam", "wants": ["view"]}]
        visits = [step["option"] for step in shown["report"]["itinerary"]]
        assert visits == question[pick]["options"]
