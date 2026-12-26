"""Saved plans must be fixed before kickoff, and marked only on what was said."""
import json
from datetime import date

import pandas as pd
import pytest

from footy import gameplan, plan_ledger, ratings
from test_gameplan import fixture, predictions, results  # noqa: F401  (results is a fixture)

MADE = "2026-12-25T07:00:00Z"


@pytest.fixture(autouse=True)
def before_the_match(monkeypatch):
    monkeypatch.setattr(plan_ledger, "today", lambda: date(2026, 12, 25))


def plan(day="2026-12-26", **changes):
    team = {"name": "Us", "plan": [{"title": "T", "text": "X", "evidence": "E", "basis": "B"}],
            "tactics": {"approach": {"name": "A", "text": "X", "evidence": "E"},
                        "instructions": [{"phase": "P", "do": "D", "because": "B", "board": {}}]}}
    return {"id": "E0_Us_Them", "league": "E0", "date": day, "home": "Us", "away": "Them", "headline": "H",
            "readings": [reading()], "teams": [team, {**team, "name": "Them"}], **changes}


def reading(**changes):
    return {"team": "Us", "number": "xg", "expected": 2.0, "average": 1.5, **changes}


def saved(**changes):
    return plan_ledger.to_save(plan(**changes), MADE)


def played(day="2026-12-26", **changes):
    match = {"Date": f"{pd.Timestamp(day):%d/%m/%Y}", "HomeTeam": "Us", "AwayTeam": "Them", "FTHG": 2, "FTAG": 1, "HTHG": 1, "HTAG": 1,
             "HxG": 1.8, "AxG": 0.9, "HS": 15, "AS": 9, "HST": 6, "AST": 3, "HC": 7, "AC": 2, **changes}
    return {"E0": ratings.team_rows(pd.DataFrame([match]))}


def test_saves_one_to_three_days_ahead_and_the_first_plan_stays(tmp_path):
    path = tmp_path / "ledger" / "plans.jsonl"
    days = ["2026-12-25", "2026-12-26", "2026-12-28", "2026-12-29"]
    content = {"generated_at": MADE, "plans": [plan(day, id=f"E0_{day}") for day in days]}
    assert [row["date"] for row in plan_ledger.save(path, content)] == ["2026-12-26", "2026-12-28"]
    before = path.read_bytes()
    later = {"generated_at": "2026-12-26T07:00:00Z", "plans": [plan(day, id=f"E0_{day}", headline="Changed") for day in days]}
    assert [row["date"] for row in plan_ledger.save(path, later)] == ["2026-12-29"]
    assert path.read_bytes().startswith(before)


def test_an_old_plans_file_is_not_saved_after_the_match(tmp_path, monkeypatch):
    monkeypatch.setattr(plan_ledger, "today", lambda: date(2026, 12, 27))
    assert plan_ledger.save(tmp_path / "plans.jsonl", {"generated_at": MADE, "plans": [plan()]}) == []


def test_a_match_that_moves_gets_a_new_plan(tmp_path):
    path = tmp_path / "plans.jsonl"
    plan_ledger.save(path, {"generated_at": MADE, "plans": [plan()]})
    assert len(plan_ledger.save(path, {"generated_at": MADE, "plans": [plan("2026-12-27")]})) == 1


def test_a_damaged_ledger_is_never_written_over(tmp_path):
    path = tmp_path / "plans.jsonl"
    path.write_text('{"id": "E0_Us', encoding="utf-8")
    plans = tmp_path / "gameplans.json"
    plans.write_text(json.dumps({"generated_at": MADE, "plans": [plan()]}), encoding="utf-8")
    assert plan_ledger.main(["--plans", str(plans), "--ledger", str(path), "--marks", str(tmp_path / "marks.csv")]) == 1
    assert path.read_text(encoding="utf-8") == '{"id": "E0_Us'


@pytest.mark.parametrize("said, column, value, verdict", [
    (reading(), "HxG", 1.8, ("more", "yes")),
    (reading(), "HxG", 1.2, ("more", "no")),
    (reading(expected=1.0), "HxG", 1.2, ("fewer", "yes")),
    (reading(expected=0.9, average=1.0), "HxG", 0.8, ("fewer", "yes")),  # exactly 10% below
    (reading(expected=1.6), "HxG", 3.0, ("average", "")),
    (reading(team="Them", number="corners", expected=7.0, average=5.0), "AC", 8, ("more", "yes")),
    (reading(number="second half", expected=1.2, average=0.8), "FTHG", 2, ("more", "yes")),
])
def test_marks_a_reading_against_the_match(said, column, value, verdict):
    [entry] = plan_ledger.mark([saved(readings=[said])], played(**{column: value}))
    assert (entry["expects"], entry["came_true"]) == verdict


def test_only_a_played_match_with_the_number_is_marked():
    assert plan_ledger.mark([saved()], played("2026-12-27")) == []           # another day
    assert plan_ledger.mark([saved()], played(HxG=None)) == []               # no xG in the file: unknown, not 0
    assert plan_ledger.mark([{**saved(), "recorded_at": "2026-12-26T07:00:00Z"}], played()) == []  # written on the day itself


def test_marks_survive_a_source_that_fails_and_follow_a_correction(tmp_path, monkeypatch):
    plans, ledger, marks = (tmp_path / name for name in ("gameplans.json", "plans.jsonl", "marks.csv"))
    plans.write_text(json.dumps({"generated_at": MADE, "plans": [plan()]}), encoding="utf-8")
    command = ["--plans", str(plans), "--ledger", str(ledger), "--marks", str(marks)]
    monkeypatch.setattr(plan_ledger, "load_rows", lambda *_: played()["E0"])
    assert plan_ledger.main(command) == 0
    first = marks.read_text(encoding="utf-8")
    assert first.splitlines()[1] == "2026-12-26,E0,Us,Them,Us,xg,2.0,1.5,1.8,more,yes"

    def fail(*_):
        raise OSError("offline")
    monkeypatch.setattr(plan_ledger, "load_rows", fail)
    assert plan_ledger.main(command) == 0
    assert marks.read_text(encoding="utf-8") == first
    monkeypatch.setattr(plan_ledger, "load_rows", lambda *_: played(HxG=1.1)["E0"])
    assert plan_ledger.main(command) == 0
    assert marks.read_text(encoding="utf-8").splitlines()[1:] == ["2026-12-26,E0,Us,Them,Us,xg,2.0,1.5,1.1,more,no"]


def test_the_summary_admits_when_there_is_little_to_go_on():
    marks = plan_ledger.mark([saved()], played())
    assert "1 of 1 times" in plan_ledger.summary(marks) and "weak evidence" in plan_ledger.summary(marks)
    assert "weak" not in plan_ledger.summary(marks * plan_ledger.ENOUGH)
    assert "No clear reading" in plan_ledger.summary([])


def test_real_plans_carry_each_reading_once(results):  # noqa: F811
    [made] = gameplan.build(predictions(fixture()))["plans"]
    seen = [(entry["team"], entry["number"]) for entry in made["readings"]]
    assert seen and len(seen) == len(set(seen))
    rows = ratings.rate_league(ratings.team_rows(results["E0"]))
    for entry in made["readings"]:
        other = made["away"] if entry["team"] == made["home"] else made["home"]
        meeting = gameplan.MEETINGS[entry["number"]]
        ours, theirs = rows[entry["team"]][meeting.attack], rows[other][meeting.defence]
        assert entry["expected"] == pytest.approx(ours["exact"] + theirs["exact"] - ours["average"], abs=0.006)
    assert plan_ledger.to_save(made, MADE)["teams"][0]["instructions"]
