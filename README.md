# Arbiter: a game plan for both sides of every match

For every upcoming Premier League, La Liga and Champions League match: what went
wrong in each team's last ten, what each side should do about it against this
opponent, who should play and who is injured, next to the chance of each result
and, inside each match, the likely score. Site: https://arbiter-football.vercel.app/

The forecast is a Dixon-Coles goals model, compared in backtests with a simple
baseline (and once, in December 2026, with the bookmakers). The tactics follow
rules written in plain Python from measured numbers; turning them into advice is
judgement, and the site says so. Everything runs on free data and costs nothing.

## Run it

Needs Python 3.10 or newer.

```sh
python3 -m pip install -r requirements.txt
python3 -m footy.build              # forecasts
python3 -m footy.collect_lineups    # lineups, injuries and cup matches; needs free keys, see below
python3 -m footy.lineups            # who should play
python3 -m footy.standings          # league tables; needs a free key, see below
python3 -m footy.schedule           # the whole season's matches, cups included; same key
python3 -m footy.gameplan           # what went wrong lately, and tactics
python3 -m footy.pack               # splits the data into one small file per page
python3 -m http.server -d site      # then open http://localhost:8000
```

Only `build` and `pack` are essential. Without the others the pages say what is missing.

The site is plain HTML, CSS and JavaScript modules in `site/`, without a build
step: `start.js` draws the starting page (`opening.js` picks its matches, `onestep.js` makes one scroll one match), `scene.js` holds the picture that every page has
(`glass.js` draws the liquid glass, `lib/` holds the animation libraries), `home.js` and `match.js` draw all matches
by league and one match, `table.js`, `team.js` and
`past.js` those for the tables, a team's season and a match that is over, `board.js` the moving tactics
board, `charts.js` the last ten, the score map and the side-by-side numbers,
`tabs.js` the tabs on a phone, `picker.js` the choice of favourite teams
(`favourites.js` remembers it in the visitor's browser), and `format.js` holds the
logic without a page (dates, rounding, colours), which is what the tests cover.
`return.js` brings a visitor back to the same place in the list, and `rescue.js`
reloads a page once if one of its files got lost on the way.
`DESIGN.md` explains the look.

How each part works: `docs/gameplan.md`, `docs/lineups.md` and `docs/experiments.md`.

Build options:

- `--today 2026-12-22` uses only results from before that date (default: today, UTC)
- `--days 14` sets how many days of fixtures to list
- `--out FILE` writes somewhere else
- `--record` saves predictions 1–3 days ahead to the ledger (off by default)
- `--ledger PATH` sets the ledger CSV path (default: `ledger/predictions.csv`)

If a source or existing ledger can't be read or is damaged, the build prints one line, exits with an error and leaves existing files as they were. To work offline, set `FOOTY_RESULTS_URL` to a path such as `/my/folder/{season}_{league}.csv` (files with football-data.co.uk's column names), and `FOOTY_FIXTURES_URL` to one such as `/my/folder/{season}_{file}.json`.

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
   sums over parts of it. Expected goals are its averages. The likely
   score is the largest cell among those that give the likeliest result, because the
   single largest cell is often 1-1 even when a win is likelier than a draw.
7. **The last ten matches move it a little.** Goals in each team's last ten are
   compared with what the model expected in those matches. Bigger nudges made past
   forecasts worse (`docs/experiments.md`, section 7).
8. **In the leagues it also learns from shots on target.** They are more common than
   goals, so they show sooner how well a team plays. In step 5 the goals are mixed
   with 40% of what the shots usually bring, and each team's last 20 matches of
   shots move the averages a little (section 8). Only this season's matches have shots;
   older ones, and the Champions League, use goals only (section 9).

## Form and head-to-heads

Each fixture in the output includes both teams' recent league matches across
seasons and their latest head-to-head meetings (`footy/form.py`). These are for
display. The model already weights every past result by age, and uses recent
matches only for the small adjustments above.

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

`.github/workflows/daily.yml` runs the tests, makes the forecasts, commits new
ones to `ledger/predictions.csv`, downloads lineups and injuries, builds the
plans and publishes `site/` to Vercel every day. It is scheduled for 06:17 UTC
(11:47 IST), but GitHub often starts it hours later.
If lineups or plans fail, the forecasts are still published. If the forecasts
fail, the site stays as it was. To turn it on:

1. Create a GitHub repository and push this project.
2. Create a [Vercel access token](https://vercel.com/account/tokens) for your team
   with **All Projects**, and save it as the secret `VERCEL_TOKEN`. The first run
   creates the Vercel project `arbiter-football`. When the token expires, the
   **vercel** job fails until you save a new one.
   Don't import the repository into Vercel: it has no built site in it. `vercel.json`
   turns off Vercel's own builds in case it is imported.
3. Open the **Actions** tab and run the **Daily predictions** workflow once by
   hand (`workflow_dispatch`) to publish right away.

While the repository is public, the same site also goes to GitHub Pages. That part
skips itself once the repository is private, because GitHub's free plan has no
Pages for private repositories.

The data uses three more secrets (**Settings > Secrets and variables > Actions**), all free:
`FOOTBALL_DATA_KEY` (football-data.org: fixtures, league tables, this season's results
and the Champions League), `HIGHLIGHTLY_KEY` (Premier League and La Liga lineups, shots
and xG, and the cups) and `API_FOOTBALL_KEY` (Champions League lineups and injuries). The first one is
required: without it the job stops and the site stays as it was. Without one of the
others, only that part is left out (without Highlightly the forecasts also learn from goals only).
Highlightly and API-Football each allow 100 requests a day, shared between this
job and your computer, so don't also run the collector at home every day.

## How the backtest avoids using the future

The code is in `footy/backtest.py`. It is a walk-forward backtest: it moves through
time the way a real forecaster would. For each match date since August 2024, it
refits the model on results from before that date, predicts that day's matches,
then moves on. Matches on the same day never inform each other.

The settings (half-life, regularisation strength and promoted teams' starting
value) are a quieter way to leak the future. They were chosen on 2021/22 to
2023/24 only, before the backtest period begins. `python3 -m footy.backtest`
repeats that search in a couple of minutes, without shots, from results files of your
own (see `FOOTY_RESULTS_URL` above).

Ideas added later, such as shots on target, had their own settings chosen on seasons
before August 2024, but several ideas were compared on the backtest matches before one
was kept. So the results below may look slightly better than the model really is. The
live track record is the clean test.

Three forecasts are scored on exactly the same matches:

- **Model:** the one above. It never sees any odds.
- **Bookmaker** (only with files of your own that have odds): average closing odds. 1/odds gives a chance, but the three add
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

Measured on 30 December 2026, on results up to 21 December. The results
still came with odds, and with shots for every season. The sources used since have no odds
and only this season's shots, so the site now compares the model with the baseline only,
and its own backtest of the seasons before this one is without shots.

**Premier League**, 920 matches, 16 August 2024 to 21 December 2026

| | Accuracy | Brier | Log loss |
|---|---|---|---|
| Model | 50.8% | 0.6005 | 1.0030 |
| Bookmaker | 51.6% | 0.5963 | 0.9964 |
| Baseline | 42.0% | 0.6570 | 1.0845 |

**La Liga**, 932 matches, 15 August 2024 to 21 December 2026

| | Accuracy | Brier | Log loss |
|---|---|---|---|
| Model | 52.8% | 0.5739 | 0.9680 |
| Bookmaker | 55.3% | 0.5599 | 0.9472 |
| Baseline | 45.8% | 0.6430 | 1.0646 |

**The model clearly beats the baseline and loses to the bookmaker** on every
metric in both leagues. That is expected: closing odds include team news and a
great deal of betting money. Don't use this model to bet.

## Limits

- It only sees final scores and shots on target. It knows nothing about lineups, injuries,
  suspensions, transfers, new managers, rest days or how much a match matters.
- The likeliest exact score is usually wrong. It often has only a 10-15% chance,
  and it can be 1-1 even when one side is the favourite to win.
- Promoted teams are guesswork for the first few weeks of a season.
- Home advantage is one number for the whole league.
- The seasons used to choose the settings include results from when stadiums
  were empty during the pandemic.

## Data

Results and match numbers come through `footy/results.py`, from sources chosen because their
terms allow a public website (lineups and injuries: see `docs/lineups.md`):

- This season's results and fixtures: [football-data.org](https://www.football-data.org/).
- Past seasons: [openfootball](https://github.com/openfootball/football.json), public
  domain. It is updated by volunteers, so a rescheduled match can show its old
  date for a while. That is why it is not used for this season.
- Shots, corners, fouls and expected goals (Premier League and La Liga):
  [Highlightly](https://highlightly.net/). One request per match, 100 a day. If fewer
  than 80% of a league's matches have them, the forecasts and plans use goals only.
- Cups on the team pages (FA Cup, Carabao Cup, Copa del Rey, Europa League, Conference
  League, Community Shield, Spanish Super Cup): Highlightly, with the lineups' key and at
  most 10 requests a day (`footy/cups.py`). They are listed without a forecast or analysis.

Until December 2026 results, shots and odds came from football-data.co.uk, whose files
are meant for private use. The repeatability test in `docs/gameplan.md` was made with them.

The model:

- Method: M. Dixon and S. Coles, "Modelling Association Football Scores and
  Inefficiencies in the Football Betting Market", *Applied Statistics*, 1997.

## Fixture dates

With a free [football-data.org](https://www.football-data.org/) key, saved as
`FOOTBALL_DATA_KEY` in `~/.config/matchday/env` and as a repository secret,
fixtures get up-to-date days and kickoff times, and results are current. Without it
both come from openfootball: some days are provisional, and this season's results can be months old.

## Champions League

`footy/europe.py` fits one model to seven domestic leagues and the Champions League
together. Each team's strength is its league's strength plus how it compares
within that league; matches between leagues show how strong each league is. On
486 matches since September 2024 its log loss was 0.925, against 1.012 for a
baseline that always gives the usual home/draw/away shares. `python3 -m
footy.europe` repeats the test. There are no free bookmaker odds to compare with.

Teams without free domestic results (such as Galatasaray and Slavia Prague) are
judged on their European matches only, and the site says so. It needs the
football-data.org key (see "Fixture dates"); without it, a local build shows just the two leagues, and the daily job stops.

## Lineups and injuries

Lineups come from [Highlightly](https://highlightly.net/) and, for Champions
League teams outside England and Spain, [API-Football](https://www.api-football.com/),
which also has the injury lists. [TheSportsDB](https://www.thesportsdb.com/) says
which match has which number. Save the keys in `~/.config/matchday/env`. Raw
answers stay in `api_cache/`, which is never committed.
