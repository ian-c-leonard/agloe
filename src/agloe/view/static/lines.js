// The lines of a report in words, and what on the calendar each line is about. There is no page
// in here, so the tests run this as it is.
//
// A report in words shows the plan one step to a line, and under a step what it warns of. Where
// it names FACTs, WANTs and DECISIONs, it shows them one to a line, each line starting with the
// id, in the order in which the report as JSON lists them. The view sends the steps of the plan
// in the report's order. Where a trip depends on what the FILE does not say, the report states
// each case in which the trip works: one case in a sentence, several in a numbered list, in
// the order of the report as JSON. Where the cases are all of some things plus one entry of
// each of some lists, it can say so instead: each of those things on a line of its own, and
// then each list under its heading, an entry to a line. Each such line is a part of the
// cases, and is tied like a case. Under a plan, it says who meets what each OPTION requires,
// one requirement to a line, in the order of the report as JSON. So a line can be tied to the
// step it shows or is about, to the record it names, or to the case it states, and to nothing
// else.
//
// After everything else about the TRIP come the ways left: what is left to deliver each WANT,
// to travel straight from one PLACE to another, and the rights left to each OPTION that needs
// one. What a place of each OFFER costs to take back once it is bought comes with them. They
// are about no plan, no case and no conflict, so they are read by themselves.
//
// Last in a report comes the list of the DECISIONs that are undone, before it the list of the
// FACTs that a FACT found out later outranks, before that the list of the DEGREEs OF WANT that
// one stated later outranks, before that the list of the WANTs that another replaces, each
// with what is about it alone, before that the list of the DECISIONs about when the TRIP starts
// or ends whose time nobody knows yet, and before that the list of the FACTs that count a time
// from a moment that nobody knows yet. The report reads the FILE without the others, so
// everything before the lists is as in the report of a FILE that never had them. Each list is
// read by itself, and nothing else is looked for in the WANTs, the FACTs, the DECISIONs and the
// DEGREEs OF WANT of those lists.
//
// Nothing here judges a TRIP. It finds what the report already says, line by line.

import { KINDS_OF_TERMS, betsIn, boughtIn, cappedIn, casesIn, chosenIn, inWordsIn, listed, listsIn, notAtHandIn, objectsIn, requirementsIn, startsToChooseIn, takenIn, termsIn, toBuyIn, togetherIn, togetherInPlans, undoneIn, waysLeftIn, whyOf } from "./named.js";
import { span } from "./times.js";

/**
 * A line that shows one step of a plan: "  2:00 pm to 3:00 pm: Museum visit, Alex and Sam". A
 * step with nobody of the TRIP in it names nobody: "  2:00 pm to 3:30 pm: Luggage service".
 */
const STEP = /^ {2}\d{1,2}:\d\d(:\d\d)? [ap]m.* to .+: .+$/;
/** A line under a step that says what the report warns of there. */
const WARNING = /^ {4}! /;

/** How the line starts that states the one case in which a trip works, or might work. */
const ONE_CASE = /^The trip (?:works|might work) if /;
/** The line above the cases in which a trip works or might, where the report lists several. */
const CASES = /^The trip (?:works|might work|works, or might work,) in any of these cases:$/;
/**
 * The line above the cases in which a trip works or might, where the report writes them as
 * all of some things plus one entry of each of some lists.
 */
const LISTED = /^The trip (?:works|might work|works, or might work,) in any of [\d,]+ cases\. In each, /;
/** The heading of one of those lists, with its number and how many entries it has. */
const LIST = /^List (\d+), one entry of these (\d+)[.:]/;
/** The line over the one plan that such a report gives for every case. */
const IN_EACH_CASE = "In each case:";
/**
 * A warning that says who still has to buy a right. It says "if it needs one" where nobody
 * knows whether the OPTION needs a right. A place of an OFFER for several OPTIONs gives a
 * right to the others too, and the warning names them: then it says "if one of them needs
 * one".
 */
const TO_BUY = /^ {4}! .+ still ha(?:s|ve) to buy a right to this(?:(?:, .+?)? and .+?)?( if (?:it|one of them) needs one)?, from .+\.$/;
/**
 * A warning that says who has a right to this step with a place of an OFFER for several
 * OPTIONs that they buy for an earlier step. It names the OFFER after "from".
 */
const HELD = / ha(?:s|ve) a right to this with the places? from ([a-z0-9]+(?:-[a-z0-9]+)*) bought for .+\.$/;
/**
 * A warning that says which OBJECT still needs a right. It says that the right might have to
 * be bought where nobody knows whether it is needed: the OPTION might need none, or the
 * OBJECT might not be in it.
 */
const TO_COVER = /^ {4}! A right to this (might )?still ha(?:s|ve) to be bought for .+, from .+\.$/;
/** How the line starts that gives one plan for a case: who buys which place. */
const ONE_PLAN = /^One plan that (?:works|might work) then: /;
/** How the line starts that says which places of an OBJECT are bought together at most. */
const TOGETHER = "Of the places for ";

/**
 * The OFFER that a warning about a purchase names. The line ends with ", from " and the id of
 * the OFFER, and then nothing more, or that the place costs nothing, or its price and the
 * BUDGET that pays, or its price and what each of the BUDGETs that share it pays. After that
 * it can say from which time the place can be bought and before which time it has to be, and
 * then who shares which place.
 * A name with a comma in it is in quotation marks, so the BUDGET has none outside them.
 * Names before the OFFER can be a list with commas, and one of them can be called "from
 * home": the line is read from its end.
 */
function offerIn(text) {
  const bare = text.replace(/"(?:[^"\\]|\\.)*"/g, '""');
  const found = /, from ([a-z0-9]+(?:-[a-z0-9]+)*)(?:|, at no cost|, for [^,]+ from [^,]+|, for [^,]+, of which [^,]+ pays [^,]+(?:, [^,]+ pays [^,]+)*)(?:, on sale from [^,]+)?(?:, before [^,]+)?(?:: .+ (?:share one place|has one))?\.$/.exec(bare);
  return found === null ? null : found[1];
}
/** The line above the sums of a plan in each currency. */
const SUMS = "The money of this plan, by currency:";
/** The line above what a plan charges to each cap. */
const CAPS = "The caps:";
/** The line above where each OBJECT is in a plan. */
const OBJECTS = "Where each OBJECT is:";
/** How the line ends that is above the BUDGETs of the FILE, where a report states them. */
const BUDGETS = " The BUDGETs of this FILE:";
/** The line above who meets what the OPTIONs of a plan require. */
const MEETS = "Who meets the requirements:";
/** How the line starts that is above the records that rule out every plan. */
const CONFLICT = /^These .+ rule out every plan/;
/** What the first line of a BET says after the name of its OPTION. */
const A_BET = / (?:is|might be) a BET for /;
/** How the second line of a BET starts: what a longer length does. */
const THEN = /^(?:If|In that case, if) /;
/** Whether the third line of a BET gives its STAKE by the terms of this OFFER, in one of the
 * ways that the report says it: unknown, nothing, what the place cost, or what cancelling
 * costs then. */
const stakeOf = (line, offer) =>
  [
    `At STAKE: unknown. The FILE states no terms for cancelling a place of ${offer}.`,
    `At STAKE: unknown. The terms of ${offer} say nothing of cancelling then.`,
    `At STAKE: unknown. The terms of ${offer} do not say what cancelling costs then.`,
    `At STAKE: what the place cost. The terms of ${offer} say that the seller accepts no cancellation then.`,
    `Nothing is at STAKE: by the terms of ${offer}, cancelling costs nothing then.`,
    `At STAKE: unknown. When a term for cancelling a place of ${offer} starts depends on when the place is bought.`,
    `At STAKE: unknown. When a term for cancelling a place of ${offer} starts is not known yet.`,
  ].includes(line) ||
  (line.startsWith("At STAKE: ") && line.endsWith(`, what cancelling a place of ${offer} costs then, by its terms.`));
/** How a line starts that says what the lines marked "!" under the steps of a plan mean. */
const EXPLAINS = "WARNING: ";
/**
 * How the line starts that opens the last part of a report: the time now, the DEADLINEs and
 * what cancelling costs. That part is about no plan, no case and no conflict. A DEADLINE has
 * a line that starts with a time, as a step does, and it can name an OPTION with " to " in
 * its name.
 */
const TERMS = /^(?:This report uses .+ as the time now(?: \(times in .+\))?\.|This FILE does not state the time now\.)/;

/** The heading over unpaid installments in a report without a plan. */
const OUTSTANDING = "Payments still due on BOOKINGs";

/** How the line above the DEADLINEs reads: one where the FILE states the time now, one where it does not. */
const DEADLINES = /^(?:DEADLINEs after that time, earliest first:|This FILE does not state the time now\. So nobody knows which of its DEADLINEs have passed\. )/;
/** The line above the DEADLINEs whose time moves with the plan. */
const MOVING_DEADLINES = "DEADLINEs whose time moves with the plan: each plan gives it.";
/** The line above the DEADLINEs whose time nobody knows yet. */
const UNKNOWN_DEADLINES = "DEADLINEs whose time nobody knows yet, so nobody knows whether they have passed:";
/** What a line for one DEADLINE says after its time, up to the id of the BOOKING, by the kind of its term. */
const STARTS = { cancelling: "a term for cancelling ", changing: "a term for changes to " };
/** The line above what each BOOKING costs at the time now, and at any time: to cancel, and the fee for a change. */
const COSTS_NOW = { cancelling: "What cancelling costs now:", changing: "The fee for a change now, apart from any difference in price:" };
const COSTS_AT_ANY_TIME = { cancelling: "What cancelling costs at any time:", changing: "The fee for a change at any time, apart from any difference in price:" };

/** The line over the starts that the planners choose and nobody has chosen yet, for this many of them. */
const toChooseOver = (many) => `The planners choose when ${many > 1 ? "these start" : "this starts"}, and nobody has chosen yet. The plan shows ${many > 1 ? "each" : "it"} at the time that a fixed rule gives:`;

/**
 * The line over the lengths that the planners choose, for this many of them. Where a time that a
 * PERSON is to spend at least might add up two or more OPTIONs of the plan, each is the shortest
 * given the lengths before it in the FILE.
 */
const chosenOver = (many, addedUp) =>
  `The planners choose ${many > 1 ? "these lengths" : "this length"}. The plan shows the shortest with which it works${many > 1 ? " for each" : ""}${addedUp ? ", given the lengths of the OPTIONs before it in the FILE" : ""}:`;

/**
 * The line above the DECISIONs that are undone. It names the time zone where one of them is a
 * time of the TRIP, or says that each time names its own where the report shows times on the
 * clocks of more than one zone.
 */
const UNDONE = /^DECISIONs that are undone\. This report reads the FILE without them(?: \((?:times in .+, each with its offset from UTC|each time with its time zone and its offset from UTC)\))?:$/;

/**
 * Where the list of the DECISIONs that are undone starts among the lines of a report: at its
 * heading, or how many lines there are where the report has no such list. The list is the
 * last thing in a report. So every line after its heading is set in, up to the end of the
 * words, and the heading is the last line that is not.
 */
const undoneFrom = (texts) => {
  let at = texts.length - 1;
  if (at >= 0 && texts[at] === "") at -= 1;
  while (at >= 0 && texts[at].startsWith("  ")) at -= 1;
  return at >= 0 && UNDONE.test(texts[at]) ? at : texts.length;
};

/** The line above the FACTs that a FACT found out later outranks. */
const OUTRANKED = /^FACTs (?:that a FACT found out later|another) outranks\. This report reads the FILE without them \((?:times in .+, each with its offset from UTC|each time with its time zone and its offset from UTC)\):$/;

/** The line above the WANTs in words only, right after what the report says of the answer. */
const IN_WORDS = "WANTs in words only, which nothing checks. Whoever holds one judges a plan by it:";
/** The line above the WANTs that another replaces. */
const REPLACED = /^WANTs that another replaces\. This report reads the FILE without them, and without what is about them alone \((?:times in .+, each with its offset from UTC|each time with its time zone and its offset from UTC)\):$/;

/** The line above the PERSONs, PLACEs, OPTIONs and other records that another replaces. */
const REPLACED_RECORDS = /^(?:Replacements with obligations still in force|PERSONs, PLACEs, OPTIONs, WAYs, BUDGETs, CAPABILITIES and OBJECTs that another replaces\. This report reads the FILE without them, and without what names them) \((?:times in .+, each with its offset from UTC|each time with its time zone and its offset from UTC)\):$/;

/** The line above the FACTs that count a time from a moment that nobody knows yet. */
const UNTIMED = /^FACTs that count a time from a moment that nobody knows yet\. This report reads the FILE without them:$/;

/** The line above the DECISIONs about when the TRIP starts or ends whose time nobody knows yet. */
const TRIP_NOT_KNOWN = /^When the TRIP starts or ends, where nobody knows it yet\. In the worst case, nothing is within the TRIP:$/;

/** The line above the DEGREEs OF WANT that one stated later outranks. */
const RESTATED = /^DEGREEs OF WANT that one stated later outranks\. This report reads the FILE without them \((?:times in .+, each with its offset from UTC|each time with its time zone and its offset from UTC)\):$/;

/**
 * Where a list with this heading starts among the lines of a report that come before `end`: at
 * its heading, or at `end` where the report has no such list. It comes last before `end`, so
 * every line after its heading is set in, and the heading is the last line before them that is
 * not.
 */
const listFrom = (texts, end, heading) => {
  let at = end - 1;
  if (at >= 0 && texts[at] === "") at -= 1;
  while (at >= 0 && texts[at].startsWith("  ")) at -= 1;
  return at >= 0 && at < end - 1 && heading.test(texts[at]) ? at : end;
};

/**
 * Where the lists start that come after everything about plans: the FACTs that count a time
 * from a moment that nobody knows yet, the DECISIONs about when the TRIP starts or ends whose
 * time nobody knows yet, the PERSONs, PLACEs, OPTIONs and other records that another replaces,
 * the WANTs that another replaces, the DEGREEs OF WANT and the FACTs that are outranked, and the
 * DECISIONs that are undone, in that order, each where the report has it. Where it has none of
 * them, how many lines there are.
 */
const apartFrom = (texts) => [OUTRANKED, RESTATED, REPLACED, REPLACED_RECORDS, TRIP_NOT_KNOWN, UNTIMED, /^Sources and dates covered$/].reduce((end, heading) => listFrom(texts, end, heading), undoneFrom(texts));

/**
 * How the heading over each list of the ways left reads, in the order in which a report gives
 * them. What a place of each OFFER costs to take back comes last of them, and names the time
 * zone where one of its terms states a time.
 */
const WAYS_LEFT = {
  wants: /^Ways left to deliver each WANT that somebody must have or likes:$/,
  travel: /^Ways left to travel straight from one PLACE to another:$/,
  rights: /^Rights left to each OPTION that needs one:$/,
  offers: /^What a place of each OFFER costs to take back once it is bought(?: \(times in .+\))?:$/,
};

/**
 * Where the ways left start among the lines of a report that come before `end`: at the blank
 * line over their first heading, or at `end` where the report gives none. Each list is a
 * blank line, its heading and the lines set in under it, and the lists are the last thing
 * before `end`, in their order.
 */
const waysFrom = (texts, end) => {
  const headings = Object.values(WAYS_LEFT);
  let from = end;
  let at = end - 1;
  if (at >= 0 && texts[at] === "") at -= 1;
  let next = headings.length; // the lists found so far are those from this one on
  for (;;) {
    let top = at;
    while (top >= 0 && texts[top].startsWith("  ")) top -= 1;
    const kind = top >= 1 ? headings.findIndex((heading) => heading.test(texts[top])) : -1;
    if (kind < 0 || kind >= next || top === at || texts[top - 1] !== "") return from;
    from = top - 1;
    at = top - 2;
    next = kind;
  }
};

/** A line of a report that is tied to nothing yet, or to the step that it shows. */
const one = (text, at = null, warns = false) => ({ text, step: at, warns, record: null, case: null, under: null, meets: null, about: [] });

/** An OPTION as the page names it: the step that it is, or itself where the TRIP has no step for it. */
const drawnAs = (trip, option) => {
  const at = trip === null ? -1 : trip.steps.findIndex((each) => each.option === option);
  return at < 0 ? `option:${option}` : String(at);
};

/** Where the last part of a report starts among its lines, or how many lines there are. */
const termsFrom = (texts) => {
  const at = texts.findIndex((text) => TERMS.test(text));
  return at < 0 ? texts.length : at;
};

/**
 * The lists of ids that a report as JSON names one after another in its words, each with what
 * says that a line is the heading over that list. An id can be the id of two things, or start
 * a line about something else: a currency, the name of an OBJECT. So a list is read only
 * under its own heading.
 */
function listsOf(report) {
  // One entry for each payment, and one line for each BOOKING: a BOOKING that paid in parts
  // has its entries one after another.
  const paid = Array.isArray(report?.money?.paid) ? report.money.paid.map((each) => each?.booking).filter((id, at, all) => at === 0 || id !== all[at - 1]) : null;
  // Without a plan the report lists one line for each unpaid installment.
  const due = Array.isArray(report?.still_to_pay) ? report.still_to_pay.map((each) => each?.booking) : null;
  // A report on a plan states each cap once more, with what is charged to it.
  const caps = report?.answer === "FEASIBLE" && Array.isArray(report.caps) ? report.caps.map((each) => each?.cap) : null;
  const lists = [
    [report?.relies_on, (text) => /^The plan relies on these .+:$/.test(text)],
    [report?.conflict, (text) => CONFLICT.test(text)],
    [paid, (text) => text === "What the BOOKINGs state that they paid:"],
    [due, (text) => text === OUTSTANDING],
    [caps, (text) => text === CAPS],
  ];
  return lists.filter(([list]) => Array.isArray(list) && list.length && list.every((id) => typeof id === "string"));
}

/**
 * The lines of the parts of the cases of a report that writes them in lists, at the place of
 * each part as `casesIn` gives them, or null where the words do not hold them as the report as
 * JSON does. Under the one heading of the cases, each thing that every case holds is on a line
 * of its own that starts with "-". Then each list has its heading, with its number and how many
 * entries it has, and under it each entry on a line numbered in turn. What the report says of
 * a part is under its line, further in. After the last list comes a blank line, or the line
 * over the plan for every case.
 */
function partsIn(found, inLists) {
  const heads = found.flatMap((line, at) => (LISTED.test(line.text) ? [at] : []));
  if (heads.length !== 1) return null;
  const parts = [];
  let at = heads[0] + 1;
  const under = (inset) => {
    while (at < found.length && found[at].text.startsWith(" ".repeat(inset)) && found[at].text.trim() !== "") at += 1;
  };
  for (let n = 0; n < inLists.all_of.length; n += 1) {
    if (at >= found.length || !found[at].text.startsWith("  - ")) return null;
    parts.push(at);
    at += 1;
    under(4);
  }
  for (const [number, entries] of inLists.one_from_each.entries()) {
    const heading = at < found.length ? LIST.exec(found[at].text) : null;
    if (heading === null || Number(heading[1]) !== number + 1 || Number(heading[2]) !== entries.length) return null;
    at += 1;
    for (let n = 0; n < entries.length; n += 1) {
      if (at >= found.length || !found[at].text.startsWith(`  ${n + 1}. `)) return null;
      parts.push(at);
      at += 1;
      under(5);
    }
  }
  // After the lists, a blank line, or the plan for every case.
  return at === found.length || found[at].text.trim() === "" || found[at].text === IN_EACH_CASE ? parts : null;
}

/**
 * Each line of a report in words: its text, the step of the TRIP that it shows or is about,
 * the record that it names, and the case that it states, as its place in `missing` of the
 * report as JSON. `step`, `record` and `case` are null where a line has none. `under` is the
 * case that the line says more of, where the report sets it under the line of that case, and
 * null otherwise. `warns` says that the line is a warning under its step. `meets` is null, or
 * the place in `requirements`
 * of the report as JSON of the requirement that the line says somebody meets. `about` holds
 * what else the line is about, each as the page names a thing: `offer:ID` for an OFFER that
 * the line says somebody buys a place of, `budget:ID` for a BUDGET that the line states,
 * `cap:ID` for a cap that the line states under the plan of a case, `booking:ID` for a
 * BOOKING that the line says states no payment, or whose cost of cancelling or lack of terms
 * the line states, `offer:ID` too for an OFFER whose expiry or lack of one the line states,
 * and `object:ID` for an OBJECT that the line is
 * about. A line about an OBJECT at a step of the plan holds that step
 * too, by its number, as the page names a step. A line that says how long the plan has an
 * OPTION take, where the planners choose its length, holds the step that the OPTION is.
 *
 * The lines of a plan are tied to steps only where there is one line for each step that the
 * view sent, in the same order: then the two are the same plan. Lines are tied to records only
 * where they name a whole list of the report as JSON, one id after another, under the heading
 * of that list. So a line that only starts like an id, such as the total in a currency, is
 * tied to nothing. Lines are tied
 * to cases only where the words state as many cases as the report as JSON holds. Where the
 * report writes its cases in lists, its lines are tied to their parts, at the places that
 * `casesIn` gives them, only where the words hold as many of each, and as many lists, as the
 * report as JSON. The lines of the plan for every case are tied as those under a case are. A line that
 * says who meets a requirement is tied to the step that its OPTION is, only where the words
 * hold one line for each requirement of the report as JSON. A line that says who buys a place
 * is tied to the OFFER only where the report as JSON names that OFFER for the same step, or
 * for the same case.
 *
 * The lines of the WANTs in words only come right after what the report says of the answer,
 * under their heading. Each is tied to its WANT, `want:ID`, only where the words hold one line
 * for each WANT that the report as JSON lists under `in_words`, in its order, and each line
 * starts with the id of its WANT.
 *
 * The lines of the ways left are read by themselves, under their headings. Each list is tied
 * only where it has one line for each entry of its list in the report as JSON: a line of
 * `wants` to its WANT, `want:ID`, a line of `travel` to its two PLACEs, `place:ID`, a line
 * of `rights` to its OPTION, as the page names it, and a line of `offer_terms` to its OFFER,
 * `offer:ID`.
 *
 * The lines of the FACTs that count a time from a moment that nobody knows yet, of the
 * DECISIONs about when the TRIP starts or ends whose time nobody knows yet, of the WANTs that
 * another replaces, and of the DEGREEs OF WANT and the FACTs that are outranked, come after the
 * ways left, each list under its heading, and are tied to nothing.
 *
 * The lines of the DECISIONs that are undone are the last of a report, under their heading.
 * Each is tied to what its DECISION was about: a LOCK to its OPTION, as the page names it, and
 * a cap to itself, `cap:ID`. A time of the TRIP, a ranking, a choice and a DECISION to go ahead
 * without a PERSON's input that are undone are on no drawing, so their lines are tied to nothing. They are tied only where the words hold one line for each DECISION that
 * the report as JSON lists as undone, the view sent the same ones in the same order, and each
 * line starts with the id of its DECISION and ends with the one that undoes or replaces it and
 * the reason.
 * No other line is looked for from the heading of that list on.
 */
export function lines(text, report, trip) {
  const all = text.split("\n");
  const from = undoneFrom(all);
  const apart = apartFrom(all);
  const ways = waysFrom(all, apart);
  const found = [...before(all.slice(0, ways), report, trip), ...waysLeft(all.slice(ways, apart), report, trip), ...all.slice(apart).map((line) => one(line))];
  const said = inWordsIn(report);
  const heading = all.indexOf(IN_WORDS);
  if (heading >= 0 && heading < ways) {
    const rows = [];
    for (let next = heading + 1; next < ways && found[next].text.startsWith("  "); next += 1) rows.push(found[next]);
    if (rows.length === said.length && rows.every((line, n) => line.text.startsWith(`  ${said[n]}: `))) rows.forEach((line, n) => (line.about = [`want:${said[n]}`]));
  }
  const listed = undoneIn(report);
  const sent = trip === null ? [] : trip.undone;
  const rows = found.slice(from + 1).filter((line) => line.text.startsWith("  "));
  const names = (line, each, told) =>
    told.decision === each.decision && told.by === each.by && told.replaces === each.replaces && told.why === each.why && line.text.startsWith(`  ${each.decision}: `) && line.text.endsWith(`. ${each.by} ${each.replaces === true ? "replaces" : "undoes"} it.${whyOf(each)}`);
  if (rows.length === listed.length && sent.length === listed.length && rows.every((line, n) => names(line, listed[n], sent[n]))) {
    rows.forEach((line, n) => {
      if (sent[n].lock !== null) line.about = sent[n].lock.listed.map((option) => drawnAs(trip, option));
      else if (sent[n].cap !== null) line.about = [`cap:${sent[n].decision}`];
    });
  }
  return found;
}

/** The lines of the ways left, each tied to what it is about where its list agrees with the report as JSON. */
function waysLeft(all, report, trip) {
  const found = all.map((line) => one(line));
  const listed = waysLeftIn(report);
  const tiedTo = {
    wants: (want) => [`want:${want}`],
    travel: ({ origin, destination }) => [`place:${origin}`, `place:${destination}`],
    rights: (option) => [drawnAs(trip, option)],
    offers: (offer) => [`offer:${offer}`],
  };
  for (const [kind, heading] of Object.entries(WAYS_LEFT)) {
    const at = all.findIndex((text) => heading.test(text));
    if (at < 0) continue;
    const rows = [];
    for (let next = at + 1; next < found.length && found[next].text.startsWith("  "); next += 1) rows.push(found[next]);
    if (rows.length === listed[kind].length) rows.forEach((line, n) => (line.about = tiedTo[kind](listed[kind][n])));
  }
  return found;
}

/** The lines of a report before the ways left and the DECISIONs that are undone, each tied to what it is about. */
function before(all, report, trip) {
  // A step is a line before the last part of the report: a DEADLINE there is none.
  const ends = termsFrom(all);
  const isStep = (line, n) => n < ends && STEP.test(line);
  const plan = all.filter(isStep).length;
  const tied = trip !== null && trip.itinerary && plan === trip.steps.length;
  let step = -1;
  let under = false; // whether this line can still be a warning under the step above it
  const found = all.map((line, n) => {
    if (tied && isStep(line, n)) {
      step += 1;
      under = true;
      return one(line, step);
    }
    if (under && WARNING.test(line)) return one(line, step, true);
    under = false;
    return one(line);
  });
  // Under a step, the report in words has one warning for each place that the report as JSON
  // has the plan still buy at that OPTION, in the same order. A warning that says who still
  // has to buy a right names its OFFER after "from", and is tied to that OFFER. A warning
  // that says which OBJECT still needs a right is tied to its OFFER too, and to each OBJECT
  // of that purchase. So two OBJECTs that take places of one OFFER, each paid from its own
  // BUDGET, each have their own line. Where the warnings under a step and the purchases of
  // the report as JSON do not agree one by one, none of them is tied: in the OFFER, in
  // whether the place is for OBJECTs, and in whether the right only might be needed. A
  // name in the line can hold ", from " itself: `offerIn` reads the OFFER outside every
  // name.
  const known = new Set((trip === null ? [] : trip.objects).map((each) => each.id));
  const places = new Map();
  for (const line of found) {
    const from = line.warns ? TO_BUY.exec(line.text) : null;
    const cover = line.warns && from === null ? TO_COVER.exec(line.text) : null;
    if (from === null && cover === null) continue;
    if (!places.has(line.step)) places.set(line.step, []);
    places.get(line.step).push({ line, covers: cover !== null, might: (from ?? cover)[1] !== undefined });
  }
  for (const [step, said] of places) {
    const buys = toBuyIn(report).filter((buy) => buy.option === trip.steps[step].option);
    const things = (buy) => (Array.isArray(buy.objects) ? buy.objects : null);
    const agrees = (each, buy) => {
      const named = offerIn(each.line.text) === buy.offer;
      const covered = things(buy);
      if (!named || (covered !== null) !== each.covers || (buy.only_if_needed === true) !== each.might) return false;
      return covered === null || covered.every((id) => known.has(id));
    };
    if (said.length !== buys.length || !said.every((each, n) => agrees(each, buys[n]))) continue;
    said.forEach((each, n) => (each.line.about = [`offer:${buys[n].offer}`, ...(things(buys[n]) ?? []).map((id) => `object:${id}`)]));
  }
  // A warning that a place bought for an earlier step gives the right here is tied to its
  // OFFER, where the report as JSON has the plan buy a place of it.
  const buying = new Set(toBuyIn(report).map((buy) => buy.offer));
  for (const line of found) {
    const held = line.warns ? HELD.exec(line.text.replace(/"(?:[^"\\]|\\.)*"/g, '""')) : null;
    if (held !== null && buying.has(held[1])) line.about = [`offer:${held[1]}`];
  }
  for (const [ids, isHeading] of listsOf(report)) {
    // The lines under the one heading of this list, where they name its ids one after another.
    const heads = found.flatMap((line, n) => (isHeading(line.text) ? [n] : []));
    const at = heads.length === 1 ? heads[0] + 1 : found.length;
    const names = ids.every((id, n) => at + n < found.length && found[at + n].step === null && found[at + n].record === null && found[at + n].text.startsWith(`  ${id}: `));
    if (names) ids.forEach((id, n) => (found[at + n].record = id));
  }
  // The cases in which the trip works. One case is the only sentence that starts so. Several
  // are under their heading, each on a line with its number. What the report says of a case
  // is under that line, further in. The list ends at the first line that is neither. Its
  // lines are tied where they are numbered in turn, as many as the report as JSON holds.
  const cases = casesIn(report);
  const free = (line) => line !== undefined && line.step === null && line.record === null;
  const inLists = listsIn(report);
  if (inLists !== null) {
    // A report that writes its cases in lists: each part of them is tied like a case.
    const parts = partsIn(found, inLists);
    if (parts !== null && parts.every((at) => free(found[at]))) parts.forEach((at, n) => (found[at].case = n));
  } else if (cases.length === 1) {
    const states = found.filter((line) => ONE_CASE.test(line.text));
    if (states.length === 1 && free(states[0])) states[0].case = 0;
  } else if (cases.length > 1) {
    const heads = found.flatMap((line, at) => (CASES.test(line.text) ? [at] : []));
    const numbered = [];
    for (let at = heads[0] + 1; heads.length === 1 && at < found.length; at += 1) {
      if (/^ {2}\d+\. /.test(found[at].text)) numbered.push(at);
      else if (!/^ {3,}\S/.test(found[at].text)) break;
    }
    if (numbered.length === cases.length && numbered.every((at, n) => free(found[at]) && found[at].text.startsWith(`  ${n + 1}. `))) {
      numbered.forEach((at, n) => (found[at].case = n));
    }
  }
  // The one plan that the report gives for a case is under the line of the case, further in.
  // It is tied to the OFFERs that somebody buys a place of in that plan. Under it, the report
  // states each cap with what that plan charges to it, on a line that starts with the id of
  // the cap. Each of those is tied to its cap. Between the two, one line for each OBJECT of
  // which the report as JSON says in which OPTIONs it takes places together says which of
  // its places are bought together at most. Those are tied to their OBJECTs, where the
  // words hold as many of them as that.
  const bought = boughtIn(report);
  const capped = cappedIn(report);
  const inSeveral = togetherInPlans(report);
  const inset = (text) => text.length - text.trimStart().length;
  const tiePlan = (at, offers, caps, things, under) => {
    const together = [];
    for (let next = at + 1; next < found.length && found[next].text.trim() !== "" && inset(found[next].text) > inset(found[at].text); next += 1) {
      found[next].under = under;
      if (!free(found[next])) continue;
      const words = found[next].text.trimStart();
      if (ONE_PLAN.test(words)) found[next].about = offers.map((offer) => `offer:${offer}`);
      if (words.startsWith(TOGETHER)) together.push(found[next]);
      const cap = caps.find((id) => words.startsWith(`${id}, on `));
      if (cap !== undefined) found[next].about = [`cap:${cap}`];
    }
    if (together.length === things.length && things.every((id) => known.has(id))) together.forEach((each, n) => (each.about = [`object:${things[n]}`]));
  };
  found.forEach((line, at) => {
    if (line.case !== null) tiePlan(at, bought.each[line.case] ?? [], capped.each[line.case] ?? [], inSeveral.each[line.case] ?? [], line.case);
  });
  // A report that writes its cases in lists gives the plan that is the same for every case
  // once, after the lists, under a line of its own. Its lines are tied in the same way, and
  // are under no case.
  const every = found.flatMap((line, at) => (free(line) && line.text === IN_EACH_CASE ? [at] : []));
  if (inLists !== null && every.length === 1 && bought.every !== null && capped.every !== null && inSeveral.every !== null) {
    tiePlan(every[0], bought.every, capped.every, inSeveral.every, null);
  }
  // The BETs of a case come last under its line, three lines for each: who has to buy a
  // place before the length can be known, what a longer length does, and the STAKE. The
  // first names the OFFER that the plan takes the place from, and the third names it again.
  // The second names the OFFER of each place that the report counts as bought. They are
  // tied only where the lines under the case hold as many BETs as the report as JSON has
  // for it, three lines for each, in its order, and each line names what the JSON names
  // for its BET. The first two both name the OPTION that the place is for and the OPTION
  // whose length the BET turns on, which can be two OPTIONs: each is about both. The first
  // is also about the OFFER. The second is also about what the PERSON then misses, and
  // about the OFFERs of the places counted as bought. The third is about the OFFER. An
  // OPTION is the step that it is, or itself where the TRIP has no step for it.
  const thingOf = (option) => drawnAs(trip, option);
  // What a LOCK names is the OPTION that has the LOCK among its records. A LOCK that lists
  // OPTIONs names the one that the report says it takes.
  const missed = (clash) => {
    if (clash === null) return [];
    if (clash.want !== undefined) return [`want:${clash.want}`];
    const held = trip === null ? undefined : trip.locks.find((each) => each.id === clash.lock);
    if (held !== undefined && held.option !== null) return [thingOf(held.option)];
    const locked = trip === null ? undefined : trip.options.find((each) => each.records.includes(clash.lock));
    return locked === undefined ? [] : [thingOf(locked.id)];
  };
  const bets = betsIn(report);
  found.forEach((line, at) => {
    const mine = line.case === null ? [] : (bets[line.case] ?? []);
    if (!mine.length) return;
    const below = [];
    for (let next = at + 1; next < found.length && found[next].under === line.case; next += 1) below.push(found[next]);
    const last = below.slice(-3 * mine.length);
    if (last.length !== 3 * mine.length || !last.every((each) => free(each) && !each.about.length)) return;
    // No other line under the case starts a BET: the words have as many as the JSON.
    if (below.filter((each) => A_BET.test(each.text)).length !== mine.length) return;
    const words = last.map((each) => each.text.trimStart());
    const named = mine.every((bet, n) => {
      const [first, second, stake] = words.slice(3 * n, 3 * n + 3);
      return (
        A_BET.test(first) &&
        first.includes(` This plan takes the place from ${bet.offer}, which expires at `) &&
        THEN.test(second) &&
        bet.bought.every((offer) => second.includes(` from ${offer}`)) &&
        stakeOf(stake, bet.offer)
      );
    });
    if (!named) return;
    mine.forEach((bet, n) => {
      const [first, second, stake] = last.slice(3 * n, 3 * n + 3);
      const both = [thingOf(bet.place), thingOf(bet.option)];
      first.about = [...new Set([`offer:${bet.offer}`, ...both])];
      second.about = [...new Set([...both, ...missed(bet.clash), ...bet.bought.map((offer) => `offer:${offer}`)])];
      stake.about = [`offer:${bet.offer}`];
    });
  });
  // The money of a plan. One line names the BOOKINGs that state no payment: it is about each
  // of them. Under their heading, one line for each currency sums what the plan pays in it:
  // it is about each OFFER that the plan still buys a place of at a price in that currency.
  const money = report !== null && typeof report === "object" && report.answer === "FEASIBLE" && report.money !== null && typeof report.money === "object" ? report.money : null;
  const unstated = money !== null && Array.isArray(money.not_stated) && money.not_stated.every((id) => typeof id === "string") ? money.not_stated : [];
  if (unstated.length) {
    const says = found.filter((line) => free(line) && line.text === `  No payment is stated for ${listed(unstated)}.`);
    if (says.length === 1) says[0].about = unstated.map((id) => `booking:${id}`);
  }
  const totals = money !== null && Array.isArray(money.totals) && money.totals.every((each) => each !== null && typeof each === "object" && typeof each.currency === "string") ? money.totals : [];
  const sums = found.flatMap((line, at) => (line.text === SUMS ? [at] : []));
  if (totals.length && sums.length === 1 && totals.every((each, n) => found[sums[0] + 1 + n] !== undefined && free(found[sums[0] + 1 + n]) && found[sums[0] + 1 + n].text.startsWith(`  ${each.currency}: `))) {
    totals.forEach((each, n) => {
      const line = found[sums[0] + 1 + n];
      // The line names those OFFERs in brackets. One is tied where the line names it too.
      const named = new Set([...line.text.matchAll(/\(([^)]*)\)/g)].flatMap((group) => group[1].split(/, | and /)));
      const offers = toBuyIn(report).filter((buy) => buy.price !== null && typeof buy.price === "object" && buy.price.currency === each.currency && named.has(buy.offer)).map((buy) => buy.offer);
      line.about = [...new Set(offers)].map((id) => `offer:${id}`);
    });
  }
  // The BUDGETs of the FILE, where the report states them: one to a line under their heading,
  // in the FILE's order. They are tied only where the words hold one line for each BUDGET that
  // the view sent. A line starts with the name of its BUDGET as the FILE spells it, which the
  // page can show with its id added, so the names are not compared.
  const pots = trip === null ? [] : trip.budgets;
  const over = found.flatMap((line, at) => (line.text.endsWith(BUDGETS) ? [at] : []));
  if (pots.length && over.length === 1) {
    const stated = [];
    for (let at = over[0] + 1; at < found.length && found[at].text.startsWith("  "); at += 1) stated.push(at);
    if (stated.length === pots.length && stated.every((at) => free(found[at]))) {
      stated.forEach((at, n) => (found[at].about = [`budget:${pots[n].id}`]));
    }
  }
  // Under a step of the plan, after what the report warns of there, a line says who takes
  // an OBJECT at that step: one line for each OBJECT that the report as JSON has somebody take
  // at that OPTION, in the FILE's order of OBJECTs. After those comes one line for each
  // OBJECT that is carried in that OPTION, in the same order. Each is about the step and about
  // the OBJECT. A line under a step is set in by four spaces, whatever the name it starts with.
  const planned = trip !== null && trip.itinerary;
  const stepOf = (option) => (planned ? trip.steps.findIndex((each) => each.option === option) : -1);
  const placeOf = new Map((trip === null ? [] : trip.objects).map((each, n) => [each.id, n]));
  for (const { option, objects, carried } of takenIn(report)) {
    const at = found.findIndex((line) => line.step !== null && line.step === stepOf(option) && !line.warns && line.meets === null);
    if (at < 0 || ![...objects, ...carried].every((id) => placeOf.has(id))) continue;
    const byPlace = (ids) => [...ids].sort((one, other) => placeOf.get(one) - placeOf.get(other));
    const inOrder = [...byPlace(objects), ...byPlace(carried)];
    let next = at + 1;
    while (next < found.length && found[next].warns) next += 1;
    const said = [];
    for (; next < found.length && found[next].text.startsWith("    ") && free(found[next]) && !found[next].about.length; next += 1) said.push(found[next]);
    if (said.length === inOrder.length) said.forEach((line, n) => (line.about = [String(found[at].step), `object:${inOrder[n]}`]));
  }
  // A warning that an OBJECT would not be at hand comes last among the warnings under its
  // step: one line for each such OBJECT that the report as JSON names at that OPTION, in the
  // FILE's order of OBJECTs. Each is about that OBJECT as well as about its step.
  for (const { option, objects } of notAtHandIn(report)) {
    const warned = found.filter((line) => line.warns && line.step !== null && line.step === stepOf(option));
    if (!objects.every((id) => placeOf.has(id)) || warned.length < objects.length) continue;
    const last = warned.slice(warned.length - objects.length);
    if (!last.every((line) => !line.about.length)) continue;
    const inOrder = [...objects].sort((one, other) => placeOf.get(one) - placeOf.get(other));
    last.forEach((line, n) => (line.about = [`object:${inOrder[n]}`]));
  }
  // Where each OBJECT is in the plan: under their heading, up to the first line that is not
  // set in, one line for each OBJECT of the report as JSON, and after it one line for each
  // OPTION that requires it or refuses it. Last comes one line for an OBJECT of which the
  // report as JSON says in which OPTIONs it takes places together. They are tied only where
  // the words hold exactly as many lines as that. How far a line is set in is not compared:
  // a name can start with a space. A line about a requirement or a refusal is about the
  // OBJECT and about the step that its OPTION is.
  const things = objectsIn(report);
  const inSets = new Set(togetherIn(report).map((each) => each.object));
  const above = found.flatMap((line, at) => (line.text === OBJECTS ? [at] : []));
  if (things.length && above.length === 1) {
    const under = [];
    for (let at = above[0] + 1; at < found.length && found[at].text.startsWith("  "); at += 1) under.push(found[at]);
    // A line about a right for the OBJECT is also about the BOOKING that it names, or
    // about the OFFER that it says the OBJECT takes a place of.
    const ties = things.flatMap(({ object, options, bookings, offers }) => [
      [`object:${object}`],
      ...options.map((option, n) => [
        ...(stepOf(option) < 0 ? [] : [String(stepOf(option))]),
        `object:${object}`,
        ...(bookings[n] === null ? [] : [`booking:${bookings[n]}`]),
        ...(offers[n] === null ? [] : [`offer:${offers[n]}`]),
      ]),
      ...(inSets.has(object) ? [[`object:${object}`]] : []),
    ]);
    if (under.length === ties.length && under.every(free)) under.forEach((line, n) => (line.about = ties[n]));
  }
  // Who meets what each OPTION of the plan requires: the lines under their heading, up to the
  // first line that is not set in. A line starts with the name of its OPTION, whatever that
  // name starts with. Each is about the step that its OPTION is.
  const met = requirementsIn(report);
  const heads = found.flatMap((line, at) => (line.text === MEETS ? [at] : []));
  if (trip !== null && trip.itinerary && met.length && heads.length === 1) {
    const under = [];
    for (let at = heads[0] + 1; at < found.length && found[at].text.startsWith("  "); at += 1) under.push(at);
    const steps = met.map((each) => trip.steps.findIndex((step) => step.option === each.option));
    if (under.length === met.length && steps.every((step) => step >= 0) && under.every((at) => free(found[at]))) {
      under.forEach((at, n) => Object.assign(found[at], { step: steps[n], meets: n }));
    }
  }
  // The starts that the planners choose and nobody has chosen yet. Under their heading, one
  // line for each OPTION of the plan whose start the planners choose and the plan does not
  // set, in the order of the report as JSON, names the OPTION. Each is about the step that
  // its OPTION is. They are tied only where the heading speaks of as many OPTIONs as the
  // report as JSON holds, the words hold one line for each, the view sent each OPTION with
  // a start that the planners choose, at any time or in a window, and each line is the name
  // of its OPTION. The report and the view name an OPTION alike.
  const toChoose = startsToChooseIn(report);
  const overStarts = found.flatMap((line, at) => (line.text === toChooseOver(toChoose.length) ? [at] : []));
  if (trip !== null && toChoose.length && overStarts.length === 1) {
    const rows = [];
    for (let at = overStarts[0] + 1; at < found.length && found[at].text.startsWith("  "); at += 1) rows.push(found[at]);
    const options = toChoose.map((id) => trip.options.find((each) => each.id === id) ?? null);
    const chooses = (option) => option !== null && option.start === null && (option.any_time === true || (Array.isArray(option.windows) && option.windows.length > 0));
    const names = (line, option) => free(line) && !line.about.length && chooses(option) && line.text === `  ${option.name}`;
    if (rows.length === toChoose.length && rows.every((line, n) => names(line, options[n]))) rows.forEach((line, n) => (line.about = [thingOf(toChoose[n])]));
  }
  // The lengths that the planners choose. Under their heading, one line for each OPTION of
  // the plan whose length the planners choose, in the order of the report as JSON, says
  // how long the plan has it take: the shortest with which it works. Each is about
  // the step that its OPTION is. They are tied only where the heading speaks of as many
  // lengths as the report as JSON holds, the words hold one line for each, the view sent
  // each OPTION with a length that the planners choose, and each line is the length of its
  // OPTION's step in the report as JSON, from its start to its end, and its name. The report
  // and the view name an OPTION alike.
  const chosen = chosenIn(report);
  const overLengths = found.flatMap((line, at) => ([false, true].some((addedUp) => line.text === chosenOver(chosen.length, addedUp)) ? [at] : []));
  if (trip !== null && chosen.length && overLengths.length === 1) {
    const rows = [];
    for (let at = overLengths[0] + 1; at < found.length && found[at].text.startsWith("  "); at += 1) rows.push(found[at]);
    const options = chosen.map((id) => trip.options.find((each) => each.id === id) ?? null);
    // A time of the report as JSON, such as 2027-05-15T07:00:00-05:00[America/Chicago], in
    // seconds: its offset says the instant, and the zone in brackets adds nothing to it.
    const seconds = (moment) => (typeof moment === "string" ? Date.parse(moment.replace(/\[.*\]$/, "")) / 1000 : NaN);
    const steps = report !== null && Array.isArray(report.itinerary) ? report.itinerary : [];
    const takes = (id) => {
      const step = steps.find((each) => each !== null && typeof each === "object" && each.option === id);
      return step === undefined ? NaN : seconds(step.end) - seconds(step.start);
    };
    const shows = (line, option, id) =>
      free(line) && !line.about.length && option !== null && option.length !== null && option.length.controllable === true && Number.isInteger(takes(id)) && line.text === `  ${span(takes(id))} for ${option.name}`;
    if (rows.length === chosen.length && rows.every((line, n) => shows(line, options[n], chosen[n]))) rows.forEach((line, n) => (line.about = [thingOf(chosen[n])]));
  }
  // The last part of a report. Under the heading of the DEADLINEs, a line for each one
  // names its BOOKING or its OFFER right after its time, in the order of the report as
  // JSON, and a line for a BOOKING says first which kind of term starts. Those whose time
  // moves with the plan come next in the report as JSON, and those whose time nobody knows
  // yet last, each under a heading of their own. Under each of two
  // more headings for each kind of term, a line for each BOOKING starts with its id. Up to
  // three lines name the BOOKINGs that state no terms: of neither kind, for cancelling only
  // and for changing only. One line names the OFFERs that state no time of
  // expiry. Each of these lines is about what it names, only where the words under a
  // heading are one line for each entry of the report as JSON, and each names the record
  // of its entry. A line names its record before any name of an OPTION, so a name cannot
  // stand in for it.
  const terms = termsIn(report);
  const last = found.slice(ends);
  // The lines set in under the one line that is this heading: none where it is not there once.
  const setInUnder = (isHeading) => {
    const heads = last.flatMap((line, at) => (isHeading(line.text) ? [at] : []));
    const rows = [];
    for (let at = heads[0] + 1; heads.length === 1 && at < last.length && last[at].text.startsWith("  "); at += 1) rows.push(last[at]);
    return rows;
  };
  const tie = (rows, entries) => {
    if (rows.length === entries.length && rows.every((line, n) => entries[n].names(line.text))) rows.forEach((line, n) => (line.about = [entries[n].about]));
  };
  // A time has no colon with a space after it, so the first one ends the time of the line.
  const afterItsTime = (text) => (text.includes(": ") ? text.slice(text.indexOf(": ") + 2) : "");
  const atItsStart = (id) => ({ names: (text) => text.startsWith(`  ${id}, the BOOKING for `), about: `booking:${id}` });
  const ofDeadline = (each) =>
    each.offer === undefined
      ? { names: (text) => afterItsTime(text).startsWith(`${STARTS[each.kind]}${each.booking}, the BOOKING for `), about: `booking:${each.booking}` }
      : { names: (text) => afterItsTime(text).startsWith(`${each.offer}, the OFFER for `), about: `offer:${each.offer}` };
  const timed = terms.deadlines.filter((each) => each.known !== false);
  tie(setInUnder((text) => DEADLINES.test(text)), timed.map(ofDeadline));
  tie(setInUnder((text) => text === MOVING_DEADLINES), terms.deadlines.filter((each) => each.moves === true).map(ofDeadline));
  tie(setInUnder((text) => text === UNKNOWN_DEADLINES), terms.deadlines.filter((each) => each.known === false && each.moves !== true).map(ofDeadline));
  for (const kind of KINDS_OF_TERMS) {
    tie(setInUnder((text) => text === COSTS_NOW[kind]), terms.now[kind].map(atItsStart));
    tie(setInUnder((text) => text === COSTS_AT_ANY_TIME[kind]), terms.always[kind].map(atItsStart));
  }
  // A BOOKING that states neither kind of terms is named once, for both.
  const neither = terms.none.cancelling.filter((id) => terms.none.changing.includes(id));
  const withNone = [["cancelling or for changing", neither], ...KINDS_OF_TERMS.map((kind) => [kind, terms.none[kind].filter((id) => !neither.includes(id))])];
  for (const [what, ids] of withNone) {
    const none = last.filter((line) => line.text === `No terms for ${what} are stated for ${listed(ids)}.`);
    if (none.length === 1) none[0].about = ids.map((id) => `booking:${id}`);
  }
  const undated = last.filter((line) => line.text === `No time of expiry is stated for ${listed(terms.undated)}.`);
  if (terms.undated.length && undated.length === 1) undated[0].about = terms.undated.map((id) => `offer:${id}`);
  return found;
}

/**
 * What the report states, in its own words, for the parts of the page that say it again, from
 * its lines. For the cases in which the trip works: the line of each case, at the place of the
 * case, and the heading over them where the report lists several. In `under`, at the place of
 * each case: the lines that the report sets under the line of that case. Where the report
 * writes its cases in lists, each part is in the place of a case, and `inList` holds, at the
 * place of each, the heading of its list, or null for a thing that every case holds. For the caps of a
 * plan, in `charged`: what the report says is charged to each cap and what it has left, by
 * the id of the cap. In `records`: what the report says of each record that it lists by its
 * id, in the first line that does so. In `conflict`: the line over the records that rule out
 * every plan, or null. In `warnings`: what it warns of at each step, each line with the "!"
 * that the report marks it with. In `explains`: each line with which the report says what
 * its lines marked "!" mean, and under which condition they come true.
 *
 * `also` holds the paragraphs after the cases or the records that rule out every plan,
 * up to the time now and the DEADLINEs. It leaves out payments still due on BOOKINGs.
 * They stand even if the travelers give up on this plan.
 *
 * In `deadlines`: the DEADLINEs that the report lists in its last part, or null where it
 * lists none. `over` holds what the report says above them, line by line: which time it
 * takes as the time now, and the line over the list. Where the FILE does not state the time
 * now, one line says both. `lines` holds the line of each DEADLINE.
 *
 * A line that is said again is `says`, its words without the space around them, `about`,
 * what the line is about as the page names things, and `inset`, whether the report sets it
 * in. `whole` says that every line which looks like a warning is tied to its step. Where it
 * is false, the warnings here are not all of them.
 *
 * The lists of the FACTs that count a time from a moment that nobody knows yet, of the
 * DECISIONs about when the TRIP starts or ends whose time nobody knows yet, of the WANTs that
 * another replaces, of the DEGREEs OF WANT and the FACTs that are outranked, and of the
 * DECISIONs that are undone, are no part of any of this: they say again what the FILE states,
 * and a plan, a case or a conflict has words of its own. Nor are the ways left, which are
 * about no plan, no case and no conflict.
 */
export function statedIn(all) {
  const texts = all.map((line) => line.text);
  const tied = all.slice(0, waysFrom(texts, apartFrom(texts)));
  const cases = [];
  const under = [];
  const inList = [];
  let list = null; // the heading of the list that the lines are in, where the report writes its cases in lists
  const charged = {};
  const records = {};
  const warnings = [];
  const said = (line) => ({ says: line.text.trim(), about: [...(line.step === null ? [] : [String(line.step)]), ...line.about], inset: line.text.startsWith(" ") });
  let capped = false;
  let last = -1; // the last line of the cases, or of the records that rule out every plan
  for (const [at, line] of tied.entries()) {
    if (LISTED.test(line.text)) list = null;
    if (LIST.test(line.text)) list = line.text;
    if (line.case !== null) cases[line.case] = line.text.trim();
    if (line.case !== null) inList[line.case] = line.text.startsWith("  - ") ? null : list;
    if (line.under !== null) (under[line.under] ??= []).push(said(line));
    if (line.case !== null || line.under !== null) last = at;
    // A warning keeps its mark: the report says what its lines marked "!" mean.
    if (line.warns) (warnings[line.step] ??= []).push({ says: line.text.trim(), about: line.about });
    // A line that lists a record starts with its id, set in.
    if (line.record !== null && !Object.hasOwn(records, line.record) && line.text.startsWith(`  ${line.record}: `)) records[line.record] = line.text.slice(line.record.length + 4);
    // Under "The caps:", and nowhere else, a line states the cap with its limit and its
    // BUDGET, and after the last colon what is charged to it. A line that is not set in ends
    // what is under a heading.
    if (!line.text.startsWith("  ")) capped = line.text === CAPS;
    else if (capped && line.record !== null && line.text.startsWith(`  ${line.record}: at most `)) charged[line.record] = line.text.slice(line.text.lastIndexOf(": ") + 2);
  }
  const heading = tied.find((line) => CASES.test(line.text) || LISTED.test(line.text));
  // The line over the records that rule out every plan: the lines under it name them.
  const over = tied.findIndex((line, at) => CONFLICT.test(line.text) && at + 1 < tied.length && tied[at + 1].record !== null);
  if (over >= 0) for (last = over; last + 1 < tied.length && tied[last + 1].record !== null; last += 1);
  // Lines in paragraphs: each paragraph is the list of its lines, and a blank line ends one.
  const paragraphs = (lines) => {
    const out = [];
    let more = false; // whether the line before this one is of the same paragraph
    for (const line of lines) {
      if (line.text.trim() !== "" && !more) out.push([]);
      more = line.text.trim() !== "";
      if (more) out[out.length - 1].push(said(line));
    }
    return out;
  };
  // What the report says after the line of its answer and before its cases, or before the
  // records that rule out every plan: the plain reason, where it gives one.
  const opens = tied.findIndex((line, at) => line.case !== null || line === heading || at === over);
  const first = paragraphs(last < 0 || opens < 0 ? [] : tied.slice(1, opens));
  // The last part of a report is about the time now and what cancelling costs: it says
  // nothing more of a case, or of the records that rule out every plan.
  const ends = termsFrom(tied.map((line) => line.text));
  const also = paragraphs(last < 0 ? [] : tied.slice(last + 1, ends)).filter((group) => group[0].says !== OUTSTANDING);
  const whole = tied.every((line) => line.warns || !WARNING.test(line.text));
  const explains = tied.flatMap((line) => (line.text.startsWith(EXPLAINS) ? [line.text] : []));
  // The DEADLINEs are under their one heading in the last part of the report, set in, and
  // those whose time moves with the plan and those whose time nobody knows yet under one of
  // their own each. The line that opens that part
  // says which time the report takes as the time now.
  const setIn = (isHeading) => {
    const heads = tied.flatMap((line, at) => (at >= ends && isHeading(line.text) ? [at] : []));
    const rows = [];
    for (let at = heads[0] + 1; heads.length === 1 && at < tied.length && tied[at].text.startsWith("  "); at += 1) rows.push(said(tied[at]));
    return heads.length === 1 ? { over: tied[heads[0]].text, rows } : null;
  };
  const lists = [setIn((text) => DEADLINES.test(text)), setIn((text) => text === MOVING_DEADLINES), setIn((text) => text === UNKNOWN_DEADLINES)].filter((each) => each !== null);
  const deadlines = lists.length ? { over: [...new Set([tied[ends].text, ...lists.map((each) => each.over)])], lines: lists.flatMap((each) => each.rows) } : null;
  return { heading: cases.length > 1 && heading !== undefined ? heading.text : null, cases, under, inList, first, also, charged, records, conflict: over < 0 ? null : tied[over].text, warnings, explains, whole, deadlines };
}

/**
 * What the report warns of at each step, in its own words, from the lines of the report: a list
 * for each step that has a warning, at the place of that step.
 */
export function warningsOf(tied) {
  const warnings = [];
  for (const line of tied) {
    if (line.warns) (warnings[line.step] ??= []).push(line.text.replace(WARNING, ""));
  }
  return warnings;
}
