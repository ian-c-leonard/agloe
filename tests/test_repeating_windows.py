"""A window that repeats: "a train every 30 minutes from 6:30 am to 10:30 pm" is one window
from 6:30 am to 6:30 am that repeats every 30 minutes until 10:30 pm. It stands for exactly the
windows written out, so every check of a FILE with it is the check of that FILE with each
window written out, and the report says it once."""

from itertools import pairwise
from random import Random
from typing import Any

import pytest

from agloe import answers, compiler, optimizer, report
from agloe.file import MOST_COPIES, File, FileError, instant
from tests.stories import at, every, lasts, lock, satisfies, stays, trip, window, within
from tests.test_times_of_day import NOBODY_MUST, checked, dinners, late, shown
from tests.test_view_calendar import sent_for
from tests.test_view_options import all_options


def repeating(
    earliest: str, latest: str | None, length: str, until: str, ends_by: str | None = None
) -> dict[str, Any]:
    """A window that repeats every so long until a time."""
    return {**window(earliest, latest, ends_by), "repeats": {"every": length, "until": until}}


def chicago(text: str) -> int:
    return instant(f"{text}[America/Chicago]")


def times(file: File, option: str = "tavern") -> list[tuple[int | None, int | None, int | None]]:
    """The windows that the FILE has for this OPTION, each by its three times."""
    start = file.start(option)
    assert start is not None
    return [(each.earliest, each.latest, each.ends_by) for each in start.windows]


# The format.


def test_a_window_that_repeats_stands_for_each_copy() -> None:
    """A table at 5:00 pm, 5:30 pm and so on until 10:00 pm: eleven windows."""
    file = dinners(within("tavern", repeating(at(17), at(17), "PT30M", at(22))))
    found = times(file)
    assert len(found) == 11
    assert found[0] == (instant(at(17)), instant(at(17)), None)
    assert found[-1] == (instant(at(22)), instant(at(22)), None)
    starts = [earliest for earliest, _, _ in found if earliest is not None]
    assert all(later - earlier == 1800 for earlier, later in pairwise(starts))


def test_it_is_the_same_as_the_windows_written_out() -> None:
    """Every window that the FILE has is as it would be written out, in the same place."""
    copies = [window(at(hour, minute), at(hour, minute)) for hour in (17, 18) for minute in (0, 30)]
    once = dinners(
        within("tavern", window(at(12), at(13)), repeating(at(17), at(17), "PT30M", at(18, 30)))
    )
    written = dinners(within("tavern", window(at(12), at(13)), *copies))
    assert times(once) == times(written)


def test_it_repeats_until_a_copy_would_start_too_late() -> None:
    """Until 6:45 pm: the copy at 7:00 pm would start too late, and the one at 6:30 pm does not."""
    file = dinners(within("tavern", repeating(at(17), at(17, 15), "PT30M", at(18, 45))))
    assert [earliest for earliest, _, _ in times(file)] == [
        instant(at(hour, minute)) for hour, minute in ((17, 0), (17, 30), (18, 0), (18, 30))
    ]


def test_each_time_of_a_copy_moves() -> None:
    """Open from 9 am to 5 pm, and over by 6 pm, each day from the 14th to the 16th."""
    file = dinners(
        within(
            "tavern", repeating(at(9, day=14), at(17, day=14), "P1D", at(9, day=16), at(18, day=14))
        )
    )
    assert times(file) == [
        (instant(at(9, day=day)), instant(at(17, day=day)), instant(at(18, day=day)))
        for day in (14, 15, 16)
    ]


def test_a_day_is_a_day_on_the_clock() -> None:
    """Chicago's clocks go from 2:00 am to 3:00 am on 14 March 2027. A window each day at
    9:00 am stays at 9:00 am, and one at 2:30 am is read, on that day, with the offset that the
    clocks had just before the skip: the time that they show as 3:30 am."""
    nine = repeating(
        "2027-03-13T09:00:00-06:00[America/Chicago]",
        None,
        "P1D",
        "2027-03-15T09:00:00-05:00[America/Chicago]",
    )
    assert [earliest for earliest, _, _ in times(dinners(within("tavern", nine)))] == [
        chicago("2027-03-13T09:00:00-06:00"),
        chicago("2027-03-14T09:00:00-05:00"),
        chicago("2027-03-15T09:00:00-05:00"),
    ]
    half_past_two = repeating(
        "2027-03-13T02:30:00-06:00[America/Chicago]",
        None,
        "P1D",
        "2027-03-15T02:30:00-05:00[America/Chicago]",
    )
    assert [earliest for earliest, _, _ in times(dinners(within("tavern", half_past_two)))] == [
        chicago("2027-03-13T02:30:00-06:00"),
        chicago("2027-03-14T03:30:00-05:00"),
        chicago("2027-03-15T02:30:00-05:00"),
    ]


def test_hours_are_exact() -> None:
    """Every 24 hours from 9:00 am on the 13th: an hour later on the clock after the change."""
    file = dinners(
        within(
            "tavern",
            repeating(
                "2027-03-13T09:00:00-06:00[America/Chicago]",
                None,
                "PT24H",
                "2027-03-15T12:00:00-05:00[America/Chicago]",
            ),
        )
    )
    assert [earliest for earliest, _, _ in times(file)] == [
        chicago("2027-03-13T09:00:00-06:00"),
        chicago("2027-03-14T10:00:00-05:00"),
        chicago("2027-03-15T10:00:00-05:00"),
    ]


@pytest.mark.parametrize(
    ("written", "problem"),
    [
        # It states its earliest start.
        (
            {"latest_start": at(18), "repeats": {"every": "PT1H", "until": at(20)}},
            "starts_within/0",
        ),
        (
            {
                "earliest_start": {"length": "PT1H", "after": "end", "of": "cafe"},
                "repeats": {"every": "PT1H", "until": at(20)},
            },
            "a window that repeats states each of its times itself",
        ),
        (repeating(at(17), None, "PT0S", at(20)), "a window repeats every so long, above no time"),
        (repeating(at(17), None, "P0DT0H", at(20)), "/starts_within/0"),
        (
            repeating(at(17), None, "PT1H", at(16)),
            "it repeats until a time before its earliest start",
        ),
        (
            repeating(at(17), None, "PT1H", "2027-02-30T17:00:00-05:00[America/Chicago]"),
            "is not a real date",
        ),
        (repeating(at(17), None, "PT1S", at(23)), f"it repeats more than {MOST_COPIES} times"),
        (
            repeating(at(17), at(16), "PT1H", at(20)),
            "the latest start is before the earliest start",
        ),
    ],
)
def test_a_window_that_cannot_repeat_is_refused(written: dict[str, Any], problem: str) -> None:
    with pytest.raises(FileError) as refused:
        dinners(within("tavern", written))
    assert problem in str(refused.value)


def test_it_can_stand_for_as_many_windows_as_it_may() -> None:
    """Every second for 2 h 46 min 39 s: 10,000 windows."""
    until = "2027-05-15T19:46:39-05:00[America/Chicago]"
    file = dinners(within("tavern", repeating(at(17), None, "PT1S", until)))
    assert len(times(file)) == MOST_COPIES


# The checkers.


def test_the_planners_choose_a_copy() -> None:
    """Sam wants dinner not before 7:10 pm: the table at 7:30 pm."""
    file = dinners(
        within("tavern", repeating(at(17), at(17), "PT30M", at(22))),
        wants=(NOBODY_MUST, late("19:10")),
    )
    found = checked(file)
    assert shown(found) == [("tavern", "15 19:30")]


def same(once: File, written: File) -> None:
    """Both FILEs get the same answer, plan and evidence from both checkers."""
    found = answers.check(once)
    assert found == answers.check(written)
    assert compiler.check(once) == found == compiler.check(written)


def test_every_check_is_that_of_the_windows_written_out() -> None:
    """Two dinners, one at the tavern every 45 minutes and one at the diner each evening."""
    wants = (NOBODY_MUST, late("19:00", "21:00"))

    def two(tavern: list[dict[str, Any]], diner: list[dict[str, Any]]) -> File:
        return trip(
            ["sam"],
            ["town"],
            [stays("tavern", "town"), stays("diner", "town")],
            [
                within("tavern", *tavern),
                within("diner", *diner),
                *(
                    fact
                    for name in ("tavern", "diner")
                    for fact in (lasts(name, "PT1H"), satisfies(name, "dinner"))
                ),
                every("dinner"),
            ],
            [lock("tavern", "sam"), lock("diner", "sam")],
            wants=list(wants),
        )

    once = two(
        [repeating(at(17), at(17), "PT45M", at(21))],
        [repeating(at(17, day=14), at(20, day=14), "P1D", at(17, day=16))],
    )
    # The windows written out at the tavern start and end at one time each.
    written = two(
        [window(_plus(at(17), 45 * k), _plus(at(17), 45 * k)) for k in range(6)],
        [window(at(17, day=day), at(20, day=day)) for day in (14, 15, 16)],
    )
    same(once, written)
    assert optimizer.rank(once) == optimizer.rank(written)


def _plus(time: str, minutes: int) -> str:
    """A time of the stories this many minutes later, on the same day."""
    hour, minute = int(time[11:13]), int(time[14:16])
    total = hour * 60 + minute + minutes
    return at(total // 60, total % 60, int(time[8:10]))


def test_both_checkers_agree_with_the_windows_written_out_at_random() -> None:
    """Dinners with windows that repeat every so often, some of them each day, and the same
    FILE with each window written out."""
    rng = Random(41)
    for _ in range(40):
        once: list[dict[str, Any]] = []
        written: list[dict[str, Any]] = []
        for number in range(rng.randint(1, 3)):
            name = f"dinner{number}"
            windows_once: list[dict[str, Any]] = []
            windows_written: list[dict[str, Any]] = []
            for _ in range(rng.randint(1, 2)):
                day, hour = rng.choice([14, 15]), rng.randrange(6, 22)
                wide = rng.choice([0, 0, 30, 90])
                gap = rng.choice([20, 45, 60, 24 * 60])
                count = rng.randint(1, 5)
                first = at(hour, 0, day)
                latest = _plus(first, wide) if wide < 60 * (24 - hour) else None
                if gap == 24 * 60:
                    last = at(hour, 0, day + count - 1)
                    copies = [
                        window(
                            at(hour, 0, day + k),
                            None if latest is None else _plus(at(hour, 0, day + k), wide),
                        )
                        for k in range(count)
                    ]
                    windows_once.append(repeating(first, latest, "P1D", last))
                else:
                    minutes = [
                        gap * k for k in range(count) if hour * 60 + gap * k + wide < 24 * 60
                    ]
                    last = _plus(first, minutes[-1])
                    copies = [
                        window(_plus(first, m), None if latest is None else _plus(first, m + wide))
                        for m in minutes
                    ]
                    windows_once.append(repeating(first, latest, f"PT{gap}M", last))
                windows_written += copies
            once.append(within(name, *windows_once))
            written.append(within(name, *windows_written))
        names = [fact["option"] for fact in once]
        wants: list[Any] = [NOBODY_MUST, late(rng.choice(["12:00", "19:00", "21:00"]))]

        def made(
            starts: list[dict[str, Any]], names: list[str] = names, wants: list[Any] = wants
        ) -> File:
            return trip(
                ["sam"],
                ["town"],
                [stays(name, "town") for name in names],
                [
                    *starts,
                    *(
                        fact
                        for name in names
                        for fact in (lasts(name, "PT1H"), satisfies(name, "dinner"))
                    ),
                    every("dinner"),
                ],
                [lock(name, "sam") for name in names],
                wants=wants,
            )

        same(made(once), made(written))


# The words.


def words_of(file: File) -> tuple[str, str]:
    """The report's line about the FACT of the tavern's times, and the view's words for its
    start."""
    found = compiler.check(file)
    text = report.as_text(file, found)
    line = next(
        line.strip().removeprefix("tavern-time: tavern ")
        for line in text.splitlines()
        if line.strip().startswith("tavern-time: ")
    )
    (options,) = all_options([sent_for(file, found)], [report.as_json(file, found)], [text])
    (tavern,) = (option for option in options["options"] if option["id"] == "tavern")
    return line, tavern["when"]


@pytest.mark.parametrize(
    ("written", "words"),
    [
        (
            [repeating(at(17), at(17), "PT30M", at(22))],
            "happens inside one of 11 windows: it starts at 5:00 pm on Saturday 15 May 2027,"
            " and again every 30 min, the last time at 10:00 pm on Saturday 15 May 2027",
        ),
        (
            [repeating(at(9, day=14), at(17, day=14), "P1D", at(9, day=16), at(18, day=14))],
            "happens inside one of 3 windows: it starts no earlier than 9:00 am on Friday 14 May"
            " 2027 and no later than 5:00 pm and is over by 6:00 pm, and again every day, the"
            " last time no earlier than 9:00 am on Sunday 16 May 2027",
        ),
        (
            # A window that repeats, and another that does not.
            [window(at(12), at(13)), repeating(at(17), at(17), "PT1H30M", at(20))],
            "happens inside one of 4 windows: it starts no earlier than 12:00 pm on Saturday 15"
            " May 2027 and no later than 1:00 pm; or it starts at 5:00 pm on Saturday 15 May"
            " 2027, and again every 1 h 30 min, the last time at 8:00 pm on Saturday 15 May 2027",
        ),
        (
            # Until its own start: one window, and nothing comes again.
            [repeating(at(17), at(17), "PT30M", at(17))],
            "starts at 5:00 pm on Saturday 15 May 2027",
        ),
        (
            [repeating(at(17), at(17), "P2D", at(17, day=17), at(19))],
            "happens inside one of 2 windows: it starts at 5:00 pm on Saturday 15 May 2027 and"
            " is over by 7:00 pm, and again every 2 days, the last time at 5:00 pm on Monday 17"
            " May 2027",
        ),
    ],
)
def test_the_report_says_a_window_that_repeats_once(
    written: list[dict[str, Any]], words: str
) -> None:
    line, said = words_of(dinners(within("tavern", *written), complete=False))
    assert line == words
    # The view says the same of the OPTION.
    assert said == f"{words[0].upper()}{words[1:]}."
