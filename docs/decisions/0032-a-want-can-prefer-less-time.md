# 0032. A WANT can prefer less time

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard, in the foundation: "Driving time and risk work the same way" as money, a preference ranked alongside any other WANT, with what is fine and what is too much in the PERSON's own words. How a FILE writes it, and what it counts where nobody knows, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Alex and Sam drive from Glasgow to the coast and back over a weekend, in a hire car. Each drive is an OPTION, since it needs the car, and there are two ways out: by the lochs, four hours, or by the motorway, two and a half. Alex says: "Less driving is better. Three hours of it is fine, eight is too much." A FILE cannot say that. A limit on the time spent says "no more than eight hours of driving", a must that a plan keeps or breaks. Nothing ranks a plan with five hours of driving above one with seven.

[Decision 0017](0017-a-want-can-be-about-an-amount.md) says that a preference about an amount states a direction, and two amounts in the PERSON's own words, and that every amount takes one shape: `less` or `more`, with a key that names the amount as `at_most` names it. The time that a PERSON spends in the OPTIONs that SATISFY a WANT is such an amount, and `at_most` already names it with `duration`.

## Options considered

1. **The time spent as an amount of `less`,** named with `duration`, as `at_most` names it. It adds up how long each OPTION that SATISFIES the WANT `of` takes, for each holder, and delivers by where that falls between what is fine and what is too much.
2. **A setting of the OPTIMIZER,** such as "prefer less time on the road". It is not something a PERSON says, and nobody ranks it against anything else.
3. **The time on the move, WAYs included.** A walk or a cab ride takes time too, but a plan does not fix its WAYs: two ITINERARIES with the same PERSONs in the same OPTIONs are one plan, whatever WAYs they take. So what a plan spends on WAYs is not one amount.

What similar methods do: decision analysis builds the value of an amount from a worst level and a best level that the person names, with a straight line between them (SMARTS, Edwards and Barron 1994), as a WANT to spend less does. Route planners that weigh travel time against cost do the same with time.

## Decision

Option 1.

```json
{
  "id": "less-driving",
  "name": "less driving",
  "itinerary": {"less": {"of": "a-drive", "duration": {"fine": "PT3H", "too_much": "PT8H"}}},
  "holders": [{"person": "alex", "degree": "like", "by": "alex", "at": "2027-04-29T09:00:00+01:00[Europe/London]"}],
  "by": "alex",
  "at": "2027-04-29T09:00:00+01:00[Europe/London]"
}
```

- **What it counts.** For each holder, the OPTIONs they take part in that might SATISFY the WANT it names, as a WANT for fewer of them counts them: each once, whatever its DEGREE OF SATISFACTION, and where nobody knows whether one SATISFIES the WANT, it counts. It adds up how long each takes, from its start to its end.
- **How long an OPTION takes.** A plan counts what it is sure of. A CONTROLLABLE duration takes the length that the plan chooses: the length of the OPTION in the ITINERARY that the OPTIMIZER shows for the plan. That is its shortest value, unless a WANT that is a must has the plan take it longer, as [decision 0043](0043-a-want-can-ask-that-an-option-is-not-over-before-a-time.md) and [decision 0044](0044-a-limit-from-below-can-be-on-the-time-spent.md) allow. A CONTINGENT duration takes its longest value: the world may choose it, so a plan is sure of no less. A limit on the time spent counts the shortest value in the three answers, since a shorter one is never harder; a preference ranks plans by what they are sure to deliver, as a price that nobody knows counts as too much. Where nobody knows how long an OPTION takes, nobody knows how much time the plan spends there, and it delivers nothing of the WANT, as a price that nobody knows does. Of two plans that a WANT without amounts cannot tell apart otherwise, a known time comes before one that nobody knows.
- **What it delivers.** 10 where the time is what is fine or less, nothing where it is what is too much or more, and in between the share of the way from too much down to fine: the drive by the lochs and back by the motorway, six and a half hours, delivers 3 to Alex, the motorway both ways, five hours, delivers 6, and the lochs both ways, eight hours, delivers nothing.
- **A preference.** A holder holds it as a like, or at 0. The must about the same amount is a limit on the time spent.
- **Without amounts.** "Less driving is better", with neither amount, is written `"duration": {}`. As any preference about an amount without amounts, it weighs nothing, a ranking may name it, the report lists it as open, and it breaks ties: of two plans that come out the same, the one with less time comes first, a known time before one that nobody knows.
- **For the whole TRIP.** A preference for each day, such as "no more than three hours of driving a day is fine", comes later, as it does for counts.
- **Only what it names.** It counts the OPTIONs that might SATISFY the WANT `of`, and nothing else: no WAY, since a plan does not fix its WAYs. So "less time getting around", walks and cab rides included, cannot be said yet. That is one case of a general question, an amount added up over what a plan does not fix, which is to be put to Ian in its general form, beside the question of a time of day that a plan would choose.
- **Less, and not more.** "More time at the onsen is better" is the same amount the other way. It is not built: where the planners choose how long an OPTION takes, it would have a plan choose a length for the sake of a WANT, and nothing does that yet. Less time needs no such choice, since a plan takes the shortest value of a CONTROLLABLE duration already.

## Consequences

- The format gains `duration` as an amount that `less` names, in the shape of decision 0017: `fine` and `too_much`, each a length of time as ISO 8601 writes it.
- Both OPTIMIZERs add up the lengths where they counted the OPTIONs for a WANT for fewer of them, and the solver states the sum over who takes part.
- The OPTIMIZER's report does not yet name a length that nobody knows among what could raise the best SCORE, as it names a price. That waits for a case where it matters: a plan rarely works with an OPTION whose length nobody knows, unless nothing comes after it.
