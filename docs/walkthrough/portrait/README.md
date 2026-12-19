# Can Alex keep the portrait?

> I put an hour down for lunch. I’m bringing a sandwich. I want the artist in the park to sketch me in my graduation gown. It’s a present for Dad. I’ll skip it if I have to, but please get me on that boat.

The [day in Chicago](../../../examples/a-day/depends-on-the-walk.json) has lunch at 12:30 and a boat at 2. Alex must reach the dock by 1:45. The walk is the open question. The organizer now confirms that the walk from the artist’s bench to boarding takes twenty minutes, including getting through the gates.

## What to say first

> Ask the artist now if you can start at 12:30 and walk away with the drawing by 1:25. That’s the latest you can leave. If they can’t promise that, skip the sitting and eat in the park. Aim to leave at 1:20 so you have five minutes to spare.

An hour is how much time Alex allowed. Only the artist can say how long the portrait takes, including any wait and packing it to carry. Alex can eat during the sitting. The planner tests each possibility on a copy of the same day.

| What we know or try | What the COMPILER can establish |
| --- | --- |
| [The walk takes twenty minutes](walk.json) | With lunch until 1:30, the day is INFEASIBLE. |
| [Alex can leave at 1:25](ready.json) | FEASIBLE. Alex arrives at 1:45 with no time to spare. |
| [Alex needs one more minute](later.json) | INFEASIBLE. The walk would have to start before lunch ends. |

The last two previews assume a length for the stop. They establish a limit on the schedule. They cannot establish that Alex will have the drawing. Wait for the artist’s answer before recommending the sitting. If Alex wants five minutes in hand, ask about 1:20 instead. Keep the original hour and its purpose with the handover.

## What did Alex tell Dad?

Dad is meeting Alex at the boarding point. At 9:10 they agreed on 1:40. Alex handles all messages to Dad. At 9:15 Alex wrote “Could we meet any time from 1:40 to 1:45 instead?” The artist can now promise the portrait by 1:25, five minutes later than Alex hoped.

| What happened to the message | What Alex can count on |
| --- | --- |
| Alex saved a draft. | Dad still expects Alex at 1:40. [Leaving at 1:20](meet.json) gets Alex there on time. Ask Dad to agree to the change before committing to the sitting. Without his agreement, skip it unless the artist can have the portrait ready to carry by 1:20. |
| Dad replied “Yes, any time in there works.” | [Leaving at 1:25](ready.json) still works. There’s no time to spare on the walk. Dad doesn’t need to agree again. |

Both previews give a FEASIBLE answer. The FILE covers the boat. It says nothing about Dad. Compare the end of the walk with what he agreed to. A text saying “See you at 1:40” could give up the five minutes he just offered.

For the draft, a private handover might read like this.

> At 9:15 Dad still expects Alex at boarding at 1:40. The later time is a draft. Only Alex can send it. Get Dad’s agreement before starting at 12:30 or leave by 1:20. The artist promises 1:25. Boat cutoff 1:45, twenty minutes from the bench. Keep the gift a surprise.

Alex could send “Can we meet at boarding between 1:40 and 1:45? Let me know before 12:30. Otherwise I’ll plan on 1:40.”

## Try the previews

Run from the root of the repository. Nothing is written to the trip.

```sh
for question in walk ready later meet
do
  uv run agloe preview examples/a-day/depends-on-the-walk.json "docs/walkthrough/portrait/$question.json"
done
```
