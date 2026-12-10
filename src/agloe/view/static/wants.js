// The WANTs of a FILE, as the page shows them. There is no page in here, so the tests run this
// as it is.
//
// The view sends the WANTs with each report: for whom each is a must, a must-not, a like or a
// dislike, who does not mind it, the PLACE where a WANT has those who hold it end the TRIP, the PERSONs
// with whom a WANT to share has them share a place, and each
// OPTION that a FACT says SATISFIES the WANT or does not. This puts them in words. Beside each of those OPTIONs it says who takes
// part in it in the plan of the report, or whom a LOCK names for it where the report shows no
// plan, as the calendar does. It marks what the report names: the records that rule out every
// plan, and the cases in which a trip that depends on something works.
//
// Nothing here judges a TRIP. Whether an ITINERARY SATISFIES a WANT is for the COMPILER to say:
// the page puts the WANT, its OPTIONs and who takes part side by side, and says no more.

import { amountOf } from "./money.js";
import { listed, marksBy } from "./named.js";
import { dateName, span } from "./times.js";
import { whoIsIn } from "./who.js";

/**
 * For whom a WANT is a must, for whom a must-not, a like or a dislike, and who does not mind
 * it: its holders at 0. A WANT about where the TRIP ends and one that sets a limit are a
 * dislike for nobody.
 * A WANT about where the TRIP ends says what it asks of those for whom it is a must, and who
 * would rather end there: those for whom it is a like. Another WANT can ask other PERSONs to
 * end somewhere else. So does a WANT that sets a limit: it says how many OPTIONs at most, and
 * names the WANT that it counts, as the report does. A WANT to
 * share says with whom those for whom it is a must share a place, and with whom those for whom
 * it is a must-not share none, and who would rather share or would rather not. A WANT to be
 * together says with whom those for whom it is a must are together in each OPTION that it is
 * about, who would rather be, and with whom those for whom it is a must-not take part in none,
 * as the report does.
 * A WANT to spend
 * less says who would rather spend less, on the whole TRIP or on the OPTIONs that might SATISFY
 * the WANT it names, with what is fine to spend and what is too much where it says. A WANT
 * that counts says who would rather take part in more OPTIONs that SATISFY the WANT it names,
 * or in fewer, with how many are fine and how many too few or too many, or in about so
 * many, give or take as many as it says. A WANT for less
 * time or more says who would rather spend less time in the OPTIONs that SATISFY the WANT it names,
 * with how much is fine and how much too much, or more time, with how much is too little and
 * how much fine. A WANT that counts, or one for less time or more, can be for each day, and
 * says its stretch as a limit from below for each day does. A preference about the time of day says who
 * would rather the OPTIONs that SATISFY the WANT it names started later, or earlier, or were
 * over earlier, or later, with the time that is fine and the one that is too early or too late, or
 * started near a time of day, give or take as long as it says. A WANT
 * about the time of day says which OPTIONs those for whom it is a must take part in none of,
 * as the report does. A WANT in words only gives its words, which nothing checks. Where
 * such a WANT asks nothing of anybody, this says what it is about, and then who does not mind.
 * A WANT for each day first says its stretch of each day.
 */
function holdsOf(want, name, place, called) {
  const free = want.indifferent.length ? `${listed(want.indifferent.map(name))} ${want.indifferent.length > 1 ? "do" : "does"} not mind.` : null;
  const after = (said) => (free === null ? said : `${said} ${free}`);
  if (want.ends_at !== null) {
    const end = `end the TRIP at ${place(want.ends_at)}`;
    const asks = [
      ...(want.musts.length ? [`${listed(want.musts.map(name))} must ${end}.`] : []),
      ...(want.likes.length ? [`${listed(want.likes.map(name))} would rather ${end}.`] : []),
    ];
    if (!asks.length) return `To ${end}: ${free}`;
    return after(asks.join(" "));
  }
  if (want.at_most !== null) {
    let options = want.at_most.times === 1 ? "1 OPTION that SATISFIES" : `${want.at_most.times} OPTIONs that SATISFY`;
    // A limit on the time spent says how long in all, as the report writes a length of time.
    if (want.at_most.duration !== null) options = `${span(want.at_most.duration)} of OPTIONs that SATISFY`;
    const most = `take part in at most ${options} ${called(want.at_most.of)}${want.at_most.each_day === null ? "" : onAnyOneDay(want.at_most.each_day)}`;
    const asks = [
      ...(want.musts.length ? [`${listed(want.musts.map(name))} must ${want.musts.length > 1 ? "each " : ""}${most}.`] : []),
      ...(want.likes.length ? [`${listed(want.likes.map(name))} would rather ${want.likes.length > 1 ? "each " : ""}${most}.`] : []),
    ];
    if (!asks.length) return `To ${most}: ${free}`;
    return after(asks.join(" "));
  }
  if (want.at_least !== null) {
    let options = want.at_least.times === 1 ? "1 OPTION that SATISFIES" : `${want.at_least.times} OPTIONs that SATISFY`;
    // A limit on the time spent says how long in all, as the report writes a length of time.
    if (want.at_least.duration !== null) options = `${span(want.at_least.duration)} of OPTIONs that SATISFY`;
    const least = `take part in at least ${options} ${called(want.at_least.of)}${want.at_least.each_day === null ? "" : onEachDay(want.at_least.each_day)}`;
    const asks = [
      ...(want.musts.length ? [`${listed(want.musts.map(name))} must ${want.musts.length > 1 ? "each " : ""}${least}.`] : []),
      ...(want.likes.length ? [`${listed(want.likes.map(name))} would rather ${want.likes.length > 1 ? "each " : ""}${least}.`] : []),
    ];
    if (!asks.length) return `To ${least}: ${free}`;
    return after(asks.join(" "));
  }
  if (want.starts !== null) {
    const { of, time_zone: zone, not_before: earliest, not_after: latest, first_day: firstDay, last_day: lastDay } = want.starts;
    const [from, until] = [earliest, latest].map((written) => (written === null ? null : ofTheClock(written)));
    // Where the latest time is earlier on the clock than the earliest, the times run past
    // midnight. The FILE writes both as 00:00 to 23:59, so they compare as text.
    const outside = [];
    if (from === null && until !== null) outside.push(`after ${until}`);
    else if (until === null && from !== null) outside.push(`before ${from}`);
    else if (from !== null && latest < earliest) outside.push(`after ${until} and before ${from}`);
    else if (from !== null) outside.push(`before ${from} or after ${until}`);
    // The first and the last date on which such an OPTION can start, where it names them.
    const [first, last] = [firstDay, lastDay].map((written) => (written === null ? null : dateName(written)));
    if (first !== null && first === last) outside.push(`on another date than ${first}`);
    else if (first !== null && last !== null) outside.push(`on a date before ${first} or after ${last}`);
    else if (first !== null) outside.push(`on a date before ${first}`);
    else if (last !== null) outside.push(`on a date after ${last}`);
    const none = `take part in no OPTION that SATISFIES ${called(of)} and starts ${outside.join(", or ")}, by the clocks of ${zone}`;
    if (!want.musts.length) return `To ${none}: ${free}`;
    return after(`${listed(want.musts.map(name))} must ${want.musts.length > 1 ? "each " : ""}${none}.`);
  }
  if (want.ends !== null) {
    const { of, time_zone: zone, not_before: earliest, not_after: latest, first_day: firstDay, last_day: lastDay } = want.ends;
    // With a date, the time is on that date, or the WANT asks for the end of it, or for the
    // date to begin.
    const given = (written) => (written === null || written === undefined ? null : written);
    const breaks = [];
    if (given(latest) !== null || given(lastDay) !== null) {
      const day = given(lastDay) === null ? null : dateName(lastDay);
      const time = given(latest) === null ? null : ofTheClock(latest);
      const by = day === null ? time : time === null ? `the end of ${day}` : `${time} on ${day}`;
      breaks.push(`runs past ${by}`);
    }
    if (given(earliest) !== null || given(firstDay) !== null) {
      const day = given(firstDay) === null ? null : dateName(firstDay);
      const time = given(earliest) === null ? null : ofTheClock(earliest);
      const since = day === null ? time : time === null ? `${day} begins` : `${time} on ${day}`;
      breaks.push(`is over before ${since}`);
    }
    const none = `take part in no OPTION that SATISFIES ${called(of)} and ${breaks.join(" or ")}, by the clocks of ${zone}`;
    if (!want.musts.length) return `To ${none}: ${free}`;
    return after(`${listed(want.musts.map(name))} must ${want.musts.length > 1 ? "each " : ""}${none}.`);
  }
  if (want.spends !== null) {
    const { on, fine, too_much: tooMuch } = want.spends;
    const scope = on === null ? "on the TRIP" : `on the OPTIONs that might SATISFY ${called(on)}`;
    const most = fine === null ? "" : `, where ${amountOf(fine)} is fine and ${amountOf(tooMuch)} is too much`;
    if (!want.likes.length) return `To spend less ${scope}${most}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather spend less ${scope}${most}.`);
  }
  if (want.more !== null || want.fewer !== null) {
    // It counts the OPTIONs that SATISFY another WANT, and prefers more of them or fewer.
    const more = want.more !== null;
    const { of, fine, each_day: each } = more ? want.more : want.fewer;
    const too = more ? want.more.too_few : want.fewer.too_many;
    const are = (count) => `${count} ${count === 1 ? "is" : "are"}`;
    const tooSaid = `${are(too)} too ${more ? "few" : "many"}`;
    const [first, then] = more ? [tooSaid, `${are(fine)} fine`] : [`${are(fine)} fine`, tooSaid];
    const how = fine === null ? "" : `, where ${first} and ${then}`;
    const what = `${more ? "more" : "fewer"} OPTIONs that SATISFY ${called(of)}${daily(each)}${how}`;
    if (!want.likes.length) return `To take part in ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather take part in ${what}.`);
  }
  if (want.near_count !== null) {
    // It counts the OPTIONs that SATISFY another WANT, and prefers a number of them near a count.
    const { of, best, give_or_take: leeway } = want.near_count;
    const how = leeway === null ? "" : `, give or take ${leeway}`;
    const what = `about ${best} ${best === 1 ? "OPTION that SATISFIES" : "OPTIONs that SATISFY"} ${called(of)}${how}`;
    if (!want.likes.length) return `To take part in ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather take part in ${what}.`);
  }
  if (want.less_time !== null) {
    // It adds up the time in the OPTIONs that SATISFY another WANT, and prefers less of it.
    const { of, fine, too_much: tooMuch, each_day: each } = want.less_time;
    const how = fine === null ? "" : `, where ${span(fine)} is fine and ${span(tooMuch)} is too much`;
    const what = `less time in OPTIONs that SATISFY ${called(of)}${daily(each)}${how}`;
    if (!want.likes.length) return `To spend ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather spend ${what}.`);
  }
  if (want.more_time !== null) {
    // It adds up the time in the OPTIONs that SATISFY another WANT, and prefers more of it.
    const { of, fine, too_little: tooLittle, each_day: each } = want.more_time;
    const how = fine === null ? "" : `, where ${span(tooLittle)} is too little and ${span(fine)} is fine`;
    const what = `more time in OPTIONs that SATISFY ${called(of)}${daily(each)}${how}`;
    if (!want.likes.length) return `To spend ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather spend ${what}.`);
  }
  if (want.later !== null || want.earlier !== null || want.over_earlier !== null || want.over_later !== null) {
    // It reads when the OPTIONs that SATISFY another WANT start, or when they are over, and
    // prefers later or earlier.
    const later = want.later !== null || want.over_later !== null;
    const over = want.over_earlier !== null || want.over_later !== null;
    const asked = want.later ?? want.earlier ?? want.over_earlier ?? want.over_later;
    const { of, time_zone: zone, fine } = asked;
    const too = later ? asked.too_little : asked.too_much;
    const tooSaid = `${too === null ? "" : ofTheClock(too)} is too ${later ? "early" : "late"}`;
    const fineSaid = `${fine === null ? "" : ofTheClock(fine)} is fine`;
    const [first, then] = later ? [tooSaid, fineSaid] : [fineSaid, tooSaid];
    const how = fine === null ? "" : `, where ${first} and ${then}`;
    const which = `${over ? "over" : "starting"} ${later ? "later" : "earlier"}`;
    const what = `OPTIONs that SATISFY ${called(of)} ${which}${how}, by the clocks of ${zone}`;
    if (!want.likes.length) return `To take part in ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather take part in ${what}.`);
  }
  if (want.near !== null) {
    // It reads when the OPTIONs that SATISFY another WANT start, and prefers them near a time.
    const { of, time_zone: zone, best, give_or_take: leeway } = want.near;
    const how = leeway === null ? "" : `, give or take ${span(leeway)}`;
    const what = `OPTIONs that SATISFY ${called(of)} starting near ${ofTheClock(best)}${how}, by the clocks of ${zone}`;
    if (!want.likes.length) return `To take part in ${what}: ${free}`;
    return after(`${listed(want.likes.map(name))} would rather take part in ${what}.`);
  }
  if (want.shares_with.length) {
    // It can name its own holders, and nobody shares with themselves. So two or more holders
    // of one kind whom it names share with each other, and a holder whom it names alone is
    // left out.
    const people = (ids) => listed(ids.map(name));
    const whomOf = (holders) => {
      const mutual = want.shares_with.filter((id) => holders.includes(id));
      const others = want.shares_with.filter((id) => !holders.includes(id));
      return mutual.length < 2 ? people(others.length ? others : want.shares_with) : `each other${others.length ? ` and with ${people(others)}` : ""}`;
    };
    const whom = whomOf([]);
    const asks = [
      [want.musts, "must share"],
      [want.must_nots, "must not share"],
      [want.likes, "would rather share"],
      [want.dislikes, "would rather not share"],
    ]
      .filter(([holders]) => holders.length)
      .map(([holders, how]) => `${people(holders)} ${how} a place with ${whomOf(holders)}.`);
    if (!asks.length) return `To share a place with ${whom}: ${free}`;
    return after(asks.join(" "));
  }
  if (want.together !== null) {
    // It can name its own holders, and nobody is apart from themselves. So two or more holders
    // of one kind whom it names are together with each other, and a holder whom it names alone
    // is left out.
    const named = want.together.with;
    const satisfying = want.together.of === null ? "" : ` that SATISFIES ${called(want.together.of)}`;
    const scope = want.together.of === null ? "every OPTION" : `each OPTION${satisfying}`;
    const people = (ids, last) => listed(ids.map(name), last);
    const withOf = (holders) => {
      const mutual = named.filter((id) => holders.includes(id));
      const others = named.filter((id) => !holders.includes(id));
      if (mutual.length > 1) return [`each other${others.length ? ` and with ${people(others)}` : ""}`, mutual.length + others.length];
      const whom = others.length ? others : named;
      return [people(whom), whom.length + 1];
    };
    const apartFrom = (holders) => {
      const mutual = named.filter((id) => holders.includes(id));
      const others = named.filter((id) => !holders.includes(id));
      if (mutual.length > 1) return `each other${others.length ? ` or with ${people(others, "or")}` : ""}`;
      return people(others.length ? others : named, "or");
    };
    const asks = [];
    if (want.musts.length) {
      const [whom, many] = withOf(want.musts);
      const either = many === 2 ? "both in it or neither" : "all of them in it or none";
      asks.push(`${people(want.musts)} must be together with ${whom} in ${scope}, ${either}.`);
    }
    if (want.likes.length) {
      const [whom] = withOf(want.likes);
      asks.push(`${people(want.likes)} would rather be together with ${whom} in ${scope}, apart in as few of them as can be. Being apart where no plan that works can keep them together costs nothing.`);
    }
    if (want.must_nots.length) asks.push(`${people(want.must_nots)} must take part in no OPTION${satisfying} with ${apartFrom(want.must_nots)}.`);
    if (!asks.length) return `To be together with ${people(named)} in ${scope}: ${free}`;
    return after(asks.join(" "));
  }
  const said = [];
  if (want.words !== null) {
    // Nothing checks it: the page shows the words, and who holds it how.
    said.push(`In words only, which nothing checks: ${JSON.stringify(want.words)}.`);
  }
  if (want.each_day !== null) {
    // A stretch that ends no later on the clock than it starts ends on the next day.
    const { from, until, time_zone: zone, first_day: first, last_day: last } = want.each_day;
    const next = until <= from ? " the next day" : "";
    // The days that the WANT names, where it names them, of those within the TRIP.
    const days = (first === null ? "" : ` from ${dateName(first)}`) + (last === null ? "" : ` up to ${dateName(last)}`);
    said.push(`For each day${days}: an OPTION counts on the day whose stretch, from ${from} until ${until}${next} by the clocks of ${zone}, holds every start it can take.`);
  }
  if (want.musts.length) said.push(`A must for ${listed(want.musts.map(name))}.`);
  if (want.must_nots.length) said.push(`A must-not for ${listed(want.must_nots.map(name))}.`);
  if (want.likes.length) said.push(`A like for ${listed(want.likes.map(name))}.`);
  if (want.dislikes.length) said.push(`A dislike for ${listed(want.dislikes.map(name))}.`);
  if (free !== null) said.push(free);
  return said.join(" ");
}

/**
 * The stretch of each day of a limit for each day, as the report writes it: on any one day,
 * from 5:00 pm until 2:00 am the next day by the clocks of America/Chicago. A stretch that
 * ends no later on the clock than it starts ends on the next day. It names the first and the
 * last of its days where the limit names them.
 */
function onAnyOneDay(each) {
  return ` on any one day${daysOf(each)}`;
}

/**
 * The days of a limit from below for each day, as the report words them: on each day of the
 * TRIP, from 3:00 pm until 6:00 am the next day by the clocks of America/Chicago.
 */
function onEachDay(each) {
  return ` on each day of the TRIP${daysOf(each)}`;
}

/** The days of a WANT that counts for each day, as `onEachDay` words them, or nothing for one for the whole TRIP. */
function daily(each) {
  return each === null || each === undefined ? "" : onEachDay(each);
}

/** The first and the last day of a stretch of each day where it names them, and the stretch. */
function daysOf(each) {
  const { from, until, time_zone: zone, first_day: first, last_day: last } = each;
  const days = (first === null ? "" : ` from ${dateName(first)}`) + (last === null ? "" : ` up to ${dateName(last)}`);
  const next = until <= from ? " the next day" : "";
  return `${days}, from ${ofTheClock(from)} until ${ofTheClock(until)}${next} by the clocks of ${zone}`;
}

/** A time of day as the FILE writes it, 19:00, as the report writes it: 7:00 pm. */
function ofTheClock(written) {
  const [hour, minute] = written.split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "am" : "pm"}`;
}

/** Whether a WANT is about the whole ITINERARY, so that no OPTION delivers it. */
function aboutTheItinerary(want) {
  return want.ends_at !== null || want.at_most !== null || want.at_least !== null || want.starts !== null || want.ends !== null || want.shares_with.length > 0 || want.together !== null || want.spends !== null || want.more !== null || want.fewer !== null || want.less_time !== null || want.more_time !== null || want.later !== null || want.earlier !== null || want.over_earlier !== null || want.over_later !== null || want.near !== null || want.near_count !== null || want.words !== null;
}

/**
 * Whether the OPTIONs under a WANT are all that SATISFY it, as far as the FILE says. It never
 * says that an OPTION SATISFIES the WANT where the FILE names none that does.
 */
function wholeOf(want) {
  if (aboutTheItinerary(want)) return null;
  const some = want.options.some((option) => option.degree > 0);
  if (want.complete !== null) return some ? "The FILE states every OPTION that SATISFIES it." : "The FILE states every OPTION that SATISFIES it, and it names none.";
  if (some) return "Other OPTIONs may SATISFY it too: the FILE does not say that these are all.";
  return want.options.length ? "The FILE leaves open whether another OPTION SATISFIES this WANT." : "The FILE says of no OPTION whether it SATISFIES this WANT.";
}

/**
 * What the page shows of the WANTs of a TRIP as the view sends it, or of no TRIP where the
 * view sends none.
 *
 * Each WANT has its name, for whom it is a must, a must-not, a like or a dislike and who does
 * not mind it (`holds`), a sentence that says so where it is about the whole ITINERARY (`ends`), and
 * whether its OPTIONs are all that SATISFY it (`whole`). Each of
 * its `options` has its name, what the FILE says of it (`says`), who takes part (`takes`), and
 * the `step` of the TRIP that it is, where the calendar holds it.
 *
 * `report` is the report as JSON, where the page has one. `clash` on a WANT or on one of its
 * OPTIONs holds its `records` that the report names as ruling out every plan, and `finds` says
 * so. `cases` holds the cases that name it among what the FILE does not say, as their places
 * in `missing` of the report, and `asks` holds what the report says of them. `stated` holds
 * the words of the report for those cases, as lines.js finds them. `clash` and `asked` on the
 * whole say that something here is marked so.
 */
export function wants(trip, report = null, stated = null) {
  if (trip === null || !trip.wants.length) return { says: "", clash: false, asked: false, wants: [] };
  const person = new Map(trip.persons.map((each) => [each.id, each.name]));
  const place = new Map(trip.places.map((each) => [each.id, each.name]));
  const name = (id) => person.get(id);
  const called = new Map(trip.wants.map((each) => [each.id, each.name]));
  const who = whoIsIn(trip);
  const marked = marksBy(report, stated);
  const shown = trip.wants.map((want) => ({
    id: want.id,
    name: want.name,
    holds: holdsOf(want, name, (id) => place.get(id), (id) => called.get(id)),
    ends: aboutTheItinerary(want) ? "It is about the whole ITINERARY: no OPTION delivers it." : null,
    whole: wholeOf(want),
    // A WANT's own records: itself, and the FACT that the FILE states every OPTION for it.
    ...marked([want.id, ...(want.complete === null ? [] : [want.complete])], (need) => need.want === want.id, "The report names this WANT in what the FILE does not say."),
    options: want.options.map((option) => {
      // In a plan, those who take part. With no plan, those whom a LOCK names.
      const { step, takes } = who(option.option);
      return {
        option: option.option,
        name: option.name,
        degree: option.degree,
        // The report says a DEGREE OF SATISFACTION so: 9 out of 10.
        says: option.degree > 0 ? `SATISFIES it, ${option.degree} out of 10` : "does not SATISFY it",
        takes,
        step,
        ...marked([option.record], (need) => need.want === want.id && need.option === option.option, "The report names this OPTION and this WANT in what the FILE does not say."),
      };
    }),
  }));
  const all = shown.flatMap((want) => [want, ...want.options]);
  const clash = all.some((each) => each.clash.length > 0);
  const asked = all.some((each) => each.cases.length > 0);
  const says =
    "The WANTs of the FILE, each with the OPTIONs that the FILE says SATISFY it or do not." +
    (clash ? " A red edge marks what the report names among what rules out every plan." : "") +
    (asked ? " A yellow edge marks what the report names in what the FILE does not say." : "");
  return { says, clash, asked, wants: shown };
}
