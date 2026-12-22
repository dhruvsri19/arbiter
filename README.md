# Arbiter: football predictions

Win, draw and loss chances for upcoming Premier League, La Liga and Champions
League matches, from a Dixon-Coles goals model. Backtests compare it with the
bookmakers, or with a simple baseline where there are no free odds, and a small
website shows both.

## Run it

Needs Python 3.10 or newer.

```sh
python3 -m pip install -r requirements.txt
python3 -m footy.build              # writes site/data/predictions.json
python3 -m http.server -d site      # then open http://localhost:8000
```

Build options:

- `--today 2026-12-22` uses only results from before that date (default: today, UTC)
- `--days 14` sets how many days of fixtures to list
- `--out FILE` writes somewhere else
- `--record` saves predictions 1–3 days ahead to the ledger (off by default)
- `--ledger PATH` sets the ledger CSV path (default: `ledger/predictions.csv`)

If a source or existing ledger can't be read or is damaged, the build prints one line, exits with an error and leaves existing files as they were. To work offline, set `FOOTY_RESULTS_URL` to a path such as `/my/folder/{season}_{league}.csv`, and `FOOTY_FIXTURES_URL` to one such as `/my/folder/{season}_{file}.json`.

See `docs/match-report.md` for an example match report, and `footy/mcp_server.py` for connecting AI assistants.

Tests:

```sh
python3 -m pytest
node --test tests/*.mjs
```

## How the model works

The code is in `footy/model.py`.

1. **Every team gets an attack and a defence number.** 0 is average and higher
   is better. There is also one home advantage and one base scoring rate for
   the league.
2. **These give the average goals for each side:**

   ```
   home average = exp(base + home advantage + home attack - away defence)
   away average = exp(base + away attack - home defence)
   ```

   `exp` keeps the averages positive.
3. **Poisson turns an average into chances** of 0, 1, 2, ... goals. Multiplying
   the two teams' chances fills a grid with the probability of every score.
4. **The Dixon-Coles correction adjusts four scores:** 0-0, 1-0, 0-1 and 1-1.
   Plain Poisson treats the two teams' goals as independent, which gives too few
   low draws. One number, rho, sets the size of the correction.
5. **The numbers are fitted by maximum likelihood:** we look for the values that
   make the real past scores most probable. Two things are added:
   - *Time decay.* A match from a year ago counts half as much as one today.
   - *Regularisation.* Moving a team's numbers away from a starting value costs
     something, so a few odd results can't produce extreme strengths. Most teams
     start at 0. Newly promoted teams start at -0.3 for both attack and defence,
     because they are usually weaker than average, and then their results take over.
6. **Everything shown comes from the same grid.** Home win, draw and away win are
   sums over parts of it. Expected goals are its averages, and the likeliest
   score is its largest cell.

## Form and head-to-heads

Each fixture in the output includes both teams' recent league matches across
seasons and their latest head-to-head meetings (`footy/form.py`). These are for
display only: the model does not feed them in as separate numbers, because its
time decay already weights every past result smoothly by age.

## The prediction ledger

A backtest shows how the model would have done in the past, whereas the ledger
(`footy/ledger.py`, saved to `ledger/predictions.csv`) proves what the model
actually predicted before kickoff. When `--record` is passed, fixtures 1 to 3
days ahead are appended to the CSV and later scored against real results in
each league's `track_record`.

The **first prediction wins**: existing rows are never edited, reordered or
deleted, and their bytes stay untouched on disk. The git history,
where each day's new rows are committed, is the evidence that forecasts were not
changed after the result came in. Without `--record`,
the ledger is read for scoring only and never written.

## Daily GitHub workflow

`.github/workflows/daily.yml` runs the tests, builds `site/data/predictions.json`
with `--record`, commits `ledger/predictions.csv` when new predictions are
added, and deploys `site/` to GitHub Pages every day at 06:17 UTC. To turn it on:

1. Create a GitHub repository and push this project.
2. In **Settings > Pages > Source**, choose **GitHub Actions**.
3. Open the **Actions** tab and run the **Daily predictions** workflow once by
   hand (`workflow_dispatch`) to publish right away.

The example match report is not published this way: it needs the downloaded
API-Football data, which stays on your computer. On the public site its page
says the report has not been built yet, and the main page hides its link.

## How the backtest avoids using the future

The code is in `footy/backtest.py`. It is a walk-forward backtest: it moves through
time the way a real forecaster would. For each match date since August 2024, it
refits the model on results from before that date, predicts that day's matches,
then moves on. Matches on the same day never inform each other.

The settings (half-life, regularisation strength and promoted teams' starting
value) are a quieter way to leak the future. They were chosen on 2021/22 to
2023/24 only, before the backtest period begins. `python3 -m footy.backtest`
repeats that search in a couple of minutes.

Three forecasts are scored on exactly the same matches:

- **Model:** the one above. It never sees any odds.
- **Bookmaker:** average closing odds. 1/odds gives a chance, but the three add
  up to more than 1 because of the bookmaker's margin, so each is divided by the total.
- **Baseline:** how often home wins, draws and away wins have happened so far,
  whoever is playing. A useful model has to beat this.

## What the metrics mean

- **Accuracy:** how often the likeliest outcome happened. Higher is better. It
  ignores confidence: 40% and 90% count the same.
- **Brier score:** the squared gap between the forecast and what happened (1 for
  the actual outcome, 0 for the others), added over the three outcomes and
  averaged over matches. Lower is better. 0 is perfect and 2 is the worst. Always
  saying 1/3 each scores 0.667.
- **Log loss:** the average of -ln(probability given to what happened). Lower is
  better. It punishes confident mistakes hard. Always saying 1/3 each scores 1.099.

## Results

Measured on 22 December 2026.

**Premier League**, 920 matches, 16 August 2024 to 21 December 2026

| | Accuracy | Brier | Log loss |
|---|---|---|---|
| Model | 50.0% | 0.6021 | 1.0056 |
| Bookmaker | 51.6% | 0.5963 | 0.9964 |
| Baseline | 42.0% | 0.6570 | 1.0845 |

**La Liga**, 932 matches, 15 August 2024 to 21 December 2026

| | Accuracy | Brier | Log loss |
|---|---|---|---|
| Model | 52.6% | 0.5760 | 0.9711 |
| Bookmaker | 55.3% | 0.5599 | 0.9472 |
| Baseline | 45.8% | 0.6430 | 1.0646 |

**The model clearly beats the baseline and loses to the bookmaker** on every
metric in both leagues. That is expected: closing odds include team news and a
great deal of betting money. Don't use this model to bet.

## Limits

- It only sees final scores. It knows nothing about lineups, injuries,
  suspensions, transfers, new managers, rest days or how much a match matters.
- The likeliest exact score is usually wrong. It often has only a 10-15% chance,
  and it can be 1-1 even when one side is the favourite to win.
- Promoted teams are guesswork for the first few weeks of a season.
- Home advantage is one number for the whole league.
- The seasons used to choose the settings include results from when stadiums
  were empty during the pandemic.

## Data

- Results and odds: [football-data.co.uk](https://www.football-data.co.uk/),
  free to download. Thank you to Joseph Buchdahl, who runs it.
- Fixtures: [openfootball](https://github.com/openfootball/football.json), public
  domain (CC0). It is updated by volunteers, so a rescheduled match can show its
  old date for a while.
- Method: M. Dixon and S. Coles, "Modelling Association Football Scores and
  Inefficiencies in the Football Betting Market", *Applied Statistics*, 1997.

## Fixture dates

With a free [football-data.org](https://www.football-data.org/) key, saved as
`FOOTBALL_DATA_KEY` in `~/.config/matchday/env` and as a repository secret,
fixtures get up-to-date days and kickoff times. Without it, or if it fails, they
come from openfootball, where some days are provisional.

## Champions League

`footy/europe.py` fits one model to 15 domestic leagues and the Champions League
together. Each team's strength is its league's strength plus how it compares
within that league; matches between leagues show how strong each league is. On
486 matches since September 2024 its log loss was 0.921, against 1.012 for a
baseline that always gives the usual home/draw/away shares. `python3 -m
footy.europe` repeats the test. There are no free bookmaker odds to compare with.

Teams without free domestic results (such as Shakhtar and Slavia Prague) are
judged on their European matches only, and the site says so. It needs the
football-data.org key (see "Fixture dates"); without it, the site shows just the two leagues.

## Previews of upcoming matches

```
python3 -m footy.collect_lineups   # this season's lineups, within the free daily limits
python3 -m footy.build             # score predictions
python3 -m footy.gameplan          # what went wrong lately, and tactics for each fixture
python3 -m footy.lineups           # a predicted lineup for each team
python3 -m footy.preview           # season-long lineup and style numbers
```

Lineups come from [Highlightly](https://highlightly.net/)'s free plan (100
requests a day; save the key as `HIGHLIGHTLY_KEY` in `~/.config/matchday/env`).
`footy/highlightly.py` translates its answers so that past reports and previews
share the same counting code. A fixture gets a preview once both teams have at
least 3 downloaded matches. Chance quality (xG) comes from the results files, so it covers every match this
season. Playing style (`footy/style.py`) comes from Highlightly's statistics and
appears once 12 teams have at least 3 matches with them. Both are judged against
the league average.

The daily GitHub workflow does all three steps if the repository has a secret
called `HIGHLIGHTLY_KEY` (**Settings > Secrets and variables > Actions**). Both
places share the same 100 requests a day, so don't also run the collector at home.
