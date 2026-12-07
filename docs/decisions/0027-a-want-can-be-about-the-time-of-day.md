# 0027. A WANT can be about the time of day

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard. He approved that the time of day is one more amount a WANT can be about, firm or a preference, in the shape of [decision 0017](0017-a-want-can-be-about-an-amount.md). How a FILE writes it, and how the checkers time a plan to keep it, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

People say when they want things to happen. "Dinner not before 7 pm." "No flight before 8 am." "Dinner between 7 and 9." A FILE can say when an OPTION can happen: a fixed start, a window, or any time. It cannot say when a PERSON wants it to happen. So where the steakhouse takes a table from 5 pm, the COMPILER shows dinner at 5 pm, and nothing tells it that Alex will not eat before 7.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a WANT is about something that happens or not, or about an amount, and that it is a must or a preference for each holder. A must about an amount states its limit. A preference states a direction, and what is fine and what is too much. The time of day at which something happens is such an amount.

## Options considered

1. **A WANT about the time of day at which an OPTION that SATISFIES another WANT starts.** It names that WANT, as a limit names the WANT it counts, a time zone whose clocks give the time of day, and the earliest time, the latest time or both. Each holder for whom it is a must takes part in no such OPTION that starts outside those times.
2. **A narrower WANT:** "dinner from 7 pm" as a WANT of its own that only a dinner from 7 pm SATISFIES. Whether an OPTION SATISFIES a WANT is a FACT about the OPTION, found out once. Whether it starts late enough turns on the plan, which chooses when it starts. The FACT would then be about the plan, and it would have to be found out again for each one.
3. **A window for each OPTION,** written by the agent from what the PERSON said. It says when the OPTION can happen, not when a PERSON wants it, so the FILE no longer says who wanted what. Where several PERSONs want different times, it cannot say it at all.

What similar formats do: opening hours, as OpenStreetMap writes them, and the availability of iCalendar (RFC 7953) and booking tools such as Calendly state times of day on a time zone's clocks, with a start and an end, and a stretch can run past midnight: "22:00-02:00".

## Decision

Option 1.

```json
{
  "id": "late-dinner",
  "name": "dinner not before 7 pm",
  "itinerary": {"starts": {"of": "dinner", "time_zone": "America/Chicago", "not_before": "19:00"}},
  "holders": [{"person": "alex", "degree": 10}]
}
```

- **The times.** `not_before`, `not_after` or both are times of day on the clocks of `time_zone`. An OPTION keeps to them where it starts no earlier than the first and no later than the second, on the date on which it starts. "Between 7 and 9" states both. Where the latest time is earlier on the clock than the earliest, the stretch runs past midnight: from 22:00 to 02:00 lets an OPTION start at 11 pm or at 1 am. A time that the clocks skip on a date is read with the offset that they had just before the skip, and one that they show twice is the first, as for a WANT for each day.
- **What it counts.** Each OPTION of a plan that SATISFIES the WANT it names, and in which a PERSON for whom it is a must takes part. Where nobody knows whether the OPTION SATISFIES that WANT, it counts in the worst case and not in the best, as for a limit.
- **The plan chooses the time.** Where the planners choose when an OPTION starts, in a window or at any time, they choose a time that keeps to the WANT. The steakhouse dinner, which can start from 5 pm, starts at 7 pm.
- **A must in this decision.** A holder holds it as a must or at 0. A preference about the time of day states what is fine and what is too much, as 0017 says, and comes with its own change to the rules: where the planners choose the time, they would also choose it for what it delivers.
- **The start.** The WANT is about when an OPTION starts. "Back at the hotel by 11 pm" is about when something ends, which depends on how long it takes, and comes with its own change too.

## Consequences

- The format gains `starts` in the `itinerary` of a WANT, beside `ends_at`, `at_most`, `shares_with` and `spends`.
- The seventh CONSTRAINT asks that each such OPTION keeps to the WANT's times.
- The rule for start times holds an OPTION that such a WANT counts to a stretch of time in which it can start, as it holds one that a limit for each day counts to one day. Both checkers time a plan within those stretches.
- A WANT that a WANT about the time of day names, and that another WANT replaces, takes it out of the FILE as it takes out a limit on it.
- A preference about the time of day, and a WANT about when an OPTION ends, come later, each by a change to the rules of its own.
