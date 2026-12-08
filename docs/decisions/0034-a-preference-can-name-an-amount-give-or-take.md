# 0034. A preference can name an amount, give or take

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, for a preference about an amount stated once, as a best amount with as much either side, "dinner at 7:30, give or take an hour", which a PERSON ranks once. The form that states early and late apart stays for where they matter differently. How a FILE writes it, the same leeway on both sides, and the straight line down to nothing at the edges were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Alex says: "Dinner at 7:30, give or take an hour." [Decision 0033](0033-a-want-can-prefer-a-time-of-day.md) lets a FILE say that later is better, with what is fine and what is too early, or that earlier is better, with what is fine and what is too late. Alex's words hold both: 6:30 is too early, 8:30 is too late, and 7:30 is best. A FILE can say that only as two WANTs, one that prefers later and one that prefers earlier. Alex then ranks each of them against everything else, though Alex stated one thing.

## Options considered

1. **One WANT that names the best amount and the leeway either side.** It delivers 10 at the best amount, nothing at the leeway's edge or beyond it, and a straight line in between. It delivers what the two WANTs of 0033 deliver together, the worse of them, and is ranked once.
2. **Two WANTs, as now.** Nothing changes in the format, and a PERSON ranks two WANTs where they said one thing.
3. **A window in which every time is fine.** "Anything from 6:30 to 8:30" says something else: no time in it is better than another. A FILE says that with what is fine and what is too much on each side, as two WANTs.

What similar methods do: an engineering drawing writes a size as a nominal value plus or minus a tolerance. Fuzzy logic writes "about 7:30" as a triangle: full at the peak, falling in a straight line to nothing at each foot. Decision analysis draws a straight line between the levels that a person names (SMARTS, Edwards and Barron 1994), as every amount of [decision 0017](0017-a-want-can-be-about-an-amount.md) does.

## Decision

Option 1.

```json
{
  "id": "dinner-about-half-past-seven",
  "name": "dinner at about 7:30",
  "itinerary": {"about": {"of": "dinner", "starts": {"time_zone": "America/Chicago", "best": "19:30", "give_or_take": "PT1H"}}},
  "holders": [{"person": "alex", "degree": "like", "by": "alex", "at": "2027-04-29T09:00:00-05:00[America/Chicago]"}],
  "by": "alex",
  "at": "2027-04-29T09:00:00-05:00[America/Chicago]"
}
```

- **The format.** `about` stands beside `more` and `less`, with `of` and the amount. Of the time of day at which an OPTION starts, `starts` names `time_zone`, `best`, a time of day on its clocks, and `give_or_take`, a length of time above nothing. Both edges lie on one day, as the times of 0033 do: `best` less `give_or_take` is no earlier than 00:00, and `best` plus `give_or_take` no later than 23:59. Of how many OPTIONs that SATISFY the WANT `of` a PERSON takes part in, `times` names `best` and `give_or_take`, each a whole number above nothing: `{"about": {"of": "temple", "times": {"best": 3, "give_or_take": 2}}}` is "three temples, give or take two".
- **Which amounts.** It is for an amount that a FILE can prefer both more and less of: the time of day at which an OPTION starts, and how many OPTIONs that SATISFY a WANT a PERSON takes part in.
- **What it delivers.** 10 at `best`, nothing at `give_or_take` from it or further, and in between the share of the way, times 10: dinner at 7:00 or at 8:00 delivers 5 to Alex. The edges are what Alex would call too early and too late. It counts the same OPTIONs as 0033, each read on the date on which it starts, and the plan delivers the worst of them: 10 where Alex takes part in none, and nothing where nobody knows when one of them starts.
- **What a count delivers.** The two WANTs that count of [decision 0029](0029-a-want-can-count-the-options-that-satisfy-another.md) that it is made of each count as 0029 says: the side that prefers more counts each OPTION that a FACT says SATISFIES `of`, and the side that prefers fewer each that might. So the plan delivers what it is sure of, the worse of the two. Where nobody has said whether some OPTIONs of the plan SATISFY `of`, the most it could deliver is where as many of them as bring the count nearest to `best` do: each, none or exactly so many. The OPTIMIZER's report says which, with `exactly` for the last.
- **The times a plan is set at.** `best` is a time that somebody named, as a time that is fine is in 0033: plans set such a start nearest to it on each date, and at the midpoints between neighbouring times found.
- **Without the leeway.** "Dinner at about 7:30" names `best` and no `give_or_take`. Like any preference about an amount without its amounts, it weighs nothing, the report says that it is open, and it breaks ties: of two plans that come out the same, the one whose worst start that it counts is nearer to `best` comes first. Of a count, the one whose count is nearer to `best`, of the two that its sides count the further, comes first, and a stay that brings the count nearer is not needless.

## Consequences

- The format gains `about`, with `starts` and its `time_zone`, `best` and `give_or_take`, and `times` and its `best` and `give_or_take`.
- A PERSON ranks one WANT where they said one thing.
- Each gain of the OPTIMIZER's report says, as `exactly`, how many of its OPTIONs would have to SATISFY a WANT, where neither all nor none would.
- A preference that runs past midnight, of either form, comes later.
