import math

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import check_grad

from footy.model import (FORM_MATCHES, FORM_PRIOR, FORM_WEIGHT, SHOT_FORM_ATTACK, SHOT_FORM_DEFENCE,
                         SHOT_FORM_MATCHES, SHOT_FORM_PRIOR, Model, adjust_for_form, adjust_for_shots,
                         at_neutral_ground, decay_weights, expected_goals, fit_model, form_history,
                         goal_averages, goals_to_learn_from, likeliest_score, negative_log_posterior,
                         outcome_probabilities, score_grid, tau, top_scores)


def make_matches(rows, season="2425"):
    """rows of (date, home, away, home_goals, away_goals)"""
    df = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals"])
    df["date"] = pd.to_datetime(df["date"])
    df["season"] = season
    return df


def test_tau_matches_hand_calculation():
    # lam = 1.5, mu = 1.2, rho = -0.1
    expected = {(0, 0): 1.18, (0, 1): 0.85, (1, 0): 0.88, (1, 1): 1.1, (2, 0): 1, (0, 2): 1, (3, 3): 1}
    for (x, y), value in expected.items():
        assert tau(x, y, 1.5, 1.2, -0.1) == pytest.approx(value)


def test_weight_halves_every_half_life_and_stays_positive():
    dates = pd.Series(pd.to_datetime(["2025-01-01", "2024-01-02", "2023-01-02", "1950-01-01"]))
    weights = decay_weights(dates, pd.Timestamp("2025-01-01"), 365)
    assert weights[:3] == pytest.approx([1, 0.5, 0.25], rel=1e-9)
    assert weights[3] > 0


@pytest.mark.parametrize("learn", [lambda rng, size: (), lambda rng, size: rng.uniform(0, 3, (2, size))])
@pytest.mark.parametrize("rho", [-0.12, 0.08, 0.9])  # 0.9 makes tau negative for some rows
def test_gradient_matches_finite_differences(rho, learn):
    rng = np.random.default_rng(1)
    n, size = 5, 80
    home = rng.integers(0, n, size)
    away = (home + rng.integers(1, n, size)) % n
    x, y = rng.integers(0, 3, size).astype(float), rng.integers(0, 3, size).astype(float)
    args = (home, away, x, y, rng.uniform(0.2, 1, size), rng.normal(0, 0.2, n), 3.0, *learn(rng, size))
    params = np.concatenate([rng.normal(0, 0.2, 2 * n), [0.15, 0.25, rho]])
    gradient = negative_log_posterior(params, *args)[1]
    error = check_grad(lambda p: negative_log_posterior(p, *args)[0],
                       lambda p: negative_log_posterior(p, *args)[1], params)
    assert error / np.linalg.norm(gradient) < 1e-4


def test_recovers_known_strengths_from_simulated_matches():
    rng = np.random.default_rng(7)
    teams = [f"T{i}" for i in range(12)]
    attack, defence = rng.normal(0, 0.3, 12), rng.normal(0, 0.25, 12)
    attack, defence = attack - attack.mean(), defence - defence.mean()
    truth = Model(dict(zip(teams, attack)), dict(zip(teams, defence)), 0.15, 0.25, -0.1)
    rows = []
    for home in teams:
        for away in teams:
            if home != away:
                grid = score_grid(truth, home, away)
                for cell in rng.choice(grid.size, size=60, p=grid.ravel()):
                    rows.append(("2024-09-01", home, away, *divmod(cell, len(grid))))
    model = fit_model(make_matches(rows), pd.Timestamp("2024-09-02"), "2425")
    assert [model.attack[t] for t in teams] == pytest.approx(attack, abs=0.08)
    assert [model.defence[t] for t in teams] == pytest.approx(defence, abs=0.08)
    assert model.base == pytest.approx(0.15, abs=0.05)
    assert model.home_advantage == pytest.approx(0.25, abs=0.05)
    assert model.rho == pytest.approx(-0.1, abs=0.04)


def test_grid_is_a_distribution_and_agrees_with_its_summaries():
    model = Model({"A": 0.3, "B": -0.1}, {"A": 0.2, "B": -0.2}, 0.1, 0.25, -0.08)
    grid = score_grid(model, "A", "B")
    assert grid.min() >= 0 and grid.sum() == pytest.approx(1)
    home, draw, away = outcome_probabilities(grid)
    assert home + draw + away == pytest.approx(1)
    assert home > away
    # tau moves probability between low scores without changing the averages.
    assert expected_goals(grid) == pytest.approx(goal_averages(model, "A", "B"), abs=1e-6)
    x, y, prob = likeliest_score(grid)
    assert x > y and prob == grid[x, y] == np.tril(grid, -1).max()
    top = top_scores(grid)
    assert len(top) == 3 and top[0][2] == grid.max()


def test_likeliest_score_follows_likeliest_result_when_1_1_is_single_likeliest():
    grid = np.array([
        [0.05, 0.10, 0.05],
        [0.18, 0.20, 0.05],
        [0.17, 0.15, 0.05],
    ])
    assert grid.sum() == pytest.approx(1)
    home, draw, away = outcome_probabilities(grid)
    assert (home, draw, away) == pytest.approx((0.50, 0.30, 0.20))
    assert np.unravel_index(np.argmax(grid), grid.shape) == (1, 1)
    assert likeliest_score(grid) == (1, 0, 0.18)
    assert top_scores(grid) == [(1, 1, 0.20), (1, 0, 0.18), (2, 0, 0.17)]


def test_likeliest_score_and_top_scores_over_random_strengths():
    rng = np.random.default_rng(42)
    for _ in range(200):
        model = Model(
            attack={"A": float(rng.normal(0, 0.6)), "B": float(rng.normal(0, 0.6))},
            defence={"A": float(rng.normal(0, 0.6)), "B": float(rng.normal(0, 0.6))},
            base=float(rng.uniform(-0.3, 0.5)),
            home_advantage=float(rng.uniform(-0.3, 0.5)),
            rho=float(rng.uniform(-0.15, 0.1)),
        )
        grid = score_grid(model, "A", "B")
        probs = outcome_probabilities(grid)
        expected_outcome = int(np.argmax(probs))

        x, y, prob = likeliest_score(grid)
        implied_outcome = 0 if x > y else 1 if x == y else 2
        assert implied_outcome == expected_outcome
        assert prob == float(grid[x, y])

        region = (np.tril(grid, -1) if expected_outcome == 0
                  else np.diag(np.diag(grid)) if expected_outcome == 1
                  else np.triu(grid, 1))
        assert prob == region.max()

        top = top_scores(grid)
        assert len(top) == 3
        assert len({(sx, sy) for sx, sy, _ in top}) == 3
        assert [sp for _, _, sp in top] == sorted((sp for _, _, sp in top), reverse=True)
        for sx, sy, sp in top:
            assert sp == float(grid[sx, sy])
        assert top[0][2] == grid.max()


def test_top_scores_order_contents_and_ties():
    grid = np.array([
        [0.15, 0.25, 0.05],
        [0.25, 0.10, 0.05],
        [0.05, 0.05, 0.05],
    ])
    assert top_scores(grid) == [(0, 1, 0.25), (1, 0, 0.25), (0, 0, 0.15)]


def test_likeliest_score_breaks_result_ties_by_home_draw_away():
    home_draw = np.array([[0.10, 0.10, 0.05], [0.25, 0.25, 0.05], [0.10, 0.05, 0.05]])
    assert likeliest_score(home_draw) == (1, 0, 0.25)

    draw_away = np.array([[0.10, 0.25, 0.10], [0.10, 0.25, 0.05], [0.05, 0.05, 0.05]])
    assert likeliest_score(draw_away) == (1, 1, 0.25)

    home_away = np.array([[0.05, 0.25, 0.10], [0.25, 0.10, 0.05], [0.10, 0.05, 0.05]])
    assert likeliest_score(home_away) == (1, 0, 0.25)

    three_way = np.full((3, 3), 1 / 9)
    assert likeliest_score(three_way) == (1, 0, 1 / 9)

    neutral = at_neutral_ground(Model({"A": 0.2}, {"A": 0.1}, 0.15, 0.25, -0.08))
    grid = score_grid(neutral, "A", "A")
    home, draw, away = outcome_probabilities(grid)
    assert home == pytest.approx(away) and home > draw
    x, y, _ = likeliest_score(grid)
    assert x > y


@pytest.mark.parametrize("rho", [-0.2, 0.2])
def test_probabilities_stay_valid_in_an_extreme_mismatch(rho):
    grid = score_grid(Model({"A": 1.5, "B": 0}, {"A": 0, "B": -0.7}, 0.2, 0.2, rho), "A", "B")
    assert np.isfinite(grid).all() and grid.min() >= 0
    assert outcome_probabilities(grid).sum() == pytest.approx(1)


def league_rows(year, teams):
    return [(f"{year}-09-01", h, a, 1, 1) for h in teams for a in teams if h != a]


def test_unseen_team_is_weaker_than_average_but_finite():
    model = fit_model(make_matches(league_rows(2024, "ABCD")), pd.Timestamp("2024-10-01"), "2425")
    home, _, away = outcome_probabilities(score_grid(model, "New", "A"))
    average_home, _, _ = outcome_probabilities(score_grid(model, "B", "A"))
    assert 0 < home < average_home
    assert np.isfinite(away)


def test_promoted_team_starts_low_then_results_move_it():
    history = make_matches(league_rows(2023, "ABCD"), season="2324")
    as_of = pd.Timestamp("2024-10-01")

    def attack_after(games, goals):
        new = make_matches([("2024-09-01", "New", "A", goals, 1)] * games, season="2425")
        return fit_model(pd.concat([history, new]), as_of, "2425").attack["New"]

    assert -0.4 < attack_after(1, 1) < -0.1
    assert attack_after(10, 4) > 0.1


def test_one_goalless_match_gives_finite_estimates():
    model = fit_model(make_matches([("2024-09-01", "A", "B", 0, 0)]), pd.Timestamp("2024-09-02"), "2425")
    probs = outcome_probabilities(score_grid(model, "A", "B"))
    assert np.isfinite(probs).all() and probs.sum() == pytest.approx(1)


def test_fit_ignores_results_on_or_after_the_cutoff():
    rows = [("2024-09-01", "A", "B", 2, 1), ("2024-09-08", "B", "A", 0, 1)]
    cutoff = pd.Timestamp("2024-09-15")
    later = [("2024-09-15", "A", "B", 9, 0), ("2024-09-22", "B", "C", 9, 0)]
    assert fit_model(make_matches(rows), cutoff, "2425") == fit_model(make_matches(rows + later), cutoff, "2425")


def test_adjust_for_form_matches_hand_calculation():
    model = Model(
        attack={"A": 0.2, "B": 0.0, "C": -0.1},
        defence={"A": 0.1, "B": 0.0, "C": -0.2},
        base=0.1, home_advantage=0.2, rho=-0.1, unseen=-0.3,
    )
    # Intentionally unsorted by date.
    matches = make_matches([
        ("2025-01-20", "C", "A", 1, 2),
        ("2025-01-10", "A", "C", 3, 0),
        ("2025-01-15", "C", "B", 2, 1),
    ])
    (lam, mu), effect = adjust_for_form(model, form_history(matches), "A", "B", pd.Timestamp("2025-02-01"))

    expected_a_for = math.exp(0.7) + math.exp(0.5)
    expected_a_ag = math.exp(-0.1) + math.exp(0.1)
    expected_b_for = math.exp(0.3)
    expected_b_ag = math.exp(0.2)

    assert effect["home"]["matches"] == 2
    assert effect["home"]["goals_for"] == 5
    assert effect["home"]["goals_against"] == 1
    assert effect["home"]["expected_for"] == pytest.approx(expected_a_for)
    assert effect["home"]["expected_against"] == pytest.approx(expected_a_ag)

    assert effect["away"]["matches"] == 1
    assert effect["away"]["goals_for"] == 1
    assert effect["away"]["goals_against"] == 2
    assert effect["away"]["expected_for"] == pytest.approx(expected_b_for)
    assert effect["away"]["expected_against"] == pytest.approx(expected_b_ag)

    raw_lam, raw_mu = math.exp(0.5), 1.0
    assert effect["without"]["home"] == pytest.approx(raw_lam)
    assert effect["without"]["away"] == pytest.approx(raw_mu)

    ratio_a_for = (5 + FORM_PRIOR) / (expected_a_for + FORM_PRIOR)
    ratio_a_ag = (1 + FORM_PRIOR) / (expected_a_ag + FORM_PRIOR)
    ratio_b_for = (1 + FORM_PRIOR) / (expected_b_for + FORM_PRIOR)
    ratio_b_ag = (2 + FORM_PRIOR) / (expected_b_ag + FORM_PRIOR)
    assert lam == pytest.approx(raw_lam * (ratio_a_for * ratio_b_ag) ** FORM_WEIGHT)
    assert mu == pytest.approx(raw_mu * (ratio_b_for * ratio_a_ag) ** FORM_WEIGHT)

    grid = score_grid(model, "A", "B", averages=(lam, mu))
    assert expected_goals(grid) == pytest.approx((lam, mu), abs=1e-6)


def test_no_recent_matches_gives_the_unadjusted_grid():
    model = Model({"A": 0.2, "B": -0.1}, {"A": 0.1, "B": -0.2}, 0.1, 0.2, -0.08)
    empty = make_matches([])
    unrelated = make_matches([("2025-01-10", "C", "D", 4, 0)])
    base_grid = score_grid(model, "A", "B")

    for matches in (empty, unrelated):
        (lam, mu), effect = adjust_for_form(model, form_history(matches), "A", "B", pd.Timestamp("2025-02-01"))
        assert (lam, mu) == pytest.approx(goal_averages(model, "A", "B"))
        assert effect["home"] == {"matches": 0, "since": None, "goals_for": 0, "expected_for": 0.0,
                                  "goals_against": 0, "expected_against": 0.0}
        assert effect["away"] == effect["home"]
        assert np.allclose(score_grid(model, "A", "B", averages=(lam, mu)), base_grid)


def test_form_ignores_matches_on_or_after_as_of_and_caps_at_last_ten():
    model = Model({"A": 0.1, "B": 0.0, "C": 0.0}, {"A": 0.1, "B": 0.0, "C": 0.0}, 0.1, 0.2, -0.05)
    older = [("2025-01-01", "A", "C", 9, 0), ("2025-01-02", "C", "A", 0, 9)]
    recent_ten = [(f"2025-01-{day:02d}", "A", "C", 1, 1) for day in range(5, 15)]
    cutoff = pd.Timestamp("2025-01-20")
    on_or_after = [("2025-01-20", "A", "B", 8, 0), ("2025-01-21", "B", "A", 0, 8)]

    only_ten = adjust_for_form(model, form_history(make_matches(recent_ten)), "A", "B", cutoff)
    # Shuffle all 14 rows so sorting is exercised too.
    all_rows = older + recent_ten + on_or_after
    shuffled = make_matches(all_rows[::-1])
    with_extra = adjust_for_form(model, form_history(shuffled), "A", "B", cutoff)

    assert only_ten[0] == pytest.approx(with_extra[0])
    assert with_extra[1]["home"]["matches"] == FORM_MATCHES


def with_shots(matches, shots):
    return matches.assign(home_on_target=[h for h, _ in shots], away_on_target=[a for _, a in shots])


def test_goals_to_learn_from_mixes_goals_and_shots_by_hand():
    matches = with_shots(make_matches([("2025-01-01", "A", "B", 2, 0), ("2025-01-02", "B", "A", 1, 1),
                                       ("2025-01-03", "A", "B", 5, 0)]), [(4, 4), (6, 2), (np.nan, 3)])
    mixed, average = goals_to_learn_from(matches, np.array([1.0, 1.0, 1.0]), 0.4)
    # 4 goals from 16 shots: a shot on target is worth 0.25 goals. The third match lacks shots.
    assert mixed == pytest.approx(np.array([[0.6 * 2 + 0.4, 0.4], [0.6 + 0.6, 0.6 + 0.2], [5, 0]]))
    assert mixed[:2].sum() == pytest.approx(4)
    assert average == 4


def test_without_shots_the_model_is_the_goals_only_one():
    matches = make_matches([("2024-09-01", "A", "B", 2, 1), ("2024-09-08", "B", "A", 0, 1)])
    cutoff = pd.Timestamp("2024-09-15")
    plain = fit_model(matches, cutoff, "2425")
    assert plain.shots is None
    assert plain == fit_model(with_shots(matches, [(np.nan, np.nan)] * 2), cutoff, "2425")
    assert plain.attack == fit_model(with_shots(matches, [(9, 1), (1, 9)]), cutoff, "2425", shot_weight=0).attack
    assert adjust_for_shots(plain, form_history(matches), "A", "B", cutoff) == goal_averages(plain, "A", "B")


def test_adjust_for_shots_matches_hand_calculation_and_ignores_the_future():
    model = Model({"A": 0.2, "B": 0.0}, {"A": 0.1, "B": 0.0}, 0.1, 0.2, -0.1, shots=5.0)
    matches = with_shots(make_matches([("2025-01-01", "A", "C", 0, 0), ("2025-01-05", "C", "A", 0, 0),
                                       ("2025-01-06", "B", "C", 0, 0), ("2025-01-07", "C", "A", 0, 0),
                                       ("2025-01-10", "A", "B", 0, 0)]), [(8, 2), (4, 9), (3, 7), (np.nan, 1), (50, 0)])
    usual = 5 * SHOT_FORM_PRIOR
    a_own, a_allowed = (8 + 9 + usual) / (10 + usual), (2 + 4 + usual) / (10 + usual)
    b_own, b_allowed = (3 + usual) / (5 + usual), (7 + usual) / (5 + usual)
    lam, mu = goal_averages(model, "A", "B")
    assert adjust_for_shots(model, form_history(matches), "A", "B", pd.Timestamp("2025-01-10")) == pytest.approx(
        (lam * a_own ** SHOT_FORM_ATTACK * b_allowed ** SHOT_FORM_DEFENCE, mu * b_own ** SHOT_FORM_ATTACK * a_allowed ** SHOT_FORM_DEFENCE))


def test_shots_reach_both_the_fit_and_the_forecast():
    rows = [(f"2025-01-{day:02d}", *pair, 1, 1) for day, pair in enumerate([("A", "B"), ("B", "A")] * 5, 1)]
    level, cutoff = make_matches(rows), pd.Timestamp("2025-02-01")
    shots = [(8, 2) if home == "A" else (2, 8) for _, home, *_ in rows]  # A shoots far more, the goals are level
    history = with_shots(level, shots)
    model, plain = fit_model(history, cutoff, "2425"), fit_model(level, cutoff, "2425")
    assert plain.attack["A"] == pytest.approx(plain.attack["B"], abs=1e-3)
    assert model.attack["A"] > model.attack["B"] + 0.05 and model.defence["A"] > model.defence["B"] + 0.05
    (lam, mu), effect = adjust_for_form(model, form_history(history), "A", "B", cutoff)
    without = adjust_for_shots(model, form_history(history), "A", "B", cutoff)
    assert (effect["without"]["home"], effect["without"]["away"]) == without
    assert without[0] > goal_averages(model, "A", "B")[0] and without[1] < goal_averages(model, "A", "B")[1]


def test_only_the_last_matches_count_for_recent_shots():
    model = Model({"A": 0.0, "B": 0.0}, {"A": 0.0, "B": 0.0}, 0.1, 0.2, -0.1, shots=5.0)
    rows = [(f"2025-01-{day + 1:02d}", "A", "C", 0, 0) for day in range(SHOT_FORM_MATCHES + 3)]
    shots = [(30, 0)] * 3 + [(6, 4)] * SHOT_FORM_MATCHES
    cutoff, every = pd.Timestamp("2025-02-01"), with_shots(make_matches(rows), shots)
    assert (adjust_for_shots(model, form_history(every), "A", "B", cutoff)
            == adjust_for_shots(model, form_history(every.iloc[3:]), "A", "B", cutoff))
