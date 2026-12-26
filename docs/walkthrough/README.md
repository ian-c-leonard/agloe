# The flight leaves half an hour earlier

Alex and Sam have museum tickets and a flight home. The museum visit ends at 3 pm. The train takes an hour and bag drop closes 45 minutes before departure. They have 15 minutes to spare.

On May 9 at 10 am in Chicago, Alex reads a notice from the airline. “Flight home now departs at 4:30 pm on May 15.” The agent checks the flight, date and time zone against the FILE and proposes [one FACT](earlier.json). Both travelers still intend to fly. Neither has cancelled a ticket.

Run this in a fresh directory with a copy of the example, or from the repository as shown.

```sh
work=$(mktemp -d)
cp examples/flight-home/works.json "$work/trip.json"
agloe preview "$work/trip.json" docs/walkthrough/earlier.json
```

In the original ITINERARY the flight line says “Be at O'Hare by 4:15 pm.” Keep the rule that gave that time. The airline closes bag drop 45 minutes before departure, so moving the flight to 4:30 pm moves the deadline to 3:45 pm. If the only evidence were a message saying “by 4:15 pm”, the agent would need to check whether that time moves with the flight.

The answer changes from FEASIBLE to UNDETERMINED. The train misses bag drop by 15 minutes. A route taking at most 45 minutes could save both commitments. The agent should ask about a faster route. Saying there is none would require more evidence than the train timetable.

For a separate question about the original flight, [can Alex take a call at the gate?](boarding.md) Reaching the airport on time still leaves boarding to account for.

A preview changes nothing. Read the source, the FACT it outranks and both reports. After approval, use the digest from this preview for this proposal alone.

```sh
agloe apply "$work/trip.json" docs/walkthrough/earlier.json --expect DIGEST
agloe check "$work/trip.json"
```

A proposal is a JSON object with one or more nonempty lists of new records. Each list has the name it has in the FILE. A proposal may introduce a PLACE, an OPTION there and its FACTs together. Every id, time and attribution follows the FILE format. A change to either input, even to whitespace, needs a fresh preview.

Both commands take `--json`. A successful preview or write exits with 0, including when the TRIP needs attention. A refusal exits with 2. The `impact` section compares timing and known amounts and lists newly superseded FACTs. When no plan is shown, known payments remain visible and there is no total for purchases. Read both full reports before deciding. The JSON includes the proposal, the FILE revision, the digest to give to apply, both reports and whether anything was written. Keep these private. They can contain any detail in the FILE.

For a longer exercise, [follow four travelers through a change of lunch time and a higher hotel price](weekend/README.md).
