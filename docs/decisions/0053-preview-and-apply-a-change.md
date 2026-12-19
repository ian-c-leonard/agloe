# 0053. Preview a change before writing it

## Context

An airline moves the flight. A traveler needs to know whether the connection still works, which statement changed and what the party has paid. An agent can read the notice. The COMPILER can check its consequences.

## Decision

Ian chose a preview followed by an explicit apply. Rewriting the entire FILE makes a small change hard to review. A VARIANT can add a PIN but cannot correct a departure time. A proposal therefore contains only the records to append, grouped as they are in a FILE. It lives outside the FILE.

The command checks both versions. It identifies the records displaced by this proposal and compares the timing risk and the known money on each side. Money paid or owed stays visible even where the COMPILER cannot show a new plan. A missing plan gives no price for outstanding purchases. It gives the contents of the proposal, the two reports, the evidence behind them and a digest of the FILE, proposal and any VARIANT arguments, including their text and order. The person reviews the change. Only an explicit apply with that digest can write it. The digest detects stale input, as a conditional write does. It does not establish consent. The agent must obtain that separately.

Where someone is counting on an optional part of the day, the same answer on both sides can hide its loss. An agent can pass the same VARIANTs to the two checks and see each answer side by side. A PIN asks who could take part. It leaves the choice with the travelers. Its id and references must work on both sides, so use a separate check for a new OPTION that exists only after the proposal.

## Consequences

The same reader checks both versions. A true observation may make a TRIP INFEASIBLE. It is still worth recording. A proposal cannot edit an existing record in place or silently invent who made a DECISION. The command shares the local view's in-place writer and its limits. Keep other editors closed during a write. A writer that ignores the lock can still interfere.
