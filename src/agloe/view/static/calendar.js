// The calendar of a TRIP: a column for each day, and in it a column for each PERSON. There is no
// page in here, so the tests run this as it is.
//
// The view sends the TRIP with each report: the PERSONs and the PLACEs by name, the days, and the
// steps. Each step has who takes part, where it is, its times on the clocks that the report shows
// times on, and the part of it that lies on each day. For a FEASIBLE TRIP the steps are the
// ITINERARY of the report. For any other TRIP the report shows no ITINERARY, and the steps are
// the OPTIONs that a LOCK names.
//
// A day is sent as the stretch of it in which the clocks run on without a change. Most days are
// one stretch. A day on which the clocks change is two, each a column of its own.
//
// Each step names the FACTs and DECISIONs of the FILE that are about it. A report on a TRIP that
// cannot work names the FACTs, WANTs and DECISIONs that rule out every plan. So the calendar
// marks the steps that the report is about, and the start and the end of the TRIP likewise. A
// report on a TRIP that depends on what the FILE does not say names, for each case in which
// the trip works, what that case needs. So the calendar marks the steps whose OPTION it names.
//
// Nothing here judges a TRIP, nothing here reads a FILE, and nothing here works out which day a
// moment is on: the view says. This lays out what it is sent: how far down its day a part
// starts, how tall it is, whose columns it spans, and what its words are.

import { casesAbout, casesIn, findsOf, listed, optionsOf, ruledOut, saidOf, someone, whyOf } from "./named.js";
import { clock, clocksOf, dateName, fromTo, onItsClocks, takes } from "./times.js";

const DAY = 24 * 60 * 60; // seconds
const ROOM = 20 * 60; // seconds of room above the first step of a day and below the last
const NO_END = 30 * 60; // seconds drawn for a step whose end nobody knows
const NAMED = 20 * 60; // seconds that a WAY takes before its name has room beside it
const SMALLEST = 4 * 60; // seconds that the smallest mark covers on the page

export { clock, dateName, listed };

/**
 * Where each of these marks goes in one PERSON's column: its lane, and how many lanes there are
 * beside each other where it is. Marks at the same time get a lane each, so that none hides
 * another. `marks` are in the order of their tops.
 */
function lanesOf(marks) {
  const placed = new Map();
  let group = [], ends = [], until = -Infinity; // `ends` is a heap of [end, lane], least end first
  const close = () => {
    for (const mark of group) placed.get(mark).lanes = ends.length;
    group = [];
    ends = [];
  };
  for (const mark of marks) {
    const bottom = Math.max(mark.bottom, mark.top + SMALLEST);
    if (mark.top >= until) close();
    let lane = ends.length;
    if (ends.length && ends[0][0] <= mark.top) {
      // The lane that came free first is taken again.
      lane = ends[0][1];
      ends[0] = ends[ends.length - 1];
      ends.pop();
      for (let at = 0; ; ) {
        const below = [2 * at + 1, 2 * at + 2].filter((each) => each < ends.length).sort((a, b) => ends[a][0] - ends[b][0])[0];
        if (below === undefined || ends[at][0] <= ends[below][0]) break;
        [ends[at], ends[below]] = [ends[below], ends[at]];
        at = below;
      }
    }
    ends.push([bottom, lane]);
    for (let at = ends.length - 1; at > 0; ) {
      const above = Math.floor((at - 1) / 2);
      if (ends[above][0] <= ends[at][0]) break;
      [ends[at], ends[above]] = [ends[above], ends[at]];
      at = above;
    }
    until = Math.max(until, bottom);
    placed.set(mark, { lane, lanes: 1 });
    group.push(mark);
  }
  close();
  return placed;
}

/**
 * What the calendar says of the records that a report names as ruling out every plan. The
 * calendar marks what is about a step in it, or about when the TRIP starts or ends. It says
 * the time now in words and marks nothing for it.
 */
function rulesOut(named, marked) {
  if (!named) return "";
  const names = ` The report names ${named === 1 ? "1 record that rules" : `${named} records that rule`} out every plan.`;
  if (!marked) return `${names} ${named === 1 ? "It is not" : "None of them is"} about a step in the calendar, or about when the TRIP starts or ends.`;
  if (named === 1) return `${names} A red edge marks what it is about.`;
  return `${names} A red edge marks what ${marked} of them ${marked === 1 ? "is" : "are"} about.`;
}

/** What the calendar holds, in words. */
function saysOf(trip, timed, ranged, inWords) {
  const clocks = clocksOf(trip.zone, trip.zones_named);
  const changes = trip.days.some((day) => day.offset !== null) ? " A column that names its offset from UTC starts or ends with a change of those clocks." : "";
  const cut = trip.until === null ? "" : ` The calendar shows the first ${trip.days.length} columns. It leaves out what comes after them, up to ${dateName(trip.until)}.`;
  const more = clocks + changes + cut;
  if (trip.itinerary) {
    const check = inWords ? ` Check ${inWords === 1 ? "1 WANT" : `${inWords} WANTs`} stated only in words.` : "";
    if (!trip.steps.length) return `The checked requirements allow an empty ITINERARY.${check}${trip.days.length ? more : ""}`;
    return `One possible ITINERARY. Compare the times with what the travelers agreed to.${check}${more}`;
  }
  const empty = trip.days.length ? more : " So the calendar is empty.";
  // A TRIP with no report yet says so, and has no ITINERARY to show either. The page speaks
  // for itself: the COMPILER may have reported, and the page not have heard of it.
  const why = trip.itinerary === null ? "The page has no report on this FILE yet" : "The report shows no ITINERARY";
  if (!trip.steps.length) return `${why}, and no LOCK names an OPTION.${empty}`;
  // The FILE can say more of when such an OPTION starts: in a window, or as the planners
  // choose. The card of the OPTION says that.
  if (!timed) return `${why}, and the FILE states no fixed start for the OPTIONs that a LOCK names.${empty}`;
  // The FILE states a range for the length of a step: the world decides in it, or the
  // planners choose in it. A step of unknown length is drawn too, and has no shortest one.
  const shortest = ranged ? " Where the FILE states a range for how long a step takes, the calendar draws its shortest length." : "";
  return `${why}. The calendar holds only the OPTIONs that a LOCK names, at the times the FILE states.${shortest}${more}`;
}

/**
 * The calendar of a TRIP as the view sends it, or of no TRIP where the view sends none.
 *
 * `hours` is the part of the clock that every day shows, in minutes. Each day has its name, its
 * marks, its bounds, and the parts of those hours that its clocks never show (`shut`). A mark is
 * the part of one step that one day shows, for PERSONs whose columns are side by side: `top` and
 * `height` are minutes from the top of the day, `first` and `last` are columns. Marks of one
 * PERSON at the same time each get a `lane` of the `lanes` in that column. An OPTION of the
 * plan can have nobody of the TRIP in it: a luggage service carries the bags while everybody
 * is somewhere else. `nobody` says that the plan has such a step. The calendar then has one
 * more column, after those of the PERSONs, and each such step has its marks there, with
 * `nobody` on them. `begins` and `ends`
 * say whether the part holds the start and the end of its step. A bound is where the TRIP starts
 * or ends. Each day also has the `windows` in which a step with no fixed start can happen,
 * before a plan: a band down the columns `first` to `last`, with its `top`, its `height` and its
 * words. `untimed` names the steps that have no fixed start. `itinerary` says whether the steps are
 * the ITINERARY of the report.
 *
 * `report` is the report as JSON, where the page has one. `clash` on a mark holds the records
 * that are about its step and that the report names as ruling out every plan. `clash` on a
 * bound says that the report names the DECISION about it. `clash` on the calendar says that
 * something on it is marked so.
 *
 * `warnings` holds, at the place of each step, what the report in words warns of there.
 * `warns` on a mark holds those words, and `warned` on the calendar says that a mark has some.
 * Each mark also holds the `records` that are about its step, and each bound its `record`.
 *
 * `stated` holds the words of the report for the cases in which it says the trip works: the
 * line of each case, at the place of the case, and the heading over them where it lists
 * several. `cases` on a mark holds the cases that name the OPTION of its step among what the
 * FILE does not say, as their places in `missing` of the report. `asks` holds what the report
 * says of them, and `asked` on the calendar says that a mark has some.
 */
export function calendar(trip, report = null, warnings = [], stated = null) {
  const none = { says: "", zone: null, itinerary: false, clash: false, warned: false, asked: false, persons: [], nobody: false, hours: { from: 9 * 60, to: 17 * 60 }, days: [], untimed: [] };
  if (trip === null) return { ...none, says: "There is no calendar of this TRIP: the view could not make one." };
  const column = new Map(trip.persons.map((person, n) => [person.id, n]));
  const place = new Map(trip.places.map((each) => [each.id, each.name]));
  // The column after those of the PERSONs: for each OPTION of the plan with nobody in it.
  const alone = trip.persons.length;
  // A PERSON who is called nobody is told from nobody at all.
  const names = (columns) => (columns.includes(alone) ? "nobody of the TRIP" : listed(columns.map((n) => someone(trip.persons[n].name))));
  // The FACTs, WANTs and DECISIONs that the report names as ruling out every plan.
  const ruled = ruledOut(report);
  // The cases in which the report says the trip works, where it depends on what the FILE does
  // not say: for each case, the things that it needs.
  const needed = casesIn(report);

  // ---- each step in words
  // What a mark says of its end, beside its times. Where the world decides how long a step
  // takes, the step can end as late as its longest length has it. Where the planners
  // choose the length of a step that a LOCK names, the calendar draws its shortest length
  // before a report. The mark says so, and says what the FILE states of the length, in
  // the report's words. It names no later end: whether a longer length fits the TRIP is
  // for the COMPILER to say. A range that holds one length is no choice, and a step of a
  // plan has the length that the plan chose.
  const lengthOf = new Map(trip.options.map((each) => [each.id, each.length]));
  const later = (step, at) => {
    const length = step.option === null ? null : (lengthOf.get(step.option) ?? null);
    if (length === null || !length.controllable) return step.latest === null ? null : `or as late as ${clock(step.latest, at)}`;
    return trip.itinerary || length.longest === length.shortest ? null : `at its shortest length: it ${takes(length)}`;
  };
  const steps = trip.steps.map((step, n) => {
    // A WAY always has somebody on it. An OPTION of a plan can have nobody of the TRIP in it.
    const nobody = step.option !== null && !step.persons.length;
    const columns = nobody ? [alone] : step.persons.map((id) => column.get(id)).sort((a, b) => a - b);
    const locked = new Set(step.locked.map((id) => column.get(id)));
    return {
      n, columns, nobody, parts: step.parts, end: step.end,
      records: step.records,
      warns: Array.isArray(warnings[n]) ? warnings[n].filter((words) => typeof words === "string") : [],
      clash: step.records.filter((id) => ruled.has(id)),
      get finds() {
        return findsOf(this.clash);
      },
      // The cases that name the OPTION of this step, and what the report says of each.
      cases: step.option === null ? [] : casesAbout(needed, (need) => optionsOf(need).includes(step.option)),
      get asks() {
        return saidOf(this.cases, stated, "The report names this OPTION in what the FILE does not say.");
      },
      kind: step.option === null ? "way" : "option",
      name: step.name ?? "another WAY",
      who: names(columns),
      where: step.from === step.to ? place.get(step.from) : `${place.get(step.from)} to ${place.get(step.to)}`,
      // A step on clocks of its own says so, where the report names the zone of each time.
      when: step.start === null ? null : step.own ? onItsClocks(step.own, trip.zone) : fromTo(step.start, step.end),
      late: later(step, step.start),
      // The same times as the column of one date reads them: a time has its date where that
      // is not the date of the column. On the day a step starts, these are the words above,
      // which are the report's. On a later day, the mark says when the step started.
      on: (date) => ({
        when: step.own ? onItsClocks(step.own, trip.zone, { at: date }) : fromTo(step.start, step.end, { at: date }),
        late: later(step, { at: date }),
        arrive: step.arrive_by ? `At ${place.get(step.from)} by ${clock(step.arrive_by, { at: date })}` : null,
      }),
      stateOf: (at) => (step.option === null ? "way" : locked.has(at) ? "locked" : "planned"),
    };
  });
  // The windows in which a step with no fixed start can happen, before a plan: each from its
  // earliest start to its latest end, or to its latest start where it states no end. The view
  // sends only those that it can draw.
  const windows = trip.steps.flatMap((step, n) =>
    (step.windows ?? []).map((window) => ({
      step: steps[n],
      parts: window.parts,
      says: window.ends
        ? `${steps[n].name} can happen in this window: it starts no earlier than ${clock(window.from)} on ${dateName(window.from.at)} and is over by ${clock(window.to, window.from)}.`
        : `${steps[n].name} can start in this window: no earlier than ${clock(window.from)} on ${dateName(window.from.at)} and no later than ${clock(window.to, window.from)}.`,
    })),
  );
  const untimed = steps.filter((step) => step.when === null).map((step) => ({ name: step.name, who: step.who, records: step.records, clash: step.clash, finds: step.finds, cases: step.cases, asks: step.asks, step: step.n }));
  // What the report names, and how much of it is about what the calendar shows: the steps
  // on its days, the steps with no time that it names beside them, and the times of the TRIP.
  const marked = new Set(steps.filter((step) => step.parts.length || step.when === null).flatMap((step) => step.clash));
  for (const bound of [trip.starts, trip.ends]) if (bound !== null && bound.day !== null && ruled.has(bound.record)) marked.add(bound.record);
  // The calendar has the column for nobody where a step with nobody in it is on one of its days.
  const nobody = steps.some((step) => step.nobody && step.parts.length > 0);
  // A step that the report warns about is marked where the calendar shows it. A step after
  // the days shown has no mark, and the calendar says how many of those the report warns about.
  const warned = steps.some((step) => step.warns.length && step.parts.length);
  const after = steps.filter((step) => step.warns.length && !step.parts.length).length;
  const warns = (warned ? " A yellow edge marks each step shown at which the report warns of something." : "") + (after ? ` The report also warns of something at ${after === 1 ? "1 step" : `${after} steps`} after the days shown.` : "");
  // A step that the report names in what the FILE does not say is marked where the calendar
  // shows it: on its days, or among the steps with no time.
  const asked = steps.some((step) => step.cases.length && (step.parts.length || step.when === null));
  const asks = !needed.length ? "" : asked ? " A yellow edge marks each step shown that the report names in what the FILE does not say." : " What the report says the FILE does not say is not about a step shown here.";
  // The time now is a FACT of the FILE about time, whatever else the FILE holds: the
  // calendar says it, as soon as the FILE is read.
  // A report can name that FACT among what rules out every plan: an OFFER has expired by then.
  const named = trip.now !== null && ruled.has(trip.now.record) ? " The report names that FACT among what rules out every plan." : "";
  const now = trip.now === null ? "" : ` The FILE states the time now: ${trip.now.at}.${named}`;
  // A time at which the TRIP was to start or end, and that is undone, is no time of the
  // TRIP: the calendar has no line for it, and says it in words, as the report words it.
  const undone = trip.undone
    .flatMap((each) => [["starts", each.starts], ["ends", each.ends]].filter(([, at]) => at !== null).map(([word, at]) => ` A DECISION that the TRIP ${word} at ${at} is undone.${whyOf(each)}`))
    .join("");
  // A DECISION about when the TRIP starts or ends whose time nobody knows yet, or whose time
  // moves with the plan, has no line either: the calendar says it in words, as the report
  // words it.
  const unknown = [...trip.trip_not_known, ...trip.trip_moves].sort((one, other) => one.ends - other.ends).map((each) => ` ${each.record} says that ${each.says}.`).join("");
  const drawn = windows.some((window) => window.parts.length) ? " A shaded band in a PERSON's column marks each window in which an OPTION that a LOCK names, and that has no fixed start, can happen." : "";
  const says = saysOf(trip, steps.length - untimed.length, steps.some((step) => step.parts.length > 0 && step.late !== null), report?.in_words?.length) + drawn + now + undone + unknown + rulesOut(ruled.size, marked.size) + warns + asks;
  if (!trip.days.length) return { ...none, says, zone: trip.zone, itinerary: trip.itinerary, clash: marked.size > 0, asked, persons: trip.persons, untimed };

  // ---- the hours that every day shows: from the earliest start of a step on any day to the
  // latest end of a part of one. A step that runs past midnight counts to midnight on the day
  // it starts on. The day after shows it from the first hour that the calendar shows. A part
  // that goes on in a column which opens later than midnight, after a change of the clocks,
  // counts from where it goes on. A step with no known end is drawn half an hour long, and no
  // longer than its day has left.
  const reach = (step, part) => (step.end === null ? Math.min(part.from + NO_END, trip.days[part.day].closes) : part.to);
  const bounds = [[trip.starts, "starts"], [trip.ends, "ends"]].filter(([bound]) => bound !== null && bound.day !== null);
  let low = DAY, high = 0;
  for (const step of steps) {
    for (const part of step.parts) {
      if (part.begins || part.from > 0) low = Math.min(low, part.from);
      high = Math.max(high, reach(step, part));
    }
  }
  for (const window of windows) {
    for (const part of window.parts) {
      if (part.begins || part.from > 0) low = Math.min(low, part.from);
      high = Math.max(high, part.to);
    }
  }
  if (low > high) {
    // No step is on any day. The hours are those that the TRIP itself covers: from its start
    // to its end where both are in one column, and whole days where they are not, or where
    // one of them is on none of the days shown. A TRIP that says only one of the two shows
    // the hour of that one. With neither, the hours are those of a working day.
    const one = trip.starts ?? trip.ends;
    if (trip.starts && trip.ends) [low, high] = trip.starts.day !== null && trip.starts.day === trip.ends.day ? [Math.min(trip.starts.second, trip.ends.second), Math.max(trip.starts.second, trip.ends.second)] : [0, DAY];
    else [low, high] = one && one.day !== null ? [one.second, one.second] : [9 * 3600 + ROOM, 17 * 3600 - ROOM];
  }
  const from = Math.max(0, Math.floor((low - ROOM) / 3600) * 3600);
  const to = Math.min(DAY, Math.ceil((high + ROOM) / 3600) * 3600);
  const down = (seconds) => (Math.min(Math.max(seconds, from), to) - from) / 60;

  // ---- what each day shows of each step
  const days = trip.days.map((day) => ({
    name: `${dateName(day.date)}${day.offset === null ? "" : ` (${day.offset})`}`,
    marks: [], bounds: [], shown: [], windows: [],
    // The part of the hours shown in which this column's clocks run: no mark is outside it.
    // `first` and `last` say that it holds the first moment of the column, and its last.
    open: { top: down(day.opens), bottom: down(day.closes), first: day.opens >= from && day.opens < to, last: day.closes <= to && day.closes > from },
    // The hours of this column that its clocks never show: before it opens, and after it closes.
    shut: [[from, day.opens], [day.closes, to]].filter(([start, end]) => down(end) > down(start)).map(([start, end]) => ({ top: down(start), height: down(end) - down(start) })),
  }));
  for (const step of steps) {
    for (const part of step.parts) {
      const top = Math.max(part.from, from);
      const bottom = Math.min(reach(step, part), to);
      // A part with no length at all is still a mark, at the time it happens.
      if (bottom < top || (bottom === top && reach(step, part) > part.from)) continue;
      days[part.day].shown.push({ step, part, top, bottom });
    }
  }
  for (const day of days) {
    // OPTIONs that one PERSON is in at the same time stand beside each other in that column.
    // So do OPTIONs with nobody in them, in theirs.
    const lanes = Array.from({ length: alone + 1 }, (_, at) => lanesOf(day.shown.filter((mark) => mark.step.kind === "option" && mark.step.columns.includes(at)).sort((a, b) => a.top - b.top)));
    for (const mark of day.shown) {
      const { step, part, top, bottom } = mark;
      const laneOf = (at) => (step.kind === "option" ? lanes[at].get(mark) : { lane: 0, lanes: 1 });
      // The PERSONs of the step, as runs of columns that are side by side and marked alike.
      const runs = [];
      for (const at of step.columns) {
        const last = runs[runs.length - 1];
        const state = step.stateOf(at);
        const { lane, lanes: beside } = laneOf(at);
        if (last && last.last === at - 1 && last.state === state && last.lanes === 1 && beside === 1) last.last = at;
        else runs.push({ first: at, last: at, state, lane, lanes: beside });
      }
      for (const run of runs) {
        const these = names(step.columns.filter((at) => run.first <= at && at <= run.last));
        day.marks.push({
          step: step.n, kind: step.kind, name: step.name, ...step.on(trip.days[part.day].date), where: step.where, who: step.who,
          // One LOCK can name several PERSONs, and several LOCKs one each: the words fit both.
          // A LOCK names a PERSON, so none names anybody for a step with nobody in it.
          lock: run.state === "way" ? null : step.nobody ? "No LOCK names anybody for it." : run.state === "locked" ? `${these} ${run.first === run.last ? "is" : "are each"} named by a LOCK.` : `No LOCK names ${these}.`,
          state: run.state, first: run.first, last: run.last, lane: run.lane, lanes: run.lanes, nobody: step.nobody,
          top: (top - from) / 60, height: (bottom - top) / 60,
          begins: part.begins && top === part.from,
          ends: part.ends && bottom === part.to && step.late === null,
          named: step.kind === "option" || bottom - top >= NAMED,
          // A WAY that takes next to no time is a tick on top of what is beside it, so that it shows.
          brief: step.kind === "way" && bottom - top < SMALLEST,
          clash: step.clash,
          finds: step.finds,
          records: step.records,
          warns: step.warns,
          cases: step.cases,
          asks: step.asks,
        });
      }
    }
    delete day.shown;
  }
  // ---- the windows: a band down the columns of the PERSONs whom a LOCK names for the step,
  // for each run of columns that are side by side. A band stands behind the marks.
  for (const window of windows) {
    const { step } = window;
    for (const part of window.parts) {
      const top = Math.max(part.from, from);
      const bottom = Math.min(part.to, to);
      if (bottom < top) continue;
      const runs = [];
      for (const at of step.columns) {
        const last = runs[runs.length - 1];
        if (last && last.last === at - 1) last.last = at;
        else runs.push({ first: at, last: at });
      }
      for (const run of runs) {
        days[part.day].windows.push({
          step: step.n, name: step.name, who: step.who, says: window.says, records: step.records,
          first: run.first, last: run.last, top: (top - from) / 60, height: (bottom - top) / 60,
          begins: part.begins && top === part.from, ends: part.ends && bottom === part.to,
        });
      }
    }
  }
  // ---- when the TRIP starts and ends: a line for each, with its words. A time outside the
  // hours shown is at their edge. A time says its date where that is not the date of its
  // column. Each is marked where the report names the DECISION about it, and only there.
  for (const [bound, word] of bounds) {
    const time = clock(bound, { at: trip.days[bound.day].date });
    days[bound.day].bounds.push({ says: `The TRIP ${word} at ${time}`, edge: word, top: down(bound.second), clash: ruled.has(bound.record), record: bound.record });
  }
  return { says, zone: trip.zone, itinerary: trip.itinerary, clash: marked.size > 0, warned, asked, persons: trip.persons, nobody, hours: { from: from / 60, to: to / 60 }, days, untimed };
}
