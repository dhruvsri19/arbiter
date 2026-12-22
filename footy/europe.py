"""Champions League predictions: one model across many leagues.

    python3 -m footy.europe     # the test on past seasons

A strong team in a weak league can look as good as a weak team in a strong one.
So each strength has two parts:

    strength = strength of the team's league + how the team compares within it

Domestic matches can only measure the second part: whatever a league's strength
is, it cancels out when two of its teams meet. Champions League matches between
leagues measure the first. Everything is fitted together, with recent matches
counting more, as in footy/model.py.

Champions League results come from football-data.org, domestic ones from
football-data.co.uk.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.sparse import csr_matrix, diags, hstack, vstack

from check_api_football import read_key
from footy.backtest import OUTCOMES, metrics
from footy.model import (HALF_LIFE_DAYS, MIN_TAU, PRIOR_STRENGTH, RHO_LIMIT, TYPICAL_BASE,
                         TYPICAL_HOME_ADVANTAGE, Model, adjust_for_form, at_neutral_ground,
                         decay_weights, form_history, outcome_probabilities, score_grid, tau)

CL = "CL"
OTHER = "other"  # the "league" of teams whose domestic results we don't have
CL_URL = "https://api.football-data.org/v4/competitions/CL/matches?season={year}"
CL_YEARS = [2023, 2024, 2025, 2026]  # the free plan starts at 2023/24
SEASONS = ["2223", "2324", "2425", "2526", "2627"]
MAIN_URL = "https://www.football-data.co.uk/mmz4281/{season}/{league}.csv"
MAIN_LEAGUES = ["E0", "SP1", "I1", "D1", "F1", "N1", "P1", "B1", "T1", "G1", "SC0"]
EXTRA_URL = "https://www.football-data.co.uk/new/{league}.csv"  # one file for all seasons
EXTRA_LEAGUES = ["AUT", "NOR", "DNK", "SWZ"]
FIRST_DAY = "2022-07-01"
DAYS_AHEAD = 35

# Set by judgement, not tuned: there are too few Champions League matches to
# tune on and still have enough left for a fair test.
LEAGUE_PRIOR = 2.0       # weaker than PRIOR_STRENGTH, so leagues can differ more easily
COMPETITION_PRIOR = 5.0  # for each competition's scoring level and home advantage

# football-data.org name -> football-data.co.uk name. Teams missing here keep
# their name and count as OTHER.
TEAM_NAMES = {
    "1. FC Union Berlin": "Union Berlin", "AC Milan": "Milan", "AFC Ajax": "Ajax", "AS Monaco FC": "Monaco",
    "AS Roma": "Roma", "Arsenal FC": "Arsenal", "Aston Villa FC": "Aston Villa", "Atalanta BC": "Atalanta",
    "Athletic Club": "Ath Bilbao", "BSC Young Boys": "Young Boys", "Bayer 04 Leverkusen": "Leverkusen",
    "Bologna FC 1909": "Bologna", "Borussia Dortmund": "Dortmund", "Celtic FC": "Celtic", "Chelsea FC": "Chelsea",
    "Club Atlético de Madrid": "Ath Madrid", "Club Brugge KV": "Club Brugge", "Como 1907": "Como",
    "Eintracht Frankfurt": "Ein Frankfurt", "FC Barcelona": "Barcelona", "FC Bayern München": "Bayern Munich",
    "FC Internazionale Milano": "Inter", "FC København": "FC Copenhagen", "FC Porto": "Porto",
    "FC Red Bull Salzburg": "Salzburg", "FK Bodø/Glimt": "Bodo/Glimt", "Fenerbahçe SK": "Fenerbahce",
    "Feyenoord Rotterdam": "Feyenoord", "Galatasaray SK": "Galatasaray", "Girona FC": "Girona",
    "Juventus FC": "Juventus", "LASK Linz": "LASK", "Lille OSC": "Lille", "Liverpool FC": "Liverpool",
    "Manchester City FC": "Man City", "Manchester United FC": "Man United", "Newcastle United FC": "Newcastle",
    "Olympique de Marseille": "Marseille", "PAE AEK": "AEK", "PAE Olympiakos SFP": "Olympiakos",
    "PSV": "PSV Eindhoven", "Paris Saint-Germain FC": "Paris SG", "RB Leipzig": "RB Leipzig",
    "Racing Club de Lens": "Lens", "Real Betis Balompié": "Betis", "Real Madrid CF": "Real Madrid",
    "Real Sociedad de Fútbol": "Sociedad", "Royal Antwerp FC": "Antwerp",
    "Royale Union Saint-Gilloise": "St. Gilloise", "SK Sturm Graz": "Sturm Graz", "SS Lazio": "Lazio",
    "SSC Napoli": "Napoli", "Sevilla FC": "Sevilla", "Sport Lisboa e Benfica": "Benfica",
    "Sporting Clube de Braga": "Sp Braga", "Sporting Clube de Portugal": "Sp Lisbon",
    "Stade Brestois 29": "Brest", "Tottenham Hotspur FC": "Tottenham", "VfB Stuttgart": "Stuttgart",
    "Viking FK": "Viking", "Villarreal CF": "Villarreal",
}


# ---------------------------------------------------------------- Loading

def load_domestic():
    def main_file(job):
        league, season = job
        frame = pd.read_csv(MAIN_URL.format(season=season, league=league), encoding="latin-1", on_bad_lines="skip")
        return tidy(frame, league, ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])

    def extra_file(league):
        frame = pd.read_csv(EXTRA_URL.format(league=league), encoding="utf-8-sig")
        return tidy(frame, league, ["Date", "Home", "Away", "HG", "AG"])

    def tidy(frame, league, columns):
        frame = frame[columns].set_axis(["date", "home", "away", "home_goals", "away_goals"], axis=1).dropna()
        return frame.assign(competition=league, date=pd.to_datetime(frame["date"], dayfirst=True, format="mixed"))

    with ThreadPoolExecutor(6) as pool:
        frames = [*pool.map(main_file, [(c, s) for c in MAIN_LEAGUES for s in SEASONS]),
                  *pool.map(extra_file, EXTRA_LEAGUES)]
    matches = pd.concat(frames, ignore_index=True)
    return matches[matches["date"] >= FIRST_DAY]


def load_champions_league(key):
    """Every listed match with both teams known, played or not."""
    matches = []
    for year in CL_YEARS:
        with urlopen(Request(CL_URL.format(year=year), headers={"X-Auth-Token": key}), timeout=30) as response:
            matches += json.load(response)["matches"]
    return parse_champions_league(matches)


def season_label(match):
    """'2627' or, for knockout rounds, '2627-KO'.

    Two teams can meet at the same ground in the league stage and again in the
    knockouts, so the label keeps those matches apart.
    """
    year = int(match["season"]["startDate"][2:4])
    group = match["stage"] in ("LEAGUE_STAGE", "GROUP_STAGE")
    return f"{year}{year + 1}" + ("" if group else "-KO")


def parse_champions_league(matches):
    rows = []
    for match in matches:
        home, away = match["homeTeam"]["name"], match["awayTeam"]["name"]
        if not home or not away:
            continue  # a knockout tie that is not drawn yet
        # fullTime includes extra time and even penalties, so prefer regularTime.
        score = match["score"].get("regularTime") or match["score"]["fullTime"]
        played = match["status"] == "FINISHED"
        if played and (score["home"] is None or score["away"] is None):
            # One missing number would spoil the whole fit without any error.
            print(f"warning: left out {home} v {away}: finished, but no score", file=sys.stderr)
            continue
        kickoff = pd.Timestamp(match["utcDate"]).tz_convert("Europe/Paris").tz_localize(None)
        rows.append({
            "date": kickoff.normalize(), "time": f"{kickoff:%H:%M}" if match["status"] == "TIMED" else None,
            "season": season_label(match), "status": match["status"],
            "home": TEAM_NAMES.get(home, home), "away": TEAM_NAMES.get(away, away),
            "home_goals": score["home"] if played else np.nan, "away_goals": score["away"] if played else np.nan,
            "competition": CL, "neutral": match["stage"] == "FINAL",
        })
    return pd.DataFrame(rows)


def combine(domestic, european):
    """All played matches, oldest first, and {team: its league}."""
    misspelt = set(TEAM_NAMES.values()) - set(domestic["home"])
    if misspelt:
        print(f"warning: no domestic results for {sorted(misspelt)}; check TEAM_NAMES", file=sys.stderr)
    played = european[european["status"] == "FINISHED"]
    matches = pd.concat([domestic.assign(neutral=False), played], ignore_index=True).sort_values("date", kind="stable")
    league = {team: name for name, group in domestic.groupby("competition") for team in set(group["home"])}
    return matches.reset_index(drop=True), league


# ---------------------------------------------------------------- The model

def one_hot(numbers, width):
    rows = np.arange(len(numbers))
    return csr_matrix((np.ones(len(numbers)), (rows, numbers)), shape=(len(numbers), width))


def loss(params, table, goals, weights, centre, ridge):
    """How badly params explain the goals, and the slope in each direction."""
    log_average, gap = table @ params, params - centre
    average = np.exp(log_average)
    value = weights @ (average - goals * log_average) + 0.5 * ridge @ gap ** 2
    return value, table.T @ (weights * (average - goals)) + ridge * gap


def fit(matches, league_of, as_of, use_leagues=True):
    """A Model for Champions League matches, from results before as_of.

    log(average goals) is a sum of parameters, so each match gives two rows, one
    per team's goals, in a table saying which parameters apply. This is Poisson
    regression with a ridge penalty.
    """
    matches = matches[matches["date"] < as_of]
    teams = sorted(set(matches["home"]) | set(matches["away"]))
    leagues = sorted({league_of.get(team, OTHER) for team in teams})
    competitions = sorted(set(matches["competition"]) | {CL})
    team_number = {team: i for i, team in enumerate(teams)}
    team_league = np.array([leagues.index(league_of.get(team, OTHER)) for team in teams])
    home, away = (matches[side].map(team_number).to_numpy() for side in ("home", "away"))
    competition = one_hot(matches["competition"].map(competitions.index).to_numpy(), len(competitions))

    n, k = len(teams), len(leagues)
    home_team, away_team = one_hot(home, n), one_hot(away, n)
    home_league, away_league = one_hot(team_league[home], k), one_hot(team_league[away], k)
    home_share = np.where(matches["neutral"].to_numpy(dtype=bool), 0.5, 1.0)  # as in at_neutral_ground
    # Columns: attack, defence, league strength, scoring level, home advantage.
    table = vstack([
        hstack([home_team, -away_team, home_league - away_league, competition, diags(home_share) @ competition]),
        hstack([away_team, -home_team, away_league - home_league, competition, diags(1 - home_share) @ competition]),
    ]).tocsr()
    x, y = (matches[column].to_numpy(dtype=float) for column in ("home_goals", "away_goals"))
    goals = np.concatenate([x, y])
    weights = decay_weights(matches["date"], as_of, HALF_LIFE_DAYS)
    both = np.concatenate([weights, weights])

    c = len(competitions)
    centre = np.concatenate([np.zeros(2 * n + k), np.full(c, TYPICAL_BASE), np.full(c, TYPICAL_HOME_ADVANTAGE)])
    ridge = np.concatenate([np.full(2 * n, PRIOR_STRENGTH), np.full(k, LEAGUE_PRIOR if use_leagues else 1e6),
                            np.full(2 * c, COMPETITION_PRIOR)])

    params = minimize(loss, centre, args=(table, goals, both, centre, ridge), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x
    average = np.exp(table @ params)
    lam, mu = average[:len(x)], average[len(x):]
    rho = minimize_scalar(lambda r: -weights @ np.log(np.maximum(tau(x, y, lam, mu, r), MIN_TAU)),
                          bounds=(-RHO_LIMIT, RHO_LIMIT), method="bounded").x

    strength = params[2 * n:2 * n + k]
    level, advantage = params[2 * n + k:2 * n + k + c], params[2 * n + k + c:]
    european = competitions.index(CL)
    levels = {comp: (float(level[i]), float(advantage[i])) for i, comp in enumerate(competitions)}
    model = Model(attack=dict(zip(teams, (params[:n] + strength[team_league]).tolist())),
                  defence=dict(zip(teams, (params[n:2 * n] + strength[team_league]).tolist())),
                  base=float(level[european]), home_advantage=float(advantage[european]), rho=float(rho),
                  unseen=float(strength[leagues.index(OTHER)]) if OTHER in leagues else 0.0,
                  competitions=levels)
    return model, dict(zip(leagues, strength.round(3).tolist()))


# ---------------------------------------------------------------- The test

def result_of(match):
    return "H" if match.home_goals > match.away_goals else "A" if match.home_goals < match.away_goals else "D"


def walk_forward(matches, league_of, first_season="2425", use_leagues=True):
    """(rows, model chances, baseline chances), each made before the match day."""
    history = form_history(matches)
    european = matches[matches["competition"] == CL]
    european = european.assign(result=[result_of(m) for m in european.itertuples()])
    rows, chances, baseline = [], [], []
    for date, today in european[european["season"] >= first_season].groupby("date"):
        model, _ = fit(matches, league_of, date, use_leagues)
        earlier = european.loc[european["date"] < date, "result"]
        usual = [(earlier == outcome).mean() for outcome in OUTCOMES]
        for match in today.itertuples():
            venue = at_neutral_ground(model) if match.neutral else model
            averages, _ = adjust_for_form(venue, history, match.home, match.away, date)
            chances.append(outcome_probabilities(score_grid(venue, match.home, match.away, averages)))
            baseline.append(usual)
        rows.append(today)
    return pd.concat(rows), np.array(chances), np.array(baseline)


def run_backtest(matches, league_of):
    """The same shape as footy/backtest.py's, without bookmakers: we have no odds."""
    rows, model, baseline = walk_forward(matches, league_of)

    def score(chances):
        return {name: round(value, 4) for name, value in metrics(chances, rows["result"]).items()}

    return {"matches": len(rows), "from": f"{rows['date'].min():%Y-%m-%d}", "to": f"{rows['date'].max():%Y-%m-%d}",
            "model": score(model), "bookmaker": None, "baseline": score(baseline)}


def prepare(key, today):
    """(played matches, fixtures, what build_league needs) for the website."""
    domestic, european = load_domestic(), load_champions_league(key)
    matches, league_of = combine(domestic, european)
    matches = matches[matches["date"] < today]
    played = matches[matches["competition"] == CL]
    played = played.assign(result=[result_of(m) for m in played.itertuples()])
    model, _ = fit(matches, league_of, today)
    fixtures = european[european["status"].isin(["TIMED", "SCHEDULED"]) & (european["date"] >= today)]

    def extras(fixture):
        unknown = [team for team in (fixture.home, fixture.away) if team not in league_of]
        return {"no_domestic_results": unknown} if unknown else {}

    return played, fixtures.sort_values(["date", "time"]), {
        "name": "Champions League", "model": model, "form_matches": matches,
        "backtest": run_backtest(matches, league_of), "extras": extras}


def gain(better, worse, rows):
    """Average gain in log loss and its 95% range, resampling whole match days."""
    column = [OUTCOMES.index(result) for result in rows["result"]]
    each = np.arange(len(rows))
    difference = np.log(better[each, column]) - np.log(worse[each, column])
    _, day = np.unique(rows["date"], return_inverse=True)
    totals, sizes = np.bincount(day, difference), np.bincount(day)
    picks = np.random.default_rng(1).integers(0, len(sizes), (10_000, len(sizes)))
    low, high = np.percentile(totals[picks].sum(axis=1) / sizes[picks].sum(axis=1), [2.5, 97.5])
    return f"{difference.mean():+.4f} (95% range {low:+.4f} to {high:+.4f})"


def main():
    matches, league_of = combine(load_domestic(), load_champions_league(read_key("FOOTBALL_DATA_KEY")))
    rows, model, baseline = walk_forward(matches, league_of)
    _, plain, _ = walk_forward(matches, league_of, use_leagues=False)
    for name, pick in [("all", rows["season"] > ""), *((s, rows["season"].str[:4] == s) for s in SEASONS[2:])]:
        pick = pick.to_numpy()
        print(f"\n{name}: {pick.sum()} matches")
        for label, chances in (("model", model), ("no league strength", plain), ("baseline", baseline)):
            print(f"  {label:18}", {k: round(v, 4) for k, v in metrics(chances[pick], rows["result"][pick]).items()})
        print("  gain over baseline          ", gain(model[pick], baseline[pick], rows[pick]))
        print("  gain from league strengths  ", gain(model[pick], plain[pick], rows[pick]))
    known = np.array([m.home in league_of and m.away in league_of for m in rows.itertuples()])
    print(f"\nwith a team lacking domestic results: {(~known).sum()} matches")
    print("  gain over baseline", gain(model[~known], baseline[~known], rows[~known]))
    final, strengths = fit(matches, league_of, matches["date"].max() + pd.Timedelta(days=1))
    print("\nLeague strengths:", dict(sorted(strengths.items(), key=lambda item: -item[1])))
    print("level, home advantage, rho:", round(final.base, 3), round(final.home_advantage, 3), round(final.rho, 3))
    best = sorted(final.attack, key=lambda t: -(final.attack[t] + final.defence[t]))[:12]
    print("Strongest teams:", best)


if __name__ == "__main__":
    main()
