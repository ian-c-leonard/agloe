# 0040. A preference can be about when an OPTION is over

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions, and that the time of day is such an amount ([decision 0027](0027-a-want-can-be-about-the-time-of-day.md)). That a preference about when an OPTION is over follows from it, how a FILE writes it, how a plan delivers it and the times a plan is set at were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler flying home at 10 pm says: "I'd like to be at the airport by 7, 7:30 at the latest." A FILE can hold the second half as a must about when the ride to the airport is over. It cannot hold the first half. A preference about the time of day ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)) reads when an OPTION starts, and the ride's start says nothing about when it is over where traffic decides how long it takes.

Without it, a plan has no reason to time the ride: it can leave at 8:40 am for a 10 pm flight, and every plan comes out the same.

## Options considered

1. **A preference about when an OPTION is over, in the shape of one about when it starts:** `less` with `ends`, a time zone, and the times that are fine and too late. Each OPTION that it counts delivers by when it is over, and the plan delivers the worst of them.
2. **A preference about the start, worked out by the agent from how long the OPTION takes:** "at the airport by 7" as "leave by 6:20". The FILE would no longer say what the PERSON said, and where the length is CONTINGENT, nothing says which length the agent used.

What similar formats do: calendar and booking tools state a deadline as a time on a clock, and a journey planner asks for an arrival time, "arrive by 7:00 pm", beside a departure time.

## Decision

Option 1.

```json
{
  "id": "airport-early",
  "name": "at the airport early",
  "itinerary": {"less": {"of": "to-the-airport", "ends": {"time_zone": "Asia/Tokyo", "fine": "19:00", "too_much": "19:30"}}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **The times.** `fine` and `too_much`, too late, are times of day on one day, `fine` the earlier, as for a preference about when an OPTION starts. Where the PERSON has said only that earlier is better, it names neither.
- **How a time is read.** As a must about when an OPTION is over reads its time: what is too late is the first time, at or after the OPTION's start, at which the clocks show it, and what is fine is that time on the same date. Read on the date on which the OPTION ends, a ride from 10 pm until 12:30 am would be over early on the next date, and a longer OPTION could then do better than a shorter one. Read on the date on which it starts, "home by 1 am, 2 am at the latest" could never be kept by a night out that starts before midnight. Reading it as the must does keeps the two the same, and keeps the one weakness that the must has: an OPTION that starts after what is too late is over long before that time comes again.
- **What it delivers.** 10 where the OPTION is over by what is fine, nothing where it runs past what is too late, and in between the share of the way, as for every preference about an amount. An OPTION that takes a day or more, or that nobody knows the length of, delivers nothing.
- **The length it counts.** What the plan is sure of, as a WANT for less time counts it: a CONTROLLABLE duration takes the length that the plan chooses, its shortest value unless a WANT that is a must has the plan take it longer, and a CONTINGENT one its longest, which the world may choose.
- **The times a plan is set at.** Where the planners choose when the OPTION starts, the plans set it from the time that somebody named, as for one about when it starts: the start from which the OPTION is over at the time that is fine, on each date on which it can be over. The ride to the airport, 40 minutes at the longest, starts at 6:20 pm. With no times named, the earliest start.
- **Later too.** A preference that the OPTION is over later reads its times in the same way, and where the planners choose how long the OPTION takes, the plans set when it is over: [decision 0046](0046-a-preference-can-be-that-an-option-is-over-later.md).

## Consequences

- The format gains `ends` in `less`, beside `times`, `duration`, `starts` and `money`.
- A report words it as "OPTIONs that SATISFY a ride to the airport over earlier", with its times.
- Of two plans that come out the same, a preference about when an OPTION is over that names no times puts first the plan whose worst end is earlier, counted from midnight on the date of the OPTION's start.
