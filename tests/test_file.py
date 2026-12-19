"""A FILE that does not follow the format is refused, with the place and the reason."""

import copy
import json
import random
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol, cast

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from agloe.file import (
    Complete,
    Duration,
    FileError,
    Found,
    Satisfies,
    Want,
    _validator,  # pyright: ignore[reportPrivateUsage]
    instant,
    length,
    load,
    read,
    the_schema,
)
from tests.stories import (
    FOUND,
    FOUND_LATER,
    Document,
    at,
    complete,
    flight_home,
    must,
    outranked,
    satisfies,
    takes,
    takes_between,
    way,
    way_between,
)

ROOT = Path(__file__).parent.parent


def problems(document: Document) -> str:
    with pytest.raises(FileError) as refused:
        load(document)
    return str(refused.value)


def test_the_story_is_accepted() -> None:
    file = load(flight_home())
    assert [option.id for option in file.options] == ["museum-visit", "blue-line", "flight"]
    assert (
        file.option("museum-visit").origin
        == file.option("museum-visit").destination
        == "art-institute"
    )


def test_times_and_lengths_are_exact_whole_seconds() -> None:
    assert instant("1970-01-01T00:00:10+00:00[UTC]") == 10
    assert instant("2027-05-15T14:00:00-05:00[America/Chicago]") == instant(
        "2027-05-15T19:00:00+00:00[UTC]"
    )
    assert length("PT2H30M") == 9000
    assert length("PT45S") == 45
    assert length("PT1H1M1S") == 3661


def test_an_unknown_part_is_refused() -> None:
    document = flight_home()
    document["notes"] = []
    assert "notes" in problems(document)


def test_a_missing_part_is_refused() -> None:
    document = flight_home()
    del document["decisions"]
    assert "'decisions' is a required property" in problems(document)


def test_an_id_is_lower_case_words_joined_by_hyphens() -> None:
    document = flight_home()
    document["persons"][0]["id"] = "Alex"
    assert problems(document).startswith("/persons/0/id:")


def test_a_time_carries_its_offset_and_zone() -> None:
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-05-15T14:00:00"
    assert problems(document).startswith("/facts/0:")


def test_a_time_is_a_real_date() -> None:
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-02-30T14:00:00-06:00[America/Chicago]"
    assert (
        "/facts/0: 2027-02-30T14:00:00-06:00[America/Chicago] is not a real date and time"
        in problems(document)
    )


def test_a_time_zone_name_starts_each_part_with_a_letter() -> None:
    for name in ("0", "-", "America/0", "+00:00"):
        document = flight_home()
        document["facts"][0]["starts_at"] = f"2027-05-15T14:00:00-05:00[{name}]"
        assert problems(document).startswith("/facts/0:")
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-05-15T14:00:00-04:00[America/Port-au-Prince]"
    assert load(document).start("museum-visit") is not None


def test_a_time_agrees_with_its_time_zone() -> None:
    """Chicago is six hours behind UTC in January, and five in May."""
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-01-15T14:00:00-05:00[America/Chicago]"
    assert problems(document) == (
        "/facts/0: 2027-01-15T14:00:00-05:00[America/Chicago] does not agree with its time zone:"
        " America/Chicago is at -06:00 then"
    )
    document["facts"][0]["starts_at"] = "2027-01-15T14:00:00-06:00[America/Chicago]"
    assert load(document).start("museum-visit") is not None


def test_a_time_lies_in_the_years_the_format_can_write() -> None:
    """One hour ahead of UTC, the first hour of the year 0001 falls before it in UTC."""
    document = flight_home()
    document["facts"][0]["starts_at"] = "0001-01-01T00:00:00+01:00[Etc/GMT-1]"
    assert problems(document) == (
        "/facts/0: 0001-01-01T00:00:00+01:00[Etc/GMT-1] is outside the years 0001 to 9999 in UTC"
    )
    document["facts"][0]["starts_at"] = "0001-01-01T01:00:00+01:00[Etc/GMT-1]"
    assert load(document).start("museum-visit") is not None


def test_a_time_zone_is_one_the_database_knows() -> None:
    for name in ("Made/Up", "America", "..", "America/../UTC"):
        document = flight_home()
        document["facts"][0]["starts_at"] = f"2027-05-15T14:00:00-05:00[{name}]"
        assert problems(document) == (
            f"/facts/0: {name} is not a time zone in the time-zone database"
        )


def test_clocks_that_change_are_read_exactly() -> None:
    """Chicago skips 2:00 to 3:00 on 14 March 2027, and repeats 1:00 to 2:00 on 7 November."""
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-03-14T02:30:00-06:00[America/Chicago]"
    assert "does not agree with its time zone" in problems(document)
    earlier = "2027-11-07T01:30:00-05:00[America/Chicago]"
    later = "2027-11-07T01:30:00-06:00[America/Chicago]"
    document["facts"] = [
        {"id": "visit-time", "option": "museum-visit", "starts_at": earlier, "at": FOUND}
    ]
    first = load(document).start("museum-visit")
    document["facts"][0]["starts_at"] = later
    second = load(document).start("museum-visit")
    assert first is not None and second is not None
    assert first.at is not None and second.at is not None
    assert second.at - first.at == 3600


def test_an_offset_from_utc_is_a_real_offset() -> None:
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-05-15T14:00:00+00:99[UTC]"
    assert problems(document).startswith("/facts/0:")


def test_text_holds_no_line_break() -> None:
    document = flight_home()
    document["persons"][0]["id"] = "alex\n"
    document["facts"][0]["starts_at"] += "\n"
    document["facts"][1]["duration"] = "PT1H\n"
    found = problems(document)
    assert "/persons/0/id: 'alex\\n' holds a control character" in found
    assert "/facts/0/starts_at:" in found
    assert "/facts/1/duration: 'PT1H\\n' holds a control character" in found


def test_a_time_of_day_runs_from_midnight_to_one_second_before_it() -> None:
    document = flight_home()
    document["facts"][0]["starts_at"] = "2027-05-15T24:00:00-05:00[America/Chicago]"
    assert problems(document).startswith("/facts/0:")


def test_a_length_of_time_is_not_endless() -> None:
    document = flight_home()
    document["facts"][1]["duration"] = "PT" + "9" * 5000 + "H"
    assert problems(document).startswith("/facts/1:")


def test_a_name_can_be_read_and_written() -> None:
    document = flight_home()
    document["persons"][0]["name"] = " \u00a0\ufeff "
    document["persons"][1]["name"] = "Sam\u2028Lee"
    document["places"][1]["name"] = "O'Hare\u0085"
    document["places"][0]["name"] = "Art \ud800 Institute"
    found = problems(document)
    assert "/persons/0/name:" in found
    assert "/persons/1/name: 'Sam\\u2028Lee' holds a control character" in found
    assert "/places/0/name: 'Art \\ud800 Institute' holds half of a character" in found
    assert '/places/1/name: "O\'Hare\\x85" holds a control character' in found


def test_the_schema_and_the_reader_agree_about_names() -> None:
    """The schema's pattern, read as every engine reads it, refuses what the reader refuses.

    Half of a surrogate pair is the one exception: the schema's description says so.
    """
    schema = json.loads((ROOT / "src" / "agloe" / "schema" / "file.schema.json").read_text())
    pattern = re.compile(schema["$defs"]["name"]["pattern"])
    names = {
        "Alex": True,
        "Art Institute of Chicago": True,
        "O'Hare ✈": True,
        "Zoë 😀": True,
        "": False,
        " ": False,
        "\u00a0\u3000": False,
        "\ufeff": False,
        "A\nB": False,
        "A\u0085B": False,
        "A\u2028B": False,
        "A\x7fB": False,
        "tab\there": False,
    }
    for name, accepted in names.items():
        document = flight_home()
        document["persons"][0]["name"] = name
        assert (pattern.fullmatch(name) is not None) == accepted, repr(name)
        if accepted:
            assert load(document).persons[0].name == name
        else:
            assert "/persons/0/name" in problems(document), repr(name)


def test_text_written_the_wrong_way_is_refused_with_how_to_write_it() -> None:
    """A pattern says little to a reader. Where text breaks one, the message gives the
    examples of its shape, or what the shape is where it has none."""
    document = flight_home()
    document["facts"][1]["duration"] = "45 minutes"
    document["persons"][0]["name"] = " "
    found = problems(document)
    assert "at /facts/1/duration, '45 minutes' is not written like PT45M or PT2H30M" in found
    assert "/persons/0/name: ' ' does not follow the format: Text for people to read." in found
    assert "match" not in found


def test_a_fact_states_one_thing() -> None:
    document = flight_home()
    document["facts"][0]["duration"] = "PT1H"
    assert problems(document).startswith("/facts/0: fits no known shape")


def test_every_reference_points_at_something_in_the_file() -> None:
    document = flight_home()
    document["options"][0]["place"] = "the-moon"
    document["facts"][1]["option"] = "a-nap"
    document["decisions"][0]["persons"] = ["alex", "jo"]
    found = problems(document)
    assert "/options/0: the-moon is not a PLACE in this FILE" in found
    assert "/facts/1: a-nap is not an OPTION in this FILE" in found
    assert "/decisions/0: jo is not a PERSON in this FILE" in found


def test_an_id_is_used_once_in_the_whole_file() -> None:
    document = flight_home()
    document["places"][0]["id"] = "alex"
    document["options"][0]["place"] = "alex"
    document["options"][1]["from"] = "alex"
    assert "/places/0: the id alex is used more than once" in problems(document)


def test_a_way_joins_two_places_and_a_fact_says_how_long_it_takes() -> None:
    document = flight_home()
    document["ways"] = [
        way("cab", "art-institute", "ohare"),
        way_between("walk", "art-institute", "home"),
    ]
    document["facts"] += [takes("cab", "PT40M"), takes_between("walk", "PT10M", "PT15M")]
    file = load(document)
    assert [(each.id, each.origin, each.destination, each.both_ways) for each in file.ways] == [
        ("cab", "art-institute", "ohare", False),
        ("walk", "art-institute", "home", True),
    ]
    cab, walk = file.duration("cab"), file.duration("walk")
    assert cab is not None and (cab.shortest, cab.longest, cab.contingent) == (2400, 2400, False)
    assert walk is not None and (walk.shortest, walk.longest, walk.contingent) == (600, 900, True)


def test_a_way_is_checked_like_everything_else() -> None:
    document = flight_home()
    document["ways"] = [
        way("cab", "art-institute", "the-moon"),
        way_between("alex", "ohare", "home"),
        way("stroll", "home", "home"),
    ]
    document["facts"] += [
        takes("cab", "PT40M"),
        {"id": "cab-again", "way": "cab", "duration": "PT30M", "at": FOUND},
        takes("museum-visit", "PT5M"),
        takes_between("stroll", "PT20M", "PT10M"),
    ]
    found = problems(document)
    assert "/ways/0: the-moon is not a PLACE in this FILE" in found
    assert "/ways/1: the id alex is used more than once" in found
    assert "/ways/2: a WAY needs two different PLACEs" in found
    assert "/facts/14: museum-visit is not a WAY in this FILE" in found
    assert "/facts/15: the shortest duration is longer than the longest" in found
    document = flight_home()
    document["ways"] = [{"id": "loop", "name": "Loop", "between": ["home", "home"]}]
    assert problems(document).startswith("/ways/0: fits no known shape")


def test_an_option_that_moves_goes_somewhere_else() -> None:
    document = flight_home()
    document["options"][1]["to"] = "art-institute"
    assert "/options/1: an OPTION that moves needs two different PLACEs" in problems(document)


def test_a_fact_found_out_later_outranks_an_earlier_one_about_the_same_thing() -> None:
    document = flight_home()
    # Listed first, and found out later.
    again = {"id": "visit-length-again", "option": "museum-visit", "duration": "PT2H"}
    document["facts"].insert(0, {**again, "at": FOUND_LATER})
    file = load(document)
    assert outranked(document) == [("visit-length", "visit-length-again")]
    assert file.duration("museum-visit") == Duration(
        "visit-length-again", "museum-visit", 7200, 7200, contingent=False
    )
    assert "visit-length" not in {fact.id for fact in file.facts}
    assert "visit-length" in file.ids
    # Found out at one instant, the one that comes later in the FILE holds.
    document = flight_home()
    first = next(fact for fact in document["facts"] if fact["id"] == "visit-length")
    document["facts"].append({**again, "at": first["at"]})
    assert outranked(document) == [("visit-length", "visit-length-again")]
    document["facts"].remove(first)
    document["facts"].append(first)
    assert outranked(document) == [("visit-length-again", "visit-length")]


def test_a_way_takes_as_long_as_the_fact_found_out_last_says() -> None:
    document = flight_home()
    document["ways"] = [way("cab", "art-institute", "ohare")]
    document["facts"] += [
        {"id": "cab-again", "way": "cab", "duration": "PT30M", "at": FOUND_LATER},
        takes("cab", "PT40M"),
    ]
    assert outranked(document) == [("cab-length", "cab-again")]


def test_a_fact_that_another_outranks_is_still_checked() -> None:
    document = flight_home()
    document["facts"].append(
        {
            "id": "again",
            "option": "museum-visit",
            "duration": "PT2H",
            "at": FOUND,
            "source": {"person": "jo"},
        }
    )
    assert problems(document) == "/facts/12/source/person: jo is not a PERSON in this FILE"
    document["facts"][-1] = {"id": "again", "option": "the-moon", "duration": "PT2H", "at": FOUND}
    assert problems(document) == "/facts/12: the-moon is not an OPTION in this FILE"


def test_a_fact_can_say_where_it_came_from() -> None:
    document = flight_home()
    document["facts"][0]["source"] = {
        "url": "https://example.com/visit",
        "text": "the museum's page",
    }
    document["facts"][1]["source"] = {"person": "alex"}
    file = load(document)
    assert file.found[0] == Found(
        "visit-time",
        instant(document["facts"][0]["at"]),
        "https://example.com/visit",
        None,
        "the museum's page",
    )
    assert file.found[1].person == "alex"
    assert file.found[2].url is None
    for source in ({}, {"url": "file:///home/alex/notes.txt"}, {"url": "https://a b"}):
        document["facts"][0]["source"] = source
        assert problems(document).startswith("/facts/0")


def test_every_fact_says_when_it_was_found_out() -> None:
    document = flight_home()
    del document["facts"][3]["at"]
    assert problems(document).startswith("/facts/3")
    document = flight_home()
    document["facts"][3]["at"] = "2027-05-07T25:00:00-05:00[America/Chicago]"
    assert problems(document).startswith("/facts/3")


def test_a_complete_fact_names_two_different_places_or_leaves_some_out() -> None:
    document = flight_home()
    document["facts"] += [complete("ohare", "ohare"), complete(None, "the-moon")]
    found = problems(document)
    assert "/facts/12: a COMPLETE FACT needs two different PLACEs" in found
    assert "/facts/13: the-moon is not a PLACE in this FILE" in found
    document["facts"][12:] = [complete("art-institute", None), complete(None, None)]
    stated = [fact for fact in load(document).facts if isinstance(fact, Complete)]
    assert [(fact.origin, fact.destination) for fact in stated] == [
        ("art-institute", None),
        (None, None),
    ]


def test_a_later_complete_set_of_the_same_travel_outranks_the_earlier() -> None:
    document = flight_home()
    document["facts"] += [complete("art-institute", "ohare"), complete("art-institute", "ohare")]
    document["facts"][13]["id"] = "ways-again"
    assert outranked(document) == [(document["facts"][12]["id"], "ways-again")]
    # Another span is another set.
    document["facts"][13]["complete"]["leaving"]["latest"] = at(23)
    assert outranked(document) == []


def test_a_range_and_a_span_run_forward() -> None:
    document = flight_home()
    backwards = {"shortest": "PT2H", "longest": "PT1H"}
    document["facts"][5] = {
        "id": "train-length",
        "option": "blue-line",
        "contingent_duration": backwards,
        "at": FOUND,
    }
    ways = {
        "from": "art-institute",
        "to": "ohare",
        "leaving": {"earliest": at(18), "latest": at(12)},
    }
    document["facts"].append({"id": "ways", "complete": ways, "at": FOUND})
    found = problems(document)
    assert "/facts/5: the shortest duration is longer than the longest" in found
    assert "/facts/12: the span ends before it starts" in found


def test_a_file_on_disk_must_be_json(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_text("{ not json")
    with pytest.raises(FileError, match="not readable as JSON"):
        read(path)


def test_a_file_on_disk_states_each_key_once(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_text(
        '{"persons": [], "persons": [], "places": [], "options": [], "ways": [],'
        ' "facts": [], "decisions": []}'
    )
    with pytest.raises(FileError, match="the FILE: states persons more than once"):
        read(path)


def test_a_repeated_key_is_reported_where_it_is(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_text(
        '{"persons": [{"id": "alex", "name": "Alex"}, {"id": "sam", "id": "sam", "name": "Sam"}],'
        ' "places": [], "options": [], "ways": [], "decisions": [],'
        ' "facts": [{"id": "ways", "complete":'
        ' {"from": "a", "to": "b", "leaving": {"earliest": "x", "earliest": "y", "latest": "z"}}}]}'
    )
    with pytest.raises(FileError) as refused:
        read(path)
    assert refused.value.problems == (
        "/persons/1: states id more than once",
        "/facts/0/complete/leaving: states earliest more than once",
    )


def test_two_places_in_a_file_never_share_a_location(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    found: list[str] = []
    for text in (
        '{"a/b": {"x": 1, "x": 2}}',
        '{"a": {"b": {"x": 1, "x": 2}}}',
        '{"": {"x": 1, "x": 2}}',
        '{"x": 1, "x": 2}',
        '{"a~b": {"x": 1, "x": 2}}',
    ):
        path.write_text(text)
        with pytest.raises(FileError) as refused:
            read(path)
        found.append(refused.value.problems[0])
    assert found == [
        "/a~1b: states x more than once",
        "/a/b: states x more than once",
        "/: states x more than once",
        "the FILE: states x more than once",
        "/a~0b: states x more than once",
    ]


def test_a_file_is_not_nested_deeply(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    for depth in (20, 2_000, 200_000):
        path.write_text("[" * depth + "]" * depth)
        with pytest.raises(FileError, match="nested too deeply"):
            read(path)
    document = flight_home()
    nested: list[object] = []
    for _ in range(2_000):
        nested = [nested]
    document["notes"] = nested
    assert problems(document) == "the FILE: it is nested too deeply"


def test_every_problem_can_be_written_out(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    for text in (
        '{"\\ud800": 1, "\\ud800": 2}',
        '{"\\ud800": {"x": 1, "x": 2}}',
        '{"\\n": 1, "\\n": 2}',
        '{"persons": [], "places": [], "options": [], "ways": [], "wants": [], "facts": [],'
        ' "decisions": [], "\\ud800": {"caf\\u00e9": "\\u0007"}}',
    ):
        path.write_text(text)
        with pytest.raises(FileError) as refused:
            read(path)
        for problem in refused.value.problems:
            assert problem.encode("utf-8")
            assert "\n" not in problem
    assert refused.value.problems[-1] == "/\\ud800/caf\\xe9: '\\x07' holds a control character"


def trip_with_nothing() -> Document:
    parts = ("persons", "places", "options", "ways", "wants", "facts", "decisions")
    return {part: [] for part in parts}


def test_an_empty_file_is_a_file() -> None:
    file = load(trip_with_nothing())
    assert file.options == ()


def with_a_window_seat() -> Document:
    """The story, in which a window seat is a must for Alex, and the flight has one."""
    document = flight_home()
    document["wants"] = [must("window-seat", "alex")]
    document["facts"].append(satisfies("flight", "window-seat", 7))
    return document


def test_a_want_names_its_holders_and_a_fact_says_what_satisfies_it() -> None:
    file = load(with_a_window_seat())
    assert file.wants == (Want("window-seat", "window-seat", ("alex",)),)
    stated = Satisfies("flight-gives-window-seat", "flight", "window-seat", 7)
    assert file.satisfies("flight", "window-seat") == stated
    assert file.satisfies("blue-line", "window-seat") is None


def test_a_file_lists_its_wants() -> None:
    document = flight_home()
    del document["wants"]
    assert "'wants' is a required property" in problems(document)


def test_a_holder_is_a_person_of_the_file() -> None:
    document = with_a_window_seat()
    document["wants"][0]["holders"][0]["person"] = "jo"
    assert problems(document) == "/wants/0: jo is not a PERSON in this FILE"


def test_a_want_can_name_a_person_again_and_the_later_entry_holds() -> None:
    document = with_a_window_seat()
    document["wants"] = [must("window-seat", "alex", "sam", "alex")]
    assert load(document).wants[0].musts == ("alex", "sam")
    assert [(each.entry.entry, each.by.entry) for each in load(document).restated] == [(0, 2)]


def test_a_want_has_a_holder() -> None:
    document = with_a_window_seat()
    document["wants"][0]["holders"] = []
    assert problems(document).startswith("/wants/0/holders:")


@pytest.mark.parametrize("degree", [9, 1, -1, -9, 11, 10.5, 0.5, "10", "0", None, True, False])
def test_a_degree_of_want_in_a_file_is_ten_zero_or_minus_ten(degree: object) -> None:
    document = with_a_window_seat()
    document["wants"][0]["holders"][0]["degree"] = degree
    assert problems(document).startswith("/wants/0/holders/0/degree:")


def test_minus_ten_makes_a_want_a_must_not() -> None:
    document = with_a_window_seat()
    document["wants"] = [must("window-seat", "alex", never=["sam"])]
    assert load(document).wants == (Want("window-seat", "window-seat", ("alex",), ("sam",)),)


def test_a_person_holds_a_want_as_a_must_or_as_a_must_not() -> None:
    """Alex said that a window seat was a must, and then that it is a must-not."""
    document = with_a_window_seat()
    document["wants"] = [must("window-seat", "alex", never=["alex"])]
    (seat,) = load(document).wants
    assert (seat.musts, seat.must_nots) == ((), ("alex",))


def test_a_holder_states_a_degree_of_want() -> None:
    document = with_a_window_seat()
    del document["wants"][0]["holders"][0]["degree"]
    assert "'degree' is a required property" in problems(document)


def test_a_want_has_an_id_of_its_own() -> None:
    document = with_a_window_seat()
    document["wants"][0]["id"] = "flight"
    assert "/wants/0: the id flight is used more than once" in problems(document)


@pytest.mark.parametrize("kind", ["facts", "decisions"])
@pytest.mark.parametrize("taken", ["alex", "ohare", "flight", "window-seat"])
def test_a_later_record_cannot_take_an_id_when_the_file_has_a_want(kind: str, taken: str) -> None:
    document = with_a_window_seat()
    document[kind][0]["id"] = taken
    assert f"/{kind}/0: the id {taken} is used more than once" in problems(document)


def test_the_file_keeps_every_id_while_following_want_replacements() -> None:
    document = with_a_window_seat()
    document["wants"] += [
        {**must("aisle-seat", "alex"), "replaces": ["window-seat"]},
        must("near-the-front", "sam"),
    ]
    assert load(document).ids == {
        record["id"] for records in document.values() for record in records
    }


def test_a_satisfies_fact_names_an_option_and_a_want_of_the_file() -> None:
    document = with_a_window_seat()
    document["facts"][-1]["satisfies"]["want"] = "aisle-seat"
    assert (
        problems(document)
        == f"/facts/{len(document['facts']) - 1}: aisle-seat is not a WANT in this FILE"
    )
    document = with_a_window_seat()
    document["facts"][-1]["option"] = "ferry"
    assert "ferry is not an OPTION in this FILE" in problems(document)


@pytest.mark.parametrize("degree", [-1, 11, 2.5, "8", None, True])
def test_a_degree_of_satisfaction_is_a_whole_number_from_zero_to_ten(degree: object) -> None:
    document = with_a_window_seat()
    document["facts"][-1]["satisfies"]["degree"] = degree
    assert problems(document).startswith(f"/facts/{len(document['facts']) - 1}:")


@pytest.mark.parametrize("degree", [0, 1, 10, 8.0])
def test_every_whole_degree_of_satisfaction_from_zero_to_ten_is_read(degree: float) -> None:
    document = with_a_window_seat()
    document["facts"][-1]["satisfies"]["degree"] = degree
    stated = load(document).satisfies("flight", "window-seat")
    assert stated is not None
    assert (stated.degree, type(stated.degree)) == (int(degree), int)


def test_a_later_fact_of_how_much_an_option_satisfies_a_want_outranks_the_earlier() -> None:
    document = with_a_window_seat()
    again = satisfies("flight", "window-seat", 0)
    again["id"] = "flight-has-no-window-seat"
    document["facts"].append(again)
    first = document["facts"][-2]["id"]
    assert outranked(document) == [(first, "flight-has-no-window-seat")]
    stated = load(document).satisfies("flight", "window-seat")
    assert stated is not None
    assert stated.degree == 0
    document = with_a_window_seat()
    document["facts"].append(satisfies("blue-line", "window-seat", 0))
    assert load(document).satisfies("blue-line", "window-seat") is not None


def written_with(tmp_path: Path, degree: str, of: str) -> Path:
    """The story on disk, with one degree written exactly as given."""
    document = with_a_window_seat()
    if of == "want":
        document["wants"][0]["holders"][0]["degree"] = "DEGREE"
    else:
        document["facts"][-1]["satisfies"]["degree"] = "DEGREE"
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(document).replace('"DEGREE"', degree))
    return path


@pytest.mark.parametrize(
    "degree",
    ["9.9999999999999999", "10.000000000000000000001", "-9.9999999999999999", "1e1000"],
)
def test_a_degree_of_want_is_not_rounded_to_ten(tmp_path: Path, degree: str) -> None:
    with pytest.raises(FileError, match=r"/wants/0/holders/0/degree: .* is not one of"):
        read(written_with(tmp_path, degree, of="want"))


@pytest.mark.parametrize("degree", ["10", "10.0", "1e1", "100e-1"])
def test_ten_can_be_written_in_any_way_that_is_exactly_ten(tmp_path: Path, degree: str) -> None:
    assert read(written_with(tmp_path, degree, of="want")).wants[0].musts == ("alex",)


@pytest.mark.parametrize("degree", ["-10", "-10.0", "-1e1"])
def test_minus_ten_can_be_written_in_any_way_that_is_exactly_it(
    tmp_path: Path, degree: str
) -> None:
    assert read(written_with(tmp_path, degree, of="want")).wants[0].must_nots == ("alex",)


@pytest.mark.parametrize("degree", ["0", "0.0", "-0.0", "0e5", "-0", "0E-7"])
def test_zero_can_be_written_in_any_way_that_is_exactly_zero(tmp_path: Path, degree: str) -> None:
    (want,) = read(written_with(tmp_path, degree, of="want")).wants
    assert (want.musts, want.must_nots, want.indifferent) == ((), (), ("alex",))


@pytest.mark.parametrize("degree", ["1e-400", "-1e-400", "0.0000000000000000000001"])
def test_a_degree_of_want_is_not_rounded_to_zero(tmp_path: Path, degree: str) -> None:
    with pytest.raises(FileError, match=r"/wants/0/holders/0/degree: .* is not one of"):
        read(written_with(tmp_path, degree, of="want"))


@pytest.mark.parametrize(
    "degree",
    ["1.0000000000000001", "-1e-4000", "1e-999999999", "0.5", "1e400", "1e999999999", "11.0"],
)
def test_a_degree_of_satisfaction_is_not_rounded_to_a_whole_number(
    tmp_path: Path, degree: str
) -> None:
    with pytest.raises(FileError) as refused:
        read(written_with(tmp_path, degree, of="fact"))
    assert str(refused.value).startswith("/facts/")


@pytest.mark.parametrize(("degree", "whole"), [("8.0", 8), ("0.5e1", 5), ("0.0", 0), ("-0.0", 0)])
def test_a_whole_degree_of_satisfaction_can_be_written_with_a_fraction(
    tmp_path: Path, degree: str, whole: int
) -> None:
    stated = read(written_with(tmp_path, degree, of="fact")).satisfies("flight", "window-seat")
    assert stated is not None
    assert (stated.degree, type(stated.degree)) == (whole, int)


def test_a_number_too_large_to_read_is_refused(tmp_path: Path) -> None:
    path = written_with(tmp_path, "1e99999999999999999999", of="fact")
    with pytest.raises(FileError, match="is not a number the format can read"):
        read(path)


def test_a_number_that_is_not_whole_is_shown_as_written(tmp_path: Path) -> None:
    with pytest.raises(FileError) as refused:
        read(written_with(tmp_path, "1.0000000000000001", of="fact"))
    assert "1.0000000000000001 is not of type 'integer'" in str(refused.value)


@pytest.mark.parametrize(
    "degree",
    ["0e999999999999999999", "0e1000000000000000000", "-0.000e-1000000000000000000", "0E+5"],
)
def test_zero_is_zero_with_any_exponent(tmp_path: Path, degree: str) -> None:
    stated = read(written_with(tmp_path, degree, of="fact")).satisfies("flight", "window-seat")
    assert stated is not None
    assert (stated.degree, type(stated.degree)) == (0, int)


@pytest.mark.parametrize("degree", ["1e999999999999999999", "1e1000000000000000000", "0.1e-5"])
def test_a_number_that_is_not_zero_stays_refused_with_any_exponent(
    tmp_path: Path, degree: str
) -> None:
    with pytest.raises(FileError):
        read(written_with(tmp_path, degree, of="fact"))


@pytest.mark.parametrize("part", ["persons", "places", "options", "ways", "wants", "facts"])
@pytest.mark.parametrize("record", [1, "x", None, True, [], [{"complete": 1}]])
def test_a_record_that_is_no_object_is_refused_and_never_crashes(part: str, record: object) -> None:
    document = trip_with_nothing()
    document[part] = [record]
    assert problems(document).startswith(f"/{part}/0")


@pytest.mark.parametrize("whole", [1, "everything", None, [], {"note": 1}])
def test_a_complete_fact_of_the_wrong_shape_is_refused_and_never_crashes(whole: object) -> None:
    document = trip_with_nothing()
    document["facts"] = [{"id": "x", "complete": whole, "at": FOUND}]
    assert problems(document).startswith("/facts/0")


def test_the_format_finds_the_errors_that_json_schema_finds() -> None:
    """The reader's check against the schema passes over shapes whose fields cannot fit. It
    must find exactly what JSON Schema 2020-12 finds, in the same order: here for every
    example FILE with records changed in ways a writer gets wrong."""
    schema = json.loads(the_schema())
    plain = cast("_Checks", Draft202012Validator(schema))
    quick = _validator(schema, schema["$defs"])
    documents: list[dict[str, object]] = []
    for path in sorted((ROOT / "examples").rglob("*.json")):
        written = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(written, dict) and "persons" in written:
            documents.append(cast("dict[str, object]", written))
    names = sorted({name for each in documents for name in _field_names_in(each)})
    wrong: list[object] = [None, True, 0, -1, 1.5, "", "x", [], {}, {"id": "z"}]
    refused = 0
    for number, document in enumerate(documents):
        chance = random.Random(number)
        twin = copy.deepcopy(document)
        for _ in range(3):
            part = chance.choice(["options", "ways", "wants", "facts", "decisions"])
            records = cast("list[object]", twin.get(part) or [])
            record = chance.choice(records) if records else None
            if not isinstance(record, dict) or not record:
                continue
            fields = cast("dict[str, object]", record)
            how = chance.randrange(4)
            if how == 0:
                del fields[chance.choice(sorted(fields))]
            elif how == 1:
                fields[chance.choice(names)] = chance.choice(wrong)
            elif how == 2:
                fields[chance.choice(sorted(fields))] = chance.choice(wrong)
            else:
                fields[chance.choice(names)] = fields.pop(chance.choice(sorted(fields)))
        found = [(list(each.absolute_path), each.message) for each in quick.iter_errors(twin)]
        assert found == [
            (list(each.absolute_path), each.message) for each in plain.iter_errors(twin)
        ]
        refused += bool(found)
    assert len(documents) > 100 and refused > 100


class _Checks(Protocol):
    def iter_errors(self, instance: object) -> Iterable[ValidationError]: ...


def _field_names_in(value: object) -> set[str]:
    """Every name of a field anywhere in a JSON value."""
    if isinstance(value, dict):
        fields = cast("dict[str, object]", value)
        return set(fields).union(*(_field_names_in(inside) for inside in fields.values()))
    if isinstance(value, list):
        return set[str]().union(
            *(_field_names_in(inside) for inside in cast("list[object]", value))
        )
    return set()
