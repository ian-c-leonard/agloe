# 0035. A report asks first about what the FILE lists

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that the cases of an UNDETERMINED report put what someone has written down before other possibilities, and drop nothing. Which unknown FACTs count as beyond what the FILE lists, and that the report says so in one line that points to the ways left, were settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say and read. He can still overrule it.

## Context

Alex must have deep-dish pizza. The FILE lists a pizza place, and a FACT says that it SATISFIES that WANT. It does not say whether a right is needed there, when Alex has to arrive, or whether Alex's suitcase is welcome. It also lists thirteen other OPTIONs, among them the flight to Denver, and says nothing of whether they serve deep-dish pizza: the FILE does not say that its list of what SATISFIES the WANT is COMPLETE, so each of them might.

The report listed the cases with the fewest unknown FACTs. "The flight SATISFIES deep-dish pizza" is one FACT, and the pizza place needs three, so the report asked about the flight and never named what the pizza place needs. Nobody had proposed the flight as a way to have deep-dish pizza. The agent of the test drive could not tell why the pizza place did not work.

## Options considered

1. **Leads that someone wrote down come first, and nothing is dropped.** Where some set of unknown FACTs about what the FILE lists is enough, the report names those sets, with the fewest FACTs. A set that supposes a link that nobody wrote, other WAYs or something new is named only where no such set is enough. The report says that something nobody has said about may make the trip work too, and the ways left list it.
2. **Only leads that someone wrote down.** The report never supposes a new link. A must with nothing listed for it could then be named by no case, though another OPTION might still be found.
3. **Fewest FACTs, as before.** Short cases, often about something nobody proposed.

What similar methods do: model-based diagnosis prefers the explanations that are most likely, not only the smallest, and a fault that nobody suspected is the least likely. A person debugging a plan asks first about the parts of it that someone has proposed.

## Decision

Option 1.

- **What is beyond what the FILE lists.** An unknown FACT that an OPTION SATISFIES a WANT where no FACT says how much it does, other WAYs, another OPTION and another transfer of an OBJECT. That an OPTION does not SATISFY a WANT that is a must-not is about what the FILE lists: it asks about an OPTION the plan uses, and supposes no new way.
- **The order.** The report first looks for sets that hold none of those. Where one is enough, it names the sets with the fewest FACTs among them. Otherwise it looks as before: the fewest new things, settled sets first, then the fewest FACTs.
- **What it says.** After everything else about its cases, the report names each kind of thing beyond what the FILE lists that the FILE leaves open, and says that such a thing may make the trip work too. As JSON, `beyond_the_file` lists those kinds. The ways left list the OPTIONs that might SATISFY each WANT and the travel that the FILE has not said is COMPLETE.
- **The answer.** It does not change. FEASIBLE, INFEASIBLE and UNDETERMINED are decided as before: this is a choice of which cases the report names.

## Consequences

- The report of the test drive names what the pizza place needs: no right, an arrival cutoff, and that it does not require Alex's suitcase.
- A case that asks for other WAYs, with how quick they have to be, is named only where no listed WAY can do. Where a listed one can, the line says that other WAYs may work too, without the limit.
- Where many listed WAYs have unknown lengths, the cases can be many: nine legs of a route with two or three WAYs each, all untimed, give 13,122 cases of nine FACTs, which the report writes as one from each of nine lists. It used to name one case, other WAYs from the start to the end.
