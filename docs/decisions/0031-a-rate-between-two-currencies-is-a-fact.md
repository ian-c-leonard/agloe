# 0031. A rate between two currencies is a FACT

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard, in the foundation: a WANT about cost names its currency, other currencies convert at an exchange rate recorded as a dated FACT, never a live lookup, and conversions affect SCORE only, never FEASIBLE. How a FILE writes such a FACT, and what a price counts for where no FACT states a rate, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Kai flies from Seattle on a fare in dollars and sleeps in Kyoto at an inn that charges in yen. Kai says: "Keep the whole trip cheap: 3,000 dollars is fine, 5,000 is too much." A WANT to spend less names one currency, and until now a price in another currency was not in its scope at all. So the inn did not count: a plan with the dearest inn spent as little as one with the cheapest.

[The foundation](../../spec/foundation.md) settles what should happen (G2): the yen price counts at an exchange rate, which the FILE records as a FACT with the time it was found out, and the rate changes no answer of the COMPILER. It does not say how a FILE writes a rate.

## Options considered

1. **A FACT that states what one of a currency is worth in another.** "One JPY is worth 0.006658 USD", found out at a time, from a source. A WANT to spend less in USD counts a yen price at it.
2. **A rate on the WANT itself.** The WANT would say at what rate it counts yen. But a rate is a fact about the world, found out at a time and from a source, and it changes. Two WANTs in dollars would each state it, and they could disagree.
3. **A rate that agloe looks up.** The foundation rules this out: the same FILE gives the same report on any day.

What similar formats do: the plain-text accounting formats Ledger and Beancount keep a price database of dated records, each saying what one unit of a commodity is worth in another on a date: `P 2027/04/01 JPY 0.006658 USD` in Ledger, `2027-04-01 price JPY 0.006658 USD` in Beancount. GnuCash keeps the same records, each with its source. A FACT already has the date it was found out and its source, so option 1 is that record.

## Decision

Option 1.

```json
{
  "id": "yen-in-dollars",
  "rate": {"from": "JPY", "to": "USD", "worth": "0.006658"},
  "at": "2027-03-01T09:00:00-08:00[America/Los_Angeles]",
  "source": {"url": "https://www.example.com/rates"}
}
```

- **Any two currencies.** A rate is between two units of the FILE, and a currency of the FILE is any such unit: `USD`, `JPY` or `AA-points`. So "one AA point is worth 0.012 USD" is a rate too, with the same shape. A PERSON's own sense of what a point is worth to them is not settled here: it may be a statement of that PERSON rather than a fact about the world.
- **What it counts.** A WANT to spend less in `to` counts an amount in `from` at the rate, exactly: a room for 20,000 JPY counts for 133.16 USD. That holds for the price of a place and for each payment of a BOOKING. An amount of nothing is nothing in every currency.
- **Where no FACT states a rate.** Nobody knows what the amount counts for, so nobody knows what the plan spends in that scope, as where nobody knows a price: the plan delivers nothing of the WANT. Where it is a payment of a BOOKING, every plan spends it alike, so plans are still compared by what else they spend, as [decision 0017](0017-a-want-can-be-about-an-amount.md) says. The OPTIMIZER's report says how much the best SCORE could rise by finding the rate out, as it does for a price.
- **One way only.** A rate from JPY into USD says nothing of USD into JPY. Beancount works out the other way too, as one over the rate. Agloe does not: one over 0.006658 has no end as a decimal, and agloe keeps every amount exact, as a FILE writes it. A bank's rates also differ by the way the money goes. Nor is a rate worked out from two others, through a third currency.
- **A FACT like any other.** Two FACTs about the rate from one currency into another are about the same thing: the one found out later outranks the other, and both stay in the FILE.
- **Nothing else converts.** A cap counts only its own currency, and no CONSTRAINT and no answer of the COMPILER turns on a rate. Amounts in different currencies are never added or compared anywhere else.

## Consequences

- The format gains a FACT with `rate`: `from`, `to` and `worth`, a decimal number above nothing with up to twelve digits after the point.
- A WANT to spend less counts every amount in its scope, each in its own currency or at a rate. A price in another currency with no rate now makes what a plan spends unknown, where before it counted for nothing.
- Both OPTIMIZERs count in a unit fine enough for every rate, and the solver hands a FILE whose amounts then grow too large to the OPTIMIZER that tries every plan.
- The OPTIMIZER's report can name a rate that nobody has stated as the question that could change a SCORE the most, and the report on the plan shown first relies on each rate that settles what it spends.
- A WANT to spend less in euros now counts a price in dollars too, once a FACT states a rate. A person who means only the euros in their pocket means what one BUDGET pays, and no decision makes that a scope of its own.
