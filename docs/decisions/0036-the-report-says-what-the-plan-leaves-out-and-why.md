# 0036. The report says what the plan leaves out, and why

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that the OPTIMIZER's report names each want that the plan it shows leaves out, and says what is missing or which statement rules it out, the FILE's own leads first; and that a plan that is the only one is named so. How a want for each day is asked, one day at a time, and the words of the report were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say and read. He can still overrule it.

## Context

A traveler planned a ski trip with an agent. Both travelers liked a day of skiing each day, breakfast, lunch, dinner and a bed each night, and nobody had ranked those yet. The OPTIMIZER showed staying at home as the plan that comes first for sure. That was right by the rules: nobody had said how long the shuttle to the mountain takes, and no BUDGET paid for the lift tickets, so staying at home was the only plan that surely worked. But the report never said that the plan left out every day of skiing, nor why. The agent found the two reasons only by asking a what-if with one ski session pinned.

The report already named the days on which a plan delivers nothing of a WANT for each day, and what nobody has said about the OPTIONs of the plan. It named nothing about a like that no OPTION of the plan could deliver, and never what rules it out.

## Options considered

1. **Ask the COMPILER about each like and dislike that the plan leaves out.** The TRIP with that like as a must for that PERSON, or that dislike as a must-not, gets its own answer. FEASIBLE: a plan that works has it, and the ranking put the plan shown ahead of it. UNDETERMINED: the cases say what is missing, the FILE's own leads first. INFEASIBLE: the records that conflict say what rules it out.
2. **Point to a what-if.** The report says only that a like is left out, and the agent asks.
3. **Spell out what each OPTION that could deliver it would need.** Each OPTION is a what-if of its own, and most of the answers repeat each other.

What similar tools do: a constraint solver explains a soft constraint that the best solution breaks by solving again with it as a hard one: the hard version either has a solution, worse by the objective, or an unsatisfiable core that names what rules it out.

## Decision

Option 1.

- **What is left out.** For each PERSON and each WANT that they like or dislike: a like that the plan delivers nothing of, and a dislike that it does not keep them clear of, as the plan counts what it is sure of; of a WANT about the whole ITINERARY, a like or dislike that the plan does not keep; of a WANT for each day, each day that it leaves out. A WANT about an amount, to spend less, that counts or that prefers a time of day, is delivered in part and never left out. A WANT in words only checks nothing.
- **A WANT for each day.** It is never a must, so each day that the plan leaves out is asked as a WANT of its own, named with the day, its id the WANT's with the date after an @. An OPTION that counts on that day SATISFIES it as it SATISFIES the WANT, by the same records. An OPTION that counts on another day does not: the rules settle that, so no conflict names it.
- **What it says.** In words, the COMPILER's answer, then for FEASIBLE that some plan that works has it and the OPTIMIZER puts this plan ahead, and otherwise what that answer's report says of its answer, without what it says of the FILE as a whole. As JSON, `left_out` under `first`, each with what the COMPILER's report says of its answer under `report`.
- **The only plan.** Where only one plan works and holds nothing needless, the report says that it is the only one, not that it comes first of the plans that work. As JSON, `alone`.
- **Cost.** One COMPILER check for each like and dislike left out, made only for `agloe optimize`, not for the fixes, the VARIANTs or the plans ranked next.

## Consequences

- On the ski trip with no BUDGET, the report says that each day of skiing is left out for each traveler, and that the trip with those days works if a BUDGET that lists the traveler pays for the three lift tickets, with the price of each.
- A report on a plan that leaves out many likes is longer, and `agloe optimize` makes one more check for each.
- The "why not this one" question about a single OPTION is not needed: the cases of each left-out like name what any OPTION that could deliver it still needs, the FILE's own leads first.
