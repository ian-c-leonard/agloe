# 0014. The OPTIMIZER compares worst shortfalls and totals to the millionth of a point

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Claude, under Ian Leonard's rule that a detail which changes neither what people can say in a FILE nor where the project goes is settled without him. It amends [decision 0009](0009-how-the-optimizer-ranks-plans.md), and he can still overrule it.

## Context

[Decision 0009](0009-how-the-optimizer-ranks-plans.md) has the OPTIMIZER consider every set of weights that agrees with what a PERSON has said, and work in fractions, so that the same FILE gives the same ranking on any machine. The sets of weights that agree with a PERSON have corners, and the most that one plan beats another by is the most at one of them.

A ranking alone gives corners with small fractions: 100 shared among the first so many WANTs. A choice between two plans cuts those corners, and the new corners have fractions such as 1/3781 and 1/4201. The solver counts in whole numbers no larger than about a thousand million million. To count every corner in whole numbers it multiplies each weight by the least number that makes them all whole. In Kai's trip to Japan, after one choice that number is about 2.4 thousand million million, which is too large. After three choices it has 44 digits. Trying the plans one by one instead takes hours. So once a PERSON answers a question that the OPTIMIZER asks, the OPTIMIZER can no longer rank a real trip.

## Options considered

1. **Exact fractions everywhere.** The solver cannot hold them, and no other solver in this project can.
2. **One exact solve for each corner.** This works for one PERSON. With several, it needs a solve for each way of picking one corner for each of them, which grows exponentially with the number of PERSONs.
3. **Weights rounded for the solver, each result checked in fractions.** The solver counts with each weight rounded to a whole number of tiny units, and each plan it finds is checked exactly. But two plans whose worst shortfalls are equal, or nearly equal, can come out in either order under the rounding, and telling them apart exactly means asking the solver about every plan that comes that close.
4. **Option 3, with worst shortfalls and totals compared to the millionth of a point.** Each worst shortfall, and each total, is rounded to the nearest millionth before two are compared. The rounding of option 3 is many times finer than a millionth, so the solver's rounded numbers almost always fall clearly inside one millionth or another. Where one comes too close to the edge to tell, the plan is checked exactly and the solver is asked again.

## Decision

Option 4. The OPTIMIZER compares worst shortfalls, and totals under the middle weights, to the millionth of a point: each is rounded to the nearest millionth, a half going to the even millionth, before two are compared. A plan is first for sure where its worst shortfall comes to 0. Its rival is a plan that beats it by as much as its worst shortfall, to the millionth. The report gives each worst shortfall to the millionth. Every SCORE and every total it gives is still exact.

A SCORE runs from 0 to 100. Two plans whose worst shortfalls or totals differ by less than a millionth of a point are a tie, and plan order decides between them. No answer that a PERSON could give would tell them apart.

## How it is built

- **The reference OPTIMIZER** works out every worst shortfall and total in fractions, as before, and rounds each to the millionth before it compares two. It defines the right ranking.
- **The solver** counts in whole numbers. Where the least number that makes every weight whole is small enough, it uses that number, and its sums are exact. Otherwise it uses the largest number that keeps its sums within its range, rounds each weight to a whole number of those units, and knows how far its sums can be off. Where a sum is far enough from the edge of a millionth, the millionth it falls in is certain. Where it is not, the plan is checked in fractions, and the solver is asked whether another plan falls beyond that edge. So it gives the same ranking as the reference OPTIMIZER.
- **Checked exactly.** Whether a plan leaves somebody far behind, whether it holds something needless, and how much its rival can be better for each PERSON are worked out in fractions for each plan found.

## Consequences

- A PERSON can answer any number of the OPTIMIZER's questions, and the OPTIMIZER still ranks the trip.
- The worst shortfalls in the JSON reports are fractions of a millionth, such as 21666667/1000000 for 65/3. The words, which give a tenth, do not change.
- A plan that is no worse than another under every set of weights that agrees with everybody, and better under some, comes before it, unless their worst shortfalls and their totals come to the same millionth.
