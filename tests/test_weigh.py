"""What a PIN rules out, and what hangs on the ways, as the section of that name in the rules
says: by trying every plan, and with the solver, which find the same."""

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from agloe import compiler, optimizer, optimizer_report, reference
from agloe.cli import main
from agloe.file import Lock, Variant, read
from agloe.measures import Pinned, Unavailable, Weighed
from tests.stories import EXAMPLES

FILES = sorted(
    path for path in EXAMPLES.rglob("*.json") if not path.name.endswith(".expected.json")
)
BLUES_FIRST = EXAMPLES / "an-evening-out" / "blues-first.json"
DENVER = EXAMPLES / "ending-in-denver" / "works.json"
BEST = Fraction(18611111, 250000)  # 74.4, to the millionth


def pinned(option: str, person: str, out: dict[str, tuple[str, ...]], best: Fraction) -> Pinned:
    """What ``weigh`` finds for the PIN that has this PERSON in this OPTION."""
    pin = Lock(f"weigh:{option}:{person}", option, (person,))
    variant = Variant(pin.id, f"{person} in {option}", (pin,))
    return Pinned(variant, False, tuple(out.items()), best)


def test_a_pin_rules_out_what_no_plan_can_then_have() -> None:
    """Sam's evening: dinner, the rooftop band and the blues bar. The blues bar is on while the
    other two are, so each rules the other out, and the blues bar leaves less to have."""
    weighed = optimizer.weigh(read(BLUES_FIRST))
    assert weighed.best == BEST
    assert weighed.pins == (
        pinned("dinner-pizzeria", "sam", {"blues-bar": ("sam",)}, BEST),
        pinned("rooftop-band", "sam", {"blues-bar": ("sam",)}, BEST),
        pinned(
            "blues-bar",
            "sam",
            {"dinner-pizzeria": ("sam",), "rooftop-band": ("sam",)},
            Fraction(55),
        ),
    )


def test_what_hangs_on_each_option_and_on_the_ways_to_deliver_each_want() -> None:
    weighed = optimizer.weigh(read(BLUES_FIRST))
    assert weighed.unavailable == (
        Unavailable(("option", "dinner-pizzeria"), ("dinner-pizzeria",), (), Fraction(55)),
        Unavailable(("option", "rooftop-band"), ("rooftop-band",), (), Fraction(55)),
        Unavailable(("option", "blues-bar"), ("blues-bar",), (), BEST),
        Unavailable(("want", "blues"), ("rooftop-band", "blues-bar"), (), Fraction(25)),
        Unavailable(("want", "deep-dish"), ("dinner-pizzeria",), (), Fraction(55)),
        Unavailable(("want", "view"), ("rooftop-band",), (), Fraction(55)),
    )


def test_a_lock_or_a_route_can_leave_no_plan_without_it() -> None:
    """Alex and Sam visit the museum, take the Blue Line to O'Hare and fly home to Denver. The
    LOCK of the visit needs no search. The walk goes both ways, and only the walk there is
    needed."""
    weighed = optimizer.weigh(read(DENVER))
    assert weighed.best == 200
    # A PIN of a PERSON whom a LOCK names for the OPTION is no PIN to weigh.
    assert [pin.variant.pins[0].option for pin in weighed.pins] == [
        "blue-line",
        "blue-line",
        "flight",
        "flight",
    ]
    assert all(not pin.rules_out and pin.best == 200 for pin in weighed.pins)
    assert weighed.unavailable == (
        Unavailable(("option", "museum-visit"), ("museum-visit",), (), None, ("lock-visit",)),
        Unavailable(("option", "blue-line"), ("blue-line",), (), None),
        Unavailable(("option", "flight"), ("flight",), (), None),
        Unavailable(("travel", "hotel", "art-institute"), (), ("walk",), None),
        Unavailable(("travel", "art-institute", "hotel"), (), ("walk",), Fraction(200)),
        Unavailable(("travel", "art-institute", "ohare"), ("blue-line",), (), None),
        Unavailable(("travel", "ohare", "denver"), ("flight",), (), None),
    )


def test_a_variant_asked_about_is_weighed_after_the_pins() -> None:
    """Sam cannot have dinner and go to the blues bar too: no plan works, so the VARIANT rules
    out everything that Sam could take part in."""
    both = Variant(
        "dinner-and-the-bar",
        "Sam has dinner and goes to the blues bar",
        (Lock("pin-dinner", "dinner-pizzeria", ("sam",)), Lock("pin-bar", "blues-bar", ("sam",))),
    )
    file = read(BLUES_FIRST)
    weighed = optimizer.weigh(replace(file, variants=(both,)), ["blues-bar"])
    assert [pin.variant.id for pin in weighed.pins] == ["weigh:blues-bar:sam", both.id]
    asked = weighed.pins[-1]
    assert asked.asked and asked.best is None
    assert asked.rules_out == (
        ("dinner-pizzeria", ("sam",)),
        ("rooftop-band", ("sam",)),
        ("blues-bar", ("sam",)),
    )
    # With OPTIONs asked about, only those are weighed: their PINs, and each alone.
    assert weighed.unavailable == (Unavailable(("option", "blues-bar"), ("blues-bar",), (), BEST),)


def test_a_trip_with_no_plan_that_works_has_nothing_to_weigh() -> None:
    file = read(EXAMPLES / "a-must" / "cannot-work.json")
    assert optimizer.weigh(file) == compiler.weigh(file) == Weighed(None, (), ())
    assert optimizer_report.weighed_as_text(file, Weighed(None, (), ())) == (
        "No plan of the TRIP works in the worst case, so there is nothing to weigh."
        " agloe check says why.\n"
    )
    assert optimizer_report.weighed_as_json(file, Weighed(None, (), ())) == {
        "best": None,
        "pins": [],
        "unavailable": [],
    }


def test_an_unavailable_option_takes_no_start_and_a_way_one_direction_stays_the_other() -> None:
    file = read(DENVER)
    without = file.supposing_unavailable(["flight", "walk"], ("hotel", "art-institute"))
    world = reference.worst_case(without)
    assert world.terms["flight"].fixed_start is None and not world.terms["flight"].free_start
    (walk,) = without.ways
    assert (walk.origin, walk.destination, walk.both_ways) == ("art-institute", "hotel", False)
    # Without a direction, the WAY is gone, with the FACT of how long it takes.
    gone = file.supposing_unavailable(["walk"])
    assert gone.ways == ()
    assert all(getattr(fact, "option", None) != "walk" for fact in gone.facts)


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_the_solver_weighs_every_example_as_trying_every_plan_does(path: Path) -> None:
    file = read(path)
    try:
        expected = optimizer.weigh(file)
    except optimizer.TooLarge:
        pytest.skip("too many plans to try one by one")
    assert compiler.weigh(file) == expected


def test_the_report_in_words(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["weigh", str(BLUES_FIRST)]) == 0
    assert capsys.readouterr().out == (
        "The best SCORE of a plan that works, under the middle weights: 74.4.\n"
        "\n"
        "What each PIN rules out: each PERSON whom no plan that works then has in an OPTION"
        " that some plan of the TRIP has them in. Then the best SCORE left:\n"
        "  Sam in Dinner at the deep-dish place: rules out Sam in Show at the blues bar. Best"
        " SCORE left: 74.4.\n"
        "  Sam in Rooftop band: rules out Sam in Show at the blues bar. Best SCORE left: 74.4.\n"
        "  Sam in Show at the blues bar: rules out Sam in Dinner at the deep-dish place; Sam in"
        " Rooftop band. Best SCORE left: 55.\n"
        "\n"
        "What hangs on the ways: the best SCORE with them UNAVAILABLE, in no ITINERARY:\n"
        "  Dinner at the deep-dish place: 55 without it.\n"
        "  Rooftop band: 55 without it.\n"
        "  Show at the blues bar: 74.4 without it.\n"
        "  The ways to deliver live blues, Rooftop band and Show at the blues bar: 25 without"
        " them.\n"
        "  The ways to deliver deep-dish pizza, Dinner at the deep-dish place: 55 without them.\n"
        "  The ways to deliver a view of the skyline, Rooftop band: 55 without them.\n"
    )
    assert main(["weigh", str(DENVER), "--option", "museum-visit"]) == 0
    assert capsys.readouterr().out.endswith(
        "  Museum visit: no plan works without it, since the LOCK lock-visit names it.\n"
    )
    assert main(["weigh", str(DENVER)]) == 0
    assert (
        '  From the hotel to the Art Institute, the WAY "the walk between the hotel and the Art'
        ' Institute": no plan works without them.\n'
    ) in capsys.readouterr().out


def test_the_report_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    pin = {"id": "pin-bar", "lock": "blues-bar", "persons": ["sam"]}
    asked = json.dumps({"id": "the-bar", "name": "Sam at the bar", "pins": [pin]})
    assert (
        main(["weigh", "--json", str(BLUES_FIRST), "--option", "rooftop-band", "--variant", asked])
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {
        "best": "18611111/250000",
        "variants": [json.loads(asked)],
        "pins": [
            {
                "option": "rooftop-band",
                "person": "sam",
                "rules_out": [{"option": "blues-bar", "persons": ["sam"]}],
                "best": "18611111/250000",
            },
            {
                "variant": "the-bar",
                "rules_out": [
                    {"option": "dinner-pizzeria", "persons": ["sam"]},
                    {"option": "rooftop-band", "persons": ["sam"]},
                ],
                "best": "55",
            },
        ],
        "unavailable": [
            {
                "about": {"option": "rooftop-band"},
                "options": ["rooftop-band"],
                "ways": [],
                "locks": [],
                "best": "55",
            }
        ],
    }
    assert main(["weigh", "--json", str(DENVER), "--option", "walk"]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "refused": ["--option walk: the FILE has no OPTION with this id"]
    }
    assert main(["weigh", "--json", str(EXAMPLES / "a-must" / "cannot-work.json")]) == 1
    assert json.loads(capsys.readouterr().out)["best"] is None
