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

## Can both guests wait?

Consider a different [Friday stay](singles.json). Jo and Lee each need a single room for a field course. On Wednesday the organizer will tell them at 1 pm whether the course is going ahead. They have $200 available in all. They would risk paying for one room before they hear, if necessary. They want to decide together before anyone pays.

At 9 am the lodge has two singles for $90 each through the course office. Payment must arrive before noon. Reception has a separate single for $110 until 5 pm. Nobody will hold a room. All times are in Chicago.

> Either of you could take the last room, but you can’t both count on it. If you’re willing to risk $90, agree whose room to pay for through the course office before noon. Ask about refunds first. At 1 pm, if the course goes ahead, check that reception still has the other room and pay before 5 pm. You’d spend the full $200. If the room goes, you could be left with one paid room and nowhere for the other person to stay.

Try both proposals against the same FILE. Each assumes it is 1 pm and reception still has its room. One asks what happens if [both wait](wait.json). The other supposes [Jo paid before noon](one-paid.json).

```sh
room=docs/walkthrough/room
agloe preview "$room/singles.json" "$room/wait.json"
agloe preview "$room/singles.json" "$room/one-paid.json"
```

The first preview leaves the stay UNDETERMINED. Look at the two cases. A room for Jo would let Lee take the one at reception. A room for Lee would let Jo take it. Neither case gives both guests a place yet. The second preview is FEASIBLE with $90 paid and $110 still to buy. The booking for Jo is an assumption on the practice copy. Keep it out of the travelers’ FILE. The FILE checks the rooms. The call from the organizer and how much the guests would risk belong in the handover.

Try giving reception two singles. The pair would still need $220 to wait for both. Check the places and the money together each time.
