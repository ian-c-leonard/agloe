"""A stay can change the lengths of other visits even when it adds nothing of its own."""

from dataclasses import replace

import pytest

from agloe import compiler, optimizer
from agloe.file import load
from tests.stories import cutoff, lasts, needs_no_right, satisfies, stays
from tests.test_lengths_a_plan_takes import EARLY_FINISH
from tests.test_less_time import less_time
from tests.test_limits_each_day import on
from tests.test_more_time import LONG_SOAK, at_the_onsen
from tests.test_time_from_below import HOUR, MORNING_AND_AFTERNOON, beach_document


@pytest.mark.parametrize(("minute", "score"), [(0, 100), (15, 112.5), (30, 125)])
def test_a_stay_can_set_a_useful_end_to_a_shared_visit(minute: int, score: float) -> None:
    """Neither traveler asks for tea. At 6:30 it leaves 90 minutes for the soak. Without
    tea the plans try one, two and three hours. Tea at 6 leaves only the hour they
    already had, so those plans hold something needless."""
    short = less_time("short", "onsen", ("jo", "like"), fine="PT1H30M", too_much="PT2H")
    both = at_the_onsen(
        LONG_SOAK,
        short,
        persons=("kai", "jo"),
        more=(("tea", 18, minute, lasts("tea", "PT1H"), False),),
    )
    file = replace(both, decisions=tuple(d for d in both.decisions if d.id != "lock-tea"))
    ranked = optimizer.rank(file)
    assert ranked is not None and ranked.total == score
    assert ranked.lengths == (("soak", HOUR + minute * 60),)
    assert bool(ranked.who[1]) == bool(minute)
    assert compiler.rank(file) == ranked
    assert compiler.best_of(file) == optimizer.best_of(file) == score
    weighed = optimizer.weigh(file, ["tea"])
    assert weighed.best == score
    assert compiler.weigh(file, ["tea"]) == weighed


def test_a_stay_can_change_how_the_plan_meets_a_minimum() -> None:
    """Sam needs four hours at the beach. Tea at four leaves only one hour for the
    afternoon, so the plan takes the other three in the morning. Jo prefers that."""
    document = beach_document(*MORNING_AND_AFTERNOON, more=(EARLY_FINISH,))
    document["persons"].append({"id": "jo", "name": "Jo"})
    for decision in document["decisions"]:
        decision["persons"].append("jo")
    document["options"].append(stays("tea", "shore"))
    document["facts"] += [
        on("tea", 15, 16),
        lasts("tea", "PT1H"),
        cutoff("tea", "PT0S"),
        satisfies("tea", "beach", 0),
        needs_no_right("tea"),
    ]
    file = load(document)
    ranked = optimizer.rank(file)
    assert ranked is not None and ranked.total == 200
    assert ranked.lengths == (("morning", 3 * HOUR), ("afternoon", HOUR))
    assert compiler.rank(file) == ranked
    assert compiler.weigh(file, ["tea"]) == optimizer.weigh(file, ["tea"])
