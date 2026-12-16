"""The shape of a FILE as Python types.

Generated from schema/file.schema.json by tools/generate_file_types.py. Do not edit.
"""

from typing import Literal, NotRequired, TypedDict

type Id = str


type Name = str


type Time = str


class Source1(TypedDict):
    evidence: NotRequired[Literal["confirmed", "estimated", "assumed"]]
    url: str
    person: NotRequired[Id]
    text: NotRequired[Name]


class Source2(TypedDict):
    evidence: NotRequired[Literal["confirmed", "estimated", "assumed"]]
    url: NotRequired[str]
    person: Id
    text: NotRequired[Name]


class Source3(TypedDict):
    evidence: NotRequired[Literal["confirmed", "estimated", "assumed"]]
    url: NotRequired[str]
    person: NotRequired[Id]
    text: Name


type Source = Source1 | Source2 | Source3


type ReplacedDecisions = list[Id]


type ReplacedRecords = list[Id]


type ReplacedFacts = list[Id]


type Length = str


type Offset = str


class CountedTime1(TypedDict):
    length: Offset
    before: Literal["start", "end"]
    after: NotRequired[Literal["start", "end", "purchase"]]
    of: Id


class CountedTime2(TypedDict):
    length: Offset
    before: NotRequired[Literal["start", "end"]]
    after: Literal["start", "end"]
    of: Id


class CountedTime3(TypedDict):
    length: str
    before: NotRequired[Literal["start", "end"]]
    after: Literal["purchase"]
    of: NotRequired[Id]


type CountedTime = CountedTime1 | CountedTime2 | CountedTime3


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
    due: NotRequired[Time | CountedTime]


class Payment2(TypedDict):
    amount: NotRequired[Amount]
    currency: NotRequired[Currency]
    budget: NotRequired[Id]
    outside_budgets: Literal[True]
    by: NotRequired[Id]
    due: NotRequired[Time | CountedTime]


type Payment = Payment1 | Payment2


class Budget(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]
    persons: list[Id]
    objects: NotRequired[list[Id]]
    currencies: list[Currency]


class Person(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]


class Capability(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]


class Object(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]


class Place(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]


class OptionAtAPlace(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]
    place: Id


OptionBetweenPlaces = TypedDict(
    "OptionBetweenPlaces",
    {
        "id": Id,
        "name": Name,
        "replaces": NotRequired[ReplacedRecords],
        "from": Id,
        "to": Id,
    },
)


WayOneWay = TypedDict(
    "WayOneWay",
    {
        "id": Id,
        "name": Name,
        "replaces": NotRequired[ReplacedRecords],
        "from": Id,
        "to": Id,
    },
)


class WayBothWays(TypedDict):
    id: Id
    name: Name
    replaces: NotRequired[ReplacedRecords]
    between: list[Id]


class Holder(TypedDict):
    person: Id
    by: Id
    at: Time
    degree: Literal[10, "like", 0, "dislike", -10]


type Date = str


type Clock = str


class Range(TypedDict):
    shortest: Length
    longest: Length


class Ending(TypedDict):
    ends_at: Id


class Sharing(TypedDict):
    shares_with: list[Id]


WithWhom = TypedDict(
    "WithWhom",
    {
        "with": list[Id],
        "of": NotRequired[Id],
    },
)


class Together(TypedDict):
    together: WithWhom


class FewerTimes(TypedDict):
    fine: NotRequired[int]
    too_much: NotRequired[int]


class LessTime(TypedDict):
    fine: NotRequired[Length]
    too_much: NotRequired[Length]


class LessMoney(TypedDict):
    currency: Currency
    fine: NotRequired[Amount]
    too_much: NotRequired[Amount]


class EarlierStart(TypedDict):
    time_zone: str
    fine: NotRequired[Clock]
    too_much: NotRequired[Clock]


class EarlierEnd(TypedDict):
    time_zone: str
    fine: NotRequired[Clock]
    too_much: NotRequired[Clock]


class MoreTimes(TypedDict):
    fine: NotRequired[int]
    too_little: NotRequired[int]


class MoreTime(TypedDict):
    fine: NotRequired[Length]
    too_little: NotRequired[Length]


class LaterStart(TypedDict):
    time_zone: str
    fine: NotRequired[Clock]
    too_little: NotRequired[Clock]


class LaterEnd(TypedDict):
    time_zone: str
    fine: NotRequired[Clock]
    too_little: NotRequired[Clock]


class TimesNear(TypedDict):
    best: int
    give_or_take: NotRequired[int]


class StartNear(TypedDict):
    time_zone: str
    best: Clock
    give_or_take: NotRequired[Length]


class About1(TypedDict):
    of: Id
    times: NotRequired[TimesNear]
    starts: StartNear


class About2(TypedDict):
    of: Id
    times: TimesNear
    starts: NotRequired[StartNear]


type About = About1 | About2


class PreferringAbout(TypedDict):
    about: About


class InWords(TypedDict):
    words: Name


class Starts1(TypedDict):
    of: Id
    time_zone: str
    not_before: Clock
    not_after: NotRequired[Clock]
    first_day: NotRequired[Date]
    last_day: NotRequired[Date]


class Starts2(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: Clock
    first_day: NotRequired[Date]
    last_day: NotRequired[Date]


class Starts3(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: NotRequired[Clock]
    first_day: Date
    last_day: NotRequired[Date]


class Starts4(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: NotRequired[Clock]
    first_day: NotRequired[Date]
    last_day: Date


type Starts = Starts1 | Starts2 | Starts3 | Starts4


class Starting(TypedDict):
    starts: Starts


class Ends1(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: Clock
    first_day: NotRequired[Date]
    last_day: NotRequired[Date]


class Ends2(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: NotRequired[Clock]
    first_day: NotRequired[Date]
    last_day: Date


class Ends3(TypedDict):
    of: Id
    time_zone: str
    not_before: Clock
    not_after: NotRequired[Clock]
    first_day: NotRequired[Date]
    last_day: NotRequired[Date]


class Ends4(TypedDict):
    of: Id
    time_zone: str
    not_before: NotRequired[Clock]
    not_after: NotRequired[Clock]
    first_day: Date
    last_day: NotRequired[Date]


type Ends = Ends1 | Ends2 | Ends3 | Ends4


class OverBy(TypedDict):
    ends: Ends


class RangeWithAnEnd(TypedDict):
    shortest: NotRequired[Length]
    longest: NotRequired[Length]


class FixedStart(TypedDict):
    id: Id
    option: Id
    starts_at: Time | CountedTime
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class FixedEnd(TypedDict):
    id: Id
    option: Id
    ends_at: Time | CountedTime
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class FreeStart(TypedDict):
    id: Id
    option: Id
    starts_any_time: Literal[True]
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Repeats(TypedDict):
    every: Offset
    until: Time


class ExactDuration(TypedDict):
    id: Id
    option: Id
    duration: Length
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ControllableDuration(TypedDict):
    id: Id
    option: Id
    controllable_duration: RangeWithAnEnd
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ContingentDuration(TypedDict):
    id: Id
    option: Id
    contingent_duration: Range
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class WayDuration(TypedDict):
    id: Id
    way: Id
    duration: Length
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class WayContingentDuration(TypedDict):
    id: Id
    way: Id
    contingent_duration: Range
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class AccessCutoff(TypedDict):
    id: Id
    option: Id
    arrive_before_start: Length
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class StartKnownFrom(TypedDict):
    id: Id
    option: Id
    start_known_from: Time | CountedTime
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class DurationKnownFrom(TypedDict):
    id: Id
    option: Id
    duration_known_from: Time | CountedTime
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class CutoffKnownFrom(TypedDict):
    id: Id
    option: Id
    cutoff_known_from: Time | CountedTime
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Span(TypedDict):
    earliest: Time | CountedTime
    latest: Time | CountedTime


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
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Satisfaction(TypedDict):
    want: Id
    degree: int


class Satisfies(TypedDict):
    id: Id
    option: Id
    satisfies: Satisfaction
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Satisfying(TypedDict):
    satisfies: Id


class CompleteForAWant(TypedDict):
    id: Id
    complete: Satisfying
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Availability(TypedDict):
    id: Id
    option: Id
    unavailable: bool
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class NeedsRight(TypedDict):
    id: Id
    option: Id
    needs_right: bool
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


TermForCancelling = TypedDict(
    "TermForCancelling",
    {
        "from": NotRequired[Time | CountedTime],
        "accepted": NotRequired[Literal[False]],
        "costs": NotRequired[list[Money]],
    },
)


TermForChanging = TypedDict(
    "TermForChanging",
    {
        "from": NotRequired[Time | CountedTime],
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
    expires: NotRequired[Time | CountedTime]
    opens: NotRequired[Time | CountedTime]
    cancelling: NotRequired[list[TermForCancelling]]
    changing: NotRequired[list[TermForChanging]]


class OfferFact(TypedDict):
    id: Id
    offer: Offer
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Rights(TypedDict):
    rights_to: Id
    offers: NotRequired[list[Id]]


class CompleteRights(TypedDict):
    id: Id
    complete: Rights
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class StartsFrom(TypedDict):
    id: Id
    person: Id
    starts_from: Id
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class HasCapability(TypedDict):
    id: Id
    person: Id
    capability: Id
    has: bool
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Requirement(TypedDict):
    capability: Id
    of: Literal["none", "one", "each"]


class RequiresCapability(TypedDict):
    id: Id
    option: Id
    requires: Requirement
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Requiring(TypedDict):
    requires: Id


class CompleteForACapability(TypedDict):
    id: Id
    complete: Requiring
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ObjectStartsWith(TypedDict):
    id: Id
    object: Id
    starts_with: Id
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ObjectStartsAt(TypedDict):
    id: Id
    object: Id
    starts_at: Id
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ObjectRequirement(TypedDict):
    object: Id
    needed: bool


class RequiresObject(TypedDict):
    id: Id
    option: Id
    requires: ObjectRequirement
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ObjectRefusal(TypedDict):
    object: Id
    refused: bool


class RefusesObject(TypedDict):
    id: Id
    option: Id
    refuses: ObjectRefusal
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class ObjectRight(TypedDict):
    object: Id
    needed: bool


class NeedsRightForObject(TypedDict):
    id: Id
    option: Id
    needs_right_for: ObjectRight
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class RightsForAnObject(TypedDict):
    rights_to: Id
    for_object: Id
    offers: NotRequired[list[Id]]


class CompleteRightsForAnObject(TypedDict):
    id: Id
    complete: RightsForAnObject
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class TimeNow(TypedDict):
    id: Id
    now: Time
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


Rate1 = TypedDict(
    "Rate1",
    {
        "from": Currency,
        "to": Currency,
        "worth": str,
    },
)


class Rate(TypedDict):
    id: Id
    rate: Rate1
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class NeedingARightForAnObject(TypedDict):
    needs_right_for: Id


class CompleteRightsNeededForAnObject(TypedDict):
    id: Id
    complete: NeedingARightForAnObject
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Action(TypedDict):
    object: Id
    does: Literal["hands_over", "keeps", "carries", "nothing"]


class WithObject(TypedDict):
    id: Id
    option: Id
    with_object: Action
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class RequiringAnObject(TypedDict):
    requires_object: Id


class CompleteForAnObject(TypedDict):
    id: Id
    complete: RequiringAnObject
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Transferring(TypedDict):
    transfers: Id


class CompleteTransfers(TypedDict):
    id: Id
    complete: Transferring
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class TripStart(TypedDict):
    id: Id
    trip_starts_at: Time | CountedTime
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class TripEnd(TypedDict):
    id: Id
    trip_ends_at: Time | CountedTime
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class Cap(TypedDict):
    id: Id
    budget: Id
    spend_at_most: Money
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class PersonCap(TypedDict):
    id: Id
    person: Id
    spend_at_most: Money
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class Part(TypedDict):
    person: Id
    parts: int


class Split1(TypedDict):
    of: NotRequired[Id]
    evenly: Literal[True]
    parts: NotRequired[list[Part]]


class Split2(TypedDict):
    of: NotRequired[Id]
    evenly: NotRequired[Literal[True]]
    parts: list[Part]


class Split(TypedDict):
    id: Id
    split: Split1 | Split2
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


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
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class GoingAhead(TypedDict):
    id: Id
    going_ahead_without: Id
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]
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
    lock: Id | list[Id]
    persons: list[Id]
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


EachDay = TypedDict(
    "EachDay",
    {
        "from": Clock,
        "until": Clock,
        "time_zone": str,
        "first_day": NotRequired[Date],
        "last_day": NotRequired[Date],
    },
)


class Less1(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: FewerTimes
    duration: NotRequired[LessTime]
    money: NotRequired[LessMoney]
    starts: NotRequired[EarlierStart]
    ends: NotRequired[EarlierEnd]


class Less2(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[FewerTimes]
    duration: LessTime
    money: NotRequired[LessMoney]
    starts: NotRequired[EarlierStart]
    ends: NotRequired[EarlierEnd]


class Less3(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[FewerTimes]
    duration: NotRequired[LessTime]
    money: NotRequired[LessMoney]
    starts: EarlierStart
    ends: NotRequired[EarlierEnd]


class Less4(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[FewerTimes]
    duration: NotRequired[LessTime]
    money: NotRequired[LessMoney]
    starts: NotRequired[EarlierStart]
    ends: EarlierEnd


class Less5(TypedDict):
    of: NotRequired[Id]
    each_day: NotRequired[EachDay]
    times: NotRequired[FewerTimes]
    duration: NotRequired[LessTime]
    money: LessMoney
    starts: NotRequired[EarlierStart]
    ends: NotRequired[EarlierEnd]


type Less = Less1 | Less2 | Less3 | Less4 | Less5


class PreferringLess(TypedDict):
    less: Less


class More1(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: MoreTimes
    duration: NotRequired[MoreTime]
    starts: NotRequired[LaterStart]
    ends: NotRequired[LaterEnd]


class More2(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[MoreTimes]
    duration: MoreTime
    starts: NotRequired[LaterStart]
    ends: NotRequired[LaterEnd]


class More3(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[MoreTimes]
    duration: NotRequired[MoreTime]
    starts: LaterStart
    ends: NotRequired[LaterEnd]


class More4(TypedDict):
    of: Id
    each_day: NotRequired[EachDay]
    times: NotRequired[MoreTimes]
    duration: NotRequired[MoreTime]
    starts: NotRequired[LaterStart]
    ends: LaterEnd


type More = More1 | More2 | More3 | More4


class PreferringMore(TypedDict):
    more: More


class Limit1(TypedDict):
    times: int
    duration: NotRequired[Length]
    of: Id
    each_day: NotRequired[EachDay]


class Limit2(TypedDict):
    times: NotRequired[int]
    duration: Length
    of: Id
    each_day: NotRequired[EachDay]


type Limit = Limit1 | Limit2


class Limiting(TypedDict):
    at_most: Limit


class LimitFromBelow1(TypedDict):
    times: int
    duration: NotRequired[Length]
    of: Id
    each_day: NotRequired[EachDay]


class LimitFromBelow2(TypedDict):
    times: NotRequired[int]
    duration: Length
    of: Id
    each_day: NotRequired[EachDay]


type LimitFromBelow = LimitFromBelow1 | LimitFromBelow2


class LimitingFromBelow(TypedDict):
    at_least: LimitFromBelow


class Window(TypedDict):
    earliest_start: NotRequired[Time | CountedTime]
    latest_start: NotRequired[Time | CountedTime]
    latest_end: NotRequired[Time | CountedTime]
    repeats: NotRequired[Repeats]


class Booking(TypedDict):
    options: list[Id]
    covers: list[Id]
    made_at: NotRequired[Time]
    paid: NotRequired[list[Payment]]
    cancelling: NotRequired[list[TermForCancelling]]
    changing: NotRequired[list[TermForChanging]]


class BookingFact(TypedDict):
    id: Id
    booking: Booking
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


class Choice(TypedDict):
    id: Id
    person: Id
    chose: PlanSeen
    over: PlanSeen
    by: Id
    at: Time
    replaces: NotRequired[ReplacedDecisions]
    why: NotRequired[Name]


class Want(TypedDict):
    id: Id
    name: Name
    by: Id
    at: Time
    replaces: NotRequired[list[Id]]
    each_day: NotRequired[EachDay]
    itinerary: NotRequired[
        Ending
        | Limiting
        | LimitingFromBelow
        | Starting
        | OverBy
        | Sharing
        | Together
        | PreferringLess
        | PreferringMore
        | PreferringAbout
        | InWords
    ]
    holders: list[Holder]


class StartInAWindow(TypedDict):
    id: Id
    option: Id
    starts_within: list[Window]
    at: Time
    source: NotRequired[Source]
    replaces: NotRequired[ReplacedFacts]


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
        | Availability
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
        | Rate
        | StartKnownFrom
        | DurationKnownFrom
        | CutoffKnownFrom
    ]
    decisions: list[
        Lock
        | TripStart
        | TripEnd
        | Cap
        | PersonCap
        | Split
        | Ranking
        | Choice
        | GoingAhead
        | Undoing
    ]
