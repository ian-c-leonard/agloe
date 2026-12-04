# 0010. A VARIANT comes with the question, and is never written in the FILE

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Ian Leonard

## Context

Release 0.2 compares VARIANTs side by side ([roadmap](../ROADMAP.md)). The vocabulary says what a VARIANT is: a named what-if version of the TRIP, defined by its PINs, and a PIN is a LOCK that applies only inside one VARIANT. The COMPILER checks each VARIANT separately, with every LOCK that holds and every PIN of that VARIANT. One VARIANT never changes another, or the TRIP's own answer ([vocabulary](../../spec/vocabulary.md), "VARIANT" and "PIN"; [foundation](../../spec/foundation.md) D4 and G5).

Sam is planning an evening in River North, and has decided nothing yet. "Suppose I go to the blues bar" is a VARIANT with one PIN: the blues bar, with Sam. "Suppose I have dinner and then go to the blues bar" is another, with two PINs. Each gets its own answer from the COMPILER: the first works, and the second cannot, because dinner ends after the show starts. The OPTIMIZER shows the plan that comes first for each beside the TRIP's.

## Options considered

Where a VARIANT lives:

1. **It comes with the question.** An agent asks `agloe check` or `agloe optimize` about the FILE and about these VARIANTs, and the answer covers both. The FILE stays as it was.
2. **It is written in the FILE,** as a DECISION that holds its PINs. Everybody who reads the FILE later sees the what-ifs that were asked, and so does the view. But the FILE then has to say what a VARIANT may become after it is written, whether it is undone whole or PIN by PIN, and how a what-if that nobody wants any more leaves it. That serves people who edit one FILE together, which nothing in Agloe does yet.

How a VARIANT is shown beside the TRIP:

1. **First by how its plan differs from the TRIP's plan shown first,** with the plan itself, its SCOREs and its money after that, and the COMPILER's whole report on it available.
2. **Only against the LOCKed steps.** Before much is LOCKed, that says little about what changes.

## Decision

A VARIANT comes with the question (option 1), and it is shown first by how its plan differs from the TRIP's plan shown first, with everything else about it available (option 1).

- A VARIANT has an id, a name, and one PIN or more. Each PIN has its own id, an OPTION of the FILE and the PERSONs who take part, as a LOCK has. The ids differ from each other and from every id of the FILE, so a conflict can name the PIN.
- `agloe check` and `agloe optimize` take each VARIANT as JSON text after `--variant`, and their MCP tools take a list of them under `variants`. The schema shapes a VARIANT under `$defs/variant`. A VARIANT is read as strictly as a FILE, and one that does not follow the format is refused, as a FILE is.
- The COMPILER checks the TRIP as before, and then each VARIANT, in the order asked: the TRIP with every LOCK that holds and each PIN of the VARIANT as one more LOCK. Each VARIANT has a report of its own. The answer that comes first, and how the command ends, are about the TRIP.
- The OPTIMIZER ranks the plans of the TRIP alone, and then shows each VARIANT beside them by the plan that comes first for it: first who that plan has in other OPTIONs than the TRIP's plan shown first, then whether it comes first for sure, each PERSON's SCORE under the same middle weights and the money of the plan in each currency, or its answer where no plan of it works. As JSON, each VARIANT has the COMPILER's whole report on it as well, and `agloe check` with the same VARIANTs gives that report in words. The TRIP's plan shown first is the plan the group would follow now, and it is the LOCKed plan once everything is LOCKed.

## Consequences

- An agent asks about a what-if without changing the FILE, and reads the answer beside the TRIP's.
- Nobody reading the FILE later sees which what-ifs were asked. Writing VARIANTs into the FILE waits until people edit one FILE together, and needs a decision of its own.
- Each VARIANT costs one more check of the TRIP, and one more ranking in `agloe optimize`.
- The view shows the TRIP alone.
- Supposing a LOCK away, and supposing a FACT ("suppose the ferry is full"), are not VARIANTs. Each needs a decision of its own.
