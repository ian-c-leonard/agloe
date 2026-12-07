"""A WANT for less time in the OPTIONs that SATISFY another WANT.

Sam and Alex spend a day in town, with three museums and lunch. Alex would rather spend less
time in museums: one hour is fine, and three are too much. The examples drive Alex from
Glasgow to the coast and back, by the lochs or by the motorway.
"""

from typing import Any, cast

import pytest

from agloe import compiler, optimizer, optimizer_report, report
from agloe.file import Counts, File, FileError, read
from agloe.optimizer import how_long
from tests.stories import (
    EXAMPLES,
    Document,
    cutoff,
    every,
    holding,
    lasts,
    lasts_as_chosen,
    lasts_between,
    must,
    ranks,
    satisfies,
    starts_at,
    stays,
    trip,
    wanted,
)
from tests.test_limits import MUSEUMS, checked

HOUR = 3600
DRIVE = EXAMPLES / "a-drive-to-the-coast"
ALEX = ("alex",)


def less_time(
    id: str,
    of: str,
    *holders: tuple[str, int | str],
    fine: str | None = "PT1H",
    too_much: str = "PT3H",
) -> Document:
    """A WANT for less time in the OPTIONs that SATISFY ``of``, where ``fine`` is fine and
    ``too_much`` too much, or with neither."""
    lengths = {} if fine is None else {"fine": fine, "too_much": too_much}
    return wanted(
        {
            "id": id,
            "name": id,
            "itinerary": {"less": {"of": of, "duration": lengths}},
            "holders": [holding(person, degree) for person, degree in holders],
        }
    )


ALEX_LIKES = must("museum", likes=["alex"])
LESS = less_time("less-museum", "museum", ("alex", "like"))


def a_day(
    *facts: Document,
    lengths: tuple[Document, ...] = (),
    untimed: tuple[str, ...] = (),
    wants: tuple[Document, ...] = (ALEX_LIKES, LESS),
    decisions: tuple[Document, ...] = (),
    every_museum: bool = True,
) -> File:
    """Three museums and lunch in one town, for Sam and Alex, each a museum but lunch. Each
    takes an hour, but where ``lengths`` says otherwise, and nobody has said how long those
    ``untimed`` take. A FACT says that the FILE states every museum, unless not
    ``every_museum``."""
    said = {fact["option"] for fact in lengths}
    timed: list[Document] = [*lengths]
    for hour, name in zip((9, 11, 14, 12), (*MUSEUMS, "lunch"), strict=True):
        timed += [starts_at(name, hour), cutoff(name, "PT0S")]
        if name not in said and name not in untimed:
            timed.append(lasts(name, "PT1H"))
    timed += [satisfies(name, "museum") for name in MUSEUMS]
    timed += [*([every("museum")] if every_museum else []), *facts]
    options = [stays(name, "town") for name in (*MUSEUMS, "lunch")]
    return trip(["sam", "alex"], ["town"], options, timed, list(decisions), wants=list(wants))


def refused(*wants: Document) -> tuple[str, ...]:
    with pytest.raises(FileError) as said:
        a_day(wants=wants)
    return said.value.problems


def ranked_alike(file: File, plans: int) -> optimizer.Ranked:
    """The OPTIMIZER's ranking, which both OPTIMIZERs give alike."""
    found = optimizer.rank(file, plans)
    assert found is not None
    assert compiler.rank(file, plans) == found
    return found


# The format.


def test_a_want_prefers_less_time_in_the_options_of_another() -> None:
    _, less = a_day().wants
    assert less.counts == Counts("museum", False, HOUR, 3 * HOUR, time=True)
    assert less.counts is not None
    # It is about the whole ITINERARY, and it weighs against Alex's other WANTs.
    assert (less.delivered, less.weighs, less.likes) == (False, True, ALEX)
    # 10 at what is fine or less, nothing at too much or more, and in between the share of the
    # way. Where nobody knows how long, nothing.
    times = (0, HOUR, 2 * HOUR, 3 * HOUR, 4 * HOUR, None)
    assert [less.counts.delivers(time) for time in times] == [10, 10, 5, 0, 0, 0]


def test_what_a_want_for_less_time_can_say() -> None:
    same = less_time("less", "museum", ("alex", "like"), fine="PT3H")
    assert refused(ALEX_LIKES, same) == (
        "/wants/1: the time that is fine is not less than what is too much",
    )
    assert refused(ALEX_LIKES, less_time("less", "dinner", ("alex", "like"))) == (
        "/wants/1: dinner is not a WANT in this FILE",
    )
    # It is a like or at 0 for each holder.
    problems = refused(ALEX_LIKES, less_time("less", "museum", ("alex", 10)))
    assert problems and all(problem.startswith("/wants/1") for problem in problems)
    # It names both lengths or neither, one amount, and the WANT whose OPTIONs it counts.
    asks: tuple[Document, ...] = (
        {"of": "museum", "duration": {"fine": "PT1H"}},
        {"of": "museum", "duration": {}, "times": {}},
        {"duration": {}},
    )
    for asked in asks:
        want: Document = {"id": "less", "name": "less", "itinerary": {"less": asked}}
        problems = refused(ALEX_LIKES, wanted({**want, "holders": [holding("alex", "like")]}))
        assert problems and all(problem.startswith("/wants/1") for problem in problems)


# How long an OPTION takes, and what a plan delivers.


def test_a_plan_counts_the_time_it_is_sure_of() -> None:
    file = a_day(
        lengths=(
            lasts_as_chosen("art", "PT30M", "PT2H"),
            lasts_between("science", "PT1H", "PT2H"),
            lasts_as_chosen("history", "PT45M"),
        )
    )
    # A CONTROLLABLE duration takes its shortest value, which the plan chooses, and a
    # CONTINGENT one its longest, which the world may choose.
    lengths = [how_long(file, name) for name in (*MUSEUMS, "lunch")]
    assert lengths == [HOUR // 2, 2 * HOUR, 3 * HOUR // 4, HOUR]
    # Art alone: half an hour. Art and history: an hour and a quarter. All three: three and a
    # quarter. Lunch is no museum, and its hour does not count.
    for who, gives in (
        ((ALEX, (), (), ALEX), 10),
        ((ALEX, (), ALEX, ()), 35 / 4),
        ((ALEX, ALEX, ALEX, ALEX), 0),
    ):
        assert optimizer.delivered(file, who)["alex"]["less-museum"] == gives


def test_a_time_that_nobody_knows_delivers_nothing() -> None:
    # Nobody has said how long the science museum takes.
    file = a_day(untimed=("science",))
    assert how_long(file, "science") is None
    assert optimizer.delivered(file, (ALEX, (), (), ()))["alex"]["less-museum"] == 10
    assert optimizer.delivered(file, (ALEX, ALEX, (), ()))["alex"]["less-museum"] == 0
    ranked_alike(file, 3)


def test_a_want_for_less_time_counts_each_option_that_might_satisfy_the_want() -> None:
    # Nobody has said whether lunch is a museum, and the FILE does not say that it states
    # every OPTION that is one. Lunch might be, so its hour counts, as it does not where the
    # FILE says so.
    art_and_lunch = (ALEX, (), (), ALEX)
    assert optimizer.delivered(a_day(), art_and_lunch)["alex"]["less-museum"] == 10
    opened = a_day(every_museum=False)
    assert optimizer.delivered(opened, art_and_lunch)["alex"]["less-museum"] == 5
    ranked_alike(opened, 3)


# The OPTIMIZER.


def test_both_optimizers_rank_the_drives_alike() -> None:
    for name in ("less-driving", "less-is-better", "traffic-on-the-motorway"):
        ranked_alike(read(DRIVE / f"{name}.json"), 4)


# Out by the lochs, out by the motorway, the night at the cottage, back by the lochs, back by
# the motorway.
LOCHS_THEN_MOTORWAY = (ALEX, (), ALEX, (), ALEX)
MOTORWAY_THEN_LOCHS = ((), ALEX, ALEX, ALEX, ())
MOTORWAY_BOTH_WAYS = ((), ALEX, ALEX, (), ALEX)
LOCHS_BOTH_WAYS = (ALEX, (), ALEX, ALEX, ())


def test_less_driving_trades_off_against_the_views() -> None:
    file = read(DRIVE / "less-driving.json")
    found = ranked_alike(file, 3)
    # Six and a half hours deliver 3 of less driving, and five hours 6. Eight deliver nothing.
    driving = {
        plan: optimizer.delivered(file, plan)["alex"]["less-driving"]
        for plan in (LOCHS_THEN_MOTORWAY, MOTORWAY_BOTH_WAYS, LOCHS_BOTH_WAYS)
    }
    assert list(driving.values()) == [3, 6, 0]
    # The views come with the lochs, so the motorway both ways can beat the plan shown first.
    assert (found.who, found.sure) == (LOCHS_THEN_MOTORWAY, False)
    assert found.rival is not None and found.rival.who == MOTORWAY_BOTH_WAYS


def test_traffic_counts_the_longest_drive() -> None:
    file = read(DRIVE / "traffic-on-the-motorway.json")
    assert how_long(file, "out-motorway") == 7 * HOUR // 2
    driving = optimizer.delivered(file, MOTORWAY_BOTH_WAYS)["alex"]["less-driving"]
    assert driving == 2


def test_less_time_with_no_lengths_breaks_ties() -> None:
    file = read(DRIVE / "less-is-better.json")
    less = file.wants[-1]
    assert (less.counts, less.weighs) == (Counts("driving", False, time=True), False)
    found = ranked_alike(file, 3)
    # The views decide, and of the plans with them, the lochs both ways, eight hours, come
    # after the two with six and a half, though they use the OPTIONs listed first.
    plans = [found.who, *(each.who for each in found.next)]
    assert plans == [LOCHS_THEN_MOTORWAY, MOTORWAY_THEN_LOCHS, LOCHS_BOTH_WAYS]
    words = optimizer_report.as_text(file, found)
    assert (
        "OPEN: Alex has not said, for less driving, how much time is fine and how much is too"
        " much. Until Alex does, it weighs nothing against Alex's other WANTs, and only breaks"
        " ties: of two plans that come out the same, the one with less time comes first."
    ) in words
    first = cast("dict[str, Any]", optimizer_report.as_json(file, found)["first"])
    assert first["no_amounts"] == [{"want": "less-driving", "persons": ["alex"]}]


def test_a_time_nobody_knows_comes_after_every_time() -> None:
    # Alex has said only that less time in museums is better, and nobody knows how long the
    # art museum takes. Of the plans with one museum, the one with the art museum comes last.
    unsaid = less_time("less-museum", "museum", ("alex", "like"), fine=None)
    file = a_day(
        untimed=("art",),
        lengths=(lasts("history", "PT2H"),),
        wants=(ALEX_LIKES, unsaid),
        decisions=(ranks("alex", "museum"),),
    )
    found = ranked_alike(file, 3)
    plans = [found.who, *(each.who for each in found.next)]
    assert plans == [((), ALEX, (), ()), ((), (), ALEX, ()), (ALEX, (), (), ())]


# The words.


def test_the_report_words_a_want_for_less_time() -> None:
    # A WANT that replaces the WANT for a museum sets aside the WANT for less time in museums.
    museum = wanted(
        {
            "id": "art-museum",
            "name": "art museum",
            "replaces": ["museum"],
            "holders": [holding("alex", "like")],
        }
    )
    file = a_day(satisfies("art", "art-museum"), wants=(ALEX_LIKES, LESS, museum))
    words = report.as_text(file, checked(file))
    assert (
        "  less-museum, stated by alex at 9:00 am (UTC-6) on Friday 1 January 2027: less-museum"
        " is a like for alex: to spend less time in OPTIONs that SATISFY museum, where 1 h is"
        " fine and 3 h is too much."
    ) in words
