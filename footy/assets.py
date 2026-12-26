"""What a team can build on: the numbers it is best at, and what it took off stronger sides.

find_asset() answers in this order: a measure in the top third of its league; if
there is none, the team's best rank, called average or weak as it is. against_stronger()
describes the matches in which it took points off a side rated clearly above it.
docs/gameplan.md has the rules.
"""
import statistics
from collections import defaultdict
from typing import NamedTuple

from footy.gameplan_words import MEETINGS
from footy.postmortem import day, has, result
from footy.ratings import MIN_MATCHES, MIN_TEAMS, can_drive, level, quality, values

CLEARLY = 1 / 3      # of the league between two ranks, to call one side clearly stronger
STANDS_OUT = 1.0     # standard deviations from the team's own average, for one match
IN_COMMON = 0.5      # the same, on average over several matches that all went the same way
NOW = "now"
MATCH_NUMBERS = {    # what a match is compared on -> how to say it
    "xg_for": "created {} xG", "xg_against": "allowed {} xG", "shots_for": "took {} shots", "shots_against": "allowed {} shots",
    "target_for": "had {} shots on target", "target_against": "allowed {} shots on target",
    "corners_for": "won {} corners", "corners_against": "conceded {} corners",
}
COUNTERPART = {key: other for meeting in MEETINGS.values()
               for key, other in ((meeting.attack, meeting.defence), (meeting.defence, meeting.attack))}
# rating -> what the team does when it goes well
DOING = {
    "xg_for": "creating chances", "xg_against": "keeping chances down", "shots_for": "getting shots away",
    "shots_against": "keeping shots down", "target_for": "getting shots on target", "target_against": "keeping shots off target",
    "corners_for": "winning corners", "corners_against": "not giving corners away", "first_half_for": "scoring before half-time",
    "second_half_for": "scoring after half-time", "second_half_against": "keeping goals out after half-time",
    "goals_for": "scoring goals", "goals_against": "keeping goals out",
}


class Asset(NamedTuple):
    key: str
    level: str     # "strong": a real strength. "middling" or "weak": only the best this team has


def comparable(ratings):
    """The measures a team is compared on with itself. Goals only where there are no chances to look at."""
    return [key for key in DOING if key in ratings and can_drive(key) and not (key.startswith("goals_") and "xg_for" in ratings)]


def find_asset(us, them):
    """The strength that fits this opponent best; without one, the measure where our own rank is highest. us and them are Sides."""
    ranks = {key: quality(us.ratings[key]) for key in comparable(us.ratings)}
    strong = [key for key in ranks if level(us.ratings[key]) == "strong"]
    # A strength that the forecast or the other numbers for that end speak against is only used if there is no other.
    strong = [key for key in strong if us.agrees(key)] or strong

    def fit(key):
        rating = them.ratings.get(COUNTERPART.get(key))
        return ranks[key] - (quality(rating) if rating else 0.5), key

    if strong:
        return Asset(max(strong, key=fit), "strong")
    best = max(ranks.values())
    key = max((key for key in ranks if ranks[key] == best), key=fit)
    return Asset(key, level(us.ratings[key]))


# ---------------------------------------------------------------- Results against stronger sides

def ranks_by_day(rows):
    """{date: {team: (rank, of)}, NOW: the same after all matches}: the league by chances made minus allowed per match, as it stood before each day.

    Goals take the place of xG in a league without it. A team is ranked from
    MIN_MATCHES matches on, so nothing is claimed about the first weeks.
    """
    name = "xg" if any(row["xg_for"] is not None for row in rows) else "goals"
    found, gaps, waiting, today = {}, defaultdict(list), [], None
    for row in rows:  # oldest first
        if row["date"] != today:
            for earlier in waiting:
                gaps[earlier["team"]].append(earlier[f"{name}_for"] - earlier[f"{name}_against"])
            waiting, today = [], row["date"]
            found[today] = rank_balances(gaps)
        if has(row, f"{name}_for", f"{name}_against"):
            waiting.append(row)
    for row in waiting:
        gaps[row["team"]].append(row[f"{name}_for"] - row[f"{name}_against"])
    return {**found, NOW: rank_balances(gaps)}


def rank_balances(gaps):
    balance = {team: statistics.mean(numbers) for team, numbers in gaps.items() if len(numbers) >= MIN_MATCHES}
    if len(balance) < MIN_TEAMS:
        return {}
    return {team: (1 + sum(other > value for other in balance.values()), len(balance)) for team, value in balance.items()}


def clearly_stronger(ranks, us, them):
    """Is their rank better than ours by a third of the league or more?"""
    return us in ranks and them in ranks and ranks[us][0] - ranks[them][0] >= CLEARLY * ranks[us][1]


class Upsets(NamedTuple):
    faced: int     # matches against a side that was clearly stronger on the day
    taken: list    # the rows of those we didn't lose, oldest first
    usual: dict    # {number: (our average in all matches, spread)}
    wins: list     # all our wins, for a team that took nothing from stronger sides


def against_stronger(team):
    ranks = team.get("ranks_by_day", {})
    faced = [row for row in team["rows"] if clearly_stronger(ranks.get(row["date"], {}), row["team"], row["opponent"])]
    usual = {}
    for key in MATCH_NUMBERS:
        numbers = values(team["rows"], key)
        if len(numbers) >= MIN_MATCHES and statistics.pstdev(numbers):
            usual[key] = statistics.mean(numbers), statistics.pstdev(numbers)
    return Upsets(len(faced), [row for row in faced if result(row) != "L"], usual,
                  [row for row in team["rows"] if result(row) == "W"])


def stood_out(matches, usual):
    """(number, in how many of these matches, how it differed: 1 more, -1 less), or None if nothing was better than usual.

    Only what the team did better than in its own average match: more at its own end, or less for the opponent.

    A description of matches already played. That it helped is not something the files can show.
    """
    best = None
    # Corners come last: they say less about a match than chances and shots do.
    for key, (average, spread) in sorted(usual.items(), key=lambda item: item[0].startswith("corners")):
        if best and key.startswith("corners"):
            break
        rows = [row for row in matches if row[key] is not None]
        if len(rows) < len(matches) or not rows:
            continue
        way = 1 if key.endswith("_for") else -1
        better = [(row[key] - average) / spread * way for row in rows]
        times, size = sum((round(row[key], 1) - round(average, 1)) * way > 0 for row in rows), statistics.mean(better)  # as shown
        enough = STANDS_OUT if len(rows) == 1 else IN_COMMON
        if times * 4 >= len(rows) * 3 and size >= enough and (best is None or size > best[0]):
            best = size, key, times, way
    return best[1:] if best else None


def score_line(row):
    """"2-0 at Bournemouth on 5 December"."""
    where = "at home to" if row["venue"] == "H" else "at"
    return f"{row['goals_for']:.0f}-{row['goals_against']:.0f} {where} {row['opponent']} on {day(row['date'])}"
