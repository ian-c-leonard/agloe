# 0041. A window can repeat

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that anything that repeats can be written once, as a timetable says it ("every 30 minutes from 6:30 am to 10:30 pm"), as a shortcut that means exactly what writing each one out means, and that a report says it the same short way. How a FILE writes it was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A train to the airport leaves every 30 minutes from 6:30 am to 10:30 pm. A FILE says when an OPTION can start with a fixed start, a start at any time, or windows. So an agent writes the train as 33 windows, each from a departure to the same departure, and the report lists all 33. A museum that opens from 9 am to 5 pm every day of a two-week trip is 14 windows. Each is long to write, easy to get wrong, and long to read, and none of it says what the timetable says: every 30 minutes.

## Options considered

1. **A window can repeat.** It states how often, and until when. It stands for exactly the windows written out: itself, and copies of it with every time moved by that length once more each time.
2. **A FACT of its own for departures,** with a first and a last departure and how often. It covers the train and not the museum's opening hours, which repeat as windows do.
3. **A rule of recurrence,** as iCalendar writes one, with days of the week, months and exceptions. It can say "weekdays only" in one record. It is a language of its own to check, and a timetable that differs on weekends is two windows that repeat in any case.

What similar formats do: GTFS, which transit agencies publish timetables in, writes a trip that runs every so often as `frequencies.txt`: a start time, an end time and a headway in seconds, with `exact_times` set where the departures are at exactly those times. iCalendar (RFC 5545) writes a repeating event as a rule: a first start, `FREQ` and `INTERVAL`, and `UNTIL` or `COUNT`, and each instance is the first start moved by the interval so many times, on the local clock, so that "every day at 9 am" stays at 9 am when the clocks change.

## Decision

Option 1.

```json
{
  "id": "airport-train-times",
  "option": "airport-train",
  "starts_within": [
    {
      "earliest_start": "2027-04-02T06:30:00+09:00[Asia/Tokyo]",
      "latest_start": "2027-04-02T06:30:00+09:00[Asia/Tokyo]",
      "repeats": {"every": "PT30M", "until": "2027-04-02T22:30:00+09:00[Asia/Tokyo]"}
    }
  ],
  "at": "2027-03-01T09:00:00+09:00[Asia/Tokyo]"
}
```

- **Exactly the windows written out.** A window that repeats stands for itself and its copies, in the order of time, at its own place among the FACT's windows. Copy k has each of its times moved by k times `every`. The copies go on for as long as a copy's earliest start is no later than `until`. Nothing reads a window that repeats in any other way, so both checkers, the OPTIMIZER and every rule see the windows written out.
- **Days on the clock.** `every` is a length of time that can count days, as a time stated from another moment does: "P1D" moves a time by a day on its own clock, and its time of day stays, as iCalendar keeps it. Where the clocks skip that time, it is read with the offset that they had just before the skip, and where they show it twice, it is the first. Hours, minutes and seconds are exact.
- **What it states.** A window that repeats states its earliest start, since that is what `until` bounds. Each of its times is a time that the FACT states, not a length of time from another moment: a timetable states its departures. `every` is above no time, and `until` is no earlier than the earliest start.
- **At most 10,000 windows.** A train every 5 minutes, all day, for a month, is under 9,000. A FILE that needs more writes more than one window that repeats.
- **The report says it once.** "Airport train happens inside one of 33 windows: it starts at 6:30 am on Friday 2 April 2027, and again every 30 min, the last time at 10:30 pm on Friday 2 April 2027." A window whose earliest and latest start are one time starts at that time, whether it repeats or not. The view says the same.

## Consequences

- The format gains `repeats` on a window, with `every` and `until`.
- A departure every so often, opening hours each day and any other window that repeats is written once.
- A day of the week, or a rule with exceptions, is written as more than one window that repeats, such as one for each week.
