# Two tickets for one evening

Alex and Sam want to see Saturn through the telescope on Friday. If the sky clouds over, they’d rather see the planetarium show. The roof stays open either way. The local forecast they trust comes on Thursday at nine in the morning. Can they wait for it?

> You can wait to choose where to go if you’re willing to spend $60 in all. Keep the $44 roof booking. If you both agree, Alex can buy two $8 dome tickets online before 4:30 pm Wednesday, Chicago time. You’ll have $2 left. By Thursday neither pair will be refundable.

The [observatory](trip.json) expressly allows visitors to own tickets to both. There’s no free hold. The seller asks them to release the unused pair once they decide. Either event takes the whole hour from eight to nine. They want to go together.

## What waiting costs

| Decision | Total spent | What they give up |
| --- | ---: | --- |
| Keep just the roof | $44 | No dome tickets if the sky clouds over |
| Switch to the dome | $16 | No telescope if it clears |
| Buy the backup and decide on Thursday | $60 | $16 extra if they use the roof, $44 extra if they use the dome |

For an outright switch, get both travelers’ agreement to cancel as well. Secure both dome seats first. Alex must get the cancellation to the roof desk before 5 pm Wednesday for the full $44 back. The switch still takes $60 up front. No refund has been received.

With a $59 limit, the travelers would be a dollar short while both charges stand. Ask the observatory if it can exchange the tickets. Checking whether two seats are still on sale gives no assurance they’ll still be there after the cancellation. Ask Alex and Sam whether they’d risk missing both events before suggesting that order.

## Check the choice

Run this from the repository root. The [rehearsal](wait.json) assumes Alex bought the backup on Wednesday and woke up on Thursday holding both pairs. Keep it separate from the actual trip.

```sh
day=docs/walkthrough/stars
uv run agloe preview "$day/trip.json" "$day/wait.json" \
  --variant "$(cat "$day/roof.json")" --variant "$(cat "$day/dome.json")" \
  --variant "$(cat "$day/both.json")"
```

On Thursday either visit works. Both visits together are INFEASIBLE. Look at the payments in each report. Both pairs still count whichever visit they use. The forecast, the sellers’ permission and the decision to spend the extra money come from outside the check.
