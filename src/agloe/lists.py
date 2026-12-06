"""The cases of a report, written as all of some things plus one entry from each of some lists.

A report of an UNDETERMINED TRIP lists the smallest sets of unknown FACTs that are enough.
Where those sets are exactly every way to take one entry from each of several lists, each
with the same things besides, the report says so instead of listing every set. It is the
same family of sets: nothing is dropped, merged or left to be guessed, and a reader can make
every set again. Where the sets are not such a product, the report lists them as they are.

Each case can come with more that the report says of it, such as a plan. That goes with the
entries of the first list, where those decide it, or once for every case, where it is the
same in each.
"""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry[K: Hashable, E]:
    """One entry of a list: the things a case takes from that list.

    ``extra`` holds what goes with every case that takes this entry, for an entry of the
    first list where those decide it. Empty otherwise.
    """

    things: tuple[K, ...]
    extra: tuple[E, ...] = ()


@dataclass(frozen=True)
class Lists[K: Hashable, E]:
    """Every case is all of ``common``, plus one entry from each of ``lists``.

    Each pair of cases differs, and each way to take one entry from each list is a case.
    ``extra`` holds what goes with every case, where that is the same in each. Empty: it
    goes with the entries of the first list.
    """

    common: tuple[K, ...]
    lists: tuple[tuple[Entry[K, E], ...], ...]
    extra: tuple[E, ...] = ()

    def cases(self) -> list[tuple[frozenset[K], E | None]]:
        """Every case again, with what goes with it: None where nothing does."""
        found: list[tuple[frozenset[K], E | None]] = [(frozenset(self.common), None)]
        for entries in self.lists:
            found = [
                (things | frozenset(entry.things), entry.extra[0] if entry.extra else extra)
                for things, extra in found
                for entry in entries
            ]
        if self.extra:
            return [(things, self.extra[0]) for things, _ in found]
        return found


def in_lists[K: Hashable, E](cases: Sequence[tuple[Sequence[K], E]]) -> Lists[K, E] | None:
    """The cases as all of some things plus one entry from each of some lists, or None.

    None where that would say no less than the cases themselves: fewer than two cases, or
    one list with nothing that every case holds. The lists are as many as the cases allow:
    two things are in one list only where the cases do not hold every way to combine them.
    What goes with a case has to follow from its entries. Where it is not the same in each
    case, the lists that decide it are made into one, which comes first.

    The things in common come in the order of the first case. Lists come in the order of
    their first thing in the first case, and the entries of a list in the order of the first
    case that holds each. The things of an entry come in the order of that case.
    """
    if len(cases) < 2:
        return None
    sets = [frozenset(things) for things, _ in cases]
    if len(set(sets)) != len(sets):
        return None
    common = sets[0].intersection(*sets[1:])
    # Each thing that not every case holds is a bit, and each case the bits of those it holds.
    bit: dict[K, int] = {}
    for things, _ in cases:
        for thing in things:
            if thing not in common and thing not in bit:
                bit[thing] = 1 << len(bit)
    masks = [sum(bit[thing] for thing in each if thing in bit) for each in sets]

    def kinds(block: int) -> int:
        """How many different parts of this block the cases hold."""
        return len({mask & block for mask in masks})

    def apart(one: int, other: int) -> bool:
        """Whether the cases hold every way to combine a part of one block with one of another."""
        return kinds(one | other) == kinds(one) * kinds(other)

    # Two things go in one list where the cases do not combine them every way. Then two
    # lists become one where the cases do not combine their entries every way.
    blocks = list(bit.values())
    joined = True
    while joined:
        joined = False
        for first in range(len(blocks)):
            for second in range(first + 1, len(blocks)):
                if not apart(blocks[first], blocks[second]):
                    blocks[first] |= blocks.pop(second)
                    joined = True
                    break
            if joined:
                break
    product = 1
    for block in blocks:
        product *= kinds(block)
    if product != len(cases):
        # Lists that are apart two at a time can still not combine every way all together.
        blocks = [sum(bit.values())]
    extras = [extra for _, extra in cases]

    def decide(chosen: list[int]) -> bool:
        """Whether the parts of these blocks that a case holds decide what goes with it."""
        block = sum(chosen)
        seen: dict[int, E] = {}
        for mask, extra in zip(masks, extras, strict=True):
            if seen.setdefault(mask & block, extra) != extra:
                return False
        return True

    shared = all(extra == extras[0] for extra in extras)
    if not shared:
        # The fewest lists that decide it, found by leaving out each that is not needed.
        deciding = list(blocks)
        for block in blocks:
            fewer = [each for each in deciding if each != block]
            if decide(fewer):
                deciding = fewer
        blocks = [sum(deciding), *(block for block in blocks if block not in deciding)]
    if not common and len(blocks) == 1:
        return None
    # A case that takes nothing from a list is a subset of another case: smallest sets have
    # none. Such cases are left as they are.
    if any(not mask & block for mask in masks for block in blocks):
        return None
    # Every case holds one entry of each list, so the first case holds a thing of each.
    first = list(cases[0][0])

    def place(block: int) -> int:
        return min(at for at, thing in enumerate(first) if thing in bit and bit[thing] & block)

    if shared:
        blocks.sort(key=place)
    else:
        blocks = [blocks[0], *sorted(blocks[1:], key=place)]
    lists: list[tuple[Entry[K, E], ...]] = []
    for number, block in enumerate(blocks):
        entries: dict[int, Entry[K, E]] = {}
        for (things, extra), mask in zip(cases, masks, strict=True):
            part = mask & block
            if part in entries:
                continue
            taken = tuple(thing for thing in things if thing in bit and bit[thing] & part)
            carried = (extra,) if number == 0 and not shared else ()
            entries[part] = Entry(taken, carried)
        lists.append(tuple(entries.values()))
    return Lists(
        tuple(thing for thing in first if thing in common),
        tuple(lists),
        (extras[0],) if shared else (),
    )
