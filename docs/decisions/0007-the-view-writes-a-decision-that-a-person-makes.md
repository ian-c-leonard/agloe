# 0007. The view writes a DECISION that a person makes on the page

- **Status:** Accepted
- **Date:** 2026-11-29
- **Decided by:** Ian Leonard

## Context

The view is a companion to an agent that plans a TRIP. The agent writes the FILE, and a person watches the page, often in a narrow window beside the agent. The page lists what has to be done or decided.

Some of that only a person can settle. Whether the group really takes the train that the COMPILER chose is not a FACT that an agent can look up. In Agloe such a choice is a DECISION, and the first kind is a LOCK: the TRIP includes this OPTION, and these PERSONs take part.

With a page that only shows, the person tells the agent what they decided, and the agent writes the FILE.

A FACT is another matter. It says how the world is, and an agent finds it out.

A person who decides with a click can also change their mind. The vocabulary says that a DECISION is never edited, and that changing your mind is a new DECISION that names the one it undoes. The format has that DECISION. One that undoes a LOCK states why: the foundation says that a LOCK is undone only deliberately, with a reason.

## Options considered

What the page writes:

1. **The page only shows.** The person tells the agent each DECISION in words. Every one costs a turn of the agent, for something that the person has already made up their mind about.
2. **The page writes any record: an editor.** A person could then state every FACT by hand. That is the agent's work, and every kind of record that the page can write has to follow the format as it changes.
3. **The page passes the person's wish to the agent, and the agent writes the FILE.** The FILE keeps one writer. There is no such channel, and the FILE is already the place that the person and the agent share.
4. **The page writes DECISIONs, and nothing else.** One click settles what only the person can settle, and the agent finds it in the FILE.

How the page takes a LOCK back:

1. **The page adds the DECISION that undoes the LOCK.** The FILE keeps what was decided, what was taken back and why.
2. **The page removes the LOCK from the FILE.** That takes one click and no reason. The vocabulary says that a DECISION is never edited, and the FILE would no longer show that the LOCK was made.
3. **The page offers the click and no way back.** A person who clicks by mistake has to ask the agent to take the LOCK out of the FILE, or take it out by hand.

How the view puts the new content on the disk:

1. **It writes into the FILE itself.** The file stays the same file: its owner, its group, an access list, its tags and a second name of the file are as they were, because nothing is done to them. A program that reads the FILE in the moment of the write can find it half written, as it can while an agent writes it.
2. **It writes a new file beside the FILE and moves it into the FILE's place.** Nobody ever reads half a FILE. The new file is another file: what the system kept of the old one is lost unless the view copies each thing, and some of it no program can copy. A second name of the old file keeps the old content.

## Decision

The view writes a DECISION that a person makes on the page, and writes nothing else.

- The first DECISION is a LOCK. Where a plan holds an OPTION with PERSONs in it whom no LOCK names, the page offers to decide it. One click adds one LOCK to the FILE: that OPTION, with those PERSONs.
- A write adds a record. It changes no record and removes none.
- The page takes a LOCK back by adding the DECISION that undoes it. That DECISION states why. So the page asks the person for the reason, and writes it as they wrote it.
- The page offers to take back every LOCK that holds, because the FILE does not say who wrote a LOCK.
- A DECISION that undoes another cannot be undone itself. A person who takes a LOCK back and then changes their mind again decides anew, with a new LOCK.
- The click that adds a LOCK and the way to take one back come to the page together.
- The page offers a click only for what the FILE can hold. It never writes a FACT.
- The page opens as a viewer. A switch at the top of the page says "Viewing" or "Editing", and it says "Viewing" each time the page opens. Only the person moves it. The page offers a click only while it says "Editing". So a page that somebody opened to look changes nothing, and nobody has to start the view again to decide something.
- A write goes through the view. The page sends the DECISION with the name of the view that it hears and the number of the state of the FILE that it shows. The view writes only if it is that view and the FILE is still in that state: a view that served the same address before counts its states in the same way, for another FILE. It makes the new content and checks it with the reader that the COMPILER uses. Then it opens the FILE by its name and looks once more: what it opened holds the content of the state, byte for byte. Then it writes into that file. The FILE is the regular file that the view opens by the FILE's name, once. A file with the same content that has taken the name is the FILE. What becomes of the name after the view has opened the file changes nothing: the view writes what it opened. Then it sees the change as it sees every change, and the COMPILER checks the new FILE. Where the FILE has changed in the meantime, the view writes nothing and says so, and the page shows the FILE as it is now.
- The view puts the new record at the end of the FILE's list of DECISIONs, in the text as it stands, written as the list around it is written. Nothing else in the FILE changes, not a character. Before it writes, the view checks that the new FILE is the old one with that one record more.
- The view gives the record its id: the kind and what the DECISION is about, such as `lock-dinner`, with a number after it where the FILE has that id already.
- Every DECISION says who made it and when ([0022](0022-every-decision-says-who-made-it-and-when.md)). Turned to "Editing", the page asks which PERSON of the FILE is deciding, and sends nothing until one is chosen. The view writes that PERSON, and the time of its own clock, on the clocks of the time zone that the FILE's reports use.
- The view takes a request to write only where the request says that it comes from the view's own site. A browser says that of every page truthfully, so a page of another site cannot make the view write. The view refuses a request that does not say where it comes from.
- The view writes into the FILE itself. The file stays the same file: its owner, its group, its access list, its tags and its other names are as they were. So are its permissions, but for two that a system may take away on a write: the right of a program to run as its owner, and as its group.
- The view first puts the last bytes of the new content after the old end. Where that step fails, no old byte has changed. Then the view writes the part between. Should either step fail, the view puts the FILE back as it was. Where it cannot, it says that a part was written and that the old content could not be put back. Where it cannot find out whether the FILE is as it was, it says that.
- Nothing in the page judges a TRIP. The page offers the click from the FILE and from the report, and the COMPILER answers on the FILE that the click made.

## Consequences

- A person settles a DECISION with one click, and takes it back on the page too. The agent sees both in the FILE the next time it reads the FILE.
- The FILE keeps every LOCK that was made, and with it the DECISION that took it back where one did. It grows with each change of mind.
- Two writers share one FILE. An agent that writes the FILE from a copy it read earlier can write over a DECISION that a person has made since. An agent has to read the FILE before it writes it. The view cannot keep an agent from doing otherwise.
- The view and an agent can write at once, in one case: the agent writes the FILE between the moment the view reads it for the last time and the end of the view's write, or of its putting the old content back. The FILE can then hold a mix of both, and what the agent wrote in that moment can be lost. The view makes that moment as short as it can. Only a way of writing that both keep to would close it, and there is none.
- A program that reads the FILE while the view writes it can find it half written, for a moment. Should the machine lose power in that moment, or the command be ended, the FILE can stay so. The view waits for the system to say that the write is on the disk, and takes either answer. A system can find only then that it has no room. The view has made its writes by then and says that the DECISION is in the FILE: what such a system keeps of them is not known.
- A view that is told to stop starts no write. A write that has passed its last check by then is finished. Each request that the view has in hand gets its answer: the DECISION is in the FILE, or it is not, or a write failed and the FILE may not be as it was, and the answer says which. A view that fails itself, as one that runs out of memory does, gives no answer. Where the command itself is ended before the answer is out, the page cannot tell. It says so, and it offers nothing until it hears a view again and draws the FILE as it is.
- The FILE does not say who made a DECISION, or when. The vocabulary calls a DECISION a dated choice by a PERSON, and the format has no place for either yet. A LOCK that the page writes looks like one that an agent wrote.
- The command needs the right to write the FILE. It makes no other file.
- Whoever can open the page can write a DECISION. The view has no sign-in. Where it answers under a name of its owner's, the gateway before it decides who that is, and every page that the gateway serves under that name counts as the view's.
- A program on the same machine can reach the view and say that it is the page. The view writes with the rights of whoever started it. So on a machine that several people use, another of them can add a DECISION to a FILE that they could not write themselves, as they can already read it through the view.
- Each further kind of DECISION that the page can write is a small step of its own: the time at which the TRIP starts or ends, a cap, and a DISMISSAL once the format has one.
