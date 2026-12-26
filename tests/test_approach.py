"""Tactics cards: complete, consistent between the two teams, and honest about what the data shows."""
import json
import random
import re
from collections import Counter

import pytest

from footy import approach, gameplan, ratings
from footy.reasons import both
from consistency import against_the_forecast, bad_grammar, balance, contradictions, false_doubts, misfits, named_wrongly, out_of_reach, repetition, wrong_targets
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


def test_new_checks_find_false_hope_and_wrong_targets(plans):
    plan = json.loads(json.dumps(plans[0]))
    team = plan["teams"][0]
    team["plan"][0] |= {"basis": "our results", "text": "In all 4 they created more xG than usual (1.4), so that number is within reach here."}
    assert "no reason for hope" in str(false_doubts(plan, {"home": 1.1, "away": 1.2})) and "hope" not in str(false_doubts(plan, {"home": 1.5, "away": 1.2}))
    leeds = "In all 7 matches they allowed less xG than their average of 1.1. Aston Villa create {} xG a match, mid-table, so that number is within reach here."
    team["plan"][0]["text"] = leeds.format(1.6)
    assert "no reason for hope" in str(out_of_reach(plan))
    team["plan"][0]["text"] = leeds.format(1.0)
    assert not out_of_reach(plan)
    team["plan"][0]["text"] = leeds.format(1.0).replace("that number is within reach here", "that will be harder here")
    assert "no reason to expect less" in str(out_of_reach(plan))
    team["plan"][0] |= {"text": "Blue are the sort of side to use that against.", "evidence": "Us (9th of 20); Blue (7th of 20)"}
    assert "no good target" in str(wrong_targets(plan))
    team["plan"][0]["evidence"] = "Us (9th of 20); Blue (15th of 20)"
    assert "Blue (15th" not in str(wrong_targets(plan)) and not wrong_targets(plan)


def test_two_teams_never_get_the_same_sentence(plans):
    for plan in plans:
        first, second = ({entry["phase"]: entry["do"] for entry in team["tactics"]["instructions"]} for team in plan["teams"])
        assert not any(first[phase] == second.get(phase) for phase in first)


def test_part_of_a_small_group():
    assert [approach.some(*pair) for pair in ((1, 1), (2, 2), (3, 3), (2, 5))] == ["it", "both", "all 3", "2 of them"]


def made_up_team(name, chance):
    """A team with random ranks and ten random matches."""
    ratings_ = {}
    for key in ("xg_for", "xg_against", "shots_for", "shots_against", "target_for", "target_against", "corners_for", "corners_against",
                "first_half_for", "second_half_for", "second_half_against", "goals_for", "goals_against", "shot_share"):
        rank = chance.choice((1, 2, 5, 10, 11, 16, 19, 20))
        ratings_[key] = {"value": 1.5, "exact": 1.5, "rank": rank, "of": 20, "below": 20 - rank, "average": 1.4}
    rows = []
    for day in range(1, 13):
        row = {"date": gameplan.pd.Timestamp(2026, 11, day), "team": name, "opponent": f"Side {day}", "venue": chance.choice("HA")}
        for side in ("for", "against"):
            half = chance.choice((0, 0, 1, 2))
            row |= {f"half_{side}": half, f"goals_{side}": half + chance.choice((0, 0, 1, 2)), f"xg_{side}": round(chance.uniform(0.2, 3.5), 2),
                    f"shots_{side}": chance.randint(4, 25), f"target_{side}": chance.randint(0, 9), f"corners_{side}": chance.randint(0, 12),
                    f"fouls_{side}": 12, f"reds_{side}": chance.choice((0, 0, 0, 0, 1))}
        rows.append(row)
    averages = {"xg": 1.5, "shots": 13.5, "target": 4.5, "corners": 5.0, "fouls": 12.0, "goals": 1.4, "half": 0.6, "reds": 0.1}
    return {"name": name, "competition": "La Liga", "history": "La Liga", "rows": rows, "rated": 12, "ratings": ratings_,
            "league_rows": rows, "averages": averages, "spreads": {key: 1.0 for key in averages}}


def made_up_eleven(formation, chance, surname="Player"):
    """A lineup entry with a doubt and a man who rarely starts."""
    rows = [1, *map(int, formation.split("-"))]
    players = [{"name": f"{chance.choice('ABC')}. {surname}{line}{slot}", "position": "GD"[line > 1] if line < 3 else "F" if line == len(rows) else "M",
                "line": line, "slot": slot, "starts": chance.choice((1, 4, 5)), "of": 5}
               for line, count in enumerate(rows, 1) for slot in range(1, count + 1)]
    chance.choice(players)["doubt"] = True
    return {"formation": formation, "players": players, "contests": [{"position": "D", "pick": players[2]["name"], "other": "Z. Other"}]}


def test_no_plan_contradicts_itself():
    """Ranks and forecasts at random, extremes included, with every kind of formation."""
    chance, used = random.Random(7), Counter()
    for _ in range(600):
        goals = {"home": chance.uniform(0.3, 3.8), "away": chance.uniform(0.3, 3.8)}
        lean = max(0.03, min(0.75, 0.37 + 0.22 * (goals["home"] - goals["away"])))
        match = {"date": "2026-12-26", "home": "Reds", "away": "Blue", "expected_goals": goals, "likely_score": {"home": 1, "away": 1},
                 "probs": {"home": lean, "draw": 0.22, "away": 0.78 - lean}}
        shapes = {side: chance.choice(("4-3-3", "4-2-3-1", "3-5-2", "5-3-2", "3-4-3", "4-4-2", "3-4-2-1", "4-1-4-1", "5-4-1"))
                  for side in ("home", "away")}
        elevens = {side: made_up_eleven(shape, chance, {"home": "Player", "away": "Rival"}[side]) for side, shape in shapes.items()}
        plan, reason = gameplan.make_gameplan("SP1", match, made_up_team("Reds", chance), made_up_team("Blue", chance), used, elevens)
        assert plan, reason
        assert not contradictions(plan) and not against_the_forecast(plan) and len(plan["headline"]) <= 110
        assert not [problem for team in plan["teams"] for problem in misfits(team, shapes[team["side"]])]
        assert not balance(plan) and not false_doubts(plan, goals) and not wrong_targets(plan) and not out_of_reach(plan)
        assert not [problem for team in plan["teams"] for problem in named_wrongly(team, elevens[team["side"]])]
        assert any("Player" in entry["do"] for team in plan["teams"] for entry in team["tactics"]["instructions"])


def test_the_forecast_only_doubts_what_it_speaks_against():
    shots = side(expected=1.5, against=1.0, target_for="strong", target_against="strong")  # better at shots than at chances
    assert not shots.agrees("target_for") and not shots.doubted("target_for") and not shots.doubted("target_against")
    low = side(expected=1.1, against=1.6, target_for="strong", target_against="strong", corners_for="strong")
    assert low.doubted("target_for") and low.doubted("target_against") and not low.doubted("corners_for")
    average = side(expected=0.9, against=1.8, target_for="middling", target_against="middling")
    assert average.doubted("target_for") and average.doubted("target_against") and not side(expected=0.9, xg_for="weak").doubted("xg_for")
    kind = side(expected=2.4, target_for="middling")
    kind.leads, them = ["target_for"], side(name="Them", target_against="middling")
    assert "but the forecast" not in " ".join(both(kind, "target_for", them, "target_against"))
    better = side(expected=1.7, xg_for="weak")
    better.leads = ["xg_for"]
    assert all("Us create 1.5 xG" in way and "and the forecast gives Us 1.7 goals" in way for way in both(better, "xg_for", them, "xg_against"))


def test_the_checks_do_find_contradictions(plans):
    plan = json.loads(json.dumps(plans[0]))
    first, second = plan["teams"]
    first["tactics"]["approach"]["text"] = f"{second['name']} are not expected to score many. One goal could be worth a lot, so one goal could be worth a lot."
    second["tactics"]["approach"]["text"] = (f"The forecast expects 1.4 goals from {second['name']}, so a way back is likely enough. "
                                             "One goal is unlikely to be the end of it.")
    first["tactics"]["approach"]["name"], first["plan"][0]["title"] = "Protect the box first", "Take a few more risks"
    assert len(contradictions(plan)) == 3
    second["tactics"]["instructions"][1]["because"] = "They shoot a lot, but the forecast gives them only 1.5 goals."
    assert "no reason to doubt" in str(false_doubts(plan, {"home": 1.5, "away": 1.5})) and "no reason" not in str(false_doubts(plan, {"home": 1.5, "away": 1.1}))
    first["tactics"]["instructions"][0]["do"] = f"Leave only two or three back and crowd {second['name']} high up the pitch."
    first["tactics"]["instructions"][-1]["do"] = f"Keep two midfielders back, because {second['name']} can still score."
    second["tactics"]["approach"]["text"], first["plan"][0]["title"] = "", ""
    found = str(contradictions(plan))
    assert "can still score" in found and "Leave only two or three back" in found
    first["tactics"]["instructions"][0]["do"] = "Two banks of four."
    first["tactics"]["instructions"][1]["because"] = "Nothing about anyone."
    first["plan"][0] |= {"basis": "our strength", "evidence": "X take 9.0 shots per match (15th of 20, average 12.0)"}
    found = str(balance(plan))
    assert "only one team" in found and "but the rank is 15 of 20" in found
    eleven = made_up_eleven("4-4-2", random.Random(1))
    eleven["players"] = [{**player, "doubt": player["line"] == 5, "starts": 5} for player in eleven["players"]]
    first["tactics"]["instructions"][0]["do"] = "Two banks of four, with striker Player21 up front."
    assert bad_grammar("Then central midfielder Player31 (a doubt) wait outside.", ["Player31"])
    assert not bad_grammar("Then have central midfielder Player31 wait outside.", ["Player31"])
    assert "is no striker" in str(named_wrongly(first, eleven))
    first["tactics"]["instructions"][-2] |= {"phase": "If ahead", "do": "Put fresh legs on.", "board": {"line": 28}}
    assert "the board stands at 28" in str(balance(plan))
    assert repetition([plan] * 6, {}) and not repetition([plan], {})
    assert "banks of four" in str(misfits(first, "5-3-2")) and "banks of four" not in str(misfits(first, "4-4-2"))


def test_no_shape_is_named_without_a_formation(plans):
    words = json.dumps([entry["do"] for card in cards(plans) for entry in card["instructions"]])
    assert not re.search("banks of four|full-back|wing-back|Five across", words)


def test_percentages_match_the_website():
    """The same cases as in format.test.mjs: whole numbers that add up to 100."""
    assert ratings.whole_percents([0.4241, 0.2133, 0.3626]) == [43, 21, 36]
    assert ratings.whole_percents([1, 1, 1]) == [34, 33, 33]
    assert sum(ratings.whole_percents([0.3072, 0.2577, 0.4351])) == 100


def test_headlines_state_a_fact_and_never_repeat_one(plans):
    headlines = [plan["headline"] for plan in plans if plan["home"] < plan["away"]]  # each pair of teams once
    assert len(set(headlines)) == len(headlines)
    assert all(re.search(r"\d|nobody|only (one|two)|no win|none|twice", text, re.I) for text in headlines)


def test_a_weak_defence_is_not_called_a_small_gain(plans):
    for plan in plans:
        for team in plan["teams"]:
            for point in team["plan"]:
                if point["title"] == "Look for small gains":
                    rank, of = map(int, re.search(r"; .*?\((\d+)\w\w of (\d+)", point["evidence"]).groups())
                    assert of / 3 < rank <= 2 * of / 3
