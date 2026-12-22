"""Chance quality and playing style: numbers and insights for the previews.

Chance quality comes from the results files, which have expected goals (xG) for
every match this season. Playing style comes from Highlightly's match
statistics, so it covers only the matches downloaded so far.

What counts as "a lot" of crosses is judged against the other teams in the same
league, not against a fixed number.
"""
import statistics
from collections import defaultdict

from footy import tactics
from footy.collect import RECENT_MATCHES
from footy.report import WEAK_SAMPLE, insight

MIN_TEAMS = 12       # teams with statistics, before comparing with the league
MIN_MATCHES = 3      # matches with statistics, before describing a team
CLEARLY = 0.8        # standard deviations from the league average to be notable
A_LOT = 1.2          # times the league's average xG per team and match
A_LITTLE = 0.8
LUCKY = 0.5          # goals per match above or below xG worth mentioning


# ---------------------------------------------------------------- Chance quality

def chance_quality(results, team, before):
    """Goals and xG per match over the team's last matches, or None."""
    if "home_xg" not in results:
        return None
    played = results[((results["home"] == team) | (results["away"] == team)) & (results["date"] < before)]
    rows = []
    for match in played.sort_values("date").tail(RECENT_MATCHES).dropna(subset=["home_xg", "away_xg"]).itertuples():
        home = (match.home_goals, match.home_xg)
        away = (match.away_goals, match.away_xg)
        (scored, xg_for), (conceded, xg_against) = (home, away) if match.home == team else (away, home)
        rows.append((scored, conceded, xg_for, xg_against))
    if not rows:
        return None
    scored, conceded, xg_for, xg_against = (statistics.mean(column) for column in zip(*rows))
    margins = [row[0] - row[1] for row in rows]
    return {"matches": len(rows), "goals_for": round(float(scored), 2), "goals_against": round(float(conceded), 2),
            "xg_for": round(float(xg_for), 2), "xg_against": round(float(xg_against), 2),
            "wins": sum(m > 0 for m in margins), "one_goal_wins": sum(m == 1 for m in margins)}


def league_xg(results, before):
    """Average xG per team and match, so "a lot" means a lot for this league."""
    earlier = results[results["date"] < before]
    return float(earlier[["home_xg", "away_xg"]].mean().mean())


def use_chances(facts, chances, average):
    """Give the report's xG rules this larger sample and league-based limits."""
    if chances:
        facts.update(many_xg=A_LOT * average, leaky_xg=A_LOT * average, few_xg=A_LITTLE * average)
        facts.update(stats_matches=chances["matches"], xg_for=chances["xg_for"], xg_against=chances["xg_against"],
                     xg_wins=chances["wins"], xg_one_goal_wins=chances["one_goal_wins"])


def luck_insights(chances):
    if not chances or chances["matches"] < WEAK_SAMPLE:
        return []
    found, count = [], chances["matches"]
    attack = chances["goals_for"] - chances["xg_for"]
    defence = chances["goals_against"] - chances["xg_against"]
    scoring = f"{chances['goals_for']:.1f} goals per match from {chances['xg_for']:.1f} expected"
    conceding = f"{chances['goals_against']:.1f} conceded per match from {chances['xg_against']:.1f} expected"
    if attack >= LUCKY:
        found.append(insight("weakness", "They have scored more than their chances usually bring. "
                             "Good finishing explains some of that, but it often fades.", scoring, count))
    if attack <= -LUCKY:
        found.append(insight("strength", "They create better chances than their goals suggest, so more goals may be coming.",
                             scoring, count))
    if defence <= -LUCKY:
        found.append(insight("weakness", "They have conceded fewer goals than the chances they allow usually cost. "
                             "A good goalkeeper explains some of that, but it may not last.", conceding, count))
    if defence >= LUCKY:
        found.append(insight("strength", "They have conceded more than the chances they allow usually cost, "
                             "so the defence may be better than it looks.", conceding, count))
    return found


# ---------------------------------------------------------------- Playing style

def defensive_actions(stats):
    return stats["Tackles"] + stats["Interceptions"] + stats["Fouls"]


# name -> (label, how to show it, value for a team from its own and its opponent's numbers)
MEASURES = {
    "possession": ("Possession", "percent", lambda us, them: us["Possession"]),
    "long": ("Passes that are long", "percent", lambda us, them: us["Long Passes"] / us["Total passes"]),
    "territory": ("Passes in the opposition half", "percent",
                  lambda us, them: us["Passes Opposition Half"] / us["Total passes"]),
    "crosses": ("Crosses per match", "number", lambda us, them: us["Crosses"]),
    "aerial": ("Aerial duels won", "percent", lambda us, them: us["Successful Aerial Duels"] / us["Aerial Duels"]),
    "clearances": ("Clearances per match", "number", lambda us, them: us["Clearances"]),
    # Real pressing data says where each action happened. This does not, so it
    # is a rough guide: fewer passes allowed per action means more pressure.
    "pressing": ("Opponent passes per tackle, interception or foul", "number",
                 lambda us, them: them["Total passes"] / defensive_actions(us)),
}


def match_style(match, team):
    """{measure: value} for one match, or None if its statistics are incomplete."""
    us, them = match.stats.get(team), match.stats.get(match.opponent(team))
    if not us or not them:
        return None
    try:
        return {name: value(us, them) for name, (_, _, value) in MEASURES.items()}
    except (KeyError, ZeroDivisionError):
        return None


def league_styles(history):
    """{team: (matches, {measure: average})} over each team's recent matches."""
    by_team = defaultdict(list)
    for match in history:
        for team in (match.home, match.away):
            by_team[team].append(match)
    result = {}
    for team, matches in by_team.items():
        rows = [row for match in tactics.recent(matches, team) if (row := match_style(match, team))]
        if len(rows) >= MIN_MATCHES:
            result[team] = len(rows), {name: statistics.mean(row[name] for row in rows) for name in MEASURES}
    return result


def describe_style(styles, team):
    """The team next to the league average, or None if there is too little data.

    score says how unusual the team is, in standard deviations between teams.
    """
    if team not in styles or len(styles) < MIN_TEAMS:
        return None
    matches, values = styles[team]
    rows = {}
    for name, (label, unit, _) in MEASURES.items():
        league = [other[name] for _, other in styles.values()]
        spread = statistics.pstdev(league)
        average = statistics.mean(league)
        rows[name] = {"label": label, "unit": unit, "value": round(values[name], 3), "league": round(average, 3),
                      "score": round((values[name] - average) / spread, 2) if spread else 0.0}
    return {"matches": matches, "measures": rows}


def matchup_insights(us, them, our_name, their_name):
    """Our style set against theirs."""
    if not us or not them:
        return []
    found, sample = [], min(us["matches"], them["matches"])

    def high(side, name):
        return side["measures"][name]["score"] >= CLEARLY

    def low(side, name):
        return side["measures"][name]["score"] <= -CLEARLY

    def show(side, name):
        row = side["measures"][name]
        value, league = (f"{row[key]:.0%}" if row["unit"] == "percent" else f"{row[key]:.1f}" for key in ("value", "league"))
        return f"{value} (league average {league})"

    if high(us, "crosses") and low(them, "aerial"):
        found.append(insight("tactic", f"Keep crossing. {our_name} cross more than most teams, and {their_name} lose more headers than most.",
                             f"{our_name} crosses per match: {show(us, 'crosses')}; {their_name} aerial duels won: {show(them, 'aerial')}", sample))
    if high(us, "crosses") and high(them, "aerial"):
        found.append(insight("tactic", f"Look for more than crosses. {our_name} rely on them, but {their_name} are strong in the air.",
                             f"{our_name} crosses per match: {show(us, 'crosses')}; {their_name} aerial duels won: {show(them, 'aerial')}", sample))
    if low(them, "pressing") and high(us, "long"):
        found.append(insight("tactic", f"Go long early. {their_name} seem to press more than most, and {our_name} already use long passes a lot.",
                             f"Passes {their_name} allow per defensive action: {show(them, 'pressing')}; {our_name} long passes: {show(us, 'long')}", sample))
    if low(them, "pressing") and low(us, "long"):
        found.append(insight("tactic", f"Expect pressure when building from the back. {their_name} seem to press more than most, and {our_name} rarely go long.",
                             f"Passes {their_name} allow per defensive action: {show(them, 'pressing')}; {our_name} long passes: {show(us, 'long')}", sample))
    if high(us, "possession") and low(them, "possession"):
        found.append(insight("tactic", "Expect plenty of the ball against a team used to playing without it. Turning it into good chances matters more than keeping it.",
                             f"Possession: {our_name} {show(us, 'possession')}, {their_name} {show(them, 'possession')}", sample))
    if low(us, "possession") and high(them, "possession"):
        found.append(insight("tactic", "Expect long spells without the ball, so make the counter-attacks count.",
                             f"Possession: {our_name} {show(us, 'possession')}, {their_name} {show(them, 'possession')}", sample))
    return found
