# What the test drive found

0.1 is done when an AI agent plans the Chicago trip with the COMPILER alone. The agent gets [the one-page description](the-trip.md), `agloe schema` and `agloe check`, writes the FILE, reads the reports, and ends with a FEASIBLE TRIP. An agent starting fresh took that test. It read neither the source, the rules nor the examples, and every check it ran was logged. The page told it to write what the page states and what any careful planner knows without asking, and to leave out only what is truly unknown.

It ended with a FEASIBLE TRIP after three checks, eleven minutes after its first command. The plan matches the page: Alex's Friday with the deep-dish dinner chosen because it is a must, the Skydeck for Alex and Sam while Jo is at the gallery talk, lunch for all three, Jo home by train, Alex collecting the suitcase, the Blue Line and the flight to Denver. The FILE keeps the trip's money cap. The tickets and the room bought before the trip are paid from none of its BUDGETs, with no amount, and the report shows Sam's Skydeck ticket as still to buy, for 32 dollars of the 600, before the OFFER expires. No answer of the COMPILER was wrong.

| Check | What the FILE held | Answer | Time |
|---|---|---|---|
| 1 | The page, with three FACTs from common knowledge | UNDETERMINED: 297 cases | 2 min 6 s |
| 2 | Thirty-three more FACTs, most from common knowledge, as the report asked, and the tickets paid from none of the BUDGETs | UNDETERMINED: one FACT left, what the room paid | 1.2 s |
| 3 | The room paid from none of the BUDGETs | FEASIBLE | 1.0 s |

The findings below come in order of how much they cost the agent.

## 1. The report rests a case on a FACT nobody would believe

The first report listed 297 cases. In each, one of eleven FACTs had to hold, such as:

```
List 2, one entry of these 11:
  ...
  5. Blues show SATISFIES Deep-dish pizza.
  ...
  11. Flight to Denver SATISFIES Deep-dish pizza.
```

No case had Alex at the pizza place, and nothing in the report said why. The agent worked it out: nobody had said whether the pizza place needs a right, so it might, and nobody holds one. The pizza place needed three FACTs to work: that it needs no right, that nobody has to be there long before it starts, and that it does not require the suitcase. A flight that serves deep-dish pizza needs one, because the plan has Alex on the flight already. The report gives the cases that need the fewest FACTs, and it cannot tell a FACT that a planner would expect from one that nobody would believe. Meanwhile "Ways left to deliver each WANT" listed the pizza place first, as if nothing stood in its way.

Suggested fix: for each must, the report also says what each of the ways it lists would need, such as "Dinner at the deep-dish pizza place would deliver Deep-dish pizza if nobody needs a right to take part in it, people need not be at River North long before it starts, and it does not require Alex's suitcase." This follows from the FILE alone, as the cases do. Stating that the FILE lists every OPTION that SATISFIES deep-dish pizza would also have taken the other eleven out.

## 2. Common knowledge is written FACT by FACT

The schema says that an access cutoff the FILE leaves out might need everybody at the PLACE long before the OPTION starts, and that an OPTION with no FACT about rights needs one. So the agent wrote an access cutoff of nothing for eleven OPTIONs, that twelve OPTIONs do not require the suitcase, and that collecting it and the flight do not refuse it. The report asked for each of these, clearly, and once they were stated the check took a second instead of two minutes. A COMPLETE set for an OBJECT says both that nothing else requires it and that nothing else refuses it, so the agent could not use it: it could vouch for the first but not the second.

Suggested fixes: a COMPLETE set for each of these on its own, for requiring an OBJECT, refusing it, needing a right and having an access cutoff, or one FACT that holds for every OPTION that no other FACT speaks of.

## 3. Details the page did not give

The format asks when each FACT was found out and each WANT and DECISION was stated, the hour of the time now, and how many places an OFFER has. It also asks how long it takes to collect the suitcase, and the cap asks what each purchase paid and from which BUDGET. The agent wrote 9:00 am on the day the page names, one Skydeck ticket, between 1 and 30 minutes to collect the suitcase, and the room as paid from none of the BUDGETs. The page now states each of these.

## 4. What the format cannot say yet

- A PERSON who joins later than the others. Sam arrives late on Friday night and Jo starts on Saturday, but the FILE has one start for the whole TRIP, so both are at their PLACEs from 7:00 am on Friday. Nothing in the plan depends on it here.
- A PLACE within another. The luggage room and Alex's room are both "the hotel".

## 5. Smaller points in the report

- "Ways left to deliver each WANT" lists every OPTION of the FILE, the flight included, as perhaps delivering deep-dish pizza, and "Nobody has said that these are all" follows every route.
- The FILE did not say that the flight carries the suitcase, so the report has it ending "with Alex, at O'Hare or at Denver". That is right for the FILE, and the page does not say it either.

## 6. What worked well

- Every check gave its full report, the longest in two minutes. Each case named exactly what had to hold, and the agent stated what the report asked and checked again.
- The second report named the one FACT left: what the room paid, and from which BUDGET. A purchase paid from none of the FILE's BUDGETs needs no amount, so the agent could keep the cap without making up a price.
- The FEASIBLE report reads well: the plan by day, a "!" line for the ticket still to buy, the DEADLINEs with their STAKEs (189 dollars once cancelling the room stops being free), what is left of the cap, where the suitcase is, and every record the plan relies on, in words.

## What would make the test pass in full

The test passes as written: the agent planned the trip with the COMPILER alone and kept everything the page says that the format can say. Findings 1 and 2 decide how many checks an agent needs on the way. With them fixed, the first report would have named the pizza place and asked for the FACTs a planner states at once, and the common knowledge would have been a few FACTs rather than thirty.
