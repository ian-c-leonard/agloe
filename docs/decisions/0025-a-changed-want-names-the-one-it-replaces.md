# 0025. A changed WANT names the one it replaces

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decided by:** Ian Leonard

## Context

A FILE is a dated record of what each PERSON said, and nothing in it is edited ([0018](0018-a-later-statement-outranks-an-earlier-one.md)). A holder who changes how much they want something adds an entry ([0024](0024-every-want-says-who-stated-it-and-when.md)). What a WANT is about can change too. Alex wanted deep-dish pizza, and now any pizza will do. Sam wanted a museum, and now wants an art museum. A FILE could say so only by editing the WANT, and then it lost what the WANT had said and the FACTs about it no longer meant what they were found out to mean: the deep-dish place SATISFIES deep-dish pizza 9 out of 10, which says nothing of pizza of any kind.

## Options considered

1. **A new WANT names the WANTs it replaces.** The WANTs it replaces stay in the FILE, and the FILE is read as if they had never been stated, nor what is about them alone.
2. **Dated versions of what a WANT is about, inside the WANT.** Each part of a WANT (its name, what it asks of the ITINERARY, its stretch of each day) would need versions of its own, and a FACT about the WANT could not say which version it is about.
3. **Edit the WANT in place.** The FILE loses what it said, and its FACTs are about something else than when they were found out.

What similar formats do: Dublin Core relates a resource to the one it replaces with `replaces`, and HL7 FHIR marks a document that replaces another with the code "replaces". Wikidata has "replaces" and "replaced by". In each, the older record stays and says what took its place.

## Decision

Option 1.

- **A WANT can name the WANTs it replaces,** with `replaces`. Like every WANT, it says who stated it and when, and it names its own holders: nothing carries over from the WANTs it replaces, since whether each holder wants the new thing has to be said.
- **The WANTs it replaces stay in the FILE.** The FILE is read as if they had never been stated, and so are the records about them alone: a FACT that an OPTION SATISFIES one of them, a FACT that its set is COMPLETE, and a WANT with a limit or to spend less that names it. All of them are still records that the format checks.
- **One WANT can replace several, and several can replace one.** "A museum" and "a gallery" can become "a museum or a gallery", and "a museum" can become "an art museum" and "a science museum". A WANT that is replaced can itself replace another. A WANT that replaces one that replaces it, in the end, is refused: none of them would stand.
- **A ranking or a choice weighs the WANTs as they were when it was made.** It can name a WANT that is replaced later, and the OPTIMIZER weighs nothing of it. It cannot name a WANT that another had replaced by the time it was made.
- **The report names each WANT that another replaces**, with the WANTs that replace it and each record read without it, after everything else but the entries of holders and the FACTs that another outranks and the undone DECISIONs.

## Consequences

- An agent records a change in what a WANT is about by adding a WANT, never by editing one, and states again what is known of the OPTIONs that SATISFY it.
- A limit or a WANT to spend less that names a replaced WANT no longer counts. The report names it, and the agent asks its holders what it is about now.
- A FACT can name the FACTs it replaces in the same way: [decision 0039](0039-a-record-can-name-the-records-it-replaces.md).
