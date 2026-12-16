"""The starter WANTs: ``agloe starters`` prints those that fit a TRIP, as spec/starters.md says,
and never changes the FILE."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from agloe import compiler, optimizer
from agloe.cli import main
from agloe.file import load, read
from agloe.starters import as_json, fit, record
from tests.stories import (
    EXAMPLES,
    at,
    holding,
    made,
    must,
    ranks,
    starts_from,
    stays,
    trip_document,
    wanted,
)

NIGHTS = EXAMPLES / "a-bed-each-night"
FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)


def weekend(
    *records: dict[str, Any], decisions: bool = True, places: tuple[str, ...] = ()
) -> dict[str, Any]:
    """Kai and Jo's weekend from noon on Friday until 2:00 pm on Monday, with these WANTs,
    FACTs and DECISIONs, as JSON. Kai starts from home. ``places`` are more PLACEs."""
    wants = [each for each in records if "holders" in each]
    facts = [each for each in records if "option" in each or "starts_from" in each]
    rest = [each for each in records if each not in wants and each not in facts]
    times = [
        {"id": "trip-start", "trip_starts_at": at(12, day=14)},
        {"id": "trip-end", "trip_ends_at": at(14, day=17)},
    ]
    return trip_document(
        ["kai", "jo"],
        ["home", "inn", *places],
        [stays("inn-night", "inn")],
        [starts_from("kai", "home"), *facts],
        [*(times if decisions else []), *rest],
        wants=wants,
    )


def added(document: dict[str, Any], zone: str = "America/Chicago") -> dict[str, Any]:
    """The FILE with every starter WANT that fits it added, and each ranking in place of the
    PERSON's own."""
    shape = cast("dict[str, list[dict[str, Any]]]", as_json(fit(load(document), zone)))
    wants, rankings = shape["wants"], shape["rankings"]
    replaced = {each["id"] for each in rankings}
    decisions = [each for each in document["decisions"] if each["id"] not in replaced]
    # Each starter WANT, and each entry of its holders, is stated as the stories' WANTs are.
    stated = [
        wanted({**each, "holders": [holding(h["person"], h["degree"]) for h in each["holders"]]})
        for each in wants
    ]
    return {
        **document,
        "wants": [*document["wants"], *stated],
        "decisions": [*decisions, *(made(each, each["person"]) for each in rankings)],
    }


def test_the_starters_are_a_bed_sleep_meals_staying_together_and_getting_back() -> None:
    """A bed each night ranks first."""
    document = weekend(must("museum", likes=("jo",)), ranks("jo", "museum"))
    shape = cast("dict[str, Any]", as_json(fit(load(document), "America/Chicago")))
    assert [(each["id"], each["name"]) for each in shape["wants"]] == [
        ("bed-each-night", "a bed each night"),
        ("sleep-each-night", "sleep each night"),
        ("breakfast-each-day", "breakfast each day"),
        ("lunch-each-day", "lunch each day"),
        ("dinner-each-day", "dinner each day"),
        ("staying-together", "staying together"),
        ("back-to-home", "getting back to home"),
    ]
    bed, sleep, *_, together, back = shape["wants"]
    night = {"from": "15:00", "until": "06:00", "time_zone": "America/Chicago"}
    both = [{"person": "kai", "degree": "like"}, {"person": "jo", "degree": "like"}]
    assert bed == {
        "id": "bed-each-night",
        "name": "a bed each night",
        "each_day": night,
        "holders": both,
    }
    # More time each night in what SATISFIES a bed is better: six hours are too little, and
    # eight are fine. Its night is the bed's.
    assert sleep == {
        "id": "sleep-each-night",
        "name": "sleep each night",
        "itinerary": {
            "more": {
                "of": "bed-each-night",
                "duration": {"fine": "PT8H", "too_little": "PT6H"},
                "each_day": night,
            }
        },
        "holders": both,
    }
    # Each would rather be apart from the other as seldom as can be, in every OPTION.
    assert together == {
        "id": "staying-together",
        "name": "staying together",
        "itinerary": {"together": {"with": ["kai", "jo"]}},
        "holders": both,
    }
    # Only Kai starts from somewhere, so getting back is for Kai alone, as a must.
    assert back == {
        "id": "back-to-home",
        "name": "getting back to home",
        "itinerary": {"ends_at": "home"},
        "holders": [{"person": "kai", "degree": 10}],
    }
    # Jo's ranking keeps its id, with a bed each night first. Kai has none, and gets one.
    assert shape["rankings"] == [
        {"id": "kai-ranks", "person": "kai", "ranking": [["bed-each-night"]]},
        {"id": "jo-ranks", "person": "jo", "ranking": [["bed-each-night"], ["museum"]]},
    ]
    assert shape["not_yet"] == ["getting back: no FACT says where jo starts from"]


def test_the_file_with_the_starters_follows_the_format_and_counts_them() -> None:
    """With the starters added, the weekend is a FILE like any other. Nothing in it is a bed,
    so the plan shown first leaves both of them without one on each of three nights."""
    file = load(added(weekend()))
    assert file.days("bed-each-night").count == 3
    ranked = optimizer.rank(file)
    assert ranked is not None
    without = optimizer.days_without(file, ranked.who)

    def days(want: str) -> tuple[int, ...]:
        found = file.days(want)
        return tuple(range(found.first, found.first + found.count))

    # Friday to Sunday nights, and breakfast from Saturday to Monday.
    assert [(each.person, each.want, each.days) for each in without][:2] == [
        ("kai", "bed-each-night", days("bed-each-night")),
        ("kai", "breakfast-each-day", days("breakfast-each-day")),
    ]
    assert days("bed-each-night")[0] + 1 == days("breakfast-each-day")[0]
    assert compiler.check(file).answer.value == ranked.report.answer.value


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_every_example_with_its_starters_follows_the_format(path: Path) -> None:
    document = json.loads(path.read_text())
    load(added(document, "Asia/Tokyo"))


def test_a_trip_with_no_start_or_end_gets_staying_together_and_getting_back_alone() -> None:
    fitted = fit(load(weekend(decisions=False)), "America/Chicago")
    assert [each.id for each in fitted.wants] == ["staying-together", "back-to-home"]
    assert fitted.rankings == ()
    assert fitted.not_yet[0] == (
        "a bed each night, sleep each night, breakfast each day, lunch each day and dinner each"
        " day count the days of the TRIP: they need a DECISION about when the TRIP starts and"
        " one about when it ends"
    )


def test_a_starter_the_file_has_is_left_out() -> None:
    """The FILE has a WANT bed-each-night already, so the command leaves it out, and has no
    ranking to put it first. Sleep counts the time in what SATISFIES the FILE's."""
    bed = {**must("bed-each-night", likes=("kai",)), "name": "a bed"}
    fitted = fit(load(weekend(bed)), "America/Chicago")
    assert [each.id for each in fitted.wants] == [
        "sleep-each-night",
        "breakfast-each-day",
        "lunch-each-day",
        "dinner-each-day",
        "staying-together",
        "back-to-home",
    ]
    assert fitted.rankings == ()
    assert fitted.not_yet[0] == "a bed each night: the FILE already has a WANT bed-each-night"
    assert record(fitted.wants[0])["itinerary"] == {
        "more": {
            "of": "bed-each-night",
            "duration": {"fine": "PT8H", "too_little": "PT6H"},
            "each_day": {"from": "15:00", "until": "06:00", "time_zone": "America/Chicago"},
        }
    }
    sleep = {**must("sleep-each-night", likes=("kai",)), "name": "sleep"}
    fitted = fit(load(weekend(sleep)), "America/Chicago")
    assert [each.id for each in fitted.wants][:2] == ["bed-each-night", "breakfast-each-day"]
    assert fitted.not_yet[0] == "sleep each night: the FILE already has a WANT sleep-each-night"


def test_staying_together_is_for_two_persons_or_more_and_left_out_where_the_file_has_it() -> None:
    alone = trip_document(["kai"], ["inn"], [stays("inn-night", "inn")], [], [])
    assert all(each.id != "staying-together" for each in fit(load(alone), "UTC").wants)
    had = {**must("staying-together", likes=("kai",)), "name": "together"}
    fitted = fit(load(weekend(had)), "America/Chicago")
    assert all(each.id != "staying-together" for each in fitted.wants)
    assert "staying together: the FILE already has a WANT staying-together" in fitted.not_yet


def test_an_id_that_another_record_has_is_not_taken() -> None:
    """A PLACE has the id lunch-each-day, and another kai-ranks."""
    fitted = fit(load(weekend(places=("lunch-each-day", "kai-ranks"))), "America/Chicago")
    assert [each.id for each in fitted.wants][3] == "lunch-each-day-2"
    assert [each.id for each in fitted.rankings] == ["kai-ranks-2", "jo-ranks"]


def test_sleep_counts_the_time_in_the_bed_with_the_id_it_takes() -> None:
    """A PLACE has the id bed-each-night, so the bed takes bed-each-night-2, and sleep counts
    the time in what SATISFIES that."""
    fitted = fit(load(weekend(places=("bed-each-night",))), "America/Chicago")
    bed, sleep = fitted.wants[:2]
    assert bed.id == "bed-each-night-2"
    assert cast("dict[str, Any]", record(sleep)["itinerary"])["more"]["of"] == bed.id


def test_a_person_who_says_where_they_end_the_trip_gets_no_getting_back() -> None:
    ends = {**must("end-at-the-inn", likes=("kai",)), "itinerary": {"ends_at": "inn"}}
    fitted = fit(load(weekend(ends)), "America/Chicago")
    assert all(each.id != "back-to-home" for each in fitted.wants)
    assert fitted.not_yet[0] == (
        "getting back: kai already holds a WANT about where the TRIP ends, end-at-the-inn"
    )


def test_the_command_prints_the_starters_in_words_and_as_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = NIGHTS / "three-nights.json"
    before = path.read_bytes()
    assert main(["starters", str(path), "--time-zone", "America/Chicago"]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("Starter WANTs for this TRIP.")
    assert '"id": "bed-each-night"' not in printed
    assert "a bed each night matches WANT bed" in printed
    assert not fit(read(path), "America/Chicago").rankings
    assert (
        "sleep each night: to spend more time in OPTIONs that SATISFY bed, each day"
        " from 3:00 pm until 6:00 am on the clocks of America/Chicago, where 6 h is too little"
        " and 8 h is fine, a like for Jo\n"
    ) in printed
    assert "  getting back: no FACT says where Jo starts from\n" in printed
    # Jo is alone on this TRIP: staying together asks nothing.
    assert "staying together" not in printed
    assert main(["starters", str(path), "--time-zone", "America/Chicago", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == as_json(fit(read(path), "America/Chicago"))
    # The command never changes the FILE.
    assert path.read_bytes() == before


def test_the_command_refuses_a_time_zone_it_does_not_know_and_a_file_it_cannot_read(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = NIGHTS / "three-nights.json"
    assert main(["starters", str(path), "--time-zone", "Mars/Base"]) == 2
    assert capsys.readouterr().err == ("Mars/Base is not a time zone in the time-zone database\n")
    broken = tmp_path / "trip.json"
    broken.write_text("{")
    assert main(["starters", str(broken), "--time-zone", "UTC", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["refused"][0].startswith("not readable as JSON")


def test_the_same_hours_alone_do_not_identify_a_starter() -> None:
    doc = json.loads((NIGHTS / "three-nights.json").read_bytes())
    assert fit(load(doc), "America/New_York").wants[0].id == "bed-each-night"
    doc["wants"][0]["name"] = "a quiet evening"
    assert fit(load(doc), "America/Chicago").wants[0].id == "bed-each-night"
    doc["wants"][0]["name"] = "a bed each night"
    doc["decisions"] = [each for each in doc["decisions"] if "ranking" not in each]
    doc["wants"][0]["holders"][0]["degree"] = 0
    assert fit(load(doc), "America/Chicago").wants[0].id == "bed-each-night"
