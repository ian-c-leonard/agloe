# 0045. A WANT can prefer more time

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that every statement about an amount can be said in both directions, time among them, and that a plan sets an amount that the planners choose freely at the amounts that PERSONs named and at amounts in between, so that the PERSONs choose between real plans ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)), for a length as for a start. How a FILE writes it, what it counts and how the amounts are found were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "More time at the onsen is better. Three hours is fine, one is too little." A FILE can say "less time in museums is better" ([decision 0032](0032-a-want-can-prefer-less-time.md)) and "at least four hours at the beach", a must ([decision 0044](0044-a-limit-from-below-can-be-on-the-time-spent.md)). It cannot say that more time is better.

Less time needed no choice: a plan already takes the shortest length that works. More time does. Where the planners choose how long a visit takes, a plan meets the preference by making the visit longer, and a longer visit can push something else out or later. So a plan has to choose a length for the sake of a WANT, and which length is the PERSONs' to say, as which start is ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)).

## Options considered

1. **`duration` in `more`, beside `times`, and a plan set at amounts of the total time,** as a plan is set at times of day. For each such WANT and holder, the plans are set at no amount, at the total nearest to what is fine that works, or the most that works where it names none, and at the midpoint of the two. A plan set at a total takes the least lengths that reach it, one OPTION after another in the FILE's order, as the must "at least so much time" takes them.
2. **The same, with each OPTION set at its own length,** nearest to what would bring the total to fine with the OPTIONs after it at their shortest, one after another in the FILE's order, as starts are set. A morning and an afternoon of one to three hours, with four hours fine, would be set at three and one, where the must "at least four hours" takes one and three: the same total, chosen two ways, so a preference and a must about the same time would show different plans.
3. **The length that scores best by the numbers.** Which amount is best is the PERSONs' to say, as for a start ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)).

What similar tools do: scheduling tools that block out time for a goal state a least and a most for each block and a total to reach, and fill the total from the first block on. Decision analysis builds the value of an amount from a worst and a best level, with a straight line between, as every preference about an amount in a FILE does.

## Decision

Option 1.

```json
{
  "id": "long-soak",
  "name": "a long soak",
  "itinerary": {"more": {"of": "onsen", "duration": {"fine": "PT3H", "too_little": "PT1H"}}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **The format.** `more` takes `duration`, with `fine` and `too_little`, less than fine, each a length of time. "More time at the onsen is better", with neither, is written `"duration": {}`. It is a like or at 0.
- **What it counts.** For each holder, each OPTION they take part in that a FACT says SATISFIES the WANT it names, as a WANT for more of them counts it. It adds up how long each takes, from its start to its end, as the plan is sure of it: the length that the plan sets, the shortest value of a CONTINGENT range, which the world may choose, and nothing for an OPTION whose length nobody knows.
- **What it delivers.** 10 at what is fine or more, nothing at what is too little or less, and in between the share of the way, as for every preference about an amount. One that names no lengths weighs nothing and breaks ties: the plan with more time comes first.
- **The amounts a plan is set at.** Where the planners choose how long an OPTION takes, in a range, and a PERSON in it likes such a WANT that counts it, the plans with those PERSONs in those OPTIONs are set at amounts of the total that the WANT counts for that PERSON. First at no amount: the least lengths that work. Then at the total nearest to what is fine with which the plan works, or for one that names no lengths, the most that works, where a longest length or the TRIP's start and end bound it. Then at the midpoint of the two, to the minute below. A plan set at a total works where some ITINERARY of it works with the PERSON spending at least that much, so the nearest is found by halving. It takes the least lengths with which it reaches the total, one OPTION after another in the FILE's order, as a must "at least so much time" has them. Where several such WANTs or holders set a plan, they set it one after another, in the FILE's order of WANTs and then of PERSONs, each with those before it set. Each set of lengths is a plan of its own, ranked as any plan is, and one that is no better for anybody than another with the same PERSONs in the same OPTIONs, and worse for somebody, is not ranked, as for starts.
- **The solver.** The lengths of a plan depend on its ITINERARY, which the solver's model of a plan does not hold. So the solver learns the plans of a choice of who takes part as it meets it, as it learns the starts that a plan sets ([decision 0033](0033-a-want-can-prefer-a-time-of-day.md)): it finds them as the OPTIMIZER that tries every plan does, and asks the solver whether each works. Until it has learned them for a choice, the choice delivers as much of each WANT that reads such a length as the model makes it, and of a WANT for less time no more than at the shortest values. Where the plan it finds is such a choice, it learns the plans of that choice and looks again. So every plan it ranks is one that the rules set, and it ranks them as the OPTIMIZER that tries every plan does.

## Consequences

- The format gains `duration` as an amount that `more` names.
- A plan lists the length that it takes of each OPTION whose length a WANT counts. The report on the plan shown first says which lengths the plan sets, each plan ranked next says how long its OPTIONs take, and the JSON lists them under `lengths`.
- Of two plans that come out the same in every other way, the one that takes the shorter length comes first.
- A TRIP with such a WANT is ranked where it is too large to try every plan. One of nine days and 68 OPTIONs, with a WANT for a long hike, takes about two minutes.
- A preference that an OPTION is over later sets a plan in the same way, at times at which each OPTION is over: [decision 0046](0046-a-preference-can-be-that-an-option-is-over-later.md).
