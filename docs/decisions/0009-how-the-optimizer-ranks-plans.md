# 0009. How the OPTIMIZER ranks the plans that work

- **Status:** Accepted
- **Date:** 2026-12-03
- **Decided by:** Ian Leonard

## Context

Release 0.2 adds the OPTIMIZER: it ranks the FEASIBLE ITINERARIES of a TRIP by SCORE, and shows each PERSON's SCORE beside the total ([roadmap](../ROADMAP.md), [foundation](../../spec/foundation.md) G1 to G5). The COMPILER already finds a plan that works, and picks the one it shows by a fixed rule that asks for the fewest things to happen ([rules](../../spec/rules.md), "Which ITINERARY is shown"). Nothing in that rule asks what anybody would like.

The format today holds musts and must-nots only. A holder's DEGREE OF WANT is +10, 0 or −10, and a FACT says how well an OPTION delivers a WANT, from 0 to 10. The foundation says that preferences come from each PERSON's ranking of their own WANTs, turned into numbers by a fixed rule, rank-order centroid weights (C2). It says that one OPTION delivers a WANT at most once for a holder (C4), that a dislike counts whenever its holder takes part (C7), and that money, time and risk become WANTs too (G2). None of this is built.

This record says how the ranking works, so that the rules, the reference checker and the CP-SAT model can follow in thin slices. Six choices change what a traveler sees. Each is set out below with its options and the one chosen.

## The example

The FILE for three travelers on the home page ([`pages/files/three-travelers.json`](../../pages/files/three-travelers.json)) is one evening in Chicago:

- Alex must see a view from high up and must eat deep-dish pizza.
- Sam must eat deep-dish pizza and must hear live blues.
- Jo must hear live blues and must not go anywhere high up.

The FACTs say how well each place delivers: the Skydeck is a 10 for the view, the rooftop bar a 6 for the view and a 7 for blues, the pizzeria a 9 for deep-dish, the tavern's trio a 3 for blues, and the blues club a 9.

Two plans work:

- **Plan T.** Alex and Sam eat at the pizzeria and go on to the rooftop. Jo eats at the tavern and hears the trio. This is the plan the COMPILER shows today.
- **Plan C.** Alex eats at the pizzeria and goes up the Skydeck. Sam eats at the pizzeria and goes to the blues club. Jo goes to the blues club too.

Everybody would say Plan C is better. Jo hears a 9 instead of a 3, and Alex gets the real view. The OPTIMIZER exists to say so, and to show why.

## What the foundation already settles

These follow from the foundation as written, and the proposal keeps them.

- **Only plans that work are ranked.** The OPTIMIZER ranks FEASIBLE ITINERARIES: plans that work however the unknown FACTs turn out. An INFEASIBLE or UNDETERMINED report has no ranking.
- **A WANT counts once for each holder.** Where Sam hears blues on the rooftop (7) and at the club (9), Sam's blues counts at 9, not 16. Where Jo is somewhere high up twice, the dislike counts once, at the worse of the two. A WANT that repeats, such as dinner each night, is already one WANT for each night.
- **A dislike cannot be dodged.** Where Jo takes part in an OPTION that is high up, for any reason, it counts against Jo.
- **Every ranking shows each PERSON's SCORE beside the total**, so nobody's loss hides in a sum.

## Choices

### 1. How do PERSONs say how much they want things?

Nobody types a number. People are poor at absolute scores: the numbers drift, everything ends up a 7, and one PERSON's 7 is not another's. They are good at choosing between two concrete things, which is how Beli builds a ranking of restaurants: "which did you like more, this or that?" A PERSON says how much they want things in two ways, and both are DECISIONs in the FILE, as a LOCK is. The COMPILER never reads them:

- **A ranking.** Their WANTs in order, most important first, with ties allowed. It can be partial, and it can be built by forced choice, one pair at a time, the way Beli places a new restaurant by halving the list.
- **A choice between two plans, for them alone.** "Sam: the pizzeria with Alex, then the rooftop band, which is decent, with a view? Or eat on your own, then the club, where the band is great?" The answer names the OPTIONs that each plan has them in, and what each plan delivered to them as they saw it. A PERSON who changes their mind undoes their answer and gives a new one, and the FILE keeps both.

How well an OPTION delivers a WANT stays a FACT that an agent writes first, from what it can find, with its source. People can correct it.

**What the OPTIMIZER does with the answers.** A ranking gives order, not size. "Blues is everything to me" and "blues just edges out the pizza" are the same ranking. So the OPTIMIZER does not turn a ranking into one set of weights. It considers every set of weights that agrees with everything the PERSON has said, and asks whether a plan wins under all of them.

Suppose Sam only would like the three things, and ranks them blues, then pizza, then the view. The rooftop band is a 7, the rooftop view a 6, the pizzeria a 9 and the club a 9. Plan P gives Sam pizza, the rooftop band and the view. Plan Q gives Sam the club and nothing else.

- If blues matters a little more than the other two, Plan P wins: it gives Sam three good things.
- If blues matters far more, Plan Q wins: a great band beats a decent one with extras.

Both fit Sam's ranking. So the ranking alone does not settle it, and the report says so: Plans P and Q are close for Sam, and one question would decide it, the choice between the two evenings above. Once Sam answers, the ranking of plans is settled for Sam. Where a plan wins under every agreeing set of weights, it is first for sure, and nobody is asked anything.

This is how the COMPILER already treats a FACT that nobody knows: it does not guess, and it names the question to ask. The method is established: preference elicitation by comparison questions, with minimax regret to choose while some answers are missing (Wang and Boutilier, 2003, which the foundation cites already for WANTs nobody has asked about).

- **A. Consider every set of weights that agrees with the answers.** A plan is first for sure where it wins under all of them. Where it does not, the report names the question that would decide, and still shows a plan first: the one whose worst shortfall, over all agreeing weights, is smallest.
- **B. Turn the ranking into one fixed set of weights,** by rank-order centroid: three WANTs get 61, 28 and 11 out of 100. It is simpler, and it is the middle of all the weights that agree with a ranking. But it decides Sam's evening for Sam, without saying that it guessed.

**Decided: A.** It never claims to know more about a PERSON than they have said, and it asks only the questions that change the plan. The questions it asks are choices between two concrete plans, for one PERSON. Each PERSON's weights add up to the same total, so everybody counts the same in the group, however many WANTs they wrote down. Where a single number is needed for display, such as the tables below, the middle weights of option B are used, and the report says so.

### 2. Does how well a must is met count?

Jo must hear blues. The tavern's trio is a 3 and the club is a 9. Both meet the must.

- **A. Yes.** Every WANT a PERSON holds, a must or not, has a place in their ranking, and its points count by how well the plan delivers it. A must also has to be met for the plan to work at all.
- **B. No.** A must is met or not, and its points go only to preferences. Then the OPTIMIZER has no reason to send Jo to the club: Plan T and Plan C would tie for Jo.

**Decided: A.** Under it, with Alex ranking the view above the pizza, Sam the blues above the pizza, and Jo the blues above staying low, and shown with the middle weights (75 and 25 out of 100 for two WANTs):

| | Plan T | Plan C |
|---|---|---|
| Alex (view 75, pizza 25) | 45 + 22.5 = 67.5 | 75 + 22.5 = 97.5 |
| Sam (blues 75, pizza 25) | 52.5 + 22.5 = 75 | 67.5 + 22.5 = 90 |
| Jo (blues 75, no heights 25) | 22.5 + 25 = 47.5 | 67.5 + 25 = 92.5 |
| Total | 190 | 280 |

Plan C ranks first. The vocabulary's SCORE counts musts this way: it multiplies the weight of every WANT, a must or not, by how well the plan delivers it. A must-not, such as Jo's, counts by how well the plan keeps clear of it: both plans keep Jo low, so it counts its whole 25 in both.

### 3. How are the PERSONs' SCOREs combined?

Take two other plans for a group of three, with each PERSON's SCORE out of 100:

| | Plan X | Plan Y |
|---|---|---|
| Alex | 95 | 65 |
| Sam | 90 | 65 |
| Jo | 10 | 60 |
| Total | 195 | 190 |

- **A. Rank by the total, and list the plans that raise the lowest SCORE beside it.** Plan X ranks first. Beside it come the plans that give whoever gets least more, each with the highest total that does: Plan Y raises Jo's 10 to the group's lowest of 60, for 5 points of the total. The group sees what each step costs and decides.
- **B. Rank by the total, flag the unfair plan, and show the best fair one beside it.** Plan X ranks first, with a flag that Jo trails far behind, and the best plan that is not flagged comes beside it. Where the flag falls decides which plans the group sees, and any line drawn for it is arbitrary.
- **C. Rank by the worst-off PERSON first.** Plan Y ranks first, because Jo's 60 beats Jo's 10. One unhappy PERSON can outweigh large gains for everybody else.
- **D. Rank by the product of the SCOREs.** This leans toward balanced plans without a hard rule. It is harder to explain, and one PERSON at 0 makes the whole product 0.

**Decided: A.** Agloe does not choose between the plan with the most in all and a plan that gives whoever gets least more: it shows the trade-off, and the travelers choose. The list starts at the plan shown first. Each next plan has the highest total of the plans that give every PERSON who holds a WANT more than the lowest SCORE before it, so no plan beats one in the list on both its total and its lowest SCORE. A plan that closes a gap only by giving the others less never raises the lowest SCORE, so it is never listed, and Agloe never ranks by how small the gap is. A plan still says whom it leaves far behind, where a PERSON's SCORE is less than half the average of the others': a warning that changes no place in the ranking or the list. Whether the same PERSON loses every choice across the TRIP (G3) comes with VARIANTs, later.

### 4. Does a better plan beat a safer one?

The fixed rule today shows a plan first if it cannot run late (it is ROBUST), and then one that buys nothing from an OFFER. Suppose the club's show needs a ticket that is only on OFFER, and the tavern needs none.

- **A. SCORE first.** Plan C ranks first, with its WARNING that the ticket is not bought yet. Safety and purchases break ties and show as marks beside each plan.
- **B. Safety first.** Plan T ranks first because it buys nothing, and Plan C comes second whatever its SCORE.

**Decided: A.** Buying a ticket is a normal part of planning, not a risk. A plan that can run late is shown with its WARNING. When risk matters to somebody, they will say so as a WANT (G2), ranked like anything else.

### 5. What if nobody knows how well an OPTION delivers?

Say Sam would also like a good cocktail, and nobody has said whether the rooftop serves cocktails.

- **A. Rank by the SCORE the plan is sure of, and show what it could gain.** The rooftop counts as no cocktail, and the ranking says how much Sam's SCORE could rise if the rooftop serves cocktails. For a dislike it is the other way round: an OPTION that might be high up counts as high up for Jo. This matches how the COMPILER treats what nobody knows.
- **B. Rank by the best case.** Every unknown turns out well. Plans full of unknowns rise to the top.
- **C. Rank by the middle of the two.** It rests on a guess that nothing in the FILE supports.

**Decided: A.** The ranking never promises more than the FILE supports, and the line beside it tells the agent what to find out next.

### 6. Where does a traveler see the ranking?

- **A. In the report of `agloe check`.** The plan it shows becomes the best one, and the report lists the next best below it.
- **B. In a command of its own, `agloe optimize`.** `agloe check` stays the COMPILER and keeps showing a plan that works, chosen by its fixed rule. Ranking is the OPTIMIZER's job, and it has its own command.

**Decided: B.** The foundation gives the two programs different questions. The COMPILER answers whether any plan works, and why not. The OPTIMIZER answers which of the plans that work is best. `agloe check` stays quick, and its reports and the examples of 0.1 do not change. Its report calls the plan it shows a plan that works, never the best plan. `agloe optimize` uses the COMPILER to check every plan it ranks, and then ranks them, flags an unfair plan and names the questions that would decide a close call. It takes longer because it does more. `agloe optimize --json` and an MCP tool `optimize` follow the shape of [decision 0008](0008-an-agent-uses-the-command-line-or-mcp.md).

## Smaller choices

These follow the decisions above, and they are made this way unless Ian says otherwise.

- **What counts as a different plan.** Two plans differ when different PERSONs take part in different OPTIONs, share different places, keep different likes and dislikes of WANTs about the whole ITINERARY, or spend differently in the scope of a WANT to spend less ([decision 0017](0017-a-want-can-be-about-an-amount.md)). Plans that differ only in start times, in WAYs or in who pays are one plan, shown by the fixed rule that exists today.
- **Whole-ITINERARY WANTs that a PERSON likes or dislikes.** A plan counts such a like where some way of doing it keeps it, and the plan shown keeps it: its ITINERARY is found with that WANT as a must. A dislike counts in the same way, kept as a must-not. Where one way keeps one like or dislike and another way another, they are two plans. A plan that could keep one more is not ranked. A PERSON can like a limit or where the TRIP ends, and like or dislike sharing a place.
- **Nothing needless.** A ranked plan holds no OPTION, and no PERSON in an OPTION, that could be taken out with the plan still working and its total no lower. That is the foundation's rule that an OPTION belongs only if something needs it (E7), and it keeps "Plan C plus a pointless walk" off the list.
- **Ties.** Plans with the same total come in the order of the COMPILER's fixed rule, so the same FILE always gives the same ranking.
- **WANTs that a PERSON has not ranked.** Nothing is assumed of how much they weigh: any weight agrees with them, against the WANTs the PERSON has ranked as much as against each other. So the PERSON's choices between two plans narrow them, as they narrow a ranking. The report says, for each such PERSON, that this is still open, and the OPTIMIZER ranks meanwhile. Counting them as tied at the bottom would assume an order that the PERSON never gave, and a choice that weighs one of them above another would not fit with it. A PERSON who holds no WANT has not said what they want: that is open too, and they have no SCORE, rather than one of 0 that would say the plan gives them nothing they want.
- **Going ahead without a PERSON's input.** A PERSON who does not answer never says "I won't": the others keep trying, and then go ahead. So the FILE records that as the DECISION of the one who makes it, with their name and the time, naming what they go ahead without: the PERSON's ranking of some WANTs, or their saying what they want at all. It changes no ranking. The report lists it as gone ahead without rather than open. It opens again by itself: a WANT that it does not name is open, and so is everything once the PERSON ranks or chooses after it. A FILE records no statement by a PERSON that they will not say.
- **What a choice weighs.** The plan chosen has a SCORE at least as high as the other plan's, by what each delivered as the PERSON saw it. So the answer keeps its meaning when a FACT changes later. The weights that agree with the PERSON are those of their ranking with every such limit, and their middle is the mean of the corners of what is left.
- **A ranking and choices that do not fit together.** Where no set of weights agrees with a PERSON's ranking and all their choices, their later ones outrank their earlier ones, as [decision 0018](0018-a-later-statement-outranks-an-earlier-one.md) says. The OPTIMIZER weighs the PERSON's WANTs by the latest that fit together, and the report says, as open, which it sets aside.
- **WANTs about the whole ITINERARY,** such as a limit, ending at a PLACE or sharing a room, count as delivered at 10 where the plan keeps them and at 0 where it does not. They can then be preferences as well as musts.
- **A search that stops at its limit.** The report says that the ranking is the best found so far and not proven best, the way UNDETERMINED says that the COMPILER could not finish.

## How it is built

The order of [decision 0004](0004-rules-in-words-with-a-reference-checker.md) holds: the words in `spec/rules.md` first, then the reference checker, then the examples, then CP-SAT.

- **The reference OPTIMIZER,** in `src/agloe/optimizer.py`, tries every plan of a small TRIP: each choice of who takes part in which OPTION, checked by the reference checker. It works out what each plan delivers and each plan's worst shortfall, and ranks the plans by it, the smallest first. The corners of the weights that agree with a PERSON who has made choices are found by cutting the corners of their ranking with one choice at a time, in fractions: the double description method (Motzkin, Raiffa, Thompson and Thrall, 1953). Of plans with the same worst shortfall, the one with the higher total under the middle weights comes first. It names the rival that beats the plan shown first by the most, the plans ranked next, the PERSONs each plan leaves far behind and the plans that raise the lowest SCORE. For the plan shown first, it says what each PERSON's SCORE could rise by where an OPTION that nobody has said about turns out well. It defines the right ranking.
- **The OPTIMIZER with the solver,** `rank` in `src/agloe/compiler.py`, puts two questions in turn to the COMPILER's CP-SAT model of the TRIP. Which plan beats this plan by the most? That most is the plan's worst shortfall. Which plan has the smallest worst shortfall against the plans found so far? That is no more than the smallest worst shortfall there is. Each plan found is checked by the rules. When the two questions meet, the smallest worst shortfall is known, and the highest total under the middle weights, then plan order, picks among the plans that have it. This is constraint generation for choosing by the least worst-case regret (Boutilier, Patrascu, Poupart and Schuurmans, 2006). For the plans ranked next, it leaves the plans already ranked out of the model and asks again, and a plan found that holds something needless is left out too. For each plan that raises the lowest SCORE, the model holds each PERSON's SCORE under the middle weights above the lowest SCORE so far, and is asked for the plan with the highest total, as for the rival. It gives the same ranking as the reference OPTIMIZER on every example and on random small TRIPs, and it ranks a day of fourteen activities for three PERSONs in one to three seconds.
- **Exact answers.** Whether a plan wins under every agreeing set of weights, and which plan has the smallest worst shortfall, are linear questions over whole numbers and fractions. The reference OPTIMIZER answers them in fractions, and compares worst shortfalls and totals to the millionth of a point, as [decision 0014](0014-the-optimizer-compares-to-the-millionth.md) says. The solver answers them in whole numbers, and checks in fractions each plan whose millionth its whole numbers leave in doubt. So the same FILE gives the same ranking on any machine.

The slices, each working from FILE to report before the next:

1. A PERSON's ranking and choices in the format, and `agloe optimize` showing the best plan by SCORE, with each PERSON's SCORE.
2. Close calls: the plan with the smallest worst shortfall, and the question that would decide.
3. The next best plans, with each PERSON's SCORE, whom each leaves far behind, and the plans that raise the lowest SCORE.
4. Unknown delivery: the SCORE a plan is sure of, and what it could gain.
5. Preferences about the whole ITINERARY.
6. Money, time and risk as WANTs (G2).
7. VARIANTs side by side (G5), the cost of change (G4) and repair (F4).

## Consequences

- The vocabulary, the foundation (C1, C2) and the rules change their words for preferences: a PERSON gives a ranking and choices between plans, never a DEGREE OF WANT from 1 to 9.
- `agloe check`, its reports and the examples of 0.1 stay as they are, apart from calling the plan shown a plan that works.
- The FILE gains two kinds of DECISION of a PERSON's own: a ranking, and a choice between two plans. Like any DECISION, each can be undone, and the FILE keeps both.
- The home page's two plans are scored by the new rule, and the page says so.
