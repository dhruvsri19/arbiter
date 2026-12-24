"""What a team can build on, its results against stronger sides, and the names of its players."""
import json
import random
import re

import pandas as pd
import pytest

from footy import assets, gameplan, ratings
from footy.approach import make_sides
from footy.build_on import own_points
from footy.gameplan_words import RULES
from footy.people import Eleven
from test_approach import made_up_eleven, made_up_team
from test_gameplan import TEAMS, fixture, predictions, results, season  # noqa: F401 (results is a fixture)


def sides(ranks=None, wins=None):
    """Two sides; ranks replaces ranks of the first one, all others are average."""
    chance = random.Random(3)
    teams = [made_up_team(name, chance) for name in ("Reds", "Blue")]
    for team in teams:
        for rating in team["ratings"].values():
            rating |= {"rank": 11, "below": 9}
    for key, rank in (ranks or {}).items():
        teams[0]["ratings"][key] |= {"rank": rank, "below": 20 - rank}
    match = {"expected_goals": {"home": 1.2, "away": 1.5}, "probs": {"home": 0.25, "draw": 0.25, "away": 0.5}}
    return make_sides(*teams, match), teams


def test_a_strength_comes_before_a_best_measure():
    both, _ = sides({"corners_for": 3, "shots_for": 9})
    assert both["home"].asset == ("corners_for", "strong")
    both, _ = sides({"shots_against": 9})
    assert both["home"].asset == ("shots_against", "middling")
    worst = {key: 18 for key in assets.DOING} | {"second_half_for": 15}
    assert sides(worst)[0]["home"].asset == ("second_half_for", "weak")


@pytest.mark.parametrize("ranks, basis, word", [
    ({"corners_for": 3}, "our strength", "strength|do well|6th|3rd"), ({"shots_against": 9}, "our best measure", "average"),
    ({key: 18 for key in assets.DOING} | {"second_half_for": 15}, "our best measure", "low")])
def test_the_first_point_is_called_what_it_is(ranks, basis, word):
    both, _ = sides(ranks)
    point = own_points(both["home"], both["away"], [])[0]
    assert point["basis"] == basis and re.search(word, point["text"] + point["evidence"]) and "Blue" in point["text"]


# ---------------------------------------------------------------- Results against stronger sides

def test_ranks_use_only_earlier_matches():
    rows = ratings.team_rows(season())
    ranks = assets.ranks_by_day(rows)
    for day in sorted({row["date"] for row in rows})[::4]:
        before = [row for row in rows if row["date"] < day]
        gaps = {}
        for row in before:
            gaps.setdefault(row["team"], []).append(row["xg_for"] - row["xg_against"])
        average = {team: sum(numbers) / len(numbers) for team, numbers in gaps.items() if len(numbers) >= 5}
        expected = {team: 1 + sum(other > value + 1e-12 for other in average.values()) for team, value in average.items()}
        assert {team: rank for team, (rank, _) in ranks[day].items()} == (expected if len(average) >= 10 else {})


def test_clearly_stronger_needs_a_third_of_the_league():
    ranks = {"A": (1, 12), "D": (4, 12), "E": (5, 12)}
    assert assets.clearly_stronger(ranks, "E", "A") and not assets.clearly_stronger(ranks, "D", "A")
    assert not assets.clearly_stronger(ranks, "A", "E") and not assets.clearly_stronger(ranks, "E", "Unrated")


def test_an_upset_is_told_with_its_score_and_called_weak_evidence():
    both, teams = sides()
    day = pd.Timestamp(2026, 11, 12)
    row = next(row for row in teams[0]["rows"] if row["date"] == day)
    row |= {"goals_for": 2, "goals_against": 0, "venue": "A", "opponent": "Greens", "corners_for": 40}
    teams[0]["ranks_by_day"] = {day: {"Reds": (18, 20), "Greens": (2, 20)}}
    both["home"]._upsets = None
    points = own_points(both["home"], both["away"], [])
    text = points[1]["text"]
    assert points[1]["basis"] == "our results" and points[1]["sample"] == 1
    assert "2-0 at Greens on 12 November" in text and "40 corners" in text and "weak evidence" in text
    assert not re.search("because|thanks to|due to", text)


def test_every_plan_names_both_teams():
    for table in RULES.values():
        for _, _, wordings in table.values():
            assert all(re.search(r"\{(possessive_)?them\}", wording) for wording in wordings)


def test_a_fact_is_not_told_as_a_strength_when_it_is_none(results):  # noqa: F811
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    for plan in gameplan.build(predictions(*every))["plans"]:
        for team in plan["teams"]:
            assert any(point["basis"] in ("our strength", "our best measure") for point in team["plan"])


# ---------------------------------------------------------------- Players

def test_jobs_follow_the_formation():
    chance = random.Random(1)
    jobs = {shape: {job: [(p["line"], p["slot"]) for p in players] for job, players in Eleven(made_up_eleven(shape, chance)).jobs.items()}
            for shape in ("4-2-3-1", "3-4-2-1", "5-4-1", "4-3-3", "4-4-2")}
    assert jobs["4-2-3-1"]["wide"] == [(2, 1), (2, 4)] and jobs["4-2-3-1"]["behind the striker"] == [(4, 2)]
    assert jobs["3-4-2-1"]["wide"] == [(3, 1), (3, 4)] and len(jobs["3-4-2-1"]["centre-backs"]) == 3
    assert jobs["5-4-1"]["wide"] == [(2, 1), (2, 5)] and jobs["5-4-1"]["wide men"] == [(3, 1), (3, 4)]
    assert jobs["4-3-3"]["strikers"] == [(4, 2)] and jobs["4-3-3"]["midfielders"] == [(3, 2)]
    assert len(jobs["4-4-2"]["strikers"]) == 2


def test_a_doubt_is_named_as_one_with_the_next_in_line():
    lineup = made_up_eleven("4-3-3", random.Random(1))
    for player in lineup["players"]:
        player |= {"starts": 5, "doubt": False}
    lineup["players"][2] |= {"doubt": True}
    lineup["players"][1] |= {"starts": 1}
    eleven = Eleven(lineup)
    assert eleven.of("centre-backs") == "Player22 (a doubt; Other is next in line) and Player23"
    assert eleven.wide == "full-backs Player21 (if he starts) and Player24"


def test_without_an_eleven_no_one_is_named_and_nothing_breaks(results):  # noqa: F811
    assert Eleven(None).wide == "the wide defenders" and Eleven("4-3-3").wide == "the full-backs"
    assert Eleven({"formation": "4-3-3", "players": made_up_eleven("4-4-2", random.Random(1))["players"]}).jobs == {}
    match = fixture()
    bare = gameplan.build(predictions(match))["plans"]
    shapes = {"E0_Team-A_Team-L": {"home": made_up_eleven("4-3-3", random.Random(1)), "away": None}}
    named = gameplan.build(predictions(match), shapes)["plans"]
    assert "Player" not in json.dumps(bare) and "Player" in json.dumps(named)
