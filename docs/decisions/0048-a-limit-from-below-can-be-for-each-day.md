# 0048. A limit from below can be for each day

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decided by:** Ian Leonard, that sleep can be said as an amount, "at least eight hours in bed each night", as well as a time on the clock. Which days it asks about, where an OPTION counts and what an OPTION outside the FILE makes up were settled by Claude, under his rule that a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "I need at least eight hours in bed each night." A FILE can say "at least four hours at the beach" for the whole TRIP ([decision 0044](0044-a-limit-from-below-can-be-on-the-time-spent.md)), and "no more than two hours in museums a day" ([decision 0047](0047-a-limit-for-each-day-names-its-stretch.md)), whose day is a stretch that the limit names. It cannot ask for at least so much on each day.

A limit for each day lets every date have a day, within the TRIP or not, because it asks for less: a date with nothing on it keeps it. A limit from below asks for something on each day, so it needs days that end.

## Options considered

1. **`each_day` in `at_least`, with the days of a WANT for each day**: the dates whose stretch lies wholly within the TRIP, from its first day and up to its last where it names them ([decision 0012](0012-a-want-can-count-each-day.md)). An OPTION counts on the day whose stretch holds its start, as for a limit for each day.
2. **The same, with an OPTION counting on a day only where every start that it can take lies within that day's stretch,** as a WANT for each day counts it. A bed whose start the planners choose freely would then count on no night, and a plan that puts it in the night would still fail. A limit is a must, and it would say that nothing works where a plan does.
3. **Every day on which the PERSON does something that the limit counts.** A night with no bed at all would then ask for nothing.

What similar rules do: the European Union's rules for lorry drivers ask for a daily rest of at least eleven hours in each period of 24 hours after the end of the last one, and the rules for working time ask for eleven hours of rest in each period of 24 hours. Both count from what the worker does, not from midnight, and both ask on every day of the period they cover.

## Decision

Option 1.

```json
{
  "id": "eight-hours",
  "name": "eight hours in bed each night",
  "itinerary": {"at_least": {"duration": "PT8H", "of": "bed", "each_day": {"from": "15:00", "until": "06:00", "time_zone": "Asia/Tokyo"}}},
  "holders": [{"person": "kai", "degree": 10}]
}
```

- **Its days.** The dates whose stretch lies wholly within the TRIP, from the first day and up to the last where it names them, as for a WANT for each day. A FILE with such a limit says when the TRIP starts and when it ends.
- **Where an OPTION counts.** On the day whose stretch holds its start, as for a limit for each day, with all of its time. Where the planners choose the start, they choose the day too.
- **Another OPTION outside the FILE.** Where the set of the WANT is not COMPLETE, OPTIONs that nobody has found make up what the PERSON lacks on each day: as many as they lack there, or one that takes as long as they lack there. With the OPTIONs of the plan they count toward a limit on the times or the time spent of that WANT for the whole TRIP, as they do for a limit from below for the whole TRIP. A limit for each day asks nothing of them.
- **The lengths a plan chooses.** Each day adds up its own time, and the lengths are found together as [decision 0044](0044-a-limit-from-below-can-be-on-the-time-spent.md) finds them, one after another in the FILE's order.

## Consequences

- The format gains `each_day` in `at_least`.
- Both checkers count an OPTION on the day whose stretch holds its start, and the rule for start times holds each OPTION that such a limit counts to one piece of time, cut where each stretch starts and ends.
- The report and the view name the stretch and say "on each day".
- A preference for more time on each night builds on it: [decision 0049](0049-a-preference-about-an-amount-can-be-for-each-day.md).
