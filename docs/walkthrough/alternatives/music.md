# Why go back to the bar?

[Sam chose the show at the blues bar](../../../examples/an-evening-out/sam-chose-the-blues-bar.json) over pizza and a rooftop band. Sam would give the show 9 out of 10 for live blues and the rooftop band 7. Then the pizzeria [announces a guest set](guest.json) that Sam rates just as highly as the bar.

> You can hear a set you like just as much over dinner, then go up to the roof for the view. Would you still pick the bar?

The comparison uses that particular judgment of Sam’s. The two sets together still count as 9 for live blues. Seeing two bands does nothing extra for that WANT. The pizza and the view each count separately.

Then the pizzeria says [there will be no music with dinner](no-guest.json). Dinner and the rooftop band still fit at exactly the same times. The rooftop is the only set left on that route. The reason to pass up the bar has gone away.

## Try the same two evenings three times

Use a practice copy. For each notice, read the preview, then use its digest in place of GUEST or CANCELLATION. The two notices describe a change to the music. Neither says that Sam changed plans.

```sh
d=docs/walkthrough/alternatives
work=$(mktemp -d)
trip="$work/trip.json"
cp examples/an-evening-out/sam-chose-the-blues-bar.json "$trip"
bar=$(cat "$d/bar.json")
roof=$(cat "$d/roof.json")
agloe optimize "$trip" --variant "$bar" --variant "$roof"
agloe preview "$trip" "$d/guest.json"
agloe apply "$trip" "$d/guest.json" --expect GUEST
agloe optimize "$trip" --variant "$bar" --variant "$roof"
agloe preview "$trip" "$d/no-guest.json"
agloe apply "$trip" "$d/no-guest.json" --expect CANCELLATION
agloe optimize "$trip" --variant "$bar" --variant "$roof"
```

The bar comes first, then dinner and the rooftop, then the bar again. Both evenings work throughout. Look for `changed_matches` under each VARIANT’s `first` in the JSON ranking. Follow the FACT ids to see which statements support each comparison. Keep Sam’s answer separate from the ranking.

## Does Sam have to rank the view?

Try an earlier point in the conversation on a separate practice copy. Suppose Sam has said “Music matters more to me than pizza. I’d enjoy the view too.” Sam has never said where the view fits. Start with [blues first](../../../examples/an-evening-out/blues-first.json) and give the practice copy just `[["blues"],["deep-dish"]]` for Sam’s ranking. Keep all three WANTs.

Dinner and the rooftop come first, though another plan could win. The view can still matter more than the music. Look at `first.rival.questions` and use the different sets in the comparison to ask about the whole evening.

> You can hear blues either way. Would you trade the stronger set at the bar for pizza, the rooftop band and the skyline?

Either answer settles which evening comes first here. Neither puts the view in Sam’s ranking. Keep the choice with what each evening offered when Sam answered. When the guest set is announced, check again. Sam can have a stronger set with dinner now.
