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

## When dinner runs long

Try a separate [message from the pizzeria](dinner.json) against the original evening.

```sh
story=docs/walkthrough/alternatives
uv run agloe preview examples/an-evening-out/blues-first.json "$story/dinner.json" \
  --variant "$(cat "$story/bar.json")" --variant "$(cat "$story/roof.json")"
```

Both evenings are still FEASIBLE. Look at the warning for the rooftop after the change. If dinner takes the full 135 minutes, Sam will still be eating 15 minutes into the set. That leaves out any walk between the doors. Check whether Sam can eat earlier before relying on the rooftop. The bar plan skips dinner and keeps its timing.

An early arrival changes which time matters. In [the flight home](../../../examples/flight-home/works-but-risky.json), Alex and Sam can reach the airport at 4:20 pm for a 5 pm flight and still be five minutes late. They have to be there by 4:15 pm.

## When the same dinner moves

Try the [earlier sitting](earlier-table.json) on its own against the original evening.

```sh
story=docs/walkthrough/alternatives
uv run agloe preview examples/an-evening-out/blues-first.json "$story/earlier-table.json" \
  --variant "$(cat "$story/bar.json")" --variant "$(cat "$story/roof.json")"
```

The TRIP and both VARIANTs are FEASIBLE on both sides. The rooftop plan shows dinner starting at six instead of seven and ending at 7:30 instead of 8:30. If Sam told a friend to meet at seven, that matters now. If the two were only considering dinner, the earlier sitting is information for a choice they can still make.

Compare the times in the two ITINERARIES with what the travelers expect. An hour chosen inside a window can move even if the original hour still works.
