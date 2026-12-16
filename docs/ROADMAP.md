# Roadmap

Agloe grows in releases, each built on one that already works. Before 1.0, anything may still change.

## 0.1: the COMPILER

- The format, defined by a published JSON Schema and an executable specification whose examples are its tests.
- The COMPILER: for any TRIP it answers FEASIBLE, INFEASIBLE or UNDETERMINED, and reports every FINDING with its evidence, including DEADLINEs and BETs.
- A command line, a Python library and an MCP tool, so an AI agent can use the COMPILER from the start.

0.1 is built in steps along one fictional trip to Chicago: one connection, a full day, a group, several days, musts and must-nots, OFFERs, BOOKINGs and BUDGETs, OBJECTs and CAPABILITIES, DEADLINEs and BETs, and the tools for an AI agent.

0.1 is done when the COMPILER gives the right answer at every step of that trip, and an AI agent plans the trip with it. The agent gets a one-page description of the trip and of Agloe. It writes the FILE, reads the COMPILER's reports, and ends with a FEASIBLE TRIP, with no other help. A second planner must also pass the [independent trip exercise](acceptance/README.md) on unseen briefs. A correct result can be a specific question or evidence that no plan works. Reviewers check the travelers’ requirements, sources, commitments and money against the original briefs, including after a change and a handover.

## 0.2: the OPTIMIZER

- The OPTIMIZER: ranking FEASIBLE ITINERARIES by SCORE, with each PERSON's SCORE shown beside the total.
- Comparing VARIANTs side by side, fairness reporting, and repair when the agreed ITINERARY stops working.
- WANTs that measure an amount of the whole ITINERARY, in the PERSON's own amounts for what is fine and what is too much, starting with spending less: on the whole TRIP, or on what might SATISFY one WANT, such as the flight home. How many OPTIONs SATISFY a WANT, more or fewer, less time in them or more, such as less driving or more time at the onsen, when they start, later or earlier, and when they are over, earlier or later, take the same shape. Where the planners choose when an OPTION starts, or how long it takes, the plans set it at the amounts that PERSONs named and at amounts in between, and the PERSONs choose between them.
- Starter WANTs for basic needs, such as a bed each night, which an agent adds to a FILE where they fit, and the OPTIMIZER counts.
- Measures that an agent can plan by, each standing alone: in every report, the ways left and whether the FILE says that those are all, and what a place of an OFFER costs to take back; on demand, what a PIN rules out and what hangs on the ways. A first skill turns them into one method of planning, which an agent reads: keep useful alternatives open and settle choices when the travelers want certainty or when waiting has a cost.

Later releases are planned once 0.2 works.

## The view

The command `agloe view FILE` shows a TRIP to a person, on a page served from their own machine. The page updates each time the FILE changes.

- First step: the COMPILER's answer and report.
- Later steps: drawings of the TRIP, and ways to change the TRIP by hand.

The view is built alongside the releases and does not delay them.
