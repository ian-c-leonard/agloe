# 0027. A WANT can be about the time of day

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard. He approved that the time of day is one more amount a WANT can be about, firm or a preference, in the shape of [decision 0017](0017-a-want-can-be-about-an-amount.md), and that a WANT about when something happens can name its day, its time of day or both, for when it is over as well as for when it starts. How a FILE writes it, and how the checkers time a plan to keep it, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

People say when they want things to happen. "Dinner not before 7 pm." "No flight before 8 am." "Dinner between 7 and 9." "The show over by 10:30 pm." "Nara on Monday." "Back from the coast by Friday." A FILE can say when an OPTION can happen: a fixed start, a window, or any time. It cannot say when a PERSON wants it to happen. So where the steakhouse takes a table from 5 pm, the COMPILER shows dinner at 5 pm, and nothing tells it that Alex will not eat before 7.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a WANT is about something that happens or not, or about an amount, and that it is a must or a preference for each holder. A must about an amount states its limit. A preference states a direction, and what is fine and what is too much. The time of day at which something happens is such an amount.

## Options considered

1. **A WANT about the time of day at which an OPTION that SATISFIES another WANT starts, or by which it is over.** It names that WANT, as a limit names the WANT it counts, a time zone whose clocks give the time of day, and the times. Each holder for whom it is a must takes part in no such OPTION that starts outside those times, or runs past the time by which it is to be over.
2. **A narrower WANT:** "dinner from 7 pm" as a WANT of its own that only a dinner from 7 pm SATISFIES. Whether an OPTION SATISFIES a WANT is a FACT about the OPTION, found out once. Whether it starts late enough turns on the plan, which chooses when it starts. The FACT would then be about the plan, and it would have to be found out again for each one.
3. **A window for each OPTION,** written by the agent from what the PERSON said. It says when the OPTION can happen, not when a PERSON wants it, so the FILE no longer says who wanted what. Where several PERSONs want different times, it cannot say it at all.

What similar formats do: opening hours, as OpenStreetMap writes them, and the availability of iCalendar (RFC 7953) and booking tools such as Calendly state times of day on a time zone's clocks, with a start and an end, and a stretch can run past midnight: "22:00-02:00". Both also bound such times by dates: opening hours by a range of dates, iCalendar by the start and end of a period.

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

```json
{
  "id": "nara-on-monday",
  "name": "Nara on Monday",
  "itinerary": {"starts": {"of": "nara", "time_zone": "Asia/Tokyo", "first_day": "2027-04-05", "last_day": "2027-04-05"}},
  "holders": [{"person": "kai", "degree": 10}]
}
```

```json
{
  "id": "home-early",
  "name": "the show over by 10:30 pm",
  "itinerary": {"ends": {"of": "show", "time_zone": "America/Chicago", "not_after": "22:30"}},
  "holders": [{"person": "sam", "degree": 10}]
}
```

```json
{
  "id": "back-by-friday",
  "name": "back from the coast by Friday",
  "itinerary": {"ends": {"of": "coast", "time_zone": "Europe/Lisbon", "last_day": "2027-04-09"}},
  "holders": [{"person": "sam", "degree": 10}]
}
```

- **The times of the start.** `not_before`, `not_after` or both are times of day on the clocks of `time_zone`. An OPTION keeps to them where it starts no earlier than the first and no later than the second, on the date on which it starts. "Between 7 and 9" states both. Where the latest time is earlier on the clock than the earliest, the stretch runs past midnight: from 22:00 to 02:00 lets an OPTION start at 11 pm or at 1 am. A time that the clocks skip on a date is read with the offset that they had just before the skip, and one that they show twice is the first, as for a WANT for each day.
- **The dates of the start.** `first_day`, `last_day` or both are dates on the clocks of `time_zone`. An OPTION keeps to them where it starts on a date from the first to the last, on those clocks. "Nara on Monday 5 April" names that date as both. They go with the times of day or without them: "dinner on Saturday, not before 7 pm" names both. A traveler who picks the day of something they will do, such as Nara on Monday of two days that would fit, says it so, and every check holds the plan to it. A date is the date on which the OPTION starts, also where the times run past midnight: from 22:00 to 02:00 on Monday lets it start late on Monday evening or early on Monday morning.
- **When it is over.** `ends` states a time of day, `not_after`, a date, `last_day`, or both, on the clocks of `time_zone`. Where it states no date, an OPTION keeps to it where it is over by the first time, at or after its start, at which the clocks show it, and takes less than a day. A show from 8:00 pm to 9:30 pm keeps to 10:30 pm, and one from 9:30 pm to 11:00 pm does not. Every check of a plan relies on one thing that a time on the date on which the OPTION ends would break: an OPTION that takes less time is never worse. Read on that date, a show that ran until 1 am would keep to "by 10:30 pm", and a longer one could keep to it where a shorter one did not. So the time counts from the start, and there is no earliest time by which an OPTION is over. A show from 11:00 pm to 12:30 am keeps to 10:30 pm too: it is over long before 10:30 pm comes again. So "back by 11 pm" is two WANTs: nothing runs past 11 pm, and nothing starts from 11 pm to 5 am, say. An OPTION that nobody knows the end of runs past the time.
- **The date by which it is over.** With `last_day`, an OPTION keeps to the WANT where it is over by `not_after` on that date, or by the end of that date where the WANT states no time: "back by 11 pm on Friday 9 April", or "back from the coast by Friday 9 April". That is one time, the same for every start, so an OPTION that takes less time is still never worse, and one that takes days keeps to it too where it is over in time: a three-day stay on the coast that ends on Thursday keeps to "back by Friday".
- **What it counts.** Each OPTION of a plan that SATISFIES the WANT it names, and in which a PERSON for whom it is a must takes part. Where nobody knows whether the OPTION SATISFIES that WANT, it counts in the worst case and not in the best, as for a limit.
- **The plan chooses the time.** Where the planners choose when an OPTION starts, in a window or at any time, they choose a time that keeps to the WANT. The steakhouse dinner, which can start from 5 pm, starts at 7 pm. Where it is also to be over by 9:30 pm, and takes two hours, it can start from 7:00 pm to 7:30 pm, and starts at 7:00 pm.
- **A must in this decision.** A holder holds it as a must or at 0. A preference about the time of day states what is fine and what is too much, as 0017 says, and comes with its own change to the rules: where the planners choose the time, they would also choose it for what it delivers.
- **A time on the date on which it ends.** "The three-day tour ends by 6 pm on its last day, whichever day that is" is about a time on the date on which the OPTION ends, which this decision does not build: where the planners choose how long an OPTION takes, a longer one could then keep to it where a shorter one does not. A date that the WANT names is fixed, and does not move with the OPTION.

## Consequences

- The format gains `starts` and `ends` in the `itinerary` of a WANT, beside `ends_at`, `at_most`, `shares_with`, `less` and `more`.
- The seventh CONSTRAINT asks that each such OPTION keeps to the WANT's times, or does not run past its time.
- The rule for start times holds an OPTION that such a WANT counts to a stretch of time in which it can start, as it holds one that a limit for each day counts to one day. The dates of a WANT about when an OPTION starts or is over hold it as a window does, so the times that hold the ITINERARY include them. For a WANT about when an OPTION is over, the latest start of each stretch is the time that the WANT gives it, less how long the OPTION takes. Both checkers time a plan within those stretches.
- A WANT that a WANT about the time of day names, and that another WANT replaces, takes it out of the FILE as it takes out a limit on it.
- A preference about the time of day comes later, by a change to the rules of its own.
