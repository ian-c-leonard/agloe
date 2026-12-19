// What a report names, for the parts of the page that mark it. There is no page in here, so
// the tests run this as it is.
//
// A report on a TRIP that cannot work names the FACTs, WANTs and DECISIONs that rule out every
// plan. A report on a TRIP that depends on what the FILE does not say names, for each case in
// which the trip works, the things that the case needs. A report that shows a plan names who
// meets what each OPTION of the plan requires, which right each PERSON uses, and where each
// OBJECT is. Each part of the page marks what it shows of those. Nothing here judges a TRIP: it reads what the report as JSON already holds.

/** How a name ends where the page shows its id after it. */
const WITH_AN_ID = / \([a-z0-9]+(-[a-z0-9]+)*\)$/;
/**
 * What a page shows nothing for, as the view tells it where it says which names look alike:
 * the characters that Unicode calls default ignorable, such as a soft hyphen or a mark of
 * direction, and the format characters.
 */
const UNSEEN = /[\p{Default_Ignorable_Code_Point}\p{Cf}]/gu;

/**
 * A name as the page shows it, for a list that "or" joins: in quotation marks where it holds
 * that word, as the report puts it, so that it reads as one name. It holds the word where a
 * page shows it so: a character that a page shows nothing for does not hide the word, and
 * does not part it from its neighbour. The view sends a name in quotation marks already
 * where it could be taken for something else, and with its id after it where another name
 * looks like it. The quotation marks go on before the id, around the spelling of the FILE.
 */
export function either(name) {
  return apart(name, (seen) => seen.split(/\s+/).includes("or"));
}

/**
 * A name as the page shows it, in quotation marks where it could be taken for a word of the
 * sentence around it: where `misleads` says so of the name as a page shows it, in small
 * letters. A name that is in quotation marks already stays as it is.
 */
export function apart(name, misleads) {
  if (name.startsWith('"')) return name;
  const id = name.match(WITH_AN_ID);
  const bare = id === null ? name : name.slice(0, id.index);
  if (!misleads(bare.normalize("NFKC").replace(UNSEEN, "").toLowerCase())) return name;
  return `"${bare.replace(/\\/g, "\\\\")}"${id === null ? "" : id[0]}`;
}

/**
 * The name of a PERSON in a sentence about who takes part: in quotation marks where it is the
 * word that the page has for no PERSON at all. A PERSON can be called nobody.
 */
export function someone(name) {
  return apart(name, (seen) => seen === "nobody");
}

/** Names as a sentence joins them: Alex, Sam and Jo. `last` is the word before the last one. */
export function listed(names, last = "and") {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} ${last} ${names[names.length - 1]}`;
}

/** When someone else stated the holder's answer, say who. Only name answers shown here. */
export function statedFor(want, name, omitted = []) {
  return Object.entries(want.stated_by)
    .filter(([person]) => !omitted.includes(person))
    .map(([person, by]) => `${name(by)} stated this for ${name(person)}.`);
}

/** Who wants or wants to avoid what the WANT names, as the FILE states it. */
export function heldBy(want, name) {
  const said = [];
  if (want.musts.length) said.push(`A must for ${listed(want.musts.map(name))}.`);
  if (want.must_nots.length) said.push(`A must-not for ${listed(want.must_nots.map(name))}.`);
  if (want.likes.length) said.push(`A like for ${listed(want.likes.map(name))}.`);
  if (want.dislikes.length) said.push(`A dislike for ${listed(want.dislikes.map(name))}.`);
  return said;
}

/**
 * The ids of the records that a report names as ruling out every plan. Only a report on a TRIP
 * that cannot work names any.
 */
export function ruledOut(report) {
  const named = report !== null && typeof report === "object" && report.answer === "INFEASIBLE" && Array.isArray(report.conflict) ? report.conflict : [];
  return new Set(named.filter((id) => typeof id === "string"));
}

/** What a part of the page says of the records of one thing that the report names so. */
export function findsOf(clash) {
  return clash.length ? `The report names ${listed(clash)} among what rules out every plan.` : null;
}

/**
 * The cases of a report that writes them as all of some things plus one entry of each of
 * some lists: what every case holds, in `all_of`, the lists, in `one_from_each`, each entry
 * with what it `needs` and its `plan`, where it has one, and in `plan` the plan where it is
 * the same for every case. Only a report with the answer UNDETERMINED writes its cases so. A
 * report that holds anything else there holds none.
 */
export function listsIn(report) {
  const listed = report !== null && typeof report === "object" && report.answer === "UNDETERMINED" ? report.missing_in_lists : null;
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const isNeeds = (needs) => Array.isArray(needs) && needs.every(isRecord);
  const isEntry = (entry) => isRecord(entry) && isNeeds(entry.needs) && entry.needs.length > 0 && (entry.plan === undefined || isRecord(entry.plan));
  const isList = (entries) => Array.isArray(entries) && entries.length > 1 && entries.every(isEntry);
  if (!isRecord(listed) || !isNeeds(listed.all_of) || !Array.isArray(listed.one_from_each) || !listed.one_from_each.length) return null;
  if (!listed.one_from_each.every(isList) || (listed.plan !== undefined && !isRecord(listed.plan))) return null;
  return listed;
}

/**
 * The cases in which a report says the trip works, where the trip depends on what the FILE
 * does not say: for each case, the list of the things that it needs. Only a report with the
 * answer UNDETERMINED holds any. Each case needs one thing at least, and a list that is not of
 * that shape is none.
 *
 * A report that writes its cases in lists is read by its parts, each in place of a case: each
 * thing that every case holds, as a part of its own, and then each entry of each list, in
 * their order. A part is said on a line of its own, as a case is, and each thing that a case
 * needs is in a part. So whatever the parts name, some case names, and the other way round.
 */
export function casesIn(report) {
  const listed = listsIn(report);
  if (listed !== null) return [...listed.all_of.map((need) => [need]), ...listed.one_from_each.flatMap((entries) => entries.map((entry) => entry.needs))];
  const missing = report !== null && typeof report === "object" && report.answer === "UNDETERMINED" ? report.missing : null;
  const isNeed = (need) => need !== null && typeof need === "object" && !Array.isArray(need);
  const isCase = (needs) => Array.isArray(needs) && needs.length > 0 && needs.every(isNeed);
  return Array.isArray(missing) && missing.every(isCase) ? missing : [];
}

/**
 * The one plan that a report gives for each case in which the trip works, in `each`, at the
 * place of the case. Only a report with one plan for each of its cases holds any. A report
 * that writes its cases in lists gives a plan to each entry of the first list, where the
 * plans differ from case to case: `each` holds them at the place of each part, with null for
 * the parts that have none. Where the plan is the same for every case, the report gives it
 * once, and it is in `every`. Null: there is none such.
 */
export function plansIn(report) {
  const cases = casesIn(report);
  const listed = listsIn(report);
  if (listed === null) return { each: cases.length && Array.isArray(report.plans) && report.plans.length === cases.length ? report.plans : [], every: null };
  const each = [...listed.all_of.map(() => null), ...listed.one_from_each.flatMap((entries) => entries.map((entry) => entry.plan ?? null))];
  return { each: each.some((plan) => plan !== null) ? each : [], every: listed.plan ?? null };
}

/**
 * What the OPTIONs of a plan require, and who meets it, as a report states it: for each
 * requirement its OPTION, its CAPABILITY and the PERSONs who meet it. Only a report that shows
 * a plan holds any, and a list that is not of that shape is none.
 */
export function requirementsIn(report) {
  const stated = report !== null && typeof report === "object" && report.answer === "FEASIBLE" ? report.requirements : null;
  const isText = (id) => typeof id === "string";
  const isOne = (each) => each !== null && typeof each === "object" && isText(each.option) && isText(each.capability) && Array.isArray(each.persons) && each.persons.every(isText);
  return Array.isArray(stated) && stated.every(isOne) ? stated : [];
}

/**
 * Which right each PERSON uses for each OPTION of a plan, as a report states it: for each use
 * its OPTION, its PERSON, and the BOOKING or the OFFER that gives the right (`by`). Only a
 * report that shows a plan holds any, and a step that states none in that shape has none.
 */
export function usesIn(report) {
  const steps = report !== null && typeof report === "object" && report.answer === "FEASIBLE" && Array.isArray(report.itinerary) ? report.itinerary : [];
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  return steps.flatMap((step) => {
    if (!isRecord(step) || typeof step.option !== "string" || !isRecord(step.rights)) return [];
    return Object.entries(step.rights).flatMap(([person, by]) => (typeof by === "string" ? [{ option: step.option, person, by }] : []));
  });
}

/**
 * The places that a plan still buys, as a report states them: for each its OPTION, its OFFER,
 * and whether somebody buys it only if the OPTION turns out to need a right. A place that
 * covers an OBJECT comes with its `objects`. Only a report
 * that shows a plan holds any, and a list that is not of that shape is none.
 */
export function toBuyIn(report) {
  const stated = report !== null && typeof report === "object" && report.answer === "FEASIBLE" ? report.to_buy : null;
  const isOne = (each) => each !== null && typeof each === "object" && typeof each.option === "string" && typeof each.offer === "string";
  return Array.isArray(stated) && stated.every(isOne) ? stated : [];
}

/** The OFFERs that have expired by the time now that the FILE states, as the view sends them. */
export function expiredIn(trip) {
  return new Set(trip.rights.flatMap((each) => each.offers.filter((offer) => offer.expired === true).map((offer) => offer.id)));
}

/** These OFFERs by their ids, each marked where it has expired, as the report marks it. */
export function withExpired(offers, expired) {
  return offers.map((id) => (expired.has(id) ? `${id} (expired)` : id));
}

/** The two kinds of terms that a BOOKING states, in the order a report names them. */
export const KINDS_OF_TERMS = ["cancelling", "changing"];

/**
 * What a report says that cancelling and changing cost at the time now, for each kind of
 * terms: the BOOKINGs by their ids, each with its `costs` (amounts, an empty list for
 * nothing, null where the FILE states none), whether the seller accepts none (`refused`),
 * and whether nobody knows yet which term holds (`unknown`). Only a report on a FILE that states the time now holds any. A list that is not of that
 * shape is none.
 */
export function costsNowIn(report) {
  const stated = report !== null && typeof report === "object" ? report : {};
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const isMoney = (each) => isRecord(each) && typeof each.amount === "string" && typeof each.currency === "string";
  const isRow = (each) => isRecord(each) && typeof each.booking === "string" && (each.costs === null || (Array.isArray(each.costs) && each.costs.every(isMoney)));
  return Object.fromEntries(
    KINDS_OF_TERMS.map((kind) => {
      const rows = stated[`${kind}_now`];
      const read = Array.isArray(rows) && rows.every(isRow) ? rows : [];
      return [kind, new Map(read.map((row) => [row.booking, { costs: row.costs, refused: row.accepted === false, unknown: row.term_known === false, moves: row.term_moves === true }]))];
    }),
  );
}

/**
 * What a report says in its last part, by BOOKING and by OFFER. `deadlines` holds each
 * DEADLINE in the report's order: the `booking` whose term starts, with the `kind` of the
 * term, "cancelling" or "changing", or the `offer` that expires or goes on sale, whether
 * that time `moves` with the plan, and whether its time is `known`: one that moves is not. `now` and `always` hold,
 * for each kind of term, the BOOKINGs whose cost the report states for the time now and for
 * any time, and `none` those that state no terms of that kind. `undated` holds the OFFERs
 * that state no time of expiry. A list that is not of that shape is none.
 */
export function termsIn(report) {
  const stated = report !== null && typeof report === "object" ? report : {};
  const isRecord = (each) => each !== null && typeof each === "object";
  const bookings = (list) => (Array.isArray(list) && list.every((each) => isRecord(each) && typeof each.booking === "string") ? list.map((each) => each.booking) : []);
  const ids = (list) => (Array.isArray(list) && list.every((id) => typeof id === "string") ? list : []);
  // A DEADLINE of each kind names its own record and not the other.
  // An OFFER has two: when it goes on sale, and when it expires.
  const ofAnOffer = (each) => each.kind === "expiry" || each.kind === "opening";
  const isDeadline = (each) => isRecord(each) && (ofAnOffer(each) ? typeof each.offer === "string" && each.booking === undefined : KINDS_OF_TERMS.includes(each.kind) && typeof each.booking === "string" && each.offer === undefined);
  const deadlines = Array.isArray(stated.deadlines) && stated.deadlines.every(isDeadline) ? stated.deadlines.map((each) => (ofAnOffer(each) ? { offer: each.offer, known: each.at !== null, moves: each.moves === true } : { booking: each.booking, kind: each.kind, known: each.at !== null, moves: each.moves === true })) : [];
  const byKind = (read) => Object.fromEntries(KINDS_OF_TERMS.map((kind) => [kind, read(kind)]));
  return {
    deadlines,
    now: byKind((kind) => bookings(stated[`${kind}_now`])),
    always: byKind((kind) => bookings(stated[`${kind}_at_any_time`])),
    none: byKind((kind) => ids(stated[`no_terms_for_${kind}`])),
    undated: ids(stated.no_expiry_stated),
  };
}

/**
 * The OFFERs that somebody buys a place of in the one plan that a report gives for each case
 * in which the trip works: in `each`, a list for each case, at the place of the case, and in
 * `every`, the list for the plan for every case, or null. Only a report with one plan for each
 * of its cases holds any. `plansIn` says where the plans are.
 */
export function boughtIn(report) {
  return eachPlan(report, (plan) => (Array.isArray(plan.buys) && plan.buys.every((buy) => isRecord(buy) && typeof buy.offer === "string") ? [...new Set(plan.buys.map((buy) => buy.offer))] : null));
}

const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);

/**
 * What `read` finds in the one plan that a report gives for each case, at the place of the
 * case, as `plansIn` places them: nothing for a part with no plan. `every` is what it finds in
 * the plan for every case, or null. `read` gives null for a plan that is not of its shape,
 * and then the report has none of it: `each` is empty and `every` is null.
 */
function eachPlan(report, read) {
  const plans = plansIn(report);
  const each = plans.each.map((plan) => (plan === null ? [] : isRecord(plan) ? read(plan) : null));
  const every = plans.every === null ? null : read(plans.every);
  return each.includes(null) ? { each: [], every: null } : { each, every };
}

/**
 * The DECISIONs that a report as JSON lists as undone, in its order: the `decision` that is
 * undone, the one that it is undone `by`, whether that one `replaces` it, and `why`, the
 * reason, which is null where none is stated. A list that holds anything but records is none.
 * What a record holds is not checked here: lines.js compares it with the words of the report
 * and with what the view sent.
 */
export function undoneIn(report) {
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const listed = isRecord(report) && Array.isArray(report.undone) ? report.undone : [];
  return listed.every(isRecord) ? listed.map(({ decision, by, replaces, why }) => ({ decision, by, replaces, why })) : [];
}

/**
 * The WANTs in words only that a report as JSON lists under `in_words`, in its order: the id
 * of each WANT. A list that holds anything but records with an id is none. lines.js ties each
 * line of that list in words to its WANT, one line to an entry.
 */
export function inWordsIn(report) {
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const listed = isRecord(report) && Array.isArray(report.in_words) ? report.in_words : [];
  return listed.every((each) => isRecord(each) && typeof each.want === "string") ? listed.map((each) => each.want) : [];
}

/**
 * The ways left that a report as JSON lists, each list in its order: in `wants`, the id of
 * each WANT; in `travel`, the two PLACEs of each, `origin` and `destination`; in `rights`, the
 * id of each OPTION; in `offers`, the id of each OFFER whose terms for a place once bought the
 * report states, under `offer_terms`. A list that holds anything but records with ids is none. lines.js ties
 * each line of the ways left to these, one line to an entry.
 */
export function waysLeftIn(report) {
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const found = isRecord(report) && isRecord(report.ways_left) ? report.ways_left : {};
  const listOf = (list, keys) => (Array.isArray(list) && list.every((each) => isRecord(each) && keys.every((key) => typeof each[key] === "string")) ? list : []);
  return {
    wants: listOf(found.wants, ["want"]).map((each) => each.want),
    travel: listOf(found.travel, ["origin", "destination"]).map(({ origin, destination }) => ({ origin, destination })),
    rights: listOf(found.rights, ["option"]).map((each) => each.option),
    offers: listOf(isRecord(report) ? report.offer_terms : null, ["offer"]).map((each) => each.offer),
  };
}

/**
 * The reason for which a DECISION is undone, as it follows a sentence that says so. It is
 * what a person wrote, so it is in quotation marks, as JSON writes a string and as the report
 * writes it: nothing in it reads as the page's own words. Nothing where none is stated.
 */
export function whyOf(undone) {
  return undone.why === null ? "" : ` Why: ${JSON.stringify(undone.why)}`;
}

/**
 * The OPTIONs of the plan that a report shows whose start the planners choose and nobody has
 * chosen yet, by their ids, in the report's order. The plan shows each at the time that a
 * fixed rule gives. What the list holds is not checked here: lines.js looks each one up
 * among the OPTIONs that the view sent.
 */
export function startsToChooseIn(report) {
  return report !== null && typeof report === "object" && Array.isArray(report.starts_to_choose) ? report.starts_to_choose : [];
}

/**
 * The OPTIONs of the plan that a report shows whose length the planners choose, by their
 * ids, in the report's order. The plan has each take the shortest length with which it
 * works. What the list holds is not checked here: lines.js looks each one up among the
 * OPTIONs that the view sent.
 */
export function chosenIn(report) {
  return report !== null && typeof report === "object" && Array.isArray(report.controllable) ? report.controllable : [];
}

/**
 * The BETs that a report warns of under each case in which the trip works: a list for each
 * case, at the place of the case, in the report's order. A BET has the `option` whose length
 * or cutoff it turns on, the OPTION that the place is for (`place`), the `offer` that the
 * plan takes the place from, what a longer length keeps the PERSON from (`clash`: the id of
 * a `lock` or of a `want`, or null for the OPTION alone), and the OFFERs of the places that
 * the report counts as bought by then (`bought`). A list that is not of that shape is none.
 */
export function betsIn(report) {
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const isClash = (each) => each === null || (isRecord(each) && (typeof each.lock === "string") !== (typeof each.want === "string"));
  const isBet = (each) =>
    isRecord(each) &&
    typeof each.option === "string" &&
    typeof each.offer === "string" &&
    isClash(each.clashes_with) &&
    Array.isArray(each.bought_by_then) &&
    each.bought_by_then.every((place) => isRecord(place) && typeof place.offer === "string");
  return casesIn(report).map((needed) =>
    needed.flatMap((entry) => {
      const bets = isRecord(entry) && Array.isArray(entry.bets) && entry.bets.every(isBet) && typeof entry.option === "string" ? entry.bets : [];
      return bets.map((bet) => ({
        option: entry.option,
        place: bet.option,
        offer: bet.offer,
        clash: bet.clashes_with === null ? null : typeof bet.clashes_with.lock === "string" ? { lock: bet.clashes_with.lock } : { want: bet.clashes_with.want },
        bought: [...new Set(bet.bought_by_then.map((place) => place.offer))],
      }));
    }),
  );
}

/**
 * The caps that a report states under the one plan that it gives for each case in which the
 * trip works: in `each`, a list of their ids for each case, at the place of the case, and in
 * `every`, the list for the plan for every case, or null. Only a report with one plan for
 * each of its cases holds any. `plansIn` says where the plans are.
 */
export function cappedIn(report) {
  return eachPlan(report, (plan) => (Array.isArray(plan.caps) && plan.caps.every((row) => isRecord(row) && typeof row.cap === "string") ? plan.caps.map((row) => row.cap) : null));
}

/** The OPTIONs that a list in one of those things names, each in a record of its own. */
function namedIn(list) {
  return Array.isArray(list) ? list.filter((each) => each !== null && typeof each === "object").map((each) => each.option).filter((id) => typeof id === "string") : [];
}

/**
 * The OPTIONs that an OBJECT has to be at hand for, in one of those things, or those that it
 * has to stay out of: give it "requires" for the first, and "refuses" for the second.
 */
export function atHandFor(need, check) {
  const mine = Array.isArray(need.at_hand_for) ? need.at_hand_for.filter((each) => each !== null && typeof each === "object" && each.check === check) : [];
  return namedIn(mine);
}

/**
 * The OPTIONs that one of those things names: its own, each that somebody has to buy a place
 * for, each that an OBJECT has to be at hand for, and each that it has to stay out of.
 */
export function optionsOf(need) {
  return [...(typeof need.option === "string" ? [need.option] : []), ...namedIn(need.buys), ...namedIn(need.at_hand_for)];
}

/**
 * The OBJECTs that somebody takes at each OPTION of a plan, and those that are carried in it,
 * as a report states it: for each such OPTION its id, the ids of the OBJECTs that somebody
 * takes there (`objects`) and the ids of those that are carried in it (`carried`), each in
 * the report's order. Only a report that shows a plan holds any.
 */
export function takenIn(report) {
  const steps = report !== null && typeof report === "object" && report.answer === "FEASIBLE" && Array.isArray(report.itinerary) ? report.itinerary : [];
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  return steps.flatMap((step) => {
    if (!isRecord(step) || typeof step.option !== "string") return [];
    const objects = isRecord(step.hands_over) ? Object.keys(step.hands_over) : [];
    const carried = Array.isArray(step.carries) && step.carries.every((id) => typeof id === "string") ? step.carries : [];
    return objects.length || carried.length ? [{ option: step.option, objects, carried }] : [];
  });
}

/**
 * The OBJECTs that would not be at hand at each OPTION of a plan if the uncertain parts took
 * their longest, as a report states it: for each such OPTION its id and the ids of those
 * OBJECTs, each once, in the report's order. Only a report that shows a plan holds any.
 */
export function notAtHandIn(report) {
  const found = report !== null && typeof report === "object" && report.answer === "FEASIBLE" && Array.isArray(report.at_worst) ? report.at_worst : [];
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const late = new Map();
  for (const each of found) {
    if (!isRecord(each) || typeof each.option !== "string" || typeof each.object !== "string") continue;
    if (typeof each.constraint !== "string" || !each.constraint.startsWith("Each OBJECT is at hand")) continue;
    if (!late.has(each.option)) late.set(each.option, []);
    if (!late.get(each.option).includes(each.object)) late.get(each.option).push(each.object);
  }
  return [...late].map(([option, objects]) => ({ option, objects }));
}

/**
 * Where each OBJECT is in a plan, as a report states it: for each OBJECT its id, and the
 * OPTIONs that the report says require it or refuse it, one for each line that the report in
 * words has under the OBJECT. Those lines go in the order of the steps of the plan, and an
 * OPTION that requires the OBJECT and refuses it has the line about requiring first. Only a
 * report that shows a plan holds any, and a list that is not of that shape is none. So is one
 * that names an OPTION that the plan does not hold: its lines have no order.
 */
export function objectsIn(report) {
  const stated = report !== null && typeof report === "object" && report.answer === "FEASIBLE" ? report.objects : null;
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const isBy = (list) => Array.isArray(list) && list.every((by) => isRecord(by) && typeof by.option === "string");
  const isOne = (each) => isRecord(each) && typeof each.object === "string" && isBy(each.required_by) && isBy(each.refused_by);
  if (!Array.isArray(stated) || !stated.every(isOne)) return [];
  const steps = Array.isArray(report.itinerary) ? report.itinerary.map((step) => (isRecord(step) && typeof step.option === "string" ? step.option : null)) : [];
  const things = stated.map((each) => {
    // An OPTION that needs a right for the OBJECT, or might, has its line after those two.
    const covered = isBy(each.covered_in) ? each.covered_in : [];
    // It names the BOOKING that covers the OBJECT, or the OFFER that the OBJECT takes a
    // place of.
    const booked = (by) => (typeof by.booking === "string" ? by.booking : null);
    const offered = (by) => (typeof by.offer === "string" ? by.offer : null);
    const checks = [
      ...each.required_by.map((by) => [steps.indexOf(by.option), 0, by.option, null, null]),
      ...each.refused_by.map((by) => [steps.indexOf(by.option), 1, by.option, null, null]),
      ...covered.map((by) => [steps.indexOf(by.option), 2, by.option, booked(by), offered(by)]),
    ];
    checks.sort((one, other) => one[0] - other[0] || one[1] - other[1]);
    return {
      object: each.object,
      options: checks.map(([, , option]) => option),
      bookings: checks.map(([, , , booking]) => booking),
      offers: checks.map(([, , , , offer]) => offer),
      placed: checks.every(([at]) => at >= 0),
    };
  });
  return things.every((each) => each.placed) ? things.map(({ object, options, bookings, offers }) => ({ object, options, bookings, offers })) : [];
}

/**
 * Where a report on a plan has each OBJECT, as the report as JSON holds it: for each `object`,
 * its `stays` from the start of the TRIP on, and its `uses`, the OPTIONs of the plan that
 * require it or might. `refusals` holds the OPTIONs of the plan that refuse it or might, each
 * as a use is. A stay has `where` the OBJECT is, or each place it might be: each with
 * a `person`, at a `place` or in an `option`, and a `place` of null is somewhere the FILE
 * does not name. `since` is the OPTION from whose start it is there, and `how`
 * says what that OPTION did, and both are null from the start of the TRIP. Where `how` is
 * "arrived", the OBJECT was in that OPTION, or might have been, and is there from its end. A use has its
 * `option`, whether a FACT says that the OPTION requires the OBJECT (`stated`), and `where`
 * the OBJECT is just before the OPTION starts. `covers` holds the OPTIONs of the plan that
 * need a right for the OBJECT, or might, where the OBJECT is there: each as a use is, with
 * the `booking` that covers the OBJECT, or the `offer` that the OBJECT takes a place of
 * where no BOOKING covers it. Only a report that shows a plan holds any, and
 * a list that is not of that shape is none.
 */
export function carriedIn(report) {
  const stated = report !== null && typeof report === "object" && report.answer === "FEASIBLE" ? report.objects : null;
  const isRecord = (each) => each !== null && typeof each === "object" && !Array.isArray(each);
  const kinds = (each) => [typeof each.person === "string", typeof each.place === "string" || each.place === null, typeof each.option === "string"];
  const isWhere = (list) => Array.isArray(list) && list.length > 0 && list.every((each) => isRecord(each) && kinds(each).filter(Boolean).length === 1);
  const isStay = (each) => isRecord(each) && isWhere(each.where) && (typeof each.since === "string" ? typeof each.how === "string" : each.since === null && each.how === null);
  const isUse = (each) => isRecord(each) && typeof each.option === "string" && typeof each.stated === "boolean" && isWhere(each.where);
  const areUses = (list) => Array.isArray(list) && list.every(isUse);
  // Where an OPTION needs a right for the OBJECT, or might, and the OBJECT is there: a use
  // with the `booking` that covers it, or with the `offer` that it takes a place of.
  const areCovers = (list) => list === undefined || (areUses(list) && list.every((use) => typeof use.booking === "string" || typeof use.offer === "string"));
  const isOne = (each) => isRecord(each) && typeof each.object === "string" && Array.isArray(each.path) && each.path.every(isStay) && areUses(each.required_by) && areUses(each.refused_by) && areCovers(each.covered_in);
  return Array.isArray(stated) && stated.every(isOne) ? stated.map((each) => ({ object: each.object, stays: each.path, uses: each.required_by, refusals: each.refused_by, covers: each.covered_in ?? [] })) : [];
}

/**
 * The OBJECTs that take places of OFFERs in one set of OPTIONs or in another, as a report
 * states them for the plan it shows: each with its `object` and its `options`, a list for
 * each set. Such an OBJECT is in one place at a time, and nobody knows where, so it takes
 * the places of one set and never of two. Only a report that shows a plan holds any, and a
 * list that is not of that shape is none.
 */
export function togetherIn(report) {
  const stated = report !== null && typeof report === "object" && report.answer === "FEASIBLE" ? report.places_together : null;
  const isSet = (some) => Array.isArray(some) && some.length > 0 && some.every((id) => typeof id === "string");
  const isOne = (each) => each !== null && typeof each === "object" && !Array.isArray(each) && typeof each.object === "string" && Array.isArray(each.options) && each.options.length > 1 && each.options.every(isSet);
  return Array.isArray(stated) && stated.every(isOne) ? stated : [];
}

/**
 * The OBJECTs that take places in one set of OPTIONs or in another in the one plan that a
 * report gives for each case in which the trip works: in `each`, a list of their ids for each
 * case, at the place of the case, and in `every`, the list for the plan for every case, or
 * null. Only a report with one plan for each of its cases holds any. `plansIn` says where the
 * plans are.
 */
export function togetherInPlans(report) {
  const named = (plan) => (Array.isArray(plan.places_together) && plan.places_together.every((each) => isRecord(each) && typeof each.object === "string") ? plan.places_together : []);
  return eachPlan(report, (plan) => named(plan).map((each) => each.object));
}

/** The cases that need something for which `about` says yes, as their places among the cases. */
export function casesAbout(needed, about) {
  return needed.flatMap((needs, at) => (needs.some(about) ? [at] : []));
}

/**
 * What a part of the page marks of the things that it shows, by a report and by the words of
 * the report for its cases, as lines.js finds them: give it the `records` of a thing, what
 * says that a need of a case is `about` the thing, and what to say `otherwise`, where the
 * page has no words for a case. `clash` holds the records that the report names as ruling out
 * every plan, and `finds` says so. `cases` holds the cases that name the thing, as their
 * places among the cases, and `asks` holds what the report says of them.
 */
export function marksBy(report, stated) {
  const ruled = ruledOut(report);
  const needed = casesIn(report);
  return (records, about, otherwise) => {
    const clash = records.filter((id) => ruled.has(id));
    const cases = casesAbout(needed, about);
    return { records, clash, finds: findsOf(clash), cases, asks: saidOf(cases, stated, otherwise) };
  };
}

/**
 * What the report says of these cases, in its own lines: the line of the one case, or the
 * heading of the list and the line of each of these. Where the report writes its cases in
 * lists, these are parts of them, and a part that is an entry of a list comes after the
 * heading of that list. `stated` holds those words, as lines.js finds them. Where the page has
 * no words for one of the cases, this says `otherwise`.
 */
export function saidOf(cases, stated, otherwise) {
  const known = stated !== null && typeof stated === "object";
  const words = known && Array.isArray(stated.cases) ? stated.cases : [];
  const heading = known && typeof stated.heading === "string" ? stated.heading : null;
  const inList = known && Array.isArray(stated.inList) ? stated.inList : [];
  const said = cases.map((at) => (typeof words[at] === "string" ? words[at] : null));
  if (!said.length) return [];
  if (said.includes(null)) return [otherwise];
  if (heading === null) return said;
  // A part of cases written in lists comes after the heading of its list, said once.
  const lines = [heading];
  let list = null;
  cases.forEach((at, n) => {
    const head = typeof inList[at] === "string" ? inList[at] : null;
    if (head !== null && head !== list) lines.push(head);
    list = head;
    lines.push(said[n]);
  });
  return lines;
}
