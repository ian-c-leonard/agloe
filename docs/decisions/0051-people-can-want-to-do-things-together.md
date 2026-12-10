# 0051. People can want to do things together

- **Status:** Accepted
- **Date:** 2026-12-10
- **Decided by:** Ian Leonard, that a WANT can be about who is with whom: that some PERSONs do the same things together, or keep apart, as a must or a preference, about everything or only some things, and that every PERSON starts with a weak preference to keep the group together, which a strong want of their own beats. How a FILE writes it, what counts as being apart and how the preference weighs were settled by Claude, under his rule that a detail is settled by what a person needs to be able to say in a FILE. He can still overrule them.

## Context

Alex says: "We'd like to do the big days out together." A FILE can say that two PERSONs share a place, such as a room, and nothing else about who is with whom. So a plan can send Alex and Sam on the boat tour and leave Jo in town, though nothing Jo wants is in town and a place on the tour is free. And of two plans that come out the same for everybody, nothing says that the one that keeps the group together is better.

## Options considered

1. **A WANT to be together.** It names the PERSONs and, like a limit, the WANT whose OPTIONs it is about, or none for every OPTION. As a must, the holder and those PERSONs take part in the same such OPTIONs. As a must-not, they take part in none of them together. As a preference, the fewer times the holder is apart from one of them in such OPTIONs, the better.
2. **Widen the WANT to share a place.** A place is a right bought from an OFFER: sharing a room says nothing about a day out, which needs no right.
3. **A LOCK for each thing.** A LOCK puts named PERSONs in an OPTION. It fixes the plan instead of saying what people want, and it cannot say "together, whatever we do".

What similar tools do: seating and staff-rostering tools have "keep together" and "keep apart" rules, hard or soft. Calendar invites list who goes, but cannot say that people want to be together.

## Decision

Option 1.

```json
{"id": "big-days-together", "name": "the big days out together", "itinerary": {"together": {"with": ["sam", "jo"], "of": "big-day-out"}}, "holders": [{"person": "alex", "degree": 10, "by": "alex", "at": "2027-04-13T10:05:00+01:00[Europe/Lisbon]"}], "by": "alex", "at": "2027-04-13T10:05:00+01:00[Europe/Lisbon]"}
{"id": "apart-on-the-boat", "name": "apart on the boat trips", "itinerary": {"together": {"with": ["alex"], "of": "boat-trip"}}, "holders": [{"person": "jo", "degree": -10, "by": "jo", "at": "2027-04-13T10:06:00+01:00[Europe/Lisbon]"}], "by": "jo", "at": "2027-04-13T10:06:00+01:00[Europe/Lisbon]"}
```

- **What it is about.** Each OPTION that SATISFIES the WANT `of`, or every OPTION where it names none. A holder is apart from the PERSONs it names in such an OPTION where the holder takes part and one of them does not, or one of them takes part and the holder does not. It asks nothing of a WAY, which a plan does not fix, nor of another OPTION outside the FILE, which is not shown. It can name its own holders, as a WANT to share can, and nobody is apart from themselves.
- **A must.** The holder is apart from them in none of these OPTIONs. A plan can still leave all of them out of one.
- **A must-not.** The holder takes part in none of these OPTIONs with any PERSON it names: "Jo keeps apart from Alex on the boat trips".
- **Unknowns.** Where nobody knows whether an OPTION SATISFIES the WANT `of`, the worst case holds the OPTION to the WANT to be together, and the best case does not. So that it does not SATISFY it is a FACT that can help, and the report can ask for it.
- **A preference.** Each such OPTION counts once for each PERSON it names whom the holder is apart from there, and fewer times apart is better. Counting each PERSON, and not only each OPTION, matters: where Sam has lunch instead of the boat tour, Jo coming along on the tour with Alex has Alex apart from one PERSON fewer, though the tour splits the group either way. It weighs as much as the PERSON's ranking gives it, like any other like, so being together can outweigh a mild like and give way to a strong one: a group sticks together, unless they all want to go up a tower and one of them is afraid of heights. A plan delivers 10 of it where it has the holder apart no more often than the fewest times that a plan of the TRIP that works can, so being apart that no plan can help costs nothing. Each time more takes a share, one for each PERSON it names besides the holder, down to nothing: up the tower without Alex, Alex is apart from three PERSONs and loses all of it, and each of the others is apart from Alex alone and loses a third. Once it is all lost, of two plans that come out the same the one that has them apart fewer times still comes first, and a PERSON who comes along to keep the group together holds nothing needless for that. The OPTIMIZER's report gives how often each plan it shows has each PERSON who likes it apart, with the fewest times, as it gives what a plan spends, and never lists it among what the plan shown first leaves out. Asking whether some plan has them together everywhere would take a search of its own, and on a TRIP with many OPTIONs that search can take minutes.
- **The starter WANT.** Staying together is a preference of each PERSON to be with all the others in every OPTION, ranked above their mild likes and below their strong ones and their musts, where each PERSON can move it. An agent asks about the things that matter, such as the big days out, and writes those as WANTs of their own.

## Consequences

- The format gains `together` in a WANT about the whole ITINERARY.
- The first slice builds the must and the must-not in both checkers, the report and the view. The second builds the preference, in both rankings, the report and the view. The starter WANT and the skill follow.
