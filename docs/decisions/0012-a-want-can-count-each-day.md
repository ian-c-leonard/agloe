# 0012. A WANT can count each day

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Ian Leonard

## Context

Every traveling PERSON starts with a few WANTs for basic needs ([foundation C8](../../spec/foundation.md)): a bed each night, meals each day, getting home. A bed each night is a preference ranked highest, and a night without one counts heavily against the SCORE. Such a WANT repeats: it asks something of every day of the TRIP, not once.

Kai flies from Seattle to Tokyo, spends a week in Tokyo, a night in Hakone and five nights in Kyoto, and flies home. The file has a record for each night at each inn, because a PERSON is in one place at a time: one record for a whole week at the inn would leave Kai nowhere else. Until Kyoto has a bed, the COMPILER says the TRIP works, and nothing tells Kai or the agent that five nights have no bed.

A trip across time zones far apart needs more. Kai goes on from Tokyo to Honolulu: a check-in at 3 pm in Honolulu is 10 am the next day in Tokyo, outside a stretch from 3 pm until 6 am on Tokyo's clocks. A bed each night by Tokyo's clocks counts no night in Honolulu.

One WANT for each night does not work. Any OPTION might SATISFY any night's WANT, so the smallest sets of FACTs multiply: seven OPTIONs and three nights with no bed give 343 sets, such as "the tea ceremony SATISFIES a bed on the 7th".

## Options considered

Where the stretch of a day is defined:

1. **In the WANT.** The WANT names its stretch and its time zone: a bed, from 3 pm until 6 am, Tokyo time. A WANT that has to count the same days says the same.
2. **Once for the TRIP.** The TRIP defines "night" once, and each WANT names it.

Whether a bed each night can be a must:

1. **A like only.** The OPTIMIZER counts it. The COMPILER does not read it, so a TRIP with no bed in Kyoto still works, and the SCORE and the OPTIMIZER's report show what is missing.
2. **A must too.** The COMPILER then says "not yet" until every night has a bed. An overnight flight, a late arrival or a change of time zone then breaks the TRIP, unless the file says that the plane is a bed.

On which day an OPTION counts:

1. **The day on which it starts.** The stretch says when the OPTION starts: a bed from 3 pm until 6 am. A limit for each day already counts this way. A ranked plan says who takes part in what, and not when, so an OPTION counts on a day only where every start that it can take lies in that day's stretch. Kai's night at the inn on 2 April can start from 3 pm until 11:30 pm, so it counts on 2 April.
2. **The hours it covers.** The stretch says when the PERSON is in the OPTION: in a bed from midnight until 6 am. The same night counts only where every start that it can take, with its shortest length, covers those hours. Kai can check in at 3 pm and leave after 8 hours at 11 pm, so that night counts on no day.

What a plan delivers of the WANT:

1. **The mean over the days.** On each day, the highest DEGREE OF SATISFACTION of an OPTION that counts on that day, and nothing on a day with none. Twelve nights of fourteen with a bed at 10 deliver 60/7, a little under 9 out of 10.
2. **All or nothing.** 10 only where every day has one. One night without a bed counts as much as fourteen.

## Decision

The stretch is in the WANT (option 1): Ian does not want "night" in the vocabulary, and a WANT says what its holder means. A WANT for each day is a like, a dislike or at 0 for each holder (option 1): Ian sees a bed each night as a very strong want, not a must. An OPTION counts on the day on which it starts (option 1): the agent sets the stretch, so a PERSON can say what they mean, and a stay that the file writes with a check-in window counts. A plan delivers the mean over the days (option 1): each day without counts the same, and the SCORE says how many there are. A WANT for each day can name its first and its last day, as dates on its own clocks: Kai's agent writes a bed each night in Japan from 2 to 9 April by Tokyo's clocks, and another from 10 to 13 April by Honolulu's. As in iCalendar, where a repeating event has a first date and a last one, each stretch of the trip is one WANT with its own dates.

## Consequences

- A WANT that an OPTION can deliver can name a stretch of each day and a time zone. Its days are the dates whose stretch lies wholly within the TRIP, so a FILE with such a WANT says when the TRIP starts and when it ends. Where it names its first or its last day, its days are only those from the first and up to the last.
- The COMPILER does not read a WANT for each day. The OPTIMIZER counts it, and so does the solver's ranking.
- A choice between two plans can record what a plan delivered of such a WANT as a fraction.
- A must for each day, a stretch that one OPTION covers by its hours, and a bed shared over a whole stay can each come later, by a decision of their own.
