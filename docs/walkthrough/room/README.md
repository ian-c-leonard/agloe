# Can we take the cheaper room?

“Keep your Friday room for now. You could save $10, but you’re $50 short of the new price today. The $90 price expires at noon on Wednesday, May 12, Chicago time. You both need to agree to a switch. If nothing changes, you still have the room and owe nothing more. From 6 pm that day, cancelling costs $120 instead of $20.”

## What the next planner gets

Alex and Sam set aside $160 in a shared fund and agree to spend no more than that. Alex asks the first planner to find the receipt for Friday night, May 14, 2027. The receipt confirms one $120 payment for both guests. The hotel keeps $20 if they cancel before 6 pm on May 12 and all $120 from then on.

At 9 am on May 12 Alex and Sam write, “We have $40 left to spend. Both of us must agree before anyone cancels or buys.” They forward a second seller’s quote of $90 for the same night at the same hotel for both guests. The seller requires payment in full before noon. The new room is not on hold. The hotel gives no refund method or timing. All times are in Chicago.

If the seller quotes a higher price for the same room after noon, [compare the two prices without counting the room twice](prices.md).

## What would make the switch possible?

- **Pay first.** Only $40 remains. Paying another $90 would take $210 in all, $50 over the limit.
- **Cancel first.** If $100 comes back, the night would cost $110 in the end, including the $20 the hotel keeps. At least $50 must come back into the same fund in time to pay before noon. Cancelling first could leave both travelers without a room.

Alex can ask the hotel how much would return to the shared fund and when it would be available. Sam can check whether the seller will hold the room until they can pay. They still need to agree on the switch and the order of the two steps. Finding the receipt gives no permission to cancel or buy.

## If they keep the room

On May 12 the travelers check the time again. Nobody has paid, cancelled or received a refund since the quote arrived. The original room still covers both guests.

| Chicago time | Second seller | Cost to cancel the original |
| --- | --- | --- |
| 9 am | $90 | $20 |
| Noon | Expired | $20 |
| 6 pm | Expired | $120 |

Each reading comes from a new confirmed FACT stating the time now. Check which FACT the report uses in `now`. A later estimate cannot displace a confirmed reading. The time a source arrived does not advance the clock on its own.

## Check the quote

Run from the repository root with the fictional [FILE](trip.json) and [quote](quote.json).

```sh
agloe preview docs/walkthrough/room/trip.json docs/walkthrough/room/quote.json
```

Both reports say FEASIBLE. The original BOOKING still covers both guests and leaves $40 under the cap. The OFFER adds an earlier DEADLINE. The COMPILER checks the stay they have. The fund balance comes from the travelers. The possible refund and the order of payments are questions for the planner.
