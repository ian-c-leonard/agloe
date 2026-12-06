"""The shape of a FILE as Python types.

Generated from schema/file.schema.json by tools/generate_file_types.py. Do not edit.
"""

from typing import Literal, NotRequired, TypedDict

type Id = str


type Name = str


type Time = str


type Length = str


type Currency = str


type Amount = str


class Money(TypedDict):
    amount: Amount
    currency: Currency


class Payment1(TypedDict):
    amount: Amount
    currency: NotRequired[Currency]
    budget: NotRequired[Id]
    outside_budgets: NotRequired[Literal[True]]
    by: NotRequired[Id]


class Payment2(TypedDict):
    amount: NotRequired[Amount]
    currency: NotRequired[Currency]
    budget: NotRequired[Id]
    outside_budgets: Literal[True]
    by: NotRequired[Id]


type Payment = Payment1 | Payment2


class Budget(TypedDict):
    id: Id
    name: Name
    persons: list[Id]
    objects: NotRequired[list[Id]]
    currencies: list[Currency]


class Person(TypedDict):
    id: Id
    name: Name


class Capability(TypedDict):
    id: Id
    name: Name


class Object(TypedDict):
    id: Id
    name: Name


class Place(TypedDict):
    id: Id
    name: Name


class OptionAtAPlace(TypedDict):
    id: Id
    name: Name
    place: Id


OptionBetweenPlaces = TypedDict(
    "OptionBetweenPlaces",
    {
        "id": Id,
        "name": Name,
        "from": Id,
        "to": Id,
    },
)


WayOneWay = TypedDict(
    "WayOneWay",
    {
        "id": Id,
        "name": Name,
        "from": Id,
        "to": Id,
    },
)


class WayBothWays(TypedDict):
    id: Id
    name: Name
    between: list[Id]


class Holder(TypedDict):
    person: Id
    degree: Literal[10, "like", 0, "dislike", -10]


type Clock = str


class Range(TypedDict):
    shortest: Length
    longest: Length


class Ending(TypedDict):
    ends_at: Id


class Sharing(TypedDict):
    shares_with: list[Id]


class Spends(TypedDict):
    currency: Currency
    on: NotRequired[Id]
    fine: NotRequired[Amount]
    too_much: NotRequired[Amount]


class Spending(TypedDict):
    spends: Spends


class Limit(TypedDict):
    times: int
    of: Id
    per: NotRequired[Literal["day"]]
    time_zone: NotRequired[str]


class Limiting(TypedDict):
    at_most: Limit


class RangeWithAnEnd(TypedDict):
    shortest: NotRequired[Length]
    longest: NotRequired[Length]


class FixedStart(TypedDict):
    id: Id
    option: Id
    starts_at: Time


class FixedEnd(TypedDict):
    id: Id
    option: Id
    ends_at: Time


class FreeStart(TypedDict):
    id: Id
    option: Id
    starts_any_time: Literal[True]


class Window(TypedDict):
    earliest_start: NotRequired[Time]
    latest_start: NotRequired[Time]
    latest_end: NotRequired[Time]


class ExactDuration(TypedDict):
    id: Id
    option: Id
    duration: Length


class ControllableDuration(TypedDict):
    id: Id
    option: Id
    controllable_duration: RangeWithAnEnd


class ContingentDuration(TypedDict):
    id: Id
    option: Id
    contingent_duration: Range


class WayDuration(TypedDict):
    id: Id
    way: Id
    duration: Length


class WayContingentDuration(TypedDict):
    id: Id
    way: Id
    contingent_duration: Range


class AccessCutoff(TypedDict):
    id: Id
    option: Id
    arrive_before_start: Length


class StartKnownFrom(TypedDict):
    id: Id
    option: Id
    start_known_from: Time


class DurationKnownFrom(TypedDict):
    id: Id
    option: Id
    duration_known_from: Time


class CutoffKnownFrom(TypedDict):
    id: Id
    option: Id
    cutoff_known_from: Time


class Span(TypedDict):
    earliest: Time
    latest: Time


Ways = TypedDict(
    "Ways",
    {
        "from": NotRequired[Id],
        "to": NotRequired[Id],
        "leaving": Span,
    },
)


class CompleteSet(TypedDict):
    id: Id
    complete: Ways


class Satisfaction(TypedDict):
    want: Id
    degree: int


class Satisfies(TypedDict):
    id: Id
    option: Id
    satisfies: Satisfaction


class Satisfying(TypedDict):
    satisfies: Id


class CompleteForAWant(TypedDict):
    id: Id
    complete: Satisfying


class NeedsRight(TypedDict):
    id: Id
    option: Id
    needs_right: bool


TermForCancelling = TypedDict(
    "TermForCancelling",
    {
        "from": NotRequired[Time],
        "accepted": NotRequired[Literal[False]],
        "costs": NotRequired[list[Money]],
    },
)


TermForChanging = TypedDict(
    "TermForChanging",
    {
        "from": NotRequired[Time],
        "accepted": NotRequired[Literal[False]],
        "costs": NotRequired[list[Money]],
    },
)


class Offer(TypedDict):
    options: list[Id]
    places: int
    holds: NotRequired[int]
    for_objects: NotRequired[list[Id]]
    prices: NotRequired[list[Money]]
    expires: NotRequired[Time]
    opens: NotRequired[Time]
    cancelling: NotRequired[list[TermForCancelling]]
    changing: NotRequired[list[TermForChanging]]


class OfferFact(TypedDict):
    id: Id
    offer: Offer


class Rights(TypedDict):
    rights_to: Id
    offers: NotRequired[list[Id]]


class CompleteRights(TypedDict):
    id: Id
    complete: Rights


class StartsFrom(TypedDict):
    id: Id
    person: Id
    starts_from: Id


class HasCapability(TypedDict):
    id: Id
    person: Id
    capability: Id
    has: bool


class Requirement(TypedDict):
    capability: Id
    of: Literal["none", "one", "each"]


class RequiresCapability(TypedDict):
    id: Id
    option: Id
    requires: Requirement


class Requiring(TypedDict):
    requires: Id


class CompleteForACapability(TypedDict):
    id: Id
    complete: Requiring


class ObjectStartsWith(TypedDict):
    id: Id
    object: Id
    starts_with: Id


class ObjectStartsAt(TypedDict):
    id: Id
    object: Id
    starts_at: Id


class ObjectRequirement(TypedDict):
    object: Id
    needed: bool


class RequiresObject(TypedDict):
    id: Id
    option: Id
    requires: ObjectRequirement


class ObjectRefusal(TypedDict):
    object: Id
    refused: bool


class RefusesObject(TypedDict):
    id: Id
    option: Id
    refuses: ObjectRefusal


class ObjectRight(TypedDict):
    object: Id
    needed: bool


class NeedsRightForObject(TypedDict):
    id: Id
    option: Id
    needs_right_for: ObjectRight


class RightsForAnObject(TypedDict):
    rights_to: Id
    for_object: Id
    offers: NotRequired[list[Id]]


class CompleteRightsForAnObject(TypedDict):
    id: Id
    complete: RightsForAnObject


class TimeNow(TypedDict):
    id: Id
    now: Time


class NeedingARightForAnObject(TypedDict):
    needs_right_for: Id


class CompleteRightsNeededForAnObject(TypedDict):
    id: Id
    complete: NeedingARightForAnObject


class Action(TypedDict):
    object: Id
    does: Literal["hands_over", "keeps", "carries", "nothing"]


class WithObject(TypedDict):
    id: Id
    option: Id
    with_object: Action


class RequiringAnObject(TypedDict):
    requires_object: Id


class CompleteForAnObject(TypedDict):
    id: Id
    complete: RequiringAnObject


class Transferring(TypedDict):
    transfers: Id


class CompleteTransfers(TypedDict):
    id: Id
    complete: Transferring


class TripStart(TypedDict):
    id: Id
    trip_starts_at: Time
    by: Id
    at: Time


class TripEnd(TypedDict):
    id: Id
    trip_ends_at: Time
    by: Id
    at: Time


class Cap(TypedDict):
    id: Id
    budget: Id
    spend_at_most: Money
    by: Id
    at: Time


class Undoing(TypedDict):
    id: Id
    undoes: Id
    why: NotRequired[Name]
    by: Id
    at: Time


type Rank = list[Id]


class Ranking(TypedDict):
    id: Id
    person: Id
    ranking: list[Rank]
    by: Id
    at: Time


class GoingAhead(TypedDict):
    id: Id
    going_ahead_without: Id
    by: Id
    at: Time
    unranked: NotRequired[list[Id]]


class Delivered(TypedDict):
    want: Id
    degree: int | str


class PlanSeen(TypedDict):
    options: list[Id]
    delivers: list[Delivered]


class Pin(TypedDict):
    id: Id
    lock: Id
    persons: list[Id]


class Variant(TypedDict):
    id: Id
    name: Name
    pins: list[Pin]


class Lock(TypedDict):
    id: Id
    lock: Id
    persons: list[Id]
    by: Id
    at: Time


EachDay = TypedDict(
    "EachDay",
    {
        "from": Clock,
        "until": Clock,
        "time_zone": str,
    },
)


class StartInAWindow(TypedDict):
    id: Id
    option: Id
    starts_within: list[Window]


class Booking(TypedDict):
    options: list[Id]
    covers: list[Id]
    paid: NotRequired[list[Payment]]
    cancelling: NotRequired[list[TermForCancelling]]
    changing: NotRequired[list[TermForChanging]]


class BookingFact(TypedDict):
    id: Id
    booking: Booking


class Choice(TypedDict):
    id: Id
    person: Id
    chose: PlanSeen
    over: PlanSeen
    by: Id
    at: Time


class Want(TypedDict):
    id: Id
    name: Name
    each_day: NotRequired[EachDay]
    itinerary: NotRequired[Ending | Limiting | Sharing | Spending]
    holders: list[Holder]


class File(TypedDict):
    persons: list[Person]
    places: list[Place]
    budgets: NotRequired[list[Budget]]
    capabilities: NotRequired[list[Capability]]
    objects: NotRequired[list[Object]]
    options: list[OptionAtAPlace | OptionBetweenPlaces]
    ways: list[WayOneWay | WayBothWays]
    wants: list[Want]
    facts: list[
        FixedStart
        | FreeStart
        | StartInAWindow
        | FixedEnd
        | ExactDuration
        | ContingentDuration
        | ControllableDuration
        | AccessCutoff
        | WayDuration
        | WayContingentDuration
        | CompleteSet
        | Satisfies
        | CompleteForAWant
        | StartsFrom
        | NeedsRight
        | BookingFact
        | OfferFact
        | CompleteRights
        | HasCapability
        | RequiresCapability
        | CompleteForACapability
        | ObjectStartsWith
        | ObjectStartsAt
        | RequiresObject
        | RefusesObject
        | WithObject
        | CompleteForAnObject
        | CompleteTransfers
        | NeedsRightForObject
        | CompleteRightsNeededForAnObject
        | CompleteRightsForAnObject
        | TimeNow
        | StartKnownFrom
        | DurationKnownFrom
        | CutoffKnownFrom
    ]
    decisions: list[Lock | TripStart | TripEnd | Cap | Ranking | Choice | GoingAhead | Undoing]
