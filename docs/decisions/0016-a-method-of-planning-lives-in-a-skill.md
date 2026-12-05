# 0016. A method of planning lives in a skill, and Agloe gives measures

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decided by:** Ian Leonard, with the plan for the measures that an agent plans by. He named the method that the first skill holds: keep everything open, and lock when a date or scarcity forces it.

## Context

An agent that plans a trip with a traveler has to choose, again and again, what to do next: find something out, ask the traveler, or lock or buy something. Kai's trip to Japan has forty OPTIONs, two flights home and five tea classes. Should the agent lock the tea class first, or the flight? The report could answer with one order of its own, or it could give what the order is made from.

People plan by different methods. One plans for the best trip and keeps it open as long as it can. Another plans for the lowest cost, and buys each fare as soon as it is cheap. Another plans for peace of mind, and books early what would be hard to replace.

## Options considered

1. **Agloe orders the next action.** The report blends what is at stake, what expires and what an OPTION rules out into one score for each open part, and puts the highest first. Every agent plans by that one method, and a change of method is a change of Agloe.
2. **Agloe gives separate measures, and a skill holds a method.** Each report gives the cheap measures: the ways left and whether a FACT says that those are all, when something changes unless someone acts, and what taking a purchase back costs. `agloe weigh` gives the costly two on demand: what a PIN rules out, and what hangs on each OPTION, on the ways to deliver each WANT and on each route. A skill, a document that an agent reads, turns the measures into an order of what to do next.

## Decision

Option 2. Agloe gives no blended score. Each measure stands alone, so any method can read the ones it cares about, and the report keeps one neutral order of its own: most at stake first.

The first skill is [`skills/keep-it-open/SKILL.md`](../../skills/keep-it-open/SKILL.md). It is best practice, not a rule: keep every choice open, find things out, and lock only when a date or scarcity forces it, after asking what the LOCK rules out and what undoing it costs. It lives in this repository, beside the commands that it names, and a test checks that it names only commands, options and parts of a report that Agloe has.

## Consequences

- A method can change without a change to Agloe, and another skill can hold another method. Agloe works the same whichever skill an agent follows.
- A skill names commands and parts of a report, so a change to them is a change to every skill that names them, in the same pull request.
- Agloe never says which method is right. Where the measures disagree, such as a cheap fare that cannot be undone and a dearer one that can, the skill puts both in front of the traveler.
- An agent finds a skill by reading it. `agloe mcp` serves the measures, not the skills.
