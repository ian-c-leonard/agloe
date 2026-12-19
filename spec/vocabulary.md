# Vocabulary

These are Agloe's protected terms. In every Agloe document a protected term is written in capitals and means exactly what this page says. A word in lower case has its ordinary meaning.

Each entry gives a definition, the protected terms it uses, and notes where a boundary needs stating. Terms are defined before they are used wherever possible; a forward reference is marked with an arrow (→).

Two usage rules apply throughout:

- An OPTION or an ITINERARY **SATISFIES** a WANT. An ITINERARY **meets** a CONSTRAINT. The two verbs are never swapped.

---

## 1. The TRIP and its FILE

### TRIP

The trip being planned, lived and recorded: the PERSONs it concerns, their WANTs, the PLACEs, OBJECTs and BUDGETs involved, the OPTIONs that could make it up, the OFFERs and BOOKINGs for them, and the DECISIONs taken. A TRIP is not one fixed plan. It describes a space of possible ITINERARIES, and the COMPILER reports whether that space contains one that works.

*Uses:* → PERSON, → WANT, → PLACE, → OBJECT, → BUDGET, → OPTION, → OFFER, → BOOKING, → DECISION, → ITINERARY, → COMPILER.

### SCOPE

The TRIP's frame: its dates, the PLACE each traveling PERSON starts from and the PLACE where they end the TRIP, what the TRIP is for, and anything explicitly out of bounds. WANTs use the SCOPE to know which days and nights they cover. The dates are DECISIONs: one can say the time at which the TRIP starts, and one the time at which it ends. A TRIP can have either, both or neither. Nothing in an ITINERARY starts before the first or ends after the second. The PLACE a PERSON starts from is a FACT. The PLACE where they end the TRIP is named by a WANT to end it there.

*Uses:* TRIP, PLACE, PERSON, → WANT, → DECISION, → FACT, → ITINERARY.

### FILE

The document that records one TRIP in the Agloe format, valid against the published schema. Each saved state of a FILE is a revision. Several copies of a FILE may exist and be merged; they record the same TRIP. The COMPILER reads only the FILE.

*Uses:* TRIP, → COMPILER.

---

## 2. What the FILE records

A FILE changes only by adding records of three kinds: FACTs, WANTs and DECISIONs. Each record says when it was stated. A FACT says when it was found out, and where from where it can. A WANT says who stated it, and each holder's DEGREE OF WANT says who stated it, each with its own time. A DECISION says who made it. A change is a new record, and the earlier one stays in the FILE.

### FACT

A record about the world: an OPTION's time, a price, a travel time, an OPTION being UNAVAILABLE, a set of OPTIONs being COMPLETE. It states when it was found out, and it can say where it came from: a web address, a PERSON, or words. The FACTs that no other FACT outranks describe the world as currently understood. An earlier FACT about the same thing stays in the FILE.

*Uses:* FILE, → OPTION, → UNAVAILABLE, → COMPLETE.

### STALE

Describes a FACT older than its stated or default freshness limit. A STALE FACT may still be true; the COMPILER flags it and keeps using it.

*Uses:* FACT, → COMPILER.

### DRIFT

A FACT found out later about the same thing as an earlier one: the 15:55 sailing now leaves at 16:10. At equal standing the later FACT outranks the earlier one. A confirmed time still outranks an estimate. The FILE keeps both and every report names the one set aside.

*Uses:* FACT.

### COMPLETE

Describes a set that a FACT states the FILE holds in full: a set of OPTIONs and WAYs, or the rights to an OPTION. There are seven kinds of set.

- Everything that goes straight from one PLACE to another and starts within a stated time span. Nothing unlisted does. The FACT can name both PLACEs, one of them, or neither, and a PLACE it does not name stands for every PLACE.
- Every OPTION that SATISFIES a stated WANT. Each one is in the FILE, with a FACT that it SATISFIES the WANT. Nothing else does.
- Every right anybody on the TRIP holds or can get to a stated OPTION, for PERSONs to take part or for one stated OBJECT. The BOOKINGs in the FILE secure those that are held. Nobody on the TRIP can get another, except by a place of an OFFER that the FACT names.
- Every OPTION of the FILE that requires a stated CAPABILITY. Each one has a FACT that says so. An OPTION of the FILE with no such FACT does not require it.
- Every OPTION of the FILE that requires or refuses a stated OBJECT. Each one has a FACT that says so. An OPTION of the FILE with no such FACT does neither.
- Every OPTION that hands a stated OBJECT over, keeps it or carries it. Each one is in the FILE, with a FACT that says so. Nothing else transfers the OBJECT.
- Every OPTION of the FILE that needs a right for a stated OBJECT. Each such OPTION has a FACT saying it needs that right. Every other OPTION of the FILE needs no right for that OBJECT.

A COMPLETE set that is empty means "we looked, and there is nothing". A FACT that one set is COMPLETE says nothing about any other set. So a FACT about travel between two PLACEs says nothing about travel through a third PLACE as a whole: each leg of that travel is straight travel by itself, and only a FACT that covers the leg rules it out.

*Uses:* FACT, FILE, → OPTION, → WAY, → PLACE, → WANT, → SATISFIES, → BOOKING, → OFFER, → CAPABILITY, → OBJECT.

### DECISION

A dated choice by a PERSON: a LOCK, a DISMISSAL, the time at which the TRIP starts or ends, a cap on what the TRIP spends from a BUDGET in one currency, or on what is one PERSON's cost, a split of a price among PERSONs as their cost, a ranking of the PERSON's WANTs, which of two plans the PERSON chose, going ahead without what another PERSON has not said, or the undoing of one. A DECISION is never edited; changing your mind is a new DECISION that names the one it undoes.

*Uses:* → PERSON, → LOCK, → DISMISSAL, → BUDGET.

---

## 3. Things that exist over time

### PERSON

A human the TRIP concerns, whether or not they travel. A PERSON may hold WANTs, have CAPABILITIES, draw on BUDGETs and take part in OPTIONs. In any ITINERARY, a PERSON who travels is at exactly one PLACE, in exactly one OPTION or on exactly one WAY at every moment.

*Uses:* TRIP, → WANT, → CAPABILITY, → BUDGET, → OPTION, → WAY, → ITINERARY, → PLACE.

### CAPABILITY

Something a PERSON can do: drive a manual car, climb stairs, dive. An OPTION can require a CAPABILITY of one PERSON, or of each PERSON who takes part in it. An ITINERARY meets a requirement of one PERSON only if a PERSON with the CAPABILITY takes part in the OPTION. It meets a requirement of each PERSON only if every PERSON who takes part has the CAPABILITY.

*Uses:* PERSON, → OPTION, → ITINERARY.

### PLACE

A location where OPTIONs happen, or between which they move: a city, a harbor, a hotel, a museum. A PLACE may sit within a larger PLACE: a museum within central Kyoto, within Kyoto. A PLACE exists over time; it does not happen. The Louvre is a PLACE; a visit to the Louvre on Thursday morning is an OPTION.

*Uses:* → OPTION.

### WAY

A means of getting from one PLACE to another that is there whenever a PERSON needs it: a walk, a cab ride, a train that runs every few minutes. A WAY has no time of its own. A PERSON can take it at any time and as often as they need, alone or with others. How long a WAY takes is a FACT: an exact value, or a CONTINGENT range. A WAY is not an OPTION: an OPTION happens at its own time, and at most once.

*Uses:* PLACE, PERSON, FACT, → CONTINGENT, → OPTION.

### OBJECT

A physical thing with a position that OPTIONs may require, refuse or move: a rental car, a bag, diving gear. In any ITINERARY, an OBJECT is at one PLACE, with one PERSON, or in one OPTION at every moment, and it changes position only through OPTIONs. While it is with a PERSON, it goes where that PERSON goes, on OPTIONs and on WAYs.

*Uses:* PLACE, PERSON, → OPTION, → ITINERARY.
*Notes:* holding an OBJECT is not being somewhere. Renting a car gives a PERSON the car; it does not keep the PERSON at the rental desk.

### BUDGET

A store of one or more currencies that OPTIONs, OFFERs and BOOKINGs draw on: money, loyalty points, energy. A BUDGET belongs to one PERSON or is shared by several, and lists the PERSONs who may draw on it and the OBJECTs whose places it may pay for. Each currency either has a limit or is unlimited. Limits never mix currencies: no conversion ever decides whether a limit is kept. A currency may refill on a stated event, as energy does with a night's sleep; money never refills.

*Uses:* PERSON, → OBJECT, → OPTION, → OFFER, → BOOKING.

---

## 4. Time

### CONTROLLABLE

Describes a duration whose exact value, within its stated range, the TRIP's planners choose: how long to stay at the museum.

*Uses:* TRIP.

### CONTINGENT

Describes a duration whose exact value, within its stated range, the world decides: how long traffic makes the drive. A FEASIBLE ITINERARY may rely on any value in the range; a ROBUST ITINERARY must work for every value.

*Uses:* → FEASIBLE, → ROBUST, → ITINERARY.

---

## 5. Things that happen

### OPTION

Something that happens at a time and that a TRIP may include: this ferry sailing, this room on this night, dinner at eight on Thursday. An OPTION has:

- a time: a fixed time, an allowed time window, or left to be scheduled;
- a duration: an exact value, a CONTROLLABLE range or a CONTINGENT range;
- a PLACE, or a pair of PLACEs for a movement;
- the PERSONs and OBJECTs it involves, and any CAPABILITIES and OBJECTs it requires, and any OBJECTs it refuses;
- anything it draws from a BUDGET for its own sake, such as energy or fuel, separately from any price.

Every time carries a date and a time zone. An OPTION is never deleted from the FILE.

*Uses:* TRIP, PLACE, PERSON, OBJECT, CAPABILITY, CONTROLLABLE, CONTINGENT, FILE.

### UNAVAILABLE

Describes an OPTION that a FACT says can no longer happen for this TRIP: sold out, cancelled, missed. An UNAVAILABLE OPTION stays in the FILE but is in no ITINERARY. Only a FACT makes an OPTION UNAVAILABLE; no DECISION does, and becoming UNAVAILABLE undoes no DECISION.

*Uses:* OPTION, FACT, TRIP, FILE, DECISION, → ITINERARY.

---

## 6. WANTs

### WANT

Something PERSONs want, or want to avoid, from the TRIP: a bed each night, seeing Iona, no starts before 7. A WANT has one or more holders, each a PERSON with their own DEGREE OF WANT for it. A holder who has not been asked has no DEGREE OF WANT yet; that is unelicited, never zero. A WANT says who stated it and when, and so does each holder's DEGREE OF WANT. When a holder changes their mind, a new DEGREE OF WANT is stated: the later one outranks the earlier, which stays in the FILE. When what a WANT is about changes, a new WANT names the one it replaces, which stays in the FILE with the FACTs about it.

A WANT is about one of three things:

- something an OPTION can deliver, such as dinner, a bed or a visit;
- a property of the whole ITINERARY, such as "at most two hotel changes", written with a fixed set of operators (always, never, at most n times, the more times or the fewer times the better, at most a total amount per day or per TRIP, after, within). Ending the TRIP at a named PLACE is such a property; or
- something that nothing a FILE can say checks, kept in the words of the PERSON who stated it: "I don't want to feel rushed." Nothing checks it, and every report lists it.

Each PERSON ranks the WANTs they hold, most important first, with ties allowed, and can choose between two plans for themselves alone. A ranking is recorded as a full snapshot, and the latest applies. A later choice between the same two plans replaces an earlier one. Where a PERSON's ranking and choices do not fit together, a later one outranks an earlier one: an earlier one that does not fit with those after it is set aside, and stays in the FILE. A dislike or a must-not never adds an OPTION to a TRIP. Every traveling PERSON starts with a published set of starter WANTs for basic needs (a bed each night, getting home, meals, rest, staying together); they are stored like any other WANT and can be re-ranked or dropped.

*Uses:* PERSON, TRIP, OPTION, → DEGREE OF WANT, → ITINERARY.

### DEGREE OF WANT

How one holder stands toward one WANT.

- **+10** is a must: a CONSTRAINT that the ITINERARY SATISFIES the WANT.
- **−10** is a must-not: a CONSTRAINT that the ITINERARY does not SATISFY the WANT.
- **0** is indifference.
- **A like** and **a dislike** are preferences: an ITINERARY that SATISFIES the WANT is better for the holder, or worse.

Nobody gives a preference a number. How much a WANT counts for its holder, a must or a preference, comes from the holder's ranking of their WANTs and their choices between plans: see SCORE.

*Uses:* WANT, PERSON, → CONSTRAINT, → ITINERARY, → SATISFIES, → SCORE.
*Notes:* a DEGREE OF WANT belongs to one holder and one WANT. Two holders of the same WANT may differ. Of a holder's DEGREEs OF WANT for one WANT, the one stated last holds.

### DECOMPOSED

Describes a WANT too big for one OPTION, split into pieces along its natural units: "dinner each night" becomes one piece per night. Each piece is SATISFIED at most once, so nothing is counted twice.

*Uses:* WANT, OPTION, → SATISFIES.

### SATISFIES

The relation between a WANT and what delivers it. An OPTION SATISFIES a WANT when it delivers the thing the WANT describes. An ITINERARY SATISFIES that WANT for a holder when the holder takes part in such an OPTION. For a WANT about the whole ITINERARY, the ITINERARY SATISFIES it when the property holds. Each SATISFIES relation from an OPTION carries a DEGREE OF SATISFACTION.

Whether delivery is good or bad comes from the DEGREE OF WANT, not from SATISFIES. An overnight bus SATISFIES a WANT about overnight travel; for a holder at −7, that counts against the ITINERARY, and it always counts when the holder takes the bus for any reason.

For a WANT that an OPTION can deliver, no stated relation means unknown, never "does not satisfy", unless a FACT says that the set of OPTIONs that SATISFY the WANT is COMPLETE. No OPTION SATISFIES a WANT about the whole ITINERARY. A relation may be stated directly, or derived from an OPTION's FACTs: a WANT about departures before 06:00 applies to every OPTION that departs earlier.

*Uses:* WANT, OPTION, DEGREE OF WANT, FACT, → ITINERARY, → DEGREE OF SATISFACTION.

### DEGREE OF SATISFACTION

On a SATISFIES relation from an OPTION, a whole number from 0 to 10: how fully the OPTION delivers the thing the WANT describes. Zero states explicitly that it does not. Any value above zero means it does, and the number says how well.

*Uses:* SATISFIES, OPTION, WANT.
*Notes:* the same kebab shop is a 2 for "a nice dinner" and an 8 for "quick food before a train".

---

## 7. Commerce

### OFFER

A seller's proposal, recorded as a FACT: the right to use certain OPTIONs, for certain PERSONs or OBJECTs, in a stated quantity, at a stated price and on stated terms, including the date it expires. An OFFER may list alternative prices, such as "£420, or 35,000 points". An OFFER grants nothing. Missing price or terms are unknown, never free. An OFFER that can still be bought may support a FEASIBLE ITINERARY, with a WARNING that the purchase is not secured.

*Uses:* FACT, OPTION, PERSON, OBJECT, → FEASIBLE, → ITINERARY, → WARNING.

### BOOKING

An accepted agreement with a seller, recorded as a FACT, that secures the right to use certain OPTIONs: a seat on the 11:15 ferry, a room for two nights. A BOOKING records its dated terms, such as what cancelling or changing costs on each date. It states separately how many units it secures, how many uses each unit allows, and which PERSONs or OBJECTs each covers. The PERSONs a BOOKING covers hold its rights; they are not necessarily the PERSONs who take part. A BOOKING gives a right over a period; it never places anyone anywhere, and it does not put an OPTION into an ITINERARY; a LOCK does. Cancelling a BOOKING ends its right and leaves any LOCK in place.

*Uses:* FACT, OPTION, PERSON, OBJECT, → ITINERARY, → LOCK.

---

## 8. DECISIONs

### LOCK

A DECISION that the TRIP includes an OPTION, or at least one OPTION from a stated list or matching a stated description ("a hotel in central Kyoto, nights of the 10th to the 14th"). A LOCK may also fix part of a choice, such as only the date, and names the PERSONs taking part. Detail arrives as new, more specific LOCKs; an existing LOCK is never edited. Every ITINERARY must honor every active LOCK. A LOCK stays until a later DECISION undoes it; no FACT undoes it. If a LOCKed OPTION becomes UNAVAILABLE, the LOCK stays and the COMPILER reports the conflict.

*Uses:* DECISION, TRIP, OPTION, PERSON, FACT, UNAVAILABLE, → ITINERARY, → COMPILER.

### VARIANT

A named what-if version of the TRIP, defined by its PINs. A VARIANT comes with a question about the FILE and is never written in it. The COMPILER checks each VARIANT separately: its ITINERARIES must honor every active LOCK and every PIN in that VARIANT. One VARIANT never affects another, or the TRIP's own result. For comparison, a VARIANT is represented by its highest-SCORE ITINERARY.

*Uses:* TRIP, FILE, LOCK, → PIN, → ITINERARY, → COMPILER.

### PIN

A LOCK that applies only inside one VARIANT: "suppose we did this".

*Uses:* LOCK, VARIANT.

### DISMISSAL

A DECISION that silences one ERROR, WARNING or NOTE as it stood. It identifies the FINDING by its rule and the stable ids involved, never by position in the FILE. The FINDING returns if it gets worse than when it was dismissed. An UNDETERMINED FINDING, and an ERROR meaning the FILE cannot be read, cannot be dismissed. A DISMISSAL changes the report, never the FACTs or the checks.

*Uses:* DECISION, FILE, FACT, → FINDING, → ERROR, → WARNING, → NOTE, → UNDETERMINED.

---

## 9. The COMPILER and its results

### COMPILER

The program that reads one FILE and reports, for the TRIP and for each VARIANT, whether it is FEASIBLE, INFEASIBLE or UNDETERMINED, together with every FINDING. It reads nothing but the FILE, its own pinned rules and SETTINGs: the same FILE gives the same report on any machine, on any day, and each report names the FILE revision, the COMPILER version and the time it treated as now.

*Uses:* FILE, TRIP, VARIANT, → FEASIBLE, → INFEASIBLE, → UNDETERMINED, → FINDING, → SETTING.

### ITINERARY

One complete way the TRIP could go: which OPTIONs happen, the exact start of each, the value chosen or assumed for each duration and the end that follows from it, which PERSONs and OBJECTs take part in each, which WAYs each PERSON takes and when, and, for each OPTION that needs a right, the BOOKING or OFFER that covers it, which price is paid and from which BUDGET, or what each of the BUDGETs that share it pays. Where a duration is unknown, no value is assumed and the end is unknown too. In constraint-solving terms, an ITINERARY is a complete assignment of the TRIP's choices. An ITINERARY is derived by the COMPILER; it is never stored in the FILE.

*Uses:* TRIP, OPTION, WAY, PERSON, OBJECT, BOOKING, OFFER, BUDGET, COMPILER, FILE.

### CONSTRAINT

A requirement every ITINERARY must meet. The CONSTRAINTs include: every traveling PERSON and every OBJECT has one unbroken path; every +10 WANT is SATISFIED and no −10 WANT is; no limited BUDGET currency is overdrawn; every active LOCK is honored; every OPTION's time rules and access cutoffs are kept; every required CAPABILITY and OBJECT is present; and every OPTION that requires a right is covered by a BOOKING or an OFFER. The specification holds the complete list.

*Uses:* ITINERARY, PERSON, OBJECT, WANT, BUDGET, LOCK, OPTION, CAPABILITY, BOOKING, OFFER.

### FEASIBLE

A TRIP or VARIANT is FEASIBLE when at least one ITINERARY meets every CONSTRAINT, however the unknown FACTs turn out.

*Uses:* TRIP, VARIANT, ITINERARY, CONSTRAINT, FACT.
*Notes:* "unknown FACTs" means FACTs the FILE does not state. A CONTINGENT duration is not unknown; it has a stated range, and FEASIBLE may rely on any value in it.

### INFEASIBLE

A TRIP or VARIANT is INFEASIBLE when no ITINERARY meets every CONSTRAINT, however the unknown FACTs turn out. A conclusion that no OPTION or WAY exists to do something needs a FACT that the relevant set is COMPLETE.

*Uses:* TRIP, VARIANT, ITINERARY, CONSTRAINT, FACT, OPTION, WAY, COMPLETE.

### UNDETERMINED

A TRIP, VARIANT or individual check is UNDETERMINED when it is neither FEASIBLE nor INFEASIBLE: the answer depends on FACTs the FILE does not hold, or the search stopped at its stated limit. The report names the missing FACTs and the conditions under which it would be FEASIBLE, or might be.

*Uses:* TRIP, VARIANT, FEASIBLE, INFEASIBLE, FACT, FILE.
*Notes:* an undecided choice never makes a TRIP UNDETERMINED. Choices are what the COMPILER searches over; only missing FACTs or a search limit do.

### FINDING

Anything the COMPILER reports about a TRIP. Every FINDING is an ERROR, a WARNING, a NOTE or UNDETERMINED, and shows its evidence: the FACTs, WANTs and DECISIONs it rests on.

*Uses:* COMPILER, TRIP, FACT, DECISION, → ERROR, → WARNING, → NOTE, UNDETERMINED.

### ERROR

A FINDING that something is broken: the FILE does not follow the format, or a CONSTRAINT cannot be met under the current FACTs, WANTs and DECISIONs.

*Uses:* FINDING, FILE, CONSTRAINT, FACT, DECISION.

### WARNING

A FINDING that something is risky or unpleasant without being broken: a BET, an ITINERARY that is not ROBUST or RECOVERABLE, an OFFER not yet booked, a tight connection.

*Uses:* FINDING, → BET, → ROBUST, → RECOVERABLE, OFFER.

### NOTE

A FINDING worth knowing that needs no action: a WANT nobody has been asked about, an empty day, a STALE FACT.

*Uses:* FINDING, WANT, STALE, FACT.

### SETTING

A threshold the COMPILER uses, such as the minimum connection time or the slack that triggers a WARNING. Each SETTING has a default pinned in the COMPILER version. A FILE may override it, and every report names each override, so a tuned result never reads like an untuned one.

*Uses:* COMPILER, WARNING, FILE.

---

## 10. The OPTIMIZER

### SCORE

A number for one FEASIBLE ITINERARY, under one set of weights: for every PERSON and every WANT they hold that is not at 0, the weight of the WANT for that PERSON times the share of it that counts for them, all added up. For a must and a like, the share is what the ITINERARY delivers to them: the DEGREE OF SATISFACTION out of 10. For a must-not and a dislike, it is what the ITINERARY keeps clear of: 10 less the DEGREE OF SATISFACTION, out of 10. The DEGREE OF SATISFACTION delivered to a PERSON is the highest among the OPTIONs they take part in that SATISFY the WANT, so a WANT counts once for each holder. A must or a like that the ITINERARY does not SATISFY for them adds nothing, and a must-not or a dislike that it does not SATISFY adds its whole weight. Each PERSON who holds a WANT that is not at 0 also has their own SCORE, the same sum over only their WANTs, and every ranking shows it beside the total. A PERSON with no such WANT has no SCORE.

Nobody types a weight. A set of weights agrees with a PERSON where the sizes of their weights follow their ranking, the largest first, with equal sizes for WANTs tied in it, a WANT that they have not ranked has any size, and where, of each two plans they chose between, the one they chose has a SCORE for them at least as high as the other's. Where no set of weights agrees with all of these at once, the OPTIMIZER sets aside the earlier ones that do not fit with the later ones, and a set of weights agrees with the PERSON where it agrees with the rest. The weights of each PERSON add up to 100, so everybody counts the same, and each PERSON's SCORE lies between 0 and 100: 100 where they get all they want and keep clear of all they do not. An ITINERARY is first for sure where its SCORE is the highest under every set of weights that agrees with every PERSON. Where one number has to be shown, the SCORE is worked out with the middle of the weights that agree with each PERSON. For a PERSON who has ranked three WANTs one after another and made no choice, these are 61, 28 and 11, and for WANTs that are all tied, or that they have not ranked at all, the same weight for each.

*Uses:* FEASIBLE, ITINERARY, PERSON, WANT, DEGREE OF WANT, DEGREE OF SATISFACTION, SATISFIES, OPTION.

### OPTIMIZER

The program that compares plans that work for a TRIP and proposes repairs for an INFEASIBLE TRIP. It uses the COMPILER to check what it proposes. Among the plans compared, it shows first the one that can fall the least behind under all the priorities consistent with the travelers’ answers. A higher total SCORE at the middle weights breaks a tie. Where one PERSON’s choice between two plans could settle the question, it shows that choice.

*Uses:* TRIP, INFEASIBLE, COMPILER, SCORE, PERSON.

---

## 11. Risk

### DEADLINE

A dated point at which something about the TRIP changes unless a DECISION comes first: an OFFER expires, a BOOKING's cancellation cost rises, a price changes, or a DECISION a PERSON has set a date for falls due. DEADLINEs come from OFFER and BOOKING terms, from BETs, and from PERSONs. A term can date its DEADLINE from another moment, as a seller does: 48 hours before check-in, or 24 hours after booking. So can an OFFER: on sale 30 days before the concert, or bookable until two days before the visit. Where nothing fixes that moment yet, nobody knows when the DEADLINE is, and the COMPILER says so. The COMPILER lists every upcoming DEADLINE with its STAKE, earliest first.

*Uses:* TRIP, DECISION, OFFER, BOOKING, PERSON, COMPILER, → BET, → STAKE.

### ROBUST

An ITINERARY is ROBUST when it meets every CONSTRAINT however the unknown FACTs turn out, for every value of every CONTINGENT duration.

*Uses:* ITINERARY, CONSTRAINT, CONTINGENT.

### RECOVERABLE

An ITINERARY is RECOVERABLE when, for each BOOKING it relies on, a FEASIBLE ITINERARY would still exist within a stated number of changes if that BOOKING were cancelled.

*Uses:* ITINERARY, BOOKING, FEASIBLE.

### BET

An OPTION is a BET when it must be committed by LOCK or BOOKING before a DEADLINE and a FACT deciding whether it works can first be known at or after that DEADLINE. A BET never makes a TRIP INFEASIBLE. If the FACT can be known before the DEADLINE, there is no BET on that FACT.

*Uses:* OPTION, LOCK, BOOKING, DEADLINE, FACT, TRIP, INFEASIBLE.

### STAKE

What is lost when a DEADLINE passes, or when a BET's FACT goes against it, priced from the OFFER or BOOKING terms. If those terms are missing, the STAKE is unknown; only an explicit zero makes it free.

*Uses:* DEADLINE, BET, FACT, OFFER, BOOKING.
