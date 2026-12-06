# 0020. A report is written shorter only where it says the same

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A report of an UNDETERMINED TRIP lists the smallest sets of unknown FACTs that are enough. A TRIP with a few independent questions has many such sets: every way to answer one question of each kind. An agent's draft of a weekend in Chicago got a report of 1,056 sets of 30 unknown FACTs, 5.5 MB as JSON. Nobody can read that, and an agent spends its context on it.

Those 1,056 sets are no jumble. Each holds the same 17 FACTs, plus one entry from each of four lists: one of 2 ways for Sam to get into the Skydeck, one of 12 ways for Alex's suitcase to be where it is needed, one of 11 OPTIONs that might serve deep-dish pizza, and one of 4 PLACEs from which other WAYs might reach the river dock in time. 2 x 12 x 11 x 4 is 1,056. 17 FACTs and 29 entries say all of it.

## The example

Alex has dinner in River North, then a show, then dessert by the club. Either of two dinners might serve deep-dish pizza, either of two places might have dessert, and nobody knows how long before the show people must be at the club. The report lists four sets: each asks about the show, one dinner and one dessert. It can say instead: the trip works in any of 4 cases; in each, people need not be at the club long before the show, and one entry of each list holds: the tavern or the pub serves deep-dish pizza, and the gelato bar or the diner has dessert.

## Options considered

1. **Exact lists.** Where the sets are exactly every way to take one entry from each of several lists, with the same FACTs besides, the report says so. Everywhere else it lists every set.
2. **Group gaps that look alike.** Shorter wherever FACTs resemble each other, but it says less than the sets: a reader cannot tell which combinations are enough.
3. **A limit on how many sets a report lists.** It drops sets, so a reader cannot tell what is enough.
4. **Nothing new.**

## Decision

Option 1. A report may be written shorter only where it says exactly the same thing: nothing dropped, summarised or approximated. The lists are the same family of sets, and a reader can make every set again from them, and no other.

- **The lists are as many as the sets allow.** Two FACTs are in one list only where the sets do not hold every way to combine them.
- **A plan goes with what decides it.** In a FILE with a cap, each set comes with a plan. Where it is the same for every set, it comes once. Where it is not, the lists that decide it become one list, which comes first, and each of its entries comes with its plan.
- **Each part is said once,** so its words have to be the same in every set that holds it. A set that holds only before a time has that time as one more condition.
- **Where there is nothing to gain, nothing changes.** Fewer than two sets, one list with nothing in common, or sets that are no such product: the report lists every set.

## Consequences

- The report in words says "The trip works in any of N cases. In each, all of these hold, and one entry of each of the K lists below", then each FACT that every set holds on a line of its own, then each list under its heading, an entry to a line.
- The report as JSON then has `missing_in_lists` in place of `missing` and `plans`: `all_of`, `one_from_each` with what each entry `needs` and its `plan`, and `plan` where it is the same for every set.
- The view reads each FACT that every set holds and each entry as a part of the cases, tied like a case, and lists each list under its heading.
- The 1,056 sets of the Chicago draft become 17 lines and four lists, 35 KB as JSON.
