# Can Sam stay for the talk?

Sam has chosen the noon coach and bought a ticket. There’s a talk in the hotel lobby from 10 to 11 that Sam would love to hear. The rental desk in the lobby requires Sam to return a camera in person at either 10:30 am or 1 pm. Sam has yet to pick a time.

[The FILE](trip.json) gives the return two start times. It says how long the return takes if Sam goes. The COMPILER cannot enforce the desk’s instruction from the source text alone. Include a PIN for the return in each plan you would actually suggest. Give the next planner [the return](duty.json), [the talk](visit.json) and [the two together](both.json).

```sh
cd docs/walkthrough/return
agloe check trip.json --variant "$(cat duty.json)" --variant "$(cat visit.json)" --variant "$(cat both.json)"
```

| What the question includes with the coach | Answer | Why |
| --- | --- | --- |
| The return | FEASIBLE | Sam returns the camera at 10:30, finishes at 10:45 and has an hour for a 15-minute walk. |
| The talk | FEASIBLE | Sam has time to walk over after the talk. This question leaves out the return. |
| Both | INFEASIBLE | The first slot overlaps the talk. At 1 Sam will be on the coach. |

Each VARIANT stands alone. Two separate checks can both pass even when the traveler cannot do both things. The command exits successfully because the TRIP itself works. Read the joint answer before recommending the talk.

> Keep the coach. Plan on the 10:30 return for now. Ask the desk whether Sam can return the camera immediately after the talk. The return takes 15 minutes. Allow another 15 to walk to the coach by 11:45. On foot, the latest the return could start is 11:15. The desk hasn’t offered that time.

With an 11:15 slot, the walk fits exactly. At 11:16 it takes a minute too long. That would leave 14 minutes to reach the stop. Until someone checks for a quicker route, the joint answer is UNDETERMINED. A new time still leaves the choice to Sam.

## Who would have to come along?

Suppose the return needs a driver. A PIN for Alex puts Alex in the car. It leaves room for someone else to drive. In [the drive to the dunes](../../../examples/a-driver/the-driver-comes-along.json) only Alex is named in the LOCKs. [The report](../../../examples/a-driver/the-driver-comes-along.expected.txt) has Sam in both drives. Sam is the only one who can drive that car. Before telling Alex that Sam can stay behind, check the plan with Sam at the other activity.
