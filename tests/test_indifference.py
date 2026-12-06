"""A holder at 0: a PERSON who said that they do not mind a WANT."""

from dataclasses import replace
from random import Random
from typing import Any, cast

from agloe import answers, compiler, reference, report
from agloe.answers import Answer
from agloe.file import AtMost, File, Want
from agloe.reference import Unknown, broken, worst_case
from tests.stories import (
    at_most,
    cutoff,
    does_not_mind,
    ends_at,
    holding,
    lasts,
    lock,
    must,
    must_not,
    satisfies,
    starts_at,
    stays,
    trip,
)
from tests.test_cross_check import random_trip
from tests.test_limits import (
    EVERY,
    MUSEUMS,
    SAM_AT_MOST_TWO,
    SATISFY,
    a_day,
    checked,
    in_each,
    is_one_conflict,
    refused,
    taken_by,
)
from tests.test_view_calendar import sent_for
from tests.test_view_persons import all_persons
from tests.test_view_places import all_places
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

SAM_DOES_NOT_MIND = does_not_mind("museum", "sam")


def also_at_zero(want: Any, *persons: str) -> Any:
    """The same WANT with these PERSONs as holders at 0 after its own."""
    holders = [*want["holders"], *(holding(person, 0) for person in persons)]
    return {**want, "holders": holders}


def only_at_zero(want: Any, *persons: str) -> Any:
    """The same WANT with nobody for a holder but these PERSONs at 0."""
    return {**want, "holders": [holding(person, 0) for person in persons], "by": persons[0]}


# The format.


def test_a_holder_at_zero_does_not_mind() -> None:
    (museum,) = a_day(*EVERY, wants=(must("museum", "alex", indifferent=("sam",)),)).wants
    assert museum == Want("museum", "museum", ("alex",), (), None, None, ("sam",))
    # A WANT can have nobody for a holder but PERSONs at 0.
    (museum,) = a_day(*EVERY, wants=(does_not_mind("museum", "sam", "alex"),)).wants
    assert (museum.musts, museum.must_nots, museum.indifferent) == ((), (), ("sam", "alex"))


def test_a_later_entry_at_zero_outranks_a_must_or_a_must_not() -> None:
    """Sam said that the museum was a must, or a must-not, and then that Sam does not mind."""
    for held in (
        must("museum", "sam", indifferent=("sam",)),
        also_at_zero(must_not("museum", "sam"), "sam"),
    ):
        (museum,) = a_day(*EVERY, wants=(held,)).wants
        assert (museum.musts, museum.must_nots, museum.indifferent) == ((), (), ("sam",))
    (museum,) = a_day(*EVERY, wants=(does_not_mind("museum", "sam", "sam"),)).wants
    assert museum.indifferent == ("sam",)


def test_a_want_about_the_whole_itinerary_is_a_must_or_is_at_zero_for_a_holder() -> None:
    limit = also_at_zero(at_most(2, "museum", "sam"), "alex")
    home = also_at_zero(ends_at("town", "alex"), "sam")
    _, few, ending = a_day(*EVERY, wants=(SAM_DOES_NOT_MIND, limit, home)).wants
    assert few == Want(
        "few-museum", "few-museum", ("sam",), (), None, AtMost(2, "museum"), ("alex",)
    )
    assert ending == Want("ending", "ending", ("alex",), (), "town", None, ("sam",))
    # Nobody but holders at 0.
    limit = only_at_zero(at_most(2, "museum"), "sam")
    home = only_at_zero(ends_at("town"), "sam", "alex")
    _, few, ending = a_day(*EVERY, wants=(SAM_DOES_NOT_MIND, limit, home)).wants
    assert (few.musts, few.indifferent) == ((), ("sam",))
    assert (ending.musts, ending.indifferent) == ((), ("sam", "alex"))
    # A FILE states none as a must-not.
    never = at_most(2, "museum", "sam")
    never["holders"][0]["degree"] = -10
    assert refused(SAM_DOES_NOT_MIND, never) == (
        "/wants/1/holders/0/degree: -10 is not one of [10, 'like', 0]",
    )


# What it means.


def test_a_want_asks_nothing_of_a_holder_at_zero() -> None:
    """Nobody has to visit a museum, and anybody may."""
    none = checked(a_day(*EVERY, wants=(SAM_DOES_NOT_MIND,)))
    assert none.answer is Answer.FEASIBLE
    assert none.itinerary == ()
    assert "museum" not in none.relies_on
    every = checked(a_day(*EVERY, locks=in_each("sam", *MUSEUMS), wants=(SAM_DOES_NOT_MIND,)))
    assert every.answer is Answer.FEASIBLE
    assert taken_by(every, "sam") == ["art", "science", "history"]
    assert "museum" not in every.relies_on


def test_a_holder_at_zero_changes_nothing_for_the_other_holders() -> None:
    for held in (must("museum", "alex"), must_not("museum", "alex")):
        for locks in ((), in_each("sam", "art"), in_each("alex", "art"), in_each("alex", "lunch")):
            alone = checked(a_day(*EVERY, locks=locks, wants=(held,)))
            beside = checked(a_day(*EVERY, locks=locks, wants=(also_at_zero(held, "sam"),)))
            assert beside == alone


def test_a_limit_counts_a_want_that_nobody_must_have() -> None:
    """Sam does not mind museums, and takes part in at most two."""
    wants = (SAM_DOES_NOT_MIND, SAM_AT_MOST_TWO)
    three = a_day(*EVERY, locks=in_each("sam", *MUSEUMS), wants=wants)
    found = checked(three)
    assert found.answer is Answer.INFEASIBLE
    assert found.conflict == (
        "art-gives-museum",
        "science-gives-museum",
        "history-gives-museum",
        "few-museum",
        "sam-in-art",
        "sam-in-science",
        "sam-in-history",
    )
    assert is_one_conflict(three, found.conflict)
    two = checked(a_day(*EVERY, locks=in_each("sam", "art", "science"), wants=wants))
    assert two.answer is Answer.FEASIBLE
    assert taken_by(two, "sam") == ["art", "science"]
    assert "few-museum" in two.relies_on
    assert "museum" not in two.relies_on
    # None is fine too.
    none = checked(a_day(*EVERY, wants=wants))
    assert (none.answer, none.itinerary) == (Answer.FEASIBLE, ())


def test_a_report_asks_about_an_option_and_a_want_that_nobody_must_have() -> None:
    """Nobody said whether lunch is a museum, and Sam is in two museums and in lunch."""
    wants = (SAM_DOES_NOT_MIND, SAM_AT_MOST_TWO)
    locks = in_each("sam", "art", "science", "lunch")
    file = a_day(*SATISFY, locks=locks, wants=wants)
    found = checked(file)
    assert found.answer is Answer.UNDETERMINED
    assert [[each.unknown for each in case] for case in found.missing] == [
        [Unknown("does not satisfy", "lunch", want="museum")]
    ]
    assert "The trip works if lunch does not SATISFY museum." in report.as_text(file, found)
    # With no limit on it, nothing about such a WANT is unknown.
    plain = a_day(*SATISFY, locks=locks, wants=(SAM_DOES_NOT_MIND,))
    assert not [each for each in reference.unknowns(plain) if each.want == "museum"]
    assert checked(plain).answer is Answer.FEASIBLE


def test_a_plan_relies_on_the_complete_set_of_a_want_that_nobody_must_have() -> None:
    """Sam is in two museums and in lunch. Only the FACT that the FILE states every museum
    says that lunch is no third one."""
    wants = (SAM_DOES_NOT_MIND, SAM_AT_MOST_TWO)
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "science", "lunch"), wants=wants))
    assert found.answer is Answer.FEASIBLE
    assert "every-museum" in found.relies_on
    # With one museum and lunch it would be two at most, and the plan holds without that FACT.
    found = checked(a_day(*EVERY, locks=in_each("sam", "art", "lunch"), wants=wants))
    assert found.answer is Answer.FEASIBLE
    assert "every-museum" not in found.relies_on


def test_a_limit_limits_nobody_who_holds_it_at_zero() -> None:
    limit = only_at_zero(at_most(2, "museum"), "sam")
    file = a_day(*EVERY, locks=in_each("sam", *MUSEUMS), wants=(SAM_DOES_NOT_MIND, limit))
    assert file.limits_on("museum") == ()
    found = checked(file)
    assert found.answer is Answer.FEASIBLE
    assert "few-museum" not in found.relies_on
    # It is a must for Alex alone: Sam is in all three, and Alex in no more than two.
    limit = also_at_zero(at_most(2, "museum", "alex"), "sam")
    for person, answer in (("sam", Answer.FEASIBLE), ("alex", Answer.INFEASIBLE)):
        locks = in_each(person, *MUSEUMS)
        file = a_day(*EVERY, locks=locks, wants=(SAM_DOES_NOT_MIND, limit))
        assert checked(file).answer is answer


def test_an_end_of_the_trip_asks_nothing_of_a_holder_at_zero() -> None:
    """Sam is at a museum in town, and the FILE lists no way to the river."""
    timed = [starts_at("art", 9), lasts("art", "PT1H"), cutoff("art", "PT0S")]

    def answered(home: Any) -> Answer:
        file = trip(
            ["sam"],
            ["town", "river"],
            [stays("art", "town")],
            timed,
            [lock("art", "sam")],
            wants=[home],
        )
        return checked(file).answer

    assert answered(ends_at("river", "sam")) is Answer.UNDETERMINED
    assert answered(only_at_zero(ends_at("river"), "sam")) is Answer.FEASIBLE


def test_a_report_says_nothing_of_a_limit_that_limits_nobody() -> None:
    """Other WAYs and another OPTION count toward a limit that is a must for somebody. A
    limit whose holders are all at 0 adds nothing to what a report says of them."""
    nobody = only_at_zero(at_most(2, "museum"), "sam")
    # Sam is LOCKed into a museum in town and a boat on the river, and the FILE lists no way
    # between the two.
    options = [stays("art", "town"), stays("boat", "river")]
    timed = [starts_at("art", 9), lasts("art", "PT1H"), cutoff("art", "PT0S")]
    timed += [starts_at("boat", 14), lasts("boat", "PT1H"), cutoff("boat", "PT0S")]
    facts = [*timed, satisfies("art", "museum"), satisfies("boat", "museum", 0)]
    locks = [lock("art", "sam"), lock("boat", "sam")]

    def by_other_ways(*wants: Any) -> str:
        file = trip(["sam", "alex"], ["town", "river"], options, facts, locks, wants=list(wants))
        found = checked(file)
        assert found.answer is Answer.UNDETERMINED
        return report.as_text(file, found)

    helps = (
        "Other WAYs help only if they can be taken when the plan needs them, with a right"
        " where they need one"
    )
    assert f"{helps}." in by_other_ways(SAM_DOES_NOT_MIND, nobody)
    assert by_other_ways(SAM_DOES_NOT_MIND, nobody) == by_other_ways(SAM_DOES_NOT_MIND)
    over = f"{helps}, and only if they put no PERSON who takes them over a limit."
    assert over in by_other_ways(SAM_DOES_NOT_MIND, SAM_AT_MOST_TWO)

    # A museum is a must for Alex, and no listed OPTION is one: another OPTION has to be found.
    none = [satisfies(name, "museum", 0) for name in (*MUSEUMS, "lunch")]

    def by_another_option(*wants: Any) -> str:
        file = a_day(*none, locks=in_each("alex", "art"), wants=wants)
        found = checked(file)
        assert [[each.unknown for each in case] for case in found.missing] == [
            [Unknown("another option", want="museum", person="alex")]
        ]
        return report.as_text(file, found)

    alex = must("museum", "alex", indifferent=("sam",))
    counts = "It counts toward each limit of theirs on what it SATISFIES."
    assert counts in by_another_option(alex, at_most(1, "museum", "alex"))
    assert counts not in by_another_option(alex, nobody)
    assert by_another_option(alex, nobody) == by_another_option(alex)


# Against a check that tries everything.


def with_some_at_zero(rng: Random, file: File) -> File:
    """The same FILE with holders at 0.

    Each WANT that an OPTION can deliver loses each must and each must-not one time in four:
    that PERSON is at 0 instead. So some WANTs have nobody but holders at 0. Then each WANT
    that an OPTION can deliver gets a limit four times in five, of one or two times, for one
    or more PERSONs. A limit holds each of the others at 0 half the time. One limit in five
    is a must for nobody: all its holders are at 0. Half the FILEs get a WANT to end the TRIP
    at some PLACE that is a must for nobody too.
    """
    people = [person.id for person in file.persons]
    wants: list[Want] = []
    for want in file.wants:
        if not want.delivered:
            wants.append(want)
            continue
        gone = tuple(person for person in (*want.musts, *want.must_nots) if rng.random() < 0.25)
        wants.append(
            replace(
                want,
                musts=tuple(person for person in want.musts if person not in gone),
                must_nots=tuple(person for person in want.must_nots if person not in gone),
                indifferent=gone,
            )
        )
    limits: list[Want] = []
    for want in wants:
        if want.delivered and rng.random() < 0.8 and people:
            holders = tuple(rng.sample(people, rng.randrange(1, len(people) + 1)))
            others = tuple(
                person for person in people if person not in holders and rng.random() < 0.5
            )
            limit = AtMost(rng.choice([1, 1, 2]), want.id)
            name = f"few-{want.id}"
            if rng.random() < 0.2:
                holders, others = (), holders
            limits.append(Want(name, name, holders, (), None, limit, others))
    if rng.random() < 0.5 and file.places and people:
        place = rng.choice(file.places).id
        some = tuple(rng.sample(people, rng.randrange(1, len(people) + 1)))
        limits.append(Want("idle-end", "idle-end", (), (), place, None, some))
    return replace(file, wants=(*wants, *limits))


def with_nobody_at_zero(file: File) -> File:
    """The same FILE with each holder at 0 left out.

    A WANT about the whole ITINERARY that is then a must for nobody is left out with them:
    no FACT and no other WANT names it. A WANT that an OPTION can deliver stays, with no
    holder where all were at 0, as a WANT that a report has taken away does.
    """
    kept = [want for want in file.wants if want.delivered or want.musts]
    return replace(file, wants=tuple(replace(want, indifferent=()) for want in kept))


def test_both_checkers_agree_on_trips_with_holders_at_zero() -> None:
    rng = Random(20261141)
    answered: set[Answer] = set()
    at_zero = nobody_must = counted = conflicts = idle_limits = idle_ends = 0
    for number in range(1000):
        plain = random_trip(
            rng,
            0.15,
            ["alex", "sam"],
            count=3,
            with_wants=1,
            must_nots=0.2,
            whole_sets=0.4,
            with_ways=0.4 if number % 2 else 0,
        )
        file = with_some_at_zero(rng, plain)
        found = answers.check(file)
        assert compiler.check(file) == found
        # A holder at 0 is asked nothing: the report is that of the FILE without them.
        without = with_nobody_at_zero(file)
        assert answers.check(without) == found
        assert compiler.check(without) == found
        gone = [want for want in file.wants if want not in without.wants and not want.musts]
        idle_limits += any(want.at_most is not None for want in gone)
        idle_ends += any(want.ends_at is not None for want in gone)
        answered.add(found.answer)
        at_zero += any(want.indifferent for want in file.wants)
        free = {
            want.id
            for want in file.wants
            if want.delivered and want.indifferent and not want.musts and not want.must_nots
        }
        nobody_must += bool(free)
        limits = [want for want in file.wants if want.at_most is not None and want.musts]
        counted += any(want.at_most is not None and want.at_most.of in free for want in limits)
        if found.answer is Answer.FEASIBLE:
            assert broken(file, worst_case(file), found.itinerary) == []
        if found.answer is Answer.INFEASIBLE and any(
            want.id in found.conflict
            for want in limits
            if want.at_most is not None and want.at_most.of in free
        ):
            assert is_one_conflict(file, found.conflict)
            conflicts += 1
    assert answered == set(Answer)
    # Of the 1,000 trips, 823 have a holder at 0. In 206 nobody must have some WANT or must
    # not have it, in 127 a limit counts such a WANT, and 6 conflicts hold such a limit. 198
    # have a limit that is a must for nobody, and 502 an end of the TRIP that is.
    assert at_zero > 750
    assert nobody_must > 170
    assert counted > 100
    assert conflicts > 3
    assert idle_limits > 150
    assert idle_ends > 420


# The words.


def test_the_report_says_who_does_not_mind_a_want_that_it_names() -> None:
    held = must("museum", "alex", indifferent=("sam",))
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held,))
    assert "  museum: museum is a must for alex; sam does not mind" in report.as_text(
        file, checked(file)
    )
    both = also_at_zero(must("museum", "alex", never=("sam",)), "jo", "kim")
    options = [stays(name, "town") for name in MUSEUMS]
    timed: list[Any] = []
    for hour, name in zip((9, 11, 14), MUSEUMS, strict=True):
        timed += [starts_at(name, hour), lasts(name, "PT1H"), cutoff(name, "PT0S")]
    file = trip(["alex", "sam", "jo", "kim"], ["town"], options, [*timed, *EVERY], [], wants=[both])
    assert (
        "  museum: museum is a must for alex and a must-not for sam; jo and kim do not mind"
    ) in report.as_text(file, checked(file))
    # What a WANT about the whole ITINERARY asks stays beside those of whom it asks it.
    each = also_at_zero(at_most(1, "museum", "alex", "kim"), "jo")
    file = trip(
        ["alex", "sam", "jo", "kim"], ["town"], options, [*timed, *EVERY], [], wants=[both, each]
    )
    assert (
        "  few-museum: few-museum is a must for alex and kim: each to take part in at most 1"
        " OPTION that SATISFIES museum; jo does not mind"
    ) in report.as_text(file, checked(file))
    limit = also_at_zero(at_most(2, "museum", "sam"), "alex")
    file = a_day(*EVERY, locks=in_each("sam", "art"), wants=(SAM_DOES_NOT_MIND, limit))
    said = report.as_text(file, checked(file))
    assert (
        "  few-museum: few-museum is a must for sam: to take part in at most 2 OPTIONs that"
        " SATISFY museum; alex does not mind"
    ) in said
    # The plan relies on no WANT that nobody must have or must not have.
    assert "  museum:" not in said


# The page.


def test_the_page_is_sent_who_does_not_mind_and_says_so() -> None:
    held = must("museum", "alex", indifferent=("sam",))
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held, SAM_AT_MOST_TWO))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    museum, few = sent["wants"]
    assert (museum["musts"], museum["must_nots"], museum["indifferent"]) == (["alex"], [], ["sam"])
    assert few["indifferent"] == []
    # The PERSONs come in the order of the FILE, which is Sam and then Alex.
    other = a_day(*EVERY, wants=(does_not_mind("museum", "alex", "sam"),))
    both = sent_for(other, checked(other))
    assert both["wants"][0]["indifferent"] == ["sam", "alex"]
    assert all_wants([both])[0]["wants"][0]["holds"] == "sam and alex do not mind."

    def said() -> list[str]:
        assert holds(sent)
        (shown,) = all_wants([sent])
        return [want["holds"] for want in shown["wants"]]

    assert said() == [
        "A must for alex. sam does not mind.",
        "sam must take part in at most 2 OPTIONs that SATISFY museum.",
    ]
    # Several do not mind.
    museum.update(musts=[], indifferent=["sam", "alex"])
    few.update(musts=["sam"], indifferent=["alex"])
    assert said() == [
        "sam and alex do not mind.",
        "sam must take part in at most 2 OPTIONs that SATISFY museum. alex does not mind.",
    ]
    few.update(musts=[], indifferent=["sam"])
    assert said()[1] == "To take part in at most 2 OPTIONs that SATISFY museum: sam does not mind."
    museum.update(must_nots=["alex"], indifferent=["sam"])
    assert said()[0] == "A must-not for alex. sam does not mind."


def test_the_page_says_who_does_not_mind_where_the_trip_ends() -> None:
    home = also_at_zero(ends_at("town", "alex"), "sam")
    file = a_day(locks=in_each("alex", "art"), wants=(home,))
    sent = sent_for(file, checked(file))
    (ending,) = sent["wants"]
    assert (ending["musts"], ending["indifferent"]) == (["alex"], ["sam"])

    def said() -> str:
        assert holds(sent)
        (shown,) = all_wants([sent])
        return cast("str", shown["wants"][0]["holds"])

    def at_town() -> tuple[list[str], list[list[str]]]:
        """What the card of the PLACE says, and what each PERSON's card says of the end."""
        (places,) = all_places([sent])
        (persons,) = all_persons([sent])
        return places["places"][0]["holds"], [each["ends"] for each in persons["persons"]]

    assert said() == "alex must end the TRIP at town. sam does not mind."
    # The WANT asks it of Alex alone: the cards of the PLACE and of the PERSONs say so.
    assert at_town() == (["alex must end the TRIP here."], [[], ["Must end the TRIP at town."]])
    ending.update(musts=[], indifferent=["sam", "alex"])
    assert said() == "To end the TRIP at town: sam and alex do not mind."
    assert at_town() == ([], [[], []])


def test_the_page_refuses_holders_that_no_file_states() -> None:
    held = must("museum", "alex", indifferent=("sam",))
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held, SAM_AT_MOST_TWO))

    def changed(want: int = 0, **parts: object) -> bool:
        sent = sent_for(file, checked(file))
        cast("dict[str, Any]", sent["wants"][want]).update(parts)
        return holds(sent)

    assert changed()
    assert changed(musts=[], indifferent=["sam", "alex"])
    assert changed(1, musts=[], indifferent=["sam"])
    # A WANT has a holder, a PERSON of the TRIP, and names each once.
    assert not changed(musts=[], indifferent=[])
    assert not changed(indifferent=["alex"])
    assert not changed(must_nots=["sam"])
    assert not changed(indifferent=["nobody"])
    assert not changed(indifferent=["sam", "sam"])
    assert not changed(indifferent="sam")
    assert not changed(indifferent=[1])
    assert not changed(1, indifferent=["sam"])
    sent = sent_for(file, checked(file))
    del sent["wants"][0]["indifferent"]
    assert not holds(sent)
