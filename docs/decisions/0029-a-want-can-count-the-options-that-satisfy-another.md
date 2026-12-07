# 0029. A WANT can count the OPTIONs that SATISFY another

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard. He approved the plan for WANTs that measure an amount, and one part of it is a WANT that counts how many OPTIONs deliver another WANT: "the more temples, the better". How a FILE writes it, and what it counts where nobody knows, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Kai says: "The more temples, the better. One would be too few, and four is plenty." A FILE cannot say that. A WANT that an OPTION can deliver counts once for each holder: a plan delivers the highest DEGREE OF SATISFACTION that an OPTION they take part in has. A second temple adds nothing to Kai's SCORE unless it is a better one, so the plan with one temple holds nothing needless, and the plan with four holds three temples too many.

A limit counts the same thing, the OPTIONs that SATISFY a WANT, but only as "at most so many", and only as a must or as a like that a plan keeps or does not. "The fewer flights, the better: one is fine, three is too many" is no limit.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a WANT can be about an amount, and that a preference about an amount states a direction, and two amounts in the PERSON's own words: what is fine, and what is too much. The number of OPTIONs that a PERSON takes part in that SATISFY a WANT is such an amount, and a limit is already the must about it.

## Options considered

1. **A WANT that counts the OPTIONs,** for each holder, that SATISFY another WANT. It says which way is better, more or fewer, and two counts in the PERSON's own words: what is fine, and what is too few or too many. It delivers by where the count falls between them.
2. **Every WANT that an OPTION can deliver counts each OPTION,** adding up DEGREEs to at most 10. Then every WANT changes its meaning: two dinners at the deep-dish place would give Sam more deep-dish pizza than one, which Sam never said.
3. **A count on the WANT itself:** "temples, up to four". The count would share the WANT's holders, though a PERSON can want a temple and not care how many, and one WANT would hold two things that a PERSON ranks apart.

What similar methods do: decision analysis builds the value of an amount from a worst level and a best level that the person names, with a straight line between them (SMARTS, Edwards and Barron 1994), and a WANT to spend less does the same.

## Decision

Option 1.

```json
{
  "id": "many-temples",
  "name": "many temples",
  "itinerary": {"more": {"of": "temple", "times": {"fine": 4, "too_little": 1}}},
  "holders": [{"person": "kai", "degree": "like", "by": "kai", "at": "2027-04-02T09:00:00+09:00[Asia/Tokyo]"}],
  "by": "kai",
  "at": "2027-04-02T09:00:00+09:00[Asia/Tokyo]"
}
```

```json
{"itinerary": {"less": {"of": "flight", "times": {"fine": 1, "too_much": 3}}}}
```

- **What it counts.** For each holder, the OPTIONs they take part in that SATISFY the WANT it names, each once, whatever its DEGREE OF SATISFACTION: what a limit counts. How good each temple is stays with the WANT for a temple. The count says only how many.
- **What nobody knows.** A plan counts what it is sure of. Of `more`, an OPTION counts where a FACT says that it SATISFIES the WANT. Of `less`, every OPTION that might SATISFY it counts, as for a limit.
- **What it delivers.** Of `more`, 10 where the count is what is fine or more, nothing where it is too few or fewer, and in between the share of the way from too few up to fine, times 10: two temples deliver 10/3 to Kai, and three deliver 20/3. Of `less`, 10 where the count is fine or fewer, nothing where it is too many or more, and in between the share of the way from too many down to fine.
- **A preference.** A holder holds it as a like, or at 0, as a WANT to spend less. A must that a PERSON takes part in at most so many is a limit. A must that they take part in at least so many is not built: the plan left that to a decision of its own.
- **For the whole TRIP.** A count for each day, such as "two dinners out a day is plenty", comes later, by a change to the rules of its own.
- **Without amounts.** "The more temples, the better", with neither count, is written without `fine` and `too_little`: `{"more": {"of": "temple", "times": {}}}`. As a WANT to spend less without amounts, it weighs nothing, a ranking may name it, and the OPTIMIZER's report lists it as open. It still says which way is better, so it breaks ties. A temple that raises Kai's count is not needless, though it raises no SCORE. Of two plans with the same worst shortfall and the same total, the one whose count the WANT prefers comes first.

## Consequences

- The format gains `times` as an amount that `more` and `less` name, as `at_most` names it, in the shape that [decision 0017](0017-a-want-can-be-about-an-amount.md) gives every preference about an amount.
- The COMPILER reads neither, since each is a preference.
- Both OPTIMIZERs count what each plan delivers of it, and the solver states the count as a sum over who takes part.
- A choice between two plans records what each delivered of it, as for any WANT.
