# Which dinners have to move?

Alex and Sam picked 6:45 pm for dinner on Saturday, Sunday and Monday. Sunday’s jazz set moves from 9:45 to 8:45. The OPTIMIZER now puts 6 pm first on all three nights.

## What to tell the travelers

> Keep all three dinners at 6:45 if you like. On Sunday the set starts just as you finish. You’ll already be at the table where you’ll hear it. For fifteen minutes to spare, sit down at 6:30 on Sunday. Saturday and Monday can stay as they are.

The club lets them sit down any time from 5 to 9. Dinner takes two hours. They can stay at the table for the music.

## Why the suggestion changed

Alex prefers a late dinner. Sam prefers an early one. Each preference covers all three dinners. Alex’s earliest dinner determines how well the plan meets that preference. For Sam it’s the latest. One changed evening can affect which combination comes first. The [rule for times of day](../../decisions/0033-a-want-can-prefer-a-time-of-day.md) explains how.

The OPTIMIZER compares a sample of schedules. For the 8:45 set, a different weighting can favor the three 6:45 starts they picked. Move the set by one minute either way and watch what happens to Sunday.

| Jazz starts | Sunday dinners the OPTIMIZER tries | Can they keep 6:45 all three nights? |
| --- | --- | --- |
| 8:44 | 6, 6:22, 6:44 | No. Dinner runs a minute into the set. |
| 8:45 | 6, 6:22, 6:45 | Yes. No time to spare. |
| 8:46 | 6, 6:23, 6:46 | Yes. One minute to spare. |

In the last row, the time they chose is missing from the comparison. Testing that time directly settles the question.

## Check their choice

Rank [the trip with the new show time](sunday.json). Then [try the three agreed starts](keep.json) together on a copy. Each assumption stays in the preview. The travelers’ FILE keeps the club’s hours.

```sh
cd docs/walkthrough/three-tables
uv run agloe optimize sunday.json
uv run agloe preview sunday.json keep.json
```

Try 6:30 on Sunday in a copy of the proposal as well. Change the Sunday start from `18:45` to `18:30` and describe the earlier start in the assumption. Check the time left after dinner in each ITINERARY. The COMPILER answers FEASIBLE in both cases.
