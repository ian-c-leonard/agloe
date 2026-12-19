# Does Kai still have time for a two-hour soak?

Kai starts at five. The inn offers dinner at 6:45, 7 or 7:15 instead of 7:30. Each earlier table is available. Kai asks the planner to check before accepting one.

> I was counting on two hours in the bath. Give me fifteen minutes afterwards to dry off and get dressed.

The [FILE](../../../examples/a-long-soak/dinner-at-half-past-seven.json) allows one to four hours. The COMPILER shows a visit of one hour. The OPTIMIZER puts two and a half hours first with the original table. Kai told us something else.

## Check both questions

First check whether the day works with each table. Then try each table against [a copy for the two-hour question](two-hours.json). The copy adds one assumed FACT for the length Kai had in mind. Two hours is within the range Kai can choose. Leave the range in the original FILE. Never use a trial like this to shorten a duration controlled by the operator.

Run from the root of the repository. Each preview starts from the same dinner at 7:30. None changes a FILE.

```sh
story=docs/walkthrough/soak
for trip in examples/a-long-soak/dinner-at-half-past-seven.json "$story/two-hours.json"
do
  for table in 1845 1900 1915
  do
    uv run agloe preview "$trip" "$story/$table.json"
  done
done
```

| Dinner | Flexible visit | Two hours | Time left to change |
| --- | --- | --- | --- |
| [6:45](1845.json) | FEASIBLE | INFEASIBLE | Still in the bath when dinner starts |
| [7:00](1900.json) | FEASIBLE | FEASIBLE | None |
| [7:15](1915.json) | FEASIBLE | FEASIBLE | 15 minutes |

The last column comes from Kai’s message and the gap between visits. Both activities are at the inn. Arriving at the inn says nothing about being dressed for dinner. The original table leaves half an hour.

## What to pass on

“Keep 7:30 unless you want to eat earlier. At 7:15 you can still have two hours and just enough time to change. At seven you would have to get out by 6:45. At 6:45 you would have to get out by 6:30. I’ve left the table alone.”

Keep Kai’s intended finish, the reason for the gap and the checks together for the next planner. If all you have is the FILE and its report, you can say how long fits. You still need to find out how much time Kai is counting on.
