"""Downloads the lineups that footy/lineups.py needs, for all three competitions.

    python3 -m footy.collect_lineups [--max-highlightly 90] [--max-api-football 95]

Premier League and La Liga teams come from Highlightly (footy/collect_current.py).
It has no Champions League, so every other Champions League team comes from two
free sources that complete each other:

- TheSportsDB lists the matches of a round, with API-Football's number for each.
- API-Football has the lineups. Its free plan refuses to list this season's
  matches, but answers when asked for one match by number.

API-Football allows 100 requests a day, and one match needs up to 3. Every
answer is saved to api_cache/champions_league/, so stopping halfway loses
nothing: the next run carries on. Run footy.build first, because the upcoming
fixtures decide which teams matter most.
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from check_api_football import find_key
from footy import collect, collect_current, tactics
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.build import write_atomically
from footy.collect_current import FAILURES, MATCH_LENGTH, SEASON

FOLDER = "champions_league"
ROUNDS_URL = "https://www.thesportsdb.com/api/v1/json/123/eventsround.php"  # 123 is the public free key
CHAMPIONS_LEAGUE = 4480
ROUNDS = range(1, 9)  # the league stage; the knockout rounds would have to be added
FIRST_DAY = f"{SEASON}-09-01"  # rounds 1 to 3 also list the summer's qualifying matches
FINISHED = {"FT", "AET", "PEN"}
NEWEST_ROUNDS = 3  # enough lineups for a first suggestion
RETRY_DAYS = 3  # an empty answer about a match this recent may still be filled in

# TheSportsDB name -> the name in predictions.json. Every team is listed, even
# where both agree, so that a team we have never checked is noticed.
TEAM_NAMES = {
    "AEK Athens": "AEK", "Arsenal": "Arsenal", "Aston Villa": "Aston Villa", "Atlético Madrid": "Ath Madrid",
    "Barcelona": "Barcelona", "Bayern Munich": "Bayern Munich", "Bodø/Glimt": "Bodo/Glimt",
    "Borussia Dortmund": "Dortmund", "Club Brugge": "Club Brugge", "Como": "Como", "Fenerbahçe": "Fenerbahce",
    "Feyenoord": "Feyenoord", "Galatasaray": "Galatasaray", "Inter Milan": "Inter", "LASK": "LASK", "Lens": "Lens",
    "Lille": "Lille", "Liverpool": "Liverpool", "Manchester City": "Man City", "Manchester United": "Man United",
    "Napoli": "Napoli", "PSV Eindhoven": "PSV Eindhoven", "Paris Saint-Germain": "Paris SG", "Porto": "Porto",
    "RB Leipzig": "RB Leipzig", "Real Betis": "Betis", "Real Madrid": "Real Madrid", "Roma": "Roma",
    "Sabah Baku": "Sabah FK", "Shakhtar Donetsk": "FK Shakhtar Donetsk", "Slavia Prague": "SK Slavia Praha",
    "Slovan Bratislava": "ŠK Slovan Bratislava", "Sporting CP": "Sp Lisbon", "Stuttgart": "Stuttgart",
    "Viking": "Viking", "Villarreal": "Villarreal",
}
# football-data.co.uk has no shots or corners for these teams' own leagues, so
# their Champions League statistics are the only ones we can get.
NO_DOMESTIC_STATISTICS = {"LASK", "Bodo/Glimt", "SK Slavia Praha", "ŠK Slovan Bratislava", "Sabah FK", "Viking",
                          "FK Shakhtar Donetsk"}


# ---------------------------------------------------------------- The list of matches

def fetch_round(number):
    query = urllib.parse.urlencode({"id": CHAMPIONS_LEAGUE, "r": number, "s": f"{SEASON}-{SEASON + 1}"})
    request = urllib.request.Request(f"{ROUNDS_URL}?{query}", headers={"User-Agent": "matchday-model"})
    time.sleep(2.1)  # 30 requests a minute
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def read_round(cache, number):
    """One saved round's main-stage matches, or [] if it is missing or damaged."""
    try:
        answer = json.loads((cache / FOLDER / f"round_{number}.json").read_text(encoding="utf-8"))
        return [e for e in answer["events"] or [] if e["dateEvent"] >= FIRST_DAY]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def round_is_current(events, now):
    """False without matches, or once a match should have ended but has no result."""
    ended = f"{now - MATCH_LENGTH:%Y-%m-%dT%H:%M}"
    return bool(events) and all(e["strStatus"] in FINISHED or (e["strTimestamp"] or "9999") >= ended for e in events)


def refresh_rounds(cache, now):
    """Asks again for each round that may have changed. True unless a request failed."""
    worked = True
    for number in ROUNDS:
        if round_is_current(read_round(cache, number), now):
            continue
        try:
            answer = fetch_round(number)
            if answer.get("events"):  # never swap a list we have for an empty one
                write_atomically(cache / FOLDER / f"round_{number}.json", json.dumps(answer, ensure_ascii=False))
        except FAILURES as error:
            print(f"warning: no new list for round {number}: {type(error).__name__}: {error}", file=sys.stderr)
            worked = False  # the copy we have, if any, is still there
    return worked


def translate_event(event):
    """TheSportsDB's match in the shape of an API-Football fixture. Its team ids
    are its own, so we leave ids out and rely on the names."""
    return {
        "fixture": {"id": int(event["idAPIfootball"]), "date": event["strTimestamp"], "status": {"short": "FT"}},
        "league": {"season": SEASON, "round": int(event["intRound"])},
        "teams": {side: {"name": TEAM_NAMES.get(event[key], event[key])}
                  for side, key in (("home", "strHomeTeam"), ("away", "strAwayTeam"))},
        "goals": {"home": int(event["intHomeScore"]), "away": int(event["intAwayScore"])},
    }


def load_fixtures(cache):
    """The finished Champions League matches, oldest first."""
    fixtures, unknown = [], set()
    for event in (event for number in ROUNDS for event in read_round(cache, number)):
        unknown |= {event["strHomeTeam"], event["strAwayTeam"]} - set(TEAM_NAMES)
        if event["strStatus"] not in FINISHED:
            continue
        try:
            fixtures.append(translate_event(event))
        except (KeyError, TypeError, ValueError):  # such as a missing number or score
            print(f"warning: skipped unreadable match {event.get('strEvent')}", file=sys.stderr)
    if unknown:
        print(f"warning: unknown Champions League teams {sorted(unknown)}; add them to TEAM_NAMES", file=sys.stderr)
    return sorted(fixtures, key=lambda f: f["fixture"]["date"])


def load_lineups(cache, number):
    """(lineups, events) of one match, each None if not downloaded."""
    return tuple(tactics.read_detail(Path(cache) / FOLDER, kind, number) for kind in ("lineups", "events"))


# ---------------------------------------------------------------- What to download

def names_in(fixture):
    return {side["name"] for side in fixture["teams"].values()}


def league_teams(predictions):
    """Premier League and La Liga teams, whose lineups come from Highlightly."""
    return {fixture[side] for league in predictions["leagues"] if league["code"] in collect_current.LEAGUES
            for fixture in league["fixtures"] for side in ("home", "away")}


def next_matches(predictions):
    """{team: date of its next Champions League match}."""
    dates = {}
    for league in predictions["leagues"]:
        if league["code"] == "CL":
            for fixture in league["fixtures"]:
                for team in (fixture["home"], fixture["away"]):
                    dates[team] = min(fixture["date"], dates.get(team, fixture["date"]))
    return dates


def download_order(fixtures, predictions):
    """[(match id, detail)], most useful first.

    1. Lineups of the newest rounds, for teams with a match coming up.
    2. Statistics of the teams that have none from their own league.
    3. Events of the newest round, because a red card there means a ban.
    4. The rest: older lineups, then events, then statistics.
    """
    upcoming = next_matches(predictions)
    ours = set(upcoming) - league_teams(predictions)

    def soonest(fixture):
        return min((upcoming[team] for team in names_in(fixture) & ours), default="9999")

    # sorted() keeps ties in order: newest round first, and in it the soonest next match.
    order = sorted((f for f in fixtures if names_in(f) & ours), key=soonest)
    order.sort(key=lambda f: -f["league"]["round"])
    rounds = sorted({f["league"]["round"] for f in order}, reverse=True)

    jobs = [(f, "lineups") for f in order if f["league"]["round"] in rounds[:NEWEST_ROUNDS]]
    jobs += [(f, "statistics") for f in order if names_in(f) & ours & NO_DOMESTIC_STATISTICS]
    jobs += [(f, "events") for f in order if f["league"]["round"] in rounds[:1]]
    jobs += [(f, detail) for detail in ("lineups", "events", "statistics") for f in order]
    return list(dict.fromkeys((f["fixture"]["id"], detail) for f, detail in jobs))


def forget_empty(cache, fixtures, now):
    """Deletes empty answers about recent matches, so that this run asks again."""
    recent = f"{now - timedelta(days=RETRY_DAYS):%Y-%m-%dT%H:%M}"
    for fixture in fixtures:
        if fixture["fixture"]["date"] >= recent:
            for detail in collect.DETAILS:
                file = cache / FOLDER / detail / f"{fixture['fixture']['id']}.json"
                if file.exists() and tactics.read_detail(cache / FOLDER, detail, fixture["fixture"]["id"]) is None:
                    file.unlink()


def run_champions_league(key, max_requests, predictions, now):
    """Downloads what is most useful. True unless something went wrong."""
    cache = collect.CACHE
    worked = refresh_rounds(cache, now)
    fixtures = load_fixtures(cache)
    forget_empty(cache, fixtures, now)
    client, reason = collect.Client(key, max_requests), "everything needed is downloaded"
    try:
        collect_current.download(client, [
            (f"{FOLDER}/{detail}/{number}", f"fixtures/{detail}", {"fixture": number})
            for number, detail in download_order(fixtures, predictions)])
    except collect.QuotaReached as stop:
        reason = str(stop)
    except FAILURES:  # download() has already said what went wrong
        reason, worked = "too many failures in a row", False
    saved = {detail: len(list((cache / FOLDER / detail).glob("*.json"))) for detail in collect.DETAILS}
    print(f"API-Football: saved so far {saved}, requests used {max_requests - client.left}. Stopped: {reason}")
    return worked


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-highlightly", type=int, default=90)
    parser.add_argument("--max-api-football", type=int, default=95)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    args = parser.parse_args(argv)
    now, worked = datetime.now(timezone.utc), True

    key = find_key("HIGHLIGHTLY_KEY")
    if key:
        worked = collect_current.run(key, args.max_highlightly, now)
    else:
        print("No HIGHLIGHTLY_KEY, so no new Premier League or La Liga lineups.")

    key = find_key("API_FOOTBALL_KEY")
    if key:
        try:
            predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
            worked = run_champions_league(key, args.max_api_football, predictions, now) and worked
        except (OSError, ValueError, KeyError) as error:
            print(f"error: no Champions League lineups: {type(error).__name__}: {error}", file=sys.stderr)
            worked = False
    else:
        print("No API_FOOTBALL_KEY, so no new Champions League lineups.")
    return 0 if worked else 1


if __name__ == "__main__":
    sys.exit(main())
