# 0042. A LOCK can list OPTIONs in order

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that a choice written as a list in order means "take the first one that is still possible": the 6 pm sushi on Tuesday, or else the 8 pm one, or else Wednesday. What "still possible" means, and how a FILE writes it, was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

Two travelers want the 7 pm table on Saturday, and if it is gone the 9 pm one, and if that is gone too the 7 pm table on Sunday. Seats go on sale at one moment and can sell out within a minute, so the agent buying them needs the whole order before it starts. A LOCK names one OPTION. So a FILE can say only the first choice: when the 7 pm table sells out, the TRIP is INFEASIBLE until somebody writes a new LOCK, and the order that the travelers gave lives only in the agent's notes.

## Options considered

1. **A LOCK lists OPTIONs in order, and takes the first that is still possible.** One is still possible where some plan might work with the PERSONs in it, by what the FILE says: it works in some best case. Every rule then reads the TRIP with a LOCK on that OPTION.
2. **The first that works for sure.** A table that might still be free, but that nobody has confirmed, would be passed over for the next one, against the order that the travelers gave.
3. **A plan that branches:** the TRIP is FEASIBLE where whichever OPTION is taken works, however the unknown FACTs turn out. Where nobody knows whether the 7 pm table is free and the 9 pm one surely is, the TRIP is FEASIBLE. But no one plan can be shown for it, and every check would have to work out which OPTION each possible world takes.
4. **A list in no order: any one of them.** A must on a WANT that those OPTIONs SATISFY says that already, and the OPTIMIZER then picks the best.

What similar formats do: a CSS `font-family` lists fonts in order, and a browser uses the first one that it has. In school choice, each applicant ranks schools, and gets the first one on their list that still has room for them. Both read a list in order as "the first that is possible", and nothing else.

## Decision

Option 1.

```json
{ "id": "lock-dinner", "lock": ["steak-early", "steak-late", "steak-sunday"], "persons": ["alex", "sam"], "by": "alex", "at": "2027-05-08T10:00:00-05:00[America/Chicago]" }
```

- **Still possible is what the FILE leaves open.** The LOCK takes the first OPTION of its list with which some plan might work: one that no FACT rules out. When a FACT says that no table is left at 7 pm, it takes the 9 pm one.
- **Several such LOCKs take theirs in the FILE's order.** The first takes the first OPTION of its list with which each LOCK after it can still take one of its own, the next the first of its own that is still possible with that, and so on.
- **Everything else is as for a LOCK of that OPTION.** Both checkers, the OPTIMIZER, `agloe weigh` and every rule read the TRIP with a LOCK of the OPTION that it takes, with the same id. Each TRIP that they rank or weigh takes its own, so a VARIANT, or an OPTION supposed UNAVAILABLE, can leave the LOCK the next OPTION of its list.
- **None still possible is INFEASIBLE.** The records that conflict are found with the LOCK read as asking for any one of its OPTIONs, so they say why each of them is ruled out. A fix that takes PERSONs out of the LOCK LOCKs those it leaves into the same list.
- **The report says which it takes.** The report gives each such LOCK in order. It says which OPTION it takes and which it skips with the preceding choices fixed. In JSON, `firsts` says the same. The report checks DEADLINEs with all those choices fixed. An UNDETERMINED report is about the TRIP with the LOCK on the OPTION it takes now, and says that a FACT found out later that rules it out moves the LOCK on to the next.
- **A list holds two OPTIONs or more, each once.** A LOCK of one OPTION names it alone, as before.

## Consequences

- The format gains a list as the `lock` of a LOCK.
- An order of choices given ahead of a sale is written in the FILE, and a sold-out OPTION moves the LOCK on with no new DECISION.
- Where nobody knows whether an earlier OPTION is still possible, the TRIP is UNDETERMINED until somebody finds out, though a later one would surely work. That is what the travelers asked for: the earlier one if it can be had.
- A PIN names one OPTION, as before.
