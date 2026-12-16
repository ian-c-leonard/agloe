# 0050. A purchase says whose cost it is

- **Status:** Accepted
- **Date:** 2026-12-10
- **Decided by:** Ian Leonard, that every purchase says who pays for it and whose cost it is, with each PERSON's share where it is shared, that a limit or a preference about money can count what one PERSON's things cost whichever card paid, and that Agloe assumes no split: where a shared cost has none, nobody knows each share, and the report asks for it. How a FILE writes a split, whose cost a purchase is where it states none, and how a cap names a PERSON were settled by Claude, under his rule that a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Jo says: "I've got 275 euros for everything, including my share of the room. I really can't go over." The room is 300 euros for three, split evenly, and Alex's card pays for it. A FILE can say which BUDGET paid and which PERSON paid, and a cap limits what one BUDGET pays. It cannot say whose cost the room is. An agent can give each traveler a BUDGET and write a payment of 100 euros from each, but that says something false about the card. And a cap on a BUDGET that lists several PERSONs lets a plan put Jo's lunch on Alex's card: Jo's cap looks kept while Jo is over.

## Options considered

1. **A split is a DECISION.** Who bears a cost is something the PERSONs agree, not something a seller says, so it is written like the other DECISIONs, with who made it and when. One split can be for one purchase, a BOOKING or the places of an OFFER, or for every purchase. It says "evenly" among the PERSONs the purchase is for, or names PERSONs and their parts.
2. **A split written on the BOOKING and the OFFER.** It would sit beside the payments. But an OFFER is what a seller proposes, and "we split everything evenly" would have to be repeated on every record.
3. **One BUDGET for each PERSON, with a payment from each,** as now. It needs no new format, but every shared purchase then misstates whose card paid, and a place still to buy cannot be split.

What similar tools do: Splitwise and Tricount record each expense with who paid and how it splits, equally, by exact amounts, by percentages or by shares, and each person's total comes from that. Expense tools keep "paid by" apart from "charged to". Accounting keeps the account that pays apart from where the cost is allocated.

## Decision

Option 1.

```json
{"id": "split-evenly", "split": {"evenly": true}, "by": "alex", "at": "2027-04-13T10:05:00+01:00[Europe/Lisbon]"}
{"id": "sam-bears-the-room", "split": {"of": "room-booking", "parts": [{"person": "sam", "parts": 1}]}, "by": "sam", "at": "2027-04-13T10:06:00+01:00[Europe/Lisbon]"}
{"id": "jo-limit", "person": "jo", "spend_at_most": {"amount": "275.00", "currency": "EUR"}, "by": "jo", "at": "2027-04-13T10:07:00+01:00[Europe/Lisbon]"}
```

- **Who pays.** As before: a BOOKING's payments can name the BUDGET and the PERSON who paid, and the plan chooses the BUDGET for a place still to buy.
- **Whose cost.** A split names what it is `of`: a BOOKING, or an OFFER, for each place of it that a plan buys. A split that names nothing is for every purchase that no split of its own names. `evenly` shares the price equally among the PERSONs the purchase is for: those a BOOKING covers, or those who share a place of the OFFER in the plan. `parts` names PERSONs and their parts instead, each a whole number from 1 to 1000, and they bear the price in proportion: two parts to one is two thirds. A part can be for a PERSON the purchase is not for, such as a parent who pays for a child's ticket as their own cost. A FILE holds at most one split for each record and one for every purchase. A newer one names the one it replaces.
- **Without a split.** A purchase for one PERSON alone is that PERSON's cost. A PERSON a purchase is not for bears none of it. A purchase for several PERSONs, or for an OBJECT too, leaves each of its PERSONs' share unknown, from nothing to the whole of it, and one for no PERSON leaves every PERSON's share unknown. Agloe assumes no split.
- **What counts.** A share is of what a payment counts for, so a payment from none of the FILE's BUDGETs counts for nothing, as for a cap on a BUDGET. A payment whose BUDGET nobody knows might have come from none of them, so it counts in full in the worst case and for nothing where that unknown FACT turns out well. Whose cost a payment is never depends on whose card paid.
- **Another right.** A PERSON can keep sharing a purchase when they have another right, including a BOOKING. Using that right could put another PERSON over their cap. Keeping the purchase never refunds any payment.
- **A limit.** A cap can name a PERSON in place of a BUDGET: the TRIP spends at most so much of what is that PERSON's cost, in one currency, with what is already paid, whichever BUDGET pays. A FILE holds at most one cap for a PERSON and a currency. Where a share is unknown, the cap can be shown to hold only where it holds with the whole of it.
- **A preference.** A WANT to spend less can count, for each of its holders, what is their own cost in its scope, as a WANT that counts or a WANT for less time counts for each holder.
- **The report.** A cap on a PERSON has its row, as one on a BUDGET has, and the row names each BOOKING that it counts in full because nobody has said how it splits. Where the answer turns on a split that nobody has stated, the report asks for it, as for any unknown FACT.

## Consequences

- The format gains the DECISION `split`, `person` in a cap, and `own` in a WANT to spend less.
- An agent no longer needs a BUDGET for each PERSON to keep one PERSON's spending under an amount. A BUDGET is where the money comes from, and a split is whose cost it is.
- The first slice builds splits and a cap on a PERSON in both checkers and the report. The WANT to spend less of one's own and the view follow.
