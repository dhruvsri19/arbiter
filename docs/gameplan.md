# The game plans

    python3 -m footy.gameplan      # writes site/data/gameplans.json
    python3 -m footy.ratings       # repeats the repeatability test below

For each upcoming match: what went wrong for both teams, and what each could do
about this opponent. The numbers come from the football-data.co.uk results files,
the same ones the predictions use. No lineups are needed. Some Champions League
teams need one request to football-data.org (see below).

| File | Job |
|---|---|
| `footy/ratings.py` | Loads the files, rates and ranks teams, tests which ratings repeat |
| `footy/postmortem.py` | Verdict on each match, recurring problems, what beat them |
| `footy/gameplan.py` | Sets the two teams against each other and writes the file |
| `footy/plan_ledger.py` | Saves the plans before kickoff and marks them afterwards |
| `footy/gameplan_words.py` | The wording of the plan, kept away from the calculations |
| `footy/build_on.py` | The points about what works for the team itself |
| `footy/assets.py` | A team's best numbers, and its results against clearly stronger sides |
| `footy/approach.py` | The tactics card: chooses an approach and puts the card together |
| `footy/phases.py`, `footy/scoreline.py` | What to do in each phase, and once somebody has scored |
| `footy/reasons.py` | Joins a fact about each team into one sentence |
| `footy/people.py` | Who holds which job in our predicted eleven |
| `footy/side.py` | One team as all these rules see it |
| `footy/teaser.py` | Two or three sentences per match, for the match page and its description in search and shared links |
| `footy/headline.py` | One sentence per match, for the card and the top of the match page |

## Which numbers may give advice

A plan is a claim about the next match, so it needs something that tends to stay
true. The test: split each team's season in two and ask whether teams that were
high in the first half were high in the second. A correlation of 1 means the order
stayed the same, 0 means the first half told us nothing.

Teams are compared **within one league and season** and only then pooled.
Otherwise, a league where everyone shoots more would look like repeatability. The
rule, fixed before writing any advice: a measure needs **0.3 or more**.

"Repeats" uses the Premier League and La Liga, 2022/23 to 2025/26 (n = 160 team
seasons). Expected goals (xG) exist only from 2026/27, so the rows marked * use 11
leagues so far this season (n = 194 teams). **That is one unfinished season**, so the
xG rows are less certain. For the Premier League and La Liga alone (n = 40), xG
created repeats at 0.62 and xG allowed at 0.46.

"Matters" is how strongly the first half goes with goal difference in the second,
in those 11 leagues this season. It ignores the sign.

| Measure | Repeats | Matters | May drive a plan? |
|---|---|---|---|
| Share of all shots | 0.74 | 0.59 | yes, but shown only as a duel |
| Shots on target | 0.74 | 0.51 | yes |
| Shots | 0.72 | 0.55 | yes |
| Shots allowed | 0.72 | 0.50 | yes |
| Goals scored | 0.70 | 0.53 | yes, but unused: chances say more about why |
| Fouls committed | 0.68 | 0.06 | repeats, but says little about results, so unused |
| Corners won | 0.63 | 0.44 | yes |
| Expected goals created * | 0.61 | 0.57 | yes |
| Shots on target allowed | 0.58 | 0.50 | yes |
| Goals after half-time | 0.54 | 0.45 | yes |
| Goals before half-time | 0.53 | 0.42 | yes, but unused |
| Corners conceded | 0.50 | 0.43 | yes |
| Goals conceded | 0.48 | 0.51 | yes, but unused |
| Fouls won | 0.46 | 0.02 | as for fouls committed |
| Expected goals allowed * | 0.42 | 0.47 | yes |
| Goals conceded after half-time | 0.34 | 0.39 | yes, but only just (0.25 in the 11 leagues this season) |
| Goals per shot | 0.30 | 0.31 | no: 0.304, and 0.25 this season. Too close to trust |
| Goals conceded before half-time | 0.25 | 0.44 | no |
| Expected goals per shot * | 0.22 | 0.33 | no |
| Goals above expected (finishing) * | 0.19 | 0.19 | no |
| Shots that hit the target | 0.14 | 0.14 | no |
| Red cards | 0.12 | 0.14 | no |

The measures that fail can still describe what happened. "They wasted good
chances in four of their last ten" is a fact; "so they will again" is not supported.

The same test was run on what opponents did differently when a team failed to
win. The correlation between half-seasons was 0.00 for shots, 0.02 for shots on
target, -0.04 for corners and 0.01 for fouls (n = 156). So "what beat them" is told
as history and never becomes a plan point.

## How each number is worked out

- **Season to date.** Ratings use every league match this season before the
  fixture's date. Nothing from that day or later is read.
- **Per match.** The average over matches where the cell is not blank. Shares such as
  goals per shot are total over total. A team needs 5 matches with the number.
- **Rank.** 1 is best *for that team*: most shots taken, fewest shots allowed, fewest
  fouls committed. Teams that show the same rounded number share a rank.
- **Strong, average, weak.** The top, middle and bottom third of the league.
- **After half-time.** Full-time goals minus half-time goals.

## The verdict on a match

The first rule that fits wins. xG is rounded to one decimal first, as in the text,
so a verdict cannot disagree with the numbers beside it.

1. A red card, if the team did not win. The files don't give the minute.
2. A half-time lead that did not become a win, or a win from behind at half-time.
3. A draw from two or more goals down at half-time.
4. Otherwise the chances. A gap of 0.5 xG means one side deserved more. A lot or a
   little means 1.2 or 0.8 times the league average. Finishing is blamed when
   goals and xG differ by 0.75 or more.

So a win can be lucky, a defeat can be undeserved, and a 3-0 win is never wasteful.
Without xG, the verdict says only the result.

## Recurring problems

Each problem is a yes or no question asked of the last 10 matches, such as "were
they behind at half-time?". It is reported if it happened at least 3 times (2 for
red cards and lost leads), at least 1.25 times as often as for the average team in
the league, and cost points. Two problems that are mostly the same matches count as
one. The order is by points dropped. Some teams have none.

## What beat them

Opponents' averages in the matches the team failed to win, against those it won.
The biggest difference is reported, measured in standard deviations between
matches, if it is at least 0.5. Opponents often shoot *less* in the matches a team
fails to win: sides that are behind push forward, so the score can cause the shots.

## The plan

Each point sets one team's attack against the other's defence in one number:
chances (xG, shots on target or shots), corners, or goals after half-time. Both
sides' levels pick the rule. For example, a weak defence against a strong attack
gives "Cut off the chances". Average against average says nothing, so it gives no point.

- **Order.** Each rank's distance from the middle of the league, times "matters". Then add
  the two sides. At most three are kept (two where every rank rests on a few Champions League matches), one per kind and end of the pitch. One of them is about what works for
  the team itself (next section), and it comes first for a side that isn't the favourite. Such a side gets at most two points
  about its own troubles.
- **If shots and chances disagree** (one strong, one weak), only xG is used.
- **At least two.** If too few rules fit, the best remaining number is used, and the
  text says it is a small one.
- **The last sentence** of a point that isn't about our own strength ties it to real matches: a recurring problem if one
  belongs there, else how often our own trouble has shown lately, else a recent example.
  It adds to a point that the ratings already support and never creates one.

`basis` says what a point rests on: "our strength", "our best measure", "our results", "their weakness" or "our problem". "Our problem" includes a strong opponent facing
an average side: the difficulty is ours to solve.

A duel's edge goes to the better rank, unless the two are within 15% of a league.

## Something to build on

Every team gets at least one point about itself, so that an outsider's plan is not only about surviving.

1. **A strength**: a measure in the top third of its league. With several, the one where our rank is high and the
   opponent's matching rank is low. A strength at making or preventing chances that doesn't fit how the rest of the page rates that
   end of the team (see "One story per match") is used only if there is no other.
2. **Else its best measure**: the one with its own highest rank, on this list: chances, shots, shots on target and corners at both
   ends, goals before half-time, goals after it at both ends. Goals replace chances where there is no xG. It is called "average" (middle
   third) or "low" (bottom third), always with the rank, and never a strength.
3. If even that is low, the text says once that there is little to build on.

**What the wins had in common.** A team without a league strength starts with this instead of a rank, if there is something to tell. An
outsider with a strength gets it second, when it has no result against a stronger side.

- With at least 3 wins: what the team did better in them than in its average match, by the test described below.
- Otherwise its clean sheets, from 3 in the last ten matches.

Then comes the opponent's matching number. This point is history: it says what was the case in those matches, not why they were won, and it
chooses neither the approach nor an instruction.

**When goals were scored steers nothing.** The share of a team's goals that came after half-time does not repeat between half-seasons (-0.06,
n = 160), and 56-57% is normal. "Stay in it, then go late" therefore needs a rating: a strong attack after
half-time, or an opponent that is weak then.

"The aim is a match nearer 13.9 than 18.1" compares the two teams' usual numbers. It appears only if ours is better by 20% or more, and never for goals, which come in whole numbers.

**Results against clearly stronger sides.** The rule, fixed before any plan used it:

- Before each match day, the teams of a league are ranked by **xG created minus xG allowed per match** (goals where the league has no xG),
  using only matches **before** that day. A team needs 5 matches, and the league 10 such teams.
- An opponent was **clearly stronger** if its rank was better than ours by **at least one third of the number of ranked teams**
  (7 places of 20).
- So the first weeks count for nothing, and it doesn't matter who was at home.

Wins and draws from those matches are told, with their date and score, to an outsider, or to a side whose present opponent is clearly
stronger by the same rule. Then comes what was different from the team's own average match this season, among xG, shots,
shots on target and corners at both ends. After one match, a number must be 1 standard deviation away. After several, at least
three quarters of them must differ in the same direction, by 0.5 on average. Only what the team did **better** counts: more of
its own, or less for the opponent. The number that differs most is told, and corners only if chances and shots say nothing.
A single match with nothing better, but at least 0.5 xG fewer than the opponent, is described as one in which the team was
outplayed. Otherwise the score stands alone.
Fewer than 5 such matches are called weak evidence. This is history: the text never says that it caused the result.

An outsider without a strength that took nothing from stronger sides is told so after its best measure, from 2 such matches.

## Players

A job is named with the men who hold it in our predicted eleven: full-backs or wing-backs, centre-backs, central
midfielders, wide men, the man behind the striker, strikers. It comes only from the line and the slot in `lineups.json`, so nothing is
said about skill, form or speed. The opponent's players are named in the same way. Surnames are shortened as on the board.

- "(a doubt)" follows a player with an injury doubt, with the next in line if the lineup data names one.
- "(if he starts)" follows a player who started fewer than half of the recent matches.
- If the players don't fit the formation, or there is no lineup, only the job is named.

## The tactics card

The plan says what the numbers show. The card says what a coach might do about it.
Each instruction has two halves, and they are different kinds of statement:

- **`do` is football judgement.** No file says how deep to defend. The step from
  "they create the most chances in the league" to "defend in two tight lines" is
  ours, and it has not been tested.
- **`because` and `evidence` are facts** from the results or our own forecast.
  Nothing says that a team already presses, crosses or plays long.

**Two facts for every instruction.** Without the ball, with the ball, at corners and after half-time, `because` joins one number of the
team's own to the opponent's number that meets it, such as shots allowed and shots taken. If a team's best number is about shots,
it takes the place of xG at that end, provided it agrees with the one classification below.

**The plan comes first.** The strength or best measure that a plan builds on returns in the instruction for its phase: in `because`, in
what to do, and on the board. An outsider that scores early attacks early and then drops back; one that wins corners prepares its own,
even if it also has to defend some. Counts such as wasted chances
step aside for it. A card has room for corners or the first half, so the point that stands first in the plan decides.

**When the forecast doubts it.** The plan and `because` both say so if a strong or average attack is expected to score 1.1 or fewer,
or a strong or average defence to concede 1.6 or more. An opponent is called a good side to use a strength against only in the lower
half of its league for the number that meets ours, and never when the forecast doubts us. A good number from the wins is "within reach"
if the opponent's usual number allows it (5% either way counts as level) and the forecast doesn't speak against it, else harder.

`kind` is "measured" if every part of the reason is a rating that passed the repeatability test, and
"judgement" if a part of it is a count from recent matches, such as leads lost, or the forecast.

**Choosing the approach.** The forecast says who has to take risks: a side at least 10
points more likely to win than its opponent is the favourite. The ratings then say
where. An underdog with a weak defence gets "Protect the box first"; a favourite facing a
weak attack gets "Pin them back". `choose_approach()` is the whole decision.

**When the forecast and a rank disagree**, the forecast wins, because it is about this
opponent. A weak attack expected to score 1.3 or more counts as average, as does a strong
one expected to score 1.1 or fewer. At 2.2 or more it counts as strong, and at 0.9 or
fewer as weak.

**One story per match.** Each team has one classification (`Side` in `side.py`), and
the plan, tactics, teaser and headline all use it. Shots that disagree with it are
not used in the plan. Statements about how many goals to expect share the same limits. So
one team can't be told that a comeback is likely while the other hears that the opponent will
hardly score. `tests/consistency.py` looks for such pairs over random teams
and forecasts, and can check the real file.

**Formations.** If `lineups.json` has a predicted formation, the wording fits it: "two
banks of four" only with four at the back, wing-backs with three or five. Without
one, no shape is named.

**Phases.** Without the ball, with the ball, after half-time, if ahead and if behind are
always there. Corners or the first half joins them if there is something to say. In each phase, the
first rule that fits is used. The two teams never get the same sentence.

**Wording.** Each rule has several ways to say the same thing, and the one the page has used least is taken. The aim is no sentence
in more than 5 team plans, or in more than 8 if only names differ. `tests/consistency.py` counts them. It also checks that each main reason names both
teams, that no average number is called a strength, and that players are named for the place they hold.

**The board** is for the pitch drawing: `line` is how far up the back line stands (0 is
the team's own goal; 15 deep, 35 normal, 55 high), `length` runs from there to the furthest forward, `width` goes from
narrow (40) to wide (80), and `forward` is how many players go beyond halfway. These
are **our suggestion, not measured positions**. Each comes from the rule that chose the
instruction, not from its text. The two teams' boards are then fitted
together: one team's back line limits the other's forwards, as offside does, and
there must be room between the two lines.

## The teaser

Something that went wrong lately, what the other side can do about it, and what
stays open, in 220 to 340 characters. Striking facts come first, such as a lost
two-goal lead in the last six matches. A sentence, answer or ending that other matches on the page
already use counts against a version, so the page does not repeat itself. The
first and last parts are facts or our forecast; the middle one is judgement.

## Champions League teams without league statistics

For teams such as Bodo/Glimt or LASK, no file has shots or xG. Both sides of such a match are then rated on
this season's Champions League matches from football-data.org: goals and
half-time goals of all 36 teams, so ranks are "of 36". That is only 6 matches each by
December, and the text says so. Repeatability was measured on leagues, not here.

A team that does have league statistics keeps its league matches for the verdicts and
problems, because they say much more. `last_matches_label` says which matches are
shown. This needs `FOOTBALL_DATA_KEY`; without it these fixtures go to `left_out`.

## What this cannot tell you

- Where, how or by whom chances came. There are no locations, players or pressing.
- Why a team did well against a stronger side. The files show what was different, not what made the difference.
- Whether advice works, in the plan or on the card. A repeatable number describes a team; that acting on it
  changes a result has not been tested.
- How strong the opponents so far were, or who was at home. Averages mix them.
- How leagues compare. In the Champions League, each rank is within a team's own
  league, and the text says so.

## Marking the plans

    python3 -m footy.plan_ledger

`ledger/plans.jsonl` keeps the plan of every match as it stood one to three days before. The first one saved
stays, and git shows when it was written. A match that moves to another day gets a new plan.

**What can be marked.** No team followed our advice, so we can't know if it would have worked. We can check
whether the numbers behind it pointed the right way. A point that sets one team's attack against the other's defence expects
a number: the attack's average plus the defence's, minus the league's. The rules:

- Expected at least 10% above the league average means "more than usual", 10% below means "fewer". Anything
  between is written down as "average" and not marked.
- It came true if the match ended on that side of the league average.
- Only the numbers are marked, not the wording. The two can disagree: a point may call a weak defence the way in
  while the attack is so weak that the numbers still expect fewer shots than usual.
- Both teams' plans often use the same number. It counts once per match.
- Points with one number, results as history and the "if ahead" advice are saved but not marked. Champions
  League results have goals only, so little can be marked there.

`ledger/plan_marks.csv` has one line per number, and the job prints the share that came true beside the best
single guess ("always more" or "always fewer").

**A trial on matches already played** (26 December 2026): plans remade from what was known before each of 1,018 matches in
11 leagues since 9 September, with a simple stand-in for the forecast.

| Number | Came true | Same guess every time |
|---|---|---|
| Expected goals | 67% of 641 | 54% |
| Shots | 68% of 360 | 50% |
| Shots on target | 64% of 344 | 53% |
| Corners | 61% of 646 | 56% |
| Goals after half-time | 55% of 811 | 51% |
| **All** | **62% of 2,802** | **53%**, with the best guess for each kind |

So the numbers behind the points about chances and shots say something about the next match. Those about goals after half-time say little.
