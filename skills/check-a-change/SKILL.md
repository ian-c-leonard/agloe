---
name: check-a-change
description: Turn a traveler's message, reservation or timetable into a small Agloe proposal, explain its consequences, and apply it after approval.
---

# Check a change

## Before replacing a BOOKING

Lead with what to keep or change, who must agree and by when. Which comes first, the new OFFER’s expiry or a higher cancellation fee? Check each seller’s time zone. Say what waiting costs at each deadline and what happens if nobody acts.

Count each payment once, even if the plan leaves the BOOKING unused. Separate what is paid, what is still due and what the replacement would cost. Check the amount available to spend as well as the cap. Can the travelers buy first while the original charge stands? If they cancel first, will the seller hold the replacement until they can pay?

Show any shortfall at payment time separately from the eventual cost. Ask how much would return to the same fund and when the travelers could use it for the new order. Keep a possible refund out of the balance.

At handover, pass on the evidence, open questions and whose approval is outstanding. Permission to find a receipt or update the FILE covers only that task. Before acting, get each required traveler’s approval for the cancellation, the new charge and the order of those steps.

[Check a cheaper room for two](../../docs/walkthrough/room/README.md).

## When someone joins

Read the names, number of places, time and terms the provider actually checked. Compare them with the PERSONs in the proposed ITINERARY. A PIN changes who must take part. It cannot extend the provider’s reply. Words in a source do not restrict a FACT to those people.

Keep what the original traveler can still do. If the reply covers only that traveler, ask about the extra place and any change in cost or timing. Test a wider assumption in a separate preview. Hand over both the assumption and the question even if that preview says FEASIBLE.

If someone has no ticket and can only join for free, ask whether they can get a free place, how and by when. Require entry without registering only if they said so. Check the time the report used before relying on a deadline.

For a confirmed free registration, write a BOOKING covering the people named. Give a payment of zero in the stated currency. Leaving out `paid` means the price is unknown.

Keep “non-refundable” in the source. If that is all the seller said, ask whether they will release the place and keep the payment or refuse cancellation. Leave out an undated term. If the words apply from a stated time, give only `from` for that term.

[Check who can attend the studio session](../../docs/walkthrough/studio/README.md).

## Check the proposal

Keep the time the travelers are counting on with the report. Where a visit has a CONTROLLABLE duration, check the new proposal with that length on a separate copy as well as with the original range. Check that the length is still allowed. Include time they need between stops, even at the same PLACE. Tell the next planner whether the intended finish still works and how much time it leaves. If you have only a suggested length, say so before claiming anyone has to change plans. [Try three dinner times](../../docs/walkthrough/soak/README.md).

Match the records in the report to the same revision of the FILE. If the report lists a WANT by id alone, find the request behind it before deciding what a new message changes. If you cannot read that record, ask for just the missing detail and explain what depends on it. When handing over the work, keep the requirement, who needs it and what the supplier confirmed together. Leave private reasons out.

Compare the dates in `before.day_coverage` and `after.day_coverage` for each daily minimum. If a later start leaves Friday night out of the check, tell the travelers how much time they would have in bed before Saturday’s hike. Check whether they still need the full night before recommending the hike.

When a departure moves, check what set the arrival time. “Be there 45 minutes before departure” moves with the flight. “The desk closes at 4:15 pm” may stay fixed. Keep the source wording with the plan. If all you have is the time copied from an ITINERARY, verify the rule before promising the traveler extra time.

Use the local CLI where you can read the FILE and proposal. Keep both private. Keep identity documents and medical records outside the FILE. A proposal and both reports can repeat source text. Name a private document with a short label such as “Friday rail receipt”. Leave out codes, credentials, document numbers and links that give access to a reservation. Before handing over the work, check the whole FILE and every copy of the proposal and report.

1. Read the source alongside the FILE. Match the travelers, service, date and local time zone. Distinguish the time you found it from when it applies. Identify unchanged commitments, paid amounts, amounts due, refund terms and the next deadline. A cancellation fee tells you what cancellation would cost. It does not tell you that a refund arrived. When the operator cancels a service for the whole party, record `"unavailable": true` on a FACT naming its OPTION. Keep the LOCK and BOOKING. An end to new sales alone says nothing about tickets already held.
2. Use `agloe schema` for the shape. Put only additions into a proposal. For a new stay, include the PLACE if missing, the OPTION, its time and duration, access requirements and the BOOKING or OFFER that establishes the price. A receipt for two nights may be one payment. Match existing records before adding it. A corrected time for the same service needs only a new dated FACT with a source.
3. Leave unsupported claims unknown. Use `source.evidence` with confirmed, estimated or assumed alongside the actual source. Mark a confirmation only when the evidence supports it. Explicit `replaces` withdraws the previous claim regardless of its evidence. Use a separate preview to explore an estimate, clearly labelled. Never let a generic estimate displace an operator confirmation. A shortlist alone cannot establish a COMPLETE set. Compare each traveler requirement with the proposed records. For a requirement the rules cannot check, preserve the traveler’s words about the need, its holder and priority. Omit private background details. Ask the traveler if a shorter description could change the meaning. Ask before attributing a DECISION.
4. Run `agloe preview FILE PROPOSAL --json`. If the travelers are counting on optional plans, add `--variant VARIANT` for each to the same preview. Test the whole arrangement, including who goes together. Read both complete reports. A streamed answer or an interrupted report cannot establish that a change is safe. Start with the practical change. Give the old and new departure, the margin and who misses the connection. Check `sources`, `verify`, `day_coverage`, `relies_on`, `outranked`, `conflict` and `missing` against the source. Read `in_words` aloud, identify uncovered nights, and list what still needs buying or choosing. A FEASIBLE empty plan says nothing about coverage. Separate verified facts, assumptions and questions for the traveler.
5. Compare each VARIANT even when the TRIP stays FEASIBLE. A PIN leaves the hour open wherever the FILE does. Check the actual times, who still goes, the timing risk and the money. Say which alternative to revisit and why. [Compare two ways to hear the blues](../../docs/walkthrough/alternatives/README.md). If the trip breaks, show the consequences of keeping the commitments. Use `agloe optimize FILE --variant VARIANT` for a hypothetical LOCK. Check a different change in its own preview. Explain who gains, who loses and the cost of waiting before giving scores. Ask only questions whose answers could change the decision.
6. Show the exact proposal and ask for approval. After approval run `agloe apply FILE PROPOSAL --expect DIGEST` with the value from that preview. Repeat each `--variant` argument exactly and in order. If any input changed, preview again and obtain approval of the revised consequences. Verify with `agloe check FILE`. Writing the FILE buys, cancels and refunds nothing.

[Work through an earlier departure](../../docs/walkthrough/README.md).
