"""Downloads the lineups that footy/lineups.py needs, for all three competitions.

    python3 -m footy.collect_lineups [--max-highlightly 90] [--max-api-football 95]

Premier League and La Liga teams come from Highlightly (footy/collect_current.py).
It has no Champions League, so every other Champions League team comes from two
free sources that complete each other:

- TheSportsDB lists the matches of a round, with API-Football's number for each.
- API-Football has the lineups. Its free plan refuses to list this season's
  matches, but answers when asked for one match by number.

API-Football also has the injury lists of all three competitions, by the same
match numbers (footy/injuries.py).

API-Football allows 100 requests a day. Every answer is saved to api_cache/, so
stopping halfway loses nothing: the next run carries on. Run footy.build first,
because the upcoming fixtures decide which teams matter most.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from check_api_football import find_key
from footy import collect, collect_current, cups, injuries, tactics
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.build import write_atomically
from footy.collect_current import FAILURES, MATCH_LENGTH, MAX_FAILURES, SEASON

FOLDER = "champions_league"
ROUNDS_URL = "https://www.thesportsdb.com/api/v1/json/123/eventsround.php"  # 123 is the public free key
# Competition -> (TheSportsDB's number, rounds, folder for the lists).
ROUNDS = {"CL": (4480, range(1, 9), FOLDER),  # the league stage; the knockout rounds would have to be added
          "E0": (4328, range(1, 39), "schedule/E0"), "SP1": (4335, range(1, 39), "schedule/SP1")}
DETAILS = ["lineups", "events"]
FIRST_DAY = f"{SEASON}-09-01"  # rounds 1 to 3 also list the summer's qualifying matches
FINISHED = {"FT", "AET", "PEN"}
NEWEST_ROUNDS = 3  # enough lineups for a first suggestion
FAR_DAYS = 14  # rounds that start later than this can wait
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
TEAM_NAMES |= {  # the league teams that are not in the Champions League
    "Bournemouth": "Bournemouth", "Brentford": "Brentford", "Brighton and Hove Albion": "Brighton",
    "Chelsea": "Chelsea", "Coventry City": "Coventry", "Crystal Palace": "Crystal Palace", "Everton": "Everton",
    "Fulham": "Fulham", "Hull City": "Hull", "Ipswich Town": "Ipswich", "Leeds United": "Leeds",
    "Newcastle United": "Newcastle", "Nottingham Forest": "Nott'm Forest", "Sunderland": "Sunderland",
    "Tottenham Hotspur": "Tottenham",
    "Athletic Bilbao": "Ath Bilbao", "Celta Vigo": "Celta", "Deportivo Alavés": "Alaves",
    "Deportivo de A Coruña": "La Coruna", "Elche": "Elche", "Espanyol": "Espanol", "Getafe": "Getafe",
    "Levante": "Levante", "Málaga": "Malaga", "Osasuna": "Osasuna", "Racing de Santander": "Santander",
    "Rayo Vallecano": "Vallecano", "Real Sociedad": "Sociedad", "Sevilla": "Sevilla", "Valencia": "Valencia",
}


# ---------------------------------------------------------------- The list of matches

def fetch_round(competition, number):
    query = urllib.parse.urlencode({"id": ROUNDS[competition][0], "r": number, "s": f"{SEASON}-{SEASON + 1}"})
    request = urllib.request.Request(f"{ROUNDS_URL}?{query}", headers={"User-Agent": "matchday-model"})
    for last_try in (False, True):
        time.sleep(2.5)  # about 30 requests a minute are allowed
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 or last_try:
                raise
            time.sleep(60)  # the limit starts afresh each minute


def round_file(cache, competition, number):
    return cache / ROUNDS[competition][2] / f"round_{number}.json"


def read_round(cache, competition, number):
    """One saved round's matches, or [] if it is missing or damaged."""
    try:
        events = json.loads(round_file(cache, competition, number).read_text(encoding="utf-8"))["events"] or []
        return [e for e in events if competition != "CL" or e["dateEvent"] >= FIRST_DAY]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def round_is_current(events, now, saved):
    """False without matches, once a match should have ended but has no result, or
    if the list is from an earlier day (saved) and a match is so close that a new
    kickoff time would matter."""
    ended, soon = f"{now - MATCH_LENGTH:%Y-%m-%dT%H:%M}", f"{now + timedelta(days=7):%Y-%m-%dT%H:%M}"
    open_matches = [e["strTimestamp"] or "9999" for e in events if e["strStatus"] not in FINISHED]
    return bool(events) and (not open_matches or min(open_matches) >= (ended if saved >= now.date() else soon))


def refresh_rounds(cache, now):
    """Asks again for each round that may have changed. True unless a request failed.

    The first run needs about 50 requests, or two to four minutes.
    """
    failures, in_a_row = 0, 0
    far_away = f"{now + timedelta(days=FAR_DAYS):%Y-%m-%d}"
    for competition, (_, numbers, _) in ROUNDS.items():
        for number in numbers:
            file, events = round_file(cache, competition, number), read_round(cache, competition, number)
            saved = datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).date() if file.exists() else None
            if not (saved and round_is_current(events, now, saved)):
                try:
                    answer = fetch_round(competition, number)
                    if answer.get("events"):  # never swap a list we have for an empty one
                        write_atomically(file, json.dumps(answer, ensure_ascii=False))
                        events = read_round(cache, competition, number)
                    in_a_row = 0
                except FAILURES as error:
                    print(f"warning: no new list for {competition} round {number}: {type(error).__name__}: {error}",
                          file=sys.stderr)
                    failures, in_a_row = failures + 1, in_a_row + 1  # the copy we have, if any, is still there
                    if in_a_row == MAX_FAILURES:
                        return False
            if events and min(e["dateEvent"] for e in events) > far_away:
                break  # later rounds are even further away
    return failures == 0


def load_schedule(cache):
    """Every match of the three competitions, played or not, oldest first."""
    schedule, unknown = [], set()
    for competition, number in ((c, n) for c, (_, numbers, _) in ROUNDS.items() for n in numbers):
        for event in read_round(cache, competition, number):
            home, away = event["strHomeTeam"], event["strAwayTeam"]
            unknown |= {home, away} - set(TEAM_NAMES)
            if event.get("idAPIfootball") and event.get("strTimestamp"):
                schedule.append({"id": int(event["idAPIfootball"]), "competition": competition,
                                 "kickoff": event["strTimestamp"],
                                 "day": event["strTimestamp"][:10], "played": event["strStatus"] in FINISHED,
                                 "home": TEAM_NAMES.get(home, home), "away": TEAM_NAMES.get(away, away),
                                 "home_listed": home, "away_listed": away})
    if unknown:
        print(f"warning: unknown teams {sorted(unknown)}; add them to TEAM_NAMES", file=sys.stderr)
    return sorted(schedule, key=lambda match: match["kickoff"])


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
    fixtures = []
    for event in (event for number in ROUNDS["CL"][1] for event in read_round(cache, "CL", number)):
        if event["strStatus"] not in FINISHED:
            continue
        try:
            fixtures.append(translate_event(event))
        except (KeyError, TypeError, ValueError):  # such as a missing number or score
            print(f"warning: skipped unreadable match {event.get('strEvent')}", file=sys.stderr)
    return sorted(fixtures, key=lambda f: f["fixture"]["date"])


def load_lineups(cache, number):
    """(lineups, events) of one match, each None if not downloaded."""
    return tuple(tactics.read_detail(Path(cache) / FOLDER, kind, number) for kind in DETAILS)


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
    """(first, rest), lists of (match id, detail).

    First the lineups of the newest rounds, for teams with a match coming up.
    Then events of the newest round, because a red card there means a ban, older
    lineups and older events.
    """
    upcoming = next_matches(predictions)
    ours = set(upcoming) - league_teams(predictions)

    def soonest(fixture):
        return min((upcoming[team] for team in names_in(fixture) & ours), default="9999")

    # sorted() keeps ties in order: newest round first, and in it the soonest next match.
    order = sorted((f for f in fixtures if names_in(f) & ours), key=soonest)
    order.sort(key=lambda f: -f["league"]["round"])
    rounds = sorted({f["league"]["round"] for f in order}, reverse=True)

    def jobs(detail, wanted):
        return [(f["fixture"]["id"], detail) for f in order if f["league"]["round"] in wanted]

    newest = rounds[:NEWEST_ROUNDS]
    rest = jobs("events", rounds[:1]) + jobs("lineups", rounds[NEWEST_ROUNDS:]) + jobs("events", rounds[1:])
    return jobs("lineups", newest), rest


def forget_empty(cache, fixtures, now):
    """Deletes empty answers about recent matches, so that this run asks again."""
    recent = f"{now - timedelta(days=RETRY_DAYS):%Y-%m-%dT%H:%M}"
    for fixture in fixtures:
        if fixture["fixture"]["date"] >= recent:
            for detail in DETAILS:
                file = cache / FOLDER / detail / f"{fixture['fixture']['id']}.json"
                if file.exists() and tactics.read_detail(cache / FOLDER, detail, fixture["fixture"]["id"]) is None:
                    file.unlink()


def run_api_football(key, max_requests, predictions, now):
    """Downloads what is most useful. True unless something went wrong."""
    cache = collect.CACHE
    worked = refresh_rounds(cache, now)
    fixtures, schedule = load_fixtures(cache), load_schedule(cache)
    forget_empty(cache, fixtures, now)
    injuries.forget_old(cache, now)
    first, rest = ([(f"{FOLDER}/{detail}/{number}", f"fixtures/{detail}", {"fixture": number}) for number, detail in jobs]
                   for jobs in download_order(fixtures, predictions))
    client, reason = collect.Client(key, max_requests), "everything needed is downloaded"
    try:
        collect_current.download(client, injuries.day_jobs(schedule, now) + first)
        lists = injuries.load_lists(cache)  # what the days just told us needs no request of its own
        collect_current.download(client, injuries.match_jobs(schedule, lists, league_teams(predictions), now) + rest)
    except collect.QuotaReached as stop:
        reason = str(stop)
    except FAILURES:  # download() has already said what went wrong
        reason, worked = "too many failures in a row", False
    saved = {detail: len(list((cache / FOLDER / detail).glob("*.json"))) for detail in DETAILS}
    saved["injury lists"] = len(list((cache / injuries.FOLDER).glob("*.json")))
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
        worked = cups.download(key, now) and worked  # with the requests left over
    else:
        print("No HIGHLIGHTLY_KEY, so no new Premier League or La Liga lineups.")

    key = find_key("API_FOOTBALL_KEY")
    if key:
        try:
            predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
            worked = run_api_football(key, args.max_api_football, predictions, now) and worked
        except (OSError, ValueError, KeyError) as error:
            print(f"error: no Champions League lineups or injury lists: {type(error).__name__}: {error}", file=sys.stderr)
            worked = False
    else:
        print("No API_FOOTBALL_KEY, so no new Champions League lineups or injury lists.")
    return 0 if worked else 1


if __name__ == "__main__":
    sys.exit(main())
