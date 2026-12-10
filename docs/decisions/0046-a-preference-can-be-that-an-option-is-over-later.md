# 0046. A preference can be that an OPTION is over later

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions, the time of day among them ([decision 0027](0027-a-want-can-be-about-the-time-of-day.md)), and that a plan sets an amount that the planners choose freely at the amounts that PERSONs named and at amounts in between, so that the PERSONs choose between real plans ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)). How a FILE writes it, how it reads its times and how the times are found were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "I'd like a late day at the beach. Over at 6:30 is fine, over at 5 is too early." A FILE can say "the ride over by 7 pm is fine, 7:30 pm too late" ([decision 0040](0040-a-preference-can-be-about-when-an-option-is-over.md)) and "not over before 5 pm", a must ([decision 0043](0043-a-want-can-ask-that-an-option-is-not-over-before-a-time.md)). It cannot say that over later is better.

Where the planners choose how long the day takes, a plan meets such a preference by making it longer, and a longer day can push something else out or later. So a plan has to choose when the day is over for the sake of a WANT, and which time is the PERSONs' to say, as which start is.

## Options considered

1. **`ends` in `more`, beside `starts`, read as a WANT about when an OPTION is over reads its time, and a plan set at times at which each OPTION is over,** as a plan is set at starts. For each such WANT and each OPTION that it counts, in the FILE's order, the plans are set at the least length that works, at the time nearest to what is fine that works, or the latest that works where it names none, and at the midpoint. A plan set at a time asks for it as the must "not over before" that time asks it, of that OPTION alone, so it takes the least length that reaches it.
2. **The same, with what is fine read from the start,** the first time at or after the start at which the clocks show it, and what is too early on that date. A dinner from 8:15 pm, where 8 pm is too early and 9 pm fine, would count as over late enough in part, where the must "not over before 8 pm" says it is over too early. A preference and a must about the same time would read it two ways.
3. **A plan set at times of day for each PERSON,** one time for all the OPTIONs that the WANT counts for them, as a plan set at an amount of more time sets one total. The must "not over before" reads its time from each OPTION's start, so a time between what is too early and the start of one OPTION would ask that OPTION to run until the next day: a plan that works at a later time could fail at an earlier one, and the nearest time could not be found by halving.

What similar tools do: booking tools offer a late checkout as a time, "until 1 pm", with an earlier time that is standard, and calendars state an end time and no preference about it. Decision analysis builds the value of an amount from a worst and a best level, with a straight line between, as every preference about an amount in a FILE does.

## Decision

Option 1.

```json
{
  "id": "late-beach",
  "name": "a late day at the beach",
  "itinerary": {"more": {"of": "beach", "ends": {"time_zone": "America/Chicago", "fine": "18:30", "too_little": "17:00"}}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **The format.** `more` takes `ends`, with a time zone and `fine` and `too_little`, too early, times of day on one day, `fine` the later. "Over later is better", with neither, names only the time zone.
- **How a time is read.** As a WANT about when an OPTION is over reads its time, and as a preference that it is over earlier reads its own: what is too early is the first time, at or after the OPTION's start, at which the clocks show it, and what is fine is that time on the same date. So an OPTION delivers something exactly where it keeps the must "not over before" what is too early, and it keeps the one weakness that the must has: an OPTION that starts after what is too early is over long before that time comes again.
- **What it delivers.** 10 where the OPTION is over at what is fine or later, nothing where it is over at what is too early or earlier, and in between the share of the way, as for every preference about an amount. An OPTION that takes a day or more, or that nobody knows the length of, delivers nothing. The plan delivers the worst of the OPTIONs that it counts, and it counts each that might SATISFY the WANT that it names, as every preference about the time of day does.
- **The length it counts.** What the plan is sure of, as a WANT for more time counts it: a CONTROLLABLE duration takes the length that the plan sets, and a CONTINGENT one its shortest, which the world may choose.
- **The times a plan is set at.** Where the planners choose when such an OPTION starts, the plans set its start first, as for a preference that it is over earlier: the start from which it is over at what is fine, at the length that the plan is sure of. Where they choose how long it takes, the plans are then set at times at which it is over, from the start that the ITINERARY shown for the plan gives it: the least length that works, the time nearest to what is fine that works, read from that start, or the latest that works where it names no times, and the midpoint of the two, to the minute below. A plan set at a time asks that the OPTION is not over before it, as the must "not over before" a time on a date asks it, of that OPTION alone, so it takes the least length that reaches it. Each OPTION is set by itself, one after another in the FILE's order, and several WANTs one after another in the FILE's order of WANTs. Each set of lengths is a plan of its own, ranked as any plan is.
- **The solver.** Its model of a plan does not hold these lengths, so it hands the ranking of such a TRIP to the OPTIMIZER that tries every plan, as for a WANT for more time.

## Consequences

- The format gains `ends` as an amount that `more` names.
- The report says that the plan sets a length "for a WANT that it is over later", and the view says who would rather an OPTION were over later.
- Of two plans that come out the same, one that names no times puts first the plan whose worst end is later.
- A TRIP with such a WANT, where the planners choose how long an OPTION that it counts takes, is ranked only where it is small enough for the OPTIMIZER that tries every plan.
