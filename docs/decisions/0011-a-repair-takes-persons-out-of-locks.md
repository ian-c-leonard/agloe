# 0011. A repair takes PERSONs out of LOCKs

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Ian Leonard

## Context

Release 0.2 includes repair when the agreed ITINERARY stops working ([roadmap](../ROADMAP.md)). The agreed ITINERARY is the one that the LOCKs fix. When a new FACT makes the TRIP INFEASIBLE, the OPTIMIZER first proposes the fixes that change the fewest LOCKs and BOOKINGs and affect the fewest PERSONs, and only then ranks them by SCORE. The owners of the LOCKs accept or decline each fix ([foundation](../../spec/foundation.md) F4, B2 and B3).

Alex and Sam have tickets for the boat tour at 11:00 am, and both are LOCKed into it. Alex is also LOCKed into the museum visit at 10:00 am. A new FACT says that the visit runs until noon. Now no plan works: Alex cannot be on the boat and at the museum. The COMPILER says so, and names the records that conflict. Nobody has been told what to do about it.

A fix is a set of changes to the DECISIONs. A DECISION is never edited, so each change is a DECISION that undoes a LOCK, perhaps with a new LOCK for the PERSONs who stay. The OPTIMIZER then picks the other OPTIONs freely, as it does for any plan.

## Options considered

What a fix may take back:

1. **Whole LOCKs.** A fix undoes LOCKs, each with all of its PERSONs. Alex's trouble is fixed by undoing the boat tour, for Alex and for Sam, or by undoing the museum visit.
2. **PERSONs out of LOCKs.** A fix takes some PERSONs out of a LOCK, and keeps the LOCK for the others. A LOCK with nobody left is undone whole. Alex's trouble is fixed by taking Alex out of the boat tour: Sam still goes. That changes one LOCK and affects one PERSON.

How fixes are counted, in this order, as F4 has it:

- **Changes to LOCKs and BOOKINGs:** each LOCK that the fix touches counts once, and so does each BOOKING left unused for a PERSON taken out of a LOCK. The plan shown first decides whether they still use it for any OPTION of that LOCK. Taking Alex out of the boat tour counts the boat LOCK and Alex's ticket: two changes.
- **PERSONs affected:** each PERSON that the fix takes out of a LOCK.
- **Then SCORE:** of the fixes that are equal on both, the OPTIMIZER ranks their plans as it ranks the TRIP's, and the plan that comes first for a fix stands for it.

## Decision

A fix may take one PERSON out of a LOCK or take back a whole LOCK: either is allowed. The OPTIMIZER finds the smallest fixes by taking PERSONs out of LOCKs (option 2), and a LOCK with nobody left is undone whole. Taking more PERSONs out never stops a fix working, so where a fix leaves PERSONs in a LOCK, undoing that LOCK whole works too, and the PERSONs of the LOCK can choose it instead.

- The OPTIMIZER repairs only a TRIP that is INFEASIBLE. Where no plan works even with every LOCK undone, as where the conflict holds no LOCK, no fix of LOCKs helps, and the report says so.
- A fix is the smallest set of PERSONs to take out of LOCKs, by the count above. The report lists the fixes with the fewest changes, then the fewest PERSONs affected, a few of them, each with the plan that comes first for it, its SCOREs, the LOCKs it changes and the BOOKINGs it leaves unused.
- Each fix says the DECISIONs that would make it: for each LOCK it touches, one that undoes it, and one that LOCKs the PERSONs who stay. The owners decide whether to make them. The OPTIMIZER writes nothing into the FILE.
- Nothing here asks the PERSONs of a LOCK to agree with each other through agloe. Who accepts a fix is for the people, and their agent writes the DECISIONs they make.

## Consequences

- An agent with an INFEASIBLE TRIP gets the smallest ways out, in DECISIONs it can propose to the people who own the LOCKs.
- Fixes are found by trying sets of PERSONs to take out of LOCKs, the smallest first, with the COMPILER checking each. A TRIP with many LOCKs and a conflict that needs many changes takes longer.
- A FACT that made the TRIP INFEASIBLE stays: a fix never questions what the world says. Whether a FACT is wrong is for a person to say, with a correcting FACT.
- An UNDETERMINED TRIP gets no fix here: its report already says what would have to be found out.
