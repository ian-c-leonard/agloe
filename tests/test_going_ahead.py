"""A DECISION to go ahead without a PERSON's input.

Somebody on the TRIP has not said what they want, or has not ranked it, and does not answer.
The others keep trying, and then one of them decides to go ahead without it. That is their
DECISION, with their name and the time: it says nothing that the silent PERSON did not say.
The OPTIMIZER ranks as it would anyway. Its report lists the gap as gone ahead without, not
as open, until the PERSON says something: a WANT that the DECISION does not name, or a
ranking or a choice of theirs after it, opens it again.
"""

from dataclasses import replace
from typing import Any, cast

import pytest

from agloe import optimizer_report, report
from agloe.file import File, FileError, GoingAhead, Undoing, Undone, instant, load
from agloe.optimizer import WentAhead
from tests.stories import Document, chooses, must, ranks, undoes
from tests.test_choices import P_SEEN, Q_SEEN
from tests.test_limits import checked
from tests.test_optimizer import evening_document, ranked
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds

AT = "2027-03-04T18:00:00-08:00[America/Los_Angeles]"
# Sam likes blues, the pizza and the view, and has ranked none of them. Kim likes the view
# too, and has ranked it. Lee comes along, and nobody has said what Lee wants.
WANTS = (
    must("blues", likes=("sam",)),
    must("pizza", likes=("sam",)),
    must("view", likes=("sam", "kim")),
)
PERSONS = ("sam", "kim", "lee")
KIM_RANKS = ranks("kim", "view")


def going_ahead(person: str, *unranked: str, by: str = "kim", id: str | None = None) -> Document:
    """A DECISION by ``by`` to go ahead without ``person``'s ranking of these WANTs, or, with
    none, without their saying what they want."""
    found: Document = {
        "id": id or f"without-{person}",
        "going_ahead_without": person,
        "by": by,
        "at": AT,
    }
    if unranked:
        found["unranked"] = list(unranked)
    return found


SAM_UNRANKED = going_ahead("sam", "blues", "pizza", "view")
LEE_SAYS_NOTHING = going_ahead("lee")


def night(*decisions: Any, wants: tuple[Any, ...] = WANTS) -> File:
    return load(evening_document(KIM_RANKS, *decisions, persons=PERSONS, wants=wants))


def refused(*decisions: Any) -> tuple[str, ...]:
    try:
        night(*decisions)
    except FileError as said:
        return said.problems
    raise AssertionError("the FILE is accepted")


# The format.


def test_a_decision_goes_ahead_without_what_a_person_has_not_said() -> None:
    file = night(SAM_UNRANKED, LEE_SAYS_NOTHING)
    at = instant(AT)
    assert file.going_ahead == (
        GoingAhead("without-sam", "sam", "kim", at, ("blues", "pizza", "view")),
        GoingAhead("without-lee", "lee", "kim", at),
    )
    # The COMPILER never reads it: it is kept apart, and the report on the TRIP is the same.
    assert file.decisions == ()
    assert checked(file) == checked(night())


def test_a_person_goes_ahead_without_another_persons_input() -> None:
    assert refused(going_ahead("jo")) == ("/decisions/1: jo is not a PERSON in this FILE",)
    assert refused(going_ahead("lee", by="jo")) == (
        "/decisions/1/by: jo is not a PERSON in this FILE",
    )
    assert refused(going_ahead("sam", "jazz")) == ("/decisions/1: jazz is not a WANT in this FILE",)
    # Nobody goes ahead without their own input: that would be a PERSON saying that they will
    # not say, which a FILE does not record.
    assert refused(going_ahead("lee", by="lee")) == (
        "/decisions/1: lee cannot go ahead without their own input",
    )
    assert refused(LEE_SAYS_NOTHING, going_ahead("lee", id="again")) == (
        "/decisions/2: another DECISION already goes ahead without the input of lee",
    )
    assert refused(
        {**LEE_SAYS_NOTHING, "at": "2027-02-30T18:00:00-08:00[America/Los_Angeles]"}
    ) == (
        "/decisions/1: 2027-02-30T18:00:00-08:00[America/Los_Angeles] is not a real date and time",
    )
    # It says who decided it and when, and names each WANT once.
    document = evening_document(KIM_RANKS, LEE_SAYS_NOTHING, persons=PERSONS, wants=WANTS)
    del document["decisions"][1]["at"]
    with pytest.raises(FileError) as refusal:
        load(document)
    (said,) = refusal.value.problems
    assert "/decisions/1" in said
    (said,) = refused({**LEE_SAYS_NOTHING, "unranked": []})
    assert said.endswith("[] should be non-empty")
    (said,) = refused(going_ahead("sam", "blues", "blues"))
    assert said.endswith("['blues', 'blues'] has non-unique elements")


def test_a_decision_to_go_ahead_can_be_undone() -> None:
    gone = undoes("without-lee", "Lee wrote back.")
    file = night(LEE_SAYS_NOTHING, gone)
    assert file.going_ahead == ()
    made = GoingAhead("without-lee", "lee", "kim", instant(AT))
    assert file.undone == (
        Undone(made, Undoing("no-without-lee", "without-lee", "Lee wrote back.")),
    )
    # Another beside the one that is undone.
    again = night(LEE_SAYS_NOTHING, gone, going_ahead("lee", by="sam", id="again"))
    assert [each.id for each in again.going_ahead] == ["again"]
    said = report.as_text(file, checked(file))
    assert (
        "  without-lee: kim decides at 8:00 pm (UTC-6) on Thursday 4 March 2027 to go ahead"
        ' without lee\'s saying what they want. no-without-lee undoes it. Why: "Lee wrote back."'
    ) in said
    file = night(SAM_UNRANKED, undoes("without-sam"))
    assert (
        "  without-sam: kim decides at 8:00 pm (UTC-6) on Thursday 4 March 2027 to go ahead"
        " without sam's ranking of blues, pizza and view. no-without-sam undoes it."
    ) in report.as_text(file, checked(file))


def test_the_page_is_sent_each_decision_to_go_ahead_that_is_undone() -> None:
    file = night(SAM_UNRANKED, undoes("without-sam"))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    (gone,) = cast("list[dict[str, Any]]", sent["undone"])
    assert gone["going_ahead"] == {
        "person": "sam",
        "by": "kim",
        "at": "8:00 pm (UTC-6) on Thursday 4 March 2027",
        "unranked": ["blues", "pizza", "view"],
    }
    assert [key for key, value in gone.items() if value is not None] == [
        "decision",
        "by",
        "replaces",
        "going_ahead",
    ]

    def changed(**said: object) -> bool:
        again = sent_for(file, checked(file))
        undone = cast("list[dict[str, Any]]", again["undone"])[0]
        undone["going_ahead"] = {**undone["going_ahead"], **said}
        return holds(again)

    assert changed(unranked=[])
    assert not changed(person="jo")
    assert not changed(by="sam")
    assert not changed(unranked=["jazz"])
    assert not changed(unranked=["blues", "blues"])
    assert not changed(at=" ")
    assert not changed(extra=1)


# What the OPTIMIZER makes of it.


def test_the_report_lists_what_the_trip_goes_ahead_without_and_not_as_open() -> None:
    """Kim decides to go ahead without Sam's ranking and without Lee's input. The ranking is
    the same, and what was open is gone ahead without."""
    before = ranked(night())
    assert before.unranked == (("sam", ("blues", "pizza", "view")),)
    assert before.no_wants_yet == ("lee",)
    assert before.gone_ahead == ()
    file = night(SAM_UNRANKED, LEE_SAYS_NOTHING)
    after = ranked(file)
    at = instant(AT)
    assert after.gone_ahead == (
        WentAhead("sam", "without-sam", "kim", at, ("blues", "pizza", "view")),
        WentAhead("lee", "without-lee", "kim", at, ()),
    )
    assert (after.unranked, after.no_wants_yet) == ((), ())
    # It changes no ranking.
    assert replace(after, unranked=before.unranked, no_wants_yet=("lee",), gone_ahead=()) == (
        replace(before, report=after.report)
    )
    said = optimizer_report.as_text(file, after)
    assert "OPEN" not in said
    assert (
        "\n\nNOTE: kim decided at 8:00 pm (UTC-6) on Thursday 4 March 2027 to go ahead without"
        " sam's ranking of blues, pizza and view: the OPTIMIZER assumes nothing about how much"
        " they weigh for sam beyond what sam's choices between two plans say.\n\n"
    ) in said
    assert (
        "\n\nNOTE: kim decided at 8:00 pm (UTC-6) on Thursday 4 March 2027 to go ahead without"
        " lee's input: nobody has said what lee wants. lee has no SCORE, and the plans are"
        " ranked without them.\n\n"
    ) in said
    first = cast("dict[str, Any]", optimizer_report.as_json(file, after)["first"])
    assert first["gone_ahead"] == [
        {
            "person": "sam",
            "decision": "without-sam",
            "by": "kim",
            "at": "2027-03-04T20:00:00-06:00[America/Chicago]",
            "unranked": ["blues", "pizza", "view"],
        },
        {
            "person": "lee",
            "decision": "without-lee",
            "by": "kim",
            "at": "2027-03-04T20:00:00-06:00[America/Chicago]",
            "unranked": [],
        },
    ]
    assert (first["unranked"], first["no_wants_yet"]) == ([], [])


def test_what_a_person_says_after_it_opens_it_again() -> None:
    # Sam comes to want jazz too: going ahead named three WANTs, not jazz, so jazz is open.
    jazz = must("jazz", likes=("sam",))
    found = ranked(night(SAM_UNRANKED, wants=(*WANTS, jazz)))
    assert found.unranked == (("sam", ("jazz",)),)
    assert found.gone_ahead[0].unranked == ("blues", "pizza", "view")
    # Sam ranks the view after it: Sam has said something since, and the rest is open again.
    found = ranked(night(SAM_UNRANKED, ranks("sam", "view")))
    assert found.unranked == (("sam", ("blues", "pizza")),)
    assert found.gone_ahead == ()
    # A ranking made before it is what Sam had said when Kim decided: it stays so, wherever
    # the FILE lists it.
    earlier = {**ranks("sam", "view"), "at": "2027-03-04T19:00:00-06:00[America/Chicago]"}
    found = ranked(night(earlier, going_ahead("sam", "blues", "pizza")))
    assert found.unranked == ()
    found = ranked(night(going_ahead("sam", "blues", "pizza"), earlier))
    assert found.unranked == ()
    assert [each.unranked for each in found.gone_ahead] == [("blues", "pizza")]
    # A choice after it opens it again too.
    found = ranked(night(SAM_UNRANKED, chooses("sam", Q_SEEN, P_SEEN)))
    assert found.unranked == (("sam", ("blues", "pizza", "view")),)
    # Lee comes to hold a WANT: going ahead without Lee's saying what Lee wants no longer
    # covers anything, and Lee's WANT is still to be ranked.
    found = ranked(night(LEE_SAYS_NOTHING, wants=(*WANTS, must("jazz", likes=("lee",)))))
    assert found.gone_ahead == ()
    assert found.unranked == (("sam", ("blues", "pizza", "view")), ("lee", ("jazz",)))
    # Sam had ranked all three: nothing is left to go ahead without.
    found = ranked(night(ranks("sam", "view", "blues", "pizza"), going_ahead("sam", "blues")))
    assert (found.gone_ahead, found.unranked) == ((), ())
