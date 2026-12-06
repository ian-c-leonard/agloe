# 0018. A later statement outranks an earlier one

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard. He asked for one principle of how a FILE changes, rather than a ruling for each kind of statement.

## Context

A FILE records what each PERSON has said: what they want, how they rank it, which of two plans they would rather have, what they lock. People change their minds. Sam ranks live blues first, and later chooses staying in over the blues bar. The blues bar delivers more of what Sam ranked first, so no set of weights agrees with both. Something has to say what the OPTIMIZER weighs Sam's WANTs by.

Questions like this come up for each kind of statement that a PERSON can make. Settled one at a time, each gets a rule of its own, and the rules drift apart.

## Options considered

1. **Weigh by the ranking alone.** The OPTIMIZER drops every choice of a PERSON whose choices and ranking clash. Sam's newest answer is ignored, and so is every answer Sam gives after it, until somebody edits the ranking.
2. **Refuse the FILE.** A change of mind is ordinary. A FILE that the format refuses stops all planning until somebody settles the clash.
3. **One principle for every statement.** A PERSON's later statement outranks their own earlier one. Nothing is deleted, and nothing is settled silently.

## Decision

Option 3, in four parts.

1. **The FILE records what each PERSON said.** A ranking or a choice names the PERSON whose WANTs it weighs, and like every DECISION it says who made it and when. Later means made at a later time, and of two made at one instant, the one that comes later in the FILE.
2. **Nothing is deleted.** A change of mind is a new statement. The earlier one stays in the FILE.
3. **A PERSON's later statement outranks their own earlier one** on the same subject. Nobody's statement outranks another PERSON's.
4. **A clash is never settled silently.** Agloe plans from the latest statements that fit together, names each one it sets aside, and says that it is open, for the agent to settle with that PERSON. What is open never stops planning.

## How it is built

- **Rankings and choices.** Where no set of weights agrees with all that a PERSON has ranked and chosen, the OPTIMIZER goes through their rankings and choices from the last to the first. It keeps each one where some set of weights agrees with it and with every one it has kept, and sets aside the others. A choice with which no set of weights agrees even alone is set aside too. The OPTIMIZER weighs the PERSON's WANTs by those it keeps. A WANT that only a ranking set aside ranks is weighed as if nobody had ranked it, and the report does not list it as still to be ranked: what is open is that the ranking was set aside.
- **The report.** For each such PERSON it says, as open, which rankings and choices it sets aside, and that the agent should ask the PERSON whether they still hold. As JSON, `set_aside` lists each PERSON with the ids of those DECISIONs.
- **One answer.** The reference OPTIMIZER and the solver read the same rankings and choices, so they rank by the same weights.

## Consequences

- Sam's choice stands. The ranking stays in the FILE, the report names it as set aside, and the OPTIMIZER ranks by the choice, under which live blues weighs nothing for Sam.
- Each new answer counts. A PERSON who answers the OPTIMIZER's questions is never ignored because of something they said before.
- Each PERSON's weights are their own, so the statements of two PERSONs never clash in this way.
- The time at which each ranking and choice is made carries meaning. An agent writes the time at which the PERSON said it, not the time at which the agent writes it down.
