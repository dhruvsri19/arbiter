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

## 3. Learning from expected goals (22 December 2026): not adopted yet

**Idea.** xG measures how good each chance was, so it might beat goals and
shots on target as a guide to how well a team plays.

**Method.** We only have xG for 2026/27, which is too little to test on. StatsBomb
publishes 2015/16 for free, so we used the four leagues where it has nearly every
match: Premier League, La Liga, Serie A and Ligue 1. That is 1,520 matches this
project had never touched. As now, xG was known for the current season only, with
goals before it. The weight given to xG in each league was chosen on the other three.

**Rule, set beforehand.** Count it as an improvement only if the 95% range of the
gain in log loss is above zero.

| League | Gain from xG | 95% range |
|---|---|---|
| Premier League | +0.0026 | -0.0018 to 0.0068 |
| La Liga | +0.0042 | -0.0009 to 0.0094 |
| Serie A | +0.0035 | -0.0027 to 0.0096 |
| Ligue 1 | -0.0039 | -0.0115 to 0.0042 |
| **All four** | **+0.0016** | **-0.0014 to 0.0046** |

**Result.** Not adopted: the range includes zero. It is still the most promising
idea so far, because three of the four leagues improved, and it is worth repeating
when we have a full season of our own xG.

## 4. Is our pressing estimate any good? (22 December 2026): yes, as a rough guide

The previews estimate pressing without knowing where on the pitch anything
happened. StatsBomb's data does have locations, so we compared the two on 1,551
matches from 2015/16.

- Over 10 matches, our estimate and the usual location-based measure (opponent
  passes per defensive action, away from the pressing team's own goal) had a
  correlation of 0.81.
- Of the 19 teams our rule would call heavy pressers, 18 pressed more than their
  league's average, and 15 clearly more.

So "seem to press more than most" is fair wording, but the exact number is not
real pressing data.

The code for both is on the branch `experiment/xg`.

![StatsBomb](https://raw.githubusercontent.com/hudl/open-data/master/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png)

Data for experiments 3 and 4: [StatsBomb Open Data](https://github.com/statsbomb/open-data).

## 5. Champions League: one model across leagues (adopted)

Rule set beforehand: publish only if it clearly beats a simple baseline (the
usual shares of home wins, draws and away wins so far). Each match was predicted
from earlier days only, September 2024 to December 2026, 486 matches.

| | Log loss | Brier | Right result |
|---|---|---|---|
| Model | 0.921 | 0.539 | 59% |
| Same, without league strengths | 0.944 | 0.557 | 56% |
| Baseline | 1.012 | 0.612 | 50% |

Gain over the baseline: 0.091 (95% range 0.047 to 0.133), and positive in each of
the three seasons, though for 2024/25 alone the range (-0.006 to 0.161) includes zero. League strengths gained 0.023, but the range (-0.013 to 0.059)
includes zero, so that part is likely, not proven.

Limits: the baseline is easy to beat, and there are no free odds for a harder
comparison. The prior strengths were set by judgement and not tuned.
Finals are at a neutral ground, so the home advantage is split between both teams.

## 6. Predicted score: following the likeliest result (adopted)

**Problem.** Picking the single highest-probability cell in the score grid made
1-1 the headline score in 73% of Premier League matches and 39% of La Liga
matches, even when one team was a clear favourite to win. A single draw score
like 1-1 can sit slightly higher than any individual win score (such as 1-0 or
2-1), while all the win scores together add up to a much larger chance than a
draw.

The model was not overrating 1-1 itself: across the same period its average
chance of 1-1 was 11.1% in the Premier League and 11.3% in La Liga, compared
with real shares of 12.1% and 14.7%.

**Change.** Pick the likeliest exact score among the scores that give the
likeliest result (home win, draw or away win), and publish the three likeliest
exact scores overall separately as `top_scores`. Outcome probabilities,
expected goals and backtest numbers do not change.

**Measured comparison** on 920 Premier League matches and 932 La Liga matches
since August 2024:

| League (matches) | Method | 1-1 share | Exact score | Right result |
|---|---|---|---|---|
| Premier League (920) | Single likeliest score | 73% | 12.0% | 38.7% |
| Premier League (920) | Follows likeliest result | — | 10.4% | 50.0% |
| La Liga (932) | Single likeliest score | 39% | 14.8% | 47.2% |
| La Liga (932) | Follows likeliest result | — | 13.2% | 52.6% |

**Cost.** Slightly fewer exact hits: 10.4% instead of 12.0% in the Premier
League, and 13.2% instead of 14.8% in La Liga. Choosing within the likeliest
result trades about 1.6 percentage points of exact-score hits so that the
headline score always agrees with the predicted match result.

## 7. Recent form in the score (adopted)

**Idea.** The fitted Dixon-Coles model decays past matches with a one-year
half-life, so a recent run of scoring or conceding more than expected takes time
to move the headline score. Scaling each fixture's expected goals by a team's
last 10 matches lets the score forecast reflect current form without changing
the fit.

**Method.** For each team, take its last 10 matches before the fixture and
compare goals scored and conceded with what the fitted model expects for those
same matches, each at its own ground and competition level. Shrink each side's
ratio towards 1 with a prior of 15 goals, `(goals + 15) / (expected + 15)`, and
scale the home average by `(ratio_scored_home * ratio_conceded_away) ** 0.1`
(and symmetrically for away). Settings: `FORM_MATCHES = 10`, `FORM_WEIGHT = 0.1`,
`FORM_PRIOR = 15`.

The weight was chosen on seasons 2021/22 to 2023/24: exact-score log loss was
best at `0.1` (`0.15` was equal and `0.3` was worse). The Champions League uses
the same settings and was not tuned separately.

**Result** on 1,852 domestic matches since August 2024 (match resampling):

- Gain in result log loss: +0.0004 (95% range -0.0002 to 0.0011).
- Gain in exact-score log loss: +0.0006 (95% range -0.0005 to 0.0015).
- Premier League result log loss moved from 1.0087 to 1.0081, and La Liga from
  0.9701 to 0.9700 in that script.

- Champions League (486 matches): right result 59.05% before and 59.3% after.

**Conclusion.** The improvement is tiny and not proven: both 95% ranges include
zero. Adopted because it does no harm and recent form is
something the owner wants the forecast to reflect. Both walk-forward backtests
and published fixtures use the same adjustment.

## 8. Shots on target, long and short term (30 December 2026): adopted

**Idea.** Section 1 mixed shots on target into the fit and found a gain too small to
trust in two leagues. This time we used nine leagues, and also let each team's
recent shots move its next forecast.

**Method.** Two changes, on top of the goal form of section 7:

- *Fit.* 40% shots, 60% goals, the mix chosen in section 1 on 2021/22 to 2023/24, where it came
  with a shorter half-life and a weaker prior. We kept the current two.
- *Recent shots.* Each team's last 20 matches of shots on target, for and against,
  next to the league average, with 4 average matches mixed in (set by judgement). Home average times
  `own ** 0.2 * allowed by the opponent ** 0.14`, and the same for the away side.
  The weights and the 20 matches were chosen on 2023/24 only, in all nine leagues.

No rule for adopting it was written down beforehand, unlike in sections 1 to 3.
Then came a walk-forward test on every match from August 2024 to 21 December 2026 in
the Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Eredivisie, Primeira Liga,
Belgian Pro League and Super Lig. Ranges resample whole match days. Several candidate ideas were compared on these same
matches before this version was settled, so the gain may look slightly better than
it is. The live track record stays the clean test.

| Matches | Result log loss | Gain (95% range) | Exact-score log loss | Gain (95% range) |
|---|---|---|---|---|
| All nine (7,305) | 0.9838 to 0.9794 | +0.0044 (0.0030 to 0.0058) | 2.9392 to 2.9302 | +0.0090 (0.0068 to 0.0113) |
| Premier League and La Liga (1,852) | 0.9880 to 0.9854 | +0.0026 (-0.0003 to 0.0055) | 2.8764 to 2.8699 | +0.0065 (0.0021 to 0.0110) |

Over all nine leagues the likeliest result was right in 52.6% of matches instead of
52.1% (range of the gain 0.1 to 0.9 points). The result gain is positive in each of the
three seasons. For our two leagues alone, the range for results just includes zero.

**Exact scores: no proven gain in the headline score.** It was right in 11.0% of
matches instead of 10.8% in all nine leagues, and 11.6% instead of 11.5% in our two.
Both could be luck. In our two leagues one of the three likeliest scores was right in
34.0% instead of 34.8%, which could be luck too. Average bookmaker odds from a few
days before the match, turned into scores the same way, got 12.4% in our two leagues
and 11.7% in all nine, so with this headline rule even the bookmakers get about one in
eight. Always taking the single likeliest score hits more often (13.8% in our two
leagues, 14.3% with bookmaker odds), but mostly by saying 1-1: always saying 1-1 would
get 13.4%.

**Things that did not help.** Expected goals (half a season, nine leagues), rest days,
a correction for how often each score happens, and other half-lives and priors.

**Showing more unusual scores.** Real matches end 1-1, 1-0, 2-1, 1-2 or 0-1 in 43% of
cases, but those are the likeliest single scores in most matches. Headlining the
average score of the likeliest result gives far more variety (3-1 in 30% of matches)
and is right in only 7.6% (nine leagues since August 2023).

## 9. Only this season's shots (1 January 2027): kept

**Why.** The sources we use since then have shots on target for the current season only. Does
section 8 still help without the earlier seasons' shots?

**Method.** The walk-forward test of section 8 again, same matches and settings. For each
match, shots from seasons before its own were removed. Nothing was tuned.

| Matches | Goals only | This season's shots | All shots |
|---|---|---|---|
| All nine (7,305) | 0.9838 | 0.9798 | 0.9794 |
| Premier League and La Liga (1,852) | 0.9880 | 0.9857 | 0.9854 |

(Result log loss, lower is better.) Over nine leagues this season's shots gain 0.0040
(95% range 0.0028 to 0.0052) on goals only. Having all shots would add 0.0004, which could be luck
(-0.0007 to 0.0014). In our two leagues the likeliest result was right in 51.0%, 51.5% and
51.8% of matches, and the gain on goals only, 0.0023, just includes zero (-0.0002 to 0.0047).
