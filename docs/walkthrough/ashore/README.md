# What would a second night on the island buy?

Jo, 7 May

> I want Sunday to myself. Coffee on the breakwater by eight, then see how I feel. Saturday is the last screening at the quay. If I can do both, I’ll sleep on the boat. I’d sleep better at the cottage, though.

Jo has three nights. Friday is at the inn in the city. Sunday is at the cottage. The host says Jo could stay Saturday night too. It would mean taking the afternoon boat and missing the film.

Start with [a bed each night](../../../examples/a-bed-each-night/the-boat-has-cabins.json). Compare [the film and a cabin](cabin.json) with [two nights ashore](cottage.json). Jo rates either night in the cottage ten for sleep and the cabin seven. Only the beds count toward the SCORE. Jo’s preference for the film if it leaves Sunday free is a WANT in words. Each report carries Jo’s message under `in_words` in JSON. Read it before recommending either plan.

| Saturday | Sunday morning | SCORE for the beds |
| --- | --- | --- |
| Film, then the night boat at ten | Arrive at 7 am | 90 |
| Afternoon boat, then the cottage | Up at 7 am | 100 |

Jo allows fifteen minutes from either the landing or the cottage to the breakwater. The second night buys a better bed. Jo can have coffee at 7:15 either way. Suggest the film and the cabin.

## Try the two arrangements

Use a practice copy. [The offer](offer.json) adds the screening, the afternoon boat and the extra night. The cinema lists the film from seven to nine on Saturday. The night boat leaves the same quay at ten. The island host will take bags from either boat.

For this comparison assume equal costs, space for Jo and no advance arrival. Check those assumptions before relying on it. The two VARIANTs ask what would work. Neither arrangement is booked.

```sh
story=docs/walkthrough/ashore
work=$(mktemp -d)
cp examples/a-bed-each-night/the-boat-has-cabins.json "$work/trip.json"
agloe preview "$work/trip.json" "$story/offer.json"
agloe apply "$work/trip.json" "$story/offer.json" --expect DIGEST
cabin=$(cat "$story/cabin.json")
cottage=$(cat "$story/cottage.json")
agloe check "$work/trip.json" --variant "$cabin" --variant "$cottage"
agloe optimize "$work/trip.json" --variant "$cabin" --variant "$cottage"
```

Replace DIGEST with the value from that preview. Read the times under each VARIANT in the check and the SCOREs under the same names in the ranking. The first plan in the ranking covers the whole FILE. It can leave out the film.

Repeat from the preview on the same copy with [the sailing notice](notice.json) in place of the offer. Use the new digest.

## The ferry company calls on 8 May

The night boat will dock at 8 am. Both arrangements still work. The SCOREs stay the same. Jo would reach the breakwater at 8:15.

> You can still see the film, but the earliest you’d get to the breakwater is 8:15. I’d take the afternoon boat and stay both nights at the cottage. Is the film worth moving coffee back a quarter of an hour?

Jo might happily have coffee at 8:15. Ask before switching. If eight matters, docking by 7:45 would bring the film back into play. If Jo wants to wake up on the island, even a seven o’clock arrival might miss the point.

The ITINERARIES show when Jo arrives or gets up. Allowing fifteen minutes to walk there is Jo’s estimate. The first two VARIANTs leave the walk out. Leave the day free.

## On Sunday the boat gets faster

Jo sends [a new request](landing.json). The host has shown Jo a little landing at the end of the cottage garden.

> I’d give up the film to have coffee down there in my dressing gown at seven, if I could have the place to myself. Otherwise I’d still take the film if I can have coffee on the breakwater by eight. Leave the rest of Sunday free.

The boat company now expects to dock at 7:25. Allowing fifteen minutes on foot puts Jo at the breakwater at 7:40 if Jo can step straight off. The host says the landing is on private property. Could anyone else use it at seven? That answer could change which boat Jo takes. Find out before Jo makes plans with a friend who might come to the film.

## On Monday a friend can come

The host confirms sole use. Then Jo’s friend gets the evening off. [Jo writes again](friend.json).

> I’d rather see the film with my friend than have the landing to myself. I still want coffee on the breakwater by eight. I told my friend we hope to go. Neither of us has a ticket. I’ll confirm with her and sort out the tickets. Keep Sunday free after that.

The boat still docks at 7:25. Passengers have to stay aboard for another 22 minutes. For this check the crossing ends when Jo can step ashore with the bags at 7:47. [Try the film with the walk](coffee.json) as well as the original film question.

Preview and apply `landing.json` and then `friend.json` on the same practice copy as above. Read each preview and use its own DIGEST. Then run the check with all three questions.

```sh
uv run agloe check "$work/trip.json" --variant "$cabin" --variant "$cottage" \
  --variant "$(cat "$story/coffee.json")"
```

The timing works for Jo’s film and cabin. Jo’s friend and the availability of seats still need checking. The film, cabin and walk together are INFEASIBLE at Jo’s estimated pace. The extra question tests a walk on the island that finishes by eight. It assumes Jo has coffee in hand. The report keeps the reason in Jo’s latest WANT in words. The older requests stay in the FILE.

> I’d hold off on promising your friend. You have thirteen minutes from stepping ashore. Your estimate of fifteen gets you there at 8:02. Could you make it with coffee in thirteen, or would two minutes later be fine? Otherwise I’d keep the cottage. Before buying, check both tickets, the cabin fare and when boarding closes after the film.

Even thirteen minutes leaves no spare time. Keep the estimate until Jo has a reason to change it.

## What did I tell my friend?

The harbor [shortens the wait](release.json) to nineteen minutes for this sailing. Preview that notice on the same copy.

```sh
uv run agloe preview "$work/trip.json" "$story/release.json" --variant "$(cat "$story/coffee.json")"
```

The coffee VARIANT changes from INFEASIBLE to FEASIBLE. Jo can step off at 7:44 and reach the breakwater at 7:59 on the estimate. There is one minute to spare.

Read Jo’s latest words before answering. Jo told the friend they were aiming to go. A note that says only “Jo will confirm” loses that detail. Keep who has heard what, who still needs to agree and who will speak next.

> You told her you were aiming for it. I’d let her know the film looks possible again. Check both tickets and the cabin before promising. You have one minute to spare in the morning if you can step off with coffee in hand.
