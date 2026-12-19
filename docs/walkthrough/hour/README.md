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

## What if it takes 76 minutes?

Start with [the estimate](../../../examples/flight-home/works-on-an-estimate.json) on its own. Compare [a guess](slower.json) with [a rehearsal that sets aside the estimate](try-slower.json). Both fix the start at three. The PIN alone would let the train run at a different time. Keep both proposals out of the FILE.

```sh
trip=examples/flight-home/works-on-an-estimate.json
d=docs/walkthrough/hour
ride='{"id":"train","name":"Both on the train","pins":[{"id":"ride","lock":"blue-line","persons":["alex","sam"]}]}'
agloe preview "$trip" "$d/slower.json" --variant "$ride"
agloe preview "$trip" "$d/try-slower.json" --variant "$ride"
```

The first preview still says FEASIBLE. It sets the proposed 76 minutes aside because Sam’s estimate outranks an assumption. Look at the train’s arrival. It still says four.

The second preview explicitly replaces the estimate for this question alone. The train would reach the airport at 4:16. That misses bag drop by a minute. The VARIANT is INFEASIBLE. The TRIP stays open because some other ride might work. Neither preview says how long the actual ride will take.
