# 0038. Each time is shown on its own clocks

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that a report shows each time on the clocks of the place where it happens, as long as no time can be read two ways. How a report names the zone of a time was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to read. He can still overrule it.

## Context

A FILE writes each time with its time zone: a flight leaves Chicago at 5 pm Chicago time and lands in Denver at 6:30 pm Denver time. A report in words showed every time on the clocks of one zone, the zone of the first time that a FACT states. So the flight landed at 7:30 pm, a time that nobody in Denver sees on a clock, and a traveler who reads the report and the airline's page sees two times for one landing.

## Options considered

1. **One zone for the report.** Every time on the clocks of one zone, named once. It cannot be misread, but it shows times that nobody sees where they happen.
2. **Each time on its own clocks, with its zone named.** A time is shown on the clocks of the record that states it, and a step of the plan on those of the FACTs about its start and its end. Where the times are on the clocks of more than one zone, each names its zone.
3. **Each time on its own clocks, with its offset only.** "6:30 pm (UTC-6)" says which moment it is, but not which clocks: Denver and Mexico City share an offset for half the year.

What similar formats do: airline itineraries and calendar apps show a departure on the clocks of where it leaves and an arrival on those of where it lands, with the zone or city beside each. iCalendar stores each time with its own zone, `DTSTART;TZID=America/Chicago` and `DTEND;TZID=America/Denver`.

## Decision

Option 2.

- **Which clocks.** A FACT or a DECISION has the clocks of the first time it states. A step of an OPTION starts on those of the FACT about its start and ends on those of the FACT about its end. A WAY, a wait, or an OPTION whose FACTs state no time happens where its PERSONs are: on the clocks on which their step before it ends, or where there is none, on those on which their next step starts. A start that a plan of the OPTIMIZER sets for such an OPTION is listed on the clocks of the preference about the time of day by which the plan sets it: a hike set nearest 7 am in Kyoto is listed at 7:00 am (Asia/Tokyo), not on the clocks of a TRIP that starts in Seattle.
- **Naming the zone.** Where every time that a report shows is on one zone's clocks, the report names the zone once, in the heading of each day and after the times it lists, as before. Where they are on the clocks of more than one, each time names its zone: 5:00 pm (America/Chicago). A day of the plan gets a heading for each zone in which its steps start, and a step that ends on other clocks names them after its end: 5:00 pm to 6:30 pm (America/Denver).
- **Offsets.** A time gives its offset where the times shown on its own clocks have more than one, and the offset follows the zone: 6:30 pm (America/Denver, UTC-6).
- **Times of saying.** When a FACT was found out, or a DECISION or a WANT was made, is shown on the clocks of the TRIP, as before.
- **JSON.** The report as JSON writes each time on the clocks of the TRIP. Each time there carries its offset and its zone, so it cannot be misread.

## Consequences

- A FILE can state each time on the clocks where it happens, and its report shows it so.
- A report of a FILE whose times are all on the clocks of one zone reads as before.
- The view draws each day on the clocks of the TRIP, where its marks fall in time. Its words are the report's: where the report names the zone of each time, a step or a record on other clocks names them on the page too.
