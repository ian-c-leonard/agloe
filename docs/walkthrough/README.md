# The flight leaves half an hour earlier

Alex and Sam have museum tickets and a flight home. The museum visit ends at 3 pm. The train takes an hour and bag drop closes 45 minutes before departure. They have 15 minutes to spare.

On May 9 at 10 am in Chicago, Alex reads a notice from the airline. “Flight home now departs at 4:30 pm on May 15.” The agent checks the flight, date and time zone against the FILE and proposes [one FACT](earlier.json). Both travelers still intend to fly. Neither has cancelled a ticket.

Run this in a fresh directory with a copy of the example, or from the repository as shown.

```sh
work=$(mktemp -d)
cp examples/flight-home/works.json "$work/trip.json"
agloe preview "$work/trip.json" docs/walkthrough/earlier.json
```

The answer changes from FEASIBLE to UNDETERMINED. The train misses bag drop by 15 minutes. A route taking at most 45 minutes could save both commitments. The agent should ask about a faster route. Saying there is none would require more evidence than the train timetable.

A preview changes nothing. Read the source, the FACT it outranks and both reports. After approval, use the digest from this preview for this proposal alone.

```sh
agloe apply "$work/trip.json" docs/walkthrough/earlier.json --expect DIGEST
agloe check "$work/trip.json"
```

Try the same notice with [a visit that ends at 3:30 and a cab of unknown duration](../../examples/flight-home/depends-on-the-cab.json). The answer stays UNDETERMINED. The question at the top of the preview changes. Could the cab get them to bag drop in 45 minutes? Now it has to do it in 15.

When a TRIP or a VARIANT depends on one missing time with a known limit, the preview gives that question beside the answer. Several conditions can depend on each other or on when you decide. Read those together in the full report.

Try [Alex’s dinner before the show](../../examples/a-must/depends-on-the-menu.json). The pizzeria would make Alex late. The tavern leaves time for the show. On a practice copy, add [Alex’s refusal to eat at the counter](table.json) and preview [the tavern’s reply](pizza.json).

```sh
d=docs/walkthrough
work=$(mktemp -d)
cp examples/a-must/depends-on-the-menu.json "$work/trip.json"
uv run agloe preview "$work/trip.json" "$d/table.json"
uv run agloe apply "$work/trip.json" "$d/table.json" --expect DIGEST
uv run agloe preview "$work/trip.json" "$d/pizza.json"
```

Use the digest from the first preview for DIGEST. Both sides of the second preview say UNDETERMINED. The tavern serves deep-dish pizza. Will Alex have to eat at the counter? Given one chance to ask, check both together. “Can I order deep-dish at seven on Friday and sit somewhere other than the counter?”

When the report gives one case with no time limit and every condition concerns which WANTs the OPTIONs SATISFY, the preview shows those checks together. This gives one way the plan could work. More evidence could turn up others. Read alternatives and any deadlines in the full report.

A proposal is a JSON object with one or more nonempty lists of new records. Each list has the name it has in the FILE. A proposal may introduce a PLACE, an OPTION there and its FACTs together. Every id, time and attribution follows the FILE format. A change to either input, even to whitespace, needs a fresh preview.

Both commands take `--json`. A successful preview or write exits with 0, including when the TRIP needs attention. A refusal exits with 2. The `impact` section compares timing and known amounts and lists newly superseded FACTs. When no plan is shown, known payments remain visible and there is no total for purchases. Read both full reports before deciding. The JSON includes the proposal, the FILE revision, the digest to give to apply, both reports and whether anything was written. Keep these private. They can contain any detail in the FILE.

For a longer exercise, [follow four travelers through a change of lunch time and a higher hotel price](weekend/README.md).
