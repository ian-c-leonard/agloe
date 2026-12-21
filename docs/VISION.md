# Agloe

Agloe helps people and their agents plan a trip together. The aim is for the person who usually keeps the whole plan in their head to be able to forget about it for an afternoon.

## What the planner is for

“We liked it here. Can we come back tomorrow?”

A useful answer might be “Yes. Take the path behind the post office on the way back. The market closes the main street on Saturdays.” The planner knows where everyone has to be next and what can move. Only the travelers could have discovered how much they’d like another morning here.

The work starts before anyone chooses a destination. What makes this opportunity worth taking? Describe a day they might look forward to. See which part they ask about. Someone may want to spend a happy evening picking restaurants and hand over the job of figuring out which end of town they’ll be in each night. Someone else would love to be surprised.

[Plan a trip](../skills/plan-a-trip/SKILL.md) teaches an agent how to help from the first idea through the journey. The guide works on its own.

## What the software is for

Conversations get cut short. People switch agents. Whoever takes over tomorrow needs to know what the travelers agreed to, what they were counting on and why they passed up the late boat. Perhaps it would have cost them their only afternoon with a friend. If the friend has to work that afternoon, the boat is worth another look.

The FILE gives people and agents a common format for keeping the plan. The COMPILER checks whether the requirements in it can be met. The OPTIMIZER ranks plans using the priorities people have supplied. The usefulness of each answer depends on what went into the FILE. A room can fit the dates and the budget. Someone still has to find out whether the courtyard where you pictured breakfast opens before you leave.

## What it must be

- **Trustworthy.** Anyone, person or agent, can check any trip, including one an AI drafted, and rely on the answer.
- **Flexible.** It works for any kind of trip.
- **Whole-lifecycle.** It covers the first idea, planning, booking, the live trip, recovery when things go wrong, and the record afterwards. The file keeps the agreed plan, the current forecast and what actually happened.
- **Intuitive.** It is easy to read and understand.
- **Multiplayer.** Several people and their agents share one plan. They propose changes, the file records what the group decided and why, and the trip stays fair to everyone.
- **Open.** It imports what travelers already have, publishes to the tools they already use, and hands purchases to the services that sell them.
- **Durable.** The file outlives any app, the way a calendar file does.
- **Agent-ready.** AI agents write the file and use it as shared memory across sessions and tools.
- **Self-explaining.** Every finding shows its evidence, and what is still missing.
- **Deterministic.** The same file gives the same answer on any machine, on any day.

## How to tell whether it helps

Try [giving a trip to a new planner](acceptance/planning.md). Compare ordinary notes, the guide alone and the guide with the software available. Count the work of keeping the plan current. Look for a mistake caught in time, a chance someone would have missed or a decision the travelers can now make more easily. Ask them which parts they’d want to hand over again.

The [current capabilities](../README.md#status) and the [roadmap](ROADMAP.md) describe how far the software goes.
