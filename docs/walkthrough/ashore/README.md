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

The ITINERARIES show when Jo arrives or gets up. Allowing fifteen minutes to walk there is Jo’s estimate. The COMPILER checks neither that walk nor Jo’s idea of a good Sunday. Leave the day free.
