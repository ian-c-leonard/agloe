# Two ways to hear the blues

Sam likes live blues, deep-dish pizza and a view, in that order. The bar has the stronger set. It starts at eight, half an hour before dinner would end. Sam has been leaning toward skipping the pizzeria for the bar.

The bar cancels. Can Sam still hear live music? Is dinner back in play? [Compare the two evenings on the COMPILER page](https://agloe.ai/compiler/#two-evenings).

Run this from the root of the repository. Each VARIANT asks about a whole evening Sam has considered.

```sh
story=docs/walkthrough/alternatives
uv run agloe preview examples/an-evening-out/blues-first.json "$story/notice.json" \
  --variant "$(cat "$story/bar.json")" --variant "$(cat "$story/roof.json")"
```

| What we checked | Before | After |
| --- | --- | --- |
| Any plan that meets Sam’s requirements | FEASIBLE | FEASIBLE |
| The bar | FEASIBLE | INFEASIBLE |
| Dinner and the rooftop band | FEASIBLE | FEASIBLE |

All three WANTs are likes. Even staying in would pass the first check. A PIN tests whether Sam can take part. Only the FACTs in this example fix the times. With flexible hours, read both schedules before promising the same evening.

Here is what the next planner needs to know.

> Sam was prepared to give up dinner for the better show. The bar has cancelled, so offer the pizzeria at seven and the rooftop band at nine. Both are walk-ups. The rooftop still gives Sam music and adds a view. Check the walk between the two doors before relying on the half hour. Sam hasn’t chosen a replacement.

The FILE puts both venues in River North. It gives no door-to-door walking time. The notice establishes only the cancellation. After approval, repeat the same VARIANT arguments with `agloe apply` and the preview’s `--expect` value. Only the notice goes into the FILE. Keep the reasons and the two questions with the private handover.

## Same reports, different advice

Suppose Sam replies on Friday afternoon, “Let’s do dinner and the rooftop. I’ll tell you if I change my mind.” Keep that reply with the date and the comparison. Nothing has been booked.

On Saturday afternoon the bar [reinstates the show](reinstated.json). With the cancellation recorded on a practice copy, preview the reinstatement against that copy using the same two VARIANTs. Both evenings work again. On [the two evenings](https://agloe.ai/compiler/#two-evenings), choose “Back on” and try it with and without Sam’s Friday reply. The three answers stay the same. Only the advice changes. What should the planner say if Sam chose dinner?

> The bar is back on at eight. I’ve kept dinner and the rooftop as we discussed. I still need to check the walk. Switching back would mean skipping the pizza.

Without Sam’s reply, the same report leaves the choice open. An unshared suggestion in a planner’s notes gives no reason to announce a change of plan. A name like “our evening” on a VARIANT cannot establish who agreed to it.

## What if the news comes later?

Use the time and location Sam supplies. The check describes a whole evening, including steps whose starts may have passed.

- At 7:15 pm, Sam might already be at dinner. Ask whether dinner is underway if that changes the advice. If Sam missed the start, leave the full 7 pm dinner out. Check the rooftop on its own and verify the route from where Sam is.
- At 9:15 pm both sets have started. Neither full set remains. Find out about late entry and how much music is left before suggesting a partial set. Sam can still want live blues even when both of these plans have gone.

The clock on a source tells us when someone made a statement. It cannot tell us what Sam has already done.
