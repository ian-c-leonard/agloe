"""A question, an answer from Alex, and two changes to what the tower offers."""

import json
from pathlib import Path

import pytest

from agloe import answers, compiler, optimizer, report
from agloe.answers import Answer
from agloe.changes import review
from agloe.file import asking, read
from tests.test_changes import STORY

TOWER = STORY / "tower"
VISIT = [(TOWER / "visit.json").read_text()]
PAGE = (STORY.parents[1] / "pages/file/index.html").read_text()


def add(path: Path, name: str) -> None:
    """The proposal and the approved practice copy must answer the same question."""
    source = path.read_bytes()
    change = TOWER / f"{name}.json"
    preview = json.loads(review(path, change, None, True, VISIT))
    assert path.read_bytes() == source
    review(path, change, preview["expect"], True, VISIT)
    trip = asking(read(path), VISIT)
    checked = answers.check(trip)
    assert compiler.check(trip) == checked
    assert report.as_json(trip, checked) == preview["after"]
    assert checked.answer is checked.variants[0].report.answer is Answer.FEASIBLE


def test_losing_the_pass_and_losing_the_winding(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((TOWER / "trip.json").read_bytes())
    for step, visit, score, cost in (
        ("reply", "tower", 100, 0),
        ("price", "tower", 100, 12),
        ("keeper", "bench", 60, 0),
    ):
        add(path, step)
        trip = asking(read(path), VISIT)
        ranked = compiler.rank(trip)
        assert ranked is not None and ranked == optimizer.rank(trip)
        assert [leg.option for leg in ranked.report.itinerary] == [visit, "boat"]
        assert ranked.scores == (("alex", score),)
        assert not ranked.unknowns and not ranked.gains
        assert [lock.id for lock in trip.locks] == ["sail"]
        totals = report.money_totals(trip, ranked.report)
        assert [row["currency"] for row in totals] == (["USD"] if cost else [])
        assert sum(int(row["to_buy"]) for row in totals) == cost
        assert all(int(row["paid"]) == 0 for row in totals)

        # The FILE page lets the reader follow this same morning.
        panel = PAGE.split(f'<p data-morning="{step}">')[1].split("</p>")[0]
        name = {"tower": "Clock tower", "bench": "Repair bench"}[visit]
        assert f"<strong>{name} · ${cost}</strong>" in panel
        assert f"SCORE {score}" in panel
        assert f"| {name} | {score} | ${cost} |" in (TOWER / "README.md").read_text()

    # The tower still sells tickets, even though the repair bench now ranks first.
    trip = asking(read(path), VISIT)
    tower = compiler.side_by_side(trip)
    assert optimizer.side_by_side(trip) == tower
    chosen = tower[0].found
    assert isinstance(chosen, optimizer.Ranked)
    assert chosen.scores == (("alex", 0),)
    assert report.money_totals(trip, chosen.report)[0]["to_buy"] == "12"


def test_the_new_price_without_alexs_reply(tmp_path: Path) -> None:
    path = tmp_path / "trip.json"
    path.write_bytes((TOWER / "trip.json").read_bytes())
    add(path, "price")
    trip = asking(read(path), VISIT)
    assert not trip.wants and not trip.caps
    assert [decision.id for decision in trip.decisions] == ["sail"]
    checked = compiler.check(trip)
    assert [leg.option for leg in checked.itinerary] == ["boat"]
    (climb,) = checked.variants
    assert [leg.option for leg in climb.report.itinerary] == ["tower", "boat"]
    assert report.money_totals(trip, climb.report)[0]["to_buy"] == "12"


@pytest.mark.parametrize(
    ("price", "limit", "time", "answer"),
    [
        ("13", True, "09:00", Answer.INFEASIBLE),
        ("13", False, "09:00", Answer.FEASIBLE),
        ("12", True, "09:29", Answer.FEASIBLE),
        ("12", True, "09:30", Answer.INFEASIBLE),
    ],
)
def test_alexs_limit_and_the_ticket_office_cutoff(
    tmp_path: Path, price: str, limit: bool, time: str, answer: Answer
) -> None:
    trip = json.loads((TOWER / "trip.json").read_text())
    reply = json.loads((TOWER / "reply.json").read_text())
    if not limit:
        del reply["decisions"]
    for key, rows in reply.items():
        trip[key].extend(rows)
    update = json.loads((TOWER / "price.json").read_text())
    for fact in update["facts"]:
        if "offer" in fact:
            fact["offer"]["prices"][0]["amount"] = price
        if "now" in fact:
            fact["at"] = fact["now"] = fact["now"].replace("09:00", time)
    trip["facts"].extend(update["facts"])
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(trip))
    file = asking(read(path), VISIT)
    checked = compiler.check(file)
    assert checked == answers.check(file)
    assert checked.answer is Answer.FEASIBLE
    assert checked.variants[0].report.answer is answer
    ranked = compiler.rank(file)
    assert ranked is not None and ranked == optimizer.rank(file)
    expected = "tower" if answer is Answer.FEASIBLE else "bench"
    assert [leg.option for leg in ranked.report.itinerary] == [expected, "boat"]
