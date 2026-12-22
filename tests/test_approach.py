"""Tactics cards: complete, consistent between the two teams, and honest about what the data shows."""
import json
import re

import pytest

from footy import approach, gameplan, ratings
from test_gameplan import TEAMS, fixture, predictions, season

ALWAYS = ["Without the ball", "With the ball", "After half-time", "If ahead", "If behind"]
ORDER = [phase for phase, _ in approach.PHASES]


@pytest.fixture
def plans(monkeypatch):
    monkeypatch.setattr(gameplan, "load_rows", lambda code, _: ratings.team_rows(season()))
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    return gameplan.build(predictions(*every))["plans"]


def cards(plans):
    return [team["tactics"] for plan in plans for team in plan["teams"]]


def side(win=0.37, expected=1.4, against=1.4, xg_for="middling", xg_against="middling", name="Us", **others):
    """A team with the given levels. rank 10 of 20 is average."""
    ranks = {"strong": 2, "middling": 10, "weak": 19}
    levels = {"xg_for": xg_for, "xg_against": xg_against, **others}
    table = {key: {"value": 1.5, "exact": 1.5, "rank": ranks[word], "of": 20, "below": 20 - ranks[word], "average": 1.4} for key, word in levels.items()}
    team = {"name": name, "ratings": table, "competition": "La Liga", "history": "La Liga", "rows": [], "averages": {"xg": 1.4, "shots": 13}}
    return approach.Side(team, win, expected, against)


def test_every_card_is_complete(plans):
    for card in cards(plans):
        phases = [entry["phase"] for entry in card["instructions"]]
        assert phases == [phase for phase in ORDER if phase in phases] and set(ALWAYS) <= set(phases)
        assert len(phases) <= 6 and not {"Corners", "First half"} <= set(phases)
        assert card["approach"]["name"] in approach.APPROACHES
        for entry in card["instructions"]:
            assert entry["do"] and entry["because"].endswith(".") and entry["evidence"]
            assert (entry["kind"] == "measured") == bool(entry["measures"])
            assert all(ratings.can_drive(key) for key in entry["measures"])


def test_text_has_no_gaps(plans):
    assert not re.search(r"[{]\w*[}]|\bnan\b|NaN|None", json.dumps(cards(plans)))


def test_reasons_never_claim_a_style_of_play(plans):
    reasons = " ".join(entry[field] for card in cards(plans) for entry in card["instructions"] for field in ("because", "evidence"))
    assert not re.search(r"press|cross|wing|flank|long ball|counter|possession|deep", reasons)


def test_approaches_vary_and_fit_the_forecast(plans):
    names = [card["approach"]["name"] for card in cards(plans)]
    assert len(set(names)) >= 7 and max(map(names.count, names)) <= 0.35 * len(names)
    favourite, underdog = side(win=0.8, expected=2.6, against=0.6), side(win=0.1, expected=0.6, against=2.6, name="Them")
    assert approach.choose_approach(favourite, underdog) not in approach.WAITING
    assert approach.choose_approach(underdog, favourite) in approach.WAITING


def test_the_forecast_can_overrule_a_rank():
    assert side(xg_for="weak", expected=2.4).attack == "strong"
    assert side(xg_for="strong", expected=0.8).attack == "weak"
    assert side(xg_for="weak", expected=1.7).attack == "middling"
    assert "forecast" in side(xg_for="weak", expected=1.7).fact("xg_for")


def test_deep_defending_has_a_lower_line_than_pushing_up():
    dangerous = side(xg_for="strong", expected=2.0, name="Them")
    harmless = side(xg_for="weak", expected=0.8, name="Them")
    leaky, solid = side(xg_against="weak", against=2.0), side(xg_against="strong", against=0.8)
    deep, high = approach.without_the_ball(leaky, dangerous, True)[-1], approach.without_the_ball(solid, harmless, False)[-1]
    assert deep.line <= 20 and high.line >= 45 and deep.forward < high.forward
    everyone_back = approach.corners(side(corners_for="weak", corners_against="weak"),
                                     side(corners_for="strong", corners_against="strong", name="Them"), True)[-1]
    assert everyone_back.line <= 15 and everyone_back.forward == 0


def test_boards_are_in_range_and_fit_together(plans):
    for plan in plans:
        boards = [{entry["phase"]: entry["board"] for entry in team["tactics"]["instructions"]} for team in plan["teams"]]
        for board in (board for team in boards for board in team.values()):
            assert set(board) == {"line", "length", "width", "forward"} and all(isinstance(value, int) for value in board.values())
            assert 5 <= board["line"] <= 60 and 20 <= board["length"] <= 60 and board["line"] + board["length"] <= 95
            assert 0 <= board["width"] <= 100 and 0 <= board["forward"] <= 8
        for one, other in (boards, boards[::-1]):
            for ours, theirs in approach.SAME_MOMENT:
                if ours in one and theirs in other:
                    a, b = one[ours], other[theirs]
                    assert a["line"] + b["line"] <= approach.CLOSEST              # room between the back lines
                    assert a["line"] + a["length"] <= 102 - b["line"]             # forwards roughly onside
                    assert b["line"] + b["length"] <= 102 - a["line"]


def test_two_teams_never_get_the_same_sentence(plans):
    for plan in plans:
        first, second = ({entry["phase"]: entry["do"] for entry in team["tactics"]["instructions"]} for team in plan["teams"])
        assert not any(first[phase] == second.get(phase) for phase in first)


def test_part_of_a_small_group():
    assert [approach.some(*pair) for pair in ((1, 1), (2, 2), (3, 3), (2, 5))] == ["it", "both", "all 3", "2 of them"]
