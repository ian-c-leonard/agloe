// The page of the view: it listens to the view and shows what state.js says.
//
// The answer and the report need nothing but state.js. The calendar is loaded beside them, so
// that a calendar that fails to load or to draw leaves the answer and the report on the page.
// So is what ties each line of the report to the step or the record that it is about, and so
// are the strip above the calendar, and each part of the page that shows what the FILE holds:
// its WANTs and its OPTIONs.
import { after, heard, lacks, says, start } from "./state.js";

const PER_MINUTE = 0.8; // pixels down the calendar for each minute
const HUES = 6; // the colours that tell the PERSONs apart, in view.css
const SMALLEST = 3; // pixels: the least height of a mark
const TICK = 7; // pixels: the height of the tick for a WAY that takes next to no time
const BESIDE = 18; // pixels from one tick to the next where several are at one place
const EDGES = 80; // pixels of the strip that are not its rows: the names, the padding and the edge
const NARROWEST = 40; // pixels: the least room for the rows of a strip

const part = (id) => document.getElementById(id);
let state = start();
let lay = null; // what lays a calendar out, once the page has loaded it: false where it cannot
let tie = null; // what ties the lines of a report to steps and records, once the page has loaded it
let turn = null; // what turns a calendar into the strip above it, once the page has loaded it
let onStrip = null; // the calendar that the strip on the page is of
let stripRoom = 0; // pixels: how wide the page was when the strip was laid out
let drawn; // the TRIP that the calendar on the page is of
let written = []; // what the report on the page was written from: its words, and what its lines are tied to
let revealedFor = null; // the drawing that the pointer is on, by what it is of and tied to: the report has moved for it
// What answers the pointer and the keyboard: a drawing, or a line of the report that is tied.
const TIED = "[data-of], [data-record], [data-records]";
// The parts for the keyboard: the drawings in each are one stop for Tab, and the arrow keys
// move the keyboard from one of them to the next. The strip and the calendar are two parts.
// The calendar and the steps under it that have no time are one, and the calendar has a box
// of its own that scrolls.
const GROUPS = "#strip, #calendar-steps, #drawings > .part, #report";
/** What a drawing is known by while the page stays as it is: what it is of and what it is tied to. */
const keyOf = (each) => [each.dataset.of, each.dataset.record, each.dataset.records].join("|");
let byKeys = false; // whether the reader last used the keyboard, and not the pointer
// What a DECISION is sent with: the view that the page hears and the state of the FILE that
// it draws. It is null where the page does not draw the FILE as it is now.
let decides = null;
let editing = false; // whether the page says "Editing": it offers nothing and sends nothing otherwise
// The TRIP whose PERSONs the page offers as the one who is deciding. Each DECISION that the
// page sends says who made it: the PERSON chosen, while the page says "Editing".
let deciders = null;
const pending = new Set(); // the views that a DECISION is on its way to
let toldBy = null; // the view that what the page says of a DECISION is about
// The OPTION that the last DECISION the page sent is about, with the view it went to. The
// keyboard comes back to that OPTION when the page takes away the button it was on, and a
// refusal is said beside the OPTION too. `refused` holds the words of a refusal.
let about = null;
// For each view, the number of the state of the FILE that a DECISION was sent for, where
// the FILE may have changed by it: the page offers nothing more for that state, and
// waits to draw the next one.
const spent = new Map();
// The LOCK that the page asks the reason for taking back, as `shownAs` gives it. It is
// null where the page asks for no reason. The question is in a box of its own, outside
// every part that is drawn again: an agent can write the FILE while the person types.
let asking = null;
// What the page asked when the person last sent a reason, with that reason. Where the
// DECISION was not written, the reason is there again when the person asks again of the
// same LOCK. It goes when the person puts the question of that LOCK away.
let kept = null;
// The keys that only change what other keys do: the modifier keys of the standard for the
// keys of a keyboard, which lists these and no others.
const ALONE = new Set(["Alt", "AltGraph", "CapsLock", "Control", "Fn", "FnLock", "Hyper", "Meta", "NumLock", "ScrollLock", "Shift", "Super", "Symbol", "SymbolLock"]);
// How far an arrow key moves the keyboard through the drawings of a part.
const STEPS = new Map([
  ["ArrowDown", 1],
  ["ArrowRight", 1],
  ["ArrowUp", -1],
  ["ArrowLeft", -1],
]);

function made(tag, className, text = "") {
  return Object.assign(document.createElement(tag), { className, textContent: text });
}

/** The hours down the left of the calendar: 2 pm, noon, midnight. */
function hourName(minute) {
  const hour = (minute / 60) % 24;
  return hour === 0 ? "midnight" : hour === 12 ? "noon" : `${hour % 12} ${hour < 12 ? "am" : "pm"}`;
}

/** What a mark says to a pointer that rests on it. */
function wordsOf(mark) {
  const when = mark.late ? `${mark.when}, ${mark.late}` : mark.when;
  return [mark.name, when, mark.where, ...(mark.arrive ? [mark.arrive] : []), mark.who, mark.lock ?? "A WAY in the plan of the report.", ...(mark.finds ? [mark.finds] : []), ...mark.warns, ...mark.asks].join("\n");
}

/** The edges of a thing that the report names: red, or yellow. */
function edges(each) {
  return `${each.clash.length ? " clash" : ""}${each.cases.length ? " asked" : ""}`;
}

/** What the report says of a thing that it names, for the pointer that rests on it. */
function marks(each) {
  return [...(each.finds ? [each.finds] : []), ...each.asks];
}

/** How a mark looks, on the calendar and on the strip: by what the view and the report say of its step. */
function looksOf(mark) {
  return `${mark.state}${mark.begins ? "" : " goes-on"}${mark.ends ? "" : " no-end"}${mark.brief ? " brief" : ""}${mark.clash.length ? " clash" : ""}${mark.warns.length ? " warned" : ""}${mark.asks.length ? " asked" : ""}`;
}

/**
 * What a step is tied to in the report: the records that are about it, and the cases in which
 * the report says the trip works that name it. A case is tied like a record, under a name that
 * no record can have.
 */
function tiesOf(step) {
  return [...step.records, ...step.cases.map((at) => `case:${at}`)];
}

/**
 * What a row for an OPTION is a drawing of: the step of the TRIP that the OPTION is, by its
 * number, or the OPTION itself where the calendar holds no step for it. A name with a colon is
 * the name of no step.
 */
function drawingOf(option, id) {
  return option.step !== null ? String(option.step) : `option:${id}`;
}

/**
 * The name of a PERSON over their column of the calendar, or beside their row of the strip,
 * in the colour of that PERSON. It is a drawing of the PERSON, like their row among the
 * PERSONs, so pointing at one lights up the others.
 */
function nameOf(person, n, kind) {
  const name = Object.assign(made("span", `${kind}p${n % HUES}`, person.name), { title: person.name });
  name.dataset.of = `person:${person.id}`;
  return name;
}

/**
 * The name over the column of the calendar, or beside the row of the strip, that holds the
 * steps with nobody of the TRIP in them. It has no colour of a PERSON, and it is set apart
 * from their names: a PERSON can be called anything.
 */
function nobodyName(kind) {
  return Object.assign(made("span", `${kind}nobody`, "nobody"), { title: "The steps of the plan with nobody of the TRIP in them." });
}

/** The colour of a column or a row: that of its PERSON, or none where it is the one for nobody. */
function hueOf(mark, at) {
  return mark.nobody ? "nobody" : `p${at % HUES}`;
}

/**
 * What a row or an entry for a WAY is a drawing of: each step of the TRIP in which somebody
 * takes it, by its number, or the WAY itself, by its id, where nobody takes it.
 */
function drawingOfAWay(steps, id) {
  return steps.length ? steps.join(" ") : `way:${id}`;
}

/**
 * One mark of the calendar, put on its day: a block for an OPTION, or a line down each PERSON's
 * column for a WAY. The name of a WAY stands beside the line of the first PERSON who takes it,
 * as far as its day has room.
 */
function put(body, mark, index, people, open, ticks) {
  const box = made("div", `mark ${looksOf(mark)}`);
  Object.assign(box.dataset, { of: mark.step, records: tiesOf(mark).join(" "), mark: index });
  const columns = mark.last - mark.first + 1;
  const when = mark.late ? `${mark.when}, ${mark.late}` : mark.when;
  // A mark is never smaller than the eye can find, and never outside the hours of its column.
  // The tick of a WAY that takes next to no time sits across the moment it happens at.
  const room = Math.max((open.bottom - open.top) * PER_MINUTE, 1);
  const height = Math.min(mark.brief ? TICK : Math.max(mark.height * PER_MINUTE, SMALLEST), room);
  const least = open.top * PER_MINUTE;
  const top = Math.min(Math.max(mark.top * PER_MINUTE - (mark.brief ? TICK / 2 : 0), least), least + room - height);
  box.style.left = `${((mark.first + mark.lane / mark.lanes) / people) * 100}%`;
  box.style.width = `${(columns / mark.lanes / people) * 100}%`;
  box.style.top = `${top}px`;
  box.style.height = `${height}px`;
  box.title = wordsOf(mark);
  const block = made("div", "block");
  const stripes = made("div", "stripes");
  for (let column = mark.first; column <= mark.last; column += 1) {
    const stripe = made("i", `stripe ${hueOf(mark, column)}`);
    if (mark.brief) {
      // Only the tick itself answers the pointer, so that what it sits on can be reached too.
      // Ticks that would lie on each other in one PERSON's column stand beside each other,
      // as far as the column has room.
      const there = ticks.get(column) ?? ticks.set(column, []).get(column);
      const taken = new Set(there.filter((other) => Math.abs(other.top - top) < TICK).map((other) => other.place));
      let place = 0;
      while (taken.has(place)) place += 1;
      there.push({ top, place });
      const tick = Object.assign(made("b", "tick"), { title: box.title });
      tick.style.marginLeft = `${4 + Math.min(place, 2) * BESIDE}px`;
      stripe.append(tick);
    }
    stripes.append(stripe);
  }
  block.append(stripes);
  if (mark.kind === "option") {
    block.append(made("b", "mark-name", mark.name), made("span", "mark-more", `${when} · ${mark.where}`));
    if (mark.arrive) block.append(made("span", "mark-more", mark.arrive));
  }
  box.append(block);
  body.append(box);
  if (mark.kind === "option" || !mark.named) return;
  // The name is part of the mark: pointing at it is pointing at the WAY.
  const name = Object.assign(made("span", "way-name", mark.name), { title: box.title });
  Object.assign(name.dataset, box.dataset);
  name.style.left = `calc(${((mark.first + 0.5) / people) * 100}% + 6px)`;
  name.style.top = `${(mark.top + mark.height / 2) * PER_MINUTE}px`;
  body.append(name);
}

function draw(laid) {
  // A column for each PERSON, and one after them for the steps with nobody of the TRIP in them.
  const people = laid.persons.length + (laid.nobody ? 1 : 0);
  const tall = (laid.hours.to - laid.hours.from) * PER_MINUTE;
  const grid = part("calendar");
  grid.style.setProperty("--hour", `${60 * PER_MINUTE}px`);
  grid.replaceChildren();
  if (laid.days.length) {
    const hours = made("div", "hours");
    hours.style.height = `${tall}px`;
    for (let minute = laid.hours.from; minute <= laid.hours.to; minute += 60) {
      const name = made("span", "", hourName(minute));
      name.style.top = `${(minute - laid.hours.from) * PER_MINUTE}px`;
      hours.append(name);
    }
    grid.append(hours);
  }
  // The days are level with each other: where one has words above or below it, all have room.
  const above = laid.days.some((day) => day.bounds.some((bound) => bound.edge === "starts"));
  const below = laid.days.some((day) => day.bounds.some((bound) => bound.edge === "ends"));
  grid.classList.toggle("with-starts", above);
  for (const day of laid.days) {
    const column = made("div", "day");
    column.style.setProperty("--people", Math.max(people, 1));
    const heads = made("div", "people");
    laid.persons.forEach((person, n) => heads.append(nameOf(person, n, "person ")));
    if (laid.nobody) heads.append(nobodyName("person "));
    const body = made("div", "day-body");
    body.style.height = `${tall}px`;
    for (const shut of day.shut) {
      // The hours of this column that its clocks do not show.
      const band = Object.assign(made("div", "shut"), { title: "The clocks do not show these hours in this column." });
      band.style.top = `${shut.top * PER_MINUTE}px`;
      band.style.height = `${shut.height * PER_MINUTE}px`;
      body.append(band);
    }
    for (const shade of day.windows) {
      // A window in which a step with no fixed start can happen: a band behind the marks, with
      // the name of its step at its head. Pointing at it lights up its step.
      const band = Object.assign(made("div", "window-band"), { title: shade.says });
      Object.assign(band.dataset, { of: shade.step, records: shade.records.join(" ") });
      band.style.left = `${(shade.first / people) * 100}%`;
      band.style.width = `${((shade.last - shade.first + 1) / people) * 100}%`;
      band.style.top = `${shade.top * PER_MINUTE}px`;
      band.style.height = `${Math.max(shade.height * PER_MINUTE, 2)}px`;
      band.classList.toggle("goes-on", !shade.begins);
      band.classList.toggle("open-end", !shade.ends);
      band.append(made("span", "window-name", shade.name));
      body.append(band);
    }
    const ticks = new Map();
    day.marks.forEach((mark, index) => put(body, mark, index, people, day.open, ticks));
    // Where the TRIP starts and where it ends: a line across the day. Its words stand above
    // the day for the start and below it for the end, so that they cover no step.
    const words = { starts: made("div", "bound-says"), ends: made("div", "bound-says") };
    for (const bound of day.bounds) {
      const line = made("div", bound.clash ? "bound clash" : "bound");
      line.style.top = `${bound.top * PER_MINUTE}px`;
      line.dataset.record = words[bound.edge].dataset.record = bound.record;
      body.append(line);
      Object.assign(words[bound.edge], { textContent: bound.says, title: bound.says });
      words[bound.edge].classList.toggle("clash", bound.clash);
    }
    column.append(Object.assign(made("h3", "day-name", day.name), { title: day.name }), heads);
    if (above) column.append(words.starts);
    column.append(body);
    if (below) column.append(words.ends);
    grid.append(column);
  }
  grid.hidden = !laid.days.length;
  part("calendar-key").hidden = !laid.days.length;
  // A calendar of what is LOCKed holds nothing that is only in a plan, and no WAY.
  part("calendar-key").classList.toggle("only-locks", !laid.itinerary);
  part("calendar-key").classList.toggle("with-clash", laid.clash);
  part("calendar-key").classList.toggle("with-warnings", laid.warned);
  part("calendar-key").classList.toggle("with-asks", laid.asked);
  part("calendar-key").classList.toggle("with-nobody", laid.nobody);
  part("calendar-key").classList.toggle("with-windows", laid.days.some((day) => day.windows.length));
  part("calendar-says").textContent = laid.says;
  // The steps with no fixed start, each marked where the report names what is about it.
  const untimed = laid.untimed.flatMap((step, n) => {
    const name = Object.assign(made("span", `${step.clash.length ? "clash" : ""}${step.asks.length ? " asked" : ""}`, `${step.name} (${step.who})`), { title: [...(step.finds ? [step.finds] : []), ...step.asks].join("\n") });
    // It is a step of the TRIP: pointing at it lights up that step, and no other.
    Object.assign(name.dataset, { of: step.step, records: tiesOf(step).join(" ") });
    return n ? [", ", name] : [name];
  });
  part("calendar-untimed").replaceChildren("The FILE states no fixed start for these LOCKed OPTIONs: ", ...untimed, ".");
  part("calendar-untimed").hidden = !laid.untimed.length;
}

/**
 * One mark of the strip. It stands for one mark of the calendar, or for several that are too
 * close together to show apart at this width, and then it says so.
 */
function bar(mark, people) {
  const [one] = mark.of;
  const several = mark.of.length > 1;
  // A mark for several has the edges of each of them: it is dashed where one of them does not
  // start there, and fades where one of them may not end there.
  const any = (holds) => mark.of.some(holds);
  const looks = several ? `several${any((each) => !each.begins) ? " goes-on" : ""}${any((each) => !each.ends) ? " no-end" : ""}${any((each) => each.clash.length) ? " clash" : ""}${any((each) => each.warns.length) ? " warned" : ""}${any((each) => each.asks.length) ? " asked" : ""}` : looksOf(one);
  const box = made("div", `bar ${looks}${mark.small ? " small" : ""}`);
  // It names each of them, with its times and with what the report says of it.
  const said = (each) => [`${each.name}, ${each.late ? `${each.when}, ${each.late}` : each.when}`, ...[...(each.arrive ? [each.arrive] : []), ...(each.finds ? [each.finds] : []), ...each.warns, ...each.asks].map((words) => `    ${words}`)];
  box.title = several ? [`${mark.of.length} steps too close together to show apart at this width:`, ...mark.of.flatMap(said)].join("\n") : wordsOf(one);
  // A click goes to the first of the marks that it stands for. So do Enter and Space, and
  // the mark says that it can be pressed.
  box.setAttribute("role", "button");
  Object.assign(box.dataset, {
    of: [...new Set(mark.of.map((each) => each.step))].join(" "),
    records: [...new Set(mark.of.flatMap(tiesOf))].join(" "),
    day: one.day,
    mark: one.index,
  });
  box.style.left = `${mark.x}px`;
  box.style.width = `${mark.w}px`;
  box.style.top = `${((mark.first + mark.lane / mark.lanes) / people) * 100}%`;
  box.style.height = `${((mark.last - mark.first + 1) / mark.lanes / people) * 100}%`;
  // A block for an OPTION, with its name where there is room. A line along each PERSON's row
  // for a WAY, or a tick for a WAY that is too short to draw. Two ticks, one above the other,
  // for several marks. Only a tick itself answers the pointer, so that what it sits on can be
  // reached too.
  if (several) box.append(Object.assign(made("i", `bar-several ${hueOf(one, mark.first)}`), { title: box.title }));
  else if (one.kind === "option") box.append(made("i", "bar-block"), made("b", "bar-name", one.name));
  else if (mark.small) box.append(Object.assign(made("i", `bar-tick ${hueOf(one, mark.first)}`), { title: box.title }));
  else for (let row = mark.first; row <= mark.last; row += 1) box.append(made("i", `bar-line ${hueOf(one, row)}`));
  return box;
}

/**
 * The strip above the calendar: all its days, with a row for each PERSON and time from left to
 * right. It holds the marks of the calendar. So pointing at a step on it lights up the same
 * step below, and what the report says of it. A calendar of one day has no strip.
 */
function drawStrip(laid) {
  onStrip = laid;
  const box = part("strip");
  box.replaceChildren();
  box.hidden = part("strip-says").hidden = true;
  // The strip is laid out in the pixels that the page has for its rows. A page with next to
  // none has no strip.
  stripRoom = part("calendar-part").clientWidth;
  const strip = turn && laid && stripRoom - EDGES >= NARROWEST ? turn(laid, stripRoom - EDGES) : null;
  if (strip === null) return;
  box.hidden = part("strip-says").hidden = false;
  const people = Math.max(strip.persons.length + (strip.nobody ? 1 : 0), 1);
  box.style.setProperty("--people", people);
  box.style.setProperty("--row", `${strip.row}px`);
  const names = made("div", "strip-people");
  strip.persons.forEach((person, n) => names.append(nameOf(person, n, "")));
  if (strip.nobody) names.append(nobodyName(""));
  const days = made("div", "strip-days");
  const rows = made("div", "strip-rows");
  days.style.width = rows.style.width = `${strip.wide}px`;
  for (const day of strip.days) {
    if (!day.w) continue;
    const name = Object.assign(made("span", "strip-day", day.short), { title: day.name });
    name.style.left = `${day.x}px`;
    name.style.width = `${day.w}px`;
    days.append(name);
    if (!day.x) continue;
    // Where the strip leaves hours out before a day, the line between the days is double.
    const edge = made("i", day.gap ? "strip-edge gap" : "strip-edge");
    edge.style.left = `${day.x}px`;
    rows.append(edge);
  }
  for (const mark of strip.marks) rows.append(bar(mark, people));
  for (const bound of strip.bounds) {
    const line = Object.assign(made("i", bound.clash ? "strip-bound clash" : "strip-bound"), { title: bound.says });
    line.style.left = `${bound.x}px`;
    line.dataset.record = bound.record;
    rows.append(line);
  }
  box.append(made("span", ""), days, names, rows);
  part("strip-says").textContent = strip.says;
}

/**
 * An entry on a card: an OPTION on the card of a WANT or of a CAPABILITY, or a BOOKING or an
 * OFFER on the card of the rights to an OPTION. It has its name, what the FILE says of it, and
 * who is in it or uses it, where the page says so. `of` says what the entry is a drawing of,
 * and it is tied to its one FACT. `plain` says that the entry is drawn full: the OPTION
 * SATISFIES the WANT or requires the CAPABILITY, or the BOOKING secures a right. `more` holds
 * what the page says under that: who takes part, and what the report says of a plan.
 */
function entry(thing, of, plain, ...more) {
  const under = more.filter(Boolean);
  const item = made("li", `entry${plain ? "" : " not"}${edges(thing)}`);
  item.title = [thing.name, thing.says, ...under, ...marks(thing)].join("\n");
  Object.assign(item.dataset, { of, records: tiesOf(thing).join(" ") });
  item.append(made("b", "entry-name", thing.name), made("span", "entry-says", thing.says));
  for (const words of under) item.append(made("span", "entry-takes", words));
  return item;
}

/**
 * What is still open about the TRIP, above everything else that the page draws: what the
 * report names as ruling out every plan, the cases in which it says the trip works, what it
 * warns of, and the OPTIONs of a plan that no LOCK decides. Each item is tied like a line of
 * the report about it, so pointing at one lights up its step, its records and its lines. With
 * no report on the FILE, the page has no such list.
 */
function drawOpen(shown) {
  const box = part("open");
  box.replaceChildren();
  part("open-part").hidden = shown.says === "";
  part("open-says").textContent = shown.says;
  // A line that the list takes from the report as it is: a drawing of what that line is
  // about, and of nothing else. It is set in where the report sets it in.
  const further = (line) => {
    const words = made("span", line.inset ? "open-under" : "open-first", line.says);
    if (line.of.length) words.dataset.of = line.of.join(" ");
    return words;
  };
  // A paragraph that the report sets out of a list, a line of it to a line.
  const paragraph = (lines) => {
    const words = made("p", "open-also");
    for (const line of lines) words.append(further(line));
    return words;
  };
  for (const group of shown.groups) {
    // What the report says before the heading of the group, a paragraph for each of its own.
    for (const lines of group.first ?? []) box.append(paragraph(lines));
    if (group.says) box.append(made("p", "open-kind", group.says));
    const list = made("ul", "card-options");
    // A list that shows no bullets is no list to some browsers. This one says that it is one,
    // so that a reader who hears the page hears how many things are open.
    list.setAttribute("role", "list");
    for (const item of group.items) {
      // An OPTION that nobody has decided is drawn like what the FILE does not state.
      const row = made("div", `entry ${item.mark || "not"}`);
      row.title = [item.name, item.says, item.when].filter(Boolean).join("\n");
      if (item.of.length) row.dataset.of = item.of.join(" ");
      if (item.records.length) row.dataset.records = item.records.join(" ");
      if (item.name) row.append(made("b", "entry-name", item.name));
      row.append(made("span", "entry-says", item.says));
      if (item.when) row.append(made("span", "entry-takes", item.when));
      // One thing of the list for each item, so that the list holds as many as it counts.
      const whole = made("li", "open-item");
      whole.append(row);
      // A step that no LOCK decides: the person can decide it, while the page says "Editing".
      if (item.decide) {
        whole.dataset.option = item.decide.lock;
        const offer = offered();
        const add = act("Add this LOCK", item.decide);
        // Its name says what it decides, for a reader who goes from button to button.
        add.setAttribute("aria-label", `Add this LOCK: ${[item.name, item.says].filter(Boolean).join(", ")}`);
        offer.append(add);
        whole.append(offer);
      }
      // What the report sets under the line of the item is under the item's own words, and
      // no part of them: pointing at such a line lights up what that line is about, as in
      // the report.
      if (item.more.length) {
        const under = made("div", "open-more");
        for (const line of item.more) under.append(further(line));
        whole.append(under);
      }
      list.append(whole);
    }
    box.append(list);
    // What the report says after these, a paragraph for each of its own.
    for (const lines of group.also) box.append(paragraph(lines));
  }
}

/**
 * The WANTs of the FILE: each with for whom it is a must or a must-not, and under it the
 * OPTIONs that the FILE says SATISFY it or do not, with who takes part in each. An OPTION that
 * the calendar holds is tied to its step, so pointing at it lights up that step.
 */
function drawWants(shown) {
  const box = part("wants");
  box.replaceChildren();
  part("wants-part").hidden = !shown.wants.length;
  part("wants-says").textContent = shown.says;
  for (const want of shown.wants) {
    const card = Object.assign(made("article", `card${edges(want)}`), { title: marks(want).join("\n") });
    Object.assign(card.dataset, { of: `want:${want.id}`, records: tiesOf(want).join(" ") });
    card.append(made("h3", "card-name", want.name));
    for (const words of [want.holds, want.ends]) if (words) card.append(made("p", "card-holds", words));
    const options = made("ul", "card-options");
    for (const option of want.options) options.append(entry(option, drawingOf(option, option.option), option.degree > 0, option.takes));
    if (want.options.length) card.append(options);
    if (want.whole) card.append(made("p", "card-whole", want.whole));
    box.append(card);
  }
}

/**
 * A row for a PERSON, an OPTION or a WAY of the FILE: its name and where it is, and then what
 * the page says of it, in columns. `of` says what the row is a drawing of.
 */
function item(thing, of, columns) {
  const row = Object.assign(made("article", `item${edges(thing)}`), { title: marks(thing).join("\n") });
  Object.assign(row.dataset, { of, records: tiesOf(thing).join(" ") });
  const head = made("div", "item-head");
  head.append(made("h3", "item-name", thing.name), made("p", "item-where", thing.where));
  row.append(head);
  for (const column of columns) {
    const said = made("div", "item-said");
    for (const words of column) if (words) said.append(made("p", "", words));
    row.append(said);
  }
  return row;
}

/**
 * Every PERSON of the FILE, a row for each: where the FILE says they start from, where a WANT
 * has them end the TRIP, and which BUDGETs they may draw on. The row has the colour of the
 * PERSON's column in the calendar.
 */
function drawPersons(shown) {
  const box = part("persons");
  box.replaceChildren();
  part("persons-part").hidden = !shown.persons.length;
  part("persons-says").textContent = shown.says;
  shown.persons.forEach((person, n) => {
    const row = item(person, `person:${person.id}`, [person.ends, person.pays]);
    row.classList.add("of-a-person", `p${n % HUES}`);
    box.append(row);
  });
}

/**
 * Every PLACE of the FILE, a card for each: who starts from it, which OBJECTs are there when
 * the TRIP starts, and who must or would rather end the TRIP there, and under that the OPTIONs and the WAYs
 * that are at it or go from it or to it. An OPTION that the calendar holds is tied to its
 * step, and a WAY to each step in which somebody takes it, so pointing at one lights up those
 * steps.
 */
function drawPlaces(shown) {
  const box = part("places");
  box.replaceChildren();
  part("places-part").hidden = !shown.places.length;
  part("places-says").textContent = shown.says;
  for (const place of shown.places) {
    const card = Object.assign(made("article", `card${edges(place)}`), { title: marks(place).join("\n") });
    Object.assign(card.dataset, { of: `place:${place.id}`, records: tiesOf(place).join(" ") });
    card.append(made("h3", "card-name", place.name));
    for (const words of place.holds) card.append(made("p", "card-holds", words));
    const entries = made("ul", "card-options");
    for (const option of place.options) entries.append(entry(option, drawingOf(option, option.option), true, option.takes));
    for (const way of place.ways) entries.append(entry(way, drawingOfAWay(way.steps, way.way), true, way.takes));
    if (entries.children.length) card.append(entries);
    box.append(card);
  }
}

/**
 * Every OPTION of the FILE, a row for each: where it is, what the FILE says of its start and
 * its length, and who is in it. An OPTION that the calendar holds is tied to its step, so
 * pointing at it lights up that step.
 */
function drawOptions(shown) {
  const box = part("options");
  // Where the keyboard is on the button of a LOCK, it is there again afterwards.
  const on = document.activeElement?.closest?.("#options .decide")?.dataset.key ?? null;
  box.replaceChildren();
  part("options-part").hidden = !shown.options.length;
  part("options-says").textContent = shown.says;
  for (const option of shown.options) {
    const row = item(option, drawingOf(option, option.id), [[option.when, option.takes, option.arrive, option.right], [option.lock, ...option.undone, option.plan]]);
    row.dataset.option = option.id;
    // Each LOCK for it that holds: the person can take it back, while the page says "Editing".
    for (const lock of option.locks) row.append(heldLock(lock, option));
    box.append(row);
  }
  if (on !== null) lockOf(on)?.querySelector("button").focus();
  // The page asks the reason for taking back a LOCK as it drew it. Where it no longer
  // draws the LOCK so, it no longer asks.
  if (asking !== null && !shown.options.some((option) => option.locks.some((lock) => sameLock(shownAs(lock, option), asking)))) unask();
}

/**
 * A LOCK as the page shows it: the view that the page hears, the OPTION by its id and its
 * name, the id of the LOCK, and the page's words for it, which name its PERSONs.
 */
const shownAs = (lock, option) => ({ view: state.view, option: option.id, name: option.name, id: lock.id, says: lock.says });

/** Whether these two are one LOCK, shown in one way. The page's words for a LOCK hold its id. */
const sameLock = (one, other) => ["view", "option", "name", "says"].every((each) => one[each] === other[each]);

/**
 * Put the question away: the page asks no more, and the box closes, in one step. A
 * question that is asked again at once is a new one. The keyboard goes back to the button
 * of that LOCK, where the page still draws it. This gives the id of the LOCK.
 */
function putAway() {
  const { id } = asking;
  asking = null;
  part("back").close();
  lockOf(id)?.querySelector("button").focus();
  return id;
}

/** Put the question away where the page no longer shows its LOCK as it was, and say so. */
function unask() {
  tell(`The page no longer shows LOCK ${putAway()} as it was. Nothing was sent.`, state.view);
}

/** A box for what the page offers to decide: it is there only while the page says "Editing". */
function offered() {
  const box = made("div", "decide");
  box.hidden = !editing;
  return box;
}

/** A button that sends a DECISION when it is pressed. */
function act(words, decision) {
  const button = made("button", "", words);
  button.type = "button";
  button.dataset.decision = JSON.stringify(decision);
  return button;
}

/** What the page offers for the LOCK of this id, where it draws one. */
const lockOf = (id) => [...document.querySelectorAll("#options .decide")].find((each) => each.dataset.key === id);

/**
 * One LOCK that holds, by its id, with the button that takes it back. The button asks for
 * the reason first: a DECISION that undoes a LOCK states why.
 */
function heldLock(lock, option) {
  const held = offered();
  held.dataset.key = lock.id;
  const ask = made("button", "", "Take it back");
  ask.type = "button";
  ask.setAttribute("aria-label", `Take it back: ${lock.id}`);
  ask.addEventListener("click", () => askWhy(lock, option));
  held.append(made("span", "", lock.says), ask);
  return held;
}

/** Ask why this LOCK is taken back, in the box that holds the question. */
function askWhy(lock, option) {
  if (!editing || decides === null) return;
  asking = shownAs(lock, option);
  part("back-of").textContent = option.name;
  part("back-says").textContent = lock.says;
  const again = kept !== null && sameLock(kept, asking);
  const why = part("back-why");
  why.value = again ? kept.why : "";
  offer();
  part("back").showModal();
  // The person types on at the end of a reason that is there again.
  why.setSelectionRange(why.value.length, why.value.length);
}

/** What the page says of a DECISION that it sent to this view, or nothing. */
function tell(words, view = null) {
  part("decided").textContent = words;
  toldBy = view;
}

/**
 * Whether each button that leads to a DECISION can be pressed now, and why not where it
 * cannot. None can where the page does not draw the FILE as it is now, while a DECISION is on
 * its way to the view that the page hears, and for a state of the FILE that a DECISION was
 * sent for. The button that takes a LOCK back needs a reason that the view takes too. What
 * keeps it from being pressed is said under the reason.
 */
function offer() {
  const used = decides !== null && spent.get(decides.view) === decides.revision;
  const why =
    part("deciding").value === ""
      ? "Say who is deciding, at the top of the page."
      : decides === null
      ? state.lost
        ? "The view is not answering. The page sends nothing until it hears the view again."
        : "The page does not show the FILE as it is now."
      : pending.has(decides.view)
        ? "A DECISION is on its way to the view."
        : used
          ? "The page sent a DECISION for this state of the FILE. It waits for the view to tell it of the FILE as it is now."
          : "";
  for (const button of document.querySelectorAll(".decide button")) {
    button.disabled = why !== "";
    button.title = why;
  }
  const lack = why || lacks(part("back-why").value);
  part("back-send").disabled = lack !== "";
  part("back-lacks").textContent = lack;
}

/**
 * Send a DECISION to the view, for the state of the FILE that the page draws, and say what
 * the view answers, as state.js reads it. The view writes the DECISION only where the FILE
 * is still in that state. The page changes nothing that it draws: the view tells it of the
 * new FILE as of every change. After anything but a refusal that left the FILE as it was,
 * the page offers nothing more for this state.
 */
async function send(decision, option) {
  if (!editing || decides === null || pending.has(decides.view) || part("deciding").value === "") return;
  const sentFor = decides;
  about = { view: sentFor.view, option, refused: null };
  settle();
  pending.add(sentFor.view);
  offer();
  tell("Waiting for the view to answer.", sentFor.view);
  let status = null;
  let body = null;
  try {
    const by = part("deciding").value;
    const reply = await fetch("decisions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...sentFor, decision: { ...decision, by } }) });
    body = await reply.json();
    status = reply.status;
  } catch {
    // Nothing came back, or what came back is no JSON: a gateway answers so where it does
    // not reach the view. The view itself always answers a DECISION as JSON.
  }
  pending.delete(sentFor.view);
  const answer = heard(status, body);
  if (!answer.again) spent.set(sentFor.view, sentFor.revision);
  // The answer is about the FILE of the view that the DECISION went to. Where the page hears
  // another view by now, it says no more than that.
  if (state.view === sentFor.view) tell(answer.says, sentFor.view);
  else tell("The DECISION went to a view that the page no longer hears.", state.view);
  if (about !== null && about.view === sentFor.view && about.option === option) about.refused = answer.refused ? answer.says : null;
  offer();
  settle();
}

/**
 * Where the page sent a DECISION about an OPTION: a refusal is said beside that OPTION too,
 * in the list of what is open and among the OPTIONs, wherever the page draws it. And where the
 * page took away the button that the keyboard was on, the keyboard goes to that OPTION: to its
 * first button that is there, or else to its row among the OPTIONs. A refusal is said there as
 * long as the page says it above. Nothing is said or moved for a view that the page no longer
 * hears.
 */
function settle() {
  for (const each of document.querySelectorAll(".decided-here")) each.remove();
  if (about === null || state.view !== about.view) return;
  const rows = [...document.querySelectorAll("#open [data-option], #options [data-option]")].filter((each) => each.dataset.option === about.option);
  // It is said beside the OPTION as long as the page says it above.
  if (about.refused !== null && part("decided").textContent === about.refused) for (const row of rows) row.append(Object.assign(made("p", "decided-here", about.refused), { role: "status" }));
  const lost = document.activeElement === null || document.activeElement === document.body;
  if (!lost || !rows.length) return;
  const button = rows.flatMap((row) => [...row.querySelectorAll(".decide:not([hidden]) button")])[0];
  const row = rows.find((each) => each.closest("#options")) ?? rows[0];
  const to = button ?? row;
  if (!to.hasAttribute("tabindex") && to === row) row.tabIndex = -1;
  to.focus();
}

/**
 * The rights to the OPTIONs of the FILE: a card for each OPTION that needs a right or has one
 * in the FILE, with its BOOKINGs and its OFFERs. A BOOKING secures a right, and is drawn full.
 * An OFFER is a place that can still be bought. Each is a thing of its own, tied to its FACT.
 */
function drawRights(shown) {
  const box = part("rights");
  box.replaceChildren();
  part("rights-part").hidden = !shown.rights.length;
  part("rights-says").textContent = shown.says;
  for (const rights of shown.rights) {
    const card = Object.assign(made("article", `card${edges(rights)}`), { title: marks(rights).join("\n") });
    Object.assign(card.dataset, { of: `rights:${rights.option}`, records: tiesOf(rights).join(" ") });
    card.append(made("h3", "card-name", rights.name), made("p", "card-holds", rights.needs));
    if (rights.things !== null) card.append(made("p", "card-holds", rights.things));
    const entries = made("ul", "card-options");
    for (const booking of rights.bookings) entries.append(entry(booking, `booking:${booking.id}`, true, ...booking.terms, ...booking.now, booking.uses));
    for (const offer of rights.offers) entries.append(entry(offer, `offer:${offer.id}`, false, offer.uses));
    if (entries.children.length) card.append(entries);
    card.append(made("p", "card-whole", rights.whole));
    for (const words of rights.closed) card.append(made("p", "card-whole", words));
    box.append(card);
  }
}

/**
 * The BUDGETs of the FILE: a card for each, with the caps on it, the caps on it that are
 * undone, and what the BOOKINGs state that they paid from it. A cap is a thing of its own. A payment is a drawing of its BOOKING.
 * The payments that name no BUDGET come last, on a card of their own.
 */
function drawBudgets(shown) {
  const box = part("budgets");
  box.replaceChildren();
  part("budgets-part").hidden = !shown.budgets.length;
  part("budgets-says").textContent = shown.says;
  const paid = (booking) => entry(booking, `booking:${booking.id}`, true, null);
  for (const budget of shown.budgets) {
    const card = made("article", "card");
    card.dataset.of = `budget:${budget.id}`;
    card.append(made("h3", "card-name", budget.name), made("p", "card-holds", budget.holds));
    const entries = made("ul", "card-options");
    for (const cap of budget.caps) entries.append(entry(cap, `cap:${cap.id}`, true, cap.plan));
    // A cap that is undone is a thing of its own too, drawn as what does not hold.
    for (const cap of budget.undone) entries.append(entry(cap, `cap:${cap.id}`, false, cap.undone));
    for (const booking of budget.payments) entries.append(paid(booking));
    if (entries.children.length) card.append(entries);
    if (budget.whole) card.append(made("p", "card-whole", budget.whole));
    box.append(card);
  }
  if (shown.unnamed.length) {
    const card = made("article", "card");
    card.append(made("h3", "card-name", "No BUDGET named"), made("p", "card-holds", "These BOOKINGs state a payment, and not which BUDGET the money came from."));
    const entries = made("ul", "card-options");
    for (const booking of shown.unnamed) entries.append(paid(booking));
    card.append(entries);
    box.append(card);
  }
}

/**
 * Every WAY of the FILE, a row for each: where it goes, how long it takes, and who takes it in
 * the plan. A WAY is tied to each step in which somebody takes it, so pointing at it lights up
 * those steps. Under the WAYs comes each FACT that the FILE lists every way of some travel: a
 * thing of its own.
 */
function drawWays(shown) {
  const box = part("ways");
  const travel = part("travel");
  box.replaceChildren();
  travel.replaceChildren();
  part("ways-part").hidden = !shown.ways.length && !shown.travel.length;
  part("ways-says").textContent = shown.says;
  box.hidden = !shown.ways.length;
  travel.hidden = !shown.travel.length;
  for (const way of shown.ways) box.append(item(way, drawingOfAWay(way.steps, way.id), [[way.takes], way.plan]));
  for (const fact of shown.travel) {
    const line = Object.assign(made("li", `in-full${fact.clash.length ? " clash" : ""}`, fact.says), { title: fact.finds ?? "" });
    Object.assign(line.dataset, { of: `travel:${fact.record}`, records: fact.records.join(" ") });
    travel.append(line);
  }
}

/**
 * The CAPABILITIES of the FILE: each with every PERSON and what the FILE says of them, and
 * under it the OPTIONs that the FILE says require it or do not, with who takes part in each
 * and who meets what it requires. An OPTION that the calendar holds is tied to its step, so
 * pointing at it lights up that step.
 */
function drawCapabilities(shown) {
  const box = part("capabilities");
  box.replaceChildren();
  part("capabilities-part").hidden = !shown.capabilities.length;
  part("capabilities-says").textContent = shown.says;
  for (const capability of shown.capabilities) {
    const card = Object.assign(made("article", `card${edges(capability)}`), { title: marks(capability).join("\n") });
    Object.assign(card.dataset, { of: `capability:${capability.id}`, records: tiesOf(capability).join(" ") });
    card.append(made("h3", "card-name", capability.name));
    const people = made("ul", "able");
    for (const person of capability.people) {
      const item = made("li", `has${person.has === true ? " yes" : person.has === false ? " no" : " unsaid"}${edges(person)}`);
      item.title = [`${person.name}: ${person.says}`, ...marks(person)].join("\n");
      // What the FILE says of one PERSON and one CAPABILITY is a thing of its own.
      Object.assign(item.dataset, { of: `capability:${capability.id}:${person.person}`, records: tiesOf(person).join(" ") });
      item.append(made("b", "has-name", `${person.name}:`), made("span", "has-says", person.says));
      people.append(item);
    }
    card.append(people);
    const options = made("ul", "card-options");
    for (const option of capability.options) options.append(entry(option, drawingOf(option, option.option), option.of !== "none", option.meets ? `${option.takes} ${option.meets}` : option.takes));
    if (capability.options.length) card.append(options);
    if (capability.whole) card.append(made("p", "card-whole", capability.whole));
    box.append(card);
  }
}

/**
 * The OBJECTs of the FILE: a card for each, with where it is when the TRIP starts, and under
 * it the OPTIONs that the FILE says require it or do not, those that it says refuse it or do
 * not, and those that it says hand it over, keep it or leave it alone. An OPTION that the
 * calendar holds is tied to its step.
 */
function drawObjects(shown) {
  const box = part("objects");
  box.replaceChildren();
  part("objects-part").hidden = !shown.objects.length;
  part("objects-says").textContent = shown.says;
  for (const thing of shown.objects) {
    const card = Object.assign(made("article", `card${edges(thing)}`), { title: marks(thing).join("\n") });
    Object.assign(card.dataset, { of: `object:${thing.id}`, records: tiesOf(thing).join(" ") });
    card.append(made("h3", "card-name", thing.name), made("p", "card-holds", thing.starts));
    if (thing.plan) card.append(made("p", "card-plan", thing.plan));
    const options = made("ul", "card-options");
    for (const option of [...thing.requires, ...thing.refuses, ...thing.rights, ...thing.might, ...thing.transfers]) options.append(entry(option, drawingOf(option, option.option), option.does, option.takes, option.plan));
    if (options.children.length) card.append(options);
    if (thing.together) card.append(made("p", "card-plan card-together", thing.together));
    for (const words of thing.whole) card.append(made("p", "card-whole", words));
    box.append(card);
  }
}

/**
 * The parts of the page that show what the FILE holds, beside its calendar. Each is loaded by
 * itself and put on the page once for each TRIP. `words` is what puts the part in words, once
 * the page has loaded it, and `of` is the TRIP that the part on the page is of.
 */
const held = [
  { id: "open-part", load: () => import("./open.js"), name: "open", draw: drawOpen, words: null, of: undefined },
  { id: "persons-part", load: () => import("./persons.js"), name: "persons", draw: drawPersons, words: null, of: undefined },
  { id: "places-part", load: () => import("./places.js"), name: "places", draw: drawPlaces, words: null, of: undefined },
  { id: "wants-part", load: () => import("./wants.js"), name: "wants", draw: drawWants, words: null, of: undefined },
  { id: "options-part", load: () => import("./options.js"), name: "options", draw: drawOptions, words: null, of: undefined },
  { id: "rights-part", load: () => import("./rights.js"), name: "rights", draw: drawRights, words: null, of: undefined },
  { id: "budgets-part", load: () => import("./budgets.js"), name: "budgets", draw: drawBudgets, words: null, of: undefined },
  { id: "ways-part", load: () => import("./ways.js"), name: "ways", draw: drawWays, words: null, of: undefined },
  { id: "capabilities-part", load: () => import("./capabilities.js"), name: "capabilities", draw: drawCapabilities, words: null, of: undefined },
  { id: "objects-part", load: () => import("./objects.js"), name: "objects", draw: drawObjects, words: null, of: undefined },
];

/** The calendar part says this, and shows no calendar. */
function noCalendar(words) {
  drawStrip(null);
  part("calendar").hidden = part("calendar-key").hidden = part("calendar-untimed").hidden = true;
  part("calendar-says").textContent = words;
  // Nothing in this part is marked now, whatever an earlier calendar held.
  noted("calendar-part", null, false, false);
}

/** The report in words on the page: line by line where its lines are tied, and whole where not. */
function write(text, tied) {
  const report = part("report");
  // These are other lines than before: the report shows the ones of the drawing pointed at anew.
  revealedFor = null;
  if (tied === null) {
    report.textContent = text || "";
    return;
  }
  report.replaceChildren();
  tied.forEach((line, n) => {
    const words = made("span", line.warns ? "row warns" : "row", line.text);
    // A line is about the step that it shows or warns of, and about each OFFER that it says
    // somebody buys a place of, or the BUDGET that it states.
    const about = [...(line.step === null ? [] : [line.step]), ...line.about];
    if (about.length) words.dataset.of = about.join(" ");
    if (line.record !== null) words.dataset.record = line.record;
    if (line.case !== null) words.dataset.record = `case:${line.case}`;
    report.append(words, n + 1 < tied.length ? "\n" : "");
  });
}

/**
 * Pointing at a drawing lights up every drawing of the same thing, and the lines of the report
 * that the drawing pointed at is tied to: the line of its step in the plan, what the report
 * warns of there, and the lines of its own records and cases. A drawing has the records of
 * what it shows. A mark and a row have every record about their OPTION. An OPTION under a WANT
 * has the one FACT about the two, so pointing at it picks out that FACT. Pointing lights up no
 * drawing of another thing, though a record or a case may be about both. `data-of` says what a
 * drawing is of: a step of the TRIP, an OPTION or a WAY that is no step, a PERSON, a PLACE, a WANT, a
 * CAPABILITY, what the FILE says of one PERSON and one CAPABILITY, the rights to an OPTION, a
 * BOOKING, an OFFER, a BUDGET, a cap, an OBJECT, or a FACT that the FILE lists every way of
 * some travel. A WAY that somebody takes several times is a drawing of each
 * of those steps.
 *
 * The line of a record or of a case, and a time of the TRIP, are of no thing. Pointing at one
 * lights up everything that is tied to it. A drawing that is tied to it is a drawing of what
 * the line is about, so every other drawing of that thing lights up too.
 */
function light(target) {
  const tied = TIED;
  const from = target instanceof Element ? target.closest(tied) : null;
  const all = [...document.querySelectorAll(tied)];
  const ids = (each) => [each.dataset.record, ...(each.dataset.records ?? "").split(" ")].filter(Boolean);
  // A mark of the strip can stand for several steps.
  const thingsOf = (each) => (each.dataset.of ?? "").split(" ").filter(Boolean);
  const isLine = (each) => each.classList.contains("row");
  const records = new Set(from ? ids(from) : []);
  const shares = (each) => ids(each).some((id) => records.has(id));
  const things = new Set(from ? thingsOf(from) : []);
  const ofAThing = things.size > 0;
  // What a line is about: each thing with a drawing of its own that is tied to the line.
  if (from !== null && !ofAThing) {
    for (const each of all) if (!isLine(each) && thingsOf(each).length === 1 && shares(each)) things.add(thingsOf(each)[0]);
  }
  for (const each of all) {
    const theirs = thingsOf(each);
    const ofThese = theirs.some((thing) => things.has(thing));
    const same = ofAThing ? (theirs.length ? ofThese : shares(each)) : shares(each) || (ofThese && !isLine(each));
    each.classList.toggle("lit", from !== null && same);
  }
  reveal(from);
}

/**
 * Where the report scrolls by itself beside the drawings, pointing at a drawing brings the
 * first of its lines into view there, unless one of them is in view already.
 *
 * Only the report scrolls, so the drawing stays under the pointer. And the report moves once
 * for a drawing: while the pointer stays on that drawing, the reader's own scrolling stands.
 * A drawing is known by what it is of and what it is tied to, so the line of a WAY and its
 * name beside it are one drawing.
 */
function reveal(from) {
  const drawing = from === null ? null : keyOf(from);
  const entered = drawing !== revealedFor;
  revealedFor = drawing;
  const report = part("report");
  if (!entered || from === null || report.contains(from) || report.scrollHeight <= report.clientHeight) return;
  // What the reader sees of the report: the part of it that is in the window. A window too
  // short for the panes shows the upper part only.
  const pane = report.getBoundingClientRect();
  const box = { top: Math.max(pane.top, 0), bottom: Math.min(pane.bottom, innerHeight) };
  const lines = [...report.querySelectorAll(".row.lit")].map((line) => line.getBoundingClientRect());
  if (!lines.length || box.bottom <= box.top || lines.some((at) => at.top >= box.top && at.bottom <= box.bottom)) return;
  // The middle of the first line goes to the middle of what the reader sees of the report.
  report.scrollTop += (lines[0].top + lines[0].bottom) / 2 - (box.top + box.bottom) / 2;
}

/**
 * What the reader points at: with the pointer, or with the keyboard. It is what they used
 * last that counts. After a key, it is the drawing that the keyboard is on, or nothing. After
 * a move or a press of the pointer, it is what the pointer is on, and where that is nothing
 * drawn, the drawing that the keyboard is on. `under` is what the pointer is on, where the
 * browser has just said so.
 */
function pointedAt(under = [...document.querySelectorAll(":hover")].pop() ?? null) {
  const held = document.activeElement !== null && document.activeElement.matches(TIED) ? document.activeElement : null;
  if (byKeys) return held;
  return under instanceof Element && under.closest(TIED) !== null ? under : held;
}

/** What is pointed at is lit again, after the page has written or drawn anew. */
function lightAgain() {
  requestAnimationFrame(() => light(pointedAt()));
}

/** The drawings of one part that a reader can get to, in the order of the page. */
function drawingsIn(group) {
  return [...group.querySelectorAll(TIED)].filter((each) => each.offsetParent !== null);
}

/**
 * The keyboard reaches what the pointer does. In each part of the page, and in the report,
 * one drawing takes the keyboard by Tab: the one that it was on last there, or the first. The
 * arrow keys, Home and End move from it to the others of that part. So a part is one stop for
 * Tab, however many drawings it holds. The drawing that the keyboard is on is lit as under
 * the pointer.
 *
 * The page never moves the keyboard by itself. Where it draws a part again, the drawings of
 * that part are new ones, and Tab stops at the first. A drawing that the keyboard was on is
 * then gone: the keyboard is on nothing, nothing is lit by it, and the next Tab goes on from
 * where it was. The page does not guess which new drawing is the old one.
 */
function reach() {
  for (const group of document.querySelectorAll(GROUPS)) {
    const all = drawingsIn(group);
    const stop = all.find((each) => each.getAttribute("tabindex") === "0") ?? all[0];
    for (const each of all) each.tabIndex = each === stop ? 0 : -1;
  }
}

/**
 * What the row of links says of one part of the page: how many things the part holds, where
 * that is a number worth saying, and whether something in it has the red edge or the yellow
 * edge. The part is drawn, and this is noted on it.
 */
function noted(id, count, clash, asked) {
  Object.assign(part(id).dataset, { count: count === null ? "" : String(count), clash: clash ? "yes" : "", asked: asked ? "yes" : "" });
}

/**
 * The row of links to the parts that the page shows now, in the order of the page: the
 * calendar, each part that shows what the FILE holds, and the report. A link has the heading
 * of its part, how many things the part holds, and the red or the yellow edge where something
 * in the part has it. So a reader of a long page sees where the report names something, and
 * gets there with one click or from the keyboard. A page with one part has no such row.
 */
function drawContents() {
  const parts = [...document.querySelectorAll("#drawings > section, #report-part")].filter((each) => !each.hidden);
  const row = part("contents");
  row.hidden = parts.length < 2;
  // A link stays where it is while its part is on the page, so the keyboard keeps its place
  // on it when the page says more. The parts and the links are both in the order of the page.
  const have = new Map([...row.children].map((link) => [link.getAttribute("href"), link]));
  let last = null;
  for (const each of parts) {
    const href = `#${each.id}`;
    let link = have.get(href);
    if (link === undefined) {
      link = Object.assign(made("a", "to"), { href });
      link.append(made("span", "", ""), made("span", "count", ""));
      row.insertBefore(link, last === null ? row.firstChild : last.nextSibling);
    }
    have.delete(href);
    last = link;
    const clash = each.dataset.clash === "yes";
    const asked = each.dataset.asked === "yes";
    // A part that is pale shows what is not of the FILE as it is now, and so does its link.
    const old = each.classList.contains("old");
    link.className = `to${clash ? " clash" : ""}${asked ? " asked" : ""}${old ? " old" : ""}`;
    link.firstChild.textContent = each.querySelector("h2").textContent;
    link.lastChild.textContent = each.dataset.count ?? "";
    // The page knows of a change to the FILE only where the view told it of one.
    const why = row.dataset.lost === "yes" ? "What this part shows is the last that the view sent." : "What this part shows is on the FILE as it was before.";
    link.title = [
      ...(clash ? ["The report names something here among what rules out every plan."] : []),
      ...(asked ? ["The report names something here that the reader should look at: a yellow edge marks it."] : []),
      ...(old ? [why] : []),
    ].join("\n");
  }
  // A link whose part is gone goes too. The page puts the keyboard on no other link.
  for (const gone of have.values()) gone.remove();
  // A page that is opened at one of its parts goes to that part when the part is drawn. It
  // goes there again each time it draws more, since what is drawn above moves the part. That
  // ends with the report, once every file of the page has come, or as soon as the reader
  // moves the page themselves.
  if (toPart !== null) {
    const target = parts.find((each) => `#${each.id}` === toPart);
    if (target !== undefined) {
      if (coming === 0 && !part("report-part").hidden) toPart = null;
      // The row may have changed in this very frame, before the page measures it again: it
      // is measured here, so that the part comes to rest under the row as it is now.
      requestAnimationFrame(() => {
        measureTheRow();
        target.scrollIntoView();
      });
    }
  }
}

// The part that the address of the page names, until the page has gone to it for good.
let toPart = location.hash.length > 1 ? location.hash : null;
for (const kind of ["wheel", "touchmove", "keydown", "mousedown"]) {
  addEventListener(
    kind,
    () => {
      toPart = null;
    },
    { once: true, passive: true },
  );
}
// How many files of the page are still on their way.
let coming = 0;
/** One more file of the page is on its way. This says so, and gives what to do once it has come or failed. */
function awaited(does) {
  coming += 1;
  return (given) => {
    coming -= 1;
    return does(given);
  };
}

// A part comes to rest under the row of links, however many lines the row takes.
function measureTheRow() {
  document.documentElement.style.setProperty("--row-of-links", `${part("contents").offsetHeight}px`);
}
if (typeof ResizeObserver === "function") {
  new ResizeObserver(measureTheRow).observe(part("contents"));
}

/** What the page shows now, with the row of links to its parts, and what the keyboard reaches. */
function show() {
  try {
    showParts();
  } finally {
    drawContents();
    settle();
    reach();
    offer();
  }
}

/**
 * Offer the PERSONs of the TRIP that the page draws as the one who is deciding. The one chosen
 * stays chosen while the TRIP has them. A TRIP of one PERSON has them chosen at once.
 */
function offerDeciders(trip) {
  if (trip === null || trip === deciders) return;
  deciders = trip;
  const box = part("deciding");
  const chosen = box.value;
  const persons = trip.persons;
  const option = (value, text) => Object.assign(document.createElement("option"), { value, textContent: text });
  box.replaceChildren(option("", "Who is deciding?"), ...persons.map((person) => option(person.id, person.name)));
  box.value = persons.some((person) => person.id === chosen) ? chosen : persons.length === 1 ? persons[0].id : "";
}

function showParts() {
  const said = says(state);
  decides = said.decides;
  offerDeciders(said.calendar?.trip ?? null);
  // What the page said of a DECISION was about the FILE of the view that it heard then.
  // So was a question that it asks: it goes at once, whatever the new view has to draw.
  if (toldBy !== null && state.view !== toldBy) tell("");
  if (asking !== null && asking.view !== state.view) unask();
  // The row of links says why a part is pale: the page has lost the view, or the FILE changed.
  part("contents").dataset.lost = said.mark === "lost" ? "yes" : "";
  document.title = said.name ? `${said.name}: Agloe` : "Agloe";
  part("name").textContent = said.name || "";
  part("answer").className = `answer ${said.mark}`;
  part("line").textContent = said.line;
  part("note").textContent = said.note;
  part("problems").replaceChildren(...(said.problems || []).map((problem) => Object.assign(document.createElement("li"), { textContent: problem })));
  part("problems").hidden = !said.problems;
  // The lines of the report, each tied to the step or the record that it is about, once the
  // page can tie them. Until then, and where it cannot, the report is on the page as it is.
  // Where the page draws the FILE ahead of any report on it, a report that is still on the
  // page is on the FILE as it was: its lines are tied to nothing that the page draws.
  const tied = tie && said.report !== null && !said.ahead ? tie.lines(said.report, said.calendar.report, said.calendar.trip) : null;
  const drawnOld = said.past;
  const from = [said.report, said.calendar?.report, said.calendar?.trip, tie];
  if (from.some((each, n) => each !== written[n])) {
    written = from;
    write(said.report, tied);
    lightAgain();
  }
  part("report-part").hidden = said.report === null;
  part("report-part").classList.toggle("old", said.old);
  // Each part that shows what the FILE holds is put on the page once for each TRIP, like the
  // calendar. It needs no calendar, and a fault in it leaves the rest of the page as it is.
  for (const each of held) {
    part(each.id).classList.toggle("old", drawnOld);
    if (said.calendar === null || each.words === null) part(each.id).hidden = true;
    else if (said.calendar.trip !== each.of) {
      each.of = said.calendar.trip;
      try {
        const shown = each.words(each.of, said.calendar.report, tied ? tie.statedIn(tied) : null);
        each.draw(shown);
        // How many things the part holds: its list, or the number that it gives itself.
        const count = Array.isArray(shown[each.name]) ? shown[each.name].length : typeof shown.count === "number" ? shown.count : null;
        noted(each.id, count, shown.clash, shown.asked);
        lightAgain();
      } catch (problem) {
        part(each.id).hidden = true;
        queueMicrotask(() => {
          throw problem;
        });
      }
    }
  }
  // The answer and the report are on the page before the calendar is drawn. The calendar is
  // drawn once for each TRIP, so it stays as the reader left it while the page says more.
  part("calendar-part").hidden = said.calendar === null || lay === null;
  part("calendar-part").classList.toggle("old", drawnOld);
  if (said.calendar === null || lay === null) return;
  if (lay === false) return noCalendar("The page could not load its calendar.");
  if (said.calendar.trip === drawn) return;
  drawn = said.calendar.trip;
  let laid;
  try {
    laid = lay(drawn, said.calendar.report, tied ? tie.warningsOf(tied) : [], tied ? tie.statedIn(tied) : []);
    draw(laid);
    noted("calendar-part", null, laid.clash, laid.warned || laid.asked);
    lightAgain();
  } catch (problem) {
    // Half a calendar is no calendar. The report below is whole.
    noCalendar("The page could not draw the calendar of this TRIP.");
    throw problem;
  }
  try {
    drawStrip(laid);
  } catch (problem) {
    // Half a strip is no strip. The calendar below is whole.
    drawStrip(null);
    throw problem;
  }
}

function hear(event) {
  state = after(state, event);
  show();
}

// The switch: the page opens as a viewer, whatever a browser remembers of the page as it was.
for (const each of document.querySelectorAll("#mode input")) each.checked = each.value === "viewing";
part("mode").addEventListener("change", (event) => {
  editing = event.target.value === "editing";
  about = null;
  part("deciding-part").hidden = !editing;
  for (const each of document.querySelectorAll(".decide")) each.hidden = !editing;
  tell("");
  settle();
});
// A button that holds a DECISION sends it.
document.querySelector("main").addEventListener("click", (event) => {
  const button = event.target.closest(".decide button");
  if (button && !button.disabled && button.dataset.decision !== undefined) {
    const decision = JSON.parse(button.dataset.decision);
    send(decision, decision.lock);
  }
});
// The question of why a LOCK is taken back. Only its first button sends the DECISION that
// undoes the LOCK, with the reason as it stands in the field: a key in the field sends
// nothing. The question closes as it is sent. "Keep it" and the Escape key close it, and
// nothing is sent.
part("back-why").addEventListener("input", offer);
// Who is deciding: each button can be pressed only once the person has said.
part("deciding").addEventListener("change", offer);
// The person puts the question away. A reason that was kept for this LOCK goes with it.
const dismiss = () => {
  if (asking === null) return;
  if (kept !== null && sameLock(kept, asking)) kept = null;
  putAway();
};
part("back-keep").addEventListener("click", dismiss);
// The Escape key. The page closes the box itself, so that it asks no more from that moment.
part("back").addEventListener("cancel", (event) => {
  event.preventDefault();
  dismiss();
});
part("back-send").addEventListener("click", () => {
  if (asking === null) return;
  const decision = { undoes: asking.id, why: part("back-why").value };
  kept = { ...asking, why: decision.why };
  const { option } = asking;
  putAway();
  send(decision, option);
});

const view = new EventSource("events");
view.onmessage = (message) => hear(JSON.parse(message.data));
// The page no longer hears the view. What it shows stays, marked, until the view speaks again.
view.onerror = () => hear({ kind: "lost" });
// What the reader used last, the keyboard or the pointer, says what is pointed at. A key makes
// it the keyboard, whether or not the key moves the keyboard. A key that only changes what
// other keys do, like Shift, is no use of the keyboard.
addEventListener(
  "keydown",
  (event) => {
    if (byKeys || ALONE.has(event.key)) return;
    byKeys = true;
    light(pointedAt());
  },
  true,
);
// A move or a press of the pointer after a key makes it the pointer. After a key, a drawing
// that scrolls under a pointer at rest is not pointed at: only a pointer that moves is. A
// finger on a screen points with a tap: the browser tells the page of a tap as of a move and
// a press of the pointer, once the finger has lifted. A swipe points at nothing.
for (const kind of ["mousemove", "mousedown"]) {
  addEventListener(
    kind,
    (event) => {
      if (!byKeys) return;
      byKeys = false;
      light(pointedAt(event.target));
    },
    true,
  );
}
document.querySelector("main").addEventListener("mouseover", (event) => light(pointedAt(event.target)));
document.querySelector("main").addEventListener("mouseleave", () => light(pointedAt()));
// The keyboard is on a drawing: it is lit, and it is the one stop for Tab in its part. The
// keyboard is on something else: what the reader points at otherwise is lit.
document.querySelector("main").addEventListener("focusin", (event) => {
  const drawing = event.target instanceof Element && event.target.matches(TIED) ? event.target : null;
  const group = drawing === null ? null : drawing.closest(GROUPS);
  if (group === null) {
    light(pointedAt());
    return;
  }
  for (const each of drawingsIn(group)) each.tabIndex = each === drawing ? 0 : -1;
  light(drawing);
});
// The keyboard leaves a drawing for nothing else on the page, or the page takes the drawing
// away: what the reader points at otherwise is lit, once the page has drawn.
document.querySelector("main").addEventListener("focusout", (event) => {
  if (event.relatedTarget === null) queueMicrotask(() => light(pointedAt()));
});
// The arrow keys, Home and End move the keyboard through the drawings of one part. With
// Shift, Alt, Control or Meta they are the browser's: Shift and an arrow select text.
document.querySelector("main").addEventListener("keydown", (event) => {
  const step = STEPS.get(event.key);
  if ((step === undefined && event.key !== "Home" && event.key !== "End") || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
  const from = event.target instanceof Element && event.target.matches(TIED) ? event.target : null;
  const group = from === null ? null : from.closest(GROUPS);
  if (group === null) return;
  const all = drawingsIn(group);
  const to = event.key === "Home" ? all[0] : event.key === "End" ? all[all.length - 1] : all[all.indexOf(from) + step];
  event.preventDefault();
  to?.focus();
});
// A click on a mark of the strip brings the same mark of the calendar into view: that part
// of the step, in the columns of those PERSONs.
part("strip").addEventListener("click", (event) => {
  const bar = event.target instanceof Element ? event.target.closest(".bar") : null;
  if (bar === null) return;
  const day = part("calendar").querySelectorAll(".day")[bar.dataset.day];
  day?.querySelector(`.mark[data-mark="${bar.dataset.mark}"]`)?.scrollIntoView({ block: "nearest", inline: "center" });
});
// Enter and Space on a mark of the strip do what a click on it does. With Shift, Alt, Control
// or Meta they are the browser's.
part("strip").addEventListener("keydown", (event) => {
  if ((event.key !== "Enter" && event.key !== " ") || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
  const bar = event.target instanceof Element ? event.target.closest(".bar") : null;
  if (bar === null) return;
  event.preventDefault();
  bar.click();
});
show();
import("./calendar.js").then(
  awaited((loaded) => {
    lay = loaded.calendar;
    show();
  }),
  awaited(() => {
    // The page goes on without a calendar, and says so where the calendar would be.
    lay = false;
    show();
  }),
);
import("./lines.js").then(
  awaited((loaded) => {
    // The report is written again with its lines tied, and the calendar and the parts of the
    // FILE are drawn with what the report says of them.
    tie = loaded;
    drawn = undefined;
    for (const each of held) each.of = undefined;
    show();
  }),
  awaited(() => show()), // The report stays on the page as it is, and nothing lights up.
);
for (const each of held) {
  each.load().then(
    awaited((loaded) => {
      each.words = loaded[each.name];
      show();
    }),
    awaited(() => show()), // The page goes on without this part.
  );
}
// The strip is laid out again when the page has more room for it, or less.
if (typeof ResizeObserver === "function") {
  new ResizeObserver(() => {
    if (onStrip === null || part("calendar-part").clientWidth === stripRoom) return;
    drawStrip(onStrip);
    reach();
    lightAgain();
  }).observe(part("calendar-part"));
}
import("./strip.js").then(
  awaited((loaded) => {
    // The calendar is drawn again, with the strip above it.
    turn = loaded.strip;
    drawn = undefined;
    show();
  }),
  awaited(() => show()), // The calendar stays on the page as it is, with no strip above it.
);
