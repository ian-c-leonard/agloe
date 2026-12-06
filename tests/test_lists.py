"""Cases written as all of some things plus one entry from each of some lists.

Whatever the cases, the lists say exactly the same: every case can be made again from them,
with what goes with it, and nothing else can.
"""

from itertools import product
from random import Random

from agloe.lists import Entry, Lists, in_lists


def made_again(cases: list[tuple[list[str], str]], found: Lists[str, str]) -> None:
    """Every case comes back from the lists, with what goes with it, and nothing more."""
    assert sorted((sorted(things), extra) for things, extra in found.cases()) == sorted(
        (sorted(set(things)), extra) for things, extra in cases
    )


def test_cases_that_are_every_way_to_take_one_from_each_list() -> None:
    """Alex's flight and Sam's are each one of two, and the hotel is asked about in each."""
    cases = [
        (["hotel", flight, train], "plan")
        for flight, train in product(["early", "late"], ["fast", "slow"])
    ]
    found = in_lists(cases)
    assert found == Lists(
        ("hotel",),
        (
            (Entry(("early",)), Entry(("late",))),
            (Entry(("fast",)), Entry(("slow",))),
        ),
        ("plan",),
    )
    assert found is not None
    made_again(cases, found)


def test_what_goes_with_a_case_goes_with_the_list_that_decides_it() -> None:
    """The plan is one where the flight is early, and another where it is late."""
    cases = [
        (["hotel", flight, train], f"buy the {flight} fare")
        for flight, train in product(["early", "late"], ["fast", "slow"])
    ]
    found = in_lists(cases)
    assert found is not None
    assert found.extra == ()
    assert found.lists[0] == (
        Entry(("early",), ("buy the early fare",)),
        Entry(("late",), ("buy the late fare",)),
    )
    assert found.lists[1] == (Entry(("fast",)), Entry(("slow",)))
    made_again(cases, found)


def test_lists_that_together_decide_it_become_one() -> None:
    cases = [
        ([flight, train], f"{flight} and {train}")
        for flight, train in product(["early", "late"], ["fast", "slow"])
    ]
    cases = [(["hotel", *things], plan) for things, plan in cases]
    found = in_lists(cases)
    assert found is not None
    assert [len(entries) for entries in found.lists] == [4]
    assert found.lists[0][1] == Entry(("early", "slow"), ("early and slow",))
    made_again(cases, found)


def test_cases_that_are_no_product_are_one_list() -> None:
    """Every case holds the hotel. The others do not combine every way."""
    cases = [(["hotel", "early", "fast"], ""), (["hotel", "late", "slow"], "")]
    found = in_lists(cases)
    assert found == Lists(("hotel",), ((Entry(("early", "fast")), Entry(("late", "slow"))),), ("",))


def test_nothing_is_written_shorter_where_it_would_say_no_less() -> None:
    assert in_lists([(["hotel"], "")]) is None
    assert in_lists([]) is None
    # One list and nothing in common: that is the cases as they are.
    assert in_lists([(["early", "fast"], ""), (["late", "slow"], "")]) is None
    # Two cases alike are not a family of sets.
    assert in_lists([(["early"], "a"), (["early"], "b")]) is None


def test_things_come_in_the_order_of_the_cases() -> None:
    cases = [
        (["b", "x", "a", "p"], ""),
        (["b", "y", "a", "p"], ""),
        (["b", "x", "a", "q"], ""),
        (["b", "y", "a", "q"], ""),
    ]
    found = in_lists(cases)
    assert found is not None
    assert found.common == ("b", "a")
    assert [[entry.things for entry in entries] for entries in found.lists] == [
        [("x",), ("y",)],
        [("p",), ("q",)],
    ]


def test_three_lists_that_are_apart_two_at_a_time_and_not_all_together_are_one() -> None:
    """Each case holds an even number of the three: two at a time combine every way."""
    cases = [
        ([f"a{a}", f"b{b}", f"c{c}"], "") for a, b, c in product([0, 1], repeat=3) if a ^ b ^ c
    ]
    found = in_lists(cases)
    assert found is None


def test_random_cases_are_always_made_again_exactly() -> None:
    rng = Random(2026)
    split = 0
    for _ in range(600):
        cases: list[tuple[list[str], str]] = []
        if rng.random() < 0.5:
            # A product of random lists, each entry with things of its own.
            lists: list[list[list[str]]] = [
                [
                    [f"l{number}e{entry}t{thing}" for thing in range(rng.randrange(1, 3))]
                    for entry in range(rng.randrange(1, 4))
                ]
                for number in range(rng.randrange(1, 4))
            ]
            common: list[str] = [f"c{thing}" for thing in range(rng.randrange(0, 3))]
            for picked in product(*lists):
                things = [*common, *(thing for entry in picked for thing in entry)]
                rng.shuffle(things)
                cases.append((things, rng.choice(["a", "b"]) if rng.random() < 0.3 else "a"))
        else:
            # Random sets of a few things.
            seen: set[frozenset[str]] = set()
            for _ in range(rng.randrange(1, 7)):
                things = rng.sample("abcdefg", rng.randrange(1, 5))
                if frozenset(things) not in seen:
                    seen.add(frozenset(things))
                    cases.append((things, rng.choice(["a", "b"])))
        found = in_lists(cases)
        if found is None:
            continue
        made_again(cases, found)
        split += len(found.lists) > 1
        # Each entry of a list differs, and no entry is empty.
        for entries in found.lists:
            assert len({frozenset(entry.things) for entry in entries}) == len(entries)
            assert all(entry.things for entry in entries)
        # What goes with a case is told once, or on each entry of the first list only.
        carried = [entry.extra for entries in found.lists[1:] for entry in entries]
        assert not any(carried)
        assert bool(found.extra) != all(entry.extra for entry in found.lists[0])
    assert split > 30
