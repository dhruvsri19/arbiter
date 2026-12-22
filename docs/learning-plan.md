# Learning plan: understand what we built

Work from top to bottom. A step is done when you can do its **check** without
looking. Write the answers in your own words: they are your interview answers.

## 1. The score model

- [ ] Write `poisson` and `match_probabilities` in `step2_poisson.py` without opening `footy/model.py`.
- [ ] Run `python3 step1_explore.py` and explain each number it prints.
- [ ] Read the top of `footy/model.py` down to `decay_weights`, then `score_grid`.
- [ ] Experiment: set `HALF_LIFE_DAYS` to 90, build with `--out /tmp/test.json`, and compare. Then undo it with `git checkout footy/model.py`.

**Check:** On paper, get the chance of 0-0 when the averages are 1.5 and 1.2.
Then explain what attack, defence, home advantage and rho each do.

## 2. Measuring it honestly

- [ ] Read `walk_forward` and `metrics` in `footy/backtest.py`.
- [ ] Work out the Brier score by hand for a 50/30/20 forecast when the home team wins (answer: 0.38).
- [ ] Break it on purpose: change `matches["date"] < date` to `<=` in `walk_forward`, run the tests, see what fails, then undo it.

**Check:** Why can the backtest not see the future? Why were the settings tuned
only on seasons before 2024/25? Why does losing to the bookmakers not mean the
model is useless?

## 3. From data to website

- [ ] Follow one match through `data.py`, `footy/fixtures.py`, `footy/build.py`, `site/data/predictions.json`, `site/home.js` and `site/match.js`.
- [ ] Read `footy/ledger.py`: what stops a saved prediction being changed?
- [ ] Change one sentence on the site yourself and commit it.

**Check:** What happens if a data source is down halfway through a build?

## 4. The match report

- [ ] Open the report page beside `docs/match-report.md` and find where each number comes from.
- [ ] Pick one insight in `footy/report.py` and argue against it: how many matches is it based on, and what else could explain it?
- [ ] Watch the highlights of Barcelona 4-3 Real Madrid (11 May 2025). What did the report get right, and what did it miss?

**Check:** Why can we not say that a substitution caused the goals after it? Why
is "same lineup as last match" the right thing to compare our lineup guess with?

## 5. Engineering around it

- [ ] Read one test in `tests/test_backtest.py` and one in `tests/test_ledger.py`, and say what bug each would catch.
- [ ] Read `.github/workflows/daily.yml` line by line.
- [ ] Run `git log --oneline --graph` and retell how the project was built.

**Check:** Explain the whole system in two minutes, without notes.

## Interview questions to practise

1. Why Poisson, and what does Dixon-Coles fix?
2. How do you know no future data leaked in?
3. What is a Brier score, and why not use accuracy alone?
4. Where does your model lose to the bookmakers, and why?
5. Your lineup method only ties with the simple baseline. What would you try next?
6. Which parts did AI write, and how did you check them?
7. Where does the data come from, and are you allowed to use it?
8. What would break first with 100 times the traffic?
