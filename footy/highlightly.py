"""Translates saved Highlightly answers into the shape footy/tactics.py reads.

tactics.py was written for API-Football. Translating here means both sources
share the same counting code, and a third source would need only a new file.
"""
import html
import sys
import unicodedata
from pathlib import Path

from footy import tactics
from footy.collect_current import FOLDER, is_finished, load_season

# Highlightly name, without accents -> the name used in the results data, where
# they differ. Some teams have two entries because sources spell them both ways.
TEAM_NAMES = {
    "Hull City": "Hull",
    "Manchester City": "Man City",
    "Manchester United": "Man United",
    "Newcastle United": "Newcastle",
    "Nottingham Forest": "Nott'm Forest",
    "Athletic Bilbao": "Ath Bilbao",
    "Athletic Club": "Ath Bilbao",
    "Atletico Madrid": "Ath Madrid",
    "Celta Vigo": "Celta",
    "Celta de Vigo": "Celta",
    "Sevilla FC": "Sevilla",
    "Deportivo Alaves": "Alaves",
    "Deportivo La Coruna": "La Coruna",
    "Espanyol": "Espanol",
    "Racing Santander": "Santander",
    "Rayo Vallecano": "Vallecano",
    "Real Betis": "Betis",
    "Real Sociedad": "Sociedad",
}
POSITIONS = {"Goalkeeper": "G", "Defender": "D", "Midfielder": "M", "Forward": "F"}
GOALS = {"Goal", "Penalty", "Own Goal"}  # an own goal is listed under the side that gets it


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
    plain = without_accents(team["name"])
    return TEAM_NAMES.get(plain, plain)


def without_accents(text):
    """'Atlético' -> 'Atletico': splits each letter from its accent, then drops the accent."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean(name):
    """'L.  O&apos;Nien' -> "L. O'Nien"."""
    return " ".join(html.unescape(name).split())


def translate_lineups(raw):
    """Highlightly nests the starters in lines, each from left to right.

    We number them as "line:slot", which is how API-Football writes its "grid".
    """
    def row(player, grid=None):
        return {"player": {"id": player["id"], "name": clean(player["name"]),
                           "pos": POSITIONS.get(player["position"]), "grid": grid}}

    return [{"team": {"id": side["id"]}, "formation": side["formation"],
             "startXI": [row(p, f"{number}:{slot}") for number, line in enumerate(side["initialLineup"], 1)
                         for slot, p in enumerate(line, 1)],
             "substitutes": [row(p) for p in side["substitutes"]]}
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


def load_fixtures(cache, code):
    """The league's finished matches, oldest first."""
    fixtures = []
    for match in load_season(cache, code):
        try:
            if is_finished(match):
                fixtures.append(translate_fixture(match))
        except (KeyError, TypeError, AttributeError, ValueError):  # such as a missing score
            print(f"warning: skipped unreadable {code} match {match.get('id')}", file=sys.stderr)
    return fixtures


def load_lineups(cache, number):
    """(lineups, events) of one match, each None if not downloaded."""
    lineups, events = (tactics.read_detail(Path(cache) / FOLDER, kind, number) for kind in ("lineups", "events"))
    return (translate_lineups(lineups) if lineups else None,
            [translate_event(e) for e in events] if events else None)


def load_history(cache, code):
    """(finished fixtures, usable matches, [(fixture, why it was left out)])."""
    fixtures, history, left_out = load_fixtures(cache, code), [], []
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
