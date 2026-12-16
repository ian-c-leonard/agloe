# 0019. An OFFER can say when it goes on sale

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

An OFFER can say until when its places can be bought, and a report lists that time among the DEADLINEs. It cannot say from when. Many places go on sale at a known time: museum tickets on the 10th of the month before, a restaurant's bookings thirty days ahead, a ferry's summer timetable in March. Where such places are scarce, the time they go on sale is the time to act, and an agent that plans by keeping the TRIP open waits for exactly that time.

Without it, a FILE holds such an OFFER as if its places could be bought now. The time they go on sale lives in an agent's notes, where no report can read it and no DEADLINE shows it.

## The example

Kai visits the Ghibli Museum on 12 April. Tickets for April go on sale at 10:00 on 10 March, Tokyo time, and sell out within a day. A planner that keeps the date in its notes has to remember to ask Kai the day before, and no report shows it.

## Options considered

1. **An OFFER states when it goes on sale,** as `opens`, beside `expires`. Its places can be bought from that time, and not before it. A report lists the time among the DEADLINEs, in the order of time: from then, its places can be bought, at its price.
2. **A FACT of its own about when an OFFER goes on sale.** It holds one time in another record, names the OFFER, and says nothing more.
3. **A DECISION with a date that a PERSON sets.** The vocabulary allows a DEADLINE that a PERSON sets, but this time is the seller's, not a PERSON's choice.
4. **Nothing new.** The time stays in notes.

## Decision

Option 1. The Ghibli OFFER states `"opens": "2027-03-10T10:00:00+09:00[Asia/Tokyo]"`. An OFFER that states both times goes on sale before it expires.

- **Purchase by first use.** The right must be obtainable by the start of the first OPTION that uses it. Buying at that instant is possible if the sale is open and has not expired. Use the time now where the FILE states it. The due date of a payment is separate. Where the FILE states no time now, or one before the OFFER goes on sale, the WARNING says from which time the place can be bought, as it says before which time.
- **It is listed with the DEADLINEs.** Where the FILE states the time now, an OFFER that goes on sale later is listed at that time. Where it states none, every OFFER that states when it goes on sale is listed: nobody knows whether it has. Once the time now has reached it, it is not listed. The report as JSON gives it as a DEADLINE of the kind `opening`.
- **It is a time like any other.** `opens` takes every form that a time in the FILE takes, as `expires` does.

## Consequences

- The format gains `opens` on an OFFER, a time as `expires` is.
- The COMPILER's report lists each OFFER that goes on sale later among the DEADLINEs, in words and as JSON, with what begins: the chance to buy its places, at its price. The words of the OFFER say from when its places can be bought.
- Both checkers test purchase timing. A Saturday visit cannot use a ticket first sold on Sunday.
- The planning skill points at it: the time an OFFER goes on sale is a time when a scarce place forces a choice.
