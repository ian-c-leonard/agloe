# 0044. A limit from below can be on the time spent

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions, time among them, that sleep can be said as an amount ("at least eight hours in bed") as well as a time on the clock, and that the lengths a plan chooses are found exactly, so that agloe is never wrong about whether a plan works. How a FILE writes it, how the lengths are chosen and how the report words them were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "I want at least four hours at the beach." A FILE can already say "no more than four hours in museums": a limit on the time spent ([decision 0030](0030-a-limit-can-be-on-the-time-spent.md)). It can say "at least two museums": a limit from below on the number of times ([decision 0037](0037-a-limit-can-be-from-below.md)). It cannot say at least so much time.

Where the traveler chooses how long each visit takes, the time spent is a sum of lengths that the plan chooses. A morning and an afternoon at the beach, each from one hour to three, make four hours as one and three, two and two, or three and one. So unlike "not over before 7 am" ([decision 0043](0043-a-want-can-ask-that-an-option-is-not-over-before-a-time.md)), there is no one set of lengths that is the shortest for each by itself.

## Options considered

1. **`duration` in `at_least`, beside `times`**, as `at_most` takes it, for the whole TRIP. It is a must or at 0 for each holder. Where the planners choose how long the OPTIONs it counts take, the plan takes the least lengths that keep it, one OPTION after another in the FILE's order, found exactly.
2. **The same, with the lengths balanced**: as even as they can be, two hours and two. That is not one answer either: three visits and a fixed dinner can leave several plans equally even. The rule for which one is shown would be harder to say than the FILE's order, and it would still be a rule about which plan to show, not about whether one works.
3. **Lengths found by the solver alone.** The COMPILER can choose any lengths, but the reference checker defines the right answer, so it needs a rule it can apply directly, and both have to show the same plan.

What similar formats do: calendars and booking tools state each event's own length and no total. Scheduling tools that block out time for a goal take a least and a most length for each block and a total to reach. Solvers such as CP-SAT state such a total as a sum of interval sizes. For exact answers with whole numbers, the Omega test (Pugh, 1991) decides whether sums and differences of whole numbers can all hold, and finds the least value of one of them where they can: an established method, used in compilers for decades.

## Decision

Option 1.

```json
{
  "id": "four-hours",
  "name": "four hours at the beach",
  "itinerary": {"at_least": {"duration": "PT4H", "of": "beach"}},
  "holders": [{"person": "sam", "degree": 10}]
}
```

- **The format.** `at_least` takes `times` or `duration`, not both. A duration of nothing asks nothing, so it is refused. It is for the whole TRIP unless it names a stretch with `each_day`: [decision 0048](0048-a-limit-from-below-can-be-for-each-day.md).
- **A must or nothing.** Each holder holds it as a must or at 0, like a WANT about the time of day. A preference for more time is `more` with `duration`: [decision 0045](0045-a-want-can-prefer-more-time.md).
- **What counts.** Each OPTION that SATISFIES the WANT it names and that the PERSON takes part in adds the time from its start to its end. One whose end nobody knows adds nothing in the worst case. In the best case, one with an unknown length that it might count takes as long as the plan needs. ROBUST checks it at the shortest value of each range.
- **Another OPTION outside the FILE.** Where the set of the WANT is not COMPLETE, one more OPTION that nobody has found can make up what the PERSON lacks. It takes as long as they lack, so it cannot help where a limit on the time spent for that WANT allows less than the whole, or where a limit on the times already has the PERSON in as many as it allows.
- **The lengths a plan chooses.** Where the OPTIONs it counts would fall short at their shortest values, the reference checker writes the timing of each choice of pieces as sums and differences of whole seconds, with each start and each length unknown, and the Omega test finds the least length of the first such OPTION in the FILE's order, then of the next with the first fixed, and so on. The COMPILER chooses the same lengths with the solver, and the reference checker checks its plan. Otherwise the lengths are found as [decision 0043](0043-a-want-can-ask-that-an-option-is-not-over-before-a-time.md) finds them.
- **What a preference counts.** A WANT for less time, and one about when an OPTION is over, count the length that the plan takes: the length of the OPTION in the ITINERARY that the OPTIMIZER shows for the plan. Where Sam must spend four hours at the beach, Jo, who goes too and would rather spend less, has four hours there, not two. Where such a preference counts an OPTION that a WANT that is a must can have a plan take longer, the solver learns the plans of each choice of who takes part as it meets it, as [decision 0045](0045-a-want-can-prefer-more-time.md) says.
- **What the report says.** The WANT is worded "at least 4 h of OPTIONs that SATISFY time at the beach". Where such a limit might count two or more OPTIONs of the plan, the lengths line says that each is the shortest with which the plan works given the lengths of the OPTIONs before it in the FILE. Elsewhere it says, as before, that each is the shortest.

## Consequences

- The format gains `duration` in `at_least`.
- The reference checker gains an exact method for whole numbers, `agloe.whole_numbers`, and its own tests.
- The tests check that both checkers agree on random FILEs, and that no length can be shorter without one before it in the FILE being longer.
- A limit from below can also be for each day, as "at least eight hours in bed each night" is: [decision 0048](0048-a-limit-from-below-can-be-for-each-day.md).
- A plan set at an amount of a preference for more time asks for that amount as such a must, so it takes its lengths in the same way: [decision 0045](0045-a-want-can-prefer-more-time.md).
