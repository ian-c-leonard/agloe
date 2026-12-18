# Which arrival protects the train?

Alex and Sam are considering a later play. It would give them time to sketch the festival boats. Doors close at 4:55 pm. They would get out at 6:10. The map gives 20 minutes to the station. Both must reach the bag desk inside by 6:35. Sam likes to be at the station by 6:20.

[The FILE](trip.json) tests the timing with five minutes for the walk inside. That is an assumption. The map ends at the entrance. Compare [the desk deadline](desk.json), [a visit by 6:20](early.json) and [an arrival after the play](after.json). Each VARIANT includes the whole play and the desk for both people.

```sh
cd docs/walkthrough/station
agloe check trip.json --variant "$(cat desk.json)" --variant "$(cat early.json)" --variant "$(cat after.json)"
```

| What they need | Answer | What to look for in the ITINERARY |
| --- | --- | --- |
| Reach the desk by 6:35 | FEASIBLE | They reach the entrance at 6:30 and use all five minutes inside. |
| Also visit the station by 6:20 | FEASIBLE | They go to the station, walk to the theater and come back at 6:30. |
| Reach the station between the 6:10 exit and 6:20 | UNDETERMINED | They need a route from the theater that takes at most ten minutes. |

The second question counts an earlier visit. Sam wants time in hand for the train. The third question tests that preference for this performance. Check the window again if the play moves.

> Before switching, find out how long it takes to get from the entrance to the bag desk. You’d have five minutes, including any delay on the way. If you can’t verify the walk or either of you wants the full quarter hour, keep your earlier tickets.

At six minutes inside, even the desk deadline would need a faster route. The report can leave a route open without anyone having found one. Ticket availability and permission to exchange need separate confirmation.
