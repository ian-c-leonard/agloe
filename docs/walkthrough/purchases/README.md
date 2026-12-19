# Can Sam wait until after lunch to buy?

At nine on Monday morning Sam asks Alex to remind them about the Skydeck ticket at lunchtime on Thursday. Alex has a ticket. Sam needs one too. The [original quote](../../../examples/a-ticket/the-offer-ends-on-thursday.json) ends at five on Thursday. The [ticket office](earlier.json) corrects the closing time to noon, Chicago time.

> Sam, the $32 price still holds for Saturday’s 10 am visit. Buy before noon on Thursday, May 13, Chicago time. Waiting until lunch could cost you the place. Alex already has a ticket.

Run this from the root of the repository.

```sh
uv run agloe preview examples/a-ticket/the-offer-ends-on-thursday.json docs/walkthrough/purchases/earlier.json
```

Both answers are FEASIBLE. The visits and amounts are identical. The opening comparison shows who still needs a ticket, where the money would come from and when sales end on each side. A request for a reminder gives no permission to spend.

Read the time used for sales before relying on a deadline. Suppose Sam confirms the time at nine. An assumption about waiting until noon can lose to the confirmed reading. If the comparison still says nine on both sides, it has answered the question for nine. Keep the assumption out of the travelers’ FILE. Test it on a separate copy and check the time in that report. If there are two confirmed readings, replacing only the later one in the copy can bring the earlier one back. Have the trial reading replace both and verify that the report now uses the time you asked about.

When comparing alternatives, keep the VARIANT for the fallback with the one for the preferred plan. If the preferred seller closes early, the start, unchanged price and closing time on the other plan can decide what to do next. The comparison gives the same purchase once for both sides.

## When the seller keeps the same rule

[Sam’s river boat](../../../examples/booked-a-day-ahead/the-afternoon-boat.json) sells seats until 24 hours before each departure. At 2 pm on Thursday, the plan shown uses Friday’s 3 pm boat. [The timetable now lists two departures](later.json). The first one Sam can still buy is on Saturday at 10 am.

```sh
uv run agloe preview examples/booked-a-day-ahead/the-afternoon-boat.json docs/walkthrough/purchases/later.json
```

The offer still costs $25. For the first plan the sale ends at 3 pm on Thursday. For the second it ends at 10 am on Friday. Those are the seller’s deadlines for the two plans shown. A different departure can give a different deadline. A seat could sell out earlier. When the same OFFER has expired under the revised timetable, read the expiry under “After”. The deadline under “Before” belongs to the old timetable.

Give the next planner the sailing Sam wants, whether Sam has agreed to a different day, and the reply from the seller. If the change leaves Sam unable to go, ask about another way to spend Friday before recommending Saturday’s boat.
