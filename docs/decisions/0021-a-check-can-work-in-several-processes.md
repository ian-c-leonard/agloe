# 0021. A check can work in several processes

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A check of an UNDETERMINED TRIP spends most of its time on the smallest sets of unknown FACTs that are enough: finding them, and then, for each set, what each of its FACTs has to be, what has to be bought, and, in a FILE with a cap, one plan that works. Each set is worked out on its own, and one computer has many cores. An agent's draft of a weekend in Chicago took five minutes in one process.

The speed of a check must never change what Agloe says.

## Options considered

1. **Several processes where the command asks for them.** `agloe check --jobs N` works on the sets in N processes. One process is the default.
2. **As many processes as the computer has cores, by default.** Fastest without a word, but a check would take every core of the computer, and a person who runs several checks at once, or an agent that runs them beside other work, gets slower everything else.
3. **Threads.** The search runs in Python, which runs one thread at a time, so threads would not be faster.
4. **Nothing new.**

## Decision

Option 1. A check works in one process unless it is asked for more, with `--jobs N` on the command line or `jobs` in the MCP tool. The OPTIMIZER's report holds checks of its own, and `agloe optimize` takes the same number for them.

- **The report is the same whatever the number.** Each set is worked out alone, in the order of the sets, and the processes give back what they found in that order. What a process learns while it searches only saves it work: no answer turns on it.
- **Only the sets are shared out.** The answer, the search for the sets and the plan shown are found in one process, as before. The search for the sets asks one question after another, each about FACTs close to those of the one before, and most are answered from what the questions before it learned. Asked in other processes, several at once, each took twice as long, and the search was no sooner.
- **The OPTIMIZER's checks are shared out whole.** For each like and dislike that the plan shown first leaves out, its report holds the COMPILER's answer for the TRIP with it as a must, or a must-not. Each such check works in one process, several at once, and the processes give back what they found in the order of the likes and dislikes. On a weekend in Porto for three travelers, eight such checks took two and a half minutes in one process, and one of them took forty seconds. Where no plan works, the TRIP is checked as `agloe check` checks it.
- **The processes start when a check first needs them and stop when it is done.** Each takes a few runs of sets that follow one another, so that none waits long for another. A process keeps what it learns for the runs that come to it later in the same check.

## Consequences

- `agloe check`, `agloe optimize` and their MCP tools take a number of processes, 1 or more.
- A check is sooner where working out the sets takes much of its time. Where finding them takes most of it, as for the weekend in Chicago, several processes save little.
- The tests check that every UNDETERMINED example, and random TRIPs of every kind, give the same report in several processes as in one, and that every example whose plan shown first leaves something out gives the same OPTIMIZER's report.
