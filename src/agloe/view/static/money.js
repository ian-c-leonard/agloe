// How the page writes an amount of money and a payment: as the report does. There is no page
// in here, so the tests run this as it is.
//
// The view sends each amount as the FILE writes it, with its currency. Nothing here adds up
// money or changes a currency: it puts in words what it is sent.

/** A BOOKING appears under each OPTION it covers. Its payments belong to it just once. */
export function bookingsWithPayments(trip) {
  const bookings = new Map();
  for (const right of trip.rights) {
    for (const booking of right.bookings) {
      if (booking.paid !== null) bookings.set(booking.id, booking);
    }
  }
  return [...bookings.values()];
}

/** A payment of nothing leaves nothing to do. An amount the FILE omits can still be due. */
export function stillToPay(part) {
  return part.due != null && (part.amount === null || Number(part.amount) !== 0);
}

/** An amount of money as the report writes it: 32.00 USD. */
export function amountOf(money) {
  return `${money.amount} ${money.currency}`;
}

/**
 * One payment of a BOOKING, as the report writes it: the amount, then who paid and the BUDGET
 * that the money came from, where the BOOKING names them. A payment of nothing says "nothing",
 * and one whose amount the FILE does not state says so. A payment that is still to pay says
 * so, with when it is due, as the view sends it in words, and who pays it. A payment from
 * none of the FILE's BUDGETs says that too. `person` and `budget` give the name to show for
 * an id. Leave `budget` out where the words stand under their BUDGET.
 */
export function paidOf(paid, person, budget = null) {
  const amount = paid.amount === null ? "an amount that the FILE does not state" : Number(paid.amount) === 0 ? "nothing" : amountOf(paid);
  const parts = [amount];
  const due = paid.due ?? null;
  if (due !== null) parts.push(`still to pay ${due}`);
  if (paid.by !== null) parts.push(`${due === null ? "paid " : ""}by ${person(paid.by)}`);
  if (paid.budget !== null && budget !== null) parts.push(`from ${budget(paid.budget)}`);
  if (paid.outside_budgets) parts.push("from none of the FILE's BUDGETs");
  return parts.join(", ");
}

/**
 * Each payment of a BOOKING, as the report writes them: each as `paidOf` gives it, kept apart
 * by a semicolon, since commas keep the parts of each apart.
 */
export function paymentsOf(paid, person, budget = null) {
  return paid.map((part) => paidOf(part, person, budget)).join("; ");
}
