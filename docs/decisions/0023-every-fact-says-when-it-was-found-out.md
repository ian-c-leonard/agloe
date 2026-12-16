# 0023. Every FACT says when it was found out, and where from

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A FILE records what is known about the world as FACTs: when the ferry leaves, what a room costs, how long a walk takes. What is known changes. The 3:55 pm ferry now leaves at 4:10 pm. A FILE could not say so: the format refused a second FACT about when the ferry starts, so an agent had to edit the first one, and nothing in the FILE kept what it had said, when it was found out or where it came from.

A FILE is a dated record ([0018](0018-a-later-statement-outranks-an-earlier-one.md)), and every DECISION says who made it and when ([0022](0022-every-decision-says-who-made-it-and-when.md)). A FACT should be dated in the same way, and it should say where it came from, so that a person can check it.

## Options considered

1. **Every FACT says when it was found out, and can say where from.** The source can say how well established a FACT is. The FILE keeps conflicting statements.
2. **Only a FACT that changes an earlier one is dated.** Then "later" means a time for some FACTs and a place in the list for others.
3. **Edit a FACT in place.** The FILE loses what it said before, and a report cannot say what changed.

What similar formats do: Wikidata gives each statement references, with the web address and the date it was retrieved, and keeps an older value beside a newer one instead of deleting it. CSL, the format of citation managers, records a web address with the date it was accessed. GEDCOM cites a source for each fact and keeps facts that disagree side by side. iCalendar replaces an event with a newer copy of it, stamped with its time.

## Decision

Option 1.

- **When it was found out.** Each FACT has `at`, the time at which it was found out, in the shape of any time in the FILE. An agent writes the time at which the FACT was read or heard, not the time at which the agent writes it down.
- **Where from.** A FACT can have `source`: a web address (`url`), a PERSON of the FILE (`person`), or words (`text`), such as "the timetable at the pier". A source can give more than one of these. A FACT without one says nothing of where it came from.
- **Evidence is explicit.** Give a source `evidence` of `confirmed`, `estimated` or `assumed` where known. A source still needs a web address, PERSON or words. Of statements about the same thing that nobody explicitly replaces, prefer a confirmation to an unmarked statement, that to an estimate and that to an assumption. This keeps a guess from silently displacing an established time. The report shows sources and flags dependencies to verify. A label expresses the author’s assessment. The COMPILER does no outside lookup.
- **At equal standing the later FACT holds.** Two FACTs are about the same thing where both state one thing of the same records: when one OPTION starts, how long one WAY takes, how much one OPTION SATISFIES one WANT, whether one PERSON has one CAPABILITY, which OPTIONs one COMPLETE set holds, the time now. `spec/rules.md` lists each. Of two such FACTs, the later is the one found out at the later time, and of two found out at one instant, the one that comes later in the FILE. A FILE is read as if a FACT that another outranks had never been stated, just as a DECISION that is undone. It stays in the FILE, and the format still checks it.
- **A report names each FACT that another outranks**, with the FACT that outranks it, after everything else. Nothing is settled silently.
- **When a FACT was found out never chooses the time zone of a report.** That zone is about the TRIP.

An OFFER and a BOOKING are about themselves: two OFFERs for one OPTION are two OFFERs, and neither outranks the other.

## Consequences

- An agent records a change in the world by adding a FACT, never by editing one. The ferry's new time is one more FACT, and the report says which FACT it outranks.
- Every FILE says when each of its FACTs was found out.
- No check turns on these times beyond which of two FACTs about the same thing holds. A FACT asks nothing more of an ITINERARY because of when it was found out.
