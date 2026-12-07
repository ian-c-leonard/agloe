---
name: keep-it-open
description: Plan a trip with a traveler in an Agloe FILE by keeping every choice open and locking only when a date or scarcity forces it. Use when an agent helps a person plan a trip with Agloe and has to choose what to find out, ask or lock next.
---

# Keep it open

This is one method of planning a trip with Agloe. It is best practice, not a rule. Other methods plan for the lowest cost, or for peace of mind, and Agloe works the same whichever an agent follows. Agloe never chooses for you: it gives measures, and this method turns them into an order of what to do next.

Each command below is also an MCP tool of the same name, which `agloe mcp` serves.

## The idea

The best trip comes from finding things out, not from deciding early. Every LOCK takes options away from the OPTIMIZER, and a LOCK made too early can rule out a better plan that nobody had found yet. So:

- **Keep every choice open.** Write each option the traveler could take as an OPTION. Do not lock one just because it looks best today: `agloe optimize` already shows the best plan without a LOCK.
- **Find things out.** The next best action is almost always to learn something: a FACT (how long it takes, whether it delivers a WANT, a price), more OPTIONs where a list is not complete, or the traveler's own preference.
- **Lock when a date or scarcity forces it.** An OFFER that expires, a cancellation cost that rises, places that run out, or a BET: then buy or lock, and not before.
- **Before each LOCK, ask what it rules out**, and what undoing it would cost.

## The loop

Repeat until the traveler is happy and nothing is forced:

1. **Write down what the traveler said.** Each person, place, option, want and fact goes into the FILE as the format says (`agloe schema`). Add the starter WANTs that fit the trip (`agloe starters FILE --time-zone ZONE`), with the traveler. Never guess a FACT: leave it out, and Agloe treats it as unknown. As you write:
   - **Ask why before you write more time somewhere.** "One more day in Kyoto" is not the want: the temples, the blossoms, the food or a rest is. Ask what the day is for, and write that. Agloe has no "time in a city", and the real want may be met without the extra travel.
   - **What counts on each day is a WANT for each day,** such as a bed each night or the blossoms at their peak. Then four days of it count for more than two.
   - **Write what each purchase already made paid, and from which BUDGET.** Where the money came from none of the trip's BUDGETs, such as a ticket bought long before with the traveler's own money, say so (`outside_budgets`): then no cap counts it, and the amount can be left out where nobody knows it. Never guess an amount to make a cap work.
   - **Where a price is in another currency than a WANT to spend less, write the exchange rate as a FACT:** what one of that currency is worth in the WANT's, such as one JPY is worth 0.006658 USD, with when and where you found it. Agloe never looks a rate up, and it works out no rate from another: one from dollars into yen says nothing of yen into dollars. Until a FACT states the rate, nobody knows what the price counts for. No cap counts a rate: a cap counts only its own currency.
   - **Every FACT says when it was found out, `at`, and where it came from:** the web address you read it on, the traveler who told you, or words such as "the timetable at the pier". Write the time you read or heard it. When something changes, such as a new time for the ferry, add a FACT with the new value and leave the old one: the one found out later outranks it, and the report names the one it outranks.
   - **Every WANT says who stated it, `by`, and when, `at`, and so does each traveler's entry under its holders.** Write the time they said it. When a traveler changes their mind, such as "the boat tour is only a like now", add an entry for them with the new DEGREE OF WANT and leave the old one: the entry stated later outranks it, and the report names the one it outranks. When what they want changes, such as "any pizza will do" where it was deep-dish, add a WANT that names the one it replaces, with its own holders, and find out again which OPTIONs SATISFY it: what was found out about the old WANT is no longer read.
   - **When the traveler wants something to happen is a WANT about the time of day,** such as "dinner not before 7 pm", "no flight before 8 am" or "the show over by 10:30 pm". Write it with the WANT it is about, and leave the times of the OPTIONs as the sellers state them: where a restaurant takes tables from 5 pm, the plan chooses 7 pm. "Back by 11 pm" is two such WANTs: over by 11 pm, and starts between 5:00 am and 11:00 pm, since an evening out that starts at 11:30 pm is over long before 11 pm comes again.
   - **How many of something the traveler wants is a WANT that counts,** such as "the more temples, the better: one is too few, and four is plenty", or "the fewer flights, the better: one is fine, and three are too many". Write it beside the WANT for a temple, with the two counts in the traveler's own words. A WANT for a temple counts only the best temple of a plan, once, so without such a WANT a second temple adds nothing. Where the traveler says only "the more, the better", write the WANT without the two counts, and ask for them.
   - **How long the traveler can bear something is a limit on the time spent,** such as "no more than four hours in museums" or "no more than two hours in museums a day". Write it as a WANT with a limit that states a duration, beside the WANT for a museum. It adds up how long each OPTION that SATISFIES that WANT takes, so find out how long each takes: one whose length nobody knows puts the traveler over the limit until somebody does.
   - **What no kind of WANT can say goes in the traveler's own words,** such as "I don't want to feel rushed": a WANT whose `itinerary` holds only `words`, with who holds it and how. Never write a WANT that only comes close, such as at most four OPTIONs a day, in its place. Nothing checks it: the report lists it under `in_words`, and where it is a must, a FEASIBLE answer says that the trip works by everything that can be checked. Show the plan to whoever holds it. Where a kind of WANT fits later, write that WANT and name the one it replaces.
   - **What the traveler rules out is a must-not,** such as "Nikko is a no". Write it, rather than taking the OPTION out of the FILE, so that the FILE says why no plan has it.
2. **Check.** Run `agloe check FILE --json` and read the whole report:
   - `answer`: FEASIBLE, INFEASIBLE or UNDETERMINED. An INFEASIBLE trip comes with the records that conflict, under `conflict`, and `agloe optimize` gives the fixes that take PERSONs out of LOCKs.
   - `missing`: for an UNDETERMINED trip, what has to turn out well for it to work. Each is something to find out. Where those cases are all of some things plus one from each of some lists, the report writes them so, under `missing_in_lists`: `all_of` holds what every case needs, and `one_from_each` the lists, each entry with what it `needs`. It is the same set of cases, written shorter. A case of `"what": "open"` asks that an OFFER has not expired where the FILE cannot tell, and `why` says what to find out: write the time now (`no time now`), find out what its expiry counts from (`not known yet`), or plan the OPTION it counts from (`outside the plan`).
   - `deadlines`, and the BETs under `missing`: when something changes unless someone acts, and what is at STAKE. This is the measure "decide by". A DEADLINE of the kind "opening" is when an OFFER goes on sale: where its places are scarce, that is when to buy. When the traveler learns when places go on sale, write it on the OFFER (its "opens" time). A DEADLINE marked `moves` counts from an OPTION whose time the planners still choose, so each plan gives it its own time.
   - `ways_left`: for each WANT, each route and each right, the ways the FILE lists, and whether a FACT says that those are all. Where nobody has said so, there may be more: look for them before you lock one.
   - `cancelling_now`, `changing_now` and `offer_terms`: what taking back each BOOKING costs now, and what a place of each OFFER would cost to take back once bought. This is the measure "can it be undone". `no_terms_for_cancelling` names the BOOKINGs whose terms nobody has written down: find them out. Write a term as the seller states it: "free until 48 hours before check-in" counts from the start of the stay, and "free for 24 hours after booking" from the purchase, so write when each BOOKING was made. Write when an OFFER goes on sale or expires as the seller states it too: "bookable until two days before the visit" or "until 24 hours before the boat leaves", and when something can first be known: "the length is posted a day before". So with a time that people state from another OPTION: "the visit starts three hours before the flight". Such a start moves with the plan where it counts hours and minutes and the other OPTION's time is still open: write "the shuttle leaves 30 minutes after the tour gets back" while the planners still choose when the tour starts, and "between 15 minutes and an hour after" as the times of a window. A term and a time when something can first be known move with the plan in the same way: "free to cancel until 2 hours before the boat leaves", "the length is posted 2 hours before the visit". A BET under `missing` gives the time that its plan gives, and a row of `cancelling_now` with `term_moves` waits for the plan. Write when the TRIP starts or ends as people say it too: "we are done when the flight home lands", or "when the drive home ends" while the planners still choose when to drive. Write the span of a COMPLETE set of travel the same way: "every ride from the museum to the airport that leaves in the three hours before the flight". A DEADLINE with no time waits for what fixes it, and so does a FACT that the report lists under `untimed`, and a DECISION under `trip_not_known`: find that out.
3. **Rank.** Once the trip is FEASIBLE, run `agloe optimize FILE --json`. Under `first`:
   - `questions`: the question whose answer could change a SCORE the most comes first. Ask the traveler, and write the answer into the FILE as their choice or their ranking, after the DECISIONs already there.
   - `unknowns`: each FACT that nobody has stated, each price that nobody knows (`price_of`), and each rate between two currencies that nobody has stated, that could raise the best SCORE. Find out the ones that could raise it most.
   - `unranked` and `no_wants_yet`: a traveler who has not ranked some WANTs, or has not said what they want. The ranking assumes nothing about them until they do, so ask them. If they do not answer and the others have to move on, one of the others can decide to go ahead without it: write that DECISION, and the report lists it under `gone_ahead` until the traveler says something.
   - `no_amounts`: a traveler who said that spending less is better, but not what is fine to spend and what is too much, or that more of something is better, or fewer, but not how many are fine and how many too few or too many. Until they say, it only breaks ties. Ask for the two amounts in their own words, or offer two real plans that differ in it and ask which they would rather have.
   - `set_aside`: a traveler whose ranking and choices do not fit together. Their latest ones count, and the ones listed are set aside. Ask the traveler whether those still hold, and undo whichever one they no longer stand by.
4. **Choose the next action**, in this order:
   1. **Something forced, soon.** A DEADLINE or a BET that falls before you can learn more. Weigh it (below), tell the traveler what it rules out and what undoing it costs, and lock or buy only with their yes.
   2. **Something to find out.** From `missing` (or `missing_in_lists`), from `unknowns`, and from lists in `ways_left` that nobody has said are complete. Take first what is most at stake, or what decides the most: an option that rules out a lot is worth knowing about early.
   3. **Something to ask.** The first of `questions`, or a WANT the traveler has not ranked.
   4. **Nothing.** Leave the trip open. Say what will force the next decision, and when.
5. **Write the result into the FILE**, and check again.

## Weighing a LOCK

`agloe weigh FILE --json --option ID` works out two measures for one OPTION, with a search for each, so ask for it when a LOCK is near rather than every time:

- **What it rules out.** For each PERSON who could take part in the OPTION, supposing they do: whom no plan that works then has in which OPTION, and the best SCORE left. To weigh a LOCK for several people at once, give it as `--variant` with one PIN for all of them.
- **What hangs on it.** The best SCORE with the OPTION UNAVAILABLE, or that no plan works without it. Without an option, a route or the ways to deliver a WANT, the trip may not work at all: then it is upstream of everything else, and its scarcity matters most.

`agloe weigh FILE --json` weighs every OPTION, every WANT's ways and every route. It can take half a minute on a trip with forty options. Read it across the options of one open part, such as the flights home: the option that rules out the most narrows the trip the most, and the one on which the most hangs is the one to protect.

Both measures need a plan that works in the worst case. While the trip is UNDETERMINED, find out what `missing` or `missing_in_lists` asks first.

To show the traveler a LOCK before they say yes, ask `agloe optimize FILE --variant VARIANT`: it shows the plan with the LOCK beside the plan without it. A VARIANT comes with the question and is never written in the FILE.

## Talking with the traveler

- A LOCK is the traveler's DECISION. Ask before writing one, and say what it rules out, what undoing it costs, and what forces it now.
- Every DECISION says who made it, `by`, and when, `at`: the traveler who said it and the time they said it, not the time you write it down. A later ranking or choice of theirs outranks an earlier one by that time.
- Keep questions to one at a time, with the options and what each means for them.
- Say what you left open and why: "I have not booked the Kyoto hotel. Three are still free to cancel until 1 March, and nothing forces a choice before then."
- Before you say that a choice is still open, look again at what keeps it open. A booking for one order of the cities may leave the other order needing a place that is running out. When that place is gone, write it as UNAVAILABLE and check: if it settles the choice, tell the traveler so. To keep both orders open, hold both while both can still be cancelled for free.
- Agloe judges nothing. When the measures disagree, such as a cheap fare that cannot be undone and a dearer one that can, put both in front of the traveler.
