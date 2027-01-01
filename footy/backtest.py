"""Backtest: how good would the predictions have been on past matches?

We walk forward through time. For each match date the model is refitted on
results from before that date only, then predicts that day's matches. So every
prediction is one we could really have made on the morning of the match.
"""
import itertools
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from footy.model import adjust_for_form, fit_model, form_history, outcome_probabilities, score_grid

FIRST_SEASON = "2425"
OUTCOMES = ["H", "D", "A"]  # the column order of every probability array here
ODDS = ["odds_h", "odds_d", "odds_a"]


def walk_forward(matches, first_season=FIRST_SEASON, **settings):
    """Predict every match from first_season on, using only earlier results.

    Returns (rows, model, baseline): the matches predicted, and one row of
    [home, draw, away] probabilities per match from each method.
    """
    rows, model_probs, baseline_probs = [], [], []
    history = form_history(matches)
    to_predict = matches[matches["season"] >= first_season]
    for (season, date), today in to_predict.groupby(["season", "date"]):
        past = matches[matches["date"] < date]
        if past.empty:
            continue  # nothing to learn from yet
        model = fit_model(past, date, season, **settings)
        for match in today.itertuples():
            averages, _ = adjust_for_form(model, history, match.home, match.away, date)
            model_probs.append(outcome_probabilities(score_grid(model, match.home, match.away, averages)))
        # The baseline ignores who is playing: it only knows how often each
        # outcome has happened so far.
        frequency = [(past["result"] == outcome).mean() for outcome in OUTCOMES]
        baseline_probs.extend([frequency] * len(today))
        rows.append(today)
    if not rows:
        return to_predict.iloc[:0], np.empty((0, 3)), np.empty((0, 3))
    return pd.concat(rows), np.array(model_probs), np.array(baseline_probs)


def bookmaker_probabilities(matches):
    """Turn decimal odds into probabilities; NaN where any odds are missing.

    Odds of 2.00 imply a 1/2 chance. The three implied chances add up to a bit
    more than 1, and the extra is the bookmaker's margin. Dividing by the total
    removes it.
    """
    odds = matches[ODDS].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    usable = np.all(np.isfinite(odds) & (odds > 1), axis=1)
    implied = 1 / np.where(usable[:, None], odds, np.nan)
    return implied / implied.sum(axis=1, keepdims=True)


def metrics(probs, results):
    """Score an array of [home, draw, away] rows against the real H/D/A results."""
    actual = np.array([[r == outcome for outcome in OUTCOMES] for r in results], dtype=float)
    p_actual = np.sum(probs * actual, axis=1)
    return {
        # Share of matches where the likeliest outcome happened. Higher is better.
        "accuracy": float(np.mean(probs.argmax(axis=1) == actual.argmax(axis=1))),
        # Squared distance from the truth: 0 is perfect, 2 is certain and wrong.
        "brier": float(np.mean(np.sum((probs - actual) ** 2, axis=1))),
        # Punishes confident mistakes hard. The tiny floor avoids log(0).
        "log_loss": float(np.mean(-np.log(np.maximum(p_actual, 1e-15)))),
    }


def describe(rows):
    return {"matches": len(rows), "from": f"{rows['date'].min():%Y-%m-%d}", "to": f"{rows['date'].max():%Y-%m-%d}"}


def score(probs, rows):
    return {name: round(value, 4) for name, value in metrics(probs, rows["result"]).items()}


def run_backtest(matches):
    """Compare the model, the bookmaker and the baseline on identical matches."""
    rows, model, baseline = walk_forward(matches)
    bookmaker = bookmaker_probabilities(rows)
    has_odds = ~np.isnan(bookmaker).any(axis=1)
    if not has_odds.any():
        # Our sources have no odds. Then the baseline is the only rival.
        return {**describe(rows), "model": score(model, rows), "bookmaker": None,
                "baseline": score(baseline, rows)} if len(rows) else None
    # A match without odds is dropped for all three, so that they stay comparable.
    rows = rows[has_odds]
    model, bookmaker, baseline = model[has_odds], bookmaker[has_odds], baseline[has_odds]

    return {**describe(rows), "model": score(model, rows), "bookmaker": score(bookmaker, rows),
            "baseline": score(baseline, rows)}


# --- Tuning -----------------------------------------------------------------
# The three settings at the top of model.py were chosen by running
#     python3 -m footy.backtest
# It tries every combination below with the same walk-forward method on seasons
# 2021/22 to 2023/24, for both leagues together, and ranks them by log loss.
# It leaves shots on target out, because the model had none when they were chosen.
# The backtest we publish starts in 2024/25, so it never influenced these three.
# Later ideas were compared on it: see docs/experiments.md.

TUNING_SEASONS = ["1920", "2021", "2122", "2223", "2324"]  # the first two are history only
TUNING_GRID = list(itertools.product(
    [180, 270, 365, 545, 730],  # half_life
    [2.0, 4.0, 8.0, 16.0],      # prior_strength
    [0.0, -0.1, -0.2, -0.3, -0.4, -0.5],  # promoted_prior
))


def tuning_log_loss(settings, leagues):
    half_life, prior_strength, promoted_prior = settings
    probs, results = [], []
    for matches in leagues:
        rows, model, _ = walk_forward(matches, "2122", half_life=half_life,
                                      prior_strength=prior_strength, promoted_prior=promoted_prior,
                                      shot_weight=0)
        probs.append(model)
        results.extend(rows["result"])
    return metrics(np.concatenate(probs), results)["log_loss"]


def tune():
    from data import LEAGUES, load_matches
    leagues = [load_matches(code, TUNING_SEASONS) for code in LEAGUES]
    with ProcessPoolExecutor() as pool:
        losses = list(pool.map(tuning_log_loss, TUNING_GRID, [leagues] * len(TUNING_GRID)))
    print("log loss  half_life  prior_strength  promoted_prior")
    for loss, (half_life, strength, promoted) in sorted(zip(losses, TUNING_GRID))[:15]:
        print(f"{loss:.5f}  {half_life:9}  {strength:14}  {promoted:14}")


if __name__ == "__main__":
    tune()
