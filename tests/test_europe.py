import math

import numpy as np
import pandas as pd
import pytest

from footy import build, europe
from footy.model import adjust_for_form, at_neutral_ground, form_history, outcome_probabilities, score_grid


def api_match(stage="LEAGUE_STAGE", status="FINISHED", score=None, home="Arsenal FC", away="Viking FK"):
    return {"homeTeam": {"name": home}, "awayTeam": {"name": away}, "status": status, "stage": stage,
            "utcDate": "2026-09-08T19:00:00Z", "season": {"startDate": "2026-09-08"},
            "score": score or {"fullTime": {"home": 2, "away": 0}}}


def test_shoot_out_goals_are_not_counted():
    penalties = {"fullTime": {"home": 5, "away": 2}, "regularTime": {"home": 1, "away": 0}}
    frame = europe.parse_champions_league([api_match(score=penalties)])
    assert tuple(frame.loc[0, ["home_goals", "away_goals"]]) == (1, 0)


def test_names_times_and_knockout_label():
    frame = europe.parse_champions_league([
        api_match(status="TIMED"), api_match(stage="LAST_16"), api_match(home=None)])
    assert len(frame) == 2  # a tie that is not drawn yet is left out
    assert (frame.loc[0, "home"], frame.loc[0, "away"], frame.loc[0, "time"]) == ("Arsenal", "Viking", "21:00")
    assert np.isnan(frame.loc[0, "home_goals"])
    assert list(frame["season"]) == ["2627", "2627-KO"]


def two_leagues():
    """Two identical leagues; the teams of S beat those of W in Europe."""
    rows = []
    for day in range(40):
        for league in "SW":
            for home, away in ((1, 2), (2, 1), (3, 4), (4, 3)):
                rows.append((day, f"{league}{home}", f"{league}{away}", 1, 1, league))
    for day in range(40, 60):
        rows.append((day, f"S{day % 4 + 1}", f"W{day % 4 + 1}", 3, 0, europe.CL))
        rows.append((day, f"W{day % 4 + 1}", f"S{day % 4 + 1}", 0, 2, europe.CL))
    frame = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals", "competition"])
    frame["neutral"] = False
    frame["date"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(frame["date"], unit="D")
    return frame, {f"{league}{n}": league for league in "SW" for n in range(1, 5)}


def test_european_matches_reveal_the_stronger_league():
    matches, league_of = two_leagues()
    model, strength = europe.fit(matches, league_of, pd.Timestamp("2026-04-01"))
    assert strength["S"] > strength["W"] + 0.2
    home, _, away = outcome_probabilities(score_grid(model, "S1", "W2"))
    assert home > 0.6 > away


def test_later_results_are_never_used():
    matches, league_of = two_leagues()
    _, strength = europe.fit(matches, league_of, pd.Timestamp("2026-02-10"))  # before any European match
    assert abs(strength["S"] - strength["W"]) < 1e-3


def fake_prepare(key, today):
    matches, league_of = two_leagues()
    matches = matches[matches["competition"] == europe.CL].assign(season="2627")
    matches["result"] = [europe.result_of(m) for m in matches.itertuples()]
    model, _ = europe.fit(matches, league_of, today)
    pairs = [("S1", "W1", "2627"), ("S1", "W1", "2627-KO"), ("S2", "W3", "2627")]  # the first is already played
    fixtures = pd.DataFrame(pairs, columns=["home", "away", "season"]).assign(
        date=today + pd.Timedelta(days=2), time="21:00")
    return matches, fixtures, {
        "name": "Champions League", "model": model, "form_matches": matches, "backtest": {},
        "extras": lambda fixture: {"no_domestic_results": ["W3"]} if fixture.away == "W3" else {}}


def test_knockout_rematch_is_predicted_and_recorded(monkeypatch):
    monkeypatch.setattr(build, "find_key", lambda name: "test")
    monkeypatch.setattr(europe, "prepare", fake_prepare)
    league, rows = build.build_champions_league(pd.Timestamp("2026-04-01"), 14, record=True)
    assert [(f["home"], f["away"]) for f in league["fixtures"]] == [("S1", "W1"), ("S2", "W3")]
    assert league["fixtures"][1]["no_domestic_results"] == ["W3"]
    model = fake_prepare(None, pd.Timestamp("2026-04-01"))[2]["model"]
    matches = fake_prepare(None, pd.Timestamp("2026-04-01"))[0]
    averages, _ = adjust_for_form(model, form_history(matches), "S1", "W1", pd.Timestamp("2026-04-01"))
    expected = outcome_probabilities(score_grid(model, "S1", "W1", averages))
    assert np.allclose(list(league["fixtures"][0]["probs"].values()), expected, atol=1e-4)
    assert league["fixtures"][0]["form_effect"].keys() == {"home", "away", "without"}
    assert [(r["league"], r["season"]) for r in rows] == [("CL", "2627-KO"), ("CL", "2627")]


def test_a_failing_source_leaves_the_leagues_alone(monkeypatch, capsys):
    def fail(key, today):
        raise OSError("offline")

    monkeypatch.setattr(build, "find_key", lambda name: "test")
    monkeypatch.setattr(europe, "prepare", fail)
    assert build.build_champions_league(pd.Timestamp("2026-04-01"), 14) is None
    assert "no Champions League predictions" in capsys.readouterr().err


def test_slope_matches_small_steps():
    rng = np.random.default_rng(0)
    table, goals, weights = rng.normal(size=(30, 4)), rng.poisson(1.4, 30), rng.random(30)
    params, centre, ridge = rng.normal(size=4) / 5, rng.normal(size=4), np.array([8, 2, 5, 1.0])
    rest = (table, goals, weights, centre, ridge)
    steps = [(europe.loss(params + s, *rest)[0] - europe.loss(params - s, *rest)[0]) / 2e-5 for s in 1e-5 * np.eye(4)]
    assert np.allclose(europe.loss(params, *rest)[1], steps, rtol=1e-5)


def test_each_strength_has_the_right_sign():
    # A only plays at home and leaks goals; B only plays away and scores few.
    rows = [(f"2026-01-{d:02d}", "A", "C", 1, 4) for d in range(1, 29)] + \
           [(f"2026-01-{d:02d}", "D", "B", 3, 0) for d in range(1, 29)]
    frame = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals"])
    frame = frame.assign(date=pd.to_datetime(frame["date"]), competition="S", neutral=False)
    model, _ = europe.fit(frame, dict.fromkeys("ABCD", "S"), pd.Timestamp("2026-02-01"))
    assert model.defence["A"] < 0 < model.defence["D"]
    assert model.attack["B"] < 0 < model.attack["C"]
    assert model.defence["B"] < model.defence["C"]  # B concedes three away from home, C one


def test_home_advantage_belongs_to_the_home_team():
    matches, league_of = two_leagues()
    european = matches["competition"] == europe.CL
    matches.loc[european, ["home_goals", "away_goals"]] = [3, 0]
    model, _ = europe.fit(matches, league_of, pd.Timestamp("2026-04-01"))
    assert model.home_advantage > 0.4


def test_a_neutral_final_does_not_depend_on_who_is_listed_first():
    matches, league_of = two_leagues()
    model, _ = europe.fit(matches, league_of, pd.Timestamp("2026-04-01"))
    neutral = at_neutral_ground(model)
    one, other = (outcome_probabilities(score_grid(neutral, *pair)) for pair in (("S1", "W1"), ("W1", "S1")))
    assert np.allclose(one, other[::-1])
    assert europe.parse_champions_league([api_match(stage="FINAL")]).loc[0, "neutral"]


def test_backtest_ignores_results_of_the_same_day_and_later():
    matches, league_of = two_leagues()
    matches["season"] = np.where(matches["date"] < "2026-02-25", "2324", "2425")
    _, model, baseline = europe.walk_forward(matches, league_of)
    first = (matches["date"] == "2026-02-25") & (matches["competition"] == europe.CL)
    assert first.sum() == 2
    changed = matches.copy()
    changed.loc[changed["date"] >= "2026-02-25", ["home_goals", "away_goals"]] = [0, 9]
    _, model2, baseline2 = europe.walk_forward(changed, league_of)
    assert np.array_equal(model[:2], model2[:2]) and np.array_equal(baseline[:2], baseline2[:2])
    assert not np.allclose(model[2:], model2[2:])


def test_neutral_matches_are_neutral_in_the_fit_the_backtest_and_the_website():
    matches, league_of = two_leagues()
    matches["season"] = np.where(matches["date"] < "2026-02-25", "2324", "2425")
    european = matches["competition"] == europe.CL
    matches.loc[european, ["home_goals", "away_goals"]] = [3, 0]
    neutral = matches.assign(neutral=european)
    when = pd.Timestamp("2026-04-01")
    model, _ = europe.fit(matches, league_of, when)
    assert europe.fit(neutral, league_of, when)[0].home_advantage < model.home_advantage - 0.1

    last = matches["date"] == matches["date"].max()
    _, usual, _ = europe.walk_forward(matches, league_of)
    _, final, _ = europe.walk_forward(matches.assign(neutral=last & european), league_of)
    assert (final[-2:, 0] < usual[-2:, 0]).all()

    pair = pd.DataFrame({"date": when, "time": None, "home": ["S1", "W1"], "away": ["W1", "S1"], "neutral": True})
    one, other = (build.predict_fixture(model, f, {}, pd.Timestamp("2026-04-01"))["probs"] for f in pair.itertuples())
    assert abs(one["home"] - other["away"]) < 1e-3


def test_a_finished_match_without_a_score_is_left_out(capsys):
    missing = api_match(score={"fullTime": {"home": None, "away": None}}, home="FC Barcelona")
    frame = europe.parse_champions_league([api_match(), missing])
    assert list(frame["home"]) == ["Arsenal"]
    assert "FC Barcelona" in capsys.readouterr().err


def test_form_uses_domestic_competition_level_and_neutral_ground():
    rows = []
    # Domestic league D is high-scoring (4-2); domestic league W and CL are low-scoring (1-0).
    for day in range(25):
        for h, a in ((1, 2), (2, 1), (3, 4), (4, 3)):
            rows.append((day, f"D{h}", f"D{a}", 4, 2, "D", False))
            rows.append((day, f"W{h}", f"W{a}", 1, 0, "W", False))
    for day in range(25, 40):
        rows.append((day, f"D{day % 4 + 1}", f"W{day % 4 + 1}", 1, 0, europe.CL, False))
        rows.append((day, f"W{day % 4 + 1}", f"D{day % 4 + 1}", 1, 0, europe.CL, False))
    frame = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals", "competition", "neutral"])
    frame["date"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(frame["date"], unit="D")
    league_of = {f"{league}{n}": league for league in "DW" for n in range(1, 5)}

    when = pd.Timestamp("2026-03-01")
    model, _ = europe.fit(frame, league_of, when)
    d_base, d_adv = model.competitions["D"]
    assert d_base > model.base + 0.5  # domestic D scores much more than CL

    recent = pd.DataFrame([
        (pd.Timestamp("2026-02-20"), "D1", "D2", 4, 2, "D", False),
        (pd.Timestamp("2026-02-25"), "D1", "W1", 1, 1, europe.CL, True),
    ], columns=["date", "home", "away", "home_goals", "away_goals", "competition", "neutral"])

    _, effect = adjust_for_form(model, form_history(recent), "D1", "W2", when)
    cl_base, cl_adv = model.competitions[europe.CL]
    exp_d1_for = (
        math.exp(d_base + d_adv + model.attack["D1"] - model.defence["D2"])
        + math.exp(cl_base + cl_adv / 2 + model.attack["D1"] - model.defence["W1"])
    )
    exp_d1_against = (
        math.exp(d_base + model.attack["D2"] - model.defence["D1"])
        + math.exp(cl_base + cl_adv / 2 + model.attack["W1"] - model.defence["D1"])
    )
    assert effect["home"]["matches"] == 2
    assert effect["home"]["expected_for"] == pytest.approx(exp_d1_for)
    assert effect["home"]["expected_against"] == pytest.approx(exp_d1_against)
    # Using CL's level for the domestic match would underestimate D1's expected goals badly.
    wrong_for = (
        math.exp(cl_base + cl_adv + model.attack["D1"] - model.defence["D2"])
        + math.exp(cl_base + cl_adv / 2 + model.attack["D1"] - model.defence["W1"])
    )
    assert effect["home"]["expected_for"] > wrong_for + 1.0
