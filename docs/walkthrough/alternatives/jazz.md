# What if both evenings still work?

[Sam is weighing a blues bar against pizza and a rooftop band](README.md). This time the bar stays open. The rooftop band announces [an all-jazz set](jazz.json).

```sh
story=docs/walkthrough/alternatives
uv run agloe preview examples/an-evening-out/blues-first.json "$story/jazz.json" \
  --variant "$(cat "$story/bar.json")" --variant "$(cat "$story/roof.json")"
```

Both evenings still work. The rooftop still has the view. Look above the proposed records for the change from 7 out of 10 for live blues to none.

> You could still have pizza and catch the band, but they’re playing jazz all evening. If you want live blues, keep the bar. Would you give up dinner and the view for it?

The band says what it will play. Only Sam can say how much the change matters.
