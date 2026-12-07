# 0028. A WANT can be stated in words only

- **Status:** Accepted
- **Date:** 2026-12-07
- **Decided by:** Ian Leonard. He approved the plan for WANTs that measure an amount, and one part of it is a WANT that nobody can check yet: who said it, and their own words. Every report lists such a WANT as not checked, a must stated this way keeps a report from saying that every must is met, and the ranking does not count it. How a FILE writes it, and what each report says of it, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

People say things about a trip that no rule can check. "I don't want to feel rushed." "Somewhere the kids can run around between things." An agent that hears one has three ways to write it down today, and each loses something:

- It leaves the WANT out. The FILE no longer says what the PERSON said, and a report that says the trip works says nothing of it.
- It writes a WANT that can be checked and only comes close: at most four OPTIONs a day. A plan then passes or fails by a rule that nobody stated.
- It keeps the WANT in notes outside the FILE, where no report sees it, and the next agent does not either.

The FILE is a record of what each PERSON said, and Agloe assumes nothing that nobody said. A WANT that Agloe cannot check belongs in the FILE as it was said, with nothing assumed of it.

## Options considered

1. **A WANT in words only.** It holds the PERSON's own words. It has holders, each with a DEGREE OF WANT, and says who stated it and when, as every WANT does. Nothing checks it, and every report says so.
2. **A WANT that comes close,** written by the agent. It says what the agent made of the words, and nothing in the FILE shows the difference.
3. **A note on the FILE,** beside the WANTs. It holds the words, with no holders and nothing that says how much they matter. A report could list it, but nobody could tell a must from a passing remark.

What similar formats do: a hotel or flight booking in the OpenTravel format carries special requests as free text beside the coded ones, and an airline's booking carries such a request as a free-text service request ("OTHS"). The system passes the words along and checks nothing, and a person reads them. GEDCOM keeps what cannot be coded as a NOTE with the record it is about.

## Decision

Option 1.

```json
{
  "id": "not-rushed",
  "name": "not feeling rushed",
  "itinerary": {"words": "I don't want to feel rushed, like we were in Rome."},
  "holders": [{"person": "kai", "degree": 10, "by": "kai", "at": "2027-04-02T09:00:00+09:00[Asia/Tokyo]"}],
  "by": "kai",
  "at": "2027-04-02T09:00:00+09:00[Asia/Tokyo]"
}
```

- **What it is about.** The whole ITINERARY, in the words of the PERSON who stated it: `words` holds them, and `name` names the WANT, as for any WANT.
- **How firm it is.** Each holder holds it at any DEGREE OF WANT: a must, a must-not, a like, a dislike or at 0.
- **The COMPILER checks nothing of it.** The answer is worked out from everything else. A FEASIBLE report says in its first line that the trip works by everything that can be checked, where such a WANT is a must or a must-not for somebody: whoever holds it judges the plan by it. An INFEASIBLE report stands as it is: no such WANT can make a TRIP work. The cases of an UNDETERMINED report make the TRIP FEASIBLE by everything that can be checked.
- **Every report lists it,** under a heading of its own: its name, the words, and who holds it and how. As JSON, the report has `in_words`.
- **The OPTIMIZER counts none of it.** Nothing says how a plan does by the words, so it delivers nothing to anybody and weighs nothing, as a WANT to spend less that names no amounts. A ranking may name it, and the OPTIMIZER weighs the PERSON's other WANTs by that ranking. The OPTIMIZER's report lists it as not counted.
- **The agent turns it into WANTs that can be checked** where one fits, and keeps it where none does: a new WANT can replace it, as any WANT can be replaced. The WANTs that keep being stated in words show which kinds of WANT to add next.

## Consequences

- The format gains `words` in the `itinerary` of a WANT, beside `ends_at`, `at_most`, `starts`, `ends`, `shares_with`, `less` and `more`.
- No CONSTRAINT reads such a WANT, and no unknown FACT is about one.
- The first line of a FEASIBLE report changes where a must or a must-not is stated only in words.
