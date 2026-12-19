---
name: check-a-change
description: Turn a traveler's message, reservation or timetable into a small Agloe proposal, explain its consequences, and apply it after approval.
---

# Check a change

## Before giving something up

Read the first message as if the traveler will act on it without seeing your notes. Say who should do what, how and by when. If the obvious way to do it would cost money or give up a place, name the safe way and the one to avoid in that message. If someone else will handle it, make that clear so the traveler needn’t act twice.

If you say “now”, what would waiting cost? Distinguish a good time to ask from the last chance to act. If the seller gives no cutoff, say what still needs checking before anyone counts on the switch. Where another seller stays open later, check whether the travelers can use that offer and afford it with what they have left.

Work back to the latest finish that still protects the next commitment. Compare that with the time the travelers allowed. What has to happen by then? Look for a minimum in the evidence. If there’s only an estimate, put the specific question to whoever can settle it and say what to do if the answer never comes. Keep any purchase conditional on that answer and the travelers’ approval.

When you test the shorter stop, include every step that makes it useful. Carry the requirements into each VARIANT. Read its own plan. Check for an omitted step even when the day as a whole works. [Can Alex keep the portrait?](../../docs/walkthrough/portrait/README.md)

Check what anyone waiting for the travelers expects. A day can still work for the ticket and leave someone waiting. A draft changes nothing. If a companion has agreed to a range, preserve it in the reply unless the travelers want to settle on a time. In the private handover give the last agreement, any proposal still waiting for a reply, who can act and the last chance to take the fallback. Leave the reason out of a shared message if it would spoil a surprise.

## Before replacing a BOOKING

Lead with what to keep or change, who must agree and by when. Which comes first, the new OFFER’s expiry or a higher cancellation fee? Check each seller’s time zone. Say what waiting costs at each deadline and what happens if nobody acts.

Count each payment once, even if the plan leaves the BOOKING unused. Separate what is paid, what is still due and what the replacement would cost. Check the amount available to spend as well as the cap. Can the travelers buy first while the original charge stands? If they cancel first, will the seller hold the replacement until they can pay?

Show any shortfall at payment time separately from the eventual cost. Ask how much would return to the same fund and when the travelers could use it for the new order. Keep a possible refund out of the balance.

At handover, pass on the evidence, open questions and whose approval is outstanding. Permission to find a receipt or update the FILE covers only that task. Before acting, get each required traveler’s approval for the cancellation, the new charge and the order of those steps.

[Check a cheaper room for two](../../docs/walkthrough/room/README.md).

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
