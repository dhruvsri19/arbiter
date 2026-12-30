# The example match report

    python3 -m footy.report

This writes `site/data/report.json`: a report on Barcelona v Real Madrid, 11 May
2025, using only earlier matches. It is then compared with the real match, which
Barcelona won 4-3. `footy/tactics.py` counts things; `footy/report.py` turns the
counts into sentences and writes the file.

## No peeking

`build()` in `report.py` drops every match from 11 May 2025 onwards once, at the
start. Only `add_what_happened()`, which runs last, opens the match itself, and
it only fills in the real score and the lineup comparison. A test changes the
match and a later one and checks that nothing else in the report moves.

One honest limit: the insight rules and their thresholds were written while
looking at these two teams' earlier numbers, by people who knew the result. The
code can't see the future, but the rules have not been tested on other matches.

## How each number is worked out

| Number | Method |
|---|---|
| Prediction | The same Dixon-Coles model as the website, fitted to La Liga results before the match |
| Matches used | Each team's latest 10 league matches with lineups and events |
| Record, formations | Goals counted from the events. If they don't add up to the final score, the match is left out and named in the notes |
| Average changes | Starters who did not start the previous league match. A pair is skipped if a match between them is not in the cache |
| Goals by period | Stoppage time belongs to the period it extends: 45+3 is in 31-45 |
| First change minute | The average minute of the first substitution, over matches that had one |
| Substitutions by state | See below |
| Common changes | The same player off and the same player on, at least twice |

An own goal is already listed under the team that benefits, so it isn't flipped.
A missed penalty is listed as a type of goal, so it is removed. Players are
matched by id, because their names are spelled differently in different places.

### Substitutions by state

The state (winning, drawing or losing) is the score at the moment of the change.
For each match and state, we start at the first change made in that state and
count goals and minutes until full time.

Example: a team changes someone at 0-1 in minute 50, equalises, changes someone
at 1-1 in minute 70 and wins 2-1. "Losing" gets 2 goals for in 40 minutes, and
"drawing" gets 1 goal for in 20 minutes. The winner is counted in both, so the
rows overlap and must not be added up. Minutes stop at 90 because the length of
stoppage time isn't in the data; goals scored in it are still counted.

## How the lineup guess works

1. **Weights.** Every start in the matches used is worth points: 1 for the latest
   match, half for four matches earlier, and so on.
2. **Formation.** The one with the highest total weight.
3. **Availability.** Leave out anyone sent off in the previous league match, and
   anyone in neither of the last two matchday squads, who is probably injured.
4. **Eleven players.** Choose the eleven with the highest total that fits the
   formation, using players only in positions they have been listed in. This is
   the "assignment problem", solved exactly by `scipy.optimize.linear_sum_assignment`.
   Filling one position at a time could use up a player needed somewhere else.

This isn't machine learning. Ten matches per team are far too few to learn from,
and simple rules can be explained. The settings were chosen by judgement and not
tuned.

## Real results

Built from the 25 earlier matches in the cache on 22 December 2026. The numbers
under "lineup test" will move as more matches are downloaded.

**Score.** Barcelona 48%, draw 22%, Real Madrid 29.5%, with 1.84 and 1.39 expected
goals (our model as it was before 30 December 2026, when it learned from goals only).
The single likeliest score was 1-1, at just under 10%. It finished 4-3.
Barcelona were favourites and won, but one match can't show that a model is good.

**Lineups.** Correct starters out of 11:

| | Our guess | Same XI as last match |
|---|---|---|
| Barcelona | 7 | 2 |
| Real Madrid | 10 | 11 |

Barcelona had rested most of their team the week before, so copying the last
lineup failed. Our guess missed Cubarsí, de Jong, Olmo and Raphinha. Real Madrid
named an unchanged team, which nothing can beat. Ours had Brahim Díaz instead of
Ceballos.

**Lineup test.** The same comparison replayed over earlier matches:

| Team-matches | Our guess | Same XI as last match |
|---|---|---|
| 12 | 6.42 | 6.42 |

**That is a tie: there is no evidence yet that our method beats copying the last
lineup.** Each guess used only that team's earlier matches of the same season, at
least 5 of them, and only where its real previous league match was in the cache.
We did not adjust the method after seeing this.

## How the insights are made

Each insight is a plain rule with a named threshold at the top of `report.py`,
such as "at least 60% of goals in one half". It always shows its evidence and
sample size, and says so when it rests on fewer than 5 matches. A tactic pairs
one team's strength with the other's weakness. Tweaks depend on the score.

The ones to trust least:

- **Formations.** "4-3-3 concedes more" rests on 3 Barcelona matches, and 3 of
  the 4 goals came in one of them. The same goes for Real Madrid's 4-2-3-1.
- **Changes while losing.** Barcelona scored 9 in 106 minutes after them, but in
  only 3 matches. A good team that is behind often scores anyway.
- **Late winners in this fixture.** 3 of 5 meetings, going back to 2022.

## What the data can't show

- **Cause.** Goals after a substitution may have nothing to do with it.
- **How a team plays.** There are no player positions during play, no movement
  and no passing patterns. A formation is one label for the starting shape.
- **Other competitions.** Only league matches are included. A team rested before
  a Champions League semi-final looks like a manager changing his mind.
- **Injuries, and bans for collecting yellow cards.**
- **Strength of opponents.** Ten matches can include an easy run, and the counts
  are not adjusted for it. Only the score prediction takes opponents into account.

## Two different "expected goals"

- **In the prediction** (1.84 for Barcelona), it is our model's forecast: the
  average number of goals it expects in this match, worked out from past scores
  (and, since 30 December 2026, past shots on target).
- **In the insights** (2.2 per match for Barcelona), it is API-Football's xG:
  how good the chances in matches already played were, shot by shot.

The first looks forward and the second looks back, so they need not agree.
