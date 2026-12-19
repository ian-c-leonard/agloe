# Could we pay for both rooms at once?

Go back to Wednesday morning in [the Friday room example](README.md). The second seller needs $90 before noon, Chicago time. The first hotel still has the $120. Try [changing the limit and the money available](https://agloe.ai/file/#two-charges) separately.

| Limit | Left under the limit | Cash available | What stops them from paying first? |
| --- | --- | --- | --- |
| $160 | $40 | $40 | Both the limit and the cash |
| $210 | $90 | $40 | The cash |
| $160 | $40 | $90 | The limit |
| $210 | $90 | $90 | Neither amount |

The COMPILER can check what both receipts would charge against either limit. The travelers say how much they have on hand. Neither amount tells us if the second room is still available. Both travelers must agree to the new payment and the cancellation, including which goes first.

## If a second receipt comes in

Use a practice copy. Suppose Alex and Sam found the extra $50 and the second seller confirmed their purchase at 11:30 am. Check the [second receipt](second.json) against the original stay. Then try it with [Alex’s proposed limit](limit.json). Use the digest from the limit preview for DIGEST.

```sh
room=docs/walkthrough/room
work=$(mktemp -d)
cp "$room/trip.json" "$work/trip.json"
agloe preview "$work/trip.json" "$room/second.json"
agloe preview "$work/trip.json" "$room/limit.json"
agloe apply "$work/trip.json" "$room/limit.json" --expect DIGEST
agloe preview "$work/trip.json" "$room/second.json"
```

With both receipts, the $160 cap makes the TRIP INFEASIBLE. The conflict names the two BOOKINGs and the cap. At $210 the TRIP is FEASIBLE. Both payments count even though the travelers only need one room. The preview leaves both reservations alone.

If the payment went through but the receipt is missing, check with the seller before paying again or giving up the original room. Once the new stay is secure, make sure the first hotel receives any agreed cancellation before 6 pm. If the hotel returns $100, the night costs $110. At 6 pm it keeps all $120 and the two charges cost $210. The cancellation terms alone give no date for a refund.
