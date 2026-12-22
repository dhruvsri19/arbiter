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

## 2. Mixing in the bookmakers' odds (22 December 2026): not adopted

**Idea.** Average our chances with the bookmakers' to get something better than
either.

**Method.** We used early odds, collected a few days before each match, because
closing odds don't exist yet when we predict. The weight was chosen on 2021/22
to 2023/24, from 0% to 100% market in steps of 5%.

**Rules, set beforehand.** Show the blend only if it beats our model in both
leagues with the 95% range above zero. Say our model adds something only if the
blend also beats the early odds on their own.

**Result.** The best weight was 100% market: every step towards the bookmakers
helped. So the blend is just the early odds, and our model added nothing to them.

| Log loss since August 2024 | Our model | Early odds | Closing odds |
|---|---|---|---|
| Premier League (920) | 1.0056 | 0.9996 | 0.9964 |
| La Liga (932) | 0.9711 | 0.9515 | 0.9472 |

The early odds beat our model by 0.0196 in La Liga (95% range 0.0110 to 0.0281).
In the Premier League the gap was 0.0060 (-0.0040 to 0.0161), which could be luck.

**What we learned.** The odds seem to contain everything our model gets from
past scores, plus things it can't see, such as injuries, transfers and lineups.
To add anything, the model needs new information, not another way of using the
same results. The code is on the branch `experiment/market`.
