import json

import pandas as pd
import pytest

from footy import collect, schedule


def match(status="FINISHED", home="Arsenal FC", away="Manchester City FC", when="2026-12-20T16:30:00Z", **score):
    return {"utcDate": when, "status": status, "homeTeam": {"name": home}, "awayTeam": {"name": away},
            "score": {"fullTime": {"home": None, "away": None}, "halfTime": {"home": None, "away": None}, **score}}


GOALS = {"fullTime": {"home": 2, "away": 1}, "halfTime": {"home": 0, "away": 1}}


def test_a_finished_match():
    assert schedule.read_match("E0", match(**GOALS)) == {
        "league": "E0", "date": "2026-12-20", "kickoff": "2026-12-20T16:30:00Z", "status": "played",
        "home": "Arsenal", "away": "Man City", "score": [2, 1], "half": [0, 1]}


def test_extra_time_and_penalties_do_not_count():
    found = schedule.read_match("CL", match(**{**GOALS, "fullTime": {"home": 6, "away": 5}}, regularTime={"home": 2, "away": 2}))
    assert found["score"] == [2, 2]


@pytest.mark.parametrize("status, words, kickoff", [
    ("TIMED", "to come", True), ("SCHEDULED", "to come", False), ("POSTPONED", "moved", False), ("IN_PLAY", "under way", True)])
def test_a_match_without_a_result_shows_no_score(status, words, kickoff):
    found = schedule.read_match("E0", match(status, **GOALS))
    assert (found["status"], found["score"], found["half"], bool(found["kickoff"])) == (words, None, None, kickoff)


def test_undrawn_ties_and_missing_scores_are_left_out(capsys):
    assert schedule.read_match("CL", match("TIMED", home=None)) is None
    assert schedule.read_match("E0", match()) is None and "no score" in capsys.readouterr().err


def test_a_failing_league_leaves_the_others(tmp_path, monkeypatch, capsys):
    def fetch(code, key, what):
        if code == "PD":
            raise OSError("down")
        return {"matches": [match(**GOALS), match("TIMED", when="2027-01-02T15:00:00Z")]}
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "secret-key")
    monkeypatch.setattr(schedule, "fetch", fetch)
    monkeypatch.setattr(collect, "CACHE", tmp_path)
    monkeypatch.setattr(schedule.cups, "season", lambda cache, now: [{"league": "LC", "date": "2026-12-15", "kickoff": None, "home": "A"}])
    out = tmp_path / "schedule.json"
    assert schedule.main(["--out", str(out)]) == 0
    found = json.loads(out.read_text())["matches"]
    assert {entry["league"] for entry in found} == {"E0", "CL", "LC"}
    assert [entry["date"] for entry in found] == sorted(entry["date"] for entry in found)
    assert "no SP1 matches" in capsys.readouterr().err


def test_a_far_round_at_one_moment_has_no_kickoff_times_yet():
    def round_of(number, *times):
        return [{**match("TIMED", when=time), "stage": "REGULAR_SEASON", "matchday": number} for time in times]
    near, far, fixed = ["2027-01-27T20:00:00Z"] * 2, ["2027-03-03T20:00:00Z"] * 2, ["2027-02-27T12:30:00Z", "2027-02-27T15:00:00Z"]
    found = schedule.without_guesses([*round_of(1, *near), *round_of(2, *far), *round_of(3, *fixed)], pd.Timestamp("2026-12-28"))
    assert [entry["status"] for entry in found] == ["TIMED", "TIMED", "SCHEDULED", "SCHEDULED", "TIMED", "TIMED"]
    one_moved = schedule.without_guesses(round_of(2, *far, *far, "2027-03-02T19:30:00Z"), pd.Timestamp("2026-12-28"))
    assert [entry["status"] for entry in one_moved] == ["SCHEDULED"] * 4 + ["TIMED"]
