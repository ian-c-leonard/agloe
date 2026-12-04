"""The ways left that a FILE states, and whether it says that those are all, as "Ways left" in
the rules says."""

from agloe import compiler, report
from agloe.file import File, load, read
from agloe.measures import RightsLeft, WaysLeft, WaysToTravel, WaysToWant, out_of_reach, ways_left
from tests.stories import (
    EXAMPLES,
    booking,
    complete,
    every_right,
    moves,
    must,
    needs_no_right,
    needs_right,
    offer,
    satisfies,
    stays,
    trip_document,
    way_between,
)


def a_day_by_the_sea() -> File:
    """Alex likes the sea. The boat tour at the harbor gives it at 8, the sunset cruise at 10,
    and nobody has said whether the museum by the hotel does. The early bus does not.

    The early bus and the late bus go from the hotel to the harbor, and Alex can walk either
    way. The FILE lists everything that goes from the hotel to the harbor, all day. Each bus
    and the cruise need a right. The early bus has 3 places on offer, and a BOOKING covers
    Alex for it. Nobody can still get a right to the late bus or the cruise: the FILE states
    every right to them, and no OFFER or BOOKING has one.
    """
    options = [
        stays("museum", "hotel"),
        moves("early-bus", "hotel", "harbor"),
        moves("late-bus", "hotel", "harbor"),
        stays("boat-tour", "harbor"),
        stays("sunset-cruise", "harbor"),
    ]
    facts = [
        satisfies("early-bus", "sea", 0),
        satisfies("boat-tour", "sea", 8),
        satisfies("sunset-cruise", "sea"),
        needs_no_right("museum"),
        needs_no_right("boat-tour"),
        needs_right("early-bus"),
        offer("early-bus", 3),
        booking("early-bus", "alex"),
        needs_right("late-bus"),
        every_right("late-bus"),
        needs_right("sunset-cruise"),
        every_right("sunset-cruise"),
        complete("hotel", "harbor"),
    ]
    document = trip_document(
        ["alex"],
        ["hotel", "harbor"],
        options,
        facts,
        [],
        ways=[way_between("walk", "hotel", "harbor")],
        wants=[must("sea", likes=("alex",))],
        rights=True,
    )
    return load(document)


def test_an_option_that_nobody_can_get_a_right_to_is_no_way_left() -> None:
    file = a_day_by_the_sea()
    assert [option.id for option in file.options if out_of_reach(file, option.id)] == [
        "late-bus",
        "sunset-cruise",
    ]
    assert ways_left(file) == WaysLeft(
        wants=(WaysToWant("sea", ("boat-tour",), ("museum",), None),),
        travel=(
            WaysToTravel("hotel", "harbor", ("early-bus",), ("walk",), ("ways-hotel-harbor",)),
            WaysToTravel("harbor", "hotel", (), ("walk",), ()),
        ),
        rights=(
            RightsLeft("early-bus", 3, ("alex",), None),
            RightsLeft("late-bus", 0, (), "every-right-to-late-bus"),
            RightsLeft("sunset-cruise", 0, (), "every-right-to-sunset-cruise"),
        ),
    )


def test_every_report_gives_the_ways_left_in_words_and_as_json() -> None:
    file = a_day_by_the_sea()
    checked = compiler.check(file)
    text = report.as_text(file, checked)
    assert (
        "\nWays left to deliver each WANT that somebody must have or likes:\n"
        "  sea: boat-tour; perhaps museum, which nobody has said about."
        " Nobody has said that these are all.\n"
        "\nWays left to travel straight from one PLACE to another:\n"
        "  From hotel to harbor: early-bus and the WAY walk. The FILE says that these are all,"
        " for the starting times that ways-hotel-harbor covers.\n"
        "  From harbor to hotel: the WAY walk. Nobody has said that these are all.\n"
        "\nRights left to each OPTION that needs one:\n"
        "  early-bus: 3 places on offer, and a BOOKING for alex."
        " Nobody has said that there is no other right.\n"
        "  late-bus: 0 places on offer. The FILE says that there is no other right"
        " (every-right-to-late-bus).\n"
        "  sunset-cruise: 0 places on offer. The FILE says that there is no other right"
        " (every-right-to-sunset-cruise).\n"
    ) in text
    assert report.as_json(file, checked)["ways_left"] == {
        "wants": [{"want": "sea", "options": ["boat-tour"], "might": ["museum"], "complete": None}],
        "travel": [
            {
                "origin": "hotel",
                "destination": "harbor",
                "options": ["early-bus"],
                "ways": ["walk"],
                "complete": ["ways-hotel-harbor"],
            },
            {
                "origin": "harbor",
                "destination": "hotel",
                "options": [],
                "ways": ["walk"],
                "complete": [],
            },
        ],
        "rights": [
            {"option": "early-bus", "places": 3, "booked": ["alex"], "complete": None},
            {
                "option": "late-bus",
                "places": 0,
                "booked": [],
                "complete": "every-right-to-late-bus",
            },
            {
                "option": "sunset-cruise",
                "places": 0,
                "booked": [],
                "complete": "every-right-to-sunset-cruise",
            },
        ],
    }


def test_a_want_lists_what_might_deliver_it_until_the_file_says_these_are_all() -> None:
    """Nobody has said whether the late show is blues. The FILE states every OPTION that has
    deep-dish pizza, and every one with a view."""
    file = read(EXAMPLES / "an-evening-out" / "a-late-show.json")
    assert ways_left(file).wants == (
        WaysToWant("blues", ("rooftop-band", "blues-bar"), ("late-show",), None),
        WaysToWant("deep-dish", ("dinner-pizzeria",), (), "every-deep-dish"),
        WaysToWant("view", ("rooftop-band",), (), "every-view"),
    )
    text = report.as_text(file, compiler.check(file))
    assert (
        "  live blues: Rooftop band and Show at the blues bar; perhaps Late show at the jazz"
        " club, which nobody has said about. Nobody has said that these are all.\n"
    ) in text


def test_a_want_for_each_day_lists_the_options_that_count_on_its_days() -> None:
    """Nobody has said whether the night boat has beds. It counts on Saturday night."""
    file = read(EXAMPLES / "a-bed-each-night" / "three-nights.json")
    assert ways_left(file).wants == (
        WaysToWant("bed", ("inn-friday", "cottage-sunday"), ("night-boat",), None),
    )
