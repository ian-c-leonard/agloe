# 0015. An OFFER states the terms that come with a place of it

- **Status:** Accepted
- **Date:** 2026-12-04
- **Decided by:** Ian Leonard, with the plan for the measures that an agent plans by

## Context

A BOOKING can state its terms for cancelling and for changing it. An OFFER cannot. So until a place is bought, a FILE cannot tell a fare that is free to cancel from one that is not, and a report cannot say what a BET puts at STAKE: it says that the STAKE is unknown, because a FILE states no terms for cancelling a place of an OFFER.

An agent plans best by keeping the TRIP open and buying only when a date or scarcity forces it. Before it buys, it needs to know whether the purchase can be taken back, and at what cost. That is one of the measures that the agent plans by: whether it can be undone. For a LOCK the answer is always yes, with a reason. For a BOOKING, its terms say. For an OFFER, nothing can say today.

## The example

Alex flies home on the 14th or the 15th of April. Two fares are on offer:

- The flexible fare costs 420 dollars. It is free to cancel until 1 March, and costs 50 dollars to cancel after that.
- The saver fare costs 380 dollars, and the seller accepts no cancellation.

Today the FILE holds both as OFFERs with a price, and nothing more. The saver fare looks cheaper and no riskier.

## Options considered

1. **An OFFER states the same two lists as a BOOKING,** `cancelling` and `changing`, under the same rules, for a place once it is bought. A first term with no time holds from the purchase. When a place is bought, whoever writes the FILE records the BOOKING with the same terms, as a seller's confirmation states them.
2. **A FACT of its own about the terms of an OFFER.** It holds the same lists in another record. It adds a kind of record and says nothing more.
3. **Nothing new.** The terms stay in the OFFER's name or in notes, where no report can read them.

## Decision

Option 1. The flexible fare states two terms for cancelling: nothing, with no time, and 50 dollars from 1 March. The saver fare states one: the seller accepts none. Every rule of the terms of a BOOKING holds for the terms of an OFFER. They come in the order of time, a term can leave its cost out where nobody has said it, and an OFFER that states no terms says nothing of them.

A term counts from a fixed time. "Free to cancel for 24 hours after you buy" names no time before the purchase. The FILE states such a term once the time of the purchase is known, or states the next term with its cost left out. A term that counts from the purchase is a separate decision.

## Consequences

- The format gains `cancelling` and `changing` on an OFFER, in the shape that a BOOKING has.
- Where an OFFER states terms, a report says what a place of each OFFER costs to cancel once bought, and to change, in words and as JSON, beside what each BOOKING costs now.
- The STAKE of a BET is known where the OFFER of its place states terms: what cancelling costs at the time of the BET.
- The terms of an OFFER change no answer. Whether a plan works does not turn on them, so neither checker reads them to decide one.
- A place that a plan buys can be compared by what taking it back costs. That is a measure for an agent, and the OPTIMIZER does not rank by it. Where a PERSON cares about it, they say so as a WANT.
