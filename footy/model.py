"""The Dixon-Coles model: how many goals will each team score?

Every team has two numbers, an attack and a defence strength (0 = average,
higher = better). They set the average goals in a match:

    home goals  lam = exp(base + home_advantage + attack[home] - defence[away])
    away goals  mu  = exp(base                  + attack[away] - defence[home])

exp() keeps the averages positive, and turns adding strengths into multiplying
goals: attack +0.1 means about 10% more goals.

Goals are then Poisson, so P(x-y) = Poisson(x; lam) * Poisson(y; mu). Real
football has slightly more 0-0 and 1-1 draws than that, because the two scores
are not quite independent. Dixon and Coles (1997) fixed it by multiplying the
four lowest scores by a factor tau, controlled by one number, rho.
"""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import minimize
from scipy.stats import poisson

# These three were tuned on seasons before 2024/25 only, by the lowest log loss.
# See tune() in footy/backtest.py for the method and how to rerun it.
HALF_LIFE_DAYS = 365   # a match this old counts half as much as one today
PRIOR_STRENGTH = 8.0   # how firmly strengths are pulled towards their prior
PROMOTED_PRIOR = -0.3  # starting attack and defence of a newly promoted team

# Goals are rare and partly luck; shots on target are more common, so they show
# sooner how well a team plays. The fit learns from a mix of the two. Chosen in
# section 1 of docs/experiments.md and confirmed on nine leagues in section 8.
SHOT_WEIGHT = 0.4      # 1 learns from shots on target only; 0 leaves shots out everywhere

# Weak starting guesses, worth about one match of evidence. They only matter
# when there is almost no data, where they stop the estimates running to
# infinity. exp(0.2) = 1.2 goals per team, and exp(0.2) = 1.2x more at home.
TYPICAL_BASE = 0.2
TYPICAL_HOME_ADVANTAGE = 0.2

RHO_LIMIT = 0.2   # real leagues give roughly -0.15 to 0.05
MIN_TAU = 1e-6
MAX_GOALS = 20    # the score grid runs from 0-0 to 20-20

# Recent form adjusts expected goals after fitting. The weight was chosen on
# 2021/22 to 2023/24 (see section 7 of docs/experiments.md).
FORM_MATCHES = 10
FORM_WEIGHT = 0.1
FORM_PRIOR = 15

# Recent shots on target adjust them too. Chosen on 2023/24 in nine leagues (section 8).
SHOT_FORM_MATCHES = 20
SHOT_FORM_PRIOR = 4     # average matches mixed in, so that a few matches move little
SHOT_FORM_ATTACK = 0.2     # weight of a team's own recent shots
SHOT_FORM_DEFENCE = 0.14   # weight of the shots its opponent recently allowed


@dataclass(frozen=True)
class Model:
    """Fitted numbers. Teams missing from the dicts are treated as promoted.

    competitions is only set by europe.fit: {code: (base, home_advantage)}.
    shots is the average number of shots on target per team and match, or None
    without shot data (as in the Champions League): then shots change nothing.
    """
    attack: dict
    defence: dict
    base: float
    home_advantage: float
    rho: float
    unseen: float = PROMOTED_PRIOR
    competitions: dict | None = None
    shots: float | None = None


def tau(x, y, lam, mu, rho):
    """Correction factor for the score x-y. It is 1 except for four scores."""
    x, y, lam, mu = np.broadcast_arrays(x, y, lam, mu)
    return np.select(
        [(x == 0) & (y == 0), (x == 0) & (y == 1), (x == 1) & (y == 0), (x == 1) & (y == 1)],
        [1 - lam * mu * rho, 1 + lam * rho, 1 + mu * rho, 1 - rho],
        default=1.0,
    )


def decay_weights(dates, as_of, half_life):
    """Recent form matters more: the weight halves every half_life days."""
    age_in_days = (as_of - dates).dt.days.to_numpy()
    return 0.5 ** (age_in_days / half_life)


def shots_on_target(matches):
    """(home, away) shots on target as two columns, NaN where a match has none."""
    columns = ["home_on_target", "away_on_target"]
    if not set(columns) <= set(matches.columns):
        return np.full((len(matches), 2), np.nan)
    shots = matches[columns].to_numpy(dtype=float)
    return np.where(np.isfinite(shots).all(axis=1)[:, None], shots, np.nan)


def goals_to_learn_from(matches, weights, shot_weight):
    """((home, away) goals mixed with the goals their shots usually bring, average shots).

    The scoring rate per shot on target comes from the same matches, so the mix
    keeps the total number of goals. Matches without shots keep their real goals.
    """
    goals, shots = matches[["home_goals", "away_goals"]].to_numpy(dtype=float), shots_on_target(matches)
    known = np.isfinite(shots[:, 0])
    total = weights[known] @ shots[known].sum(axis=1)
    if not shot_weight or total <= 0:
        return goals, None
    rate = weights[known] @ goals[known].sum(axis=1) / total
    mixed = np.where(known[:, None], (1 - shot_weight) * goals + shot_weight * rate * shots, goals)
    return mixed, float(total / (2 * weights[known].sum()))


def negative_log_posterior(params, home, away, x, y, weights, prior_mean, prior_strength,
                           learn_x=None, learn_y=None):
    """What the fit minimises, together with its gradient (slope).

    params = [attack of each team, defence of each team, base, home adv, rho].
    home and away are team numbers; x and y are the goals they scored.

    The first part is the weighted log-likelihood: how well do these numbers
    explain the scores we saw? log(Poisson(x; lam)) = x*log(lam) - lam, minus
    log(x!), which is dropped because it doesn't depend on the parameters.
    learn_x and learn_y take the place of the goals there when we also learn from
    shots; they need not be whole numbers. tau always uses the real score.

    The second part (the "prior") charges strengths for moving away from
    prior_mean. A team with many matches can afford it; a team with few stays
    close to its prior. This is ridge regularisation.
    """
    learn_x, learn_y = x if learn_x is None else learn_x, y if learn_y is None else learn_y
    n = len(prior_mean)
    attack, defence = params[:n], params[n:2 * n]
    base, home_advantage, rho = params[2 * n:]

    log_lam = base + home_advantage + attack[home] - defence[away]
    log_mu = base + attack[away] - defence[home]
    lam, mu = np.exp(log_lam), np.exp(log_mu)

    # log(t) needs t > 0. Below MIN_TAU, carry on along log's tangent line: a
    # steep but finite penalty that pushes the optimiser back to valid values.
    t = tau(x, y, lam, mu, rho)
    safe_t = np.maximum(t, MIN_TAU)
    log_t = np.log(safe_t) + (t - safe_t) / MIN_TAU

    log_likelihood = np.sum(weights * (learn_x * log_lam - lam + learn_y * log_mu - mu + log_t))
    attack_gap, defence_gap = attack - prior_mean, defence - prior_mean
    base_gap, home_gap = base - TYPICAL_BASE, home_advantage - TYPICAL_HOME_ADVANTAGE
    penalty = 0.5 * (prior_strength * (attack_gap @ attack_gap + defence_gap @ defence_gap)
                     + base_gap ** 2 + home_gap ** 2)

    # Gradient by the chain rule. Conveniently the slope of x*log(lam) - lam
    # with respect to log(lam) is x - lam: actual goals minus expected goals.
    is_00, is_01 = (x == 0) & (y == 0), (x == 0) & (y == 1)
    is_10, is_11 = (x == 1) & (y == 0), (x == 1) & (y == 1)
    tau_by_log_lam = -lam * mu * rho * is_00 + lam * rho * is_01
    tau_by_log_mu = -lam * mu * rho * is_00 + mu * rho * is_10
    tau_by_rho = -lam * mu * is_00 + lam * is_01 + mu * is_10 - 1.0 * is_11
    by_log_lam = weights * (learn_x - lam + tau_by_log_lam / safe_t)
    by_log_mu = weights * (learn_y - mu + tau_by_log_mu / safe_t)

    # Each team's slope adds up its matches: bincount sums values per team.
    by_attack = np.bincount(home, by_log_lam, n) + np.bincount(away, by_log_mu, n)
    by_defence = -np.bincount(away, by_log_lam, n) - np.bincount(home, by_log_mu, n)
    gradient = np.concatenate([
        -by_attack + prior_strength * attack_gap,
        -by_defence + prior_strength * defence_gap,
        [-np.sum(by_log_lam) - np.sum(by_log_mu) + base_gap,
         -np.sum(by_log_lam) + home_gap,
         -np.sum(weights * tau_by_rho / safe_t)],
    ])
    return penalty - log_likelihood, gradient


def fit_model(matches, as_of, season, half_life=HALF_LIFE_DAYS,
              prior_strength=PRIOR_STRENGTH, promoted_prior=PROMOTED_PRIOR, shot_weight=SHOT_WEIGHT):
    """Fit using only matches played before the date as_of.

    season is the one being predicted. A team that did not play in the season
    before it was promoted, so its strengths start below average instead of at
    average. Its results then move them, as for any other team.
    """
    matches = matches[matches["date"] < as_of]  # never look at the future
    teams = sorted(set(matches["home"]) | set(matches["away"]))
    number = {team: i for i, team in enumerate(teams)}
    n = len(teams)

    earlier = matches[matches["season"] < season]
    if len(earlier):
        previous = earlier[earlier["season"] == earlier["season"].max()]
        established = set(previous["home"]) | set(previous["away"])
    else:
        established = set(teams)  # no history, so we can't tell who is new
    prior_mean = np.array([0.0 if team in established else promoted_prior for team in teams])

    weights = decay_weights(matches["date"], as_of, half_life)
    learn, shots = goals_to_learn_from(matches, weights, shot_weight)
    start = np.concatenate([prior_mean, prior_mean, [TYPICAL_BASE, TYPICAL_HOME_ADVANTAGE, 0.0]])
    result = minimize(
        negative_log_posterior, start, jac=True, method="L-BFGS-B",
        bounds=[(None, None)] * (2 * n + 2) + [(-RHO_LIMIT, RHO_LIMIT)],
        args=(matches["home"].map(number).to_numpy(dtype=int),
              matches["away"].map(number).to_numpy(dtype=int),
              matches["home_goals"].to_numpy(dtype=float),
              matches["away_goals"].to_numpy(dtype=float),
              weights, prior_mean, prior_strength, learn[:, 0], learn[:, 1]),
    )
    if not np.all(np.isfinite(result.x)):
        raise RuntimeError(f"the model fit failed: {result.message}")
    base, home_advantage, rho = (float(v) for v in result.x[2 * n:])
    return Model(
        attack=dict(zip(teams, result.x[:n].tolist())),
        defence=dict(zip(teams, result.x[n:2 * n].tolist())),
        base=base, home_advantage=home_advantage, rho=rho, unseen=promoted_prior, shots=shots,
    )


def goal_averages(model, home, away):
    """(lam, mu): average goals for the home and the away team."""
    def attack(team):
        return model.attack.get(team, model.unseen)

    def defence(team):
        return model.defence.get(team, model.unseen)

    lam = np.exp(model.base + model.home_advantage + attack(home) - defence(away))
    mu = np.exp(model.base + attack(away) - defence(home))
    return float(lam), float(mu)


def at_neutral_ground(model):
    """The same teams with the home advantage split between both sides."""
    return replace(model, base=model.base + model.home_advantage / 2, home_advantage=0.0)


def form_history(matches):
    """{team: its matches, oldest first}: sorted once, so looking up a last ten is quick."""
    history = defaultdict(list)
    for match in matches.sort_values("date", kind="stable").itertuples():
        history[match.home].append(match)
        history[match.away].append(match)
    return history


def recent_goals(model, history, team, as_of):
    """Goals for and against in a team's last matches before as_of, next to what
    the model expects for those same matches."""
    played = history.get(team, [])
    end = bisect_left(played, as_of, key=lambda match: match.date)  # never look at the future
    recent = played[max(0, end - FORM_MATCHES):end]
    total = {"matches": len(recent), "since": f"{recent[0].date:%Y-%m-%d}" if recent else None, "goals_for": 0, "expected_for": 0.0,
             "goals_against": 0, "expected_against": 0.0}
    for match in recent:
        venue = model
        if model.competitions:  # each league has its own scoring level and home advantage
            base, home_advantage = model.competitions[match.competition]
            venue = replace(model, base=base, home_advantage=home_advantage)
        if getattr(match, "neutral", False):
            venue = at_neutral_ground(venue)
        goals, expected = (match.home_goals, match.away_goals), goal_averages(venue, match.home, match.away)
        us, them = (0, 1) if match.home == team else (1, 0)
        total["goals_for"] += int(goals[us])
        total["goals_against"] += int(goals[them])
        total["expected_for"] += expected[us]
        total["expected_against"] += expected[them]
    return total


def recent_shots(model, history, team, as_of):
    """(own, allowed) shots on target in a team's last matches, next to an average team's: 1.1 is 10% more."""
    played = history.get(team, [])
    own, allowed, count = 0.0, 0.0, 0
    for match in reversed(played[:bisect_left(played, as_of, key=lambda match: match.date)]):  # never look at the future
        shots = getattr(match, "home_on_target", np.nan), getattr(match, "away_on_target", np.nan)
        if not np.isfinite(shots).all():
            continue
        us, them = (0, 1) if match.home == team else (1, 0)
        own, allowed, count = own + shots[us], allowed + shots[them], count + 1
        if count == SHOT_FORM_MATCHES:
            break
    usual = model.shots * (count + SHOT_FORM_PRIOR)
    return (own + model.shots * SHOT_FORM_PRIOR) / usual, (allowed + model.shots * SHOT_FORM_PRIOR) / usual


def adjust_for_shots(model, history, home, away, as_of):
    """The goal averages, moved a little by both teams' recent shots on target."""
    lam, mu = goal_averages(model, home, away)
    if not model.shots:
        return lam, mu
    (ours, ours_allowed), (theirs, theirs_allowed) = (recent_shots(model, history, team, as_of) for team in (home, away))
    return (lam * ours ** SHOT_FORM_ATTACK * theirs_allowed ** SHOT_FORM_DEFENCE,
            mu * theirs ** SHOT_FORM_ATTACK * ours_allowed ** SHOT_FORM_DEFENCE)


def adjust_for_form(model, history, home, away, as_of):
    """(home average, away average, the numbers behind them).

    A team that has scored more than expected lately gets a little more now, and
    so does the opponent of a team that has conceded more. FORM_PRIOR pulls each
    ratio towards 1 and the small FORM_WEIGHT keeps the effect modest. Recent
    shots on target are already in "without": it leaves out the goals only.
    """
    lam, mu = adjust_for_shots(model, history, home, away, as_of)
    ours, theirs = (recent_goals(model, history, team, as_of) for team in (home, away))

    def ratio(form, side):
        return (form[f"goals_{side}"] + FORM_PRIOR) / (form[f"expected_{side}"] + FORM_PRIOR)

    averages = (lam * (ratio(ours, "for") * ratio(theirs, "against")) ** FORM_WEIGHT,
                mu * (ratio(theirs, "for") * ratio(ours, "against")) ** FORM_WEIGHT)
    return averages, {"home": ours, "away": theirs, "without": {"home": lam, "away": mu}}


def score_grid(model, home, away, averages=None):
    """grid[x, y] = probability that the match ends x-y.

    Every published number is read off this one grid, so they always agree.
    """
    lam, mu = goal_averages(model, home, away) if averages is None else averages
    # tau must stay positive for all four scores. Only an extreme mismatch
    # (an average above 5 goals) can make this narrow rho.
    rho = np.clip(model.rho, -0.99 / max(lam, mu, 1), 0.99 / max(lam * mu, 1))

    goals = np.arange(MAX_GOALS + 1)
    grid = np.outer(poisson.pmf(goals, lam), poisson.pmf(goals, mu))
    grid *= tau(goals[:, None], goals[None, :], lam, mu, rho)
    return grid / grid.sum()  # share out the tiny chance of more than 20 goals


def outcome_probabilities(grid):
    """[home win, draw, away win]: below, on and above the diagonal."""
    return np.array([np.tril(grid, -1).sum(), np.trace(grid), np.triu(grid, 1).sum()])


def expected_goals(grid):
    """Average home and away goals over every score in the grid."""
    goals = np.arange(len(grid))
    return float(goals @ grid.sum(axis=1)), float(goals @ grid.sum(axis=0))


def likeliest_score(grid):
    """(home goals, away goals, probability) of the likeliest score for the likeliest result.

    Picks the likeliest of [home win, draw, away win] (ties take the first),
    then the highest-probability score in that part of the grid. Its
    probability stays its chance over the whole grid.
    """
    rows, cols = np.indices(grid.shape)
    masks = (rows > cols, rows == cols, rows < cols)
    # Four decimals is what we publish, so the score agrees with the shown chances.
    mask = masks[int(np.argmax(outcome_probabilities(grid).round(4)))]
    x, y = np.unravel_index(np.argmax(np.where(mask, grid, -1.0)), grid.shape)
    return int(x), int(y), float(grid[x, y])


def top_scores(grid, count=3):
    """The count likeliest exact scores overall, [(home, away, probability)], highest first."""
    # Stable sort on -grid preserves row-major order on ties, matching np.argmax.
    flat = np.argsort(-grid, axis=None, kind="stable")[:count]
    return [(int(x), int(y), float(grid[x, y])) for x, y in zip(*np.unravel_index(flat, grid.shape))]
