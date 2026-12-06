# 0022. Every DECISION says who made it and when

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A FILE is a record of what each PERSON said. A later statement of a PERSON outranks their own earlier one ([0018](0018-a-later-statement-outranks-an-earlier-one.md)), so "later" has to mean something. Only one kind of DECISION, going ahead without what another PERSON has not said, named who made it and when. A LOCK, a cap, the start and the end of the TRIP, a ranking, a choice and an undoing said neither, and "later" could only mean later in the FILE's list.

Example: the FILE says "LOCK: the 9:15 ferry, for Alex and Sam." It cannot say that Alex decided it on 2 December. If Sam later says "no ferry for me", only the place of each record in the FILE tells which came first.

## Options considered

1. **Every DECISION says who made it and when, both required.** "Later" means made at a later time, and the FILE's order settles two made at one instant.
2. **Who and when where a writer knows them.** Optional fields leave "later" to the FILE's order wherever they are missing, so two rules hold side by side.
3. **The FILE's order alone.** An agent that writes down a statement late, or a tool that merges two FILEs, changes what is later.

What similar formats do: ledgers such as hledger and beancount require a date on every entry and never edit an old one; iCalendar requires a time stamp on every event; git records an author and a date on every commit.

## Decision

Option 1. Each DECISION has `by`, a PERSON of the FILE, and `at`, a time, in the shape that going ahead already used.

- **Later is a later time.** Of two DECISIONs, the later is the one made at the later time, and of two made at one instant, the one that comes later in the FILE. The OPTIMIZER goes through a PERSON's rankings and choices in that order, and a DECISION to go ahead without a PERSON's input lasts until a ranking or a choice of theirs is made after it.
- **The PERSON whose WANTs a ranking or a choice weighs is named apart.** Whoever made it can be another PERSON: a parent ranks for a child.
- **When a DECISION is made never chooses the time zone of a report.** That zone is about the TRIP.
- **The view asks who is deciding.** Turned to "Editing", the page offers the PERSONs of the FILE, and sends nothing until one is chosen. The view writes the time of its own clock, on the clocks of the time zone that the FILE's reports use.

## Consequences

- Every FILE says who made each of its DECISIONs and when. An agent writes the time at which the PERSON said it, not the time at which the agent writes it down.
- No check turns on these times beyond the order of rankings, choices and going ahead: a DECISION asks nothing of an ITINERARY because of when it was made.
- Versions of the whole FILE stay outside it, in saved copies or version control: what a PERSON said and when is content, and the FILE keeps no version number of its own.
