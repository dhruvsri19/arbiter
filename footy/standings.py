"""Downloads the current league tables from football-data.org.

    python3 -m footy.standings [--out site/data/standings.json]

One request per competition, with the same free key as the fixtures. The tables
are taken as they are published, not added up from results here, because only the
league knows about deducted points and its own rules for teams level on points.
A table that looks wrong is left out: no table is better than a false one.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import data
from check_api_football import find_key
from footy import europe, fixtures
from footy.build import CURRENT_SEASON, DEFAULT_OUT, describe, write_atomically

URL = "https://api.football-data.org/v4/competitions/{code}/{what}?season={year}"
OUT = DEFAULT_OUT.parent / "standings.json"
# league -> (football-data.org code, stage with the table, teams in it, their names in our data)
COMPETITIONS = {
    "E0": ("PL", "REGULAR_SEASON", 20, fixtures.TEAM_NAMES),
    "SP1": ("PD", "REGULAR_SEASON", 20, fixtures.TEAM_NAMES),
    europe.CL: ("CL", "LEAGUE_STAGE", 36, europe.TEAM_NAMES),
}
NAMES = {**data.LEAGUES, europe.CL: "Champions League"}
NUMBERS = {"position": "position", "played": "playedGames", "won": "won", "drawn": "draw", "lost": "lost",
           "goals_for": "goalsFor", "goals_against": "goalsAgainst", "points": "points"}
MINUTE = 61  # the free plan allows 10 requests a minute, shared with the other data steps


def fetch(code, key, what="standings"):
    request = Request(URL.format(code=code, what=what, year=f"20{CURRENT_SEASON[:2]}"), headers={"X-Auth-Token": key})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except OSError as error:  # an answer with an error code, a timeout or a lost connection
        if isinstance(error, HTTPError) and error.code != 429 and error.code < 500:
            raise
    time.sleep(MINUTE)  # too many requests in this minute, or a hiccup on their side: once more in the next
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def read_table(league, content):
    """The rows of one league's table, in order, or ValueError if they can't be right."""
    _, stage, size, names = COMPETITIONS[league]
    if not content["season"]["startDate"].startswith(f"20{CURRENT_SEASON[:2]}"):
        raise ValueError(f"the table is from another season ({content['season']['startDate']})")
    tables = [entry["table"] for entry in content["standings"] if entry["type"] == "TOTAL" and entry["stage"] == stage]
    if len(tables) != 1 or len(tables[0]) != size:
        raise ValueError(f"expected one table of {size} teams, got {[len(table) for table in tables]}")
    rows = sorted((read_row(row, names) for row in tables[0]), key=lambda row: row["position"])
    if len({row["team"] for row in rows}) != size:
        raise ValueError("a team is listed twice")
    return rows


def read_row(row, names):
    name = row["team"]["name"]
    if not name:
        raise ValueError("a team has no name")
    numbers = {ours: row[theirs] for ours, theirs in NUMBERS.items()}
    if not all(type(value) is int for value in numbers.values()):
        raise ValueError(f"a number is missing for {name}")
    if numbers["won"] + numbers["drawn"] + numbers["lost"] != numbers["played"]:
        raise ValueError(f"wins, draws and losses don't add up for {name}")
    earned = 3 * numbers["won"] + numbers["drawn"]
    if numbers["points"] > earned:
        raise ValueError(f"more points than {name} can have")
    return {"team": names.get(name, name), **numbers, "deducted": earned - numbers["points"]}


def collect(key):
    """Every table that could be read. One that fails does not take the others with it."""
    leagues = []
    for league, (code, *_) in COMPETITIONS.items():
        try:
            leagues.append({"code": league, "name": NAMES[league], "rows": read_table(league, fetch(code, key))})
        except Exception as error:  # networks and parsers fail in many ways
            print(f"warning: no {league} table: {describe(error)}", file=sys.stderr)
    return leagues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    out = parser.parse_args(argv).out
    key = find_key("FOOTBALL_DATA_KEY")
    leagues = collect(key) if key else []
    if not leagues:
        print("error: no league tables" + ("" if key else ": FOOTBALL_DATA_KEY is missing"), file=sys.stderr)
        return 1
    content = {"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "leagues": leagues}
    write_atomically(out, json.dumps(content, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {len(leagues)} league tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
