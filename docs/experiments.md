# Experiments

Ideas we tested on the model, including the ones that failed. The rule is
written down before looking at the result, and settings are chosen only on
seasons before 2024/25.

## 1. Learning from shots on target (22 December 2026): not adopted

**Idea.** Goals are rare and partly luck. Shots on target are more common, so
they might show sooner how well a team plays.

**Method.** Fit team strengths to a blend of real goals and the goals a team's
shots on target would normally bring. We tried just over 100 combinations of settings on
2021/22 to 2023/24. The best was 40% shots, a 270-day half-life and a prior
strength of 2. Counting shots off target did not help.

**Rule, set beforehand.** Adopt it only if log loss improves in both leagues and
the 95% range of the combined gain is above zero.

| Matches since August 2024 | Current model | With shots | Bookmakers |
|---|---|---|---|
| Premier League log loss (920) | 1.0056 | 1.0040 | 0.9964 |
| La Liga log loss (932) | 0.9711 | 0.9711 | 0.9472 |

**Result.** Combined gain 0.0008, 95% range -0.0016 to 0.0033 (match days
resampled 10,000 times). That includes zero, and La Liga did not move, so it
could easily be luck.

**What we learned.** Over a year of results, goals already hold most of what
shots on target can tell us. Shots on target also ignore how good each chance
was. The code is on the branch `experiment/shots`. These matches have now been
used to judge an idea, so each further idea tested on them is a little less
trustworthy: the live track record is the clean test.
