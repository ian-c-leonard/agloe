// The BUDGETs of a FILE, as the page shows them. There is no page in here, so the tests run
// this as it is.
//
// The view sends the BUDGETs with each report: the PERSONs who may draw on each, the
// OBJECTs whose places it may pay for, the name to show for each of them in one list, the
// currencies it holds, and each cap on what the TRIP spends from it. It sends each payment of
// each BOOKING, with the BUDGET that the money came from, where the payment names one. This
// puts them in words, as the report words them. It marks what the report names: the records
// that rule out every plan.
//
// Nothing here judges a TRIP, and nothing here adds up money. Whether a cap holds is for the
// COMPILER to say. What a plan charges to a cap is said in the report's own words.

import { listed, marksBy, whyOf } from "./named.js";
import { amountOf, paymentsOf } from "./money.js";

/**
 * What the page shows of the BUDGETs of a TRIP as the view sends it, or of no TRIP where the
 * view sends none.
 *
 * Each BUDGET has its name, who may draw on it and what it holds (`holds`), its `caps`, and
 * the `payments` that BOOKINGs state from it. A cap is named by its id, and a payment by the
 * id of its BOOKING: a BOOKING that paid in parts from several BUDGETs has its part under each. Each has what the FILE says of it (`says`). A cap has in `plan` what the
 * report says its plan charges to the cap and what the cap has left, in the report's own
 * words, and null where the report says none. `undone` holds each cap on the BUDGET that
 * is undone: what it said, and in `undone` that it is undone, with the reason where one is
 * stated. `whole` says that no cap on the BUDGET holds, and is null where one does.
 * `unnamed` holds the payments that name no BUDGET, by their BOOKINGs too. A payment that says
 * it came from none of the FILE's BUDGETs is in neither: no cap counts it.
 *
 * `report` is the report as JSON, where the page has one. `clash` on a cap or on a payment
 * holds its `records` that the report names as ruling out every plan, and `finds` says so.
 * `cases` holds the cases that name the BOOKING of a payment among what the FILE does not
 * say, as their places in `missing` of the report, and `asks` holds what the report says of
 * them. `stated` holds the words of the report for those cases and for the caps, as lines.js
 * finds them.
 * `clash` and `asked` on the whole say that something here is marked so.
 */
export function budgets(trip, report = null, stated = null) {
  if (trip === null || !trip.budgets.length) return { says: "", clash: false, asked: false, budgets: [], unnamed: [] };
  const people = new Map(trip.persons.map((each) => [each.id, each.name]));
  const person = (id) => people.get(id);
  const marked = marksBy(report, stated);
  const charged = stated !== null && typeof stated === "object" && stated.charged !== null && typeof stated.charged === "object" ? stated.charged : {};
  // A BOOKING for several OPTIONs is under each of them, and it paid once.
  const bookings = [...new Map(trip.rights.flatMap((each) => each.bookings).map((booking) => [booking.id, booking])).values()].filter((booking) => booking.paid !== null);
  // The payments of a BOOKING from one BUDGET, or that name none where `budget` is null. A
  // BOOKING that paid in parts from several BUDGETs is shown under each, with its part there.
  // A payment from none of the FILE's BUDGETs is under none of them.
  const from = (part, budget) => part.budget === budget && !part.outside_budgets;
  const paymentsFrom = (budget) =>
    bookings
      .filter((booking) => booking.paid.some((part) => from(part, budget)))
      .map((booking) => ({
        id: booking.id,
        name: booking.id,
        says: paymentsOf(
          booking.paid.filter((part) => from(part, budget)),
          person,
        ),
        ...marked([booking.id], (need) => need.booking === booking.id, "The report names this BOOKING in what the FILE does not say."),
      }));
  const shown = trip.budgets.map((budget) => {
    // PERSONs and OBJECTs in one list, each by the name that the view sends for that list.
    const who = [...budget.persons, ...budget.objects].map((id) => budget.names[id]);
    // A cap that is undone limits nothing: the report reads the FILE without it.
    const undone = trip.undone.filter((each) => each.cap !== null && each.cap.budget === budget.id);
    return {
      id: budget.id,
      name: budget.name,
      // The report says it so: for Alex, Sam and the car; it holds USD.
      holds: `${who.length ? `For ${listed(who)}` : "It lists no PERSON"}. It holds ${listed(budget.currencies)}.`,
      caps: budget.caps.map((cap) => ({
        id: cap.id,
        name: cap.id,
        says: `the TRIP spends at most ${amountOf(cap.limit)} from it`,
        // What the report says its plan charges to the cap, and what the cap has left.
        plan: typeof charged[cap.id] === "string" ? `In the plan: ${charged[cap.id]}.` : null,
        ...marked([cap.id], () => false, ""),
      })),
      payments: paymentsFrom(budget.id),
      undone: undone.map((each) => ({
        id: each.decision,
        name: each.decision,
        says: `the TRIP spends at most ${amountOf(each.cap.limit)} from it`,
        undone: `This cap is undone.${whyOf(each)}`,
        ...marked([each.decision], () => false, ""),
      })),
      whole: budget.caps.length ? null : undone.length ? "No cap holds on what the TRIP spends from it." : "The FILE sets no cap on what the TRIP spends from it.",
    };
  });
  const unnamed = paymentsFrom(null);
  const all = [...shown.flatMap((budget) => [...budget.caps, ...budget.payments]), ...unnamed];
  const clash = all.some((each) => each.clash.length > 0);
  const asked = all.some((each) => each.cases.length > 0);
  const says =
    "The BUDGETs of the FILE, each with who may draw on it, the caps on it, and what the BOOKINGs state that they paid from it." +
    (clash ? " A red edge marks what the report names among what rules out every plan." : "") +
    (asked ? " A yellow edge marks what the report names in what the FILE does not say." : "");
  return { says, clash, asked, budgets: shown, unnamed };
}
