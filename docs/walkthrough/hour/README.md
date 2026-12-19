# Which hour did the office confirm?

Alex and Sam leave the museum at three. Their bags must reach the airline by 4:15. [Sam estimates an hour for the journey](../../../examples/flight-home/works-on-an-estimate.json). The [tour office confirms an hour](train.json), then [corrects its reply](visit.json). It can confirm only the length of the museum visit.

Try both messages in order on a copy. Use the digest from the first preview in place of DIGEST.

```sh
work=$(mktemp -d)
cp examples/flight-home/works-on-an-estimate.json "$work/trip.json"
d=docs/walkthrough/hour
agloe preview "$work/trip.json" "$d/train.json"
agloe apply "$work/trip.json" "$d/train.json" --expect DIGEST
agloe preview "$work/trip.json" "$d/visit.json"
```

The plans show the same times. The second preview brings back Sam’s estimate. The report asks the travelers to verify it.

> You still have 75 minutes to get from the museum to bag drop. The office was talking about the visit. Check the whole journey for that afternoon, including the walk inside the airport. The fifteen minutes to spare depend on Sam’s estimate.

If somebody forwards the first message again, check when the office sent it and what the correction covered. A later forward of the first reply gives you no new evidence about the train.
