"""Downloads this season's lineups, events and match statistics from Highlightly.

    python3 -m footy.collect_current [--max-requests 90]

The free plan allows 100 requests a day. One match needs 3 (lineups, events, statistics),
so every answer is saved to api_cache/highlightly/ and the next run carries on.
Lineups come first, because they alone are enough to suggest a team. Raw data
stays out of git, because Highlightly's terms don't allow passing it on.

footy/collect_lineups.py runs this together with the Champions League source.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.client import HTTPException

import data
from check_api_football import read_key
from footy.collect import CACHE, QuotaReached, cached

BASE = "https://soccer.highlightly.net"
FOLDER = "highlightly"
SEASON = 2026
# Each league's id is read from a known match day, by country and league name.
LEAGUES = {"E0": ("GB-ENG", "Premier League"), "SP1": ("ES", "La Liga")}
KNOWN_MATCH_DAY = "2026-12-21"
PAGE = 100
MATCHES_PER_TEAM = 10
FIRST_PASS = 4  # matches per team to get for everyone before going further back
MATCH_LENGTH = timedelta(hours=3)  # from kickoff until the answers should be complete
FAILURES = (OSError, HTTPException, RuntimeError, ValueError)  # network, API and JSON errors
MAX_FAILURES = 5  # in a row: one bad match is skipped, a broken service is not hammered
DETAILS = ["lineups", "events", "statistics"]


class Client:
    def __init__(self, key, max_requests):
        self.key, self.left = key, max_requests

    def get(self, path, **params):
        if self.left <= 0:
            raise QuotaReached("reached --max-requests")
        self.left -= 1
        time.sleep(0.5)
        request = urllib.request.Request(
            f"{BASE}/{path}?{urllib.parse.urlencode(params)}",
            headers={"x-rapidapi-key": self.key, "User-Agent": "matchday-model"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise QuotaReached("no requests left today") from error
            raise


def league_id(client, code):
    country, name = LEAGUES[code]
    day = cached(client, f"{FOLDER}/day_{code}", "matches", date=KNOWN_MATCH_DAY,
                 countryCode=country, limit=PAGE)
    return next(m["league"]["id"] for m in day["data"] if m["league"]["name"] == name)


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


def is_finished(match):
    return match["state"]["description"] == "Finished"


def out_of_date(matches, now):
    """True without a list, or once a match on it should have ended but has no result."""
    ended = f"{now - MATCH_LENGTH:%Y-%m-%dT%H:%M}"
    return not matches or any(m["date"] < ended and not is_finished(m) for m in matches)


def season_matches(client, code, now):
    """Every match of the season, asking for the list again only if it has changed."""
    saved = load_season(CACHE, code)
    if not out_of_date(saved, now):
        return saved
    today = f"{now:%Y-%m-%d}"
    number, matches, offset = league_id(client, code), [], 0
    while True:
        page = cached(client, f"{FOLDER}/season_{code}_{today}_{offset}", "matches",
                      leagueId=number, season=SEASON, limit=PAGE, offset=offset)
        matches += page["data"]
        offset += PAGE
        if offset >= page["pagination"]["totalCount"]:
            for file in (CACHE / FOLDER).glob(f"season_{code}_*.json"):
                if f"_{today}_" not in file.name:
                    file.unlink()  # an older copy of this list
            return matches


def download_order(matches, now):
    """[(match id, detail)], most useful first.

    Lineups come before events, and events before statistics. Within each, every
    team gets its latest match before any team gets its second latest, and the
    team that plays soonest goes first. So however early the requests run out,
    they are spread over as many teams as possible.
    """
    played, next_match = {}, {}
    for match in sorted(matches, key=lambda m: m["date"], reverse=True):
        for team in (match["homeTeam"]["id"], match["awayTeam"]["id"]):
            if is_finished(match):
                played.setdefault(team, []).append(match["id"])
            elif match["date"] >= f"{now:%Y-%m-%dT%H:%M}":
                next_match[team] = match["date"]  # newest first, so the soonest is kept
    teams = sorted(played, key=lambda team: (next_match.get(team, "9999"), team))

    def jobs(detail, start, stop):
        return [(played[team][back], detail) for back in range(start, stop)
                for team in teams if back < len(played[team])]

    order = [job for start, stop in ((0, FIRST_PASS), (FIRST_PASS, MATCHES_PER_TEAM))
             for detail in ("lineups", "events") for job in jobs(detail, start, stop)]
    # Both teams of a match ask for it, so drop repeats but keep the order.
    # Ranks need every match of the season, not only the last ten.
    most = max(map(len, played.values()), default=0)
    return list(dict.fromkeys(order + jobs("statistics", 0, most)))


def download(client, jobs):
    """Saves the answer to each (file name, path, parameters) not saved before."""
    failures = 0
    for name, path, params in jobs:
        try:
            cached(client, name, path, **params)
            failures = 0
        except FAILURES as error:
            if getattr(error, "code", None) == 429:
                raise QuotaReached("too many requests") from error
            failures += 1
            print(f"warning: skipped {name}: {type(error).__name__}: {error}", file=sys.stderr)
            if failures == MAX_FAILURES:
                raise


def run(key, max_requests, now):
    """Downloads what is most useful. True unless something went wrong."""
    client, matches = Client(key, max_requests), []
    reason, worked = "everything needed is downloaded", True
    try:
        for code in data.LEAGUES:
            try:
                matches += season_matches(client, code, now)
            except (*FAILURES, KeyError, StopIteration) as error:
                print(f"error: no new {code} match list: {type(error).__name__}: {error}", file=sys.stderr)
                matches += load_season(CACHE, code)  # the old one still says what to download
                worked = False
        download(client, [(f"{FOLDER}/{detail}/{number}", f"{detail}/{number}", {})
                          for number, detail in download_order(matches, now)])
    except QuotaReached as stop:
        reason = str(stop)
    except FAILURES:  # download() has already said what went wrong
        reason, worked = "too many failures in a row", False
    saved = {detail: len(list((CACHE / FOLDER / detail).glob("*.json"))) for detail in DETAILS}
    print(f"Highlightly: saved so far {saved}, requests used {max_requests - client.left}. Stopped: {reason}")
    return worked


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-requests", type=int, default=90)
    args = parser.parse_args()
    return 0 if run(read_key("HIGHLIGHTLY_KEY"), args.max_requests, datetime.now(timezone.utc)) else 1


if __name__ == "__main__":
    sys.exit(main())
