# 0052. A payment can be still to pay

- **Status:** Accepted
- **Date:** 2026-12-10
- **Decided by:** Ian Leonard, that a payment of a BOOKING can carry one time at which it is due, a moment or a length of time before or after another moment of the FILE, which says that it is not paid yet, that it counts as every payment does, and that the report lists it as still to pay and when. How the report words it was settled by Claude, under his rule that a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Sam books a guesthouse room and pays at the desk on arrival. Kim pays a deposit of 50 euros now and the other 150 at check-in. A FILE can already say most of this: the BOOKING secures the room, and its payments state the price, the BUDGET it comes from and who pays. What it cannot say is that some of that money has not changed hands yet, and when it will. So a report lists the room as paid, the travelers' running totals read as spent money, and nobody is reminded that 150 euros are due on Friday evening.

## Options considered

1. **One optional time on a payment.** A payment is paid already unless it says when it is due. The time is written as any other time of the FILE: a moment, or a length of time before or after the start or the end of an OPTION, such as "when the stay starts". Nothing else about the payment changes.
2. **A new kind of record for money owed.** It would repeat the amount, the currency, the BUDGET and the PERSON that a payment already states, and two records could disagree about one price.
3. **An OFFER that says it is paid on arrival.** An OFFER is what a seller proposes, and many sellers take either. What matters to the travelers is what they agreed, and that is the BOOKING.

What similar tools do: a hotel confirmation shows the total and the amount "due at the property"; expense and accounting tools keep a payable apart from a payment made, with its due date.

## Decision

Option 1.

```json
{"id": "room", "booking": {"options": ["night"], "covers": ["alex"], "paid": [{"amount": "189.00", "currency": "USD", "by": "alex", "due": {"length": "PT0S", "after": "start", "of": "night"}}]}, "at": "2027-05-02T09:07:00-05:00[America/Chicago]"}
```

- **What it says.** `due` says that the payment is still to pay, and when. Left out, the payment is paid already. A deposit is one payment, and the rest is another with its time.
- **The time.** A moment, or a length of time before or after the start or the end of an OPTION, as the FILE writes any time that counts from another moment. It does not count from the purchase: that is only for a seller's terms. Where the FILE does not fix the moment it counts from, nobody knows the time yet, and the report says so.
- **What counts.** A payment that is still to pay counts as one that is paid, wherever a payment counts: toward a cap, in each PERSON's share and in what a plan spends. The money is committed either way.
- **The report.** It gives each payment that is still to pay with its time, and who pays it. The money of the plan has a sum of what is still to pay beside what is paid, with the BOOKINGs it is owed on. A cap's row gives what is still to pay apart from what is paid, and a cap on a PERSON says that its sum holds both.

## Consequences

- The format gains `due` on a payment. The report as JSON gains `due` on each payment, null where it is paid, and `to_pay` in each currency's sums and in each cap's row.
- An agent can write "pay at the hotel" as it is, and a report reminds the travelers what they still have to pay, and when.
