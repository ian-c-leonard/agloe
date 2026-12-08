# 0037. A limit can be from below

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions: at most and at least as a must, less and more is better as a preference. How a FILE writes a limit from below, and how OPTIONs outside the FILE count toward one, were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler can say "at most two museums", and a FILE holds it as a limit. "At least two museums" cannot be said. A must on the WANT for a museum asks for one, and a WANT that counts only weighs more of them: neither keeps a plan with one museum out.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a WANT can be about an amount, and that a must about an amount states the limit. Ian then said that any such statement should be possible in both directions.

## Options considered

1. **A limit from below.** A WANT states at least so many OPTIONs that SATISFY another WANT, beside the limit that states at most so many.
2. **A count on the must.** The WANT for a museum says how many it asks for. Then one WANT for a museum would mean one for some PERSONs and two for others, and a must would mean something different from WANT to WANT.
3. **One limit with both ends.** "Two to three museums" in one WANT. It says nothing that two WANTs cannot, and each end could not be a must for different PERSONs.

What similar formats do: constraint languages and schedulers state a lower bound beside an upper one, each a constraint of its own: `at_least` beside `at_most` in a cardinality constraint, minimum beside maximum in a schema.

## Decision

Option 1.

```json
{
  "id": "two-museums",
  "name": "at least two museum visits",
  "itinerary": {"at_least": {"times": 2, "of": "museum"}},
  "holders": [{"person": "sam", "degree": 10, "by": "sam", "at": "2027-05-07T09:01:00-05:00[America/Chicago]"}],
  "by": "sam",
  "at": "2027-05-07T09:01:00-05:00[America/Chicago]"
}
```

- **What it counts.** For each holder, the OPTIONs they take part in that SATISFY the WANT it names, as a must counts them: each once, whatever its DEGREE OF SATISFACTION, and only where it does SATISFY the WANT. Where nobody knows whether one does, it does not count in the worst case. At least one asks what a must on that WANT asks.
- **OPTIONs outside the FILE.** Where the WANT's set is not COMPLETE, the best case has as many other OPTIONs as the PERSON lacks, as it has one for a must. They put the PERSON over no limit, so they do not help where a limit on the times of that WANT for the whole TRIP allows fewer. A report names them as the one condition it names for a must, "another OPTION that SATISFIES a museum visit is found for Sam", and says that as many are found as the PERSON lacks.
- **A must or a like.** As any limit: a must keeps plans with fewer out, and a like is kept or not, as the OPTIMIZER counts a like of a limit.
- **The whole TRIP.** A limit from below counts on the whole TRIP. "At least one museum a day" needs to know which days count, and comes with limits from below on the time spent.

## Consequences

- The format gains `at_least` in a WANT's `itinerary`, with `times` and `of`.
- Both checkers count the OPTIONs that SATISFY the named WANT for each holder, and the solver states the sum over who takes part.
- The report lists the ways to deliver a WANT that a limit from below names, and asks whether a listed OPTION SATISFIES it, as for a must.
