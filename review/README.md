# How this branch was reviewed

**Status: not passed. Do not merge or publish yet.** No further repair round was run.

| File | What it is |
|---|---|
| `criteria.md` | The nine acceptance criteria the verifier uses, with the settled readings |
| `evals.md` | The seven evals the judge scores |
| `checks/` | The verifier's checks; `run.sh` runs them all |
| `test.sh` | The project's own tests, run beside the checks |
| `base` | The commit the work started from; the judge reads `base..HEAD` |

`tests/consistency.py` is also part of the review: `python3 tests/consistency.py site/data/gameplans.json`.

## Pass rules
- **Verifier:** PASS or FAIL per criterion, from commands it ran itself. A check that is wrong is reported, not quietly loosened.
- **Judge:** each eval gets 0 (not met), 1 (partly) or 2 (met), with evidence. PASS needs a 2 on every `must` and at least 80% of the total. A serious bug, security problem or scope creep fails it too.

## Last results
- **Verifier, at e1d64c7: FAIL on criterion 5 only.** Nottingham Forest v Fulham and v Hull say the forecast doubts a strength that it supports: `agrees()` in `footy/side.py` treats any difference in level as doubt. Criteria 1-4 and 6-8 pass; 9 passes as far as it was run.
- Also reported there, as minor: for Santander and Sabah, "their best number" can be read as the opponent's (`footy/approach.py`). `balance_checks.py` fails on Santander's.
- Not verified at e1d64c7: the back, favourites and site checks (they passed at 56fe02b), the daily job, Python 3.12, and Greek and Portuguese ranks on newer results.
- **Judge, at 56fe02b: FAIL, 10 of 14.** Its required fixes went into fd7ef4a and e1d64c7. The judge has not scored those commits.

## The checks do not run from a fresh clone
They need `checks/data/`: frozen results, fixtures, lineups and injuries from the data providers, and the plans from before this work. Raw provider answers never go in this public repository, so that folder is left out. They also read `site/data/gameplans.json` and `lineups.json`, which the build makes and git ignores.
With the data folder in place: `bash review/checks/run.sh`. `PROJECT_ROOT=...` checks another tree.
`balance_proof.py` and `rules_proof.py` plant bugs to prove that the checks catch them; they are not part of `run.sh`.
