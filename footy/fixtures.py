"""Loads upcoming fixtures.

With a football-data.org key (FOOTBALL_DATA_KEY) they come from there: its dates
and kickoff times are kept up to date. Without one, or if it fails, they come
from openfootball, whose dates can be provisional.
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import pandas as pd

from check_api_football import find_key

DEFAULT_URL = (
    "https://raw.githubusercontent.com/openfootball/football.json/master/"
    "{season}/{file}.json"
)
TIMEOUT_SECONDS = 20

LEAGUE_FILES = {
    "E0": "en.1",
    "SP1": "es.1",
}

API_URL = "https://api.football-data.org/v4/competitions/{code}/matches?season={year}"
# league -> (football-data.org code, time zone of its grounds)
API_LEAGUES = {"E0": ("PL", "Europe/London"), "SP1": ("PD", "Europe/Madrid")}

# Maps openfootball and football-data.org club names (they are the same) to the football-data.co.uk names used in data.py.
TEAM_NAMES = {
    # Premier League (E0)
    "AFC Bournemouth": "Bournemouth",
    "Arsenal FC": "Arsenal",
    "Aston Villa FC": "Aston Villa",
    "Brentford FC": "Brentford",
    "Brighton & Hove Albion FC": "Brighton",
    "Chelsea FC": "Chelsea",
    "Coventry City FC": "Coventry",
    "Crystal Palace FC": "Crystal Palace",
    "Everton FC": "Everton",
    "Fulham FC": "Fulham",
    "Hull City AFC": "Hull",
    "Ipswich Town FC": "Ipswich",
    "Leeds United FC": "Leeds",
    "Liverpool FC": "Liverpool",
    "Manchester City FC": "Man City",
    "Manchester United FC": "Man United",
    "Newcastle United FC": "Newcastle",
    "Nottingham Forest FC": "Nott'm Forest",
    "Sunderland AFC": "Sunderland",
    "Tottenham Hotspur FC": "Tottenham",
    # La Liga (SP1)
    "Athletic Club": "Ath Bilbao",
    "CA Osasuna": "Osasuna",
    "Club Atlético de Madrid": "Ath Madrid",
    "Deportivo Alavés": "Alaves",
    "Elche CF": "Elche",
    "FC Barcelona": "Barcelona",
    "Getafe CF": "Getafe",
    "Levante UD": "Levante",
    "Málaga CF": "Malaga",
    "RC Celta de Vigo": "Celta",
    "RC Deportivo La Coruña": "La Coruna",
    "RCD Espanyol de Barcelona": "Espanol",
    "Rayo Vallecano de Madrid": "Vallecano",
    "Real Betis Balompié": "Betis",
    "Real Madrid CF": "Real Madrid",
    "Real Racing Club de Santander": "Santander",
    "Real Sociedad de Fútbol": "Sociedad",
    "Sevilla FC": "Sevilla",
    "Valencia CF": "Valencia",
    "Villarreal CF": "Villarreal",
}

COLUMNS = ["date", "time", "home", "away"]

_TIME_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})(?!\d)", re.ASCII)


def _format_season(season: str) -> str:
    """Convert short season code like '2627' to openfootball's '2026-27'."""
    if len(season) == 4 and season.isdigit():
        return f"20{season[:2]}-{season[2:]}"
    return season


def _read_json(source: str) -> object:
    """Read and parse JSON from an HTTP/file URL or a plain local path."""
    parsed = urlparse(source)
    # Plain local paths (including ones with spaces) have no URL scheme on POSIX.
    if parsed.scheme and len(parsed.scheme) > 1:
        with urlopen(source, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
    else:
        raw = Path(source).read_text(encoding="utf-8")
    return json.loads(raw)


def _is_played(match: dict) -> bool:
    """Return True if a match already has a recorded score (dict or list)."""
    score = match.get("score")
    if not score:
        return False
    if isinstance(score, dict):
        return any(v is not None and v != [] for v in score.values())
    return True


def _map_team(name: str) -> str:
    """Translate an openfootball team name to our canonical team name."""
    if name not in TEAM_NAMES:
        raise ValueError(
            f"Unknown team {name!r}; add it to TEAM_NAMES in footy/fixtures.py"
        )
    return TEAM_NAMES[name]


def _clean_time(raw_time: object) -> Optional[str]:
    """Parse a kickoff time into zero-padded 'HH:MM', or None if invalid/missing."""
    if not isinstance(raw_time, str):
        return None
    match = _TIME_RE.match(raw_time)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def _rows_from_api(league: str, season: str, key: str) -> list[dict]:
    """Unplayed fixtures from football-data.org, in the ground's local time."""
    code, zone = API_LEAGUES[league]
    request = Request(API_URL.format(code=code, year=f"20{season[:2]}"), headers={"X-Auth-Token": key})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        matches = json.load(response)["matches"]
    if not matches:
        raise ValueError("no matches listed")
    rows = []
    for match in matches:
        # TIMED has a kickoff time, SCHEDULED only a day. Others are played,
        # under way, or postponed without a new date.
        if match["status"] not in ("TIMED", "SCHEDULED"):
            continue
        kickoff = pd.Timestamp(match["utcDate"]).tz_convert(zone).tz_localize(None)
        rows.append({
            "date": kickoff.normalize(),
            "time": f"{kickoff:%H:%M}" if match["status"] == "TIMED" else None,
            "home": _map_team(match["homeTeam"]["name"]),
            "away": _map_team(match["awayTeam"]["name"]),
        })
    return rows


def load_fixtures(league: str, season: str = "2627") -> pd.DataFrame:
    """Load unplayed fixtures for a league and season as a sorted DataFrame."""
    if league not in LEAGUE_FILES:
        raise ValueError(f"Unknown league {league!r}; expected one of {list(LEAGUE_FILES)}")

    key = None if os.environ.get("FOOTY_FIXTURES_URL") else find_key("FOOTBALL_DATA_KEY")
    if key:
        try:
            return _as_frame(_rows_from_api(league, season, key))
        except Exception as error:  # networks and parsers fail in many ways
            print(f"warning: football-data.org fixtures failed for {league} "
                  f"({type(error).__name__}: {error}); using openfootball", file=sys.stderr)
    return _as_frame(_rows_from_openfootball(league, season))


def _rows_from_openfootball(league: str, season: str) -> list[dict]:
    # Read env var at call time so tests and scripts can override it dynamically.
    template = os.environ.get("FOOTY_FIXTURES_URL") or DEFAULT_URL
    source = template.format(
        season=_format_season(season),
        file=LEAGUE_FILES[league],
    )
    payload = _read_json(source)
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        raise ValueError(f"Fixture source has no matches list: {source!r}")

    rows = []
    for match in payload["matches"]:
        if _is_played(match):
            continue
        date = pd.to_datetime(match["date"]).normalize()
        time_str = _clean_time(match.get("time"))
        rows.append({
            "date": date,
            "time": time_str,
            "home": _map_team(match["team1"]),
            "away": _map_team(match["team2"]),
        })

    return rows


def _as_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame({
            "date": pd.Series(dtype="datetime64[ns]"),
            "time": pd.Series(dtype="object"),
            "home": pd.Series(dtype="object"),
            "away": pd.Series(dtype="object"),
        })

    # Sort in Python so None stays Python None (never NaN) and sorts last within a day.
    rows.sort(key=lambda r: (r["date"], r["time"] is None, r["time"] or ""))
    fixtures = pd.DataFrame(rows, columns=COLUMNS)
    # pandas 3 would store this as text and turn None into NaN.
    fixtures["time"] = pd.Series([row["time"] for row in rows], dtype="object")
    return fixtures
