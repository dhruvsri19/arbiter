"""Reads match results from sources that allow a public website.

    past seasons    openfootball (public domain)
    this season     football-data.org, with the key FOOTBALL_DATA_KEY
    match numbers   Highlightly's statistics, already saved by footy/collect_current.py
                    (shots, corners, fouls and expected goals; Premier League and La Liga)

read(season, league) gives them as one table with the column names of the
football-data.co.uk files, which the rest of the code was written for. Set
FOOTY_RESULTS_URL to a template such as /my/folder/{season}_{league}.csv to read
files of that kind instead.
"""
import json
import math
import os
import sys
import time
from functools import lru_cache
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pandas as pd

from check_api_football import find_key

ORG_URL = "https://api.football-data.org/v4/competitions/{code}/matches?season={year}"
OPEN_URL = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{file}.json"
CURRENT = "2627"
TIMEOUT = 30
PER_MINUTE = 9  # football-data.org allows 10 requests a minute

# league -> (openfootball file, football-data.org code or None, time zone of its grounds)
# Without a code there are no results for this season: the free plan leaves that league out.
LEAGUES = {
    "E0": ("en.1", "PL", "Europe/London"), "SP1": ("es.1", "PD", "Europe/Madrid"),
    "I1": ("it.1", "SA", "Europe/Rome"), "D1": ("de.1", "BL1", "Europe/Berlin"),
    "F1": ("fr.1", "FL1", "Europe/Paris"), "N1": ("nl.1", "DED", "Europe/Amsterdam"),
    "P1": ("pt.1", "PPL", "Europe/Lisbon"),
}
COLUMNS = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR", "HTHG", "HTAG"]

# Highlightly's label -> our columns, home then away. Shots are added up from their parts.
STATISTICS = {"Expected Goals": ("HxG", "AxG"), "Shots on target": ("HST", "AST"), "Corners": ("HC", "AC"),
              "Fouls": ("HF", "AF"), "Red cards": ("HR", "AR")}
SHOTS = ("Shots on target", "Shots off target", "Blocked shots")
STATISTIC_COLUMNS = [*(column for pair in STATISTICS.values() for column in pair), "HS", "AS"]
# Ranks compare teams, so they need nearly every match. Below this share the numbers are left out.
ENOUGH = 0.8

# Clubs whose name differs from the one used on the site. The clubs of this season's
# Premier League, La Liga and Champions League are in fixtures.py and europe.py.
TEAM_NAMES = {
    # England and Spain, relegated since 2022
    "Burnley FC": "Burnley", "Leicester City FC": "Leicester", "Luton Town FC": "Luton",
    "Sheffield United FC": "Sheffield United", "Southampton FC": "Southampton", "West Ham United FC": "West Ham",
    "Wolverhampton Wanderers FC": "Wolves", "CD Leganés": "Leganes", "Cádiz CF": "Cadiz", "Granada CF": "Granada",
    "RCD Mallorca": "Mallorca", "Real Oviedo": "Oviedo", "Real Valladolid CF": "Valladolid",
    "UD Almería": "Almeria", "UD Las Palmas": "Las Palmas",
    # Italy
    "AC Monza": "Monza", "AC Pisa 1909": "Pisa", "ACF Fiorentina": "Fiorentina", "Cagliari Calcio": "Cagliari",
    "Empoli FC": "Empoli", "Frosinone Calcio": "Frosinone", "Genoa CFC": "Genoa", "Hellas Verona FC": "Verona",
    "Parma Calcio 1913": "Parma", "Spezia Calcio": "Spezia", "Torino FC": "Torino", "UC Sampdoria": "Sampdoria",
    "US Cremonese": "Cremonese", "US Lecce": "Lecce", "US Salernitana 1919": "Salernitana",
    "US Sassuolo Calcio": "Sassuolo", "Udinese Calcio": "Udinese", "Venezia FC": "Venezia",
    # Germany
    "1. FC Heidenheim 1846": "Heidenheim", "1. FC Köln": "FC Koln", "1. FSV Mainz 05": "Mainz",
    "Borussia Mönchengladbach": "M'gladbach", "FC Augsburg": "Augsburg", "FC Schalke 04": "Schalke 04",
    "FC St. Pauli 1910": "St Pauli", "Hamburger SV": "Hamburg", "Hertha BSC": "Hertha", "SC Freiburg": "Freiburg",
    "SC Paderborn 07": "Paderborn", "SV 07 Elversberg": "Elversberg", "SV Darmstadt 98": "Darmstadt",
    "SV Werder Bremen": "Werder Bremen", "TSG 1899 Hoffenheim": "Hoffenheim", "VfL Bochum 1848": "Bochum",
    "VfL Wolfsburg": "Wolfsburg",
    # France
    "AC Ajaccio": "Ajaccio", "AJ Auxerre": "Auxerre", "AS Monaco": "Monaco", "AS Saint-Étienne": "St Etienne",
    "Angers SCO": "Angers", "Clermont Foot 63": "Clermont", "ES Troyes AC": "Troyes", "ESTAC Troyes": "Troyes",
    "FC Lorient": "Lorient", "FC Metz": "Metz", "FC Nantes": "Nantes", "Le Havre AC": "Le Havre",
    "Le Mans FC": "Le Mans", "Montpellier HSC": "Montpellier", "OGC Nice": "Nice", "Olympique Lyonnais": "Lyon",
    "Olympique Marseille": "Marseille", "Paris Saint-Germain": "Paris SG", "RC Lens": "Lens",
    "RC Strasbourg": "Strasbourg", "RC Strasbourg Alsace": "Strasbourg", "Stade Rennais": "Rennes",
    "Stade Rennais FC 1901": "Rennes", "Stade de Reims": "Reims", "Toulouse FC": "Toulouse",
    # The Netherlands
    "ADO Den Haag": "Den Haag", "AZ": "AZ Alkmaar", "Almere City FC": "Almere City", "FC Groningen": "Groningen",
    "FC Twente": "Twente", "FC Twente '65": "Twente", "FC Utrecht": "Utrecht", "FC Volendam": "Volendam",
    "Fortuna Sittard": "For Sittard", "Heracles Almelo": "Heracles", "NEC": "Nijmegen", "NEC Nijmegen": "Nijmegen",
    "PEC Zwolle": "Zwolle", "RKC Waalwijk": "Waalwijk", "SBV Excelsior": "Excelsior", "SBV Vitesse": "Vitesse",
    "SC Cambuur": "Cambuur", "SC Cambuur-Leeuwarden": "Cambuur", "SC Heerenveen": "Heerenveen",
    "sc Heerenveen": "Heerenveen", "Telstar 1963": "Telstar", "Willem II Tilburg": "Willem II",
    # Portugal
    "Académico de Viseu FC": "Academico Viseu", "Boavista FC": "Boavista", "CD Nacional": "Nacional",
    "CD Santa Clara": "Santa Clara", "CD Tondela": "Tondela", "CF Estrela da Amadora": "Estrela",
    "CS Marítimo": "Maritimo", "Casa Pia AC": "Casa Pia", "FC Alverca": "Alverca", "FC Arouca": "Arouca",
    "FC Famalicão": "Famalicao", "FC Vizela": "Vizela", "GD Chaves": "Chaves", "GD Estoril": "Estoril",
    "GD Estoril Praia": "Estoril", "Gil Vicente FC": "Gil Vicente", "Moreirense FC": "Moreirense",
    "Paços de Ferreira": "Pacos Ferreira", "Portimonense SC": "Portimonense", "Rio Ave FC": "Rio Ave",
    "SC Farense": "Farense", "SL Benfica": "Benfica", "Sporting Braga": "Sp Braga", "Sporting CP": "Sp Lisbon",
    "Vitória Guimarães": "Guimaraes", "Vitória SC": "Guimaraes",
}
# Written the same in every source.
SAME_NAME = {"Holstein Kiel", "Paris FC", "Boavista", "Gil Vicente", "AVS", "AZ Alkmaar", "FC Emmen", "Feyenoord",
             "Go Ahead Eagles", "NAC Breda", "PSV Eindhoven", "Sparta Rotterdam", "Vitesse"}


class NoResults(Exception):
    """This league has no results for this season in any source we may use."""


# ---------------------------------------------------------------- football-data.org

_asked = []  # when we asked, to stay below the limit per minute


def _wait_for_a_free_place():
    now = time.monotonic()
    _asked[:] = [moment for moment in _asked if now - moment < 60]
    if len(_asked) >= PER_MINUTE:
        time.sleep(60 - (now - _asked[0]))
    _asked.append(time.monotonic())


@lru_cache(maxsize=None)
def org_matches(code, year, key):
    """Every match of a competition's season. Asked once per run, however many modules need it."""
    request = Request(ORG_URL.format(code=code, year=year), headers={"X-Auth-Token": key})
    for last_try in (False, True):
        _wait_for_a_free_place()
        try:
            with urlopen(request, timeout=TIMEOUT) as response:
                return json.load(response)["matches"]
        except HTTPError as error:
            if error.code != 429 or last_try:
                raise
            time.sleep(60)  # another step of the daily job used up this minute


def org_season(league, year, key):
    """A league's whole season. A list cut short would look like a season with fewer results."""
    matches = org_matches(LEAGUES[league][1], year, key)
    teams = {match[side]["name"] for match in matches for side in ("homeTeam", "awayTeam")}
    if not matches or len(matches) < len(teams) * (len(teams) - 1):  # everyone plays everyone twice
        raise ValueError(f"only {len(matches)} matches listed for {len(teams)} teams")
    return matches


def goals_after_90(match):
    """(full time, half time) goals. fullTime can include extra time, so regularTime goes first."""
    score = match["score"]
    return score.get("regularTime") or score["fullTime"], score.get("halfTime") or {}


def _from_org(league, year, key):
    zone = LEAGUES[league][2]
    rows = []
    for match in org_season(league, year, key):
        if match["status"] != "FINISHED":
            continue
        home, away = match["homeTeam"]["name"], match["awayTeam"]["name"]
        full, half = goals_after_90(match)
        if full["home"] is None or full["away"] is None:
            print(f"warning: left out {home} v {away}: finished, but no score", file=sys.stderr)
            continue
        kickoff = pd.Timestamp(match["utcDate"]).tz_convert(zone)
        rows.append((f"{kickoff:%d/%m/%Y}", home, away, full["home"], full["away"], half.get("home"), half.get("away")))
    return rows


# ---------------------------------------------------------------- openfootball

def _from_openfootball(league, season):
    url = OPEN_URL.format(season=f"20{season[:2]}-{season[2:]}", file=LEAGUES[league][0])
    with urlopen(url, timeout=TIMEOUT) as response:
        matches = json.load(response)["matches"]
    rows = []
    for match in matches:
        score = match.get("score") or {}
        score = score if isinstance(score, dict) else {"ft": score}  # some seasons list only the final score
        if not score.get("ft"):
            continue
        half = score.get("ht") or (None, None)
        date = pd.Timestamp(match["date"])
        rows.append((f"{date:%d/%m/%Y}", match["team1"], match["team2"], *score["ft"], *half))
    return rows


# ---------------------------------------------------------------- One table

def team_name(name):
    """The name used on the site, for a name from football-data.org or openfootball."""
    from footy import europe, fixtures  # they read their matches from this module
    for names in (TEAM_NAMES, fixtures.TEAM_NAMES, europe.TEAM_NAMES):
        if name in names:
            return names[name]
    if name not in SAME_NAME:
        # Two spellings of one club would split its results without any error.
        print(f"warning: unknown club {name!r}; add it to TEAM_NAMES in footy/results.py", file=sys.stderr)
    return name


def as_table(rows):
    table = pd.DataFrame(rows, columns=[column for column in COLUMNS if column != "FTR"])
    names = {name: team_name(name) for name in sorted({*table["HomeTeam"], *table["AwayTeam"]})}
    table = table.assign(HomeTeam=table["HomeTeam"].map(names), AwayTeam=table["AwayTeam"].map(names))
    ahead = table["FTHG"].astype(float) - table["FTAG"].astype(float)
    return table.assign(FTR=["H" if gap > 0 else "A" if gap < 0 else "D" for gap in ahead])[COLUMNS]


def read(season, league):
    """One league's played matches of a season."""
    if template := os.environ.get("FOOTY_RESULTS_URL"):
        return pd.read_csv(template.format(season=season, league=league), encoding="latin-1", on_bad_lines="skip")
    if league not in LEAGUES:
        raise NoResults(league)
    return _read(season, league).copy()


@lru_cache(maxsize=None)
def _read(season, league):
    key = find_key("FOOTBALL_DATA_KEY") if season == CURRENT else None
    if key:
        rows = _from_org(league, f"20{season[:2]}", key)
    else:
        if season == CURRENT:
            print(f"warning: no FOOTBALL_DATA_KEY, so {league} has openfootball's results, which can be months old",
                  file=sys.stderr)
        rows = _from_openfootball(league, season)
    table = as_table(rows)
    return add_statistics(table, league) if season == CURRENT else table


# ---------------------------------------------------------------- Shots, corners, fouls and xG

def add_statistics(table, league, cache=None):
    """The table with Highlightly's saved numbers beside the results, blank where there are none."""
    from footy import collect_current, highlightly, tactics
    if league not in collect_current.LEAGUES or table.empty:
        return table
    folder = cache or collect_current.CACHE
    rows = []
    for fixture in highlightly.load_fixtures(folder, league):
        sides = fixture["teams"]
        raw = tactics.read_detail(folder / collect_current.FOLDER, "statistics", fixture["fixture"]["id"])
        numbers = match_numbers(raw, sides["home"]["id"], sides["away"]["id"])
        if numbers:
            rows.append({"HomeTeam": sides["home"]["name"], "AwayTeam": sides["away"]["name"], **numbers})
    have = pd.DataFrame(rows, columns=["HomeTeam", "AwayTeam", *STATISTIC_COLUMNS])
    # Each pairing is played once a season at each ground.
    joined = table.merge(have.drop_duplicates(["HomeTeam", "AwayTeam"]), how="left", on=["HomeTeam", "AwayTeam"])
    share = joined["HS"].notna().mean()
    if share < ENOUGH:
        print(f"warning: {league} has statistics for only {share:.0%} of its matches, so they are left out", file=sys.stderr)
        return table
    return joined


def as_number(value):
    """3, 1.09 or "3" as a number; anything else is unknown."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def match_numbers(raw, home, away):
    """{our column: number or None} for one match, or {} if the answer is missing or unreadable."""
    try:
        sides = {side["team"]["id"]: {s["displayName"]: as_number(s["value"]) for s in side["statistics"]} for side in raw or []}
        pair = [sides[home], sides[away]]
    except (KeyError, TypeError):
        return {}
    numbers = {column: side.get(label) for label, columns in STATISTICS.items() for column, side in zip(columns, pair)}
    for column, side in zip(("HS", "AS"), pair):
        parts = [side.get(label) for label in SHOTS]
        numbers[column] = None if None in parts else sum(parts)
    return numbers
