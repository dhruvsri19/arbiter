"""A second prediction that mixes our model with the bookmakers' early odds.

    python3 -m footy.market     # choose the weight, then test it

It is shown next to our own prediction, never instead of it: part of its skill
belongs to the bookmakers.

Only early odds are used, collected a few days before the match. The closing
odds in our backtest are better, but nobody has them when predicting in advance.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import data
from footy.backtest import OUTCOMES, TUNING_SEASONS, bookmaker_probabilities, metrics, walk_forward

EARLY = list(data.EARLY_ODDS.values())
WEIGHTS = np.round(np.arange(0, 1.01, 0.05), 2)


def blend(model, market, weight):
    """Weighted geometric mean of two rows of chances, scaled to add up to 1.

    weight 0 is our model alone, 1 the market alone.
    """
    mixed = np.asarray(model) ** (1 - weight) * np.asarray(market) ** weight
    return mixed / mixed.sum(axis=-1, keepdims=True)


# ---------------------------------------------------------------- The test

def predict(code, seasons, first_season):
    rows, model, _ = walk_forward(data.load_matches(code, seasons), first_season)
    early, closing = bookmaker_probabilities(rows, EARLY), bookmaker_probabilities(rows)
    known = np.isfinite(early).all(axis=1) & np.isfinite(closing).all(axis=1)
    return rows[known], model[known], early[known], closing[known]


def log_scores(probs, results):
    return np.log(probs[np.arange(len(probs)), [OUTCOMES.index(r) for r in results]])


def gain(better, worse, days, rng):
    """Average gain and its 95% range, resampling whole match days."""
    difference = better - worse
    _, day = np.unique(days, return_inverse=True)
    totals, sizes = np.bincount(day, difference), np.bincount(day)
    picks = rng.integers(0, len(sizes), (10_000, len(sizes)))
    low, high = np.percentile(totals[picks].sum(axis=1) / sizes[picks].sum(axis=1), [2.5, 97.5])
    return f"{difference.mean():+.4f} (95% range {low:+.4f} to {high:+.4f})"


def main():
    jobs = [(code, seasons, first) for seasons, first in ((TUNING_SEASONS, "2122"), (data.SEASONS, "2425"))
            for code in data.LEAGUES]
    with ProcessPoolExecutor(4) as pool:
        parts = list(pool.map(predict, *zip(*jobs)))
    tuning, testing = parts[:2], parts[2:]

    losses = [-np.concatenate([log_scores(blend(m, e, w), rows["result"]) for rows, m, e, _ in tuning]).mean()
              for w in WEIGHTS]
    weight = WEIGHTS[int(np.argmin(losses))]
    print("Log loss by market weight, 2021/22 to 2023/24:")
    print("  " + "  ".join(f"{w:.2f}:{loss:.4f}" for w, loss in zip(WEIGHTS, losses)))
    print(f"Chosen weight: {weight}\n")

    rng, collected = np.random.default_rng(1), []
    for code, (rows, model, early, closing) in zip(data.LEAGUES, testing):
        mixed = blend(model, early, weight)
        print(f"{data.LEAGUES[code]}, {len(rows)} matches since August 2024")
        for name, probs in (("model", model), ("early odds", early), ("model + market", mixed), ("closing odds", closing)):
            print(f"  {name:15}", {k: round(v, 4) for k, v in metrics(probs, rows["result"]).items()})
        scores = [log_scores(p, rows["result"]) for p in (mixed, model, early)]
        days = np.array([f"{code}{date}" for date in rows["date"]])
        collected.append((*scores, days))
        print("  gain over model     ", gain(scores[0], scores[1], days, rng))
        print("  gain over early odds", gain(scores[0], scores[2], days, rng))
    mixed, model, early, days = (np.concatenate(part) for part in zip(*collected))
    print("Both leagues")
    print("  gain over model     ", gain(mixed, model, days, rng))
    print("  gain over early odds", gain(mixed, early, days, rng))


if __name__ == "__main__":
    main()
