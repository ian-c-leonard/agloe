"""What the tavern still needs to tell Alex, even after it confirms the pizza."""

import json
from pathlib import Path

import pytest

from agloe.changes import review
from tests.stories import EXAMPLES
from tests.test_changes import STORY

MENU = EXAMPLES / "a-must" / "depends-on-the-menu.json"
TABLE = STORY / "table.json"
PIZZA = STORY / "pizza.json"


@pytest.mark.parametrize("optional", [False, True])
def test_one_reply_can_leave_a_second_question(tmp_path: Path, optional: bool) -> None:
    dinner = json.loads(MENU.read_bytes())
    for key, records in json.loads(TABLE.read_bytes()).items():
        dinner[key].extend(records)
    questions: list[str] = []
    if optional:
        (show,) = dinner["decisions"]
        dinner["decisions"] = []
        pin = {"id": "hear", "persons": show["persons"], "lock": show["lock"]}
        questions.append(json.dumps({"id": "music", "name": "Hear the show", "pins": [pin]}))
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(dinner))
    top = review(path, PIZZA, None, False, questions).split("Records to append")[0]
    assert top.count("UNDETERMINED → UNDETERMINED") == 1
    if optional:
        assert "FEASIBLE → FEASIBLE" in top
        assert "VARIANT music before — Check together" in top
        assert "VARIANT music after — Check" in top
    assert top.count("Dinner at the tavern — with deep-dish pizza") == 1
    assert top.count("Dinner at the tavern — without eating at the counter") == 2
    shown = json.loads(review(path, PIZZA, None, True, questions))
    for side, wants in (("before", {"deep-dish", "counter"}), ("after", {"counter"})):
        report = shown[side]
        if optional:
            report = report["variants"][0]["report"]
        (needed,) = report["missing"]
        assert {item["want"] for item in needed} == wants


def test_no_question_once_the_menu_alone_settles_it() -> None:
    top = review(MENU, PIZZA, None, False).split("Records to append")[0]
    assert "UNDETERMINED → FEASIBLE" in top
    assert top.count("Dinner at the tavern — with deep-dish pizza") == 1
    assert "without eating at the counter" not in top


def test_alternative_menus_are_not_one_list_of_requirements(tmp_path: Path) -> None:
    menus = MENU.with_name("depends-on-two-menus.json")
    change = tmp_path / "doors.json"
    doors = next(f for f in json.loads(MENU.read_bytes())["facts"] if f["id"] == "show-doors")
    change.write_text(json.dumps({"facts": [doors]}))
    top, rest = review(menus, change, None, False).split("Records to append")
    assert "Check together" not in top
    after = json.loads(review(menus, change, None, True))["after"]
    cases = after["missing_in_lists"]
    assert cases["all_of"] == []
    assert [len(entries) for entries in cases["one_from_each"]] == [2, 2]
    assert "Dinner at the tavern SATISFIES deep-dish pizza" in rest


def test_a_name_cannot_change_with_into_without(tmp_path: Path) -> None:
    dinner = json.loads(MENU.read_bytes())
    extra = json.loads(TABLE.read_bytes())
    for kind, values in extra.items():
        dinner[kind].extend(values)
    dinner["facts"][-1]["option"] = "dinner-tavern"
    dinner["options"][1]["name"] = "Dinner"
    dinner["options"][2]["name"] = "Dinner — with deep-dish pizza"
    dinner["wants"][0]["name"] = "deep-dish pizza — without a table"
    dinner["wants"][1]["name"] = "a table"
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(dinner))
    top = review(path, PIZZA, None, False).split("Records to append")[0]
    assert 'Dinner — with "deep-dish pizza — without a table"' in top
    assert '"Dinner — with deep-dish pizza" — without a table' in top


@pytest.mark.parametrize("booked", [True, False])
def test_only_a_deadline_that_matters_keeps_the_question_with_its_case(
    tmp_path: Path, booked: bool
) -> None:
    dinner = json.loads(MENU.read_bytes())
    ticket = json.loads((EXAMPLES / "a-ticket" / "expired-and-sold-out.json").read_bytes())
    dinner["budgets"] = [dict(ticket["budgets"][0], persons=["alex"])]
    if not booked:
        dinner["facts"] = [f for f in dinner["facts"] if "booking" not in f]
    offer = next(f for f in ticket["facts"] if f["id"] == "skydeck-tickets")
    last = next(f for f in ticket["facts"] if f["id"] == "skydeck-is-sold-out-otherwise")
    offer["offer"]["options"] = ["blues-show"]
    last["complete"]["rights_to"] = "blues-show"
    dinner["facts"].extend([offer, last])
    path = tmp_path / "trip.json"
    path.write_text(json.dumps(dinner))
    top, rest = review(path, PIZZA, None, False).split("Records to append")
    assert ("Dinner at the tavern — with deep-dish pizza" in top) == booked
    assert "Dinner at the tavern SATISFIES deep-dish pizza" in rest
