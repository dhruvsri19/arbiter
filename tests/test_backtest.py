import math

import numpy as np
import pandas as pd
import pytest

from footy.backtest import bookmaker_probabilities, metrics, run_backtest, walk_forward
from footy.model import adjust_for_form, fit_model, form_history, outcome_probabilities, score_grid


def make_league(seasons=("2324", "2425"), teams="ABCDEF", seed=3):
    """A small fake league: every pairing once a season, three matches a week."""
    rng = np.random.default_rng(seed)
    rows = []
    for season in seasons:
        start = pd.Timestamp(f"20{season[:2]}-08-10")
        pairs = [(h, a) for h in teams for a in teams if h != a]
        for i, pair in enumerate(rng.permutation(pairs)):
            goals = rng.poisson([1.6, 1.2])
            rows.append({
                "date": start + pd.Timedelta(days=7 * (i // 3)), "home": pair[0], "away": pair[1],
                "home_goals": goals[0], "away_goals": goals[1],
                "result": "HDA"[1 - np.sign(goals[0] - goals[1])],
                "odds_h": 2.0, "odds_d": 3.5, "odds_a": 4.0, "season": season,
            })
    return pd.DataFrame(rows)


def test_metrics_by_hand():
    probs = np.array([[0.5, 0.3, 0.2], [0.2, 0.2, 0.6]])
    result = metrics(probs, ["H", "D"])
    assert result["accuracy"] == 0.5
    # match 1: .25 + .09 + .04 = .38    match 2: .04 + .64 + .36 = 1.04
    assert result["brier"] == pytest.approx((0.38 + 1.04) / 2)
    assert result["log_loss"] == pytest.approx(-(math.log(0.5) + math.log(0.2)) / 2)


def test_metrics_extremes():
    assert metrics(np.array([[1.0, 0, 0]]), ["H"]) == {"accuracy": 1, "brier": 0, "log_loss": 0}
    wrong = metrics(np.array([[1.0, 0, 0]]), ["A"])
    assert wrong["brier"] == 2 and math.isfinite(wrong["log_loss"])


def test_bookmaker_margin_is_removed():
    odds = pd.DataFrame({"odds_h": [2.0, 2.0, 2.0], "odds_d": [4.0, None, 0], "odds_a": [2.0, 3.0, 3.0]})
    probs = bookmaker_probabilities(odds)
    assert probs[0] == pytest.approx([0.4, 0.2, 0.4])  # 0.5, 0.25, 0.5 divided by 1.25
    assert np.isnan(probs[1:]).all()


def test_changing_the_future_leaves_earlier_predictions_unchanged():
    matches = make_league()
    dates = matches.loc[matches["season"] == "2425", "date"]
    cutoff = sorted(dates.unique())[5]
    changed = matches.copy()
    future = changed["date"] >= cutoff
    changed.loc[future, ["home_goals", "away_goals", "result"]] = [9, 0, "H"]

    rows, model, baseline = walk_forward(matches)
    _, changed_model, changed_baseline = walk_forward(changed)
    # Matches on the cutoff date itself are predicted before it is played.
    safe = (rows["date"] <= cutoff).to_numpy()
    assert 0 < safe.sum() < len(rows)
    assert np.array_equal(model[safe], changed_model[safe])
    assert np.array_equal(baseline[safe], changed_baseline[safe])
    assert not np.allclose(model[~safe], changed_model[~safe])


def test_baseline_is_the_frequency_of_earlier_results():
    matches = make_league()
    rows, _, baseline = walk_forward(matches)
    last = rows["date"].max()
    past = matches[matches["date"] < last]
    assert baseline[-1] == pytest.approx([(past["result"] == r).mean() for r in "HDA"])


def test_missing_odds_drop_the_match_for_everyone():
    matches = make_league()
    full = run_backtest(matches)
    scored = matches[matches["season"] == "2425"]
    assert full["matches"] == len(scored)

    first_day = scored["date"].min()
    matches.loc[matches["date"] == first_day, "odds_d"] = np.nan
    fewer = run_backtest(matches)
    assert fewer["matches"] == full["matches"] - 3
    assert fewer["from"] == f"{first_day + pd.Timedelta(days=7):%Y-%m-%d}"
    assert fewer["to"] == full["to"]


def test_odds_never_change_the_model():
    matches = make_league()
    before = run_backtest(matches)["model"]
    matches[["odds_h", "odds_d", "odds_a"]] = [9.0, 5.0, 1.2]
    assert run_backtest(matches)["model"] == before


def test_nothing_to_score_gives_none():
    matches = make_league()
    assert run_backtest(matches[matches["season"] == "2324"]) is None


def test_without_any_odds_the_model_is_still_scored():
    matches = make_league()
    with_odds = run_backtest(matches)
    matches["odds_h"] = np.nan
    assert run_backtest(matches) == {**with_odds, "bookmaker": None}


def test_walk_forward_uses_form_adjustment():
    matches = make_league()
    rows, probs, _ = walk_forward(matches)
    last = rows["date"].max()
    past = matches[matches["date"] < last]
    model = fit_model(past, last, "2425")
    last_rows = rows["date"] == last
    expected = []
    for match in rows[last_rows].itertuples():
        averages, _ = adjust_for_form(model, form_history(past), match.home, match.away, last)
        expected.append(outcome_probabilities(score_grid(model, match.home, match.away, averages)))
    assert np.allclose(probs[last_rows], expected)
