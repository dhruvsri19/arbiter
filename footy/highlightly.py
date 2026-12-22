"""Translates saved Highlightly answers into the shape footy/tactics.py reads.

tactics.py was written for API-Football. Translating here means both sources
share the same counting code, and a third source would need only a new file.
"""
import html
import json
import sys
from pathlib import Path

from footy import tactics
from footy.collect_current import FOLDER, is_finished

# Highlightly name -> the name used in the results data, where they differ.
TEAM_NAMES = {
    "Hull City": "Hull",
    "Manchester City": "Man City",
    "Manchester United": "Man United",
    "Newcastle United": "Newcastle",
    "Nottingham Forest": "Nott'm Forest",
    "Athletic Club": "Ath Bilbao",
    "Atletico Madrid": "Ath Madrid",
    "Celta Vigo": "Celta",
    "Deportivo La Coruna": "La Coruna",
    "Espanyol": "Espanol",
    "Racing Santander": "Santander",
    "Rayo Vallecano": "Vallecano",
    "Real Betis": "Betis",
    "Real Sociedad": "Sociedad",
}
POSITIONS = {"Goalkeeper": "G", "Defender": "D", "Midfielder": "M", "Forward": "F"}
GOALS = {"Goal", "Penalty", "Own Goal"}  # an own goal is listed under the side that gets it


def load_season(cache, code):
    """The league's matches from the newest complete list, or [] if there is none.

    A list comes in pages, so one can be cut short when the requests run out.
    """
    days = {}
    for file in (cache / FOLDER).glob(f"season_{code}_*_*.json"):
        days.setdefault(file.stem.split("_")[2], []).append(file)
    for day in sorted(days, reverse=True):
        try:
            pages = [json.loads(file.read_text(encoding="utf-8")) for file in days[day]]
            matches = {match["id"]: match for page in pages for match in page["data"]}
            if len(matches) >= pages[0]["pagination"]["totalCount"]:
                return sorted(matches.values(), key=lambda match: match["date"])
        except (ValueError, KeyError, TypeError) as error:
            print(f"warning: unreadable {code} season list from {day}: {type(error).__name__}", file=sys.stderr)
    return []


def translate_fixture(match):
    home_goals, away_goals = (int(n) for n in match["state"]["score"]["current"].split(" - "))
    return {
        "fixture": {"id": match["id"], "date": match["date"], "status": {"short": "FT"}},
        "league": {"season": match["league"]["season"]},
        "teams": {side: {"id": match[f"{side}Team"]["id"], "name": team_name(match[f"{side}Team"])}
                  for side in ("home", "away")},
        "goals": {"home": home_goals, "away": away_goals},
    }


def team_name(team):
    return TEAM_NAMES.get(team["name"], team["name"])


def clean(name):
    """'L.  O&apos;Nien' -> "L. O'Nien"."""
    return " ".join(html.unescape(name).split())


def translate_lineups(raw):
    def rows(players):
        return [{"player": {"id": p["id"], "name": clean(p["name"]), "pos": POSITIONS.get(p["position"])}}
                for p in players]

    return [{"team": {"id": side["id"]}, "formation": side["formation"],
             "startXI": rows(p for line in side["initialLineup"] for p in line),
             "substitutes": rows(side["substitutes"])}
            for side in (raw["homeTeam"], raw["awayTeam"])]


def translate_statistics(raw):
    """Statistics are an extra, so if they are unreadable the match goes without."""
    try:
        return [{"team": {"id": side["team"]["id"]},
                 "statistics": [{"type": s["displayName"], "value": s["value"]} for s in side["statistics"]]}
                for side in raw or []]
    except (KeyError, TypeError, AttributeError):
        return []


def translate_event(event):
    minute, _, extra = event["time"].partition("+")
    kind, detail = event["type"], ""
    if kind in GOALS:
        kind, detail = "Goal", kind
    elif kind == "Substitution":
        kind = "subst"
    elif kind == "Red Card":
        kind, detail = "Card", "Red Card"
    # For a substitution, playerId goes off and assistingPlayerId comes on.
    return {"time": {"elapsed": int(minute), "extra": int(extra or 0)}, "team": event["team"],
            "type": kind, "detail": detail,
            "player": {"id": event["playerId"]}, "assist": {"id": event["assistingPlayerId"]}}


def load_history(cache, code):
    """(finished fixtures, usable matches, [(fixture, why it was left out)])."""
    fixtures, history, left_out = [], [], []
    for match in load_season(cache, code):
        try:
            if is_finished(match):
                fixtures.append(translate_fixture(match))
        except (KeyError, TypeError, AttributeError, ValueError):  # such as a missing score
            print(f"warning: skipped unreadable {code} match {match.get('id')}", file=sys.stderr)
    for fixture in fixtures:
        lineups, events, statistics = (tactics.read_detail(Path(cache) / FOLDER, kind, fixture["fixture"]["id"])
                           for kind in ("lineups", "events", "statistics"))
        if lineups is None or events is None:
            continue  # not downloaded yet
        try:
            history.append(tactics.build_match(
                fixture, translate_lineups(lineups), [translate_event(e) for e in events],
                translate_statistics(statistics)))
        except (KeyError, TypeError, AttributeError):
            left_out.append((fixture, "unreadable details"))
        except ValueError as error:
            left_out.append((fixture, str(error)))
    return fixtures, history, left_out
