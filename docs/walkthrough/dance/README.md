# Can we stay for our song?

Mac and Lou first danced together at this picnic ten years ago. At 3:18 pm they’re back under the copper beech. Their song plays from 3:32 to 3:36. At 4:30 they’re due on the radio together to read the children’s winning limericks. They’d planned to leave at 3:50. Now the producer needs them to **finish** a seven-minute mic check by 3:58. It starts as soon as they both reach the hut. They’ll stay inside afterwards.

The grounds team gives two walks, including the gates. Anyone can take the 17-minute walk round the bowling green. You can hear the speakers for the first five minutes. The nine-minute orchard path needs clearance for each walker. A fiddler thinks the readers’ red badges will do. The marshal in a blue sash at the tree can check both names and issue clearance for the afternoon.

## What Mac can read to Lou

> Ask the marshal now about both names. Let’s dance at 3:32 either way.
>
> If we both get clearance, we can stay for the last note at 3:36 and go through the orchard. If we’re missing even one clearance at 3:33, let’s head round the green together. We’ll hear the rest on the walk.
>
> Forget our old 3:50 plan. We need to be at the door by 3:51 to finish by 3:58. Leaving at 3:34 round the green or 3:42 through the orchard uses every spare minute.

## What the next planner can check

[The FILE](trip.json) tests the walk and mic check. All times use the picnic clock, represented here as UTC. Both people start at the tree. Each walk is an OPTION so a [question about the green](green.json) or [the orchard](orchard.json) can name the path and both walkers. The departure times are suggestions. The only routes considered are the two supplied. A LOCK keeps the mic check for both.

```sh
cd docs/walkthrough/dance
agloe check trip.json --variant "$(cat green.json)" --variant "$(cat orchard.json)"
```

| Leave together | At the door | Finished | Answer |
| --- | --- | --- | --- |
| Green at 3:33 | 3:50 | 3:57 | FEASIBLE with one minute to spare |
| Orchard at 3:36 | 3:45 | 3:52 | UNDETERMINED until both have clearance |

The TRIP is FEASIBLE because the public route works. The orchard times assume they can enter. Clearance for just one reader still leaves the other in doubt. Once both have clearance, the orchard plan works too. On either route leaving a minute beyond its limit misses the producer’s deadline. Even the shorter walk from 3:50 would finish the check at 4:06.

The report carries their WANT to dance in words. It can tell them whether the walk fits. It takes the grounds team’s note to realize they can still hear the last three minutes of their song. The timing check ends at the mic check. No one has told the couple the badges suffice or chosen a new route for them.
