"""What a team can build on, its results against stronger sides, and the names of its players."""
import json
import random
import re

import pandas as pd
import pytest

from footy import assets, gameplan, ratings
from footy.approach import make_sides
from footy.build_on import own_points, what_was_better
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
    point = next(point for point in own_points(both["home"], both["away"], []) if point["basis"] != "our results")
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
    assert "2-0 at Greens on 12 November" in text and "that day, against" in text and "weak evidence" in text
    assert not re.search("because|thanks to|due to", text)


def row(goals, **changes):
    return {"venue": "H", "opponent": "Greens", "date": pd.Timestamp(2026, 11, 12), "goals_for": goals[0], "goals_against": goals[1],
            "reds_for": 0, "reds_against": 0, **dict.fromkeys(assets.MATCH_NUMBERS), **changes}


def test_only_what_was_better_than_usual_is_told():
    usual = {"xg_for": (1.4, 0.5), "xg_against": (1.5, 0.5), "target_for": (5.0, 1.5), "corners_against": (5.7, 3.0)}
    worse = row((2, 1), xg_for=1.4, xg_against=1.5, target_for=2, corners_against=14)
    assert assets.stood_out([worse], usual) is None and what_was_better(assets.Upsets(1, [worse], usual, [])) == []
    outplayed = row((1, 1), xg_for=0.7, xg_against=1.6, target_for=2, corners_against=14)
    assert "outplayed that day, 1.6 xG to 0.7" in what_was_better(assets.Upsets(1, [outplayed], usual, []))[0]
    good = row((1, 0), xg_for=2.4, xg_against=1.5, target_for=5, corners_against=0)
    assert assets.stood_out([good], usual) == ("xg_for", 1, 1)
    same = row((1, 0), xg_for=1.44, xg_against=1.5, target_for=5, corners_against=6)
    assert assets.stood_out([same] * 3, {"xg_for": (1.4, 0.01)}) is None  # 1.4 against 1.4 on the page


def test_without_a_strength_the_plan_starts_with_how_the_wins_came():
    both, _ = sides({"shots_against": 9})
    us, them = both["home"], both["away"]
    wins = [row((1, 0), xg_for=2.0, half_for=0, half_against=0)] * 4
    us._upsets = assets.Upsets(4, [], {"xg_for": (1.0, 0.5)}, wins)
    points = own_points(us, them, [])
    assert [point["basis"] for point in points] == ["our results", "our best measure"]
    assert "more xG than" in points[0]["text"] and "weak evidence" in points[0]["text"]
    assert "lost all 4 matches" in points[1]["text"]


def test_the_time_of_goals_steers_nothing():
    """Every goal after half-time, but average ratings: neither the approach nor the plan may follow from it."""
    plans = []
    for early in (0, 1):
        both, teams = sides({"shots_against": 9})
        for played in teams[0]["rows"]:
            played |= {"goals_for": 1, "half_for": early, "goals_against": 1, "half_against": 0}
        match = {"expected_goals": {"home": 1.2, "away": 1.5}, "probs": {"home": 0.25, "draw": 0.25, "away": 0.5}}
        us, them = make_sides(*teams, match).values()
        plans.append((us.approach, [point["text"] for point in own_points(us, them, [])]))
    assert plans[0] == plans[1] and plans[0][0] != "Stay in it, then go late"


def test_no_text_compares_part_goals():
    for key in ("second_half_for", "first_half_for"):
        both, _ = sides({key: 3})
        assert " nearer " not in own_points(both["home"], both["away"], [])[0]["text"]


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
