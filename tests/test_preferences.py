"""A like and a dislike, and a ranking of a PERSON's WANTs: what the OPTIMIZER weighs.

The COMPILER reads none of them. A like and a dislike ask nothing of an ITINERARY, and a
ranking is a DECISION that asks nothing of one either.
"""

from dataclasses import replace
from random import Random
from typing import Any, cast

from agloe import answers, compiler, optimizer, report
from agloe.answers import Answer
from agloe.file import File, FileError, Ranking, Undoing, Undone, Want
from agloe.reference import broken, worst_case
from tests.stories import (
    DECIDED,
    FOUND,
    FOUND_LATER,
    STATED,
    at_most,
    ends_at,
    holding,
    must,
    ranks,
    undoes,
)
from tests.test_cross_check import random_trip
from tests.test_limits import EVERY, a_day, checked, in_each
from tests.test_view_calendar import sent_for
from tests.test_view_trip import holds
from tests.test_view_wants import all_wants

SAM_LIKES_IT = must("museum", "alex", likes=("sam",))
SAM_DISLIKES_FOOD = must("food", dislikes=("sam",))


def refused(*wants: Any, decisions: tuple[Any, ...] = ()) -> tuple[str, ...]:
    try:
        a_day(*EVERY, locks=decisions, wants=wants)
    except FileError as said:
        return said.problems
    raise AssertionError("the FILE is accepted")


def ranked(*decisions: Any) -> File:
    """Sam likes museums and dislikes food. Alex must visit a museum."""
    return a_day(*EVERY, locks=decisions, wants=(SAM_LIKES_IT, SAM_DISLIKES_FOOD))


# The format.


def test_a_holder_can_like_or_dislike_a_want() -> None:
    (museum,) = a_day(*EVERY, wants=(SAM_LIKES_IT,)).wants
    assert museum == Want("museum", "museum", ("alex",), likes=("sam",))
    (museum,) = a_day(*EVERY, wants=(must("museum", dislikes=("alex", "sam")),)).wants
    assert (museum.musts, museum.dislikes, museum.likes) == ((), ("alex", "sam"), ())
    # A WANT can have nobody for a holder but PERSONs who like it.
    (museum,) = a_day(*EVERY, wants=(must("museum", likes=("sam",), indifferent=("alex",)),)).wants
    assert (museum.likes, museum.indifferent) == (("sam",), ("alex",))


def test_a_later_entry_for_a_person_outranks_an_earlier_one() -> None:
    """Of two entries for Sam stated at one instant, the one later among the holders holds."""
    for held, holds_as in (
        (must("museum", "sam", likes=("sam",)), "likes"),
        (must("museum", likes=("sam",), dislikes=("sam",)), "dislikes"),
        (must("museum", dislikes=("sam",), indifferent=("sam",)), "indifferent"),
    ):
        file = a_day(*EVERY, wants=(held,))
        (museum,) = file.wants
        assert getattr(museum, holds_as) == ("sam",)
        assert [(each.entry.entry, each.by.entry) for each in file.restated] == [(0, 1)]
    # Sam said that the museum was a must, and later that it is only a like. Listed first, the
    # later entry still holds, and Alex stated it for Sam.
    later = holding("sam", "like", at=FOUND, by="alex")
    held = {**must("museum", "sam"), "holders": [later, holding("sam", 10)]}
    file = a_day(*EVERY, wants=(held,))
    (museum,) = file.wants
    assert (museum.musts, museum.likes) == ((), ("sam",))
    (restated,) = file.restated
    assert (restated.entry.degree, restated.by.degree, restated.by.by) == (10, "like", "alex")
    assert restated.entry.at < restated.by.at
    # Each PERSON keeps the place of their first entry.
    held = {**must("museum", "sam", "alex"), "holders": [*must("m", "sam", "alex")["holders"]]}
    held["holders"].append(holding("sam", "like"))
    (museum,) = a_day(*EVERY, wants=(held,)).wants
    assert (museum.musts, museum.likes) == (("alex",), ("sam",))


def test_every_want_and_entry_says_who_stated_it_and_when() -> None:
    file = a_day(*EVERY, wants=(SAM_LIKES_IT,))
    (stated,) = file.stated
    assert (stated.want, stated.by) == ("museum", "alex")
    assert [(each.person, each.degree, each.by) for each in file.held] == [
        ("alex", 10, "alex"),
        ("sam", "like", "sam"),
    ]
    for part in ("by", "at"):
        (said,) = refused({key: value for key, value in SAM_LIKES_IT.items() if key != part})
        assert said.endswith(f"/wants/0: '{part}' is a required property")
        entry = {key: value for key, value in holding("sam", "like").items() if key != part}
        (said,) = refused({**SAM_LIKES_IT, "holders": [entry]})
        assert said.endswith(f"/wants/0/holders/0: '{part}' is a required property")
    assert refused({**SAM_LIKES_IT, "by": "jo"}) == (
        "/wants/0/by: jo is not a PERSON in this FILE",
    )
    stranger = holding("sam", "like", by="jo")
    assert refused({**SAM_LIKES_IT, "holders": [stranger]}) == (
        "/wants/0/holders/0/by: jo is not a PERSON in this FILE",
    )
    (said,) = refused({**SAM_LIKES_IT, "holders": [holding("sam", "like", at="2027-02-30")]})
    assert said.startswith("/wants/0/holders/0")


def test_an_end_and_a_limit_can_be_a_like_and_a_want_to_share_a_like_or_a_dislike() -> None:
    limit = at_most(2, "museum", "sam")
    limit["holders"].append(holding("alex", "like"))
    assert a_day(*EVERY, wants=(SAM_LIKES_IT, limit)).wants[1].likes == ("alex",)
    limit["holders"][1]["degree"] = "dislike"
    assert refused(SAM_LIKES_IT, limit) == (
        "/wants/1/holders/1/degree: 'dislike' is not one of [10, 'like', 0]",
    )
    home = ends_at("town", "alex")
    home["holders"].append(holding("sam", "like"))
    assert a_day(*EVERY, wants=(SAM_LIKES_IT, home)).wants[1].likes == ("sam",)
    home["holders"][1]["degree"] = "dislike"
    assert refused(SAM_LIKES_IT, home) == (
        "/wants/1/holders/1/degree: 'dislike' is not one of [10, 'like', 0]",
    )
    share = {
        "id": "share",
        "name": "share",
        "itinerary": {"shares_with": ["alex"]},
        "by": "sam",
        "at": STATED,
    }
    held = {**share, "holders": [holding("sam", "like")]}
    assert a_day(*EVERY, wants=(SAM_LIKES_IT, held)).wants[1].likes == ("sam",)
    held = {**share, "holders": [holding("sam", "dislike")]}
    assert a_day(*EVERY, wants=(SAM_LIKES_IT, held)).wants[1].dislikes == ("sam",)
    # A WANT to share can still be a must-not.
    never = {**share, "holders": [holding("sam", -10)]}
    assert a_day(*EVERY, wants=(SAM_LIKES_IT, never)).wants[1].must_nots == ("sam",)


def test_a_ranking_ranks_the_wants_that_a_person_holds() -> None:
    file = ranked(ranks("sam", "museum", "food"))
    assert file.rankings == (Ranking("sam-ranks", "sam", (("museum",), ("food",))),)
    # A ranking is a DECISION that the COMPILER never reads: it is kept apart.
    assert file.decisions == ()
    # Two WANTs that weigh the same for a PERSON tie in one place.
    tied = ranked(ranks("sam", ("food", "museum")))
    assert tied.rankings == (Ranking("sam-ranks", "sam", (("food", "museum"),)),)
    # A ranking need not list every WANT that the PERSON holds, and a must is ranked too.
    alone = ranked(ranks("alex", "museum"), *in_each("alex", "art"))
    assert alone.rankings == (Ranking("alex-ranks", "alex", (("museum",),)),)
    assert [each.id for each in alone.decisions] == ["alex-in-art"]


def test_a_ranking_names_a_person_and_wants_of_the_file() -> None:
    wants = (SAM_LIKES_IT, SAM_DISLIKES_FOOD)
    assert refused(*wants, decisions=({**ranks("jo", "museum"), "by": "alex"},)) == (
        "/decisions/0: jo is not a PERSON in this FILE",
    )
    assert refused(*wants, decisions=(ranks("sam", "nothing"),)) == (
        "/decisions/0: nothing is not a WANT in this FILE",
    )
    # Each WANT once, in one place.
    assert refused(*wants, decisions=(ranks("sam", "museum", ("food", "museum")),)) == (
        "/decisions/0: museum is ranked more than once",
    )
    (said,) = refused(*wants, decisions=(ranks("sam", ("food", "food")),))
    assert said.endswith("['food', 'food'] has non-unique elements")
    # It ranks something, and each place holds a WANT.
    (said,) = refused(*wants, decisions=({"id": "r", "person": "sam", "ranking": []},))
    assert said.endswith("at /decisions/0/ranking, [] should be non-empty")
    nothing_tied: list[list[str]] = [[]]
    (said,) = refused(*wants, decisions=({"id": "r", "person": "sam", "ranking": nothing_tied},))
    assert said.endswith("at /decisions/0/ranking/0, [] should be non-empty")


def test_a_ranking_lists_only_wants_that_the_person_holds_and_minds() -> None:
    wants = (SAM_LIKES_IT, SAM_DISLIKES_FOOD)
    assert refused(*wants, decisions=(ranks("alex", "food"),)) == (
        "/decisions/0: alex is no holder of food",
    )
    at_zero = must("food", "alex", indifferent=("sam",))
    assert refused(SAM_LIKES_IT, at_zero, decisions=(ranks("sam", "museum", "food"),)) == (
        "/decisions/0: sam holds food at 0",
    )


def test_a_ranking_ranks_the_wants_as_the_person_held_them_when_it_was_made() -> None:
    """Sam ranked food, and only later said that food does not matter to them. The ranking
    stays right, and the OPTIMIZER weighs nothing of food for Sam."""
    later = {
        **SAM_DISLIKES_FOOD,
        "holders": [holding("sam", "dislike"), holding("sam", 0, FOUND_LATER)],
    }
    file = a_day(*EVERY, locks=(ranks("sam", "museum", "food"),), wants=(SAM_LIKES_IT, later))
    assert file.wants[1].indifferent == ("sam",)
    (sam,) = [each for each in optimizer.holders(file) if each.person == "sam"]
    assert sam.ranking == (("museum",),)
    # A ranking made before Sam held a WANT names one that Sam held then not at all.
    held = {**SAM_DISLIKES_FOOD, "holders": [holding("sam", "dislike", FOUND_LATER)]}
    assert refused(SAM_LIKES_IT, held, decisions=(ranks("sam", "museum", "food"),)) == (
        "/decisions/0: sam is no holder of food yet when it is made",
    )
    # An entry stated at the very instant of the ranking counts.
    held = {**SAM_DISLIKES_FOOD, "holders": [holding("sam", "dislike", DECIDED)]}
    a_day(*EVERY, locks=(ranks("sam", "museum", "food"),), wants=(SAM_LIKES_IT, held))
    # And one at 0 then is refused, whatever comes later.
    held = {
        **SAM_DISLIKES_FOOD,
        "holders": [holding("sam", 0), holding("sam", "like", FOUND_LATER)],
    }
    assert refused(SAM_LIKES_IT, held, decisions=(ranks("sam", "museum", "food"),)) == (
        "/decisions/0: sam holds food at 0",
    )


def test_the_report_lists_an_entry_that_a_later_one_outranks() -> None:
    later = holding("sam", "like", FOUND)
    held = {**SAM_LIKES_IT, "holders": [holding("alex", 10), holding("sam", 10), later]}
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held,))
    said = report.as_text(file, checked(file))
    heading = (
        "DEGREEs OF WANT that one stated later outranks. This report reads the FILE without them"
        " (times in America/Chicago, each with its offset from UTC):"
    )
    assert said.endswith(
        f"\n{heading}\n  museum, for sam: sam stated at 9:00 am (UTC-6) on Friday 1 January 2027"
        " that it is a must. sam stated at 9:00 am (UTC-5) on Friday 30 April 2027 that it is a"
        " like, which outranks it.\n"
    )
    assert report.as_json(file, checked(file))["outranked_holders"] == [
        {"want": "museum", "person": "sam", "entry": 1, "by": 2}
    ]
    # The rest is as in the report of a FILE that never had the entry.
    never = a_day(*EVERY, locks=in_each("alex", "art"), wants=(SAM_LIKES_IT,))
    assert said.startswith(report.as_text(never, checked(never)))
    # At 0, the PERSON does not mind it.
    held = {**SAM_LIKES_IT, "holders": [holding("alex", 10), holding("sam", 0), later]}
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held,))
    assert "that sam does not mind it. sam stated at" in report.as_text(file, checked(file))


def test_a_file_holds_one_ranking_for_a_person_among_those_that_hold() -> None:
    twice = (ranks("sam", "museum"), ranks("sam", "food", id="again"))
    assert refused(SAM_LIKES_IT, SAM_DISLIKES_FOOD, decisions=twice) == (
        "/decisions/1: another DECISION already ranks the WANTs of sam",
    )
    # A new ranking beside one that is undone.
    file = ranked(ranks("sam", "museum"), undoes("sam-ranks"), ranks("sam", "food", id="again"))
    assert file.rankings == (Ranking("again", "sam", (("food",),)),)
    first = Ranking("sam-ranks", "sam", (("museum",),))
    assert file.undone == (Undone(first, Undoing("no-sam-ranks", "sam-ranks")),)
    # One for each PERSON.
    both = ranked(ranks("sam", "food", "museum"), ranks("alex", "museum"))
    assert [each.person for each in both.rankings] == ["sam", "alex"]


def test_a_ranking_that_is_undone_is_still_a_record_of_the_file() -> None:
    wants = (SAM_LIKES_IT, SAM_DISLIKES_FOOD)
    gone = undoes("sam-ranks", "Sam thought again.")
    assert refused(*wants, decisions=(ranks("sam", "nothing"), gone)) == (
        "/decisions/0: nothing is not a WANT in this FILE",
    )
    assert refused(*wants, decisions=(ranks("sam", "food", "food"), gone)) == (
        "/decisions/0: food is ranked more than once",
    )
    # It weighs nothing, so it can name a WANT that the PERSON does not hold.
    file = ranked(ranks("alex", "food"), gone | {"undoes": "alex-ranks"})
    assert file.rankings == ()
    assert [each.decision.id for each in file.undone] == ["alex-ranks"]


# What they mean: nothing to the COMPILER.


def test_a_like_or_a_dislike_asks_nothing_of_the_compiler() -> None:
    """Sam likes the museums, or dislikes them: the report is the one where Sam does not mind."""
    for locks in ((), in_each("sam", "art"), in_each("alex", "art"), in_each("alex", "lunch")):
        for alex in (must("museum", "alex"), must("museum", never=("alex",))):
            mind = {**alex, "holders": [*alex["holders"], holding("sam", 0)]}
            plain = checked(a_day(*EVERY, locks=locks, wants=(mind,)))
            for degree in ("like", "dislike"):
                held = {**alex, "holders": [*alex["holders"], holding("sam", degree)]}
                assert checked(a_day(*EVERY, locks=locks, wants=(held,))) == plain
    # A WANT that nobody holds but as a like is not relied on.
    found = checked(
        a_day(*EVERY, locks=in_each("sam", "art"), wants=(must("museum", likes=("sam",)),))
    )
    assert found.answer is Answer.FEASIBLE
    assert "museum" not in found.relies_on


def test_a_ranking_asks_nothing_of_the_compiler() -> None:
    for locks in ((), in_each("alex", "art"), in_each("alex", "lunch")):
        plain = checked(ranked(*locks))
        found = checked(ranked(*locks, ranks("sam", "food", "museum"), ranks("alex", "museum")))
        assert found == plain
        assert "sam-ranks" not in found.relies_on
        assert "alex-ranks" not in found.conflict


def with_preferences(rng: Random, file: File) -> File:
    """The same FILE with some holders at 0 turned into a like or a dislike, and rankings.

    Each WANT that an OPTION can deliver loses each must and each must-not one time in four:
    that PERSON likes it, dislikes it or does not mind it instead. Then each PERSON who holds
    a WANT ranks some of them, half the time.
    """
    wants: list[Want] = []
    for want in file.wants:
        if not want.delivered:
            wants.append(want)
            continue
        gone = [person for person in (*want.musts, *want.must_nots) if rng.random() < 0.25]
        turned: dict[str, list[str]] = {"likes": [], "dislikes": [], "indifferent": []}
        for person in gone:
            turned[rng.choice(list(turned))].append(person)
        wants.append(
            replace(
                want,
                musts=tuple(person for person in want.musts if person not in gone),
                must_nots=tuple(person for person in want.must_nots if person not in gone),
                **{kind: tuple(persons) for kind, persons in turned.items()},
            )
        )
    rankings: list[Ranking] = []
    for person in file.persons:
        held = [
            want.id
            for want in wants
            if person.id in (*want.musts, *want.must_nots, *want.likes, *want.dislikes)
        ]
        if held and rng.random() < 0.5:
            order = tuple((want,) for want in rng.sample(held, rng.randrange(1, len(held) + 1)))
            rankings.append(Ranking(f"{person.id}-ranks", person.id, order))
    return replace(file, wants=tuple(wants), said=(*rankings, *file.choices))


def as_at_zero(file: File) -> File:
    """The same FILE with every like and dislike held at 0 instead, and no ranking."""
    return replace(
        file,
        wants=tuple(
            replace(
                want,
                likes=(),
                dislikes=(),
                indifferent=(*want.indifferent, *want.likes, *want.dislikes),
            )
            for want in file.wants
        ),
        said=file.choices,
    )


def test_both_checkers_agree_on_trips_with_likes_and_dislikes() -> None:
    rng = Random(20261204)
    answered: set[Answer] = set()
    liked = disliked = rankings = 0
    for number in range(400):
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
        file = with_preferences(rng, plain)
        found = answers.check(file)
        assert compiler.check(file) == found
        # A like, a dislike and a ranking are asked nothing: the report is that of the FILE
        # where each of those holders is at 0.
        assert answers.check(as_at_zero(file)) == found
        if found.answer is Answer.FEASIBLE:
            assert broken(file, worst_case(file), found.itinerary) == []
        answered.add(found.answer)
        liked += any(want.likes for want in file.wants)
        disliked += any(want.dislikes for want in file.wants)
        rankings += bool(file.rankings)
    assert answered == set(Answer)
    assert liked > 50
    assert disliked > 50
    assert rankings > 200


# The words.


def test_the_report_says_who_likes_or_dislikes_a_want_that_it_names() -> None:
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(SAM_LIKES_IT,))
    assert "  museum: museum is a must for alex; sam likes it" in report.as_text(
        file, checked(file)
    )
    held = must("museum", "alex", dislikes=("sam",))
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(held,))
    assert "  museum: museum is a must for alex; sam dislikes it" in report.as_text(
        file, checked(file)
    )


def test_the_report_lists_a_ranking_that_is_undone() -> None:
    gone = undoes("sam-ranks", "Sam thought again.")
    file = ranked(ranks("sam", "food", "museum"), gone)
    said = report.as_text(file, checked(file))
    assert (
        '  sam-ranks: sam ranks food first, then museum. no-sam-ranks undoes it. Why: "Sam'
        ' thought again."'
    ) in said
    file = ranked(ranks("sam", ("food", "museum")), undoes("sam-ranks"))
    assert "  sam-ranks: sam ranks food and museum tied for first. no-sam-ranks undoes it." in (
        report.as_text(file, checked(file))
    )
    wants = (SAM_LIKES_IT, SAM_DISLIKES_FOOD, must("views", likes=("sam",)))
    file = a_day(
        *EVERY, locks=(ranks("sam", "views", ("food", "museum")), undoes("sam-ranks")), wants=wants
    )
    assert "  sam-ranks: sam ranks views first, then food and museum tied. no-sam-ranks" in (
        report.as_text(file, checked(file))
    )
    as_json = report.as_json(file, checked(file))
    assert as_json["undone"] == [
        {"decision": "sam-ranks", "by": "no-sam-ranks", "replaces": False, "why": None}
    ]
    # A ranking that holds is no record of the COMPILER's report.
    said = report.as_text(ranked(ranks("sam", "food")), checked(ranked(ranks("sam", "food"))))
    assert "sam-ranks" not in said


# The page.


def test_the_page_is_sent_who_likes_and_dislikes_and_says_so() -> None:
    file = ranked(*in_each("alex", "art"))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    museum, food = cast("list[dict[str, Any]]", sent["wants"])
    assert (museum["musts"], museum["likes"], museum["dislikes"]) == (["alex"], ["sam"], [])
    assert (food["musts"], food["likes"], food["dislikes"]) == ([], [], ["sam"])

    def said() -> list[str]:
        assert holds(sent)
        (shown,) = all_wants([sent])
        return [want["holds"] for want in shown["wants"]]

    assert said() == ["A must for alex. A like for sam.", "A dislike for sam."]
    museum.update(musts=[], likes=["sam", "alex"], indifferent=[])
    food.update(dislikes=["sam"], indifferent=["alex"])
    assert said() == ["A like for sam and alex.", "A dislike for sam. alex does not mind."]


def test_the_page_says_who_would_rather_keep_to_a_limit() -> None:
    few = at_most(2, "museum", "alex", likes=("sam",))
    file = a_day(*EVERY, locks=in_each("alex", "art"), wants=(SAM_LIKES_IT, few))
    sent = sent_for(file, checked(file))
    limit = cast("list[dict[str, Any]]", sent["wants"])[1]
    assert (limit["musts"], limit["likes"]) == (["alex"], ["sam"])

    def said() -> str:
        assert holds(sent)
        (shown,) = all_wants([sent])
        return shown["wants"][1]["holds"]

    assert said() == (
        "alex must take part in at most 2 OPTIONs that SATISFY museum."
        " sam would rather take part in at most 2 OPTIONs that SATISFY museum."
    )
    limit.update(musts=[], likes=["sam", "alex"])
    assert (
        said()
        == "sam and alex would rather each take part in at most 2 OPTIONs that SATISFY museum."
    )
    limit.update(likes=["sam"], indifferent=["alex"])
    assert said() == (
        "sam would rather take part in at most 2 OPTIONs that SATISFY museum. alex does not mind."
    )


def test_the_page_refuses_likes_that_no_file_states() -> None:
    file = a_day(
        *EVERY, locks=in_each("alex", "art"), wants=(SAM_LIKES_IT, at_most(2, "museum", "sam"))
    )

    def changed(want: int = 0, **parts: object) -> bool:
        sent = sent_for(file, checked(file))
        cast("dict[str, Any]", sent["wants"][want]).update(parts)
        return holds(sent)

    assert changed()
    assert changed(likes=[], dislikes=["sam"])
    assert not changed(likes=["alex"])
    assert not changed(likes=["sam", "sam"])
    assert not changed(dislikes=["nobody"])
    assert not changed(likes="sam")
    # A WANT with a limit can be a like, and it is a dislike for nobody.
    assert changed(1, musts=[], likes=["sam"])
    assert not changed(1, dislikes=["alex"])
    # So can a WANT about where the TRIP ends. A WANT to share can be either.
    assert changed(1, at_most=None, ends_at="town", musts=[], likes=["sam"])
    assert not changed(1, at_most=None, ends_at="town", musts=[], dislikes=["sam"])
    assert changed(1, at_most=None, shares_with=["alex"], musts=[], likes=["sam"])
    assert changed(1, at_most=None, shares_with=["alex"], musts=[], dislikes=["sam"])


def test_the_page_is_sent_each_ranking_that_is_undone() -> None:
    file = ranked(ranks("sam", "food", ("museum",)), undoes("sam-ranks", "Sam thought again."))
    sent = sent_for(file, checked(file))
    assert holds(sent)
    (gone,) = cast("list[dict[str, Any]]", sent["undone"])
    assert gone == {
        "decision": "sam-ranks",
        "by": "no-sam-ranks",
        "replaces": False,
        "why": "Sam thought again.",
        "lock": None,
        "cap": None,
        "starts": None,
        "ends": None,
        "ranking": {"person": "sam", "order": [["food"], ["museum"]]},
        "choice": None,
        "going_ahead": None,
    }

    nothing_tied: list[list[str]] = [[]]

    def changed(**ranking: object) -> bool:
        again = sent_for(file, checked(file))
        undone = cast("list[dict[str, Any]]", again["undone"])
        undone[0]["ranking"] = {**undone[0]["ranking"], **ranking}
        return holds(again)

    assert changed(order=[["food", "museum"]])
    assert not changed(person="jo")
    assert not changed(order=[])
    assert not changed(order=nothing_tied)
    assert not changed(order=[["food"], ["food"]])
    assert not changed(order=[["nothing"]])
    assert not changed(order=["food"])
    assert not changed(extra=1)
    # It said one thing: a ranking, and nothing else.
    again = sent_for(file, checked(file))
    cast("list[dict[str, Any]]", again["undone"])[0]["starts"] = "8:00 am"
    assert not holds(again)
