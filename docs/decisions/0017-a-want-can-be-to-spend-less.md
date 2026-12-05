# 0017. A WANT can be to spend less

- **Status:** Proposed
- **Date:** 2026-12-05
- **Decided by:** Ian Leonard, with the plan for WANTs that measure an amount

## Context

The foundation says that money is a WANT like any other (G2): "keep the trip cheap", ranked beside seeing Iona or a good dinner, with what cheap means in the PERSON's own amounts. A FILE cannot say that today. It can cap what the TRIP spends from a BUDGET, and a cap is a group's DECISION that a plan keeps or breaks. Nothing in a FILE says that, of two plans that work, the cheaper one is better for somebody.

So the OPTIMIZER cannot tell two plans apart by their price. Where two OFFERs sell the same seat, one dearer than the other, both checkers show whichever the fixed rule finds first, and nothing in the report says that the other costs less.

## The example

Kai flies from Seattle to Tokyo in April. Two OFFERs sell a seat on the same flight, one for 980 dollars and one for 860, and the dearer one comes first in the FILE. Kai says: "Just get me a cheap flight. Under 900 is fine, over 1,200 is too much. I'll splurge on the sushi."

## Options considered

1. **A WANT about the whole ITINERARY that measures what a plan spends.** It names a currency, what it adds up, and two amounts of the PERSON's own: what is fine and what is too much. It can be a like, ranked like any other WANT.
2. **A setting of the OPTIMIZER,** such as "prefer cheaper plans". It holds for everybody alike, nobody ranks it against anything else, and it is not something a PERSON says.
3. **A general language of tests over a plan,** such as "the sum of the prices of the purchases for flights is less than 900". It can say anything, so the OPTIMIZER cannot know how to weigh what it says, and a person never says it that way.

## Decision

Option 1, as `spends` in the `itinerary` of a WANT, beside `ends_at`, `at_most` and `shares_with`:

```json
{
  "id": "cheap-flight",
  "name": "a cheap flight",
  "itinerary": {"spends": {"currency": "USD", "on": "flight", "fine": "900", "too_much": "1200"}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **What it adds up.** The WANT says what it adds up, and Agloe picks no default. Without `on`, it is everything the TRIP buys. With `on`, it is what is bought for the OPTIONs that might SATISFY the WANT it names: here, the flight. An OPTION might SATISFY it where a FACT says that it does, or where no FACT says whether it does and the FILE does not state every OPTION that does. So the scope depends on the FILE alone, and not on what turns out true. Each purchase counts once, also where several PERSONs share it. What one PERSON pays is a third scope, with its own slice.
- **What it counts.** A plan spends the price of each BOOKING in the scope, paid already or not, and the price of each place of an OFFER that it buys in the scope. So "under 900 is fine" holds for the flight already booked as much as for the one still to buy.
- **What it delivers.** 10 where the plan spends what is fine or less, 0 where it spends what is too much or more, and in between, the share of the way from too much down to fine: 860 dollars of a 900 to 1,200 range delivers 10, and 1,050 delivers 5. That share is its DEGREE OF SATISFACTION, and it is not always a whole number.
- **A like only.** It can be a like or at 0 for a holder. A hard limit on what a TRIP spends stays a cap. Spending more is never a must, and nobody wants to spend more.
- **One currency.** A WANT names one currency, and a price in another currency is not in it. Converting a price, at an exchange rate stated as a dated FACT or at a value a PERSON states for a point, is a slice of its own.
- **What nobody knows.** Where the scope holds a purchase whose price nobody knows, nobody knows what the plan spends there, and the plan delivers nothing of the WANT. So the plan is sure of no more than the FILE supports, as for any WANT. An amount is less than what nobody knows, so a plan that buys a seat at a known price comes before one that buys the same seat at a price nobody knows.
- **Which purchases make a plan.** Two plans with the same PERSONs in the same OPTIONs that spend differently in the scope of such a WANT are two plans. A plan that could spend less in the scope of each such WANT, with everything else the same, is not ranked: that is the rule against anything needless. So in the example, the plan buys the seat for 860, and the report names that OFFER and says what the plan spends. Where one plan keeps a like only by buying a dearer place, it is ranked beside the cheaper plan that does not keep it.
- **Choosing between prices.** A PERSON can choose between two plans that differ in what they spend: "the flight on this plan for 980, or on that one for 860?" Both plans name the same OPTIONs, so a choice tells two such plans apart by what they delivered. It records what each delivered of the WANT as the PERSON saw it, a fraction where it falls between fine and too much, so it keeps its meaning when a price changes later. The same holds for two plans that keep different likes about the whole ITINERARY. That is also how an agent checks the line between fine and too much: with two real plans, never by asking how much a price in the middle counts.

The first test is Kai's flight: both OPTIMIZERs buy the seat for 860, show it, and say what the plan spends on the flight.

## The open question

A PERSON can say "cheaper is better" without saying what is fine and what is too much. The recommended answer: the WANT is written without `fine` and `too_much`, and it says only that less is better. Of two plans that are the same for every PERSON in everything else, the cheaper comes first. It weighs nothing against other WANTs, because nothing says how much a dollar is worth to the PERSON. The report lists it as open, as it lists a WANT that a PERSON has not ranked: "Kai has not said what is fine to spend on the flight and what is too much." The other answer is to refuse such a WANT, so that the agent asks for the two amounts before it writes anything.

## Consequences

- The format gains `spends` in the `itinerary` of a WANT. The COMPILER's answer never depends on it: it is a like, and a cap stays the way to limit what a TRIP spends.
- A plan of the OPTIMIZER includes what it spends in the scope of each such WANT, and both OPTIMIZERs work out the least that the plans with the same PERSONs in the same OPTIONs can spend there. The ITINERARY shown for a plan buys within those amounts, so it names the OFFERs that the plan buys.
- A choice between two plans can be between two with the same OPTIONs that deliver differently: they differ in what they spend, or in the likes about the whole ITINERARY that they keep.
- The report says what each plan spends in the scope of each such WANT, beside the SCOREs.
- Later slices, each with its own record where it changes the format: what one PERSON pays, other currencies and points, what a plan could gain where a price that nobody knows turns out to be fine, WANTs in words only that nothing checks, counting separate visits, and the length of one activity that a PERSON cares about.
