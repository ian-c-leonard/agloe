# Can Alex take a call at the gate?

Start from [the original 5 pm flight](../../examples/flight-home/works.json). The train gets Alex and Sam to the airport at 4 pm, fifteen minutes before bag drop closes. They expect to be at the gate by 4:30. Alex has been offered a fifteen-minute call then. The airline requires both travelers to board at 4:40 and stay aboard. Alex cannot take the call while boarding.

The question to answer is whether Alex can do both. The access cutoff on the flight checks when Alex reached the airport. A call there leaves that arrival unchanged. [CONSTRAINTs 4 and 5](../../spec/rules.md) check different things.

[Add the call and boarding](boarding.json) to a practice copy. Neither is a DECISION. Ask about them together so the COMPILER has to include both. Boarding uses the existing flight ticket and has no separate admission requirement. The FILE treats the airport as one PLACE. Allow separately for getting to the gate.

```sh
work=$(mktemp -d)
cp examples/flight-home/works.json "$work/trip.json"
agloe preview "$work/trip.json" docs/walkthrough/boarding.json
agloe apply "$work/trip.json" docs/walkthrough/boarding.json --expect DIGEST
agloe check "$work/trip.json" \
  --variant '{"id":"call-alone","name":"Call","pins":[{"id":"take","lock":"call","persons":["alex"]}]}' \
  --variant '{"id":"together","name":"Call and board","pins":[{"id":"pick-up","lock":"call","persons":["alex"]},{"id":"on-board","lock":"board","persons":["alex","sam"]}]}'
```

Use the digest from the preview in place of DIGEST. The first VARIANT is a control. It comes back FEASIBLE because the question leaves out boarding. The second is INFEASIBLE. The call would run five minutes into boarding.

Decline the 4:30 slot. A call at 4:25 would end exactly as boarding starts. Check whether Alex can be at the gate by then and whether a call with no time to spare would work. Keep boarding in every alternative you offer.
