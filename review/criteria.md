# Acceptance criteria: balanced tactics

What the verifier checks. Written before the code. Text as used, from the plan.

1. Balance: in every plan the main instructions (without the ball, with the ball, after half-time, corners when present) each rest on one fact about the team itself AND one about the opponent, wherever both are known. Over all matches, reasons about the own team and about the opponent are each between 40% and 60%, for outsiders and favourites alike.
2. Something to build on: every team with enough matches has at least one point about what works for IT: a league strength if it has one, else what it does best relative to its own other measures, else what its best results had in common. If the numbers offer nothing, the plan says so in plain words. Never call an average or weak number a strength: say "their best measure", "average", with the rank.
3. Results against stronger sides: where a team took points off opponents rated clearly above it (rule and threshold fixed beforehand from the ratings known at the time, never from later results), say how: who, when, score and what stood out in that match against the team's own normal match. Fewer than 5 such matches is weak evidence and is called that. No cause is claimed that the data cannot show.
4. Players: where an instruction is a job for a position, name the player or players in our predicted eleven who hold it. Only from the lineup data (position, line, slot, starts, doubt). No claim about a player's skill, form, goals or speed. A doubtful player is named as doubtful, with the alternative if known. No lineup: no names, and nothing breaks.
5. Every number and claim is true of the data; tests/consistency.py finds 0 contradictions, extended for the new kinds of claims; plan, instructions, board, headline and question still agree with each other and with the forecast.
6. The advice is specific to this opponent: the same team gets clearly different advice against different opponents. No sentence appears in more than a few of the 126 plans.
7. Length: not longer on the page than now by more than 15%; same structure (phases, "do", "because", "evidence", "kind", "board"), so the site needs no change beyond small ones. Words stay plain, no jargon added.
8. The rules for what may drive advice still hold: measures that repeat (see MEASURES in footy/ratings.py), weak evidence named as weak. docs/gameplan.md describes the new rules.
9. The daily job works with it, no new requests, no new dependencies, Python 3.12; all earlier tests and checks pass.

## Readings settled before verification
The verifier proposed readings while writing the checks; these were confirmed and sent to the coder.

1. Balance: the own fact and the opponent's fact must both stand in `because` of each main instruction (without the ball, with the ball, after half-time, corners), wherever both are known. `evidence` alone does not count. An own weakness is a fact about the own team, but criterion 2 still asks for something that works.
2. A team that has a measure in the best third of its league must be told about at least one of them.
4. Every team with a predicted lineup has at least one player named, and most instructions that are a job for one position name its holder. Position words and names belong in `do`; `because` stays about facts.
6. "More than a few" means: no sentence in more than 5 of the 126 plans, also when only the club or player names differ in up to 8.

The rule for a "stronger side" is in `docs/gameplan.md`; it may only use what was known before that match. The verifier recalculates by that documented rule, and fails it only if it looks ahead, is not followed by the code, or is unreasonable. Its own Elo and points measure is a sanity check, printed as a note.
Length (criterion 7) is checked as at most +15% per third of teams and +30% for one match.

## Added later
- Round 2: older rules that steer without a repeatable measure (wasted chances, many shots but few chances, first-half deficits, leads and comebacks) are accepted as they were, if marked "judgement" and not stated as certain.
- After the judge: a strength or best measure that a plan builds on must return in the instruction for its phase, and on the board; no claims about "waiting"; no "nearer X than Y" for goals; singular and plural right beside player names.
