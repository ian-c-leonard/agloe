# One room, two prices

Take the [Friday room](README.md) with one more message. At 9 am on Wednesday the second seller says, “There’s one room for two. Pay $90 before noon. If it’s still here at noon, it’s $110 until 5 pm.” The first hotel still holds Alex and Sam’s paid room.

The second seller has described two chances to buy the same room. Two OFFERs in the FILE would let someone buy both. Even if one price expires when the next starts, a party of four could appear to fit by paying once before noon and once afterwards.

Keep the price that applies now in the FILE. Give the next planner both prices, their cutoffs and the condition that the room must still be available. Compare the [morning quote](quote.json) with [a possible noon reply](noon.json) on separate copies. Each preview starts from the same paid booking. The noon proposal explicitly replaces the time on the practice copy. An assumed clock alone would leave the confirmed 9 am clock in force.

```sh
room=docs/walkthrough/room
agloe preview "$room/trip.json" "$room/quote.json"
agloe preview "$room/trip.json" "$room/noon.json"
```

| If the second room is available | Before noon | At noon |
| --- | ---: | ---: |
| Price for the pair | $90 | $110 |
| More than the $40 on hand | $50 | $70 |
| Cost including the $20 cancellation fee if the first hotel receives notice before 6 pm | $110 | $130 |

In both reports the original BOOKING still covers Alex and Sam, and the second seller offers two places. Neither preview credits a refund. Waiting until noon loses the saving even if the room is still there. Keep the original booking.

If you already recorded the first quote, let it expire. Check availability again before acting. If the seller revises a live OFFER, have the new FACT replace it and update any COMPLETE list of rights that named it. Keep distinct rooms separate when the seller confirms both can be bought.
