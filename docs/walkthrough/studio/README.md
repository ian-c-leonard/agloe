# Can Jo join Sam?

The studio says, “I checked Saturday’s 10 am session for Sam. Sam can walk in free. I haven’t checked a second place.” Jo wants to join. The two travelers decide to attend together. Their LOCK says who should be there. It secures no places.

Keep [the studio’s reply](trip.json) with its time and the traveler it covers. Leave general access open. A FACT saying nobody needs a right applies to everyone in this OPTION. Writing “Sam only” in the source would still let Jo in.

Try [a guess](suppose.json) and [a new reply](reply.json) separately.

```sh
cd docs/walkthrough/studio
agloe check trip.json
agloe preview trip.json suppose.json
agloe preview trip.json reply.json
```

The first check says UNDETERMINED. Both previews say FEASIBLE. In the first, an assumption is doing the work. The report asks you to verify it. Leave that proposal out of the FILE. The second has a reply that covers both people at the same time. Neither preview changes the FILE.

The next planner needs the distinction even if the studio never replies.

> Sam can still go on Saturday. The studio checked one place. Ask the studio, “Can Sam and Jo both take part at ten on Saturday? What would each of us need to arrange or pay, and by when?” If Jo cannot join, go back to both travelers before dropping the shared plan.

## Both have receipts

Try a different reply to the original question. The studio sends [two receipts](receipts.json). Both travelers can walk straight in. Sam’s place was free. Jo paid $12. Jo’s receipt says “non-refundable.”

```sh
agloe preview trip.json receipts.json --json
```

Check the two rights in the ITINERARY. Sam’s receipt states zero in `paid`. Without the amount, the report would list the cost under `money.not_stated`. The studio has said nothing about whether it accepts a cancellation from Jo. Keep “non-refundable” with the source and leave Jo’s `cancelling` out. With the time of the check in the FILE, the report lists both BOOKINGs under `no_terms_for_cancelling`.

If Jo can’t come, ask the studio whether it will take the place back. The answer matters if someone else is waiting to get in. A seller can accept a cancellation and keep the $12. It can also refuse the cancellation and keep Jo’s place.

## Jo has no pass

Start again from the original question. Jo says, “I don’t have a pass. I can only go if it’s free.” Ask the studio whether Jo can join Sam at ten free of charge, including any registration needed and when to arrange it. The studio could truthfully say “no” to a question about walking in and still have a free place for Jo.

> Can Jo take part with Sam at ten on Saturday for free? If so, what does Jo need to do, and by when?

If Jo has also said “I won’t register,” include that condition. A free place that requires registration no longer answers Jo’s request.

Try a separate [reply about registration](register.json) against the original FILE.

```sh
agloe preview trip.json register.json
```

The studio confirms Sam’s registration. The last free place still requires signing up before noon on Friday. Check the plan and the rights together. Both travelers fit, Sam has a place and Jo still needs one. Ask Jo before registering. From noon, check availability again. Before relying on the deadline, read the time the report actually used. A later clock reading with no evidence level can lose to Thursday’s confirmed one.

If Jo had said “I won’t register”, this route would fail Jo’s condition even with a FEASIBLE timetable. Keep the refusal with its source. The studio requires everyone to register. Go back to both travelers before changing the shared plan.
