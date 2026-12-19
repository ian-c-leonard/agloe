# Four travelers, two rooms and five minutes

## Try it with your agent

Give an agent working from a copy of this repository the following request. The [change guide](../../../skills/check-a-change/SKILL.md) describes how to preview a proposal. The agent can run `uv run agloe` from the repository root.

> Use the fictional trip in `docs/walkthrough/weekend`. On a disposable copy, check the arrival rules and compare lunch at noon with the hotel’s confirmed 12:05 table. The hotel offers us noon again. What would you recommend on Friday? What if it’s Saturday at 11:55 and all four of us are already at the hotel? Leave a short note for the next planner. What would they still need to find out about Sam’s route? Leave the original alone and make no arrangements.

## What Alex sends

“Sam, Jo, Lee and I have agreed to this weekend. We have $600 for trains and rooms together. I paid $160 for the four return tickets from our trip money. Please keep us together except on Saturday morning. Sam and I are going to the gallery. Jo and Lee are going to the pier. Lunch is for all four of us. We must all be home on Sunday by 5 pm. Sam needs a step-free route throughout.”

## The papers on the table

All dates are in May 2027. The clocks are those of Chicago. These fictional notes give the information for the [FILE](trip.json).

- The rail receipt covers Friday the 14th from home at 4 pm to the station at 6 pm and Sunday the 16th from the station at 2 pm to home at 4 pm. The $160 covers both journeys.
- The hotel quotes $220 for a room for two for both nights. Two rooms remain. The group plans to use them from 10 pm to 7 am. Nobody has bought them.
- The hotel is a 15 minute walk from the station. From the hotel the gallery is ten minutes away and the pier takes 15 to 25 minutes. The same times apply on the way back.
- Alex’s calendar has dinner at the hotel on Friday from 7 to 8 pm, the two outings on Saturday from 10 to 11:40 am, lunch at the hotel at noon for an hour, breakfast there on Sunday from 8 to 9 am and a family call from home on Sunday at 5 pm. Nobody needs a ticket for those activities.

## What to check

The [trip](trip.json) leaves the return train unlocked. Check who needs it, how many rooms the group still needs to buy, what remains of the $600 and whether everyone can reach lunch. Check what the answer says about Sam’s request.

First check whether any stop needs an early arrival. Alex [checks with the providers](arrival.json). The railway requires 15 minutes and the other stops have no lead time.

Jo receives [a new lunch time](later.json) from the hotel. A message then offers [a higher room price](price.json). Check them in order. A price quote does not tell you whether the group could stay somewhere else.

Run from the repository root. Give each proposal its own review. Use a disposable copy to reproduce the reports. Replace each DIGEST below with the value from the preview immediately before it.

```sh
story=docs/walkthrough/weekend
work=$(mktemp -d)
cp "$story/trip.json" "$work/trip.json"
agloe check "$work/trip.json"
agloe preview "$work/trip.json" "$story/arrival.json"
agloe apply "$work/trip.json" "$story/arrival.json" --expect DIGEST
agloe preview "$work/trip.json" "$story/later.json"
agloe apply "$work/trip.json" "$story/later.json" --expect DIGEST
agloe preview "$work/trip.json" "$story/price.json"
```

## Read the results

With the arrival rules unknown, the answer is UNDETERMINED. Once Alex supplies them, the trip is FEASIBLE. The walk back from the pier can end at 12:05. Only Jo and Lee risk missing lunch, by five minutes. At 12:05 everyone can make it even at the longest walking times. The COMPILER still cannot judge step-free access. Confirm that with the travelers and providers.

Two rooms cost $440. With $160 paid, that uses the entire budget. At $230 per room the group is $20 short for this offer. The rail tickets are still paid. Ask about a cheaper arrangement before changing the budget or dropping a traveler.

## If the hotel offers noon again

On Friday the five minutes protect Jo and Lee on their way back. Keep 12:05. If all four are in the lobby at 11:55 on Saturday, the walk from the pier is over. Now ask the host whether Sam can get to the table in five minutes by a step-free route.

What could you leave the next planner on Friday? Try this note on its own.

> Friday 14 May, Chicago. Keep the hotel’s 12:05 lunch for four tomorrow. Jo and Lee want to fish until 11:40. Allow 25 minutes back. If everyone is already in the lobby, check the step-free route to the table with the host. Sam needs it. Ask the group before moving lunch.

Now imagine the host replies at 11:55 on Saturday. The step-free route takes eight minutes. Even if everyone leaves the lobby immediately, they reach the table at 12:03. Keep 12:05. That answer depends on the host’s reply. The FILE treats the hotel as one PLACE and says nothing about the walk inside.

## If the railway cancels the Friday train

Start from the same copy after the change to lunch. The railway [cancels the Friday train](cancelled.json). Preview the notice with `agloe preview "$work/trip.json" "$story/cancelled.json"`. The answer is INFEASIBLE. The group still has a LOCK on that departure. The $160 paid for the round trip still counts. Ask what service the railway will honor and what happens to the return tickets. Get the travelers’ agreement before moving them to a different train.
