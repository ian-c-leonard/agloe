# 0039. A record can name the records it replaces

- **Status:** Accepted
- **Date:** 2026-12-08
- **Decided by:** Ian Leonard, that any record of a FILE can name the earlier records it replaces: the newer one stands, and the older stays in the FILE and is shown as set aside. One rule for every kind of record. What it means for a FACT and for a DECISION was settled by Claude, under his rule that such a detail is settled by what a person needs to be able to say in a FILE, and what it means for the other records, that nothing carries over from the one replaced, was settled for him in the same way. He can still overrule either.

## Context

A WANT can name the WANTs it replaces ([decision 0025](0025-a-changed-want-names-the-one-it-replaces.md)). A FACT found out later outranks one about the same thing, such as a new time for the ferry. But an OFFER and a BOOKING are each about themselves: two OFFERs for one OPTION are two OFFERs. So when the lodge's email restates the offer on its page at a new price, a FILE that adds the email keeps both, and a plan can still buy at the old price.

A DECISION can be undone. A traveler who changes a LOCK or a cap needs two records for it, one that undoes the old DECISION and a new one, and nothing in the FILE says that the new one took the old one's place.

A PERSON, a PLACE, an OPTION, a WAY, a BUDGET, a CAPABILITY or an OBJECT is stated once, with no time. When the tour company cancels the harbor tour and runs another from another pier, a FILE can add the new OPTION, but the old one stays an OPTION that a plan can choose, with its LOCK and its BOOKING.

## Options considered

1. **A FACT names the FACTs it replaces.** It outranks each of them, whatever they are about, and the FILE is read as if they had never been stated.
2. **An OFFER from the same seller outranks the earlier one.** It needs a seller on every OFFER, and a seller can hold two offers at once: a room and a suite.
3. **Edit the OFFER in place.** The FILE loses what the seller said first.

What similar formats do: Dublin Core relates a resource to the one it replaces with `replaces`, HL7 FHIR marks a document that replaces another, and iCalendar sends a new version of an event under the same identifier. In each, what took the place of what is stated, never guessed.

## Decision

Option 1, with the same `replaces` as a WANT, for FACTs, for DECISIONs and for every other record.

```json
{
  "id": "lodge-email",
  "offer": {"options": ["two-nights"], "places": 1, "prices": [{"amount": "410.00", "currency": "USD"}]},
  "replaces": ["lodge-faq"],
  "source": {"text": "the lodge's email to Alex"},
  "at": "2027-05-06T14:00:00-05:00[America/Chicago]"
}
```

- **Whatever it is about.** A FACT can replace any FACT, found out no later than it. It outranks each of them, so the FILE is read as if they had never been stated, and the report lists each with the FACT that replaces it.
- **Never stated.** A FACT that another replaces outranks no FACT itself. Where it had outranked one about the same thing, that one holds again.
- **Several and chains.** One FACT can replace several, and several can replace one. A FACT that replaces one that replaces it, in the end, is refused: none of them would stand.
- **Records that name it.** A COMPLETE set of rights lists the OFFERs still open. A set that holds names no OFFER that another replaces: the agent states the set again, which it has to do in any case to name the new OFFER.
- **A DECISION** names DECISIONs of its own kind that it replaces, each made no later than it: a LOCK replaces LOCKs, and a cap replaces caps. Each is undone, and the new one holds. It states why where it replaces a LOCK, as an undoing does, since a LOCK is what a traveler weighed most. A DECISION is undone or replaced at most once, so the report names the one DECISION that took each one's place. A DECISION that undoes is never replaced: whoever changes their mind again makes a DECISION anew.

```json
{
  "id": "lock-skydeck-alex",
  "lock": "skydeck",
  "persons": ["alex"],
  "replaces": ["lock-skydeck"],
  "why": "Sam has a cold and stays in.",
  "by": "sam",
  "at": "2027-05-09T10:00:00-05:00[America/Chicago]"
}
```

- **A PERSON, PLACE, OPTION, WAY, BUDGET, CAPABILITY or OBJECT** names records of its own kind that it replaces, because the thing itself changed. Nothing transfers to the new record. The old record and those that depend on it are set aside, except that a BOOKING, LOCK, split or cap still in force keeps the records it needs. An OPTION kept this way is UNAVAILABLE. A replaced tour leaves its ticket charged and its LOCK unresolved until the seller and traveler settle them separately. A replacement BOOKING accounts for any payment that still stands. The report names what remains to reconcile. The other way, carrying each record over to the new one, would say on the travelers' behalf that the old tour's time, ticket and LOCK hold for the new tour. A record that names one read without only among those it replaces is read as if it did not name it.

```json
{"id": "history-tour", "name": "River history tour", "place": "dock", "replaces": ["boat-tour"]}
```

Where only something that a FACT states changed, such as a time or a price, a new FACT states it, and the record it is about stays.

## Consequences

- An agent records a restated OFFER or BOOKING by adding a FACT that names the one it replaces, and a changed DECISION by adding one that names the one it replaces. An undoing is for a DECISION that nothing takes the place of.
- The report lists a replaced DECISION with the DECISIONs that are undone, and says "replaces it". As JSON, each entry of `undone` says whether the DECISION that undoes it `replaces` it.
- The report as JSON lists a replaced FACT under `outranked`, with the FACT that replaces it under `by`. In words, its line says "replaces it".
- The report lists each other record that another replaces, with the records read without it. As JSON, the list is `replaced_records`.
