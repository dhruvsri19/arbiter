"""Step 2: your turn. Write the Poisson formula you know from paper.

    P(k goals) = lam**k * e**(-lam) / k!

lam (lambda) is the average number of goals we expect the team to score.
"""
import math


def poisson(k, lam):
    """Chance of scoring exactly k goals when the average is lam."""
    raise NotImplementedError("Write this one")


def match_probabilities(lam_home, lam_away, max_goals=10):
    """Return (home win, draw, away win) chances.

    Hint: loop over every score from 0-0 to max_goals-max_goals. The chance of
    a score is P(home scores h) * P(away scores a). Add it to the right bucket.
    """
    raise NotImplementedError("Then this one")


if __name__ == "__main__":
    assert math.isclose(poisson(0, 1.5), 0.2231, abs_tol=1e-4)
    assert math.isclose(poisson(2, 1.5), 0.2510, abs_tol=1e-4)
    print("poisson() is correct")

    h, d, a = match_probabilities(1.5, 1.5)
    assert math.isclose(h, a) and math.isclose(h + d + a, 1, abs_tol=1e-4)
    h, d, a = match_probabilities(2.0, 1.0)
    assert h > d > a
    print(f"match_probabilities() is correct: home {h:.1%}, draw {d:.1%}, away {a:.1%}")
