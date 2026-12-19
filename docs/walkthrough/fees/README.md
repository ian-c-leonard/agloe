# Can Alex still cancel for free?

On Monday morning Alex could cancel Friday’s [room](../../../examples/the-room/a-change.json) for free. At [six on Wednesday evening](desk.json) the front desk confirms the time. Alex asks whether to move the stay or cancel it.

```sh
uv run agloe preview examples/the-room/a-change.json docs/walkthrough/fees/desk.json
```

> It now costs $189 to cancel. The hotel charges $25 to change the stay, plus any difference in price. Ask for the new rate before deciding. You still have the room.

Both reports say FEASIBLE. The proposal changes only the time used for the check. The hotel’s terms are the same throughout. The fee for a change starts at noon on Tuesday. The cancellation charge starts at six on Wednesday, including that minute.

The opening comparison gives both amounts before the records an agent proposes to add. The full reports show the terms in force on each side. The price for another night remains unknown. Nothing here instructs the hotel to act.
