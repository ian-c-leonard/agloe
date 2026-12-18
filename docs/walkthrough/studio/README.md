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

> Sam can still go on Saturday. The studio checked one place. Ask whether Jo can join Sam and whether both can walk in free at ten. If Jo cannot join, go back to both travelers before dropping the shared plan.

## Jo has no pass

Jo says, “I don’t have a pass. I can only go if it’s free.” Ask the studio whether Jo can join Sam at ten free of charge, including any registration needed and when to arrange it. A question just about walking in could miss a free reservation.

Try a separate [reply about registration](register.json) against the original FILE.

```sh
agloe preview trip.json register.json
```

The studio confirms Sam’s registration. The last free place still requires signing up before noon on Friday. Check the plan and the rights together. Both travelers fit, Sam has a place and Jo still needs one. Ask Jo before registering. From noon, check availability again. Before relying on the deadline, read the time the report actually used. A later clock reading with no evidence level can lose to Thursday’s confirmed one.

If Jo had said “I won’t register”, this route would fail Jo’s condition even with a FEASIBLE timetable. Keep the refusal with its source. The studio requires everyone to register. Go back to both travelers before changing the shared plan.
