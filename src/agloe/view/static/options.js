// Every OPTION of a FILE, as the page shows it. There is no page in here, so the tests run this
// as it is.
//
// The view sends each OPTION with what the FILE says of it: where it is, when it starts, how
// long it takes, how early people must be there, whether they need a right to take part, and
// whom a LOCK names for it. This puts that
// in words, as the report words it, and says plainly what the FILE does not say. Where the
// report shows a plan, it says who takes part in the OPTION in that plan. It marks what the
// report names: the records that rule out every plan, and the cases in which a trip that
// depends on something works.
//
// Nothing here judges a TRIP. An OPTION that no LOCK names and no plan uses is shown like any
// other: it is in the FILE.

import { listed, marksBy, optionsOf, someone, whyOf } from "./named.js";
import { clock, clocksOf, dateName, lasts, span } from "./times.js";
import { needsARight, whoIsIn } from "./who.js";

/** How the FILE counts a time from another moment, after the time: " (2 h before Flight home starts)", or nothing where it states the time itself. */
const countedOf = (counted) => (counted === null ? "" : ` (${counted})`);
/** Whether two times that the view sends are one time: the same on the clock, with the same offset and zone. */
const sameTime = (one, other) => one !== null && other !== null && one.at === other.at && one.offset === other.offset && one.zone === other.zone;

/**
 * One window of an OPTION, as the report words it: "starts no earlier than 10:00 am on
 * Saturday 15 May 2027 and no later than 4:00 pm and is over by 5:00 pm". The day comes
 * once, with the first time, and with a later time only where it is on another day. A time
 * that the FILE counts from another moment gives its day, and how the FILE counts it. A time
 * that moves with the plan has no time here, and is said as the FILE counts it.
 */
function windowOf(window, counted) {
  // A window whose earliest and latest start are one time starts at it.
  if (window.earliest !== null && counted.earliest === null && counted.latest === null && sameTime(window.earliest, window.latest)) {
    const when = `starts at ${clock(window.earliest)} on ${dateName(window.earliest.at)}`;
    if (counted.ends_by !== null) return `${when} and is over by ${window.ends_by === null ? counted.ends_by : `${clock(window.ends_by)} on ${dateName(window.ends_by.at)}${countedOf(counted.ends_by)}`}`;
    return window.ends_by === null ? when : `${when} and is over by ${clock(window.ends_by, window.earliest)}`;
  }
  const times = [["no earlier than", window.earliest, counted.earliest], ["no later than", window.latest, counted.latest], ["over by", window.ends_by, counted.ends_by]].filter(([, at, counts]) => at !== null || counts !== null);
  const plain = times.filter(([, , counts]) => counts === null);
  const first = plain.length ? plain[0][1] : null;
  const timeOf = (at, counts) => (at === null ? counts : counts !== null || at === first ? `${clock(at)} on ${dateName(at.at)}${countedOf(counts)}` : clock(at, first));
  const said = times.map(([words, at, counts]) => `${words} ${timeOf(at, counts)}`);
  const starts = said.filter((each) => !each.startsWith("over by"));
  const over = said.filter((each) => each.startsWith("over by")).map((each) => `is ${each}`);
  return [...(starts.length ? [`starts ${starts.join(" and ")}`] : []), ...over].join(" and ");
}

/**
 * When an OPTION starts, as far as the FILE says. A start that is tied to another's is given
 * by each plan that has the other: `names` gives the name of each OPTION by its id.
 */
function whenOf(option, names) {
  if (option.start !== null) return `Starts at ${clock(option.start)} on ${dateName(option.start.at)}${countedOf(option.start_counted)}.`;
  if (option.tied !== null) return `${option.tied.ends ? "Ends" : "Starts"} ${option.tied.counted}, in each plan with ${names.get(option.tied.of)}. In any other, the FILE does not say when it starts.`;
  // A window that the FILE writes once and that repeats is said once, with how often it
  // comes again and its last copy.
  const windows = [];
  option.windows.forEach((window, at) => {
    const again = option.windows_again[at];
    if (again !== null && again.copy > 0) return;
    let words = windowOf(window, option.windows_counted[at]);
    if (again !== null && again.copies > 1) {
      const last = option.windows[at + again.copies - 1];
      words += `, and again every ${again.every}, the last time ${sameTime(last.earliest, last.latest) ? "at" : "no earlier than"} ${clock(last.earliest)} on ${dateName(last.earliest.at)}`;
    }
    windows.push(words);
  });
  if (windows.length === 1 && option.windows.length === 1) return `${windows[0][0].toUpperCase()}${windows[0].slice(1)}.`;
  if (windows.length) return `Happens inside one of ${option.windows.length} windows: it ${windows.join("; or it ")}.`;
  return option.any_time ? "Can start at any time." : "The FILE does not say when it starts.";
}

/** The fixed end of an OPTION, where the FILE states one, in the report's words. It follows the start, after a space. */
function endOf(option) {
  return option.end === null ? "" : ` Ends at ${clock(option.end)} on ${dateName(option.end.at)}${countedOf(option.end_counted)}.`;
}

/**
 * Each FACT about when an OPTION starts or ends that counts a time from a moment that nobody
 * knows yet, as the report words it. The report reads the FILE without it, and so does
 * everything above. It follows the rest, after a space, and is nothing where there is none.
 */
function untimedOf(option) {
  return option.untimed.map((each) => ` ${each.record} says that ${each.says}, so nobody knows that time yet, and the report reads the FILE without it.`).join("");
}

/** What a FACT can say is first known at a time, about an OPTION: how a sentence that says so starts. */
const KNOWN = { start: "When it starts", duration: "How long it takes", cutoff: "How early people must be there" };

/**
 * When something about an OPTION can first be known, where a FACT states that time: nobody
 * can find it out before. Where the FACT counts that time from another moment, it says how,
 * and where nobody knows that moment yet, it says so. It follows what the FILE says of the
 * same thing, after a space, and is nothing where no FACT says so.
 */
function knownOf(option, what) {
  const at = option.known_from[what];
  const counted = option.known_counted[what];
  if (at === null) return counted === null ? "" : ` ${KNOWN[what]} can first be known ${counted}, and nobody knows yet when that is.`;
  return ` ${KNOWN[what]} can first be known at ${clock(at)} on ${dateName(at.at)}${counted === null ? "" : ` (${counted})`}.`;
}

/**
 * What a LOCK that lists OPTIONs says beside one of them: that it is for the first of them
 * that is still possible, and which one that is, where the report says. Nothing for a LOCK
 * of one OPTION.
 */
function firstOf(lock, option, names) {
  if (lock.listed.length < 2) return "";
  const these = listed(lock.listed.map((id) => names.get(id)));
  const takes = lock.option === null ? "" : lock.option === option ? ", and the report says that is this one" : `, and the report says that is ${names.get(lock.option)}`;
  return ` for the first of ${these} that is still possible${takes}`;
}

/** How early people must be there, as far as the FILE says. */
function arriveOf(option) {
  if (option.margin === null) return "The FILE does not say how early people must be there.";
  return option.margin ? `People must be there ${span(option.margin)} before it starts.` : "Nobody has to be there before it starts.";
}

/**
 * What the page shows of the OPTIONs of a TRIP as the view sends it, or of no TRIP where the
 * view sends none.
 *
 * Each OPTION has its name, `where` it is, `when` it starts, how long it `takes`, how early to
 * `arrive`, whether people need a `right` to take part, and whom a LOCK names (`lock`).
 * `locks` holds each LOCK for it that holds, by its id, with whom it names: a person can
 * take one LOCK back. `undone` has a sentence for each LOCK for it that is undone: whom that LOCK named, and
 * the reason, where one is stated. `plan` says who takes part in it in the plan of
 * the report, and is null where the report shows no plan. `step` is the step of the TRIP that
 * it is, where the calendar holds it. Where a row shows a time, `says` names the time zone
 * whose clocks show it.
 *
 * `report` is the report as JSON, where the page has one. `clash` on an OPTION holds its
 * `records` that the report names as ruling out every plan, and `finds` says so. `cases` holds
 * the cases that name it among what the FILE does not say, as their places in `missing` of the
 * report, and `asks` holds what the report says of them. `stated` holds the words of the
 * report for those cases, as lines.js finds them. `clash` and `asked` on the whole say that
 * something here is marked so.
 */
export function options(trip, report = null, stated = null) {
  if (trip === null || !trip.options.length) return { says: "", clash: false, asked: false, options: [] };
  const place = new Map(trip.places.map((each) => [each.id, each.name]));
  const who = whoIsIn(trip);
  const needs = needsARight(trip);
  const marked = marksBy(report, stated);
  const person = new Map(trip.persons.map((each) => [each.id, each.name]));
  const names = new Map(trip.options.map((each) => [each.id, each.name]));
  // The PERSONs that a LOCK names, as a sentence joins them. One who is called nobody is told from nobody.
  const named = (ids) => listed(ids.map((id) => someone(person.get(id))));
  const shown = trip.options.map((option) => {
    const { step, lock, plan } = who(option.id);
    const by = step === null ? null : trip.steps[step].arrive_by;
    // A LOCK that is undone names nobody for the OPTION: the report reads the FILE without it.
    const undone = trip.undone.filter((each) => each.lock !== null && each.lock.listed.includes(option.id));
    return {
      id: option.id,
      name: option.name,
      where: option.from === option.to ? place.get(option.from) : `${place.get(option.from)} to ${place.get(option.to)}`,
      // What the FILE says of when it starts, how long it takes and how early to be there,
      // each with the first time at which it can be known, where a FACT states one.
      when: whenOf(option, names) + endOf(option) + untimedOf(option) + knownOf(option, "start"),
      takes: lasts(option.length) + knownOf(option, "duration"),
      arrive: arriveOf(option) + knownOf(option, "cutoff") +
        (by ? ` For this plan, be at ${place.get(option.from)} by ${clock(by)} on ${dateName(by.at)}.` : "") +
        (step !== null && trip.steps[step].at_arrival ? ` ${trip.steps[step].at_arrival}` : ""),
      right: needs(option.id).says,
      lock,
      locks: trip.locks.filter((each) => each.listed.includes(option.id)).map((each) => ({ id: each.id, says: `LOCK ${each.id} names ${named(each.persons)}${firstOf(each, option.id, names)}.` })),
      undone: undone.map((each) => `A LOCK that named ${named(each.lock.persons)}${firstOf(each.lock, option.id, names)} is undone.${whyOf(each)}`),
      plan,
      step,
      ...marked(option.records, (need) => optionsOf(need).includes(option.id), "The report names this OPTION in what the FILE does not say."),
    };
  });
  const clash = shown.some((each) => each.clash.length > 0);
  const asked = shown.some((each) => each.cases.length > 0);
  const says =
    "Every OPTION of the FILE, with what the FILE says of it." +
    (trip.options.some((option) => option.start !== null || option.end !== null || option.windows.length > 0 || Object.values(option.known_from).some((at) => at !== null)) && !trip.zones_named ? clocksOf(trip.zone) : "") +
    (clash ? " A red edge marks what the report names among what rules out every plan." : "") +
    (asked ? " A yellow edge marks what the report names in what the FILE does not say." : "");
  return { says, clash, asked, options: shown };
}
