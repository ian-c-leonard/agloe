# Is 2:45 an appointment?

[Alex and Sam](../../../examples/the-bags/they-collect-them.json) leave the museum at 2:30 pm. Sam goes straight to the airport. Alex walks fifteen minutes to the hotel for the bags. In the lobby an artist is cutting paper silhouettes. Can Alex sit for one?

## What to tell Alex

> Aim to start collecting the bags at 2:45. You can start later. Ask when you’d have the silhouette in hand. If you can get to the desk by 2:50 you’ll still have five minutes to spare. Start at 2:55 and you’ll need every minute.
>
> The bags take five minutes. Allow fifteen to walk back to the museum and an hour to the airport. You both need to be there by 4:15 for the five o’clock flight.

## What the planner knows

In [the report](../../../examples/the-bags/they-collect-them.expected.txt), collection runs from 2:45 to 2:50. The FILE lets it start at any time. The museum visit and the walk make 2:45 the earliest Alex can reach the desk. The flight is at 5 pm. The airline needs both travelers at the airport 45 minutes early. Work back from 4:15.

Test two possible starts. Each proposal sets aside the open start for one check. Each uses an assumption. Neither tells us how long the artist will take. The travel times and the list of routes come from this fictional FILE.

```sh
for pickup in by-the-limit a-minute-later
do
  uv run agloe preview examples/the-bags/they-collect-them.json "docs/walkthrough/pickup/$pickup.json"
done
```

| Start collecting | Bags in hand | Back at the museum | At the airport | Answer |
| --- | --- | --- | --- | --- |
| 2:45 | 2:50 | 3:05 | 4:05 | FEASIBLE |
| [2:55](by-the-limit.json) | 3:00 | 3:15 | 4:15 | FEASIBLE |
| [2:56](a-minute-later.json) | 3:01 | 3:16 | 4:16 at the earliest | INFEASIBLE |

The last row gives the earliest arrival by adding up the steps. The COMPILER reports the conflict. No new FACT goes into the travelers’ FILE.
