// What is still open about a TRIP, as the page lists it above its drawings. There is no page
// in here, so the tests run this as it is.
//
// The list is for a person who watches an agent plan a trip. It holds what has to be done or
// decided: what the COMPILER's report says rules out every plan, the cases in which it says
// the trip works, what it warns of, and the OPTIONs of a plan that no LOCK decides. After
// those it lists the balances on existing BOOKINGs and the DEADLINEs by which something is to be
// done or decided, because a cost changes or an OFFER ends.
//
// Nothing here judges a TRIP. What rules out every plan, what the FILE does not say and what
// could go wrong are for the COMPILER to say: each such item is a line of the report, in the
// report's own words, and it is tied like that line. What the report says further of an item,
// or of all of them, stays with it, in the report's own lines: a case can hold only under a
// condition that the report states on another line. Which PERSON a LOCK names for an OPTION
// is in the FILE, and the view sends it with each step.

import { casesIn, chosenIn, listed, startsToChooseIn, listsIn, ruledOut, someone, termsIn, toBuyIn } from "./named.js";
import { clock, clocksOf, dateName, fromTo, onItsClocks } from "./times.js";
import { bookingsWithPayments, paidOf, stillToPay } from "./money.js";

/**
 * When a step of a plan happens: Saturday 15 May 2027, 3:00 pm to 4:00 pm. A step on clocks of
 * its own is on them, where the report names the zone of each time.
 */
function whenOf(step, zone) {
  if (step.own) return `${dateName(step.own.start.at)}, ${onItsClocks(step.own, zone)}`;
  return `${dateName(step.start.at)}, ${fromTo(step.start, step.end)}`;
}

/**
 * What the page lists as open about a TRIP as the view sends it, or nothing where the page has
 * no report on that TRIP, or where the report in words does not state what the report as JSON
 * names. Half a list would read as the whole.
 *
 * `report` is the report as JSON. `stated` holds the report's own words, as lines.js finds
 * them: the line of each record with the line over them, the line of each case in which the
 * trip works with the heading over them and the lines under it, what the report says after
 * those, what it warns of at each step, and how it explains its warnings.
 *
 * The list is in `groups`, each with its `kind`, its heading in `says`, and its `items`:
 *
 * - `conflict`, for a TRIP that cannot work: each FACT, WANT and DECISION that the report
 *   names as ruling out every plan, by its id and with its line. The heading is the report's
 *   own line over them.
 * - `review`, for a plan or a conflict: estimates and assumptions to verify. A plan can
 *   also leave requests unchecked, dates partly covered and commitments to check.
 * - `cases`, for a TRIP that depends on what the FILE does not say: each case in which the
 *   report says the trip works, with its line. Where the report writes the cases as all of
 *   some things plus one entry of each of some lists, each of those things and each entry is
 *   an item with its line: the things under the heading of the cases, and each list in a group
 *   of its own, under the report's heading of that list. Where no thing is in every case, the
 *   first list is under both headings.
 * - `warnings`, for a plan: each thing that the report warns of at a step, with the step.
 *   The heading is what the report says of its warnings, in its own lines: what they mean,
 *   and under which condition they come true. Those lines speak of each line marked "!" and
 *   of the step above it. So an item keeps the "!" of its line, and the page puts the line
 *   under the name of its step.
 * - `choices`, for a plan: each OPTION of the plan with the PERSONs in it whom no LOCK names
 *   for it. The COMPILER chose it for them, and nobody has decided it.
 * - `review`, for any answer: requests in words, partial days, estimates or assumptions
 *   to verify and commitments left to check.
 * - `payments`, for any answer: each payment a BOOKING still shows as due, even for
 *   an OPTION outside the plan. A cancellation deadline is listed separately.
 * - `deadlines`, for any report that lists DEADLINEs: each one in its line of the report, as
 *   a drawing of the BOOKING or the OFFER that it is about. The heading is what the report
 *   says above them: which time it takes as the time now, or that the FILE states none. A
 *   DEADLINE is a time to keep in view. It is marked "due", and is not counted in `count`.
 *
 * An item has a `name`, what is said of it in `says`, and `when` it happens where it is a
 * step. `of` holds what it is a drawing of, as the page names things: its step, and whatever
 * else its line of the report is about, such as the OFFER that somebody still has to buy a
 * place of. `records` holds what it is tied to: a record by its id, or a case under a name
 * that no record can have. So pointing at an item lights up what a line of the report about it
 * would. `mark` says how it is marked: "clash" where the report names it in what rules out
 * every plan, "asked" where the report names it in what the FILE does not say, "warned" where
 * the report warns of it. `more` holds the lines that the report sets under the item's own,
 * each with its words in `says`, what it is `of`, and whether the report sets it in, in
 * `inset`. Such a line is a drawing of what it is about itself, and not of what the item is.
 *
 * `also`, of a group, holds what the report says after the items: each of its paragraphs as
 * the list of its lines, like `more`. `first` holds, in the same way, what the report says
 * before the heading of the group and after the line of its answer, such as the plain reason
 * why the FILE does not say enough. A report that shows no plan says nothing else before its
 * last part, which is about the time now and what cancelling costs. So the list leaves out no
 * condition under which a case holds or a record rules out every plan.
 *
 * `count` is how many items there are. `clash` and `asked` say that the list holds something
 * that is marked red, or yellow.
 */
export function open(trip, report = null, stated = null) {
  const none = { says: "", count: 0, clash: false, asked: false, groups: [] };
  if (trip === null || stated === null || report === null || typeof report !== "object") return none;
  const item = (name, says, more = {}) => ({ name, says, when: null, of: [], records: [], mark: "", more: [], decide: null, ...more });
  // Lines that the list takes from the report as they are, each with what it is of.
  const further = (lines) => lines.map((line) => ({ says: line.says, of: line.about, inset: line.inset }));
  const group = (kind, says, items, also = [], first = []) => ({ kind, first: first.map(further), says, items, also: also.map(further) });
  // The DEADLINEs that the report lists, as the last group of the list. The report as JSON
  // names the BOOKING or the OFFER of each, and the report in words has a line for each that
  // is tied to it. Where the two do not agree, the page cannot say which DEADLINEs there are.
  const named = termsIn(report).deadlines;
  const lines = stated.deadlines === null ? [] : stated.deadlines.lines;
  if (lines.length !== named.length || lines.some((line) => line.about.length !== 1)) return none;
  const due = lines.length ? [group("deadlines", stated.deadlines.over.join("\n"), lines.map((line) => item("", line.says, { of: line.about, mark: "due" })))] : [];
  const person = new Map(trip.persons.map((each) => [each.id, someone(each.name)]));
  const check = (id, name, says) => item(name, says, { records: [id], mark: "asked" });
  const review = [];
  for (const [n, step] of trip.steps.entries()) {
    if (!step.at_arrival) continue;
    const by = step.arrive_by;
    const says = `Arrive by ${clock(by)} on ${dateName(by.at)}. ${step.at_arrival}`;
    review.push(item(step.name, says, { of: [String(n)], mark: "asked" }));
  }
  for (const want of report.in_words ?? []) {
    const names = want.holders.filter((holder) => holder.degree !== 0).map((holder) => person.get(holder.person));
    if (names.length) review.push(check(want.want, listed(names), `Unchecked request — ${want.words}`));
  }
  for (const row of report.day_coverage ?? []) {
    if (row.partial.length) review.push(check(row.want, row.want, `Partial stretches excluded on ${listed(row.partial)} (${row.zone}).`));
  }
  for (const id of report.verify ?? []) {
    const source = report.sources.find((row) => row.fact === id);
    review.push(check(id, id, `Verify this ${source.evidence} FACT — ${source.text ?? source.url ?? person.get(source.person)}`));
  }
  for (const id of report.reconcile ?? []) review.push(check(id, id, "Check this commitment. Confirm any refund or new arrangement separately."));
  const budget = new Map(trip.budgets.map((each) => [each.id, each.name]));
  const payments = bookingsWithPayments(trip).flatMap((booking) => {
    const name = listed(booking.options.map((each) => each.name));
    return booking.paid.filter(stillToPay).map((part) =>
      item(`${name} (${booking.id})`, paidOf(part, (id) => person.get(id), (id) => budget.get(id)), { of: [`booking:${booking.id}`], records: [booking.id], mark: "due" }),
    );
  });
  const checks = [
    ...(review.length ? [group("review", "Check with the travelers or the source", review)] : []),
    ...(payments.length ? [group("payments", "Amounts still due according to the BOOKINGs", payments)] : []),
  ];
  const outstanding = review.length + payments.length;
  if (report.answer === "INFEASIBLE") {
    const records = [...ruledOut(report)];
    // The report in words names each of them under one line. Where it does not, the page
    // cannot say what rules out every plan.
    if (!records.length || records.some((id) => typeof stated.records[id] !== "string")) return none;
    const items = records.map((id) => item(id, stated.records[id], { records: [id], mark: "clash" }));
    const groups = [group("conflict", stated.conflict, items, stated.also, stated.first), ...checks, ...due];
    return { says: "No plan works.", count: items.length + outstanding, clash: true, asked: review.length > 0, groups };
  }
  if (report.answer === "UNDETERMINED") {
    const cases = casesIn(report);
    if (!cases.length || cases.some((_, n) => typeof stated.cases[n] !== "string")) return none;
    const items = cases.map((_, n) => item("", stated.cases[n], { records: [`case:${n}`], mark: "asked", more: further(stated.under[n] ?? []) }));
    const says = "The FILE does not say enough to tell whether this trip works.";
    const inLists = listsIn(report);
    if (inLists === null) return { says, count: items.length + outstanding, clash: false, asked: true, groups: [group("cases", stated.heading ?? "", items, stated.also, stated.first), ...checks, ...due] };
    // A report that writes its cases in lists: what every case holds, under the heading of
    // the cases, and then each list under its own heading, as the report says them.
    const all = inLists.all_of.length;
    const sizes = inLists.one_from_each.map((entries) => entries.length);
    const starts = sizes.map((_, n) => all + sizes.slice(0, n).reduce((sum, size) => sum + size, 0));
    const heads = starts.map((at) => stated.inList[at]);
    if (stated.heading === null || heads.some((head) => typeof head !== "string")) return none;
    const lists = starts.map((at, n) => [heads[n], items.slice(at, at + sizes[n])]);
    const groups = all ? [[stated.heading, items.slice(0, all)], ...lists] : [[`${stated.heading}\n${heads[0]}`, lists[0][1]], ...lists.slice(1)];
    const last = groups.length - 1;
    const made = groups.map(([heading, some], n) => group("cases", heading, some, n === last ? stated.also : [], n === 0 ? stated.first : []));
    return { says, count: items.length + outstanding, clash: false, asked: true, groups: [...made, ...checks, ...due] };
  }
  if (report.answer !== "FEASIBLE" || trip.itinerary !== true || !stated.whole) return none;
  const clocks = typeof trip.zone === "string" ? clocksOf(trip.zone, trip.zones_named) : "";
  const steps = trip.steps.map((step, n) => ({ ...step, n, name: step.name ?? "another WAY" }));
  const warnings = steps.flatMap((step) => (stated.warnings[step.n] ?? []).map((warned) => item(step.name, warned.says, { when: whenOf(step, trip.zone), of: [String(step.n), ...warned.about], mark: "warned" })));
  // The report as JSON says whether it warns of something: no plan is sure to hold, or
  // somebody still has to buy a right. The report in words has a line under a step for each
  // such thing, and says what those lines mean. Where the three do not agree, the page
  // cannot say what the report warns of.
  const warns = report.robust === false || toBuyIn(report).length > 0;
  if (warns !== warnings.length > 0 || warns !== stated.explains.length > 0) return none;
  // A LOCK settles attendance. The times on the drawing can still be suggestions.
  const starts = new Set(startsToChooseIn(report));
  const lengths = new Set(chosenIn(report));
  const timing = [];
  const choices = steps.flatMap((step) => {
    if (step.option === null) return [];
    const free = step.persons.filter((id) => !step.locked.includes(id));
    const start = starts.has(step.option);
    const length = lengths.has(step.option);
    const choose = start && length ? "Choose a start and duration." : start ? "Choose a start." : length ? "Choose a duration." : "";
    const at = { when: whenOf(step, trip.zone), of: [String(step.n)] };
    if (!free.length) {
      if (choose) timing.push(item(step.name, choose, at));
      return [];
    }
    const more = choose ? [{ says: choose, of: at.of, inset: true }] : [];
    return [item(step.name, listed(free.map((id) => person.get(id))), { ...at, more, decide: { lock: step.option, persons: free } })];
  });
  const groups = [
    ...(warnings.length ? [group("warnings", stated.explains.join("\n"), warnings)] : []),
    ...checks,
    ...(timing.length ? [group("timing", "The times shown are suggestions", timing)] : []),
    ...(choices.length ? [group("choices", "No LOCK names these PERSONs for these OPTIONs of the plan:", choices)] : []),
    ...due,
  ];
  const count = warnings.length + outstanding + timing.length + choices.length;
  const summary = count ? `${count === 1 ? "1 thing is" : `${count} things are`} open.${clocks}` : "No outstanding warnings or choices for the steps shown.";
  const says = steps.length ? summary : "The plan has no steps. Check that the FILE covers the trip you want." + (count ? ` ${summary}` : "");
  return { says, count, clash: false, asked: warnings.length + review.length > 0, groups };
}
