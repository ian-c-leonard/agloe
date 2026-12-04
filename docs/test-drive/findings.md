# What the test drive found

0.1 is done when an AI agent plans the Chicago trip with the COMPILER alone. The agent gets [the one-page description](the-trip.md), `agloe schema` and `agloe check`, writes the FILE, reads the reports, and ends with a FEASIBLE TRIP. Three agents, each starting fresh, took that test. None read the source, the rules or the examples, and every check they ran was logged. The first two were told to write only what the page states and to leave the rest to the report. The third was told what the page now says: to write what the page states and what any careful planner knows without asking, and to leave out only what is truly unknown.

All three ended with a FEASIBLE TRIP whose plan matches the page: Alex's Friday with the deep-dish dinner chosen because it is a must, the Skydeck for Alex and Sam while Jo is at the gallery talk, lunch for all three, Jo home by train, the Blue Line and the flight to Denver. Each report shows Sam's Skydeck ticket as still to buy, for 32 dollars from the trip budget, before the OFFER expires. No agent found an answer of the COMPILER that was wrong.

But none got there without trouble, and none kept the trip's money cap. The first two guessed about twenty FACTs each until a check finished. The third wrote about as many from common knowledge, such as that lunch needs no ticket and has no access cutoff, and its first full check still gave no report in ten minutes: it had not known that an access cutoff the FILE leaves out is unknown, not none. Common knowledge has to be written down FACT by FACT, and every one left out costs search time with no message to say so. So the test is passed only in its letter. The findings below come in order of how much they cost the agents.

## 1. A FILE with many unknowns gets an answer but no report

The first full FILE of every agent ran for 10 to 20 minutes and gave no report, and so did several later ones. Run again with `--answer-first`, the same FILE prints its answer within a second:

```
UNDETERMINED: the FILE does not say enough to tell.

The check is still working out what the FILE would have to say for the trip to work.
```

and then nothing more for 25 minutes, when the run was stopped. The answer is right, but an agent cannot act on it: it needs the list of what the FILE has to say, and that list never comes.

The time grows with the number of unknowns. One agent measured it on parts of the trip: a FILE with two OPTIONs whose access cutoffs and rights were unknown took 1 second, three took 7 seconds, four took 12 seconds, and Friday alone, with eight, ran past two minutes. Once the agents had stated those FACTs, the whole trip took 1 to 4 seconds. The unknowns that cost the most were these:

- whether each meal needs a right, and how long before each OPTION people must arrive, for every OPTION whose cutoff the page does not give;
- whether the gallery talk and the Saturday lunch give a view from high up, which matters because a view from high up is a must-not for Jo;
- the suitcase, while no OPTION hands it over.

Suggested fixes, for the thread that works on the answers and the report:

- When the search for what is missing runs long, print what it has found so far, or stop at a stated limit and say which cases it has not finished. The vocabulary already allows an UNDETERMINED answer where "the search stopped at its stated limit".
- Say in the report, as soon as the answer is known, which unknowns the search is working through, so that an agent can state them and check again.

## 2. A money cap needs a price for every BOOKING

The page gives Alex and Sam a trip budget of 600 dollars, and says that everything already bought is paid for, apart from Sam's Skydeck ticket. With the cap in the FILE, every agent got this:

```
The trip works if the FILE states what booking-art-visit paid and from which BUDGET and the FILE states what booking-boat-tour paid and from which BUDGET and ...
```

for all seven BOOKINGs. A payment must state an amount, and the page gives none, so there is no way to say "paid already, not from this BUDGET". All three agents took the cap out of the FILE. The third first tried a made-up payment of 1 dollar for each BOOKING, with no BUDGET named: that gave FEASIBLE, and a report that printed "USD: 7 paid", a number nobody stated. The answer stays the same, because 32 dollars fits in 600, but the FILE no longer says what the page says. The wording also misleads a little: stating what a BOOKING paid makes the trip work only if the amounts fit in what the cap leaves, 568 dollars.

Suggested fix: a way to state that a BOOKING was paid from no BUDGET of the FILE without stating the amount, or a way for a cap to say which BOOKINGs it covers. This is a change to the format, so it needs a decision.

## 3. The report asks for FACTs that the page leaves out, and gives no number

These came up in every drive:

- "Alex collects the suitcase from the luggage room is quick enough". In JSON the entry is `{"what": "duration", "option": "collect-suitcase", "at_most": null}`, so neither form says how quick. One agent wrote 5 minutes, the other 15.
- "people need not be at Art Institute long before Art Institute visit starts", also with `"at_most": null`. With a window for the start in place of a set time, the same ask came as "people must be at Hotel 10 h 55 min or less before Alex collects the suitcase from the luggage room starts", which is the slack of that plan and means little to a person.
- "nobody needs a right to take part in Friday breakfast at the hotel", for each meal.

Each of these had to be stated OPTION by OPTION: the agents added 17, 12 and 11 such FACTs. Neither the schema nor the report says that a cutoff left out is unknown rather than none. The format has a FACT that a set is COMPLETE for many things, but none that says "no other OPTION needs a right" or "no other OPTION has an access cutoff".

Suggested fixes: where the report asks that something be short enough, give the length that is enough, or say plainly that any length up to the plan's slack is. Consider a COMPLETE set for rights and one for access cutoffs, which would also remove most of the unknowns behind finding 1.

## 4. An OBJECT that is not handed over gets a long, hard message

The page says the suitcase waits in the hotel's luggage room until Alex collects it and takes it to the flight. No agent knew at first that an OBJECT at a PLACE moves only through an OPTION that hands it over, and the report did not tell them. It said, among other cases:

```
1. Flight to Denver does not carry Alex's suitcase and another transfer puts Alex's suitcase at hand for Flight to Denver, and leaves Alex's suitcase out of Flight to Denver if it refuses Alex's suitcase, and leaves Alex's suitcase away from whoever is in Flight to Denver if it needs a right for Alex's suitcase. ... These cases are not settled.
```

Every agent added an OPTION in which Alex collects the suitcase. For the third, the suitcase alone made one check run for five minutes, until it stated both sets of the suitcase COMPLETE. The first agent then found, from the plan, that Sam was the one collecting it, and after a LOCK for Alex, that Alex collected it on Friday morning and carried it all day. Both were mistakes in the FILE, and the report was right to accept them, but nothing in it drew the eye to them.

Suggested fix: when no OPTION of the FILE hands an OBJECT over, open the case with that plain statement, "nothing in the FILE moves Alex's suitcase from the hotel", before the conditions.

## 5. The schema points to documents an agent does not have

`agloe schema` opens with "Terms in capitals are defined in spec/vocabulary.md. spec/rules.md says what each part means." An agent with only the command cannot read either. The schema is 48 KB, with 35 kinds of FACT and no example FILE, and `person` and `place` have no description. The agents said that one small example FILE would have saved them the most time.

Suggested fixes: a short example in the schema, or an `agloe example` command, and descriptions that stand without the two documents.

## 6. A plan does not say which way a WAY is taken

The plan names each WAY as the FILE names it. A walk from Millennium Park to the Art Institute shows as "Walk art-institute - millennium-park", the same as the walk the other way. The JSON entry for a WAY has `way`, `persons`, `start` and `end`, but no from and to. Suggested fix: show the two PLACEs in the direction taken, in the text and in the JSON.

## 7. Smaller points in the report

- Once the FILE states the time now in December, every time in May carries "(UTC-5)" twice on each line of the plan, because the two offsets differ.
- One report words the same ask two ways: other WAYs "that are quick enough" in cases 1 to 4, and "that take 10 min or less" in cases 5 to 8.
- One case asks for other WAYs "that take no time".
- In an INFEASIBLE report, the walk from the blues club to the hotel was among the records that conflict, on Friday afternoon. It belongs there, because every walk the set leaves out counts as one that could take no time, but one sentence that says so would save a reader the puzzle.
- A shape error quotes the pattern, `'45 minutes' does not match '^PT(?=[0-9])...$'`, where an example such as `PT45M` would say more.

## 8. What the format cannot say yet

- A PERSON who joins later than the others. Sam arrives late on Friday night, but the FILE has one start for the whole TRIP, so Sam is at the hotel from 7:00 am on Friday.
- An OFFER without the number of places. The page does not say how many Skydeck tickets are left, and `places` is required, so the agents wrote 1.

## 9. What worked well

- The format's error messages: "2027-05-14T08:00:00-06:00[America/Chicago] does not agree with its time zone: America/Chicago is at -05:00 then" and "deep-dish is not a WANT in this FILE".
- Small FILEs are checked in under a second, and their UNDETERMINED reports name exactly what is missing, with alternatives such as "If Breakfast does need a right, a BOOKING for each PERSON who takes part in it is enough instead." The `missing` list of `--json` is easy for a program to act on.
- The INFEASIBLE report names a small set of records that conflict. In the first drive, a version of the page had a lunch that ended at 1:30 pm, a 20 minute walk and boarding that closed at 1:45 pm. The COMPILER found it, and the agent undid the lunch with a DECISION and a reason, which the report then lists.
- The FEASIBLE report reads well: the plan by day, a "!" line for each place still to buy, the DEADLINEs with their STAKEs, what cancelling costs now, where the suitcase is, and every record the plan relies on, in words.

## What would make the test pass in full

Finding 1 is what stops an agent. With a report that comes in seconds and names what is missing, an agent can follow the page as written. Findings 2 and 3 decide whether it can then state the trip without guessing. The page itself states every FACT it means to state. Where the agents had to guess, that is either a FACT the page should give, such as the time to collect a bag, or a FACT the format should let a FILE state once for the whole TRIP.
