# What else would Tuesday settle?

Kai has three mornings at a mill. The paper class meets on Tuesday or Wednesday. Typesetting runs on Wednesday or Thursday. A mill tour is available only on Tuesday. Each lasts from ten to one. Kai likes both classes and would like to leave a morning free to choose on the day.

> Take the tour and you can still do both classes. But that settles all three mornings. You’d make paper on Wednesday and set type on Thursday. If you want a morning free, which would you miss least?

This is a question for Kai. The FILE gives the two classes as likes. It says nothing about how Kai values the tour against a free morning. The first VARIANT asks to keep both classes. The second also asks for the tour. Neither commits Kai.

## Check the dates

Run from the repository root.

```sh
d=docs/walkthrough/dates
uv run agloe check "$d/trip.json" --variant "$(cat "$d/classes.json")" --variant "$(cat "$d/tour.json")"
uv run python "$d/compare.py"
```

The COMPILER can show a plan for either VARIANT. The second command compares every pair of advertised starts.

| Paper | Type | Keep both | Also take the tour |
| --- | --- | --- | --- |
| Tue 9 | Wed 10 | FEASIBLE | INFEASIBLE |
| Tue 9 | Thu 11 | FEASIBLE | INFEASIBLE |
| Wed 10 | Wed 10 | INFEASIBLE | INFEASIBLE |
| Wed 10 | Thu 11 | FEASIBLE | FEASIBLE |

The best SCORE for keeping both classes is 100 with or without the tour. Both classes still fit somewhere, so neither disappears from the list of possible activities.

On Wednesday Kai cannot be in both classes at once. With the tour, Tuesday’s paper class is gone. That leaves Wednesday for paper, so type has to move to Thursday. Each pair marked FEASIBLE in the third column leaves a morning free if Kai skips the tour.

## What the comparison can establish

An OPTION can survive a change while losing a day. A PIN tests participation. It leaves the day open where the FILE does. The [script](compare.py) checks a disposable copy for each pair of starts, keeping just the listed start being tested for each class. It leaves all other evidence alone. None of these restrictions is a supplier correction.

This example uses exact, individually listed starts on the mill’s clock. A broad or repeating window would need a different question. If a check returns UNDETERMINED, that pair remains open. An incomplete search gives no basis for saying only one day remains. If Kai gives up either class, the conclusion about the other two days no longer follows.
