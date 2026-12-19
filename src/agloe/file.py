"""Reading a FILE: its structure, its references and its exact values.

The schema in ``schema/file.schema.json`` is the source of truth for a FILE's shape, and
``file_types`` is generated from it. This module refuses anything the schema or the checks below
do not accept, and repairs nothing. What it accepts becomes exact values: a time is a whole number
of seconds since 1970-01-01T00:00:00Z, and a length of time is a whole number of seconds. A time
must agree with the time zone it names.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from functools import cache, cached_property
from importlib import resources
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError

from agloe.names import seen_as

if TYPE_CHECKING:
    from agloe import file_types as shape

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_DEEPEST = 16  # a FILE that follows the format nests far less deeply than this
_LENGTH = re.compile(r"PT(?:([0-9]{1,9})H)?(?:([0-9]{1,9})M)?(?:([0-9]{1,9})S)?")
_OFFSET = re.compile(
    r"P(?:([0-9]{1,5})D)?(?:T(?:([0-9]{1,9})H)?(?:([0-9]{1,9})M)?(?:([0-9]{1,9})S)?)?"
)
_MOST_DIGITS = 18  # a whole number in a FILE has far fewer digits; a longer one stays as written
_ZERO = re.compile(r"-?0(?:\.0+)?(?:[eE][+-]?[0-9]+)?")  # zero, whatever its sign and exponent


class Unwritable(ValueError):
    """A time outside the years 0001 to 9999, which the format cannot write."""


class _Validator(Protocol):
    def iter_errors(self, instance: object) -> Iterable[ValidationError]: ...

    def descend(
        self, instance: object, schema: object, path: object = None, schema_path: object = None
    ) -> Iterator[ValidationError]: ...


type _OneOf = Callable[[_Validator, list[object], object, object], Iterator[ValidationError]]
_ONE_OF = cast("_OneOf", Draft202012Validator.VALIDATORS["oneOf"])


def _validator(schema: object, shapes: Mapping[str, object]) -> _Validator:
    """A validator of the format's JSON Schema, which finds the same errors as JSON Schema
    2020-12 does, sooner. ``shapes`` are the shapes that the schema names under ``$defs``.

    A FILE can list hundreds of FACTs, and each FACT has one of over thirty shapes. Where a
    value has to have exactly one of several shapes, the plain check tries the value against
    each shape before the one that it fits, and collects every error of each. Most shapes
    of the format name every field they allow, and those that they require. An object with
    a field that a shape does not allow, or without one that it requires, does not have
    that shape, whatever else the shape says. So those shapes are passed over, and each of
    the others is tried up to its first error. Where exactly one of them fits, the value is
    right. Where none does, or several do, the plain check runs, so that the errors are its
    own. On a FILE of seven hundred FACTs this took the check from 0.6 s to 0.07 s.
    """
    fields: dict[int, tuple[frozenset[str], frozenset[str]] | None] = {}

    def fields_of(shape: object) -> tuple[frozenset[str], frozenset[str]] | None:
        """The fields that a shape allows and those that it requires, where it allows no
        others, or None."""
        known = id(shape)
        if known not in fields:
            whole = shape
            if isinstance(shape, dict) and set(cast("dict[str, object]", shape)) == {"$ref"}:
                named = cast("dict[str, object]", shape)["$ref"]
                prefix = "#/$defs/"
                if isinstance(named, str) and named.startswith(prefix):
                    whole = shapes.get(named.removeprefix(prefix))
            found = None
            if isinstance(whole, dict):
                said = cast("dict[str, object]", whole)
                if (
                    said.get("type") == "object"
                    and said.get("additionalProperties") is False
                    and "patternProperties" not in said
                ):
                    found = (
                        frozenset(cast("dict[str, object]", said.get("properties", {}))),
                        frozenset(cast("list[str]", said.get("required", []))),
                    )
            fields[known] = found
        return fields[known]

    def one_of(
        validator: _Validator, one_of: list[object], instance: object, schema: object
    ) -> Iterator[ValidationError]:
        fits = 0
        has = _field_names(instance)
        for index, shape in enumerate(one_of):
            named = None if has is None else fields_of(shape)
            if has is not None and named is not None and not named[1] <= has <= named[0]:
                continue
            if next(iter(validator.descend(instance, shape, schema_path=index)), None) is None:
                fits += 1
                if fits > 1:
                    break
        if fits != 1:
            yield from _ONE_OF(validator, one_of, instance, schema)

    kind = validators.extend(Draft202012Validator, {"oneOf": one_of})  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return cast("_Validator", kind(schema))


def _field_names(value: object) -> frozenset[str] | None:
    """The names of the fields of a JSON object, or None for another value."""
    if isinstance(value, dict):
        return frozenset(cast("dict[str, object]", value))
    return None


class FileError(Exception):
    """The FILE does not follow the format. Each problem names where it is and what is wrong."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Person:
    id: str
    name: str


@dataclass(frozen=True)
class Money:
    """An amount in one currency, kept exactly. Two ways to write one amount are equal."""

    amount: Decimal
    currency: str

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"

    @property
    def units(self) -> int:
        """The amount in whole ten-thousandths. A FILE states no finer amount."""
        _, digits, exponent = self.amount.as_tuple()
        return int("".join(str(digit) for digit in digits)) * 10 ** (4 + int(exponent))

    def less(self, other: Money) -> Money:
        """This amount less a smaller one in the same currency, exactly.

        The difference is counted in whole ten-thousandths, and it has as many decimal places
        as the one of the two that states more. So it does not turn on the decimal settings of
        whoever asks.
        """
        places = max(-int(each.amount.as_tuple().exponent) for each in (self, other))
        whole, rest = divmod(self.units - other.units, 10**4)
        text = f"{whole}.{rest:04d}"[: len(str(whole)) + 1 + places] if places > 0 else str(whole)
        return Money(Decimal(text), self.currency)


@dataclass(frozen=True)
class Budget:
    """A named source of money.

    ``persons`` may draw on it for what the TRIP still has to buy, and it pays only prices in
    the ``currencies`` it holds. ``objects`` are the OBJECTs whose places it may pay for.
    """

    id: str
    name: str
    persons: tuple[str, ...]
    currencies: tuple[str, ...]
    objects: tuple[str, ...] = ()


@dataclass(frozen=True)
class Capability:
    """Something a PERSON can do, such as driving a manual car or swimming."""

    id: str
    name: str


@dataclass(frozen=True)
class Object:
    """A physical thing that OPTIONs may require, hand over or keep: a bag, a passport, a key."""

    id: str
    name: str


@dataclass(frozen=True)
class Place:
    id: str
    name: str


@dataclass(frozen=True)
class Option:
    """Something that happens at one PLACE, or moves from one PLACE to another."""

    id: str
    name: str
    origin: str
    destination: str  # the same PLACE as the origin when the OPTION happens at one PLACE


@dataclass(frozen=True)
class Way:
    """A means of getting from one PLACE to another, at any time and as often as needed."""

    id: str
    name: str
    origin: str
    destination: str
    both_ways: bool  # whether a PERSON can also take it from the destination to the origin


@dataclass(frozen=True)
class AtMost:
    """What a WANT with a limit asks: at most ``times`` OPTIONs that SATISFY the WANT ``of``,
    or at most ``seconds`` in all in them.

    Each PERSON for whom the WANT is a must takes part in no more of them, or spends no more
    time in them, each from its start to its end. A limit states one of the two, and the
    other is None. ``of`` is a WANT that an OPTION can deliver. With a ``stretch``, the limit
    is for each day: it counts the OPTIONs that start within any one day's stretch. Every date
    has a day, within the TRIP or not, from the first and up to the last that it names.
    """

    times: int | None
    of: str
    stretch: EachDay | None = None
    seconds: int | None = None

    @property
    def each_day(self) -> bool:
        """Whether the limit is for each day, and not for the whole TRIP."""
        return self.stretch is not None

    def over(self, lengths: Iterable[int | None]) -> bool:
        """Whether OPTIONs that take these lengths of time, in seconds, put a PERSON over the
        limit: more of them than ``times``, or longer in all than ``seconds``. A length that
        is None has no end, and puts the PERSON over a limit on the time spent."""
        if self.seconds is None:
            return sum(1 for _ in lengths) > (self.times or 0)
        total = 0
        for each in lengths:
            if each is None:
                return True
            total += each
        return total > self.seconds

    def counts(self, length: int | None) -> int:
        """What one OPTION that takes this long counts toward the limit: one OPTION, or its
        seconds. A length that is None is over any limit on the time spent by itself."""
        if self.seconds is None:
            return 1
        return self.seconds + 1 if length is None else length

    @property
    def most(self) -> int:
        """The most that the OPTIONs can count in all: ``times`` or ``seconds``."""
        return self.seconds if self.seconds is not None else (self.times or 0)


@dataclass(frozen=True)
class TimeOfDay:
    """What a WANT about the time of day asks: each OPTION that SATISFIES the WANT ``of``,
    and in which a PERSON for whom it is a must takes part, starts within these times of day,
    and on a date from ``first`` to ``last``, or, with ``ends``, is not over before
    ``earliest`` and does not run past ``latest``.

    ``earliest`` and ``latest`` are seconds after midnight on the clocks of ``zone``, or None
    where the WANT states no such time. For a start, they are read on the date on which the
    OPTION starts, as ``on_its_date`` reads them. Where ``latest`` is earlier than
    ``earliest``, the times run past midnight. ``first`` and ``last`` are the first and the
    last date on which such an OPTION can start, on those clocks, as ``day_of`` numbers them,
    or None where the WANT names no such date.

    With ``ends``, they are about when the OPTION is over. Without ``last``, an OPTION keeps to
    ``latest`` where it is over by the first time at or after its start at which the clocks
    show it, as ``at_or_after`` finds it, and takes less than a day. With ``last``, ``latest``
    is the time on that date by which the OPTION is over, or None for the end of that date:
    one time, the same for every start. In the same way, without ``first``, an OPTION keeps to
    ``earliest`` where it is not over before the first time at or after its start at which the
    clocks show it, and with ``first``, where it is not over before ``earliest`` on that date,
    or before the date begins. An OPTION that nobody knows the end of keeps to neither. It is
    a must or at 0 for each holder.
    """

    of: str
    zone: str
    earliest: int | None
    latest: int | None
    ends: bool = False
    first: int | None = None
    last: int | None = None

    def keeps(self, moment: int, end: int | None = None, soonest: int | None = None) -> bool:
        """Whether an OPTION that starts at this time, and ends at ``end``, keeps to these
        times. With ``ends``, one that nobody knows the end of, None, does not. ``soonest``,
        where given, is the end that counts for whether it is over too early."""
        if self.ends:
            return (not self.has_an_end_by() or self.over_by(moment, end)) and (
                not self.has_an_end_from()
                or self.not_over_before(moment, end if soonest is None else soonest)
            )
        if self.first is not None or self.last is not None:
            day = day_of(moment, self.zone)
            if (self.first is not None and day < self.first) or (
                self.last is not None and day > self.last
            ):
                return False
        after = self.earliest is None or moment >= on_its_date(self.zone, moment, self.earliest)
        before = self.latest is None or moment <= on_its_date(self.zone, moment, self.latest)
        if self.earliest is not None and self.latest is not None and self.latest < self.earliest:
            return after or before
        return after and before

    def dated(self) -> tuple[int, ...]:
        """The times that hold the dates on which an OPTION can start, where the WANT names a
        first or a last date: the midnight a day before the first date, and the midnight two
        days after the last, by its clocks. Each start that it allows lies after the first
        and before the second."""
        return (
            *(() if self.first is None else (moment_on(self.first - 1, 0, self.zone),)),
            *(() if self.last is None else (moment_on(self.last + 2, 0, self.zone),)),
        )

    def by(self, moment: int) -> int:
        """The time by which an OPTION that starts at this time is over, for a WANT about
        when it is over. Where the WANT names its last date, that is the time on that date,
        or the end of it, whenever the OPTION starts."""
        if self.last is not None:
            if self.latest is None:
                return moment_on(self.last + 1, 0, self.zone)
            return moment_on(self.last, self.latest, self.zone)
        if self.latest is None:
            raise ValueError("a WANT about when an OPTION is over states its time")
        return at_or_after(self.zone, moment, self.latest)

    def has_an_end_by(self) -> bool:
        """Whether this WANT about when an OPTION is over says by when it is over."""
        return self.latest is not None or self.last is not None

    def has_an_end_from(self) -> bool:
        """Whether this WANT about when an OPTION is over says before when it is not over."""
        return self.earliest is not None or self.first is not None

    def all_day(self) -> bool:
        """Whether an OPTION that takes a day or more can keep to this WANT about when it is
        over: where it names its last date, it can, by being over in time, and so it can where
        it says only before when the OPTION is not over."""
        return self.last is not None or not self.has_an_end_by()

    def from_(self, moment: int) -> int:
        """The time before which an OPTION that starts at this time is not over, for a WANT
        about when it is over. Where the WANT names its first date, that is the time on that
        date, or its beginning, whenever the OPTION starts."""
        if self.first is not None:
            return moment_on(self.first, self.earliest or 0, self.zone)
        if self.earliest is None:
            raise ValueError("a WANT about when an OPTION is over states its time")
        return at_or_after(self.zone, moment, self.earliest)

    def not_over_before(self, start: int, end: int | None) -> bool:
        """Whether an OPTION from ``start`` to ``end`` is not over before the time that
        ``from_`` gives."""
        return end is not None and end >= self.from_(start)

    def over_by(self, start: int, end: int | None) -> bool:
        """Whether an OPTION from ``start`` to ``end`` is over in time for a WANT about when
        it is over: by the time ``by`` gives, and, where it names no date, in less than a
        day."""
        if end is None or (end - start >= 86_400 and not self.all_day()):
            return False
        return end <= self.by(start)


@dataclass(frozen=True)
class Spends:
    """What a WANT to spend less asks: that a plan spends what is ``fine``, or less.

    It adds up, in ``currency``, what the TRIP buys: everything, or with ``on`` what is bought
    for the OPTIONs that might SATISFY that WANT, one that an OPTION can deliver. ``fine`` and
    ``too_much`` are the PERSON's own amounts, the first below the second. Both are None where
    the PERSONs who like it have said only that less is better: then it weighs nothing, and
    only breaks ties. It is a like or at 0 for each holder.

    Every amount in its scope is counted in its own unit: a ten-thousandth of ``currency``, over
    ten to the power of ``shift``. ``rates`` holds, for each other currency into which a FACT
    states a rate, what one ten-thousandth of it counts for in that unit. A price in another
    currency counts at that rate, and where there is none, nobody knows what it counts for.

    ``most`` is no part of a FILE as it is read. The OPTIMIZER sets it for a plan: an ITINERARY
    of the plan spends no more than that in the WANT's scope, and the way to pay keeps to it as
    it keeps to a cap. None: nothing limits what it spends.
    """

    currency: str
    on: str | None
    fine: int | None
    too_much: int | None
    most: int | None = None
    # The most decimal places that ``fine`` and ``too_much`` are written with: a report writes
    # what a plan spends with as many, and more where it needs them.
    places: int = 0
    rates: tuple[tuple[str, int], ...] = ()
    shift: int = 0

    def worth(self, money: Money) -> int | None:
        """What an amount counts for in the scope, in the WANT's own unit. None: it is in
        another currency, and no FACT states what that is worth in this one. An amount of
        nothing is nothing in every currency."""
        if money.currency == self.currency:
            return money.units * 10**self.shift
        if not money.amount:
            return 0
        rate = dict(self.rates).get(money.currency)
        return None if rate is None else money.units * rate

    def at_rates(self, rates: Iterable[tuple[str, Decimal]]) -> Spends:
        """The same WANT, counting a price in each of these currencies at its rate into its
        own: how many of its currency one of the other is worth. Its unit is as fine as every
        rate needs, so that each amount it counts is a whole number of it."""
        stated = list(rates)
        shift = max((max(0, -int(worth.as_tuple().exponent)) for _, worth in stated), default=0)
        scale = 10**shift
        return replace(
            self,
            fine=None if self.fine is None else self.fine * scale,
            too_much=None if self.too_much is None else self.too_much * scale,
            rates=tuple((currency, int(worth * scale)) for currency, worth in stated),
            shift=shift,
        )

    def supposing(self, currency: str) -> Spends:
        """The same WANT, where a price in this currency, at a rate that nobody knows, turns
        out as well as it can: it counts for nothing."""
        return replace(self, rates=(*self.rates, (currency, 0)))


@dataclass(frozen=True)
class Counts:
    """What a WANT that counts asks: for each holder, that they take part in more OPTIONs that
    SATISFY the WANT ``of``, where ``more``, or in fewer of them, where not, or in a number of
    them near a count, where it is None. With ``time``, it prefers more time in all in those
    OPTIONs instead, or less, each from its start to its end, in seconds.

    ``fine`` and ``too`` are the PERSON's own counts: what is fine, and what is too few, below
    it, where it prefers more, or too many, above it, where it prefers fewer. A plan delivers
    10 where the count is fine or beyond it, nothing where it is at ``too`` or beyond that,
    and in between the share of the way from ``too`` to fine, times 10. Both are None where
    the PERSONs who like it have said only that more is better, or fewer: then it weighs
    nothing, and only breaks ties.

    Near a count, ``fine`` is the best count and ``spread`` how far either side of it is too
    few and too many, and ``too`` is None. A plan delivers what the two WANTs that count with
    those counts deliver, the worse of them: ``sides`` gives them. ``spread`` is None where
    the PERSONs who like it have named only the best count: then it weighs nothing, and only
    breaks ties. ``of`` is a WANT that an OPTION can deliver. It is a like or at 0 for each
    holder.

    With ``stretch``, one that counts in one direction is for each day: on each of its days,
    it counts the OPTIONs that count on that day, as for a WANT for each day, and a plan
    delivers the mean over its days of what it delivers on each. ``File.days_of_stretch``
    gives its days.
    """

    of: str
    more: bool | None
    fine: int | None = None
    too: int | None = None
    time: bool = False
    spread: int | None = None
    stretch: EachDay | None = None

    @property
    def named(self) -> bool:
        """Whether it names its counts: what is fine and what is too few or too many, or how
        far from the best count is too far. One that does not weighs nothing."""
        if self.fine is None:
            return False
        return (self.too if self.more is not None else self.spread) is not None

    @property
    def sides(self) -> tuple[Counts, ...]:
        """The WANTs that count in one direction whose worse this one delivers: itself, or near
        a count, one that prefers more, of which the best count is fine and the best less
        ``spread`` too few, and one that prefers fewer, of which the best plus ``spread`` is
        too many. Each counts the OPTIONs that it counts. Without ``spread``, the two name no
        counts."""
        if self.more is not None:
            return (self,)
        spread = self.spread
        if self.fine is None or spread is None:
            return (Counts(self.of, True), Counts(self.of, False))
        return (
            Counts(self.of, True, self.fine, self.fine - spread),
            Counts(self.of, False, self.fine, self.fine + spread),
        )

    def delivers(self, count: int | None) -> Degree:
        """What a plan delivers of a WANT that counts in one direction where it counts this many
        OPTIONs for a holder, or this many seconds in them: nothing, where it names no counts,
        or where nobody knows how long one of them takes. Near a count, a plan delivers the
        worse of what its ``sides`` deliver, each of its own count."""
        if self.more is None:
            raise ValueError("a WANT that counts near a count delivers what its sides deliver")
        if self.fine is None or self.too is None or count is None:
            return 0
        steps = abs(self.fine - self.too)
        gone = count - self.too if self.more else self.too - count
        return Fraction(10 * min(max(gone, 0), steps), steps)

    def off(self, count: int) -> int:
        """How far a count lies from the best count of a WANT that counts near a count: how a
        plan breaks a tie by it."""
        if self.fine is None:
            raise ValueError("a WANT that counts near a count names its best count")
        return abs(count - self.fine)


@dataclass(frozen=True)
class StartPreferred:
    """What a preference about the time of day asks: for each holder, that each OPTION that
    SATISFIES the WANT ``of`` and in which they take part starts later, where ``later``, or
    earlier, where not, or near a time of day, where it is None, on the clocks of ``zone``.

    ``fine`` and ``too`` are the PERSON's own times of day, as seconds after midnight: what is
    fine, and what is too early, before it, where it prefers later, or too late, after it,
    where it prefers earlier. A start delivers 10 at fine or beyond it, nothing at ``too`` or
    beyond that, and in between the share of the way from ``too`` to fine, times 10, each
    read on the date on which the OPTION starts, as ``on_its_date`` reads it. Both are None
    where the PERSONs who like it have said only that later is better, or earlier: then it
    weighs nothing, and only breaks ties.

    Near a time of day, ``fine`` is the best time and ``spread`` how far either side of it, in
    seconds, is too early and too late, and ``too`` is None. A start delivers what the two
    preferences with those times deliver, the worse of them. ``spread`` is None where the
    PERSONs who like it have named only the best time: then it weighs nothing, and only
    breaks ties. ``of`` is a WANT that an OPTION can deliver. It is a like or at 0 for each
    holder.

    With ``ends``, it is about when such an OPTION is over, and prefers it later, where
    ``later``, or earlier, where not. Each time is read as a WANT about when an OPTION is over
    reads its own: the time that is too early, or too late, is the first time at or after the
    OPTION's start at which the clocks show ``too``, and the time that is fine is ``fine`` on
    that date. An OPTION that takes a day or more, or that nobody knows the length of,
    delivers nothing.
    """

    of: str
    later: bool | None
    zone: str
    fine: int | None = None
    too: int | None = None
    spread: int | None = None
    ends: bool = False

    @property
    def named(self) -> bool:
        """Whether it names its times: what is fine and what is too early or too late, or how
        far from the best time is too far. One that does not weighs nothing."""
        if self.fine is None:
            return False
        return (self.too if self.later is not None else self.spread) is not None

    def delivers(self, start: int | None, length: int | None = None) -> Degree:
        """What an OPTION that starts at this moment delivers of the WANT: nothing where it
        names no times, or where nobody knows when the OPTION starts. With ``ends``, the
        OPTION takes ``length`` seconds, and delivers nothing where nobody knows that, None,
        or where it takes a day or more."""
        if self.fine is None or start is None or not self.named:
            return 0
        if self.ends:
            if length is None or length >= 86_400 or self.too is None:
                return 0
            too = at_or_after(self.zone, start, self.too)
            fine = on_its_date(self.zone, too, self.fine)
            end = start + length
            gone = end - too if self.later else too - end
            steps = abs(fine - too)
            return Fraction(10 * min(max(gone, 0), steps), steps)
        if self.later is None and self.spread is not None:
            early = self._toward(start, True, self.fine, self.fine - self.spread)
            late = self._toward(start, False, self.fine, self.fine + self.spread)
            return min(early, late)
        if self.too is None or self.later is None:
            return 0
        return self._toward(start, self.later, self.fine, self.too)

    def _toward(self, start: int, later: bool, fine: int, too: int) -> Degree:
        """What a start delivers of a preference for later, or earlier, with these times."""
        fine = on_its_date(self.zone, start, fine)
        too = on_its_date(self.zone, start, too)
        gone = start - too if later else too - start
        steps = abs(fine - too)
        return Fraction(10 * min(max(gone, 0), steps), steps)

    def off(self, start: int) -> int:
        """How far a start lies from the best time of a preference for a time of day, on the
        date on which it starts, in seconds: how a plan breaks a tie by it."""
        if self.fine is None:
            raise ValueError("a preference for a time of day names its best time")
        return abs(start - on_its_date(self.zone, start, self.fine))

    def clock(self, start: int, length: int | None = None) -> int | None:
        """The time of day of the moment that it reads of an OPTION that starts at this
        moment, as seconds after midnight on the date on which it starts, by its clocks: how a
        plan breaks a tie by a preference that names no times. With ``ends``, the time at
        which the OPTION is over, where it takes ``length`` seconds: an end on a later date
        counts past midnight, as later than every time on the date of the start. None where
        nobody knows that length."""
        if self.ends:
            return None if length is None else start + length - on_its_date(self.zone, start, 0)
        return start - on_its_date(self.zone, start, 0)


@dataclass(frozen=True)
class AtLeast:
    """What a WANT with a limit from below asks: at least ``times`` OPTIONs that SATISFY the
    WANT ``of``, or at least ``seconds`` in all in them, on the whole TRIP, or with
    ``stretch``, on each day.

    Each PERSON for whom the WANT is a must takes part in no fewer of them, or spends no less
    time in them, each from its start to its end. ``of`` is a WANT that an OPTION can deliver.
    At least one is what a must on that WANT asks. A limit on the time spent has ``times``
    None, and it is a must or at 0 for each holder. A limit for each day counts on each of
    its days the OPTIONs that start within that day's stretch, and its days are those of a
    WANT for each day with that stretch: ``File.days_from_below`` gives them.
    """

    times: int | None
    of: str
    seconds: int | None = None
    stretch: EachDay | None = None


@dataclass(frozen=True)
class Together:
    """What a WANT to be together asks: that its holders do things together with the PERSONs
    ``persons``, in each OPTION that SATISFIES the WANT ``of``, or in every OPTION where it is
    None.

    A holder is apart from them in such an OPTION where the holder takes part and one of them
    does not, or one of them takes part and the holder does not. Each PERSON for whom the WANT
    is a must is apart from them in none, and each for whom it is a must-not takes part in
    none of these OPTIONs with any of them. A PERSON who likes it would rather be apart from
    them no more often than a plan that works needs: ``fewest`` gives that, for each PERSON
    who likes it, once the OPTIMIZER has worked it out, and is None before. Nobody is apart
    from themselves: a holder whom it names is left out of the PERSONs it asks of that holder.
    ``of`` is a WANT that an OPTION can deliver.
    """

    persons: tuple[str, ...]
    of: str | None = None
    fewest: tuple[tuple[str, int], ...] | None = None

    def others(self, holder: str) -> tuple[str, ...]:
        """The PERSONs whom it asks this holder to be with, or to keep apart from: all that it
        names but the holder."""
        return tuple(person for person in self.persons if person != holder)

    def fewest_for(self, holder: str) -> int | None:
        """How few times a plan that works can have this holder apart from them, or None where
        that is not worked out."""
        if self.fewest is None:
            return None
        return next((times for person, times in self.fewest if person == holder), None)


def _counts(
    where: str, problems: list[str], of: str, more: bool, fine: float | None, too: float | None
) -> Counts | None:
    """What a WANT that counts asks, or None where its counts are the wrong way round, which
    is noted. The schema holds both counts or neither."""
    if fine is None or too is None:
        return Counts(of, more)
    if more and fine <= too:
        problems.append(f"{where}: the count that is fine is not more than what is too little")
        return None
    if not more and fine >= too:
        problems.append(f"{where}: the count that is fine is not fewer than what is too much")
        return None
    return Counts(of, more, int(fine), int(too))


@dataclass(frozen=True)
class EachDay:
    """What makes a WANT one for each day: a stretch of each day, by the clocks of ``zone``.

    ``starts`` and ``ends`` are the times on the clock at which the stretch starts and ends,
    as seconds after midnight. A stretch that ends no later on the clock than it starts ends
    on the next day. The WANT's days are those whose stretch lies wholly within the TRIP, from
    ``first`` on and up to ``last`` where it names them.
    """

    starts: int
    ends: int
    zone: str
    # The first and the last of its days, as ``day_of`` numbers them, where the WANT names them.
    first: int | None = None
    last: int | None = None


@dataclass(frozen=True)
class Want:
    """Something PERSONs want, or want to avoid, from the TRIP."""

    id: str
    name: str
    musts: tuple[str, ...]  # the PERSONs for whom it is a must: a DEGREE OF WANT of +10
    must_nots: tuple[str, ...] = ()  # those for whom it is a must-not: a DEGREE OF WANT of -10
    # The PLACE where each PERSON for whom it is a must ends the TRIP, for a WANT that asks
    # that. Such a WANT is about the whole ITINERARY, and no OPTION delivers it.
    ends_at: str | None = None
    # The limit that a WANT sets, for one that sets one. It is about the whole ITINERARY too.
    at_most: AtMost | None = None
    # The holders at 0: the PERSONs who said that they do not mind. The WANT asks nothing of
    # them, so nothing that checks a TRIP reads this.
    indifferent: tuple[str, ...] = ()
    # The PERSONs whom a WANT to share names. Each PERSON for whom it is a must shares a place
    # with them, and each for whom it is a must-not shares none. It is about the whole
    # ITINERARY too.
    shares_with: tuple[str, ...] = ()
    # The holders for whom it is a like, and those for whom it is a dislike: preferences. The
    # WANT asks nothing of the COMPILER for them, and the OPTIMIZER counts it. Of the WANTs
    # about the whole ITINERARY, one about where the TRIP ends, one with a limit and one to be
    # together can be a like and no dislike, and one to share can be either.
    likes: tuple[str, ...] = ()
    dislikes: tuple[str, ...] = ()
    # For a WANT for each day, its stretch of each day. Such a WANT is one that an OPTION can
    # deliver, and it is a like, a dislike or at 0 for each holder.
    each_day: EachDay | None = None
    # What a WANT to spend less adds up, and the PERSON's amounts. It is about the whole
    # ITINERARY too, and a like or at 0 for each holder.
    spends: Spends | None = None
    # The times of day that a WANT about the time of day states, for when an OPTION starts
    # or by when it is over. It is about the whole ITINERARY too, and a must or at 0 for each
    # holder.
    time_of_day: TimeOfDay | None = None
    # The words of a WANT in words only, which nothing checks. It is about the whole ITINERARY
    # too, and can be held at any DEGREE OF WANT.
    words: str | None = None
    # What a WANT that counts counts, and the PERSON's counts. It is about the whole ITINERARY
    # too, and a like or at 0 for each holder.
    counts: Counts | None = None
    # What a preference about the time of day at which an OPTION starts asks, and the
    # PERSON's times. It is about the whole ITINERARY too, and a like or at 0 for each holder.
    starts_preferred: StartPreferred | None = None
    # The limit from below that a WANT sets, for one that sets one: at least so many OPTIONs
    # that SATISFY another WANT. It is about the whole ITINERARY too, and a must, a like or at
    # 0 for each holder.
    at_least: AtLeast | None = None
    # What a WANT to be together asks. It is about the whole ITINERARY too, and a must, a like,
    # a must-not or at 0 for each holder.
    together: Together | None = None

    @property
    def delivered(self) -> bool:
        """Whether this is a WANT about something an OPTION can deliver.

        The other WANTs are about the whole ITINERARY: where the TRIP ends, a limit from above
        or from below, the time of day, with whom a PERSON shares a place or does things
        together, what the TRIP spends or how many OPTIONs that SATISFY another WANT a PERSON
        takes part in, or are in words only.
        """
        return (
            self.ends_at is None
            and self.at_most is None
            and not self.shares_with
            and self.spends is None
            and self.time_of_day is None
            and self.words is None
            and self.counts is None
            and self.starts_preferred is None
            and self.at_least is None
            and self.together is None
        )

    @property
    def weighs(self) -> bool:
        """Whether this WANT can count for a SCORE. Every WANT can, but a WANT to spend less
        that names no amounts, where nothing says how much a dollar is worth to the PERSON, a
        WANT that counts and names no counts, where nothing says what one more OPTION is
        worth, a preference about the time of day that names no times, and a WANT in words
        only, where nothing says how a plan does by the words."""
        return (
            self.words is None
            and (self.spends is None or self.spends.fine is not None)
            and (self.counts is None or self.counts.named)
            and (self.starts_preferred is None or self.starts_preferred.named)
        )

    def sharing(self) -> tuple[frozenset[frozenset[str]], frozenset[frozenset[str]]]:
        """The pairs of PERSONs that this WANT asks to share a place, and those it asks not to.

        Each pair is a PERSON for whom it is a must, or a must-not, and a PERSON it names.
        Nobody is paired with themselves.
        """
        return (
            frozenset(
                frozenset((holder, other))
                for holder in self.musts
                for other in self.shares_with
                if other != holder
            ),
            frozenset(
                frozenset((holder, other))
                for holder in self.must_nots
                for other in self.shares_with
                if other != holder
            ),
        )


type Moving = tuple[str, int]
"""A time that moves with the plan: the OPTION from whose start it counts, and how many
seconds after that start it comes, below zero for before."""


@dataclass(frozen=True)
class Run:
    """How a FILE writes a window that repeats: every ``every``, a length of time that counts
    days as a time stated from another moment does, until a time. The window stands for its
    ``copies`` copies, and this one is copy ``copy``, from 0: each of its times moved by that
    length so many times."""

    every: str
    copy: int
    copies: int


# The most copies that one window that repeats stands for.
MOST_COPIES = 10_000


@dataclass(frozen=True)
class Window:
    """A stretch of time in which an OPTION can happen.

    The OPTION starts no earlier than ``earliest`` and no later than ``latest``, and it is
    over by ``ends_by``. None: the window sets no such limit. It states at least one of them.
    ``run`` says which copy it is of a window that the FILE writes once and that repeats.
    """

    earliest: int | None = None
    latest: int | None = None
    ends_by: int | None = None
    # How the FILE states each of the three where it counts it from another moment, in the
    # same order. Its time is worked out where the FILE fixes that moment.
    counted: tuple[Counted | None, Counted | None, Counted | None] = (None, None, None)
    # Each of the three that moves with the plan, in the same order: the OPTION from whose
    # start each plan counts it, and how many seconds after that start it comes, below zero
    # for before. Its time above is then None.
    moves: tuple[Moving | None, Moving | None, Moving | None] = (None, None, None)
    run: Run | None = None

    def moving(self) -> bool:
        """Whether a time of this window moves with the plan."""
        return self.moves != (None, None, None)


@dataclass(frozen=True)
class Start:
    """A FACT: when an OPTION can start.

    ``at`` is its fixed start. None: the planners choose when it starts. With ``windows``,
    they choose it so that the OPTION happens inside one of them, and the FILE's order of
    the windows is kept.
    """

    id: str
    option: str
    at: int | None  # None: at a time the planners choose
    windows: tuple[Window, ...] = ()
    # How the FILE states the fixed start where it counts it from another moment.
    counted: Counted | None = None

    def times(self) -> list[int]:
        """Every time that this FACT states, in its order. A time that moves with the plan is
        none of them."""
        stated = [self.at, *(t for w in self.windows for t in (w.earliest, w.latest, w.ends_by))]
        return [moment for moment in stated if moment is not None]

    def moving(self) -> bool:
        """Whether a time of a window of this FACT moves with the plan."""
        return any(window.moving() for window in self.windows)


@dataclass(frozen=True)
class Duration:
    """A FACT: how long an OPTION or a WAY takes.

    CONTINGENT means the world decides in the range. CONTROLLABLE means the planners choose
    in the range. Only a CONTROLLABLE range can leave an end out: then ``shortest`` is 0, or
    ``longest`` is None. ``option`` holds the id of the OPTION or of the WAY. Ids are unique
    across the FILE.
    """

    id: str
    option: str
    shortest: int
    longest: int | None
    contingent: bool
    controllable: bool = False

    def in_a_plan(self) -> tuple[int, int]:
        """The least and the most that a plan has to hold with.

        The planners choose a CONTROLLABLE duration, and a plan takes its shortest value: a
        shorter duration is never harder, except for whether the OPTION is over before a time
        that a WANT states, and for whether a PERSON spends long enough in such OPTIONs. So both
        are that value, and the checkers let an OPTION that such a WANT might count take longer
        where the plan needs it. The world chooses in a
        CONTINGENT range, so a plan has to hold from its shortest value to its longest.
        """
        if self.controllable or self.longest is None:
            return self.shortest, self.shortest
        return self.shortest, self.longest


@dataclass(frozen=True)
class End:
    """A FACT: the OPTION ends at exactly this time.

    An OPTION ends at its start plus its duration. So a fixed end stands in for one of the
    two: a FILE states a fixed start with it, or an exact duration, and the other follows.
    """

    id: str
    option: str
    at: int
    # How the FILE states the end where it counts it from another moment.
    counted: Counted | None = None


@dataclass(frozen=True)
class Untimed:
    """A FACT about when an OPTION starts or ends, or about the span of a COMPLETE set of
    travel, that counts a time from a moment that the FILE does not fix. ``fact`` has each of
    its times that the FILE fixes worked out. ``waits`` holds how it counts each time that
    nobody knows yet."""

    fact: Fact
    waits: tuple[Counted, ...]


@dataclass(frozen=True)
class Tied:
    """A FACT about when an OPTION starts or ends whose time moves with the plan: it counts by
    hours, minutes and seconds from the start of another OPTION that the FILE does not fix, or
    from the end of one with an exact duration. A fixed end is of an OPTION with an exact
    duration. In each plan in which both OPTIONs happen, ``option`` starts ``seconds`` after
    ``to`` starts, or before it where the number is below zero. In a plan in which ``to`` does
    not happen, nobody knows when ``option`` starts."""

    fact: Start | End
    option: str
    to: str
    seconds: int


@dataclass(frozen=True)
class Cutoff:
    """A FACT: how long before an OPTION starts each PERSON must reach its PLACE."""

    id: str
    option: str
    margin: int


@dataclass(frozen=True)
class Complete:
    """A FACT: the FILE lists every OPTION and WAY that goes straight from one PLACE to another.

    A PLACE that is None stands for every PLACE. An end of the span that counts from a moment
    that the FILE does not fix is None. Where it moves with the plan, ``moves`` gives the
    OPTION from whose start it counts and how many seconds after that start it comes, for each
    end in turn.
    """

    id: str
    origin: str | None
    destination: str | None
    earliest: int | None  # the span of starting times the FACT covers, both ends included
    latest: int | None
    # How the FILE states each end of the span where it counts it from another moment.
    counted: tuple[Counted | None, Counted | None] = (None, None)
    moves: tuple[Moving | None, Moving | None] = (None, None)

    def covers(self, origin: str, destination: str) -> bool:
        """Whether this FACT is about travel straight from one of these PLACEs to the other."""
        return self.origin in (None, origin) and self.destination in (None, destination)

    def fixed(self) -> tuple[int, int] | None:
        """The span where the FILE fixes both of its ends, or None where it does not."""
        if self.earliest is None or self.latest is None:
            return None
        return (self.earliest, self.latest)

    def span_in(self, starts: Mapping[str, int]) -> tuple[int, int] | None:
        """The span in a plan whose OPTIONs start at ``starts``: an end that moves with the
        plan is that long after the start of its OPTION. None where nobody knows an end: an
        OPTION that it counts from is not in the plan."""
        ends: list[int] = []
        for at, moves in zip((self.earliest, self.latest), self.moves, strict=True):
            if at is not None:
                ends.append(at)
            elif moves is not None and moves[0] in starts:
                ends.append(starts[moves[0]] + moves[1])
            else:
                return None
        return (ends[0], ends[1])


@dataclass(frozen=True)
class Satisfies:
    """A FACT: how fully an OPTION delivers what a WANT describes.

    ``degree`` is the DEGREE OF SATISFACTION, from 0 to 10. Zero says that the OPTION does not
    deliver it, and any value above zero says that it does.
    """

    id: str
    option: str
    want: str
    degree: int


@dataclass(frozen=True)
class Lock:
    """A DECISION: the TRIP includes this OPTION, and these PERSONs take part."""

    id: str
    option: str
    persons: tuple[str, ...]


@dataclass(frozen=True)
class FirstOf:
    """A DECISION: a LOCK that lists OPTIONs in order. The TRIP includes the first of them
    that is still possible, and these PERSONs take part.

    One is still possible where some ITINERARY that might work has these PERSONs in it,
    as ``answers.firsts_taken`` finds it. A search reads only LOCKs that name one OPTION, so
    a check first takes one OPTION for each such LOCK, and searches the FILE with a LOCK on it.
    """

    id: str
    options: tuple[str, ...]
    persons: tuple[str, ...]


@dataclass(frozen=True)
class CompleteFor:
    """A FACT: the FILE states every OPTION that SATISFIES this WANT.

    Each one is listed, with a FACT that it SATISFIES the WANT. So an OPTION with no such FACT
    does not SATISFY it, and no OPTION outside the FILE does.
    """

    id: str
    want: str


@dataclass(frozen=True)
class TripStart:
    """A DECISION: when the TRIP starts. Nothing in an ITINERARY starts before this time.

    ``counted`` is the time as the FILE counts it from another moment, where it does. ``at``
    is None where the FILE does not fix that moment. Then ``moves`` gives the OPTION and the
    seconds after its start where the time moves with the plan, as for a time of a window.
    Otherwise it is None, and nobody knows the time yet.
    """

    id: str
    at: int | None
    counted: Counted | None = None
    moves: Moving | None = None


@dataclass(frozen=True)
class TripEnd:
    """A DECISION: when the TRIP ends. Nothing in an ITINERARY ends after this time.

    ``counted``, ``at`` and ``moves`` are as for ``TripStart``.
    """

    id: str
    at: int | None
    counted: Counted | None = None
    moves: Moving | None = None


@dataclass(frozen=True)
class Cap:
    """A DECISION: the TRIP spends at most this much from a BUDGET, in the currency of the amount.

    The cap is for the whole TRIP, with what is already paid.
    """

    id: str
    budget: str
    limit: Money


@dataclass(frozen=True)
class PersonCap:
    """A DECISION: at most this much of what the TRIP buys is this PERSON's cost, in the
    currency of the amount, whichever BUDGET pays.

    The cap is for the whole TRIP, with what is already paid. A ``Split`` says how much of a
    purchase is each PERSON's cost.
    """

    id: str
    person: str
    limit: Money


@dataclass(frozen=True)
class Split:
    """A DECISION: how the price of a purchase is shared among PERSONs as their cost.

    ``of`` is the BOOKING or the OFFER it is about, or None for every purchase that no split
    of its own names. ``parts`` gives each PERSON it names and their parts of the whole, in
    the order written, and is empty where it shares the price evenly among the PERSONs the
    purchase is for.
    """

    id: str
    of: str | None
    parts: tuple[tuple[str, int], ...] = ()

    @property
    def evenly(self) -> bool:
        """Whether it shares the price evenly among the PERSONs the purchase is for."""
        return not self.parts


@dataclass(frozen=True)
class StartsFrom:
    """A FACT: where a PERSON starts from. The PERSON's path begins at this PLACE."""

    id: str
    person: str
    place: str


@dataclass(frozen=True)
class Availability:
    """A FACT about whether the OPTION can still happen on this TRIP."""

    id: str
    option: str
    unavailable: bool


@dataclass(frozen=True)
class NeedsRight:
    """A FACT: whether a PERSON needs a right to take part in an OPTION."""

    id: str
    option: str
    needed: bool


@dataclass(frozen=True)
class Payment:
    """One payment of a BOOKING: its whole price, or one of the parts that add up to it.

    ``budget`` is the BUDGET the money came from, and ``by`` the PERSON who paid. None: nobody
    knows. ``outside`` says that the money came from none of the FILE's BUDGETs: then it has
    no ``budget``, and ``money`` can be None, where the FILE does not state the amount. Any
    other payment states its amount.

    A payment that is still to pay states when it is due: ``due`` is that moment, and
    ``due_counted`` how the FILE counts it from another moment, where it does. ``due`` is None
    where nobody knows that moment yet. It counts as every payment does.
    """

    money: Money | None
    budget: str | None = None
    by: str | None = None
    outside: bool = False
    due: int | None = None
    due_counted: Counted | None = None

    @property
    def still_to_pay(self) -> bool:
        """Whether the FILE says that this payment is still to pay, and when it is due."""
        return self.due is not None or self.due_counted is not None

    @property
    def unknown_source(self) -> bool:
        """Whether nobody knows which BUDGET the money came from: one of the FILE or none."""
        return self.budget is None and not self.outside


@dataclass(frozen=True)
class Counted:
    """A time that a FILE states as a length of time before or after another moment of it.

    ``length`` is the length as the FILE writes it, such as P2D or PT48H: ``days`` days on
    the clock of the moment it counts from, then ``seconds`` exactly. ``after`` says that the
    time comes after that moment, and False that it comes before it. ``moment`` is "start" or
    "end", of the OPTION ``option``, or "purchase", with no OPTION: when the BOOKING was
    made, or the place of the OFFER is bought.
    """

    length: str
    days: int
    seconds: int
    after: bool
    moment: str
    option: str | None = None

    def counted_from(self, moment: int, zone: str) -> int:
        """The time this long before or after a moment, whose clock is that of a time zone.

        The days go by on that clock, and the time of day stays: where the clocks skip it, it
        is read with the offset that they had just before the skip, and where they show it
        twice, it is the first. Hours, minutes and seconds are exact. Raises Unwritable where
        the time is outside the years 0001 to 9999.
        """
        sign = 1 if self.after else -1
        if self.days:
            there = local(moment, zone)
            clock = there.hour * 3600 + there.minute * 60 + there.second
            moment = moment_on(there.toordinal() + sign * self.days, clock, zone)
        found = moment + sign * self.seconds
        if not _FIRST_TIME <= found <= _LAST_TIME:
            raise Unwritable(f"a time {found} seconds from 1970 is outside the years 0001 to 9999")
        return found


def counted(text: str) -> tuple[int, int]:
    """A length of time that counts days: the days, and the hours, minutes and seconds as
    whole seconds."""
    parts = _OFFSET.fullmatch(text)
    if parts is None:
        raise ValueError(text)
    days, hours, minutes, seconds = (int(part or 0) for part in parts.groups())
    return days, hours * 3600 + minutes * 60 + seconds


@dataclass(frozen=True)
class Term:
    """What cancelling a BOOKING costs from one time on, until the next term. Or what the
    seller charges for a change to it. An OFFER states terms in the same way, for a place of
    it once it is bought.

    ``since`` is that time. None: from when the BOOKING was made, or the place bought, or a
    time that nobody knows yet. ``counted`` is how the FILE states the time where it states
    it as a length of time before or after another moment: then ``since`` is the time that
    comes out, or None where the FILE does not fix that moment. ``moves`` gives the OPTION and
    the seconds after its start where the time moves with the plan: each plan that has the
    OPTION gives it.
    ``costs`` is what the holder loses by cancelling, or the fee for a change: one amount for
    each currency, all of them together, with no amount of nothing among them. So an empty
    tuple says that it costs nothing. None: nobody has said what it costs while the term
    holds.

    ``refused`` says that the term states that the seller accepts no cancellation, or no
    change, while it holds. Such a term states no cost. Any other term leaves open whether
    the seller accepts one, unless it states a cost.
    """

    since: int | None
    costs: tuple[Money, ...] | None
    refused: bool = False
    counted: Counted | None = None
    moves: Moving | None = None

    @property
    def from_purchase(self) -> bool:
        """Whether the term holds from when the BOOKING was made, or the place bought: a first
        term that leaves out when it starts."""
        return self.since is None and self.counted is None

    @property
    def unknown(self) -> bool:
        """Whether nobody knows yet when the term starts: it counts from a moment that the
        FILE does not fix."""
        return self.since is None and self.counted is not None


@dataclass(frozen=True)
class Booking:
    """A FACT: a BOOKING. It secures a right to each of its OPTIONs for each PERSON it covers.

    ``options`` are its OPTIONs in the order the FILE states them: one, or several bought
    together, such as two nights of one stay. ``paid`` is what it paid for all of them: its
    whole price, in one payment or in parts that add up to it, in the order the FILE states
    them. None: nobody knows. ``objects`` are the OBJECTs it covers: it gives a right for
    each of them where one of its OPTIONs needs one. ``cancelling``
    holds its terms for cancelling, in the order of time. Empty: it states none.
    ``changing`` holds its terms for changing in the same way: what the seller charges for a
    change. ``made`` is when the BOOKING was made: when it was bought. None: nobody has said.
    """

    id: str
    options: tuple[str, ...]
    covers: tuple[str, ...]
    paid: tuple[Payment, ...] | None = None
    objects: tuple[str, ...] = ()
    cancelling: tuple[Term, ...] = ()
    changing: tuple[Term, ...] = ()
    made: int | None = None

    def charged(self, budget: str, currency: str) -> int:
        """What its payments that name this BUDGET paid in this currency, in ten-thousandths."""
        return sum(
            part.money.units
            for part in self.paid or ()
            if part.budget == budget and part.money is not None and part.money.currency == currency
        )

    def unnamed(self, currency: str) -> int:
        """What its payments whose BUDGET nobody knows paid in this currency, in
        ten-thousandths. A payment from none of the FILE's BUDGETs is not one of them."""
        return sum(
            part.money.units
            for part in self.paid or ()
            if part.unknown_source and part.money is not None and part.money.currency == currency
        )

    def terms(self, kind: str) -> tuple[Term, ...]:
        """Its terms of one kind, "cancelling" or "changing", in the order of time."""
        return self.changing if kind == "changing" else self.cancelling

    def moving(self, lengths: Mapping[str, Duration]) -> Booking:
        """The same BOOKING, with the times of its terms that move with the plan worked out
        from these lengths of OPTIONs."""
        return replace(
            self,
            cancelling=_terms_moving(self.cancelling, lengths),
            changing=_terms_moving(self.changing, lengths),
        )


@dataclass(frozen=True)
class Offer:
    """A FACT: an OFFER. Rights to its ``options`` can still be bought, one for each place.

    One place gives a right to each of the ``options``: one OPTION, or several that are sold
    together. ``price`` is what one place costs, for all of them. None: nobody knows. An
    OFFER that names no OBJECT is for PERSONs: each place is a right for one PERSON to take
    part. An OFFER for one OPTION that names ``objects`` is for them: each place is a right
    that covers any one of those OBJECTs, and no PERSON takes it. ``expires`` is when it
    expires: its places can be bought before that time, and no longer at it. None: nobody has
    said when it expires, or nobody knows yet. ``opens`` is when it goes on sale: its places
    can be bought from that time, and not before it. None: they can be bought already, or
    nobody knows yet. A place has to be on sale by first use. The counted times hold
    either time where the FILE states it as a length of time from another moment: where the
    FILE does not fix that moment, the time is None, and nobody knows it yet. Then
    ``expires_moves`` and ``opens_moves`` give the OPTION and the seconds after its start
    where the time moves with the plan, as a time of a window does: each plan that has the
    OPTION gives the time.

    ``holds`` is how many PERSONs one place of an OFFER for PERSONs holds: a room for two.
    Each PERSON who shares a place has a right from it, and ``price`` is for the place. The
    PERSONs who share a place of an OFFER for several OPTIONs are the same in each of them.

    ``cancelling`` and ``changing`` hold the terms that come with a place once it is bought,
    in the order of time, as a BOOKING holds its own. A first term with no time holds from
    when the place is bought. Empty: the OFFER states none. They change no answer.
    """

    id: str
    options: tuple[str, ...]
    places: int
    price: Money | None = None
    objects: tuple[str, ...] = ()
    expires: int | None = None
    holds: int = 1
    cancelling: tuple[Term, ...] = ()
    changing: tuple[Term, ...] = ()
    opens: int | None = None
    expires_counted: Counted | None = None
    opens_counted: Counted | None = None
    expires_moves: Moving | None = None
    opens_moves: Moving | None = None

    def terms(self, kind: str) -> tuple[Term, ...]:
        """Its terms of one kind, "cancelling" or "changing", in the order of time."""
        return self.changing if kind == "changing" else self.cancelling

    def moving(self, lengths: Mapping[str, Duration]) -> Offer:
        """The same OFFER, with the times that move with the plan worked out from these
        lengths of OPTIONs: a time that counts from the end of an OPTION moves only where its
        length is exact."""
        return replace(
            self,
            expires_moves=None
            if self.expires is not None
            else _moving(self.expires_counted, lengths),
            opens_moves=None if self.opens is not None else _moving(self.opens_counted, lengths),
            cancelling=_terms_moving(self.cancelling, lengths),
            changing=_terms_moving(self.changing, lengths),
        )


@dataclass(frozen=True)
class CompleteRights:
    """A FACT: the rights to an OPTION for the PERSONs are COMPLETE.

    The BOOKINGs in the FILE secure every right for a PERSON to take part in it that anybody
    on the TRIP holds. Nobody on the TRIP can get another, except by a place of an OFFER
    that the FACT names in ``offers``. Those are all the OFFERs the FILE has for the OPTION.
    The FACT says nothing of a right for an OBJECT.
    """

    id: str
    option: str
    offers: tuple[str, ...] = ()


@dataclass(frozen=True)
class CompleteRightsFor:
    """A FACT: the rights to an OPTION for one OBJECT are COMPLETE.

    The BOOKINGs in the FILE that cover the OBJECT secure every right to the OPTION that
    covers it. Nobody on the TRIP can get another, except by a place of an OFFER that the
    FACT names in ``offers``. Those are all the OFFERs the FILE has for the OPTION that name
    the OBJECT. The FACT says nothing of a right for a PERSON, or for another OBJECT.
    """

    id: str
    option: str
    object: str
    offers: tuple[str, ...] = ()


@dataclass(frozen=True)
class Has:
    """A FACT: whether a PERSON has a CAPABILITY."""

    id: str
    person: str
    capability: str
    has: bool


@dataclass(frozen=True)
class Requires:
    """A FACT: whether an OPTION requires a CAPABILITY, and of whom.

    ``of`` is "one" where a PERSON who takes part has to have it, "each" where every PERSON
    who takes part has to, and "none" where the OPTION does not require it.
    """

    id: str
    option: str
    capability: str
    of: str


@dataclass(frozen=True)
class CompleteRequires:
    """A FACT: the FILE states every one of its OPTIONs that requires this CAPABILITY.

    Each has a FACT that it does. So an OPTION of the FILE with no FACT about the CAPABILITY
    does not require it.
    """

    id: str
    capability: str


@dataclass(frozen=True)
class ObjectStarts:
    """A FACT: where an OBJECT is when the TRIP starts.

    A PERSON has it, or it lies at a PLACE: one of the two is stated, and the other is None.
    """

    id: str
    object: str
    person: str | None = None
    place: str | None = None


@dataclass(frozen=True)
class RequiresObject:
    """A FACT: whether an OPTION requires an OBJECT.

    Where it does, the OBJECT is at hand just before the OPTION starts: it lies at the PLACE
    where the OPTION starts, or a PERSON who takes part has it.
    """

    id: str
    option: str
    object: str
    needed: bool


@dataclass(frozen=True)
class RefusesObject:
    """A FACT: whether an OPTION refuses an OBJECT.

    Where it does, no PERSON has the OBJECT while they take part in the OPTION: nobody who
    takes part has it just before the OPTION starts, and it is not handed over in the OPTION.
    """

    id: str
    option: str
    object: str
    refused: bool


@dataclass(frozen=True)
class WithObject:
    """A FACT: what an OPTION does with an OBJECT.

    ``does`` is "hands_over" where a PERSON who takes part can have the OBJECT from the start
    of the OPTION, if it is at hand. It is "keeps" where the OBJECT lies at the PLACE where the
    OPTION starts from then on, if a PERSON who takes part has it. It is "carries" where the
    OBJECT can be carried in the OPTION, if it is at hand: then it is in the OPTION from its
    start, and lies at the PLACE where the OPTION ends from its end. It is "nothing" where the
    OPTION leaves the OBJECT alone.
    """

    id: str
    option: str
    object: str
    does: str


@dataclass(frozen=True)
class NeedsRightFor:
    """A FACT: whether an OPTION needs a right for an OBJECT.

    Where it does, a right that covers the OBJECT is needed if a PERSON who takes part has
    the OBJECT just before the OPTION starts, if it is handed over in the OPTION, or if it
    is carried in the OPTION.
    """

    id: str
    option: str
    object: str
    needed: bool


@dataclass(frozen=True)
class CompleteNeedsRightFor:
    """A FACT: the FILE states every one of its OPTIONs that needs a right for this OBJECT.

    Each has a FACT that it does. So an OPTION of the FILE with no FACT about that needs no
    right for it.
    """

    id: str
    object: str


@dataclass(frozen=True)
class CompleteRequiresObject:
    """A FACT: the FILE states every one of its OPTIONs that requires this OBJECT.

    Each has a FACT that it does. So an OPTION of the FILE with no FACT about that does not
    require it.
    """

    id: str
    object: str


@dataclass(frozen=True)
class CompleteTransfers:
    """A FACT: the FILE states every OPTION that hands this OBJECT over, keeps it or carries it.

    Each is in the FILE, with a FACT that says so. So an OPTION of the FILE with no FACT about
    that leaves the OBJECT alone, and nothing outside the FILE transfers it.
    """

    id: str
    object: str


@dataclass(frozen=True)
class Now:
    """A FACT: the time now. A report treats this time as now, and says so."""

    id: str
    at: int


@dataclass(frozen=True)
class KnownFrom:
    """A FACT: the first time at which anybody can know something about an OPTION.

    ``what`` is "start", "duration" or "cutoff", as an unknown FACT about an OPTION is named.
    Nobody can find the answer out before ``at``. ``counted`` is how the FILE states that time
    where it counts from another moment. Where the FILE does not fix that moment, ``at`` is
    None: nobody knows the time yet, or it moves with the plan. Then ``moves`` gives the
    OPTION and the seconds after its start where it moves: each plan that has the OPTION
    gives the time.
    """

    id: str
    option: str
    what: str
    at: int | None
    counted: Counted | None = None
    moves: Moving | None = None

    def moving(self, lengths: Mapping[str, Duration]) -> KnownFrom:
        """The same FACT, with a time that moves with the plan worked out from these lengths of
        OPTIONs."""
        return replace(self, moves=None if self.at is not None else _moving(self.counted, lengths))


@dataclass(frozen=True)
class Rate:
    """A FACT: what one of ``currency`` is worth in ``into``, exactly. A WANT to spend less in
    ``into`` counts a price in ``currency`` at it. It says nothing of the other way, and
    nothing else converts: no cap and no answer of the COMPILER turns on it."""

    id: str
    currency: str
    into: str
    worth: Decimal


type Fact = (
    Start
    | Duration
    | End
    | Cutoff
    | Complete
    | Satisfies
    | CompleteFor
    | StartsFrom
    | Availability
    | NeedsRight
    | Booking
    | Offer
    | CompleteRights
    | Has
    | Requires
    | CompleteRequires
    | ObjectStarts
    | RequiresObject
    | RefusesObject
    | WithObject
    | CompleteRequiresObject
    | CompleteTransfers
    | NeedsRightFor
    | CompleteNeedsRightFor
    | CompleteRightsFor
    | Now
    | KnownFrom
    | Rate
)
type Decision = Lock | FirstOf | TripStart | TripEnd | Cap | PersonCap | Split


@dataclass(frozen=True)
class Found:
    """When a FACT was found out, and where from.

    ``at`` is a moment. ``url`` is a web address, ``person`` a PERSON of the FILE who said it,
    and ``text`` words: each None where the FACT does not give it.
    """

    fact: str
    at: int
    url: str | None = None
    person: str | None = None
    text: str | None = None
    evidence: str | None = None


@dataclass(frozen=True)
class Outranked:
    """A FACT that a FACT found out later about the same thing outranks, with the id of the
    FACT about that thing that holds, or a FACT that others replace, with the id of the first
    of them and the ids of all of them, in the FILE's order. Both stay in the FILE."""

    fact: Fact
    by: str
    replaced_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class Stated:
    """Who stated what a WANT is about, and when: ``by`` is a PERSON of the FILE, and ``at`` a
    moment."""

    want: str
    by: str
    at: int


@dataclass(frozen=True)
class Held:
    """One entry of a WANT's holders: the DEGREE OF WANT of ``person``, which ``by`` stated at
    the moment ``at``. ``entry`` is its place among the WANT's holders, from 0."""

    want: str
    entry: int
    person: str
    degree: int | str
    by: str
    at: int


@dataclass(frozen=True)
class Replaced:
    """A WANT that another WANT replaces, with the ids of the WANTs that replace it, and what is
    about it alone: the FACTs about it, and the WANTs with a limit or to spend less that name it.
    All of them stay in the FILE."""

    want: Want
    by: tuple[str, ...]
    facts: tuple[Fact, ...] = ()
    wants: tuple[Want, ...] = ()


@dataclass(frozen=True)
class ReplacedRecord:
    """A PERSON, PLACE, OPTION, WAY, BUDGET, CAPABILITY or OBJECT that another of its kind
    replaces: its id, its kind as the FILE names its list of them in the singular, the ids of
    the records that replace it, and the ids of the records read without it that come under it,
    in the order of the report. All of them stay in the FILE."""

    record: str
    kind: str
    by: tuple[str, ...]
    records: tuple[str, ...] = ()


@dataclass(frozen=True)
class Restated:
    """An entry of a WANT's holders that an entry stated later for the same PERSON outranks,
    with the entry that holds. Both stay in the FILE."""

    entry: Held
    by: Held


@dataclass(frozen=True)
class Ranking:
    """A DECISION: how one PERSON ranks the WANTs they hold, most important first.

    Each place of ``order`` holds the id of one WANT, or of several that weigh the same for
    the PERSON. It lists each WANT at most once, and only WANTs that the PERSON holds as a
    must, a must-not, a like or a dislike. The COMPILER never reads it: the OPTIMIZER weighs
    the PERSON's WANTs by it.
    """

    id: str
    person: str
    order: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Days:
    """The days of a WANT for each day: the dates whose stretch lies wholly within the TRIP.

    ``first`` is the number of the first of them, as ``day_of`` gives it, and ``count`` how
    many there are, one after another. ``on`` gives the day on which each OPTION counts, for
    each OPTION that counts on one of them: every start that it can take lies within that
    day's stretch.
    """

    first: int
    count: int
    on: dict[str, int]


# What a plan delivers of a WANT: a DEGREE OF SATISFACTION from 0 to 10, which is a whole
# number but for a WANT for each day, where it is the mean over the WANT's days.
type Degree = int | Fraction


@dataclass(frozen=True)
class PlanSeen:
    """One plan of a choice, for one PERSON alone, as they saw it when they chose.

    ``options`` are the OPTIONs it has them in, in the order of the choice. ``delivers`` gives
    the DEGREE OF SATISFACTION that it delivered to them of each WANT it lists. It delivered
    nothing of a WANT it does not list.
    """

    options: tuple[str, ...]
    delivers: tuple[tuple[str, Degree], ...]

    def degree(self, want: str) -> Degree:
        """The DEGREE OF SATISFACTION that the plan delivered of a WANT: 0 where it lists none.

        For a WANT for each day, it is the mean over the WANT's days, and can be a fraction.
        """
        return next((degree for each, degree in self.delivers if each == want), 0)


@dataclass(frozen=True)
class Choice:
    """A DECISION: which of two plans one PERSON chose, for themselves alone.

    ``chose`` is the plan they chose, and ``over`` the plan they chose it over. The COMPILER
    never reads it: the OPTIMIZER weighs the PERSON's WANTs by it.
    """

    id: str
    person: str
    chose: PlanSeen
    over: PlanSeen


@dataclass(frozen=True)
class Made:
    """Who made a DECISION, and when: ``by`` is a PERSON of the FILE, and ``at`` a moment."""

    decision: str
    by: str
    at: int


@dataclass(frozen=True)
class GoingAhead:
    """A DECISION: one PERSON, ``by``, decides at the time ``at`` that the TRIP goes ahead
    without input that another PERSON, ``person``, has not given.

    ``unranked`` names the WANTs that ``person`` held and had not ranked: the TRIP goes ahead
    without their ranking of them. Where it names none, ``person`` held no WANT: the TRIP goes
    ahead without their saying what they want. The COMPILER never reads it, and neither
    does the OPTIMIZER's ranking: its report lists these gaps as gone ahead without, not as
    open, for as long as they last. ``since`` holds the ids of the rankings and choices of
    ``person`` that hold and are made after it: what they have said since. Where there is one,
    the TRIP goes ahead without nothing.
    """

    id: str
    person: str
    by: str
    at: int
    unranked: tuple[str, ...] = ()
    since: tuple[str, ...] = ()


@dataclass(frozen=True)
class Variant:
    """A VARIANT: a named what-if version of the TRIP, defined by its PINs.

    A VARIANT is not written in the FILE. It comes with a question about the FILE, as
    ``asking`` reads it. Each PIN is a LOCK that applies only inside the VARIANT, with an id of
    its own. The COMPILER checks the VARIANT as the TRIP with each PIN as one more LOCK. It
    changes nothing of the TRIP's own answer, or of another VARIANT's.
    """

    id: str
    name: str
    pins: tuple[Lock, ...]


@dataclass(frozen=True)
class Undoing:
    """A DECISION: it undoes another DECISION of the FILE, by its id. With ``replaces``, it is
    a DECISION of the same kind that replaces the other, and holds itself.

    ``why`` is the reason, in words. None: it states none. One that undoes or replaces a LOCK
    states it.
    """

    id: str
    undoes: str
    why: str | None = None
    replaces: bool = False


@dataclass(frozen=True)
class Undone:
    """A DECISION that is undone, with the DECISION that undoes or replaces it. Both stay in
    the FILE."""

    decision: Decision | Ranking | Choice | GoingAhead
    by: Undoing


@dataclass(frozen=True)
class File:
    """One TRIP as the FILE records it. Every tuple keeps the FILE's order."""

    persons: tuple[Person, ...]
    places: tuple[Place, ...]
    options: tuple[Option, ...]
    ways: tuple[Way, ...]
    wants: tuple[Want, ...]
    facts: tuple[Fact, ...]
    # The DECISIONs that hold: those that no DECISION undoes. A FILE is read as if a DECISION
    # that is undone had never been made, so everything that asks what was decided reads these.
    decisions: tuple[Decision, ...]
    # The time zone that reports show times in: that of the first time in the FILE, leaving
    # out the time now unless the FILE states no other time.
    zone: str = "UTC"
    budgets: tuple[Budget, ...] = ()
    capabilities: tuple[Capability, ...] = ()
    objects: tuple[Object, ...] = ()
    # Each DECISION that is undone, with the one that undoes it, in the order of those that undo.
    undone: tuple[Undone, ...] = ()
    # What PERSONs have said of how much they want things: the rankings and the choices that
    # hold, in the order in which they were made. They are DECISIONs, but the COMPILER never
    # reads them, so they are kept apart from those that it reads.
    said: tuple[Ranking | Choice, ...] = ()
    # Every id of the FILE, of each record, those that are undone among them.
    ids: frozenset[str] = frozenset()
    # The VARIANTs asked about with the FILE, in the order asked, as ``asking`` gives them. The
    # FILE holds none: they come with the question, and a PIN asks nothing of the TRIP.
    variants: tuple[Variant, ...] = ()
    # Obligations still in force after their OPTION or another record was replaced.
    reconcile: tuple[str, ...] = ()
    # A replaced OPTION kept for an obligation, or one supposed UNAVAILABLE.
    excluded: frozenset[str] = frozenset()
    # The DECISIONs to go ahead without a PERSON's input that hold, in the FILE's order, kept
    # apart as the rankings are.
    going_ahead: tuple[GoingAhead, ...] = ()
    # Who made each DECISION, and when, those that are undone among them, in the FILE's order.
    made: tuple[Made, ...] = ()
    # When each FACT was found out, and where from, those that are outranked among them, in
    # the FILE's order.
    found: tuple[Found, ...] = ()
    # Each FACT that a FACT found out later about the same thing outranks, in the FILE's
    # order. A FILE is read as if it had never been stated, so ``facts`` leaves it out.
    outranked: tuple[Outranked, ...] = ()
    # Each FACT about when an OPTION starts or ends, or about the span of a COMPLETE set of
    # travel, that counts a time from a moment that the FILE does not fix, in the FILE's
    # order. Nobody knows that time yet, so ``facts`` leaves it out: the FILE is read as if it
    # did not state it.
    untimed: tuple[Untimed, ...] = ()
    # Each FACT about when an OPTION starts or ends whose time moves with the plan, in the
    # FILE's order. It ties the start of its OPTION to another's, and states it nowhere else,
    # so ``facts`` leaves it out.
    tied: tuple[Tied, ...] = ()
    # Who stated each WANT, and when, in the FILE's order.
    stated: tuple[Stated, ...] = ()
    # Each entry of the WANTs' holders, those that are outranked among them, in the FILE's
    # order.
    held: tuple[Held, ...] = ()
    # Each entry of a WANT's holders that an entry stated later for the same PERSON outranks,
    # in the FILE's order. A FILE is read as if it had never been stated, so ``wants`` gives
    # each PERSON the DEGREE OF WANT of the entry that holds.
    restated: tuple[Restated, ...] = ()
    # Each WANT that another replaces, in the FILE's order, with what is about it alone. A FILE
    # is read as if none of them had been stated, so ``wants`` and ``facts`` leave them out.
    replaced: tuple[Replaced, ...] = ()
    # The FACTs that a question about the TRIP adds where the rules settle what they say, by
    # id: an OPTION that counts on another day does not SATISFY a WANT asked of one day. They
    # are no records, so no conflict takes them out. The FILE holds none.
    settled: frozenset[str] = frozenset()
    # The time zone in which each FACT and DECISION writes the first time it states, by its id:
    # the clocks on which its times are shown. A time at which a record was made, found out or
    # stated is none of these.
    stated_in: Mapping[str, str] = field(default_factory=dict[str, str])
    # For each FACT or DECISION that counts a time from a fixed moment, the FACTs that
    # supplied that moment. They can themselves count from another moment.
    time_sources: Mapping[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])
    # Each PERSON, PLACE, OPTION, WAY, BUDGET, CAPABILITY and OBJECT that another of its kind
    # replaces, with the records read without it: those that name it, or name a record read
    # without it. A FILE is read as if none of them had been stated, so every other field
    # leaves them out but ``ids``.
    replaced_records: tuple[ReplacedRecord, ...] = ()
    # The FILE read with every record, where some are read without: the words of those come
    # from it. None where it is read with every record.
    as_written: File | None = None

    def zones_of(self, option: str) -> tuple[str | None, str | None]:
        """The clocks on which this OPTION starts and ends: the time zone of the FACT about its
        start, and of the FACT about its end. Where only one of them writes a time, both are
        its zone. None where neither does."""
        start, end = self.start(option), self.end(option)
        starts = None if start is None else self.stated_in.get(start.id)
        ends = None if end is None else self.stated_in.get(end.id)
        return starts or ends, ends or starts

    @property
    def locks(self) -> tuple[Lock, ...]:
        """The LOCKs that name one OPTION among the DECISIONs, in the FILE's order."""
        return tuple(each for each in self.decisions if isinstance(each, Lock))

    @property
    def firsts(self) -> tuple[FirstOf, ...]:
        """The LOCKs that list OPTIONs in order among the DECISIONs, in the FILE's order."""
        return tuple(each for each in self.decisions if isinstance(each, FirstOf))

    def taking(self, taken: Mapping[str, str]) -> File:
        """The FILE with each LOCK that lists OPTIONs, and that ``taken`` names by its id, as a
        LOCK on the OPTION that ``taken`` gives it, with the same id and PERSONs."""
        decisions = tuple(
            Lock(each.id, taken[each.id], each.persons)
            if isinstance(each, FirstOf) and each.id in taken
            else each
            for each in self.decisions
        )
        return replace(self, decisions=decisions)

    @property
    def rankings(self) -> tuple[Ranking, ...]:
        """The rankings that hold, in the FILE's order."""
        return tuple(each for each in self.said if isinstance(each, Ranking))

    @property
    def choices(self) -> tuple[Choice, ...]:
        """The choices that hold, in the FILE's order."""
        return tuple(each for each in self.said if isinstance(each, Choice))

    def supposing(self, variant: Variant) -> File:
        """The TRIP as a VARIANT supposes it: each of its PINs is one more LOCK, after the
        DECISIONs that hold, with the id of the PIN.

        It has no VARIANT, and nothing that is undone, outranked or set aside: the report on the
        TRIP lists that once.
        """
        return replace(
            self,
            decisions=(*self.decisions, *variant.pins),
            variants=(),
            undone=(),
            outranked=(),
            untimed=(),
            restated=(),
            replaced=(),
        )

    def without_variants(self) -> File:
        """The TRIP alone: the FILE without its VARIANTs."""
        return replace(self, variants=()) if self.variants else self

    @cached_property
    def unavailable(self) -> frozenset[str]:
        """Keep notices separate from exclusions so that removing a FACT for a
        conflict check also removes its effect."""
        return self.excluded.union(
            f.option for f in self.facts if isinstance(f, Availability) and f.unavailable
        )

    def supposing_unavailable(
        self, ids: Iterable[str], between: tuple[str, str] | None = None
    ) -> File:
        """The TRIP with these OPTIONs and WAYs UNAVAILABLE: no ITINERARY has them.

        Each OPTION stays in the FILE, with every FACT about it, and can take no start. Each
        WAY is taken out, with the FACTs of how long it takes: in the worst case, no WAY that
        the FILE does not list takes its place. With ``between``, a PLACE and another, a WAY is
        UNAVAILABLE only from the first to the second: one that goes both ways still goes from
        the second to the first. It has no VARIANT, and nothing that is undone or outranked.
        """
        gone = frozenset(ids)
        options = gone & {option.id for option in self.options}
        ways: list[Way] = []
        for way in self.ways:
            if way.id not in gone:
                ways.append(way)
            elif between is not None and way.both_ways:
                # It still goes the other way.
                ends = (way.origin, way.destination)
                there, back = ends[::-1] if between == ends else ends
                ways.append(replace(way, origin=there, destination=back, both_ways=False))
        kept = {way.id for way in ways}
        return replace(
            self,
            ways=tuple(ways),
            facts=tuple(
                fact
                for fact in self.facts
                if not (isinstance(fact, Duration) and fact.option in gone - options - kept)
            ),
            excluded=self.excluded | options,
            variants=(),
            undone=(),
            outranked=(),
            untimed=(),
            restated=(),
            replaced=(),
        )

    def option(self, id: str) -> Option:
        return next(option for option in self.options if option.id == id)

    def first_option(self, fact: Booking | Offer) -> str:
        """The first of a BOOKING's or an OFFER's OPTIONs in the FILE's order of OPTIONs."""
        return min(fact.options, key=self._option_number.__getitem__)

    @cached_property
    def _option_number(self) -> dict[str, int]:
        return {option.id: number for number, option in enumerate(self.options)}

    @cached_property
    def complete_about(self) -> Mapping[tuple[str, str], frozenset[str]]:
        """For two PLACEs, one to go from and one to go to, the COMPLETE FACTs about travel
        straight between them, by id, where there are some: see ``Complete.covers``."""
        places = [place.id for place in self.places]
        found: dict[tuple[str, str], set[str]] = {}
        for fact in self.facts:
            if not isinstance(fact, Complete):
                continue
            for origin in places if fact.origin is None else [fact.origin]:
                for destination in places if fact.destination is None else [fact.destination]:
                    found.setdefault((origin, destination), set()).add(fact.id)
        return {pair: frozenset(ids) for pair, ids in found.items()}

    def way(self, id: str) -> Way:
        return next(way for way in self.ways if way.id == id)

    def start(self, option: str) -> Start | None:
        return self._start_of.get(option)

    @cached_property
    def anchors(self) -> frozenset[str]:
        """Each OPTION from whose start a time moves with the plan: the start of another OPTION
        that is tied to it, a time of a window, or when the TRIP starts or ends. So is each
        OPTION from whose start the expiry of an OFFER for another OPTION moves: in a plan
        without it, the OFFER might have expired."""
        windows = [
            window for fact in self.facts if isinstance(fact, Start) for window in fact.windows
        ]
        found = {moves[0] for window in windows for moves in window.moves if moves is not None}
        found |= {each.moves[0] for each in self.trip_moves() if each.moves is not None}
        found |= {
            moves[0]
            for offer in self.moving_offers
            if (moves := offer.expires_moves) is not None and set(offer.options) != {moves[0]}
        }
        return frozenset({*found, *(each.to for each in self.tied)})

    @cached_property
    def facts_read(self) -> tuple[Fact, ...]:
        """The FACTs that the COMPILER reads, in the FILE's order: those that hold, and those
        that tie the start of an OPTION to another's."""
        if not self.tied:
            return self.facts
        order = {each.fact: number for number, each in enumerate(self.found)}
        both = [*self.facts, *(each.fact for each in self.tied)]
        return tuple(sorted(both, key=lambda fact: order.get(fact.id, len(order))))

    def duration(self, option: str) -> Duration | None:
        return self._duration_of.get(option)

    def end(self, option: str) -> End | None:
        """The fixed end of this OPTION, if the FILE states one."""
        return self._end_of.get(option)

    def start_given(self, option: str) -> Start | None:
        """The start of this OPTION as the FILE gives it, or None where it gives none.

        That is the FACT about its start, where the FILE states one. An OPTION ends at its
        start plus its duration. So with a fixed end and an exact duration, it starts at
        its end less that duration: a fixed start, which the FACT about the end states.
        """
        start, duration, end = self.start(option), self.duration(option), self.end(option)
        if start is None and end is not None and duration is not None:
            return Start(end.id, option, end.at - duration.shortest)
        return start

    def duration_given(self, option: str) -> Duration | None:
        """How long this OPTION or WAY takes as the FILE gives it, or None where it gives none.

        That is the FACT about its duration, where the FILE states one. With a fixed end
        and a fixed start, an OPTION takes the time from one to the other: an exact
        duration, which the FACT about the end states.
        """
        start, duration, end = self.start(option), self.duration(option), self.end(option)
        if duration is None and end is not None and start is not None and start.at is not None:
            return Duration(end.id, option, end.at - start.at, end.at - start.at, contingent=False)
        return duration

    def cutoff(self, option: str) -> Cutoff | None:
        return self._cutoff_of.get(option)

    @cached_property
    def _start_of(self) -> dict[str, Start]:
        """The start of each OPTION that has one stated, looked up once."""
        return {fact.option: fact for fact in self.facts if isinstance(fact, Start)}

    @cached_property
    def _duration_of(self) -> dict[str, Duration]:
        """How long each OPTION and WAY takes, where the FILE says, looked up once."""
        return {fact.option: fact for fact in self.facts if isinstance(fact, Duration)}

    @cached_property
    def _end_of(self) -> dict[str, End]:
        """The fixed end of each OPTION that has one stated, looked up once."""
        return {fact.option: fact for fact in self.facts if isinstance(fact, End)}

    @cached_property
    def _cutoff_of(self) -> dict[str, Cutoff]:
        """The access cutoff of each OPTION that has one stated, looked up once."""
        return {fact.option: fact for fact in self.facts if isinstance(fact, Cutoff)}

    def satisfies(self, option: str, want: str) -> Satisfies | None:
        """The FACT about whether this OPTION SATISFIES this WANT, if the FILE states one."""
        return self._satisfies.get((option, want))

    @cached_property
    def _satisfies(self) -> dict[tuple[str, str], Satisfies]:
        """The first FACT about whether each OPTION SATISFIES each WANT, looked up once."""
        found: dict[tuple[str, str], Satisfies] = {}
        for fact in self.facts:
            if isinstance(fact, Satisfies):
                found.setdefault((fact.option, fact.want), fact)
        return found

    def now(self) -> Now | None:
        """The FACT that states the time now, if the FILE holds one."""
        return next((fact for fact in self.facts if isinstance(fact, Now)), None)

    def stated_now(self) -> int | None:
        """The time now that the FILE states itself.

        None: it states none. So it is too where the FILE is read as it is in a stretch of
        time between two expiries: the time now is somewhere in that stretch, and nobody
        knows where. An OFFER whose expiry moves with the plan expires at a time of its own
        in each plan, so nothing tells from such a stretch whether it has expired.
        """
        now = self.now()
        return None if now is None or now.id == STRETCH else now.at

    def known_from(self, option: str, what: str) -> KnownFrom | None:
        """The FACT about when this can first be known about this OPTION, if the FILE has one.

        ``what`` is "start", "duration" or "cutoff".
        """
        for fact in self.facts:
            if isinstance(fact, KnownFrom) and (fact.option, fact.what) == (option, what):
                return fact
        return None

    def trip_start(self) -> TripStart | None:
        """The DECISION about when the TRIP starts, if the FILE holds one."""
        return next((each for each in self.decisions if isinstance(each, TripStart)), None)

    def trip_end(self) -> TripEnd | None:
        """The DECISION about when the TRIP ends, if the FILE holds one."""
        return next((each for each in self.decisions if isinstance(each, TripEnd)), None)

    def trip_opens(self) -> int | None:
        """When the TRIP starts, or None where no DECISION says so or nobody knows it yet."""
        found = self.trip_start()
        return None if found is None else found.at

    def trip_closes(self) -> int | None:
        """When the TRIP ends, or None where no DECISION says so or nobody knows it yet."""
        found = self.trip_end()
        return None if found is None else found.at

    def trip_not_known(self) -> tuple[TripStart | TripEnd, ...]:
        """The DECISIONs about when the TRIP starts and ends whose time nobody knows yet: they
        count it from a moment that the FILE does not fix, and it does not move with the plan."""
        return tuple(
            each
            for each in (self.trip_start(), self.trip_end())
            if each is not None and each.at is None and each.moves is None
        )

    def trip_moves(self) -> tuple[TripStart | TripEnd, ...]:
        """The DECISIONs about when the TRIP starts and ends whose time moves with the plan: each
        plan in which the OPTION it counts from happens gives it."""
        return tuple(
            each
            for each in (self.trip_start(), self.trip_end())
            if each is not None and each.moves is not None
        )

    def starts_from(self, person: str) -> StartsFrom | None:
        """The FACT about where this PERSON starts from, if the FILE states one."""
        return self._starts.get(person)

    def days(self, want: str) -> Days:
        """The days of a WANT for each day, and the day on which each OPTION counts for it."""
        return self._days[want]

    @cached_property
    def _days(self) -> dict[str, Days]:
        """The days of each WANT for each day, worked out once."""
        return {
            want.id: _days_of(self, want.each_day)
            for want in self.wants
            if want.each_day is not None
        }

    def days_of_stretch(self, each: EachDay) -> Days:
        """The days of a WANT for each day with this stretch, and the day on which each OPTION
        counts for it: those of a preference about an amount for each day."""
        found = self._days_of_stretches.get(each)
        return _days_of(self, each) if found is None else found

    @cached_property
    def _days_of_stretches(self) -> dict[EachDay, Days]:
        """The days of each preference about an amount for each day, worked out once."""
        found: dict[EachDay, Days] = {}
        for want in self.wants:
            each = None if want.counts is None else want.counts.stretch
            if each is not None and each not in found:
                found[each] = _days_of(self, each)
        return found

    def days_from_below(self, each: EachDay) -> range:
        """The days of a limit from below for each day with this stretch, as ``day_of`` numbers
        their dates: those of a WANT for each day with it. Such a limit counts an OPTION on the
        day whose stretch holds its start, which the plan gives."""
        found = self._days_from_below.get(each)
        if found is None:
            days = _days_of(self, each)
            found = range(days.first, days.first + days.count)
        return found

    def partial_days(self, each: EachDay) -> list[int]:
        """Dates whose stretch the TRIP cuts short. Only a boundary can cut a stretch."""
        opens, closes = self.trip_opens(), self.trip_closes()
        if opens is None or closes is None or opens >= closes:
            return []
        nearby: set[int] = set()
        for moment in (opens, closes):
            try:
                day = day_of(moment, each.zone)
            except Unwritable:
                day = day_of(moment, "UTC")
            nearby.update(range(day - 2, day + 2))
        return [
            day
            for day in sorted(nearby)
            if (each.first is None or day >= each.first)
            and (each.last is None or day <= each.last)
            and (span := _stretch_or_none(each, day)) is not None
            and (span[0] < opens < span[1] or span[0] < closes < span[1])
        ]

    @cached_property
    def _days_from_below(self) -> dict[EachDay, range]:
        """The days of each limit from below for each day, worked out once."""
        found: dict[EachDay, range] = {}
        for want in self.wants:
            each = None if want.at_least is None else want.at_least.stretch
            if each is not None and each not in found:
                days = _days_of(self, each)
                found[each] = range(days.first, days.first + days.count)
        return found

    @cached_property
    def _starts(self) -> dict[str, StartsFrom]:
        """The FACT about where each PERSON starts from, looked up once."""
        return {fact.person: fact for fact in self.facts if isinstance(fact, StartsFrom)}

    def needs_right(self, option: str) -> bool | None:
        """Whether a PERSON needs a right to take part in this OPTION. None: nobody knows."""
        return self._needs_right.get(option)

    def booking(self, option: str, person: str) -> Booking | None:
        """The BOOKING that covers this PERSON for this OPTION: the first one the FILE lists."""
        return self._bookings.get((option, person))

    def listed(self, buyer: str) -> bool:
        """Whether some BUDGET lists this PERSON or this OBJECT.

        If none does, nobody has said who pays for them. Every id is unique in the FILE, so
        the id says which of the two the buyer is.
        """
        return buyer in self._listed

    def pays(self, buyer: str, price: Money) -> Budget | None:
        """The BUDGET that pays this price for this PERSON or OBJECT: the first the FILE lists.

        It lists the buyer and holds the currency. None where no BUDGET does, and for a price
        of nothing, which draws on no BUDGET.
        """
        return self._payers.get((buyer, price.currency)) if price.amount else None

    @cached_property
    def _listed(self) -> frozenset[str]:
        return frozenset(
            buyer for budget in self.budgets for buyer in (*budget.persons, *budget.objects)
        )

    @cached_property
    def _payers(self) -> dict[tuple[str, str], Budget]:
        """The first BUDGET that lists each PERSON or OBJECT and holds each currency."""
        first: dict[tuple[str, str], Budget] = {}
        for budget in self.budgets:
            for buyer in (*budget.persons, *budget.objects):
                for currency in budget.currencies:
                    first.setdefault((buyer, currency), budget)
        return first

    def payers(self, buyer: str, currency: str) -> tuple[Budget, ...]:
        """The BUDGETs that list this PERSON or OBJECT and hold this currency, in the FILE's
        order."""
        return tuple(
            budget
            for budget in self.budgets
            if (buyer in budget.persons or buyer in budget.objects)
            and currency in budget.currencies
        )

    @cached_property
    def caps(self) -> dict[tuple[str, str], Cap]:
        """The cap on each BUDGET and currency that has one."""
        return {
            (each.budget, each.limit.currency): each
            for each in self.decisions
            if isinstance(each, Cap)
        }

    @cached_property
    def person_caps(self) -> dict[tuple[str, str], PersonCap]:
        """The cap on each PERSON and currency that has one."""
        return {
            (each.person, each.limit.currency): each
            for each in self.decisions
            if isinstance(each, PersonCap)
        }

    @cached_property
    def splits(self) -> dict[str | None, Split]:
        """The split that holds about each BOOKING and OFFER that has one, and under None the
        one that names none."""
        return {each.of: each for each in self.decisions if isinstance(each, Split)}

    def split_of(self, record: str) -> Split | None:
        """The split that says how the price of this BOOKING or OFFER is shared: its own, or
        else the one that names none. None: no split says."""
        return self.splits.get(record, self.splits.get(None))

    @cached_property
    def in_words(self) -> tuple[Want, ...]:
        """The WANTs in words only, which nothing checks, in the FILE's order."""
        return tuple(want for want in self.wants if want.words is not None)

    @cached_property
    def unchecked(self) -> bool:
        """Whether a WANT in words only is a must or a must-not for somebody: then a plan that
        works by everything that can be checked might not keep it."""
        return any(want.musts or want.must_nots for want in self.in_words)

    @cached_property
    def spending(self) -> tuple[Want, ...]:
        """The WANTs to spend less, in the FILE's order."""
        return tuple(want for want in self.wants if want.spends is not None)

    @cached_property
    def spending_limited(self) -> tuple[Want, ...]:
        """The WANTs to spend less for which the OPTIMIZER has set a most, in the FILE's order:
        a way to pay keeps what is bought in each one's scope within it."""
        return tuple(
            want
            for want in self.spending
            if want.spends is not None and want.spends.most is not None
        )

    def bookings(self, option: str) -> tuple[Booking, ...]:
        """The BOOKINGs for this OPTION, in the FILE's order."""
        return self._bookings_for.get(option, ())

    @cached_property
    def _bookings_for(self) -> dict[str, tuple[Booking, ...]]:
        found: dict[str, tuple[Booking, ...]] = {}
        for fact in self.facts:
            if isinstance(fact, Booking):
                for option in fact.options:
                    found[option] = (*found.get(option, ()), fact)
        return found

    def charge_is_open(self, booking: Booking) -> bool:
        """Whether a cap could turn on what this BOOKING charged, and the FILE does not say.

        That is a BOOKING with no stated payment, in a FILE with a cap on a BUDGET or on a
        PERSON. It is also a payment above nothing whose BUDGET nobody knows, in a currency
        that some cap is in: it might have come from none of the FILE's BUDGETs, and then it
        counts toward no cap.
        """
        if not self.caps and not self.person_caps:
            return False
        if booking.paid is None:
            return True
        capped = {key[1] for key in (*self.caps, *self.person_caps)}
        return any(booking.unnamed(currency) for currency in capped)

    @cached_property
    def expired(self) -> frozenset[str]:
        """The OFFERs that have expired by the time now, where the FILE states it.

        An OFFER has expired at the time it states and from then on. With no time now, nobody
        knows which have expired. Then this holds only an OFFER that expires at the first
        time a FILE can state: no time now is before that. The lookups of OFFERs that follow
        leave these out: nobody can take a place of them.
        """
        now = self.now()
        at_least = FIRST_TIME if now is None else now.at
        return frozenset(
            fact.id
            for fact in self.facts
            if isinstance(fact, Offer) and fact.expires is not None and fact.expires <= at_least
        )

    def as_of(self, moment: int) -> File:
        """The same FILE with this moment as the time now, whatever time it states.

        A FILE that states no time now is checked as it is in each stretch of time between
        two expiries. This is the FILE as it is at one moment of such a stretch. The FACT
        that states the moment has an id that no record of a FILE can have, and no report
        names it.
        """
        facts = tuple(fact for fact in self.facts if not isinstance(fact, Now))
        return replace(self, facts=(*facts, Now(STRETCH, moment)))

    def offers_stated(self, option: str) -> tuple[Offer, ...]:
        """Every OFFER that the FILE states for this OPTION, expired or not, in its order."""
        return self._offers_stated.get(option, ())

    @cached_property
    def _offers_stated(self) -> dict[str, tuple[Offer, ...]]:
        """Every OFFER stated for each OPTION, in the FILE's order, looked up once."""
        found: dict[str, list[Offer]] = {}
        for fact in self.facts:
            if isinstance(fact, Offer):
                for option in dict.fromkeys(fact.options):
                    found.setdefault(option, []).append(fact)
        return {option: tuple(offers) for option, offers in found.items()}

    def dated_offers(self) -> tuple[Offer, ...]:
        """The OFFERs that state when they expire, expired or not, in the FILE's order."""
        return tuple(
            fact for fact in self.facts if isinstance(fact, Offer) and fact.expires is not None
        )

    @cached_property
    def purchase_times(self) -> tuple[Offer, ...]:
        """OFFERs whose places cannot necessarily be bought by first use."""
        now = self.stated_now()
        return tuple(
            fact
            for fact in self.facts
            if isinstance(fact, Offer)
            and fact.id not in self.expired
            and (now is not None or fact.opens is not None or fact.opens_counted is not None)
        )

    @cached_property
    def moving_offers(self) -> tuple[Offer, ...]:
        """The OFFERs whose expiry moves with the plan, in the FILE's order."""
        return tuple(fact for fact in self.facts if isinstance(fact, Offer) and fact.expires_moves)

    def might_have_expired(self, offer: Offer) -> bool:
        """Whether the FILE cannot tell, in some plan, whether this OFFER has expired.

        So it is where nobody knows yet when the OFFER expires. Where its expiry moves with
        the plan, so it is where the FILE states no time now, and in a plan without the
        OPTION that its expiry counts from. Such a plan has none of its OPTIONs where that
        OPTION is its only one: nobody can take a place of it there, and nothing turns on it.
        An OFFER that states when it expires, in a FILE that states no time now, is not one
        of these: the times of expiry cut time into stretches, and in each the FILE can tell.
        """
        if offer.expires is not None or offer.expires_counted is None:
            return False
        moves = offer.expires_moves
        return moves is None or self.stated_now() is None or set(offer.options) != {moves[0]}

    def offers(self, option: str) -> tuple[Offer, ...]:
        """The OFFERs for PERSONs to take part in this OPTION that have not expired.

        They are in the FILE's order.
        """
        return self._offers.get(option, ())

    def places_on_offer(self, option: str) -> int:
        """How many PERSONs can still buy a right to this OPTION, from OFFERs not expired.

        A place that holds several PERSONs counts for each of them.
        """
        return sum(offer.places * offer.holds for offer in self.offers(option))

    def offers_for(self, option: str, object: str) -> tuple[Offer, ...]:
        """The OFFERs for this OPTION that name this OBJECT and have not expired.

        They are in the FILE's order.
        """
        return self._offers_for.get((option, object), ())

    def offers_for_objects(self, option: str) -> tuple[Offer, ...]:
        """The OFFERs for this OPTION that name OBJECTs and have not expired.

        They are in the FILE's order.
        """
        return self._offers_for_objects.get(option, ())

    def every_offer(self, option: str) -> tuple[Offer, ...]:
        """Every OFFER for this OPTION that has not expired, in the FILE's order.

        They are for PERSONs or for OBJECTs.
        """
        return tuple(
            fact
            for fact in self.facts
            if isinstance(fact, Offer) and option in fact.options and fact.id not in self.expired
        )

    def offers_open_to(self, option: str, buyer: str) -> tuple[Offer, ...]:
        """The OFFERs for this OPTION with places for this PERSON or OBJECT, in the FILE's order.

        For an OBJECT they are the OFFERs that name it. For a PERSON they are the OFFERs
        that name no OBJECT.
        """
        if buyer in self._object_ids:
            return self.offers_for(option, buyer)
        return self.offers(option)

    @cached_property
    def _object_ids(self) -> frozenset[str]:
        return frozenset(thing.id for thing in self.objects)

    @cached_property
    def _offers(self) -> dict[str, tuple[Offer, ...]]:
        found: dict[str, tuple[Offer, ...]] = {}
        for fact in self.facts:
            if isinstance(fact, Offer) and not fact.objects and fact.id not in self.expired:
                for option in fact.options:
                    found[option] = (*found.get(option, ()), fact)
        return found

    @cached_property
    def _offers_for_objects(self) -> dict[str, tuple[Offer, ...]]:
        found: dict[str, tuple[Offer, ...]] = {}
        for fact in self.facts:
            if isinstance(fact, Offer) and fact.objects and fact.id not in self.expired:
                for option in fact.options:
                    found[option] = (*found.get(option, ()), fact)
        return found

    @cached_property
    def _offers_for(self) -> dict[tuple[str, str], tuple[Offer, ...]]:
        found: dict[tuple[str, str], tuple[Offer, ...]] = {}
        for fact in self.facts:
            if isinstance(fact, Offer) and fact.id not in self.expired:
                for thing in fact.objects:
                    for option in fact.options:
                        pair = (option, thing)
                        found[pair] = (*found.get(pair, ()), fact)
        return found

    def rights_complete(self, option: str) -> CompleteRights | None:
        """The FACT that the rights to this OPTION are COMPLETE, if there is one."""
        return self._rights_complete.get(option)

    @cached_property
    def _needs_right(self) -> dict[str, bool]:
        return {fact.option: fact.needed for fact in self.facts if isinstance(fact, NeedsRight)}

    @cached_property
    def _bookings(self) -> dict[tuple[str, str], Booking]:
        first: dict[tuple[str, str], Booking] = {}
        for fact in self.facts:
            if isinstance(fact, Booking):
                for option in fact.options:
                    for person in fact.covers:
                        first.setdefault((option, person), fact)
        return first

    @cached_property
    def _rights_complete(self) -> dict[str, CompleteRights]:
        return {fact.option: fact for fact in self.facts if isinstance(fact, CompleteRights)}

    def sharing(self, option: str) -> tuple[dict[frozenset[str], str], dict[frozenset[str], str]]:
        """The pairs of PERSONs that the WANTs ask to share a place in this OPTION, and those
        they ask not to. Each pair comes with the first WANT, in the FILE's order, that asks it.

        A pair asked to share counts only where an OFFER of the FILE for the OPTION has places
        that hold several PERSONs, expired or not. Elsewhere nobody can share a place, and
        the WANT asks nothing. A pair asked not to share counts everywhere.
        """
        together, apart = self._sharing
        if together and not any(each.holds > 1 for each in self.offers_stated(option)):
            together = {}
        return together, apart

    @cached_property
    def _sharing(self) -> tuple[dict[frozenset[str], str], dict[frozenset[str], str]]:
        """Every pair that a WANT to share asks to share a place or not to, looked up once."""
        together: dict[frozenset[str], str] = {}
        apart: dict[frozenset[str], str] = {}
        for want in self.wants:
            musts, must_nots = want.sharing()
            for pair in sorted(musts, key=sorted):
                together.setdefault(pair, want.id)
            for pair in sorted(must_nots, key=sorted):
                apart.setdefault(pair, want.id)
        return together, apart

    def limits_on(self, want: str) -> tuple[Want, ...]:
        """The WANTs with a limit that names this WANT and is a must for somebody, in the
        FILE's order.

        A WANT that a report has taken away stays in the FILE as a must for nobody, and so
        does a limit whose holders are all at 0. Neither limits anybody, so neither is one
        of these.
        """
        return self._limits_on.get(want, ())

    def times_of(self, want: str) -> tuple[Want, ...]:
        """The WANTs about the time of day that name this WANT and are a must for somebody,
        in the FILE's order."""
        return self._times_of.get(want, ())

    @cached_property
    def _times_of(self) -> dict[str, tuple[Want, ...]]:
        """The WANTs about the time of day that are a must for somebody, by the WANT that each
        names, looked up once."""
        named: dict[str, tuple[Want, ...]] = {}
        for want in self.wants:
            if want.time_of_day is not None and want.musts:
                named[want.time_of_day.of] = (*named.get(want.time_of_day.of, ()), want)
        return named

    def at_least_on(self, want: str) -> tuple[Want, ...]:
        """The WANTs with a limit from below that names this WANT and is a must for somebody,
        in the FILE's order."""
        return self._at_least_on.get(want, ())

    def together_on(self, want: str) -> tuple[Want, ...]:
        """The WANTs to be together that name this WANT and are a must or a must-not for
        somebody, in the FILE's order."""
        return self._together_on.get(want, ())

    @cached_property
    def _together_on(self) -> dict[str, tuple[Want, ...]]:
        """The WANTs to be together that are a must or a must-not for somebody, by the WANT
        that each names, looked up once."""
        named: dict[str, tuple[Want, ...]] = {}
        for want in self.wants:
            asks = want.together
            if asks is not None and asks.of is not None and (want.musts or want.must_nots):
                named[asks.of] = (*named.get(asks.of, ()), want)
        return named

    def needed_by(self, want: str) -> tuple[str, ...]:
        """The PERSONs who need an OPTION that SATISFIES this WANT, in the FILE's order of
        PERSONs: those for whom it is a must, and those for whom a limit from below that
        names it is."""
        return self._needed_by.get(want, ())

    @cached_property
    def _needed_by(self) -> dict[str, tuple[str, ...]]:
        """The PERSONs who need an OPTION that SATISFIES each WANT, looked up once."""
        needing: dict[str, set[str]] = {}
        for want in self.wants:
            needing.setdefault(want.id, set()).update(want.musts)
            if want.at_least is not None:
                needing.setdefault(want.at_least.of, set()).update(want.musts)
        return {
            want: tuple(person.id for person in self.persons if person.id in persons)
            for want, persons in needing.items()
            if persons
        }

    @cached_property
    def _at_least_on(self) -> dict[str, tuple[Want, ...]]:
        """The limits from below that are a must for somebody, by the WANT that each names,
        looked up once."""
        named: dict[str, tuple[Want, ...]] = {}
        for want in self.wants:
            if want.at_least is not None and want.musts:
                named[want.at_least.of] = (*named.get(want.at_least.of, ()), want)
        return named

    @cached_property
    def _limits_on(self) -> dict[str, tuple[Want, ...]]:
        """The limits that are a must for somebody, by the WANT that each names, looked up once."""
        named: dict[str, tuple[Want, ...]] = {}
        for want in self.wants:
            if want.at_most is not None and want.musts:
                named[want.at_most.of] = (*named.get(want.at_most.of, ()), want)
        return named

    @cached_property
    def _about_the_itinerary(self) -> frozenset[str]:
        """Each WANT about the whole ITINERARY, looked up once."""
        return frozenset(want.id for want in self.wants if not want.delivered)

    def complete_for(self, want: str) -> CompleteFor | None:
        """The FACT that the FILE states every OPTION that SATISFIES this WANT, if there is one."""
        return self._complete_for.get(want)

    @cached_property
    def _complete_for(self) -> dict[str, CompleteFor]:
        """The first FACT that the FILE states every OPTION that SATISFIES each WANT, looked up
        once."""
        found: dict[str, CompleteFor] = {}
        for fact in self.facts:
            if isinstance(fact, CompleteFor):
                found.setdefault(fact.want, fact)
        return found

    def says(self, option: str, want: str) -> bool | None:
        """Whether this OPTION SATISFIES this WANT, as far as the FILE says. None: nobody knows.

        A FACT about the two settles it. Without one, a FACT that the WANT's set is COMPLETE
        settles it too: the OPTION does not. No OPTION delivers a WANT about the whole
        ITINERARY, so that is settled as well.
        """
        stated = self.satisfies(option, want)
        if stated is not None:
            return stated.degree > 0
        if want in self._about_the_itinerary:
            return False
        return None if self.complete_for(want) is None else False

    def has(self, person: str, capability: str) -> bool | None:
        """Whether this PERSON has this CAPABILITY. None: the FILE does not say."""
        return self._has.get((person, capability))

    def ability(self, person: str, capability: str) -> Has | None:
        """The FACT about whether this PERSON has this CAPABILITY, if there is one."""
        return self._abilities.get((person, capability))

    def requirement(self, option: str, capability: str) -> Requires | None:
        """The FACT about whether this OPTION requires this CAPABILITY, if there is one."""
        return self._requirements.get((option, capability))

    def requires(self, option: str, capability: str) -> str | None:
        """What this OPTION requires of this CAPABILITY, as far as the FILE says.

        "none", "one" or "each", and None where the FILE does not say. A FACT about the two
        settles it. Without one, a FACT that the CAPABILITY's set is COMPLETE settles it too:
        the OPTION does not require it. That FACT is about the OPTIONs of the FILE only, so
        the answer is None for anything else.
        """
        stated = self._requirements.get((option, capability))
        if stated is not None:
            return stated.of
        listed = option in self._options_listed
        whole = listed and self.requires_complete(capability) is not None
        return "none" if whole else None

    def requires_complete(self, capability: str) -> CompleteRequires | None:
        """The FACT that the FILE states every OPTION that requires this CAPABILITY, if any."""
        return self._requires_complete.get(capability)

    @cached_property
    def _options_listed(self) -> frozenset[str]:
        """The id of each OPTION of the FILE."""
        return frozenset(option.id for option in self.options)

    @cached_property
    def _abilities(self) -> dict[tuple[str, str], Has]:
        return {
            (fact.person, fact.capability): fact for fact in self.facts if isinstance(fact, Has)
        }

    @cached_property
    def _has(self) -> dict[tuple[str, str], bool]:
        return {pair: fact.has for pair, fact in self._abilities.items()}

    @cached_property
    def _requirements(self) -> dict[tuple[str, str], Requires]:
        return {
            (fact.option, fact.capability): fact
            for fact in self.facts
            if isinstance(fact, Requires)
        }

    @cached_property
    def _requires_complete(self) -> dict[str, CompleteRequires]:
        return {fact.capability: fact for fact in self.facts if isinstance(fact, CompleteRequires)}

    def object_starts(self, object: str) -> ObjectStarts | None:
        """The FACT about where this OBJECT is when the TRIP starts, if there is one."""
        return self._object_starts.get(object)

    def object_requirement(self, option: str, object: str) -> RequiresObject | None:
        """The FACT about whether this OPTION requires this OBJECT, if there is one."""
        return self._object_requirements.get((option, object))

    def requires_object(self, option: str, object: str) -> bool | None:
        """Whether this OPTION requires this OBJECT, as far as the FILE says.

        None where the FILE does not say. A FACT about the two settles it. Without one, a FACT
        that the set of the OBJECT's requirements is COMPLETE settles it too: the OPTION does
        not require it. That FACT is about the OPTIONs of the FILE only, so the answer is None
        for anything else.
        """
        stated = self._object_requirements.get((option, object))
        if stated is not None:
            return stated.needed
        listed = option in self._options_listed
        whole = listed and self.object_requirements_complete(object) is not None
        return False if whole else None

    def object_requirements_complete(self, object: str) -> CompleteRequiresObject | None:
        """The FACT that the FILE states every OPTION that requires or refuses this OBJECT."""
        return self._object_requirements_complete.get(object)

    def object_refusal(self, option: str, object: str) -> RefusesObject | None:
        """The FACT about whether this OPTION refuses this OBJECT, if there is one."""
        return self._object_refusals.get((option, object))

    def refuses_object(self, option: str, object: str) -> bool | None:
        """Whether this OPTION refuses this OBJECT, as far as the FILE says.

        None where the FILE does not say. A FACT about the two settles it. Without one, a FACT
        that the set of the OBJECT's requirements is COMPLETE settles it too: the OPTION does
        not refuse it. That FACT is about the OPTIONs of the FILE only, so the answer is None
        for anything else. A FACT that the OPTION requires the OBJECT says nothing here.
        """
        stated = self._object_refusals.get((option, object))
        if stated is not None:
            return stated.refused
        listed = option in self._options_listed
        whole = listed and self.object_requirements_complete(object) is not None
        return False if whole else None

    def action(self, option: str, object: str) -> WithObject | None:
        """The FACT about what this OPTION does with this OBJECT, if there is one."""
        return self._actions.get((option, object))

    def does_with(self, option: str, object: str) -> str | None:
        """What this OPTION does with this OBJECT, as far as the FILE says.

        "hands_over", "keeps", "carries" or "nothing", and None where the FILE does not say. A
        FACT about the two settles it. Without one, a FACT that the set of the OBJECT's
        transfers is COMPLETE settles it too: the OPTION leaves the OBJECT alone. That FACT
        says that nothing else transfers the OBJECT, in the FILE or outside it.
        """
        stated = self._actions.get((option, object))
        if stated is not None:
            return stated.does
        return "nothing" if self.transfers_complete(object) is not None else None

    def transfers_complete(self, object: str) -> CompleteTransfers | None:
        """The FACT that the FILE states every transfer of this OBJECT, if any."""
        return self._transfers_complete.get(object)

    def object_right(self, option: str, object: str) -> NeedsRightFor | None:
        """The FACT about whether this OPTION needs a right for this OBJECT, if there is one."""
        return self._object_rights.get((option, object))

    def needs_right_for(self, option: str, object: str) -> bool | None:
        """Whether this OPTION needs a right for this OBJECT, as far as the FILE says.

        None where the FILE does not say. A FACT about the two settles it. Without one, a FACT
        that the FILE states every OPTION that needs a right for the OBJECT settles it too:
        the OPTION needs none. That FACT is about the OPTIONs of the FILE only.
        """
        stated = self._object_rights.get((option, object))
        if stated is not None:
            return stated.needed
        listed = option in self._options_listed
        whole = listed and self.object_rights_complete(object) is not None
        return False if whole else None

    def object_rights_complete(self, object: str) -> CompleteNeedsRightFor | None:
        """The FACT that the FILE states every OPTION that needs a right for this OBJECT."""
        return self._object_rights_complete.get(object)

    def booking_for(self, option: str, object: str) -> Booking | None:
        """The BOOKING that covers this OBJECT for this OPTION: the first one the FILE lists."""
        return self._bookings_for_objects.get((option, object))

    def rights_complete_for(self, option: str, object: str) -> CompleteRightsFor | None:
        """The FACT that the rights to this OPTION for this OBJECT are COMPLETE, if any."""
        return self._rights_complete_for.get((option, object))

    def objects_asked_for(self) -> tuple[Object, ...]:
        """The OBJECTs that some OPTION of the FILE requires or refuses, or might, and those
        that some OPTION needs a right for, or might.

        They are in the FILE's order. Nothing turns on any other OBJECT: no OPTION of the
        FILE asks where it is.
        """
        return tuple(
            each
            for each in self.objects
            if any(
                self.requires_object(option.id, each.id) is not False
                or self.refuses_object(option.id, each.id) is not False
                or self.needs_right_for(option.id, each.id) is not False
                for option in self.options
            )
        )

    @cached_property
    def _object_rights(self) -> dict[tuple[str, str], NeedsRightFor]:
        return {
            (fact.option, fact.object): fact
            for fact in self.facts
            if isinstance(fact, NeedsRightFor)
        }

    @cached_property
    def _object_rights_complete(self) -> dict[str, CompleteNeedsRightFor]:
        return {fact.object: fact for fact in self.facts if isinstance(fact, CompleteNeedsRightFor)}

    @cached_property
    def _rights_complete_for(self) -> dict[tuple[str, str], CompleteRightsFor]:
        return {
            (fact.option, fact.object): fact
            for fact in self.facts
            if isinstance(fact, CompleteRightsFor)
        }

    @cached_property
    def _bookings_for_objects(self) -> dict[tuple[str, str], Booking]:
        first: dict[tuple[str, str], Booking] = {}
        for fact in self.facts:
            if isinstance(fact, Booking):
                for option in fact.options:
                    for thing in fact.objects:
                        first.setdefault((option, thing), fact)
        return first

    @cached_property
    def _object_starts(self) -> dict[str, ObjectStarts]:
        return {fact.object: fact for fact in self.facts if isinstance(fact, ObjectStarts)}

    @cached_property
    def _object_requirements(self) -> dict[tuple[str, str], RequiresObject]:
        return {
            (fact.option, fact.object): fact
            for fact in self.facts
            if isinstance(fact, RequiresObject)
        }

    @cached_property
    def _object_refusals(self) -> dict[tuple[str, str], RefusesObject]:
        return {
            (fact.option, fact.object): fact
            for fact in self.facts
            if isinstance(fact, RefusesObject)
        }

    @cached_property
    def _object_requirements_complete(self) -> dict[str, CompleteRequiresObject]:
        return {
            fact.object: fact for fact in self.facts if isinstance(fact, CompleteRequiresObject)
        }

    @cached_property
    def _actions(self) -> dict[tuple[str, str], WithObject]:
        return {
            (fact.option, fact.object): fact for fact in self.facts if isinstance(fact, WithObject)
        }

    @cached_property
    def _transfers_complete(self) -> dict[str, CompleteTransfers]:
        return {fact.object: fact for fact in self.facts if isinstance(fact, CompleteTransfers)}

    def without(self, record: str) -> File:
        """The same FILE with one FACT, WANT or DECISION left out.

        A WANT that is left out stays in the FILE as a must and a must-not for nobody, so it
        asks nothing of anyone and the FACTs about it still name a WANT. A time that moves
        with the plan can stop moving with it, or start to, where the FACT left out is about
        the length or the fixed end that it counts with.
        """
        facts = tuple(fact for fact in self.facts if fact.id != record)
        tied, untimed = self.tied, self.untimed
        if record in {each.fact.id for each in (*tied, *untimed)} or any(
            isinstance(fact, Duration | End) for fact in self.facts if fact.id == record
        ):
            facts, tied, untimed = _tied_again(facts, tied, untimed, record)
        decisions = tuple(each for each in self.decisions if each.id != record)
        if any(isinstance(fact, Duration) for fact in self.facts if fact.id == record):
            lengths = {fact.option: fact for fact in facts if isinstance(fact, Duration)}
            facts = tuple(
                fact.moving(lengths) if isinstance(fact, Offer | Booking | KnownFrom) else fact
                for fact in facts
            )
            decisions = tuple(
                replace(each, moves=_moving(each.counted, lengths))
                if isinstance(each, TripStart | TripEnd) and each.at is None
                else each
                for each in decisions
            )
        return replace(
            self,
            wants=tuple(
                replace(want, musts=(), must_nots=()) if want.id == record else want
                for want in self.wants
            ),
            facts=facts,
            decisions=decisions,
            tied=tied,
            untimed=untimed,
        )


# The first second that a FILE can state: the start of the year 0001 in UTC.
FIRST_TIME = -62_135_596_800

# The id of the FACT that gives the time now to a FILE read as it is in a stretch of time
# between two expiries. No record of a FILE can have it, and no report names it.
STRETCH = "(the time now)"


# What the format calls a record of each list of a FILE whose records can replace their own kind.
_KINDS = {
    "persons": "PERSON",
    "places": "PLACE",
    "budgets": "BUDGET",
    "capabilities": "CAPABILITY",
    "objects": "OBJECT",
    "options": "OPTION",
    "ways": "WAY",
}


def instant(text: str) -> int:
    """A time as whole seconds since 1970-01-01T00:00:00Z. Raises ValueError if it is not real."""
    moment = datetime.fromisoformat(text[: text.index("[")])
    return (moment - _EPOCH) // timedelta(seconds=1)


def written(moment: int, zone: str) -> str:
    """A time as a FILE writes it: date and time, offset from UTC, and time zone in brackets.

    A FILE writes an offset in hours and minutes. Where the time zone's offset at that moment
    has seconds too, as Paris had before 1911, the time is written in UTC. So whatever this
    writes can be read back.
    """
    there = local(moment, zone)
    offset = there.utcoffset() or timedelta()
    if offset.total_seconds() % 60:
        return written(moment, "UTC")
    return f"{there.isoformat(timespec='seconds')}[{zone}]"


def comes_twice(moment: int, zone: str) -> bool:
    """Whether the clocks of a time zone show this time twice, as when they go back."""
    there = local(moment, zone)
    return there.replace(fold=1 - there.fold).utcoffset() != there.utcoffset()


def local(moment: int, zone: str) -> datetime:
    """A time on the clocks of a time zone, by the time-zone database pinned with Agloe.

    Raises Unwritable for a time outside the years 0001 to 9999, there or in UTC.
    """
    try:
        return (_EPOCH + timedelta(seconds=moment)).astimezone(_zone(zone))
    except OverflowError:
        message = f"a time {moment} seconds from 1970 is outside the years 0001 to 9999"
        raise Unwritable(message) from None


def stretch_of(each: EachDay, day: int) -> tuple[int, int]:
    """The stretch of one day for a WANT for each day: its first instant, and the instant just
    after its last. Raises Unwritable where either is outside the years 0001 to 9999.

    A stretch that ends no later on the clock than it starts ends on the next day.
    """
    later = 1 if each.ends <= each.starts else 0
    return moment_on(day, each.starts, each.zone), moment_on(day + later, each.ends, each.zone)


def _days_of(file: File, each: EachDay) -> Days:
    """The days of a WANT for each day in this FILE, and where each OPTION counts.

    The first instant of a day's stretch and the instant after its last come later from one
    date to the next. So the dates whose stretch starts no earlier than the TRIP starts, and
    ends no later than it ends, follow one another. The first of them is within two days of
    the date on which the TRIP starts, and the last within three days of the date on which
    it ends. Of those, the WANT's days are the ones from the first day that it names, and up
    to the last. Where nobody knows yet when the TRIP starts, they are from the first day
    that the WANT names, and where nobody knows when it ends, up to its last.
    """
    starts, ends = file.trip_opens(), file.trip_closes()
    if starts is None and file.trip_start() is not None and each.first is not None:
        starts = _stretch_or_none(each, each.first)
        starts = None if starts is None else starts[0]
    if ends is None and file.trip_end() is not None and each.last is not None:
        ends = _stretch_or_none(each, each.last)
        ends = None if ends is None else ends[1]
    if starts is None or ends is None:
        return Days(0, 0, {})

    def near(moment: int) -> int:
        try:
            return day_of(moment, each.zone)
        except Unwritable:
            return day_of(moment, "UTC")

    begins, closes = near(starts), near(ends)
    first = next(
        (
            day
            for day in range(begins - 2, begins + 3)
            if (found := _stretch_or_none(each, day)) is not None and found[0] >= starts
        ),
        None,
    )
    last = next(
        (
            day
            for day in range(closes + 1, closes - 4, -1)
            if (found := _stretch_or_none(each, day)) is not None and found[1] <= ends
        ),
        None,
    )
    # The days that the WANT names, where it names them, of those that the TRIP holds.
    if first is not None and each.first is not None:
        first = max(first, each.first)
    if last is not None and each.last is not None:
        last = min(last, each.last)
    if first is None or last is None or last < first:
        return Days(0, 0, {})
    on: dict[str, int] = {}
    for option in file.options:
        day = _counts_on(file, each, option.id, starts, ends)
        if day is not None and first <= day <= last:
            on[option.id] = day
    return Days(first, last - first + 1, on)


def _counts_on(file: File, each: EachDay, option: str, starts: int, ends: int) -> int | None:
    """The day on which an OPTION counts for a WANT for each day, or None where it counts on
    none: every start that it can take lies within that day's stretch.

    An OPTION with a fixed start can take that start, also one that a fixed end gives. One
    with windows can take each start in one of them within the TRIP. One whose start the
    planners choose freely can take each start within the TRIP. A start is no later than
    the TRIP's end less the OPTION's shortest duration, and in a window also no later than
    its latest end less that duration. An OPTION whose start nobody knows counts on no day.
    """
    start = file.start_given(option)
    if start is None:
        return None
    duration = file.duration_given(option)
    shortest = 0 if duration is None else duration.shortest
    spans: list[tuple[int, int]] = []
    if start.at is not None:
        spans.append((start.at, start.at))
    else:
        for window in start.windows or (Window(),):
            low = max(starts, window.earliest if window.earliest is not None else starts)
            highs = [ends - shortest]
            if window.latest is not None:
                highs.append(window.latest)
            if window.ends_by is not None:
                highs.append(window.ends_by - shortest)
            high = min(highs)
            if low <= high:
                spans.append((low, high))
    found: set[int] = set()
    for low, high in spans:
        try:
            near = day_of(low, each.zone)
        except Unwritable:
            return None
        day = next(
            (
                day
                for day in (near - 1, near)
                if (stretch := _stretch_or_none(each, day)) is not None
                and stretch[0] <= low
                and high < stretch[1]
            ),
            None,
        )
        if day is None:
            return None
        found.add(day)
    return found.pop() if len(found) == 1 else None


def _stretch_or_none(each: EachDay, day: int) -> tuple[int, int] | None:
    """The stretch of one day, or None where it is outside the years 0001 to 9999."""
    try:
        return stretch_of(each, day)
    except Unwritable:
        return None


def moment_on(day: int, seconds: int, zone: str) -> int:
    """The time at which the clocks of a zone show a time of day on a date.

    ``day`` is the number of the date, as ``day_of`` gives it, and ``seconds`` the time of
    day, as seconds after midnight. Where the clocks skip that time, it is read with the
    offset that they had just before the skip. Where they show it twice, it is the first.
    Raises Unwritable where the date, or the time in UTC, is outside the years 0001 to 9999.
    """
    try:
        on = date.fromordinal(day)
        at = datetime(on.year, on.month, on.day, tzinfo=_zone(zone)) + timedelta(seconds=seconds)
        found = round((at - _EPOCH).total_seconds())
    except ValueError, OverflowError:
        raise Unwritable(
            f"day {day} at {seconds} seconds is outside the years 0001 to 9999"
        ) from None
    if not _FIRST_TIME <= found <= _LAST_TIME:
        raise Unwritable(f"day {day} at {seconds} seconds is outside the years 0001 to 9999")
    return found


def day_of(moment: int, zone: str) -> int:
    """The day that a time falls on, on the clocks of a time zone: its date, as a number.

    The number of one date is one more than that of the date before it.
    """
    return local(moment, zone).date().toordinal()


def date_changes(zone: str, first: int, last: int) -> list[int]:
    """Each time from ``first`` to ``last`` at which the date on the clocks of a zone changes.

    The date at such a time is another one than a second before it. That is midnight on
    most days. Where the clocks are moved, it can be another time, and a date can come back:
    clocks that go back an hour just after midnight show the day before once more.

    The clocks of a zone move by less than a day at a time, and the times at which they do
    lie more than a day apart. So between the midnights of two dates, as each offset of the
    zone places them, the date changes at those midnights and at most where the clocks move.
    """
    if last < first:
        return []
    found: set[int] = set()
    day = timedelta(days=1)
    # A time near the end of the years 0001 to 9999 can be outside them on the clocks of a
    # zone. It has no date, so it is no date change, and its offset is not compared.
    first, last = max(first, _FIRST_TIME), min(last, _LAST_TIME)
    if last < first:
        raise Unwritable("these times are outside the years 0001 to 9999")
    # Every time that either offset places at the first second of a date in the range, and
    # of the dates around it.
    here = _EPOCH + timedelta(seconds=first)
    there = _EPOCH + timedelta(seconds=last)
    dates = [max(here.date(), date.min + day) - day]
    while dates[-1] < min(there.date(), date.max - day) + day:
        dates.append(dates[-1] + day)
    marks: set[int] = {first, last}
    for each in dates:
        for fold in (0, 1):
            midnight = datetime(each.year, each.month, each.day, tzinfo=_zone(zone), fold=fold)
            try:
                moment = round((midnight - _EPOCH).total_seconds())
            except OverflowError:
                continue
            if first <= moment <= last:
                marks.add(moment)
    ordered = sorted(marks)
    # Between two of those times the date changes at most where the clocks move: the time
    # at which the offset changes is found by halving the stretch.
    for before, after in pairwise(ordered):
        low, high = before, after
        if _offset(low, zone) != _offset(high, zone):
            while high - low > 1:
                middle = (low + high) // 2
                if _offset(middle, zone) == _offset(before, zone):
                    low = middle
                else:
                    high = middle
            marks.add(high)
    for moment in sorted(marks):
        now = _date(moment, zone)
        before = _date(moment - 1, zone)
        if first <= moment <= last and None not in (now, before) and now != before:
            found.add(moment)
    return sorted(found)


# The first and the last second of the years 0001 to 9999 in UTC.
_FIRST_TIME = round(
    (datetime(1, 1, 1, tzinfo=UTC) - datetime(1970, 1, 1, tzinfo=UTC)).total_seconds()
)
_LAST_TIME = round(
    (
        datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    ).total_seconds()
)


def _date(moment: int, zone: str) -> int | None:
    """The day of a time on the clocks of a zone, or None where those clocks show no date."""
    try:
        return day_of(moment, zone)
    except Unwritable:
        return None


def _offset(moment: int, zone: str) -> timedelta | None:
    try:
        return local(moment, zone).utcoffset()
    except Unwritable:
        return None


def length_written(seconds: int) -> str:
    """A length of time as a FILE writes it, such as PT2H30M."""
    hours, rest = divmod(seconds, 3600)
    minutes, left = divmod(rest, 60)
    parts = [
        f"{amount}{unit}" for amount, unit in ((hours, "H"), (minutes, "M"), (left, "S")) if amount
    ]
    return "PT" + ("".join(parts) or "0S")


def _zone_problem(text: str) -> str | None:
    """Why a time does not agree with the time zone it names, or None when it does.

    The time-zone database is the one pinned with Agloe, never the computer's own, so the same
    FILE gives the same answer on every machine.
    """
    bracket = text.index("[")
    name = text[bracket + 1 : -1]
    if name not in _zone_names():
        return f"{name} is not a time zone in the time-zone database"
    moment = datetime.fromisoformat(text[:bracket])
    try:
        there = moment.astimezone(_zone(name))
    except OverflowError:
        return f"{text} is outside the years 0001 to 9999 in UTC"
    if there.utcoffset() != moment.utcoffset():
        offset = there.isoformat(timespec="seconds")[19:]
        return f"{text} does not agree with its time zone: {name} is at {offset} then"
    return None


@cache
def _zone_names() -> frozenset[str]:
    return frozenset(resources.files("tzdata").joinpath("zones").read_text().split())


def on_its_date(zone: str, moment: int, seconds: int, later: int = 0) -> int:
    """The time at which the clocks of a zone show a time of day on the date on which a
    moment falls, by those clocks, or on the date ``later`` days after it.

    ``seconds`` is the time of day, as seconds after midnight. Where the clocks skip that
    time, it is read with the offset that they had just before the skip. Where they show it
    twice, it is the first. Where they show no date, before the year 1 or after the year
    9999, the day is 24 hours from a midnight in UTC.
    """
    try:
        on = date.fromordinal(day_of(moment, zone) + later)
    except Unwritable, ValueError:
        return moment - moment % 86_400 + later * 86_400 + seconds
    at = datetime(on.year, on.month, on.day, tzinfo=_zone(zone)) + timedelta(seconds=seconds)
    return round((at - _EPOCH).total_seconds())


def at_or_after(zone: str, moment: int, seconds: int) -> int:
    """The first time at or after a moment at which the clocks of a zone show a time of day,
    as ``on_its_date`` reads it on each date: on the moment's date, or else on the next."""
    found = on_its_date(zone, moment, seconds)
    return found if found >= moment else on_its_date(zone, moment, seconds, later=1)


def _near_a_time(
    where: str, problems: list[str], of: str, near: shape.StartNear
) -> StartPreferred | None:
    """A preference for a time of day, give or take a length of time, about the WANT ``of``:
    the best time, and how far from it is too far, where it names that. Both edges lie on one
    day. None where it is refused, which is noted."""
    zone, best = near["time_zone"], _on_the_clock(near["best"])
    leeway = near.get("give_or_take")
    spread = None if leeway is None else length(leeway)
    if not is_a_time_zone(zone):
        problems.append(f"{where}: {zone} is not a time zone in the time-zone database")
        return None
    if spread is not None and spread <= 0:
        problems.append(f"{where}: the time give or take is no time at all")
        return None
    if spread is not None and not 0 <= best - spread <= best + spread <= _LAST_MINUTE:
        problems.append(
            f"{where}: {near['best']} give or take {leeway} runs past midnight: both edges lie"
            " on one day"
        )
        return None
    return StartPreferred(of, None, zone, best, spread=spread)


# The last minute of a day on a clock, 23:59, as seconds after midnight.
_LAST_MINUTE = 23 * 3600 + 59 * 60


def _on_the_clock(text: str) -> int:
    """A time of day on a clock, such as 15:00, as seconds after midnight."""
    hours, minutes = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60


def _stretch(
    where: str, written: shape.EachDay, problems: list[str]
) -> tuple[EachDay | None, tuple[int | None, int | None]]:
    """The stretch of each day that a WANT for each day or a limit for each day names, and
    the first and the last of its days that it names, as ``day_of`` numbers them. The
    stretch is None where it is refused, which is noted."""
    zone = written["time_zone"]
    bounds: list[int | None] = []
    for end in ("first_day", "last_day"):
        day = cast("dict[str, str]", written).get(end)
        try:
            bounds.append(None if day is None else date.fromisoformat(day).toordinal())
        except ValueError:
            problems.append(f"{where}/each_day/{end}: {day} is not a real date")
            bounds.append(None)
    first, last = bounds
    if first is not None and last is not None and last < first:
        problems.append(f"{where}/each_day: the last day is before the first day")
    if not is_a_time_zone(zone):
        problems.append(f"{where}: {zone} is not a time zone in the time-zone database")
        return None, (first, last)
    starts, ends = _on_the_clock(written["from"]), _on_the_clock(written["until"])
    return EachDay(starts, ends, zone, first, last), (first, last)


def _degree_seen(
    where: str, each: shape.Delivered, in_parts: set[str], problems: list[str]
) -> Degree:
    """What a plan of a choice delivered of one WANT, as the choice writes it.

    A whole number is a DEGREE OF SATISFACTION. Text is a fraction, such as 60/7, and is for
    a WANT for each day or a WANT to spend less alone. Either lies from 0 to 10.
    """
    written = each["degree"]
    if isinstance(written, int | float):
        return int(written)  # a whole number can come as 2.0 from a document that is no text
    top, bottom = str(written).split("/")
    found = Fraction(int(top), int(bottom))
    if found > 10:
        problems.append(f"{where}: {written} is more than 10")
    elif each["want"] not in in_parts:
        problems.append(
            f"{where}: what a plan delivers of {each['want']} is a whole number: it is no WANT"
            " for each day and no WANT to spend less"
        )
    return found


@cache
def is_a_time_zone(name: str) -> bool:
    """Whether this is the name of a time zone in the time-zone database pinned with Agloe."""
    return name in _zone_names()


@cache
def _zone(name: str) -> ZoneInfo:
    with resources.files("tzdata.zoneinfo").joinpath(*name.split("/")).open("rb") as data:
        return ZoneInfo.from_file(data, key=name)


def length(text: str) -> int:
    """A length of time as whole seconds."""
    parts = _LENGTH.fullmatch(text)
    if parts is None:
        raise ValueError(text)
    hours, minutes, seconds = (int(part or 0) for part in parts.groups())
    return hours * 3600 + minutes * 60 + seconds


def read(path: Path) -> File:
    """Read a FILE from disk. Raises FileError if it is not JSON or does not follow the format."""
    try:
        text = path.read_text(encoding="utf-8")
    except ValueError as problem:
        raise FileError([f"not readable as JSON: {problem}"]) from problem
    return parse(text)


def _amounts_in(found: object, currency: str) -> list[str]:
    """Each amount of money in this part of a FILE, as text, in this currency."""
    if isinstance(found, list):
        return [
            amount for each in cast("list[object]", found) for amount in _amounts_in(each, currency)
        ]
    if not isinstance(found, dict):
        return []
    parts = cast("dict[str, object]", found)
    amount = parts.get("amount")
    if isinstance(amount, str) and parts.get("currency") == currency:
        return [amount]
    return [each for part in parts.values() for each in _amounts_in(part, currency)]


def parse(text: str) -> File:
    """Read a FILE from its text. Raises FileError as ``read`` does for the same text."""
    return load(json_document(text))


def json_document(text: str) -> object:
    """Read a FILE or a proposal with the same checks on keys, depth and exact numbers."""

    def no_constants(name: str) -> object:
        raise ValueError(f"{name} is not a JSON value")

    try:
        written: object = json.loads(
            text,
            object_pairs_hook=_Pairs,
            parse_constant=no_constants,
            parse_float=_exactly,
        )
    except ValueError as problem:
        raise FileError([f"not readable as JSON: {problem}"]) from problem
    except RecursionError as problem:
        raise FileError(["not readable as JSON: it is nested too deeply"]) from problem
    if _too_deep(written):
        raise FileError(["not readable as JSON: it is nested too deeply"])
    repeats: list[str] = []
    document = _stated_once(written, "", repeats)
    if repeats:
        raise FileError(repeats)
    return document


def asking(file: File, texts: Sequence[str]) -> File:
    """The FILE with the VARIANTs that a question asks about, in the order asked.

    A VARIANT is never written in a FILE: it comes with the question, as JSON text that
    follows the shape ``variant`` of the schema. The id of the VARIANT and of each of its PINs
    is used nowhere in the FILE, and once among the VARIANTs. Each PIN names an OPTION and
    PERSONs of the FILE. Raises FileError where a VARIANT does not follow this, each problem
    with where it is, such as /variants/0/pins/1.
    """

    def no_constants(name: str) -> object:
        raise ValueError(f"{name} is not a JSON value")

    problems: list[str] = []
    documents: list[object] = []
    for number, text in enumerate(texts):
        where = f"/variants/{number}"
        try:
            written: object = json.loads(
                text, object_pairs_hook=_Pairs, parse_constant=no_constants, parse_float=_exactly
            )
        except ValueError as problem:
            problems.append(f"{where}: not readable as JSON: {problem}")
            continue
        except RecursionError:
            problems.append(f"{where}: not readable as JSON: it is nested too deeply")
            continue
        if _too_deep(written):
            problems.append(f"{where}: not readable as JSON: it is nested too deeply")
            continue
        documents.append(_stated_once(written, where, problems))
    if problems:
        raise FileError(problems)
    schema = json.loads(the_schema())
    shapes = schema["$defs"]
    listed: dict[str, object] = {"type": "array", "items": {"$ref": "#/$defs/variant"}}
    asked: dict[str, object] = {
        "$defs": shapes,
        "type": "object",
        "properties": {"variants": listed},
    }
    validator = _validator(asked, shapes)
    whole = {"variants": documents}
    problems = sorted(_describe(error, shapes) for error in validator.iter_errors(whole))
    problems += _unwritable_characters(whole, "")
    if problems:
        raise FileError(problems)
    raw = cast("list[shape.Variant]", documents)
    options = {option.id for option in file.options}
    persons = {person.id for person in file.persons}
    seen = set(file.ids)
    variants: list[Variant] = []
    for number, variant in enumerate(raw):
        where = f"/variants/{number}"
        if variant["id"] in seen:
            problems.append(f"{where}: the id {variant['id']} is used more than once")
        seen.add(variant["id"])
        pins: list[Lock] = []
        for index, pin in enumerate(variant["pins"]):
            at = f"{where}/pins/{index}"
            if pin["id"] in seen:
                problems.append(f"{at}: the id {pin['id']} is used more than once")
            seen.add(pin["id"])
            if pin["lock"] not in options:
                problems.append(f"{at}: {pin['lock']} is not an OPTION in this FILE")
            for person in pin["persons"]:
                if person not in persons:
                    problems.append(f"{at}: {person} is not a PERSON in this FILE")
            pins.append(Lock(pin["id"], pin["lock"], tuple(pin["persons"])))
        variants.append(Variant(variant["id"], variant["name"], tuple(pins)))
    if problems:
        raise FileError(problems)
    return replace(file, variants=tuple(variants))


class _Pairs(list[tuple[str, object]]):
    """One JSON object as it was written: its keys and values in order, repeats included."""


class _AsWritten(Decimal):
    """A number that is not whole, kept exactly as the FILE writes it and shown that way."""

    def __repr__(self) -> str:
        return str(self)


def _exactly(text: str) -> int | _AsWritten:
    """A number written with a fraction or an exponent, with nothing rounded.

    Binary floating point would turn 9.9999999999999999 into 10. A whole number such as 10.0
    becomes the same whole number. Anything else stays exactly as written, so that the schema
    refuses it where it asks for a whole number. Zero is zero with any exponent, however large.
    """
    if _ZERO.fullmatch(text):
        return 0
    try:
        value = _AsWritten(text)
        # ``adjusted`` is the power of ten of the first digit: no arithmetic, so no overflow.
        small = value.is_zero() or value.adjusted() < _MOST_DIGITS
        whole = small and value == value.to_integral_value()
    except ArithmeticError:
        raise ValueError(f"{text} is not a number the format can read") from None
    return int(value) if whole else value


def _about(fact: object, moment: Callable[[str], int | None]) -> tuple[object, ...] | None:
    """What a FACT is about, where another FACT can be about the same thing.

    Two FACTs that state one thing of the same records are about the same thing, such as when
    one OPTION starts, or which OPTIONs one COMPLETE set holds, or which travel one COMPLETE set
    lists, with its span as the FILE states it. None for an OFFER and a BOOKING, each about
    itself, and for a COMPLETE set of travel whose span is no real time: that is a problem of
    its own. ``moment`` gives the moment of a time, or None where it is none.
    """
    said = cast("dict[str, Any]", fact)
    if "complete" in said:
        whole = said["complete"]
        if "leaving" in whole:
            # A time that counts from another moment is about that moment, as the FILE states it.
            ends = [whole["leaving"][end] for end in ("earliest", "latest")]
            earliest, latest = (
                moment(end) if isinstance(end, str) else tuple(sorted(end.items())) for end in ends
            )
            if earliest is None or latest is None:
                return None
            return ("travel", whole.get("from"), whole.get("to"), earliest, latest)
        # Each kind of set names its records under keys of its own. A set of rights names
        # its OFFERs too, which are no part of what it is about.
        kinds = ("satisfies", "requires", "requires_object", "needs_right_for", "transfers")
        return ("complete", *(whole.get(kind) for kind in (*kinds, "rights_to", "for_object")))
    if "booking" in said or "offer" in said:
        return None
    if "now" in said:
        return ("now",)
    if "rate" in said:
        return ("rate", said["rate"]["from"], said["rate"]["to"])
    if "has" in said:
        return ("has", said["person"], said["capability"])
    if "object" in said:
        return ("object", said["object"])
    if "person" in said:
        return ("starts_from", said["person"])
    if "way" in said:
        return ("duration", said["way"])
    option = said["option"]
    for kind in ("requires", "refuses", "needs_right_for", "with_object"):
        if kind in said:
            asked = said[kind]
            return (kind, option, asked.get("object"), asked.get("capability"))
    if "satisfies" in said:
        return ("satisfies", option, said["satisfies"]["want"])
    for what in ("start", "duration", "cutoff"):
        if f"{what}_known_from" in said:
            return ("known_from", option, what)
    kinds = {
        "starts_at": "start",
        "starts_any_time": "start",
        "starts_within": "start",
        "ends_at": "end",
        "duration": "duration",
        "contingent_duration": "duration",
        "controllable_duration": "duration",
        "unavailable": "unavailable",
        "needs_right": "needs_right",
        "arrive_before_start": "cutoff",
    }
    return next((kinds[key], option) for key in kinds if key in said)


def _stated_once(value: object, where: str, problems: list[str]) -> object:
    """The document as plain dictionaries and lists, noting every key an object states twice."""
    if isinstance(value, _Pairs):
        keys = [key for key, _ in value]
        for key in sorted({key for key in keys if keys.count(key) > 1}):
            problems.append(f"{where or 'the FILE'}: states {_shown(key)} more than once")
        return {key: _stated_once(inside, _inside(where, key), problems) for key, inside in value}
    if isinstance(value, list):
        return [
            _stated_once(inside, _inside(where, index), problems)
            for index, inside in enumerate(cast("list[object]", value))
        ]
    return value


def _too_deep(value: object) -> bool:
    """Whether lists and objects nest more deeply than any FILE that follows the format."""
    level: list[object] = [value]
    for _ in range(_DEEPEST):
        inner: list[object] = []
        for each in level:
            if isinstance(each, _Pairs):
                inner += [inside for _, inside in each]
            elif isinstance(each, dict):
                inner += list(cast("dict[str, object]", each).values())
            elif isinstance(each, list):
                inner += cast("list[object]", each)
        if not inner:
            return False
        level = inner
    return True


def _shown(key: str) -> str:
    """A key as it can always be printed: anything but plain letters and marks is escaped."""
    return ascii(key)[1:-1]


def _inside(where: str, key: str | int) -> str:
    """The path to one member of a list or an object, as a JSON Pointer (RFC 6901).

    A slash inside a key is written ``~1`` and a tilde ``~0``, so two different places never
    get the same path. The path of the whole document is empty.
    """
    return f"{where}/{_shown(str(key)).replace('~', '~0').replace('/', '~1')}"


def the_schema() -> str:
    """The text of the JSON Schema that every FILE follows, as Agloe ships it."""
    return resources.files("agloe").joinpath("schema/file.schema.json").read_text(encoding="utf-8")


def _clock_of(text: str) -> str:
    """The time zone that a time names in brackets."""
    return text[text.index("[") + 1 : -1]


def _moments(
    facts: Sequence[Fact], clock_of: Mapping[str, str], sources: dict[str, set[str]]
) -> Callable[[Counted, Fact | Decision], tuple[int, str] | None]:
    """What gives the moment that a time counts from, with the zone of its clock, or None
    where the FILE does not fix it. The FACTs are those that hold.

    The start of an OPTION is fixed by a fixed start, or by a fixed end and an exact duration.
    Its end is fixed by a fixed end, or by a fixed start and an exact duration. The purchase
    of a BOOKING is fixed where it says when it was made. A place of an OFFER is not bought
    yet. Keep the ids of the FACTs used in each calculation for the report to verify.
    """
    starts = {each.option: each for each in facts if isinstance(each, Start)}
    ends = {each.option: each for each in facts if isinstance(each, End)}
    lengths = {each.option: each for each in facts if isinstance(each, Duration)}

    def exact(option: str) -> Duration | None:
        taken = lengths.get(option)
        return None if taken is None or taken.longest != taken.shortest else taken

    def moment(counts: Counted, record: Fact | Decision) -> tuple[int, str] | None:
        if counts.moment == "purchase":
            if isinstance(record, Booking) and record.made is not None:
                return record.made, clock_of[record.id]
            return None
        option = counts.option or ""
        start, end, taken = starts.get(option), ends.get(option), exact(option)
        if counts.moment == "start":
            if start is not None and start.at is not None:
                sources.setdefault(record.id, set()).add(start.id)
                return start.at, clock_of[start.id]
            if start is None and end is not None and taken is not None:
                sources.setdefault(record.id, set()).update((end.id, taken.id))
                return end.at - taken.shortest, clock_of[end.id]
            return None
        if end is not None:
            sources.setdefault(record.id, set()).add(end.id)
            return end.at, clock_of[end.id]
        if start is not None and start.at is not None and taken is not None:
            sources.setdefault(record.id, set()).update((start.id, taken.id))
            return start.at + taken.shortest, clock_of[start.id]
        return None

    return moment


def _comes_before(
    one: tuple[int | None, Counted | None], other: tuple[int | None, Counted | None]
) -> bool | None:
    """Whether one time comes before another, each a moment or a time counted from another
    moment, or None where nobody can tell yet.

    That is told where both moments are known, or where both count from one moment by hours,
    minutes and seconds alone.
    """
    if one[0] is not None and other[0] is not None:
        return one[0] < other[0]

    def by_the_clock(at: int | None, counts: Counted | None) -> tuple[str, str | None, int] | None:
        if at is not None or counts is None or counts.days:
            return None
        return (counts.moment, counts.option, counts.seconds if counts.after else -counts.seconds)

    earlier, later = by_the_clock(*one), by_the_clock(*other)
    if earlier is None or later is None or earlier[:2] != later[:2]:
        return None
    return earlier[2] < later[2]


_THE_PURCHASE = Counted("PT0S", 0, 0, True, "purchase")
"""The purchase itself, as a time counted from it."""


def _in_order(one: Term, other: Term, first: bool) -> bool | None:
    """Whether a term starts before a later one of its list, or None where nobody can tell
    yet. ``first`` says that the one is the first term of the list: where it leaves out its
    time, it starts at the purchase."""
    if other.from_purchase:
        return None
    if one.from_purchase:
        return _comes_before((None, _THE_PURCHASE), (other.since, other.counted)) if first else None
    return _comes_before((one.since, one.counted), (other.since, other.counted))


def _copies(
    window: Window, zones: Sequence[str], repeats: Mapping[str, str], until: int | None
) -> list[Window] | str:
    """The copies of a window that repeats, in the order of time, or the problem that rules
    them out. ``zones`` holds the time zone of each of its three times, as the FILE writes
    it, and ``until`` is the latest earliest start that a copy can have.

    Copy k has each time moved by k times the length: the days go by on the clock of that
    time, and the time of day stays, as for a time that counts from another moment; then the
    hours, minutes and seconds are exact.
    """
    if window.counted != (None, None, None):
        return "a window that repeats states each of its times itself"
    if window.earliest is None:
        return "a window that repeats states its earliest start"
    if until is None:
        return "the time until which it repeats is no time"
    every = repeats["every"]
    days, seconds = counted(every)
    if not days and not seconds:
        return "a window repeats every so long, above no time"
    if until < window.earliest:
        return "it repeats until a time before its earliest start"
    times = (window.earliest, window.latest, window.ends_by)
    copies: list[Window] = []
    while True:
        k = len(copies)
        moved = Counted(every, k * days, k * seconds, True, "start")
        try:
            earliest, latest, ends_by = (
                None if moment is None else moved.counted_from(moment, zone)
                for moment, zone in zip(times, zones, strict=True)
            )
        except Unwritable:
            return "a copy of the window would be outside the years 0001 to 9999"
        if earliest is None or earliest > until:
            break
        if k == MOST_COPIES:
            return f"it repeats more than {MOST_COPIES} times"
        copies.append(Window(earliest, latest, ends_by, run=Run(every, k, 0)))
    return [replace(copy, run=Run(every, at, len(copies))) for at, copy in enumerate(copies)]


def _window_problems(window: Window) -> list[str]:
    """The problems of the times of a window, where they can be told apart: the latest start
    and the latest end come no earlier than the earliest start, and the latest end no earlier
    than the latest start."""
    earliest = (window.earliest, window.counted[0])
    latest = (window.latest, window.counted[1])
    ends_by = (window.ends_by, window.counted[2])
    found: list[str] = []
    if _comes_before(latest, earliest):
        found.append("the latest start is before the earliest start")
    if _comes_before(ends_by, earliest):
        found.append("the latest end is before the earliest start")
    if _comes_before(ends_by, latest):
        found.append("the latest end is before the latest start")
    return found


def _span_problems(span: Complete) -> list[str]:
    """The problem of the span of a COMPLETE set of travel, where its ends can be told apart."""
    if _comes_before((span.latest, span.counted[1]), (span.earliest, span.counted[0])):
        return ["the span ends before it starts"]
    return []


def _counts_from(fact: Fact) -> list[Counted]:
    """Each time of a FACT about when an OPTION starts or ends, or about the span of a
    COMPLETE set of travel, that counts from another moment."""
    if isinstance(fact, Start):
        counted = [fact.counted, *(each for window in fact.windows for each in window.counted)]
    elif isinstance(fact, (End, Complete)):
        counted = [*fact.counted] if isinstance(fact, Complete) else [fact.counted]
    else:
        counted = []
    return [each for each in counted if each is not None]


def _timed(
    fact: Fact,
    moment: Callable[[Counted, Fact], tuple[int, str] | None],
    clock_of: dict[str, str],
) -> tuple[Fact, tuple[Counted, ...]]:
    """A FACT about when an OPTION starts or ends, or about the span of a COMPLETE set of
    travel, with each time that counts from another moment worked out where the FILE fixes
    that moment, and the times that count from a moment that it does not fix yet. A fixed
    start or end is on the clock of the moment it counts from. Raises Unwritable where a time
    is outside the years 0001 to 9999."""
    waits: list[Counted] = []

    def worked_out[T: int | None](at: T, counts: Counted | None) -> T | int:
        if counts is None:
            return at
        start = moment(counts, fact)
        if start is None:
            waits.append(counts)
            return at
        return counts.counted_from(*start)

    if isinstance(fact, (Start, End)) and fact.counted is not None:
        found = moment(fact.counted, fact)
        if found is not None:
            clock_of[fact.id] = found[1]

    if isinstance(fact, Start):
        windows = tuple(
            replace(
                each,
                earliest=worked_out(each.earliest, each.counted[0]),
                latest=worked_out(each.latest, each.counted[1]),
                ends_by=worked_out(each.ends_by, each.counted[2]),
            )
            for each in fact.windows
        )
        return replace(fact, at=worked_out(fact.at, fact.counted), windows=windows), tuple(waits)
    if isinstance(fact, End):
        return replace(fact, at=worked_out(fact.at, fact.counted)), tuple(waits)
    if isinstance(fact, Complete):
        earliest = worked_out(fact.earliest, fact.counted[0])
        latest = worked_out(fact.latest, fact.counted[1])
        return replace(fact, earliest=earliest, latest=latest), tuple(waits)
    return fact, ()


def _with_counted_times(
    facts: Sequence[Fact],
    clock_of: dict[str, str],
    sources: dict[str, set[str]],
    terms_at: Mapping[tuple[str, str], str],
    records_at: Mapping[str, str],
    problems: list[str],
) -> tuple[list[Fact], list[Untimed], list[Tied]]:
    """The FACTs that hold, with each time that counts from another moment worked out where
    the FILE fixes that moment, and the problems of the times noted. Then the FACTs about
    when an OPTION starts or ends, or about the span of a COMPLETE set of travel, that count
    a time from a moment that the FILE does not fix: nobody knows that time yet, so the FILE
    is read without them. Last, those of them whose time moves with the plan, as ``_tied``
    gives them: each plan gives that time, so the list of those that nobody knows has none
    of them. A FACT that ties the start of its OPTION to another's is in a list of its own,
    and one about windows holds with its times that move.

    Those FACTs come first: one OPTION's start can count from another's end, which counts from
    a third. So they are worked out in turns, each with the moments that the turns before fixed,
    until a turn fixes nothing more. A moment that a FACT whose time nobody knows would fix is
    not fixed.

    The terms of a list come in the order of time: each starts after every term before it
    whose time can be told apart from its own. An OFFER goes on sale before it expires, where
    the two can be told apart. The times of a window and of a span come in their order too.
    """
    facts = list(facts)
    waiting = {fact.id for fact in facts if _counts_from(fact)}
    untimed: list[Untimed] = []
    while waiting:
        moment = _moments([fact for fact in facts if fact.id not in waiting], clock_of, sources)
        fixed = False
        last: list[Untimed] = []
        for place, fact in enumerate(facts):
            if fact.id not in waiting:
                continue
            try:
                timed, waits = _timed(fact, moment, clock_of)
            except Unwritable:
                where = records_at.get(fact.id, "")
                problems.append(f"{where}: a time of it is outside the years 0001 to 9999")
                timed, waits = fact, ()
            if not waits:
                facts[place] = timed
                waiting.discard(fact.id)
                fixed = True
            else:
                last.append(Untimed(timed, waits))
        if not fixed:
            untimed = last
            break
    # Of those that count from a moment that the FILE does not fix, some move with the plan.
    lengths = {fact.option: fact for fact in facts if isinstance(fact, Duration)}
    with_ends = {fact.option for fact in facts if isinstance(fact, End)}
    tied: list[Tied] = []
    moving: dict[str, Start | Complete] = {}
    for each in untimed:
        moves = _tied(each.fact, lengths, with_ends)
        if isinstance(moves, Tied):
            tied.append(moves)
        elif moves is not None:
            moving[moves.id] = moves
    tying = {each.fact.id for each in tied}
    untimed = [each for each in untimed if each.fact.id not in tying | moving.keys()]
    facts = [moving.get(fact.id, fact) for fact in facts if fact.id not in waiting - moving.keys()]
    for fact in [*facts, *(each.fact for each in untimed)]:
        where = records_at.get(fact.id, "")
        if not _counts_from(fact):
            continue
        if isinstance(fact, Start):
            for place, window in enumerate(fact.windows):
                at = f"{where}/starts_within/{place}"
                problems += [f"{at}: {each}" for each in _window_problems(window)]
        elif isinstance(fact, Complete):
            problems += [f"{where}: {each}" for each in _span_problems(fact)]
    # A fixed end comes no earlier than the fixed start that the FILE states with it.
    starts = {fact.option: fact for fact in facts if isinstance(fact, Start)}
    for fact in facts:
        start = starts.get(fact.option) if isinstance(fact, End) else None
        if not isinstance(fact, End) or start is None or start.at is None:
            continue
        if (fact.counted or start.counted) and fact.at < start.at:
            where = records_at.get(fact.id, "")
            problems.append(f"{where}: the fixed end is before the fixed start")
    moment = _moments(facts, clock_of, sources)

    def worked_out(at: int | None, counts: Counted | None, record: Fact, where: str) -> int | None:
        start = None if counts is None else moment(counts, record)
        if counts is None or start is None:
            return at
        try:
            return counts.counted_from(*start)
        except Unwritable:
            problems.append(f"{where}: it is outside the years 0001 to 9999")
            return None

    found: list[Fact] = []
    for fact in facts:
        if isinstance(fact, KnownFrom) and fact.counted is not None:
            where = records_at.get(fact.id, "")
            fact = replace(
                fact, at=worked_out(None, fact.counted, fact, f"{where}/{fact.what}_known_from")
            ).moving(lengths)
        if isinstance(fact, Offer):
            where = records_at.get(fact.id, "")
            fact = replace(
                fact,
                expires=worked_out(
                    fact.expires, fact.expires_counted, fact, f"{where}/offer/expires"
                ),
                opens=worked_out(fact.opens, fact.opens_counted, fact, f"{where}/offer/opens"),
            ).moving(lengths)
            if (
                _comes_before(
                    (fact.opens, fact.opens_counted), (fact.expires, fact.expires_counted)
                )
                is False
            ):
                problems.append(f"{where}: the OFFER goes on sale only once it has expired")
        if not isinstance(fact, (Booking, Offer)):
            found.append(fact)
            continue
        lists: dict[str, tuple[Term, ...]] = {}
        for kind in ("cancelling", "changing"):
            where = terms_at.get((fact.id, kind), "")
            terms: list[Term] = []
            for at, term in enumerate(fact.terms(kind)):
                counts = term.counted
                start = None if counts is None else moment(counts, fact)
                if counts is not None and start is not None:
                    try:
                        term = replace(term, since=counts.counted_from(*start))
                    except Unwritable:
                        problems.append(f"{where}/{at}: it starts outside the years 0001 to 9999")
                if any(
                    _in_order(earlier, term, place == 0) is False
                    for place, earlier in enumerate(terms)
                ):
                    problems.append(f"{where}/{at}: it does not start after the term before it")
                terms.append(term)
            lists[kind] = tuple(terms)
        if isinstance(fact, Booking) and fact.paid is not None:
            where = records_at.get(fact.id, "")
            paid = tuple(
                replace(
                    part,
                    due=worked_out(
                        part.due, part.due_counted, fact, f"{where}/booking/paid/{at}/due"
                    ),
                )
                for at, part in enumerate(fact.paid)
            )
            fact = replace(fact, paid=paid)
        found.append(
            replace(fact, cancelling=lists["cancelling"], changing=lists["changing"]).moving(
                lengths
            )
        )
    return found, untimed, tied


def _tied_again(
    facts: Sequence[Fact],
    tied: Sequence[Tied],
    untimed: Sequence[Untimed],
    record: str,
) -> tuple[tuple[Fact, ...], tuple[Tied, ...], tuple[Untimed, ...]]:
    """The FACTs that hold, those that tie the start of an OPTION to another's, and those
    whose time nobody knows yet, once ``record`` is left out of a FILE that has these FACTs
    left. A FACT about windows whose times move with the plan holds where they still can.
    Each list stays in the order it had."""
    lengths = {fact.option: fact for fact in facts if isinstance(fact, Duration)}
    moving = [
        fact
        for fact in facts
        if (isinstance(fact, Start) and fact.moving())
        or (isinstance(fact, Complete) and fact.moves != (None, None))
    ]
    counted = [
        *(each.fact for each in tied),
        *(each.fact for each in untimed),
        *(_unmoved(fact) for fact in moving),
    ]
    with_ends = {
        fact.option for fact in [*facts, *counted] if isinstance(fact, End) and fact.id != record
    }
    waits = {each.fact.id: each for each in untimed}
    again: list[Tied] = []
    still: list[Untimed] = []
    holds: dict[str, Start | Complete] = {}
    for fact in counted:
        if fact.id == record:
            continue
        found = _tied(fact, lengths, with_ends)
        if isinstance(found, Tied):
            again.append(found)
        elif found is not None:
            holds[found.id] = found
        else:
            still.append(waits.get(fact.id) or Untimed(fact, _not_known(fact)))
    order = {fact.id: number for number, fact in enumerate(counted)}
    return (
        tuple(holds.get(fact.id, fact) for fact in facts if fact not in moving or fact.id in holds),
        tuple(sorted(again, key=lambda each: order[each.fact.id])),
        tuple(sorted(still, key=lambda each: order[each.fact.id])),
    )


def _unmoved[T: Start | Complete](fact: T) -> T:
    """A FACT about windows or about a span as the FILE states it, before any of its times
    moves with the plan."""
    if isinstance(fact, Complete):
        return replace(fact, moves=(None, None))
    windows = tuple(replace(window, moves=(None, None, None)) for window in fact.windows)
    return replace(fact, windows=windows)


def _not_known(fact: Fact) -> tuple[Counted, ...]:
    """How a FACT counts each of its times that nobody knows yet: those not worked out."""
    if isinstance(fact, Complete):
        ends = zip((fact.earliest, fact.latest), fact.counted, strict=True)
        return tuple(counts for at, counts in ends if counts is not None and at is None)
    if not isinstance(fact, Start):
        return tuple(_counts_from(fact))
    stated = [(fact.at, fact.counted)]
    stated += [
        each
        for window in fact.windows
        for each in zip(
            (window.earliest, window.latest, window.ends_by), window.counted, strict=True
        )
    ]
    return tuple(counts for at, counts in stated if counts is not None and at is None)


def _tied(
    fact: Fact, lengths: Mapping[str, Duration], with_ends: Set[str]
) -> Tied | Start | Complete | None:
    """How a FACT that counts a time from a moment that the FILE does not fix moves with the
    plan, or None where it does not.

    A FACT that states a fixed start, of an OPTION with no fixed end, or a fixed end, of an
    OPTION with an exact duration, ties the start of its OPTION to another's, where it counts
    that time by hours, minutes and seconds from the start of another OPTION, or from the end
    of one with an exact duration. A FACT about windows holds with each of its times that
    nobody knows moving with the plan, where each counts in that way, and so does a FACT
    about the span of a COMPLETE set of travel.
    """
    if isinstance(fact, Complete):
        ends: list[Moving | None] = []
        for at, counts in zip((fact.earliest, fact.latest), fact.counted, strict=True):
            moving = None if at is not None else _moving(counts, lengths)
            if at is None and moving is None:
                return None
            ends.append(moving)
        return replace(fact, moves=(ends[0], ends[1]))

    if isinstance(fact, Start) and fact.windows:
        windows: list[Window] = []
        for window in fact.windows:
            found: list[Moving | None] = []
            times = (window.earliest, window.latest, window.ends_by)
            for at, counts in zip(times, window.counted, strict=True):
                moving = None if at is not None else _moving(counts, lengths)
                if at is None and counts is not None and moving is None:
                    return None
                found.append(moving)
            windows.append(replace(window, moves=(found[0], found[1], found[2])))
        return replace(fact, windows=tuple(windows))
    if isinstance(fact, Start) and fact.option not in with_ends:
        tie, lasts = _moving(fact.counted, lengths), 0
    elif isinstance(fact, End):
        tie, lasts = _moving(fact.counted, lengths), _exact(fact.option, lengths)
    else:
        return None
    if tie is None or lasts is None:
        return None
    return Tied(fact, fact.option, tie[0], tie[1] - lasts)


def _terms_moving(terms: Sequence[Term], lengths: Mapping[str, Duration]) -> tuple[Term, ...]:
    """The same terms, each with a time that moves with the plan worked out from these lengths
    of OPTIONs."""
    return tuple(
        replace(term, moves=None if term.since is not None else _moving(term.counted, lengths))
        for term in terms
    )


def _exact(option: str, lengths: Mapping[str, Duration]) -> int | None:
    """How long an OPTION takes, where a FACT says exactly. Otherwise None."""
    taken = lengths.get(option)
    if taken is None or taken.contingent or taken.controllable:
        return None
    return taken.shortest if taken.longest == taken.shortest else None


def _moving(counts: Counted | None, lengths: Mapping[str, Duration]) -> Moving | None:
    """The OPTION from whose start a time that moves with the plan counts, and how many seconds
    after that start it comes. None where it does not move with the plan: it counts days, from
    no OPTION, or from the end of an OPTION with no exact duration. ``lengths`` holds the FACT
    about how long each OPTION takes."""
    if counts is None or counts.days or counts.option is None:
        return None
    seconds = counts.seconds if counts.after else -counts.seconds
    if counts.moment == "end":
        taken = _exact(counts.option, lengths)
        if taken is None:
            return None
        seconds += taken
    return (counts.option, seconds)


def load(document: object) -> File:
    """Turn a parsed JSON document into a FILE. Raises FileError if it breaks the format."""
    if _too_deep(document):
        raise FileError(["the FILE: it is nested too deeply"])
    schema = json.loads(the_schema())
    shapes = schema["$defs"]
    validator = _validator(schema, shapes)
    problems = sorted(_describe(error, shapes) for error in validator.iter_errors(document))
    problems += _unwritable_characters(document, "")
    if problems:
        raise FileError(problems)
    raw = cast("shape.File", document)

    seen: set[str] = set()

    def claim(where: str, id: str) -> None:
        if id in seen:
            problems.append(f"{where}: the id {id} is used more than once")
        seen.add(id)

    def known(where: str, id: str, kind: str, ids: set[str]) -> bool:
        if id not in ids:
            article = "an" if kind[0] in "AEIOU" else "a"
            problems.append(f"{where}: {id} is not {article} {kind} in this FILE")
        return id in ids

    zones: list[str] = []
    clocks: list[str] = []  # the time zone of the time now: it decides nothing where others do
    # The time zone of the first time that each record states, by where the record is.
    stated_in: dict[str, str] = {}
    # False while the FACTs are read for one that another outranks: its times choose no zone.
    counting = True

    def when(where: str, text: str, of_the_trip: bool = True, counts: bool = True) -> int | None:
        """The moment a time states. None, with the problem noted, where it is no real time.

        ``counts`` is False for the time of a DECISION that is undone, and for when a record
        was made or found out: it is checked like any time, and it does not choose the zone
        of a report. Nor does a time of a FACT that another outranks.
        """
        try:
            moment = instant(text)
        except ValueError:
            problems.append(f"{where}: {text} is not a real date and time")
            return None
        disagreement = _zone_problem(text)
        if disagreement is not None:
            problems.append(f"{where}: {disagreement}")
            return None
        zone = text[text.index("[") + 1 : -1]
        if counts and counting:
            (zones if of_the_trip else clocks).append(zone)
        if counts:
            stated_in.setdefault("/".join(where.split("/")[:3]), zone)
        return moment

    # Where each list of terms is, by the id of its BOOKING or OFFER and its kind: whether
    # they come in the order of time is known only once every time of the FILE is.
    terms_at: dict[tuple[str, str], str] = {}
    records_at: dict[str, str] = {}  # where each record with a time to work out is in the FILE

    def counted_stated(where: str, stated: object, of_a_term: bool = False) -> Counted:
        """A time that the FILE states as a length of time from another moment, with the
        OPTION it names checked. Only a term counts from the purchase: nothing else is
        about a purchase."""
        said = cast("dict[str, str]", stated)
        days, seconds = counted(said["length"])
        option = said.get("of")
        if option is not None:
            known(where, option, "OPTION", option_ids)
        moment = said.get("before", said.get("after", ""))
        if moment == "purchase" and not of_a_term:
            problems.append(f"{where}: only a term counts from the purchase")
        return Counted(said["length"], days, seconds, "after" in said, moment, option)

    def offer_time(where: str, stated: object, name: str) -> tuple[int | None, Counted | None]:
        """When an OFFER expires or goes on sale: the moment, or the time as the FILE counts
        it from another moment, which is worked out once every FACT is read. Nothing is
        bought before an OFFER goes on sale or expires, so neither counts from a purchase."""
        if stated is None:
            return None, None
        if isinstance(stated, str):
            return when(where, stated), None
        return None, counted_stated(f"{where}/offer/{name}", stated)

    def option_time(
        where: str, stated: object, name: str, option: str | None = None
    ) -> tuple[int | None, Counted | None]:
        """A time of an OPTION or of a COMPLETE set of travel: the moment, or the time as the
        FILE counts it from another moment, which is worked out once every FACT is read. An
        OPTION's own time counts from another OPTION, and nothing here from a purchase.
        ``name`` is where the time is in the record at ``where``: a problem of the way it
        counts names it."""
        if isinstance(stated, str):
            return when(where, stated), None
        there = f"{where}/{name}"
        counts = counted_stated(there, stated)
        if option is not None and counts.option == option:
            problems.append(f"{there}: a time of {option} counts from another OPTION")
        return None, counts

    def terms_stated(
        where: str,
        stated: Sequence[shape.TermForCancelling | shape.TermForChanging],
        id: str,
        kind: str,
    ) -> tuple[Term, ...]:
        """The terms of one list of a BOOKING or an OFFER, with the problems of the list noted.

        A term that counts from another moment has no time yet: it is worked out once every
        FACT is read.
        """
        terms_at[(id, kind)] = where
        terms: list[Term] = []
        for at, term in enumerate(stated):
            there = f"{where}/{at}"
            since, counts = None, None
            if "from" in term and isinstance(term["from"], str):
                since = when(there, term["from"])
            elif "from" in term:
                counts = counted_stated(f"{there}/from", term["from"], of_a_term=True)
            if terms and "from" not in term:
                problems.append(f"{there}: only the first term can leave out when it starts")
            lost = None
            if "costs" in term:
                named = [each["currency"] for each in term["costs"]]
                for each in sorted({each for each in named if named.count(each) > 1}):
                    problems.append(f"{there}: it states {each} more than once")
                amounts = [
                    Money(Decimal(each["amount"]), each["currency"]) for each in term["costs"]
                ]
                lost = tuple(each for each in amounts if each.amount)
            terms.append(Term(since, lost, "accepted" in term, counts))
        return tuple(terms)

    persons = tuple(Person(p["id"], p["name"]) for p in raw["persons"])
    places = tuple(Place(p["id"], p["name"]) for p in raw["places"])
    for kind, records in (("persons", persons), ("places", places)):
        for index, record in enumerate(records):
            claim(f"/{kind}/{index}", record.id)
    person_ids = {person.id for person in persons}
    place_ids = {place.id for place in places}
    budgets: list[Budget] = []
    for index, budget in enumerate(raw.get("budgets", ())):
        where = f"/budgets/{index}"
        claim(where, budget["id"])
        for person in budget["persons"]:
            known(where, person, "PERSON", person_ids)
        budgets.append(
            Budget(
                budget["id"],
                budget["name"],
                tuple(budget["persons"]),
                tuple(budget["currencies"]),
                tuple(budget.get("objects", ())),
            )
        )

    held = {budget.id: budget.currencies for budget in budgets}
    budget_ids = set(held)
    capabilities = tuple(Capability(c["id"], c["name"]) for c in raw.get("capabilities", ()))
    for index, capability in enumerate(capabilities):
        claim(f"/capabilities/{index}", capability.id)
    capability_ids = {capability.id for capability in capabilities}
    objects = tuple(Object(each["id"], each["name"]) for each in raw.get("objects", ()))
    for index, thing in enumerate(objects):
        claim(f"/objects/{index}", thing.id)
    object_ids = {thing.id for thing in objects}
    for index, budget in enumerate(budgets):
        for thing in budget.objects:
            known(f"/budgets/{index}", thing, "OBJECT", object_ids)
    options: list[Option] = []
    for index, option in enumerate(raw["options"]):
        where = f"/options/{index}"
        claim(where, option["id"])
        if "place" in option:
            known(where, option["place"], "PLACE", place_ids)
            options.append(Option(option["id"], option["name"], option["place"], option["place"]))
        else:
            known(where, option["from"], "PLACE", place_ids)
            known(where, option["to"], "PLACE", place_ids)
            if option["from"] == option["to"]:
                problems.append(f"{where}: an OPTION that moves needs two different PLACEs")
            options.append(Option(option["id"], option["name"], option["from"], option["to"]))
    option_ids = {option.id for option in options}

    ways: list[Way] = []
    for index, way in enumerate(raw["ways"]):
        where = f"/ways/{index}"
        claim(where, way["id"])
        origin, destination = way["between"] if "between" in way else (way["from"], way["to"])
        known(where, origin, "PLACE", place_ids)
        known(where, destination, "PLACE", place_ids)
        if origin == destination:
            problems.append(f"{where}: a WAY needs two different PLACEs")
        ways.append(Way(way["id"], way["name"], origin, destination, "between" in way))
    way_ids = {way.id for way in ways}
    # A PERSON, a PLACE, an OPTION, a WAY, a BUDGET, a CAPABILITY or an OBJECT can name the
    # records of its own kind that it replaces: the thing itself changed. What the FILE is read
    # without is worked out once every record is checked.
    entity_lists: tuple[tuple[str, Sequence[Mapping[str, Any]], set[str]], ...] = (
        ("persons", raw["persons"], person_ids),
        ("places", raw["places"], place_ids),
        ("budgets", raw.get("budgets", []), budget_ids),
        ("capabilities", raw.get("capabilities", []), capability_ids),
        ("objects", raw.get("objects", []), object_ids),
        ("options", raw["options"], option_ids),
        ("ways", raw["ways"], way_ids),
    )
    records_replaced: dict[str, list[str]] = {}  # the ids of the records that replace each
    replacing_records: dict[str, list[str]] = {}  # the ids of the records that each replaces
    for kind, records, ids in entity_lists:
        named = _KINDS[kind]
        article = "an" if named[0] in "AEIOU" else "a"
        for index, record in enumerate(records):
            where = f"/{kind}/{index}"
            for target in record.get("replaces", ()):
                if target == record["id"]:
                    problems.append(f"{where}: {article} {named} does not replace itself")
                elif known(where, target, named, ids):
                    records_replaced.setdefault(target, []).append(record["id"])
                    replacing_records.setdefault(record["id"], []).append(target)
    # A record that replaces one that replaces it, in the end, leaves none of them standing.
    for kind, records, _ in entity_lists:
        for index, record in enumerate(records):
            seen_records: set[str] = set()
            ahead = list(replacing_records.get(record["id"], ()))
            while ahead:
                each = ahead.pop()
                if each == record["id"]:
                    named = _KINDS[kind]
                    article = "an" if named[0] in "AEIOU" else "a"
                    problems.append(
                        f"/{kind}/{index}: {each} replaces {article} {named} that replaces it"
                    )
                    break
                if each not in seen_records:
                    seen_records.add(each)
                    ahead += replacing_records.get(each, ())

    wants: list[Want] = []
    # Where each WANT for each day is, and whether it names its first day and its last day.
    each_day_at: list[tuple[str, str, bool, bool]] = []
    # Every entry of each holder, by the WANT and the PERSON, in the order in which they were
    # stated: when, and the entry's place among the holders.
    entries_of: dict[tuple[str, str], list[tuple[tuple[int, int], int | str]]] = {}
    wanted: list[Stated] = []  # who stated each WANT, and when
    every_entry: list[Held] = []  # each entry of the WANTs' holders
    restated: list[Restated] = []
    for index, want in enumerate(raw["wants"]):
        where = f"/wants/{index}"
        claim(where, want["id"])
        known(f"{where}/by", want["by"], "PERSON", person_ids)
        moment = when(where, want["at"], counts=False)
        if moment is not None:
            wanted.append(Stated(want["id"], want["by"], moment))
        # Each WANT and each entry of its holders says who stated it and when. Of a PERSON's
        # entries, the one stated later holds, and of two stated at one instant, the one later
        # in the list. The WANT is read with that entry alone.
        holding: dict[str, tuple[tuple[int, int], Held | None, int | str]] = {}
        entries: list[tuple[str, Held | None]] = []
        for entry, each in enumerate(want["holders"]):
            there, person = f"{where}/holders/{entry}", each["person"]
            known(where, person, "PERSON", person_ids)
            known(f"{there}/by", each["by"], "PERSON", person_ids)
            moment = when(there, each["at"], counts=False)
            record = None
            if moment is not None:
                record = Held(want["id"], entry, person, each["degree"], each["by"], moment)
                every_entry.append(record)
            stamp = (moment or 0, entry)
            entries_of.setdefault((want["id"], person), []).append((stamp, each["degree"]))
            entries.append((person, record))
            if person not in holding or holding[person][0] < stamp:
                holding[person] = (stamp, record, each["degree"])
        for person, record in entries:
            latest = holding[person][1]
            if record is not None and latest is not None and record is not latest:
                restated.append(Restated(record, latest))
        by_degree: dict[int | str, list[str]] = {10: [], -10: [], 0: [], "like": [], "dislike": []}
        for person, (_, _, degree) in holding.items():
            by_degree[degree].append(person)
        musts, must_nots, indifferent = (tuple(by_degree[degree]) for degree in (10, -10, 0))
        likes, dislikes = tuple(by_degree["like"]), tuple(by_degree["dislike"])
        asks = want.get("itinerary", {})
        ends_at = asks.get("ends_at")
        if ends_at is not None:
            known(where, ends_at, "PLACE", place_ids)
        limit = asks.get("at_most")
        # A whole number can come as 2.0 from a document that is no text: it is the number 2.
        at_most = None
        if limit is not None:
            daily = limit.get("each_day")
            stretch = (
                None
                if daily is None
                else _stretch(f"{where}/itinerary/at_most", daily, problems)[0]
            )
            times = limit.get("times")
            spent = limit.get("duration")
            seconds = None if spent is None else length(spent)
            if seconds == 0:
                problems.append(
                    f"{where}: a limit of no time at all is a must-not, so its duration is above"
                    " nothing"
                )
            at_most = AtMost(None if times is None else int(times), limit["of"], stretch, seconds)
        least = asks.get("at_least")
        at_least = None
        if least is not None:
            times = least.get("times")
            spent = least.get("duration")
            seconds = None if spent is None else length(spent)
            if seconds == 0:
                problems.append(
                    f"{where}: at least no time at all asks nothing, so its duration is above"
                    " nothing"
                )
            stretch = None
            daily = least.get("each_day")
            if daily is not None:
                stretch, bounds = _stretch(f"{where}/itinerary/at_least", daily, problems)
                each_day_at.append(
                    (
                        f"{where}/itinerary/at_least",
                        "limit",
                        bounds[0] is not None,
                        bounds[1] is not None,
                    )
                )
            at_least = AtLeast(None if times is None else int(times), least["of"], seconds, stretch)
        timing = asks.get("starts") or asks.get("ends")
        time_of_day = None
        if timing is not None:
            zone = timing["time_zone"]
            key = "ends" if "ends" in asks else "starts"
            dates: list[int | None] = []
            for end in ("first_day", "last_day"):
                written = cast("dict[str, str]", timing).get(end)
                try:
                    dates.append(
                        None if written is None else date.fromisoformat(written).toordinal()
                    )
                except ValueError:
                    problems.append(f"{where}/itinerary/{key}/{end}: {written} is not a real date")
                    dates.append(None)
            if dates[0] is not None and dates[1] is not None and dates[1] < dates[0]:
                problems.append(f"{where}/itinerary/{key}: the last day is before the first day")
            if is_a_time_zone(zone):
                earliest, latest = (timing.get(end) for end in ("not_before", "not_after"))
                time_of_day = TimeOfDay(
                    timing["of"],
                    zone,
                    None if earliest is None else _on_the_clock(earliest),
                    None if latest is None else _on_the_clock(latest),
                    ends="ends" in asks,
                    first=dates[0],
                    last=dates[1],
                )
            else:
                problems.append(f"{where}: {zone} is not a time zone in the time-zone database")
        shares_with = tuple(asks.get("shares_with", ()))
        for person in shares_with:
            known(where, person, "PERSON", person_ids)
        with_whom = asks.get("together")
        together = None
        if with_whom is not None:
            for person in with_whom["with"]:
                known(where, person, "PERSON", person_ids)
            together = Together(tuple(with_whom["with"]), with_whom.get("of"))
        more_of, less_of = asks.get("more"), asks.get("less")
        counts = None
        # A preference about an amount for each day names its stretch.
        daily_counts = None
        for key, said in (("more", more_of), ("less", less_of)):
            if said is not None and "each_day" in said:
                daily_counts, bounds = _stretch(
                    f"{where}/itinerary/{key}", said["each_day"], problems
                )
                each_day_at.append(
                    (
                        f"{where}/itinerary/{key}",
                        "WANT",
                        bounds[0] is not None,
                        bounds[1] is not None,
                    )
                )
        # A whole number can come as 3.0 from a document that is no text: it is the number 3.
        if more_of is not None and "times" in more_of:
            times = more_of["times"]
            fine, few = times.get("fine"), times.get("too_little")
            counts = _counts(where, problems, more_of["of"], True, fine, few)
        elif less_of is not None and "times" in less_of:
            times = less_of["times"]
            fine, many = times.get("fine"), times.get("too_much")
            counts = _counts(where, problems, less_of.get("of", ""), False, fine, many)
        elif more_of is not None and "duration" in more_of:
            spans = more_of["duration"]
            counts = Counts(more_of["of"], True, time=True)
            # The schema holds both lengths or neither.
            if "fine" in spans and "too_little" in spans:
                fine, too_little = length(spans["fine"]), length(spans["too_little"])
                if fine <= too_little:
                    problems.append(
                        f"{where}: the time that is fine is not more than what is too little"
                    )
                    counts = None
                else:
                    counts = replace(counts, fine=fine, too=too_little)
        elif less_of is not None and "duration" in less_of:
            spans = less_of["duration"]
            counts = Counts(less_of.get("of", ""), False, time=True)
            # The schema holds both lengths or neither.
            if "fine" in spans and "too_much" in spans:
                fine, too_much = length(spans["fine"]), length(spans["too_much"])
                if fine >= too_much:
                    problems.append(
                        f"{where}: the time that is fine is not less than what is too much"
                    )
                    counts = None
                else:
                    counts = replace(counts, fine=fine, too=too_much)
        if counts is not None and daily_counts is not None:
            counts = replace(counts, stretch=daily_counts)
        # A preference about the time of day: the WANT it names, whether it prefers later,
        # the zone, what is fine and what is too early or too late, where it names them, and
        # whether it is about when an OPTION is over. The schema holds both times or neither.
        timed: tuple[str, bool, str, str | None, str | None, bool] | None = None
        if more_of is not None and ("starts" in more_of or "ends" in more_of):
            ending = "ends" in more_of
            later_on = more_of["ends"] if "ends" in more_of else more_of["starts"]
            fine_at, too_at = later_on.get("fine"), later_on.get("too_little")
            timed = (more_of["of"], True, later_on["time_zone"], fine_at, too_at, ending)
        elif less_of is not None and ("starts" in less_of or "ends" in less_of):
            ending = "ends" in less_of
            earlier = less_of["ends"] if "ends" in less_of else less_of["starts"]
            fine_at, too_at = earlier.get("fine"), earlier.get("too_much")
            of = less_of.get("of", "")
            timed = (of, False, earlier["time_zone"], fine_at, too_at, ending)
        starts_preferred = None
        if timed is not None:
            of, sooner_or_later, zone, fine_at, too_at, ending = timed
            starts_preferred = StartPreferred(of, sooner_or_later, zone, ends=ending)
            if not is_a_time_zone(zone):
                problems.append(f"{where}: {zone} is not a time zone in the time-zone database")
                starts_preferred = None
            elif fine_at is not None and too_at is not None:
                fine, too = _on_the_clock(fine_at), _on_the_clock(too_at)
                if fine <= too if sooner_or_later else fine >= too:
                    which = (
                        "later than what is too early"
                        if sooner_or_later
                        else "earlier than what is too late"
                    )
                    problems.append(f"{where}: the time that is fine is not {which}")
                    starts_preferred = None
                else:
                    starts_preferred = replace(starts_preferred, fine=fine, too=too)
        about = asks.get("about")
        near = None if about is None else about.get("starts")
        near_times = None if about is None else about.get("times")
        if about is not None and near is not None:
            starts_preferred = _near_a_time(where, problems, about["of"], near)
        elif about is not None and near_times is not None:
            # A best count, and how far from it is too far where it names that.
            best, spread = near_times["best"], near_times.get("give_or_take")
            counts = Counts(
                about["of"], None, int(best), spread=None if spread is None else int(spread)
            )
        spending = None if less_of is None else less_of.get("money")
        spends = None
        if less_of is not None and spending is not None:
            currency = spending["currency"]
            fine = too_much = None
            # Without amounts of its own, as many decimal places as the prices and payments of
            # the FILE in its currency are written with.
            decimals = max(
                (
                    -int(Decimal(amount).as_tuple().exponent)
                    for amount in _amounts_in(raw["facts"], currency)
                ),
                default=0,
            )
            # The schema holds both amounts or neither.
            if "fine" in spending and "too_much" in spending:
                ends = (spending["fine"], spending["too_much"])
                fine = Money(Decimal(ends[0]), currency).units
                too_much = Money(Decimal(ends[1]), currency).units
                if fine >= too_much:
                    problems.append(
                        f"{where}: what is fine to spend is not less than what is too much"
                    )
                decimals = max(-int(Decimal(each).as_tuple().exponent) for each in ends)
            spends = Spends(currency, less_of.get("of"), fine, too_much, None, decimals)
        each_day = None
        daily = want.get("each_day")
        if daily is not None:
            each_day, bounds = _stretch(where, daily, problems)
            each_day_at.append((where, "WANT", bounds[0] is not None, bounds[1] is not None))
        wants.append(
            Want(
                want["id"],
                want["name"],
                musts,
                must_nots,
                ends_at,
                at_most,
                indifferent,
                shares_with,
                likes,
                dislikes,
                each_day,
                spends,
                time_of_day,
                asks.get("words"),
                counts,
                starts_preferred,
                at_least,
                together,
            )
        )
    want_ids = {want.id for want in wants}
    # What a plan delivers of these can be a fraction.
    in_parts = {
        want.id
        for want in wants
        if want.each_day is not None
        or want.spends is not None
        or want.counts is not None
        or want.starts_preferred is not None
    }
    not_delivered = {want.id for want in wants if not want.delivered}
    unweighed = {want.id for want in wants if not want.weighs}
    # A limit names a WANT of the FILE that an OPTION can deliver.
    for index, want in enumerate(wants):
        limit = want.at_most or want.at_least
        if limit is None:
            continue
        where = f"/wants/{index}"
        if known(where, limit.of, "WANT", want_ids) and limit.of in not_delivered:
            problems.append(f"{where}: no OPTION delivers {limit.of}")
    # A WANT that counts names a WANT of the FILE that an OPTION can deliver.
    for index, want in enumerate(wants):
        if want.counts is None:
            continue
        where = f"/wants/{index}"
        if known(where, want.counts.of, "WANT", want_ids) and want.counts.of in not_delivered:
            problems.append(f"{where}: no OPTION delivers {want.counts.of}")
    # A WANT about the time of day names a WANT of the FILE that an OPTION can deliver, and so
    # does a preference about it.
    for index, want in enumerate(wants):
        timing = want.time_of_day or want.starts_preferred
        if timing is None:
            continue
        where = f"/wants/{index}"
        named = timing.of
        if known(where, named, "WANT", want_ids) and named in not_delivered:
            problems.append(f"{where}: no OPTION delivers {named}")
    # A WANT to be together names a WANT of the FILE that an OPTION can deliver, where it names
    # one.
    for index, want in enumerate(wants):
        if want.together is None or want.together.of is None:
            continue
        where = f"/wants/{index}"
        of = want.together.of
        if known(where, of, "WANT", want_ids) and of in not_delivered:
            problems.append(f"{where}: no OPTION delivers {of}")
    # A WANT to spend less names a WANT of the FILE that an OPTION can deliver, where it names one.
    for index, want in enumerate(wants):
        if want.spends is None or want.spends.on is None:
            continue
        where = f"/wants/{index}"
        on = want.spends.on
        if known(where, on, "WANT", want_ids) and on in not_delivered:
            problems.append(f"{where}: no OPTION delivers {on}")
    # A WANT can name the WANTs that it replaces: what they were about changed. The FILE is read
    # as if a WANT that another replaces had never been stated, nor what is about it alone. Each
    # is still a record that the format checks, and stays in the FILE.
    replaced_by: dict[str, list[str]] = {}  # the ids of the WANTs that replace each
    replacing: dict[str, list[str]] = {}  # the ids of the WANTs that each one replaces
    for index, want in enumerate(raw["wants"]):
        where = f"/wants/{index}"
        for target in want.get("replaces", ()):
            if target == want["id"]:
                problems.append(f"{where}: a WANT does not replace itself")
            elif known(where, target, "WANT", want_ids):
                replaced_by.setdefault(target, []).append(want["id"])
                replacing.setdefault(want["id"], []).append(target)
    # A WANT that replaces one that replaces it, in the end, leaves none of them standing.
    for index, want in enumerate(raw["wants"]):
        seen: set[str] = set()
        ahead = list(replacing.get(want["id"], ()))
        while ahead:
            each = ahead.pop()
            if each == want["id"]:
                problems.append(f"/wants/{index}: {each} replaces a WANT that replaces it")
                break
            if each not in seen:
                seen.add(each)
                ahead += replacing.get(each, ())
    # When each WANT that another replaces was replaced: when the first WANT that replaces it
    # was stated.
    stated_at = {each.want: each.at for each in wanted}
    replaced_at = {
        target: min(stated_at.get(each, 0) for each in by) for target, by in replaced_by.items()
    }
    # The WANTs with a limit, about the time of day, to spend less, that count or to be together
    # that name a WANT that another replaces.
    naming: dict[str, list[str]] = {}
    for want in wants:
        named = want.at_most.of if want.at_most is not None else None
        named = want.at_least.of if want.at_least is not None else named
        named = want.spends.on if want.spends is not None else named
        named = want.time_of_day.of if want.time_of_day is not None else named
        named = want.counts.of if want.counts is not None else named
        named = want.starts_preferred.of if want.starts_preferred is not None else named
        named = want.together.of if want.together is not None else named
        if named in replaced_by and want.id not in replaced_by:
            naming.setdefault(named, []).append(want.id)
    set_aside = {*replaced_by, *(each for ids in naming.values() for each in ids)}
    # The entries of their holders are read without them too.
    restated = [each for each in restated if each.entry.want not in set_aside]

    # Each FACT says when it was found out, and can say where from. Two FACTs can be about
    # the same thing: the one found out later outranks the other, and of two found out at one
    # instant, the one later in the FILE. The FILE is read as if a FACT that another outranks
    # had never been stated. It is checked like any FACT, and its times choose no zone.
    found: list[Found] = []
    found_at: dict[str, tuple[int, str]] = {}
    standing: dict[tuple[object, ...], tuple[tuple[int, int, int], str]] = {}  # by what it is about
    alike: dict[tuple[object, ...], list[str]] = {}  # the FACTs about each thing
    # A FACT can name the FACTs that it replaces, whatever they are about: the lodge's email
    # restates the offer on its page. It outranks each of them, and the FILE is read as if they
    # had never been stated, so none of them outranks another FACT.
    fact_ids = {fact["id"] for fact in raw["facts"]}
    facts_replaced: dict[str, list[str]] = {}  # the ids of the FACTs that replace each
    replacing_facts: dict[str, list[str]] = {}  # the ids of the FACTs that each one replaces
    for index, fact in enumerate(raw["facts"]):
        where = f"/facts/{index}"
        for target in fact.get("replaces", ()):
            if target == fact["id"]:
                problems.append(f"{where}: a FACT does not replace itself")
            elif known(where, target, "FACT", fact_ids):
                facts_replaced.setdefault(target, []).append(fact["id"])
                replacing_facts.setdefault(fact["id"], []).append(target)
    # A FACT that replaces one that replaces it, in the end, leaves none of them standing.
    for index, fact in enumerate(raw["facts"]):
        seen_facts: set[str] = set()
        ahead = list(replacing_facts.get(fact["id"], ()))
        while ahead:
            each = ahead.pop()
            if each == fact["id"]:
                problems.append(f"/facts/{index}: {each} replaces a FACT that replaces it")
                break
            if each not in seen_facts:
                seen_facts.add(each)
                ahead += replacing_facts.get(each, ())

    def quietly(text: str) -> int | None:
        """The moment a time states, or None where it is none: that is noted where it is read."""
        try:
            return None if _zone_problem(text) is not None else instant(text)
        except ValueError:
            return None

    for index, fact in enumerate(raw["facts"]):
        where = f"/facts/{index}"
        moment = when(where, fact["at"], counts=False)
        source = fact.get("source", {})
        if "person" in source:
            known(f"{where}/source/person", source["person"], "PERSON", person_ids)
        if moment is not None:
            found_at[fact["id"]] = (moment, fact["at"])
            found.append(
                Found(
                    fact["id"],
                    moment,
                    source.get("url"),
                    source.get("person"),
                    source.get("text"),
                    source.get("evidence"),
                )
            )
        about = _about(fact, quietly)
        if about is None:
            continue
        alike.setdefault(about, []).append(fact["id"])
        if fact["id"] in facts_replaced:
            continue
        strength = {"assumed": 0, "estimated": 1, "confirmed": 3}.get(source.get("evidence", ""), 2)
        priority = (strength, moment or 0, index)
        if about not in standing or standing[about][0] < priority:
            standing[about] = (priority, fact["id"])
    # A FACT replaces only FACTs found out no later than it.
    for index, fact in enumerate(raw["facts"]):
        replacement = fact["id"]
        for target in replacing_facts.get(replacement, ()):
            if target not in found_at or replacement not in found_at:
                continue
            target_time, target_text = found_at[target]
            new_time, new_text = found_at[replacement]
            if target_time > new_time:
                problems.append(
                    f"/facts/{index}: {target} was found out after this FACT. "
                    f"Check when each was read or heard ({target} at {target_text}, "
                    f"{replacement} at {new_text})."
                )
    # The FACTs about a WANT that another replaces: how much an OPTION SATISFIES it, and that
    # its set is COMPLETE. The FILE is read without them, as without the WANT.
    about_replaced: dict[str, str] = {}
    for fact in raw["facts"]:
        whole = fact.get("complete", {})
        about = fact["satisfies"]["want"] if "satisfies" in fact else whole.get("satisfies")
        if about in replaced_by:
            about_replaced[fact["id"]] = about
    outranked_by = {
        each: standing[about][1]
        for about, ids in alike.items()
        for each in ids
        if about in standing and each != standing[about][1] and each not in about_replaced
    }
    outranked_by |= {
        each: by[0] for each, by in facts_replaced.items() if each not in about_replaced
    }

    facts: list[Fact] = []
    # The time zone in which a FACT states a fixed start, a fixed end or when a BOOKING was
    # made, by its id: a time that counts days from that moment counts them on its clock.
    clock_of: dict[str, str] = {}

    def known_from(where: str, id: str, option: str, what: str, stated: object) -> None:
        """Notes a FACT about the first time at which something about an OPTION can be known:
        a time, or one counted from another moment, worked out once every FACT is read."""
        if isinstance(stated, str):
            facts.append(KnownFrom(id, option, what, when(where, stated) or 0))
            return
        records_at[id] = where
        facts.append(
            KnownFrom(id, option, what, None, counted_stated(f"{where}/{what}_known_from", stated))
        )

    # Where each fixed end is, and whether its time is a real one. The first FACT about the
    # start of each OPTION and the first about its duration: a second one is a problem of
    # its own, and so is a FACT about a WAY that names an OPTION. The OPTIONs whose first
    # FACT about the start states a fixed start, whatever its time: a time that is no real
    # time is a problem of its own too.
    fixed_ends: list[tuple[str, End, bool]] = []
    first_start: dict[str, Start] = {}
    first_length: dict[str, Duration] = {}
    fixed_starts: set[str] = set()
    # Where an OFFER is, its id, its OPTION and the OBJECTs it names.
    offered: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []
    # Where a COMPLETE set of rights is, its OPTION, its OBJECT if it names one, and its OFFERs.
    closures: list[tuple[str, str, str | None, tuple[str, ...]]] = []
    for index, fact in enumerate(raw["facts"]):
        where = f"/facts/{index}"
        claim(where, fact["id"])
        counting = fact["id"] not in outranked_by and fact["id"] not in about_replaced
        if "complete" in fact:
            whole = fact["complete"]
            if "satisfies" in whole:
                known(where, whole["satisfies"], "WANT", want_ids)
                if whole["satisfies"] in not_delivered:
                    problems.append(f"{where}: no OPTION delivers {whole['satisfies']}")
                facts.append(CompleteFor(fact["id"], whole["satisfies"]))
                continue
            if "requires" in whole:
                about = whole["requires"]
                known(where, about, "CAPABILITY", capability_ids)
                facts.append(CompleteRequires(fact["id"], about))
                continue
            if "requires_object" in whole or "transfers" in whole or "needs_right_for" in whole:
                if "requires_object" in whole:
                    about, kind = whole["requires_object"], CompleteRequiresObject
                elif "needs_right_for" in whole:
                    about, kind = whole["needs_right_for"], CompleteNeedsRightFor
                else:
                    about, kind = whole["transfers"], CompleteTransfers
                known(where, about, "OBJECT", object_ids)
                facts.append(kind(fact["id"], about))
                continue
            if "rights_to" in whole and "for_object" in whole:
                about, thing = whole["rights_to"], whole["for_object"]
                known(where, about, "OPTION", option_ids)
                known(where, thing, "OBJECT", object_ids)
                open_offers = tuple(whole.get("offers", ()))
                if counting:
                    closures.append((where, about, thing, open_offers))
                facts.append(CompleteRightsFor(fact["id"], about, thing, open_offers))
                continue
            if "rights_to" in whole:
                about = whole["rights_to"]
                known(where, about, "OPTION", option_ids)
                open_offers = tuple(whole.get("offers", ()))
                if counting:
                    closures.append((where, about, None, open_offers))
                facts.append(CompleteRights(fact["id"], about, open_offers))
                continue
            origin, destination = whole.get("from"), whole.get("to")
            for place in (origin, destination):
                if place is not None:
                    known(where, place, "PLACE", place_ids)
            if origin is not None and origin == destination:
                problems.append(f"{where}: a COMPLETE FACT needs two different PLACEs")
            leaving = whole["leaving"]
            earliest, early = option_time(where, leaving["earliest"], "complete/leaving/earliest")
            latest, late = option_time(where, leaving["latest"], "complete/leaving/latest")
            if (earliest is None and early is None) or (latest is None and late is None):
                continue
            made_span = Complete(fact["id"], origin, destination, earliest, latest, (early, late))
            if early is None and late is None:
                problems += [f"{where}: {each}" for each in _span_problems(made_span)]
            else:
                records_at[fact["id"]] = where
            facts.append(made_span)
            continue
        if "booking" in fact:
            agreed = fact["booking"]
            # When it was made is when somebody did something: it chooses no zone.
            bought = None
            if "made_at" in agreed:
                bought = when(f"{where}/booking/made_at", agreed["made_at"], counts=False)
                clock_of[fact["id"]] = _clock_of(agreed["made_at"])
                told = quietly(fact["at"])
                if bought is not None and told is not None and told < bought:
                    problems.append(f"{where}: it is found out before it is made")
            for option in agreed["options"]:
                known(where, option, "OPTION", option_ids)
            covered = list(agreed["covers"])
            # A BOOKING covers PERSONs and OBJECTs. Every id is unique in the FILE, so each
            # one says which it is.
            covers = [each for each in covered if each not in object_ids]
            things = [each for each in covered if each in object_ids]
            for person in covers:
                known(where, person, "PERSON or OBJECT" if object_ids else "PERSON", person_ids)
            for each in sorted({each for each in covered if covered.count(each) > 1}):
                problems.append(f"{where}: {each} is covered more than once")
            paid = None
            if "paid" in agreed:
                parts: list[Payment] = []
                for receipt in agreed["paid"]:
                    money = None
                    # The schema holds the amount and its currency together, or neither.
                    if "amount" in receipt and "currency" in receipt:
                        money = Money(Decimal(receipt["amount"]), receipt["currency"])
                    source, payer = receipt.get("budget"), receipt.get("by")
                    listed = source is not None and known(where, source, "BUDGET", budget_ids)
                    if (
                        source is not None
                        and listed
                        and money is not None
                        and money.currency not in held[source]
                    ):
                        problems.append(f"{where}: {source} holds no {money.currency}")
                    if payer is not None:
                        known(where, payer, "PERSON", person_ids)
                    outside = receipt.get("outside_budgets", False)
                    due, due_counted = None, None
                    if "due" in receipt and isinstance(receipt["due"], str):
                        due = when(f"{where}/booking/paid/{len(parts)}/due", receipt["due"])
                    elif "due" in receipt:
                        there = f"{where}/booking/paid/{len(parts)}/due"
                        due_counted = counted_stated(there, receipt["due"])
                    parts.append(Payment(money, source, payer, outside, due, due_counted))
                paid = tuple(parts)
            records_at[fact["id"]] = where
            facts.append(
                Booking(
                    fact["id"],
                    tuple(agreed["options"]),
                    tuple(covers),
                    paid,
                    tuple(things),
                    terms_stated(
                        f"{where}/booking/cancelling",
                        agreed.get("cancelling", ()),
                        fact["id"],
                        "cancelling",
                    ),
                    terms_stated(
                        f"{where}/booking/changing",
                        agreed.get("changing", ()),
                        fact["id"],
                        "changing",
                    ),
                    bought,
                )
            )
            continue
        if "now" in fact:
            facts.append(Now(fact["id"], when(where, fact["now"], of_the_trip=False) or 0))
            continue
        if "rate" in fact:
            rate = fact["rate"]
            worth = Decimal(rate["worth"])
            if rate["from"] == rate["to"]:
                problems.append(f"{where}: a rate is from one currency into another")
            if not worth:
                problems.append(f"{where}: one {rate['from']} is worth more than nothing")
            facts.append(Rate(fact["id"], rate["from"], rate["to"], worth))
            continue
        if "offer" in fact:
            sold = tuple(fact["offer"]["options"])
            for option in sold:
                known(where, option, "OPTION", option_ids)
            named = tuple(fact["offer"].get("for_objects", ()))
            for thing in named:
                known(where, thing, "OBJECT", object_ids)
            if counting:
                offered.append((where, fact["id"], sold, named))
            quoted = [
                Money(Decimal(each["amount"]), each["currency"])
                for each in fact["offer"].get("prices", ())
            ]
            on_offer = int(fact["offer"]["places"])
            price = next(iter(quoted), None)
            expires, expires_counted = offer_time(where, fact["offer"].get("expires"), "expires")
            opens, opens_counted = offer_time(where, fact["offer"].get("opens"), "opens")
            holds = int(fact["offer"].get("holds", 1))
            if named and "holds" in fact["offer"]:
                problems.append(
                    f"{where}: an OFFER for OBJECTs does not say how many PERSONs a place holds"
                )
            if len(sold) > 1 and named:
                problems.append(f"{where}: an OFFER for several OPTIONs is for PERSONs")
            terms = (
                terms_stated(
                    f"{where}/offer/cancelling",
                    fact["offer"].get("cancelling", ()),
                    fact["id"],
                    "cancelling",
                ),
                terms_stated(
                    f"{where}/offer/changing",
                    fact["offer"].get("changing", ()),
                    fact["id"],
                    "changing",
                ),
            )
            facts.append(
                Offer(
                    fact["id"],
                    sold,
                    on_offer,
                    price,
                    named,
                    expires,
                    holds,
                    *terms,
                    opens,
                    expires_counted,
                    opens_counted,
                )
            )
            records_at[fact["id"]] = where
            continue
        if "has" in fact:
            known(where, fact["person"], "PERSON", person_ids)
            known(where, fact["capability"], "CAPABILITY", capability_ids)
            facts.append(Has(fact["id"], fact["person"], fact["capability"], fact["has"]))
            continue
        if "object" in fact:
            about = fact["object"]
            known(where, about, "OBJECT", object_ids)
            if "starts_with" in fact:
                known(where, fact["starts_with"], "PERSON", person_ids)
                facts.append(ObjectStarts(fact["id"], about, person=fact["starts_with"]))
            else:
                known(where, fact["starts_at"], "PLACE", place_ids)
                facts.append(ObjectStarts(fact["id"], about, place=fact["starts_at"]))
            continue
        if "person" in fact:
            known(where, fact["person"], "PERSON", person_ids)
            known(where, fact["starts_from"], "PLACE", place_ids)
            facts.append(StartsFrom(fact["id"], fact["person"], fact["starts_from"]))
            continue
        made: Fact
        if "way" in fact:
            known(where, fact["way"], "WAY", way_ids)
            if "duration" in fact:
                exact = length(fact["duration"])
                made = Duration(fact["id"], fact["way"], exact, exact, contingent=False)
            else:
                shortest = length(fact["contingent_duration"]["shortest"])
                longest = length(fact["contingent_duration"]["longest"])
                if shortest > longest:
                    problems.append(f"{where}: the shortest duration is longer than the longest")
                made = Duration(fact["id"], fact["way"], shortest, longest, contingent=True)
            facts.append(made)
            continue
        known(where, fact["option"], "OPTION", option_ids)
        if "satisfies" in fact:
            about = fact["satisfies"]
            known(where, about["want"], "WANT", want_ids)
            if about["want"] in not_delivered:
                problems.append(f"{where}: no OPTION delivers {about['want']}")
            facts.append(Satisfies(fact["id"], fact["option"], about["want"], int(about["degree"])))
            continue
        if "requires" in fact:
            asked = fact["requires"]
            if "object" in asked:
                known(where, asked["object"], "OBJECT", object_ids)
                facts.append(
                    RequiresObject(fact["id"], fact["option"], asked["object"], asked["needed"])
                )
                continue
            known(where, asked["capability"], "CAPABILITY", capability_ids)
            facts.append(Requires(fact["id"], fact["option"], asked["capability"], asked["of"]))
            continue
        if "refuses" in fact:
            asked = fact["refuses"]
            known(where, asked["object"], "OBJECT", object_ids)
            facts.append(
                RefusesObject(fact["id"], fact["option"], asked["object"], asked["refused"])
            )
            continue
        if "needs_right_for" in fact:
            asked = fact["needs_right_for"]
            known(where, asked["object"], "OBJECT", object_ids)
            facts.append(
                NeedsRightFor(fact["id"], fact["option"], asked["object"], asked["needed"])
            )
            continue
        if "with_object" in fact:
            done = fact["with_object"]
            known(where, done["object"], "OBJECT", object_ids)
            facts.append(WithObject(fact["id"], fact["option"], done["object"], done["does"]))
            continue
        if "start_known_from" in fact:
            known_from(where, fact["id"], fact["option"], "start", fact["start_known_from"])
            continue
        if "duration_known_from" in fact:
            known_from(where, fact["id"], fact["option"], "duration", fact["duration_known_from"])
            continue
        if "cutoff_known_from" in fact:
            known_from(where, fact["id"], fact["option"], "cutoff", fact["cutoff_known_from"])
            continue
        if "starts_at" in fact:
            given = fact["starts_at"]
            at, counts = option_time(where, given, "starts_at", fact["option"])
            made = Start(fact["id"], fact["option"], at, counted=counts)
            if isinstance(given, str):
                clock_of[fact["id"]] = _clock_of(given)
            else:
                records_at[fact["id"]] = where
            if counting:
                fixed_starts.add(fact["option"])
        elif "starts_any_time" in fact:
            made = Start(fact["id"], fact["option"], None)
        elif "starts_within" in fact:
            windows: list[Window] = []
            for place, window in enumerate(fact["starts_within"]):
                at = f"{where}/starts_within/{place}"
                limits = cast("dict[str, object]", window)
                times = [
                    option_time(at, limits[name], name, fact["option"])
                    if name in limits
                    else (None, None)
                    for name in ("earliest_start", "latest_start", "latest_end")
                ]
                made_window = Window(
                    times[0][0],
                    times[1][0],
                    times[2][0],
                    (times[0][1], times[1][1], times[2][1]),
                )
                if made_window.counted == (None, None, None):
                    problems += [f"{at}: {each}" for each in _window_problems(made_window)]
                else:
                    records_at[fact["id"]] = where
                repeats = cast("dict[str, str] | None", limits.get("repeats"))
                if repeats is None:
                    windows.append(made_window)
                    continue
                clocks = [
                    _clock_of(cast("str", limits[name]))
                    if isinstance(limits.get(name), str)
                    else ""
                    for name in ("earliest_start", "latest_start", "latest_end")
                ]
                copies = _copies(
                    made_window, clocks, repeats, when(f"{at}/repeats/until", repeats["until"])
                )
                if isinstance(copies, str):
                    problems.append(f"{at}/repeats: {copies}")
                    windows.append(made_window)
                    continue
                for copy in copies:
                    problems += [f"{at}: {each}" for each in _window_problems(copy)]
                windows += copies
            made = Start(fact["id"], fact["option"], None, tuple(windows))
        elif "ends_at" in fact:
            given = fact["ends_at"]
            ended, counts = option_time(where, given, "ends_at", fact["option"])
            made = End(fact["id"], fact["option"], 0 if ended is None else ended, counts)
            if isinstance(given, str):
                clock_of[fact["id"]] = _clock_of(given)
            records_at[fact["id"]] = where
            if counting:
                fixed_ends.append((where, made, ended is not None))
        elif "duration" in fact:
            exact = length(fact["duration"])
            made = Duration(fact["id"], fact["option"], exact, exact, contingent=False)
        elif "contingent_duration" in fact:
            shortest = length(fact["contingent_duration"]["shortest"])
            longest = length(fact["contingent_duration"]["longest"])
            if shortest > longest:
                problems.append(f"{where}: the shortest duration is longer than the longest")
            made = Duration(fact["id"], fact["option"], shortest, longest, contingent=True)
        elif "controllable_duration" in fact:
            chosen = fact["controllable_duration"]
            least = length(chosen["shortest"]) if "shortest" in chosen else 0
            most = length(chosen["longest"]) if "longest" in chosen else None
            if most is not None and least > most:
                problems.append(f"{where}: the shortest duration is longer than the longest")
            made = Duration(
                fact["id"], fact["option"], least, most, contingent=False, controllable=True
            )
        elif "unavailable" in fact:
            made = Availability(fact["id"], fact["option"], fact["unavailable"])
        elif "needs_right" in fact:
            made = NeedsRight(fact["id"], fact["option"], fact["needs_right"])
        else:
            made = Cutoff(fact["id"], fact["option"], length(fact["arrive_before_start"]))
        if counting and isinstance(made, Start):
            first_start[fact["option"]] = made
        elif counting and isinstance(made, Duration):
            first_length[fact["option"]] = made
        facts.append(made)
    counting = True
    outranked = [
        Outranked(fact, outranked_by[fact.id], tuple(facts_replaced.get(fact.id, ())))
        for fact in facts
        if fact.id in outranked_by
    ]
    facts = [fact for fact in facts if fact.id not in outranked_by]
    replaced_wants = [
        Replaced(
            want,
            tuple(replaced_by[want.id]),
            tuple(fact for fact in facts if about_replaced.get(fact.id) == want.id),
            tuple(each for each in wants if each.id in naming.get(want.id, ())),
        )
        for want in wants
        if want.id in replaced_by
    ]
    facts = [fact for fact in facts if fact.id not in about_replaced]
    wants = [want for want in wants if want.id not in set_aside]
    # A WANT to spend less counts a price in another currency at the rate into its own that a
    # FACT states.
    wants = [
        want
        if want.spends is None
        else replace(
            want,
            spends=want.spends.at_rates(
                (fact.currency, fact.worth)
                for fact in facts
                if isinstance(fact, Rate) and fact.into == want.spends.currency
            ),
        )
        for want in wants
    ]
    # An OPTION ends at its start plus its duration. So a fixed end stands in for one of
    # the two: the FILE states a fixed start with it, or an exact duration, and not both.
    for where, end, real in fixed_ends:
        if end.option not in option_ids:
            continue  # a FACT about no OPTION of the FILE is a problem already
        start, lasts = first_start.get(end.option), first_length.get(end.option)
        fixed = end.option in fixed_starts
        exact = lasts is not None and not lasts.contingent and not lasts.controllable
        if not (fixed and lasts is None) and not (exact and start is None):
            problems.append(
                f"{where}: {end.option} has a fixed end, so it has a fixed start and no FACT"
                " about its duration, or an exact duration and no FACT about its start"
            )
        # A problem of its own, whatever else the FILE states of the OPTION.
        if real and start is not None and start.at is not None and end.at < start.at:
            problems.append(f"{where}: the fixed end is before the fixed start")
    # A COMPLETE set of rights and the OFFERs for its OPTION have to say the same thing. A
    # set for the PERSONs names the OFFERs for PERSONs, and a set for an OBJECT names the
    # OFFERs that name the OBJECT.
    named_by = {id: (about, things) for _, id, about, things in offered}
    for where, option, thing, open_offers in closures:
        for offer in open_offers:
            if offer in facts_replaced:
                problems.append(f"{where}: {facts_replaced[offer][0]} replaces {offer}")
            elif offer not in named_by or option not in named_by[offer][0]:
                problems.append(f"{where}: {offer} is not an OFFER for {option}")
            elif thing is None and named_by[offer][1]:
                problems.append(f"{where}: {offer} is an OFFER for OBJECTs")
            elif thing is not None and thing not in named_by[offer][1]:
                problems.append(f"{where}: {offer} is not an OFFER for {thing}")
        for at, offer, about, things in offered:
            meant = thing in things if thing is not None else not things
            if option in about and meant and offer not in open_offers:
                whose = f"{option} for {thing}" if thing is not None else option
                said = f"the rights to {whose} are COMPLETE, and that FACT does not name this OFFER"
                problems.append(f"{at}: {said}")

    # The DECISIONs that undo another come first: what the rest is checked for turns on
    # whether a DECISION holds. A DECISION that undoes names one that is none of these.
    decision_ids = {decision["id"] for decision in raw["decisions"]}
    # What a split can be about: the BOOKINGs and the OFFERs.
    booking_ids = {fact["id"] for fact in raw["facts"] if "booking" in fact}
    offer_ids = {fact["id"] for fact in raw["facts"] if "offer" in fact}
    undoing_ids = {decision["id"] for decision in raw["decisions"] if "undoes" in decision}
    undoings: dict[str, Undoing] = {}  # by the id of the DECISION that each one undoes
    # Where the one that undoes or replaces a DECISION states no reason, and which it does.
    reasons_owed: dict[str, tuple[str, str]] = {}
    # Each DECISION says who made it and when. Of two, the later is the one made at the later
    # time, and of two made at one instant, the one later in the FILE.
    made_by: list[Made] = []
    later: dict[str, tuple[int, int]] = {}
    for index, decision in enumerate(raw["decisions"]):
        where = f"/decisions/{index}"
        known(f"{where}/by", decision["by"], "PERSON", person_ids)
        moment = when(where, decision["at"], counts=False)
        if moment is not None:
            made_by.append(Made(decision["id"], decision["by"], moment))
        later[decision["id"]] = (moment or 0, index)
    for index, decision in enumerate(raw["decisions"]):
        if "undoes" not in decision:
            continue
        where, target = f"/decisions/{index}", decision["undoes"]
        if not known(where, target, "DECISION", decision_ids):
            continue
        if target in undoing_ids:
            problems.append(
                f"{where}: {target} undoes another DECISION, and no DECISION undoes one that does"
            )
            continue
        if target in undoings:
            problems.append(f"{where}: another DECISION already undoes {target}")
            continue
        undoings[target] = Undoing(decision["id"], target, decision.get("why"))
        if "why" not in decision:
            reasons_owed[target] = (where, "undoes")
        elif not seen_as(decision["why"]):
            # A reason is for a person to read: a text of characters that show nothing is none.
            problems.append(f"{where}: the reason shows nothing")
    # A DECISION can name DECISIONs of its own kind that it replaces, each made no later than
    # it: a LOCK for Alex and Sam in place of a LOCK for Alex alone. Each is undone, and the
    # DECISION that replaces it holds.
    kinds = ("lock", "trip_starts_at", "trip_ends_at", "spend_at_most", "split", "ranking", "chose")
    kind_of = {
        decision["id"]: next((kind for kind in kinds if kind in decision), "going_ahead_without")
        for decision in raw["decisions"]
        if "undoes" not in decision
    }
    for index, decision in enumerate(raw["decisions"]):
        where = f"/decisions/{index}"
        if "why" in decision and "undoes" not in decision and "replaces" not in decision:
            problems.append(f"{where}: only a DECISION that undoes or replaces another states why")
        for target in decision.get("replaces", ()):
            if target == decision["id"]:
                problems.append(f"{where}: a DECISION does not replace itself")
                continue
            if not known(where, target, "DECISION", decision_ids):
                continue
            if kind_of.get(target) != kind_of[decision["id"]]:
                problems.append(f"{where}: {target} is not a DECISION of the same kind")
                continue
            if later[target][0] > later[decision["id"]][0]:
                problems.append(f"{where}: {target} was made after this DECISION")
                continue
            if target in undoings:
                problems.append(f"{where}: another DECISION already undoes or replaces {target}")
                continue
            undoings[target] = Undoing(decision["id"], target, decision.get("why"), True)
            if "why" not in decision:
                reasons_owed[target] = (where, "replaces")
        if "replaces" in decision and "why" in decision and not seen_as(decision["why"]):
            problems.append(f"{where}: the reason shows nothing")
    # A DECISION that replaces one that replaces it, in the end, leaves none of them standing.
    placed = {
        decision["id"]: f"/decisions/{index}" for index, decision in enumerate(raw["decisions"])
    }
    for target, by in undoings.items():
        each, passed = by, {target}
        while each.replaces and each.id not in passed and each.id in undoings:
            passed.add(each.id)
            each = undoings[each.id]
        if each.replaces and each.id == target:
            problems.append(f"{placed[target]}: {target} replaces a DECISION that replaces it")

    decisions: list[Decision] = []
    weighing: list[Ranking | Choice] = []  # the rankings and the choices that hold
    ranks: set[str] = set()  # the PERSONs whose WANTs a ranking that holds ranks
    going_ahead: list[GoingAhead] = []
    gone_ahead: set[str] = set()  # the PERSONs whom a DECISION that holds goes ahead without
    # Each PERSON and the two sets of OPTIONs between which a choice that holds chose.
    chosen_between: set[tuple[str, frozenset[object]]] = set()
    undone: dict[str, Undone] = {}  # by the id of the DECISION that is undone
    capped: set[tuple[str, str]] = set()
    capped_persons: set[tuple[str, str]] = set()
    split_about: set[str | None] = set()  # what a split that holds is about
    stated: set[tuple[str, type]] = set()  # what a DECISION that holds states of the TRIP

    def decided(record: Decision | Ranking | Choice | GoingAhead) -> None:
        """Keep a DECISION with those that hold, or with those that are undone."""
        by = undoings.get(record.id)
        if by is not None:
            undone[record.id] = Undone(record, by)
        elif isinstance(record, (Ranking, Choice)):
            weighing.append(record)
        elif isinstance(record, GoingAhead):
            going_ahead.append(record)
        else:
            decisions.append(record)

    made_at = {each.decision: each.at for each in made_by}

    def held_by(where: str, person: str, want: str, holds: bool, decision: str) -> None:
        """Refuse a WANT that a ranking or a choice that holds names, where the PERSON held it
        not at all, or at 0, when the DECISION was made.

        What the PERSON held then is the entry of theirs stated last no later than that, and
        an entry stated at that very instant counts. A later entry never makes it wrong, and
        nor does a WANT stated later that replaces it. One that replaces it no later than that
        does.
        """
        entries = entries_of.get((want, person), [])
        at = made_at.get(decision)
        if at is not None:
            entries = [each for each in entries if each[0][0] <= at]
        degree = max(entries)[1] if entries else None
        if holds and at is not None and replaced_at.get(want, at + 1) <= at:
            by = replaced_by[want][0]
            problems.append(f"{where}: {by} replaces {want} by the time this is made")
        elif holds and person in person_ids and degree is None:
            if (want, person) in entries_of:
                problems.append(f"{where}: {person} is no holder of {want} yet when it is made")
            else:
                problems.append(f"{where}: {person} is no holder of {want}")
        elif holds and degree == 0:
            problems.append(f"{where}: {person} holds {want} at 0")

    for index, decision in enumerate(raw["decisions"]):
        where = f"/decisions/{index}"
        claim(where, decision["id"])
        if "undoes" in decision:
            continue
        holds = decision["id"] not in undoings
        if "lock" in decision:
            # A list names its OPTIONs in order: the first that is still possible.
            named = decision["lock"]
            listed = [named] if isinstance(named, str) else named
            for option in listed:
                known(where, option, "OPTION", option_ids)
            for person in decision["persons"]:
                known(where, person, "PERSON", person_ids)
            if decision["id"] in reasons_owed:
                owed, does = reasons_owed[decision["id"]]
                problems.append(f"{owed}: a DECISION that {does} a LOCK states why")
            taking_part = tuple(decision["persons"])
            if isinstance(named, str):
                decided(Lock(decision["id"], named, taking_part))
            else:
                decided(FirstOf(decision["id"], tuple(named), taking_part))
            continue
        if "spend_at_most" in decision and "person" in decision:
            person = decision["person"]
            most = decision["spend_at_most"]
            limit = Money(Decimal(most["amount"]), most["currency"])
            if known(where, person, "PERSON", person_ids):
                if holds and (person, limit.currency) in capped_persons:
                    problems.append(
                        f"{where}: another DECISION already caps the cost of {person}"
                        f" in {limit.currency}"
                    )
                if holds:
                    capped_persons.add((person, limit.currency))
            decided(PersonCap(decision["id"], person, limit))
            continue
        if "split" in decision:
            split = decision["split"]
            of = split.get("of")
            if of is not None and of not in booking_ids and of not in offer_ids:
                problems.append(f"{where}: {of} is no BOOKING or OFFER of this FILE")
            named = [each["person"] for each in split.get("parts", ())]
            for person in dict.fromkeys(named):
                known(where, person, "PERSON", person_ids)
                if named.count(person) > 1:
                    problems.append(f"{where}: {person} is named more than once")
            if holds and of in split_about:
                about = "the price of " + of if of is not None else "every purchase"
                problems.append(f"{where}: another DECISION already splits {about}")
            if holds:
                split_about.add(of)
            shares = tuple((each["person"], each["parts"]) for each in split.get("parts", ()))
            decided(Split(decision["id"], of, shares))
            continue
        if "spend_at_most" in decision:
            source = decision["budget"]
            most = decision["spend_at_most"]
            limit = Money(Decimal(most["amount"]), most["currency"])
            if known(where, source, "BUDGET", budget_ids):
                if limit.currency not in held[source]:
                    problems.append(f"{where}: {source} holds no {limit.currency}")
                if holds and (source, limit.currency) in capped:
                    problems.append(
                        f"{where}: another DECISION already caps {source} in {limit.currency}"
                    )
                if holds:
                    capped.add((source, limit.currency))
            decided(Cap(decision["id"], source, limit))
            continue
        if "ranking" in decision:
            person = decision["person"]
            ranked = [want for rank in decision["ranking"] for want in rank]
            if known(where, person, "PERSON", person_ids) and holds:
                if person in ranks:
                    problems.append(
                        f"{where}: another DECISION already ranks the WANTs of {person}"
                    )
                ranks.add(person)
            for want in dict.fromkeys(ranked):
                if not known(where, want, "WANT", want_ids):
                    continue
                if ranked.count(want) > 1:
                    problems.append(f"{where}: {want} is ranked more than once")
                # Only a ranking that holds weighs the WANTs: it ranks only those that the
                # PERSON holds, and not at 0.
                held_by(where, person, want, holds, decision["id"])
            order = tuple(tuple(rank) for rank in decision["ranking"])
            decided(Ranking(decision["id"], person, order))
            continue
        if "going_ahead_without" in decision:
            person, by = decision["going_ahead_without"], decision["by"]
            known(where, person, "PERSON", person_ids)
            if by == person:
                problems.append(f"{where}: {by} cannot go ahead without their own input")
            elif holds and person in gone_ahead:
                problems.append(
                    f"{where}: another DECISION already goes ahead without the input of {person}"
                )
            if holds:
                gone_ahead.add(person)
            for want in decision.get("unranked", []):
                known(where, want, "WANT", want_ids)
            if any(each.decision == decision["id"] for each in made_by):
                at, _ = later[decision["id"]]
                unranked = tuple(decision.get("unranked", []))
                decided(GoingAhead(decision["id"], person, by, at, unranked))
            continue
        if "chose" in decision:
            person = decision["person"]
            known(where, person, "PERSON", person_ids)
            sides: list[PlanSeen] = []
            for side in ("chose", "over"):
                plan = decision[side]
                for option in plan["options"]:
                    known(f"{where}/{side}", option, "OPTION", option_ids)
                listed = [each["want"] for each in plan["delivers"]]
                for want in dict.fromkeys(listed):
                    if not known(f"{where}/{side}", want, "WANT", want_ids):
                        continue
                    if listed.count(want) > 1:
                        problems.append(f"{where}/{side}: {want} is listed more than once")
                    # Only a choice that holds weighs the WANTs, as a ranking does.
                    held_by(f"{where}/{side}", person, want, holds, decision["id"])
                    if want in unweighed:
                        problems.append(
                            f"{where}/{side}: {want} names no amounts, so no plan delivers"
                            " a DEGREE OF SATISFACTION of it"
                        )
                delivers = tuple(
                    (each["want"], _degree_seen(f"{where}/{side}", each, in_parts, problems))
                    for each in plan["delivers"]
                )
                sides.append(PlanSeen(tuple(plan["options"]), delivers))
            # Two plans with the same OPTIONs can keep different likes about the whole
            # ITINERARY, or spend differently. Then what they delivered tells them apart.
            pair: frozenset[object] = frozenset(frozenset(plan.options) for plan in sides)
            if len(pair) < 2:
                pair = frozenset(
                    (
                        frozenset(plan.options),
                        frozenset((want, degree) for want, degree in plan.delivers if degree),
                    )
                    for plan in sides
                )
            if len(pair) < 2:
                problems.append(
                    f"{where}: the two plans of a choice name the same OPTIONs and deliver the same"
                )
            elif holds and (person, pair) in chosen_between:
                problems.append(
                    f"{where}: another DECISION already says which of these two plans"
                    f" {person} chose"
                )
            elif holds:
                chosen_between.add((person, pair))
            decided(Choice(decision["id"], person, *sides))
            continue
        if "trip_starts_at" in decision:
            kind, key, stated_at = TripStart, "trip_starts_at", decision["trip_starts_at"]
        else:
            kind, key, stated_at = TripEnd, "trip_ends_at", decision["trip_ends_at"]
        if holds and ("the TRIP", kind) in stated:
            problems.append(f"{where}: another DECISION already states this about the TRIP")
        if holds:
            stated.add(("the TRIP", kind))
        if isinstance(stated_at, str):
            at = when(where, stated_at, counts=holds)
            if at is not None:
                decided(kind(decision["id"], at))
        else:
            # Worked out once every FACT is read, where the FILE fixes the moment.
            records_at[decision["id"]] = where
            decided(kind(decision["id"], None, counted_stated(f"{where}/{key}", stated_at)))

    # The rankings and the choices that hold, in the order in which they were made. What each
    # PERSON has said since a DECISION went ahead without their input: their rankings and
    # choices that hold and are made after it.
    weighing.sort(key=lambda each: later[each.id])
    going_ahead = [
        replace(
            each,
            since=tuple(
                said.id
                for said in weighing
                if said.person == each.person and later[said.id] > later[each.id]
            ),
        )
        for each in going_ahead
    ]
    time_sources: dict[str, set[str]] = {}
    facts, untimed, tied = _with_counted_times(
        facts, clock_of, time_sources, terms_at, records_at, problems
    )
    # When the TRIP starts and ends, where a DECISION counts it from a moment that the FILE fixes,
    # or where that time moves with the plan.
    fixed_at = _moments(facts, clock_of, time_sources)
    lengths = {fact.option: fact for fact in facts if isinstance(fact, Duration)}

    def bound[T: TripStart | TripEnd](made: T) -> T:
        found = None if made.counted is None else fixed_at(made.counted, made)
        if made.counted is None:
            return made
        if found is None:
            return replace(made, moves=_moving(made.counted, lengths))
        try:
            return replace(made, at=made.counted.counted_from(*found))
        except Unwritable:
            problems.append(f"{records_at[made.id]}: it is outside the years 0001 to 9999")
            return made

    decisions = [
        bound(each) if isinstance(each, (TripStart, TripEnd)) else each for each in decisions
    ]
    undone = {
        key: replace(each, decision=bound(each.decision))
        if isinstance(each.decision, (TripStart, TripEnd))
        else each
        for key, each in undone.items()
    }
    starts = next((each for each in decisions if isinstance(each, TripStart)), None)
    ends = next((each for each in decisions if isinstance(each, TripEnd)), None)
    if (
        starts is not None
        and ends is not None
        and _comes_before((ends.at, ends.counted), (starts.at, starts.counted))
    ):
        problems.append("/decisions: the TRIP ends before it starts")
    # A WANT for each day counts the days whose stretch lies within the TRIP, or those that it
    # names where nobody knows yet when the TRIP starts or ends.
    for where, kind, *named in each_day_at:
        kind = "a WANT for each day" if kind == "WANT" else "a limit from below for each day"
        missing = [what for what, said in (("starts", starts), ("ends", ends)) if said is None]
        if missing:
            problems.append(
                f"{where}: {kind} needs to know when the TRIP {' and '.join(missing)}:"
                " no DECISION says so"
            )
        for what, said, names in (("starts", starts, named[0]), ("ends", ends, named[1])):
            if said is not None and said.at is None and not names:
                day = "first" if what == "starts" else "last"
                why = (
                    "the FILE does not fix"
                    if said.moves is None
                    else "each plan gives, and the days do not move with the plan"
                )
                which = "WANT" if kind.startswith("a WANT") else "limit"
                problems.append(
                    f"{where}: {kind} needs to know when the TRIP {what}, and nobody"
                    f" knows it yet: {records_at[said.id]} counts it from a moment that {why}."
                    f" Name the {which}'s {day} day, or fix that moment"
                )
    if problems:
        raise FileError(problems)
    zone = next(iter([*zones, *clocks]), "UTC")
    whole = File(
        persons,
        places,
        tuple(options),
        tuple(ways),
        tuple(wants),
        tuple(facts),
        tuple(decisions),
        zone,
        tuple(budgets),
        capabilities,
        objects,
        # In the order of the DECISIONs that undo or replace, as the FILE lists them, and of
        # those they replace.
        tuple(
            sorted(
                undone.values(),
                key=lambda each: (later[each.by.id][1], later[each.decision.id][1]),
            )
        ),
        tuple(weighing),
        frozenset(seen),
        going_ahead=tuple(going_ahead),
        made=tuple(made_by),
        found=tuple(found),
        stated=tuple(wanted),
        held=tuple(every_entry),
        restated=tuple(restated),
        replaced=tuple(replaced_wants),
        outranked=tuple(outranked),
        untimed=tuple(untimed),
        tied=tuple(tied),
        time_sources={record: frozenset(ids) for record, ids in time_sources.items()},
        stated_in={
            record["id"]: stated_in[f"/{kind}/{index}"]
            for kind in ("facts", "decisions")
            for index, record in enumerate(raw[kind])
            if f"/{kind}/{index}" in stated_in
        },
    )
    if not records_replaced:
        return whole
    return _read_without(raw, records_replaced, whole, validator, schema)


def _read_without(
    raw: shape.File,
    replaced_by: Mapping[str, Sequence[str]],
    whole: File,
    validator: _Validator,
    schema: Mapping[str, Any],
) -> File:
    """The FILE read without the records that another of their kind replaces, nor any record
    that names one of them, or names a record read without them, other than among the records
    it replaces. ``replaced_by`` gives the ids of the records that replace each, and ``whole``
    is the FILE read with every record."""
    shapes = cast("Mapping[str, object]", schema["$defs"])
    lists = cast("Mapping[str, Mapping[str, object]]", schema["properties"])
    document = cast("Mapping[str, Sequence[Mapping[str, Any]]]", raw)
    order = [(kind, record) for kind in lists for record in document.get(kind, ())]
    names = {
        record["id"]: set(_ids_named(record, lists[kind]["items"], shapes, validator))
        - {record["id"]}
        for kind, record in order
    }
    # The records that each record read without comes back to, through what it names.
    back: dict[str, set[str]] = {each: {each} for each in replaced_by}
    grew = True
    while grew:
        grew = False
        for _, record in order:
            found = set[str]().union(*(back[each] for each in names[record["id"]] if each in back))
            if found - back.get(record["id"], set()):
                back[record["id"]] = back.get(record["id"], set()) | found
                grew = True
    # A replacement says nothing about consent or money. Keep each effective
    # obligation, and follow its references back to the records it needs. Other
    # records naming a retained OPTION (such as an OFFER) still fall away.
    obligations = {
        each.id
        for each in (*whole.facts, *whole.decisions)
        if isinstance(each, Booking | Lock | FirstOf | Cap | PersonCap | Split)
    }
    affected = obligations.intersection(back)
    reconcile = tuple(record["id"] for _, record in order if record["id"] in affected)
    retain: set[str] = set()
    pending = list(reconcile)
    while pending:
        current = pending.pop()
        if current in retain:
            continue
        retain.add(current)
        pending.extend(names[current].intersection(back))
    retired = frozenset(option.id for option in whole.options if option.id in retain)
    place = {record["id"]: number for number, (_, record) in enumerate(order)}
    kept: dict[str, object] = {}
    for kind in lists:
        if kind not in document:
            continue
        records: list[Mapping[str, Any]] = []
        for record in document[kind]:
            if record["id"] in back and record["id"] not in retain:
                continue
            said = dict(record)
            if "replaces" in said:
                said["replaces"] = [each for each in said["replaces"] if each not in back]
                if not said["replaces"]:
                    del said["replaces"]
                    # A DECISION that replaces only records read without it replaces nothing.
                    if kind == "decisions" and "undoes" not in said:
                        said.pop("why", None)
            records.append(said)
        kept[kind] = records
    read = load(kept)
    replaced = [
        ReplacedRecord(
            record["id"],
            kind.removesuffix("s") if kind != "capabilities" else "capability",
            tuple(replaced_by[record["id"]]),
            tuple(
                each["id"]
                for _, each in order
                if each["id"] not in replaced_by
                and each["id"] not in retain
                and each["id"] in back
                and min(back[each["id"]], key=place.__getitem__) == record["id"]
            ),
        )
        for kind, record in order
        if record["id"] in replaced_by
    ]
    return replace(
        read,
        ids=whole.ids,
        replaced_records=tuple(replaced),
        as_written=whole,
        excluded=retired,
        reconcile=reconcile,
    )


def _ids_named(
    value: object, shape: object, shapes: Mapping[str, object], validator: _Validator
) -> Iterator[str]:
    """Each id that a value of the FILE names where its shape asks for one, other than the ids
    of the records that it replaces. ``shapes`` are the shapes that the schema names."""
    if not isinstance(shape, dict):
        return
    said = cast("dict[str, object]", shape)
    named = said.get("$ref")
    if isinstance(named, str):
        if named == "#/$defs/id":
            if isinstance(value, str):
                yield value
        else:
            yield from _ids_named(value, shapes[named.removeprefix("#/$defs/")], shapes, validator)
    for key in ("oneOf", "anyOf"):
        for each in cast("list[object]", said.get(key, [])):
            if next(iter(validator.descend(value, each)), None) is None:
                yield from _ids_named(value, each, shapes, validator)
                break
    for each in cast("list[object]", said.get("allOf", [])):
        yield from _ids_named(value, each, shapes, validator)
    if "if" in said and next(iter(validator.descend(value, said["if"])), None) is None:
        yield from _ids_named(value, said.get("then"), shapes, validator)
    if isinstance(value, dict):
        fields = cast("dict[str, object]", said.get("properties", {}))
        for key, each in cast("dict[str, object]", value).items():
            if key not in {"id", "replaces"} and key in fields:
                yield from _ids_named(each, fields[key], shapes, validator)
    if isinstance(value, list) and "items" in said:
        for each in cast("list[object]", value):
            yield from _ids_named(each, said["items"], shapes, validator)


def _unwritable_characters(value: object, where: str) -> list[str]:
    """Problems for text that holds a control character, a line break or half a character.

    The schema's patterns end with ``$``. In the schema's own dialect that is the very end of the
    text, but Python also lets it match before a final line break. Refusing line breaks and
    control characters everywhere closes that gap. Half of a surrogate pair is refused because it
    cannot be written back out.
    """
    if isinstance(value, str):
        kinds = {unicodedata.category(character) for character in value}
        if kinds & {"Cc", "Zl", "Zp"}:
            return [f"{where or 'the FILE'}: {value!r} holds a control character"]
        if "Cs" in kinds:
            return [f"{where or 'the FILE'}: {value!r} holds half of a character"]
        return []
    found: list[str] = []
    if isinstance(value, dict):
        for key, inside in cast("dict[str, object]", value).items():
            found += _unwritable_characters(inside, _inside(where, key))
    elif isinstance(value, list):
        for index, inside in enumerate(cast("list[object]", value)):
            found += _unwritable_characters(inside, _inside(where, index))
    return found


def _describe(error: ValidationError, shapes: dict[str, dict[str, object]]) -> str:
    """One schema problem as 'where: what'. A record that fits no shape gets its closest miss.

    The closest miss is the one for the shape the record was meant to have: the shape whose
    required keys the record has most of. So a key that belongs to that shape is never named as
    the problem. ``shapes`` holds each shape of the schema by its name. A FACT with ``complete``
    is about one kind of set, and what is inside ``complete`` says which. A FACT with
    ``requires`` is about a CAPABILITY or about an OBJECT, and what is inside says which.
    """
    where = "".join(_inside("", part) for part in error.absolute_path) or "the FILE"
    if not error.context:
        return f"{where}: {_message(error, shapes)}"
    misses = list(error.context)
    written: object = error.instance
    if isinstance(written, dict):
        record = cast("dict[str, object]", written)
        names = [
            each["$ref"].rsplit("/", 1)[-1]
            for each in cast("dict[str, list[dict[str, str]]]", error.schema)["oneOf"]
        ]

        def name(miss: ValidationError) -> str:
            return names[cast("int", miss.relative_schema_path[0])]

        def fit(miss: ValidationError) -> int:
            required = cast("list[str]", shapes[name(miss)].get("required", []))
            return len(set(required) & set(record))

        best = max(fit(miss) for miss in misses)
        misses = [miss for miss in misses if fit(miss) == best]
        whole = record.get("complete")
        if isinstance(whole, dict) and list(error.absolute_path)[:1] == ["facts"]:
            keys = set(cast("dict[str, object]", whole))
            kinds = {
                "complete_set": bool(keys & {"from", "to", "leaving"}),
                "complete_for_a_want": "satisfies" in keys,
                # The rights to an OPTION are for the PERSONs, or for the OBJECT that the
                # FACT names. A FACT that names an OBJECT is meant for the OBJECT, whatever
                # else it holds.
                "complete_rights": bool(keys & {"rights_to", "offers"})
                and "for_object" not in keys,
                "complete_rights_for_an_object": "for_object" in keys,
                "complete_for_a_capability": "requires" in keys,
                "complete_for_an_object": "requires_object" in keys,
                "complete_transfers": "transfers" in keys,
                "complete_rights_needed_for_an_object": "needs_right_for" in keys,
            }
            meant = [kind for kind, there in kinds.items() if there] or ["complete_set"]
            if len(meant) > 1:
                return (
                    f"{where}: a COMPLETE set is of one kind: travel, the OPTIONs that SATISFY"
                    " a WANT, the rights to an OPTION, the OPTIONs that require a CAPABILITY,"
                    " the OPTIONs that require an OBJECT, the transfers of an OBJECT, or the"
                    " OPTIONs that need a right for an OBJECT"
                )
            misses = [miss for miss in misses if name(miss) == meant[0]] or misses
        asked = record.get("requires")
        if isinstance(asked, dict) and list(error.absolute_path)[:1] == ["facts"]:
            # About an OBJECT where it names one, or says whether the OBJECT is needed.
            about_an_object = "object" in asked or "needed" in asked
            inside = "requires_object" if about_an_object else "requires_capability"
            misses = [miss for miss in misses if name(miss) == inside] or misses
    closest = max(misses, key=lambda miss: len(miss.absolute_path))
    inside = "".join(_inside("", part) for part in closest.absolute_path)
    at = "" if inside == where else f"at {inside}, "
    return f"{where}: fits no known shape; the closest miss: {at}{_message(closest, shapes)}"


def _message(error: ValidationError, shapes: dict[str, dict[str, object]]) -> str:
    """What is wrong, in words. Text that a shape's pattern refuses gets that shape's examples,
    or its description where it has none: a pattern says little to a reader."""
    if error.validator == "not" and error.validator_value == {
        "required": ["itinerary", "each_day"]
    }:
        return (
            "a WANT for each day is one that an OPTION can deliver: it asks nothing of the"
            " whole ITINERARY"
        )
    if error.validator == "not" and error.validator_value == {
        "required": ["budget", "outside_budgets"]
    }:
        return (
            "a payment names the BUDGET it came from, or says that it came from none of the"
            " FILE's BUDGETs, not both"
        )
    if error.validator == "anyOf" and error.validator_value == [
        {"required": ["amount"]},
        {"required": ["outside_budgets"]},
    ]:
        return "a payment states its amount, unless it came from none of the FILE's BUDGETs"
    if error.validator == "pattern":
        for shape in shapes.values():
            if shape.get("pattern") == error.validator_value:
                examples = cast("list[str]", shape.get("examples", []))
                if examples:
                    return f"{error.instance!r} is not written like {' or '.join(examples)}"
                return f"{error.instance!r} does not follow the format: {shape['description']}"
    return error.message
