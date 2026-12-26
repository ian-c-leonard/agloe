<p align="center">
  <a href="https://agloe.ai/#planning"><img src=".github/assets/banner.jpg" alt="Agloe. Plan a trip with your agent" width="100%"></a>
</p>

Agloe is a [planning guide](skills/plan-a-trip/SKILL.md) you can give the agent you already use. It helps your agent work out what makes a trip worth taking, check the details you’ll count on and remember what can move when you change your mind.

The guide works on its own. There’s nothing to install. Agloe also has [open source tools](#check-a-change) for checking a plan and comparing alternatives.

## Try it on your trip

Paste this into the conversation or project where you’re planning.

```text
Read this guide and use it to help me plan this trip.
https://raw.githubusercontent.com/ian-c-leonard/agloe/main/skills/plan-a-trip/SKILL.md

Pick up where we left off. What would you do next, and why?
If you can’t read the guide, ask me to attach it.
```

You can also [open the guide](skills/plan-a-trip/SKILL.md) and attach the raw Markdown file or paste its contents. Starting from scratch? Tell your agent what got you thinking about the trip. Already on the road? Ask the question you have right now.

> We have a week together in June. Most years we get a weekend. I love choosing places to eat. Could you work out the rest?

> Is it worth moving our flight home to get another night here?

Keep your trip in your own project. Share only the details your agent needs. The guide gives it a way to work with you. It doesn’t give it access to your files, live schedules or booking accounts.

**Giving feedback?** Tell the person who shared Agloe with you about one moment. What did your agent notice that you might have missed? Where did you have to take over? A paraphrase is enough. [GitHub issues](https://github.com/ian-c-leonard/agloe/issues) are public. Use a fictional example there and keep personal details and travel documents private.

### See it in action

- [One more swim](docs/acceptance/island.md) gives you a few existing trip notes to try. [Compare the advice](docs/acceptance/planning.md#a-trip-already-in-progress).
- In [Eight nights off](docs/acceptance/eight-nights/README.md), two people who love watching sport discover how much they miss playing against each other.
- In [Can we sleep in?](docs/acceptance/duet/README.md), the price stays the same but the offer changes. Try handing the trip to a new planner.
- At [the singing bridge](docs/acceptance/bridge/README.md), a family has three minutes to spare on the way to a parade.

## Check a change

The optional software can check a set of requirements or compare plans. Start with one question worth checking, such as whether everyone can make the same flight after different mornings. The answer depends on the times, routes and requirements in the trip file. Check the real schedules separately.

Try a later train to the airport at [agloe.ai](https://agloe.ai). Can the travelers still check their bags in time?

[An airline moves a flight](docs/walkthrough/README.md). See what happens to the connection before writing a single FACT. The [agent workflow](skills/check-a-change/SKILL.md) covers the source, what to ask the traveler and how to apply the approved proposal. In [a weekend for four](docs/walkthrough/weekend/README.md), a five-minute walk delay puts lunch at risk and a new room price puts the group over budget.

[Two ways to hear the blues](docs/walkthrough/alternatives/README.md) shows how a show can disappear while the TRIP stays FEASIBLE. Use `agloe preview FILE PROPOSAL --variant VARIANT` once for the evening you have in mind and repeat the flag for each alternative. The preview checks them all before and after the change.

Keep identity documents and medical records outside the FILE. Agloe can track who carries a passport without its number. Use a short source label for private papers. Check text and links before sharing a FILE, proposal or report. See the [privacy principle](spec/foundation.md#a-the-file).

## Status

Agloe is being built in public, and nothing is published to install yet. The first release, the COMPILER, is being built in steps. The FILE format can [change freely before 1.0](docs/PRINCIPLES.md#7-free-to-change-until-10).

Today the COMPILER reads a trip file and gives one of three answers, each with its evidence:

- **FEASIBLE:** a plan meets the requirements the COMPILER can check. It can be empty. Look for requests in words, uncertain timings and places still to buy.
- **INFEASIBLE:** the trip cannot work. The report names the FACTs, WANTs and DECISIONs that clash.
- **UNDETERMINED:** the file does not say enough to tell. The report names what it would have to say for the trip to work.

It checks times and places for one traveler or a group, over one day or several, with opening hours and lengths that the travelers choose. It checks what each person must have and must not have, and limits such as one dinner a day. It checks who needs a ticket, who pays for it and what is still to buy, and where bags and other OBJECTs are. It also checks that the trip fits between its start and its end, and that each person ends it where they have to. The [rules](spec/rules.md) say exactly what it checks, and every trip under [`examples/`](examples/) is one of its tests.

From a copy of this repository:

```
uv run agloe check examples/flight-home/works.json
uv run agloe check examples/a-must/cannot-work.json
```

With `--answer-first`, the command prints the answer as soon as it is proved, and the report when the check is done. Wait for that report before acting. An interrupted check can leave you without the evidence. With `--json`, it prints the report as JSON, and a FILE that does not follow the format as `{"refused": [...]}`. A report as JSON, and the schema, are laid out over many lines for a person at a terminal, and on one line, with no spaces between the parts, where another program reads them, such as an agent: the same JSON in fewer characters. Give `-` in place of a path, and it reads the FILE from standard input. With `--jobs N`, the check works in N processes at once: the report is the same as with one, and it can come sooner. `agloe schema` prints the JSON Schema that every FILE follows.

The OPTIMIZER ranks the plans it finds. For flexible times it can sample schedules. When the report says so, a different time could give a better SCORE. Each person ranks the WANTs they hold, and can say which of two plans they chose, as a DECISION in the FILE. A FILE can state likes and dislikes beside musts. `agloe optimize` finds that plan with the solver, and prints it, whether it comes first for sure, and each person's SCORE for it. It leads with the question whose answer could change a SCORE the most. It says how much each SCORE could rise where an OPTION that nobody has said about turns out well. Where another plan could beat it, it names that plan and the question that would settle the two for each person. Their answer goes into the FILE as their choice. Then it gives the plans ranked next, says whom a plan leaves far behind, and lists the plans that raise the lowest SCORE: each gives whoever gets least more, with the highest total that does, so the group sees what that costs and chooses. For each like and dislike that the plan leaves out, it gives the COMPILER's answer with it as a must, or a must-not, which says why. With `--jobs N`, those checks work in N processes at once, and the report is the same. `--plans` sets how many plans it gives:

```
uv run agloe optimize pages/files/three-travelers.json
```

Before a lock, an agent can ask what it would rule out. `agloe weigh` says, for each OPTION and each person who can take part in it, whom no plan that works would then have in which OPTION, and the best SCORE left. It also says what hangs on each OPTION, on the ways to deliver each WANT and on each route: the best SCORE without them, or that no plan works without them. Each takes a search, so an agent asks for them when they help, and `--option` weighs one OPTION alone:

```
uv run agloe weigh examples/an-evening-out/blues-first.json
```

Every traveler starts with a few WANTs for basic needs: a bed each night, breakfast, lunch and dinner each day, and getting back to where they start from. Agloe never adds them to a FILE. `agloe starters` prints those that fit a TRIP, as records for an agent to add with the traveler, on the clocks of the time zone where the travelers spend their nights:

```
uv run agloe starters examples/a-bed-each-night/three-nights.json --time-zone America/Chicago
```

`agloe mcp` serves the check, the OPTIMIZER, the weighing, the starter WANTs and the schema to an AI agent as MCP tools.

Keep the checked FILE with the report. Imagine two copies of [Alex’s evening](examples/a-must/works.json). In both, give the dinner WANT the id `supper`. In one Alex needs deep-dish pizza. In the other Alex needs mushroom pizza. The JSON reports can be identical. Then the pizzeria runs out of deep-dish crusts but still serves mushroom pizza. The first trip becomes UNDETERMINED because Alex needs another way to get deep-dish pizza. The second stays FEASIBLE. Read the request behind `supper` before changing dinner.

An agent can use two more guides when working with the software. [Keep it open](skills/keep-it-open/SKILL.md) asks which choices the travelers want to keep open, what waiting costs and when they need to decide. [Check a change](skills/check-a-change/SKILL.md) takes a new piece of information through a preview and asks for approval before writing to the FILE.

The view is a page for a person. It shows the COMPILER's answer and report on a FILE, with a calendar of the TRIP, and keeps them up to date while the FILE changes:

```
uv run agloe view examples/flight-home/works.json
```

The releases:

- **0.1, the COMPILER:** says whether a trip is FEASIBLE, INFEASIBLE or UNDETERMINED, and explains every finding with its evidence.
- **0.2, the OPTIMIZER:** finds the best version of a trip for the priorities people set.

See the [roadmap](docs/ROADMAP.md) for what each release contains.

## Documents

- [Vision](docs/VISION.md): the problem, the product and what it must be.
- [Foundation](spec/foundation.md): what a trip file means and what the compiler answers.
- [Vocabulary](spec/vocabulary.md): the protected terms, written in capitals throughout.
- [Rules](spec/rules.md): exactly what the compiler checks, with examples that run as tests.
- [Engineering principles](docs/PRINCIPLES.md): how Agloe is built.
- [Decisions](docs/decisions/): why it is built this way.

## How it is built

Ian Leonard designs Agloe and makes its product and architecture decisions. Codex is the lead agent for implementation and review. The principles and decisions are public, so anyone can see why Agloe works the way it does.

## The name

Agloe was a town that appeared on maps of New York State but did not exist. Mapmakers invented it in the 1930s to catch anyone copying their maps. Agloe the compiler catches the parts of a plan that are not really there.

## License

Apache License 2.0. See [LICENSE](LICENSE).
