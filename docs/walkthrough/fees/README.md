# Can Alex still cancel for free?

On Monday morning Alex could cancel Friday’s [room](../../../examples/the-room/a-change.json) for free. At [six on Wednesday evening](desk.json) the front desk confirms the time. Alex asks whether to move the stay or cancel it.

```sh
uv run agloe preview examples/the-room/a-change.json docs/walkthrough/fees/desk.json
```

> It now costs $189 to cancel. The hotel charges $25 to change the stay, plus any difference in price. Ask for the new rate before deciding. You still have the room.

Both reports say FEASIBLE. The proposal changes only the time used for the check. The hotel’s terms are the same throughout. The fee for a change starts at noon on Tuesday. The cancellation charge starts at six on Wednesday, including that minute.

The opening comparison gives both amounts before the records an agent proposes to add. The full reports show the terms in force on each side. The price for another night remains unknown. Nothing here instructs the hotel to act.

## The desk calls back

At 6:10 the desk sends [a correction](terms.json). To follow along, add the FACT from the first proposal to a practice copy and preview this one against the copy. The desk says the cancellation charge at six was $95. The report uses six on both sides. The time of the message tells us when Alex learned the terms. The earlier record put it at $189. Both describe the same Friday stay according to the desk. A second record for the same night could also be a second room, so the preview names the two BOOKINGs separately.

The correction replaces the whole record. It leaves out the fee for a change. Check with the hotel before counting on the $25 fee. Keep the question of any payment or refund separate.

## Can the decision wait until ten?

In [another reservation](../../../examples/the-room/two-days-before-the-night.json), the hotel charges $189 to cancel from two days before the stay starts. Alex can decide at ten on Wednesday evening if the stay starts at 11:30 pm on Friday. On Monday the desk [confirms an earlier start](check-in.json).

```sh
uv run agloe preview examples/the-room/two-days-before-the-night.json docs/walkthrough/fees/check-in.json
```

> It’s still free to cancel. Decide before 9:30 pm Wednesday, Chicago time. That’s when the $189 charge begins. Waiting until ten would cost you the free cancellation.

Both plans work. The change to Friday brings Wednesday’s DEADLINE forward by two hours. The desk has confirmed a time. Alex still has the room.
