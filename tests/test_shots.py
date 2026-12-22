import numpy as np
import pandas as pd

from footy.model import fit_model, goals_from_shots

MATCHES = pd.DataFrame({
    "date": pd.to_datetime(["2025-01-01", "2025-01-02"]), "season": "2425",
    "home": ["A", "B"], "away": ["B", "A"], "home_goals": [2, 0], "away_goals": [0, 2],
    "home_shots": [10, 10], "away_shots": [10, 10], "home_on_target": [2, 6], "away_on_target": [2, 6]})


def test_shots_are_worth_the_goals_really_scored_in_total():
    home, away = goals_from_shots(MATCHES, np.ones(2), 0.0)
    assert np.allclose(home, [0.5, 1.5]) and np.allclose(away, [0.5, 1.5])


def test_missing_shots_fall_back_to_goals():
    blank = MATCHES.assign(home_on_target=np.nan)
    assert np.allclose(goals_from_shots(blank, np.ones(2), 0.0)[0], [2, 0])


def test_shots_change_the_ratings_only_when_asked():
    day = pd.Timestamp("2025-01-03")
    goals, shots = (fit_model(MATCHES, day, "2425", shot_weight=w).attack for w in (0.0, 1.0))
    assert goals["A"] > goals["B"]
    assert abs(shots["A"] - shots["B"]) < 1e-3
