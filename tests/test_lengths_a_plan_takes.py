"""A preference counts how long each OPTION takes in the plan. Where a WANT that is a must has
the plan take an OPTION longer than its shortest value, a WANT for less time, or one about when
an OPTION is over, counts the length that the plan takes, not the shortest.

Sam must spend at least four hours at the beach, in a morning from 9:00 am and an afternoon
from 3:00 pm of one to three hours each, as Sam chooses. Jo goes to both too."""

from typing import Any

from agloe import compiler, optimizer
from agloe.file import File, load
from tests.stories import holding, wanted
from tests.test_less_time import less_time
from tests.test_time_from_below import HOUR, MORNING_AND_AFTERNOON, beach_document

MORNING, AFTERNOON = ("sam", "jo"), ("sam", "jo")


def with_jo(*wants: Any, need: str = "PT4H") -> File:
    """Sam's mornings and afternoons at the beach, with Jo LOCKed into both, Sam's limit from
    below of ``need``, and these WANTs too."""
    document = beach_document(*MORNING_AND_AFTERNOON, need=need)
    document["persons"].append({"id": "jo", "name": "Jo"})
    for decision in document["decisions"]:
        decision["persons"].append("jo")
    document["wants"] += list(wants)
    return load(document)


LESS_BEACH = less_time("less-beach", "beach", ("jo", "like"), fine="PT2H", too_much="PT6H")
EARLY_FINISH = wanted(
    {
        "id": "early-finish",
        "name": "early finish",
        "itinerary": {
            "less": {
                "of": "beach",
                "ends": {"time_zone": "America/Chicago", "fine": "16:00", "too_much": "19:00"},
            }
        },
        "holders": [holding("jo", "like")],
    }
)


def ranked(file: File) -> optimizer.Ranked:
    """The OPTIMIZER's ranking. The solver hands the FILE to the OPTIMIZER that tries every
    plan, so both give it alike."""
    found = optimizer.rank(file, 1)
    assert found is not None
    assert compiler.rank(file, 1) == found
    return found


def test_a_want_for_less_time_counts_the_lengths_the_plan_takes() -> None:
    """The plan takes one hour in the morning and three in the afternoon: four hours, which
    delivers half of Jo's WANT, where two hours is fine and six too much."""
    file = with_jo(LESS_BEACH)
    found = ranked(file)
    assert found.lengths == (("morning", HOUR), ("afternoon", 3 * HOUR))
    assert optimizer.delivered(file, *found.plan)["jo"]["less-beach"] == 5
    assert optimizer.how_long(file, "afternoon") == HOUR
    assert optimizer.how_long(file, "afternoon", found.lengths) == 3 * HOUR


def test_one_about_when_an_option_is_over_counts_them_too() -> None:
    """The afternoon is over at 6:00 pm: a third of the way from 7:00 pm, too late, to 4:00 pm,
    which is fine."""
    file = with_jo(EARLY_FINISH)
    found = ranked(file)
    assert optimizer.delivered(file, *found.plan)["jo"]["early-finish"] * 3 == 10


def test_where_the_shortest_values_are_enough_they_are_what_the_plan_takes() -> None:
    file = with_jo(LESS_BEACH, need="PT2H")
    found = ranked(file)
    assert found.lengths == (("morning", HOUR), ("afternoon", HOUR))
    assert optimizer.delivered(file, *found.plan)["jo"]["less-beach"] == 10


def test_without_such_a_preference_the_solver_ranks_the_plans() -> None:
    """Nothing counts how long a visit takes, so no plan lists its lengths, and the solver ranks
    the plans itself."""
    file = with_jo()
    assert not optimizer.lengths_counted(file)
    assert ranked(file).lengths == ()
    assert optimizer.lengths_counted(with_jo(LESS_BEACH))
