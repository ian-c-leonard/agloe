# 0013. Starter WANTs are records that a command prints

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Ian Leonard, who set the shape and the test for the rest: a PERSON, through their agent, can say in the FILE what they mean, and Agloe assumes nothing they did not say.

## Context

Every traveling PERSON starts with a few WANTs for basic needs ([foundation C8](../../spec/foundation.md)): a bed each night, getting home at the end of the TRIP, and breakfast, lunch and dinner each day. Kai's trip to Japan is FEASIBLE with five nights in Kyoto and no bed, because nothing in the FILE asks for one. [Decision 0012](0012-a-want-can-count-each-day.md) lets a WANT count each day, so the FILE can now ask.

The COMPILER and the OPTIMIZER read only what the FILE holds. Where would the starter WANTs live, and how does a FILE come to hold them?

## Options considered

1. **The checkers add them.** Every TRIP has them unless the FILE says otherwise. Nobody sees them in the FILE, and a TRIP means more than its FILE says.
2. **A command prints them.** `agloe starters FILE` prints the starter WANTs as records that fit the TRIP. An agent adds those that fit, and each is then an ordinary WANT in the FILE, which anybody can change or drop.

The details of the second option:

- **The clocks of each day.** A bed each night runs from 3 pm until 6 am, on the clocks of some time zone. Kai's TRIP starts and ends in Seattle, and every night is in Japan. Neither the TRIP's times nor its PLACEs say where a PERSON sleeps, so the command asks for the time zone, and the agent gives it.
- **Who holds them.** Each PERSON of the FILE, since the FILE does not say who travels. The agent leaves out a PERSON who does not.
- **How strongly.** A bed each night and each meal are likes ([decision 0012](0012-a-want-can-count-each-day.md)). Getting home is a must, as the foundation has it: a TRIP that leaves Kai in Kyoto does not work. It is one WANT for each PLACE that PERSONs start from, and it ends the TRIP there. A PERSON whom no FACT starts anywhere gets none, and the command says so.
- **The ranking.** A bed each night ranks highest. For each PERSON who would hold it, the command prints their ranking with it first and the rest as it was. The meals and getting home are left for the PERSON to rank, so the OPTIMIZER's NOTE names them until they do.
- **Staying together.** A WANT to be together, about every OPTION, that every PERSON likes ([decision 0051](0051-people-can-want-to-do-things-together.md)). Each PERSON ranks it above what they only mildly like and below what they care about a lot, and can move it.
- **What the format cannot say.** The foundation also names rest. The format has no WANT for it yet, so the set leaves it out.

## Decision

Option 2: a command prints the starter WANTs, and only the FILE holds them. The set and how the command fits it to a TRIP are in [spec/starters.md](../../spec/starters.md). An agent can call it from a shell or as an MCP tool.

## Consequences

- The COMPILER and the OPTIMIZER stay readers of the FILE alone. Everything a SCORE counts is in the FILE, where the PERSON can see it.
- The command never writes the FILE. The agent decides which starter WANTs fit, with the PERSON, and adds them.
- A WANT for each day needs the TRIP's start and end. Where the FILE has neither, the command prints getting home alone, and says what it needs for the rest.
- A change to the set is a change to `spec/starters.md` and the command, and reaches a FILE only when an agent adds it.
