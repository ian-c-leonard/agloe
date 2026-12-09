# 0030. A limit can be on the time spent

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard. He approved the principle that a WANT has two parts, what it is about and how firm it is, and its example: "no more than two hours at the museum" is a must about an amount, the time at the museum. How a FILE writes it, and what it counts where nobody knows, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Jo's knees give out after a few hours on their feet. Jo says: "No more than four hours in museums, and no more than two hours of them on any one day." A FILE cannot say that. A limit says how many OPTIONs that SATISFY a WANT a PERSON takes part in, "at most two museums", and nothing about how long they take. Two long visits can be worse for Jo than three short ones.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a WANT can be about an amount, that a must about an amount states one amount, the limit, and that every kind of amount takes this one shape. The time that a PERSON spends in the OPTIONs that SATISFY a WANT is such an amount. A limit is already the must about one amount of those OPTIONs, how many there are.

## Options considered

1. **A limit on the time spent.** The WANT with a limit states a length of time in place of a number of times. It adds up how long each OPTION that it counts takes, for each holder, on the whole TRIP or on each day.
2. **A WANT of its own about time,** beside the limit. It would repeat what a limit says about which OPTIONs count, on which day, for whom and where nobody knows, so two rules would say one thing.
3. **A limit on each OPTION's length,** "no museum visit over two hours". It says nothing of two visits of two hours each on one day, which is what tires Jo. A limit on the time spent says it of one visit too, where there is only one.

What similar formats do: calendars and planners that limit time, such as a limit on the hours of meetings, a working-time limit or a screen-time limit, limit the total time in a day or a week, and not how long one item lasts. iCalendar writes a length of time as ISO 8601 does, as the FILE already writes a duration.

## Decision

Option 1.

```json
{
  "id": "four-hours-of-museums",
  "name": "no more than four hours in museums",
  "itinerary": {"at_most": {"duration": "PT4H", "of": "museum"}},
  "holders": [{"person": "jo", "degree": 10, "by": "jo", "at": "2027-04-29T09:00:00-05:00[America/Chicago]"}],
  "by": "jo",
  "at": "2027-04-29T09:00:00-05:00[America/Chicago]"
}
```

```json
{"itinerary": {"at_most": {"duration": "PT2H", "of": "museum", "each_day": {"from": "00:00", "until": "00:00", "time_zone": "America/Chicago"}}}}
```

- **What it counts.** For each holder, the OPTIONs they take part in that SATISFY the WANT it names, as a limit on the times counts them: each once, whatever its DEGREE OF SATISFACTION, and where nobody knows whether one SATISFIES the WANT, it counts. It adds up how long each takes, from its start to its end. A PERSON is in an OPTION for all of it.
- **How long an OPTION takes.** As every other CONSTRAINT counts it. A CONTROLLABLE duration takes the length that the ITINERARY chooses, and a plan chooses the shortest. A CONTINGENT duration takes its shortest value in the three answers, since a shorter one is never harder, and a ROBUST ITINERARY keeps to the limit with its longest value. Where nobody knows how long an OPTION takes, the worst case gives it no end, so it puts the PERSON over the limit, and the report asks how long it takes, with the longest that would work.
- **For each day.** As a limit on the times, it counts an OPTION on the day whose stretch holds its start, with all of its time, also where it runs past the end of the stretch ([decision 0047](0047-a-limit-for-each-day-names-its-stretch.md)). A plan chooses the day of an OPTION whose start it chooses, so that each PERSON keeps to the limit on each day.
- **A must or a like.** As any limit: a must keeps plans that break it out, and a like is kept or not, as the OPTIMIZER counts a like of a limit. "Less time at the museum is better" is a preference about the same amount, with what is fine and what is too much, as [decision 0032](0032-a-want-can-prefer-less-time.md) says.
- **One length.** A limit states a number of times or a length of time, never both: "at most two museums, and at most four hours of them" is two WANTs. A length above nothing: at most no time is a must-not.

## Consequences

- The format gains `duration` in `at_most`, in place of `times`.
- Both checkers add up the lengths where they counted the OPTIONs, on the whole TRIP and on each day, and the solver states the sum over who takes part.
- A longer CONTINGENT duration can now break a must, so a WARNING about an ITINERARY that is not ROBUST can name a limit on the time spent.
