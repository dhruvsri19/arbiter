"""Rates each team against its own league, and tests which ratings are worth trusting.

    python3 -m footy.ratings     # the repeatability test in docs/gameplan.md

A plan for the next match only makes sense if it rests on something that tends
to stay true. So every measure is tested on past seasons: do teams that were
high in the first half of a season stay high in the second half? Measures that
fail may describe what happened, but may not drive a plan.
"""
import json
import os
import statistics
from collections import defaultdict
from typing import Callable, NamedTuple
from urllib.request import Request, urlopen
from zlib import crc32

import pandas as pd

import data
from check_api_football import find_key
from footy.europe import CL, CL_URL, CL_YEARS, MAIN_LEAGUES, TEAM_NAMES

# football-data.co.uk columns, home then away. Each becomes <name>_for and
# <name>_against, seen from one team. "fouls_for" is fouls that team committed.
STATISTICS = {"goals": ("FTHG", "FTAG"), "half": ("HTHG", "HTAG"), "xg": ("HxG", "AxG"), "shots": ("HS", "AS"),
              "target": ("HST", "AST"), "corners": ("HC", "AC"), "fouls": ("HF", "AF"), "reds": ("HR", "AR")}
LEAGUE_NAMES = {**data.LEAGUES, "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1", "N1": "Eredivisie",
                "P1": "Primeira Liga", "B1": "Belgian Pro League", "T1": "Super Lig", "G1": "Greek Super League",
                "SC0": "Scottish Premiership", CL: "Champions League"}
PAST_SEASONS = data.SEASONS[:-1]
MIN_MATCHES = 5    # with a statistic, before a team is rated on it
MIN_TEAMS = 10     # rated, before a rank means anything
REPEATS = 0.3      # correlation between half-seasons needed to drive a plan
# Scores 0.304 in past seasons, 0.25 in this one: too close to the line to trust.
TOO_CLOSE = {"conversion"}


# ---------------------------------------------------------------- Loading

def load_rows(code, season):
    """One dictionary per team and match, oldest first. Blank cells become None."""
    frame = pd.read_csv(data.URL.format(season=season, league=code), encoding="latin-1", on_bad_lines="skip")
    return team_rows(frame)


def team_rows(frame):
    frame = frame.dropna(subset=["HomeTeam", "AwayTeam"]).reset_index(drop=True)
    frame = frame.assign(Date=pd.to_datetime(frame["Date"], dayfirst=True, errors="coerce"))
    wanted = [column for pair in STATISTICS.values() for column in pair]
    numbers = frame.reindex(columns=wanted).apply(pd.to_numeric, errors="coerce")
    frame = frame[["Date", "HomeTeam", "AwayTeam"]].join(numbers).dropna(subset=["Date", "FTHG", "FTAG"])
    rows = []
    for match in frame.sort_values("Date", kind="stable").to_dict("records"):
        value = {column: None if pd.isna(match[column]) else match[column] for column in wanted}
        for venue, team, opponent in (("H", "HomeTeam", "AwayTeam"), ("A", "AwayTeam", "HomeTeam")):
            row = {"date": match["Date"], "team": match[team], "opponent": match[opponent], "venue": venue}
            for name, (home, away) in STATISTICS.items():
                ours, theirs = (home, away) if venue == "H" else (away, home)
                row[f"{name}_for"], row[f"{name}_against"] = value[ours], value[theirs]
            rows.append(row)
    return rows


def load_champions_league():
    """This season's Champions League results, as rows like the ones above.

    One request to football-data.org. The free plan gives goals and half-time
    goals only, so every other statistic stays None.
    """
    key = find_key("FOOTBALL_DATA_KEY")
    if not key or os.environ.get("FOOTY_RESULTS_URL"):  # no key, or working offline
        raise ValueError("no football-data.org key")
    with urlopen(Request(CL_URL.format(year=CL_YEARS[-1]), headers={"X-Auth-Token": key}), timeout=30) as response:
        return champions_league_rows(json.load(response)["matches"])


def champions_league_rows(matches):
    table = []
    for match in matches:
        full, half = match["score"].get("regularTime") or match["score"]["fullTime"], match["score"].get("halfTime") or {}
        if match["status"] != "FINISHED" or full["home"] is None or full["away"] is None:
            continue
        home, away = (match[side]["name"] for side in ("homeTeam", "awayTeam"))
        day = pd.Timestamp(match["utcDate"]).tz_convert("Europe/Paris")
        table.append({"Date": f"{day:%d/%m/%Y}", "HomeTeam": TEAM_NAMES.get(home, home), "AwayTeam": TEAM_NAMES.get(away, away),
                      "FTHG": full["home"], "FTAG": full["away"], "HTHG": half.get("home"), "HTAG": half.get("away")})
    return team_rows(pd.DataFrame(table)) if table else []


def by_team(rows):
    teams = defaultdict(list)
    for row in rows:
        teams[row["team"]].append(row)
    return dict(teams)


# ---------------------------------------------------------------- Measures

def values(rows, field):
    return [row[field] for row in rows if row[field] is not None]


def per_match(field, minus=None):
    """The average of a field, or of one field minus another."""
    def value(rows):
        if minus:
            found = [row[field] - row[minus] for row in rows if row[field] is not None and row[minus] is not None]
        else:
            found = values(rows, field)
        return statistics.mean(found) if len(found) >= MIN_MATCHES else None
    return value


def ratio(top, *bottom):
    """A total divided by a total, so matches with many shots count for more."""
    def value(rows):
        full = [row for row in rows if None not in (row[top], *(row[field] for field in bottom))]
        total = sum(row[field] for row in full for field in bottom)
        return sum(row[top] for row in full) / total if len(full) >= MIN_MATCHES and total else None
    return value


class Measure(NamedTuple):
    label: str
    unit: str
    high_is_good: bool
    value: Callable
    repeats: float | None   # first half-season against second; None: not measured
    matters: float = 0.0    # how strongly the first half goes with later goal difference


# The last two numbers are printed by this file's main().
# repeats: Premier League and La Liga, 2022/23 to 2025/26. Measures that need xG
#   have no past seasons, so theirs come from 11 leagues in this unfinished one.
# matters: those 11 leagues for every measure, so that they can be compared.
MEASURES = {
    "xg_for": Measure("Expected goals created", "per match", True, per_match("xg_for"), 0.61, 0.57),
    "xg_against": Measure("Expected goals allowed", "per match", False, per_match("xg_against"), 0.42, 0.47),
    "shots_for": Measure("Shots", "per match", True, per_match("shots_for"), 0.72, 0.55),
    "shots_against": Measure("Shots allowed", "per match", False, per_match("shots_against"), 0.72, 0.50),
    "target_for": Measure("Shots on target", "per match", True, per_match("target_for"), 0.74, 0.51),
    "target_against": Measure("Shots on target allowed", "per match", False, per_match("target_against"), 0.58, 0.50),
    "shot_share": Measure("Share of all shots", "percent", True, ratio("shots_for", "shots_for", "shots_against"), 0.74, 0.59),
    "corners_for": Measure("Corners won", "per match", True, per_match("corners_for"), 0.63, 0.44),
    "corners_against": Measure("Corners conceded", "per match", False, per_match("corners_against"), 0.50, 0.43),
    "first_half_for": Measure("Goals before half-time", "per match", True, per_match("half_for"), 0.53, 0.42),
    "second_half_for": Measure("Goals after half-time", "per match", True, per_match("goals_for", "half_for"), 0.54, 0.45),
    "second_half_against": Measure("Goals conceded after half-time", "per match", False,
                                   per_match("goals_against", "half_against"), 0.34, 0.39),
    "goals_for": Measure("Goals scored", "per match", True, per_match("goals_for"), 0.70, 0.53),
    "goals_against": Measure("Goals conceded", "per match", False, per_match("goals_against"), 0.48, 0.51),
    "fouls_for": Measure("Fouls committed", "per match", False, per_match("fouls_for"), 0.68, 0.06),
    "fouls_against": Measure("Fouls won", "per match", True, per_match("fouls_against"), 0.46, 0.02),
    # These describe the past only.
    "first_half_against": Measure("Goals conceded before half-time", "per match", False, per_match("half_against"), 0.25, 0.44),
    "finishing": Measure("Goals scored above expected", "per match", True, per_match("goals_for", "xg_for"), 0.19, 0.19),
    "chance_size": Measure("Expected goals per shot", "per shot", True, ratio("xg_for", "shots_for"), 0.22, 0.33),
    "conversion": Measure("Goals per shot", "percent", True, ratio("goals_for", "shots_for"), 0.30, 0.31),
    "accuracy": Measure("Shots that hit the target", "percent", True, ratio("target_for", "shots_for"), 0.14, 0.14),
    "red_cards": Measure("Red cards", "per match", False, per_match("reds_for"), 0.12, 0.14),
}


def can_drive(key):
    repeats = MEASURES[key].repeats
    return key not in TOO_CLOSE and repeats is not None and repeats >= REPEATS


def rate_league(rows):
    """{team: {measure: {"value", "rank", "of", "below", "exact", "average"}}}. Rank 1 is best.

    Values are rounded before they are ranked, so two teams that show the same
    number share a rank. Text is written from the exact ones: rounding a rounded
    number again can be off by one.
    """
    teams = by_team(rows)
    ratings = {team: {} for team in teams}
    for key, measure in MEASURES.items():
        league = {team: value for team, played in teams.items() if (value := measure.value(played)) is not None}
        if len(league) < MIN_TEAMS:
            continue
        average = statistics.mean(league.values())
        shown = {team: round(value, 3 if measure.unit != "per match" else 2) for team, value in league.items()}
        for team, value in shown.items():
            higher = sum(other > value for other in shown.values())
            lower = sum(other < value for other in shown.values())
            better, worse = (higher, lower) if measure.high_is_good else (lower, higher)
            ratings[team][key] = {"value": value, "rank": better + 1, "of": len(shown), "below": worse,
                                  "exact": league[team], "average": average}
    return ratings


# ---------------------------------------------------------------- Ranks in words

def quality(rating):
    """1 for the best in the league, 0 for the worst, so leagues of any size compare."""
    return 1 - (rating["rank"] - 1) / (rating["of"] - 1)


def level(rating):
    third = rating["of"] / 3
    return "strong" if rating["rank"] <= third else "weak" if rating["rank"] > 2 * third else "middling"


def in_league(name):
    return name if name in ("La Liga", "Serie A", "Ligue 1") else f"the {name}"


PLACES = ["the best", "second best", "third best", "fourth best", "fifth best", "sixth best"]
LAST_PLACES = ["the worst", "second worst", "third worst"]


def standing(rating, league):
    """A rank in words, such as "second worst in La Liga"."""
    where = in_league(league)
    if rating["below"] < len(LAST_PLACES):  # counted from the bottom, so ties are described fairly
        return f"{LAST_PLACES[rating['below']]} in {where}"
    if level(rating) == "strong":
        rank = rating["rank"]
        return f"{PLACES[rank - 1] if rank <= len(PLACES) else f'{ordinal(rank)} best'} in {where}"
    if level(rating) == "weak":
        return f"{ordinal(rating['rank'])} of {rating['of']} in {where}"
    return f"mid-table in {where}"


def name_league_once(text, *leagues):
    """"best in La Liga ... worst in La Liga" reads better without the second one."""
    for league in set(leagues):
        first, found, rest = text.partition(f" in {in_league(league)}")
        text = first + found + rest.replace(f" in {in_league(league)}", "")
    return text


def ordinal(number):
    ending = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def show(team, phrase, rating, mixed_leagues):
    digits = 1 if rating["value"] >= 3 else 2
    amount = phrase.format(f"{rating['exact']:.{digits}f}")
    where = f" in {in_league(team['competition'])}" if mixed_leagues else ""
    return (f"{team['name']} {amount} per match ({ordinal(rating['rank'])} of {rating['of']}{where}, "
            f"league average {rating['average']:.{digits}f})")


def whole_percents(chances):
    """Whole numbers that add up to 100. The same method as roundPercents in site/format.js.

    Every chance is rounded down, then the largest remainders get what is left,
    so text and bars never show two numbers for the same chance.
    """
    total = sum(chances)
    exact = [round(chance / total * 100, 9) for chance in chances]
    whole = [int(value) for value in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: (whole[i] - exact[i], i))
    for i in by_remainder[:100 - sum(whole)]:
        whole[i] += 1
    return whole


def pick(options, *seed):
    """The same wording every day for the same match, but not for every match."""
    return options[crc32("|".join(seed).encode()) % len(options)]


# ---------------------------------------------------------------- Repeatability

def standardise(numbers):
    """Distance from the average in standard deviations, so leagues can be pooled."""
    average, spread = statistics.mean(numbers), statistics.pstdev(numbers)
    return [(number - average) / spread if spread else 0.0 for number in numbers]


def half_seasons(rows):
    """(first half, second half) of every team's matches; a middle match is dropped."""
    return [(played[:len(played) // 2], played[-(len(played) // 2):]) for played in by_team(rows).values()]


def compare_halves(seasons, before, after):
    """(correlation, teams) between before(first half) and after(second half).

    Teams are compared within one league and season, then pooled. Otherwise a
    league with more shots than another would look like repeatability.
    """
    first, second = [], []
    for rows in seasons:
        pairs = [(before(early), after(late)) for early, late in half_seasons(rows)]
        pairs = [pair for pair in pairs if None not in pair]
        if len(pairs) >= MIN_TEAMS:
            early, late = zip(*pairs)
            first += standardise(early)
            second += standardise(late)
    return (statistics.correlation(first, second), len(first)) if first else (None, 0)


def wins_contrast(field):
    """How much more opponents had of something when the team failed to win."""
    def value(rows):
        won = values([row for row in rows if row["goals_for"] > row["goals_against"]], field)
        other = values([row for row in rows if row["goals_for"] <= row["goals_against"]], field)
        return statistics.mean(other) - statistics.mean(won) if won and other else None
    return value


def main():
    past = [load_rows(code, season) for code in data.LEAGUES for season in PAST_SEASONS]
    current = [load_rows(code, data.SEASONS[-1]) for code in data.LEAGUES]
    everywhere = [load_rows(code, data.SEASONS[-1]) for code in MAIN_LEAGUES]
    goal_difference = per_match("goals_for", "goals_against")
    samples = {"2022/23-2025/26": past, "2026/27 PL + La Liga": current, "2026/27, 11 leagues": everywhere}

    def show(result):
        return f"{result[0]:5.2f} (n={result[1]})" if result[1] else "    no data"

    print("Repeats: first half of a season against the second half, same measure")
    print("Matters: first half against goal difference in the second half\n")
    print(" " * 20 + "".join(f"{title + ' ' + kind:>32}" for title in samples for kind in ("repeats", "matters")))
    for key, measure in MEASURES.items():
        cells = [show(compare_halves(seasons, measure.value, after))
                 for seasons in samples.values() for after in (measure.value, goal_difference)]
        print(f"{key:20}" + "".join(f"{cell:>32}" for cell in cells))
    print("\nWhat opponents had more of when the team failed to win, 2022/23-2025/26:")
    for name in ("shots", "target", "corners", "fouls"):
        contrast = wins_contrast(f"{name}_against")
        print(f"{name:20}{show(compare_halves(past, contrast, contrast)):>16}")


if __name__ == "__main__":
    main()
