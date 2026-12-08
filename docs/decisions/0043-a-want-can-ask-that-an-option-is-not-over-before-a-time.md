# 0043. A WANT can ask that an OPTION is not over before a time

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions, the time of day among them ([decision 0027](0027-a-want-can-be-about-the-time-of-day.md)), that a want about when something happens can name its end as well as its start, that sleep can be said as a time on the clock ("not up before 7"), and that the lengths a plan chooses are found exactly, so that agloe is never wrong about whether a plan works. How a FILE writes it, how each length is chosen and how the report words it were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "I don't want to be up before 7." A FILE can say when the night at the inn starts, and that the traveler chooses when to get up: a CONTROLLABLE duration from six hours to twelve. It can say that the night is over by a time, with a WANT about when an OPTION is over ([decision 0027](0027-a-want-can-be-about-the-time-of-day.md)). It cannot say that the night is not over before a time.

Without it, a plan shows every CONTROLLABLE duration at its shortest: the night from 10 pm to 4 am. The agent can only write a shortest length that happens to reach 7 am, which is wrong as soon as the night starts at another time.

The same holds for "not back before Friday 9 April", where a dog sitter has the dog until then.

## Options considered

1. **`not_before` and `first_day` in `ends`, beside `not_after` and `last_day`**, each read from the OPTION's start as the other two are. Where the planners choose how long such an OPTION takes, the plan chooses a length that keeps to it: the shortest with which the plan works, found exactly.
2. **A WANT about the length only:** "at least eight hours in bed". It says something else: eight hours from 11 pm ends at 7 am, and eight hours from 10 pm ends at 6 am. A person can say both, and agloe should hold each as said. A limit on the time spent from below would say it.
3. **Lengths tried on a grid, or found by the solver alone.** A grid can miss the one length that works, and then agloe would call a TRIP INFEASIBLE that is not. The COMPILER can choose any length, but the reference checker defines the right answer, so it needs a rule that it can apply directly.

What similar formats do: iCalendar and booking tools state an end time and no limit on it. Scheduling tools state "no earlier than" on the end of a task as well as on its start, as Microsoft Project's "finish no earlier than" does, and solvers such as CP-SAT give a task a variable length with its end as a variable that limits can bound from below. Simple temporal networks, the established method for times that are only ever so long after or before each other, find the latest times that every limit allows by shortest paths, and the reference checker already times plans that way.

## Decision

Option 1.

```json
{
  "id": "not-up-before-seven",
  "name": "not up before 7 am",
  "itinerary": {"ends": {"of": "sleep", "time_zone": "America/Chicago", "not_before": "07:00"}},
  "holders": [{"person": "jo", "degree": 10}]
}
```

- **The times.** `ends` takes `not_before`, `first_day` or both, as well as or instead of `not_after` and `last_day`. Each time is read as `not_after` reads its own: the first time, at or after the OPTION's start, at which the clocks show it. With `first_day`, it is that time on that date, or the beginning of the date where it names no time. A first date later than the last is refused.
- **Read from the start.** A breakfast from 7:30 am to 8:00 am does not keep to "not over before 7:00 am": it is over long before 7:00 am comes again. This is the same reading that lets a show from 11 pm to 12:30 am keep to "over by 10:30 pm", and it keeps both directions alike. "Breakfast at 7 or later" is a WANT about when an OPTION starts.
- **The length a plan chooses.** Each CONTROLLABLE duration takes its shortest value, as before, except for an OPTION that such a WANT might count. That OPTION takes the shortest length with which the plan works: from the latest start that the plan allows it to the time before which it is not over, or its shortest value where that is more. In each piece of time that the rule for start times tries, that time is the same for every start, and the latest starts of all the steps form one timing, so these lengths are the shortest each by itself and all at once. They do not depend on the order of the FILE. Where they pass the longest value, that piece does not work.
- **The three answers.** FEASIBLE may rely on any value of a CONTINGENT range, and now on a longer one where such a WANT asks for it. In the best case, an OPTION with an unknown length that such a WANT might count takes as long as the plan needs. An OPTION that nobody knows the end of keeps to no such WANT in the worst case.
- **ROBUST.** Each CONSTRAINT is checked at its own worst end of each range: the longest value for everything else, the shortest for whether an OPTION is over too early.
- **What the report says.** A WANT is worded "no OPTION that SATISFIES a night's sleep and is over before 7:00 am". The lengths line says that the plan shows the shortest with which it works. Where nobody has said how long such an OPTION takes, the report says that the trip works if the FILE says how long it takes and the plan works with it: a longer length can work where a shorter one does not, so it names no most.

## Consequences

- The format gains `not_before` and `first_day` in `ends`.
- Both checkers choose the lengths that the planners choose by the same rule, and the tests check that no shorter length works.
- A preference counts the length that the plan takes, also where such a WANT has it take longer. A plan set at a time for a preference that an OPTION is over later asks for it as such a WANT does, of that OPTION alone: [decision 0046](0046-a-preference-can-be-that-an-option-is-over-later.md).
- A limit from below on the time spent, "at least four hours at the beach", can add lengths up, and then no lengths are the shortest each by itself: [decision 0044](0044-a-limit-from-below-can-be-on-the-time-spent.md) says how they are chosen.
