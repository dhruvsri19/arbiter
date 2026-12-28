# How this branch was reviewed

**Status: passed on 26 December 2026.** Not published yet: the owner looks at it first.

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
- **Judge, at 2f52209: PASS, 14 of 14.** Two earlier passes the same day failed (12 and 13 of 14) on conclusions that didn't follow
  from the number beside them, such as an opponent's 1.6 xG making "under 1.1" look within reach. `tests/consistency.py` now looks for those.
- **Checks on the frozen matches at 2f52209:** plan 37, balance 26, synth 11 and static 8 all pass. `consistency.py` finds 0 problems in 63 matches.
- **Browser checks:** site 124 pass at 2f52209. At 1cf4ec9, a few sentences earlier, back 38 pass and favourites 90 of 91, see below.
- **Daily job:** its steps ran to the end at 1cf4ec9, on Python 3.13. The project tests also pass on 3.12, which the job uses.
- Score 10 and stage 6 passed at 76ab9b8. Lineup 16 passed on e1d64c7, whose lineup code is the same.

Known exceptions, neither caused by this work:
- Favourites: in Chromium 1243 the "Search teams" hint is cut off on screens 320 px wide or less. The pages in `site/` are unchanged by this branch.
- `pack_checks` W1 wants a lineup for all 63 matches. The machine of this run had only part of the saved lineup answers, so it found 40.

The browser checks were written before the starting page (28 December 2026). Where they open `index.html` without a
league, or expect a new visitor to be asked for teams at once, they describe the older site.

Open for the owner: Santander and Crystal Palace concede the most corners in their leagues but get no corner instruction when the
first-half one takes its place on the card.

## The checks do not run from a fresh clone
They need `checks/data/`: frozen results, fixtures, lineups and injuries from the data providers, and the plans from before this work. Raw provider answers never go in this public repository, so that folder is left out. They also read `site/data/gameplans.json` and `lineups.json`, which the build makes and git ignores.
With the data folder in place: `bash review/checks/run.sh`. `PROJECT_ROOT=...` checks another tree.
`balance_proof.py` and `rules_proof.py` plant bugs to prove that the checks catch them; they are not part of `run.sh`.
