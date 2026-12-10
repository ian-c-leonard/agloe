# 0049. A preference about an amount can be for each day

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decided by:** Ian Leonard, that sleep can be said as an amount each night as well as a time on the clock, that a bed each night is a strong like and not a must, that every statement about an amount can be said in both directions, and that a plan sets an amount that the planners choose freely at the amounts that PERSONs named and at amounts in between ([decision 0045](0045-a-want-can-prefer-more-time.md)). How a FILE writes it, which OPTIONs count on which day, what a plan delivers, how a plan is set on each day and the amounts that the starter WANT for sleep names were settled by Claude, under his rule that a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A traveler says: "More sleep is better. Eight hours a night is fine, six is too little." A FILE can say that as a must, "at least eight hours in bed each night" ([decision 0048](0048-a-limit-from-below-can-be-for-each-day.md)), and as a like for the whole TRIP, "more time in bed is better" ([decision 0045](0045-a-want-can-prefer-more-time.md)). As a must it fails a TRIP with an overnight flight. For the whole TRIP, twelve hours on one night would make up for four on the next.

## Options considered

1. **`each_day` in `more` and `less`, beside `times` or `duration`, counted as a WANT for each day counts.** Its days are those of a WANT for each day, an OPTION counts on a day where every start that it can take lies within that day's stretch ([decision 0012](0012-a-want-can-count-each-day.md)), and a plan delivers the mean over the days of what it delivers on each.
2. **The same, with an OPTION counting on the day whose stretch holds the start that the plan gives it,** as a limit for each day counts it. A bed whose start the planners choose freely would count. But "a bed each night" counts by the first rule, so the two starter WANTs for a night's sleep could put one bed on different nights.
3. **The worst day instead of the mean.** One short night would then decide the whole WANT, and a plan with one short night and five good ones would score as one with six short nights.

A plan sets the time of a WANT for more time for each day, as it sets the total of one for the whole TRIP. Two ways were weighed:

- **One amount for every day, with each day at least at it, or the most that works there.** A day on which the amount does not work takes the most that works, one day after another, so an early start one morning shortens only the night before it.
- **One amount for every day, with each day at least at it.** An early start one morning would then hold every night to what that night allows.

What similar tools do: sleep trackers state a goal for each night and show the share of nights that meet it, and the average over the nights. Decision analysis scores each attribute with a straight line between a worst and a best level, and adds over the periods it covers.

## Decision

Option 1, with each day at least at the amount, or the most that works there.

```json
{
  "id": "sleep",
  "name": "more time in bed each night",
  "itinerary": {"more": {"of": "bed", "duration": {"fine": "PT8H", "too_little": "PT6H"}, "each_day": {"from": "15:00", "until": "06:00", "time_zone": "Asia/Tokyo"}}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **The format.** `more` and `less` take `each_day` beside `times` or `duration`, a stretch as a limit for each day names it. A preference about the time of day or about money is for the whole TRIP. The FILE says when the TRIP starts and when it ends.
- **What it counts.** On each of its days, the OPTIONs that count on that day, as for a WANT for each day, each as the WANT for the whole TRIP would count it. An OPTION that counts on none of its days counts for nothing.
- **What it delivers.** On each day, what the WANT for the whole TRIP delivers of the OPTIONs of that day, and of the WANT the mean over its days. A day with nothing on it delivers nothing of more and 10 of fewer or less. Where none of its days lies within the TRIP, it asks nothing, and a plan delivers 10. One that names no amounts weighs nothing and breaks ties by the count or the time on all of its days together.
- **The amounts a plan is set at.** One amount for every day, as for the whole TRIP: no amount, what is fine, or for one that names no lengths, the most that the OPTIONs of any day can take, and the midpoint of that and the least time on a day on which the plan could count more. A plan set at an amount has the PERSON spend at least that amount on each day, or as long as the OPTIONs of the day can take where that is less. On a day on which no ITINERARY works so, with the days before it set, they spend the most with which one works, found by halving, one day after another.
- **The solver.** It learns the plans of a choice of who takes part as it does for a WANT for more time for the whole TRIP, and counts each day of the WANT in its model.

## Consequences

- The format gains `each_day` in `more` and `less`.
- The report and the view name the stretch and say "on each day".
- The starter WANTs include sleep each night, a like: more time each night in what SATISFIES a bed each night is better, from 3 pm until 6 am as the bed counts a night, where six hours are too little and eight are fine. The agent asks each PERSON for their own amounts, and writes the stretch that the PERSON means by a night: Agloe gives a day no stretch of its own.
- A preference near a count for each day is not part of this. It comes where an agent needs it.
