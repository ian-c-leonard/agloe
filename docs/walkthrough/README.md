# The flight leaves half an hour earlier

Alex and Sam have museum tickets and a flight home. The museum visit ends at 3 pm. The train takes an hour and bag drop closes 45 minutes before departure. They have 15 minutes to spare.

On May 9 at 10 am in Chicago, Alex reads a notice from the airline. “Flight home now departs at 4:30 pm on May 15.” The agent checks the flight, date and time zone against the FILE and proposes [one FACT](earlier.json). Both travelers still intend to fly. Neither has cancelled a ticket. The OPTION is called “Flight home”. A name such as “5 pm flight” can mislead the next planner once the airline changes the time. If a name and the current FACT disagree, point out the discrepancy and check the source.

Run this in a fresh directory with a copy of the example, or from the repository as shown.

```sh
work=$(mktemp -d)
cp examples/flight-home/works.json "$work/trip.json"
agloe preview "$work/trip.json" docs/walkthrough/earlier.json
```

In the original ITINERARY the flight line says “Be at O'Hare by 4:15 pm.” Keep the rule that gave that time. The airline closes bag drop 45 minutes before departure, so moving the flight to 4:30 pm moves the deadline to 3:45 pm. If the only evidence were a message saying “by 4:15 pm”, the agent would need to check whether that time moves with the flight.

The answer changes from FEASIBLE to UNDETERMINED. The train misses bag drop by 15 minutes. A route taking at most 45 minutes could save both commitments. The agent should ask about a faster route. Saying there is none would require more evidence than the train timetable.

A preview changes nothing. Read the source, the FACT it outranks and both reports. After approval, use the digest from this preview for this proposal alone.

```sh
agloe apply "$work/trip.json" docs/walkthrough/earlier.json --expect DIGEST
agloe check "$work/trip.json"
```

A proposal is a JSON object with one or more nonempty lists of new records. Each list has the name it has in the FILE. A proposal may introduce a PLACE, an OPTION there and its FACTs together. Every id, time and attribution follows the FILE format. A change to either input, even to whitespace, needs a fresh preview.

Both commands take `--json`. A successful preview or write exits with 0, including when the TRIP needs attention. A refusal exits with 2. The `impact` section compares timing and known amounts and lists newly superseded FACTs. When no plan is shown, known payments remain visible and there is no total for purchases. Read both full reports before deciding. The JSON includes the proposal, the FILE revision, the digest to give to apply, both reports and whether anything was written. Keep these private. They can contain any detail in the FILE.

## When more than the journey time is unknown

Take a separate [afternoon at the museum](../../examples/flight-home/depends-on-the-cab.json). The visit ends at 3:30 pm and the flight leaves at 5 pm. Bag drop closes 45 minutes before departure. The FILE lists every route for that afternoon. The train takes an hour. A cab is the only other choice.

Suppose the agent has the name of the cab service but no evidence about pickup or reservations. Leave out the two FACTs `cab-time` and `cab-is-walk-up` in a practice copy. The report lists three things to find out together. It gives no time limit for the ride on its own.

The travelers have 45 minutes between leaving the museum and reaching bag drop at 4:15 pm. That is a limit on their entire journey. If pickup takes ten minutes, only 35 remain for the ride and the walk to the desk. Ask the operator whether both travelers can leave at 3:30, what they need to reserve and when they can reach the desk. Distinguish that calculation from a promise by the operator.

Once pickup at any time and access without a reservation are established, only duration is missing. The [report](../../examples/flight-home/depends-on-the-cab.expected.txt) now gives the limit. Try the three durations in separate previews with an immediate departure and no other time needed. Keep the assumptions out of the saved trip.

| Time from museum to desk | Arrival | Answer |
| --- | --- | --- |
| 44 minutes | 4:14 pm | FEASIBLE |
| 45 minutes | 4:15 pm | FEASIBLE |
| 46 minutes | 4:16 pm | INFEASIBLE |

With 46 minutes, a FILE that leaves other routes open can still be UNDETERMINED. Ask about those routes before giving up either commitment.

For a longer exercise, [follow four travelers through a change of lunch time and a higher hotel price](weekend/README.md).
