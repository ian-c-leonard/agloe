# 0026. A time can count from another moment

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard. How a time that counts from a moment that a plan chooses is read was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE. He can still overrule it.

## Context

A FILE states each time as a fixed moment. Sellers state many of theirs from another moment: a room can be cancelled for nothing until 48 hours before the night starts, a flight for 24 hours after it is bought, and a ticket is on sale from 30 days before the concert. People do too: the shuttle leaves 30 minutes after the flight lands. Where that other moment is known, an agent can work the time out and write it down, but then the FILE no longer says what the seller said, and the worked-out time goes wrong when the other moment changes. Where it is not known, the FILE cannot say it at all: a place that is not bought yet has no time of purchase.

## Options considered

1. **A time is a fixed moment, or a length of time before or after another moment of the FILE:** the start or the end of an OPTION, or the purchase. Where that moment is not known, neither is the time, and the report says so.
2. **The agent works each time out.** It cannot where the other moment is not known, and the FILE loses what the seller said.
3. **A small language for times,** with sums and conditions. It is more than the terms of sellers need, and every reader would have to learn it.

What similar formats do: in iCalendar, an alarm goes off at a fixed time, or at a length of time before or after the start or the end of its event (the TRIGGER property of RFC 5545). In the OpenTravel messages that hotels and booking sites exchange, a deadline for cancelling is a fixed time, or a number of days or hours before arrival or after booking.

## Decision

Option 1.

- **The form.** In place of a time, a FILE can state `{"length": "P2D", "before": "start", "of": "night"}`: two days before the OPTION night starts. `after` stands in place of `before` for a time after it, and `end` for the end of the OPTION. `{"length": "PT24H", "after": "purchase"}` is 24 hours after the purchase, and names no OPTION.
- **The length.** It counts days, hours, minutes and seconds. A day is a day on the clock of the moment it counts from, as in iCalendar: two days before 11:30 pm is 11:30 pm two days earlier, even where the clocks change in between. Hours, minutes and seconds are exact. A length after a purchase counts no days: a place not bought yet has no clock.
- **Where the other moment is known.** The start of an OPTION is known where the FILE gives it a fixed start, or a fixed end and an exact duration. Its end is known where the FILE gives it a fixed end, or a fixed start and an exact duration. The purchase of a BOOKING is known where the BOOKING says when it was made. The time is then that moment, as if the FILE stated it.
- **Where it is not.** A start that a plan chooses, or that no FACT states, is not known, and nor is the purchase of a place that is not bought yet. The time is then not known yet, unless it moves with the plan, as the next point says. The report says so, and what it waits for. Nothing is assumed.
- **Where the plan chooses the moment.** Where the moment is the start or the end of an OPTION that a plan chooses, the time moves with the plan: in each plan it counts from that plan's moment. "The shuttle meets whichever flight we take" can then be said. Where nobody can know the moment until the day, as when a flight may land late, the time is known only then, and the checkers take the worst case, as for any length of time that nobody knows in advance. A start that nobody knows yet is like one that the plan chooses: whatever start the OPTION turns out to have, the time counts from it, and where the OPTION does not happen, nobody knows the time.
- **Where a FILE can state it.** Anywhere it states a time about the trip: the time from which a term of a BOOKING or of an OFFER holds, when an OFFER goes on sale and when it expires, when something can first be known, when an OPTION starts or ends, the times of its windows, the span of a COMPLETE set of departures, and when the TRIP starts and ends. Only a term counts from the purchase. A BOOKING can say when it was made, with `made_at`, which is no later than when it was found out.
- **What stays a fixed moment.** When a record was stated, found out or made, and the time now: each is a moment at which somebody said or did something.

## Consequences

- A DEADLINE whose time is not known yet is listed apart, with what it waits for. Nobody knows whether it has passed, unless a term after it has, or a term before it has not. Where such a term might hold now, nobody knows what cancelling costs now.
- The terms of a BOOKING or an OFFER stay in the order of time. Where the times of two of them are known, the later one comes later in the list.
- The STAKE of a BET for a place whose terms count from its purchase is known where it is the same whenever the place is bought, between the earliest time it can be and the time its OFFER expires. Otherwise the report says that it depends on when the place is bought.
- An OFFER goes on sale before it expires, where the two times can be told apart as the terms are. The places of an OFFER whose expiry nobody knows yet can be bought, as those of an OFFER that states none.
- A fixed start that counts by hours, minutes and seconds from the start of an OPTION that the FILE does not fix moves with the plan, and so does one that counts from the end of such an OPTION with an exact duration, and a fixed end of an OPTION with an exact duration. The two OPTIONs keep that time between their starts in each plan in which both happen, and the checkers time them together. In a plan without the other OPTION, nobody knows when the tied one starts. "The shuttle leaves 30 minutes after the boat tour gets back" can be said where the planners choose when the tour starts.
- Any other FACT about when an OPTION starts or ends, or about the span of a COMPLETE set of departures, whose time is not known yet is set aside: the FILE is read as if it did not state it, so nothing is assumed, and the report lists it with what it waits for. One OPTION's time can count from another's, which counts from a third.
- The rules give this form to the terms of BOOKINGs and OFFERs, to when an OFFER goes on sale and expires, to when something about an OPTION can first be known, to when an OPTION starts or ends, to the times of its windows, to the span of a COMPLETE set of departures, and to when the TRIP starts and ends. Where nobody knows when something can first be known, a BET that turns on it is one that might be. Where nobody knows when the TRIP starts or ends, the TRIP might start or end at any time: in the worst case nothing is within it, and in the best case nothing limits it. Reading the FILE without that DECISION would let a limit that people decided go unchecked, and the answer could turn from FEASIBLE to INFEASIBLE once a FACT fixes the moment. A WANT for each day then names its own first or last day. The checkers follow from plan to plan only the fixed starts and ends above. A time of a window or of a span, one that counts days, one that counts from an end that nobody knows before the day or that the plan chooses, and the times of OFFERs, terms, what can first be known and the TRIP each need their own change to the rules, and until then such a time is not known yet.
