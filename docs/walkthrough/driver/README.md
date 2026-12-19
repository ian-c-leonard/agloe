# Is Sam still coming?

Alex and Sam plan to drive to the dunes together on Saturday. The [FILE](../../../examples/a-driver/the-driver-comes-along.json) commits Alex to both drives. The car has a manual gearbox. The only driver the FILE can count on is Sam, so the plan shows both of them.

On Monday [Alex confirms they can drive the car too](alex.json). Try that correction and [ask about going together](together.json) in the same preview.

```sh
d=docs/walkthrough/driver
agloe preview examples/a-driver/the-driver-comes-along.json "$d/alex.json" \
  --variant "$(cat "$d/together.json")"
```

| Plans shown | Before | After |
| --- | --- | --- |
| Out at 8 am and back at 11 am | Alex and Sam | Alex |
| With Sam on both drives | Alex and Sam | Alex and Sam |

All four answers are FEASIBLE. Nobody changed the hours. Alex’s correction tells us who could drive. It says nothing about whether Sam wants to stay behind.

> You can still go together at eight and drive back at eleven. Either of you can drive. I’ve kept Sam in the plan you asked me to check.

If Sam came only from the first calculation, a planner could instead ask whether Sam wants to come. Compare the two `itinerary` lists with the message the travelers saw. A PIN in a VARIANT lets you try their plan without making a new commitment.

## What if the two of them need a third person?

Start from the original FILE again. [Sam can only drive an automatic and Jo can drive a manual](jo.json). Ask the same question.

```sh
d=docs/walkthrough/driver
agloe preview examples/a-driver/the-driver-comes-along.json "$d/jo.json" \
  --variant "$(cat "$d/together.json")"
```

Both answers still say FEASIBLE. The TRIP shows Alex and Jo. The VARIANT shows Alex, Sam and Jo. The PINs require Sam to come and allow others to join. Only Jo meets the driving requirement. Nobody has asked Jo to drive.

> For the two of you to take this car, you’d need Jo to come and drive both ways. Can Jo do that? Otherwise I’d check for an automatic before counting on the drive.
