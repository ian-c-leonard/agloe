# 0024. Every WANT says who stated it and when, and so does each holder

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A FILE is a dated record of what each PERSON said ([0018](0018-a-later-statement-outranks-an-earlier-one.md)). Every DECISION says who made it and when ([0022](0022-every-decision-says-who-made-it-and-when.md)), and every FACT says when it was found out ([0023](0023-every-fact-says-when-it-was-found-out.md)). A WANT said neither who stated it nor when, and neither did the DEGREE OF WANT of each of its holders.

People change their minds about what they want. Sam said the boat tour was a must, and now only likes it. A FILE could not say so: a WANT named each PERSON at most once, so an agent had to edit Sam's entry, and nothing in the FILE kept what Sam had said or when.

## Options considered

1. **The WANT says who stated it and when, and so does each holder's entry.** A WANT can name one PERSON more than once, and the entry stated later holds.
2. **A change of DEGREE OF WANT is a DECISION.** A DEGREE OF WANT is what a PERSON wants, not a choice about the TRIP, and a reader would find it in two places.
3. **Edit the entry in place.** The FILE loses what the PERSON said before, and a report cannot say what changed.

What similar formats do: in iCalendar each attendee answers an invitation with a reply that carries its own time stamp, and the organizer keeps the latest reply of each attendee. Wikidata keeps an older value beside a newer one and marks which one holds. Ledgers such as hledger date every entry and never edit an old one.

## Decision

Option 1.

- **The WANT.** Each WANT has `by`, a PERSON of the FILE, and `at`, a time: who stated what the WANT is about, and when.
- **Each holder's entry.** Each entry of `holders` has `by` and `at` too: who stated that PERSON's DEGREE OF WANT, and when. Whoever stated it can be another PERSON: a parent says what a child wants.
- **A later entry outranks an earlier one.** A WANT can name a PERSON in more than one entry. Of a PERSON's entries, the one stated later holds, and of two stated at one instant, the one later in the list. The FILE is read with that entry alone, as if the others had never been stated. They stay in the FILE, and the format still checks them.
- **A ranking or a choice weighs the WANTs as they were when it was made.** It names only WANTs that the PERSON held, at the time it was made, as a must, a must-not, a like or a dislike. A later entry never makes it wrong. The OPTIMIZER weighs a PERSON's WANTs at the DEGREEs OF WANT that hold, and a WANT the PERSON now holds at 0 weighs nothing.
- **The report names each entry that a later one outranks**, with the entry that holds and who stated each, after everything else but the FACTs that another outranks and the undone DECISIONs. Nothing is settled silently.
- **When a WANT or an entry was stated never chooses the time zone of a report.** That zone is about the TRIP.

A change in what a WANT is about, such as "a museum" becoming "an art museum", is a new WANT. How it names the WANT it replaces is a decision of its own.

## Consequences

- An agent records a change of mind by adding an entry, never by editing one. Sam's "now I only like it" is one more entry, and the report says which entry it outranks.
- Every FILE says who stated each WANT, and each holder's DEGREE OF WANT, and when. An agent writes the time at which the PERSON said it, not the time at which the agent writes it down.
- No check turns on these times beyond which entry holds and which WANTs a ranking or a choice can name.
