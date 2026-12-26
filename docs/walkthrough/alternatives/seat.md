# Can Sam sit through the set?

[Start with the same two evenings](README.md). In this version neither show has been cancelled. Sam says, “I’ll skip any show where I’d have to stand for part of the set.” Sam is happy to skip music altogether.

The rooftop provides a seat for everyone for the whole performance. The pizzeria has no show. The bar has tables. That last detail leaves a question for the bar. Can Sam count on a seat for the entire set on Saturday?

If we keep Sam’s request in words only, both evenings come back FEASIBLE. Sam still has to check every show.

[Give the request a specific meaning](seat.json). Sam wants to avoid having to stand at a show. Sam’s −10 makes that a must-not. A standing-only show gets 10 for requiring standing, which rules it out. A show with a guaranteed seat gets 0. Leave the FACT about the bar open until someone answers.

| What the bar says | Any plan | Bar | Dinner and rooftop |
| --- | --- | --- | --- |
| Nothing yet | FEASIBLE | UNDETERMINED | FEASIBLE |
| [Standing only](standing.json) | FEASIBLE | INFEASIBLE | FEASIBLE |
| [A seat throughout](seated.json) | FEASIBLE | FEASIBLE | FEASIBLE |

Ask about the two actual evenings. Try the two replies separately on the same practice copy. Use the digest from the first preview in place of DIGEST below.

```sh
d=docs/walkthrough/alternatives
work=$(mktemp -d)
cp examples/an-evening-out/blues-first.json "$work/trip.json"
uv run agloe preview "$work/trip.json" "$d/seat.json"
uv run agloe apply "$work/trip.json" "$d/seat.json" --expect DIGEST
for reply in standing seated
do
  uv run agloe preview "$work/trip.json" "$d/$reply.json" \
    --variant "$(cat "$d/bar.json")" --variant "$(cat "$d/roof.json")"
done
```

If the bar can seat Sam throughout, the stronger show is back in play. If it’s standing only, offer the rooftop. If nobody replies, the rooftop is the one we can recommend on seating. The walk from dinner is a separate question.

“I want the evening to feel relaxed” would still need Sam’s judgment. A guaranteed seat answers the question about standing. It tells us little about how dinner and the walk will feel.
