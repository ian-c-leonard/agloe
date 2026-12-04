"""What any plan that works could gain: each FACT that nobody has stated and that could raise
the best SCORE, with how much, as the rules say."""

import json
from fractions import Fraction

from agloe import compiler, optimizer, optimizer_report
from agloe.file import File, load, read
from agloe.optimizer import Question, Ranked, Unknown, questions, supposable
from agloe.weights import to_the_millionth
from tests.stories import (
    EXAMPLES,
    Document,
    cutoff,
    lasts,
    must,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip_document,
)

EVENING = EXAMPLES / "an-evening-out"


def ranked_both_ways(file: File) -> Ranked:
    """The ranking, which the OPTIMIZER finds alike by trying every plan and with the solver."""
    found = compiler.rank(file)
    assert found is not None
    assert optimizer.rank(file) == found
    return found


def test_a_fact_about_a_plan_not_shown_first_could_raise_the_best_score() -> None:
    """Sam ranks blues first, then the pizza, then the view. The late show at the jazz club
    fits after dinner, and nobody has said whether it is blues.

    Dinner and the rooftop band come first, with 74 4/9 for Sam under the middle weights of
    61 1/9, 27 7/9 and 11 1/9. Dinner and the late show give Sam only the pizza now: 25. Where
    the late show is blues at 10, they give 86 1/9, so the best SCORE could rise by 11 2/3.
    """
    file = read(EVENING / "a-late-show.json")
    found = ranked_both_ways(file)
    late_show = [option.id for option in file.options].index("late-show")
    assert found.who[late_show] == ()
    assert found.best == to_the_millionth(Fraction(670, 9))
    rise = to_the_millionth(Fraction(775, 9)) - found.best
    assert found.unknowns == (Unknown("late-show", "blues", 10, rise),)
    # The plan shown first has nothing that nobody has said about.
    assert found.gains == ()
    # The question about the rival can change Sam's SCORE by 20, and comes first.
    assert questions(file, found) == (
        Question("sam", Fraction(20), None),
        Question(None, rise, found.unknowns[0]),
    )
    text = optimizer_report.as_text(file, found)
    assert (
        "\nThe best SCORE of a plan that works, under the middle weights: 74.4. What nobody has"
        " said yet could raise it, in any plan that works:\n"
        "  by up to 11.7, if Late show at the jazz club SATISFIES live blues at 10\n"
    ) in text
    # Where it turns out so, the best SCORE is as much higher.
    document = json.loads((EVENING / "a-late-show.json").read_text())
    document["facts"].append(satisfies("late-show", "blues"))
    told = ranked_both_ways(load(document))
    assert (told.best, told.unknowns) == (found.best + rise, ())


TIMES = {
    "museum": (10, "PT2H"),
    "gallery": (13, "PT1H"),
    "diner": (18, "PT1H"),
    "bistro": (18, "PT1H"),
}


def a_day_in_town(
    *facts: Document, options: list[str], wants: list[Document], decisions: list[Document]
) -> File:
    """Alex's day in town, with some of its OPTIONs: the museum from 10:00 am to noon, the
    gallery from 1:00 pm to 2:00 pm, and the diner and the bistro, both from 6:00 pm to 7:00
    pm."""
    times: list[Document] = []
    for option in options:
        hour, length = TIMES[option]
        times += [starts_at(option, hour), lasts(option, length), cutoff(option, "PT0S")]
    places = [stays(each, "town") for each in options]
    return load(trip_document(["alex"], ["town"], places, [*times, *facts], decisions, wants=wants))


def test_for_a_dislike_it_supposes_that_the_option_does_not_satisfy_it() -> None:
    """Alex likes art and dislikes crowds, art first: middle weights of 75 and 25. The museum
    has art at 8 and nobody has said whether it is crowded. The gallery has art at 4, with
    no crowds. The museum counts as crowded, so it gives Alex 60, the gallery 55. Where the
    museum is not crowded, it gives 85."""
    wants = [must("art", likes=("alex",)), must("crowds", dislikes=("alex",))]
    facts = [satisfies("museum", "art", 8), satisfies("gallery", "art", 4)]
    facts.append(satisfies("gallery", "crowds", 0))
    decisions = [ranks("alex", "art", "crowds")]
    file = a_day_in_town(*facts, options=["museum", "gallery"], wants=wants, decisions=decisions)
    assert supposable(file) == [("museum", "crowds", 0)]
    found = ranked_both_ways(file)
    assert found.best == 60
    assert found.unknowns == (Unknown("museum", "crowds", 0, Fraction(25)),)
    assert optimizer_report.as_text(file, found).count(
        "  by up to 25, if museum does not SATISFY crowds\n"
    )


def test_it_counts_only_the_plans_that_work_without_the_fact() -> None:
    """Alex must have dinner. The diner serves it at 5, and nobody has said whether the bistro
    does. Both are at 6:00 pm, so Alex can go to one only. Only the plans with the diner work:
    with the bistro alone, Alex might go without dinner. Where the bistro serves dinner at 10,
    a plan with it alone would work and give more, but the best SCORE of the plans that work
    now stays as it is."""
    wants = [must("dinner", "alex")]
    meals = ["diner", "bistro"]
    file = a_day_in_town(satisfies("diner", "dinner", 5), options=meals, wants=wants, decisions=[])
    assert ("bistro", "dinner", 10) in supposable(file)
    found = ranked_both_ways(file)
    assert found.best == 50
    assert found.unknowns == ()


def test_nothing_is_supposed_where_the_file_states_every_option_that_satisfies_a_want() -> None:
    file = read(EVENING / "blues-first.json")
    assert supposable(file) == []
    assert ranked_both_ways(file).unknowns == ()
