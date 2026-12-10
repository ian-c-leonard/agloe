# 0047. A limit for each day names its stretch

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decided by:** Claude, under Ian Leonard's rule that a detail is settled by what a person needs to be able to say in a FILE, and that Agloe assumes nothing that is not said. Ian takes no stance on what counts as a day, so Agloe takes none either: each limit for each day says what its day is. He can still overrule it.

## Context

"At most one restaurant dinner a day" and "no more than two hours in museums a day" are limits for each day. A FILE wrote them with a time zone, and a day was a date on its clocks, from midnight until midnight. That is a day that the FILE did not say. A traveler out late counts a supper at 12:30 am with the evening before it, and "eight hours in bed each night" is about a night, not a date. A WANT for each day already names its stretch: a bed each night from 3 pm until 6 am ([decision 0012](0012-a-want-can-count-each-day.md)).

## Options considered

1. **The limit names its stretch, as a WANT for each day does,** with the same record: from one time on the clock until another, a time zone, and a first and a last day where it names them. An OPTION counts on the day whose stretch holds its start.
2. **Midnight until midnight where the limit names no stretch.** The FILE then holds a day that nobody said, and the report cannot tell a traveler who meant midnight from one whom nobody asked.
3. **One day for the whole TRIP.** Two limits can mean two days: the nights for sleep, and days of driving from 5 am.

What similar rules do: the rules that cap how long a lorry driver drives a day, such as the European Union's, count a day from the end of one daily rest to the start of the next, not from midnight.

## Decision

Option 1.

```json
{"itinerary": {"at_most": {"times": 1, "of": "dinner", "each_day": {"from": "05:00", "until": "05:00", "time_zone": "America/Chicago"}}}}
```

- **Its days.** Every date has a day of the limit, within the TRIP or not: the stretch that starts on that date, from the first day and up to the last where the limit names them. A WANT for each day counts only the days that lie wholly within the TRIP, because it asks for something on each of them. A limit asks for less of what is done, so an OPTION at either end of the TRIP counts too.
- **Where an OPTION counts.** On the day whose stretch holds its start, and a limit on the time spent counts all of its time there, also where it runs past the end of the stretch. A plan says when each OPTION starts, so each has one day or none.
- **Between two stretches.** An OPTION that starts between two stretches counts on no day: with the evenings from 5 pm until 11 pm, a lunch counts on none. A stretch from a time until the same time is a whole day, and leaves nothing between.
- **No day of its own.** Agloe gives a limit no stretch that it does not name. The agent writes the one that the traveler means, and asks where it is not plain.

## Consequences

- The format replaces `per` and `time_zone` in `at_most` with `each_day`, the record that a WANT for each day has.
- Both checkers count an OPTION on the day whose stretch holds its start, and the rule for start times cuts time where each stretch starts and ends too, so a plan can move an OPTION to another day or between two stretches.
- The report and the view name the stretch of each limit for each day.
- The skill tells agents to write the stretch that the traveler means.
