"""What the page shows of the WANTs of a FILE.

The view sends the WANTs with each report: for whom each is a must or a must-not, and each
OPTION that a FACT says SATISFIES it or does not. ``src/agloe/view/static/wants.js`` puts them
in words, says who takes part in each of those OPTIONs, and marks what the report names. It
has no page in it, so Node runs it here, through ``view_part.mjs``.

Nothing in it judges a TRIP. Whether an ITINERARY SATISFIES a WANT is for the COMPILER to say.
"""

import json
from typing import Any

from agloe.file import read
from tests.stories import EXAMPLES
from tests.test_view_calendar import drawn, in_words, parts, with_its_report

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)
SAYS = "The WANTs of the FILE, each with the OPTIONs that the FILE says SATISFY it or do not."
RED = " A red edge marks what the report names among what rules out every plan."
YELLOW = " A yellow edge marks what the report names in what the FILE does not say."
NOT_ALL = "Other OPTIONs may SATISFY it too: the FILE does not say that these are all."
ALL = "The FILE states every OPTION that SATISFIES it."

type Trip = dict[str, Any]
type Wants = dict[str, Any]


def all_wants(
    trips: list[Trip | None],
    reports: list[dict[str, Any] | None] | None = None,
    texts: list[str | None] | None = None,
) -> list[Wants]:
    """What the page shows of the WANTs of each TRIP, by the page's own code."""
    return parts("wants", trips, reports, texts)


def wants_of(name: str, words: bool = True) -> Wants:
    """What the page shows of the WANTs of an example, with the report on it."""
    sent, found, text = in_words(EXAMPLES / f"{name}.json")
    return all_wants([sent], [found], [text if words else None])[0]


def said(option: Wants) -> tuple[Any, ...]:
    """An OPTION under a WANT: its name, what the FILE says of it, who takes part, its step."""
    return (option["name"], option["says"], option["takes"], option["step"])


def test_a_want_says_for_whom_it_is_a_must_and_what_satisfies_it() -> None:
    """Alex must have deep-dish pizza. The plan has dinner at the pizzeria, then a blues show."""
    shown = wants_of("a-must/works")
    assert shown["says"] == SAYS
    assert (shown["clash"], shown["asked"]) == (False, False)
    (pizza,) = shown["wants"]
    assert (pizza["id"], pizza["name"]) == ("deep-dish", "deep-dish pizza")
    assert pizza["holds"] == "A must for Alex."
    assert pizza["ends"] is None
    assert pizza["whole"] == NOT_ALL
    assert pizza["records"] == ["deep-dish"]
    assert [said(option) for option in pizza["options"]] == [
        (
            "Dinner at the deep-dish place",
            "SATISFIES it, 9 out of 10",
            "In the plan: Alex takes part.",
            0,
        ),
        ("Dinner at the tavern", "does not SATISFY it", "Not in the plan.", None),
        ("Blues show", "does not SATISFY it", "In the plan: Alex takes part.", 2),
    ]
    # Each OPTION names the FACT that says so.
    assert [option["records"] for option in pizza["options"]] == [
        ["pizzeria-serves-it"],
        ["tavern-does-not-serve-it"],
        ["show-does-not-serve-it"],
    ]
    # A report on a plan that works marks nothing.
    for each in [pizza, *pizza["options"]]:
        assert (each["clash"], each["finds"], each["cases"], each["asks"]) == ([], None, [], [])


def test_a_want_says_for_whom_it_is_a_must_not() -> None:
    """Alex must have a view from high up, and Jo must not. Only Alex goes up the tower."""
    (view,) = wants_of("a-must-not/works")["wants"]
    assert view["holds"] == "A must for Alex. A must-not for Jo."
    assert [said(option) for option in view["options"]] == [
        ("Skydeck visit", "SATISFIES it, 9 out of 10", "In the plan: Alex takes part.", 0),
        ("Lunch in the park", "does not SATISFY it", "In the plan: Alex, Sam and Jo take part.", 2),
    ]


def test_a_want_about_where_the_trip_ends_says_so() -> None:
    (ending,) = wants_of("ending-in-denver/works")["wants"]
    assert ending["name"] == "ending the trip in Denver"
    # It says what the WANT asks of its holders: another WANT can ask others to end elsewhere.
    assert ending["holds"] == "Alex and Sam must end the TRIP at Denver."
    assert ending["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert (ending["whole"], ending["options"]) == (None, [])
    # Only a PERSON who holds the WANT must end the TRIP there.
    sent = drawn(EXAMPLES / "ending-in-denver" / "works.json")
    sent["wants"][0].update(musts=["alex"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == "Alex must end the TRIP at Denver."
    # A PERSON for whom it is a like would rather end the TRIP there.
    sent["wants"][0].update(likes=["sam"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == (
        "Alex must end the TRIP at Denver. Sam would rather end the TRIP at Denver."
    )
    sent["wants"][0].update(musts=[], likes=["alex", "sam"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == "Alex and Sam would rather end the TRIP at Denver."


def test_a_want_to_share_says_with_whom() -> None:
    (pair,) = wants_of("rooms-to-share/alex-and-jo-share")["wants"]
    assert pair["holds"] == "Alex and Jo must share a place with each other."
    assert pair["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert (pair["whole"], pair["options"]) == (None, [])
    (apart,) = wants_of("rooms-to-share/jo-sleeps-apart-from-alex")["wants"]
    assert apart["holds"] == "Jo must not share a place with Alex."
    sent = drawn(EXAMPLES / "rooms-to-share" / "alex-and-jo-share.json")
    assert sent["wants"][0]["shares_with"] == ["alex", "jo"]
    # Jo holds it alone, so Jo shares with Alex, and nobody with themselves.
    sent["wants"][0].update(musts=["jo"], indifferent=["sam"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == "Jo must share a place with Alex. Sam does not mind."
    sent["wants"][0].update(musts=["alex", "jo"], shares_with=["alex", "sam", "jo"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == (
        "Alex and Jo must share a place with each other and with Sam. Sam does not mind."
    )
    sent["wants"][0].update(musts=[], indifferent=["alex", "sam", "jo"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == (
        "To share a place with Alex, Sam and Jo: Alex, Sam and Jo do not mind."
    )
    # A PERSON who likes it would rather share, and one who dislikes it would rather not.
    sent["wants"][0].update(
        shares_with=["alex", "jo"], likes=["alex"], dislikes=["jo"], indifferent=[]
    )
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == (
        "Alex would rather share a place with Jo. Jo would rather not share a place with Alex."
    )
    sent["wants"][0].update(likes=["alex", "jo"], dislikes=[], shares_with=["alex", "jo", "sam"])
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"] == (
        "Alex and Jo would rather share a place with each other and with Sam."
    )


def test_a_want_to_spend_less_says_on_what_and_how_much() -> None:
    """Sam would rather spend little on the flight home: 280 dollars is fine, 400 too much."""
    _, cheap = wants_of("a-cheap-flight/two-fares")["wants"]
    assert cheap["holds"] == (
        "Sam would rather spend less on the OPTIONs that might SATISFY to fly home, where"
        " 280.00 USD is fine and 400.00 USD is too much."
    )
    assert cheap["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert (cheap["whole"], cheap["options"]) == (None, [])
    sent = drawn(EXAMPLES / "a-cheap-flight" / "two-fares.json")
    assert sent["wants"][1]["spends"] == {
        "currency": "USD",
        "on": "fly-home",
        "fine": {"amount": "280.00", "currency": "USD"},
        "too_much": {"amount": "400.00", "currency": "USD"},
    }
    # On the whole TRIP, and with nobody who would rather spend less.
    sent["wants"][1]["spends"]["on"] = None
    sent["wants"][1].update(likes=[], indifferent=["sam"])
    (shown,) = all_wants([sent])
    assert shown["wants"][1]["holds"] == (
        "To spend less on the TRIP, where 280.00 USD is fine and 400.00 USD is too much:"
        " Sam does not mind."
    )
    # Sam has said only that less is better.
    _, cheaper = wants_of("a-cheap-flight/cheaper-is-better")["wants"]
    assert cheaper["holds"] == (
        "Sam would rather spend less on the OPTIONs that might SATISFY to fly home."
    )
    sent = drawn(EXAMPLES / "a-cheap-flight" / "cheaper-is-better.json")
    assert sent["wants"][1]["spends"] == {
        "currency": "USD",
        "on": "fly-home",
        "fine": None,
        "too_much": None,
    }


def test_a_want_that_counts_says_what_it_counts_and_how_many() -> None:
    """Sam would rather see more galleries: one is too few, and three are fine."""
    _, _, many = wants_of("a-gallery-hop/the-more-the-better")["wants"]
    assert many["holds"] == (
        "Sam would rather take part in more OPTIONs that SATISFY seeing art, where 1 is too few"
        " and 3 are fine."
    )
    assert many["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert (many["whole"], many["options"]) == (None, [])
    sent = drawn(EXAMPLES / "a-gallery-hop" / "the-more-the-better.json")
    assert (sent["wants"][2]["more"], sent["wants"][2]["fewer"]) == (
        {"of": "art", "fine": 3, "too_few": 1, "each_day": None},
        None,
    )
    # Fewer of them, and with nobody who would rather have it.
    sent["wants"][2].update(
        more=None, fewer={"of": "art", "fine": 1, "too_many": 2}, likes=[], indifferent=["sam"]
    )
    (shown,) = all_wants([sent])
    assert shown["wants"][2]["holds"] == (
        "To take part in fewer OPTIONs that SATISFY seeing art, where 1 is fine and 2 are too"
        " many: Sam does not mind."
    )
    # Sam has said only that more are better.
    _, _, unsaid = wants_of("a-gallery-hop/no-count-said")["wants"]
    assert unsaid["holds"] == "Sam would rather take part in more OPTIONs that SATISFY seeing art."
    sent = drawn(EXAMPLES / "a-gallery-hop" / "no-count-said.json")
    assert sent["wants"][2]["more"] == {
        "of": "art",
        "fine": None,
        "too_few": None,
        "each_day": None,
    }


def test_a_want_for_less_time_says_what_it_adds_up_and_how_much() -> None:
    """Alex would rather drive less: three hours of driving is fine, and eight too much."""
    less = wants_of("a-drive-to-the-coast/less-driving")["wants"][4]
    assert less["holds"] == (
        "Alex would rather spend less time in OPTIONs that SATISFY driving, where 3 h is fine"
        " and 8 h is too much."
    )
    assert less["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    sent = drawn(EXAMPLES / "a-drive-to-the-coast" / "less-driving.json")
    assert (sent["wants"][4]["fewer"], sent["wants"][4]["less_time"]) == (
        None,
        {"of": "driving", "fine": 3 * 3600, "too_much": 8 * 3600, "each_day": None},
    )
    # With nobody who would rather have it.
    sent["wants"][4].update(likes=[], indifferent=["alex"])
    (shown,) = all_wants([sent])
    assert shown["wants"][4]["holds"] == (
        "To spend less time in OPTIONs that SATISFY driving, where 3 h is fine and 8 h is too"
        " much: Alex does not mind."
    )
    # Alex has said only that less is better.
    unsaid = wants_of("a-drive-to-the-coast/less-is-better")["wants"][4]
    assert unsaid["holds"] == "Alex would rather spend less time in OPTIONs that SATISFY driving."


def test_a_want_for_more_time_says_what_it_adds_up_and_how_much() -> None:
    """Kai would rather soak longer: one hour is too little, and three hours fine."""
    more = wants_of("a-long-soak/three-hours-is-fine")["wants"][1]
    assert more["holds"] == (
        "Kai would rather spend more time in OPTIONs that SATISFY time in the onsen, where 1 h is"
        " too little and 3 h is fine."
    )
    sent = drawn(EXAMPLES / "a-long-soak" / "three-hours-is-fine.json")
    assert (sent["wants"][1]["more"], sent["wants"][1]["more_time"]) == (
        None,
        {"of": "onsen", "fine": 3 * 3600, "too_little": 3600, "each_day": None},
    )
    # Kai has said only that more is better.
    unsaid = wants_of("a-long-soak/more-is-better")["wants"][1]
    assert (
        unsaid["holds"]
        == "Kai would rather spend more time in OPTIONs that SATISFY time in the onsen."
    )


def test_a_preference_about_the_time_of_day_says_which_way_and_its_times() -> None:
    """Alex would rather have dinner later: 7:30 pm is fine and 6:00 pm too early. Sam would
    rather have it earlier: 6:00 pm is fine and 7:30 pm too late."""
    _, late, early = wants_of("a-table-for-two/they-pull-apart")["wants"]
    assert late["holds"] == (
        "Alex would rather take part in OPTIONs that SATISFY a restaurant dinner starting later,"
        " where 6:00 pm is too early and 7:30 pm is fine, by the clocks of America/Chicago."
    )
    assert early["holds"] == (
        "Sam would rather take part in OPTIONs that SATISFY a restaurant dinner starting"
        " earlier, where 6:00 pm is fine and 7:30 pm is too late, by the clocks of"
        " America/Chicago."
    )
    assert late["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    sent = drawn(EXAMPLES / "a-table-for-two" / "they-pull-apart.json")
    assert (sent["wants"][1]["later"], sent["wants"][1]["earlier"]) == (
        {"of": "dinner", "time_zone": "America/Chicago", "fine": "19:30", "too_little": "18:00"},
        None,
    )
    assert sent["wants"][2]["earlier"] == {
        "of": "dinner",
        "time_zone": "America/Chicago",
        "fine": "18:00",
        "too_much": "19:30",
    }
    # With nobody who would rather have it.
    sent["wants"][1].update(likes=[], indifferent=["alex"])
    (shown,) = all_wants([sent])
    assert shown["wants"][1]["holds"] == (
        "To take part in OPTIONs that SATISFY a restaurant dinner starting later, where 6:00 pm"
        " is too early and 7:30 pm is fine, by the clocks of America/Chicago: Alex does not mind."
    )
    # Alex has said only that later is better.
    unsaid = wants_of("a-table-for-two/later-is-better")["wants"][1]
    assert unsaid["holds"] == (
        "Alex would rather take part in OPTIONs that SATISFY a restaurant dinner starting later,"
        " by the clocks of America/Chicago."
    )


def test_a_preference_about_when_an_option_is_over_says_its_times() -> None:
    """Sam would rather dinner were over early: by 8:30 pm is fine, and 9:30 pm too late."""
    over = wants_of("a-table-for-two/over-by-half-past-eight")["wants"][2]
    assert over["holds"] == (
        "Sam would rather take part in OPTIONs that SATISFY a restaurant dinner over earlier,"
        " where 8:30 pm is fine and 9:30 pm is too late, by the clocks of America/Chicago."
    )
    sent = drawn(EXAMPLES / "a-table-for-two" / "over-by-half-past-eight.json")
    assert (sent["wants"][2]["earlier"], sent["wants"][2]["over_earlier"]) == (
        None,
        {"of": "dinner", "time_zone": "America/Chicago", "fine": "20:30", "too_much": "21:30"},
    )
    # Sam has said only that over earlier is better.
    unsaid = wants_of("a-table-for-two/over-earlier")["wants"][1]
    assert unsaid["holds"] == (
        "Sam would rather take part in OPTIONs that SATISFY a restaurant dinner over earlier,"
        " by the clocks of America/Chicago."
    )


def test_a_preference_that_an_option_is_over_later_says_its_times() -> None:
    """Kai would rather the day at the beach were over late: 6:30 pm is fine, and 5:00 pm too
    early."""
    over = wants_of("a-late-day-at-the-beach/six-thirty-is-fine")["wants"][1]
    assert over["holds"] == (
        "Kai would rather take part in OPTIONs that SATISFY time at the beach over later, where"
        " 5:00 pm is too early and 6:30 pm is fine, by the clocks of America/Chicago."
    )
    sent = drawn(EXAMPLES / "a-late-day-at-the-beach" / "six-thirty-is-fine.json")
    assert (sent["wants"][1]["later"], sent["wants"][1]["over_later"]) == (
        None,
        {"of": "beach", "time_zone": "America/Chicago", "fine": "18:30", "too_little": "17:00"},
    )
    # Kai has said only that over later is better.
    unsaid = wants_of("a-late-day-at-the-beach/later-is-better")["wants"][1]
    assert unsaid["holds"] == (
        "Kai would rather take part in OPTIONs that SATISFY time at the beach over later, by the"
        " clocks of America/Chicago."
    )


def test_a_preference_for_a_time_give_or_take_says_its_time_and_leeway() -> None:
    """Alex would rather have dinner at 7:30 pm, give or take an hour."""
    near = wants_of("a-table-for-two/give-or-take")["wants"][1]
    assert near["holds"] == (
        "Alex would rather take part in OPTIONs that SATISFY a restaurant dinner starting near"
        " 7:30 pm, give or take 1 h, by the clocks of America/Chicago."
    )
    sent = drawn(EXAMPLES / "a-table-for-two" / "give-or-take.json")
    assert (sent["wants"][1]["near"], sent["wants"][1]["later"]) == (
        {"of": "dinner", "time_zone": "America/Chicago", "best": "19:30", "give_or_take": 3600},
        None,
    )
    # Alex has named only the best time.
    about = wants_of("a-table-for-two/about-seven")["wants"][1]
    assert about["holds"] == (
        "Alex would rather take part in OPTIONs that SATISFY a restaurant dinner starting near"
        " 7:00 pm, by the clocks of America/Chicago."
    )


def test_a_count_give_or_take_says_its_count_and_leeway() -> None:
    """Sam would rather see two galleries, give or take one."""
    near = wants_of("a-gallery-hop/two-give-or-take-one")["wants"][2]
    assert near["holds"] == (
        "Sam would rather take part in about 2 OPTIONs that SATISFY seeing art, give or take 1."
    )
    sent = drawn(EXAMPLES / "a-gallery-hop" / "two-give-or-take-one.json")
    assert (sent["wants"][2]["near_count"], sent["wants"][2]["more"]) == (
        {"of": "art", "best": 2, "give_or_take": 1},
        None,
    )
    # Sam has named only the best count.
    about = wants_of("a-gallery-hop/about-two")["wants"][2]
    assert (
        about["holds"] == "Sam would rather take part in about 2 OPTIONs that SATISFY seeing art."
    )


def test_a_want_for_each_day_says_its_stretch_of_each_day() -> None:
    """Jo would like a bed each night: a stay that starts from 3:00 pm until 6:00 am counts."""
    bed = wants_of("a-bed-each-night/three-nights")["wants"][0]
    assert bed["holds"] == (
        "For each day: an OPTION counts on the day whose stretch, from 15:00 until 06:00 the"
        " next day by the clocks of America/Chicago, holds every start it can take."
        " A like for Jo."
    )
    assert bed["ends"] is None
    sent = drawn(EXAMPLES / "a-bed-each-night" / "three-nights.json")
    assert sent["wants"][0]["each_day"] == {
        "from": "15:00",
        "until": "06:00",
        "time_zone": "America/Chicago",
        "first_day": None,
        "last_day": None,
    }
    # A stretch that ends later on the clock than it starts ends on the same day.
    sent["wants"][0]["each_day"].update({"from": "17:00", "until": "22:00"})
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"].startswith(
        "For each day: an OPTION counts on the day whose stretch, from 17:00 until 22:00 by"
    )


def test_a_want_for_each_day_says_the_days_that_it_names() -> None:
    """Jo would like a bed in the city on Friday and Saturday night."""
    bed = wants_of("a-bed-each-night/the-first-two-nights")["wants"][0]
    assert bed["holds"].startswith(
        "For each day from Friday 14 May 2027 up to Saturday 15 May 2027: an OPTION counts on"
    )
    sent = drawn(EXAMPLES / "a-bed-each-night" / "the-first-two-nights.json")
    assert (
        sent["wants"][0]["each_day"]["first_day"],
        sent["wants"][0]["each_day"]["last_day"],
    ) == (
        "2027-05-14",
        "2027-05-15",
    )
    # A WANT can name its first day alone.
    sent["wants"][0]["each_day"]["last_day"] = None
    (shown,) = all_wants([sent])
    assert shown["wants"][0]["holds"].startswith("For each day from Friday 14 May 2027: an")


def test_a_want_about_the_time_of_day_says_what_it_rules_out() -> None:
    """Alex will not have dinner before 7 pm, by the clocks of Chicago."""
    late = wants_of("dinner-not-before-seven/works")["wants"][1]
    assert late["holds"] == (
        "Alex must take part in no OPTION that SATISFIES a restaurant dinner and starts before"
        " 7:00 pm, by the clocks of America/Chicago."
    )
    assert late["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert late["whole"] is None
    sent = drawn(EXAMPLES / "dinner-not-before-seven" / "works.json")
    assert sent["wants"][1]["starts"] == {
        "of": "dinner",
        "time_zone": "America/Chicago",
        "not_before": "19:00",
        "not_after": None,
        "first_day": None,
        "last_day": None,
    }
    saturday, sunday = "2027-05-15", "2027-05-16"
    cases = [
        ((None, "21:00", None, None), "starts after 9:00 pm"),
        (("19:00", "21:00", None, None), "starts before 7:00 pm or after 9:00 pm"),
        # Times that run past midnight.
        (("22:00", "02:00", None, None), "starts after 2:00 am and before 10:00 pm"),
        # Dates, with times or alone.
        (
            ("19:00", None, saturday, saturday),
            "starts before 7:00 pm, or on another date than Saturday 15 May 2027",
        ),
        (
            (None, None, saturday, sunday),
            "starts on a date before Saturday 15 May 2027 or after Sunday 16 May 2027",
        ),
        ((None, None, saturday, None), "starts on a date before Saturday 15 May 2027"),
        ((None, None, None, sunday), "starts on a date after Sunday 16 May 2027"),
    ]
    for (earliest, latest, first, last), words in cases:
        sent["wants"][1]["starts"].update(
            {"not_before": earliest, "not_after": latest, "first_day": first, "last_day": last}
        )
        (shown,) = all_wants([sent])
        assert f"a restaurant dinner and {words}, by the clocks" in shown["wants"][1]["holds"]


def test_a_want_about_when_an_option_is_over_says_what_it_rules_out() -> None:
    """Sam wants the show over by 10:30 pm, by the clocks of Chicago."""
    early = wants_of("the-show-over-by-half-past-ten/works")["wants"][1]
    assert early["holds"] == (
        "Sam must take part in no OPTION that SATISFIES an improv show and runs past 10:30 pm,"
        " by the clocks of America/Chicago."
    )
    assert early["ends"] == "It is about the whole ITINERARY: no OPTION delivers it."
    assert early["whole"] is None
    sent = drawn(EXAMPLES / "the-show-over-by-half-past-ten" / "works.json")
    assert sent["wants"][1]["starts"] is None
    assert sent["wants"][1]["ends"] == {
        "of": "show",
        "time_zone": "America/Chicago",
        "not_before": None,
        "not_after": "22:30",
        "first_day": None,
        "last_day": None,
    }
    # With a date, the time is on that date, or the WANT asks for the end of it, or for the
    # date to begin.
    cases = [
        ((None, "22:30", None, "2027-05-16"), "runs past 10:30 pm on Sunday 16 May 2027"),
        ((None, None, None, "2027-05-16"), "runs past the end of Sunday 16 May 2027"),
        (("07:00", None, None, None), "is over before 7:00 am"),
        ((None, None, "2027-05-16", None), "is over before Sunday 16 May 2027 begins"),
        (
            ("07:00", "09:00", None, None),
            "runs past 9:00 am or is over before 7:00 am",
        ),
        (("07:00", None, "2027-05-16", None), "is over before 7:00 am on Sunday 16 May 2027"),
    ]
    for (earliest, latest, first, last), words in cases:
        sent["wants"][1]["ends"].update(
            {"not_before": earliest, "not_after": latest, "first_day": first, "last_day": last}
        )
        (shown,) = all_wants([sent])
        assert f"an improv show and {words}, by the clocks" in shown["wants"][1]["holds"]


def test_a_want_says_whether_its_options_are_all_that_satisfy_it() -> None:
    """What stands under the OPTIONs of a WANT never says more than the FILE does."""
    sent = drawn(EXAMPLES / "a-must-not" / "works.json")
    skydeck, lunch = sent["wants"][0]["options"]
    assert (skydeck["degree"], lunch["degree"]) == (9, 0)
    cases: list[tuple[list[dict[str, Any]], str | None, str]] = [
        # An OPTION SATISFIES it: there may be others, unless the FILE states every one.
        ([skydeck, lunch], None, NOT_ALL),
        ([skydeck, lunch], "every-view", ALL),
        # The FILE names only an OPTION that does not SATISFY it.
        ([lunch], None, "The FILE leaves open whether another OPTION SATISFIES this WANT."),
        (
            [lunch],
            "every-view",
            "The FILE states every OPTION that SATISFIES it, and it names none.",
        ),
        # The FILE says nothing of any OPTION and this WANT.
        ([], None, "The FILE says of no OPTION whether it SATISFIES this WANT."),
        ([], "every-view", "The FILE states every OPTION that SATISFIES it, and it names none."),
    ]
    trips: list[Trip | None] = []
    for options, complete, _ in cases:
        other = json.loads(json.dumps(sent))
        other["wants"][0].update(options=options, complete=complete)
        trips.append(other)
    for (_, _, expected), shown in zip(cases, all_wants(trips), strict=True):
        assert shown["wants"][0]["whole"] == expected


def test_each_person_whom_a_lock_names_is_named_so() -> None:
    """Several LOCKs can name the PERSONs of one OPTION: the words fit one LOCK and several."""
    (view,) = wants_of("a-must-not/cannot-work")["wants"]
    assert view["options"][0]["takes"] == "Alex, Sam and Jo are each named by a LOCK."
    (pizza,) = wants_of("a-must/depends-on-the-menu")["wants"]
    assert [option["takes"] for option in pizza["options"]] == [
        "No LOCK names it.",
        "Alex is named by a LOCK.",
    ]


def test_the_wants_mark_what_the_report_names_as_ruling_out_every_plan() -> None:
    """Alex must have deep-dish pizza, and a LOCK names the blues show at the pizzeria's time."""
    shown = wants_of("a-must/cannot-work")
    assert shown["says"] == SAYS + RED
    assert shown["clash"] is True
    (pizza,) = shown["wants"]
    # The WANT's records are itself, and the FACT that the FILE states every OPTION for it.
    assert pizza["whole"] == ALL
    assert pizza["records"] == ["deep-dish", "every-deep-dish-place"]
    assert pizza["clash"] == ["deep-dish", "every-deep-dish-place"]
    assert pizza["finds"] == (
        "The report names deep-dish and every-deep-dish-place among what rules out every plan."
    )
    # The report shows no ITINERARY, so each OPTION says whom a LOCK names for it.
    assert [said(option) for option in pizza["options"]] == [
        ("Dinner at the deep-dish place", "SATISFIES it, 9 out of 10", "No LOCK names it.", None)
    ]
    assert pizza["options"][0]["clash"] == []
    # A FACT that an OPTION SATISFIES the WANT is marked where the report names it.
    (view,) = wants_of("a-must-not/cannot-work")["wants"]
    assert view["clash"] == ["view"]
    skydeck, lunch = view["options"]
    assert lunch["clash"] == []
    assert said(skydeck) == (
        "Skydeck visit",
        "SATISFIES it, 9 out of 10",
        "Alex, Sam and Jo are each named by a LOCK.",
        0,
    )
    assert skydeck["clash"] == ["skydeck-is-high-up"]
    assert skydeck["finds"] == (
        "The report names skydeck-is-high-up among what rules out every plan."
    )


def test_the_wants_mark_what_the_report_says_the_file_does_not_say() -> None:
    """The trip works if dinner at the tavern SATISFIES deep-dish pizza. The FILE does not say."""
    shown = wants_of("a-must/depends-on-the-menu")
    assert shown["says"] == SAYS + YELLOW
    assert shown["asked"] is True
    (pizza,) = shown["wants"]
    assert pizza["cases"] == [0]
    assert pizza["asks"] == ["The trip works if Dinner at the tavern SATISFIES deep-dish pizza."]
    # The FILE has no FACT about the tavern and this WANT, so the tavern is not under it.
    assert [option["name"] for option in pizza["options"]] == [
        "Dinner at the deep-dish place",
        "Blues show",
    ]
    assert all(option["cases"] == [] for option in pizza["options"])
    # A case can name the WANT alone: another OPTION that SATISFIES it is found.
    (pizza,) = wants_of("a-must/depends-on-another-place")["wants"]
    assert pizza["cases"] == [0]
    assert pizza["asks"] == [
        "The trip works if another OPTION that SATISFIES deep-dish pizza is found for Alex."
    ]
    # Without the report in words, the mark says that the report names the WANT.
    (pizza,) = wants_of("a-must/depends-on-another-place", words=False)["wants"]
    assert pizza["asks"] == ["The report names this WANT in what the FILE does not say."]


def test_an_option_under_a_want_is_marked_where_a_case_names_both() -> None:
    """A case that needs a FACT about an OPTION and a WANT marks that OPTION under that WANT."""
    sent, found = with_its_report(EXAMPLES / "a-must-not" / "works.json")
    (need,) = [
        {"what": "does not satisfy", "option": "lunch", "want": "view", "at_most": None},
    ]
    report = {"answer": "UNDETERMINED", "missing": [[need], [{"what": "has", "person": "jo"}]]}
    (shown,) = all_wants([sent], [report])
    (view,) = shown["wants"]
    assert view["cases"] == [0]
    assert [option["cases"] for option in view["options"]] == [[], [0]]
    assert found["answer"] == "FEASIBLE"


def test_only_what_a_report_names_is_marked() -> None:
    sent = drawn(EXAMPLES / "a-must" / "cannot-work.json")
    _, found = with_its_report(EXAMPLES / "a-must" / "cannot-work.json")
    odd: list[Any] = [
        None,
        {},
        # Another answer, and what is no list of ids or of cases.
        {**found, "answer": "FEASIBLE"},
        {**found, "conflict": "deep-dish"},
        {"answer": "INFEASIBLE", "conflict": [7, None, ["deep-dish"]]},
        {"answer": "UNDETERMINED", "missing": [[]]},
        {"answer": "UNDETERMINED", "missing": [["deep-dish"]]},
        {"answer": "UNDETERMINED", "missing": [[{"want": 7}]]},
    ]
    for shown in all_wants([sent] * len(odd), odd):
        assert shown["says"] == SAYS
        assert (shown["clash"], shown["asked"]) == (False, False)
        (pizza,) = shown["wants"]
        assert (pizza["clash"], pizza["cases"]) == ([], [])


def test_a_file_with_no_want_shows_none() -> None:
    (shown,) = all_wants([drawn(EXAMPLES / "flight-home" / "works.json")])
    assert shown == {"says": "", "clash": False, "asked": False, "wants": []}
    # Nor does a TRIP of which the view could make nothing.
    (shown,) = all_wants([None])
    assert shown == {"says": "", "clash": False, "asked": False, "wants": []}


def test_every_example_shows_its_wants() -> None:
    """Each WANT of each FILE is shown once, with each OPTION that the FILE says something of."""
    asked = [in_words(path) for path in FILES]
    shown = all_wants(
        [sent for sent, _, _ in asked],
        [found for _, found, _ in asked],
        [words for _, _, words in asked],
    )
    with_wants = 0
    for path, (sent, _, _), each in zip(FILES, asked, shown, strict=True):
        file = read(path)
        name = f"{path.parent.name}/{path.stem}"
        assert [want["id"] for want in each["wants"]] == [want.id for want in file.wants], name
        with_wants += bool(file.wants)
        for want in each["wants"]:
            stated = [
                option.id
                for option in file.options
                if file.satisfies(option.id, want["id"]) is not None
            ]
            assert [option["option"] for option in want["options"]] == stated, name
            for option in want["options"]:
                # The step that the page ties an OPTION to is that OPTION's step.
                if option["step"] is not None:
                    assert sent["steps"][option["step"]]["option"] == option["option"], name
                fact = file.satisfies(option["option"], want["id"])
                assert fact is not None
                assert option["says"].startswith("SATISFIES") is (fact.degree > 0), name
    assert with_wants == 100
