# 0033. A WANT can prefer a time of day

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard, for how a plan treats an amount that it sets freely: it is set at the amounts that PERSONs named and at amounts in between, each plan is scored for each PERSON by their own two amounts, a plan at least as good for everybody comes first, and where plans trade off, the PERSONs choose between real plans. Agloe offers the middle and never decides it. How a FILE writes the WANT, and which amounts in between a plan is set at, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Alex and Sam have dinner at a steakhouse that takes a table from 5 pm to 9 pm. Alex says: "Dinner at 7:30 is fine, 6 is too early." Sam says: "Dinner at 6 is fine, 7:30 is too late." [Decision 0027](0027-a-want-can-be-about-the-time-of-day.md) lets a FILE say a must about the time of day: "dinner not before 7 pm". It cannot say what Alex and Sam said: a preference, with what is fine and what is too much, that a plan trades off against other WANTs.

The time at which dinner starts is an amount that the plan sets: the steakhouse lets it start at any time from 5 pm. A count or a price is what a plan's OPTIONs add up to. A start time is chosen with no OPTION more or less, so two plans with the same PERSONs in the same OPTIONs can differ by it alone. Where Alex's and Sam's preferences pull apart, a plan could choose the time that scores best by the numbers, 6:45. That would decide between Alex and Sam with a number neither of them gave.

## Options considered

1. **Plans set at the times that PERSONs named, and at times in between.** The plan with dinner at 7:30 and the plan with it at 6 are two plans, and so is the one at 6:45. Each is scored for each PERSON, and ranked as any plans are: where one is at least as good for everybody, it comes first, and where they trade off, the report asks each PERSON which of two real plans they would rather have.
2. **The time that scores best by the numbers.** The OPTIMIZER searches every start for the one with the best total. It decides the middle for the PERSONs, and the search is over every second of a window.
3. **Only the times that PERSONs named.** Dinner at 6 or at 7:30, never at 6:45. A plan in between, which might suit both, is never shown.

What similar methods do: decision analysis elicits a value function from a worst and a best level that the person names, with a straight line between them (SMARTS, Edwards and Barron 1994), as for every amount of [decision 0017](0017-a-want-can-be-about-an-amount.md). Group scheduling tools such as Doodle offer a few concrete times and let the people choose, rather than computing a compromise.

## Decision

Option 1.

```json
{
  "id": "late-dinner",
  "name": "a late dinner",
  "itinerary": {"more": {"of": "dinner", "starts": {"time_zone": "America/Chicago", "fine": "19:30", "too_little": "18:00"}}},
  "holders": [{"person": "alex", "degree": "like", "by": "alex", "at": "2027-04-29T09:00:00-05:00[America/Chicago]"}],
  "by": "alex",
  "at": "2027-04-29T09:00:00-05:00[America/Chicago]"
}
```

- **The format.** The time of day at which an OPTION starts is one more amount of the family of 0017, named `starts`, as a must about it is. `more` says that later is better, with what is `fine` and what is `too_little`, too early. `less` says that earlier is better, with what is `fine` and what is `too_much`, too late. Each is a time of day on the clocks of `time_zone`, from 00:00 to 23:59, and both lie on one day: a preference that runs past midnight is not built. "Later is better", with neither time, states only `time_zone`.
- **What it counts.** For each holder, each OPTION that they take part in and that might SATISFY the WANT `of`, as a WANT for fewer of them counts it. Each starts at a time of day on the date on which it starts. The plan delivers the worst of them: "dinner at 7:30 is fine" asks it of each dinner. Where the holder takes part in none, the WANT asks nothing, and the plan delivers 10. Where nobody knows when one of them starts, it delivers nothing.
- **What it delivers.** 10 at what is fine or later, nothing at what is too early or earlier, and in between the share of the way, for `more`; the other way round for `less`. Dinner at 6:45 delivers 5 to Alex and 5 to Sam.
- **The times a plan is set at.** Where the planners choose when an OPTION starts, and a PERSON in it likes a preference about the time of day that counts it, each plan sets its start. It is set at a time that works and that is closest to a time that somebody named: the time that each such preference states as fine, on each date on which the OPTION can start, of the starts on that date, and, for a preference with no times, the latest or earliest start that its window or the TRIP allows. A time named for a date on which the OPTION cannot start sets nothing: "7 am" on the evening of arrival does not set a hike at dawn the next day, which nobody named. Then each plan is also set at the time that works closest to the midpoint of each two neighbouring times found on one date, to the minute below. Both equally close times are tried. When several starts interact, try them in id order and reverse id order. Keep each distinct schedule once. The report states the limits of this search. So the steakhouse plans start dinner at 6, 6:45 and 7:30, and where a show until 6:30 pm is LOCKed, the plan that Sam would like best starts dinner at 6:30.
- **How they are ranked.** Each such plan is a plan of its own, ranked as any plans are. A plan that holds something needless is not ranked, so a time that is no better for anybody than another, and worse for somebody, is not ranked. A plan with somebody taken out keeps its starts, so nobody comes along to something only to move the times in between. Where Alex and Sam have ranked nothing, dinner at 6:45 comes first, though not for sure, since it can fall least far behind. Where Alex ranks the late dinner above dinner and Sam ranks dinner above the early dinner, dinner at 7:30 comes first for sure.
- **Which questions settle it.** A question asks one PERSON which of two plans they would rather have. It settles something only where the PERSON's SCORE for one can be above the other's under some weights and below it under others. Dinner at 6:45 against dinner at 6 is not such a pair for anybody: the later is no worse for Alex, whatever the weights, and the earlier no worse for Sam. So the report asks neither, and says that how each weighs their WANTs against each other settles it. This holds for any rival, not only one set at a time.
- **A choice never moves the line.** A choice between two plans weighs a PERSON's WANTs: it never moves what they named as fine and too early. Where Alex, who finds 7:30 fine, chooses dinner at 6:45 over dinner at 7:30 with nothing else different, no set of weights that agrees with Alex lets the late dinner weigh anything. The report says that this is open, and that Alex should be asked again what time is fine. The same holds for every WANT: where a PERSON's choices leave a WANT they hold weighing nothing, the report says so, and asks for its amounts again, or whether it still holds where it names none.
- **Without times.** "Later is better" weighs nothing, as any preference about an amount without amounts. It breaks ties: of two plans that come out the same, the one whose worst start it counts is later comes first, a known time before one that nobody knows.
- **What the plan relies on.** The report on the plan shown first gives the start that the plan sets. A plan set at a start is one of the TRIP's plans, so the report states the window of the OPTION, not the start.
- **The solver.** The starts that a plan sets depend on who is in it, so the solver learns them as it goes, as it learns which choices of who takes part where work. Until it has learned them for a choice, it lets each such OPTION start at a time that somebody named, which is one of the starts the rules set wherever the plan works at it, or at any start at all, scored as well as that start could score. Where the best plan it finds needs a start that nobody named, it works out the starts of that choice of who takes part where, as the rules set them, and looks again. So every plan it ranks is set at starts the rules set, and it ranks them as the OPTIMIZER that tries every plan does. A test drive's trip with 67 OPTIONs and a preference for an early hike, which has far too many choices of who takes part where to try one by one, is ranked in about 20 seconds, with the starts of one choice worked out. It learns the lengths that a plan sets in the same way: [decision 0045](0045-a-want-can-prefer-more-time.md).

## Consequences

- The format gains `starts` as an amount that `less` and `more` name, with `time_zone`, `fine` and `too_little` or `too_much`.
- A plan of the OPTIMIZER states the start that it sets for each such OPTION, and the report lists it beside the OPTION.
- The report asks a PERSON to choose between two plans only where the choice can go either way for them, and says so where no such question settles a close call.
- The report says that a WANT is open where a PERSON's choices leave it weighing nothing.
- The straight line between a PERSON's two times is the first pass at how much a time delivers. It is one function, so a different shape is one change.
- The same way of setting a plan serves every amount that a plan sets freely, such as the length of an OPTION whose length the planners choose ("more time at the onsen", [decision 0045](0045-a-want-can-prefer-more-time.md), and "a late day at the beach", [decision 0046](0046-a-preference-can-be-that-an-option-is-over-later.md)) and the time getting around.
- A preference about when an OPTION is over, and one that runs past midnight, come later.
