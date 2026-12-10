# 0017. A WANT can be about an amount, and the first amount is what a plan spends

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard. He approved the plan for WANTs that measure an amount, the principle that a WANT has two parts, what it is about and how firm it is, and the shape of a WANT to spend less, with amounts or without them.

## Context

A PERSON says many things about what the plan should be like. "I want to see Iona." "No more than two hours at the museum." "Cheaper is better." The first is about something that happens or does not. The other two are about an amount: the time at the museum, the money spent. They also differ in how firm they are. Plans that break the museum limit are out. Cheaper is a preference: it ranks a plan higher, and it is traded against what else the PERSON wants.

A FILE says some of this. A WANT is about something an OPTION delivers, or about the whole ITINERARY: where the TRIP ends, how often a PERSON does something, with whom they share a place. Each holder holds it as a must, a must-not, a like or a dislike. No WANT is about an amount. Money has only a cap: a DECISION that the TRIP spends at most so much from a BUDGET. Nothing in a FILE says that, of two plans that work, the cheaper one is better for somebody. Where two OFFERs sell the same seat, one dearer than the other, both checkers show whichever the fixed rule finds first, and nothing in the report says that the other costs less.

## The principle

Every statement about what the plan should be like is a WANT, with two parts that do not depend on each other:

- **What it is about:** something that happens or does not, or an amount, such as the money spent, the time at the museum or the number of temples visited.
- **How firm it is,** for each holder: a must, where plans that break it are out, or a preference, where it ranks a plan higher and is traded against other WANTs.

A must about an amount states one amount: the limit. A preference about an amount states a direction, and two amounts in the PERSON's own words that weigh it against other WANTs: what is fine and what is too much. Every kind of amount takes this one shape. None gets rules of its own.

## The example

Kai flies from Seattle to Tokyo in April. Two OFFERs sell a seat on the same flight, one for 980 dollars and one for 860, and the dearer one comes first in the FILE. Kai says: "Just get me a cheap flight. Under 900 is fine, over 1,200 is too much. I'll splurge on the sushi."

## Options considered

1. **A WANT about an amount,** here what a plan spends. It names a currency, what it adds up, and the two amounts of the PERSON's own. It is ranked like any other WANT.
2. **A setting of the OPTIMIZER,** such as "prefer cheaper plans". It holds for everybody alike, nobody ranks it against anything else, and it is not something a PERSON says.
3. **A general language of tests over a plan,** such as "the sum of the prices of the purchases for flights is less than 900". It can say anything, so the OPTIMIZER cannot know how to weigh what it says, and a person never says it that way.

## Decision

Option 1. Money spent is the first amount. A preference about an amount is `less` or `more` in the `itinerary` of a WANT, with a key that says which amount: `money` here.

```json
{
  "id": "cheap-flight",
  "name": "a cheap flight",
  "itinerary": {"less": {"of": "flight", "money": {"currency": "USD", "fine": "900", "too_much": "1200"}}},
  "holders": [{"person": "kai", "degree": "like"}]
}
```

- **One shape for every amount.** The must and the preference say the amount the same way. A limit, `at_most`, says how many OPTIONs that SATISFY a WANT with `times`, and how long in them with `duration`. A preference, `less` or `more`, names the same amounts with the same keys, and money with `money`, and each holds what is `fine` and what is `too_much`, or, of `more`, `too_little`. So "at most three flights", "the fewer flights the better", "less driving is better" and "the cheaper the better" read as one family:

```json
{"at_most": {"of": "flight", "times": 3}}
{"less": {"of": "flight", "times": {"fine": 1, "too_much": 3}}}
{"less": {"of": "drive", "duration": {"fine": "PT3H", "too_much": "PT8H"}}}
{"less": {"money": {"currency": "USD", "fine": "900", "too_much": "1200"}}}
```

- **What it adds up.** The WANT says what it adds up, and Agloe picks no default. Without `of`, it is everything the TRIP buys. With `of`, it is what is bought for the OPTIONs that might SATISFY the WANT it names: here, the flight. An OPTION might SATISFY it where a FACT says that it does, or where no FACT says whether it does and the FILE does not state every OPTION that does. So the scope depends on the FILE alone, and not on what turns out true. Each purchase counts once, also where several PERSONs share it.
- **What it counts.** A plan spends the price of each BOOKING in the scope, paid already or not, and the price of each place of an OFFER that it buys in the scope. So "under 900 is fine" holds for the flight already booked as much as for the one still to buy. A payment that says its money came from none of the FILE's BUDGETs counts for nothing, as it counts toward no cap. So a WANT to spend less and a cap count the same money, and one statement on a purchase says that neither counts it: a ticket bought long before with a traveler's own money, or everything bought before a traveler says "300 more from here on is fine".
- **What it delivers.** 10 where the plan spends what is fine or less, 0 where it spends what is too much or more, and in between, the share of the way from too much down to fine: 860 dollars of a 900 to 1,200 range delivers 10, and 1,050 delivers 5. That share is its DEGREE OF SATISFACTION, and it is not always a whole number.
- **A preference.** A holder holds it as a like, or at 0. A must about money spent, which states one limit, is not built. A FILE limits what the TRIP spends with a cap: a must about what one BUDGET pays, which the group decides as a DECISION.
- **One currency.** A WANT names one currency. A price in another currency counts at a rate that a FACT states, as [decision 0031](0031-a-rate-between-two-currencies-is-a-fact.md) says.
- **What nobody knows.** Where the scope holds a purchase whose price nobody knows, nobody knows what the plan spends there, and it counts as too much: the plan delivers nothing of the WANT. So the plan is sure of no more than the FILE supports, as for any WANT. A BOOKING is different: every plan spends what it paid, whatever the plan buys. So where nobody knows what a BOOKING in the scope paid, plans are still compared by what else they spend there, since the same unknown amount in both cancels whatever it turns out to be. Such a plan still delivers nothing of a WANT that names amounts, since nobody knows what it spends in all, and the report names those BOOKINGs beside the amount. An amount is less than what nobody knows, so a plan that buys a seat at a known price comes before one that buys the same seat at a price nobody knows. The OPTIMIZER's report says how much the best SCORE could rise where such a price turns out to be nothing, as it does for a FACT that nobody has stated, so that an agent knows which price is worth finding out.
- **Without amounts.** A PERSON can say "cheaper is better" without saying what is fine and what is too much. The WANT is then written without `fine` and `too_much`: `{"less": {"money": {"currency": "USD"}}}`. It weighs nothing against other WANTs, because nothing says how much a dollar is worth to the PERSON: a ranking may name it, and the OPTIMIZER weighs the PERSON's other WANTs by that ranking. It still says that less is better, so it breaks ties, as the next two points say. The report lists it as open, as it lists a WANT that a PERSON has not ranked: Kai has not said what is fine to spend on the flight and what is too much. That never stops the OPTIMIZER from ranking.
- **Which purchases make a plan.** Two plans with the same PERSONs in the same OPTIONs that spend differently in the scope of such a WANT are two plans. A plan that could spend less in the scope of each such WANT, with everything else the same, is not ranked: that is the rule against anything needless. So in the example, the plan buys the seat for 860, and the report names that OFFER and says what the plan spends. Where one plan keeps a like only by buying a dearer place, it is ranked beside the cheaper plan that does not keep it.
- **Ties.** Of two plans with the same worst shortfall and the same total, the one that spends less in the scope of the first WANT to spend less where they differ comes first, an amount before what nobody knows. Only then do the fixed rules of plan order decide.
- **Choosing between prices.** A PERSON can choose between two plans that differ in what they spend: "the flight on this plan for 980, or on that one for 860?" Both plans name the same OPTIONs, so a choice tells two such plans apart by what they delivered. It records what each delivered of the WANT as the PERSON saw it, a fraction where it falls between fine and too much, so it keeps its meaning when a price changes later. The same holds for two plans that keep different likes about the whole ITINERARY. That is also how an agent checks the line between fine and too much: with two real plans, never by asking how much a price in the middle counts.

The first test is Kai's flight: both OPTIMIZERs buy the seat for 860, show it, and say what the plan spends on the flight.

## Consequences

- The format gains `less` and `more` in the `itinerary` of a WANT, and `money` as the first amount that `less` names. The COMPILER's answer never depends on it: it is a preference, and a cap stays the way to limit what a TRIP spends.
- A plan of the OPTIMIZER includes what it spends in the scope of each such WANT, and both OPTIMIZERs work out the least that the plans with the same PERSONs in the same OPTIONs can spend there. The ITINERARY shown for a plan buys within those amounts, so it names the OFFERs that the plan buys.
- A choice between two plans can be between two with the same OPTIONs that deliver differently: they differ in what they spend, or in the likes about the whole ITINERARY that they keep.
- The report says what each plan spends in the scope of each such WANT, beside the SCOREs.
- Other amounts, such as the time on the move, take the same shape when they are built. So does the scope of what one BUDGET pays, such as a PERSON's own.
