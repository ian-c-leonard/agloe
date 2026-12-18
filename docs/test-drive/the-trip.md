# Plan a weekend in Chicago with Agloe

This page is all an AI agent gets for the test drive of Agloe 0.1. The agent writes a FILE for the trip below and checks it with `agloe check`. The aim is a FEASIBLE plan that covers every commitment. If a missing detail prevents that, name the question and its source. Keep assumptions about ticket terms out of the answer.

## Agloe

Agloe checks trips. A trip is written down as one JSON FILE. The FILE lists the PERSONs, the PLACEs, the OPTIONs (things that happen at a time and that the trip may include, such as a museum visit, a train or a night at a hotel), the WAYs (walks and other travel that is there whenever someone needs it), and three kinds of record: FACTs about the world, WANTs of the PERSONs, and DECISIONs, such as a LOCK that says who takes part in an OPTION. A BOOKING is a right that someone has already bought. An OFFER is one that can still be bought. A BUDGET is money that OPTIONs and OFFERs draw on.

The COMPILER reads the FILE and gives one of three answers. FEASIBLE means the trip works, and the report shows a plan. INFEASIBLE means the trip cannot work, and the report names the records that clash. UNDETERMINED means the FILE does not say enough, and the report says what is missing. Terms in capitals have exact meanings.

Two commands are all you have:

- `agloe schema` prints the JSON Schema that every FILE follows.
- `agloe check FILE` checks a FILE and prints the report. Add `--json` for the report as JSON. Give `-` in place of `FILE` to read the FILE from standard input.

Plan as a careful travel planner would. Write what the trip below says, and what any careful planner knows without asking, such as that a meal at the hotel needs no ticket. Keep a list of the FACTs that come from such knowledge rather than from the page. Where something is truly unknown, leave it out and let the report tell you what it needs.

## The trip

Alex, Sam and Jo spend a weekend in Chicago, on Friday 14 and Saturday 15 May 2027. All times are Chicago time unless they say otherwise. It is now 9:00 am on Thursday 3 December 2026. Everything below was said, found out and decided by then: where the FILE asks when, write that time.

**Friday, Alex alone.** Alex wakes up at the hotel; the trip starts there at 7:00 am. Breakfast at the hotel is at 8:00 am and takes 45 minutes. Alex visits the Art Institute from 10:00 am to noon, and has a timed ticket for it. Lunch in Millennium Park is at 12:30 pm and takes an hour. The architecture boat tour leaves the river dock at 2:30 pm and lasts 90 minutes; boarding closes 15 minutes before it leaves, and Alex has a ticket. Dinner is in River North at 7:00 pm. There are two restaurants there: a deep-dish pizza place, where dinner takes 90 minutes, and a tavern, where it takes an hour. Deep-dish pizza is a must for Alex. At 9:00 pm Alex sees a blues show, for which Alex has a ticket, and it ends at 10:30 pm. The club's doors close 10 minutes before the show. The night at the hotel starts at 11:30 pm and lasts eight hours. Alex has booked the room.

The walks: hotel to the Art Institute 10 minutes, the Art Institute to Millennium Park 5 minutes, Millennium Park to the dock 20 minutes, the dock to River North 15 minutes, River North to the club 15 minutes, the club to the hotel 20 minutes, and the hotel to Willis Tower 15 minutes. The same walks go the other way in the same time.

**Saturday, all three.** Breakfast at the hotel is at 8:00 am again, for Alex, and takes 45 minutes. Sam arrived late on Friday night and starts the trip at the hotel. Jo lives in Chicago and starts the day at home; the train from home to the Art Institute can be taken at any time and takes 30 minutes, and so does the train back.

At 10:00 am Alex and Sam go up the Skydeck at Willis Tower, for 90 minutes. A view from high up is a must for Alex, and the Skydeck gives one. Jo is afraid of heights: a view from high up is a must-not for Jo. Alex already has a Skydeck ticket for 10:00 am. Sam does not: the Skydeck offers tickets for that time at 32 dollars each, it has 40 of them left, and the offer ends at 5:00 pm on Thursday 13 May. The Art Institute and Skydeck confirm that visitors can arrive at the advertised start for every visit on these two days. Meanwhile Jo goes to a free gallery talk at the Art Institute from 10:30 to 11:30 am, which needs no ticket.

All three meet for lunch in Millennium Park at 12:15 pm, for an hour. The walk from Willis Tower to the park takes 20 minutes. After lunch Jo takes the train home. Jo must end the trip at home.

Alex and Sam fly to Denver from O'Hare at 5:00 pm. The flight takes 2 hours 30 minutes, and bag drop closes 45 minutes before it leaves. Both have tickets. The Blue Line from the hotel to O'Hare can be taken at any time, and takes between 45 minutes and an hour, depending on the trains. Alex and Sam must both end the trip in Denver, and the trip ends at 7:30 pm Chicago time.

Alex has a suitcase. It spends Saturday in the hotel's luggage room until Alex collects it, and Alex has to take it to the flight. Collecting it takes 5 minutes, at any time of day. The airline confirms that Alex can carry this suitcase into the cabin to Denver without a separate reservation or fee. Both travelers must arrive by the bag drop cutoff even with cabin luggage.

**Money.** Alex and Sam share one trip budget of 600 dollars; Jo pays for nothing. The hotel room is booked: cancelling it is free until 6:00 pm on Wednesday 12 May, and costs 189 dollars after that. The room and every ticket already bought were paid for before the trip budget was set up, with other money, and their prices do not matter here. Sam's Skydeck ticket is still to buy, and the trip budget pays for it.
